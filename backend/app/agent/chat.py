"""Conversations: load, run one turn, save. Nothing about a turn is kept only in memory."""

import asyncio
import json
import logging
import time
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import FastAPI
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent import guards
from app.agent.graph import GRAPH, TurnContext, new_state
from app.agent.llm import Message as LLMMessage
from app.agent.tools import open_toolbox
from app.errors import DomainError
from app.models import City, Conversation, Message, Order, OrderItem, Profile, User
from app.services import users
from app.services.catalogue import get_restrictions
from app.services.weather import current_weather
from app.telemetry import TURNS

logger = logging.getLogger(__name__)

HISTORY = 12  # Earlier messages given to the model.
MAX_SHOWN = 8


async def find_conversation(
    session: AsyncSession, user_id: UUID, conversation_id: UUID, lock: bool = False
) -> Conversation:
    query = select(Conversation).where(
        Conversation.id == conversation_id, Conversation.user_id == user_id
    )
    conversation = await session.scalar(query.with_for_update() if lock else query)
    if conversation is None:
        raise DomainError("CONVERSATION_NOT_FOUND", "Conversation not found.", 404)
    return conversation


async def list_conversations(session: AsyncSession, user_id: UUID) -> list[dict[str, Any]]:
    query = select(Conversation).where(Conversation.user_id == user_id)
    rows = await session.scalars(query.order_by(Conversation.updated_at.desc()).limit(50))
    return [
        {"conversation_id": str(c.id), "title": c.title, "updated_at": c.updated_at.isoformat()}
        for c in rows
    ]


def _public_pending(pending: dict[str, Any] | None) -> dict[str, Any] | None:
    """What the browser may see. The confirmation ID stays on the server."""
    if not pending:
        return None
    return {k: pending.get(k) for k in ("id", "tool", "prompt", "expires_at", "second")}


async def read_conversation(
    session: AsyncSession, user_id: UUID, conversation_id: UUID
) -> dict[str, Any]:
    conversation = await find_conversation(session, user_id, conversation_id)
    query = select(Message).where(Message.conversation_id == conversation.id)
    messages = await session.scalars(query.order_by(Message.id))
    return {
        "conversation_id": str(conversation.id),
        "title": conversation.title,
        "messages": [
            {
                "role": m.role,
                "content": m.content,
                "at": m.created_at.isoformat(),
                "cards": m.details.get("cards", {}),
                "trace": m.details.get("trace", []),
                "usage": m.details.get("usage"),
            }
            for m in messages
        ],
        "pending": _public_pending(conversation.state.get("pending")),
    }


async def _often_ordered(session: AsyncSession, user_id: UUID) -> list[str]:
    """Genie's memory of favourites, taken from real orders."""
    query = (
        select(OrderItem.name)
        .join(Order, Order.id == OrderItem.order_id)
        .where(Order.user_id == user_id, Order.status != "CANCELLED")
        .group_by(OrderItem.name)
        .order_by(func.count().desc(), func.max(Order.created_at).desc())
        .limit(3)
    )
    return list(await session.scalars(query))


async def start_turn(
    session: AsyncSession,
    user: User,
    text: str,
    conversation_id: UUID | None,
    action_id: str | None,
    turn_seconds: float,
) -> dict[str, Any]:
    """Save the user's message and decide whether it confirms the pending action."""
    if conversation_id:
        conversation = await find_conversation(session, user.id, conversation_id, lock=True)
    else:
        conversation = Conversation(user_id=user.id, title=text[:60], state={})
        session.add(conversation)
        await session.flush()
    state = dict(conversation.state)
    now = datetime.now(UTC)
    if state.get("busy_until", "") > now.isoformat():
        raise DomainError("CONVERSATION_BUSY", "Genie is still answering. Please wait.", 409)

    pending = state.get("pending")
    confirmed = None
    if action_id:
        if not pending or pending["id"] != action_id:
            message = "That confirmation is no longer current. Ask for a new preview."
            raise DomainError("ACTION_EXPIRED", message, 409)
        confirmed = pending
    elif pending and guards.is_agreement(text):
        confirmed = pending
    # Any other message withdraws the pending action, so a later "yes" cannot trigger it.
    state["pending"] = None
    allergens = {*state.get("allergens", []), *guards.mentioned_allergens(text)}
    state["allergens"] = sorted(allergens)
    state["busy_until"] = (now + timedelta(seconds=turn_seconds + 5)).isoformat()

    query = select(Message).where(Message.conversation_id == conversation.id)
    rows = await session.scalars(query.order_by(Message.id.desc()).limit(HISTORY))
    history = [(m.role, m.content) for m in reversed(rows.all())]
    session.add(Message(conversation_id=conversation.id, role="user", content=text))
    conversation.state = state
    await session.flush()

    profile = await session.get_one(Profile, user.id)
    city = await session.get(City, profile.city_id) if profile.city_id else None
    details = await users.describe_profile(session, user)
    names = ("name", "diet", "allergens", "city", "budget", "preferred_cuisines")
    names += ("preferred_spice", "liked_dishes", "disliked_dishes")
    local = now.astimezone(ZoneInfo(city.timezone if city else "Asia/Kolkata"))
    app_state = {
        "profile": {k: details[k] for k in names if details[k]},
        "local_time": local.strftime("%A %H:%M"),
        "recently_shown": state.get("shown", []),
        "often_ordered": await _often_ordered(session, user.id),
    }
    restrictions = await get_restrictions(session, user.id)
    if restrictions.diet != profile.diet or restrictions.allergens - {*profile.allergens}:
        # For example because of a group order.
        app_state["cart_rules"] = {
            "diet": restrictions.diet,
            "allergens": sorted(restrictions.allergens),
        }
    return {
        "conversation_id": conversation.id,
        "user_id": user.id,
        "text": text,
        "history": history,
        "confirmed": confirmed,
        "allergens": state["allergens"],
        "app_state": app_state,
        "city": (float(city.latitude), float(city.longitude)) if city else None,
    }


def _build_messages(turn: dict[str, Any]) -> list[LLMMessage]:
    messages: list[LLMMessage] = []
    for role, content in turn["history"]:
        # Providers want a user message first and no empty ones.
        if role == "user":
            messages.append(LLMMessage(user=content))
        elif messages:
            messages.append(LLMMessage(assistant=content or "(no reply)"))
    state = json.dumps(turn["app_state"], ensure_ascii=False)
    messages.append(LLMMessage(user=f"<app_state>{state}</app_state>\n\n{turn['text']}"))
    return messages


def _shown(cards: dict[str, Any]) -> list[dict[str, Any]]:
    """Short references to what the user can see, for "the first one" or "make it two"."""
    dishes: list[dict[str, Any]] = []
    if order := cards.get("preview") or cards.get("cart"):
        dishes = order["items"]
    elif found := cards.get("dishes"):
        dishes = [d for r in found["restaurants"] for d in r["dishes"]]
    elif found := cards.get("menu"):
        dishes = found["dishes"]
    names = ("dish_id", "name", "quantity", "price", "unit_price", "restaurant_name")
    return [{k: d[k] for k in names if k in d} for d in dishes[:MAX_SHOWN]]


async def _run_graph(
    app: FastAPI, turn: dict[str, Any], events: asyncio.Queue[dict[str, Any] | None]
) -> dict[str, Any]:
    settings = app.state.settings
    async with app.state.database.sessions() as session:
        user = await session.get_one(User, turn["user_id"])
        # Genie acts as this user and nobody else, for the length of one turn.
        token = users.create_token(user, settings, ttl_seconds=120)
    if settings.weather_enabled and turn["city"] and not turn["confirmed"] and turn["use_llm"]:
        if weather := await current_weather(*turn["city"]):
            turn["app_state"]["weather"] = weather
    messages = _build_messages(turn)
    state = new_state(messages, turn["confirmed"])
    async with open_toolbox(
        settings.mcp_url, token, settings.tool_timeout_seconds, settings.llm_max_retries
    ) as tools:
        context = TurnContext(
            tools=tools,
            llm=app.state.llm,
            max_tool_calls=settings.agent_max_tool_calls,
            max_steps=settings.agent_max_steps,
            known_text=" ".join(m.user or m.assistant or "" for m in messages),
            user_message=turn["text"],
            allergens=turn["allergens"],
            use_llm=turn.get("use_llm", True),
        )
        async for kind, value in GRAPH.astream(
            state,
            {"recursion_limit": settings.agent_max_steps + 5},
            context=context,
            stream_mode=["custom", "values"],
        ):
            if kind == "custom":
                await events.put(value)
            else:
                state = value
                turn["state"] = value  # Kept if the turn is cut short.
    return state


async def _finish_turn(app: FastAPI, turn: dict[str, Any], started: float) -> dict[str, Any]:
    """Save the result and return the last event."""
    state = turn["state"]
    llm = app.state.llm
    usage = {
        "mode": state["mode"],
        "model": llm.model if state["mode"] == "ai" else None,
        "input_tokens": state["input_tokens"],
        "output_tokens": state["output_tokens"],
        "cost_usd": llm.cost(state["input_tokens"], state["output_tokens"]),
        "tool_calls": len(state["calls"]),
        "duration_ms": round((time.monotonic() - started) * 1000),
    }
    TURNS.labels(state["mode"]).observe(time.monotonic() - started)
    details = {"cards": state["cards"], "trace": state["trace"], "usage": usage}
    async with app.state.database.sessions() as session, session.begin():
        conversation = await find_conversation(
            session, turn["user_id"], turn["conversation_id"], lock=True
        )
        saved = dict(conversation.state) | {"pending": state["pending"], "busy_until": ""}
        if shown := _shown(state["cards"]):
            saved["shown"] = shown
        elif turn["confirmed"]:
            saved["shown"] = []
        conversation.state = saved
        session.add(
            Message(
                conversation_id=conversation.id,
                role="assistant",
                content=state["reply"],
                details=details,
            )
        )
    return {
        "event": "done",
        "data": {
            "conversation_id": str(turn["conversation_id"]),
            "message": state["reply"],
            **details,
            "pending": _public_pending(state["pending"]),
        },
    }


async def run_turn(
    app: FastAPI, turn: dict[str, Any], events: asyncio.Queue[dict[str, Any] | None]
) -> None:
    """Run and save one turn. Continues even if the browser disconnects."""
    started = time.monotonic()
    turn["state"] = new_state([], turn["confirmed"])
    try:
        try:
            async with asyncio.timeout(app.state.settings.agent_timeout_seconds):
                turn["state"] = await _run_graph(app, turn, events)
        except Exception as exc:
            slow = isinstance(exc, TimeoutError)
            if not slow:
                logger.exception("agent_turn_failed")
            reply = "Sorry, that took too long." if slow else "Sorry, something went wrong."
            if turn["confirmed"]:
                # The outcome is unknown, so do not suggest that nothing happened.
                reply += " Please check your orders before trying again."
            else:
                reply += " Nothing was ordered. Please try again."
            turn["state"] = turn["state"] | {"reply": reply, "pending": None, "mode": "error"}
        await events.put(await _finish_turn(app, turn, started))
    except Exception:
        logger.exception("agent_turn_not_saved")
        data = {"code": "INTERNAL_ERROR", "message": "Something went wrong. Please try again."}
        await events.put({"event": "error", "data": data})
    finally:
        await events.put(None)


async def stream_turn(app: FastAPI, turn: dict[str, Any]) -> AsyncIterator[str]:
    events: asyncio.Queue[dict[str, Any] | None] = asyncio.Queue()
    task = asyncio.create_task(run_turn(app, turn, events))
    app.state.turns.add(task)  # Keeps the task alive until it is done.
    task.add_done_callback(app.state.turns.discard)
    first = {"conversation_id": str(turn["conversation_id"])}
    yield f"event: started\ndata: {json.dumps(first)}\n\n"
    while (item := await events.get()) is not None:
        yield f"event: {item['event']}\ndata: {json.dumps(item['data'], ensure_ascii=False)}\n\n"

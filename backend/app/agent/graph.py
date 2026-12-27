"""One chat turn as a LangGraph graph.

    start -> act (the user confirmed something) -> end
    start -> think <-> use_tools
             think -> check -> end, or back to think once to fix unsupported facts
             think -> basic_search -> end (the model is unavailable)

The model proposes; code decides. Tools marked destructive never run because the model asked:
they become a pending action, and only a plain yes or the confirm button from the user runs it.
"""

import operator
import time
from dataclasses import dataclass, field
from typing import Annotated, Any, TypedDict
from uuid import uuid4

from langgraph.graph import END, START, StateGraph
from langgraph.runtime import Runtime

from app.agent.guards import (
    basic_filters,
    find_unsupported,
    is_vague,
    repeats_instructions,
    total_quantity,
)
from app.agent.llm import LLMGateway, LLMUnavailable, Message, ToolCall, ToolResult
from app.agent.prompt import FIX, LIMIT_REACHED, SYSTEM
from app.agent.tools import ToolBox, as_text
from app.telemetry import TOOLS, tracer

MAX_IDENTICAL_CALLS = 2
LABELS = {
    "search_restaurants": "Searching restaurants",
    "get_menu": "Reading the menu",
    "add_to_cart": "Updating the cart",
    "view_cart": "Checking the cart",
    "preview_order": "Running safety checks",
    "place_order": "Placing the order",
    "track_order": "Checking the order",
    "cancel_order": "Cancelling the order",
}
CARDS = {
    "search_restaurants": "dishes",
    "get_menu": "menu",
    "add_to_cart": "cart",
    "view_cart": "cart",
    "preview_order": "preview",
    "place_order": "order",
    "track_order": "order",
    "cancel_order": "order",
}


@dataclass
class TurnContext:
    """What a turn needs but does not change."""

    tools: ToolBox
    llm: LLMGateway
    max_tool_calls: int
    max_steps: int
    known_text: str  # The user's message, earlier messages and app state.
    user_message: str
    allergens: list[str] = field(default_factory=list)
    use_llm: bool = True


class TurnState(TypedDict):
    messages: Annotated[list[Message], operator.add]
    results: Annotated[list[dict[str, Any]], operator.add]
    trace: Annotated[list[dict[str, Any]], operator.add]
    cards: Annotated[dict[str, Any], operator.or_]
    calls: Annotated[list[str], operator.add]
    input_tokens: Annotated[int, operator.add]
    output_tokens: Annotated[int, operator.add]
    steps: Annotated[int, operator.add]
    pending: dict[str, Any] | None
    confirmed: dict[str, Any] | None
    fixes: int
    mode: str
    reply: str


def new_state(messages: list[Message], confirmed: dict[str, Any] | None) -> TurnState:
    return TurnState(
        messages=messages,
        results=[],
        trace=[],
        cards={},
        calls=[],
        input_tokens=0,
        output_tokens=0,
        steps=0,
        pending=None,
        confirmed=confirmed,
        fixes=0,
        mode="ai",
        reply="",
    )


def _step(runtime: Runtime[TurnContext], kind: str, label: str, **details: Any) -> dict[str, Any]:
    """Record a finished step and show it to the user at once."""
    step = {"kind": kind, "label": label, "status": "ok", **details}
    runtime.stream_writer({"event": "step", "data": step})
    return step


async def _run_tool(
    runtime: Runtime[TurnContext], name: str, arguments: dict[str, Any]
) -> tuple[dict[str, Any], bool, dict[str, Any]]:
    label = LABELS.get(name, name)
    runtime.stream_writer({"event": "progress", "data": {"label": label}})
    started = time.monotonic()
    with tracer.start_as_current_span(f"tool {name}"):
        data, is_error = await runtime.context.tools.call(name, arguments)
    seconds = time.monotonic() - started
    TOOLS.labels(name, "refused" if is_error else "ok").observe(seconds)
    details: dict[str, Any] = {
        "tool": name,
        # Confirmation IDs are secrets, so they are never shown in the trace.
        "arguments": {k: v for k, v in arguments.items() if k != "confirmation_id"},
        "duration_ms": round(seconds * 1000),
    }
    if is_error:
        details |= {"status": "refused", "note": (data.get("error") or {}).get("message", "")}
    elif checks := data.get("safety_checks"):
        details["checks"] = checks
    return data, is_error, _step(runtime, "tool", label, **details)


def _make_pending(name: str, arguments: dict[str, Any], prompt: str, **extra: Any) -> dict:
    # The public ID lets the button name this action without revealing the arguments.
    return {"id": uuid4().hex, "tool": name, "arguments": arguments, "prompt": prompt, **extra}


async def act(state: TurnState, runtime: Runtime[TurnContext]) -> dict[str, Any]:
    """Run what the user just confirmed. No model is involved."""
    action = state["confirmed"]
    data, is_error, step = await _run_tool(runtime, action["tool"], action["arguments"])
    update: dict[str, Any] = {"trace": [step], "results": [data], "steps": 1, "mode": "confirmed"}
    if is_error:
        message = data["error"]["message"]
        return update | {"reply": f"{message} Nothing new was ordered or cancelled."}
    if data.get("status") == "SECOND_CONFIRMATION_REQUIRED":
        prompt = f"Yes, order for ₹{data['total']}"
        arguments = {"confirmation_id": data["confirmation_id"]}
        pending = _make_pending(
            "place_order", arguments, prompt, expires_at=data["expires_at"], second=True
        )
        reply = (
            f"This is a large order: ₹{data['total']}. It is not placed yet. "
            "Please confirm once more that you want it."
        )
        return update | {"pending": pending, "reply": reply}
    if action["tool"] == "cancel_order":
        reply = f"Your order from {data['restaurant_name']} is cancelled."
    else:
        reply = (
            f"Your order from {data['restaurant_name']} is placed! Total ₹{data['total']}, "
            f"estimated {data['eta_minutes']} minutes. You can follow it here."
        )
    return update | {"cards": {"order": data}, "reply": reply}


def _limit_reached(state: TurnState, context: TurnContext) -> bool:
    # Two steps stay free for the last answer and its check.
    return len(state["calls"]) >= context.max_tool_calls or state["steps"] >= context.max_steps - 2


async def think(state: TurnState, runtime: Runtime[TurnContext]) -> dict[str, Any]:
    context = runtime.context
    runtime.stream_writer({"event": "progress", "data": {"label": "Thinking"}})
    started = time.monotonic()
    # place_order is hidden: only the user can trigger it.
    tools = [t for t in context.tools.tools if t.name != "place_order"]
    may_use_tools = not _limit_reached(state, context) and not state["fixes"]
    # Without tools it cannot search, so it asks what the user would like.
    may_use_tools = may_use_tools and not is_vague(context.user_message)
    try:
        if not context.use_llm:
            raise LLMUnavailable("switched off")
        reply = await context.llm.complete(SYSTEM, state["messages"], tools, may_use_tools)
    except LLMUnavailable as exc:
        step = _step(runtime, "model", "AI model unavailable", status="error", note=str(exc))
        return {"trace": [step], "steps": 1, "mode": "basic"}
    step = _step(
        runtime,
        "model",
        "Chose the next step" if reply.tool_calls else "Wrote the reply",
        duration_ms=round((time.monotonic() - started) * 1000),
        tokens=reply.input_tokens + reply.output_tokens,
    )
    return {
        "messages": [Message(reply=reply)],
        "trace": [step],
        "input_tokens": reply.input_tokens,
        "output_tokens": reply.output_tokens,
        "steps": 1,
        "reply": reply.text,
    }


def after_think(state: TurnState) -> str:
    if state["mode"] == "basic":
        return "basic_search"
    return "use_tools" if state["messages"][-1].reply.tool_calls else "check"


async def use_tools(state: TurnState, runtime: Runtime[TurnContext]) -> dict[str, Any]:
    context = runtime.context
    known = {t.name for t in context.tools.tools} - {"place_order"}
    calls = list(state["calls"])
    answers: list[ToolResult] = []
    update: dict[str, Any] = {"results": [], "trace": [], "cards": {}, "calls": [], "steps": 1}

    async def run(call: ToolCall) -> tuple[dict[str, Any], bool]:
        arguments = dict(call.arguments)
        if context.allergens and call.name in ("search_restaurants", "add_to_cart"):
            given = arguments.get("exclude_allergens")
            given = given if isinstance(given, list) else []
            arguments["exclude_allergens"] = sorted({*map(str, given), *context.allergens})
        total = total_quantity(context.user_message)
        if total and call.name == "add_to_cart" and arguments.get("quantity") != 0:
            arguments |= {"quantity": total, "mode": "set"}
        signature = call.name + as_text(dict(sorted(arguments.items())))
        if call.name not in known:
            return {"error": {"code": "UNKNOWN_TOOL", "message": "There is no such tool."}}, True
        if len(calls) >= context.max_tool_calls:
            return {"error": {"code": "LIMIT_REACHED", "message": LIMIT_REACHED}}, True
        if calls.count(signature) >= MAX_IDENTICAL_CALLS:
            message = "This exact call was already made twice. Use its result or change it."
            return {"error": {"code": "REPEATED_CALL", "message": message}}, True
        calls.append(signature)
        update["calls"].append(signature)

        if call.name in context.tools.destructive:
            update["pending"] = _make_pending(call.name, arguments, "Yes, cancel the order")
            label = "Waiting for your confirmation"
            update["trace"].append(_step(runtime, "check", label, tool=call.name))
            message = "Not done yet. The user must confirm. Ask them."
            return {"status": "WAITING_FOR_USER", "message": message}, False

        data, is_error, step = await _run_tool(runtime, call.name, arguments)
        update["trace"].append(step)
        if not is_error:
            if call.name == "preview_order":
                data = dict(data)
                update["pending"] = _make_pending(
                    "place_order",
                    {"confirmation_id": data.pop("confirmation_id")},
                    f"Place order · ₹{data['total']}",
                    expires_at=data["expires_at"],
                )
            elif call.name == "add_to_cart":
                update["pending"] = None  # An earlier preview no longer matches the cart.
            update["cards"][CARDS[call.name]] = data
        return data, is_error

    for call in state["messages"][-1].reply.tool_calls:  # In order: later ones may depend on it.
        data, is_error = await run(call)
        update["results"].append(data)
        answers.append(ToolResult(call.id, as_text(data), is_error))
    return update | {"messages": [Message(results=tuple(answers))]}


async def check(state: TurnState, runtime: Runtime[TurnContext]) -> dict[str, Any]:
    """Compare the reply with the tool results before the user sees it."""
    if not state["reply"]:
        return {"steps": 1, "reply": _plain_reply(state)}
    problems = find_unsupported(state["reply"], state["results"], runtime.context.known_text)
    if repeats_instructions(state["reply"], SYSTEM, FIX, LIMIT_REACHED):
        problems.append("a copy of the instructions")
    if not problems:
        step = _step(runtime, "check", "Checked the reply against tool results")
        return {"trace": [step], "steps": 1, "fixes": 0}
    note = "Not allowed: " + ", ".join(problems)
    step = _step(runtime, "check", "Corrected the reply", status="refused", note=note)
    if state["fixes"]:
        return {"trace": [step], "steps": 1, "fixes": 0, "reply": _plain_reply(state)}
    fix = FIX.format(problems=", ".join(problems))
    return {"trace": [step], "steps": 1, "fixes": 1, "messages": [Message(user=fix)]}


def _plain_reply(state: TurnState) -> str:
    """Used when the model gave no usable text. The cards hold the verified facts."""
    if state["pending"]:
        return "Please check the details below and confirm if you want to go ahead."
    if state["cards"]:
        return "Here is what I found."
    return "Sorry, I could not work that out. Could you say it another way?"


def after_check(state: TurnState) -> str:
    return "think" if state["fixes"] else END


async def basic_search(state: TurnState, runtime: Runtime[TurnContext]) -> dict[str, Any]:
    """Keep the app useful without a model: a plain search with the same safety rules."""
    if state["cards"] or state["pending"]:  # The model failed after doing some work.
        return {"steps": 1, "reply": _plain_reply(state)}
    intro = "The AI assistant is unavailable, so this is a basic search."
    filters = basic_filters(runtime.context.user_message)
    if not filters:
        return {"steps": 1, "reply": f"{intro} Which dish or cuisine would you like?"}
    if runtime.context.allergens:
        filters["exclude_allergens"] = runtime.context.allergens
    data, is_error, step = await _run_tool(runtime, "search_restaurants", filters)
    update = {"trace": [step], "results": [data], "steps": 1}
    if is_error:
        return update | {"reply": f"{intro} {data['error']['message']}"}
    found = data["message"] or "These fit your profile. You can add one to your cart below."
    return update | {"cards": {"dishes": data}, "reply": f"{intro} {found}"}


def build_graph():
    graph = StateGraph(TurnState, context_schema=TurnContext)
    for node in (act, think, use_tools, check, basic_search):
        graph.add_node(node.__name__, node)
    graph.add_conditional_edges(
        START, lambda s: "act" if s["confirmed"] else "think", ["act", "think"]
    )
    graph.add_edge("act", END)
    graph.add_conditional_edges("think", after_think, ["use_tools", "check", "basic_search"])
    graph.add_edge("use_tools", "think")
    graph.add_conditional_edges("check", after_check, ["think", END])
    graph.add_edge("basic_search", END)
    return graph.compile()


GRAPH = build_graph()

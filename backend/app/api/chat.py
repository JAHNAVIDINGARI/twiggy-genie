"""Chat with Genie. Answers arrive as server-sent events while the agent works."""

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Request, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, model_validator

from app.agent import chat
from app.api.dependencies import CurrentUser, SettingsDep, UserId
from app.database import SessionDep
from app.services import switches, users

router = APIRouter(prefix="/api", tags=["chat"])


class ChatMessage(BaseModel):
    message: str = Field(default="", max_length=1000)
    conversation_id: UUID | None = None
    action_id: str | None = Field(
        default=None, max_length=64, description="Confirms the pending action with this ID"
    )

    @model_validator(mode="after")
    def check(self) -> "ChatMessage":
        self.message = self.message.strip()
        if not self.message and not self.action_id:
            raise ValueError("send a message or an action_id")
        return self


@router.post("/chat")
async def send(
    request: Request,
    body: ChatMessage,
    user: CurrentUser,
    session: SessionDep,
    settings: SettingsDep,
) -> StreamingResponse:
    """Events: started, progress, step, then done (or error)."""
    message = "Genie is paused. You can still search and order."
    await switches.require(session, settings, "agent", "AGENT_DISABLED", message)
    await users.check_rate_limit(session, f"chat:{user.id}", settings.rate_limit_chat)
    async with session.begin():
        turn = await chat.start_turn(
            session,
            user,
            body.message or "Yes, confirm.",
            body.conversation_id,
            body.action_id,
            settings.agent_timeout_seconds,
        )
        turn["use_llm"] = await switches.is_on(session, settings, "llm")
    headers = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
    stream = chat.stream_turn(request.app, turn)
    return StreamingResponse(stream, media_type="text/event-stream", headers=headers)


@router.get("/conversations")
async def conversations(user_id: UserId, session: SessionDep) -> list[dict[str, Any]]:
    return await chat.list_conversations(session, user_id)


@router.get("/conversations/{conversation_id}")
async def conversation(
    conversation_id: UUID, user_id: UserId, session: SessionDep
) -> dict[str, Any]:
    return await chat.read_conversation(session, user_id, conversation_id)


@router.delete("/conversations/{conversation_id}", status_code=204)
async def delete(conversation_id: UUID, user_id: UserId, session: SessionDep) -> Response:
    async with session.begin():
        await session.delete(await chat.find_conversation(session, user_id, conversation_id))
    return Response(status_code=204)

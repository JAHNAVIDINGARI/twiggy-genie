"""For the operator: off switches, usage and metrics. Needs the ADMIN_KEY setting."""

import hmac
from typing import Any

from fastapi import APIRouter, Depends, Request, Response
from fastapi.security import HTTPBearer
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from pydantic import BaseModel
from sqlalchemy import text

from app.api.dependencies import SettingsDep, limit_by_address
from app.database import SessionDep
from app.errors import DomainError
from app.services import switches

bearer = HTTPBearer(auto_error=False)


async def require_admin(request: Request, settings: SettingsDep) -> None:
    if settings.admin_key is None:
        raise DomainError("NOT_FOUND", "Not found.", 404)
    header = request.headers.get("Authorization", "")
    expected = f"Bearer {settings.admin_key.get_secret_value()}"
    if not hmac.compare_digest(header.encode(), expected.encode()):
        raise DomainError("UNAUTHORIZED", "Wrong admin key.", 401)


router = APIRouter(
    tags=["admin"],
    dependencies=[Depends(bearer), Depends(limit_by_address("admin")), Depends(require_admin)],
)

USAGE = text("""
    SELECT details->'usage'->>'mode' AS mode,
           count(*) AS messages,
           round(avg((details->'usage'->>'duration_ms')::numeric)) AS average_ms,
           sum((details->'usage'->>'input_tokens')::bigint
               + (details->'usage'->>'output_tokens')::bigint) AS tokens,
           sum((details->'usage'->>'cost_usd')::numeric) AS cost_usd
    FROM messages
    WHERE role = 'assistant' AND created_at > now() - interval '24 hours'
    GROUP BY 1 ORDER BY 2 DESC
""")
ORDERS = text("""
    SELECT status, count(*) AS orders FROM orders
    WHERE created_at > now() - interval '24 hours' GROUP BY 1 ORDER BY 2 DESC
""")
STUCK = text("SELECT count(*) FROM outbox_events WHERE failed_at IS NOT NULL")


class SwitchChange(BaseModel):
    enabled: bool


async def _status(request: Request, session: SessionDep, settings: SettingsDep) -> dict[str, Any]:
    states = await switches.read_switches(session, settings)
    return {
        "switches": [
            {"name": n, "description": d, "enabled": states[n]}
            for n, d in switches.DESCRIPTIONS.items()
        ],
        "llm": {"model": request.app.state.llm.model, "status": request.app.state.llm.status},
        "last_24_hours": {
            "chat": [
                {
                    "mode": r.mode,
                    "messages": r.messages,
                    "average_ms": int(r.average_ms or 0),
                    "tokens": int(r.tokens or 0),
                    "cost_usd": round(float(r.cost_usd or 0), 4),
                }
                for r in await session.execute(USAGE)
            ],
            "orders": {r.status: r.orders for r in await session.execute(ORDERS)},
        },
        "failed_delivery_steps": await session.scalar(STUCK),
    }


@router.get("/api/admin/status")
async def status(request: Request, session: SessionDep, settings: SettingsDep) -> dict[str, Any]:
    return await _status(request, session, settings)


@router.put("/api/admin/switches/{name}")
async def change_switch(
    name: str, body: SwitchChange, request: Request, session: SessionDep, settings: SettingsDep
) -> dict[str, Any]:
    async with session.begin():
        await switches.set_switch(session, name, body.enabled)
    return await _status(request, session, settings)


@router.get("/metrics")
async def metrics() -> Response:
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)

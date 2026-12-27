"""Off switches that work at once in every running copy, because they live in the database.

A part is on only if both its setting and its switch are on.
"""

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.errors import DomainError
from app.models import Switch

DESCRIPTIONS = {
    "agent": "Chat with Genie",
    "llm": "The AI model. When off, chat offers a basic search",
    "mcp_writes": "Cart and order changes through MCP",
    "order_placement": "Placing orders, everywhere",
    "eval_token": "New evaluation tokens and guest visits",
    "simulator": "Simulated deliveries",
}


async def read_switches(session: AsyncSession, settings: Settings) -> dict[str, bool]:
    stored = {s.name: s.enabled for s in await session.scalars(select(Switch))}
    return {
        name: getattr(settings, f"{name}_enabled", True) and stored.get(name, True)
        for name in DESCRIPTIONS
    }


async def is_on(session: AsyncSession, settings: Settings, name: str) -> bool:
    if not getattr(settings, f"{name}_enabled", True):
        return False
    stored = await session.scalar(select(Switch.enabled).where(Switch.name == name))
    return stored is not False


async def require(
    session: AsyncSession, settings: Settings, name: str, code: str, message: str
) -> None:
    if not await is_on(session, settings, name):
        raise DomainError(code, message, 503)


async def set_switch(session: AsyncSession, name: str, enabled: bool) -> None:
    if name not in DESCRIPTIONS:
        raise DomainError("UNKNOWN_SWITCH", "There is no such switch.", 404)
    query = insert(Switch).values(name=name, enabled=enabled)
    await session.execute(
        query.on_conflict_do_update(index_elements=[Switch.name], set_={"enabled": enabled})
    )

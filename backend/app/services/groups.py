"""Ordering together. Everyone adds to the host's cart, and every dish must suit everyone.

Only the host can order and pay. Members see the combined restrictions, never whose they are.
"""

import secrets
from typing import Any
from uuid import UUID

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import DomainError
from app.models import Cart, Group, GroupMember, Profile
from app.services import cart, catalogue
from app.services.catalogue import get_restrictions

MAX_MEMBERS = 20
LETTERS = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"  # Without characters that look alike.


async def _change_host_cart(session: AsyncSession, host_id: UUID) -> None:
    """Make existing previews invalid. The lock also keeps this apart from a running order."""
    host_cart = await session.get_one(Cart, host_id, with_for_update=True, populate_existing=True)
    host_cart.version += 1


async def create(session: AsyncSession, user_id: UUID) -> dict[str, Any]:
    await session.get_one(Cart, user_id, with_for_update=True)  # One creation at a time.
    group = await session.scalar(select(Group).where(Group.host_id == user_id))
    if group is None:
        code = "".join(secrets.choice(LETTERS) for _ in range(8))
        group = Group(code=code, host_id=user_id)
        session.add(group)
        await session.flush()
    return await describe(session, user_id, group.code)


async def _find(session: AsyncSession, user_id: UUID, code: str) -> Group:
    """Return the group if this user belongs to it."""
    group = await session.get(Group, code.strip().upper())
    if group and group.host_id != user_id:
        if await session.get(GroupMember, (group.code, user_id)) is None:
            group = None
    if group is None:
        raise DomainError("GROUP_NOT_FOUND", "Group not found.", 404)
    return group


async def join(session: AsyncSession, user_id: UUID, code: str) -> dict[str, Any]:
    group = await session.get(Group, code.strip().upper())
    if group is None:
        raise DomainError("GROUP_NOT_FOUND", "Group not found. Check the code.", 404)
    if group.host_id != user_id:
        await _change_host_cart(session, group.host_id)
        members = select(func.count()).where(GroupMember.code == group.code)
        if await session.scalar(members) >= MAX_MEMBERS:
            raise DomainError("GROUP_FULL", "This group is full.", 409)
        query = insert(GroupMember).values(code=group.code, user_id=user_id)
        await session.execute(query.on_conflict_do_nothing())
    return await describe(session, user_id, group.code)


async def leave(session: AsyncSession, user_id: UUID, code: str) -> None:
    """Leave a group. The group ends when its host leaves."""
    group = await _find(session, user_id, code)
    await _change_host_cart(session, group.host_id)
    if group.host_id == user_id:
        await session.delete(group)
    else:
        condition = (GroupMember.code == group.code, GroupMember.user_id == user_id)
        await session.execute(delete(GroupMember).where(*condition))


async def current(session: AsyncSession, user_id: UUID) -> list[dict[str, Any]]:
    """The groups this user hosts or has joined."""
    joined = select(GroupMember.code).where(GroupMember.user_id == user_id)
    query = select(Group.code).where((Group.host_id == user_id) | Group.code.in_(joined))
    codes = (await session.scalars(query.order_by(Group.created_at.desc()).limit(10))).all()
    return [await describe(session, user_id, code) for code in codes]


async def describe(session: AsyncSession, user_id: UUID, code: str) -> dict[str, Any]:
    group = await _find(session, user_id, code)
    members = select(GroupMember.user_id).where(GroupMember.code == group.code)
    names = await session.scalars(
        select(Profile.name).where(Profile.user_id.in_(members)).order_by(Profile.created_at)
    )
    host = await session.get_one(Profile, group.host_id)
    restrictions = await get_restrictions(session, group.host_id)
    contents = await cart.view_cart(session, group.host_id)
    if group.host_id != user_id:
        contents.pop("delivery_address", None)
    return {
        "code": group.code,
        "is_host": group.host_id == user_id,
        "host": host.name or "Host",
        "members": [name or "Guest" for name in names],
        "diet": restrictions.diet,
        "allergens": sorted(restrictions.allergens),
        "cart": contents,
    }


async def search(
    session: AsyncSession, user_id: UUID, code: str, query: str | None
) -> dict[str, Any]:
    """Dishes in the host's city that suit everyone."""
    group = await _find(session, user_id, code)
    found = await catalogue.search(session, group.host_id, query=query, limit=5)
    for restaurant in found["restaurants"]:
        for dish in restaurant["dishes"]:
            del dish["reasons"]  # They can mention the host's personal tastes.
    return found


async def add_item(
    session: AsyncSession, user_id: UUID, code: str, dish_id: str, quantity: int
) -> dict[str, Any]:
    group = await _find(session, user_id, code)
    await cart.change_item(session, group.host_id, dish_id, quantity, "add")
    return await describe(session, user_id, group.code)

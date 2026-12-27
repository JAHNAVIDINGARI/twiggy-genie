"""Group orders and the meal planner."""

from typing import Annotated, Any

from fastapi import APIRouter, Query, Response
from pydantic import BaseModel, Field

from app.api.commerce import Quantity
from app.api.dependencies import UserId
from app.database import SessionDep
from app.services import groups, planner

router = APIRouter(prefix="/api")


class GroupItem(BaseModel):
    dish_id: str = Field(max_length=64)
    quantity: Quantity = 1


class PlanRequest(BaseModel):
    days: int = Field(default=5, ge=1, le=7)
    budget: float | None = Field(default=None, gt=0, le=1_000_000)
    max_spice: int | None = Field(default=None, ge=0, le=5)


@router.post("/meal-plan", tags=["planner"])
async def meal_plan(body: PlanRequest, user_id: UserId, session: SessionDep) -> dict[str, Any]:
    return await planner.plan(session, user_id, body.days, body.budget, body.max_spice)


@router.get("/groups", tags=["groups"])
async def my_groups(user_id: UserId, session: SessionDep) -> list[dict[str, Any]]:
    return await groups.current(session, user_id)


@router.post("/groups", tags=["groups"])
async def create_group(user_id: UserId, session: SessionDep) -> dict[str, Any]:
    """Start a group, or return the one this user already hosts."""
    async with session.begin():
        return await groups.create(session, user_id)


@router.get("/groups/{code}", tags=["groups"])
async def read_group(code: str, user_id: UserId, session: SessionDep) -> dict[str, Any]:
    return await groups.describe(session, user_id, code)


@router.post("/groups/{code}/join", tags=["groups"])
async def join_group(code: str, user_id: UserId, session: SessionDep) -> dict[str, Any]:
    async with session.begin():
        return await groups.join(session, user_id, code)


@router.get("/groups/{code}/dishes", tags=["groups"])
async def search_for_group(
    code: str,
    user_id: UserId,
    session: SessionDep,
    query: Annotated[str | None, Query(max_length=200)] = None,
) -> dict[str, Any]:
    return await groups.search(session, user_id, code, query)


@router.post("/groups/{code}/items", tags=["groups"])
async def add_group_item(
    code: str, body: GroupItem, user_id: UserId, session: SessionDep
) -> dict[str, Any]:
    async with session.begin():
        return await groups.add_item(session, user_id, code, body.dish_id, body.quantity)


@router.post("/groups/{code}/leave", status_code=204, tags=["groups"])
async def leave_group(code: str, user_id: UserId, session: SessionDep) -> Response:
    async with session.begin():
        await groups.leave(session, user_id, code)
    return Response(status_code=204)

"""Catalogue, cart and orders over REST. The rules live in app/services."""

import asyncio
import json
from collections.abc import AsyncIterator
from typing import Annotated, Any

from fastapi import APIRouter, Query, Request, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.api.dependencies import SettingsDep, UserId
from app.database import SessionDep
from app.services import cart, catalogue, orders

router = APIRouter(prefix="/api")

Quantity = Annotated[int, Field(ge=1, le=cart.MAX_QUANTITY)]


class SearchFilters(BaseModel):
    query: str | None = Field(default=None, max_length=200)
    city: str | None = Field(default=None, max_length=100)
    cuisine: str | None = Field(default=None, max_length=100)
    diet: str | None = Field(default=None, max_length=30)
    exclude_allergens: list[str] = Field(default=[], max_length=30)
    max_price: float | None = Field(default=None, gt=0, le=1_000_000)
    min_spice: int | None = Field(default=None, ge=0, le=5)
    max_spice: int | None = Field(default=None, ge=0, le=5)
    max_eta_minutes: int | None = Field(default=None, ge=1, le=1000)
    min_rating: float | None = Field(default=None, ge=0, le=5)
    limit: int = Field(default=10, ge=1, le=50)


class NewItem(BaseModel):
    dish_id: str = Field(max_length=64)
    quantity: Quantity = 1
    exclude_allergens: list[str] = Field(default=[], max_length=30)


class ItemQuantity(BaseModel):
    quantity: int = Field(ge=0, le=cart.MAX_QUANTITY)


class PlaceOrder(BaseModel):
    confirmation_id: str = Field(max_length=100)


@router.get("/cities", tags=["catalogue"])
async def cities(session: SessionDep) -> list[dict[str, Any]]:
    return await catalogue.list_cities(session)


@router.get("/restaurants", tags=["catalogue"])
async def restaurants(
    filters: Annotated[SearchFilters, Query()], user_id: UserId, session: SessionDep
) -> dict[str, Any]:
    return await catalogue.search(session, user_id, **filters.model_dump())


@router.get("/restaurants/{restaurant_id}/menu", tags=["catalogue"])
async def menu(restaurant_id: str, user_id: UserId, session: SessionDep) -> dict[str, Any]:
    return await catalogue.menu(session, user_id, restaurant_id)


@router.get("/cart", tags=["cart"])
async def view_cart(user_id: UserId, session: SessionDep) -> dict[str, Any]:
    return await cart.view_cart(session, user_id)


@router.post("/cart/items", tags=["cart"])
async def add_item(body: NewItem, user_id: UserId, session: SessionDep) -> dict[str, Any]:
    async with session.begin():
        return await cart.change_item(
            session, user_id, body.dish_id, body.quantity, "add", body.exclude_allergens
        )


@router.put("/cart/items/{dish_id}", tags=["cart"])
async def set_quantity(
    dish_id: str, body: ItemQuantity, user_id: UserId, session: SessionDep
) -> dict[str, Any]:
    """Set the quantity. 0 removes the dish."""
    async with session.begin():
        return await cart.change_item(session, user_id, dish_id, body.quantity, "set")


@router.delete("/cart", status_code=204, tags=["cart"])
async def clear_cart(user_id: UserId, session: SessionDep) -> Response:
    async with session.begin():
        await cart.clear_cart(session, user_id)
    return Response(status_code=204)


@router.post("/orders/preview", tags=["orders"])
async def preview(user_id: UserId, session: SessionDep, settings: SettingsDep) -> dict[str, Any]:
    async with session.begin():
        return await orders.preview(session, user_id, settings)


@router.post("/orders", tags=["orders"])
async def place(
    body: PlaceOrder, user_id: UserId, session: SessionDep, settings: SettingsDep
) -> dict[str, Any]:
    async with session.begin():
        return await orders.place(session, user_id, body.confirmation_id, settings)


@router.get("/orders", tags=["orders"])
async def list_orders(user_id: UserId, session: SessionDep) -> list[dict[str, Any]]:
    return await orders.list_orders(session, user_id)


@router.get("/orders/{order_id}", tags=["orders"])
async def track(order_id: str, user_id: UserId, session: SessionDep) -> dict[str, Any]:
    return await orders.track(session, user_id, order_id)


@router.post("/orders/{order_id}/cancel", tags=["orders"])
async def cancel(order_id: str, user_id: UserId, session: SessionDep) -> dict[str, Any]:
    async with session.begin():
        return await orders.cancel(session, user_id, order_id)


@router.get("/orders/{order_id}/events", tags=["orders"])
async def follow(request: Request, order_id: str, user_id: UserId, session: SessionDep) -> Response:
    """Send the order whenever its status changes, as server-sent events."""
    first = await orders.track(session, user_id, order_id)  # Fails with 404 before streaming.
    sessions = request.app.state.database.sessions

    async def stream() -> AsyncIterator[str]:
        current, waited = first, 0
        yield f"data: {json.dumps(current)}\n\n"
        while current["status"] not in orders.FINAL:
            await asyncio.sleep(1)
            async with sessions() as new_session:
                latest = await orders.track(new_session, user_id, order_id)
            waited += 1
            if latest["status"] != current["status"]:
                current, waited = latest, 0
                yield f"data: {json.dumps(current)}\n\n"
            elif waited % 15 == 0:
                yield ": still connected\n\n"  # Stops proxies closing a quiet connection.

    headers = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
    return StreamingResponse(stream(), media_type="text/event-stream", headers=headers)

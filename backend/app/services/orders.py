"""Previews, confirmations and orders.

An order needs a confirmation ID from a preview. The ID is secret, belongs to one user, expires,
works once, and stops working if the cart, prices, safety checks or address change.

Orders above the high-value limit need two: placing with the first returns a second ID instead
of an order, so the user can be asked again. Repeating the first ID never places the order.
"""

import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.errors import DomainError
from app.models import Confirmation, Order, OrderEvent, OrderItem, OutboxEvent
from app.services import policy, switches
from app.services.cart import CartContents, clear_cart, describe_cart, read_cart
from app.services.money import rupees
from app.telemetry import ORDERS

NEXT_STATUS = {
    "PLACED": "ACCEPTED",
    "ACCEPTED": "PREPARING",
    "PREPARING": "OUT_FOR_DELIVERY",
    "OUT_FOR_DELIVERY": "DELIVERED",
}
CANCELLABLE = ("PLACED", "ACCEPTED")
FINAL = ("DELIVERED", "CANCELLED")


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


async def _create_confirmation(
    session: AsyncSession, user_id: UUID, contents: CartContents, stage: int, settings: Settings
) -> dict[str, Any]:
    token = "cnf_" + secrets.token_urlsafe(24)
    expires_at = datetime.now(UTC) + timedelta(seconds=settings.confirmation_ttl_seconds)
    session.add(
        Confirmation(
            token_hash=_hash(token),
            user_id=user_id,
            snapshot_hash=contents.snapshot_hash,
            total_minor=contents.total_minor,
            stage=stage,
            expires_at=expires_at,
        )
    )
    await session.flush()
    return {"confirmation_id": token, "expires_at": expires_at.isoformat()}


async def preview(session: AsyncSession, user_id: UUID, settings: Settings) -> dict[str, Any]:
    contents = await read_cart(session, user_id, lock=True)
    if not contents.lines:
        raise DomainError("CART_EMPTY", "Your cart is empty.", 409)
    policy.require_allowed(contents.checks)
    confirmation = await _create_confirmation(session, user_id, contents, 1, settings)
    high_value = contents.total_minor > settings.high_value_limit_minor
    return describe_cart(contents) | {
        **confirmation,
        "requires_second_confirmation": high_value,
        "message": "Show this to the user and place the order only after they say yes."
        + (" They will be asked a second time because of the amount." if high_value else ""),
        "disclaimer": policy.DISCLAIMER,
    }


async def place(
    session: AsyncSession, user_id: UUID, confirmation_id: str, settings: Settings
) -> dict[str, Any]:
    message = "Ordering is paused. Try again later."
    await switches.require(session, settings, "order_placement", "ORDERING_DISABLED", message)
    query = (
        select(Confirmation)
        .where(Confirmation.token_hash == _hash(confirmation_id), Confirmation.user_id == user_id)
        .with_for_update()
    )
    confirmation = await session.scalar(query)
    if confirmation is None:
        message = "This confirmation is not valid. Preview the order first."
        raise DomainError("INVALID_CONFIRMATION", message, 409)
    query = select(Order).where(Order.confirmation_id == confirmation.id)
    if order := await session.scalar(query):
        # The same request again, for example after a lost response.
        return await describe_order(session, order) | {"already_placed": True}
    if confirmation.consumed_at is not None:
        message = "This confirmation was already used. Use the newer one or preview again."
        raise DomainError("CONFIRMATION_USED", message, 409)
    if confirmation.expires_at <= datetime.now(UTC):
        message = "This preview has expired. Preview the order again."
        raise DomainError("CONFIRMATION_EXPIRED", message, 409)

    contents = await read_cart(session, user_id, lock=True)
    if contents.lines:
        policy.require_allowed(contents.checks)
    if not contents.lines or contents.snapshot_hash != confirmation.snapshot_hash:
        message = "The cart, a price or your profile changed. Preview the order again."
        raise DomainError("CONFIRMATION_STALE", message, 409)

    confirmation.consumed_at = datetime.now(UTC)
    if contents.total_minor > settings.high_value_limit_minor and confirmation.stage == 1:
        ORDERS.labels("asked_again").inc()
        second = await _create_confirmation(session, user_id, contents, 2, settings)
        limit = rupees(settings.high_value_limit_minor)
        return {
            "status": "SECOND_CONFIRMATION_REQUIRED",
            "order_id": None,
            "total": rupees(contents.total_minor),
            **second,
            "message": f"Not placed yet. The total is ₹{rupees(contents.total_minor)}, above "
            f"₹{limit}. Ask the user again, then place the order with this new confirmation_id.",
        }

    restaurant = contents.lines[0][0].restaurant
    order = Order(
        user_id=user_id,
        confirmation_id=confirmation.id,
        restaurant_id=restaurant.id,
        restaurant_name=restaurant.name,
        status="PLACED",
        total_minor=contents.total_minor,
        currency_code=contents.lines[0][0].dish.currency_code,
        eta_minutes=contents.eta_minutes,
        delivery_address=contents.address,
        safety_checks=[check.as_dict() for check in contents.checks],
    )
    session.add(order)
    await session.flush()
    session.add_all(
        OrderItem(
            order_id=order.id,
            dish_id=listing.dish.id,
            dish_ref=listing.dish.external_id,
            name=listing.dish.name,
            quantity=quantity,
            unit_price_minor=listing.dish.price_minor,
        )
        for listing, quantity in contents.lines
    )
    session.add(OrderEvent(order_id=order.id, status="PLACED"))
    schedule_next_step(session, order, settings)
    await clear_cart(session, user_id)
    ORDERS.labels("placed").inc()
    await session.refresh(order)
    return await describe_order(session, order) | {"already_placed": False}


def schedule_next_step(session: AsyncSession, order: Order, settings: Settings) -> None:
    session.add(
        OutboxEvent(
            order_id=order.id,
            event_type="advance_order",
            payload={"from": order.status, "to": NEXT_STATUS[order.status]},
            run_at=datetime.now(UTC) + timedelta(seconds=settings.simulator_step_seconds),
        )
    )


async def _get(
    session: AsyncSession, user_id: UUID, order_id: str | None, lock: bool = False
) -> Order:
    query = select(Order).where(Order.user_id == user_id)
    if order_id:
        try:
            query = query.where(Order.id == UUID(order_id.strip()))
        except ValueError:
            raise DomainError("ORDER_NOT_FOUND", "Order not found.", 404) from None
    query = query.order_by(Order.created_at.desc()).limit(1)
    if lock:
        query = query.with_for_update()
    order = await session.scalar(query.execution_options(populate_existing=True))
    if order is None:  # Also the answer for another user's order.
        raise DomainError("ORDER_NOT_FOUND", "Order not found.", 404)
    return order


async def describe_order(session: AsyncSession, order: Order) -> dict[str, Any]:
    items = await session.scalars(select(OrderItem).where(OrderItem.order_id == order.id))
    events = await session.scalars(
        select(OrderEvent).where(OrderEvent.order_id == order.id).order_by(OrderEvent.id)
    )
    return {
        "order_id": str(order.id),
        "status": order.status,
        "restaurant_name": order.restaurant_name,
        "items": [
            {
                "dish_id": item.dish_ref,
                "name": item.name,
                "quantity": item.quantity,
                "unit_price": rupees(item.unit_price_minor),
            }
            for item in items
        ],
        "total": rupees(order.total_minor),
        "currency": order.currency_code,
        "eta_minutes": order.eta_minutes,
        "delivery_address": order.delivery_address,
        "placed_at": order.created_at.isoformat(),
        "can_cancel": order.status in CANCELLABLE,
        "history": [{"status": e.status, "at": e.created_at.isoformat()} for e in events],
        "safety_checks": order.safety_checks,
        "is_simulated": True,
    }


async def track(session: AsyncSession, user_id: UUID, order_id: str | None) -> dict[str, Any]:
    """Describe one order, or the latest if no ID is given."""
    return await describe_order(session, await _get(session, user_id, order_id))


async def list_orders(session: AsyncSession, user_id: UUID) -> list[dict[str, Any]]:
    query = select(Order).where(Order.user_id == user_id).order_by(Order.created_at.desc())
    return [
        await describe_order(session, o) for o in (await session.scalars(query.limit(50))).all()
    ]


async def cancel(session: AsyncSession, user_id: UUID, order_id: str) -> dict[str, Any]:
    order = await _get(session, user_id, order_id, lock=True)
    if order.status == "CANCELLED":
        return await describe_order(session, order)
    if order.status not in CANCELLABLE:
        message = f"It is too late to cancel. The order is {order.status}."
        raise DomainError("CANNOT_CANCEL", message, 409)
    order.status = "CANCELLED"
    session.add(OrderEvent(order_id=order.id, status="CANCELLED"))
    await session.flush()
    return await describe_order(session, order)

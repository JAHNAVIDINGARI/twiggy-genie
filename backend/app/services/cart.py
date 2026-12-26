"""The user's cart. Prices and safety are worked out again every time it is read."""

import hashlib
import json
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any, Literal
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import DomainError
from app.models import Cart, CartItem, City, Dish, Profile
from app.services import policy
from app.services.catalogue import (
    Listing,
    estimate_minutes,
    find_dish,
    get_location,
    get_restrictions,
    load_listings,
)
from app.services.money import rupees
from app.services.policy import Check, Restrictions

MAX_QUANTITY = 50


@dataclass(frozen=True)
class CartContents:
    cart: Cart
    lines: list[tuple[Listing, int]]
    total_minor: int
    eta_minutes: int
    address: str
    checks: list[Check]

    @property
    def snapshot_hash(self) -> str:
        """Changes whenever anything the user agreed to, or that affects safety, changes."""
        content = {
            "items": [
                [str(x.dish.id), n, x.dish.price_minor, x.dish.catalogue_version]
                for x, n in self.lines
            ],
            "restaurant_version": self.lines[0][0].restaurant.catalogue_version,
            "cart_version": self.cart.version,
            "address": self.address,
            "checks": [[c.rule, c.status, c.reason_code] for c in self.checks],
            "policy": policy.POLICY_VERSION,
        }
        return hashlib.sha256(json.dumps(content, sort_keys=True).encode()).hexdigest()


def _combine(rule: str, results: list[Check]) -> Check:
    """One result for the whole cart: the first problem, or a pass."""
    found = policy.problems(results)
    return found[0] if found else results[0]


def check_cart(
    lines: list[tuple[Listing, int]], restrictions: Restrictions, total: int, budget: int | None
) -> list[Check]:
    facts = [listing.facts for listing, _ in lines]
    checks = [
        _combine("diet", [policy.check_diet(f, restrictions.diet) for f in facts]),
        _combine("allergens", [policy.check_allergens(f, restrictions) for f in facts]),
        _combine("availability", [policy.check_availability(f) for f in facts]),
    ]
    if budget is not None:
        if total <= budget:
            text = f"₹{rupees(total)} is within your ₹{rupees(budget)} budget."
            checks.append(Check("budget", "passed", "WITHIN_BUDGET", text))
        else:
            text = f"₹{rupees(total)} is above your ₹{rupees(budget)} budget."
            checks.append(Check("budget", "requires_confirmation", "OVER_BUDGET", text))
    return checks


async def read_cart(session: AsyncSession, user_id: UUID, lock: bool = False) -> CartContents:
    cart = await session.get_one(Cart, user_id, with_for_update=lock, populate_existing=True)
    query = select(CartItem).where(CartItem.user_id == user_id).order_by(CartItem.created_at)
    items = (await session.scalars(query.execution_options(populate_existing=True))).all()
    if not items:
        return CartContents(cart, [], 0, 0, "", [])
    condition = Dish.id.in_([item.dish_id for item in items])
    listings = {x.dish.id: x for x in await load_listings(session, condition, lock=lock)}
    lines = [(listings[item.dish_id], item.quantity) for item in items]
    total = sum(listing.dish.price_minor * quantity for listing, quantity in lines)
    # Locked so that an allergy cannot be added while the order is being placed.
    lock_profile = {"read": True} if lock else None
    profile = await session.get_one(
        Profile, user_id, with_for_update=lock_profile, populate_existing=True
    )
    city = await session.get_one(City, lines[0][0].restaurant.city_id)
    location = await get_location(session, user_id, city)
    restrictions = await get_restrictions(session, user_id)
    has_address = profile.address and profile.city_id == city.id
    return CartContents(
        cart=cart,
        lines=lines,
        total_minor=total,
        eta_minutes=max(estimate_minutes(location, listing) for listing, _ in lines),
        address=f"{profile.address}, {city.name}" if has_address else f"{city.name} city centre",
        checks=check_cart(lines, restrictions, total, profile.budget_minor),
    )


def describe_cart(contents: CartContents) -> dict[str, Any]:
    if not contents.lines:
        return {"items": [], "total": 0, "restaurant": None, "message": "Your cart is empty."}
    restaurant = contents.lines[0][0].restaurant
    return {
        "restaurant": {"restaurant_id": restaurant.external_id, "name": restaurant.name},
        "items": [
            {
                "dish_id": listing.dish.external_id,
                "name": listing.dish.name,
                "quantity": quantity,
                "unit_price": rupees(listing.dish.price_minor),
                "line_total": rupees(listing.dish.price_minor * quantity),
            }
            for listing, quantity in contents.lines
        ],
        "total": rupees(contents.total_minor),
        "currency": contents.lines[0][0].dish.currency_code,
        "eta_minutes": contents.eta_minutes,
        "delivery_address": contents.address,
        "extra_allergens": contents.cart.extra_allergens,
        "safety_checks": [check.as_dict() for check in contents.checks],
    }


async def change_item(
    session: AsyncSession,
    user_id: UUID,
    dish_ref: str,
    quantity: int,
    mode: Literal["add", "set"] = "add",
    exclude_allergens: Iterable[str] = (),
) -> dict[str, Any]:
    """Add to a dish's quantity, or set it. Setting it to 0 removes the dish."""
    if not (0 if mode == "set" else 1) <= quantity <= MAX_QUANTITY:
        message = f"Quantity must be between 1 and {MAX_QUANTITY}."
        raise DomainError("INVALID_QUANTITY", message)
    cart = await session.get_one(Cart, user_id, with_for_update=True, populate_existing=True)
    dish = await find_dish(session, dish_ref)
    item = await session.get(CartItem, (user_id, dish.id), populate_existing=True)

    if quantity == 0:
        if item is None:
            raise DomainError("NOT_IN_CART", f"{dish.name} is not in your cart.", 404)
        await session.delete(item)
        await session.flush()
        remaining = select(CartItem.dish_id).where(CartItem.user_id == user_id).limit(1)
        if await session.scalar(remaining) is None:
            cart.restaurant_id = None
        cart.version += 1
        await session.flush()
        return describe_cart(await read_cart(session, user_id))

    extra = policy.normalize_allergens(exclude_allergens)
    cart.extra_allergens = sorted({*cart.extra_allergens, *extra})
    await session.flush()
    listing = (await load_listings(session, Dish.id == dish.id))[0]
    restrictions = await get_restrictions(session, user_id)
    policy.require_allowed(policy.check_dish(listing.facts, restrictions))
    if cart.restaurant_id not in (None, dish.restaurant_id):
        message = "Your cart has dishes from another restaurant. Clear it first to switch."
        raise DomainError("DIFFERENT_RESTAURANT", message, 409)

    new_quantity = quantity + (item.quantity if item and mode == "add" else 0)
    if new_quantity > MAX_QUANTITY:
        raise DomainError("INVALID_QUANTITY", f"The limit is {MAX_QUANTITY} of one dish.")
    if item:
        item.quantity = new_quantity
    else:
        session.add(CartItem(user_id=user_id, dish_id=dish.id, quantity=new_quantity))
    cart.restaurant_id = dish.restaurant_id
    cart.version += 1
    await session.flush()
    return describe_cart(await read_cart(session, user_id))


async def clear_cart(session: AsyncSession, user_id: UUID) -> None:
    cart = await session.get_one(Cart, user_id, with_for_update=True, populate_existing=True)
    await session.execute(delete(CartItem).where(CartItem.user_id == user_id))
    cart.restaurant_id = None
    cart.extra_allergens = []
    cart.version += 1
    await session.flush()


async def view_cart(session: AsyncSession, user_id: UUID) -> dict[str, Any]:
    return describe_cart(await read_cart(session, user_id))

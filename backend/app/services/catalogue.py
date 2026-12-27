"""Searching restaurants and dishes for one user."""

import math
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from sqlalchemy import ColumnElement, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import DomainError
from app.models import (
    Allergen,
    Cart,
    City,
    Dish,
    DishAllergen,
    Group,
    GroupMember,
    Profile,
    Restaurant,
)
from app.services.money import rupees, to_minor
from app.services.policy import (
    DISCLAIMER,
    Check,
    DishFacts,
    Restrictions,
    check_allergens,
    check_diet,
    check_dish,
    normalize_allergens,
    normalize_diet,
    problems,
    strictest_diet,
)
from app.services.users import find_city

# Assumption: average city delivery speed, measured in a straight line.
TRAVEL_SPEED_KMH = 25
IGNORED_WORDS = {"a", "an", "and", "food", "dish", "dishes", "for", "of", "some", "the", "with"}


@dataclass(frozen=True)
class Listing:
    """A dish with its restaurant, as read from the database."""

    dish: Dish
    restaurant: Restaurant
    allergens: frozenset[str]

    @property
    def facts(self) -> DishFacts:
        return DishFacts(
            name=self.dish.name,
            dietary_class=self.dish.dietary_class,
            is_jain_friendly=self.dish.is_jain_friendly,
            allergens=self.allergens,
            allergen_info_complete=self.dish.allergen_info_complete,
            is_orderable=self.dish.is_active and self.dish.is_available,
            restaurant_is_open=self.restaurant.is_active and self.restaurant.is_open,
        )


@dataclass(frozen=True)
class Location:
    latitude: float
    longitude: float
    # True when the user has no exact location and the city centre is used.
    is_city_centre: bool


async def load_listings(
    session: AsyncSession, *conditions: ColumnElement[bool], lock: bool = False
) -> list[Listing]:
    codes = (
        select(func.array_agg(Allergen.code))
        .join(DishAllergen, DishAllergen.allergen_id == Allergen.id)
        .where(DishAllergen.dish_id == Dish.id)
        .correlate(Dish)
        .scalar_subquery()
    )
    query = (
        select(Dish, Restaurant, codes)
        .join(Restaurant, Dish.restaurant_id == Restaurant.id)
        .where(*conditions)
        .order_by(Dish.external_id)
        .execution_options(populate_existing=True)
    )
    if lock:  # Prices and availability cannot change until this transaction ends.
        query = query.with_for_update(read=True, of=[Dish, Restaurant])
    return [Listing(d, r, frozenset(c or ())) for d, r, c in await session.execute(query)]


async def get_restrictions(
    session: AsyncSession, user_id: UUID, extra_allergens: Iterable[str] = ()
) -> Restrictions:
    """Combine the profile, the cart and this request. Restrictions only ever add up."""
    profile = await session.get_one(Profile, user_id)
    cart = await session.get_one(Cart, user_id)
    tracked = await session.scalars(select(Allergen.code))
    # In a group, the host's cart must suit every member.
    query = (
        select(Profile)
        .join(GroupMember, GroupMember.user_id == Profile.user_id)
        .join(Group, Group.code == GroupMember.code)
        .where(Group.host_id == user_id)
        .execution_options(populate_existing=True)
    )
    members = (await session.scalars(query)).all()
    return Restrictions(
        diet=strictest_diet([profile.diet, *(m.diet for m in members)]),
        allergens=frozenset(
            [
                *profile.allergens,
                *(a for m in members for a in m.allergens),
                *cart.extra_allergens,
                *normalize_allergens(extra_allergens),
            ]
        ),
        tracked_allergens=frozenset(tracked),
    )


async def get_location(session: AsyncSession, user_id: UUID, city: City) -> Location:
    profile = await session.get_one(Profile, user_id)
    if (
        profile.latitude is not None
        and profile.longitude is not None
        and profile.city_id == city.id
    ):
        return Location(float(profile.latitude), float(profile.longitude), False)
    return Location(float(city.latitude), float(city.longitude), True)


def distance_km(location: Location, restaurant: Restaurant) -> float:
    """Straight-line distance over the Earth's surface (haversine formula)."""
    lat1, lat2 = math.radians(location.latitude), math.radians(float(restaurant.latitude))
    d_lat = lat2 - lat1
    d_lng = math.radians(float(restaurant.longitude) - location.longitude)
    a = math.sin(d_lat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(d_lng / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(a))


def estimate_minutes(location: Location, listing: Listing) -> int:
    travel = distance_km(location, listing.restaurant) / TRAVEL_SPEED_KMH * 60
    return math.ceil(listing.dish.preparation_minutes + travel)


async def find_restaurant(session: AsyncSession, reference: str) -> Restaurant:
    """Find by original ID, such as R001, or by internal UUID."""
    query = select(Restaurant).where(Restaurant.is_active)
    return await _find(session, query, Restaurant, reference, "RESTAURANT_NOT_FOUND")


async def find_dish(session: AsyncSession, reference: str) -> Dish:
    query = select(Dish).where(Dish.is_active)
    return await _find(session, query, Dish, reference, "DISH_NOT_FOUND")


async def _find(session: AsyncSession, query: Any, model: Any, reference: str, code: str) -> Any:
    reference = reference.strip()
    try:
        condition = model.id == UUID(reference)
    except ValueError:
        condition = model.external_id == reference.upper()
    rows = (await session.scalars(query.where(condition).limit(2))).all()
    if not rows:
        raise DomainError(code, f"Nothing found with ID {reference[:64]!r}.", 404)
    if len(rows) > 1:  # Two sources use the same original ID.
        raise DomainError("AMBIGUOUS_ID", "Several entries share this ID. Use the UUID.", 409)
    return rows[0]


def describe_dish(listing: Listing, minutes: int | None = None) -> dict[str, Any]:
    dish = listing.dish
    details = {
        "dish_id": dish.external_id,
        "name": dish.name,
        "restaurant_id": listing.restaurant.external_id,
        "restaurant_name": listing.restaurant.name,
        "veg_type": dish.dietary_class,
        "jain_friendly": dish.is_jain_friendly,
        "spice_level": dish.spice_level,
        "allergens": sorted(listing.allergens),
        "allergen_info_complete": dish.allergen_info_complete,
        "price": rupees(dish.price_minor),
        "rating": float(dish.rating) if dish.rating is not None else None,
        "is_available": dish.is_available,
    }
    if minutes is not None:
        details["eta_minutes"] = minutes
    return details


def describe_restaurant(restaurant: Restaurant, city: City) -> dict[str, Any]:
    # The description is left out: it is untrusted text that may target AI assistants.
    return {
        "restaurant_id": restaurant.external_id,
        "name": restaurant.name,
        "city": city.name,
        "cuisine": restaurant.cuisine,
        "rating": float(restaurant.rating) if restaurant.rating is not None else None,
        "price_band": restaurant.price_band,
        "open_hours": restaurant.operating_hours_raw,
        "is_open": restaurant.is_open,
    }


def _words(value: str) -> set[str]:
    cleaned = "".join(c if c.isalnum() else " " for c in value.lower())
    words = (w for w in cleaned.split() if w not in IGNORED_WORDS)
    return {w[:-1] if len(w) > 3 and w.endswith("s") else w for w in words}


def _matches(listing: Listing, wanted: set[str]) -> bool:
    r = listing.restaurant
    return wanted <= _words(f"{listing.dish.name} {r.cuisine} {r.name}")


async def search(
    session: AsyncSession,
    user_id: UUID,
    *,
    query: str | None = None,
    city: str | None = None,
    cuisine: str | None = None,
    diet: str | None = None,
    exclude_allergens: Iterable[str] = (),
    max_price: float | None = None,
    min_spice: int | None = None,
    max_spice: int | None = None,
    max_eta_minutes: int | None = None,
    min_rating: float | None = None,
    limit: int = 5,
) -> dict[str, Any]:
    """Find open restaurants with dishes that are safe for this user."""
    profile = await session.get_one(Profile, user_id)
    if city:
        place = await find_city(session, city)
    elif profile.city_id:
        place = await session.get_one(City, profile.city_id)
    else:
        raise DomainError("CITY_REQUIRED", "Which city should we deliver to?")
    restrictions = await get_restrictions(session, user_id, exclude_allergens)
    extra_diet = normalize_diet(diet) if diet else None
    price_limit = to_minor(max_price) if max_price is not None else None
    location = await get_location(session, user_id, place)
    listings = await load_listings(session, Restaurant.city_id == place.id, Restaurant.is_active)

    excluded: Counter[str] = Counter()
    safe: list[tuple[Listing, int, list[Check]]] = []
    wanted = _words(query or "")
    if cuisine and not any(
        _words(cuisine) <= _words(listing.restaurant.cuisine) for listing in listings
    ):
        # Models sometimes put a restaurant's name here, so look for it everywhere.
        wanted |= _words(cuisine)
        cuisine = None
    unsafe_matches: list[Check] = []
    for listing in listings:
        checks = check_dish(listing.facts, restrictions)
        if extra_diet:  # A narrower diet for this request, on top of the profile.
            checks.append(check_diet(listing.facts, extra_diet))
        if found := problems(checks):
            excluded[found[0].reason_code] += 1
            if wanted and _matches(listing, wanted):
                unsafe_matches.append(found[0])
        else:
            safe.append((listing, estimate_minutes(location, listing), checks))

    def suits(listing: Listing, minutes: int, use_query: bool) -> bool:
        dish, restaurant = listing.dish, listing.restaurant
        return not (
            (use_query and wanted and not _matches(listing, wanted))
            or (use_query and cuisine and not _words(cuisine) <= _words(restaurant.cuisine))
            or (price_limit is not None and dish.price_minor > price_limit)
            or (min_spice is not None and dish.spice_level < min_spice)
            or (max_spice is not None and dish.spice_level > max_spice)
            or (max_eta_minutes is not None and minutes > max_eta_minutes)
            or (min_rating is not None and (dish.rating is None or dish.rating < min_rating))
        )

    matches = [m for m in safe if suits(m[0], m[1], True)]
    is_alternative = not matches and bool(wanted or cuisine)
    if is_alternative:  # Offer other food, still within every safety rule and limit.
        matches = [m for m in safe if suits(m[0], m[1], False)]

    likes, dislikes = set(profile.liked_dishes), set(profile.disliked_dishes)

    def score(match: tuple[Listing, int, list[Check]]) -> tuple[float, str]:
        listing, minutes, _ = match
        dish = listing.dish
        points = float(dish.rating or 3) * 2 + float(listing.restaurant.rating or 3)
        points -= minutes / 15 + dish.price_minor / 50_000
        points += 1.5 * (listing.restaurant.cuisine in profile.preferred_cuisines)
        points += 2 * (dish.name in likes) - 3 * (dish.name in dislikes)
        if profile.preferred_spice and min_spice is None and max_spice is None:
            points -= 0.5 * abs(dish.spice_level - profile.preferred_spice)
        return -points, dish.external_id

    def reasons(listing: Listing, minutes: int, checks: list[Check]) -> list[str]:
        found = [c.message for c in checks if c.reason_code in ("DIET_OK", "NO_LISTED_ALLERGEN")]
        if price_limit is not None:
            found.append(f"₹{rupees(listing.dish.price_minor)} is within ₹{rupees(price_limit)}.")
        if max_eta_minutes is not None:
            found.append(f"Estimated {minutes} minutes, within {max_eta_minutes}.")
        if min_spice is not None:
            found.append(f"Spice level {listing.dish.spice_level} of 5.")
        if listing.restaurant.cuisine in profile.preferred_cuisines:
            found.append(f"You like {listing.restaurant.cuisine} food.")
        if listing.dish.name in likes:
            found.append("One of your favourites.")
        return list(dict.fromkeys(found))

    results: dict[UUID, dict[str, Any]] = {}
    for listing, minutes, checks in sorted(matches, key=score):
        restaurant = listing.restaurant
        if restaurant.id not in results:
            if len(results) == limit:
                continue
            results[restaurant.id] = describe_restaurant(restaurant, place) | {"dishes": []}
        dishes = results[restaurant.id]["dishes"]
        if len(dishes) < 3:
            why = reasons(listing, minutes, checks)
            dishes.append(describe_dish(listing, minutes) | {"reasons": why})

    message = None
    if is_alternative:
        why = unsafe_matches[0].message if unsafe_matches else "Nothing matches that request."
        message = f"{why} These alternatives fit your restrictions." if results else why
    elif not results:
        message = "Nothing fits all of these limits. Try a higher price or a longer delivery time."
    return {
        "city": place.name,
        "restaurants": list(results.values()),
        "matching_dish_count": 0 if is_alternative else len(matches),
        "is_alternative": is_alternative and bool(results),
        "message": message,
        "excluded_counts": dict(excluded),
        "applied": {
            "diet": restrictions.diet,
            "also_diet": extra_diet,
            "allergens": sorted(restrictions.allergens),
        },
        "eta_note": "Estimated from preparation time and distance"
        + (" to the city centre." if location.is_city_centre else "."),
        "disclaimer": DISCLAIMER if restrictions.allergens else None,
    }


async def menu(session: AsyncSession, user_id: UUID, restaurant_ref: str) -> dict[str, Any]:
    restaurant = await find_restaurant(session, restaurant_ref)
    city = await session.get_one(City, restaurant.city_id)
    location = await get_location(session, user_id, city)
    restrictions = await get_restrictions(session, user_id)
    suitable, unsuitable = [], []
    for listing in await load_listings(
        session, Dish.restaurant_id == restaurant.id, Dish.is_active
    ):
        facts = listing.facts
        checks = [check_diet(facts, restrictions.diet), check_allergens(facts, restrictions)]
        details = describe_dish(listing, estimate_minutes(location, listing))
        if found := problems(checks):
            reason = {"reason_code": found[0].reason_code, "reason": found[0].message}
            unsuitable.append({k: details[k] for k in ("dish_id", "name", "price")} | reason)
        else:
            suitable.append(details)
    return {
        "restaurant": describe_restaurant(restaurant, city),
        "dishes": suitable,
        "unsuitable_dishes": unsuitable,
        "applied": {"diet": restrictions.diet, "allergens": sorted(restrictions.allergens)},
        "message": None if restaurant.is_open else "This restaurant is closed and takes no orders.",
        "disclaimer": DISCLAIMER if restrictions.allergens else None,
    }


async def list_cities(session: AsyncSession) -> list[dict[str, Any]]:
    cities = await session.scalars(select(City).where(City.is_active).order_by(City.name))
    return [{"name": c.name, "state": c.state, "timezone": c.timezone} for c in cities]

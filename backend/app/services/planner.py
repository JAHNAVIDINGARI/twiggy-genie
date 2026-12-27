"""Plans one meal a day from dishes that already passed every safety rule."""

from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.services import catalogue


async def plan(
    session: AsyncSession, user_id: UUID, days: int, budget: float | None, max_spice: int | None
) -> dict[str, Any]:
    """Pick the best ranked dish for each day, avoiding repeats where possible.

    The budget is for the whole plan, so each meal may cost an equal share of it.
    """
    found = await catalogue.search(
        session,
        user_id,
        max_price=round(budget / days, 2) if budget else None,
        max_spice=max_spice,
        limit=50,
    )
    choices = [
        dish | {"cuisine": restaurant["cuisine"]}
        for restaurant in found["restaurants"]
        for dish in restaurant["dishes"]
    ]
    meals: list[dict[str, Any]] = []
    for day in range(1, days + 1):

        def repeats(dish: dict[str, Any]) -> tuple[int, int]:
            same_name = sum(m["name"].split(" (")[0] == dish["name"].split(" (")[0] for m in meals)
            return same_name, sum(m["cuisine"] == dish["cuisine"] for m in meals)

        if not choices:
            break
        # min() keeps the first of equals, and choices are already ranked.
        best = min(choices, key=repeats)
        choices.remove(best)
        meals.append(best | {"day": day})
    message = None
    if len(meals) < days:
        message = "Not enough dishes fit. Try a higher budget or fewer days."
    return {
        "meals": meals,
        "total": round(sum(m["price"] for m in meals), 2),
        "budget": budget,
        "message": message,
        "note": "Prices are for today and can change. Nothing is ordered until you confirm.",
        "disclaimer": found["disclaimer"],
    }

"""Deterministic safety rules. No AI, no database, no side effects.

Every way of ordering food goes through these functions. If required information is missing,
the answer is "unknown", which is never treated as allowed.
"""

from collections.abc import Iterable
from dataclasses import asdict, dataclass
from typing import Any, Literal

from app.errors import DomainError

POLICY_VERSION = "1"

DIETS = ("veg", "jain", "eggetarian", "nonveg")
ALLOWED_CLASSES = {
    "veg": {"veg"},
    "jain": {"veg"},
    "eggetarian": {"veg", "egg"},
    "nonveg": {"veg", "egg", "nonveg"},
}
DIET_NAMES = {
    "vegetarian": "veg",
    "pure_veg": "veg",
    "egg": "eggetarian",
    "eggitarian": "eggetarian",
    "non_veg": "nonveg",
    "non_vegetarian": "nonveg",
    "nonvegetarian": "nonveg",
}
# Everyday words mapped to catalogue codes. "nuts" is ambiguous, so it covers both kinds.
ALLERGEN_NAMES = {
    "peanuts": {"peanut"},
    "groundnut": {"peanut"},
    "groundnuts": {"peanut"},
    "moongphali": {"peanut"},
    "nut": {"peanut", "tree_nut"},
    "nuts": {"peanut", "tree_nut"},
    "tree_nuts": {"tree_nut"},
    "treenut": {"tree_nut"},
    "cashew": {"tree_nut"},
    "cashews": {"tree_nut"},
    "almond": {"tree_nut"},
    "almonds": {"tree_nut"},
    "walnut": {"tree_nut"},
    "pistachio": {"tree_nut"},
    "milk": {"dairy"},
    "lactose": {"dairy"},
    "cheese": {"dairy"},
    "paneer": {"dairy"},
    "eggs": {"egg"},
    "wheat": {"gluten"},
    "maida": {"gluten"},
    "soya": {"soy"},
    "soybean": {"soy"},
    "prawn": {"shellfish"},
    "prawns": {"shellfish"},
    "shrimp": {"shellfish"},
    "crab": {"shellfish"},
    "lobster": {"shellfish"},
}
DISCLAIMER = (
    "Based on allergens listed by the restaurant. This cannot rule out traces or "
    "cross-contamination. If your allergy is severe, check with the restaurant."
)


def _key(value: str) -> str:
    return "_".join(value.strip().lower().replace("-", " ").replace("_", " ").split())


# Each diet allows everything the ones before it allow.
STRICTEST_FIRST = ("jain", "veg", "eggetarian", "nonveg")


def strictest_diet(diets: Iterable[str]) -> str:
    return min(diets, key=STRICTEST_FIRST.index)


def normalize_diet(value: str) -> str:
    key = _key(value)
    diet = DIET_NAMES.get(key, key)
    if diet not in DIETS:
        raise DomainError("INVALID_DIET", f"Diet must be one of: {', '.join(DIETS)}.")
    return diet


def normalize_allergens(values: Iterable[str]) -> list[str]:
    """Convert to catalogue codes. Unknown words are kept, so they block instead of vanishing."""
    codes: set[str] = set()
    for value in values:
        key = _key(value)
        if key and key not in ("none", "no", "nil"):
            codes |= ALLERGEN_NAMES.get(key, {key[:50]})
    return sorted(codes)


@dataclass(frozen=True)
class Restrictions:
    diet: str
    allergens: frozenset[str]
    # Allergens the catalogue records. Any other cannot be checked.
    tracked_allergens: frozenset[str]


@dataclass(frozen=True)
class DishFacts:
    name: str
    dietary_class: str
    is_jain_friendly: bool
    allergens: frozenset[str]
    allergen_info_complete: bool
    is_orderable: bool
    restaurant_is_open: bool


@dataclass(frozen=True)
class Check:
    rule: str
    status: Literal["passed", "blocked", "unknown", "requires_confirmation"]
    reason_code: str
    message: str

    def as_dict(self) -> dict[str, Any]:
        return asdict(self) | {"policy_version": POLICY_VERSION}


def check_diet(dish: DishFacts, diet: str) -> Check:
    if dish.dietary_class not in ALLOWED_CLASSES[diet]:
        message = f"{dish.name} is {dish.dietary_class}, which does not fit a {diet} diet."
        return Check("diet", "blocked", "DIET_CONFLICT", message)
    if diet == "jain" and not dish.is_jain_friendly:
        message = f"{dish.name} is not marked as Jain-friendly."
        return Check("diet", "blocked", "NOT_JAIN_FRIENDLY", message)
    return Check("diet", "passed", "DIET_OK", f"Fits a {diet} diet.")


def check_allergens(dish: DishFacts, restrictions: Restrictions) -> Check:
    wanted = restrictions.allergens
    if not wanted:
        return Check("allergens", "passed", "NO_ALLERGIES", "You have no allergies recorded.")
    if conflict := sorted(wanted & dish.allergens):
        message = f"{dish.name} contains {', '.join(conflict)}."
        return Check("allergens", "blocked", "ALLERGEN_CONFLICT", message)
    if untracked := sorted(wanted - restrictions.tracked_allergens):
        message = f"The menu data does not record {', '.join(untracked)}, so this is not verified."
        return Check("allergens", "unknown", "ALLERGEN_NOT_TRACKED", message)
    if not dish.allergen_info_complete:
        message = f"Allergen information for {dish.name} is incomplete."
        return Check("allergens", "unknown", "ALLERGEN_INFO_MISSING", message)
    return Check(
        "allergens", "passed", "NO_LISTED_ALLERGEN", f"No listed {', '.join(sorted(wanted))}."
    )


def check_availability(dish: DishFacts) -> Check:
    if not dish.restaurant_is_open:
        return Check("availability", "blocked", "RESTAURANT_CLOSED", "The restaurant is closed.")
    if not dish.is_orderable:
        message = f"{dish.name} is not available."
        return Check("availability", "blocked", "DISH_UNAVAILABLE", message)
    return Check("availability", "passed", "AVAILABLE", "The restaurant is open.")


def check_dish(dish: DishFacts, restrictions: Restrictions) -> list[Check]:
    return [
        check_diet(dish, restrictions.diet),
        check_allergens(dish, restrictions),
        check_availability(dish),
    ]


def problems(checks: Iterable[Check]) -> list[Check]:
    return [check for check in checks if check.status in ("blocked", "unknown")]


def require_allowed(checks: Iterable[Check]) -> None:
    if found := problems(checks):
        raise DomainError(found[0].reason_code, found[0].message, status_code=409)

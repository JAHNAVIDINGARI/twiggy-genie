"""What each MCP tool returns. Clients read these as output schemas, and results are checked
against them. A refusal is marked as an error, with {"error": {"code", "message"}} as text only."""

from typing import Literal

from pydantic import BaseModel, Field

DietClass = Literal["veg", "egg", "nonveg"]
Status = Literal["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED", "CANCELLED"]


class SafetyCheck(BaseModel):
    rule: str
    status: Literal["passed", "blocked", "unknown", "requires_confirmation"]
    reason_code: str
    message: str
    policy_version: str


class DishDetails(BaseModel):
    dish_id: str
    name: str
    restaurant_id: str
    restaurant_name: str
    veg_type: DietClass
    jain_friendly: bool | None
    spice_level: int
    allergens: list[str] = Field(description="Allergens the restaurant lists")
    allergen_info_complete: bool
    price: float = Field(description="Rupees")
    rating: float | None
    is_available: bool
    eta_minutes: int = Field(description="Preparation time plus travel")


class FoundDish(DishDetails):
    reasons: list[str] = Field(description="Why this dish fits the request")


class RestaurantDetails(BaseModel):
    restaurant_id: str
    name: str
    city: str
    cuisine: str
    rating: float | None
    price_band: int | None
    open_hours: str | None
    is_open: bool


class FoundRestaurant(RestaurantDetails):
    dishes: list[FoundDish]


class AppliedRules(BaseModel):
    diet: str
    also_diet: str | None = Field(default=None, description="Stricter diet for this search only")
    allergens: list[str]


class SearchOutput(BaseModel):
    city: str
    restaurants: list[FoundRestaurant]
    matching_dish_count: int
    is_alternative: bool = Field(description="True if nothing matched and these are other dishes")
    message: str | None
    excluded_counts: dict[str, int] = Field(description="Dishes left out, by reason code")
    applied: AppliedRules
    eta_note: str
    disclaimer: str | None


class UnsuitableDish(BaseModel):
    dish_id: str
    name: str
    price: float
    reason_code: str
    reason: str


class MenuOutput(BaseModel):
    restaurant: RestaurantDetails
    dishes: list[DishDetails]
    unsuitable_dishes: list[UnsuitableDish]
    applied: AppliedRules
    message: str | None
    disclaimer: str | None


class RestaurantName(BaseModel):
    restaurant_id: str
    name: str


class CartLine(BaseModel):
    dish_id: str
    name: str
    quantity: int
    unit_price: float
    line_total: float


class CartOutput(BaseModel):
    """An empty cart has only items, total, restaurant and message."""

    items: list[CartLine]
    total: float = Field(description="Rupees")
    restaurant: RestaurantName | None
    currency: str | None = None
    eta_minutes: int | None = None
    delivery_address: str | None = None
    extra_allergens: list[str] = []
    safety_checks: list[SafetyCheck] = []
    message: str | None = None


class PreviewOutput(CartOutput):
    confirmation_id: str = Field(description="Needed by place_order, after the user says yes")
    expires_at: str = Field(description="ISO 8601 time")
    requires_second_confirmation: bool
    disclaimer: str


class OrderLine(BaseModel):
    dish_id: str
    name: str
    quantity: int
    unit_price: float


class StatusChange(BaseModel):
    status: Status
    at: str


class OrderOutput(BaseModel):
    order_id: str
    status: Status
    restaurant_name: str
    items: list[OrderLine]
    total: float = Field(description="Rupees")
    currency: str
    eta_minutes: int
    delivery_address: str
    placed_at: str
    can_cancel: bool
    history: list[StatusChange]
    safety_checks: list[SafetyCheck]
    is_simulated: bool


class PlaceOutput(BaseModel):
    """The placed order, or a request to ask the user again. Check status first."""

    status: Status | Literal["SECOND_CONFIRMATION_REQUIRED"]
    order_id: str | None = Field(description="Empty until the order is placed")
    total: float = Field(description="Rupees")
    confirmation_id: str | None = Field(
        default=None, description="New ID to use after the user says yes a second time"
    )
    expires_at: str | None = None
    message: str | None = None
    already_placed: bool | None = Field(
        default=None, description="True if this confirmation had already placed the order"
    )
    restaurant_name: str | None = None
    items: list[OrderLine] = []
    currency: str | None = None
    eta_minutes: int | None = None
    delivery_address: str | None = None
    placed_at: str | None = None
    can_cancel: bool | None = None
    history: list[StatusChange] = []
    safety_checks: list[SafetyCheck] = []
    is_simulated: bool | None = None

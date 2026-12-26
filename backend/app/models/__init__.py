"""All database models. Importing this package registers every table with Base.metadata."""

from app.models.base import Base
from app.models.catalogue import Allergen, City, Dish, DishAllergen, Restaurant
from app.models.commerce import (
    Cart,
    CartItem,
    Confirmation,
    Conversation,
    Message,
    Order,
    OrderEvent,
    OrderItem,
    OutboxEvent,
    Profile,
    RateLimit,
    User,
)

__all__ = [
    "Allergen",
    "Base",
    "Cart",
    "CartItem",
    "City",
    "Confirmation",
    "Conversation",
    "Dish",
    "DishAllergen",
    "Message",
    "Order",
    "OrderEvent",
    "OrderItem",
    "OutboxEvent",
    "Profile",
    "RateLimit",
    "Restaurant",
    "User",
]

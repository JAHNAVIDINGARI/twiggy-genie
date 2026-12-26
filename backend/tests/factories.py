"""Valid example rows. Tests override single values to make them invalid."""

from typing import Any
from uuid import UUID, uuid4

from app.models import City, Dish, Restaurant


def city(**overrides: Any) -> City:
    values = {
        "name": f"City {uuid4().hex[:8]}",
        "state": "Karnataka",
        "country_code": "IN",
        "latitude": 12.97,
        "longitude": 77.59,
        "timezone": "Asia/Kolkata",
    }
    return City(**values | overrides)


def restaurant(city_id: UUID, **overrides: Any) -> Restaurant:
    values = {
        "source_system": "test",
        "external_id": uuid4().hex,
        "city_id": city_id,
        "name": "Test Kitchen",
        "cuisine": "South Indian",
        "latitude": 12.97,
        "longitude": 77.59,
        "is_open": True,
        "price_band": 2,
    }
    return Restaurant(**values | overrides)


def dish(restaurant_id: UUID, **overrides: Any) -> Dish:
    values = {
        "source_system": "test",
        "external_id": uuid4().hex,
        "restaurant_id": restaurant_id,
        "name": "Masala Dosa",
        "dietary_class": "veg",
        "is_jain_friendly": False,
        "spice_level": 3,
        "price_minor": 34300,
        "currency_code": "INR",
        "preparation_minutes": 10,
        "is_available": True,
    }
    return Dish(**values | overrides)

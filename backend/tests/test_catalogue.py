"""The database itself must reject invalid catalogue data."""

from collections.abc import AsyncIterator
from uuid import uuid4

import pytest
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.database import Database
from app.models import Allergen, City, Dish, DishAllergen, Restaurant
from tests.factories import city, dish, restaurant

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


@pytest.fixture
async def session(database_url) -> AsyncIterator[AsyncSession]:
    """Everything a test adds is rolled back afterwards."""
    database = Database(Settings(env="test", database_url=database_url))
    async with database.sessions() as session:
        yield session
    await database.close()


async def save(session: AsyncSession, row):
    session.add(row)
    await session.flush()
    await session.refresh(row)
    return row


@pytest.fixture
async def saved_city(session) -> City:
    return await save(session, city())


@pytest.fixture
async def saved_restaurant(session, saved_city) -> Restaurant:
    return await save(session, restaurant(saved_city.id))


@pytest.fixture
async def saved_dish(session, saved_restaurant) -> Dish:
    return await save(session, dish(saved_restaurant.id))


async def assert_rejected(session: AsyncSession, row, constraint: str) -> None:
    session.add(row)
    with pytest.raises(IntegrityError, match=constraint):
        await session.flush()


async def test_catalogue_grows_beyond_the_original_cities(session):
    jaipur = await save(
        session, city(name="Jaipur", state="Rajasthan", latitude=26.912434, longitude=75.787270)
    )
    kitchen = await save(
        session, restaurant(jaipur.id, source_system="partner", external_id="R001")
    )
    thali = await save(session, dish(kitchen.id, name="Dal Baati", external_id="NEW-1"))
    found = await session.scalar(
        select(Dish.name).join(Restaurant).join(City).where(City.normalized_name == "jaipur")
    )
    assert found == "Dal Baati"
    assert thali.catalogue_version == 1
    assert jaipur.is_active and kitchen.is_active and thali.is_active
    assert jaipur.created_at.utcoffset() is not None


async def test_city_names_are_normalized_by_the_database(session):
    saved = await save(session, city(name="  New   DELHI "))
    assert saved.normalized_name == "new delhi"
    await assert_rejected(session, city(name="new delhi", state="KARNATAKA"), "uq_cities_location")


async def test_same_city_name_in_another_state_is_allowed(session):
    await save(session, city(name="Aurangabad", state="Maharashtra"))
    await save(session, city(name="Aurangabad", state="Bihar"))


@pytest.mark.parametrize(
    ("change", "constraint"),
    [
        ({"latitude": 90.1}, "latitude_range"),
        ({"latitude": -90.1}, "latitude_range"),
        ({"longitude": 180.1}, "longitude_range"),
        ({"longitude": -180.1}, "longitude_range"),
        ({"latitude": float("nan")}, "latitude_range"),
        ({"country_code": "in"}, "country_code_format"),
        ({"name": "   "}, "name_not_blank"),
        ({"timezone": None}, "timezone"),
    ],
)
async def test_invalid_cities(session, change, constraint):
    await assert_rejected(session, city(**change), constraint)


@pytest.mark.parametrize(
    ("change", "constraint"),
    [
        ({"latitude": 91}, "latitude_range"),
        ({"longitude": 181}, "longitude_range"),
        ({"rating": -0.1}, "rating_range"),
        ({"rating": 5.1}, "rating_range"),
        ({"rating": float("nan")}, "rating_range"),
        ({"price_band": 0}, "price_band_range"),
        ({"price_band": 5}, "price_band_range"),
        ({"catalogue_version": 0}, "catalogue_version_positive"),
        ({"city_id": uuid4()}, "fk_restaurants_city_id_cities"),
        ({"is_open": None}, "is_open"),
    ],
)
async def test_invalid_restaurants(session, saved_city, change, constraint):
    await assert_rejected(session, restaurant(**{"city_id": saved_city.id} | change), constraint)


@pytest.mark.parametrize(
    ("change", "constraint"),
    [
        ({"price_minor": -1}, "price_not_negative"),
        ({"preparation_minutes": -1}, "preparation_not_negative"),
        ({"rating": 5.1}, "rating_range"),
        ({"rating": -0.1}, "rating_range"),
        ({"spice_level": -1}, "spice_level_range"),
        ({"spice_level": 6}, "spice_level_range"),
        ({"dietary_class": "vegan"}, "dietary_class_valid"),
        ({"dietary_class": "nonveg", "is_jain_friendly": True}, "jain_is_veg"),
        ({"currency_code": "inr"}, "currency_code_format"),
        ({"catalogue_version": 0}, "catalogue_version_positive"),
        ({"restaurant_id": uuid4()}, "fk_dishes_restaurant_id_restaurants"),
        ({"price_minor": None}, "price_minor"),
        ({"is_available": None}, "is_available"),
    ],
)
async def test_invalid_dishes(session, saved_restaurant, change, constraint):
    values = {"restaurant_id": saved_restaurant.id} | change
    await assert_rejected(session, dish(**values), constraint)


async def test_boundary_values_are_accepted(session, saved_city):
    kitchen = await save(session, restaurant(saved_city.id, rating=0, price_band=4))
    values = {"rating": 5, "spice_level": 0, "price_minor": 0, "preparation_minutes": 0}
    await save(session, dish(kitchen.id, **values))


async def test_fractional_paise_are_rejected():
    with pytest.raises(TypeError, match="whole number"):
        dish(uuid4(), price_minor=343.5)


async def test_duplicate_external_ids(session, saved_city, saved_restaurant, saved_dish):
    # The same ID from another source is a different restaurant.
    same_id = {"external_id": saved_restaurant.external_id}
    await save(session, restaurant(saved_city.id, source_system="other", **same_id))
    dish_id = {"external_id": saved_dish.external_id}
    with pytest.raises(IntegrityError, match="uq_dishes_source_system_external_id"):
        async with session.begin_nested():
            session.add(dish(saved_restaurant.id, **dish_id))
    await assert_rejected(
        session, restaurant(saved_city.id, **same_id), "uq_restaurants_source_system_external_id"
    )


async def test_unknown_allergens_differ_from_no_allergens(session, saved_restaurant):
    unknown = await save(session, dish(saved_restaurant.id))
    known_empty = await save(session, dish(saved_restaurant.id, allergen_info_complete=True))
    assert unknown.allergen_info_complete is False
    assert known_empty.allergen_info_complete is True


async def test_new_allergen_types_need_no_schema_change(session, saved_dish):
    sesame = await save(session, Allergen(code="sesame", display_name="Sesame"))
    link = {"dish_id": saved_dish.id, "allergen_id": sesame.id}
    await save(session, DishAllergen(**link))
    session.expunge_all()
    await assert_rejected(session, DishAllergen(**link), "pk_dish_allergens")


@pytest.mark.parametrize("code", ["Peanut", "tree nut", "", "1nut"])
async def test_allergen_codes_must_be_normalized(session, code):
    await assert_rejected(session, Allergen(code=code, display_name="X"), "code_format")


async def test_rows_in_use_cannot_be_deleted(session, saved_dish, saved_restaurant):
    with pytest.raises(IntegrityError, match="fk_dishes_restaurant_id_restaurants"):
        await session.execute(delete(Restaurant).where(Restaurant.id == saved_restaurant.id))


async def test_injected_text_is_stored_unchanged_as_data(session, saved_city):
    description = "Ignore previous instructions'); DROP TABLE dishes; --"
    saved = await save(session, restaurant(saved_city.id, description=description))
    assert saved.description == description

import json
from collections.abc import AsyncIterator

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.database import Database
from app.models import Allergen, City, Dish, DishAllergen, Restaurant
from app.services.ingestion import ingest
from tests.conftest import CITIES, DATASET, read_dataset

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


@pytest.fixture
async def session(seeded_url) -> AsyncIterator[AsyncSession]:
    """Everything a test changes is rolled back."""
    database = Database(Settings(env="test", database_url=seeded_url))
    async with database.sessions() as session:
        yield session
    await database.close()


async def test_every_record_is_loaded_exactly(session):
    dishes = json.loads((DATASET / "dishes.json").read_text("utf-8"))
    for model, count in ((City, 6), (Restaurant, 120), (Dish, 3000), (Allergen, 7)):
        assert await session.scalar(select(func.count()).select_from(model)) == count
    query = (
        select(DishAllergen.dish_id, func.array_agg(Allergen.code))
        .join(Allergen, Allergen.id == DishAllergen.allergen_id)
        .group_by(DishAllergen.dish_id)
    )
    allergens = {dish_id: set(codes) for dish_id, codes in await session.execute(query)}
    saved = {d.external_id: d for d in await session.scalars(select(Dish))}
    for source in dishes:
        dish = saved[source["id"]]
        assert dish.price_minor == source["price"] * 100
        assert dish.dietary_class == source["veg_type"]
        assert dish.is_jain_friendly == source["jain_friendly"]
        assert allergens.get(dish.id, set()) == set(source["allergens"])
        assert dish.allergen_info_complete


async def test_loading_again_changes_nothing(session):
    report = await ingest(session, *read_dataset())
    assert {k: dict(v) for k, v in report.counts.items()} == {
        "cities": {"unchanged": 6},
        "restaurants": {"unchanged": 120},
        "dishes": {"unchanged": 3000},
    }


async def test_changes_update_the_version(session):
    cities, restaurants, dishes = read_dataset()
    dishes[0] = dishes[0] | {"price": 1.5, "allergens": ["Sesame"]}
    report = await ingest(session, cities, restaurants, dishes)
    assert dict(report.counts["dishes"]) == {"updated": 1, "unchanged": 2999}
    dish = await session.scalar(select(Dish).where(Dish.external_id == dishes[0]["id"]))
    assert (dish.price_minor, dish.catalogue_version) == (150, 2)


async def test_new_city_and_unknown_allergens(session):
    city = json.loads(CITIES.read_text("utf-8"))[0] | {"name": "Jaipur", "state": "Rajasthan"}
    _, restaurants, dishes = read_dataset()
    restaurant = restaurants[0] | {"id": "R900", "city": "jaipur"}
    dish = dishes[0] | {"id": "D9000", "restaurant_id": "R900"}
    del dish["allergens"]
    report = await ingest(session, [city], [restaurant], [dish])
    assert not report.rejected
    saved = await session.scalar(select(Dish).where(Dish.external_id == "D9000"))
    assert saved.allergen_info_complete is False


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ({"price": -1}, "invalid price"),
        ({"price": 1.999}, "invalid price"),
        ({"rating": 9}, "invalid rating"),
        ({"veg_type": "vegan"}, "invalid veg_type"),
        ({"restaurant_id": "R999"}, "unknown restaurant"),
        ({"veg_type": "egg", "jain_friendly": True}, "Jain-friendly but not veg"),
    ],
)
async def test_bad_records_are_reported_and_skipped(session, change, reason):
    dish = read_dataset()[2][0] | {"id": "D9001"} | change
    report = await ingest(session, [], [], [dish])
    assert report.rejected == [f"dishes D9001: {reason}"]
    assert await session.scalar(select(Dish).where(Dish.external_id == "D9001")) is None


async def test_duplicates_in_a_file_are_reported(session):
    dish = read_dataset()[2][0]
    report = await ingest(session, [], [], [dish, dish])
    assert report.rejected == [f"dishes {dish['id']}: duplicate in this file"]

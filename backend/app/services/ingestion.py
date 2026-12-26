"""Loads catalogue files. Running it again changes only what is different in the files.

Usage, from backend/:
    python -m app.services.ingestion FOLDER --cities ../data/cities.json [--source NAME] [--dry-run]
"""

import argparse
import asyncio
import json
import sys
from collections import Counter
from decimal import Decimal
from pathlib import Path
from typing import Annotated, Any, Literal
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.database import Database
from app.models import Allergen, City, Dish, DishAllergen, Restaurant
from app.services.policy import normalize_allergens

DEFAULT_SOURCE = "twiggy_v1"

Latitude = Annotated[Decimal, Field(ge=-90, le=90)]
Longitude = Annotated[Decimal, Field(ge=-180, le=180)]
Rating = Annotated[Decimal, Field(ge=0, le=5)] | None
Name = Annotated[str, Field(min_length=1, max_length=200)]


class Record(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)


class CityRecord(Record):
    name: Annotated[str, Field(min_length=1, max_length=100)]
    state: Annotated[str, Field(min_length=1, max_length=100)]
    country_code: Annotated[str, Field(pattern="^[A-Z]{2}$")]
    latitude: Latitude
    longitude: Longitude
    timezone: str

    @field_validator("timezone")
    @classmethod
    def known_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except (KeyError, ValueError, OSError):
            raise ValueError("unknown time zone") from None
        return value


class RestaurantRecord(Record):
    id: Name
    name: Name
    city: Name
    cuisine: Name
    description: str | None = None
    lat: Latitude
    lng: Longitude
    rating: Rating = None
    open_hours: str | None = None
    is_open: bool
    price_band: Annotated[int, Field(ge=1, le=4)]


class DishRecord(Record):
    id: Name
    restaurant_id: Name
    name: Name
    veg_type: Literal["veg", "egg", "nonveg"]
    jain_friendly: bool
    spice_level: Annotated[int, Field(ge=0, le=5)]
    # Missing means unknown. An empty list means the source lists none.
    allergens: list[str] | None = None
    price: Annotated[Decimal, Field(ge=0, le=1_000_000, decimal_places=2)]
    prep_minutes: Annotated[int, Field(ge=0, le=1000)]
    rating: Rating = None


class Report:
    def __init__(self) -> None:
        self.counts: dict[str, Counter[str]] = {}
        self.rejected: list[str] = []

    def count(self, kind: str, outcome: str) -> None:
        self.counts.setdefault(kind, Counter())[outcome] += 1

    def reject(self, kind: str, record: Any, reason: str) -> None:
        self.count(kind, "rejected")
        name = record.get("id") or record.get("name") if isinstance(record, dict) else None
        self.rejected.append(f"{kind} {name or '?'}: {reason}")

    def as_text(self) -> str:
        lines = [
            f"{kind}: " + ", ".join(f"{n} {outcome}" for outcome, n in sorted(counts.items()))
            for kind, counts in self.counts.items()
        ]
        return "\n".join(lines + [f"REJECTED {line}" for line in self.rejected])


def _parse[R: Record](report: Report, kind: str, model: type[R], rows: list[Any]) -> list[R]:
    valid: list[R] = []
    seen: set[str] = set()
    for row in rows:
        try:
            record = model.model_validate(row)
        except ValidationError as exc:
            fields = sorted({str(e["loc"][0]) if e["loc"] else "record" for e in exc.errors()})
            report.reject(kind, row, f"invalid {', '.join(fields)}")
            continue
        key = str(getattr(record, "id", None) or record.name.lower())  # type: ignore[attr-defined]
        if key in seen:
            report.reject(kind, row, "duplicate in this file")
            continue
        seen.add(key)
        valid.append(record)
    return valid


def _apply(report: Report, kind: str, row: Any, values: dict[str, Any], also: bool = False) -> None:
    """Update a row only if something differs, so its version changes only when needed."""
    changed = {name: value for name, value in values.items() if getattr(row, name) != value}
    for name, value in changed.items():
        setattr(row, name, value)
    if changed or also:
        if hasattr(row, "catalogue_version"):
            row.catalogue_version += 1
        report.count(kind, "updated")
    else:
        report.count(kind, "unchanged")


async def ingest(
    session: AsyncSession,
    cities: list[Any],
    restaurants: list[Any],
    dishes: list[Any],
    source: str = DEFAULT_SOURCE,
) -> Report:
    """Add and update records. Nothing is ever deleted. The caller commits."""
    report = Report()

    known_cities = {c.normalized_name: c for c in await session.scalars(select(City))}
    for record in _parse(report, "cities", CityRecord, cities):
        key = " ".join(record.name.lower().split())
        values = record.model_dump()
        if city := known_cities.get(key):
            _apply(report, "cities", city, values)
        else:
            city = City(**values)
            session.add(city)
            known_cities[key] = city
            report.count("cities", "added")
    await session.flush()

    in_source = Restaurant.source_system == source
    known_restaurants = {
        r.external_id: r for r in await session.scalars(select(Restaurant).where(in_source))
    }
    for record in _parse(report, "restaurants", RestaurantRecord, restaurants):
        city = known_cities.get(" ".join(record.city.lower().split()))
        if city is None:
            report.reject("restaurants", record.model_dump(), f"unknown city {record.city!r}")
            continue
        values = {
            "city_id": city.id,
            "name": record.name,
            "cuisine": record.cuisine,
            "description": record.description,
            "latitude": record.lat,
            "longitude": record.lng,
            "rating": record.rating,
            "operating_hours_raw": record.open_hours,
            "is_open": record.is_open,
            "price_band": record.price_band,
        }
        if restaurant := known_restaurants.get(record.id):
            _apply(report, "restaurants", restaurant, values)
        else:
            restaurant = Restaurant(source_system=source, external_id=record.id, **values)
            session.add(restaurant)
            known_restaurants[record.id] = restaurant
            report.count("restaurants", "added")
    await session.flush()

    allergens = {a.code: a for a in await session.scalars(select(Allergen))}
    known_dishes = {
        d.external_id: d
        for d in await session.scalars(select(Dish).where(Dish.source_system == source))
    }
    links: dict[Any, dict[Any, DishAllergen]] = {}
    for link in await session.scalars(select(DishAllergen)):
        links.setdefault(link.dish_id, {})[link.allergen_id] = link

    new_links: list[tuple[Dish, Allergen]] = []
    for record in _parse(report, "dishes", DishRecord, dishes):
        restaurant = known_restaurants.get(record.restaurant_id)
        if restaurant is None:
            report.reject("dishes", record.model_dump(), "unknown restaurant")
            continue
        if record.jain_friendly and record.veg_type != "veg":
            report.reject("dishes", record.model_dump(), "Jain-friendly but not veg")
            continue
        codes = normalize_allergens(record.allergens or [])
        for code in codes:
            if code not in allergens:
                name = code.replace("_", " ").capitalize()
                allergens[code] = Allergen(code=code, display_name=name)
                session.add(allergens[code])
                await session.flush()
                report.count("allergens", "added")
        wanted = {allergens[code].id: allergens[code] for code in codes}
        values = {
            "restaurant_id": restaurant.id,
            "name": record.name,
            "dietary_class": record.veg_type,
            "is_jain_friendly": record.jain_friendly,
            "spice_level": record.spice_level,
            "price_minor": int(record.price * 100),
            "currency_code": "INR",
            "preparation_minutes": record.prep_minutes,
            "rating": record.rating,
            "allergen_info_complete": record.allergens is not None,
        }
        if dish := known_dishes.get(record.id):
            current = links.get(dish.id, {})
            _apply(report, "dishes", dish, values, also=current.keys() != wanted.keys())
            for allergen_id in current.keys() - wanted.keys():
                await session.delete(current[allergen_id])
            new_links += [(dish, wanted[i]) for i in wanted.keys() - current.keys()]
        else:
            dish = Dish(source_system=source, external_id=record.id, is_available=True, **values)
            session.add(dish)
            known_dishes[record.id] = dish
            new_links += [(dish, allergen) for allergen in wanted.values()]
            report.count("dishes", "added")
    await session.flush()
    session.add_all(DishAllergen(dish_id=d.id, allergen_id=a.id) for d, a in new_links)
    await session.flush()
    return report


async def ingest_files(folder: Path, cities: Path, source: str, dry_run: bool) -> Report:
    def read(path: Path) -> list[Any]:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, list):
            raise ValueError(f"{path.name} must contain a JSON list")
        return data

    database = Database(Settings())
    try:
        async with database.sessions() as session:
            report = await ingest(
                session,
                read(cities),
                read(folder / "restaurants.json"),
                read(folder / "dishes.json"),
                source,
            )
            if not dry_run:
                await session.commit()
            return report
    finally:
        await database.close()


def main() -> int:
    parser = argparse.ArgumentParser(description="Load catalogue files into the database.")
    parser.add_argument("folder", type=Path, help="contains restaurants.json and dishes.json")
    parser.add_argument("--cities", type=Path, required=True)
    parser.add_argument("--source", default=DEFAULT_SOURCE)
    parser.add_argument("--dry-run", action="store_true", help="report changes without saving")
    args = parser.parse_args()
    report = asyncio.run(ingest_files(args.folder, args.cities, args.source, args.dry_run))
    print(report.as_text())
    if args.dry_run:
        print("Dry run: nothing was saved.")
    return 1 if report.rejected else 0


if __name__ == "__main__":
    sys.exit(main())

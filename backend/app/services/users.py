"""Accounts, login tokens, profiles and rate limits."""

import asyncio
import hashlib
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from sqlalchemy import case, func, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.errors import DomainError
from app.models import Cart, City, Profile, RateLimit, User
from app.services.money import rupees, to_minor
from app.services.policy import normalize_allergens, normalize_diet

ISSUER = "twiggy-genie"
# A different issuer, so a reset link is never accepted as a login, nor a login as a reset link.
RESET_ISSUER = "twiggy-genie-reset"
DEFAULT_BUDGET_MINOR = 50_000  # ₹500 per order, until the user changes it.
hasher = PasswordHasher()  # Argon2id.
# Checked when an email is unknown, so the response takes as long as for a real account.
DUMMY_HASH = hasher.hash("no such user")


def unauthorized() -> DomainError:
    error = DomainError("UNAUTHORIZED", "Please log in again.", 401)
    error.headers = {"WWW-Authenticate": "Bearer"}
    return error


def create_token(user: User, settings: Settings, ttl_seconds: int | None = None) -> str:
    now = datetime.now(UTC)
    claims = {
        "iss": ISSUER,
        "sub": str(user.id),
        "ver": user.token_version,
        "iat": now,
        "exp": now + timedelta(seconds=ttl_seconds or settings.auth_token_ttl_seconds),
    }
    return jwt.encode(claims, settings.auth_token_secret.get_secret_value(), algorithm="HS256")


async def authenticate(session: AsyncSession, header: str | None, settings: Settings) -> User:
    """Return the user for an Authorization header. The only source of identity."""
    scheme, _, token = (header or "").partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise unauthorized()
    try:
        claims = jwt.decode(
            token.strip(),
            settings.auth_token_secret.get_secret_value(),
            algorithms=["HS256"],
            issuer=ISSUER,
            options={"require": ["exp", "sub", "iss"]},
        )
        user_id = UUID(claims["sub"])
    except (jwt.InvalidTokenError, ValueError):
        raise unauthorized() from None
    user = await session.get(User, user_id)
    if user is None or claims.get("ver") != user.token_version:
        raise unauthorized()
    return user


async def _create_user(
    session: AsyncSession, email: str, password_hash: str | None, is_evaluation: bool
) -> User:
    user = User(email=email, password_hash=password_hash, is_evaluation=is_evaluation)
    session.add(user)
    try:
        await session.flush()
    except IntegrityError:
        raise DomainError("EMAIL_IN_USE", "This email is already registered.", 409) from None
    # Evaluation users get exactly the profile that was asked for.
    budget = None if is_evaluation else DEFAULT_BUDGET_MINOR
    session.add_all([Profile(user_id=user.id, budget_minor=budget), Cart(user_id=user.id)])
    await session.flush()
    return user


async def register(session: AsyncSession, email: str, password: str) -> User:
    password_hash = await asyncio.to_thread(hasher.hash, password)
    return await _create_user(session, email.strip().lower(), password_hash, False)


async def create_evaluation_user(session: AsyncSession, profile: dict[str, Any]) -> User:
    user = await _create_user(session, f"eval-{uuid4().hex}@evaluation.invalid", None, True)
    await update_profile(session, user.id, profile)
    return user


def _password_matches(password_hash: str, password: str) -> bool:
    try:
        return hasher.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False


async def login(session: AsyncSession, email: str, password: str) -> User:
    user = await session.scalar(select(User).where(User.email == email.strip().lower()))
    stored = user.password_hash if user else None
    matches = await asyncio.to_thread(_password_matches, stored or DUMMY_HASH, password)
    if user is None or stored is None or not matches:
        raise DomainError("INVALID_CREDENTIALS", "Wrong email or password.", 401)
    return user


async def logout(session: AsyncSession, user_id: UUID) -> None:
    user = await session.get_one(User, user_id, with_for_update=True)
    user.token_version += 1


async def create_reset_token(session: AsyncSession, email: str, settings: Settings) -> str | None:
    """Return a token for a password reset link, or None if no one can reset with this email."""
    user = await session.scalar(select(User).where(User.email == email.strip().lower()))
    if user is None or user.password_hash is None:
        return None
    claims = {
        "iss": RESET_ISSUER,
        "sub": str(user.id),
        # Resetting increases the version, so each link works once.
        "ver": user.token_version,
        "exp": datetime.now(UTC) + timedelta(seconds=settings.password_reset_ttl_seconds),
    }
    return jwt.encode(claims, settings.auth_token_secret.get_secret_value(), algorithm="HS256")


async def reset_password(
    session: AsyncSession, token: str, password: str, settings: Settings
) -> User:
    """Set a new password and log out everywhere else."""
    invalid = DomainError(
        "INVALID_RESET_LINK", "This link has expired or was already used. Ask for a new one.", 400
    )
    try:
        claims = jwt.decode(
            token,
            settings.auth_token_secret.get_secret_value(),
            algorithms=["HS256"],
            issuer=RESET_ISSUER,
            options={"require": ["exp", "sub", "iss"]},
        )
        user_id = UUID(claims["sub"])
    except (jwt.InvalidTokenError, ValueError):
        raise invalid from None
    password_hash = await asyncio.to_thread(hasher.hash, password)
    user = await session.get(User, user_id, with_for_update=True)
    if user is None or claims.get("ver") != user.token_version:
        raise invalid
    user.password_hash = password_hash
    user.token_version += 1
    return user


async def change_password(session: AsyncSession, user_id: UUID, current: str, new: str) -> User:
    """Set a new password and log out everywhere else."""
    user = await session.get_one(User, user_id, with_for_update=True)
    if user.password_hash is None:
        raise DomainError("NO_PASSWORD", "Guests do not have a password.", 409)
    if not await asyncio.to_thread(_password_matches, user.password_hash, current):
        # Not 401: the user is still logged in.
        raise DomainError("WRONG_PASSWORD", "The current password is not right.", 400)
    user.password_hash = await asyncio.to_thread(hasher.hash, new)
    user.token_version += 1
    return user


async def limit_resets(session: AsyncSession, email: str) -> None:
    """Protect an inbox from floods. Counts unknown emails too, so it reveals nothing."""
    digest = hashlib.sha256(email.strip().lower().encode()).hexdigest()
    await check_rate_limit(session, f"reset:{digest}", 3, "hour")


async def find_city(session: AsyncSession, name: str) -> City:
    query = select(City).where(
        City.normalized_name == " ".join(name.lower().split()), City.is_active
    )
    city = (await session.scalars(query.order_by(City.state))).first()
    if city is None:
        names = await session.scalars(select(City.name).where(City.is_active).order_by(City.name))
        available = ", ".join(names) or "none yet"
        raise DomainError("UNKNOWN_CITY", f"We do not deliver there. Cities: {available}.")
    return city


async def update_profile(session: AsyncSession, user_id: UUID, changes: dict[str, Any]) -> Profile:
    """Apply an explicit user edit. Only the given fields change."""
    profile = await session.get_one(Profile, user_id, with_for_update=True)
    values = dict(changes)
    if "diet" in values:
        values["diet"] = normalize_diet(values["diet"])
    if "allergens" in values:
        values["allergens"] = normalize_allergens(values["allergens"] or [])
    if "city" in values:
        name = values.pop("city")
        values["city_id"] = (await find_city(session, name)).id if name else None
        if values["city_id"] != profile.city_id:
            # Old coordinates would give wrong delivery times in the new city.
            values.setdefault("latitude", None)
            values.setdefault("longitude", None)
    if "budget" in values:
        budget = values.pop("budget")
        values["budget_minor"] = to_minor(budget) if budget is not None else None
    for name in ("latitude", "longitude"):
        if values.get(name) is not None:
            values[name] = Decimal(str(values[name]))
    changed = {name for name, value in values.items() if getattr(profile, name) != value}
    for name in changed:
        setattr(profile, name, values[name])
    if (profile.latitude is None) != (profile.longitude is None):
        raise DomainError("INVALID_LOCATION", "Give both latitude and longitude, or neither.")
    if changed & {"diet", "allergens", "city_id", "address", "latitude", "longitude"}:
        profile.version += 1
    await session.flush()
    return profile


async def describe_profile(session: AsyncSession, user: User) -> dict[str, Any]:
    profile = await session.get_one(Profile, user.id)
    city = await session.get(City, profile.city_id) if profile.city_id else None
    return {
        "user_id": str(user.id),
        "email": user.email,
        "is_evaluation": user.is_evaluation,
        "name": profile.name,
        "diet": profile.diet,
        "allergens": profile.allergens,
        "city": city.name if city else None,
        "address": profile.address,
        "latitude": float(profile.latitude) if profile.latitude is not None else None,
        "longitude": float(profile.longitude) if profile.longitude is not None else None,
        "budget": rupees(profile.budget_minor) if profile.budget_minor else None,
        "preferred_cuisines": profile.preferred_cuisines,
        "preferred_spice": profile.preferred_spice,
        "liked_dishes": profile.liked_dishes,
        "disliked_dishes": profile.disliked_dishes,
    }


async def check_rate_limit(
    session: AsyncSession, bucket: str, limit: int, period: str = "minute"
) -> None:
    """Count this request in the current minute or hour. Commits, so refused ones count too."""
    window = func.date_trunc(period, func.clock_timestamp())
    query = insert(RateLimit).values(bucket=bucket[:200], window_start=window, count=1)
    same_window = RateLimit.window_start == query.excluded.window_start
    query = query.on_conflict_do_update(
        index_elements=[RateLimit.bucket],
        set_={
            "window_start": query.excluded.window_start,
            "count": case((same_window, RateLimit.count + 1), else_=text("1")),
        },
    ).returning(RateLimit.count)
    count = await session.scalar(query)
    await session.commit()
    if count > limit:
        wait = "an hour" if period == "hour" else "a minute"
        error = DomainError("RATE_LIMITED", f"Too many requests. Try again in {wait}.", 429)
        error.headers = {"Retry-After": "3600" if period == "hour" else "60"}
        raise error

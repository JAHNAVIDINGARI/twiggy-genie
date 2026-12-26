"""Things endpoints ask for: the current user, settings and rate limits."""

from collections.abc import Awaitable, Callable
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Request
from fastapi.security import HTTPBearer

from app.config import Settings
from app.database import SessionDep
from app.models import User
from app.services import users

# Only documents the header and adds the "Authorize" button to Swagger UI.
bearer = HTTPBearer(auto_error=False)


def get_settings(request: Request) -> Settings:
    return request.app.state.settings


SettingsDep = Annotated[Settings, Depends(get_settings)]


async def get_user(
    request: Request, settings: SettingsDep, _: Annotated[object, Depends(bearer)]
) -> User:
    async with request.app.state.database.sessions() as session:
        return await users.authenticate(session, request.headers.get("Authorization"), settings)


CurrentUser = Annotated[User, Depends(get_user)]


def get_user_id(user: CurrentUser) -> UUID:
    return user.id


UserId = Annotated[UUID, Depends(get_user_id)]


def limit_by_address(name: str) -> Callable[..., Awaitable[None]]:
    async def check(request: Request, session: SessionDep, settings: SettingsDep) -> None:
        address = request.client.host if request.client else "unknown"
        limit = getattr(settings, f"rate_limit_{name}")
        await users.check_rate_limit(session, f"{name}:{address}", limit)

    return check

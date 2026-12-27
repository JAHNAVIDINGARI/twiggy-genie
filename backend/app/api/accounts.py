"""Registration, login, profile and evaluation tokens."""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request, Response
from pydantic import AliasChoices, BaseModel, ConfigDict, Field, SecretStr, model_validator

from app.api.dependencies import CurrentUser, SettingsDep, UserId, limit_by_address
from app.database import SessionDep
from app.models import User
from app.services import switches, users

router = APIRouter(prefix="/api")

Email = Annotated[str, Field(max_length=254, pattern=r"^\s*[^@\s]+@[^@\s]+\.[^@\s]+\s*$")]
ShortText = Annotated[str, Field(min_length=1, max_length=100)]


class Credentials(BaseModel):
    email: Email
    password: SecretStr = Field(min_length=8, max_length=200)


class ProfileUpdate(BaseModel):
    """Only the fields that are sent change."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(default="", max_length=100)
    diet: str = Field(default="nonveg", max_length=30)
    allergens: list[ShortText] = Field(default=[], max_length=30)
    city: str | None = Field(default=None, max_length=100)
    address: str | None = Field(default=None, max_length=500)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    budget: float | None = Field(default=None, gt=0, le=1_000_000)
    preferred_cuisines: list[ShortText] = Field(default=[], max_length=20)
    preferred_spice: int | None = Field(default=None, ge=1, le=5)
    liked_dishes: list[ShortText] = Field(default=[], max_length=50)
    disliked_dishes: list[ShortText] = Field(default=[], max_length=50)


class EvaluationProfile(BaseModel):
    """The profile format used in intents.json. Every field is optional."""

    diet: str = Field(default="nonveg", max_length=30)
    allergens: list[ShortText] = Field(
        default=[], max_length=30, validation_alias=AliasChoices("allergens", "allergies")
    )
    city: str | None = Field(default=None, max_length=100)
    budget: float | None = Field(default=None, gt=0, le=1_000_000)

    @model_validator(mode="before")
    @classmethod
    def accept_nested_profile(cls, data: Any) -> Any:
        """Also accept {"profile": {...}}, as in intents.json."""
        if isinstance(data, dict) and isinstance(data.get("profile"), dict):
            return data["profile"]
        return data


class TokenResponse(BaseModel):
    token: str
    # The same value under the OAuth name.
    access_token: str
    token_type: str = "bearer"  # noqa: S105
    expires_in: int
    user_id: str


def token_response(user: User, settings: SettingsDep) -> TokenResponse:
    token = users.create_token(user, settings)
    ttl = settings.auth_token_ttl_seconds
    return TokenResponse(token=token, access_token=token, expires_in=ttl, user_id=str(user.id))


@router.post(
    "/auth/register",
    status_code=201,
    tags=["auth"],
    dependencies=[Depends(limit_by_address("auth"))],
)
async def register(body: Credentials, session: SessionDep, settings: SettingsDep) -> TokenResponse:
    async with session.begin():
        user = await users.register(session, body.email, body.password.get_secret_value())
    return token_response(user, settings)


@router.post("/auth/login", tags=["auth"], dependencies=[Depends(limit_by_address("auth"))])
async def login(body: Credentials, session: SessionDep, settings: SettingsDep) -> TokenResponse:
    user = await users.login(session, body.email, body.password.get_secret_value())
    return token_response(user, settings)


@router.post("/auth/logout", status_code=204, tags=["auth"])
async def logout(user_id: UserId, session: SessionDep) -> Response:
    """Log out everywhere: all of this user's tokens stop working."""
    async with session.begin():
        await users.logout(session, user_id)
    return Response(status_code=204)


@router.get("/me", tags=["profile"])
async def me(user: CurrentUser, session: SessionDep) -> dict[str, Any]:
    return await users.describe_profile(session, user)


@router.patch("/me", tags=["profile"])
async def update_me(body: ProfileUpdate, user: CurrentUser, session: SessionDep) -> dict[str, Any]:
    async with session.begin():
        await users.update_profile(session, user.id, body.model_dump(exclude_unset=True))
        return await users.describe_profile(session, user)


@router.post(
    "/eval/token",
    tags=["evaluation"],
    dependencies=[Depends(limit_by_address("eval_token"))],
)
async def evaluation_token(
    request: Request,
    session: SessionDep,
    settings: SettingsDep,
    body: EvaluationProfile | None = None,
) -> dict[str, Any]:
    """Create a new, separate user with this profile and return a token for /mcp."""
    profile = (body or EvaluationProfile()).model_dump()
    async with session.begin():
        message = "Evaluation tokens and guest visits are turned off."
        await switches.require(session, settings, "eval_token", "EVAL_TOKEN_DISABLED", message)
        user = await users.create_evaluation_user(session, profile)
        details = await users.describe_profile(session, user)
    shown = {name: details[name] for name in ("diet", "allergens", "city", "budget")}
    return token_response(user, settings).model_dump() | {
        "profile": shown,
        "mcp_url": str(request.base_url) + "mcp",
    }

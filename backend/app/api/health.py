"""Public health checks. They must not reveal infrastructure details."""

from fastapi import APIRouter, FastAPI, Request, Response

from app.schemas import LivenessResponse, ReadinessResponse

router = APIRouter(prefix="/health", tags=["health"])


async def is_ready(app: FastAPI) -> bool:
    """Whether startup has finished and the database answers.

    This proves connectivity, not that migrations are up to date.
    """
    return app.state.initialized and await app.state.database.is_available()


@router.get("/live", summary="Is the process running?")
async def live() -> LivenessResponse:
    return LivenessResponse()


@router.get(
    "/ready",
    summary="Can the app serve requests?",
    responses={503: {"model": ReadinessResponse, "description": "Not ready"}},
)
async def ready(request: Request, response: Response) -> ReadinessResponse:
    if await is_ready(request.app):
        return ReadinessResponse(status="ready")
    response.status_code = 503
    return ReadinessResponse(status="not_ready")

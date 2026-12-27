"""Application factory. Importing this module has no side effects."""

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI
from starlette.routing import Route

from app.agent.llm import LLMGateway
from app.api.router import api_router
from app.config import Settings
from app.database import Database
from app.errors import register_error_handlers
from app.logging import configure_logging
from app.mcp_server import create_mcp_app, create_mcp_server
from app.middleware import register_middleware
from app.schemas import ErrorResponse
from app.services.simulator import run_simulator
from app.telemetry import start_tracing

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Code before yield runs at startup, code after it at shutdown."""
    settings = app.state.settings
    database = Database(settings)
    app.state.database = database
    app.state.llm = LLMGateway(settings)
    app.state.turns = set()
    tracing = start_tracing(settings)
    simulator = None
    try:
        # Start even if the database is down: readiness reports it and recovers by itself.
        await database.is_available()
        if settings.simulator_enabled:
            simulator = asyncio.create_task(run_simulator(database, settings))
        async with app.state.mcp_server.session_manager.run():
            app.state.initialized = True
            logger.info("application_started")
            yield
    finally:
        app.state.initialized = False
        if simulator:
            simulator.cancel()
            with suppress(asyncio.CancelledError):
                await simulator
        await app.state.llm.close()
        if tracing:
            await asyncio.to_thread(tracing.shutdown)
        await database.close()
        logger.info("application_stopped")


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the app. Tests pass their own settings; otherwise the environment is read."""
    settings = settings or Settings()
    configure_logging(settings)

    app = FastAPI(
        title=settings.name,
        version=settings.version,
        description="Food ordering API for Twiggy Genie.",
        debug=settings.debug,
        lifespan=lifespan,
        openapi_url="/openapi.json" if settings.docs_available else None,
        docs_url="/docs" if settings.docs_available else None,
        redoc_url="/redoc" if settings.docs_available else None,
        responses={"default": {"model": ErrorResponse, "description": "Error"}},
    )
    app.state.settings = settings
    app.state.initialized = False

    register_middleware(app, settings)
    register_error_handlers(app)
    app.include_router(api_router)
    app.state.mcp_server = create_mcp_server(app)
    app.router.routes.append(Route("/mcp", create_mcp_app(app, app.state.mcp_server)))
    return app

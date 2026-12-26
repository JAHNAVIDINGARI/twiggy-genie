"""Database connections and sessions.

Rules for code that uses a session:

- The service handling a request owns the transaction: ``async with session.begin(): ...``.
  It commits when the block ends normally and rolls back when an exception leaves it.
- Nothing commits automatically. Work outside such a block is discarded.
- Each request gets its own session. Never share one between tasks.
- Do not retry writes blindly. See docs/DECISIONS.md.
"""

import asyncio
import logging
import ssl
from collections.abc import AsyncIterator
from typing import Annotated, Any

from fastapi import Depends, Request
from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.config import Settings

logger = logging.getLogger(__name__)


def connect_args(settings: Settings) -> dict[str, Any]:
    """Connection options shared by the app and migrations."""
    args: dict[str, Any] = {
        "timeout": settings.database_connect_timeout_seconds,
        "server_settings": {"application_name": "twiggy-genie"},
        "ssl": False,
    }
    if settings.database_uses_tls:
        # Checks both the server's certificate and its hostname.
        args["ssl"] = ssl.create_default_context(cafile=settings.database_ssl_ca_file)
    return args


def create_engine(settings: Settings) -> AsyncEngine:
    """Create the connection pool. No connection is opened until first use."""
    statement_timeout = settings.database_statement_timeout_seconds
    args = connect_args(settings)
    # PostgreSQL cancels a slow statement itself. The client limit is a little longer and
    # covers a server that has stopped responding.
    args["server_settings"]["statement_timeout"] = str(round(statement_timeout * 1000))
    args["command_timeout"] = statement_timeout + 2
    return create_async_engine(
        settings.database_url.get_secret_value(),
        pool_size=settings.database_pool_size,
        max_overflow=settings.database_max_overflow,
        pool_timeout=settings.database_pool_timeout_seconds,
        pool_recycle=settings.database_pool_recycle_seconds,
        pool_pre_ping=True,  # Replaces connections that died, for example in a restart.
        connect_args=args,
        echo=False,
        hide_parameters=True,
    )


class Database:
    """The connection pool of one running application."""

    def __init__(self, settings: Settings) -> None:
        self.engine = create_engine(settings)
        self.sessions = async_sessionmaker(self.engine, expire_on_commit=False)
        self._readiness_timeout = settings.database_readiness_timeout_seconds
        logger.info("database_initialized")

    async def ping(self) -> None:
        """Raise unless the database answers a trivial query in time."""
        async with asyncio.timeout(self._readiness_timeout):
            async with self.engine.connect() as connection:
                await connection.execute(text("SELECT 1"))

    async def is_available(self) -> bool:
        try:
            await self.ping()
        except Exception as exc:
            # The type only: messages can contain hostnames and usernames.
            logger.warning("database_unavailable", extra={"error_type": type(exc).__name__})
            return False
        return True

    async def close(self) -> None:
        await self.engine.dispose()
        logger.info("database_closed")


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    """Provide one session per request. Closing it rolls back anything uncommitted."""
    async with request.app.state.database.sessions() as session:
        yield session


# "function" closes the session before the response is sent, so a long stream or a slow
# client does not hold a database connection.
SessionDep = Annotated[AsyncSession, Depends(get_session, scope="function")]

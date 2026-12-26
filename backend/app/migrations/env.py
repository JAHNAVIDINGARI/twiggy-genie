"""Alembic entry point. Uses the same settings as the application."""

import asyncio
import logging

from alembic import context
from sqlalchemy import Connection, text
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from app.config import Settings
from app.database import connect_args
from app.logging import configure_logging
from app.models import Base

settings = Settings()


def run_offline() -> None:
    """Print SQL for review instead of running it (alembic upgrade head --sql)."""
    context.configure(dialect_name="postgresql", target_metadata=Base.metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        # Fail quickly instead of blocking the live application while waiting for a lock.
        # No statement timeout: building an index on a large table can take minutes.
        connection.execute(text("SET LOCAL lock_timeout = '5s'"))
        context.run_migrations()


async def run_online() -> None:
    engine = create_async_engine(
        settings.database_url.get_secret_value(),
        poolclass=NullPool,
        connect_args=connect_args(settings),
        hide_parameters=True,
    )
    try:
        async with engine.connect() as connection:
            await connection.run_sync(run_migrations)
    finally:
        await engine.dispose()


if context.is_offline_mode():
    # Logging stays off here, because it would mix log lines into the printed SQL.
    run_offline()
else:
    configure_logging(settings)
    logging.getLogger("alembic").setLevel(logging.INFO)
    asyncio.run(run_online())

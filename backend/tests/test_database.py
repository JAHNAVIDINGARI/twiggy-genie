"""Connections, sessions and transactions against real PostgreSQL."""

from collections.abc import AsyncIterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text
from sqlalchemy.exc import DBAPIError, IntegrityError

from app.config import Settings
from app.database import Database, SessionDep
from app.main import create_app
from app.models import City
from tests.factories import city

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


@pytest.fixture
async def database(database_url) -> AsyncIterator[Database]:
    """A pool with a single connection, so a leaked one makes the next use fail."""
    settings = Settings(
        env="test",
        database_url=database_url,
        database_pool_size=1,
        database_max_overflow=0,
        database_pool_timeout_seconds=1,
        database_statement_timeout_seconds=0.5,
    )
    database = Database(settings)
    yield database
    assert database.engine.pool.checkedout() == 0
    await database.close()


async def count_cities(database: Database, name: str) -> int:
    async with database.sessions() as session:
        return await session.scalar(select(func.count()).where(City.name == name))


async def test_connects_to_postgresql_16(database):
    await database.ping()
    async with database.sessions() as session:
        assert (await session.scalar(text("SHOW server_version"))).startswith("16.")


async def test_transaction_commits(database):
    async with database.sessions() as session, session.begin():
        session.add(city(name="Committed"))
    assert await count_cities(database, "Committed") == 1


async def test_failure_rolls_back_everything(database):
    with pytest.raises(IntegrityError):
        async with database.sessions() as session, session.begin():
            session.add(city(name="Rolled Back"))
            await session.flush()
            session.add(city(latitude=91))
    assert await count_cities(database, "Rolled Back") == 0


async def test_uncommitted_work_is_discarded(database):
    async with database.sessions() as session:
        session.add(city(name="Forgotten"))
        await session.flush()
    assert await count_cities(database, "Forgotten") == 0


async def test_connection_returns_to_the_pool_after_errors(database):
    for _ in range(3):  # With one connection, a leak would make the second round fail.
        with pytest.raises(RuntimeError):
            async with database.sessions() as session:
                await session.execute(text("SELECT 1"))
                raise RuntimeError
    await database.ping()


async def test_slow_statements_are_cancelled(database):
    async with database.sessions() as session:
        with pytest.raises(DBAPIError, match="statement timeout"):
            await session.execute(text("SELECT pg_sleep(5)"))
    await database.ping()


def test_each_request_gets_its_own_closed_session(database_url):
    app = create_app(Settings(env="test", database_url=database_url))
    sessions = []

    @app.get("/test/session")
    async def use_session(session: SessionDep, fail: bool = False) -> int:
        sessions.append(session)
        value = await session.scalar(text("SELECT 1"))
        if fail:
            raise RuntimeError
        return value

    with TestClient(app) as client:
        assert client.get("/health/ready").status_code == 200
        assert client.get("/test/session").json() == 1
        assert client.get("/test/session?fail=true").status_code == 500
        assert client.get("/test/session").json() == 1
        assert len({id(s) for s in sessions}) == 3
        assert not any(s.in_transaction() for s in sessions)
        assert app.state.database.engine.pool.checkedout() == 0


def test_database_errors_do_not_leak_values(app, database_url, read_logs):
    """PostgreSQL quotes the bad value in this error, so the log must hide the message."""
    database = Database(Settings(env="test", database_url=database_url))

    @app.get("/test/bad-query")
    async def bad_query(value: str) -> None:
        async with database.sessions() as session:
            await session.execute(
                text("SELECT CAST(CAST(:value AS text) AS integer)"), {"value": value}
            )

    with TestClient(app) as client:
        response = client.get("/test/bad-query?value=do-not-leak")
        client.portal.call(database.close)
    assert response.status_code == 500
    assert "do-not-leak" not in response.text
    log = next(line for line in read_logs() if line["event"] == "unexpected_error")
    assert "sqlstate=22P02" in log["exception"]
    assert "do-not-leak" not in str(read_logs())

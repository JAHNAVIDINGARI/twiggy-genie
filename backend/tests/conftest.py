import asyncio
import json
import logging
import os
import socket
import threading
import time
from collections.abc import Callable, Iterator
from io import StringIO
from pathlib import Path
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
import uvicorn
from alembic import command
from alembic.config import Config
from dotenv import dotenv_values
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import make_url, text
from sqlalchemy.ext.asyncio import create_async_engine

from app.config import ROOT_ENV_FILE, Settings
from app.database import Database
from app.logging import HANDLER_NAME
from app.main import create_app
from app.services.ingestion import ingest

ALLOWED_ORIGIN = "https://app.example.com"
# Never contacted: unit tests replace the database check.
FAKE_DATABASE_URL = "postgresql+asyncpg://user:do-not-leak@database.invalid/none"
ADMIN_KEY = "only-for-tests-admin-key"
ROOT = Path(__file__).resolve().parents[2]
ALEMBIC_INI = ROOT / "backend" / "alembic.ini"
CITIES = ROOT / "data" / "cities.json"
DATASET = ROOT / "1797832421911-twiggy_genie_v1" / "twiggy_genie_v1"


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """Stop the developer's own environment and .env file from affecting tests."""
    for name in list(os.environ):
        if name.upper().startswith(
            ("APP_", "DATABASE_", "LLM_", "MCP_", "AGENT_", "ADMIN_", "OTEL_", "EMAIL_")
        ):
            monkeypatch.delenv(name)
    monkeypatch.setitem(Settings.model_config, "env_file", None)
    monkeypatch.setenv("DATABASE_URL", FAKE_DATABASE_URL)
    monkeypatch.setenv("AUTH_TOKEN_SECRET", "test-only-" * 5)
    monkeypatch.setenv("WEATHER_ENABLED", "false")  # Tests never use the internet.


@pytest.fixture
def ping(monkeypatch: pytest.MonkeyPatch) -> AsyncMock:
    """Stand-in for the database check. Succeeds unless a test changes side_effect."""
    mock = AsyncMock()
    monkeypatch.setattr(Database, "ping", mock)
    return mock


@pytest.fixture
def app(ping: AsyncMock) -> FastAPI:
    return create_app(Settings(env="test", cors_origins=(ALLOWED_ORIGIN,), simulator_enabled=False))


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def read_logs(app: FastAPI) -> Callable[[], list[dict]]:
    """Return the app's log lines so far. Every line must be valid JSON."""
    stream = StringIO()
    handlers = [h for h in logging.getLogger().handlers if h.get_name() == HANDLER_NAME]
    assert len(handlers) == 1
    handlers[0].setStream(stream)
    return lambda: [json.loads(line) for line in stream.getvalue().splitlines()]


# ---- Real PostgreSQL ----


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def check_test_server(url: str) -> str:
    """Refuse any server that is not on this machine."""
    if make_url(url).host not in ("localhost", "127.0.0.1", "::1"):
        pytest.fail("TEST_DATABASE_URL must point to a server on this machine")
    return url


@pytest.fixture(scope="session")
def test_server_url() -> str:
    url = os.getenv("TEST_DATABASE_URL") or dotenv_values(ROOT_ENV_FILE).get("TEST_DATABASE_URL")
    if url:
        return check_test_server(url)
    if os.getenv("CI"):
        pytest.fail("TEST_DATABASE_URL must be set in CI")
    pytest.skip("TEST_DATABASE_URL is not set")


async def execute_on_server(server_url: str, statement: str) -> None:
    engine = create_async_engine(server_url, isolation_level="AUTOCOMMIT")
    try:
        async with engine.connect() as connection:
            await connection.execute(text(statement))
    finally:
        await engine.dispose()


@pytest.fixture(scope="session")
def new_database(test_server_url: str) -> Iterator[Callable[[], str]]:
    """Create empty databases with random names and drop them at the end.

    Tests only ever change databases created here, so existing data is safe.
    """
    created: list[str] = []

    def create() -> str:
        name = f"twiggy_test_{uuid4().hex}"
        asyncio.run(execute_on_server(test_server_url, f'CREATE DATABASE "{name}"'))
        created.append(name)
        return make_url(test_server_url).set(database=name).render_as_string(hide_password=False)

    yield create
    for name in created:
        asyncio.run(execute_on_server(test_server_url, f'DROP DATABASE "{name}" WITH (FORCE)'))


def run_alembic(url: str, action: Callable[..., None], *args: str) -> None:
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("DATABASE_URL", url)
        patch.setenv("DATABASE_SSL_MODE", "disable")
        patch.setenv("APP_ENV", "test")
        patch.setenv("AUTH_TOKEN_SECRET", "test-only-" * 5)
        action(Config(ALEMBIC_INI), *args)


@pytest.fixture(scope="session")
def database_url(new_database: Callable[[], str]) -> str:
    """A temporary database with all migrations applied."""
    url = new_database()
    run_alembic(url, command.upgrade, "head")
    return url


def read_dataset() -> tuple[list[dict], list[dict], list[dict]]:
    files = (CITIES, DATASET / "restaurants.json", DATASET / "dishes.json")
    cities, restaurants, dishes = (json.loads(f.read_text("utf-8")) for f in files)
    return cities, restaurants, dishes


def make_settings(url: str, **changes) -> Settings:
    """Settings for session fixtures, which run before the environment is cleaned."""
    values = {"env": "test", "database_ssl_mode": "disable", "auth_token_secret": "test-only-" * 5}
    values |= {"weather_enabled": False, "admin_key": ADMIN_KEY}
    return Settings(_env_file=None, database_url=url, **values | changes)


def run_sql(url: str, statement: str, **values) -> None:
    async def execute() -> None:
        engine = create_async_engine(url)
        async with engine.begin() as connection:
            await connection.execute(text(statement), values)
        await engine.dispose()

    asyncio.run(execute())


@pytest.fixture(scope="session")
def seeded_url(new_database: Callable[[], str]) -> str:
    """A temporary database with the competition dataset."""
    url = new_database()
    run_alembic(url, command.upgrade, "head")

    async def seed() -> None:
        database = Database(make_settings(url))
        async with database.sessions() as session, session.begin():
            report = await ingest(session, *read_dataset())
            assert not report.rejected
        await database.close()

    asyncio.run(seed())
    return url


@pytest.fixture(scope="session")
def live_app(seeded_url: str) -> Iterator[FastAPI]:
    """The app on a real port, so tests use real HTTP and the real MCP client."""
    with socket.create_server(("127.0.0.1", 0)) as probe:
        port = probe.getsockname()[1]
    limits = {f"rate_limit_{n}": 100_000 for n in ("auth", "eval_token", "mcp", "chat", "admin")}
    app = create_app(make_settings(seeded_url, port=port, simulator_step_seconds=0.5, **limits))
    server = uvicorn.Server(uvicorn.Config(app, port=port, log_config=None))
    thread = threading.Thread(target=server.run)
    thread.start()
    deadline = time.monotonic() + 15
    while not server.started:
        assert thread.is_alive() and time.monotonic() < deadline, "the app did not start"
        time.sleep(0.05)
    yield app
    server.should_exit = True
    thread.join(15)


@pytest.fixture(scope="session")
def live_url(live_app: FastAPI) -> str:
    return f"http://127.0.0.1:{live_app.state.settings.port}"


@pytest.fixture
def paused_delivery(live_app: FastAPI) -> Iterator[None]:
    """Orders placed during this test stay PLACED, however slow the machine is."""
    settings = live_app.state.settings
    before = settings.simulator_step_seconds
    object.__setattr__(settings, "simulator_step_seconds", 9999)
    yield
    object.__setattr__(settings, "simulator_step_seconds", before)

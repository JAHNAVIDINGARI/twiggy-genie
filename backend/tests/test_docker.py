"""Outage, recovery and persistence with real containers.

Uses its own Compose project, port and volume, never the development ones.
Run with RUN_DOCKER_TESTS=1.
"""

import asyncio
import os
import secrets
import socket
import subprocess
import time
from pathlib import Path

import pytest
from alembic import command
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.config import Settings
from app.database import Database
from app.main import create_app
from tests.conftest import run_alembic

pytestmark = [
    pytest.mark.docker,
    pytest.mark.skipif(not os.getenv("RUN_DOCKER_TESTS"), reason="RUN_DOCKER_TESTS is not set"),
]

COMPOSE_FILE = Path(__file__).resolve().parents[2] / "docker-compose.yml"


@pytest.fixture
def server():
    with socket.create_server(("127.0.0.1", 0)) as probe:
        port = probe.getsockname()[1]
    password = secrets.token_hex(16)
    project = f"twiggy-test-{secrets.token_hex(4)}"
    env = os.environ | {
        "POSTGRES_USER": "twiggy",
        "POSTGRES_PASSWORD": password,
        "POSTGRES_DB": "twiggy",
        "POSTGRES_PORT": str(port),
    }

    def compose(*args: str) -> None:
        files = ["-f", str(COMPOSE_FILE), "-p", project]
        subprocess.run(  # noqa: S603
            ["docker", "compose", *files, *args],  # noqa: S607
            env=env,
            check=True,
            capture_output=True,
            timeout=90,
        )

    try:
        compose("up", "-d", "--wait", "postgres")
        yield compose, f"postgresql+asyncpg://twiggy:{password}@127.0.0.1:{port}/twiggy"
    finally:
        compose("down", "-v")  # Deletes only this test's own volume.


def run_sql(url: str, statement: str) -> int:
    async def execute() -> int:
        database = Database(Settings(env="test", database_url=url))
        try:
            async with database.sessions() as session, session.begin():
                return (await session.execute(text(statement))).rowcount
        finally:
            await database.close()

    return asyncio.run(execute())


def wait_until_ready(client: TestClient) -> None:
    deadline = time.monotonic() + 20
    while client.get("/health/ready").status_code != 200:
        assert time.monotonic() < deadline, "readiness did not recover"
        time.sleep(0.2)


def test_outage_recovery_and_persistence(server):
    compose, url = server
    run_alembic(url, command.upgrade, "head")
    run_sql(url, "INSERT INTO allergens (code, display_name) VALUES ('sesame', 'Sesame')")

    app = create_app(Settings(env="test", database_url=url))
    with TestClient(app) as client:
        assert client.get("/health/ready").status_code == 200

        compose("stop", "-t", "5", "postgres")
        assert client.get("/health/ready").status_code == 503
        assert client.get("/health/live").status_code == 200

        compose("start", "postgres")
        wait_until_ready(client)

        compose("down")  # Removes the container but keeps the volume.
        assert client.get("/health/ready").status_code == 503
        compose("up", "-d", "--wait", "postgres")
        wait_until_ready(client)

    assert run_sql(url, "SELECT 1 FROM allergens WHERE code = 'sesame'") == 1

"""Readiness behaviour that does not need a real database."""

import socket
import time

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


def test_readiness_follows_the_database_and_recovers(client, ping, read_logs):
    assert client.get("/health/ready").status_code == 200

    ping.side_effect = ConnectionRefusedError("do-not-leak.internal:5432")
    response = client.get("/health/ready")
    assert response.status_code == 503
    assert response.json() == {"status": "not_ready"}
    assert client.get("/health/live").status_code == 200

    ping.side_effect = None
    assert client.get("/health/ready").status_code == 200

    failures = [line for line in read_logs() if line["event"] == "database_unavailable"]
    assert [line["error_type"] for line in failures] == ["ConnectionRefusedError"]
    assert "do-not-leak" not in str(read_logs())


def test_app_starts_while_the_database_is_down(app, ping):
    ping.side_effect = ConnectionRefusedError
    with TestClient(app) as client:
        assert client.get("/health/live").status_code == 200
        assert client.get("/health/ready").status_code == 503


def test_readiness_does_not_wait_for_a_silent_database():
    """The server accepts the connection but never answers."""
    with socket.create_server(("127.0.0.1", 0)) as silent:
        url = f"postgresql+asyncpg://user@127.0.0.1:{silent.getsockname()[1]}/db"
        settings = Settings(env="test", database_url=url, database_readiness_timeout_seconds=0.3)
        with TestClient(create_app(settings)) as client:
            started = time.perf_counter()
            assert client.get("/health/ready").status_code == 503
            assert time.perf_counter() - started < 1.5
            assert client.get("/health/live").status_code == 200


def test_database_lifecycle_is_logged(app, read_logs):
    with TestClient(app):
        pass
    events = [line["event"] for line in read_logs()]
    assert events == [
        "database_initialized",
        "application_started",
        "database_closed",
        "application_stopped",
    ]

import json
import subprocess
import sys

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from tests.conftest import ALLOWED_ORIGIN


def test_app_uses_the_supplied_settings():
    app = create_app(Settings(env="test", name="Custom", version="9.9.9"))
    assert (app.title, app.version) == ("Custom", "9.9.9")


def test_importing_the_app_does_not_configure_logging():
    code = "import logging, app.main; print(len(logging.getLogger().handlers))"
    result = subprocess.run(  # noqa: S603
        [sys.executable, "-c", code], capture_output=True, text=True, check=True
    )
    assert result.stdout.strip() == "0"


def test_live(client):
    response = client.get("/health/live")
    assert response.status_code == 200
    assert response.json() == {"status": "alive"}


def test_ready_after_startup(client):
    response = client.get("/health/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ready"}


def test_not_ready_before_startup_or_after_shutdown(app):
    client = TestClient(app)  # Without "with", startup does not run.
    before = client.get("/health/ready")
    assert before.status_code == 503
    assert before.json() == {"status": "not_ready"}
    assert client.get("/health/live").status_code == 200

    with client:
        assert client.get("/health/ready").status_code == 200
    assert client.get("/health/ready").status_code == 503


@pytest.mark.parametrize("path", ["/docs", "/redoc", "/openapi.json"])
def test_docs_follow_the_environment(path):
    assert TestClient(create_app(Settings(env="test"))).get(path).status_code == 200
    production = Settings(env="production")
    assert TestClient(create_app(production)).get(path).status_code == 404
    enabled = Settings(env="production", docs_enabled=True)
    assert TestClient(create_app(enabled)).get(path).status_code == 200


def test_cors_allows_a_listed_origin(client):
    response = client.get("/health/live", headers={"Origin": ALLOWED_ORIGIN})
    assert response.headers["access-control-allow-origin"] == ALLOWED_ORIGIN
    assert response.headers["access-control-expose-headers"] == "X-Request-ID, Mcp-Session-Id"
    assert "access-control-allow-credentials" not in response.headers


def test_cors_ignores_an_unlisted_origin(client):
    response = client.get("/health/live", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in response.headers


@pytest.mark.parametrize(
    ("origin", "status"), [(ALLOWED_ORIGIN, 200), ("https://evil.example", 400)]
)
def test_cors_preflight(client, origin, status):
    response = client.options(
        "/health/live",
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "Authorization",
        },
    )
    assert response.status_code == status
    assert response.headers.get("access-control-allow-origin") == (
        origin if status == 200 else None
    )
    assert "X-Request-ID" in response.headers


def test_openapi_documents_the_real_error_format(client):
    schema = json.dumps(client.get("/openapi.json").json())
    assert "ErrorResponse" in schema
    assert "HTTPValidationError" not in schema

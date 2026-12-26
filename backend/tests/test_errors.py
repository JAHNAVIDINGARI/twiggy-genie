import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from app.config import Settings
from app.errors import AppError
from app.main import create_app
from tests.conftest import ALLOWED_ORIGIN

SECRET = "do-not-leak"  # noqa: S105


class KitchenClosedError(AppError):
    status_code = 409
    code = "KITCHEN_CLOSED"
    public_message = "The kitchen is closed."
    headers = {"Retry-After": "60"}


def add_failing_routes(app: FastAPI) -> None:
    """These routes exist only in tests."""

    @app.get("/test/app-error")
    async def app_error():
        raise KitchenClosedError(SECRET)

    @app.get("/test/http-error")
    async def http_error():
        raise HTTPException(401, detail=SECRET, headers={"WWW-Authenticate": "Bearer"})

    @app.get("/test/validation")
    async def validation(value: int):
        return value

    @app.get("/test/crash")
    async def crash():
        raise RuntimeError(SECRET)


@pytest.fixture
def failing_client(app):
    add_failing_routes(app)
    with TestClient(app) as client:
        yield client


@pytest.mark.parametrize(
    ("path", "status", "code", "message"),
    [
        ("/test/app-error", 409, "KITCHEN_CLOSED", "The kitchen is closed."),
        ("/test/http-error", 401, "UNAUTHORIZED", "Unauthorized"),
        (
            f"/test/validation?value={SECRET}",
            422,
            "VALIDATION_ERROR",
            "The request data is invalid.",
        ),
        ("/test/crash", 500, "INTERNAL_ERROR", "An unexpected error occurred."),
        ("/missing", 404, "NOT_FOUND", "Not Found"),
    ],
)
def test_errors_share_one_safe_format(failing_client, path, status, code, message):
    response = failing_client.get(path, headers={"X-Request-ID": "trace-12345"})
    assert response.status_code == status
    assert response.json() == {
        "error": {"code": code, "message": message, "request_id": "trace-12345"}
    }
    assert response.headers["X-Request-ID"] == "trace-12345"
    assert SECRET not in response.text


def test_error_headers_are_kept(failing_client):
    assert failing_client.get("/test/app-error").headers["Retry-After"] == "60"
    assert failing_client.get("/test/http-error").headers["WWW-Authenticate"] == "Bearer"
    assert failing_client.post("/health/live").headers["Allow"] == "GET"


def test_crash_is_logged_with_diagnostics(failing_client, read_logs):
    response = failing_client.get("/test/crash")
    log = next(line for line in read_logs() if line["event"] == "unexpected_error")
    assert log["level"] == "ERROR"
    assert "RuntimeError" in log["exception"]
    assert log["request_id"] == response.json()["error"]["request_id"]


def test_browser_can_read_a_500_response(failing_client):
    response = failing_client.get("/test/crash", headers={"Origin": ALLOWED_ORIGIN})
    assert response.status_code == 500
    assert response.headers["access-control-allow-origin"] == ALLOWED_ORIGIN


def test_debug_mode_does_not_expose_details():
    app = create_app(Settings(env="test", debug=True))
    add_failing_routes(app)
    response = TestClient(app).get("/test/crash")
    assert response.status_code == 500
    assert SECRET not in response.text


def test_no_test_routes_in_the_real_app():
    paths = create_app(Settings(env="test")).openapi()["paths"]
    assert not [path for path in paths if "test" in path]

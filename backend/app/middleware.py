"""Pure ASGI middleware. Messages pass straight through, so streaming is never buffered."""

import logging
import re
import time
from urllib.parse import quote
from uuid import uuid4

from fastapi import FastAPI
from starlette.datastructures import Headers, MutableHeaders
from starlette.middleware.cors import CORSMiddleware
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.config import Settings
from app.errors import internal_error_response
from app.logging import request_id_var
from app.telemetry import HTTP, tracer

logger = logging.getLogger(__name__)

REQUEST_ID_HEADER = "X-Request-ID"
VALID_REQUEST_ID = re.compile(r"[A-Za-z0-9_-]{8,64}")
MAX_LOGGED_PATH = 256


def sanitize_path(path: str) -> str:
    """Escape control characters, which could forge log lines, and limit the length."""
    return quote(path[:MAX_LOGGED_PATH], safe="/:@-._~")[:MAX_LOGGED_PATH]


def route_of(scope: Scope) -> str:
    """The route's pattern, not the real path, so the number of metrics stays small."""
    return getattr(scope.get("route"), "path", "unknown")


class RequestContextMiddleware:
    """Gives each request an ID and logs its result."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        supplied = Headers(scope=scope).get(REQUEST_ID_HEADER, "")
        request_id = supplied if VALID_REQUEST_ID.fullmatch(supplied) else str(uuid4())
        token = request_id_var.set(request_id)
        started = time.perf_counter()
        status_code: int | None = None
        event = "request_aborted"

        async def send_with_request_id(message: Message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = message["status"]
                MutableHeaders(scope=message)[REQUEST_ID_HEADER] = request_id
            await send(message)

        try:
            with tracer.start_as_current_span(f"HTTP {scope['method']}") as span:
                await self.app(scope, receive, send_with_request_id)
                span.set_attributes({"http.route": route_of(scope), "request_id": request_id})
            event = "request_completed"
        finally:
            seconds = time.perf_counter() - started
            HTTP.labels(scope["method"], route_of(scope), status_code or 0).observe(seconds)
            logger.info(
                event,
                extra={
                    "method": scope["method"],
                    "path": sanitize_path(scope["path"]),
                    "status_code": status_code,
                    "duration_ms": round(seconds * 1000, 2),
                },
            )
            request_id_var.reset(token)


class UnexpectedErrorMiddleware:
    """Logs unexpected exceptions and returns a generic 500 response."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        response_started = False

        async def track_start(message: Message) -> None:
            nonlocal response_started
            response_started = response_started or message["type"] == "http.response.start"
            await send(message)

        try:
            await self.app(scope, receive, track_start)
        except Exception:
            logger.exception("unexpected_error")
            if response_started:
                raise  # Too late for a 500. Let the server close the connection.
            await internal_error_response()(scope, receive, send)


def register_middleware(app: FastAPI, settings: Settings) -> None:
    """The last one added runs first: request context, then CORS, then error handling.

    CORS must wrap error handling. Otherwise browsers could not read 500 responses.
    """
    app.add_middleware(UnexpectedErrorMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins,
        allow_credentials=settings.cors_allow_credentials,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=[
            "Authorization",
            "Content-Type",
            REQUEST_ID_HEADER,
            "Mcp-Session-Id",
            "Mcp-Protocol-Version",
        ],
        expose_headers=[REQUEST_ID_HEADER, "Mcp-Session-Id"],
    )
    app.add_middleware(RequestContextMiddleware)

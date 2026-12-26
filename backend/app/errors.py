"""Turns every REST failure into the same safe JSON format.

Future MCP endpoints must report errors the way the MCP protocol defines, not with these bodies.
"""

from collections.abc import Mapping
from http import HTTPStatus

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from app.logging import request_id_var
from app.schemas import ErrorBody, ErrorResponse


class AppError(Exception):
    """Base class for expected failures.

    Subclasses set a stable code and a message that is safe to show to users.
    Text passed to the constructor is for logs only and is never sent to the client.
    """

    status_code: int = 400
    code: str = "APPLICATION_ERROR"
    public_message: str = "The request could not be completed."
    headers: Mapping[str, str] | None = None


class DomainError(AppError):
    """A business rule said no. The message is shown to the user, so it must be safe."""

    def __init__(self, code: str, message: str, status_code: int = 422) -> None:
        super().__init__(message)
        self.code = code
        self.public_message = message
        self.status_code = status_code


def error_response(
    status_code: int, code: str, message: str, headers: Mapping[str, str] | None = None
) -> JSONResponse:
    body = ErrorResponse(
        error=ErrorBody(code=code, message=message, request_id=request_id_var.get())
    )
    return JSONResponse(body.model_dump(), status_code=status_code, headers=headers)


def internal_error_response() -> JSONResponse:
    return error_response(500, "INTERNAL_ERROR", "An unexpected error occurred.")


async def handle_app_error(request: Request, exc: AppError) -> JSONResponse:
    return error_response(exc.status_code, exc.code, exc.public_message, exc.headers)


async def handle_http_error(request: Request, exc: HTTPException) -> Response:
    if exc.status_code < 200 or exc.status_code in (204, 304):
        return Response(status_code=exc.status_code, headers=exc.headers)  # No body allowed.
    # exc.detail is not sent: it may hold internal information. Use AppError for custom messages.
    try:
        status = HTTPStatus(exc.status_code)
        code, message = status.name, status.phrase
    except ValueError:
        code, message = f"HTTP_{exc.status_code}", "The request failed."
    return error_response(exc.status_code, code, message, exc.headers)


async def handle_validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
    # exc.errors() contains the submitted values, so it is neither returned nor logged.
    return error_response(422, "VALIDATION_ERROR", "The request data is invalid.")


def register_error_handlers(app: FastAPI) -> None:
    """Unexpected exceptions are handled by UnexpectedErrorMiddleware instead."""
    app.add_exception_handler(AppError, handle_app_error)
    app.add_exception_handler(HTTPException, handle_http_error)
    app.add_exception_handler(RequestValidationError, handle_validation_error)

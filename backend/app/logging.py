"""Logging setup: readable text in development, one JSON object per line elsewhere."""

import json
import logging
import sys
import traceback
from contextvars import ContextVar
from datetime import UTC, datetime

from app.config import Settings

request_id_var: ContextVar[str | None] = ContextVar("request_id", default=None)

HANDLER_NAME = "twiggy-genie"

# Other extra fields are dropped, so nothing sensitive is logged by accident.
EXTRA_FIELDS = ("method", "path", "status_code", "duration_ms", "error_type")


def _timestamp(record: logging.LogRecord) -> str:
    return datetime.fromtimestamp(record.created, UTC).isoformat(timespec="milliseconds")


def _describe(exc: BaseException) -> str:
    """Name an exception. Database messages are hidden because they can quote row values."""
    if type(exc).__module__.partition(".")[0] not in ("sqlalchemy", "asyncpg"):
        return "".join(traceback.format_exception_only(exc))
    parts = [type(exc).__name__, "(message hidden)"]
    for name in ("sqlstate", "constraint_name"):
        if value := getattr(exc, name, None):
            parts.append(f"{name}={value}")
    return " ".join(parts) + "\n"


def format_traceback(exc: BaseException) -> str:
    """Format an exception and its causes, oldest first, like Python does."""
    parts: list[str] = []
    seen: set[int] = set()
    current: BaseException | None = exc
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        text = "".join(traceback.format_tb(current.__traceback__)) + _describe(current)
        if isinstance(current, BaseExceptionGroup):
            text += "".join(f"\nIn group:\n{format_traceback(e)}\n" for e in current.exceptions)
        parts.append(text)
        hidden = current.__suppress_context__
        current = current.__cause__ or (None if hidden else current.__context__)
    return "\nThen:\n".join(reversed(parts)).rstrip()


class JsonFormatter(logging.Formatter):
    def __init__(self, service: str, environment: str) -> None:
        super().__init__()
        self.context = {"service": service, "environment": environment}

    def format(self, record: logging.LogRecord) -> str:
        entry = {
            "timestamp": _timestamp(record),
            "level": record.levelname,
            "event": record.getMessage(),
            "logger": record.name,
            **self.context,
            "request_id": request_id_var.get(),
        }
        entry |= {f: getattr(record, f) for f in EXTRA_FIELDS if hasattr(record, f)}
        if record.exc_info and record.exc_info[1]:
            entry["exception"] = format_traceback(record.exc_info[1])
        return json.dumps(entry, default=str)


class TextFormatter(logging.Formatter):
    def __init__(self, service: str, environment: str) -> None:
        super().__init__()
        self.context = f"{service}/{environment}"

    def format(self, record: logging.LogRecord) -> str:
        parts = [_timestamp(record), f"{record.levelname:<7}", f"[{self.context}]"]
        parts.append(record.getMessage())
        parts += [f"{f}={getattr(record, f)}" for f in EXTRA_FIELDS if hasattr(record, f)]
        if request_id := request_id_var.get():
            parts.append(f"request_id={request_id}")
        line = " ".join(parts)
        if record.exc_info and record.exc_info[1]:
            line += "\n" + format_traceback(record.exc_info[1])
        return line


def configure_logging(settings: Settings) -> None:
    """Install one handler for the process. Safe to call more than once."""
    formatter = TextFormatter if settings.env == "development" else JsonFormatter
    handler = logging.StreamHandler(sys.stdout)
    handler.set_name(HANDLER_NAME)
    handler.setFormatter(formatter(settings.name, settings.env))

    root = logging.getLogger()
    for existing in root.handlers[:]:
        if existing.get_name() == HANDLER_NAME:
            root.removeHandler(existing)
    root.addHandler(handler)

    # Libraries log only problems: some, such as HTTP clients, log full URLs at INFO.
    root.setLevel(logging.WARNING)
    logging.getLogger("app").setLevel(settings.log_level)

    for name in ("uvicorn", "uvicorn.error"):
        logger = logging.getLogger(name)
        logger.handlers.clear()
        logger.propagate = True
        logger.setLevel(settings.log_level)
    # Uvicorn's access log includes query strings. RequestContextMiddleware replaces it.
    logging.getLogger("uvicorn.access").disabled = True

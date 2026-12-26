import logging

from sqlalchemy.exc import IntegrityError

from app.config import Settings
from app.logging import HANDLER_NAME, configure_logging, format_traceback
from app.main import create_app


def our_handlers() -> list[logging.Handler]:
    return [h for h in logging.getLogger().handlers if h.get_name() == HANDLER_NAME]


def test_repeated_setup_does_not_duplicate_handlers():
    create_app(Settings(env="test"))
    create_app(Settings(env="test"))
    assert len(our_handlers()) == 1


def test_development_logs_are_readable():
    configure_logging(Settings(env="development"))
    record = logging.LogRecord("app", logging.INFO, "", 0, "request_completed", None, None)
    record.path = "/health/live"
    record.password = "do-not-leak"  # noqa: S105
    line = our_handlers()[0].format(record)
    assert "INFO    [Twiggy Genie API/development] request_completed path=/health/live" in line
    assert "do-not-leak" not in line


def test_tracebacks_hide_database_messages_but_keep_others():
    # Built at runtime because tracebacks quote the source line.
    secret = "-".join(["do", "not", "leak"])
    try:
        try:
            raise IntegrityError("INSERT", {}, Exception(secret))
        except IntegrityError as cause:
            raise RuntimeError("could not save") from cause
    except RuntimeError as exc:
        output = format_traceback(exc)
    assert "IntegrityError (message hidden)" in output
    assert "RuntimeError: could not save" in output
    assert "test_logging.py" in output
    assert secret not in output

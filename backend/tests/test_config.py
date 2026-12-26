import pytest
from pydantic import ValidationError

from app.config import Settings
from tests.conftest import FAKE_DATABASE_URL


def test_development_defaults():
    settings = Settings()
    assert settings.env == "development"
    assert settings.debug is False
    assert settings.allowed_origins == ("http://localhost:3000",)
    assert settings.docs_available is True


def test_environment_overrides_env_file_which_overrides_defaults(monkeypatch, tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text("APP_NAME=from-file\nAPP_PORT=9000\n")
    monkeypatch.setenv("APP_PORT", "9001")
    settings = Settings(_env_file=env_file)
    assert (settings.name, settings.port, settings.log_level) == ("from-file", 9001, "INFO")


def test_comma_separated_origins(monkeypatch):
    monkeypatch.setenv("APP_CORS_ORIGINS", "https://a.example, https://b.example")
    assert Settings().allowed_origins == ("https://a.example", "https://b.example")


def test_empty_variables_use_defaults(monkeypatch):
    monkeypatch.setenv("APP_LOG_LEVEL", "")
    monkeypatch.setenv("APP_CORS_ORIGINS", "")
    assert Settings().log_level == "INFO"
    assert Settings().allowed_origins == ("http://localhost:3000",)


def test_production_is_safe_by_default():
    settings = Settings(env="production")
    assert settings.allowed_origins == ()
    assert settings.docs_available is False


@pytest.mark.parametrize(
    ("unsafe", "message"),
    [
        ({"debug": True}, "debug mode"),
        ({"cors_origins": ("*",)}, "listed explicitly"),
        ({"cors_origins": ("*",), "cors_allow_credentials": True}, "credentials"),
        ({"cors_origins": ("http://app.example.com",)}, "https"),
    ],
)
def test_production_rejects_unsafe_settings(unsafe, message):
    with pytest.raises(ValidationError, match=message):
        Settings(env="production", **unsafe)


def test_wildcard_with_credentials_is_rejected_everywhere():
    with pytest.raises(ValidationError, match="credentials"):
        Settings(env="development", cors_origins=("*",), cors_allow_credentials=True)


@pytest.mark.parametrize(
    "invalid",
    [
        {"env": "staging"},
        {"log_level": "LOUD"},
        {"port": 0},
        {"cors_origins": ("example.com",)},
        {"cors_origins": ("https://example.com/path",)},
    ],
)
def test_invalid_values_are_rejected(invalid):
    with pytest.raises(ValidationError):
        Settings(**invalid)


def test_errors_do_not_print_the_configured_value():
    with pytest.raises(ValidationError) as error:
        Settings(log_level="do-not-leak")
    assert "do-not-leak" not in str(error.value)


def test_database_defaults():
    settings = Settings()
    assert settings.database_pool_size == 5
    assert settings.database_max_overflow == 5
    assert settings.database_pool_timeout_seconds == 5
    assert settings.database_pool_recycle_seconds == 1800
    assert settings.database_connect_timeout_seconds == 5
    assert settings.database_statement_timeout_seconds == 10
    assert settings.database_readiness_timeout_seconds == 2


def test_database_settings_come_from_the_environment(monkeypatch):
    monkeypatch.setenv("DATABASE_POOL_SIZE", "12")
    assert Settings().database_pool_size == 12


def test_database_url_is_required(monkeypatch):
    monkeypatch.delenv("DATABASE_URL")
    with pytest.raises(ValidationError, match="DATABASE_URL"):
        Settings()


@pytest.mark.parametrize(
    "url",
    [
        "not-a-url-do-not-leak",
        "postgresql://user:do-not-leak@host/db",
        "postgresql+asyncpg://user:do-not-leak@host:bad-port/db",
        "postgresql+asyncpg://user:do-not-leak@host",
        "postgresql+asyncpg://user:do-not-leak@host/db?ssl=disable",
    ],
)
def test_invalid_database_urls_are_rejected_without_leaking(url):
    with pytest.raises(ValidationError) as error:
        Settings(database_url=url)
    assert "do-not-leak" not in str(error.value)


def test_database_password_is_hidden_when_settings_are_printed():
    settings = Settings()
    assert settings.database_url.get_secret_value() == FAKE_DATABASE_URL
    for text in (repr(settings), str(settings), settings.model_dump_json()):
        assert "do-not-leak" not in text


def test_production_requires_verified_tls():
    assert Settings(env="production").database_uses_tls is True
    assert Settings(env="development").database_uses_tls is False
    with pytest.raises(ValidationError, match="must use TLS"):
        Settings(env="production", database_ssl_mode="disable")

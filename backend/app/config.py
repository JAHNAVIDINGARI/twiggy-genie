"""Application settings.

Priority, highest first: environment variables, the .env file in the project root, defaults.
Application variables start with APP_, database variables with DATABASE_.
"""

import re
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, FilePath, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError

# An absolute path, so the same file is found from any working directory.
ROOT_ENV_FILE = Path(__file__).resolve().parents[2] / ".env"

ORIGIN = re.compile(r"https?://[A-Za-z0-9.-]+(:\d{1,5})?")
LOCAL_FRONTEND = "http://localhost:3000"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="APP_",
        env_file=ROOT_ENV_FILE,
        env_ignore_empty=True,
        extra="ignore",
        frozen=True,
        # Lets code use field names although database variables have their own names.
        populate_by_name=True,
        # Startup errors must not print configured values, which may be secret.
        hide_input_in_errors=True,
    )

    name: str = Field(default="Twiggy Genie API", min_length=1)
    version: str = Field(default="0.1.0", min_length=1)
    env: Literal["development", "test", "production"] = "development"
    debug: bool = False
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    host: str = "127.0.0.1"
    port: int = Field(default=8000, ge=1, le=65535)

    # Comma-separated in the environment. Unset means the local frontend in development
    # and no origins anywhere else.
    cors_origins: Annotated[tuple[str, ...] | None, NoDecode] = None
    cors_allow_credentials: bool = False

    # Unset means on, except in production.
    docs_enabled: bool | None = None

    # SecretStr keeps the password out of logs and printed settings.
    database_url: SecretStr = Field(validation_alias="DATABASE_URL")
    # Unset means verify-full in production and disable elsewhere.
    database_ssl_mode: Literal["disable", "verify-full"] | None = Field(
        default=None, validation_alias="DATABASE_SSL_MODE"
    )
    # Needed only when the provider uses its own certificate authority.
    database_ssl_ca_file: FilePath | None = Field(
        default=None, validation_alias="DATABASE_SSL_CA_FILE"
    )
    database_pool_size: int = Field(default=5, ge=1, validation_alias="DATABASE_POOL_SIZE")
    database_max_overflow: int = Field(default=5, ge=0, validation_alias="DATABASE_MAX_OVERFLOW")
    database_pool_timeout_seconds: float = Field(
        default=5, gt=0, validation_alias="DATABASE_POOL_TIMEOUT_SECONDS"
    )
    database_pool_recycle_seconds: int = Field(
        default=1800, gt=0, validation_alias="DATABASE_POOL_RECYCLE_SECONDS"
    )
    database_connect_timeout_seconds: float = Field(
        default=5, gt=0, validation_alias="DATABASE_CONNECT_TIMEOUT_SECONDS"
    )
    database_statement_timeout_seconds: float = Field(
        default=10, ge=0.001, validation_alias="DATABASE_STATEMENT_TIMEOUT_SECONDS"
    )
    database_readiness_timeout_seconds: float = Field(
        default=2, gt=0, validation_alias="DATABASE_READINESS_TIMEOUT_SECONDS"
    )

    # Signs login tokens. Anyone who knows it can impersonate any user.
    auth_token_secret: SecretStr = Field(min_length=32, validation_alias="AUTH_TOKEN_SECRET")
    auth_token_ttl_seconds: int = Field(
        default=86400, ge=60, validation_alias="AUTH_TOKEN_TTL_SECONDS"
    )

    # Sends password reset links through Brevo. Without both, resets are off outside development.
    email_api_key: SecretStr | None = Field(default=None, validation_alias="EMAIL_API_KEY")
    email_from: str | None = Field(default=None, validation_alias="EMAIL_FROM")
    password_reset_ttl_seconds: int = Field(
        default=1800, ge=60, validation_alias="PASSWORD_RESET_TTL_SECONDS"
    )

    # Off switches for parts of the system.
    eval_token_enabled: bool = Field(default=True, validation_alias="EVAL_TOKEN_ENABLED")
    order_placement_enabled: bool = Field(default=True, validation_alias="ORDER_PLACEMENT_ENABLED")
    mcp_writes_enabled: bool = Field(default=True, validation_alias="MCP_WRITES_ENABLED")
    agent_enabled: bool = Field(default=True, validation_alias="AGENT_ENABLED")
    simulator_enabled: bool = Field(default=True, validation_alias="SIMULATOR_ENABLED")
    # Seconds between delivery steps in the simulation.
    simulator_step_seconds: float = Field(
        default=20, gt=0, validation_alias="SIMULATOR_STEP_SECONDS"
    )

    confirmation_ttl_seconds: int = Field(
        default=300, ge=1, validation_alias="CONFIRMATION_TTL_SECONDS"
    )
    # Orders above this need a second confirmation. In paise.
    high_value_limit_minor: int = Field(
        default=200_000, gt=0, validation_alias="HIGH_VALUE_LIMIT_MINOR"
    )
    # Requests per minute.
    rate_limit_auth: int = Field(default=20, gt=0, validation_alias="RATE_LIMIT_AUTH")
    rate_limit_eval_token: int = Field(default=120, gt=0, validation_alias="RATE_LIMIT_EVAL_TOKEN")
    rate_limit_mcp: int = Field(default=300, gt=0, validation_alias="RATE_LIMIT_MCP")
    rate_limit_admin: int = Field(default=60, gt=0, validation_alias="RATE_LIMIT_ADMIN")
    rate_limit_chat: int = Field(default=20, gt=0, validation_alias="RATE_LIMIT_CHAT")

    # The language model behind Genie. Without a provider, chat offers basic search only.
    llm_provider: Literal["anthropic", "openai_compatible"] | None = Field(
        default=None, validation_alias="LLM_PROVIDER"
    )
    llm_model: str | None = Field(default=None, validation_alias="LLM_MODEL")
    llm_api_key: SecretStr | None = Field(default=None, validation_alias="LLM_API_KEY")
    llm_base_url: str | None = Field(default=None, validation_alias="LLM_BASE_URL")
    llm_effort: Literal["low", "medium", "high"] = Field(
        default="low", validation_alias="LLM_EFFORT"
    )
    llm_max_tokens: int = Field(default=4000, ge=100, validation_alias="LLM_MAX_TOKENS")
    llm_timeout_seconds: float = Field(default=15, gt=0, validation_alias="LLM_TIMEOUT_SECONDS")
    llm_max_retries: int = Field(default=2, ge=0, le=5, validation_alias="LLM_MAX_RETRIES")
    # US dollars per million tokens. Known for the current Claude models.
    llm_input_price: float | None = Field(default=None, ge=0, validation_alias="LLM_INPUT_PRICE")
    llm_output_price: float | None = Field(default=None, ge=0, validation_alias="LLM_OUTPUT_PRICE")

    # Lets Genie consider the weather. Sends only city coordinates to Open-Meteo.
    weather_enabled: bool = Field(default=True, validation_alias="WEATHER_ENABLED")

    # Opens the admin page and /metrics. Without it, both are closed.
    admin_key: SecretStr | None = Field(default=None, min_length=24, validation_alias="ADMIN_KEY")
    # Address of an OpenTelemetry collector. Unset means no traces.
    otel_endpoint: str | None = Field(default=None, validation_alias="OTEL_EXPORTER_OTLP_ENDPOINT")

    # Where Genie finds the MCP server. Unset means this same app.
    mcp_server_url: str | None = Field(default=None, validation_alias="MCP_SERVER_URL")

    # Limits for one chat message.
    agent_max_tool_calls: int = Field(default=12, ge=1, validation_alias="AGENT_MAX_TOOL_CALLS")
    agent_max_steps: int = Field(default=20, ge=2, validation_alias="AGENT_MAX_STEPS")
    agent_timeout_seconds: float = Field(default=60, gt=0, validation_alias="AGENT_TIMEOUT_SECONDS")
    tool_timeout_seconds: float = Field(default=5, gt=0, validation_alias="TOOL_TIMEOUT_SECONDS")

    @field_validator("cors_origins", mode="before")
    @classmethod
    def split_origins(cls, value: object) -> object:
        if isinstance(value, str):
            return tuple(part.strip() for part in value.split(",") if part.strip())
        return value

    @field_validator("cors_origins")
    @classmethod
    def check_origins(cls, value: tuple[str, ...] | None) -> tuple[str, ...] | None:
        for origin in value or ():
            if origin != "*" and not ORIGIN.fullmatch(origin):
                raise ValueError(
                    "each CORS origin must look like https://example.com, with no path"
                )
        return value

    @field_validator("database_url")
    @classmethod
    def check_database_url(cls, value: SecretStr) -> SecretStr:
        try:
            url = make_url(value.get_secret_value())
        except (ArgumentError, ValueError):
            raise ValueError("DATABASE_URL is not a valid URL") from None
        if url.drivername != "postgresql+asyncpg":
            raise ValueError("DATABASE_URL must start with postgresql+asyncpg://")
        if not url.host or not url.database:
            raise ValueError("DATABASE_URL must include a host and a database name")
        if url.query:
            raise ValueError("DATABASE_URL cannot have ? options; use DATABASE_SSL_MODE for TLS")
        return value

    @model_validator(mode="after")
    def reject_unsafe_combinations(self) -> "Settings":
        origins = self.allowed_origins
        if "*" in origins and self.cors_allow_credentials:
            raise ValueError("CORS cannot allow every origin together with credentials")
        if self.env == "production":
            if self.debug:
                raise ValueError("debug mode is not allowed in production")
            if "*" in origins:
                raise ValueError("production CORS origins must be listed explicitly")
            if any(origin.startswith("http://") for origin in origins):
                raise ValueError("production CORS origins must use https")
            if not self.database_uses_tls:
                raise ValueError("production database connections must use TLS")
        return self

    @model_validator(mode="after")
    def check_email(self) -> "Settings":
        if bool(self.email_api_key) != bool(self.email_from):
            raise ValueError("EMAIL_API_KEY and EMAIL_FROM must be set together")
        return self

    @model_validator(mode="after")
    def check_llm(self) -> "Settings":
        if self.llm_provider == "anthropic":
            if not self.llm_api_key:
                raise ValueError("LLM_PROVIDER anthropic needs LLM_API_KEY")
            if not self.llm_model:
                object.__setattr__(self, "llm_model", "claude-opus-5-6")
        if self.llm_provider == "openai_compatible" and not (self.llm_model and self.llm_base_url):
            raise ValueError("LLM_PROVIDER openai_compatible needs LLM_MODEL and LLM_BASE_URL")
        return self

    @property
    def mcp_url(self) -> str:
        return self.mcp_server_url or f"http://127.0.0.1:{self.port}/mcp"

    @property
    def allowed_origins(self) -> tuple[str, ...]:
        if self.cors_origins is not None:
            return self.cors_origins
        return (LOCAL_FRONTEND,) if self.env == "development" else ()

    @property
    def web_url(self) -> str | None:
        """The web app's address, for links in emails: the first allowed origin."""
        return next((origin for origin in self.allowed_origins if origin != "*"), None)

    @property
    def email_enabled(self) -> bool:
        # In development, the email is written to the log instead.
        return bool(self.web_url and (self.email_api_key or self.env == "development"))

    @property
    def database_uses_tls(self) -> bool:
        if self.database_ssl_mode is not None:
            return self.database_ssl_mode == "verify-full"
        return self.env == "production"

    @property
    def docs_available(self) -> bool:
        if self.docs_enabled is not None:
            return self.docs_enabled
        return self.env != "production"

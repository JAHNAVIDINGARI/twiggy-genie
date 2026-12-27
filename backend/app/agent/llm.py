"""One way to call a language model, whichever company provides it.

The gateway adds what every call needs: a time limit, a few retries for temporary failures, and
a circuit breaker that stops calling a provider that keeps failing.
"""

import asyncio
import json
import logging
import time
from dataclasses import dataclass, field
from typing import Any, Protocol

import anthropic
import httpx2
from tenacity import AsyncRetrying, retry_if_exception_type, stop_after_attempt, wait_random

from app.config import Settings
from app.telemetry import COST, LLM, TOKENS, tracer

logger = logging.getLogger(__name__)

# US dollars per million input and output tokens.
KNOWN_PRICES = {
    "claude-opus-5-6": (4.0, 20.0),
    "claude-sonnet-5-6": (2.0, 10.0),
    "claude-haiku-5-5": (0.1, 0.5),
}


class TemporaryFailure(Exception):
    """Trying again may help: a timeout, a rate limit or a server error."""


class LLMUnavailable(Exception):
    """No answer from the model. The agent falls back to basic search."""


@dataclass(frozen=True)
class ToolCall:
    id: str
    name: str
    arguments: dict[str, Any]


@dataclass(frozen=True)
class Reply:
    text: str
    tool_calls: list[ToolCall] = field(default_factory=list)
    input_tokens: int = 0
    output_tokens: int = 0
    # The provider's own version of this message, sent back unchanged in the same turn.
    raw: Any = None


@dataclass(frozen=True)
class ToolResult:
    call_id: str
    text: str
    is_error: bool = False


@dataclass(frozen=True)
class Message:
    """Exactly one field is set."""

    user: str | None = None
    assistant: str | None = None
    reply: Reply | None = None
    results: tuple[ToolResult, ...] = ()


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    schema: dict[str, Any]


class Provider(Protocol):
    async def complete(
        self, system: str, messages: list[Message], tools: list[Tool], allow_tools: bool
    ) -> Reply: ...

    async def close(self) -> None: ...


class AnthropicProvider:
    def __init__(self, settings: Settings) -> None:
        self.model = settings.llm_model
        self.max_tokens = settings.llm_max_tokens
        self.effort = settings.llm_effort
        self.client = anthropic.AsyncAnthropic(
            api_key=settings.llm_api_key.get_secret_value(),
            base_url=settings.llm_base_url,
            max_retries=0,  # The gateway retries, so its breaker sees every failure.
            timeout=settings.llm_timeout_seconds,
        )

    async def complete(
        self, system: str, messages: list[Message], tools: list[Tool], allow_tools: bool
    ) -> Reply:
        try:
            response = await self.client.messages.create(
                model=self.model,
                max_tokens=self.max_tokens,
                system=system,
                messages=[self._convert(m) for m in messages],
                tools=[
                    {"name": t.name, "description": t.description, "input_schema": t.schema}
                    for t in tools
                ],
                tool_choice={"type": "auto" if allow_tools else "none"},
                cache_control={"type": "ephemeral"},
                output_config={"effort": self.effort},
            )
        except (
            anthropic.APIConnectionError,
            anthropic.RateLimitError,
            anthropic.InternalServerError,
        ) as exc:
            raise TemporaryFailure(type(exc).__name__) from exc
        except anthropic.APIStatusError as exc:
            raise LLMUnavailable(f"{type(exc).__name__} {exc.status_code}") from exc
        if response.stop_reason not in ("end_turn", "tool_use", "stop_sequence"):
            # Such as a refusal or a cut-off answer. Its tool calls must not run.
            raise LLMUnavailable(f"stopped: {response.stop_reason}")
        usage = response.usage
        return Reply(
            text="".join(b.text for b in response.content if b.type == "text").strip(),
            tool_calls=[
                ToolCall(b.id, b.name, dict(b.input))
                for b in response.content
                if b.type == "tool_use"
            ],
            input_tokens=usage.input_tokens
            + (usage.cache_creation_input_tokens or 0)
            + (usage.cache_read_input_tokens or 0),
            output_tokens=usage.output_tokens,
            raw=response.content,
        )

    @staticmethod
    def _convert(message: Message) -> dict[str, Any]:
        if message.reply:
            return {"role": "assistant", "content": message.reply.raw}
        if message.assistant is not None:
            return {"role": "assistant", "content": message.assistant}
        if message.results:
            blocks = [
                {
                    "type": "tool_result",
                    "tool_use_id": r.call_id,
                    "content": r.text,
                    "is_error": r.is_error,
                }
                for r in message.results
            ]
            return {"role": "user", "content": blocks}
        return {"role": "user", "content": message.user}

    async def close(self) -> None:
        await self.client.close()


class OpenAICompatibleProvider:
    """Any service with the /chat/completions API, such as OpenAI, Groq, Gemini or Ollama."""

    def __init__(self, settings: Settings) -> None:
        self.model = settings.llm_model
        self.max_tokens = settings.llm_max_tokens
        key = settings.llm_api_key.get_secret_value() if settings.llm_api_key else ""
        self.client = httpx2.AsyncClient(
            base_url=settings.llm_base_url.rstrip("/") + "/",
            headers={"Authorization": f"Bearer {key}"} if key else {},
            timeout=settings.llm_timeout_seconds,
        )

    async def complete(
        self, system: str, messages: list[Message], tools: list[Tool], allow_tools: bool
    ) -> Reply:
        body = {
            "model": self.model,
            "max_tokens": self.max_tokens,
            "messages": [{"role": "system", "content": system}]
            + [part for m in messages for part in self._convert(m)],
            "tools": [
                {
                    "type": "function",
                    "function": {
                        "name": t.name,
                        "description": t.description,
                        "parameters": t.schema,
                    },
                }
                for t in tools
            ],
            "tool_choice": "auto" if allow_tools else "none",
        }
        try:
            response = await self.client.post("chat/completions", json=body)
        except httpx2.TransportError as exc:
            raise TemporaryFailure(type(exc).__name__) from exc
        if response.status_code == 429 or response.status_code >= 500:
            raise TemporaryFailure(f"HTTP {response.status_code}")
        if response.status_code != 200:
            raise LLMUnavailable(f"HTTP {response.status_code}")
        try:
            data = response.json()
            choice = data["choices"][0]
            message = choice["message"]
            calls = [
                ToolCall(
                    c["id"], c["function"]["name"], json.loads(c["function"]["arguments"] or "{}")
                )
                for c in message.get("tool_calls") or []
            ]
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise TemporaryFailure("unreadable answer") from exc
        if choice.get("finish_reason") in ("length", "content_filter"):
            raise LLMUnavailable(f"stopped: {choice['finish_reason']}")
        usage = data.get("usage") or {}
        return Reply(
            text=(message.get("content") or "").strip(),
            tool_calls=calls,
            input_tokens=usage.get("prompt_tokens", 0),
            output_tokens=usage.get("completion_tokens", 0),
            raw=message,
        )

    @staticmethod
    def _convert(message: Message) -> list[dict[str, Any]]:
        if message.reply:
            return [message.reply.raw]
        if message.assistant is not None:
            return [{"role": "assistant", "content": message.assistant}]
        if message.results:
            return [
                {"role": "tool", "tool_call_id": r.call_id, "content": r.text}
                for r in message.results
            ]
        return [{"role": "user", "content": message.user}]

    async def close(self) -> None:
        await self.client.aclose()


class CircuitBreaker:
    """Stops calls for a while after several failures in a row, then allows one trial."""

    def __init__(self, failures: int, reset_seconds: float) -> None:
        self.limit = failures
        self.reset_seconds = reset_seconds
        self.failures = 0
        self.opened_at: float | None = None

    @property
    def state(self) -> str:
        if self.opened_at is None:
            return "closed"
        waited = time.monotonic() - self.opened_at >= self.reset_seconds
        return "half_open" if waited else "open"

    def allow(self) -> bool:
        if self.state == "half_open":
            self.opened_at = time.monotonic()  # Others wait while this call tries.
            return True
        return self.state == "closed"

    def record(self, success: bool) -> None:
        if success:
            self.failures, self.opened_at = 0, None
            return
        self.failures += 1
        if self.failures >= self.limit:
            self.opened_at = time.monotonic()


class LLMGateway:
    def __init__(self, settings: Settings, provider: Provider | None = None) -> None:
        self.model = settings.llm_model or "none"
        self.timeout = settings.llm_timeout_seconds
        self.attempts = settings.llm_max_retries + 1
        self.breaker = CircuitBreaker(5, 30)
        self.prices = KNOWN_PRICES.get(self.model)
        if settings.llm_input_price is not None and settings.llm_output_price is not None:
            self.prices = (settings.llm_input_price, settings.llm_output_price)
        self.provider = provider
        if provider is None and settings.llm_provider == "anthropic":
            self.provider = AnthropicProvider(settings)
        elif provider is None and settings.llm_provider == "openai_compatible":
            self.provider = OpenAICompatibleProvider(settings)

    @property
    def status(self) -> str:
        return self.breaker.state if self.provider else "not_configured"

    def cost(self, input_tokens: int, output_tokens: int) -> float | None:
        """Estimated US dollars. Cached input is counted at the full price."""
        if self.prices is None:
            return None
        return (input_tokens * self.prices[0] + output_tokens * self.prices[1]) / 1_000_000

    async def complete(
        self, system: str, messages: list[Message], tools: list[Tool], allow_tools: bool = True
    ) -> Reply:
        if self.provider is None:
            raise LLMUnavailable("not configured")
        retrying = AsyncRetrying(
            stop=stop_after_attempt(self.attempts),
            wait=wait_random(0.3, 1.0),
            retry=retry_if_exception_type(TemporaryFailure),
            reraise=True,
        )
        try:
            async for attempt in retrying:
                with attempt:
                    return await self._try(system, messages, tools, allow_tools)
        except TemporaryFailure as exc:
            raise LLMUnavailable(str(exc)) from exc
        raise AssertionError("unreachable")

    async def _try(self, *arguments: Any) -> Reply:
        if not self.breaker.allow():
            raise LLMUnavailable("circuit open")
        started = time.monotonic()
        try:
            with tracer.start_as_current_span("llm", attributes={"model": self.model}):
                async with asyncio.timeout(self.timeout):
                    reply = await self.provider.complete(*arguments)
        except Exception as exc:
            self.breaker.record(False)
            LLM.labels("error").observe(time.monotonic() - started)
            # Only the kind of failure: provider messages can repeat the user's text.
            logger.warning("llm_call_failed", extra={"error_type": type(exc).__name__})
            if isinstance(exc, TimeoutError):
                raise TemporaryFailure("timeout") from exc
            if isinstance(exc, TemporaryFailure | LLMUnavailable):
                raise
            raise LLMUnavailable(type(exc).__name__) from exc
        self.breaker.record(True)
        LLM.labels("ok").observe(time.monotonic() - started)
        TOKENS.labels("input").inc(reply.input_tokens)
        TOKENS.labels("output").inc(reply.output_tokens)
        COST.inc(self.cost(reply.input_tokens, reply.output_tokens) or 0)
        return reply

    async def close(self) -> None:
        if self.provider:
            await self.provider.close()

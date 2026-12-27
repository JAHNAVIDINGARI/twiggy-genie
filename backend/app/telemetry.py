"""Metrics for Prometheus and optional traces over OpenTelemetry.

Labels hold only fixed names, never user data, dish names or raw paths.
"""

from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from prometheus_client import Counter, Histogram

from app.config import Settings

HTTP = Histogram(
    "twiggy_http_request_seconds", "Time to answer a request", ["method", "route", "status"]
)
TOOLS = Histogram("twiggy_tool_call_seconds", "Genie's tool calls", ["tool", "status"])
LLM = Histogram(
    "twiggy_llm_call_seconds",
    "Calls to the language model",
    ["status"],
    buckets=(0.5, 1, 2, 3, 5, 8, 10, 15),
)
TOKENS = Counter("twiggy_llm_tokens", "Language model tokens", ["direction"])
COST = Counter("twiggy_llm_cost_usd", "Estimated language model cost in US dollars")
TURNS = Histogram(
    "twiggy_chat_turn_seconds",
    "Time to answer a chat message",
    ["mode"],
    buckets=(0.5, 1, 2, 5, 10, 20, 30, 60),
)
ORDERS = Counter("twiggy_orders", "Orders by final step of placing", ["result"])

# Does nothing until a provider is set.
tracer = trace.get_tracer("twiggy-genie")


def start_tracing(settings: Settings) -> TracerProvider | None:
    if not settings.otel_endpoint:
        return None
    resource = Resource.create(
        {"service.name": "twiggy-genie", "deployment.environment": settings.env}
    )
    provider = TracerProvider(resource=resource)
    exporter = OTLPSpanExporter(endpoint=settings.otel_endpoint.rstrip("/") + "/v1/traces")
    provider.add_span_processor(BatchSpanProcessor(exporter))
    trace.set_tracer_provider(provider)
    return provider

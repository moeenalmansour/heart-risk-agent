"""Metrics (Prometheus) and traces (OpenTelemetry -> Jaeger) for the agent."""

import os

from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from prometheus_client import Counter, Gauge, Histogram

SECONDS = (0.5, 1, 2, 5, 10, 15, 20, 30, 45, 60, 90, 120)

# Golden signals: traffic, errors, latency, saturation
AGENT_REQUESTS = Counter("agent_requests_total", "Chat requests", ["outcome"])
AGENT_LATENCY = Histogram("agent_request_duration_seconds", "Chat latency", buckets=SECONDS)
IN_FLIGHT = Gauge("agent_requests_in_flight", "Chat requests being processed now")

# LLM: calls, latency and tokens
LLM_REQUESTS = Counter("llm_requests_total", "Calls to the LLM", ["model", "status"])
LLM_LATENCY = Histogram("llm_request_duration_seconds", "LLM latency", ["model"], buckets=SECONDS)
LLM_TOKENS = Counter("llm_tokens_total", "Tokens used", ["model", "type"])

# Tools, retrieval and guardrails
TOOL_CALLS = Counter("agent_tool_calls_total", "Tool calls", ["tool", "status"])
TOOL_LATENCY = Histogram(
    "agent_tool_duration_seconds",
    "Tool latency",
    ["tool"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5),
)
GUARDRAIL_BLOCKS = Counter("guardrail_blocks_total", "Blocked messages", ["reason"])
PII_REDACTIONS = Counter("pii_redactions_total", "Redacted PII items", ["type"])
PREDICTED_RISK = Histogram(
    "agent_predicted_risk",
    "Risk returned by the model tool",
    buckets=(0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0),
)

tracer = trace.get_tracer("heart-agent")


def setup_tracing(service_name: str):
    """Send spans to the OTLP endpoint (Jaeger) if OTEL_EXPORTER_OTLP_ENDPOINT is set."""
    provider = TracerProvider(resource=Resource.create({"service.name": service_name}))
    if os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT"):
        provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
    trace.set_tracer_provider(provider)


def current_trace_id() -> str:
    context = trace.get_current_span().get_span_context()
    return format(context.trace_id, "032x") if context.is_valid else ""

import os
import time

from fastapi import FastAPI, Request
from opentelemetry import propagate, trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from prometheus_client import Counter, Gauge, Histogram

REQUESTS = Counter("http_requests_total", "HTTP requests", ["path", "status"])
LATENCY = Histogram(
    "http_request_duration_seconds",
    "HTTP request latency",
    ["path"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.2, 0.5, 1, 2.5),
)
PREDICTIONS = Counter("predictions_total", "Predictions made", ["high_risk"])
RISK = Histogram(
    "prediction_risk_probability",
    "Predicted risk probability",
    buckets=(0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0),
)
DRIFT = Gauge("feature_drift_psi", "Population Stability Index per input feature", ["feature"])
DRIFT_WINDOW = Gauge("feature_drift_window_size", "Predictions in the drift window")

tracer = trace.get_tracer("risk-api")


def setup_tracing(service_name: str):
    """Send spans to the OTLP endpoint (Jaeger) if OTEL_EXPORTER_OTLP_ENDPOINT is set."""
    provider = TracerProvider(resource=Resource.create({"service.name": service_name}))
    if os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT"):
        provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
    trace.set_tracer_provider(provider)


def add_http_telemetry(app: FastAPI):
    """One span and two metrics for every request. The span continues the caller's trace."""

    @app.middleware("http")
    async def telemetry(request: Request, call_next):
        path = request.url.path
        if path == "/metrics":
            return await call_next(request)
        context = propagate.extract(dict(request.headers))
        start = time.perf_counter()
        with tracer.start_as_current_span(f"{request.method} {path}", context=context) as span:
            response = await call_next(request)
            span.set_attribute("http.status_code", response.status_code)
        LATENCY.labels(path).observe(time.perf_counter() - start)
        REQUESTS.labels(path, str(response.status_code)).inc()
        return response

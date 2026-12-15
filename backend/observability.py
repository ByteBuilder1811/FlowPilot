"""Production observability: structured JSON logs, Prometheus metrics and OpenTelemetry traces.

Everything is opt-in and degrades to a no-op, so local development and the test-suite are unaffected:
  FLOWPILOT_LOG_FORMAT=json              structured one-line-per-event logs (CloudWatch / Loki friendly)
  OTEL_EXPORTER_OTLP_ENDPOINT=<url>      enables tracing (FastAPI, SQLAlchemy, outbound httpx) via OTLP/HTTP
  OTEL_SERVICE_NAME                      defaults to "flowpilot-api" (the worker sets "flowpilot-worker")
"""
import json
import logging
import os
import time

from prometheus_client import CONTENT_TYPE_LATEST, CollectorRegistry, Counter, Gauge, Histogram, generate_latest

log = logging.getLogger("flowpilot.observability")

REGISTRY = CollectorRegistry()
HTTP_REQUESTS = Counter("flowpilot_http_requests_total", "HTTP requests", ["method", "route", "status"], registry=REGISTRY)
HTTP_LATENCY = Histogram("flowpilot_http_request_seconds", "HTTP request latency", ["method", "route"], registry=REGISTRY,
                         buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10))
RUNS_STARTED = Counter("flowpilot_runs_started_total", "Workflow runs started", registry=REGISTRY)
RUNS_FINISHED = Counter("flowpilot_runs_finished_total", "Workflow runs finished", ["status"], registry=REGISTRY)
RUNS_ACTIVE = Gauge("flowpilot_runs_active", "Workflow runs currently executing", registry=REGISTRY)


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        out = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(record.created)) + f".{int(record.msecs):03d}Z",
               "level": record.levelname, "logger": record.name, "msg": record.getMessage()}
        for k in ("trace_id", "span_id"):
            if getattr(record, k, None):
                out[k] = getattr(record, k)
        if record.exc_info:
            out["exc"] = self.formatException(record.exc_info)
        return json.dumps(out, default=str)


def setup_logging() -> None:
    if os.environ.get("FLOWPILOT_LOG_FORMAT", "text").lower() != "json":
        return
    h = logging.StreamHandler()
    h.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers[:] = [h]
    root.setLevel(os.environ.get("FLOWPILOT_LOG_LEVEL", "INFO").upper())


def setup_tracing(service_default: str = "flowpilot-api", app=None, engine=None) -> bool:
    """Returns True when tracing was enabled. Never raises: observability must not take the service down."""
    if not os.environ.get("OTEL_EXPORTER_OTLP_ENDPOINT"):
        return False
    try:
        from opentelemetry import trace
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
        from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor
        from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor
        from opentelemetry.sdk.resources import Resource
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import BatchSpanProcessor

        resource = Resource.create({"service.name": os.environ.get("OTEL_SERVICE_NAME", service_default),
                                    "service.version": os.environ.get("FLOWPILOT_VERSION", "dev"),
                                    "deployment.environment": os.environ.get("FLOWPILOT_ENV", "local")})
        provider = TracerProvider(resource=resource)
        provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
        trace.set_tracer_provider(provider)
        if engine is not None:
            SQLAlchemyInstrumentor().instrument(engine=engine)
        HTTPXClientInstrumentor().instrument()
        if app is not None:
            from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
            FastAPIInstrumentor.instrument_app(app, excluded_urls="api/health,api/ready,metrics")
        log.info("tracing enabled")
        return True
    except Exception:  # noqa: BLE001
        log.exception("tracing setup failed; continuing without it")
        return False


def tracer(name: str = "flowpilot"):
    from opentelemetry import trace
    return trace.get_tracer(name)


def render_metrics() -> tuple[bytes, str]:
    return generate_latest(REGISTRY), CONTENT_TYPE_LATEST

import os
import sys
import time
import json
import random
import logging
from typing import Optional, Dict, Any, List, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response, HTTPException
import httpx

# --- OpenTelemetry Core & Tracing ---
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.sdk.resources import Resource
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor

# --- OpenTelemetry Metrics ---
from opentelemetry import metrics
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.view import View, ExplicitBucketHistogramAggregation
from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
from opentelemetry.exporter.otlp.proto.grpc.metric_exporter import OTLPMetricExporter
from opentelemetry.exporter.prometheus import PrometheusMetricReader
from prometheus_client import generate_latest, CONTENT_TYPE_LATEST

# --- OpenTelemetry Logging ---
from opentelemetry import _logs
from opentelemetry.sdk._logs import LoggerProvider, LoggingHandler
from opentelemetry.sdk._logs.export import BatchLogRecordProcessor
from opentelemetry.exporter.otlp.proto.grpc._log_exporter import OTLPLogExporter
from opentelemetry.instrumentation.logging import LoggingInstrumentor

# Standard SLO Latency Buckets (in seconds)
# Must include 0.2s (CUJ-2 tracking), 0.4s (CUJ-2 ETA), 0.8s (CUJ-1 checkout), 1.5s (CUJ-3 notification)
SLO_LATENCY_BUCKETS = [0.05, 0.1, 0.2, 0.25, 0.4, 0.5, 0.8, 1.0, 1.5, 2.5, 5.0, 10.0]

_leak_buffer: List[bytes] = []

# Global placeholders for RED metrics (initialized in setup_telemetry)
_http_requests_counter = None
_http_request_duration_histogram = None


# ------------------------------------------------------------------------------
# 1. Trace-Aware JSON Logging Formatter
# ------------------------------------------------------------------------------
class JsonTraceFormatter(logging.Formatter):
    """
    Formats log records as structured JSON and dynamically extracts active
    trace_id and span_id from the current OpenTelemetry SpanContext.
    """
    def __init__(self, service_name: str):
        super().__init__()
        self.service_name = service_name

    def format(self, record: logging.LogRecord) -> str:
        span = trace.get_current_span()
        span_ctx = span.get_span_context() if span else None

        trace_id = format(span_ctx.trace_id, "032x") if span_ctx and span_ctx.is_valid else None
        span_id = format(span_ctx.span_id, "016x") if span_ctx and span_ctx.is_valid else None

        payload: Dict[str, Any] = {
            "timestamp": self.formatTime(record, "%Y-%m-%dT%H:%M:%S%z"),
            "level": record.levelname,
            "service": self.service_name,
            "message": record.getMessage(),
            "trace_id": trace_id,
            "span_id": span_id,
        }
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload)


def configure_logging(service_name: str, level: int = logging.INFO) -> logging.Logger:
    """Configures structured JSON logging with OTel trace context for the service."""
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonTraceFormatter(service_name))

    logger = logging.getLogger(service_name)
    logger.setLevel(level)
    logger.handlers = [handler]
    logger.propagate = False

    # Prevent recursive logging loops from internal OTel exporters
    logging.getLogger("opentelemetry").setLevel(logging.ERROR)
    logging.getLogger("opentelemetry.exporter").setLevel(logging.ERROR)

    return logger


# ------------------------------------------------------------------------------
# 2. Chaos Engineering: Fault Injection Toggles (Game Days)
# ------------------------------------------------------------------------------
def apply_fault_injection(operation: str = "request", logger: Optional[logging.Logger] = None) -> None:
    """
    Injects artificial faults based on environment variables.
    Controlled via Kubernetes ConfigMaps/Secrets for Chaos Game Days (PR-05, PR-25).
    """
    log = logger or logging.getLogger("chaos")

    # 1. Artificial Latency
    fault_latency_ms = float(os.environ.get("FAULT_LATENCY_MS", "0"))
    if fault_latency_ms > 0:
        log.warning(f"Fault active: sleeping {fault_latency_ms}ms during '{operation}'")
        time.sleep(fault_latency_ms / 1000.0)

    # 2. Artificial Error Rate (HTTP 500)
    fault_error_rate = float(os.environ.get("FAULT_ERROR_RATE", "0"))
    if fault_error_rate > 0 and random.random() < fault_error_rate:
        log.error(f"Fault active: injecting HTTP 500 error in '{operation}' (rate={fault_error_rate})")
        raise HTTPException(
            status_code=500,
            detail=f"Chaos fault injected: 500 Internal Server Error in {operation}"
        )

    # 3. Artificial Memory Leak
    leak_mb = float(os.environ.get("FAULT_MEMORY_LEAK_MB_PER_MIN", "0"))
    if leak_mb > 0:
        chunk = b"x" * (1024 * 1024)  # 1 MB buffer
        _leak_buffer.append(chunk)
        log.warning(f"Fault active: leaked 1MB memory (total buffer={len(_leak_buffer)}MB)")


# ------------------------------------------------------------------------------
# 3. Resilience: Client with Retries & Exponential Backoff + Jitter
# ------------------------------------------------------------------------------
def execute_with_retry(
    method: str,
    url: str,
    json_data: Optional[dict] = None,
    params: Optional[dict] = None,
    headers: Optional[dict] = None,
    timeout: float = 3.0,
    max_retries: int = 2,
    base_backoff_ms: float = 50.0,
    logger: Optional[logging.Logger] = None
) -> httpx.Response:
    """
    Executes downstream HTTP requests with client timeout, exponential backoff,
    and random jitter. Avoids cascading thundering herds.
    """
    log = logger or logging.getLogger("resilience")
    attempt = 0

    while True:
        try:
            with httpx.Client(timeout=timeout) as client:
                res = client.request(
                    method=method,
                    url=url,
                    json=json_data,
                    params=params,
                    headers=headers
                )
                # Success or client error (4xx) -> return immediately
                if res.status_code < 500:
                    return res
                # Server error (5xx) -> retry if attempts remaining
                if attempt >= max_retries:
                    return res
        except (httpx.TimeoutException, httpx.NetworkError) as exc:
            if attempt >= max_retries:
                log.error(f"Downstream call to {url} failed after {attempt+1} attempts: {exc}")
                raise HTTPException(status_code=504, detail=f"Downstream timeout connecting to: {url}")

        attempt += 1
        sleep_ms = (base_backoff_ms * (2 ** (attempt - 1))) + random.uniform(5.0, 25.0)
        log.warning(f"Downstream call to {url} failed. Retrying ({attempt}/{max_retries}) in {sleep_ms:.1f}ms...")
        time.sleep(sleep_ms / 1000.0)


# ------------------------------------------------------------------------------
# 4. Helper to create Custom SLO Histograms via OpenTelemetry Metrics
# ------------------------------------------------------------------------------
def create_slo_histogram(
    name: str,
    description: str,
    unit: str = "s",
    service_name: Optional[str] = None
):
    """
    Creates an OpenTelemetry Histogram instrument.
    The configured OTel View automatically applies SLO latency buckets (with le=0.8).
    """
    meter = metrics.get_meter(service_name or "totemops")
    return meter.create_histogram(
        name=name,
        description=description,
        unit=unit
    )


# ------------------------------------------------------------------------------
# 5. Master Setup: 100% Pure OpenTelemetry (Traces, Metrics, Logs) for FastAPI
# ------------------------------------------------------------------------------
def setup_telemetry(
    app: FastAPI,
    service_name: str,
    service_version: str = "1.0.0",
    otlp_endpoint: Optional[str] = None
) -> logging.Logger:
    """
    Initializes 100% pure OpenTelemetry (Traces, Metrics, Logs) for a FastAPI microservice:
      1. OpenTelemetry TracerProvider + OTLPSpanExporter (gRPC).
      2. OpenTelemetry MeterProvider + PrometheusMetricReader + SLO Bucket Views.
      3. OpenTelemetry LoggerProvider + OTLPLogExporter + LoggingHandler.
      4. Automatic FastAPI route instrumentation.
      5. Global HTTPX client instrumentation (propagates W3C traceparent headers).
      6. Prometheus /metrics endpoint for scraping.
      7. Automated RED metrics middleware.
      8. Structured JSON logger with trace_id and span_id correlation.
    """
    global _http_requests_counter, _http_request_duration_histogram

    # 1. Setup Structured JSON Logger for stdout
    logger = configure_logging(service_name)

    # 2. Configure Common OpenTelemetry Resource
    endpoint = otlp_endpoint or os.environ.get("OTEL_EXPORTER_OTLP_ENDPOINT", "http://localhost:4317")
    insecure = os.environ.get("OTEL_EXPORTER_OTLP_INSECURE", "true").lower() == "true"
    env_name = os.environ.get("ENV", "stage")

    resource = Resource.create({
        "service.name": service_name,
        "service.version": service_version,
        "deployment.environment": env_name
    })

    # 3. Configure OpenTelemetry Tracing
    tracer_provider = TracerProvider(resource=resource)
    span_exporter = OTLPSpanExporter(endpoint=endpoint, insecure=insecure)
    tracer_provider.add_span_processor(BatchSpanProcessor(span_exporter))
    trace.set_tracer_provider(tracer_provider)

    # 4. Configure OpenTelemetry Metrics with Explicit SLO Buckets (le=0.8s)
    # The View matches any histogram ending with '_duration_seconds' or '_seconds'
    slo_duration_view = View(
        instrument_name="*_seconds",
        aggregation=ExplicitBucketHistogramAggregation(boundaries=SLO_LATENCY_BUCKETS)
    )

    prom_reader = PrometheusMetricReader()
    metric_readers = [prom_reader]

    # Optional: Periodic OTLP gRPC metric push if configured
    if os.environ.get("OTEL_METRICS_EXPORT_ENABLED", "false").lower() == "true":
        otlp_metric_exporter = OTLPMetricExporter(endpoint=endpoint, insecure=insecure)
        metric_readers.append(PeriodicExportingMetricReader(otlp_metric_exporter, export_interval_millis=15000))

    meter_provider = MeterProvider(
        resource=resource,
        metric_readers=metric_readers,
        views=[slo_duration_view]
    )
    metrics.set_meter_provider(meter_provider)
    meter = metrics.get_meter(service_name)

    # Create Core RED Metrics Instruments via OTel API
    _http_requests_counter = meter.create_counter(
        name="http_requests_total",
        description="Total HTTP requests received across endpoints",
        unit="1"
    )

    _http_request_duration_histogram = meter.create_histogram(
        name="http_request_duration_seconds",
        description="Duration of HTTP requests in seconds",
        unit="s"
    )

    # 5. Configure OpenTelemetry Logging Pipeline
    logger_provider = LoggerProvider(resource=resource)
    _logs.set_logger_provider(logger_provider)

    if os.environ.get("OTEL_LOGS_EXPORT_ENABLED", "true").lower() == "true":
        log_exporter = OTLPLogExporter(endpoint=endpoint, insecure=insecure)
        logger_provider.add_log_record_processor(BatchLogRecordProcessor(log_exporter))

    otel_logging_handler = LoggingHandler(level=logging.INFO, logger_provider=logger_provider)
    logger.addHandler(otel_logging_handler)

    LoggingInstrumentor().instrument(set_logging_format=True)

    # 6. Global Auto-Instrumentation (FastAPI + HTTPX)
    FastAPIInstrumentor.instrument_app(app)
    HTTPXClientInstrumentor().instrument()

    # 7. Automatic RED Metrics Middleware (using OTel Meter)
    @app.middleware("http")
    async def opentelemetry_metrics_middleware(request: Request, call_next: Callable):
        start_time = time.time()
        response = await call_next(request)
        duration = time.time() - start_time

        if request.url.path not in ["/metrics", "/healthz", "/readyz"]:
            attributes = {
                "service": service_name,
                "method": request.method,
                "endpoint": request.url.path,
                "status": str(response.status_code)
            }
            _http_requests_counter.add(1, attributes)
            _http_request_duration_histogram.record(duration, attributes)

        return response

    # 8. Prometheus Scrape Route (served by PrometheusMetricReader)
    @app.get("/metrics", include_in_schema=False)
    def metrics_endpoint():
        return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)

    logger.info(f"OpenTelemetry 100% Unified Telemetry initialized for {service_name} (v{service_version})")
    return logger


from prometheus_client import (
    CollectorRegistry,
    Counter,
    Gauge,
    Histogram,
    generate_latest,
)

METRICS_REGISTRY = CollectorRegistry()

HTTP_REQUESTS_TOTAL = Counter(
    "cloudops_http_requests_total",
    "Total HTTP requests processed by the API.",
    ["method", "endpoint", "status_code"],
    registry=METRICS_REGISTRY,
)

HTTP_REQUEST_DURATION_SECONDS = Histogram(
    "cloudops_http_request_duration_seconds",
    "HTTP request processing duration in seconds.",
    ["method", "endpoint"],
    registry=METRICS_REGISTRY,
)

HTTP_REQUESTS_IN_PROGRESS = Gauge(
    "cloudops_http_requests_in_progress",
    "Number of HTTP requests currently being processed.",
    registry=METRICS_REGISTRY,
)


def generate_metrics() -> bytes:
    """Generate Prometheus metrics exposition data."""
    return generate_latest(METRICS_REGISTRY)

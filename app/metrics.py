"""Prometheus metrics exposed on /metrics."""

from prometheus_client import Counter, Histogram

# Every handled request. `endpoint` is the route template (e.g. "/{code}"), not the raw URL,
# so each short code does not create a new time series.
REQUESTS = Counter(
    "http_requests_total",
    "Total HTTP requests handled by the app.",
    ["method", "endpoint", "status"],
)

# Request duration in seconds. Buckets cover fast requests and the /slow demo (up to 5 s).
LATENCY = Histogram(
    "http_request_duration_seconds",
    "HTTP request duration in seconds.",
    ["method", "endpoint"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10),
)

# Business metric: how many short links were created.
LINKS_CREATED = Counter(
    "links_created_total",
    "Total short links created.",
)

"""Process-local ASGI request counters keyed by route template."""

from bisect import bisect_left
from collections import Counter, defaultdict
from threading import Lock
from time import perf_counter
from uuid import uuid4


METRICS_PATH = "/api/v1/operations/request-metrics"
LATENCY_BOUNDS_MS = (10, 50, 100, 250, 500, 1000)


class RequestMetrics:
    def __init__(self):
        self._lock = Lock()
        self._process_instance_id = uuid4().hex
        self._snapshot_sequence = 0
        self._statuses = defaultdict(Counter)
        self._latencies = defaultdict(Counter)

    def record(self, route, status, elapsed_ms):
        bucket = bisect_left(LATENCY_BOUNDS_MS, elapsed_ms)
        status_class = f"{status // 100}xx"
        with self._lock:
            self._statuses[route][status_class] += 1
            self._latencies[route][bucket] += 1

    def snapshot(self):
        with self._lock:
            self._snapshot_sequence += 1
            sequence = self._snapshot_sequence
            routes = {
                route: {
                    "requests": sum(statuses.values()),
                    "status_classes": dict(statuses),
                    "latency_bucket_counts": [
                        self._latencies[route][bucket]
                        for bucket in range(len(LATENCY_BOUNDS_MS) + 1)
                    ],
                }
                for route, statuses in sorted(self._statuses.items())
            }
        return {
            "scope": "single_api_process_since_start",
            "process_instance_id": self._process_instance_id,
            "snapshot_sequence": sequence,
            "latency_upper_bounds_ms": list(LATENCY_BOUNDS_MS),
            "routes": routes,
        }


class RequestMetricsMiddleware:
    def __init__(self, app, metrics):
        self.app = app
        self.metrics = metrics

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        started = perf_counter()
        status = None

        async def track_send(message):
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
            await send(message)

        try:
            await self.app(scope, receive, track_send)
        except Exception:
            if status is None:
                status = 500
            raise
        finally:
            route = getattr(scope.get("route"), "path", None) or "__unmatched__"
            if status is not None and route != METRICS_PATH:
                self.metrics.record(route, status, (perf_counter() - started) * 1000)

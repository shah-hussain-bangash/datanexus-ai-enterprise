"""Compare two local Portal API request metric snapshots."""

import argparse
import json
from pathlib import Path

SCOPE = "single_api_process_since_start"
STATUS_CLASSES = ("1xx", "2xx", "3xx", "4xx", "5xx")


def nonnegative_integer(value):
    return type(value) is int and value >= 0


def read_snapshot(snapshot):
    if not isinstance(snapshot, dict) or snapshot.get("scope") != SCOPE:
        raise ValueError("Invalid metrics scope")
    instance = snapshot.get("process_instance_id")
    sequence = snapshot.get("snapshot_sequence")
    bounds = snapshot.get("latency_upper_bounds_ms")
    routes = snapshot.get("routes")
    if not isinstance(instance, str) or not instance or not nonnegative_integer(sequence):
        raise ValueError("Missing process instance or snapshot sequence")
    if (not isinstance(bounds, list) or not bounds
            or not all(nonnegative_integer(bound) and bound > 0 for bound in bounds)
            or bounds != sorted(set(bounds))):
        raise ValueError("Invalid latency bucket bounds")
    if not isinstance(routes, dict):
        raise ValueError("Invalid route counters")

    counts = {}
    for route, row in routes.items():
        if not isinstance(row, dict):
            raise ValueError("Invalid route counters")
        requests = row.get("requests")
        classes = row.get("status_classes")
        buckets = row.get("latency_bucket_counts")
        if (not nonnegative_integer(requests) or not isinstance(classes, dict)
                or any(key not in STATUS_CLASSES for key in classes)
                or not all(map(nonnegative_integer, classes.values()))
                or sum(classes.values()) != requests
                or not isinstance(buckets, list) or len(buckets) != len(bounds) + 1
                or not all(map(nonnegative_integer, buckets)) or sum(buckets) != requests):
            raise ValueError("Inconsistent route counters")
        counts[route] = (requests, *(classes.get(key, 0) for key in STATUS_CLASSES), *buckets)
    return instance, sequence, bounds, counts


def evaluate(before, after, *, min_requests, error_percent, slow_percent, slow_over_ms):
    if min_requests < 1 or not 0 < error_percent <= 100 or not 0 < slow_percent <= 100:
        raise ValueError("Choose at least one request and percentages above 0 through 100")
    first_instance, first_sequence, first_bounds, first_routes = read_snapshot(before)
    instance, sequence, bounds, routes = read_snapshot(after)
    if instance != first_instance or sequence <= first_sequence:
        raise ValueError("Use two ordered snapshots from the same process instance")
    if bounds != first_bounds or slow_over_ms not in bounds:
        raise ValueError("Use matching buckets and select an existing latency bound")
    if not first_routes.keys() <= routes.keys():
        raise ValueError("Route counters disappeared")
    slow_bucket_index = 1 + len(STATUS_CLASSES) + bounds.index(slow_over_ms) + 1
    empty = (0,) * (1 + len(STATUS_CLASSES) + len(bounds) + 1)
    result = {}
    for route, counts in sorted(routes.items()):
        delta = tuple(new - old for new, old in zip(counts, first_routes.get(route, empty)))
        if any(value < 0 for value in delta):
            raise ValueError("A cumulative counter decreased")
        requests = delta[0]
        errors = delta[1 + STATUS_CLASSES.index("5xx")]
        slow = sum(delta[slow_bucket_index:])
        alerts = []
        if requests >= min_requests:
            if 100 * errors >= requests * error_percent:
                alerts.append("http_5xx_rate")
            if 100 * slow >= requests * slow_percent:
                alerts.append("slow_request_rate")
        result[route] = {
            "status": "insufficient_traffic" if requests < min_requests else ("alert" if alerts else "ok"),
            "requests": requests,
            "http_5xx": errors,
            "slow_requests": slow,
            "alerts": alerts,
        }
    states = {route["status"] for route in result.values()}
    status = "insufficient_traffic"
    if "alert" in states:
        status = "alert"
    elif "ok" in states:
        status = "no_alert"
    return {
        "status": status,
        "snapshot_sequences": [first_sequence, sequence],
        "thresholds": {
            "min_requests": min_requests, "error_percent": error_percent,
            "slow_percent": slow_percent, "slow_over_ms": slow_over_ms,
        },
        "routes": result,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    parser.add_argument("--min-requests", type=int, required=True)
    parser.add_argument("--error-percent", type=float, required=True)
    parser.add_argument("--slow-percent", type=float, required=True)
    parser.add_argument("--slow-over-ms", type=int, required=True)
    args = parser.parse_args()
    try:
        before = json.loads(args.before.read_text(encoding="utf-8-sig"))
        after = json.loads(args.after.read_text(encoding="utf-8-sig"))
        result = evaluate(
            before, after, min_requests=args.min_requests, error_percent=args.error_percent,
            slow_percent=args.slow_percent, slow_over_ms=args.slow_over_ms,
        )
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2))
    return 3 if result["status"] == "alert" else 0


if __name__ == "__main__":
    raise SystemExit(main())

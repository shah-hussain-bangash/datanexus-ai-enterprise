"""Project resource usage from a local Portal API benchmark and optional supplied rates."""

import argparse
from decimal import Decimal, InvalidOperation
import json
from pathlib import Path
import re


SCOPE = "in_process_asgi_synthetic_sqlite"
GIB_BYTES = 1024 ** 3


def nonnegative(value):
    number = Decimal(str(value))
    if not number.is_finite() or number < 0:
        raise ValueError("Expected a finite, nonnegative number")
    return number


def report(baseline, *, workers, monthly_requests, currency=None, cpu_hour_rate=None, gib_month_rate=None):
    if baseline["scope"] != SCOPE or monthly_requests < 1:
        raise ValueError("Provide a local portal benchmark and a positive monthly request count")
    matches = [case for case in baseline["cases"] if case["workers"] == workers]
    if len(matches) != 1:
        raise ValueError("Select a worker count that appears exactly once in the benchmark")
    case = matches[0]
    routes = case["routes"].values()
    if any(type(route["requests"]) is not int or route["requests"] < 1 for route in routes):
        raise ValueError("Route request counts must be positive integers")
    measured_requests = sum(route["requests"] for route in routes)
    if measured_requests < 1 or any(type(route["failures"]) is not int or route["failures"] != 0 for route in routes):
        raise ValueError("Select a benchmark case with successful requests and zero failures")
    cpu_seconds = nonnegative(case["process_cpu_seconds"])
    wall_seconds = nonnegative(case["wall_seconds"])
    storage_bytes = nonnegative(baseline["fixture_database_bytes"])
    if wall_seconds == 0 or storage_bytes == 0:
        raise ValueError("The benchmark must include a measured duration and fixture database")

    scale = Decimal(monthly_requests) / measured_requests
    cpu_hours = cpu_seconds * scale / 3600
    active_hours = wall_seconds * scale / 3600
    stored_gib = storage_bytes / GIB_BYTES
    result = {
        "scope": "synthetic_local_portal_scenario",
        "workers": workers,
        "measured_requests": measured_requests,
        "measured_process_cpu_seconds": float(cpu_seconds),
        "measured_wall_seconds": float(wall_seconds),
        "fixture_database_bytes": int(storage_bytes),
        "scenario_requests_per_month": monthly_requests,
        "projected_process_cpu_hours_per_month": round(float(cpu_hours), 6),
        "projected_active_wall_hours_per_month": round(float(active_hours), 6),
        "single_fixture_copy_gib": round(float(stored_gib), 9),
        "estimated_monthly_cost": None,
    }
    if any(value is not None for value in (currency, cpu_hour_rate, gib_month_rate)):
        if currency is None or not re.fullmatch("[A-Z]{3}", currency) or cpu_hour_rate is None or gib_month_rate is None:
            raise ValueError("Supply a three-letter currency and both unit rates together")
        cpu_rate = nonnegative(cpu_hour_rate)
        storage_rate = nonnegative(gib_month_rate)
        compute = cpu_hours * cpu_rate
        storage = stored_gib * storage_rate
        result["estimated_monthly_cost"] = {
            "currency": currency,
            "cpu_hour_rate": str(cpu_rate),
            "gib_month_rate": str(storage_rate),
            "compute": format(compute, ".8f"),
            "storage": format(storage, ".8f"),
            "total": format(compute + storage, ".8f"),
        }
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("--workers", type=int, required=True)
    parser.add_argument("--monthly-requests", type=int, required=True)
    parser.add_argument("--currency")
    parser.add_argument("--cpu-hour-rate", type=Decimal)
    parser.add_argument("--gib-month-rate", type=Decimal)
    args = parser.parse_args()
    try:
        baseline = json.loads(args.baseline.read_text(encoding="utf-8-sig"))
        result = report(
            baseline, workers=args.workers, monthly_requests=args.monthly_requests,
            currency=args.currency, cpu_hour_rate=args.cpu_hour_rate, gib_month_rate=args.gib_month_rate,
        )
    except (OSError, ValueError, KeyError, TypeError, InvalidOperation, OverflowError) as exc:
        parser.error(f"Invalid benchmark or scenario: {exc}")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()

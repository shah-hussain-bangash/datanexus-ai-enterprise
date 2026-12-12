"""Measure bounded taxi reporting traffic and restore a disposable snapshot over loopback."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import file_digest as hash_stream
import json
import os
from pathlib import Path
import platform
import shutil
import sys
from tempfile import TemporaryDirectory
from time import perf_counter

import httpx

from scripts.benchmark_portal_reads import percentile
from scripts.smoke_nyc_tlc_portal import ROOT, WEB, local_portal


REPORT = "/api/portal/nyc-tlc/reporting"
ASSISTANT = "/api/portal/nyc-tlc/metrics-assistant"
ROUTES = (REPORT, ASSISTANT)
FILES = ("reporting_preview.json", "transform_manifest.json", "gold_daily_trips.parquet", "silver_trips.parquet")
SNAPSHOT_PATH = Path("nyc_tlc/silver_gold_2024_01")


def request(client, route):
    if route == REPORT:
        return client.get(route)
    return client.post(route, json={"question": "How many taxi trips were there?"})


def measure(client, route, snapshot):
    started = perf_counter()
    try:
        response = request(client, route)
    except httpx.HTTPError as error:
        return 0, 0, type(error).__name__
    elapsed = (perf_counter() - started) * 1000
    if response.status_code != 200:
        return elapsed, 0, f"http_{response.status_code}"
    try:
        payload = response.json()
        total, gold = snapshot["in_month_trip_count"], snapshot["gold_sha256"]
        if route == REPORT:
            valid = (payload["in_month_trip_count"] == total and payload["gold_sha256"] == gold
                     and payload["daily"] == snapshot["daily"])
        else:
            citation, = payload["citations"]
            valid = (payload["value"] == {"trips": total} and citation["gold_sha256"] == gold
                     and payload["routing"] == "exact_question")
    except (KeyError, TypeError, ValueError):
        valid = False
    return elapsed, len(response.content), None if valid else "response_validation_failed"


def measure_load(client, snapshot, workers, per_route):
    started = perf_counter()
    with ThreadPoolExecutor(max_workers=workers) as pool:
        samples = list(pool.map(lambda route: measure(client, route, snapshot), ROUTES * per_route))
    elapsed = perf_counter() - started
    results = {}
    for index, route in enumerate(ROUTES):
        matched = samples[index::len(ROUTES)]
        successful = sorted(ms for ms, _, error in matched if error is None)
        results[route] = {
            "requests": len(matched), "failures": len(matched) - len(successful),
            "errors": sorted({error for _, _, error in matched if error is not None}),
            "p50_ms": percentile(successful, 0.5) if successful else None,
            "p95_ms": percentile(successful, 0.95) if successful else None,
            "max_response_bytes": max(size for _, size, _ in matched),
        }
    return {"workers": workers, "requests_per_second": round(len(samples) / elapsed, 2), "routes": results}


def require_healthy(client, snapshot):
    for route in ROUTES:
        _, _, error = measure(client, route, snapshot)
        if error:
            raise RuntimeError(f"{route} failed reconciliation: {error}")


def require_unavailable(client):
    statuses = {route: request(client, route).status_code for route in ROUTES}
    if any(status != 503 for status in statuses.values()):
        raise RuntimeError(f"Expected both reporting routes to return 503: {statuses}")
    return statuses


def file_digest(path):
    with path.open("rb") as stream:
        return hash_stream(stream, "sha256").hexdigest()


def sign_in(client, origin, username, password):
    login = client.post("/api/auth/login", headers={"Origin": origin},
                        json={"username": username, "password": password})
    login.raise_for_status()
    # The local HTTP test client explicitly forwards the signed Secure cookie.
    client.headers["Cookie"] = f"datanexus_session={login.cookies['datanexus_session']}"


def rehearse(source, api_python, per_route):
    with TemporaryDirectory(prefix="taxi-portal-rehearsal-") as directory:
        state = Path(directory)
        backup = state / "backup"
        backup.mkdir()
        for name in FILES:
            shutil.copyfile(source / name, backup / name)
        fingerprints = {name: file_digest(backup / name) for name in FILES}
        snapshot = json.loads((backup / "reporting_preview.json").read_text(encoding="utf-8"))
        data = state / "data"
        active = data / SNAPSHOT_PATH
        shutil.copytree(backup, active)

        with local_portal(api_python, data, state) as (origin, username, password, start_api):
            with (
                httpx.Client(base_url=origin, timeout=10, trust_env=False) as client,
                httpx.Client(base_url=origin, timeout=10, trust_env=False) as revoked,
            ):
                with start_api():
                    if client.get(REPORT).status_code != 401:
                        raise RuntimeError("Anonymous reporting should return 401")
                    sign_in(client, origin, username, password)
                    require_healthy(client, snapshot)
                    load = [measure_load(client, snapshot, workers, per_route) for workers in (1, 2, 4)]

                    active.rename(state / "unavailable")
                    missing_snapshot = require_unavailable(client)
                    started = perf_counter()
                    restored = state / "restoring"
                    shutil.copytree(backup, restored)
                    if {name: file_digest(restored / name) for name in FILES} != fingerprints:
                        raise RuntimeError("Restored files disagree with the backup")
                    restored.rename(active)
                    require_healthy(client, snapshot)
                    restore_ms = round((perf_counter() - started) * 1000, 1)

                    sign_in(revoked, origin, username, password)
                    revoked.post("/api/auth/logout", headers={"Origin": origin}).raise_for_status()
                    if revoked.get(REPORT).status_code != 401:
                        raise RuntimeError("The rehearsed session was not revoked")

                stopped_api = require_unavailable(client)
                started = perf_counter()
                with start_api():
                    require_healthy(client, snapshot)
                    restart_ms = round((perf_counter() - started) * 1000, 1)
                    if revoked.get(REPORT).status_code != 401:
                        raise RuntimeError("The API restarted without the recorded revocation")

        return {
            "scope": "isolated local production-build Portal and FastAPI over loopback",
            "host": platform.platform(), "logical_cpus": os.cpu_count(),
            "gold_sha256": snapshot["gold_sha256"], "in_month_trip_count": snapshot["in_month_trip_count"],
            "snapshot_file_bytes": {name: (backup / name).stat().st_size for name in FILES},
            "load": load,
            "recovery": {
                "missing_snapshot_http": missing_snapshot, "restore_to_reconciled_read_ms": restore_ms,
                "restored_backup_sha256": fingerprints,
                "stopped_api_http": stopped_api, "restart_to_reconciled_read_ms": restart_ms,
                "existing_session_accepted_after_restart": True,
                "revocation_preserved_after_restart": True,
            },
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--api-python", type=Path, default=Path(sys.executable))
    parser.add_argument("--data-root", type=Path, default=ROOT / "data/dev")
    parser.add_argument("--requests-per-route", type=int, default=16)
    args = parser.parse_args()
    if not (WEB / ".next/BUILD_ID").is_file():
        parser.error("Run npm --prefix apps/web run build first.")
    if not 1 <= args.requests_per_route <= 40:
        parser.error("Choose between 1 and 40 requests per route.")
    result = rehearse(args.data_root.resolve() / SNAPSHOT_PATH, args.api_python.resolve(), args.requests_per_route)
    print(json.dumps(result, indent=2))
    return int(any(route["failures"] for case in result["load"] for route in case["routes"].values()))


if __name__ == "__main__":
    raise SystemExit(main())

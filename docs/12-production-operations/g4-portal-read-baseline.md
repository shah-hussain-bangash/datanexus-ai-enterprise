# G4 Portal API read baseline

Run from the repository root with the portal API dependencies and `httpx` installed.

```powershell
python -m scripts.benchmark_portal_reads --workers 1 4 12 --requests-per-route 60
```

The benchmark runs the portal ASGI application in process and uses a temporary
SQLite fixture with 10,000 synthetic events across two tenants. It stores its
sessions in the same temporary directory and uses local password sign-in with
the external identity provider and audit database disabled for the run. It signs in once
with generated local credentials, warms up the three routes, then mixes health,
signed-in overview, and signed-in event-list requests at each worker count.
It checks session-scoped totals and tenant isolation in the event list.
An unexpected status or payload counts as a failure and produces a nonzero
exit code. The JSON records total throughput, per-route failure counts, and
nearest-rank p50 and p95 latencies for successful requests. Latency covers the
ASGI request and response body. JSON validation is included in throughput.

The JSON also includes process CPU time, elapsed time, and the fixture database
size for a [local resource scenario](g4-portal-cost-baseline.md).

Use the same worker mix and machine when comparing local runs. This baseline
covers one ASGI process and SQLite. Production acceptance still requires a
deployed environment, representative data, network and database telemetry,
dashboard timing, and agreed load targets.

## Local baseline recorded December 5, 2026

Windows, Python 3.14.8, main revision `4d6b4a0` plus this benchmark.
The command above completed 540 measured requests with zero status or payload
validation failures.

| Workers | Requests/s | Health p95 (ms) | Overview p95 (ms) | Events p95 (ms) |
| ---: | ---: | ---: | ---: | ---: |
| 1 | 274.17 | 1.877 | 5.363 | 5.032 |
| 4 | 229.83 | 5.441 | 48.386 | 19.315 |
| 12 | 146.71 | 11.354 | 252.444 | 65.173 |

## Concurrent overview profiling on December 5, 2026

A separate instrumented run used the same fixture and request mix. It timed
the SQLite connection, statement execution, row fetch, JSON decoding, and Python
summary within the overview route. All 540 requests passed response validation.

| Workers | Overview p95 (ms) | 500-row fetch p95 (ms) | Raw JSON decode p95 (ms) | Python summary p95 (ms) |
| ---: | ---: | ---: | ---: | ---: |
| 1 | 7.851 | 0.727 | 0.722 | 0.164 |
| 4 | 47.226 | 35.403 | 0.952 | 0.222 |
| 12 | 309.659 | 286.086 | 2.156 | 0.261 |

The SQLite cursor's 500-row fetch showed the largest increase under concurrency.
This timing includes SQLite stepping, conversion into Python rows, and thread
scheduling during the fetch. These are separate percentiles, and the
instrumented run adds overhead. The result supports evaluating a smaller
read specifically for overview.

## Overview query comparison on December 5, 2026

The updated overview query computes the summary from normalized event columns
and returns one row. The full tenant count and the latest 500-event sample
retain the existing scope and ordering. A regression test compares the new
summary with the original implementation across a sample boundary, tied
timestamps, missing coordinates, distinct aircraft, and a second tenant.

Three runs per version used the same command, Windows machine, and 10,000-event
fixture. The table reports the median of the three per-run p95 values.
All 3,240 measured requests passed response validation.

| Workers | Previous overview p95 (ms) | Updated overview p95 (ms) |
| ---: | ---: | ---: |
| 1 | 5.998 | 4.486 |
| 4 | 38.233 | 13.472 |
| 12 | 258.528 | 43.571 |

At 12 workers, median mixed-route throughput rose from 141.34 to 305.59
requests per second. These figures describe this local synthetic workload.

## Data Quality read check on December 5, 2026

Data Quality uses the same tenant-scoped summary as Overview. To include Data
Quality in the load mix and check its sample metrics and status labels, run:

```powershell
python -m scripts.benchmark_portal_reads --workers 1 4 12 --requests-per-route 60 --include-quality
```

The four-route local run completed 720 requests with zero response validation
failures, including 180 signed-in Data Quality requests. At 12 workers, Data
Quality p95 was 45.107 ms. This is one synthetic run with a different route mix
from the original three-route benchmark.

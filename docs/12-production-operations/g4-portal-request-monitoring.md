# G4 Portal API request monitoring

An administrator in the configured local workspace can retrieve a JSON snapshot from
`GET /api/v1/operations/request-metrics` using their bearer session token.
The workspace is set by `DATANEXUS_ADMIN_TENANT` (default: `demo`). The response is marked
`Cache-Control: no-store`.

The snapshot records total requests, HTTP status classes, and latency buckets
per route template. All unmatched URLs use the same label. It contains no
concrete path parameters, query strings, identities, tokens, or payloads.
The metrics endpoint is excluded from its own counters.

Latency runs from request entry until the ASGI application returns. Each count
belongs to one bucket using the listed inclusive upper bounds in milliseconds.
The final bucket covers latency above the largest bound. Use the change between
two snapshots taken from the same process to measure recent activity.

The snapshot covers one API process and resets on restart. Central collection,
alert delivery, retention, broker lag, data freshness, cost, and Power BI
performance still require separate signals and deployment verification.

Run the integration tests from the repository root with the Portal API and
`httpx` dependencies installed:

```powershell
python -m unittest discover -s tests -p test_portal_request_metrics.py -v
```

## Check an interval for alerts

Save two authenticated metrics responses as JSON from the same API process.
Each snapshot includes a process instance ID and an increasing sequence for
comparing reads. After a restart, capture a new pair.

```powershell
python -m scripts.check_portal_request_alerts before.json after.json --min-requests 20 --error-percent 5 --slow-percent 20 --slow-over-ms 250
```

The checker evaluates each route using the counter differences between the
snapshots. It reports the number of HTTP 5xx responses and responses strictly
slower than the selected bucket boundary. The example uses local drill
thresholds. Choose thresholds for a deployed environment from its own baseline.

Exit code 3 means at least one route alerted. Exit code 2 means the inputs
were invalid or could not be compared. Exit code 0 means no alert threshold
was reached. Check the JSON status for `insufficient_traffic` when no route had
enough requests. This command runs once and prints JSON. Alert delivery and
scheduling remain separate deployment steps.

## Local incident drill recorded December 7, 2026

The Portal integration test signs in with a temporary operator account and reads
the authenticated metrics endpoint before and after each interval. Four
successful requests produced no alert. Four requests to the same test route
then returned HTTP 503 after a deliberate 300 ms delay. The evaluator detected
all four server errors and all four responses over 250 ms, and raised both alerts.
The failing route exists only in the test app.

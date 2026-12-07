# G4 Portal API resource and cost baseline

Use the local benchmark with the API and test dependencies installed. These
commands project one million monthly reads from the four-worker benchmark case.

```powershell
python -m scripts.benchmark_portal_reads --workers 4 | Set-Content -Encoding utf8 portal-benchmark.json
python -m scripts.report_portal_resource_cost portal-benchmark.json --workers 4 --monthly-requests 1000000
```

The scenario scales measured process CPU and active wall time using the same
request mix. It includes one copy of the synthetic SQLite fixture. The benchmark
runs the portal and client in one process, so the CPU measurement includes both.

For a cost scenario, provide all three options `--currency`, `--cpu-hour-rate`,
and `--gib-month-rate` with your contracted rates. Compute is priced from
process CPU hours and storage is priced for one copy for a full month. With
no supplied rates the estimated cost is null.

The scenario excludes idle capacity, production data sizes, Kafka, Spark, cloud
storage operations, network, backups, AI inference, and Power BI licensing.
A production cost baseline requires measured deployed usage and billing data.

## Local scenario recorded December 7, 2026

The four-worker benchmark completed 180 reads with zero validation failures.
The synthetic database used 2,236,416 bytes. Scaling that run to one million
reads projects 1.83 process CPU hours and 0.93 hours of active request handling.
The run used no billing rates, so it reported no monetary estimate.

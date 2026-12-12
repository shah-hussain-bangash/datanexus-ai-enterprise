# Phase 2.3 — Protected local historical Gold reporting

The Phase 2.2 local Silver and Gold Parquet outputs are prerequisites. This milestone creates a **bounded metadata/Gold-only JSON snapshot**, authenticated FastAPI endpoint and visible dashboard panel. This is NOT production reporting, live telemetry or commercial redistribution.

## Windows

```powershell
cd "$HOME\DataNexus-AI-Enterprise"
git pull --ff-only
python -m unittest discover -s tests -v
python scripts/export_nyc_tlc_reporting.py --input data/dev/nyc_tlc/silver_gold_2024_01
docker compose --env-file portal-db.env -f docker-compose.portal.yml -f docker-compose.portal.audit.yml up -d --build --force-recreate api web
docker compose --env-file portal-db.env -f docker-compose.portal.yml -f docker-compose.portal.audit.yml exec web npm run lint
python -m unittest discover -s tests/browser -p "test_*.py" -v
```

Inspect `data/dev/nyc_tlc/silver_gold_2024_01/reporting_preview.json` locally. Never commit local Parquet, raw records or reporting snapshots. The exporter refuses to overwrite an existing report: review and intentionally archive before regenerating.

Visit `http://127.0.0.1:13000/workspaces?domain=mobility&view=historical`. The **Local NYC TLC Gold reporting** panel reads `/api/portal/nyc-tlc/reporting` using the existing signed-session cookie and backend permission. A missing or modified report displays unavailable, never fabricated values. This is local single-admin permission and **not** enterprise multi-tenant isolation.

The reporting snapshot retains **all actual Gold dates** but separately reports `in_month_trip_count` and `outside_month_trip_count`. Gold's 35 pickup dates need not all be January. No February pickup is silently attributed to January. The amounts in `total_amount_sum` are trip total values in the source file (USD), not net business revenue.

### Daily dollar and mileage verification

New transforms record two-decimal dollar totals and mileage by pickup date.
The JSON exporter checks those values against Gold. The protected API
checks its preview against the same fingerprinted manifest and rejects
alterations to the figures or date scope with HTTP 503. The historical
Unified Power BI exporter compares the preview counts, dollars and mileage
with Gold when the file is present. A preview that declares a Gold
fingerprint requires its Gold file for that export.

Older manifests remain readable by the API with their original integrity
checks. The Portal shows when the daily dollar and mileage checks ran.
For an older preview, the panel explains that the check is unavailable.
The API derives this status from the fingerprinted transform manifest,
and the Portal displays it alongside the historical data.
To add the daily dollar and mileage checks to an older local preview,
run the transform and reporting export into a fresh output directory using
the [clean-checkout procedure](portfolio-clean-checkout-verification.md#reproduce-the-january-journey).

## February API verification

The authenticated backend route `GET /api/v1/nyc-tlc/reporting` accepts
`?month=2024-02` and defaults to January 2024. The month must be January or
February 2024. An unsupported month returns 422. A supported month with missing
or invalid local artifacts returns 503. In **Local NYC TLC Gold reporting**,
select **February 2024** from **Taxi reporting month**. The Portal keeps the
choice in the `month` URL parameter and resets date and metric filters for the
selected snapshot. February defaults through 29 February 2024. If the
February snapshot is missing, its selection stays visible and the report
shows the unavailable state. Use **Ask the Taxi Metrics Assistant** to open
the assistant for the selected month. February supports the listed exact
questions for trip total, peak day, daily average, and date coverage. Answers
link back to the exact reporting preview. Optional model routing remains
available for January. The [Unified Power BI exporter](../../dashboards/powerbi/README.md#load-data)
can include February as a separate dropdown selection alongside January.

To reproduce with an isolated data root on a machine with PyArrow:

```powershell
$previewRoot = 'data/dev/portfolio-february'
$taxiRoot = "$previewRoot/nyc_tlc"
python -B scripts/ingest_nyc_tlc.py --year 2024 --month 2 --data-root $previewRoot
python -B scripts/validate_nyc_tlc.py --file "$taxiRoot/yellow_tripdata_2024-02.parquet" --output "$taxiRoot/validation"
python -B scripts/transform_nyc_tlc.py --file "$taxiRoot/yellow_tripdata_2024-02.parquet" --validation "$taxiRoot/validation/yellow_tripdata_2024-02.parquet.validation.json" --output "$taxiRoot/silver_gold_2024_02"
python -B scripts/export_nyc_tlc_reporting.py --input "$taxiRoot/silver_gold_2024_02"
python -B -m unittest discover -s tests -p test_nyc_tlc_reporting.py
```

Point an isolated API instance's `DATANEXUS_DATA_ROOT` at the absolute preview
root and request February using an authorized session. Stop if any command fails.
The files and session stay local.

On 7 December 2026, the [NYC TLC source](https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page)
was downloaded with SHA-256
`c76c43c18c6c6664080dd920baab4928988d5786a6b65980792ca7cd796f9f20`.
The full scan found 3,007,526 rows. Validation and transformation reconciled
2,966,779 accepted rows and 40,747 quarantined rows. The February API response
matched the reporting JSON and all 33 Gold daily aggregates. It showed
2,966,765 in-month trips across 29 days, USD 80,980,208.77 in source trip totals
and 11,490,023.75 reported miles. The 14 accepted out-of-month rows were counted
separately. The 29 February row contained 128,053 trips. The January API and
Power BI export reconciliation also passed after the change.

Prerequisite data source and reporting snapshot files are integrity checked. No new external connectivity, Power BI dataset, stream, licensing approval, production business signoff or 16 release controls are asserted.

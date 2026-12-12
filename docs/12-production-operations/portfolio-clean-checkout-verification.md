# DataNexus clean-checkout verification

## Revision and release scope

On 12 December 2026, the [portfolio draft](https://github.com/shah-hussain-bangash/datanexus-ai-enterprise/pull/50)
started at `d17e80bce15041d0f286cb47a0ff138cf0a68d1a`. GitHub's test merge
`b24d24002f45f3603cdab664b4ec3a5e991f073f` against `main` at `7d331df`
had the same tree as the draft. All seven baseline GitHub workflows passed,
including [307 Python tests](https://github.com/shah-hussain-bangash/datanexus-ai-enterprise/actions/runs/47828190885)
and [11 Chromium tests](https://github.com/shah-hussain-bangash/datanexus-ai-enterprise/actions/runs/47828190818).
Those CI results belong to the baseline revision.

The reproduction changes were tested at `c865483f467ab4c8d80fa44900319c7c125b7730`. A separate checkout started
with no local datasets, environment files or node modules. It downloaded public
TLC files directly from the publisher and installed the pinned Python
dependencies and locked npm tree. The tested scripts, npm lockfile and Python
lock matched the committed files. Windows x64, CPython 3.14.8, uv 0.12.24,
Node 24.21.0, PyArrow 26.0.1 and Playwright 1.65.2 were used.

The candidate contains the exact heads of PRs #44–#49. All 57 paths restored
by `3a207d6` are present. Fifty-six match their restored files, and the overview
exporter includes subsequent refresh changes. Once the draft is accepted, close
those overlapping PRs as superseded and link the accepted revision. Keep the
separate forecast PR #39 for a benchmark review. The older forecast PRs
#3 and #36–#38 overlap #39. PR #43 depends on the Render reliability PR #42,
and both remain separate from the local release. The authoring watcher remains
paused, with manual review of the allowed definition diff before any enablement.

January NYC Yellow Taxi is the flagship dataset. The local workflow uses
historical monthly files. Continuous streaming is deferred for this
workflow. The production acceptance contract still includes its aviation
streaming requirements.

## Reproduce the January journey

Use a clean checkout on Windows with CPython 3.14, uv, Node 24 and Power BI
Desktop. Keep the downloaded data and generated exports local. The
[TLC source](https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page) supplies
the monthly archive. Review the [source register](../04-data-architecture/source-register.md)
for retention and redistribution decisions. Run the steps from the repository
root and stop if any command fails.

```powershell
uv venv --no-project --python 3.14 data/dev/portfolio-venv
$py = 'data/dev/portfolio-venv/Scripts/python.exe'
uv pip sync --python $py apps/api/requirements-portfolio.lock
npm --prefix apps/web ci --no-audit --no-fund
npm --prefix apps/web run build

& $py -B -S dashboards/powerbi/Build_DataNexus_Standalone_Demo.py --output data/dev/portfolio-synthetic/DataNexus_PowerBI_Synthetic_Demo.zip

& $py -B scripts/ingest_nyc_tlc.py --year 2024 --month 1
$raw = 'data/dev/nyc_tlc/yellow_tripdata_2024-01.parquet'
$gold = 'data/dev/nyc_tlc/silver_gold_2024_01'
$expected = 'c4d59da7bbc8abaeeeb1727947ee93d9891a71acb42854bd80db1571b2030510'
if ((Get-FileHash -LiteralPath $raw -Algorithm SHA256).Hash -ine $expected) {
    throw 'The January download differs from the verified source. Review it before continuing.'
}
& $py -B scripts/validate_nyc_tlc.py --file $raw --output data/dev/nyc_tlc/validation
& $py -B scripts/transform_nyc_tlc.py --file $raw --validation data/dev/nyc_tlc/validation/yellow_tripdata_2024-01.parquet.validation.json --output $gold
& $py -B scripts/export_nyc_tlc_reporting.py --input $gold
$export = 'data/dev/portfolio-taxi/DataNexus_Unified_Data.json'
& $py -B dashboards/powerbi/Update_DataNexus_Unified.py --repo . --taxi-only --output $export
& $py -B -m scripts.verify_nyc_tlc_portfolio --data-root data/dev --powerbi-file $export
& $py -B -m unittest discover -s tests

uv venv --no-project --python 3.14 data/dev/portfolio-browser
$browser = 'data/dev/portfolio-browser/Scripts/python.exe'
uv pip install --python $browser playwright==1.65.2
& $browser -m playwright install chromium
& $browser -B scripts/smoke_nyc_tlc_portal.py --api-python $py
```

The smoke command starts the production-built Portal and FastAPI on loopback,
uses a generated operator and disposable session database, then stops both
services. To open the fictional dashboard, extract the standalone ZIP, open
`DataNexus_Synthetic_Standalone.pbip` and choose **Home > Refresh**. To open the
separate provider-derived taxi export, use the editable Unified project
and point `PowerBIDataRoot` to the absolute `data/dev/portfolio-taxi` folder.
The taxi-only command requires no other provider files.

## Observed results

| Check | Result |
| --- | --- |
| Raw-to-Gold reconciliation | 2,964,624 source rows, 2,926,996 accepted and 37,628 quarantined. The 17 accepted rows outside January were excluded from the 31-day report, leaving 2,926,979 trips. |
| API-to-Power BI export | All January dates reconciled to the API. USD 80,339,725.08 in source trip totals, 10,714,036.37 reported miles and 98.7308% local rule acceptance among 2,964,606 January-dated source rows. Source trip totals describe amounts in the provider records. The report does not calculate revenue, profit or net receipts. |
| Replay, publication and data quality | A replay into a new output directory reproduced the Silver and Gold Parquet files byte for byte. A duplicate report publication was rejected and the existing preview digest was preserved. Duplicate publication protects output paths. The local taxi pipeline does not deduplicate source trip records. Negative fare and total values are excluded from this analytics subset pending a reviewed refund policy. Rejection reasons can overlap. |
| Authorization and assistant | Anonymous reporting returned 401. A viewer and another-workspace admin each received 403. The authenticated operator returned 200. Chromium signed in, showed the historical daily analytics, displayed the deterministic trip answer with its Gold fingerprint and showed an unsupported state for the profit question. The model router was disabled for these checks. |
| Local tests and build | All 308 repository tests passed under the Python lock. The npm production build passed with existing CSS prefix warnings. The first browser run exposed Windows API process cleanup, which was corrected before rerunning the journey. |
| Power BI | The fresh standalone build matched the previously Desktop-tested ZIP byte for byte. The [7 December Desktop check](../portfolio-evidence.md#rebuilt-standalone-zip--desktop-verification) operated the taxi and property views and a region filter. The new real-data taxi export was reconciled via API. A new Desktop canvas pass across all nine selections, bookmarks and saved filters is pending. |

The earlier 23 regression and 19 fresh assistant cases used the local model.
The clean-checkout smoke covers the deterministic route only. Independent
semantic evaluation and explicit language coverage remain open.

### Recorded fingerprints

Validation, transform and reporting schema versions were 1. Timestamped
JSON manifests and the Power BI export can change digest on replay.

| Artifact | SHA-256 |
| --- | --- |
| January TLC Parquet | `c4d59da7bbc8abaeeeb1727947ee93d9891a71acb42854bd80db1571b2030510` |
| January Silver Parquet | `75b70034084e0ce21474c64b9951b40469e9a43ab639963d3b11e8d8dc3f8e7a` |
| January Gold Parquet | `83c48e046142632ba187db04ee5c72f64c9a10b5d2d6b9f23618699f24d4d180` |
| Local historical reporting preview | `978b43f42412b8b93c5870880f688feb3a8aff90acc7840091b896b8498db312` |
| Local taxi-only Power BI JSON | `90e3e2456630f5f51442e6184709ee39550b5d1cc3ef1e6ca765b95fbcd6e9cb` |
| Fictional standalone ZIP | `19a1981dbfdbe57fe60476062e12a57d51783bca97474ab68e7b88d22f18edb8` |

## Separate forecasting reproduction

The [forecast candidate](https://github.com/shah-hussain-bangash/datanexus-ai-enterprise/pull/39)
at `127bcb707a8bd489d4ea133823b810e5d7d5772c` contains three paths relative to
its base: evaluator, tests and runbook. Simulating both trees from that explicit
base produced a clean combined tree. The fresh local pipeline generated January,
February and March preview inputs. Run the candidate's
[evaluator](https://github.com/shah-hussain-bangash/datanexus-ai-enterprise/blob/127bcb707a8bd489d4ea133823b810e5d7d5772c/scripts/evaluate_nyc_taxi_forecast.py)
with each option below and `--output` pointing to a new file under `data/dev`.
All six focused forecast tests passed.

| Snapshot arguments | Scored days | Seasonal / last-observation WAPE | Output SHA-256 |
| --- | ---: | --- | --- |
| January | 7 | 3.58% / 7.22% | `ea579fb8ca68051b58281c09d76c3110d5d6f1991f089cac1aee5218bf48c2fe` |
| January with `--holdout-weeks 3` | 21 | 6.20% / 9.50% | `3dc5e8959abe0857d229ee2cddb51caa5882ac9eb260435ec09dc53dd6377c06` |
| January and February with `--holdout-weeks 3` | 42 | 8.51% / 12.97% | `53dfba9db1901e50d181038e4a4f41a88cc9311af8887bfc23ce6237893905a6` |
| February and March with `--next-month-holdout` | 7 | 7.80% / 14.62% | `d813a715b1c44b933cde836fb9d346859a4c93f7419c79a548cf80398f495418` |

The snapshot arguments are repeated as `--snapshot <reporting_preview.json>`.
February and March used the same acquisition, validation, transform and export
commands with their respective month and paths. Raw SHA-256 was
`c76c43c18c6c6664080dd920baab4928988d5786a6b65980792ca7cd796f9f20`
for February and `2d4cdc8fb96726cdd3803b13b02d2e61e71d45720aff0ebc693a8bdd1f249823`
for March. The months were previously inspected. These scores measure
retrospective error on accepted daily pickups, with a seven-day horizon and a
forecast origin at the final training date. TLC publishes monthly, so there
is no evidence the corresponding inputs were available at that daily decision
time. Keep #39 separate until the benchmark scope and limitations are reviewed.

## Production acceptance

The release gate still returned **BLOCKED, 0/16**. The priority for external
acceptance is **provider rights and retention**. It determines which data can
leave the local environment or be used in a pilot. The next local engineering
deliverable is the complete Power BI Desktop selector and persisted-state
matrix using the fictional bundle, followed by failure and replay review of
the taxi dataset. Each production gate still needs its own approved evidence.

| Gate | Evidence still required for production approval |
| --- | --- |
| Identity | Target SSO, MFA, lifecycle, revocation and credential rotation. |
| Authorization | Target membership, permissions, row isolation and independent access tests. |
| Ingestion | Provider authorization, incomplete input and restart drills, retry/backpressure and lag evidence. |
| Streaming | Authorized bounded source, checkpoint durability, late events, schema change and replay. |
| Lakehouse | Managed retention, evolution, cleanup and integrity beyond the local Parquet lineage. |
| API | Target security review, workload limits and deployed negative tests. |
| ML | Governed data availability, evaluation, cohort errors and target monitoring beyond retrospective forecasts. |
| GenAI | Independent semantic, citation and safety evaluation under approved model and data scope. |
| Agents | Approved action scope, human approval and audited denial handling. |
| Observability | Centralized telemetry, alert delivery and an operational response rehearsal. |
| Supply chain | Managed secrets, signed build provenance and artifact and dependency review. |
| Recovery | Target backup and separate app-version restore with measured RPO and RTO. |
| Performance | Representative throughput, latency, resource ceilings and cost budgets. |
| Deployment | Approved staging, ingress, secrets, delivery and rollback. |
| Data licensing and privacy | Documented allowed use, redistribution, retention and deletion for each outward-facing source. |
| End-to-end | Independent target verification of the agreed authorized workflow and its failure paths. |

The Render deployment, Power BI Service identity and report-level access,
and independent approvals remain separate acceptance steps. The local
verification did not publish provider data.

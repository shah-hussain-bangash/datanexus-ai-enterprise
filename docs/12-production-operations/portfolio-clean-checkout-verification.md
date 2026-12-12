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
| Power BI | The fresh standalone build matched the previously Desktop-tested ZIP byte for byte. The [standalone Desktop acceptance](#standalone-power-bi-desktop-acceptance) subsequently verified all nine selections, bookmark restoration and saved filters. The real-data taxi export was reconciled via API. |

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

### Forecast baseline review

On 12 December 2026, the evaluator and test file matched their GitHub blobs
at `127bcb707a8bd489d4ea133823b810e5d7d5772c` after normalizing Windows
line endings. All six focused tests passed, and all four reports reproduced
byte for byte from the local snapshots generated in the clean-checkout run.
The preview hashes for January, February and March were
`978b43f42412b8b93c5870880f688feb3a8aff90acc7840091b896b8498db312`,
`418d0f26d5a0d6196af26f89370b77a5631492ffc36bdd8bed1411abeed4571b`
and `316bb5c62789b5ef5fae4ca939453edb26a6aa50c480a8eb13a9f2813244ba02`.

The review checked each scored date and actual against its source month.
Forecasts used only entries through the reported training end. The current
seasonal baseline reuses the last observed count for each weekday, while
the last-observation baseline repeats the final training count. The
additional retrospective comparison uses the arithmetic mean of all
training counts for the forecast day's weekday. It keeps predictions
unrounded until scoring.

To repeat the comparison, run the four existing evaluator commands above.
For each report, use its `months` entries when present and each month's
`folds` when present. A single-window report is itself a fold. Use
`training.start` through `training.end` from the training month's daily
preview to compute each weekday mean. Group `holdout_rows` by calendar day
type and by days elapsed since `training.end`. Calculate WAPE for each group
as 100 times the sum of absolute errors divided by the sum of actual trips.

| Scored window or cohort | Days | Seven-day seasonal WAPE | Last-observation WAPE | Weekday-mean WAPE |
| --- | ---: | ---: | ---: | ---: |
| January final week | 7 | 3.58% | 7.22% | 6.36% |
| January expanding windows | 21 | 6.20% | 9.50% | 8.11% |
| January and February pooled | 42 | 8.51% | 12.97% | 8.35% |
| Pooled weekdays | 30 | 8.90% | 13.38% | 8.69% |
| Pooled weekends | 12 | 7.53% | 11.96% | 7.49% |
| Pooled horizons 1–3 | 18 | 4.50% | 9.44% | 4.65% |
| Pooled horizons 4–7 | 24 | 11.71% | 15.79% | 11.30% |
| February origin and March 1–7 | 7 | 7.80% | 14.62% | 9.50% |

The seven-day baseline had lower WAPE in three of the four reported
comparisons. The weekday mean was 0.17 percentage points lower on the
pooled window using unrounded scores. These comparisons overlap.
The seven-day baseline's six pooled fold scores ranged from 3.58% to
12.00%, and its January weekend WAPE was 9.83% versus 9.41% for the
last-observation baseline across six days. The fold range describes
observed variation. The review did not estimate a prediction interval or
test an untouched period.

GitHub’s test merge for #39 against `main` at `7d331df` and a local merge
simulation both produced tree `9da8bf9c7ee2889e03ce105b48a786bdf4393461`.
A local merge simulation with the portfolio draft at `bf16e32` also
completed cleanly. The forecast remains a separate retrospective case
study. The next forecast milestone is a prespecified evaluation on
as-yet-unexamined chronological data with documented input availability
at each decision timestamp. The monthly archives used here do not
establish operational daily input availability.

### Prespecified April forecast evaluation

Protocol recorded on 12 December 2026 before acquiring or examining April
counts for this evaluation. The earlier forecast results cover January,
February and 1–7 March. April is the first subsequent source month outside
those reported forecast comparisons.

- **Target and origin.** Predict accepted daily NYC Yellow Taxi pickups for
  1–7 April 2024. Freeze all seven predictions at the end of 31 March,
  New York local time. Use accepted March 2024 daily pickup counts with
  no April observations, kept fixed for the entire seven-day window.
- **Baselines.** Use the seven-day seasonal and last-observation baselines
  from [PR #39](https://github.com/shah-hussain-bangash/datanexus-ai-enterprise/pull/39)
  at `127bcb707a8bd489d4ea133823b810e5d7d5772c`. Compare both with the
  March arithmetic mean for each forecast day's weekday. Keep fractional
  predictions unrounded until scoring. Freeze the seven rows before
  transforming the April file.
- **Scoring.** Report WAPE as the primary metric for all seven dates, plus
  MAE and signed bias in trips. Report the absolute residual for each
  horizon day. Include all dates and do not refit or switch the baseline
  after observing April. Treat this as one prospective choice of dates
  within a retrospective benchmark.
- **Input integrity.** Reuse the previously verified March preview
  (`316bb5c62789b5ef5fae4ca939453edb26a6aa50c480a8eb13a9f2813244ba02`).
  Acquire the official April archive in new local storage. Record the raw,
  Gold and preview SHA-256 and run the same validation and transformation.
  Stop for a changed March fingerprint, incomplete source month, or
  failed reconciliation. Keep provider files and generated reports local.
- **Availability.** Record what can be verified about the publisher's
  release schedule and the actual availability of March data at the
  forecast origin. Keep the score retrospective unless inputs can be
  shown to have existed at that timestamp. The April outcomes are
  evaluation labels only.

#### April forecast results

The [protocol commit](https://github.com/shah-hussain-bangash/datanexus-ai-enterprise/commit/c1c86bf511e93a20fcc5859793544f1dd469cdd1)
was pushed before the run. The seven predictions were written and hashed
before acquiring April data. The frozen prediction SHA-256 was
`d0f1679c17a9998a3fd3fca384ac5198098d213864e8bf817e24818e4309aa43`.
The downloaded file passed the full validation scan. The transform reconciled
3,514,289 source rows to 3,456,477 accepted and 57,812 quarantined. Nine
accepted rows fell outside the source month, leaving 3,456,468 trips across
all 30 April dates. The seven prespecified dates contained 858,964 trips.

| April artifact | SHA-256 |
| --- | --- |
| Official TLC Parquet | `ce37f736c7cf9e92164c850ef2b502a8f7bb590fc1804b6edbcb80293da01b89` |
| Gold Parquet | `b0f27e3f371ae46229cb87f38096c9191b1c0130a59a8a7f59a3b149f6b71747` |
| Reporting preview | `d104cfbe68982a475c08f5ea5181b52c252706746660eb879c3adaecf18e1017` |
| Local score report | `99a485d67d2750fda1eb3b8ca191ee83a957aafb4ea612edad83f2ca6cb10b04` |

| Baseline | WAPE | MAE in trips | Signed bias in trips |
| --- | ---: | ---: | ---: |
| Seven-day seasonal | 9.58% | 11,756.57 | −11,756.57 |
| Last observation | 22.35% | 27,428.29 | −26,251.14 |
| March weekday mean | 7.71% | 9,458.54 | −9,042.19 |

| April date | Seven-day seasonal absolute error | Last-observation absolute error | Weekday-mean absolute error |
| --- | ---: | ---: | ---: |
| 1 | 530 | 4,120 | 1,457.25 |
| 2 | 18,500 | 32,884 | 18,711.25 |
| 3 | 18,026 | 40,842 | 15,913.00 |
| 4 | 4,798 | 38,644 | 6,447.50 |
| 5 | 14,544 | 35,599 | 13,539.00 |
| 6 | 18,667 | 32,678 | 5,645.80 |
| 7 | 7,231 | 7,231 | 4,496.00 |

The March weekday mean had the lowest WAPE on this seven-day window.
All three baselines underpredicted overall. The two checked-in baselines
reproduced the frozen predictions and agreed with an independent
calculation of all three metrics. To repeat, substitute month 4 in the
clean-checkout acquisition, validation, transformation and export commands.
Then run the pinned #39 evaluator with the March and April previews supplied
in that order via `--snapshot`, using `--next-month-holdout`. For the
weekday mean, group March rows by weekday and score each corresponding
mean against the report's `holdout_rows`, without intermediate rounding.
The raw file, predictions and scores remain in local ignored storage.

TLC describes a typical two-month publication delay. A direct HTTP check
on 12 December 2026 reported `Last-Modified` on 22 May 2024 for the
March archive object. That header describes the served version. The
first-publication time of the training data was not independently
verified. March was therefore treated as retrospectively supplied at
the 31 March decision timestamp. A live forecast would require a named
input that can be shown to arrive before prediction time.
[TLC publication schedule](https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page)

The [separate archive-lag evaluation](../08-machine-learning/taxi-publication-lag-evaluation.md)
tests how using an older source month affects the same-window forecast comparison.

## Standalone Power BI Desktop acceptance

On 12 December 2026, a fresh extraction from draft revision
`852c567bceeee80f588c4ac045b48688ce04b5ae` used the fictional ZIP fingerprint
above. **Home > Refresh** loaded the embedded fixture on the single Unified
overview page. The default dataset was NYC Taxi, the region was **All**, and
the available dates were 1–7 January 2024. The archive contained one report
page and no saved bookmarks.

All nine dataset selections rendered their corresponding card labels, units,
trends and detail rows on that page. This DAX Query View query then checked the
model measures against an independent aggregation of the embedded JSON rows:

```dax
EVALUATE
SUMMARIZECOLUMNS(
    Datasets[ID],
    "Rows", COUNTROWS(Daily),
    "Activity", [Activity Total],
    "Value", [Value],
    "MeanOrPeak", [Average],
    "Secondary", [Secondary Value],
    "Usable", [Quality]
)
ORDER BY Datasets[ID]
```

Desktop returned nine rows with seven daily rows per dataset. The numeric
columns below use Desktop's displayed precision. Usable records showed
98.34% for Taxi and 100.00% for the other fictional datasets.

| Selection | Activity | Value | Mean or peak | Secondary |
| --- | ---: | ---: | ---: | ---: |
| Aviation | 27 observations | 900 m mean altitude | 80 m/s mean speed | 27 positioned |
| Coastal Water | 14 observations | 0.69 m mean height | 1.40 m peak height | 7 days |
| Dubai Property | 27 sales | AED 35,800,000 | AED 1,325,925.93 mean | 7 groups |
| Energy Grid | 14 hours | 1,670 MWh demand | 119.29 MWh mean | 135 MWh peak |
| MTA Transit | 4,150 entries | 243 transfers | 148.21 entries per station-hour | 28 station-hours |
| NYC Taxi | 415 trips | USD 7,880 | USD 18.99 mean | 1,037.50 miles |
| River & Watershed | 7 observations | 93.14 cfs mean discharge | 106 cfs peak | 7 days |
| Seismic Activity | 7 events | 4.39 mean magnitude | 8.86 km mean depth | 4.6 peak magnitude |
| Weather & Climate | 7 observations | 13.86 °C mean high | 6.86 °C mean low | 7.00 mm precipitation |

- **Filters and empty state.** Weather with 1–4 January and Sample area A
  showed two observations, 13.50 °C mean high, 6.50 °C mean low and 1.00 mm
  precipitation. Sample area B with only 1 January showed dashes in all five
  cards and an empty detail table. The separate
  [7 December missing-mean check](../portfolio-evidence.md#missing-metric-model-check)
  verified a blank detail average and a dashed mean card with valid sales
  and sales value still displayed.
- **Saved state.** In the isolated test copy, saving with Aviation,
  Sample area A and only 1 January preserved all three slicers after closing
  and reopening the PBIP. The reopened canvas showed two observations,
  900 m mean altitude, and 80 m/s mean speed.
- **Bookmark.** A bookmark saved in that same copy restored Weather,
  Sample area A and 1–4 January with the expected totals after reopening.
  Applying it from the empty Sample area B state restored the region and
  date filters as well. The saved PBIR contained those fixture selections.
  The repository ZIP retained its original fingerprint.

The automatic date axes used time-of-day ticks on some short daily ranges.
The detail table displayed the actual observation dates. Power BI Service
refresh and report access remain separate acceptance work.

## Taxi pipeline interruption and replay

On 12 December 2026, the disposable failure rehearsal tested pipeline code at
`5d27aeb32fb819b70d898dcc57c8d78df2a23db3` on Windows with the Python and PyArrow lock above.
The concurrent report regression first reproduced a failure on `ed8e1ce`:
two writers reached publication and both reported success. Acquisition,
validation and reporting now publish completed files using a filesystem
operation that refuses to replace an existing path. The stage and published
file are on the same local volume. Bronze stages both files and publishes
its manifest last.

| Failure or replay | Observed result |
| --- | --- |
| Concurrent reporting attempts | Exactly one writer published a complete, API-readable preview. The second received `FileExistsError`, and both writers cleaned up their temporary files. |
| Competing validation report | A report committed between the original existence check and publication kept its original bytes. |
| Bronze manifest publication failure | The failed attempt removed the Bronze file it had just linked, published no inventory entry and left no temporary files. Retrying acquired the fixture normally. |
| Abrupt reporting process exit | A subprocess exited just before publication. Its staged JSON remained local and the API reader reported the snapshot missing. A retry published successfully without consuming the abandoned staging file. |
| Incomplete Silver/Gold run | An injected Gold write error published no output directory. Retrying preserved the source and produced Silver, Gold and the rejection log. A second clean replay reproduced all three fixture files. |
| Invalid data and stale evidence | A missing Bronze column and unsupported manifest versions were refused. Changing Gold after export invalidated the saved preview. Restoring the original Gold bytes re-enabled the preview. |
| Duplicate source records | Two identical valid source rows remained at their distinct input positions, and the malformed row was quarantined. This preserves the current inclusion rules. |
| Real January replay | Validation, transformation and export ran in a separate output folder against the recorded January Bronze fingerprint. Silver and Gold matched the original hashes above, the report contained 2,926,979 January trips, and a second publication left the replayed preview digest intact. |

```powershell
& $py -B -m unittest discover -s tests -p 'test_nyc_tlc*.py' -v
& $py -B -m unittest discover -s tests
```

The focused suite passed 23 tests. The full locked environment passed 310.
If a process is killed before a completed publication, stop any other
writer and inspect abandoned staging files. Bronze still has a two-file
publication window. A hard stop between the raw file and its manifest can
leave an unlisted raw file. Move an inspected orphan to a separate local
review directory before attempting acquisition at the same path. This
rehearsal covers local process and I/O failures. Target storage outage,
power-loss durability and provider retry limits remain separate evidence.

## Taxi assistant snapshot and model fallback

On 12 December 2026, the local checks at `10e80c36a49cc4da409a46b67067a11ebb602706` qualified the
signed-session assistant for revised data and unavailable model routing.
At the previous revision `0787d22`, a test that redistributed daily trips
without changing their monthly total returned an answer under the same Gold
fingerprint. The transform now records an independent date-to-count map.
The reporting exporter and the API compare daily trip counts to that map
when it exists. Older manifests remain readable. Regenerate from verified
Bronze into a clean output folder to give an older snapshot this extra
integrity check.

| Check | Observed result |
| --- | --- |
| Revised fixture | The answer changed from a tie of 100 trips on 2 and 5 January to 122 on 1 January, with a new Gold fingerprint. Changing only the preview's date-to-count distribution returned HTTP 503 with no answer or citation. |
| Citation link | Chromium followed a link containing the original Gold fingerprint and opened the matching report. After the fixture changed, reopening that link explained that the cited snapshot was no longer active and offered to ask again. |
| Optional router timeout | A simulated timeout produced an unsupported response with no value, citation or snapshot read. The supported exact question still returned its deterministic cited answer without calling the model. |
| Real January regeneration | The new manifest reconciled all 35 daily dates, including four outside January. Gold and Silver matched the hashes above. The authenticated API, Power BI export and deterministic answer reconciled to 2,926,979 trips across 31 January pickup dates. |

All 312 Python tests and 12 Chromium tests passed locally. The browser
regression uses synthetic response fixtures. The provider-derived January
regeneration exercised the deterministic route with the model disabled.
The prior local model evaluation and the independent human review are
separate evidence.

```powershell
& $py -B -m unittest discover -s tests -p 'test_metrics*.py' -v
& $browser -B -m unittest discover -s tests/browser -p test_dashboard_acceptance.py -v
```

Run the browser suite against an isolated production build at
`DATANEXUS_BASE_URL`. The exact fresh-month reproduction commands are above.

## Taxi assistant scope evaluation

On 12 December 2026, the [evaluation runner](../../scripts/evaluate_taxi_assistant.py)
froze the scope questions and January Gold fingerprint at
`a98abfcd1697cea0c5944428538a860c9beec380` before the first run.
The runner scores the numerical answers and citations against the pinned
Gold file. The reference values are 2,926,979 total trips, a peak of
109,088 trips on 18 January, 94,418.68 trips per day, and coverage from
1 through 31 January 2024.

The 27 checks consist of four exact-question controls, four new supported
paraphrases, 16 abstentions and three access or request-scope checks.
The abstention cases cover annual or partial-period requests, other or mixed
datasets, distance or hourly rates, and money or currency conversions.
A passing abstention has no numeric value or citation.

The first run passed **26/27**. The first model-routed paraphrase returned
unsupported after 5,143 ms, consistent with the router's five-second
timeout. All 16 scope abstentions passed. The model's residency before that
run was unmeasured. The rerun at `3ad35a5a43a7db16ef8f6eb8947211a89df8c11f`
confirmed Qwen3 was already resident and passed all checks. It used the
same cases, reporting data and production routing code.

| Suite | Passed | Loopback model requests | Median / maximum API time for model-routed requests | Local report SHA-256 |
| --- | ---: | ---: | ---: | --- |
| Scope boundary, first run | 26/27 | Unmeasured | First model-routed question took 5,143 ms | `7f498421535209bb94adec98860850dc17bb78acc97a620e4df11206f54c8f3b` |
| Scope boundary, warm rerun | 27/27 | 20 | 220 / 458 ms | `4cc04ab2f6eaa7db6f9021aeb9920270f6272c6f3fd95b0da258faf4dd8c076f` |
| Original regression, warm | 23/23 | 11 | 192 / 415 ms | `e868372624346495cd7ba8577998de851244c18c2fae34c381c701f6624ed821` |
| Earlier fresh suite, warm | 19/19 | 13 | 215 / 329 ms | `351383051846a40fea13933fe495ade0ab57e32e9b90239f87df8e76cd9a798d` |

The live loopback model was `qwen3:8b` with SHA-256
`500a1f067a9f782620b40bee6f7b0c89e17ae61f686b92c24933e4ca4b2b8b41`.
The routing system prompt SHA-256 was
`4f78e1996e6e63a490362ab2e477c2e928ae9cf2dbc27c952cc23b17d30f9a47`.
Usage counts are model-request attempts. Token counts were unmeasured.
The latencies are from authenticated requests in the local harness, with
no claim about deployed performance. The questions and scoring reviewed
here are in English. All 312 locked-environment tests also passed.
Independent human review is pending.

With the locked environment, the pinned January Gold snapshot and the
configured local model, run:

```powershell
& $py -B scripts/evaluate_taxi_assistant.py --candidate . --data-root data/dev --suite boundary
& $py -B scripts/evaluate_taxi_assistant.py --candidate . --data-root data/dev --suite regression
& $py -B scripts/evaluate_taxi_assistant.py --candidate . --data-root data/dev --suite fresh
```

## Signed-in Portal accessibility checks

On 12 December 2026, the local Chromium run compared `06b784f` with
`31f10ced3255d3169c5321687d57816d9943dd77` using the production Next.js build, a disposable operator and
the pinned January Gold snapshot. The sign-in route, Portal home, historical
workspace and taxi assistant were included.

| Check | Observed before and after |
| --- | --- |
| Keyboard and visible focus | At narrow widths, Tab reached controls in the offscreen home and workspace menus. Now the first Tab reaches a visible skip link. The workspace drawer moves focus to its close button, wraps Tab in both directions, and restores focus to **Open menu** on Escape. |
| Authenticated journey | The sign-in skip link moved focus to the form area. Tab reached Username and Password in order, and Enter submitted. After login, the historical explorer appeared and the assistant displayed 2,926,979 trips with the expected Gold fingerprint. |
| Reflow | At a 320 CSS pixel viewport, the home and historical documents previously measured 341 and 380 CSS pixels wide. Both now fit 320. The four routes fit at 640 and 320 CSS pixels, equivalent to the horizontal space at 200% and 400% zoom from a 1280 CSS pixel viewport. Wide data tables can scroll within their own containers. |
| Contrast | The six sampled text colors improved from below 4.5:1 to at least 5.52:1, using computed colors and the lighter stop for the selected gradients. |

| Sampled text | Before | After |
| --- | ---: | ---: |
| Sign-in submit label | 2.14:1 | 6.56:1 |
| Sign-in help | 3.33:1 | 5.59:1 |
| Active workspace tab | 2.52:1 | 5.52:1 |
| Historical evidence description | 3.68:1 | 5.92:1 |
| Historical evidence rows | 3.27:1 | 6.17:1 |
| Historical evidence caveat | 3.63:1 | 6.25:1 |

The checks use the [WCAG 2.2 contrast](https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum.html)
and [reflow](https://www.w3.org/WAI/WCAG22/Understanding/reflow.html) criteria
as references. The width checks used Chromium viewport sizing. Native
browser zoom controls, screen-reader checks and a site-wide review remain
outside this evidence.

```powershell
npm --prefix apps/web run build
& $browser -B scripts/smoke_nyc_tlc_portal.py --api-python $py
& $browser -B -m unittest discover -s tests/browser -p test_dashboard_acceptance.py -v
```

The real-data smoke passed. The browser suite also passed all 13 tests
against the production build, including the new keyboard and reflow
regression with synthetic reporting data. All 312 locked Python tests passed.

## Historical reporting workload and recovery

On 12 December 2026, the [rehearsal script](../../scripts/rehearse_nyc_tlc_portal.py)
at `95e43fe1430daf6a46e8fa684d59e9ce6187d5e0` exercised a production-built Next.js
Portal and FastAPI over loopback on a Windows 11 host with 24 logical CPUs.
The application code was unchanged from `d802f79`. A disposable account
and a copy of the January 2024 snapshot were used. The report returned the
expected daily rows and Gold fingerprint, and the deterministic assistant
returned the cited total of **2,926,979 trips** with the model disabled.
Anonymous reporting returned HTTP 401.

Each worker group sent 16 report requests and 16 assistant requests after
warm-up. All **96 of 96** authenticated requests passed the data checks.
Throughput combines both endpoints. Latency is in milliseconds.

| Concurrent workers | Requests/s | Report p50 / p95 | Assistant p50 / p95 |
| ---: | ---: | ---: | ---: |
| 1 | 14.82 | 63.568 / 113.237 | 63.934 / 95.877 |
| 2 | 15.20 | 57.651 / 121.952 | 62.128 / 2,103.774 |
| 4 | 15.12 | 91.219 / 2,100.092 | 84.993 / 2,112.346 |

The concurrent runs exposed roughly two-second tail latency, with similar
throughput across worker groups. At 16 observations per endpoint, the
nearest-rank p95 is the slowest observation in each group. This run measures
one host and a warmed, deterministic reporting path. Production latency and
capacity remain unmeasured.

| Rehearsal fault | During fault | Time from recovery action to reconciled responses |
| --- | --- | ---: |
| Active snapshot removed from the disposable data root | Both endpoints returned HTTP 503 | 180.8 ms |
| FastAPI stopped while Next.js stayed running | Both endpoints returned HTTP 503 | 1,921.8 ms |

The restore copied and verified SHA-256 for all four backup files, including
Gold `83c48e046142632ba187db04ee5c72f64c9a10b5d2d6b9f23618699f24d4d180`.
Both endpoints returned the original data after each recovery. The signed-in
session remained usable after the restart, and the separately revoked session
still received HTTP 401. The timings start after the fault was observed and
exclude detection time. The run used a local backup, so production recovery
time and recovery point objectives remain unverified.

```powershell
npm --prefix apps/web run build
& $py -B -m scripts.rehearse_nyc_tlc_portal --data-root data/dev --requests-per-route 16
& $browser -B scripts/smoke_nyc_tlc_portal.py --api-python $py --data-root data/dev
```

The real-data Chromium smoke also passed with the shared launcher, including
keyboard sign-in, the reporting view, narrow layouts and the deterministic
assistant citation.

### Windows loopback latency follow-up

On 12 December 2026, two comparisons used the same Portal build, API
revision and January Gold on the same host. Each comparison used one
disposable session and four workers and sent 24 requests per endpoint
on each path. It exercised FastAPI directly and then the same Next.js
process via `localhost` and `127.0.0.1`.

| Client path | Slowest response across the two comparisons |
| --- | ---: |
| Direct to FastAPI | 156.04 ms |
| Through Next.js via `localhost` | 2,294.33 ms |
| Through Next.js via `127.0.0.1` | 257.10 ms |

The existing API request histograms recorded no responses above 500 ms in
these comparisons. Two fresh connections per hostname to the same IPv4
listener measured HTTPX's `connection.connect_tcp` span. It took
2,054.20–2,081.21 ms with `localhost` and 1.49–30.09 ms with `127.0.0.1`.
All four probes returned the expected HTTP 401 from the anonymous report
route. The delay occurred during the client's hostname-based connection
setup, before the application processed the request.

The [local launcher](../../scripts/smoke_nyc_tlc_portal.py) now uses
`127.0.0.1` for readiness, sign-in and requests, matching the existing
listener. At `a2472d3bc71a99373154a844748af9e8abdc0e8d`, three consecutive runs of the
rehearsal command above used the same verified snapshot and returned the
expected data on **288 of 288** authenticated workload requests. The
ranges below compare each run's p95, with 16 observations per route and
worker group in each run.

| Concurrent workers | Requests/s | Report p95 range | Assistant p95 range |
| ---: | ---: | ---: | ---: |
| 1 | 14.68–20.23 | 56.05–108.38 ms | 66.94–155.15 ms |
| 2 | 9.81–22.83 | 162.95–407.17 ms | 163.05–405.26 ms |
| 4 | 20.77–37.47 | 139.54–244.51 ms | 137.27–248.57 ms |

Both endpoints again returned HTTP 503 during each simulated fault and
reconciled after recovery. The local restore took 193.5–585.7 ms and the
API restart took 1,394.3–1,981.0 ms after the faults were observed. Existing
sessions and revocations survived all three restarts. Chromium also passed
the real-data smoke using the same launcher. These results describe the
local test setup. The Portal and API request handling were unchanged.

## Exact taxi citation revision

On 12 December 2026, the local Portal and API at
`f01c90b85f32aae38af2f32783831d870839a9be` bound new taxi assistant citations
to both the Gold file and the exact reporting-preview JSON. The API hashes the
bytes it reads and verifies, and the Portal checks the preview fingerprint
before showing the cited report. Previously saved Gold-only links still
check the Gold fingerprint. Re-exporting the preview can give it a new
fingerprint even when the underlying Gold and totals stay the same.

The January 2024 test used a disposable copy of the real local snapshot and
a disposable sign-in. Gold stayed at
`83c48e046142632ba187db04ee5c72f64c9a10b5d2d6b9f23618699f24d4d180`.
The first preview was
`661e326a64e226ebede7f689c6f6bbee85ef59df05767f8a45ff4630d0dff14d`.
The preview with a different export timestamp was
`93cc3e8715c5fbe9f3031ee8c8b4e288e5becee35bcefc9fd3d666e87792a223`.
Only the disposable preview was replaced.

| Chromium check against the local production build | Observed result |
| --- | --- |
| Ask the supported trip-total question and follow the citation | The link opened the exact preview, and the answer was 2,926,979 trips. |
| Replace the preview while keeping Gold fixed and reopen the old link | The report showed that the cited snapshot was no longer active, with no analytics visible. |
| Follow the link to ask again | The same answer cited the new preview, and the report opened. |
| Temporarily remove and then restore the replacement preview | The Portal returned HTTP 503 and showed the unavailable state. Restoring the preview made the new citation usable again. |

```powershell
& $py -B -m unittest discover -s tests
npm --prefix apps/web run lint
npm --prefix apps/web run build
& $browser -B scripts/smoke_nyc_tlc_portal.py --api-python $py --data-root data/dev
```

All 312 Python tests and 13 Chromium acceptance tests passed. The API
regression checks the fingerprint
against the preview bytes and verifies that the report and assistant agree
after a change. The browser regression uses synthetic responses to check
replacement of the preview as well as the behavior of old Gold-only links.
The real-data smoke used the deterministic question path with the model
disabled. No provider data was published.

## Taxi reporting dollar and mileage verification

On 12 December 2026, a fresh January transform used the recorded official
archive. Its Gold Parquet retained SHA-256
`83c48e046142632ba187db04ee5c72f64c9a10b5d2d6b9f23618699f24d4d180`.
The transform now records the rounded daily dollar and mileage figures.
The reporting exporter checks these figures against Gold, and the API
checks that the preview agrees with the same fingerprinted manifest.

The authenticated API and the taxi-only Power BI export reconciled on
all 31 January dates. They reported **2,926,979 trips**, **USD
80,339,725.08** in reported trip totals, and **10,714,036.37 miles**.
The test altered only disposable artifacts. The last verified Power BI
export stayed byte-identical during each refusal.

| Disposable fault | Authenticated API | Taxi-only Power BI export |
| --- | --- | --- |
| Change one daily dollar total in the preview | HTTP 503 | Refused the mismatched values |
| Change one daily mileage figure in the preview | HTTP 503 | Refused the mismatched values |
| Temporarily remove referenced Gold | HTTP 503 | Refused the missing file |

Restoring the artifacts returned the API to HTTP 200. The export's
SHA-256 was `dfc19d133e623a94d438e9a192f98f49a21948bc74bff480debec36307d172b6`.
The 313 Python tests passed, including the newer-manifest, legacy fixture,
and Power BI regression checks. Re-run the
[January reproduction](#reproduce-the-january-journey) to generate a
preview that includes the new checks. Earlier manifests remain readable
with their original validation scope.

### Portal display of the dollar and mileage checks

On 12 December 2026, Chromium opened an older January preview and the
regenerated January preview in separate local Portal sessions. Each used
a disposable copy of the reporting artifacts and showed 2,926,979 trips.
The older report explained that the daily dollar and mileage checks were
unavailable. The regenerated report confirmed that those figures
matched the transform manifest.

The API derives this status from the manifest after validating its
fingerprint and the daily values. A regression confirms that a flag
written into an older preview cannot mark it verified. In the real-data
browser check, altering one dollar total returned HTTP 503 and displayed
the unavailable state. Restoring the original preview restored the
confirmation.

### January and February Portal selection

On 12 December 2026, an isolated production build used the previously
verified January and February reporting artifacts and a disposable
operator. Chromium changed months from the same report panel. January
showed 2,926,979 trips. February showed **2,966,765 trips over 29 pickup
dates**, with 29 February visible and the date range ending on that day.
Reload and Back/Forward restored the month in the address.

| Check | Observed result |
| --- | --- |
| Unsupported or repeated month parameter | Portal returned HTTP 422. |
| Missing February preview | Portal returned HTTP 503 and retained the February selection with the report unavailable. |
| Restore the February preview and refresh evidence | The same selection showed the February dates and totals again. |
| Month change from a pinned report link | The browser regression removed the earlier citation fingerprint when choosing a different month. Back restored the earlier link. |

The selector switches the historical Taxi report. The Taxi Metrics
Assistant and Unified Power BI Taxi export retain their January scope.
[February API checks](phase-2-3-nyc-tlc-reporting.md#february-api-verification)

### February quality and reporting reconciliation

On 12 December 2026, a clean February transform used the previously
validated TLC archive. The regenerated Gold Parquet had SHA-256
`794e0b5cde8a68cc96d41e734378ee60374e945da9de92f5214a43cdb7e061af`.
The February report and quality endpoints returned the same preview
fingerprint, `8960014c91f1760963dc9db57fb33695a7497c19c5c57438de950276a6e3159a`.

Changing the month in Chromium updated both panels. February’s
3,007,526 scanned records reconciled to 2,966,779 accepted and 40,747
quarantined. Fourteen accepted out-of-month trips left 2,966,765
trips across 29 in-month dates. The regenerated preview confirmed the
daily dollar and mileage checks and showed USD 80,980,208.77 in source
trip totals and 11,490,023.75 reported miles.

The quality proxy returned HTTP 401 for an unsigned request and HTTP
422 for unsupported and repeated month values with a signed session.
Removing the disposable February validation file made the quality
request return HTTP 503 while the February Gold report remained
visible. Restoring the file and refreshing recovered the quality
panel. A separate browser regression changed one response fingerprint
and verified that the Portal withheld mismatched quality figures.

### Month-scoped Taxi Metrics Assistant

On 12 December 2026, a production build of the Portal was tested on
loopback against validated local January and February previews. The
report’s assistant link kept the selected month. January returned
2,926,979 trips. February returned 2,966,765 trips and covered 1–29
February. Its citation reopened the February report with both preview
and Gold fingerprints pinned to the source evidence.

A January question asked in February returned an abstention without a
citation. Removing the disposable February preview returned HTTP 503
while the January result was still available. The Portal rejected
anonymous requests with HTTP 401 and rejected unsupported and repeated
month parameters with HTTP 422. February uses exact question matching.
January’s four exact questions and three access controls also passed
the independent evaluator.


### February taxi selection in the Unified Power BI export

On 12 December 2026, the taxi-only export and the local eight-domain
preview both included January and February as separate dataset rows.
The local preview used fictional Dubai values and contained 10
dropdown selections across eight domains. The two taxi selections
matched the protected reporting loader on trip counts, dollar totals,
and mileage for all 60 dates.

| Taxi selection | Dates | Accepted trips | Trip totals | Reported miles |
| --- | ---: | ---: | ---: | ---: |
| January 2024 | 31 | 2,926,979 | USD 80,339,725.08 | 10,714,036.37 |
| February 2024 | 29 | 2,966,765 | USD 80,980,208.77 | 11,490,023.75 |

Removing the February preview in an isolated copy caused the export
to fail and preserved the prior JSON file byte for byte. Automated
regression checks also rejected incorrect month, raw source, and
Gold fingerprints. The February export requires explicit opt-in.
The isolated project opened in Power BI Desktop. The window did not
expose a capture or an accessibility tree, so this run verifies the
export and leaves the visual dropdown check open.

## Production acceptance

The release gate still returned **BLOCKED, 0/16**. The priority for external
acceptance is **provider rights and retention**. It determines which data can
leave the local environment or be used in a pilot. A representative
workload, resource ceilings and a latency budget remain to be measured in
an approved target environment. Each production gate still needs its own
approved evidence.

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

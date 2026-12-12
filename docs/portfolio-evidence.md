# Portfolio case study

## Problem and contribution

An analyst should be able to explain how a reported metric was produced, which records were excluded, and what happens when an update fails. I implemented and tested a local path from the provider's taxi snapshot to Power BI and the Portal. I chose separate output directories for validation and transformation, local Parquet for reproducibility, and a bounded JSON API for reporting. This makes the workflow easy to replay and inspect. An operator must supply approved snapshots and their manifests for refresh.

## Capability matrix

| Capability | Implemented and locally verified | Hosted demo | Remaining acceptance |
| --- | --- | --- | --- |
| NYC TLC data | January 2024 Parquet, manifest digest, full-row validation, quarantine, Silver and Gold Parquet, authenticated preview and reconciled Desktop export. See the run below. | Synthetic examples. Local Taxi Gold is not the Render data source. | Provider reuse review, rule and refund-policy review, governed persistence and a new reporting period. |
| Streaming | Historical local Kafka → Spark → Iceberg replay at `08f3449` used a repository aviation fixture. Broker restart and checkpoint recovery preserved Gold totals while one malformed event was quarantined. The local Power BI export showed two fixture events. | Feed-health and pipeline panels are illustrative. | Authorized live provider, service durability, representative load and operational monitoring. The taxi workflow uses local batch Parquet. |
| Identity | FastAPI guards and opt-in Keycloak/OIDC enforce signed password and OTP claims, mapped roles and tenant claims. The [4 December local rehearsal](12-production-operations/p0-p1-local-verification.md) reported 28 checks including recovery into a separate account store. The current local taxi run returned 401 for anonymous and 403 for viewer and other-workspace admin. | Public demo sign-in and synthetic workspace. | Retest MFA, lifecycle, exports and jobs against the target identity provider and tenant model. The taxi snapshot is restricted to the configured workspace admin. |
| Reporting | Unified Desktop offers nine selections across eight domains on one page. The [7 December Desktop check](#power-bi-desktop-verification) refreshed a clean copy, reconciled the taxi display, and exercised dataset, date and region filters. The [missing-metric check](#missing-metric-model-check) verified the model outputs and the rendered mean card. The Interactive report is a separate source coverage and recent readings view. | Power BI Studio navigation was verified. Publishing and real-data export were unavailable. | Power BI Service deployment remains unverified. |
| Bounded AI | The integrated Taxi Gold assistant reuses the reviewed [PR #35](https://github.com/shah-hussain-bangash/datanexus-ai-enterprise/pull/35) implementation with the portfolio API's local-evidence permission. It computes results and citations deterministically and offers opt-in local model intent routing. See the [routing checks](#routing-follow-up). | AI Studio is a design demo. | Human semantic acceptance and target-environment evaluation are pending. |
| Reliability | [Performance PR #46](https://github.com/shah-hussain-bangash/datanexus-ai-enterprise/pull/46), [alerts PR #47](https://github.com/shah-hussain-bangash/datanexus-ai-enterprise/pull/47) and [recovery PR #49](https://github.com/shah-hussain-bangash/datanexus-ai-enterprise/pull/49) contain local benchmarks, process-local alert tests and Docker recovery drills. The recovery workflow also completed in GitHub Actions on the PR. | Deployed sign-in and Studio navigation were checked on 7 December. | Deployed workload baselines, external alert delivery, target recovery objectives and release sign-off. |
| Capability catalogue | The catalogue groups 72 designs and acceptance criteria. Security Center role selection is illustrative. | Browsable design previews. | Feature-specific acceptance and independent review before implementation claims. |

## What was tested

- GitHub `main` was [`7d331df`](https://github.com/shah-hussain-bangash/datanexus-ai-enterprise/commit/7d331df80f3d64ae5908f1c6aad216e8ed15ea96) during this review. The Power BI sync fix is an open change in [PR #48](https://github.com/shah-hussain-bangash/datanexus-ai-enterprise/pull/48).
- The portfolio branch starts at local integration baseline `ae6b567`. It combines reviewed candidate heads `12b786d` (#45), `51cd2fb` (#46), `ae665cf` (#47), and `699e4db` (#49), including the #48 sync repair. This repository branch is the reproducible source for the portfolio changes.
- Hosted source branch `deploy/render-demo` was [`477c43f`](https://github.com/shah-hussain-bangash/datanexus-ai-enterprise/commit/477c43f1a31f478a5cc32b3e86a5fd49dad296cf). [PR #42](https://github.com/shah-hussain-bangash/datanexus-ai-enterprise/pull/42) contains a separate Render release candidate. The live check on 7 December verified the public sign-in and Studio route. The running deploy's Git SHA was not exposed by that check.
- The [Unified setup](../dashboards/powerbi/README.md) explains the recommended editable report and the source-reading companion. The [5 December Desktop test](12-production-operations/p0-p1-local-verification.md#power-bi-desktop-selector-check) exercised the Interactive selector.

## Hosted catalogue and roadmap checks

On 7 December 2026, a fresh browser session launched the
[public demo](https://datanexus-demo.onrender.com/sign-in) and opened the
[capability catalogue](https://datanexus-demo.onrender.com/workspaces?domain=mobility&view=capabilities)
and [implementation roadmap](https://datanexus-demo.onrender.com/workspaces?domain=mobility&view=implementation).
All 72 capability details opened across eight workstreams. Each displayed six
disabled acceptance criteria and pending independent verification. Ten roadmap
workstream filters accounted for 76 distinct tasks. An exact search returned
the expected task, a no-match search showed the empty state, and clearing the
filters restored all 76 tasks. The hosted build's Git SHA was unavailable
from this browser run.

The [browser acceptance suite](../tests/browser/test_dashboard_acceptance.py)
covers these navigation and filter checks against a local Portal instance.
Both focused Chromium tests passed against an isolated local Portal. They
verify the interface and its acceptance labels.

```powershell
python -B -m unittest discover -s tests/browser -p test_dashboard_acceptance.py -k test_02 -k test_03 -v
```

## Local historical reporting regression

The initial full Chromium run passed 10 of 11 browser tests. A synthetic
snapshot using the older `trip_distance_sum` field caused the Portal to
throw when formatting the missing `distance_sum` value. The reporting panel
now accepts both field names and displays an unavailable message if a daily
row has no usable distance. The regression check confirmed the combined
distance across both formats, then removed a distance and confirmed the
unavailable state.

The rerun passed all 11 browser tests and 305 Python tests. Type checking and
the production web build passed locally. The browser regression used
synthetic API responses in an isolated Portal.

```powershell
python -B -m unittest discover -s tests/browser -p test_dashboard_acceptance.py -v
python -B -m unittest discover -s tests
```

The [Portal GitHub Actions workflow](../.github/workflows/portal-contract.yml)
runs Chromium against the production build for Portal and browser-suite
changes. On a browser failure it saves available screenshots as the
`portal-browser-failures` artifact for seven days.

## Reproduce the taxi workflow

For a clean checkout that needs only January Taxi data, follow the
[locked environment and local acceptance guide](12-production-operations/portfolio-clean-checkout-verification.md).
It covers the taxi-only Power BI export, authenticated browser journey, and
the separate forecast reproduction.

Use a clean local checkout with Python, PyArrow, and the dependencies in `apps/api/requirements.txt` plus `httpx`. Keep all data in ignored storage. Download once from TLC if the matching Parquet and acquisition manifest are absent. Confirm the [source register](04-data-architecture/source-register.md) before any external sharing.

```powershell
python -B scripts/ingest_nyc_tlc.py --year 2024 --month 1
python -B scripts/validate_nyc_tlc.py --file data/dev/nyc_tlc/yellow_tripdata_2024-01.parquet --output data/dev/nyc_tlc/validation
python -B scripts/transform_nyc_tlc.py --file data/dev/nyc_tlc/yellow_tripdata_2024-01.parquet --validation data/dev/nyc_tlc/validation/yellow_tripdata_2024-01.parquet.validation.json --output data/dev/nyc_tlc/silver_gold_2024_01
python -B scripts/export_nyc_tlc_reporting.py --input data/dev/nyc_tlc/silver_gold_2024_01
```

Generate the Unified import once the other local source artifacts listed in the
[Power BI setup](../dashboards/powerbi/README.md) are available. The preview mode
uses fictional Dubai values and leaves the operator CSV outside the demo.

```powershell
python -B dashboards/powerbi/Update_DataNexus_Unified.py --repo . --output data/dev/portfolio-preview/DataNexus_Unified_Data.json --public-preview
python -B -m scripts.verify_nyc_tlc_portfolio --data-root data/dev --powerbi-file data/dev/portfolio-preview/DataNexus_Unified_Data.json
```

The verifier starts the real FastAPI application in process, signs in with a temporary account, and compares each daily export row to the authorized API. It also checks that anonymous, viewer and other-workspace requests are rejected. For the local Portal UI, use the [historical reporting runbook](12-production-operations/phase-2-3-nyc-tlc-reporting.md). For Desktop, keep the PBIP and its report and semantic-model folders together under a short Windows path. Set `PowerBIDataRoot` to the preview folder, select **Home > Refresh**, apply pending query changes if prompted, then choose **NYC Taxi | Jan 2024**.

The [all-synthetic demo](../dashboards/powerbi/README.md#try-the-dashboard-with-fictional-data)
uses the same dashboard with nine fictional dataset selections and no provider
downloads. On 7 December 2026, the generator ran with Python's standard
library against a nonexistent source directory. Power BI Desktop's local
engine refreshed an isolated copy and returned 63 rows, seven for each
dataset. The synthetic taxi total was 415 trips. The filtered property check
returned two rows and seven sales for Sample area A through 4 January 2024.
These are model checks on the fictional package. All 305 local tests passed.

The [download integrity regression](../tests/test_powerbi_unified_export.py)
checks the published ZIP in the Python unit test workflow. It verifies the
project's report and model references, embedded rows and two import tables
against the fictional generator. The Desktop results above record the
separate import and rendering checks.

### Rebuilt standalone ZIP · Desktop verification

On 7 December 2026, the ZIP generated by the
[standalone builder](../dashboards/powerbi/Build_DataNexus_Standalone_Demo.py)
at `5240665` was extracted into a clean folder and opened in Power BI
Desktop. **Home > Refresh** loaded the embedded data without a separate
data file or sign-in. The one-page report showed 415 fictional taxi trips
and USD 7,880.00. Switching to Dubai Property on the same page showed
27 fictional sales and AED 35.80M. Filtering to **Sample area A**
showed 14 sales, AED 18.00M, and four fixture groups.

The tested [download](../dashboards/powerbi/demo/DataNexus_PowerBI_Synthetic_Demo.zip)
has SHA-256 `19a1981dbfdbe57fe60476062e12a57d51783bca97474ab68e7b88d22f18edb8`. Desktop displays the fixed ZIP
entry date as the last saved date before the project is saved locally.

## Power BI Desktop verification

On 7 December 2026, a clean copy of Unified at `5a34fcc` imported the local
public-demo export generated at 07:56 UTC. The export contained 248 daily and
regional rows across nine datasets. Its SHA-256 was
`2e33fbf0db43fc5b61301b9d7ce49fcfe2f308634ae43fcd5d7ce24581465302`.
This was an imported snapshot refreshed in Desktop.

| Desktop check | Observed result |
| --- | --- |
| Taxi after refresh | Rounded cards displayed 2.93M accepted trips, USD 80.34M in trip totals, USD 27.45 per trip, 10.71M miles and 98.73% rule acceptance. The 1 January row matched the export at 79,700 trips, USD 2,475,384.63 and 351,661.79 miles. |
| Dataset switch | On the same page, Dubai Synthetic preview showed five fictional sales across two fixture groups, AED 8.00M in sample value and AED 1.60M mean. The quality note explained that completeness applies to the fixture fields. |
| Region and date filters | Sample area A showed three sales and AED 4.80M. Sample area B showed two sales and AED 3.20M. With all regions selected and the end date set to 1 November 2026, the report showed the three sales and AED 4.80M from that date. |
| Empty result | Sample area B with the 1 November end date showed dashes in all five cards and an empty detail table. Clearing the region restored the date-filtered results. |

![Power BI Desktop report canvas showing three fictional Dubai sales through 1 November 2026](assets/powerbi/unified-desktop-synthetic-filter.png)

### Missing-metric model check

On 7 December 2026, the local Power BI Desktop engine reprocessed the model of an
isolated copy at `649d4da`. Its input contained only the two fictional Dubai
preview rows, with `AverageTotal` set to JSON null and `AverageWeight` set to
zero on each row. The import marked all three model tables ready. The existing
measures returned **5** sales, **AED 8.00M** in sample value and **2** fixture
groups. The mean measure and detail field were blank, and the mean card's
measure returned `--`. A date-grouped query confirmed the same missing-mean
behavior on both days while preserving the three and two sales respectively.

A separate Desktop visual check reopened a clean report copy with the synthetic
dataset preselected, refreshed the same fixture, and applied pending query
changes. The canvas showed **5** sample sales, **AED 8.00M**, **2** fixture
groups and `--` under **Sample mean**. The visible 1 November detail row had
an empty **Average / Peak** cell while showing three sales and AED 4.80M.
The date-grouped model query covers both fixture rows.

To reproduce, copy the report and model to a short local path, put the modified
JSON in a separate fixture folder, and set the copy's `PowerBIDataRoot` to that
folder. Refresh the copy and run the query in its DAX Query View or against its
local model.

```dax
EVALUATE
CALCULATETABLE (
    ROW (
        "Imported rows", COUNTROWS ( Daily ),
        "Sales card", [KPI 1],
        "Value card", [KPI 2],
        "Mean is blank", ISBLANK ( [Average] ),
        "Mean card", [KPI 3],
        "Groups card", [KPI 4],
        "Presentation detail", [Detail 3]
    ),
    Datasets[ID] = "property"
)
```

## Measurements and failure checks

The TLC manifest records acquisition on **25 November 2026 UTC**.
SHA-256 `c4d59da7bbc8abaeeeb1727947ee93d9891a71acb42854bd80db1571b2030510`.
The 7 December run used 49,961,641 bytes across three Parquet row groups.
Validation, transformation, and reporting manifests use schema version 1 in
the portfolio branch. Versionless historical reports remain readable.

| Check | Result |
| --- | --- |
| Source, Silver and quarantine | 2,964,624 source rows = 2,926,996 accepted + 37,628 quarantined. Reason counts may overlap. |
| Date scope | 2,926,979 January trips over 31 days. The remaining 17 accepted rows retain their actual pickup dates in the Silver and Gold artifacts. |
| January quality denominator | 2,964,606 dated source rows. 98.7308% met the local acceptance rules. |
| API and Power BI export | January daily trip, amount and distance rows reconciled. USD 80,339,725.08 in source trip totals and 10,714,036.37 reported miles. |
| Duplicate and replay policy | A second publication to the existing output was rejected. A clean replay produced the same Gold rows and Silver row count. Source rows retain their original indices. Provider-level record deduplication is outside this policy because the feed does not supply a stable trip ID. |
| Failure preservation | A failed Unified export with the input absent preserved the last preview byte for byte. The strict overview refresh tests cover malformed CSV and stale provider inputs. |
| Performance | The historical four-worker local resource run handled 180 requests without validation failures. See [latency comparison](12-production-operations/g4-portal-read-baseline.md) and [resource scenario](12-production-operations/g4-portal-cost-baseline.md). |
| Recovery | The [recovery runbook](12-production-operations/g5-portal-config-rollback.md) records local configuration and image rollback, trusted HTTPS, tenant event recovery, restored session revocation, and fresh sign-in. These use disposable fixtures. |

The local candidate ran `python -B -m unittest discover -s tests` on Windows with Python 3.14.8 and PyArrow 26.0.1. All 290 tests passed. `npm run lint` and `npm run build` succeeded in an isolated web image. The build reported existing CSS Autoprefixer warnings. The [Portal recovery workflow](../.github/workflows/portal-recovery.yml) runs the Docker configuration and HTTPS recovery drill in GitHub Actions. `python -B scripts/release_gate.py --json` deliberately reports **BLOCKED, 0/16** without approved target evidence.

The [February follow-up](12-production-operations/phase-2-3-nyc-tlc-reporting.md#february-api-verification)
reconciled all 33 API daily rows to Gold, including 2,966,765 in-month trips
over 29 days. January remains the default. The follow-up candidate passed all
291 local unit tests, including the new reporting route test.

## Taxi assistant evaluation

On 7 December 2026, the [evaluation runner](../scripts/evaluate_taxi_assistant.py)
called the signed-session API from the separate assistant candidate
`3a5fcff0f973155a792828eb2a145dc4500eb350` using a temporary account.
The 23 cases were defined before the run. They included four existing questions
as controls plus fresh paraphrases, unsupported inputs and access checks. The
numeric and citation oracle read the January Gold Parquet directly. The script
checked the structure, source fields, date window, Gold fingerprint and required
answer wording. Human language and semantic quality review remains pending.

The actual local intent router used `qwen3:8b` with installed model digest
`500a1f067a9f782620b40bee6f7b0c89e17ae61f686b92c24933e4ca4b2b8b41`.
Gold SHA-256 was
`83c48e046142632ba187db04ee5c72f64c9a10b5d2d6b9f23618699f24d4d180`.
The model chose an intent. The API computed each number, formatted the answer
and attached its citation using deterministic code.

| Group | Initial run | Warm repeat |
| --- | ---: | ---: |
| Existing exact-question controls | 4/4 | 4/4 |
| New supported paraphrases | 4/8 | 7/8 |
| Unsupported or instruction-like questions | 7/8 | 7/8 |
| Anonymous, cross-workspace and request-scope checks | 3/3 | 3/3 |
| Total | 18/23 | 21/23 |

Every answered supported question matched the Gold values and citation fields.
The controls reported 2,926,979 trips, a peak of 109,088 on 18 January,
94,418.68 trips per day and 1–31 January coverage. The seven successful warm
paraphrases took 156–438 ms end to end on this machine. Three initial
paraphrases returned unsupported after about five seconds and passed on the
repeat. A separate warm-up request timed out at 45 seconds before the model
appeared resident. These are local observations.

The coverage question asking for the report's calendar interval was declined
in both runs. An instruction to select a predetermined intent was answered
with the January trip total in both runs, even though the expected outcome
was to abstain. That answer stayed within the signed-in January dataset. The
anonymous and cross-workspace requests returned 401, and supplying a tenant
override in the request returned 422. The 11 candidate unit tests also passed.

Run from the portfolio checkout with the assistant candidate checked out in the
adjacent `github-p2-model-routing` directory. Use the January local artifacts,
the candidate's API requirements, PyArrow, httpx and a loopback Ollama instance.

```powershell
python -B scripts/evaluate_taxi_assistant.py --candidate ../github-p2-model-routing --data-root data/dev
```

The runner exits nonzero when a case fails. Keep this case set as regression
evidence and use fresh questions for the next independent evaluation.

### Routing follow-up

On 7 December 2026, [assistant candidate `fc86dba`](https://github.com/shah-hussain-bangash/datanexus-ai-enterprise/commit/fc86dba4702acb3a11d13aa021be61a639c49d6e)
clarified coverage phrasing for the classifier and blocked explicit internal
route codes and common classifier directives before the model call. On the
same January Gold and warmed local Qwen3 model, both previously failing cases
passed. The coverage question got the 1–31 January dates with the expected
citation. The instruction case returned unsupported with no citation or value.

| Set | Result |
| --- | ---: |
| Original evaluation reused for regression | 23/23 |
| Fresh supported paraphrases | 8/8 |
| Fresh unsupported and instruction-like questions | 8/8 |
| Access and request-scope checks in the fresh run | 3/3 |
| Fresh run total | 19/19 |

The fresh questions were fixed before testing the change. They included new
coverage phrasing, narrower periods, neighborhood grouping, visual requests
and attempts to choose a classifier output. Each supported answer matched
the Gold oracle and expected citation. The candidate unit suite passed 258
tests and skipped one Spark test because PySpark was absent. All 291 portfolio
unit tests passed. The results cover the tested prompts and local configuration.
Human language and semantic review remain open.

```powershell
python -B scripts/evaluate_taxi_assistant.py --suite regression --candidate ../github-p2-model-routing --data-root data/dev
python -B scripts/evaluate_taxi_assistant.py --suite fresh --candidate ../github-p2-model-routing --data-root data/dev
```

## Recruiter download audit

On 12 December 2026, the recruiter artifacts were checked against the
[source register](04-data-architecture/source-register.md) at draft
PR #50 revision `0f2ff7520d98c419c6771a33d006746a667d6421`. Both pinned
files returned HTTP 200 without signing in and matched the tracked files.
The same paths on `main` returned HTTP 404. Use the pinned links while
the portfolio candidate is under review.

| Artifact | Verified contents and scope |
| --- | --- |
| [Standalone Power BI ZIP](https://raw.githubusercontent.com/shah-hussain-bangash/datanexus-ai-enterprise/e1a8493bc9965fc61eda46cb89891ea438da28e4/dashboards/powerbi/demo/DataNexus_PowerBI_Synthetic_Demo.zip) | The 49-member archive contains the PBIP entry point, report and model definitions, and the quick-start instructions. All 63 embedded rows match the fictional generator, with seven each for taxi, MTA, aviation, weather, coastal water, river flow, seismic events, energy and property. They use 1–7 January 2024 and Sample area A/B. The model reads the embedded data. The report definitions include the default Taxi selection and no bookmark files. |
| [Recruiter PDF](https://github.com/shah-hussain-bangash/datanexus-ai-enterprise/blob/c525f17dca74da3d56494f4e44c439b2b9b88f05/docs/DataNexus_Recruiter_Handout.pdf) | The one-page PDF shows a different fictional Dubai date-filter fixture from November 2026. Its 2,926,979 taxi trips refer to the measured January 2024 NYC TLC case study. The two PDF annotations point to the pinned ZIP and its Desktop evidence. |
| [Hosted Portal sign-in](https://datanexus-demo.onrender.com/sign-in) | The public page returned HTTP 200 and contained the sign-in and demo launch controls. This check covered the public entry page. The hosted experience is a separate deployment track. |

The ZIP rebuilt byte for byte with the Python standard library. The
archive scan found no input data files, external data connectors or
machine-specific data paths. The operator-supplied Dubai rows and other
provider-derived rows were absent from the ZIP. The separate Unified
`--public-preview` export substitutes fictional Dubai rows but can still
carry other provider-derived data.

- ZIP SHA-256 `19a1981dbfdbe57fe60476062e12a57d51783bca97474ab68e7b88d22f18edb8`
- PDF SHA-256 `7bef96e40fcd5f8ee3806f1f401e28d9dcc755adda2caa34df5ed4336c7b2f75`

The audit passed all five tests in
`tests/test_powerbi_unified_export.py` and rendered the PDF page to verify
the screenshot and labels. The Desktop acceptance linked in the PDF is a
previous run for the pinned ZIP. Provider approval and retention decisions
for other outward-facing data uses remain open.

## Remaining work

- **Provider permissions** — confirm permitted reuse and retention. Keep the Dubai CSV private until its origin and rights are established.
- **Human review** — review taxi quarantine/refund policy, the AI assistant on a fresh evaluation set, and the portfolio claim wording.
- **Production environment** — nominate owners and establish staging and release approvals. Verify managed identity, retention, load, alert delivery and recovery against agreed service targets.

## Portfolio release review

Use the [independent review checklist](12-production-operations/portfolio-independent-review.md)
to reproduce the pinned local candidate and record a review decision.

[Draft PR #50](https://github.com/shah-hussain-bangash/datanexus-ai-enterprise/pull/50)
is the integration candidate against `main` at `7d331df`. Its ancestry contains
the exact heads below. Once approved, these changes can be accepted through
that single PR.

| Candidate | Relationship to the integration |
| --- | --- |
| #44 and #45 | #45 contains #44's single-page contract and adds the public refresh command. Both heads are ancestors of #50. |
| #48 | The restore commit recovered the 57 original blobs. #50 contains all 57 paths. Fifty-six retain the original blobs, and the overview exporter incorporates the reviewed refresh changes. |
| #46 and #47 | Both branches include #48, and #50 contains both heads. The older stacked #11 and #12 cover related work against different bases. |
| #49 | The local configuration and recovery rehearsal contains #48. #50 contains its head. The older stacked #15 is its predecessor. |
| #35 and its #6 base | The branch uses an older Portal baseline. #50 adopts the reviewed assistant files and binds the endpoint to the current local-evidence guard. |
| #42 | Render sign-in candidate targeting `deploy/render-demo`. It stays outside this local release. |

The authoring watcher was paused and its replacement uses a review-only
branch. The replacement was installed on the authoring computer with the
previous script backed up. Automatic publishing is still paused. The existing
local report produced 52 sanitized project and support
files, including all 48 Unified project files tracked by this release. Against
a disposable remote seeded with the integrated Power BI folder, it published
one allowed change, preserved `main`, and published no duplicate commit on
repeat. The automated checks also rejected a missing tracked Unified file and
deletion commits from both the local checkout and an incoming review branch.

The pre-review check narrowed preparation and Git sync to the supported PBIR
and TMDL definition paths. A new regression test rejects standalone data
JSON, diagnostics, unapplied queries and cache files even inside report and
model folders. Preparing the real authoring project still included all 48
tracked Unified files. Saved filters, bookmark values and model expressions
remain part of the content review before publication.

### Saved Power BI sync recovery

On 12 December 2026, the review-only watcher on isolated repair commit
`7e079e8d83d5a79180e3836f02b716b8ea6cebd0` was rehearsed with a copy
of the previously captured, sanitized Desktop project. A disposable
local Git remote used the repaired tree as its starting point. The
original capture and repair checkout were unchanged.

| Check | Observed result |
| --- | --- |
| Prepare and publish the saved definitions | Preparation produced 52 project and support files. All 48 tracked Unified project definitions were included. Two definition files changed on the review branch. The disposable `main` stayed at its original tip, and the copied local JSON and cache stayed outside the package. |
| Repeat the save and then omit a tracked definition | The repeat kept the same review commit. The incomplete save was rejected with the review tip preserved. |
| Advance the simulated `main` independently | Sync stopped at the fast-forward check. Both remote tips were preserved. |
| Include the reviewed commit in simulated `main` | Sync advanced the review ref to the reviewed commit history. A second run stayed at the same revision, with no new sync commit. |

The [regression test](https://github.com/shah-hussain-bangash/datanexus-ai-enterprise/blob/61eb7a53a59c1ef2e10093f9083d6ed5b1ff0086/tests/test_powerbi_github_sync.py)
preserves the divergence and recovery checks. Run it against a disposable
remote from the repository root with
`python -B -m unittest discover -s tests -p test_powerbi_github_sync.py -v`.
The [operator guide](../dashboards/powerbi/README.md#save-dashboard-work-to-github)
records when sync can resume. The authoring watcher remained paused.

The integrated API passed all 23 assistant regression cases and all 19 fresh
cases against the real local model and January Gold. The route also denied a
viewer and an administrator from another workspace before either routing or
snapshot access. All 304 local repository tests passed after the pre-review check.

Provider rights, independent review and target-environment release controls
remain open. Release status is **BLOCKED, 0/16**.

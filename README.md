# DataNexus AI Enterprise

**Enterprise Big Data, Generative AI, Agentic AI, Cloud Infrastructure, Security & Governance Platform**

> **Project status:** Local historical reporting and the one-page Power BI dashboard are implemented. Production deployment, continuous streaming, benchmarks and enterprise release validation are **not yet complete**. This repository distinguishes targets from verified outcomes.

## Hosted demo

**[Open the live DataNexus sign-in page](https://datanexus-demo.onrender.com/sign-in)**

Select **Launch live demo** to open the redesigned portal. Explore all eight data domains, Power BI Studio, AI & Agents, Security Center, and the catalog of 72 capability designs.

For manual sign-in, use these public demo credentials.

- **Demo username** `demo`
- **Demo password** `DataNexus-Preview-2026`

The hosted demo runs on Render Free and provides read-only access to synthetic data. If Render shows a startup screen, wait for the sign-in page to load.

[View the hosted demo source](https://github.com/shah-hussain-bangash/DataNexus-AI-Enterprise/tree/deploy/render-demo) · [View the current sign-in artwork](https://github.com/shah-hussain-bangash/DataNexus-AI-Enterprise/blob/deploy/render-demo/apps/web/public/images/datanexus-signin-flow.webp)

## Mission
Build a secure, reproducible, cloud-native platform for real-time and batch data processing, governed AI investigation, multilingual analytics, and evidence-backed human decisions.

<!-- datanexus-portal-gallery:start -->
## DataNexus AI enterprise portal

**Local portal screenshots from 1 December 2026.** To see the current hosted design, open the [live sign-in page](https://datanexus-demo.onrender.com/sign-in) and select **Launch live demo**. The main enterprise portal is
now **`/workspaces`**, with domain navigation, historical analytics, reporting
and governance views.

| Local page | Open |
|---|---|
| Enterprise portal | [Open workspaces](http://127.0.0.1:13000/workspaces) |
| All 72 capabilities | [Browse the capabilities catalog](http://127.0.0.1:13000/workspaces?view=capabilities) |
| Sign-in | [Open sign-in](http://127.0.0.1:13000/sign-in) |
| Security Center | [View identity and governance design](http://127.0.0.1:13000/workspaces?view=security-studio&domain=mobility) |

These links open the application on your own computer while the local service
is running on port 13000. They are not a publicly hosted deployment.

### Enterprise workspace overview

The portal brings seven domain workspaces into one navigation experience:
Urban Mobility, Weather & Climate, Seismic Activity, Coastal Water Levels,
River & Watershed, Dubai Property and Energy Grid.

![DataNexus AI enterprise workspaces portal showing Urban Mobility, seven domain workspaces and reporting navigation](docs/assets/portal/workspaces-overview-2026-12-01-af380790ca67.jpg)

The overview's domain cards and illustrative charts are labelled **design
fixtures**. Verified local historical data appears in the separate historical
analytics panels; the nine-dataset Power BI report is documented below.

### All 72 enterprise capabilities

[Open the full capabilities catalog](http://127.0.0.1:13000/workspaces?view=capabilities)
to browse requirements, intended workflows and acceptance criteria across
eight workstreams.

![DataNexus AI catalog showing all 72 enterprise capabilities, eight workstreams and requirement details](docs/assets/portal/capabilities-72-2026-12-01-14493c2d9262.jpg)

| Workstream | Tracked capabilities |
|---|---:|
| Dashboard UI/UX | 12 |
| Domain integrations | 8 |
| Historical big data | 10 |
| Streaming data | 10 |
| Power BI | 8 |
| ML / GenAI / Agents | 7 |
| Security / governance | 9 |
| Production / reliability | 8 |
| **Total** | **72** |

The catalog is an interactive **UI/UX prototype and requirements inventory**.
Its 72 entries are not a claim that 72 production capabilities are implemented.
The captured release status remains **0 of 16 production approvals**.

### Historical analytics with real local data

The portal's historical panel reads validated local Gold Parquet data. The
January 2024 taxi selection shows **2,926,979 trips**, **10,714,036.37 miles**
and **$80,339,725.08 USD in source trip totals** across 31 reporting days.
These are historical source amounts, not net revenue or a live feed.

![DataNexus AI historical daily analytics with actual January 2024 taxi metrics, date controls and daily trip trend](docs/assets/portal/historical-analytics-2026-12-01-4c6b1185646d.jpg)

<details>
<summary><strong>Explore sign-in and governance screenshots</strong></summary>

### Earlier local sign-in

This capture shows the earlier aviation-themed local sign-in. The hosted version uses a waterfront background and an illustration of data flowing through a lakehouse to AI agents.

![Earlier local DataNexus AI sign-in page with aviation imagery and empty credential fields](docs/assets/portal/sign-in-2026-12-01-7cce0469e1fb.jpg)

### Enterprise identity and governance

The Security Center previews role selection, permission inspection and planned
identity controls. It is explicitly **design only**: choosing a role does not
change access policy. Enterprise SSO, MFA and multi-user RBAC are not yet
implemented.

![DataNexus AI Security Center design showing identity, RBAC and pending enterprise security controls](docs/assets/portal/security-studio-2026-12-01-13ae1e6f3b39.jpg)

</details>

Screenshots show the running local application, including its visible
implementation-status labels. They do not establish production readiness.

Illustrative airport photography in the earlier local sign-in capture is credited to
[A2613 (CC BY-SA 4.0)](https://commons.wikimedia.org/wiki/File:A2613-Dubai_Airport-Emirates2.jpg)
and [Umair Shaikh (CC BY-SA 2.0)](https://commons.wikimedia.org/wiki/File:Dubai_Airport_overview.jpg).
No airline affiliation is implied.
<!-- datanexus-portal-gallery:end -->

<!-- powerbi-report-gallery:start -->
## One-page Power BI dashboard

The [editable Power BI project](dashboards/powerbi) brings **nine local DataNexus
datasets into one dashboard**. Select a dataset to update the five KPI cards,
weekday pattern, daily trend, daily value chart, record-quality donut and daily
analysis table together. Date and region controls refine the selected source;
metric labels and units change with the dataset.

![DataNexus AI single-page Power BI dashboard with dataset, date and region controls, five KPIs, linked charts and daily detail](docs/assets/powerbi/unified-dashboard.png)

**Dashboard and data summary updated: 1 December 2026.** The image shows the
NYC Taxi selection. It is a static screenshot of the actual Power BI report;
the data below describes historical local snapshots, not live provider feeds.

### Available data

| Dataset | Snapshot coverage | Available data |
|---|---|---|
| NYC Taxi | 1–31 January 2024 | 2,926,979 accepted trips with January pickup dates |
| MTA Transit | 1–31 January 2024 | 92,887,763 ridership entries across 311,901 station-hour records |
| Aviation | 31 December 2025 | 2 stored sample observations |
| Weather & Climate | 1–31 January 2024 | 31 daily observations at NOAA Central Park station USW00094728 |
| Coastal Water | 1–7 January 2024 | 168 hourly water-height observations at NOAA station 8518750; meters above MLLW |
| River & Watershed | 1–7 January 2024 | 7 daily discharge observations at USGS 01491000; cubic feet per second |
| Seismic Activity | 1–7 January 2024 | 178 global USGS earthquake events with magnitude at least 4.5 |
| Energy Grid | 1–7 January 2024 | 162 observed PJM demand hours totaling 15,867,678 MWh |
| Dubai Property | 1–27 November 2026 | 9,710 reported sales totaling AED 29,606,763,232.11 across 2,988 aggregate records |

MTA ridership entries are not unique passengers. Energy coverage starts at
06:00 UTC on 1 January and contains 162 hours, rather than a complete 168-hour
week. Aviation is a stored sample. Dubai property comes from an operator-supplied
CSV whose provenance and license remain unverified; aggregate records are not
individual transaction counts.

### Default taxi view

| January analysis measure | Value |
|---|---:|
| Accepted trips | 2,926,979 |
| Source trip totals | $80,339,725.08 USD |
| Weighted average trip total | $27.45 USD |
| Reported distance | 10,714,036.37 miles |
| Local rule acceptance for January pickup rows | 98.73% |

Trip totals are source amounts, not net business revenue. The complete original
taxi file contains 2,964,624 rows: 2,926,996 accepted and 37,628 quarantined.
Seventeen accepted trips fall outside January and are excluded from this view.
The dashboard's date filters apply to pickup dates, so its quality denominator
is the selected date window rather than the entire original file.

For other datasets, the quality percentage measures required numeric-field
completeness in the imported snapshot. It does not certify provider accuracy,
complete time coverage, licensing or production readiness.

### Open, refresh and save

For the browser preview, select **Launch live demo** on the sign-in page to go directly to Power BI Studio. [Open Power BI Studio through demo sign-in](https://datanexus-demo.onrender.com/sign-in?returnTo=%2Fworkspaces%3Fdomain%3Dmobility%26view%3Dpowerbi-studio)

Open [DataNexus_Unified.pbip](dashboards/powerbi/DataNexus_Unified.pbip) in
Power BI Desktop and follow the [local data setup instructions](dashboards/powerbi/README.md).

The [interactive dashboard project](dashboards/powerbi/DataNexus_Interactive_Dashboard.pbip) provides a separate single-page view with a report selector and recent source readings. See the [local verification record](docs/12-production-operations/p0-p1-local-verification.md) for the portal and Power BI checks.
To read changed local artifacts, rebuild the local aggregate and use **Home >
Refresh**. The teal label on the dashboard is a reminder, not an in-report
refresh action. Dataset selections filter the imported data immediately.

Save dashboard edits in the **PBIP project** for dashboard-only GitHub syncing
on the configured authoring computer while it is running and online. Screenshot
images are updated separately. Imported caches, PBIX snapshots, raw datasets
and credentials are excluded from the GitHub dashboard package.
<!-- powerbi-report-gallery:end -->

## First complete vertical slice
1. Collect permitted near-real-time aviation state vectors from OpenSky (respecting credits and licensing).
2. Normalize and validate events; publish versioned events to Kafka.
3. Apply streaming transformations, quality gates, deduplication and late-event handling.
4. Write raw/curated datasets to an object-storage lakehouse.
5. Detect anomalies with transparent rules, then compare with ML baselines.
6. Trigger a bounded LangGraph investigation with read-only tools and citations.
7. Require a human reviewer for any proposed operational action.
8. Display pipeline health and investigation evidence; retain an audit trail.
9. Validate authorization, recovery, load, quality and infrastructure cost.

## Target architecture
```mermaid
flowchart TD
  A[Live APIs / IoT / Enterprise systems] --> B[Connectors & Schema Validation]
  B --> C[Kafka Event Backbone]
  C --> D[Stream Processing]
  D --> E[Object Storage & Lakehouse]
  D --> F[Anomaly Detection]
  E --> G[Governed Query & Analytics APIs]
  F --> H[Agentic Investigation]
  G --> H
  H --> I{Human Approval}
  I --> J[Audited Actions & Reports]
  G --> K[Multilingual Dashboard]
  J --> K
```

**Cross-cutting concerns:** SSO, least privilege, tenant isolation, data classification, lineage, secrets, encryption, observability, evaluation and disaster recovery.

## Repository map
- [Documentation index](docs/INDEX.md)
- [Project vision](docs/01-strategy-and-business/project-vision.md)
- [Business requirements](docs/01-strategy-and-business/business-requirements.md)
- [Requirements specification](docs/02-requirements/software-requirements-specification.md)
- [Enterprise architecture](docs/03-enterprise-architecture/architecture-overview.md)
- [Data architecture](docs/04-data-architecture/data-platform.md)
- [Engineering standards](docs/05-software-engineering/engineering-standards.md)
- [Generative AI](docs/06-generative-ai/genai-architecture.md)
- [Agentic AI](docs/07-agentic-ai/agentic-architecture.md)
- [ML lifecycle](docs/08-machine-learning/ml-lifecycle.md)
- [Cloud reference](docs/09-cloud-infrastructure/cloud-reference.md)
- [Security](docs/10-security-governance/security-and-threat-model.md)
- [Test strategy](docs/11-testing-evaluation/test-strategy.md)
- [Operations](docs/12-production-operations/operations-readiness.md)
- [Benchmarks](docs/13-research-benchmarks/benchmark-protocol.md)
- [Roadmap](docs/01-strategy-and-business/roadmap.md)
- [Architecture decisions](architecture/adr/ADR-001-event-backbone.md)

## Production completion gate

The [production completion contract](docs/12-production-operations/production-completion-contract.md)
defines 16 mandatory evidence-based release controls. Run
`python scripts/release_gate.py`; it **intentionally blocks release** until
all controls have independent evidence and review. This is not currently a
production-complete system.

## Engineering quality gates
Requirements IDs map to API/event contracts, automated tests and evidence. Never label a design-only control as implemented. All workloads must have documented permissions, resource budgets, failure behavior and observable health.

## Planned implementation stack
Python/FastAPI, TypeScript/Next.js, Kafka, Flink or Spark, Iceberg-compatible lakehouse, PostgreSQL, Redis, LangGraph, model gateway, OpenTelemetry, Docker, Terraform and a staged Kubernetes deployment. Technology decisions are recorded in ADRs and may be revised after testing.

## Development status
| Area | Status |
|---|---|
| Vision, scope, requirements | Initial baseline |
| Architecture & ADRs | Initial baseline |
| API/event contracts | Draft schema |
| Local historical reporting | Nine datasets available in the unified Power BI dashboard |
| Power BI report | One interactive page with dataset, date and region controls |
| Streaming data pipeline | Planned |
| GenAI/agentic orchestration | Planned |
| End-to-end security evidence | Not yet validated |
| Production availability | Not claimed |

## Licensing and data
Verify terms for each external data provider before collection, retention, publication or commercial use. Never commit credentials, personal data, proprietary data or unlicensed datasets.

See [CONTRIBUTING.md](CONTRIBUTING.md) and [SECURITY.md](SECURITY.md).

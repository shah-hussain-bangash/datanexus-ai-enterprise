# DataNexus AI Enterprise

DataNexus turns fragmented transport and environmental snapshots into reporting that an analyst can trace to the original source. I built and tested the data checks, quarantine and aggregation steps, authenticated Portal reads, and a one-page Power BI report.

## Try DataNexus

- [Open the hosted Portal sign-in](https://datanexus-demo.onrender.com/sign-in) and select **Launch live demo** to explore the Portal with synthetic examples.
- [Download the standalone Power BI demo](https://raw.githubusercontent.com/shah-hussain-bangash/datanexus-ai-enterprise/e1a8493bc9965fc61eda46cb89891ea438da28e4/dashboards/powerbi/demo/DataNexus_PowerBI_Synthetic_Demo.zip). Extract the ZIP and open `DataNexus_Synthetic_Standalone.pbip` in Power BI Desktop. Choose **Home → Refresh** if prompted. The one-page report includes nine fictional dataset selections across eight domains.
- [Open the one-page recruiter handout](https://github.com/shah-hussain-bangash/datanexus-ai-enterprise/blob/c525f17dca74da3d56494f4e44c439b2b9b88f05/docs/DataNexus_Recruiter_Handout.pdf). It includes the local taxi reconciliation and a screenshot from a separate fictional Power BI fixture.
- [Read the verification evidence and reproduction steps](docs/portfolio-evidence.md) for the local workflow, including actual NYC Taxi reconciliation and the assistant evaluation.

Public manual sign-in uses username `demo` and password `DataNexus-Preview-2026`.

## Reproducible case study

The January 2024 NYC Yellow Taxi workflow validates and checksums the published Parquet snapshot, writes accepted trips and rejection reasons to separate artifacts, aggregates daily Gold data, and serves the derived preview through an authenticated API. The local Power BI export reconciles against the same API output. [NYC TLC Trip Record Data](https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page)

| Measure | Verified local result |
| --- | ---: |
| Source records scanned | 2,964,624 |
| Quarantined records | 37,628 |
| Accepted records outside January | 17 |
| January reporting trips | 2,926,979 |
| Reporting coverage | 31 pickup dates |
| Source trip totals | USD 80,339,725.08 |
| Reported distance | 10,714,036.37 miles |

Source trip totals are sums of reported trip amounts. The local quality percentage measures acceptance under the stated rules.

## Power BI data analysis report

Open [DataNexus_Unified.pbip](dashboards/powerbi/DataNexus_Unified.pbip) for the primary editable report. Its dataset selector, date and region filters share one page across nine dataset options in eight data domains. NYC Taxi and MTA Transit both belong to Urban Mobility. The [interactive companion](dashboards/powerbi/DataNexus_Interactive_Dashboard.pbip) focuses on recent source readings and coverage.

![Power BI Desktop showing three fictional Dubai sales with a date filter](docs/assets/powerbi/unified-desktop-synthetic-filter.png)

This screenshot uses a separate fictional fixture for the date-filter check. The standalone ZIP uses fictional dates from 1–7 January 2024 for every dataset selection.

Use the [Power BI setup guide](dashboards/powerbi/README.md) to generate the local import and refresh it in Desktop. The illustrated Dubai property workspace uses synthetic data. The separate operator-supplied property sample is restricted to local review pending provenance and permissions.

## Architecture and acceptance

- [Capability matrix, evidence and reproduction commands](docs/portfolio-evidence.md)
- [Source provenance, units and usage assumptions](docs/04-data-architecture/source-register.md)
- [Recruiter download and data contents audit](docs/portfolio-evidence.md#recruiter-download-audit)
- [Local Keycloak and account recovery setup](docs/12-production-operations/p0-4-local-oidc.md)
- [Portal API recovery runbook](docs/12-production-operations/g5-portal-config-rollback.md)
- [Production release controls](docs/12-production-operations/production-completion-contract.md)

The 72-item capability catalogue contains designs and acceptance criteria. The release gate remains blocked at **0 of 16 approved production controls**. The case study distinguishes the GitHub default branch, tested review work, hosted source and observed deployment.

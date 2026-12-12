# DataNexus AI - one-page Power BI dashboard

Open `DataNexus_Unified.pbip` in Power BI Desktop. The single dataset dropdown
updates all five KPI cards, weekday pattern, daily trend, daily value chart,
record quality donut, and daily analysis table on the same page.
Date and region slicers refine the selected source. Clear them before switching
between sources with different time or geography coverage.

## Connected local historical datasets

NYC Taxi, MTA ridership, aviation stored sample, NOAA weather, NOAA coastal
water, USGS river flow, USGS seismic events, EIA energy demand, and Dubai
property aggregates. Metrics and units change with the selected source.
The aviation data is a sample. Dubai property provenance and license are
unverified. Numeric completeness does not imply production approval.
EIA coverage contains 162 observed hours, not a complete 168-hour week.

## Load data

Set PowerBIDataRoot to your local Power BI folder using Transform data > Edit
parameters. Install pyarrow in your Python environment. Run:

```text
python Update_DataNexus_Unified.py --repo <local-DataNexus-repository> --output <PowerBIDataRoot>/DataNexus_Unified_Data.json
```

The exporter reads existing local artifacts under data/dev. It never fetches
provider data or writes to those artifacts. Then use Home > Refresh in Power BI.
The teal Home > Refresh label on the report is a reminder; it is not an
in-report refresh action. Dataset selection filters imported data immediately.

## Interactive report and recent source readings

[DataNexus_Interactive_Dashboard.pbip](DataNexus_Interactive_Dashboard.pbip)
opens a separate single-page report with nine report options across eight data
domains and a recent source readings table. In Power BI Desktop, set
`DataNexusRoot` and `PowerBIDataRoot` under **Transform data > Edit parameters**.

From the repository root, export the local data and then select **Home > Refresh**:

```text
python dashboards/powerbi/Update_DataNexus_Overview.py --repo <DataNexusRoot> --output <PowerBIDataRoot>/DataNexus_Overview_Data.json
```

This export uses existing local artifacts. Recent readings show the provider's
recorded source time.

## Save dashboard work to GitHub

Edit and save this PBIP project. The authoring computer's dashboard-only watcher
waits for a stable save, sanitizes machine-specific paths, and publishes additions
and edits to the Unified PBIP entry point, report, and semantic model on the
`codex/powerbi-dashboard-sync` review branch. Review its diff in a pull
request before applying it to the release. Shared
documentation, exporters, and other Power BI projects stay outside its publish
scope. If a tracked Unified file disappears, the watcher pauses publishing so
the removal can be reviewed. It also stops on unexpected tracked changes or
divergent branch history in its isolated checkout.

Stop any previous watcher before installing a replacement. The review watcher
uses a new `checkout-review` directory under its sync state folder. Use
`--prepare <separate-local-directory>` to review a sanitized package without
contacting Git. Use `--once` for a single review-branch upload, `--start` for
automatic review-branch uploads and `--stop` to pause the watcher. Keep the
same `--source` and `--state` paths for repeat runs.

The watcher publishes known PBIR and TMDL definition files plus the project’s
theme. Imported files, caches, unapplied queries and unrelated JSON stay out
of the prepared and synced package. As part of PR review, inspect saved filter
values, bookmarks and model expressions for private values. Power BI can
persist them in definition metadata. [Microsoft’s PBIR format guide](https://learn.microsoft.com/en-us/power-bi/developer/projects/projects-report)

If `main` and the review branch diverge, sync stops at the fast-forward
check. Review the outstanding changes in a separate Git checkout. Sync can
resume once the reviewed commits are included in `main`'s history. A squash
merge can leave the histories divergent even if the contents match. Keep
the watcher paused while a maintainer reconciles the review branch.

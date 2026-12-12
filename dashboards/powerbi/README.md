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

To add both **NYC Taxi | Jan 2024** and **NYC Taxi | Feb 2024** to the same
dashboard dropdown, include the February raw Parquet and its derived
`silver_gold_2024_02` reporting artifacts under `data/dev/nyc_tlc`, then run:

```text
python Update_DataNexus_Unified.py --repo <local-DataNexus-repository> --include-taxi-february --output <PowerBIDataRoot>/DataNexus_Unified_Data.json
```

Refresh the existing report, clear any date filters, and choose **NYC Taxi |
Feb 2024**. The other selections remain available. If the February evidence is
unavailable or fails verification, the last import file is preserved. Add
`--taxi-only` to generate a separate two-month import without other providers.

For a local preview with fictional Dubai values, pass `--public-preview` with
an explicit output path in a separate local folder. The exporter skips the
operator CSV and its aggregates. Other provider-derived inputs can still
appear in the import. Check the
[source register](../../docs/04-data-architecture/source-register.md#provider-terms-checked-on-7-december-2026)
before sharing a populated report or export.

## Try the dashboard with fictional data

To try the demo without cloning the repository or installing Python, use the
[pinned standalone demo ZIP](https://raw.githubusercontent.com/shah-hussain-bangash/datanexus-ai-enterprise/e1a8493bc9965fc61eda46cb89891ea438da28e4/dashboards/powerbi/demo/DataNexus_PowerBI_Synthetic_Demo.zip).
Extract it to a short folder path and open
`DataNexus_Synthetic_Standalone.pbip` in Power BI Desktop. The fictional data
is embedded in the model. Choose **Home → Refresh** if prompted. There is no
folder parameter, separate data file, or sign-in. See `START_HERE.txt` for a
filter check you can repeat.

To rebuild the ZIP after a project change, run the builder from the repository
root and open the generated copy in Desktop before publishing it.

```powershell
python dashboards/powerbi/Build_DataNexus_Standalone_Demo.py --output data/dev/portfolio-synthetic/DataNexus_PowerBI_Synthetic_Demo.zip
```

To generate the fictional data from the repository root, run this command. It
uses Python's standard library and creates fictional rows for all nine
dataset selections across the eight domains.

```powershell
python dashboards/powerbi/Update_DataNexus_Unified.py --synthetic-demo --output data/dev/portfolio-synthetic/DataNexus_Unified_Data.json
```

Open `DataNexus_Unified.pbip` in Power BI Desktop. Under **Transform data →
Edit parameters**, set `PowerBIDataRoot` to the absolute path of the
`data/dev/portfolio-synthetic` folder. Choose **Home → Refresh**. The
default Taxi view and every other selection identify the figures as
synthetic under the slicers. Try switching datasets, filtering to
**Sample area A** or **Sample area B**, or setting a date range within
1–7 January 2024.

## Interactive report and recent readings

Open [DataNexus_Interactive_Dashboard.pbip](DataNexus_Interactive_Dashboard.pbip) in Power BI Desktop for the verified single-page overview with nine selectable reports, eight data domains, and a recent source readings table. The report uses local imports.

Set `DataNexusRoot` to your checkout and `PowerBIDataRoot` to a local export directory using **Transform data > Edit parameters**. A fresh clone includes the report and model definitions. Refresh also requires the validated local data and manifests under `data/dev`, including the [January NYC Taxi reporting artifacts](../../docs/12-production-operations/phase-2-3-nyc-tlc-reporting.md).

Generate the overview from those local inputs. Use `--require-chart-inputs` to check all nine views before replacing the export. After a successful export, select **Home > Refresh** in Power BI Desktop.

```text
python dashboards/powerbi/Update_DataNexus_Overview.py --repo <DataNexusRoot> --output <PowerBIDataRoot>/DataNexus_Overview_Data.json --require-chart-inputs
```

The recent reading panel shows each snapshot's source timestamp. Run `python scripts/ingest_usgs_recent.py --execute` from the checkout to obtain a new USGS past-day snapshot before exporting. The export uses provider timestamps and preserves the last output if validation fails. The repository includes the project definitions and loaders. Refresh requires each applicable local dataset and its manifest.

To collect the four current public readings and generate the verified overview in one command, run:

```text
python scripts/refresh_powerbi_public_snapshots.py --repo <DataNexusRoot> --output <PowerBIDataRoot>/DataNexus_Overview_Data.json --energy-recent-dir <validated-EIA-snapshot-directory>
```

The command collects earthquake, weather, coastal-water, and river snapshots. It uses a stored EIA snapshot prepared with `ingest_eia930_recent.py`, since EIA publishes that data on a separate schedule. If you have a downloaded EIA-930 BALANCE CSV, use `--energy-csv <path-to-EIA-file>` in place of `--energy-recent-dir` to validate it during the same command. The overview is replaced only when all nine chart inputs validate and the recent source timestamps are at least as new as those in the existing export. Open the report and click **Home > Refresh** to import the file.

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

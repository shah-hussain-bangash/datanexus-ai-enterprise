# NYC taxi archive-lag forecast evaluation

## Protocol frozen before scoring

On 12 December 2026, before acquiring or inspecting July outcomes for
this evaluation, select the first seven days of July 2024 at a fixed
origin of 30 June 2024 at 23:59:59 New York time. Predict accepted daily
NYC Yellow Taxi pickups and keep predictions fixed for the week.
The related [April evaluation](../12-production-operations/portfolio-clean-checkout-verification.md#april-forecast-results)
used retrospectively supplied March data. This follow-up compares an
archive-lag assumption with an adjacent-month hindsight reference on
the same seven July dates.

TLC describes a typical two-month publication delay. For the lag
scenario, require the source month to end at least two calendar months
before or at the origin, and require the currently served archive
version's `Last-Modified` to precede the origin. Select April 2024 and
verify that a conditional download using its observed ETag matches the
raw SHA-256 already recorded in the April evaluation. May and June are
outside the lag window. Current HTTP metadata is evidence about the
served version and does not establish what the site returned in 2024.
[TLC Trip Record Data](https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page)

For both training months, April for the lag scenario and June for the
hindsight reference, use the same three algorithms:

- Reuse the most recent observed count for the forecast day's weekday.
- Use the final observed daily count for all seven dates.
- Average all training counts for the forecast day's weekday, without
  rounding the mean before scoring.

Use the pinned [PR #39 evaluator](https://github.com/shah-hussain-bangash/datanexus-ai-enterprise/blob/127bcb707a8bd489d4ea133823b810e5d7d5772c/scripts/evaluate_nyc_taxi_forecast.py)
to validate monthly snapshots. Its next-month mode provides an independent
check for the first two June-based predictions and their scores.
Do not pass the April snapshot to that adjacent-month mode.

Freeze both forecast sets before acquiring any July observations.
Report WAPE, the primary metric, and MAE and signed bias across all
seven dates. Report the change in error between training scenarios
for each algorithm. Require complete calendar coverage and row-count
reconciliation in every input, and record input hashes. Keep raw
provider files and generated reports local. This one-window retrospective
comparison does not validate the forecast for operational use.

## Archive version evidence

The [protocol commit](https://github.com/shah-hussain-bangash/datanexus-ai-enterprise/commit/302913125490ef16e4f120557025dfa698058fbf)
was pushed before the two sets of predictions were frozen. HTTP metadata
was captured on 12 December 2026 by requesting each monthly archive.

| Training candidate | Served object last modified (UTC) | Eligibility under the protocol |
| --- | --- | --- |
| April 2024 | 20 June 2024 at 20:30:14 | Meets the calendar lag and version-date checks |
| May 2024 | 18 July 2024 at 18:35:19 | Outside the calendar lag and later than the origin |
| June 2024 | 20 August 2024 at 14:01:55 | Hindsight comparison only |

The conditional April download using ETag
`e67ba6e0a21daa942fb9c10aafa2a354-4` returned 59,133,625 bytes and hashed to
`ce37f736c7cf9e92164c850ef2b502a8f7bb590fc1804b6edbcb80293da01b89`,
matching the raw input that produced the verified April preview. The
version date precedes the simulated origin. Historical download logs or
an archived publisher index would be needed to confirm public access to
that exact version at the origin.

The two seven-day prediction sets were written before the July archive
was acquired. The frozen file SHA-256 was
`17add90d7e415076426d09d409e81d69ea811f8196c081f0cbd4cf6c3216dc51`.

## Observed July scores

The July source scan found 3,076,903 rows. The transform reconciled
3,018,043 accepted rows and 58,860 quarantined rows. Removing 47 accepted
rows outside July left 3,017,996 trips over all 31 days. The seven
scored dates contained 529,698 trips.

| Baseline | April lag WAPE | June hindsight WAPE | Lag minus hindsight, percentage points | April MAE / signed bias in trips | June MAE / signed bias in trips |
| --- | ---: | ---: | ---: | ---: | ---: |
| Most recent matching weekday | 43.28% | 50.28% | −7.00 | 32,750.71 / +32,750.71 | 38,050.57 / +38,050.57 |
| Last observation | 45.74% | 18.57% | +27.17 | 34,610.86 / +34,610.86 | 14,054.86 / +14,054.86 |
| Weekday mean | 53.33% | 53.76% | −0.43 | 40,357.91 / +40,357.91 | 40,680.76 / +40,680.76 |

All six forecasts overpredicted overall. The older archive had lower
error for two methods and substantially higher error for last observation.
The lowest error in the lag scenario was 43.28% WAPE. This one week
changes both the training calendar and the input age. Further
prespecified origins and a documented error budget are needed before
choosing an operational baseline.

| Input | Raw TLC SHA-256 | Reporting preview SHA-256 |
| --- | --- | --- |
| April training | `ce37f736c7cf9e92164c850ef2b502a8f7bb590fc1804b6edbcb80293da01b89` | `d104cfbe68982a475c08f5ea5181b52c252706746660eb879c3adaecf18e1017` |
| June training reference | `677cf14c8347f745b583f012fbdba072334c6c4efa17bfd6a64369f2ba30329c` | `fead8a2b07344109727b31b5400b38ddc508c09eb8b0b0ac8fb19628d1f1bd39` |
| July evaluation | `af12d6b04daeb78550799ae99933d495b27d715b6dbb0fad9bb750a4537d3070` | `6ea00dfe5e12a6fee0eb036933b64cf276e4a3b2fa5d46f6ccf37491c82ddc63` |

To repeat, run the [clean-checkout pipeline](../12-production-operations/portfolio-clean-checkout-verification.md#reproduce-the-january-journey)
for April, June and July into separate monthly outputs. Timestamped preview
JSON may have a different hash on re-export. For each training input,
take the in-month counts, group them by pickup weekday, and freeze the
last count and mean for each weekday plus the final count for the month.
Score these predictions against the first seven in-month July dates.
Compute WAPE as 100 × total absolute error ÷ total actual trips. Compute
MAE as the mean absolute error and signed bias as the mean of forecast
minus actual. Run the existing evaluator with June first and July second
via repeated `--snapshot` arguments and `--next-month-holdout`. This
check matched the frozen June predictions and scores for both checked-in
baselines. The inputs, predictions and detailed outputs remain local.

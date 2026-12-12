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

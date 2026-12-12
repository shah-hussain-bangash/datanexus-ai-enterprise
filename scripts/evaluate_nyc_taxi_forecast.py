"""Evaluate fixed-origin NYC taxi trip-count baselines on an existing local reporting snapshot."""

import argparse
from calendar import monthrange
from datetime import date, datetime, time, timedelta
import hashlib
import json
import os
from pathlib import Path
import re
from statistics import mean
from tempfile import NamedTemporaryFile


HORIZON = 7
HOLDOUT_WEEK_COUNTS = (1, 2, 3)
MODEL_NAMES = ("seasonal_naive_7_day", "last_observation")
MAX_SNAPSHOT_BYTES = 128 * 1024


def bounded_json(path):
    with path.open("rb") as stream:
        raw = stream.read(MAX_SNAPSHOT_BYTES + 1)
    if len(raw) > MAX_SNAPSHOT_BYTES:
        raise ValueError("JSON file exceeds the bounded input size")
    return raw, json.loads(raw)


def load_daily(snapshot_path, *, expected_source_sha256=None):
    raw, snapshot = bounded_json(snapshot_path)
    if not isinstance(snapshot, dict) or (
        snapshot.get("source") != "nyc_tlc_yellow_taxi"
        or snapshot.get("stage") != "local_historical_reporting_preview"
    ):
        raise ValueError("Expected an existing local NYC TLC Yellow Taxi reporting snapshot")
    if expected_source_sha256 is not None and snapshot.get("source_sha256") != expected_source_sha256:
        raise ValueError("Archive observation does not match the training source SHA-256")
    month = snapshot.get("source_month")
    if not isinstance(month, str) or len(month) != 7:
        raise ValueError("Invalid source month")
    first_day = date.fromisoformat(month + "-01")
    month_days = monthrange(first_day.year, first_day.month)[1]
    expected = {first_day.replace(day=i) for i in range(1, month_days + 1)}

    rows = snapshot.get("daily")
    if not isinstance(rows, list) or not 1 <= len(rows) <= 400:
        raise ValueError("Invalid daily reporting rows")
    by_date = {}
    seen = set()
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get("date"), str):
            raise ValueError("Invalid daily reporting date")
        day = date.fromisoformat(row["date"])
        if day in seen:
            raise ValueError("Duplicate daily reporting date")
        seen.add(day)
        count = row.get("trip_count")
        if type(count) is not int or count < 0:
            raise ValueError("Expected nonnegative whole trip counts")
        in_scope = day in expected
        if row.get("within_source_month") is not in_scope:
            raise ValueError("Date disagrees with the source-month flag")
        if in_scope:
            by_date[day] = count
    if set(by_date) != expected:
        raise ValueError("Forecasting requires a complete source month with one observation per day")
    if snapshot.get("in_month_days") != month_days or snapshot.get("in_month_trip_count") != sum(by_date.values()):
        raise ValueError("Daily observations do not reconcile with the source-month reporting totals")
    return sorted(by_date.items()), hashlib.sha256(raw).hexdigest(), month


def metrics(actuals, forecasts):
    errors = [prediction - actual for actual, prediction in zip(actuals, forecasts, strict=True)]
    absolute_error = sum(abs(error) for error in errors)
    actual_total = sum(actuals)
    return {
        "mae_trips": round(absolute_error / len(errors), 2),
        "wape_percent": round(100 * absolute_error / actual_total, 2) if actual_total else None,
        "bias_trips": round(sum(errors) / len(errors), 2),
    }


def score_window(train, holdout):
    same_weekday = [count for _, count in train[-HORIZON:]]
    last_day = [train[-1][1]] * HORIZON
    rows = [
        {"date": day.isoformat(), "actual": count, "seasonal_naive_7_day": seasonal, "last_observation": naive}
        for (day, count), seasonal, naive in zip(holdout, same_weekday, last_day, strict=True)
    ]
    return {
        "training": {"start": train[0][0].isoformat(), "end": train[-1][0].isoformat(), "days": len(train)},
        "holdout": {"start": holdout[0][0].isoformat(), "end": holdout[-1][0].isoformat(), "days": len(holdout)},
        "models": score_rows(rows),
        "holdout_rows": rows,
    }


def score_rows(rows):
    actuals = [row["actual"] for row in rows]
    return {model: metrics(actuals, [row[model] for row in rows]) for model in MODEL_NAMES}


def evaluate(snapshot_path, holdout_weeks=1):
    if type(holdout_weeks) is not int or holdout_weeks not in HOLDOUT_WEEK_COUNTS:
        raise ValueError("Expected one, two, or three holdout weeks")
    daily, fingerprint, month = load_daily(snapshot_path)
    result = {
        "status": "local_historical_baseline",
        "source": "nyc_tlc_yellow_taxi",
        "source_month": month,
        "reporting_snapshot_sha256": fingerprint,
        "target": "accepted daily pickup trips within the source month",
    }
    release_flags = {"live_forecast": False, "production_approved": False}
    first_origin = len(daily) - holdout_weeks * HORIZON
    folds = [
        score_window(daily[:origin], daily[origin:origin + HORIZON])
        for origin in range(first_origin, len(daily), HORIZON)
    ]
    if holdout_weeks == 1:
        return {**result, **folds[0], **release_flags}

    rows = [row for fold in folds for row in fold["holdout_rows"]]
    return {
        **result,
        "evaluation": "expanding_training_windows",
        "holdout_weeks": holdout_weeks,
        "scored_days": len(rows),
        "folds": folds,
        "models": score_rows(rows),
        **release_flags,
    }


def evaluate_months(snapshot_paths, holdout_weeks):
    months = sorted(
        (evaluate(path, holdout_weeks) for path in snapshot_paths),
        key=lambda report: report["source_month"],
    )
    if len({month["source_month"] for month in months}) != len(months):
        raise ValueError("Provide only one reporting snapshot per source month")
    rows = [
        row
        for month in months
        for fold in month.get("folds", [month])
        for row in fold["holdout_rows"]
    ]
    return {
        "status": "local_historical_baseline",
        "evaluation": "independent_source_months",
        "holdout_weeks_per_month": holdout_weeks,
        "scored_days": len(rows),
        "months": months,
        "models": score_rows(rows),
        "live_forecast": False,
        "production_approved": False,
    }


def evaluate_next_month(training_snapshot, holdout_snapshot):
    train, training_hash, training_month = load_daily(training_snapshot)
    next_month, holdout_hash, holdout_month = load_daily(holdout_snapshot)
    if train[-1][0] + timedelta(days=1) != next_month[0][0]:
        raise ValueError("Holdout month must immediately follow the training month")
    return {
        "status": "local_historical_baseline",
        "evaluation": "next_month_holdout",
        "source": "nyc_tlc_yellow_taxi",
        "target": "accepted daily pickup trips within each source month",
        "training_source_month": training_month,
        "training_snapshot_sha256": training_hash,
        "holdout_source_month": holdout_month,
        "holdout_snapshot_sha256": holdout_hash,
        **score_window(train, next_month[:HORIZON]),
        "live_forecast": False,
        "production_approved": False,
    }


def evaluate_archive_lag(training_snapshot, holdout_snapshot, archive_observation, decision_at):
    _, observation = bounded_json(archive_observation)
    if (not isinstance(observation, dict) or not isinstance(observation.get("last_modified"), str)
            or not isinstance(observation.get("raw_sha256"), str)
            or not re.fullmatch(r"[a-f0-9]{64}", observation["raw_sha256"])):
        raise ValueError("Expected an archive observation with last_modified and raw_sha256")
    modified = datetime.fromisoformat(observation["last_modified"])
    cutoff = datetime.fromisoformat(decision_at)
    if (cutoff.utcoffset() not in (timedelta(hours=-4), timedelta(hours=-5))
            or cutoff.time() != time(23, 59, 59)
            or cutoff.day != monthrange(cutoff.year, cutoff.month)[1] or cutoff.date() == date.max):
        raise ValueError("Decision time must be the last second of a month with a New York UTC offset")
    first_forecast_day = cutoff.date() + timedelta(days=1)
    if modified.utcoffset() is None or modified >= cutoff:
        raise ValueError("Archive last modification must be timezone-aware and precede the decision")

    train, training_hash, training_month = load_daily(
        training_snapshot, expected_source_sha256=observation["raw_sha256"],
    )
    month_gap = (cutoff.year - train[-1][0].year) * 12 + cutoff.month - train[-1][0].month
    if month_gap < 2:
        raise ValueError("Training month must end at least two calendar months before the decision month ends")

    latest = {day.weekday(): count for day, count in train[-HORIZON:]}
    weekday_means = {weekday: mean(count for day, count in train if day.weekday() == weekday)
                     for weekday in latest}
    predictions = []
    for horizon in range(HORIZON):
        day = first_forecast_day + timedelta(days=horizon)
        weekday = day.weekday()
        predictions.append({
            "date": day.isoformat(), "seasonal_naive_7_day": latest[weekday],
            "last_observation": train[-1][1], "weekday_mean": weekday_means[weekday],
        })

    holdout, holdout_hash, holdout_month = load_daily(holdout_snapshot)
    if holdout[0][0] != first_forecast_day:
        raise ValueError("Holdout must start on the day after the decision")
    rows = [{**prediction, "actual": count}
            for prediction, (_, count) in zip(predictions, holdout[:HORIZON], strict=True)]
    models = score_rows(rows)
    models["weekday_mean"] = metrics(
        [row["actual"] for row in rows], [row["weekday_mean"] for row in rows],
    )
    return {
        "status": "local_historical_baseline",
        "evaluation": "archive_lag_scenario",
        "source": "nyc_tlc_yellow_taxi",
        "target": "accepted daily pickup trips within the source month",
        "decision_at": cutoff.isoformat(),
        "archive_last_modified": modified.isoformat(),
        "archive_source_sha256": observation["raw_sha256"],
        "training_source_month": training_month,
        "training_snapshot_sha256": training_hash,
        "holdout_source_month": holdout_month,
        "holdout_snapshot_sha256": holdout_hash,
        "holdout_rows": rows,
        "models": models,
        "historical_public_access_verified": False,
        "live_forecast": False,
        "production_approved": False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", type=Path, action="append", required=True,
                        help="Local reporting snapshot. Repeat for distinct source months.")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--holdout-weeks", type=int, choices=HOLDOUT_WEEK_COUNTS, default=1)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--next-month-holdout", action="store_true",
                       help="Train on the first snapshot and score the first week of the next month.")
    modes.add_argument("--archive-observation", type=Path,
                       help="Score a publication-lag scenario using local archive version metadata.")
    parser.add_argument("--decision-at", help="Archive-lag decision timestamp with New York UTC offset.")
    args = parser.parse_args()
    inputs = args.snapshot + ([args.archive_observation] if args.archive_observation else [])
    if args.output.resolve() in {path.resolve() for path in inputs}:
        parser.error("The output must be separate from the input files")
    if args.archive_observation:
        if not args.decision_at or len(args.snapshot) != 2 or args.holdout_weeks != 1:
            parser.error("Archive-lag evaluation requires a decision time, two snapshots and a one-week holdout")
        try:
            result = evaluate_archive_lag(*args.snapshot, args.archive_observation, args.decision_at)
        except (OSError, ValueError) as error:
            parser.error(str(error))
        summary_fields = ("decision_at", "training_source_month", "holdout_source_month", "models")
    elif args.decision_at:
        parser.error("--decision-at requires --archive-observation")
    elif args.next_month_holdout:
        if len(args.snapshot) != 2 or args.holdout_weeks != 1:
            parser.error("Next-month evaluation requires two snapshots and a one-week holdout")
        result = evaluate_next_month(*args.snapshot)
        summary_fields = ("training", "holdout", "models")
    elif len(args.snapshot) == 1:
        result = evaluate(args.snapshot[0], args.holdout_weeks)
        summary_fields = ("training", "holdout", "models") if args.holdout_weeks == 1 else (
            "holdout_weeks", "scored_days", "models"
        )
    else:
        result = evaluate_months(args.snapshot, args.holdout_weeks)
        summary_fields = ("holdout_weeks_per_month", "scored_days", "models")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    temp = None
    try:
        with NamedTemporaryFile(
            mode="w", encoding="utf-8", suffix=".json", dir=args.output.parent, delete=False,
        ) as stream:
            temp = Path(stream.name)
            json.dump(result, stream, indent=2)
            stream.write("\n")
        os.replace(temp, args.output)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)
    print(json.dumps({field: result[field] for field in summary_fields}, indent=2))


if __name__ == "__main__":
    main()

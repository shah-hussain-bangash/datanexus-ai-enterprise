"""Verify no holdout leakage and fail-closed handling of corrupted source-month inputs."""
import json
from calendar import monthrange
from datetime import date, timedelta
from pathlib import Path
import tempfile
import unittest

from scripts.evaluate_nyc_taxi_forecast import (
    evaluate, evaluate_archive_lag, evaluate_months, evaluate_next_month, load_daily,
)


def month_snapshot(month=1):
    days = monthrange(2024, month)[1]
    daily = [
        {"date": date(2024, month, day).isoformat(), "trip_count": day, "within_source_month": True}
        for day in range(1, days + 1)
    ]
    outside = date(2024, month, days) + timedelta(days=1)
    daily.append({"date": outside.isoformat(), "trip_count": 10000, "within_source_month": False})
    return {
        "stage": "local_historical_reporting_preview",
        "source": "nyc_tlc_yellow_taxi",
        "source_month": f"2024-{month:02d}",
        "daily": list(reversed(daily)),
        "in_month_days": days,
        "in_month_trip_count": sum(range(1, days + 1)),
    }


class TaxiForecastTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "preview.json"

    def put(self, snapshot):
        self.path.write_text(json.dumps(snapshot), encoding="utf-8")

    def test_forecasts_use_fixed_training_origin(self):
        original = month_snapshot()
        self.put(original)
        baseline = evaluate(self.path)
        self.assertEqual(baseline["training"], {"start": "2024-01-01", "end": "2024-01-24", "days": 24})
        self.assertEqual(baseline["holdout"], {"start": "2024-01-25", "end": "2024-01-31", "days": 7})
        self.assertEqual([row["seasonal_naive_7_day"] for row in baseline["holdout_rows"]], list(range(18, 25)))
        self.assertEqual([row["last_observation"] for row in baseline["holdout_rows"]], [24] * 7)
        self.assertEqual(baseline["models"]["seasonal_naive_7_day"]["mae_trips"], 7.0)
        self.assertEqual(baseline["models"]["last_observation"]["mae_trips"], 4.0)

        for row in original["daily"]:
            if "2024-01-25" <= row["date"] <= "2024-01-31":
                row["trip_count"] += 1000
        original["in_month_trip_count"] += 7000
        self.put(original)
        altered = evaluate(self.path)
        for key in ("seasonal_naive_7_day", "last_observation"):
            self.assertEqual([row[key] for row in baseline["holdout_rows"]],
                             [row[key] for row in altered["holdout_rows"]])
            self.assertGreater(altered["models"][key]["mae_trips"], baseline["models"][key]["mae_trips"])

    def test_missing_duplicate_misflagged_and_unreconciled_days_are_rejected(self):
        original = month_snapshot()
        rows = original["daily"]
        cases = [
            ({**original, "daily": rows[:-1]}, "complete source month"),
            ({**original, "daily": rows + rows[-1:]}, "Duplicate"),
            ({**original, "daily": [{**rows[0], "within_source_month": True}, *rows[1:]]}, "source-month flag"),
            ({**original, "in_month_trip_count": 0}, "do not reconcile"),
        ]
        for snapshot, reason in cases:
            with self.subTest(reason=reason):
                self.put(snapshot)
                with self.assertRaisesRegex(ValueError, reason):
                    load_daily(self.path)

    def test_expanding_windows_score_each_day_once_without_using_future_actuals(self):
        snapshot = month_snapshot()
        self.put(snapshot)
        baseline = evaluate(self.path, holdout_weeks=3)
        folds = baseline["folds"]
        self.assertEqual([fold["training"]["days"] for fold in folds], [10, 17, 24])
        self.assertEqual([fold["holdout"]["start"] for fold in folds], [
            "2024-01-11", "2024-01-18", "2024-01-25"
        ])
        self.assertEqual(baseline["scored_days"], 21)
        dates = [row["date"] for fold in folds for row in fold["holdout_rows"]]
        self.assertEqual(dates, [f"2024-01-{day:02d}" for day in range(11, 32)])
        self.assertEqual(baseline["models"]["seasonal_naive_7_day"]["wape_percent"], 33.33)

        for row in snapshot["daily"]:
            if row["date"] == "2024-01-11":
                row["trip_count"] += 1000
        snapshot["in_month_trip_count"] += 1000
        self.put(snapshot)
        changed = evaluate(self.path, holdout_weeks=3)["folds"]
        self.assertEqual(
            [row["seasonal_naive_7_day"] for row in folds[0]["holdout_rows"]],
            [row["seasonal_naive_7_day"] for row in changed[0]["holdout_rows"]],
        )
        self.assertEqual(changed[1]["holdout_rows"][0]["seasonal_naive_7_day"], 1011)

    def test_zero_actual_total_reports_wape_as_undefined(self):
        original = month_snapshot()
        for row in original["daily"]:
            if "2024-01-25" <= row["date"] <= "2024-01-31":
                row["trip_count"] = 0
        original["in_month_trip_count"] = sum(range(1, 25))
        self.put(original)
        result = evaluate(self.path)
        self.assertIsNone(result["models"]["seasonal_naive_7_day"]["wape_percent"])

    def test_multiple_months_pool_scored_days_and_reject_duplicate_months(self):
        self.put(month_snapshot())
        feb = self.path.with_name("february.json")
        feb.write_text(json.dumps(month_snapshot(2)), encoding="utf-8")
        combined = evaluate_months([feb, self.path], holdout_weeks=3)
        self.assertEqual([month["source_month"] for month in combined["months"]], ["2024-01", "2024-02"])
        self.assertEqual(combined["scored_days"], 42)
        self.assertEqual(combined["months"][1]["folds"][-1]["holdout"]["end"], "2024-02-29")
        self.assertEqual(combined["models"]["seasonal_naive_7_day"]["wape_percent"], 35.0)
        with self.assertRaisesRegex(ValueError, "one reporting snapshot per source month"):
            evaluate_months([self.path, self.path], holdout_weeks=3)

    def test_next_month_uses_only_previous_month_counts_across_leap_day(self):
        self.put(month_snapshot(2))
        march = self.path.with_name("march.json")
        snapshot = month_snapshot(3)
        march.write_text(json.dumps(snapshot), encoding="utf-8")
        original = evaluate_next_month(self.path, march)
        self.assertEqual(original["training"]["end"], "2024-02-29")
        self.assertEqual(original["holdout"], {"start": "2024-03-01", "end": "2024-03-07", "days": 7})
        self.assertEqual([row["seasonal_naive_7_day"] for row in original["holdout_rows"]], list(range(23, 30)))
        self.assertEqual([row["last_observation"] for row in original["holdout_rows"]], [29] * 7)

        for row in snapshot["daily"]:
            if row["date"] == "2024-03-01":
                row["trip_count"] += 1000
        snapshot["in_month_trip_count"] += 1000
        march.write_text(json.dumps(snapshot), encoding="utf-8")
        changed = evaluate_next_month(self.path, march)
        self.assertNotEqual(changed["holdout_snapshot_sha256"], original["holdout_snapshot_sha256"])
        for model in ("seasonal_naive_7_day", "last_observation"):
            self.assertEqual([row[model] for row in original["holdout_rows"]],
                             [row[model] for row in changed["holdout_rows"]])
        with self.assertRaisesRegex(ValueError, "immediately follow"):
            evaluate_next_month(march, self.path)
        self.put(month_snapshot(1))
        with self.assertRaisesRegex(ValueError, "immediately follow"):
            evaluate_next_month(self.path, march)

    def test_archive_lag_aligns_weekdays_across_the_gap_without_holdout_leakage(self):
        source_hash = "a" * 64
        self.put({**month_snapshot(), "source_sha256": source_hash})
        obs = self.path.with_name("archive.json")
        obs.write_text(json.dumps({
            "raw_sha256": source_hash, "last_modified": "2024-03-25T12:00:00+00:00",
        }), encoding="utf-8")
        april = self.path.with_name("april.json")
        labels = month_snapshot(4)
        april.write_text(json.dumps(labels), encoding="utf-8")
        cutoff = "2024-03-31T23:59:59-04:00"
        original = evaluate_archive_lag(self.path, april, obs, cutoff)
        self.assertEqual(original["holdout_source_month"], "2024-04")
        self.assertFalse(original["historical_public_access_verified"])
        self.assertFalse(original["live_forecast"])
        rows = original["holdout_rows"]
        self.assertEqual([row["date"] for row in rows], [f"2024-04-0{day}" for day in range(1, 8)])
        self.assertEqual([row["seasonal_naive_7_day"] for row in rows], [29, 30, 31, 25, 26, 27, 28])
        self.assertEqual([row["last_observation"] for row in rows], [31] * 7)
        self.assertEqual([row["weekday_mean"] for row in rows], [15, 16, 17, 14.5, 15.5, 16.5, 17.5])

        for label in labels["daily"]:
            if label["date"] == "2024-04-01":
                label["trip_count"] += 1000
        labels["in_month_trip_count"] += 1000
        april.write_text(json.dumps(labels), encoding="utf-8")
        revised = evaluate_archive_lag(self.path, april, obs, cutoff)
        self.assertNotEqual(revised["holdout_snapshot_sha256"], original["holdout_snapshot_sha256"])
        self.assertEqual([{k: v for k, v in row.items() if k != "actual"} for row in revised["holdout_rows"]],
                         [{k: v for k, v in row.items() if k != "actual"} for row in rows])

    def test_archive_lag_rejects_bad_provenance_and_month_cutoffs(self):
        source_hash = "a" * 64
        self.put({**month_snapshot(), "source_sha256": source_hash})
        holdout = self.path.with_name("holdout.json")
        obs = self.path.with_name("archive.json")
        evidence = {"raw_sha256": source_hash, "last_modified": "2024-03-25T12:00:00+00:00"}
        cutoff = "2024-03-31T23:59:59-04:00"
        for observation, decision, month, error in (
            ({**evidence, "raw_sha256": int("1" * 64)}, cutoff, 4, "Expected an archive observation"),
            ({**evidence, "raw_sha256": "b" * 64}, cutoff, 4, "does not match"),
            ({**evidence, "last_modified": "2024-03-25T12:00:00"}, cutoff, 4, "timezone-aware"),
            ({**evidence, "last_modified": "2024-04-01T03:59:59+00:00"}, cutoff, 4, "precede the decision"),
            (evidence, "2024-03-30T23:59:59-04:00", 4, "last second of a month"),
            (evidence, cutoff, 5, "day after the decision"),
        ):
            with self.subTest(error=error):
                obs.write_text(json.dumps(observation), encoding="utf-8")
                holdout.write_text(json.dumps(month_snapshot(month)), encoding="utf-8")
                with self.assertRaisesRegex(ValueError, error):
                    evaluate_archive_lag(self.path, holdout, obs, decision)
        self.put({**month_snapshot(2), "source_sha256": source_hash})
        with self.assertRaisesRegex(ValueError, "two calendar months"):
            evaluate_archive_lag(self.path, holdout, obs, cutoff)


if __name__ == "__main__":
    unittest.main()

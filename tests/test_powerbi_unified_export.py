"""Regression coverage for publishing the Unified Power BI import."""
from datetime import datetime
from hashlib import sha256
from importlib.util import find_spec, module_from_spec, spec_from_file_location
import json
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
spec = spec_from_file_location("unified_export", ROOT / "dashboards/powerbi/Update_DataNexus_Unified.py")
exporter = module_from_spec(spec)
spec.loader.exec_module(exporter)


class UnifiedExportTests(unittest.TestCase):
    @unittest.skipUnless(find_spec("pyarrow"), "Taxi Parquet export requires PyArrow")
    def test_taxi_only_export_needs_no_other_provider_data(self):
        import pyarrow as pa
        import pyarrow.parquet as pq

        with TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "data/dev/nyc_tlc"
            gold = source / "silver_gold_2024_01"
            gold.mkdir(parents=True)
            pickup_dates = [datetime(2024, 1, 1), datetime(2024, 1, 1), datetime(2024, 2, 1)]
            pq.write_table(
                pa.table({"tpep_pickup_datetime": pickup_dates}),
                source / "yellow_tripdata_2024-01.parquet",
            )
            (gold / "reporting_preview.json").write_text(json.dumps({"daily": [
                {"date": "2024-01-01", "trip_count": 1, "total_amount_sum": 19.5, "distance_sum": 2.7},
                {"date": "2024-02-01", "trip_count": 1, "total_amount_sum": 12.0, "distance_sum": 1.2},
            ]}), encoding="utf-8")

            export = exporter.build(root, taxi_only=True)
            self.assertEqual([dataset["ID"] for dataset in export["datasets"]], ["taxi"])
            self.assertEqual(len(export["daily"]), 1)
            row = export["daily"][0]
            self.assertEqual((row["Date"], row["Region"]), ("2024-01-01", "New York City"))
            self.assertEqual((row["Activity"], row["Good"], row["Bad"]), (1, 1, 1))
            self.assertEqual((row["ValueTotal"], row["Secondary"]), (19.5, 2.7))

            pq.write_table(pa.table({
                "pickup_date": [datetime(2024, 1, 1).date(), datetime(2024, 2, 1).date()],
                "trip_count": [1, 1],
                "total_amount_sum": [19.5, 12.0],
                "trip_distance_sum": [2.7, 1.2],
            }), gold / "gold_daily_trips.parquet")
            self.assertEqual(exporter.build(root, taxi_only=True)["daily"], export["daily"])
            preview = gold / "reporting_preview.json"
            snapshot = json.loads(preview.read_text(encoding="utf-8"))
            snapshot["daily"][0]["total_amount_sum"] = 20.5
            preview.write_text(json.dumps(snapshot), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "daily reporting values"):
                exporter.build(root, taxi_only=True)
            snapshot["gold_sha256"] = "a" * 64
            preview.write_text(json.dumps(snapshot), encoding="utf-8")
            (gold / "gold_daily_trips.parquet").unlink()
            with self.assertRaisesRegex(ValueError, "missing its Gold file"):
                exporter.build(root, taxi_only=True)

    @unittest.skipUnless(find_spec("pyarrow"), "Taxi Parquet export requires PyArrow")
    def test_february_is_a_separate_verified_selection_and_failed_refresh_preserves_output(self):
        import pyarrow as pa
        import pyarrow.parquet as pq

        with TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "data/dev/nyc_tlc"
            january = source / "silver_gold_2024_01"
            february = source / "silver_gold_2024_02"
            january.mkdir(parents=True)
            february.mkdir()
            pq.write_table(pa.table({"tpep_pickup_datetime": [datetime(2024, 1, 1)]}),
                           source / "yellow_tripdata_2024-01.parquet")
            (january / "reporting_preview.json").write_text(json.dumps({"daily": [
                {"date": "2024-01-01", "trip_count": 1, "total_amount_sum": 7.0, "distance_sum": 2.0},
            ]}), encoding="utf-8")
            leap_day, outside = datetime(2024, 2, 29), datetime(2024, 3, 1)
            bronze = source / "yellow_tripdata_2024-02.parquet"
            pq.write_table(pa.table({"tpep_pickup_datetime": [leap_day, leap_day, outside]}), bronze)
            gold = february / "gold_daily_trips.parquet"
            pq.write_table(pa.table({
                "pickup_date": [leap_day.date(), outside.date()], "trip_count": [1, 1],
                "total_amount_sum": [24.5, 8.0], "trip_distance_sum": [3.25, 1.2],
            }), gold)
            preview = february / "reporting_preview.json"
            snapshot = {"source_month": "2024-02", "source_sha256": sha256(bronze.read_bytes()).hexdigest(),
                        "gold_sha256": sha256(gold.read_bytes()).hexdigest(), "daily": [
                {"date": "2024-02-29", "trip_count": 1, "total_amount_sum": 24.5, "distance_sum": 3.25,
                 "within_source_month": True},
                {"date": "2024-03-01", "trip_count": 1, "total_amount_sum": 8.0, "distance_sum": 1.2,
                 "within_source_month": False},
            ]}
            preview.write_text(json.dumps(snapshot), encoding="utf-8")

            baseline = exporter.build(root, taxi_only=True)
            result = exporter.build(root, taxi_only=True, include_taxi_february=True)
            self.assertEqual(result["datasets"][:1], baseline["datasets"])
            self.assertEqual(result["daily"][:1], baseline["daily"])
            self.assertEqual(result["datasets"][1]["Dataset"], "NYC Taxi | Feb 2024")
            self.assertEqual(result["datasets"][1]["Coverage"], "2024-02-29 to 2024-02-29")
            row = result["daily"][1]
            self.assertEqual((row["DatasetID"], row["Date"]), ("taxi-february", "2024-02-29"))
            self.assertEqual((row["Activity"], row["Good"], row["Bad"]), (1, 1, 1))
            self.assertEqual((row["ValueTotal"], row["Secondary"]), (24.5, 3.25))

            output = root / "DataNexus_Unified_Data.json"
            exporter.write_export(result, output)
            original = output.read_bytes()
            command = [sys.executable, "-B", str(spec.origin), "--repo", str(root), "--taxi-only",
                       "--include-taxi-february", "--output", str(output)]
            for changes, message in (
                ({"source_month": "2024-01"}, "preview month"),
                ({"gold_sha256": "0" * 64}, "Gold checksum"),
                ({"source_sha256": "0" * 64}, "source checksum"),
            ):
                with self.subTest(message=message):
                    preview.write_text(json.dumps({**snapshot, **changes}), encoding="utf-8")
                    failure = subprocess.run(command, capture_output=True, text=True)
                    self.assertNotEqual(failure.returncode, 0)
                    self.assertIn(message, failure.stderr)
                    self.assertEqual(output.read_bytes(), original)

    def test_standalone_demo_archive_embeds_the_fictional_snapshot(self):
        bundle = ROOT / "dashboards/powerbi/demo/DataNexus_PowerBI_Synthetic_Demo.zip"
        self.assert_standalone_archive(bundle)

    def test_standalone_demo_builder_reproduces_the_same_offline_archive(self):
        builder = ROOT / "dashboards/powerbi/Build_DataNexus_Standalone_Demo.py"
        with TemporaryDirectory() as temp:
            first, second = Path(temp) / "first.zip", Path(temp) / "second.zip"
            for output in (first, second):
                subprocess.run(
                    [sys.executable, "-B", "-S", str(builder), "--output", str(output)],
                    check=True, capture_output=True,
                )
            self.assertEqual(first.read_bytes(), second.read_bytes())
            self.assert_standalone_archive(first)

    def assert_standalone_archive(self, bundle):
        project = PurePosixPath("DataNexus_PowerBI_Standalone_Demo")

        with ZipFile(bundle) as archive:
            self.assertIsNone(archive.testzip(), "The download contains a corrupt member")
            project_file = project / "DataNexus_Synthetic_Standalone.pbip"
            project_definition = json.loads(archive.read(str(project_file)))
            report = project / project_definition["artifacts"][0]["report"]["path"]
            binding = json.loads(archive.read(str(report / "definition.pbir")))
            self.assertEqual(binding["datasetReference"], {
                "byPath": {"path": "../DataNexus_Unified.SemanticModel"},
            })
            self.assertIn(str(report / "definition/pages/unified/page.json"), archive.namelist())
            self.assertIn(str(project / "START_HERE.txt"), archive.namelist())
            model = project / "DataNexus_Unified.SemanticModel"
            self.assertIn(str(model / "definition.pbism"), archive.namelist())
            definition = model / "definition"
            expression = archive.read(str(definition / "expressions.tmdl")).decode("utf-8-sig")
            embedded = re.fullmatch(
                r'expression SyntheticSnapshot = Json\.Document\(Text\.ToBinary\("((?:[^"]|"")*)"\)\)\s*',
                expression,
            )
            self.assertIsNotNone(embedded, "Standalone model is missing its embedded JSON")
            payload = json.loads(embedded[1].replace('""', '"'))
            for table in ("Daily", "Datasets"):
                with self.subTest(table=table):
                    partition = archive.read(str(definition / f"tables/{table}.tmdl")).decode("utf-8-sig")
                    self.assertIn("Snapshot = SyntheticSnapshot", partition)
                    self.assertNotIn("File.Contents", partition)
                    self.assertNotIn("PowerBIDataRoot", partition)

        expected = exporter.build(ROOT, synthetic_demo=True)
        payload.pop("generated_utc", None)
        expected.pop("generated_utc")
        self.assertEqual(payload, expected)

    def test_synthetic_demo_from_empty_checkout_uses_only_standard_library(self):
        with TemporaryDirectory() as temp:
            directory = Path(temp)
            output = directory / "DataNexus_Unified_Data.json"
            nonexistent_sources = directory / "no-source-checkout"
            subprocess.run(
                [sys.executable, "-S", str(spec.origin), "--repo", str(nonexistent_sources),
                 "--synthetic-demo", "--output", str(output)],
                check=True, capture_output=True,
            )
            payload = json.loads(output.read_text(encoding="utf-8"))
            self.assertIs(payload["synthetic_demo"], True)
            ids = {"taxi", "mta", "aviation", "weather", "coastal", "river", "seismic", "energy", "property"}
            self.assertEqual({dataset["ID"] for dataset in payload["datasets"]}, ids)
            self.assertEqual(payload["datasets"][0]["Dataset"], "NYC Taxi | Jan 2024")
            for dataset in payload["datasets"]:
                self.assertTrue(dataset["Context"].startswith("Synthetic demo"))
                rows = [row for row in payload["daily"] if row["DatasetID"] == dataset["ID"]]
                self.assertEqual(len(rows), 7)
                self.assertEqual({row["Region"] for row in rows}, {"Sample area A", "Sample area B"})
                self.assertEqual(dataset["Coverage"], "2024-01-01 to 2024-01-07")
            self.assertFalse(nonexistent_sources.exists())

    def test_serialization_failure_preserves_the_previous_export(self):
        with TemporaryDirectory() as temp:
            directory = Path(temp)
            target = directory / "DataNexus_Unified_Data.json"
            exporter.write_export({"previous": True}, target)
            previous = target.read_bytes()
            with self.assertRaises(ValueError):
                exporter.write_export({"invalid": float("nan")}, target)
            self.assertEqual(target.read_bytes(), previous)
            self.assertEqual(list(directory.iterdir()), [target])

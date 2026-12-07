"""Regression coverage for publishing the Unified Power BI import."""
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = spec_from_file_location("unified_export", ROOT / "dashboards/powerbi/Update_DataNexus_Unified.py")
exporter = module_from_spec(spec)
spec.loader.exec_module(exporter)


class UnifiedExportTests(unittest.TestCase):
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

"""Regression coverage for publishing the Unified Power BI import."""
from importlib.util import module_from_spec, spec_from_file_location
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

"""Regression coverage for publishing the Unified Power BI import."""
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = spec_from_file_location("unified_export", ROOT / "dashboards/powerbi/Update_DataNexus_Unified.py")
exporter = module_from_spec(spec)
spec.loader.exec_module(exporter)


class UnifiedExportTests(unittest.TestCase):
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

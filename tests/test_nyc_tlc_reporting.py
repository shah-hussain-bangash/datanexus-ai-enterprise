"""Local historical reporting source contracts."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from threading import Barrier
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
sys.path.insert(0,str(ROOT/"apps/api"))
def load(file,name):
 spec=importlib.util.spec_from_file_location(name,ROOT/file)
 obj=importlib.util.module_from_spec(spec);spec.loader.exec_module(obj);return obj
publisher=load("scripts/export_nyc_tlc_reporting.py","tlc_report_export")
api=load("apps/api/tlc_reporting.py","tlc_reporting")


def write_transform_fixture(root, pa, pq):
    root.mkdir(parents=True)
    pq.write_table(pa.table({
        "pickup_date": [datetime(2024, 1, 2).date(), datetime(2024, 2, 1).date()],
        "trip_count": [2, 1],
        "trip_distance_sum": [3.0, 1.0],
        "total_amount_sum": [20.0, 8.0],
    }), root / "gold_daily_trips.parquet")
    pq.write_table(pa.table({"source_row_index": [0, 1, 2]}), root / "silver_trips.parquet")
    (root / "rejected_row_reasons.jsonl").write_text("", encoding="utf-8")
    (root / "transform_manifest.json").write_text(json.dumps({
        "stage": "local_unapproved_silver_gold", "source": "nyc_tlc_yellow_taxi",
        "period": "2024-01", "validated_source_rows": 3, "silver_rows": 3,
        "quarantined_rows": 0, "gold_days": 2, "source_sha256": "a" * 64,
    }), encoding="utf-8")


class LocalReportingTests(unittest.TestCase):
 def test_missing_data_is_never_fabricated(self):
  with tempfile.TemporaryDirectory() as d:
   with self.assertRaises(FileNotFoundError):
    api.read_preview(d)
   with self.assertRaises(FileNotFoundError):
    api.read_preview(d,"2024-02")
   with self.assertRaises(ValueError):
    api.read_preview(d,"2024-03")
 def test_protected_routes_and_local_mount(self):
  main=(ROOT/"apps/api/main.py").read_text()
  self.assertIn('"/api/v1/nyc-tlc/reporting"',main)
  self.assertIn('require_permission("catalog:read")',main)
  proxy=(ROOT/"apps/web/app/api/portal/[...path]/route.ts").read_text()
  self.assertIn('"nyc-tlc/reporting"',proxy)
  docker=(ROOT/"apps/api/Dockerfile").read_text()
  self.assertIn("tlc_reporting.py",docker)
 def test_published_report_reconciles_and_rejects_tampering(self):
  try:
   import pyarrow as pa
   import pyarrow.parquet as pq
  except ImportError:
   self.skipTest("Optional PyArrow not installed")
  with tempfile.TemporaryDirectory() as d:
   root=Path(d)/"nyc_tlc"/"silver_gold_2024_01"
   write_transform_fixture(root, pa, pq)
   snapshot=publisher.build_snapshot(root)
   self.assertEqual(snapshot["outside_month_trip_count"],1)
   self.assertEqual(snapshot["in_month_trip_count"],2)
   self.assertEqual(api.read_preview(Path(d))["silver_rows"],3)
   with self.assertRaises(FileExistsError):publisher.build_snapshot(root)
   gold_file = root / "gold_daily_trips.parquet"
   original_gold = gold_file.read_bytes()
   gold_file.write_bytes(original_gold + b"changed fixture")
   with self.assertRaisesRegex(ValueError, "modified after export"):
    api.read_preview(d)
   gold_file.write_bytes(original_gold)
   digest = hashlib.sha256((root / "reporting_preview.json").read_bytes()).hexdigest()
   self.assertEqual(api.read_preview(d), {**snapshot, "preview_sha256": digest, "daily_reporting_values_verified": False})
   preview = root / "reporting_preview.json"
   preview.write_text(json.dumps({**snapshot, "daily_reporting_values_verified": True}), encoding="utf-8")
   self.assertIs(api.read_preview(d)["daily_reporting_values_verified"], False)
   manifest = root / "transform_manifest.json"
   metadata = json.loads(manifest.read_text(encoding="utf-8"))
   alternate = root / "alternate.json"
   metadata["daily_trip_counts"] = {"2024-01-02": 1, "2024-02-01": 2}
   manifest.write_text(json.dumps(metadata), encoding="utf-8")
   with self.assertRaisesRegex(ValueError, "Gold daily trip counts do not match the transform"):
    publisher.build_snapshot(root, alternate)
   self.assertFalse(alternate.exists())
   manifest.write_text(json.dumps({**metadata, "schema_version": 2}), encoding="utf-8")
   with self.assertRaisesRegex(ValueError, "Unsupported local transform schema version"):
    publisher.build_snapshot(root, alternate)
   self.assertFalse(alternate.exists())
   manifest.write_text('{"stage":"tampered"}')
   with self.assertRaisesRegex(ValueError,"Unapproved reporting source state"):
    api.read_preview(d)

 def test_daily_reporting_values_are_bound_to_the_transform(self):
    try:
        import pyarrow as pa
        import pyarrow.parquet as pq
    except ImportError:
        self.skipTest("Optional PyArrow not installed")
    with tempfile.TemporaryDirectory() as directory:
        data_root = Path(directory)
        root = data_root / "nyc_tlc/silver_gold_2024_01"
        write_transform_fixture(root, pa, pq)
        manifest = root / "transform_manifest.json"
        metadata = json.loads(manifest.read_text(encoding="utf-8"))
        metadata["daily_reporting_values"] = {
            "2024-01-02": {"total_amount_sum": 20.0, "distance_sum": 3.0},
            "2024-02-01": {"total_amount_sum": 8.0, "distance_sum": 1.0},
        }
        manifest.write_text(json.dumps(metadata), encoding="utf-8")
        snapshot = publisher.build_snapshot(root)
        report = api.read_preview(data_root)
        self.assertEqual(report["daily"], snapshot["daily"])
        self.assertIs(report["daily_reporting_values_verified"], True)
        preview = root / "reporting_preview.json"
        for field, value in (("total_amount_sum", 21.0), ("distance_sum", 4.0), ("distance_sum", True)):
            changed = json.loads(json.dumps(snapshot))
            changed["daily"][1 if value is True else 0][field] = value
            preview.write_text(json.dumps(changed), encoding="utf-8")
            with self.subTest(field=field, value=value):
                with self.assertRaisesRegex(ValueError, "daily reporting values"):
                    api.read_preview(data_root)
        scope_changed = json.loads(json.dumps(snapshot))
        scope_changed["daily"][1]["within_source_month"] = True
        preview.write_text(json.dumps(scope_changed), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "date scope"):
            api.read_preview(data_root)
        metadata["daily_reporting_values"]["2024-02-01"]["distance_sum"] = 2.0
        manifest.write_text(json.dumps(metadata), encoding="utf-8")
        alternate = root / "alternate.json"
        with self.assertRaisesRegex(ValueError, "Gold daily reporting values"):
            publisher.build_snapshot(root, alternate)
        self.assertFalse(alternate.exists())

 def test_concurrent_publication_keeps_one_complete_snapshot(self):
    try:
        import pyarrow as pa
        import pyarrow.parquet as pq
    except ImportError:
        self.skipTest("Optional PyArrow not installed")
    with tempfile.TemporaryDirectory() as directory:
        data_root = Path(directory)
        root = data_root / "nyc_tlc/silver_gold_2024_01"
        write_transform_fixture(root, pa, pq)
        fsync = os.fsync
        ready = Barrier(2, timeout=10)

        def flush_before_publish(descriptor):
            fsync(descriptor)
            ready.wait()

        def publish():
            try:
                return publisher.build_snapshot(root)
            except FileExistsError:
                return None

        with patch.object(publisher.os, "fsync", side_effect=flush_before_publish):
            with ThreadPoolExecutor(max_workers=2) as workers:
                results = list(workers.map(lambda _: publish(), range(2)))
        winners = [result for result in results if result is not None]
        self.assertEqual(len(winners), 1)
        digest = hashlib.sha256((root / "reporting_preview.json").read_bytes()).hexdigest()
        self.assertEqual(api.read_preview(data_root), {
            **winners[0], "preview_sha256": digest, "daily_reporting_values_verified": False,
        })
        self.assertEqual(list(root.glob(".report-preview-*")), [])

 def test_process_exit_before_publication_leaves_no_visible_snapshot(self):
    try:
        import pyarrow as pa
        import pyarrow.parquet as pq
    except ImportError:
        self.skipTest("Optional PyArrow not installed")
    with tempfile.TemporaryDirectory() as directory:
        data_root = Path(directory)
        root = data_root / "nyc_tlc/silver_gold_2024_01"
        write_transform_fixture(root, pa, pq)
        child = """
import os
import runpy
import sys

publish = runpy.run_path(sys.argv[1])["build_snapshot"]
os.link = lambda *args: os._exit(73)
publish(sys.argv[2])
"""
        result = subprocess.run(
            [sys.executable, "-B", "-c", child, str(ROOT / "scripts/export_nyc_tlc_reporting.py"), str(root)],
            capture_output=True, timeout=20,
        )
        self.assertEqual(result.returncode, 73, result.stderr.decode(errors="replace"))
        staged = list(root.glob(".report-preview-*"))
        self.assertEqual(len(staged), 1)
        self.assertEqual(json.loads(staged[0].read_text(encoding="utf-8"))["silver_rows"], 3)
        with self.assertRaises(FileNotFoundError):
            api.read_preview(data_root)
        published = publisher.build_snapshot(root)
        digest = hashlib.sha256((root / "reporting_preview.json").read_bytes()).hexdigest()
        self.assertEqual(api.read_preview(data_root), {
            **published, "preview_sha256": digest, "daily_reporting_values_verified": False,
        })
        self.assertEqual(list(root.glob(".report-preview-*")), staged)


class ReportingRouteTests(unittest.TestCase):
    def test_period_selection_and_scope(self):
        try:
            from scripts.benchmark_portal_reads import TENANT, fixture_client
        except ModuleNotFoundError as exc:
            if exc.name not in {"fastapi", "httpx"}:
                raise
            self.skipTest("Portal API test dependencies are unavailable")

        endpoint = "/api/v1/nyc-tlc/reporting"
        with tempfile.TemporaryDirectory() as directory:
            data_root = Path(directory)
            for month, day, trips in (("2024-01", "02", 2), ("2024-02", "29", 3)):
                folder = data_root / "nyc_tlc" / f"silver_gold_{month.replace('-', '_')}"
                folder.mkdir(parents=True)
                manifest = {
                    "stage": "local_unapproved_silver_gold",
                    "period": month,
                    "silver_rows": trips,
                    "source_sha256": "a" * 64,
                }
                artifacts = {
                    "transform_manifest_sha256": ("transform_manifest.json", json.dumps(manifest).encode()),
                    # The reader verifies the bytes against the recorded digest.
                    "gold_sha256": ("gold_daily_trips.parquet", b"gold fixture"),
                    "silver_sha256": ("silver_trips.parquet", b"silver fixture"),
                }
                snapshot = {
                    "stage": "local_historical_reporting_preview",
                    "source_month": month,
                    "source_sha256": manifest["source_sha256"],
                    "silver_rows": trips,
                    "daily": [{"date": f"{month}-{day}", "trip_count": trips}],
                }
                for digest_key, (name, content) in artifacts.items():
                    (folder / name).write_bytes(content)
                    snapshot[digest_key] = hashlib.sha256(content).hexdigest()
                (folder / "reporting_preview.json").write_text(json.dumps(snapshot), encoding="utf-8")

            with fixture_client(data_root) as client:
                self.assertEqual(client.get(endpoint, headers={"Authorization": ""}).status_code, 401)
                for role, tenant in (("viewer", TENANT), ("admin", "another-tenant")):
                    claims = {"username": "fixture", "role": role, "tenant_id": tenant}
                    portal = sys.modules["main"]
                    require_user = sys.modules["auth"].require_user
                    with patch.dict(portal.app.dependency_overrides, {require_user: lambda: claims}):
                        self.assertEqual(client.get(endpoint, params={"month": "2024-02"}).status_code, 403)
                january = client.get(endpoint)
                self.assertEqual(january.status_code, 200)
                self.assertEqual(january.json()["source_month"], "2024-01")
                february = client.get(endpoint, params={"month": "2024-02"})
                self.assertEqual(february.status_code, 200)
                self.assertEqual(february.json()["tenant_id"], TENANT)
                self.assertEqual(february.json()["daily"], [{"date": "2024-02-29", "trip_count": 3}])
                for month in ("2024-03", "../2024-01"):
                    self.assertEqual(client.get(endpoint, params={"month": month}).status_code, 422)
                with patch.dict(os.environ, {"DATANEXUS_DATA_ROOT": str(data_root / "unavailable")}):
                    self.assertEqual(client.get(endpoint, params={"month": "2024-02"}).status_code, 503)

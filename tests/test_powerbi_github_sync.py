"""Exercise the watcher against a disposable Git remote."""
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SPEC = spec_from_file_location("powerbi_watcher", ROOT / "dashboards/powerbi/PowerBI_GitHub_Sync.py")
watcher = module_from_spec(SPEC)
SPEC.loader.exec_module(watcher)


@unittest.skipUnless(shutil.which("git"), "requires Git")
class PowerBISyncTests(unittest.TestCase):
    def test_updates_only_unified_project_and_refuses_deletions(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            remote = root / "remote.git"
            state = root / "sync"
            checkout = state / "checkout"
            state.mkdir()
            watcher.git(root, "init", "--bare", "--initial-branch=main", str(remote))
            watcher.git(state, "clone", remote.as_posix(), str(checkout))
            watcher.git(checkout, "config", "user.name", "Sync Test")
            watcher.git(checkout, "config", "user.email", "sync-test@example.test")
            project = {
                watcher.NAME + ".pbip": "{}",
                watcher.NAME + ".Report/definition.pbir": "{}",
                watcher.NAME + ".Report/definition/pages/current/page.json": "{}",
                watcher.NAME + ".SemanticModel/definition.pbism": "{}",
                watcher.NAME + ".SemanticModel/definition/model.tmdl": "model Model",
            }
            separate = {
                "README.md": "shared instructions",
                ".gitignore": "shared ignores",
                "Update_DataNexus_Overview.py": "interactive exporter",
                "DataNexus_Interactive_Dashboard.pbip": "interactive project",
                "DataNexus_EndToEnd.Report/definition.pbir": "interactive report",
            }
            target = checkout / watcher.PREFIX
            for relative, content in {**project, **separate}.items():
                path = target / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(content, encoding="utf-8")
            watcher.git(checkout, "add", "--", watcher.PREFIX)
            watcher.git(checkout, "commit", "-m", "Seed report fixtures")
            watcher.git(checkout, "push", "origin", "HEAD:main")

            page = watcher.NAME + ".Report/definition/pages/current/page.json"
            project[page] = '{"updated": true}'
            local_files = {**project, "README.md": "watcher template should stay local"}
            with patch.object(watcher, "URL", remote.as_posix()):
                updated = watcher.sync(local_files, state)
                self.assertEqual((target / page).read_text(encoding="utf-8"), project[page])
                for relative, content in separate.items():
                    self.assertEqual((target / relative).read_text(encoding="utf-8"), content)
                self.assertEqual(watcher.sync(local_files, state), updated)

                incomplete = {key: value for key, value in local_files.items() if key != page}
                with self.assertRaisesRegex(ValueError, "missing Unified project file"):
                    watcher.sync(incomplete, state)

                watcher.git(checkout, "rm", "--", watcher.PREFIX + "/DataNexus_Interactive_Dashboard.pbip")
                watcher.git(checkout, "commit", "-m", "Simulate a pending legacy deletion")
                with self.assertRaisesRegex(ValueError, "only add or update Unified"):
                    watcher.sync(local_files, state)
                self.assertEqual(watcher.git(remote, "rev-parse", "main"), updated)

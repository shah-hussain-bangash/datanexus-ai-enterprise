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

REPORT = watcher.NAME + ".Report"
MODEL = watcher.NAME + ".SemanticModel"


class PowerBIProjectScopeTests(unittest.TestCase):
    def test_prepare_includes_known_metadata_and_skips_local_json(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            included = {
                f"{watcher.NAME}.pbip": "{}",
                f"{REPORT}/definition.pbir": "{}",
                f"{REPORT}/definition/pages/page1/visuals/visual1/mobile.json": "{}",
                f"{REPORT}/definition/bookmarks/first.bookmark.json": "{}",
                f"{MODEL}/definition.pbism": "{}",
                f"{MODEL}/definition/model.tmdl": "model Model",
            }
            excluded = (
                f"{REPORT}/definition/pages/page1/visuals/visual1/DataNexus_Unified_Data.json",
                f"{REPORT}/diagnostics.json",
                f"{MODEL}/unappliedChanges.json",
                f"{MODEL}/definition/.pbi/pending.tmdl",
                f"{MODEL}/definition/local-extract.json",
            )
            files = {**included, **dict.fromkeys(excluded, "{}"), "Update_DataNexus_Unified.py": "# Fixture"}
            for relative, content in files.items():
                target = root / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(content, encoding="utf-8")
            prepared = watcher.project_files(watcher.prepare(root))
            self.assertEqual(set(prepared), set(included) | {f"{MODEL}/definition/expressions.tmdl"})
            for relative in excluded:
                with self.subTest(relative=relative):
                    with self.assertRaisesRegex(ValueError, "only add or update Unified"):
                        watcher.verify_changes(f"A\0{watcher.PREFIX}/{relative}\0")


@unittest.skipUnless(shutil.which("git"), "requires Git")
class PowerBISyncTests(unittest.TestCase):
    def test_updates_only_unified_project_and_refuses_deletions(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            remote = root / "remote.git"
            state = root / "sync"
            seed = checkout = root / "seed"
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
            main = watcher.git(remote, "rev-parse", "main")
            review = watcher.REVIEW_BRANCH

            page = watcher.NAME + ".Report/definition/pages/current/page.json"
            project[page] = '{"updated": true}'
            local_files = {**project, "README.md": "watcher template should stay local"}
            with patch.object(watcher, "URL", remote.as_posix()), patch.dict("os.environ", {
                "GIT_AUTHOR_NAME": "Sync Test",
                "GIT_AUTHOR_EMAIL": "sync-test@example.test",
                "GIT_COMMITTER_NAME": "Sync Test",
                "GIT_COMMITTER_EMAIL": "sync-test@example.test",
            }):
                updated = watcher.sync(local_files, state)
                checkout = state / "checkout-review"
                target = checkout / watcher.PREFIX
                self.assertEqual((target / page).read_text(encoding="utf-8"), project[page])
                for relative, content in separate.items():
                    self.assertEqual((target / relative).read_text(encoding="utf-8"), content)
                self.assertEqual(watcher.sync(local_files, state), updated)
                self.assertEqual(watcher.git(remote, "rev-parse", review), updated)
                self.assertEqual(watcher.git(remote, "rev-parse", "main"), main)

                incomplete = {key: value for key, value in local_files.items() if key != page}
                with self.assertRaisesRegex(ValueError, "missing Unified project file"):
                    watcher.sync(incomplete, state)

                (seed / "unrelated.txt").write_text("Unrelated main change", encoding="utf-8")
                watcher.git(seed, "add", "--", "unrelated.txt")
                watcher.git(seed, "commit", "-m", "Advance main independently")
                watcher.git(seed, "push", "origin", "HEAD:main")
                main = watcher.git(remote, "rev-parse", "main")
                with self.assertRaisesRegex(RuntimeError, "fast-forward"):
                    watcher.sync(local_files, state)
                self.assertEqual(watcher.git(remote, "rev-parse", review), updated)
                self.assertEqual(watcher.git(remote, "rev-parse", "main"), main)

                watcher.git(seed, "fetch", "origin", f"refs/heads/{review}")
                watcher.git(seed, "merge", "--no-ff", "-m", "Integrate reviewed changes", "FETCH_HEAD")
                watcher.git(seed, "push", "origin", "HEAD:main")
                main = watcher.git(remote, "rev-parse", "main")
                updated = watcher.sync(local_files, state)
                self.assertEqual(updated, main)
                self.assertEqual(watcher.git(remote, "rev-parse", review), main)
                self.assertEqual(watcher.git(remote, "rev-parse", "main"), main)

                watcher.git(checkout, "rm", "--", watcher.PREFIX + "/DataNexus_Interactive_Dashboard.pbip")
                watcher.git(checkout, "commit", "-m", "Simulate a pending legacy deletion")
                with self.assertRaisesRegex(ValueError, "only add or update Unified"):
                    watcher.sync(local_files, state)
                self.assertEqual(watcher.git(remote, "rev-parse", review), updated)
                self.assertEqual(watcher.git(remote, "rev-parse", "main"), main)

                # A fresh checkout also refuses an unsafe review branch.
                watcher.git(checkout, "push", "origin", f"HEAD:{review}")
                bad_remote_head = watcher.git(remote, "rev-parse", review)
                with self.assertRaisesRegex(ValueError, "only add or update Unified"):
                    watcher.sync(local_files, root / "fresh-sync")
                self.assertEqual(watcher.git(remote, "rev-parse", review), bad_remote_head)
                self.assertEqual(watcher.git(remote, "rev-parse", "main"), main)

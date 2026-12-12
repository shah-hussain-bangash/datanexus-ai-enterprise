"""DataNexus Power BI domain evidence export contract tests."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
DASH=ROOT/"dashboards/powerbi"
class PowerBIDomainContracts(unittest.TestCase):
 def test_exporter_reports_contracts_without_claiming_connections(self):
  content=(DASH/"Update_DataNexus_Overview.py").read_text(encoding="utf-8")
  self.assertIn("domain_coverage",content)
  self.assertIn("'Continuous Live Verified':False",content)
  self.assertIn("'Connection State':'not_connected'",content)
  self.assertIn("'Historical Connection':'Not connected'",content)
  self.assertNotIn("requests.get(",content)
 def test_domain_model_imports_actual_local_inventory(self):
  content=(DASH/"DataNexus_EndToEnd.SemanticModel/definition/tables/DomainCoverage.tmdl").read_text(encoding="utf-8")
  self.assertIn("Inventory[domain_coverage]",content)
  self.assertIn("DomainCoverage",content)
  self.assertIn("ExpectedIds",content)
 def test_aviation_daily_only_uses_local_data(self):
  content=(DASH/"DataNexus_EndToEnd.SemanticModel/definition/tables/AviationDaily.tmdl").read_text(encoding="utf-8")
  self.assertIn("Inventory[aviation_daily]",content)
  self.assertNotIn("Web.Contents",content)
 def test_model_has_new_refs(self):
  model=(DASH/"DataNexus_EndToEnd.SemanticModel/definition/model.tmdl").read_text(encoding="utf-8")
  self.assertIn("ref table DomainCoverage",model)
  self.assertIn("ref table AviationDaily",model)


class InteractivePowerBIContract(unittest.TestCase):
    def test_missing_inputs_preserve_the_existing_overview(self):
        with tempfile.TemporaryDirectory() as directory:
            checkout = Path(directory)
            output = checkout / "DataNexus_Overview_Data.json"
            prior_export = b'{"previous_export": true}\n'
            output.write_bytes(prior_export)

            result = subprocess.run([
                sys.executable, str(DASH / "Update_DataNexus_Overview.py"), "--repo", str(checkout),
                "--output", str(output), "--require-chart-inputs",
            ], capture_output=True, text=True, timeout=15)

            self.assertEqual(result.returncode, 1)
            self.assertIn("missing local input", result.stderr)
            self.assertIn("reporting_preview.json", result.stderr)
            self.assertNotIn("Traceback", result.stderr)
            self.assertEqual(output.read_bytes(), prior_export)

    def test_single_page_selector_drives_chart_and_detail_table(self):
        def read_json(path):
            return json.loads(path.read_text(encoding="utf-8-sig"))

        def references(visual, role):
            projections = visual.get("query", {}).get("queryState", {}).get(role, {}).get("projections", [])
            return {field["queryRef"] for field in projections}

        project = read_json(DASH / "DataNexus_Interactive_Dashboard.pbip")
        report = DASH / project["artifacts"][0]["report"]["path"]
        binding = read_json(report / "definition.pbir")
        model = report / binding["datasetReference"]["byPath"]["path"]
        self.assertTrue((model / "definition" / "tables" / "DashboardSeries.tmdl").is_file())

        pages = report / "definition" / "pages"
        metadata = read_json(pages / "pages.json")
        active_page = metadata["activePageName"]
        self.assertEqual(metadata["pageOrder"], [active_page])
        self.assertEqual([page.parent.name for page in pages.glob("*/page.json")], [active_page])
        visuals = [read_json(path)["visual"] for path in (pages / active_page / "visuals").glob("*/visual.json")]
        selectors = [visual for visual in visuals if visual["visualType"] == "slicer"]
        self.assertEqual(len(selectors), 1)
        selector = selectors[0]
        self.assertEqual(references(selector, "Values"), {"DashboardSeries.Report"})
        selection = selector["objects"]["selection"][0]["properties"]["singleSelect"]
        self.assertEqual(selection["expr"]["Literal"]["Value"], "true")

        period = "DashboardSeries.Period"
        value = "DashboardSeries.Dashboard Value"
        self.assertTrue(any(period in references(visual, "Category") and value in references(visual, "Y")
                            for visual in visuals), "The trend chart must use the selected report's period and values")
        self.assertTrue(any(visual["visualType"] == "tableEx" and {period, value} <= references(visual, "Values")
                            for visual in visuals), "The detail table must use the same report period and values")

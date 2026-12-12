"""DataNexus browser acceptance tests (run separately; requires a running local portal).

Install: python -m pip install playwright && python -m playwright install chromium
Run: python -m unittest discover -s tests/browser -p 'test_*.py' -v
Override: DATANEXUS_BASE_URL=http://127.0.0.1:13000
"""
import os
import re
import unittest
from pathlib import Path

try:
    from playwright.sync_api import expect, sync_playwright
except ImportError:
    sync_playwright = None

BASE = os.environ.get("DATANEXUS_BASE_URL", "http://127.0.0.1:13000").rstrip("/")
ARTIFACTS = Path(os.environ.get("DATANEXUS_BROWSER_ARTIFACTS", "data/dev/browser-acceptance"))
WORKSPACES = "/workspaces"


@unittest.skipUnless(sync_playwright is not None, "Install Playwright: python -m pip install playwright")
class BrowserAcceptanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.runtime = sync_playwright().start()
        cls.browser = cls.runtime.chromium.launch(headless=True)

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.runtime.stop()

    def setUp(self):
        self.context = self.browser.new_context(viewport={"width": 1440, "height": 900})
        self.page = self.context.new_page()
        self.errors = []
        self.page.on("pageerror", lambda exc: self.errors.append(str(exc)))

    def tearDown(self):
        if self.errors or getattr(self, "_outcome", None) and not self._test_passed():
            ARTIFACTS.mkdir(parents=True, exist_ok=True)
            try:
                self.page.screenshot(path=str(ARTIFACTS / (self._testMethodName + ".png")), full_page=True)
            except Exception:
                pass
        try:
            self.assertEqual(self.errors, [], "Uncaught client-side JS exception(s)")
        finally:
            self.context.close()

    def _test_passed(self):
        outcome = self._outcome
        return not any(test is self and exc is not None for test, exc in (outcome.result.failures + outcome.result.errors))

    def open(self, view, domain="mobility"):
        response = self.page.goto(
            BASE + WORKSPACES + "?domain=" + domain + "&view=" + view,
            wait_until="domcontentloaded", timeout=30000
        )
        self.assertIsNotNone(response, "No response: is your local Docker portal running?")
        self.assertEqual(response.status, 200, "The workspace route is not reachable")
        self.page.locator(".nx-shell").wait_for(timeout=15000)
        return self.page

    def test_01_all_seven_domain_navigation(self):
        for domain in ("mobility", "weather", "seismic", "coastal", "river", "property", "energy"):
            self.open("historical", domain)
            self.assertIn("view=historical", self.page.url)
            self.assertIn("domain=" + domain, self.page.url)
            self.page.get_by_text("Historical Big Data", exact=False).first.wait_for()

    def test_02_72_capability_studio_search_and_tabs(self):
        page = self.open("capabilities")
        studio = page.get_by_role("region", name="Enterprise capability UX studio")
        studio.get_by_role("heading", name="All 72 enterprise capabilities").wait_for()
        studio.get_by_role("tab", name="Workflow", exact=True).click()
        groups = {
            "Dashboard UI/UX": 12, "Domain integrations": 8, "Historical big data": 10,
            "Streaming data": 10, "Power BI": 8, "ML/GenAI/Agents": 7,
            "Security/governance": 9, "Production/reliability": 8,
        }
        seen = []
        choices = studio.get_by_role("list", name="Capability selection").get_by_role("button")
        acceptance = studio.get_by_role("tab", name="Acceptance", exact=True)
        for group, count in groups.items():
            studio.get_by_role("button", name=f"{group} {count}", exact=True).click()
            expect(choices).to_have_count(count)
            for button in choices.all():
                identifier = button.locator(".cap-list-number").inner_text()
                status = button.get_by_text("UI specification · awaiting acceptance", exact=True)
                expected_title = status.evaluate("(el) => el.parentElement.firstChild.textContent")
                button.click()
                expect(studio.get_by_text(f"CAPABILITY {identifier} / 72", exact=True)).to_be_visible()
                expect(studio.get_by_role("heading", name=expected_title, exact=True, level=3)).to_be_visible()
                acceptance.click()
                expect(acceptance).to_have_attribute("aria-selected", "true")
                expect(studio.locator('input[type="checkbox"]:disabled:not(:checked)')).to_have_count(6)
                expect(studio.get_by_text("Acceptance status: pending independent verification", exact=True)).to_be_visible()
                seen.append(int(identifier))
        self.assertEqual(sorted(seen), list(range(1, 73)))
        search = studio.get_by_role("textbox", name="Search capabilities")
        search.fill("16-control independent release evidence signoff")
        expect(choices).to_have_count(1)
        expect(choices.first).to_contain_text("16-control independent release evidence signoff")
        self.assertIn("view=capabilities", page.url)

    def test_03_76_task_roadmap_search_filters_and_status(self):
        page = self.open("implementation")
        roadmap = page.get_by_role("region", name="76-task enterprise implementation roadmap")
        roadmap.get_by_role("heading", name="76 implementation and verification tasks").wait_for()
        group_select = roadmap.get_by_role("combobox", name="Filter by workstream")
        group_options = group_select.get_by_role("option").all_text_contents()
        self.assertEqual(len(group_options), 11)
        listing = roadmap.get_by_role("complementary", name="Remaining tasks")
        tasks = listing.get_by_role("button")
        expect(tasks).to_have_count(76)
        seen = []
        for group in group_options[1:]:
            group_select.select_option(label=group)
            group_tasks = tasks.all()
            self.assertTrue(group_tasks, group)
            expect(listing.get_by_text(f"{len(group_tasks)} tasks match", exact=True)).to_be_visible()
            for task in group_tasks:
                self.assertEqual(task.locator("small").inner_text(), group)
                seen.append(int(task.locator(".ir-index").inner_text()))
        self.assertEqual(sorted(seen), list(range(1, 77)))

        group_select.select_option(label="All workstreams")
        search = roadmap.get_by_role("textbox", name="Search the 76 implementation tasks")
        search.fill("Approval of all 16 production release controls")
        expect(tasks).to_have_count(1)
        listing.get_by_role("button", name=re.compile(r"^76 Approval")).click()
        expect(roadmap.get_by_text("TASK 76 / 76", exact=True)).to_be_visible()
        expect(roadmap.get_by_role("heading", name="Approval of all 16 production release controls")).to_be_visible()
        expect(roadmap.get_by_text("No production verification", exact=True)).to_be_visible()
        search.fill("__no_roadmap_match__")
        expect(tasks).to_have_count(0)
        expect(listing.get_by_text("No matching tasks. Clear or change the filters.", exact=True)).to_be_visible()
        search.fill("")
        expect(tasks).to_have_count(76)

    def test_04_ux_enhancement_navigation_and_keyboard_command(self):
        page = self.open("experience")
        page.get_by_role("heading", name="Dashboard experience studio").wait_for()
        page.locator(".ex-menu").get_by_role("button", name="Notification center").click()
        self.assertIn("Preview notification inbox", page.locator(".ex-main").inner_text())
        page.keyboard.press("Control+k")
        page.get_by_role("dialog", name="Dashboard command palette").wait_for()
        page.get_by_role("textbox", name="Search dashboard destinations").fill("Security")
        self.assertTrue(page.get_by_role("button", name="Security Center").count() >= 1)
        page.keyboard.press("Escape")
        self.assertEqual(page.get_by_role("dialog", name="Dashboard command palette").count(), 0)

    def test_05_studio_routes_are_not_presented_as_live(self):
        for view in ("powerbi-studio", "ai-studio", "security-studio", "operations-studio"):
            page = self.open(view)
            self.assertIn("DESIGN FIXTURES ONLY", page.locator(".nx-warning").inner_text())
            self.assertIn("view=" + view, page.url)

    def test_06_mobile_menu_and_reflow(self):
        self.context.close()
        self.context = self.browser.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
        self.page = self.context.new_page()
        self.errors = []
        self.page.on("pageerror", lambda exc: self.errors.append(str(exc)))
        page = self.open("implementation")
        page.get_by_role("button", name="Open menu").click()
        self.assertIn("open", page.locator(".nx-sidebar").get_attribute("class"))
        page.get_by_role("button", name="Close navigation menu").click()
        self.assertNotIn("open", page.locator(".nx-sidebar").get_attribute("class"))
        self.assertTrue(page.get_by_role("heading", name="76 implementation and verification tasks").is_visible())


    def test_07_original_aviation_and_property_routes(self):
        for route in ("/", "/dubai-property"):
            response = self.page.goto(BASE + route, wait_until="domcontentloaded", timeout=30000)
            self.assertIsNotNone(response)
            self.assertEqual(response.status, 200)
            self.page.locator("main").first.wait_for(timeout=15000)
            if route == "/" and "/sign-in" in self.page.url:
                self.assertTrue(self.page.get_by_role("heading", name="Sign in to DataNexus").is_visible(), "Unauthenticated aviation route should redirect to sign-in")
            self.assertTrue(self.page.locator("main").count() >= 1, route + " needs a main landmark")
            self.assertGreater(len(self.page.locator("body").inner_text().strip()), 80)

    def test_08_palette_focus_trap_and_restoration(self):
        page = self.open("experience")
        trigger = page.locator(".ex-actionbar button").first
        trigger.focus()
        trigger.click()
        dialog = page.get_by_role("dialog", name="Dashboard command palette")
        dialog.wait_for()
        search = dialog.get_by_role("textbox", name="Search dashboard destinations")
        self.assertTrue(search.evaluate("(el) => document.activeElement === el"))
        last = dialog.locator(".ex-command-results button").last
        last.focus()
        page.keyboard.press("Tab")
        self.assertTrue(search.evaluate("(el) => document.activeElement === el"), "Tab should wrap to first command palette control")
        page.keyboard.press("Shift+Tab")
        self.assertTrue(last.evaluate("(el) => document.activeElement === el"), "Shift+Tab should wrap back to final control")
        page.keyboard.press("Escape")
        self.assertEqual(dialog.count(), 0)
        self.assertTrue(trigger.evaluate("(el) => document.activeElement === el"), "Focus must return to opening control")

    def test_09_mobile_horizontal_reflow_of_roadmap_and_studios(self):
        self.context.close()
        self.context = self.browser.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
        self.page = self.context.new_page()
        self.errors = []
        self.page.on("pageerror", lambda exc: self.errors.append(str(exc)))
        for view in ("implementation", "capabilities", "experience", "powerbi-studio", "ai-studio", "security-studio", "operations-studio"):
            page = self.open(view)
            page.locator(".nx-main").wait_for()
            overflow = page.evaluate("() => ({width: document.documentElement.clientWidth, content: document.documentElement.scrollWidth})")
            self.assertLessEqual(overflow["content"], overflow["width"] + 2,
                                 view + " has horizontal document overflow at 390px: " + str(overflow))


    def test_10_real_reporting_explorer_filters_with_mocked_authenticated_response(self):
        """Browser test explicitly uses synthetic API fixture, not actual user records."""
        import json
        fake={
            "tenant_id":"browser-test-tenant","source_month":"2024-01",
            "source_sha256":"a"*64,"validated_source_rows":14,
            "silver_rows":12,"quarantined_rows":2,
            "in_month_trip_count":10,"outside_month_trip_count":2,
            "in_month_days":2,"outside_month_days":1,
            "daily":[
                {"date":"2024-01-01","trip_count":4,"trip_distance_sum":6,"total_amount_sum":50,"within_source_month":True},
                {"date":"2024-01-02","trip_count":6,"distance_sum":8,"total_amount_sum":70,"within_source_month":True},
                {"date":"2024-02-01","trip_count":2,"trip_distance_sum":3,"total_amount_sum":20,"within_source_month":False},
            ],"caveat":"SYNTHETIC BROWSER TEST DATA ONLY"
        }
        self.page.route("**/api/portal/nyc-tlc/reporting",lambda route:route.fulfill(status=200,content_type="application/json",body=json.dumps(fake)))
        page=self.open("historical")
        panel=page.get_by_role("article",name="Local NYC TLC Gold reporting")
        explorer=panel.locator(".tlc-explorer")
        explorer.wait_for(timeout=15000)
        expect(panel.get_by_text("This preview has no recorded daily dollar or mileage check.", exact=False)).to_be_visible()
        self.assertIn("10",explorer.locator(".tlc-kpis").inner_text())
        self.assertIn("14 mi",explorer.locator(".tlc-kpis").inner_text())
        self.assertEqual(explorer.locator(".tlc-table tbody tr").count(),2)
        explorer.get_by_label("Historical from date").fill("2024-01-02")
        self.assertEqual(explorer.locator(".tlc-table tbody tr").count(),1)
        self.assertIn("6",explorer.locator(".tlc-kpis").inner_text())
        explorer.get_by_label("Historical metric").select_option("total_amount_sum")
        self.assertIn("trip total",explorer.locator(".tlc-chart").get_attribute("aria-label").lower())
        explorer.get_by_role("button",name="Reset filters").click()
        explorer.get_by_label("Include outside-month dates").check()
        explorer.get_by_label("Historical to date").fill("2024-02-02")
        self.assertEqual(explorer.locator(".tlc-table tbody tr").count(),3)
        self.assertIn("Outside January",explorer.locator(".tlc-table").inner_text())
        self.assertIn("12",explorer.locator(".tlc-kpis").inner_text())

        fake["daily_reporting_values_verified"] = True
        page.reload()
        expect(panel.get_by_text("Daily dollar totals and mileage match the transform manifest.", exact=True)).to_be_visible()
        expect(explorer).to_be_visible()

        del fake["daily"][0]["trip_distance_sum"]
        page.reload()
        panel.get_by_text("The reporting snapshot is incomplete or invalid",exact=False).wait_for(timeout=15000)
        expect(panel.get_by_text("Daily dollar totals and mileage match the transform manifest.", exact=True)).to_have_count(0)
        self.assertEqual(panel.locator(".tlc-explorer").count(),0)

    def test_11_historical_reporting_no_session_shows_unavailable(self):
        page=self.open("historical")
        panel=page.locator('[aria-label="Local NYC TLC Gold reporting"]')
        panel.wait_for(timeout=15000)
        page.get_by_text("Sign in to access historical reporting.").wait_for(timeout=15000)
        self.assertEqual(panel.locator(".tlc-explorer").count(),0)

    def test_14_taxi_month_switch_preserves_the_leap_day_and_source_scope(self):
        from urllib.parse import parse_qs, urlsplit

        january = {
            "source_month": "2024-01", "source_sha256": "a" * 64, "gold_sha256": "b" * 64,
            "preview_sha256": "d" * 64,
            "daily": [{"date": "2024-01-01", "trip_count": 4, "distance_sum": 6,
                       "total_amount_sum": 50, "within_source_month": True}],
        }
        february = {
            "source_month": "2024-02", "source_sha256": "c" * 64,
            "preview_sha256": "e" * 64,
            "daily": [{"date": "2024-02-29", "trip_count": 7, "distance_sum": 8,
                       "total_amount_sum": 60, "within_source_month": True},
                      {"date": "2024-03-01", "trip_count": 8, "distance_sum": 9,
                       "total_amount_sum": 70, "within_source_month": False}],
        }
        responses = {"2024-01": january, "2024-02": february}
        quality = {
            "2024-01": {"source_month": "2024-01", "preview_sha256": january["preview_sha256"],
                        "accepted_percent": 90, "quarantined_percent": 10, "out_of_month_trips": 0},
            "2024-02": {"source_month": "2024-02", "preview_sha256": february["preview_sha256"],
                        "accepted_percent": 95, "quarantined_percent": 5, "out_of_month_trips": 8},
        }

        def reporting(route):
            month = parse_qs(urlsplit(route.request.url).query).get("month", ["2024-01"])[0]
            if month in responses:
                route.fulfill(json=responses[month])
            else:
                route.fulfill(status=503, json={})

        def quality_monitoring(route):
            selected = parse_qs(urlsplit(route.request.url).query).get("month", ["2024-01"])[0]
            if selected in responses:
                route.fulfill(json={**quality[selected], "reconciliation_ok": True, "report_age_hours": 1,
                                    "validation_warning_counts": {}, "transformation_rejection_reasons": {}})
            else:
                route.fulfill(status=503, json={})

        self.page.route("**/api/portal/nyc-tlc/reporting*", reporting)
        self.page.route("**/api/portal/nyc-tlc/quality*", quality_monitoring)
        url = BASE + "/workspaces?domain=mobility&view=historical"
        self.page.goto(url + "&gold=" + january["gold_sha256"] + "#taxi-gold-reporting")
        panel = self.page.get_by_role("article", name="Local NYC TLC Gold reporting")
        quality_panel = self.page.get_by_role("article", name="NYC TLC historical quality monitoring")
        month = panel.get_by_label("Taxi reporting month")
        end = panel.get_by_label("Historical to date")
        expect(end).to_have_value("2024-01-31")
        expect(quality_panel.get_by_text("90.00%", exact=True)).to_be_visible()
        month.select_option("2024-02")
        expect(end).to_have_value("2024-02-29")
        expect(quality_panel.get_by_text("95.00%", exact=True)).to_be_visible()
        expect(quality_panel.get_by_text("February 2024", exact=False)).to_be_visible()
        expect(panel.locator(".tlc-table tbody tr")).to_have_count(1)
        expect(panel.locator(".tlc-table tbody tr").first.get_by_role("cell", name="February", exact=True)).to_be_visible()
        self.assertNotIn("gold=", self.page.url)
        expect(panel.get_by_role("button", name="2024-02-29", exact=True)).to_be_visible()
        expect(panel.get_by_role("button", name="2024-01-01", exact=True)).to_have_count(0)
        end.fill("2024-02-28")
        expect(panel.get_by_text("No real Gold records in the selected date range.")).to_be_visible()
        panel.get_by_role("button", name="Reset filters").click()
        expect(end).to_have_value("2024-02-29")
        self.page.reload()
        expect(end).to_have_value("2024-02-29")
        quality["2024-02"]["preview_sha256"] = "f" * 64
        self.page.get_by_role("button", name="Refresh evidence").click()
        expect(quality_panel.get_by_text("The report changed while loading.", exact=False)).to_be_visible()
        expect(quality_panel.get_by_text("95.00%", exact=True)).to_have_count(0)
        self.page.go_back()
        expect(end).to_have_value("2024-01-31")
        expect(quality_panel.get_by_text("90.00%", exact=True)).to_be_visible()

        self.page.goto(url + "&month=2024-03")
        expect(panel.get_by_text("Choose January or February 2024.", exact=False)).to_be_visible()
        expect(panel.locator(".tlc-explorer")).to_have_count(0)
        del responses["2024-02"]
        month.select_option("2024-02")
        expect(panel.get_by_text("Backend unavailable (HTTP 503)", exact=False)).to_be_visible()
        expect(panel.locator(".tlc-explorer")).to_have_count(0)
        expect(quality_panel.get_by_role("alert")).to_contain_text("HTTP 503")

    def test_12_assistant_citation_distinguishes_replaced_preview_and_gold(self):
        cited = "a" * 64
        cited_preview = "d" * 64
        report = {
            "source_month": "2024-01", "source_sha256": "b" * 64, "gold_sha256": cited,
            "preview_sha256": cited_preview,
            "daily": [{"date": "2024-01-01", "trip_count": 4, "distance_sum": 6,
                       "total_amount_sum": 50, "within_source_month": True}],
        }
        self.context.add_cookies([{"name": "datanexus_session", "value": "browser-fixture", "url": BASE}])
        self.page.route("**/api/portal/nyc-tlc/reporting", lambda route: route.fulfill(json=report))
        self.page.route("**/api/portal/nyc-tlc/metrics-assistant", lambda route: route.fulfill(json={
            "status": "answered", "answer": "Synthetic fixture answer",
            "citations": [{"source_id": "nyc_tlc_yellow_taxi.local_gold", "gold_sha256": cited,
                           "preview_sha256": cited_preview,
                           "start": "2024-01-01", "end": "2024-01-31", "fields": ["in_month_trip_count"]}],
        }))
        self.page.goto(BASE + "/metrics-assistant")
        self.page.get_by_label("Your question").fill("How many taxi trips were there?")
        self.page.get_by_role("button", name="Ask", exact=True).click()
        self.page.get_by_role("link", name="NYC Yellow Taxi Gold reporting").click()
        panel = self.page.get_by_role("article", name="Local NYC TLC Gold reporting")
        expect(panel.locator(".tlc-explorer")).to_be_visible()
        self.assertIn("gold=" + cited, self.page.url)
        self.assertIn("preview=" + cited_preview, self.page.url)

        report["preview_sha256"] = "e" * 64
        self.page.reload()
        expect(panel.get_by_role("status")).to_have_text(
            "The cited reporting snapshot is no longer active. Ask again using the active snapshot."
        )
        expect(panel.locator(".tlc-explorer")).to_have_count(0)
        expect(panel.get_by_role("link", name="Ask again using the active snapshot")).to_have_attribute(
            "href", "/metrics-assistant"
        )
        # Previously saved links can still check the Gold fingerprint.
        legacy = BASE + "/workspaces?domain=mobility&view=historical&gold=" + cited
        self.page.goto(legacy)
        expect(panel.locator(".tlc-explorer")).to_be_visible()
        report["gold_sha256"] = "c" * 64
        self.page.reload()
        expect(panel.get_by_role("status")).to_contain_text("The cited reporting snapshot is no longer active.")
        expect(panel.locator(".tlc-explorer")).to_have_count(0)

    def test_13_historical_workspace_keyboard_menu_and_reflow(self):
        self.page.set_viewport_size({"width": 320, "height": 800})
        self.page.route("**/api/portal/nyc-tlc/reporting", lambda route: route.fulfill(json={
            "source_month": "2024-01", "source_sha256": "b" * 64,
            "validated_source_rows": 2964624, "silver_rows": 2926996,
            "in_month_trip_count": 2926979, "outside_month_trip_count": 17,
            "quarantined_rows": 37628, "in_month_days": 31, "outside_month_days": 4,
            "daily": [{"date": "2024-01-01", "trip_count": 4, "distance_sum": 6,
                       "total_amount_sum": 50, "within_source_month": True}],
        }))
        page = self.open("historical")
        expect(page.get_by_role("heading", name="Historical daily analytics")).to_be_visible()
        for width in (320, 640):
            with self.subTest(width=width):
                page.set_viewport_size({"width": width, "height": 800})
                self.assertEqual(page.evaluate("document.documentElement.scrollWidth"), width)

        page.keyboard.press("Tab")
        skip = page.get_by_role("link", name="Skip to main content")
        expect(skip).to_be_focused()
        self.assertEqual(skip.evaluate("element => getComputedStyle(element).outlineStyle"), "solid")
        page.keyboard.press("Enter")
        expect(page.get_by_role("main")).to_be_focused()
        page.keyboard.press("Tab")
        trigger = page.get_by_role("button", name="Open menu")
        expect(trigger).to_be_focused()
        page.keyboard.press("Enter")
        menu = page.get_by_role("dialog", name="Navigation menu")
        close = menu.get_by_role("button", name="Close navigation menu")
        expect(close).to_be_focused()
        page.keyboard.press("Shift+Tab")
        expect(menu.get_by_role("link", name="Dubai Property UI")).to_be_focused()
        page.keyboard.press("Tab")
        expect(close).to_be_focused()
        page.keyboard.press("Escape")
        expect(menu).to_have_count(0)
        expect(trigger).to_be_focused()
        expect(trigger).to_have_attribute("aria-expanded", "false")

    def test_15_assistant_february_link_and_citation_keep_report_scope(self):
        february = {
            "source_month": "2024-02", "source_sha256": "a" * 64,
            "gold_sha256": "b" * 64, "preview_sha256": "c" * 64,
            "daily": [{"date": "2024-02-29", "trip_count": 7, "distance_sum": 8,
                       "total_amount_sum": 60, "within_source_month": True}],
        }
        cited = {
            "source_id": "nyc_tlc_yellow_taxi.local_gold", "source_month": "2024-02",
            "gold_sha256": february["gold_sha256"], "preview_sha256": february["preview_sha256"],
            "start": "2024-02-01", "end": "2024-02-29", "fields": ["in_month_trip_count"],
        }
        self.context.add_cookies([{"name": "datanexus_session", "value": "browser-fixture", "url": BASE}])
        # Keep the fixture session local while the workspace requests other evidence.
        self.page.route("**/api/portal/**", lambda route: route.fulfill(status=503, json={}))
        self.page.route("**/api/portal/nyc-tlc/reporting?month=2024-02",
                        lambda route: route.fulfill(json=february))
        self.page.route("**/api/portal/nyc-tlc/metrics-assistant?month=2024-02",
                        lambda route: route.fulfill(json={
                            "status": "answered", "answer": "Seven accepted pickups in February.",
                            "citations": [cited],
                        }))
        self.page.goto(BASE + "/workspaces?domain=mobility&view=historical&month=2024-02")
        self.page.get_by_role("link", name="Ask the Taxi Metrics Assistant").click()
        choice = self.page.get_by_role("navigation", name="Taxi assistant reporting month")
        expect(choice.get_by_role("link", name="February 2024")).to_have_attribute("aria-current", "page")
        question = "How many accepted taxi trips were there in February 2024?"
        with self.page.expect_request("**/api/portal/nyc-tlc/metrics-assistant?month=2024-02") as submitted:
            self.page.get_by_role("button", name=question, exact=True).click()
        self.assertEqual(submitted.value.post_data_json, {"question": question})
        link = self.page.get_by_role("link", name="NYC Yellow Taxi Gold reporting")
        expect(link).to_have_attribute("href", re.compile(r"month=2024-02"))
        link.click()
        expect(self.page.get_by_label("Taxi reporting month")).to_have_value("2024-02")
        expect(self.page.get_by_role("button", name="2024-02-29", exact=True)).to_be_visible()
        self.page.get_by_role("link", name="Ask the Taxi Metrics Assistant").click()
        choice.get_by_role("link", name="January 2024").click()
        expect(choice.get_by_role("link", name="January 2024")).to_have_attribute("aria-current", "page")
        expect(self.page.get_by_role("link", name="NYC Yellow Taxi Gold reporting")).to_have_count(0)

if __name__ == "__main__":
    unittest.main()

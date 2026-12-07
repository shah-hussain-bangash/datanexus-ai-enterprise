import unittest

from scripts.report_portal_resource_cost import GIB_BYTES, SCOPE, report


class PortalResourceCostTests(unittest.TestCase):
    def setUp(self):
        self.routes = {"/health": {"requests": 10, "failures": 0}}
        self.baseline = {
            "scope": SCOPE,
            "fixture_database_bytes": GIB_BYTES // 2,
            "cases": [{
                "workers": 4,
                "process_cpu_seconds": 18,
                "wall_seconds": 36,
                "routes": self.routes,
            }],
        }

    def test_resource_projection_and_optional_cost(self):
        result = report(self.baseline, workers=4, monthly_requests=2000)
        self.assertEqual(result["projected_process_cpu_hours_per_month"], 1)
        self.assertEqual(result["projected_active_wall_hours_per_month"], 2)
        self.assertEqual(result["single_fixture_copy_gib"], 0.5)
        self.assertIsNone(result["estimated_monthly_cost"])

        priced = report(self.baseline, workers=4, monthly_requests=2000,
                        currency="USD", cpu_hour_rate="0.25", gib_month_rate="0.10")
        self.assertEqual(priced["estimated_monthly_cost"]["total"], "0.30000000")

    def test_rejects_failed_runs_and_partial_or_invalid_rates(self):
        for settings in ({"currency": "USD"}, {"currency": "USD", "cpu_hour_rate": "-1", "gib_month_rate": "1"}):
            with self.subTest(settings=settings), self.assertRaises(ValueError):
                report(self.baseline, workers=4, monthly_requests=2000, **settings)
        self.routes["/health"]["failures"] = 1
        with self.assertRaisesRegex(ValueError, "zero failures"):
            report(self.baseline, workers=4, monthly_requests=2000)

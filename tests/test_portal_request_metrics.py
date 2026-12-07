from importlib import util
import os
from pathlib import Path
import secrets
import sys
from concurrent.futures import ThreadPoolExecutor
from tempfile import TemporaryDirectory
from time import sleep
import unittest
from unittest.mock import patch

from scripts.check_portal_request_alerts import evaluate


@unittest.skipUnless(all(util.find_spec(name) for name in ("fastapi", "httpx", "jwt")), "requires FastAPI and httpx")
class PortalRequestMetricsTests(unittest.TestCase):
    def test_admin_snapshot_uses_route_templates_and_excludes_scrapes(self):
        from fastapi import Response
        from fastapi.testclient import TestClient

        api = Path(__file__).resolve().parents[1] / "apps" / "api"
        with patch.object(sys, "path", [str(api), *sys.path]):
            spec = util.spec_from_file_location("request_metrics_test_main", api / "main.py")
            portal = util.module_from_spec(spec)
            spec.loader.exec_module(portal)
            from auth import hash_password, require_user
            from request_metrics import METRICS_PATH

        @portal.app.get("/test-failure")
        def failure():
            raise RuntimeError("failure fixture")

        @portal.app.get("/fixture/items/{request_id}")
        def item(request_id: str):
            return {"item": request_id}

        fault_enabled = False

        @portal.app.get("/fixture/incident")
        def incident():
            if fault_enabled:
                sleep(0.3)
                return Response(status_code=503)
            return {"status": "ok"}

        username = f"operator_{secrets.token_hex(8)}"
        password = secrets.token_hex(24)
        with TemporaryDirectory() as temp, patch.dict(os.environ, {
            "DATANEXUS_AUDIT_REQUIRED": "false",
            "DATANEXUS_OIDC_ISSUER": "",
            "DATANEXUS_SESSION_DB": str(Path(temp) / "sessions.sqlite3"),
            "DATANEXUS_ADMIN_TENANT": "operations",
            "DATANEXUS_ADMIN_USERNAME": username,
            "DATANEXUS_ADMIN_PASSWORD_HASH": hash_password(password),
            "DATANEXUS_SESSION_SECRET": secrets.token_hex(48),
        }), TestClient(
            portal.app, raise_server_exceptions=False
        ) as client:
            self.assertEqual(client.get(METRICS_PATH).status_code, 401)
            with ThreadPoolExecutor(max_workers=4) as pool:
                health = list(pool.map(client.get, ["/health?value=private-query"] * 16))
            self.assertTrue(all(response.status_code == 200 for response in health))
            self.assertEqual(client.get("/private-unmatched-path").status_code, 404)
            self.assertEqual(client.get("/fixture/items/private-request-id").status_code, 200)
            self.assertEqual(client.get("/test-failure").status_code, 500)
            user = {"username": "viewer_identity", "tenant_id": "operations", "role": "viewer"}
            with patch.dict(portal.app.dependency_overrides, {require_user: lambda: user}):
                self.assertEqual(client.get(METRICS_PATH).status_code, 403)
                user.update(role="admin", tenant_id="other")
                self.assertEqual(client.get(METRICS_PATH).status_code, 403)
            login = client.post("/auth/login", json={"username": username, "password": password})
            self.assertEqual(login.status_code, 200)
            token = login.json()["access_token"]
            headers = {"Authorization": f"Bearer {token}"}
            response = client.get(METRICS_PATH, headers=headers)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.headers["cache-control"], "no-store")
            for value in ("private-query", "private-unmatched-path", "private-request-id",
                          "viewer_identity", username, token):
                self.assertNotIn(value, response.text)
            routes = response.json()["routes"]
            self.assertEqual(routes["/health"]["status_classes"], {"2xx": 16})
            self.assertEqual(routes["__unmatched__"]["status_classes"], {"4xx": 1})
            self.assertEqual(routes["/test-failure"]["status_classes"], {"5xx": 1})
            self.assertEqual(routes["/fixture/items/{request_id}"]["requests"], 1)
            self.assertNotIn(METRICS_PATH, routes)
            for route in routes.values():
                self.assertEqual(sum(route["latency_bucket_counts"]), route["requests"])
            later = client.get(METRICS_PATH, headers=headers).json()
            self.assertEqual(later["routes"], routes)
            self.assertEqual(later["process_instance_id"], response.json()["process_instance_id"])
            self.assertEqual(later["snapshot_sequence"], response.json()["snapshot_sequence"] + 1)

            thresholds = {"min_requests": 4, "error_percent": 25, "slow_percent": 25,
                          "slow_over_ms": 250}
            fixture_path = "/fixture/incident"
            with ThreadPoolExecutor(max_workers=4) as pool:
                healthy = list(pool.map(client.get, [fixture_path] * 4))
                self.assertEqual([result.status_code for result in healthy], [200] * 4)
                healthy_snapshot = client.get(METRICS_PATH, headers=headers).json()
                self.assertEqual(evaluate(later, healthy_snapshot, **thresholds)["status"], "no_alert")

                fault_enabled = True
                failed = list(pool.map(client.get, [fixture_path] * 4))
                self.assertEqual([result.status_code for result in failed], [503] * 4)
                fault_snapshot = client.get(METRICS_PATH, headers=headers).json()

            result = evaluate(healthy_snapshot, fault_snapshot, **thresholds)
            self.assertEqual(result["status"], "alert")
            self.assertEqual(result["routes"][fixture_path], {
                "status": "alert", "requests": 4, "http_5xx": 4, "slow_requests": 4,
                "alerts": ["http_5xx_rate", "slow_request_rate"],
            })

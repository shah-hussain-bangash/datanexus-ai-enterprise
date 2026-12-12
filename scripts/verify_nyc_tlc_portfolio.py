"""Reconcile the January taxi reporting API with the Unified Power BI export."""
import argparse
from hashlib import sha256
import json
from math import isclose
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

from scripts.benchmark_portal_reads import TENANT, fixture_client

REPORT = "/api/v1/nyc-tlc/reporting"
ASSISTANT = "/api/v1/nyc-tlc/metrics-assistant"


def verify_assistant(client, report):
    supported = client.post(ASSISTANT, json={"question": "How many taxi trips were there?"})
    supported.raise_for_status()
    answer = supported.json()
    if (
        answer.get("status") != "answered"
        or answer.get("routing") != "exact_question"
        or answer.get("value") != {"trips": report["in_month_trip_count"]}
        or len(answer.get("citations", [])) != 1
        or answer["citations"][0].get("gold_sha256") != report["gold_sha256"]
        or answer["citations"][0].get("reporting_endpoint") != REPORT
    ):
        raise ValueError("Assistant total or citation disagrees with the authenticated report")

    unsupported = client.post(ASSISTANT, json={"question": "How much profit did the taxi operator earn?"})
    unsupported.raise_for_status()
    abstention = unsupported.json()
    if abstention.get("status") != "unsupported" or abstention.get("citations") != [] or "value" in abstention:
        raise ValueError("Assistant did not abstain on a profit question")
    return {"trip_total": answer["value"]["trips"], "routing": answer["routing"], "profit_question": "unsupported"}


def verify(data_root, powerbi_file):
    with TemporaryDirectory(prefix="datanexus-taxi-api-") as temp:
        settings = {"DATANEXUS_DATA_ROOT": str(data_root), "DATANEXUS_METRICS_MODEL": ""}
        with fixture_client(Path(temp)) as client, patch.dict(os.environ, settings):
            if client.get(REPORT, headers={"Authorization": ""}).status_code != 401:
                raise ValueError("Anonymous reporting request was not rejected")
            portal = sys.modules["main"]
            require_user = sys.modules["auth"].require_user
            for role, tenant in (("viewer", TENANT), ("admin", "another-tenant")):
                claims = {"username": "fixture", "role": role, "tenant_id": tenant}
                with patch.dict(portal.app.dependency_overrides, {require_user: lambda: claims}):
                    if client.get(REPORT).status_code != 403:
                        raise ValueError("Reporting scope was not enforced")
            response = client.get(REPORT)
            response.raise_for_status()
            report = response.json()
            assistant = verify_assistant(client, report)
    if report["tenant_id"] != TENANT:
        raise ValueError("The report was served from an unexpected tenant scope")
    powerbi_bytes = powerbi_file.read_bytes()
    pbi = json.loads(powerbi_bytes)
    taxi = [row for row in pbi["daily"] if row["DatasetID"] == "taxi"]
    jan = {row["date"]: row for row in report["daily"] if row["within_source_month"]}
    dates = {row["Date"] for row in taxi}
    if len(dates) != len(taxi) or not jan.keys() <= dates:
        raise ValueError("The export omitted or duplicated January pickup dates")
    for row in taxi:
        date = row["Date"]
        expected = jan.get(date, {"trip_count": 0, "total_amount_sum": 0, "distance_sum": 0})
        if (not date.startswith(report["source_month"] + "-")
                or row["Region"] != "New York City"
                or row["Activity"] != expected["trip_count"]
                or row["Good"] != expected["trip_count"] or row["Bad"] < 0
                or not isclose(row["ValueTotal"], expected["total_amount_sum"], rel_tol=0, abs_tol=0.005)
                or not isclose(row["Secondary"], expected["distance_sum"], rel_tol=0, abs_tol=0.005)):
            raise ValueError(f"The Power BI export disagrees with the API for {date}")
    count = sum(row["Activity"] for row in taxi)
    if count != report["in_month_trip_count"] or (
        count + report["outside_month_trip_count"] != report["silver_rows"]
        or report["silver_rows"] + report["quarantined_rows"] != report["validated_source_rows"]
    ):
        raise ValueError("Source, Silver, reporting, and Power BI trip counts do not reconcile")
    return {
        "source_month": report["source_month"],
        "source_sha256": report["source_sha256"],
        "report_schema_version": report["schema_version"],
        "gold_sha256": report["gold_sha256"],
        "silver_sha256": report["silver_sha256"],
        "powerbi_sha256": sha256(powerbi_bytes).hexdigest(),
        "source_rows": report["validated_source_rows"],
        "silver_rows": report["silver_rows"],
        "quarantined_rows": report["quarantined_rows"],
        "outside_month_accepted_rows": report["outside_month_trip_count"],
        "reported_trips": count,
        "reporting_days": report["in_month_days"],
        "source_trip_total_usd": round(sum(row["ValueTotal"] for row in taxi), 2),
        "reported_distance_miles": round(sum(row["Secondary"] for row in taxi), 2),
        "quality_denominator": sum(row["Good"] + row["Bad"] for row in taxi),
        "quality_percentage": round(100 * count / sum(row["Good"] + row["Bad"] for row in taxi), 4),
        "authorization_checks": {"anonymous": 401, "viewer": 403, "other_tenant": 403, "operator": 200},
        "deterministic_assistant": assistant,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-root", type=Path, default=Path("data/dev"))
    parser.add_argument("--powerbi-file", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(verify(args.data_root.resolve(), args.powerbi_file), indent=2))


if __name__ == "__main__":
    main()

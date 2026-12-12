"""Protected local NYC TLC reporting preview.

Reads bounded derived JSON only, never individual trips. Fail closed on missing
or inconsistent local evidence. Not a production tenant-isolated data service.
"""
import hashlib
import json
import math
import re
from pathlib import Path

DEFAULT_REPORTING_MONTH = "2024-01"
REPORTING_MONTHS = frozenset({DEFAULT_REPORTING_MONTH, "2024-02"})
MAX_PREVIEW_BYTES = 250000
MAX_MANIFEST_BYTES = 65536
REPORTING_VALUE_FIELDS = ("distance_sum", "total_amount_sum")

def _sha(path):
    h=hashlib.sha256()
    with path.open("rb") as stream:
        for part in iter(lambda:stream.read(1048576),b""):
            h.update(part)
    return h.hexdigest()

def read_preview(data_root, requested_month=DEFAULT_REPORTING_MONTH):
    if requested_month not in REPORTING_MONTHS:
        raise ValueError("Unsupported local reporting month")
    folder = Path(data_root).resolve() / "nyc_tlc" / f"silver_gold_{requested_month.replace('-', '_')}"
    file=folder/"reporting_preview.json"
    transform=folder/"transform_manifest.json"
    gold=folder/"gold_daily_trips.parquet"
    silver=folder/"silver_trips.parquet"
    for path in (file,transform,gold,silver):
        if not path.is_file() or path.is_symlink():
            raise FileNotFoundError("Local reporting snapshot unavailable")
    with file.open("rb") as stream:
        raw_preview = stream.read(MAX_PREVIEW_BYTES + 1)
    with transform.open("rb") as stream:
        raw_manifest = stream.read(MAX_MANIFEST_BYTES + 1)
    if len(raw_preview) > MAX_PREVIEW_BYTES or len(raw_manifest) > MAX_MANIFEST_BYTES:
        raise ValueError("Reporting snapshot size exceeds local safety limit")
    content=json.loads(raw_preview.decode("utf-8"))
    manifest=json.loads(raw_manifest.decode("utf-8"))
    if not isinstance(content,dict) or not isinstance(manifest,dict):
        raise ValueError("Malformed local reporting metadata")
    if content.get("stage")!="local_historical_reporting_preview" or manifest.get("stage")!="local_unapproved_silver_gold":
        raise ValueError("Unapproved reporting source state")
    if content.get("schema_version",1)!=1 or manifest.get("schema_version",1)!=1:
        raise ValueError("Unsupported local reporting schema version")
    if content.get("source_month")!=requested_month or manifest.get("period")!=requested_month:
        raise ValueError("Reporting period mismatch")
    if content.get("source_sha256")!=manifest.get("source_sha256") or content.get("silver_rows")!=manifest.get("silver_rows"):
        raise ValueError("Reporting source mismatch")
    if content.get("transform_manifest_sha256") != hashlib.sha256(raw_manifest).hexdigest():
        raise ValueError("Reporting source file modified after export")
    for name,path in (("gold_sha256",gold),("silver_sha256",silver)):
        if content.get(name)!=_sha(path):
            raise ValueError("Reporting source file modified after export")
    daily=content.get("daily")
    if not isinstance(daily,list) or len(daily)>400:
        raise ValueError("Invalid daily aggregates")
    if any(not isinstance(row,dict) or not re.fullmatch(r"20\d{2}-\d{2}-\d{2}",str(row.get("date","")))
           or type(row.get("trip_count"))!=int or row["trip_count"]<0 for row in daily):
        raise ValueError("Invalid reporting row")
    if "daily_trip_counts" in manifest:
        counts = {row["date"]: row["trip_count"] for row in daily}
        if len(counts) != len(daily) or counts != manifest["daily_trip_counts"]:
            raise ValueError("Reporting daily trip counts do not match the transform")
    daily_reporting_values_verified = "daily_reporting_values" in manifest
    if daily_reporting_values_verified:
        if any(row.get("within_source_month") is not row["date"].startswith(requested_month + "-") for row in daily):
            raise ValueError("Reporting date scope does not match the source month")
        fields = REPORTING_VALUE_FIELDS
        if any(type(value) not in (int, float) or (type(value) is float and not math.isfinite(value))
               for row in daily for value in (row.get(field) for field in fields)):
            raise ValueError("Invalid daily reporting values")
        values = {row["date"]: {field: row[field] for field in fields} for row in daily}
        if len(values) != len(daily) or values != manifest["daily_reporting_values"]:
            raise ValueError("Preview daily reporting values do not match the transform")
    if sum(x["trip_count"] for x in daily)!=content.get("silver_rows"):
        raise ValueError("Reporting total mismatch")
    return {
        **content,
        "preview_sha256": hashlib.sha256(raw_preview).hexdigest(),
        "daily_reporting_values_verified": daily_reporting_values_verified,
    }

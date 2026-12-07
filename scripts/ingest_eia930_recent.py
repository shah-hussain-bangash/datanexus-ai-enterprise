"""Import the last 24 reported PJM demand hours from an official BALANCE file."""

import argparse
import csv
from datetime import datetime, timedelta, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import re
from tempfile import NamedTemporaryFile


BASE_URL = "https://www.eia.gov/electricity/gridmonitor/sixMonthFiles/"
FILE_PATTERN = r"EIA930_BALANCE_20[0-9]{2}_(?:Jan_Jun|Jul_Dec)\.csv"
ROOT = Path("data/dev/eia_energy_recent")
HOURS = 24
MAX_FILE_BYTES = 65_000_000
MAX_AGE = timedelta(days=7)
REQUIRED = {"Balancing Authority", "UTC Time at End of Hour", "Demand (MW)"}


def records_digest(records):
    raw = json.dumps(records, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    return hashlib.sha256(raw).hexdigest()


def check(records, imported):
    if len(records) != HOURS:
        raise ValueError("The CSV must supply 24 consecutive reported PJM hours")
    stamps = []
    for row in records:
        if row["respondent"] != "PJM":
            raise ValueError("Unexpected EIA balancing authority")
        stamp = datetime.fromisoformat(row["hour_ending_utc"])
        if stamp.utcoffset() != timedelta(0) or stamp.minute or stamp.second or stamp.microsecond:
            raise ValueError("Unexpected EIA UTC hour-ending timestamp")
        value = row["demand_mw"]
        if type(value) not in (int, float) or not math.isfinite(value) or not 0 <= value <= 1_000_000:
            raise ValueError("Invalid reported PJM demand")
        stamps.append(stamp)
    if any(right - left != timedelta(hours=1) for left, right in zip(stamps, stamps[1:])):
        raise ValueError("The latest reported PJM day contains missing or duplicate hours")
    if not timedelta(0) <= imported - stamps[-1] <= MAX_AGE:
        raise ValueError("Latest reported PJM hour is stale or future-dated")


def read_rows(stream, imported):
    reader = csv.DictReader(stream)
    if not REQUIRED <= set(reader.fieldnames or ()):
        raise ValueError("Unexpected EIA-930 BALANCE CSV header")
    reported = {}
    for row in reader:
        if None in row:
            raise ValueError("Malformed EIA-930 CSV row")
        raw = row["Demand (MW)"]
        if row["Balancing Authority"] != "PJM" or not raw or raw.strip().upper() in ("", "NA", "N/A", "NULL", "-"):
            continue
        stamp = datetime.strptime(row["UTC Time at End of Hour"].strip(), "%m/%d/%Y %I:%M:%S %p")
        stamp = stamp.replace(tzinfo=timezone.utc)
        if stamp in reported:
            raise ValueError("Duplicate reported PJM hour")
        reported[stamp] = float(raw.replace(",", ""))
    records = [
        {"respondent": "PJM", "hour_ending_utc": stamp.isoformat(), "demand_mw": reported[stamp]}
        for stamp in sorted(reported)[-HOURS:]
    ]
    check(records, imported)
    return records


def import_csv(path, folder=ROOT):
    path = Path(path)
    if (not re.fullmatch(FILE_PATTERN, path.name) or path.is_symlink()
            or not path.is_file() or path.stat().st_size > MAX_FILE_BYTES):
        raise ValueError("Select an official EIA-930 BALANCE CSV no larger than 65 MB")
    imported = datetime.now(timezone.utc)
    with path.open("rb") as source:
        source_sha = hashlib.file_digest(source, "sha256").hexdigest()
    with path.open(encoding="utf-8-sig", newline="") as source:
        records = read_rows(source, imported)
    result = {
        "source_url": BASE_URL + path.name, "input_filename": path.name, "input_sha256": source_sha,
        "imported_at_utc": imported.isoformat(), "records_sha256": records_digest(records),
        "records": records, "continuous": False,
    }
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    output = folder / ("pjm-recent-" + imported.strftime("%Y%m%dT%H%M%S%fZ") + ".json")
    staged = None
    try:
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=folder, prefix=".pjm-", delete=False) as stream:
            staged = Path(stream.name)
            json.dump(result, stream, allow_nan=False)
            stream.flush()
            os.fsync(stream.fileno())
        os.link(staged, output)
    finally:
        if staged is not None:
            staged.unlink(missing_ok=True)
    return result


def load(folder=ROOT):
    snapshots = map(load_snapshot, Path(folder).glob("pjm-recent-*.json"))
    return max(snapshots, key=lambda item: (datetime.fromisoformat(item["records"][-1]["hour_ending_utc"]),
                                           datetime.fromisoformat(item["imported_at_utc"])), default=None)


def load_snapshot(path):
    if path.is_symlink() or path.stat().st_size > 20_000:
        raise ValueError("Unsafe EIA-930 snapshot file")
    snapshot = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(snapshot, dict):
        raise ValueError("Unexpected EIA-930 snapshot provenance")
    filename, source_digest = snapshot.get("input_filename"), snapshot.get("input_sha256")
    if (not isinstance(filename, str) or not re.fullmatch(FILE_PATTERN, filename)
            or snapshot.get("source_url") != BASE_URL + filename or not isinstance(source_digest, str)
            or not re.fullmatch("[0-9a-f]{64}", source_digest) or snapshot.get("continuous") is not False
            or not isinstance(snapshot.get("imported_at_utc"), str)):
        raise ValueError("Unexpected EIA-930 snapshot provenance")
    imported = datetime.fromisoformat(snapshot["imported_at_utc"])
    records = snapshot.get("records")
    if not isinstance(records, list) or records_digest(records) != snapshot.get("records_sha256"):
        raise ValueError("EIA-930 record checksum does not match")
    check(records, imported)
    return snapshot


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, default=ROOT)
    args = parser.parse_args()
    try:
        snapshot = import_csv(args.csv, args.output_dir)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"EIA snapshot rejected: {exc}\n")
    print(json.dumps({"rows": len(snapshot["records"]), "latest": snapshot["records"][-1]}, indent=2))


if __name__ == "__main__":
    main()

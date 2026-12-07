"""Build the offline Power BI project ZIP with the built-in fictional data."""

import argparse
import json
from pathlib import Path
from tempfile import NamedTemporaryFile
from zipfile import ZipFile, ZipInfo

from PowerBI_GitHub_Sync import NAME, is_project_file, prepare
from Update_DataNexus_Unified import build


def build_demo(output):
    source = Path(__file__).resolve().parent
    files = {name: text for name, text in prepare(source).items() if is_project_file(name)}
    entry = "DataNexus_Synthetic_Standalone.pbip"
    files[entry] = files.pop(f"{NAME}.pbip")

    snapshot = build(source, synthetic_demo=True)
    del snapshot["generated_utc"]
    literal = json.dumps(snapshot, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    literal = literal.replace('"', '""')
    definition = f"{NAME}.SemanticModel/definition"
    files[f"{definition}/expressions.tmdl"] = (
        f'expression SyntheticSnapshot = Json.Document(Text.ToBinary("{literal}"))\n'
    )
    model = f"{definition}/model.tmdl"
    model_lines = files[model].splitlines()
    local_refs = {"ref expression DataNexusRoot", "ref expression PowerBIDataRoot"}
    if {line.strip() for line in model_lines if line.strip().startswith("ref expression ")} != local_refs:
        raise ValueError("The Unified model expressions changed. Review the standalone conversion.")
    files[model] = "\n".join(line for line in model_lines if line.strip() not in local_refs)
    files[model] = files[model].rstrip() + "\n\nref expression SyntheticSnapshot\n"

    local_snapshot_query = (
        'Snapshot = Json.Document(File.Contents(PowerBIDataRoot & "\\DataNexus_Unified_Data.json")),'
    )
    for table in ("Daily", "Datasets"):
        name = f"{definition}/tables/{table}.tmdl"
        if files[name].count(local_snapshot_query) != 1:
            raise ValueError(f"The Unified {table} import changed. Review the standalone conversion.")
        files[name] = files[name].replace(local_snapshot_query, "Snapshot = SyntheticSnapshot,", 1)

    for name, text in files.items():
        if name.endswith(".tmdl") and any(
            reference in text for reference in ("File.Contents", "PowerBIDataRoot", "DataNexusRoot")
        ):
            raise ValueError(f"Standalone model still refers to a local source in {name}")

    taxi_trips = sum(row["Activity"] for row in snapshot["daily"] if row["DatasetID"] == "taxi")
    files["START_HERE.txt"] = (
        "DataNexus AI Enterprise | Standalone Power BI Desktop demo\n\n"
        "1. Extract the ZIP to a short writable folder.\n"
        f"2. Open {entry} in Power BI Desktop.\n"
        "3. Choose Home > Refresh if prompted and apply any pending changes.\n"
        f"4. Clear any date or region filters. Taxi should show {taxi_trips} sample trips.\n\n"
        "Use the dataset selector on the report page to switch between the fictional datasets.\n"
        "The data is embedded. There is no separate data file, folder setting or sign-in.\n"
    )

    output.parent.mkdir(parents=True, exist_ok=True)
    stream = NamedTemporaryFile(dir=output.parent, prefix=".standalone-demo-", delete=False)
    staging = Path(stream.name)
    try:
        with stream, ZipFile(stream, "w") as archive:
            for name, text in sorted(files.items()):
                member = ZipInfo(f"DataNexus_PowerBI_Standalone_Demo/{name}")
                member.create_system = 3
                member.external_attr = 0o644 << 16
                archive.writestr(member, text.encode("utf-8"))
        staging.replace(output)
    finally:
        staging.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path, help="Destination ZIP file.")
    args = parser.parse_args()
    build_demo(args.output)
    print(f"Wrote {args.output}")


if __name__ == "__main__":
    main()

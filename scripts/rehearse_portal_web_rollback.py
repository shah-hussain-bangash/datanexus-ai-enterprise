"""Verify Portal API rollback through the persistent Next.js web entry point."""

import argparse
from contextlib import closing, contextmanager
from hashlib import sha256
from http.cookiejar import CookieJar
from ipaddress import IPv4Network
import json
import os
from pathlib import Path
import socket
import sqlite3
import subprocess
from tempfile import TemporaryDirectory
from time import monotonic, sleep
from urllib.error import HTTPError, URLError
from urllib.request import HTTPCookieProcessor, ProxyHandler, Request, build_opener
from uuid import uuid4

from scripts.rehearse_portal_config_rollback import (
    TENANT, USERNAME, docker, fixture_credentials, local_image_id,
)


@contextmanager
def bridge_network(subnet):
    name = f"datanexus-web-rollback-{uuid4().hex}"
    subnet_option = [f"--subnet={subnet}"] if subnet else []
    docker("network", "create", "--driver=bridge", "--label", "org.datanexus.rehearsal=portal-web-rollback",
           *subnet_option, name)
    try:
        yield name
    finally:
        docker("network", "rm", name)


@contextmanager
def running_container(image, network, settings, *options):
    container = docker(
        "create", "--pull=never", "--network", network,
        "--label", "org.datanexus.rehearsal=portal-web-rollback",
        *("--env=" + key for key in settings), *options,
        image, env={**os.environ, **settings},
    )
    try:
        docker("start", container)
        yield container
    finally:
        docker("rm", "--force", container)


def seed_events(directory):
    directory.mkdir()
    with closing(sqlite3.connect(directory / "aviation.sqlite3")) as connection:
        connection.execute("""CREATE TABLE events (
            event_id TEXT PRIMARY KEY, source_time TEXT, tenant_id TEXT,
            icao24 TEXT, latitude REAL, longitude REAL, raw_json TEXT
        )""")
        connection.executemany("INSERT INTO events VALUES (?, ?, ?, ?, ?, ?, ?)", [
            ("local", "2026-01-01T00:00:00Z", TENANT, "demo", 1.0, 1.0, "{}"),
            ("outside", "2026-01-01T00:00:00Z", "other", "other", 1.0, 1.0, "{}"),
        ])
        connection.commit()


def copy_database(source, destination):
    destination.parent.mkdir(exist_ok=True)
    with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as original:
        with closing(sqlite3.connect(destination)) as copied:
            original.backup(copied)
            if copied.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                raise RuntimeError("The copied event database failed its integrity check")


def api_container(image, network, settings, directory):
    return running_container(
        image, network, settings, "--network-alias=api", "--mount",
        f"type=bind,source={directory},target=/rollback-data,readonly",
    )


def loopback_origin():
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    return port, f"http://127.0.0.1:{port}"


def fetch(opener, origin, path, payload=None):
    headers = {}
    body = None
    if payload is not None:
        headers = {"Content-Type": "application/json", "Origin": origin}
        body = json.dumps(payload).encode("utf-8")
    try:
        response = opener.open(Request(origin + path, data=body, headers=headers), timeout=15)
    except HTTPError as exc:
        response = exc
    with response:
        status = response.status
        return status, json.load(response) if status in (200, 401, 404) else None


def wait_for(opener, origin, path, wanted, payload=None):
    deadline = monotonic() + 60
    while monotonic() < deadline:
        try:
            status, body = fetch(opener, origin, path, payload)
            if status == wanted:
                return body
            if status not in (502, 503, 504):
                raise RuntimeError(f"{path} returned HTTP {status}, expected {wanted}")
        except (URLError, TimeoutError, ConnectionError):
            pass
        sleep(0.3)
    raise RuntimeError(f"{path} did not become available")


def web_probe(opener, origin, *, configured):
    identity = wait_for(opener, origin, "/api/auth/me", 200)
    if identity != {"username": USERNAME, "tenant_id": TENANT, "role": "admin"}:
        raise RuntimeError("The web session returned an unexpected identity")
    overview = wait_for(opener, origin, "/api/portal/overview", 200)
    events = overview["events"]
    expected_total = 1 if configured else 0
    if events["configured"] is not configured or events["total_events"] != expected_total:
        raise RuntimeError("The overview did not match the expected data state")
    if overview["workspace"]["tenant_id"] != TENANT:
        raise RuntimeError("The overview returned an unexpected tenant")
    result = {"identity_status": 200, "overview_status": 200,
              "events_configured": configured, "tenant_events": expected_total}
    if configured:
        events = wait_for(opener, origin, "/api/portal/events", 200)["events"]
        if [(row["event_id"], row["tenant_id"]) for row in events] != [("local", TENANT)]:
            raise RuntimeError("The event list did not match the tenant fixture")
        result["tenant_event_verified"] = True
    return result


def rehearse(web_image, api_image, *, subnet=None):
    web_image, api_image = map(local_image_id, (web_image, api_image))
    password, credentials = fixture_credentials(api_image)
    good = {**credentials, "DATANEXUS_SQLITE_PATH": "/rollback-data/aviation.sqlite3"}
    candidate = {**good, "DATANEXUS_SQLITE_PATH": "/rollback-data/missing.sqlite3"}
    cookies = CookieJar()
    opener = build_opener(ProxyHandler({}), HTTPCookieProcessor(cookies))
    port, origin = loopback_origin()
    web_env = {"API_INTERNAL_URL": "http://api:8000", "DATANEXUS_PUBLIC_ORIGIN": origin}

    with TemporaryDirectory(prefix="datanexus-web-rollback-") as directory, bridge_network(subnet) as network:
        root = Path(directory)
        live = root / "live"
        restored_data = root / "restored"
        database = "aviation.sqlite3"
        backup = root / "backup" / database
        seed_events(live)
        copy_database(live / database, backup)
        backup_checksum = sha256(backup.read_bytes()).digest()
        with running_container(web_image, network, web_env, "--publish", f"127.0.0.1:{port}:3000"):
            with api_container(api_image, network, good, live) as api:
                if docker("port", api):
                    raise RuntimeError("The API should have no host port bindings")
                wait_for(opener, origin, "/api/auth/me", 401)
                login = wait_for(opener, origin, "/api/auth/login", 200,
                                 {"username": USERNAME, "password": password})
                if login != {"ok": True}:
                    raise RuntimeError("Unexpected web sign-in response")
                original_session = next((cookie.value for cookie in cookies
                                         if cookie.name == "datanexus_session"), None)
                if not original_session:
                    raise RuntimeError("The web portal did not issue a session cookie")
                baseline = web_probe(opener, origin, configured=True)

            with api_container(api_image, network, candidate, live):
                rejected = web_probe(opener, origin, configured=False)
                started = monotonic()

            copy_database(backup, restored_data / database)
            with api_container(api_image, network, good, restored_data):
                restored = web_probe(opener, origin, configured=True)
                elapsed = monotonic() - started
                current_session = next((cookie.value for cookie in cookies
                                        if cookie.name == "datanexus_session"), None)
                if current_session != original_session:
                    raise RuntimeError("The session cookie changed during rollback")
            if sha256(backup.read_bytes()).digest() != backup_checksum:
                raise RuntimeError("The recovery drill changed the source backup")

    return {
        "scope": "local_docker_nextjs_entry_point",
        "status": "rollback_verified",
        "web_image_id": web_image,
        "api_image_id": api_image,
        "baseline": baseline,
        "rejected_candidate": rejected,
        "restored": restored,
        "session_reused_after_rollback": True,
        "backup_restored_to_separate_directory": True,
        "restored_database_integrity_verified": True,
        "seconds_from_rejection_to_verified_recovery": round(elapsed, 3),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--web-image-id", required=True)
    parser.add_argument("--api-image-id", required=True)
    parser.add_argument("--subnet", type=IPv4Network, help="Unused private Docker subnet if the default pools are full.")
    args = parser.parse_args()
    try:
        result = rehearse(args.web_image_id, args.api_image_id, subnet=args.subnet)
    except subprocess.CalledProcessError as exc:
        parser.exit(1, f"Docker {exc.cmd[1]} failed (exit {exc.returncode}).\n")
    except (OSError, RuntimeError, ValueError, KeyError, sqlite3.Error, subprocess.TimeoutExpired) as exc:
        parser.exit(1, f"Web rollback rehearsal failed: {exc}\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()

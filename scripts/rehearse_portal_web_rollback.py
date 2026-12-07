"""Verify Portal API rollback through the persistent Next.js web entry point."""

import argparse
from contextlib import ExitStack, closing, contextmanager
from copy import copy
from hashlib import sha256
from http.cookiejar import CookieJar
from ipaddress import IPv4Network
import json
import os
from pathlib import Path
from shutil import copyfile
import socket
import sqlite3
import ssl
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
                raise RuntimeError("The copied SQLite database failed its integrity check")


def api_container(image, network, settings, directory, sessions):
    return running_container(
        image, network, settings, "--network-alias=api", "--mount",
        f"type=bind,source={directory},target=/rollback-data,readonly",
        "--mount", f"type=bind,source={sessions},target=/rollback-sessions",
    )


def loopback_origin(*, tls):
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    scheme = "https" if tls else "http"
    return port, f"{scheme}://127.0.0.1:{port}"


def tls_proxy_container(image, network, directory, port, certificate, private_key):
    directory.mkdir()
    copyfile(certificate, directory / "localhost.crt")
    copyfile(private_key, directory / "localhost.key")
    (directory / "default.conf").write_text("""
server {
    listen 8443 ssl;
    ssl_certificate /etc/nginx/conf.d/localhost.crt;
    ssl_certificate_key /etc/nginx/conf.d/localhost.key;
    location / {
        proxy_pass http://portal-web:3000;
        proxy_set_header Host $http_host;
        proxy_set_header X-Forwarded-Proto https;
    }
}
""", encoding="utf-8")
    return running_container(
        image, network, {}, "--publish", f"127.0.0.1:{port}:8443",
        "--mount", f"type=bind,source={directory},target=/etc/nginx/conf.d,readonly",
    )


def session_cookie(cookies):
    return next((cookie for cookie in cookies if cookie.name == "datanexus_session"), None)


def verify_revocation(opener, origin, cookies, revoked_cookie):
    cookies.set_cookie(copy(revoked_cookie))
    denied = wait_for(opener, origin, "/api/auth/me", 401)
    if denied != {"detail": "Session ended"}:
        raise RuntimeError("The replacement API did not retain the session revocation")
    wait_for(opener, origin, "/api/portal/events", 401)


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


def web_sign_in(opener, origin, cookies, password):
    login = wait_for(opener, origin, "/api/auth/login", 200,
                     {"username": USERNAME, "password": password})
    if login != {"ok": True}:
        raise RuntimeError("Unexpected web sign-in response")
    session = session_cookie(cookies)
    if session is None or not session.value:
        raise RuntimeError("The web Portal did not issue a session cookie")
    return session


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


def rehearse(web_image, api_image, *, subnet=None, tls_proxy_image=None,
             tls_certificate=None, tls_key=None):
    web_image, api_image = map(local_image_id, (web_image, api_image))
    tls = tls_proxy_image is not None
    if any(value is not None for value in (tls_proxy_image, tls_certificate, tls_key)) and not all(
        value is not None for value in (tls_proxy_image, tls_certificate, tls_key)
    ):
        raise ValueError("Supply the TLS proxy image, certificate and private key together")
    if tls:
        tls_proxy_image = local_image_id(tls_proxy_image)
    password, credentials = fixture_credentials(api_image)
    good = {
        **credentials,
        "DATANEXUS_SQLITE_PATH": "/rollback-data/aviation.sqlite3",
        "DATANEXUS_SESSION_DB": "/rollback-sessions/sessions.sqlite3",
    }
    candidate = {**good, "DATANEXUS_SQLITE_PATH": "/rollback-data/missing.sqlite3"}
    cookies = CookieJar()
    handlers = [ProxyHandler({}), HTTPCookieProcessor(cookies)]
    if tls:
        from urllib.request import HTTPSHandler
        handlers.append(HTTPSHandler(context=ssl.create_default_context(cafile=str(tls_certificate))))
    opener = build_opener(*handlers)
    port, origin = loopback_origin(tls=tls)
    web_env = {"API_INTERNAL_URL": "http://api:8000", "DATANEXUS_PUBLIC_ORIGIN": origin}

    with TemporaryDirectory(prefix="datanexus-web-rollback-") as directory, bridge_network(subnet) as network:
        root = Path(directory)
        live = root / "live"
        restored_data = root / "restored"
        sessions = root / "sessions"
        sessions.mkdir()
        database = "aviation.sqlite3"
        backup = root / "backup" / database
        seed_events(live)
        copy_database(live / database, backup)
        backup_checksum = sha256(backup.read_bytes()).digest()
        with ExitStack() as web:
            options = ("--network-alias=portal-web",) if tls else ("--publish", f"127.0.0.1:{port}:3000")
            web.enter_context(running_container(web_image, network, web_env, *options))
            if tls:
                web.enter_context(tls_proxy_container(tls_proxy_image, network, root / "tls",
                                                     port, tls_certificate, tls_key))
            with api_container(api_image, network, good, live, sessions) as api:
                if docker("port", api):
                    raise RuntimeError("The API should have no host port bindings")
                wait_for(opener, origin, "/api/auth/me", 401)
                original_session = web_sign_in(opener, origin, cookies, password)
                if tls and not (
                    original_session.secure and original_session.has_nonstandard_attr("HttpOnly")
                    and str(original_session.get_nonstandard_attr("SameSite")).lower() == "strict"
                ):
                    raise RuntimeError("HTTPS sign-in did not issue the expected secure session cookie")
                baseline = web_probe(opener, origin, configured=True)

            with api_container(api_image, network, candidate, live, sessions):
                rejected = web_probe(opener, origin, configured=False)
                started = monotonic()

            copy_database(backup, restored_data / database)
            with api_container(api_image, network, good, restored_data, sessions):
                restored = web_probe(opener, origin, configured=True)
                elapsed = monotonic() - started
                current_session = session_cookie(cookies)
                if current_session is None or current_session.value != original_session.value:
                    raise RuntimeError("The session cookie changed during rollback")
                revoked_cookie = copy(current_session)
                logout = wait_for(opener, origin, "/api/auth/logout", 200, {})
                if logout != {"ok": True} or session_cookie(cookies) is not None:
                    raise RuntimeError("The web Portal did not clear the signed-out session")

            with api_container(api_image, network, good, restored_data, sessions):
                verify_revocation(opener, origin, cookies, revoked_cookie)

            session_database = "sessions.sqlite3"
            session_backup = root / "backup" / session_database
            recovered_sessions = root / "restored-sessions"
            copy_database(sessions / session_database, session_backup)
            session_backup_checksum = sha256(session_backup.read_bytes()).digest()
            copy_database(session_backup, recovered_sessions / session_database)
            with api_container(api_image, network, good, restored_data, recovered_sessions):
                verify_revocation(opener, origin, cookies, revoked_cookie)
                fresh_session = web_sign_in(opener, origin, cookies, password)
                if fresh_session.value == revoked_cookie.value:
                    raise RuntimeError("The new sign-in reused the revoked session")
                web_probe(opener, origin, configured=True)
            if sha256(session_backup.read_bytes()).digest() != session_backup_checksum:
                raise RuntimeError("The recovery drill changed the session database backup")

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
        "signed_out_session_stayed_revoked_after_replacement": True,
        "signed_out_session_stayed_revoked_after_session_backup_restore": True,
        "fresh_sign_in_verified_after_session_backup_restore": True,
        "backup_restored_to_separate_directory": True,
        "restored_database_integrity_verified": True,
        "https_verified": tls,
        "secure_session_cookie_verified": tls,
        "seconds_from_rejection_to_verified_recovery": round(elapsed, 3),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--web-image-id", required=True)
    parser.add_argument("--api-image-id", required=True)
    parser.add_argument("--subnet", type=IPv4Network, help="Unused private Docker subnet if the default pools are full.")
    parser.add_argument("--tls-proxy-image-id", help="Local NGINX image ID for the HTTPS variant.")
    parser.add_argument("--tls-certificate", type=Path, help="Trusted localhost test certificate in PEM format.")
    parser.add_argument("--tls-key", type=Path, help="Private key for the localhost test certificate.")
    args = parser.parse_args()
    try:
        result = rehearse(args.web_image_id, args.api_image_id, subnet=args.subnet,
                          tls_proxy_image=args.tls_proxy_image_id,
                          tls_certificate=args.tls_certificate, tls_key=args.tls_key)
    except subprocess.CalledProcessError as exc:
        parser.exit(1, f"Docker {exc.cmd[1]} failed (exit {exc.returncode}).\n")
    except (OSError, RuntimeError, ValueError, KeyError, sqlite3.Error, subprocess.TimeoutExpired) as exc:
        parser.exit(1, f"Web rollback rehearsal failed: {exc}\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()

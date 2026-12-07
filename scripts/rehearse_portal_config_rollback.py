"""Rehearse a Portal API configuration or image rollback in disposable Docker containers."""

import argparse
from contextlib import contextmanager
import json
import os
import re
import secrets
import subprocess
from time import monotonic, sleep
from urllib.error import HTTPError, URLError
from urllib.request import ProxyHandler, Request, build_opener

DOCKER_TIMEOUT = 30
OPENER = build_opener(ProxyHandler({}))
USERNAME = "rollback_fixture"
TENANT = "rollback_demo"


def docker(*args, env=None, input_text=None):
    return subprocess.run(
        ["docker", *args], env=env, input=input_text, check=True, capture_output=True,
        text=True, timeout=DOCKER_TIMEOUT,
    ).stdout.strip()


@contextmanager
def container(image_id, settings, host_port=None):
    port = "" if host_port is None else str(host_port)
    setup = ["--env=" + key for key in settings]
    identity = docker(
        "create", "--pull=never", "--label", "org.datanexus.rehearsal=portal-config-rollback",
        "--publish", f"127.0.0.1:{port}:8000",
        *setup, image_id, env={**os.environ, **settings},
    )
    try:
        docker("start", identity)
        binding = docker("port", identity, "8000/tcp")
        match = re.fullmatch(r"127\.0\.0\.1:(\d+)", binding)
        if not match:
            raise RuntimeError("Expected a single loopback port binding")
        yield int(match[1])
    finally:
        docker("rm", "--force", identity)


def request(port, path, *, payload=None, token=None):
    headers = {}
    data = None
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    if token is not None:
        headers["Authorization"] = "Bearer " + token
    call = Request(f"http://127.0.0.1:{port}{path}", data=data, headers=headers)
    try:
        response = OPENER.open(call, timeout=2)
    except HTTPError as exc:
        response = exc
    with response:
        return response.status, json.load(response)


def wait_for_health(port):
    deadline = monotonic() + 20
    while monotonic() < deadline:
        try:
            status, body = request(port, "/health")
            if status == 200 and body.get("status") == "ok":
                return status
        except (URLError, TimeoutError, ConnectionError):
            pass
        sleep(0.25)
    raise RuntimeError("Portal API health did not become ready")


def probe(port, password, *, check_metrics=False):
    health = wait_for_health(port)
    login, body = request(port, "/auth/login", payload={"username": USERNAME, "password": password})
    result = {"health_status": health, "login_status": login}
    if login == 200:
        token = body["access_token"]
        identity, user = request(port, "/auth/me", token=token)
        result["identity_status"] = identity
        result["identity_verified"] = user == {"username": USERNAME, "tenant_id": TENANT, "role": "admin"}
    result["ready"] = result.get("identity_status") == 200 and result["identity_verified"]
    if check_metrics and result["ready"]:
        status, metrics = request(port, "/api/v1/operations/request-metrics", token=token)
        result["request_metrics_status"] = status
        result["ready"] = (
            status == 200
            and metrics.get("scope") == "single_api_process_since_start"
            and {"/health", "/auth/login", "/auth/me"} <= metrics.get("routes", {}).keys()
        )
    return result


def local_image_id(value):
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", value):
        raise ValueError("Provide the immutable local Docker image ID from docker image inspect")
    return docker("image", "inspect", "--format", "{{.Id}}", value)


def fixture_credentials(image_id):
    password = secrets.token_hex(24)
    password_hash = docker(
        "run", "--rm", "-i", "--pull=never", "--network=none",
        "--entrypoint", "python", image_id, "-c",
        "import sys; from auth import hash_password; print(hash_password(sys.stdin.read()))",
        input_text=password,
    )
    return password, {
        "DATANEXUS_ADMIN_USERNAME": USERNAME,
        "DATANEXUS_ADMIN_TENANT": TENANT,
        "DATANEXUS_ADMIN_PASSWORD_HASH": password_hash,
        "DATANEXUS_SESSION_DB": "/tmp/datanexus-rollback-sessions.sqlite3",
        "DATANEXUS_OIDC_ISSUER": "",
        "DATANEXUS_SESSION_SECRET": secrets.token_hex(48),
        "DATANEXUS_AUDIT_REQUIRED": "false",
    }


def rehearse(image_id, candidate_image_id=None):
    image_id = local_image_id(image_id)
    image_rollback = candidate_image_id is not None
    candidate_id = local_image_id(candidate_image_id) if image_rollback else image_id
    if image_rollback and candidate_id == image_id:
        raise ValueError("Image rollback requires two distinct local images")
    password, known_good = fixture_credentials(image_id)
    candidate = known_good if image_rollback else {**known_good, "DATANEXUS_ADMIN_PASSWORD_HASH": ""}
    with container(image_id, known_good) as port:
        baseline = probe(port, password, check_metrics=image_rollback)
        if not baseline["ready"]:
            raise RuntimeError("The known-good deployment failed its readiness probe")

    with container(candidate_id, candidate, host_port=port) as candidate_port:
        rejected = probe(candidate_port, password, check_metrics=image_rollback)
        expected_failure = (
            rejected.get("request_metrics_status") == 404 if image_rollback
            else rejected["login_status"] == 503
        )
        if not expected_failure or rejected["ready"]:
            raise RuntimeError("The candidate did not reproduce the expected readiness failure")
        recovery_start = monotonic()

    with container(image_id, known_good, host_port=port) as restored_port:
        restored = probe(restored_port, password, check_metrics=image_rollback)
        recovery_seconds = monotonic() - recovery_start
        if not restored["ready"]:
            raise RuntimeError("The previous deployment failed its readiness probe after restoration")

    result = {
        "scope": ("local_docker_portal_api_image_rollback" if image_rollback
                  else "local_docker_portal_api_config_rollback"),
        "status": "rollback_verified",
        "image_id": image_id,
        "baseline": baseline,
        "rejected_candidate": rejected,
        "restored": restored,
        "seconds_from_rejection_to_verified_recovery": round(recovery_seconds, 3),
    }
    if image_rollback:
        result["rejected_candidate_image_id"] = candidate_id
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image-id", required=True, help="Known-good local image ID.")
    parser.add_argument("--candidate-image-id", help="Distinct local image without request metrics.")
    args = parser.parse_args()
    try:
        result = rehearse(args.image_id, args.candidate_image_id)
    except subprocess.CalledProcessError as exc:
        parser.exit(1, f"Docker {exc.cmd[1]} failed (exit {exc.returncode}).\n")
    except (OSError, RuntimeError, ValueError, KeyError, subprocess.TimeoutExpired) as exc:
        parser.exit(1, f"Rollback rehearsal failed: {exc}\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()

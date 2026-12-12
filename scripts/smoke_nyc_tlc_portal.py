"""Exercise the production-built local Portal with a disposable operator and real January Gold."""

import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import monotonic, sleep
from urllib.error import URLError
from urllib.request import ProxyHandler, build_opener


ROOT = Path(__file__).resolve().parents[1]
API = ROOT / "apps/api"
WEB = ROOT / "apps/web"
API_SERVER = """\
import sys
from threading import Thread
from uvicorn import Config, Server

server = Server(Config("main:app", host="127.0.0.1", port=int(sys.argv[1])))

def stop_on_parent_exit():
    sys.stdin.buffer.read()
    server.should_exit = True

Thread(target=stop_on_parent_exit, daemon=True).start()
server.run()
"""


def loopback_ports():
    with socket.socket() as api, socket.socket() as web:
        api.bind(("127.0.0.1", 0))
        web.bind(("127.0.0.1", 0))
        return api.getsockname()[1], web.getsockname()[1]


@contextmanager
def serve(command, cwd, env, readiness, log, *, stop_on_eof=False):
    opener = build_opener(ProxyHandler({}))
    with log.open("w+", encoding="utf-8") as stream:
        stdin = subprocess.PIPE if stop_on_eof else subprocess.DEVNULL
        process = subprocess.Popen(command, cwd=cwd, env=env, stdin=stdin, stdout=stream, stderr=subprocess.STDOUT)
        try:
            deadline = monotonic() + 45
            while monotonic() < deadline and process.poll() is None:
                try:
                    with opener.open(readiness, timeout=1):
                        break
                except (URLError, TimeoutError):
                    sleep(0.2)
            else:
                stream.seek(0)
                raise RuntimeError(f"Local service did not start: {readiness}\n{stream.read()[-3000:]}")
            yield
        finally:
            if process.stdin is not None:
                process.stdin.close()
            elif process.poll() is None:
                process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


def check_browser(origin, username, password, snapshot):
    from playwright.sync_api import expect, sync_playwright

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        try:
            page = browser.new_page()
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.goto(origin + "/sign-in")
            page.get_by_label("Username").fill(username)
            page.get_by_label("Password", exact=True).fill(password)
            page.get_by_role("button", name="Enter the workspace").click()
            page.wait_for_url(origin + "/")

            page.goto(origin + "/workspaces?domain=mobility&view=historical")
            expect(page.get_by_role("heading", name="Historical daily analytics")).to_be_visible(timeout=15_000)

            page.goto(origin + "/metrics-assistant")
            question = page.get_by_label("Your question")
            question.fill("How many taxi trips were there?")
            page.get_by_role("button", name="Ask", exact=True).click()
            total = snapshot["in_month_trip_count"]
            expect(page.get_by_text(f"{total:,} accepted pickup trips", exact=False)).to_be_visible()
            page.get_by_text("Gold snapshot fingerprint", exact=True).click()
            expect(page.get_by_text(snapshot["gold_sha256"], exact=True)).to_be_visible()

            question.fill("How much profit did the taxi operator earn?")
            page.get_by_role("button", name="Ask", exact=True).click()
            expect(page.get_by_role("heading", name="Outside this report’s scope")).to_be_visible()
            expect(page.get_by_role("region", name="Source citation")).to_have_count(0)
            if errors:
                raise RuntimeError(f"Uncaught browser errors: {errors}")
        finally:
            browser.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--api-python", type=Path, default=Path(sys.executable))
    parser.add_argument("--data-root", type=Path, default=ROOT / "data/dev")
    args = parser.parse_args()
    if not (WEB / ".next/BUILD_ID").is_file():
        parser.error("Run npm --prefix apps/web run build first.")
    api_python = args.api_python.resolve()
    data_root = args.data_root.resolve()
    report = data_root / "nyc_tlc/silver_gold_2024_01/reporting_preview.json"
    snapshot = json.loads(report.read_text(encoding="utf-8"))
    env = {key: val for key, val in os.environ.items()
           if not key.startswith("DATANEXUS_") and key != "API_INTERNAL_URL"}
    username = "portfolio_smoke"
    password = secrets.token_hex(24)
    password_hash = subprocess.check_output(
        [api_python, "-B", "-c", "import sys; from auth import hash_password; print(hash_password(sys.stdin.read()))"],
        cwd=API, env=env, input=password, text=True,
    ).strip()
    api_port, web_port = loopback_ports()
    api_origin = f"http://127.0.0.1:{api_port}"
    web_origin = f"http://localhost:{web_port}"
    with TemporaryDirectory(prefix="datanexus-portal-smoke-") as temporary:
        temp = Path(temporary)
        api_env = {
            **env,
            "DATANEXUS_DATA_ROOT": str(data_root),
            "DATANEXUS_SQLITE_PATH": str(temp / "aviation.sqlite3"),
            "DATANEXUS_SESSION_DB": str(temp / "sessions.sqlite3"),
            "DATANEXUS_SESSION_SECRET": secrets.token_hex(48),
            "DATANEXUS_ADMIN_USERNAME": username,
            "DATANEXUS_ADMIN_TENANT": "portfolio-smoke",
            "DATANEXUS_ADMIN_PASSWORD_HASH": password_hash,
            "DATANEXUS_AUDIT_REQUIRED": "false",
        }
        web_env = {**env, "API_INTERNAL_URL": api_origin, "DATANEXUS_PUBLIC_ORIGIN": web_origin}
        api_command = [api_python, "-B", "-c", API_SERVER, str(api_port)]
        web_command = ["node", "node_modules/next/dist/bin/next", "start", "--hostname", "127.0.0.1", "--port", str(web_port)]
        with serve(api_command, API, api_env, api_origin + "/health", temp / "api.log", stop_on_eof=True):
            with serve(web_command, WEB, web_env, web_origin + "/sign-in", temp / "web.log"):
                check_browser(web_origin, username, password, snapshot)
    print(json.dumps({"sign_in": "passed", "historical_reporting": "visible",
                      "accepted_trips": snapshot["in_month_trip_count"],
                      "gold_sha256": snapshot["gold_sha256"], "profit_question": "unsupported",
                      "routing_mode": "deterministic", "model_enabled": False}))


if __name__ == "__main__":
    main()

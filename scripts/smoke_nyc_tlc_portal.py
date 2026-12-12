"""Exercise the production-built local Portal with a disposable operator and real January Gold."""

import argparse
from contextlib import contextmanager
from hashlib import sha256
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
from urllib.parse import parse_qs, urlsplit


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
            page = browser.new_page(viewport={"width": 1280, "height": 1024})
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.goto(origin + "/sign-in")
            username_input = page.get_by_label("Username")
            expect(username_input).to_be_visible()
            page.keyboard.press("Tab")
            expect(page.get_by_role("link", name="Skip to sign in")).to_be_focused()
            page.keyboard.press("Enter")
            expect(page.get_by_role("main")).to_be_focused()
            page.keyboard.press("Tab")
            expect(username_input).to_be_focused()
            username_input.fill(username)
            page.keyboard.press("Tab")
            password_input = page.get_by_label("Password", exact=True)
            expect(password_input).to_be_focused()
            password_input.fill(password)
            page.keyboard.press("Enter")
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

            citation = page.get_by_role("link", name="NYC Yellow Taxi Gold reporting")
            parameters = parse_qs(urlsplit(citation.get_attribute("href")).query)
            if parameters.get("preview") != [snapshot["preview_sha256"]]:
                raise AssertionError("The citation does not match the local reporting preview")
            citation.click()
            expect(page.get_by_role("heading", name="Historical daily analytics")).to_be_visible(timeout=15_000)

            page.goto(origin + "/metrics-assistant")
            question.fill("How much profit did the taxi operator earn?")
            page.get_by_role("button", name="Ask", exact=True).click()
            expect(page.get_by_role("heading", name="Outside this report’s scope")).to_be_visible()
            expect(page.get_by_role("region", name="Source citation")).to_have_count(0)

            for width, height in ((640, 512), (320, 256)):
                page.set_viewport_size({"width": width, "height": height})
                for path in ("/sign-in", "/", "/workspaces?domain=mobility&view=historical", "/metrics-assistant"):
                    page.goto(origin + path)
                    if path.startswith("/workspaces"):
                        expect(page.get_by_role("heading", name="Historical daily analytics")).to_be_visible(timeout=15_000)
                    if page.evaluate("document.documentElement.scrollWidth") > width:
                        raise AssertionError(f"{path} overflows the document at {width} CSS pixels")
            if errors:
                raise RuntimeError(f"Uncaught browser errors: {errors}")
        finally:
            browser.close()


@contextmanager
def local_portal(api_python, data_root, state):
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
    # Use the listener's address to keep hostname lookup and fallback out of readiness and load timing.
    web_origin = f"http://127.0.0.1:{web_port}"
    api_env = {
        **env,
        "DATANEXUS_DATA_ROOT": str(data_root),
        "DATANEXUS_SQLITE_PATH": str(state / "aviation.sqlite3"),
        "DATANEXUS_SESSION_DB": str(state / "sessions.sqlite3"),
        "DATANEXUS_SESSION_SECRET": secrets.token_hex(48),
        "DATANEXUS_ADMIN_USERNAME": username,
        "DATANEXUS_ADMIN_TENANT": "portfolio-smoke",
        "DATANEXUS_ADMIN_PASSWORD_HASH": password_hash,
        "DATANEXUS_AUDIT_REQUIRED": "false",
    }
    web_env = {**env, "API_INTERNAL_URL": api_origin, "DATANEXUS_PUBLIC_ORIGIN": web_origin}
    api_command = [api_python, "-B", "-c", API_SERVER, str(api_port)]
    web_command = ["node", "node_modules/next/dist/bin/next", "start", "--hostname", "127.0.0.1", "--port", str(web_port)]

    def start_api():
        return serve(api_command, API, api_env, api_origin + "/health", state / "api.log", stop_on_eof=True)

    with serve(web_command, WEB, web_env, web_origin + "/sign-in", state / "web.log"):
        yield web_origin, username, password, start_api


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
    raw_preview = report.read_bytes()
    snapshot = json.loads(raw_preview.decode("utf-8"))
    snapshot["preview_sha256"] = sha256(raw_preview).hexdigest()
    with TemporaryDirectory(prefix="datanexus-portal-smoke-") as temporary:
        with local_portal(api_python, data_root, Path(temporary)) as (web_origin, username, password, start_api):
            with start_api():
                check_browser(web_origin, username, password, snapshot)
    print(json.dumps({"sign_in": "passed", "historical_reporting": "visible",
                      "keyboard_sign_in": "passed", "reflow_widths_css_px": [640, 320],
                      "accepted_trips": snapshot["in_month_trip_count"],
                      "gold_sha256": snapshot["gold_sha256"], "profit_question": "unsupported",
                      "routing_mode": "deterministic", "model_enabled": False}))


if __name__ == "__main__":
    main()

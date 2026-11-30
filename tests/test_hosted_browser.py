"""The hosted demo, production-like: scripts/serve_hosted.py run locally with PORT and the required variables
(random for each run, never printed), and real Chrome going through it as a reviewer would.

Also checks, against the running hosted entry point, that the mock HMIS answers only on 127.0.0.1 and the app
on every address, and that nothing personal is stored in the browser. Skipped if port 8765 is in use, or
Chrome or Node is missing. Synthetic data only.
"""

from __future__ import annotations

import json
import os
import secrets
import socket
import subprocess
import sys
import time

import httpx
import pytest

from app.sealing import new_private_key

from .conftest import REPO_ROOT
from .test_offline_browser import NOTE, SENTINEL, SHELL_PATHS, assert_nothing_personal, free_port, run_scenario

BLANK = {name: "" for name in ("LLM_API_KEY", "LLM_BASE_URL", "LLM_MODEL", "INTAKE_PARSER", "DICTATION_API_KEY")}  # never on the host


def port_free(port: int) -> bool:
    with socket.socket() as s:
        return s.connect_ex(("127.0.0.1", port)) != 0


def lan_address() -> str | None:
    """This machine's address on its network, if it has one (no packet is sent)."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("192.0.2.1", 9))
            address = s.getsockname()[0]
        return None if address.startswith("127.") else address
    except OSError:
        return None


@pytest.fixture(scope="module")
def hosted(tmp_path_factory):
    if not port_free(8765):
        pytest.skip("port 8765 is in use")
    return run_scenario("hosted.mjs", tmp_path_factory.mktemp("hosted"), env_extra=BLANK)


@pytest.fixture
def running(tmp_path_factory):
    """The hosted entry point itself, for the network checks."""
    if not port_free(8765):
        pytest.skip("port 8765 is in use")
    port = free_port()
    env = {k: v for k, v in os.environ.items() if not k.startswith(("LLM_", "DEMO_PASSWORD", "INTAKE_", "DICTATION_"))}
    env.update(PORT=str(port), INTAKE_SEAL_PRIVATE_KEYS=new_private_key(),
               **{n: secrets.token_urlsafe(18) for n in ("DEMO_PASSWORD_J_ALVAREZ", "DEMO_PASSWORD_SUPERVISOR", "DEMO_PASSWORD_STAFF")})
    log = tmp_path_factory.mktemp("hosted-run") / "out.log"
    with log.open("w") as out:
        proc = subprocess.Popen([sys.executable, "scripts/serve_hosted.py"], cwd=REPO_ROOT, env=env, stdout=out, stderr=subprocess.STDOUT)
        try:
            for _ in range(150):
                try:
                    if httpx.get(f"http://127.0.0.1:{port}/healthz", timeout=1).status_code == 200:
                        break
                except httpx.HTTPError:
                    time.sleep(0.2)
            yield port, proc
        finally:
            proc.kill()
            proc.wait(timeout=10)
    for _ in range(50):  # the mock HMIS goes with its parent, even when the parent is killed
        if port_free(8765):
            break
        time.sleep(0.2)


# The real start command, on the network


def test_the_app_answers_on_every_address_and_the_mock_hmis_only_on_loopback(running):
    port, _ = running
    assert httpx.get(f"http://127.0.0.1:{port}/healthz").text == "ok"
    assert not port_free(8765)  # the mock HMIS runs, on 127.0.0.1
    lan = lan_address()
    if lan is None:
        pytest.skip("this machine has no network address to test from")
    with socket.socket() as s:
        assert s.connect_ex((lan, 8765)) != 0, "the mock HMIS must not listen on a public address"
    assert httpx.get(f"http://{lan}:{port}/healthz").text == "ok"  # the app does: 0.0.0.0


def test_the_demo_reset_route_is_off_and_the_switch_is_on(running):
    port, _ = running
    assert httpx.post(f"http://127.0.0.1:{port}/api/v1/demo/reset", json={"confirm": "reset demo"}).status_code == 404
    assert httpx.get(f"http://127.0.0.1:{port}/api/v1/ping").headers["x-demo-switch"] == "1"


def test_killing_the_app_takes_the_mock_hmis_with_it(tmp_path):
    if not port_free(8765):
        pytest.skip("port 8765 is in use")
    port = free_port()
    env = {k: v for k, v in os.environ.items() if not k.startswith(("LLM_", "DEMO_PASSWORD", "INTAKE_", "DICTATION_"))}
    env.update(PORT=str(port), INTAKE_SEAL_PRIVATE_KEYS=new_private_key(),
               **{n: secrets.token_urlsafe(18) for n in ("DEMO_PASSWORD_J_ALVAREZ", "DEMO_PASSWORD_SUPERVISOR", "DEMO_PASSWORD_STAFF")})
    proc = subprocess.Popen([sys.executable, "scripts/serve_hosted.py"], cwd=REPO_ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(150):
            if not port_free(8765) and not port_free(port):
                break
            time.sleep(0.2)
        assert not port_free(8765)
    finally:
        proc.kill()  # no clean-up code runs
        proc.wait(timeout=10)
    for _ in range(50):
        if port_free(8765):
            break
        time.sleep(0.2)
    assert port_free(8765)


# A reviewer's path through the hosted demo, in real Chrome


def test_the_banner_is_on_every_screen(hosted):
    out = hosted[0]
    for name in ("banner_signed_out", "banner_signed_in", "banner_offline", "banner_staff"):
        assert out[name] == "Demo with synthetic data. Do not enter real client information.", name


def test_noindex_and_the_security_headers_reach_the_browser(hosted):
    out = hosted[0]
    assert out["robots_meta"] == "noindex, nofollow"
    h = out["headers"]
    assert h["x-robots-tag"] == "noindex, nofollow" and h["x-frame-options"] == "DENY" and "default-src 'self'" in h["content-security-policy"]


def test_the_app_is_installable_with_its_service_worker(hosted):
    out = hosted[0]
    assert out["manifest"]["errors"] == [] and out["manifest"]["url"].endswith("/app/manifest.webmanifest")
    assert out["installability"]["installabilityErrors"] == []


def test_the_session_cookie_is_secure_http_only_and_strict(hosted):
    session = [c for c in hosted[0]["cookies"] if c["name"] != "outreach_sign_in"]
    assert session and all(c["secure"] and c["httpOnly"] and c["sameSite"] == "Strict" for c in session)


def test_offline_with_devtools_saves_uploads_and_confirms(hosted):
    out = hosted[0]
    assert out["devtools_saved"] and out["draft_count_after_devtools"] == 1 and out["entered"]


def test_the_demo_only_switch_works_on_the_host(hosted):
    out = hosted[0]
    assert "Demo only" in out["switch_text"] and out["switch_saved"] and out["switch_uploaded"]


def test_client_details_and_dictation_off(hosted):
    out = hosted[0]
    assert "Jordan Sample" in out["details_text"] and "Recent case notes and services" in out["details_text"]
    assert "not set up" in out["dictation_text"] and "type your note" in out["dictation_text"]


def test_the_supervisor_and_staff_screens_open(hosted):
    out = hosted[0]
    assert "Signed in as" in out["supervisor_text"] and "Signed in as" in out["staff_text"]


def test_nothing_personal_is_stored_and_only_the_shell_is_cached(hosted):
    stored = hosted[0]["stored_worker"]
    assert_nothing_personal(stored)
    assert all(set(urls) <= SHELL_PATHS for urls in stored["cache"].values())


def test_the_server_log_holds_no_note_text_password_or_key(hosted):
    out, log, passwords = hosted
    assert log and SENTINEL not in log and NOTE not in log
    assert not [p for p in passwords.values() if p in log]
    assert "Mock HMIS on 127.0.0.1:8765 only" in log and "parser rule_stub" in log


def test_no_content_security_violations(hosted):
    assert hosted[0]["violations"] == []

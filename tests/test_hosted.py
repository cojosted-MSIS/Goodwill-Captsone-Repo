"""The hosted demo (docs/DEPLOY.md): its config, the proxy setting, the sign-in limits behind a proxy, the
origin check behind Render, the security headers, the health check, the banner, and the start checks.

The production-like run of scripts/serve_hosted.py, with real Chrome, is in tests/test_hosted_browser.py.
Passwords and keys are random for each run and never printed. Synthetic data only.
"""

from __future__ import annotations

import os
import re
import secrets
import socket
import subprocess
import sys

import pytest
import yaml

from app.config_loader import load_config
from app.proxy import client_address
from app.sealing import new_private_key

from .conftest import REPO_ROOT, Intake, Web

HOSTED = REPO_ROOT / "config" / "hosted.yaml"
RENDER = REPO_ROOT / "render.yaml"
SERVE = REPO_ROOT / "scripts" / "serve_hosted.py"
REQUIRED = ("INTAKE_SEAL_PRIVATE_KEYS", "DEMO_PASSWORD_J_ALVAREZ", "DEMO_PASSWORD_SUPERVISOR", "DEMO_PASSWORD_STAFF")
SECRET_SHAPES = [r"sk-[A-Za-z0-9_-]{16,}", r"MII[A-Za-z0-9+/]{100,}", r"-----BEGIN", r"Bearer\s+\S{20,}", r"gh[pousr]_[A-Za-z0-9]{30,}", r"hf_[A-Za-z0-9]{30,}"]


def with_web(config, **web_changes):
    web = config.settings.web.model_copy(update=web_changes)
    return config.model_copy(update={"settings": config.settings.model_copy(update={"web": web})})


def proxied(intake: Intake, *, trust: bool = True, from_right: int = 1, cookie_secure="auto") -> Web:
    proxy = intake.config.settings.web.proxy.model_copy(update={"trust_forwarded": trust, "client_address_from_right": from_right})
    intake.service.config = with_web(intake.config, proxy=proxy, cookie_secure=cookie_secure)
    return Web(intake, base_url="https://demo.onrender.com")


def attempt(web: Web, forwarded: str | None, username: str | None = None, password: str = "wrong") -> int:
    """One sign-in attempt from a fresh browser, with the X-Forwarded-For the proxy would pass on. A new unknown
    username each time unless one is given, so only the per-address limit is in play."""
    username = username or f"nobody{secrets.token_hex(4)}"
    c = web.new_client()
    headers = {"X-Forwarded-For": forwarded, "X-Forwarded-Proto": "https"} if forwarded else {}
    pre = c.get("/api/v1/auth/csrf", headers=headers).json()["csrf_token"]
    return c.post("/api/v1/auth/sign-in", headers={**headers, "X-CSRF-Token": pre}, json={"username": username, "password": password}).status_code


# The hosted config


def test_the_hosted_config_is_the_demo_setup():
    s = load_config(overlay=HOSTED).settings
    assert s.parser == "rule_stub" and s.channels.email.enabled is False and s.dictation.provider == "off"
    assert s.demo.simulate_offline_switch is True and s.demo.web_reset is False and s.demo.draft_content_views is False
    assert s.web.cookie_secure is True and s.web.proxy.trust_forwarded is True and s.retention.mode == "demo"
    assert s.hmis_queries.database != load_config().settings.hmis_queries.database  # never the local demo's file


def test_trusting_the_proxy_is_off_by_default():
    s = load_config().settings
    assert s.web.proxy.trust_forwarded is False and s.demo.simulate_offline_switch is False


@pytest.mark.parametrize("path", [HOSTED, RENDER])
def test_the_hosted_files_hold_no_secret_and_no_reallms(path):
    text = path.read_text(encoding="utf-8")
    for shape in SECRET_SHAPES:
        assert not re.search(shape, text), shape
    lowered = text.lower()
    for word in ("reallms", "llm_api_key", "llm_base_url", "llm_model", "rescloud", "api_key:", "password:"):
        assert word not in lowered, word


def test_render_asks_for_every_secret_and_stores_none():
    service = yaml.safe_load(RENDER.read_text(encoding="utf-8"))["services"][0]
    env = {v["key"]: v for v in service["envVars"]}
    for name in REQUIRED:
        assert env[name] == {"key": name, "sync": False}, name
    assert "DEMO_PASSWORD_M_CHEN" not in env and not any(k.startswith("LLM_") for k in env)
    assert service["startCommand"] == "python scripts/serve_hosted.py" and service["healthCheckPath"] == "/healthz"
    assert service["plan"] == "free" and service["region"] == "ohio" and service["branch"] == "deploy-demo"


def test_an_overlay_may_change_settings_only(tmp_path):
    bad = tmp_path / "bad.yaml"
    bad.write_text("users:\n  accounts: []\n", encoding="utf-8")
    with pytest.raises(Exception, match="may only change settings"):
        load_config(overlay=bad)


# The client address behind a proxy


@pytest.mark.parametrize(("header", "from_right", "expected"), [
    ("203.0.113.9", 1, "203.0.113.9"),
    ("6.6.6.6, 203.0.113.9", 1, "203.0.113.9"),  # the client wrote 6.6.6.6; the proxy added 203.0.113.9
    ("6.6.6.6, 203.0.113.9, 104.16.0.1", 2, "203.0.113.9"),  # with one more trusted hop
    ("203.0.113.9", 2, None),  # too short: keep the connecting address
    ("not-an-address", 1, None),
    ("", 1, None),
])
def test_the_client_is_counted_from_the_right(header, from_right, expected):
    assert client_address(header, from_right) == expected


def test_without_the_setting_forwarded_headers_are_ignored(intake):
    web = proxied(intake, trust=False)
    limit = web.intake.config.settings.web.sign_in.max_attempts_per_client
    codes = [attempt(web, f"198.51.100.{i}") for i in range(limit + 1)]  # a new forwarded address every time
    assert codes[-1] == 429  # all one client: the connection, not the header


def test_behind_the_proxy_each_real_client_has_its_own_limit(intake):
    web = proxied(intake)
    limit = web.intake.config.settings.web.sign_in.max_attempts_per_client
    assert [attempt(web, "203.0.113.9") for _ in range(limit)].count(429) == 0
    assert attempt(web, "203.0.113.9") == 429  # this client is limited
    assert attempt(web, "198.51.100.7") == 401  # another real client is not: not the proxy's address for everyone


def test_a_spoofed_header_cannot_dodge_the_limit(intake):
    web = proxied(intake)
    limit = web.intake.config.settings.web.sign_in.max_attempts_per_client
    codes = [attempt(web, f"10.0.0.{i}, 203.0.113.9") for i in range(limit + 1)]  # a new fake address each time
    assert codes[-1] == 429


def test_a_spoofed_header_cannot_spend_someone_elses_limit(intake):
    web = proxied(intake)
    limit = web.intake.config.settings.web.sign_in.max_attempts_per_client
    for _ in range(limit + 3):  # the attacker writes the victim's address on the left
        attempt(web, "198.51.100.7, 203.0.113.9")
    assert attempt(web, "198.51.100.7") == 401  # the victim can still try


def test_a_spoofed_header_cannot_unlock_a_locked_username(intake):
    web = proxied(intake)
    for i in range(web.intake.config.settings.web.sign_in.max_failures):
        attempt(web, f"192.0.2.{i}", username="j.alvarez")
    assert attempt(web, "192.0.2.99", username="j.alvarez", password=web.passwords["j.alvarez"]) == 429


# Cookies, the scheme, and the origin check behind Render


def test_behind_the_proxy_the_cookie_is_secure_and_hsts_is_sent(intake):
    web = proxied(intake)  # cookie_secure: auto, so only the forwarded scheme makes it Secure
    c = web.new_client()
    c.base_url = "http://demo.onrender.com"
    r = c.get("/api/v1/auth/csrf", headers={"X-Forwarded-Proto": "https", "X-Forwarded-For": "203.0.113.9"})
    assert "secure" in r.headers["set-cookie"].lower() and r.headers["strict-transport-security"].startswith("max-age=")


def test_without_the_setting_the_forwarded_scheme_is_ignored(intake):
    web = proxied(intake, trust=False)
    c = web.new_client()
    c.base_url = "http://demo.onrender.com"
    r = c.get("/api/v1/auth/csrf", headers={"X-Forwarded-Proto": "https"})
    assert "secure" not in r.headers["set-cookie"].lower() and "strict-transport-security" not in r.headers


def test_the_hosted_cookie_is_always_secure(intake):
    intake.service.config = load_config(overlay=HOSTED)
    web = Web(intake, base_url="http://demo.onrender.com")
    r = web.new_client().get("/api/v1/auth/csrf")
    assert "secure" in r.headers["set-cookie"].lower()


def test_the_offline_sign_out_works_behind_render_and_refuses_another_site(intake):
    web = proxied(intake)
    c = web.as_user("j.alvarez")
    render = {"Host": "demo.onrender.com", "X-Forwarded-Proto": "https", "X-Forwarded-For": "203.0.113.9"}
    assert c.post("/api/v1/auth/sign-out-device", headers={**render, "Origin": "https://evil.example"}).status_code == 403
    assert c.get("/api/v1/session").status_code == 200  # still signed in
    assert c.post("/api/v1/auth/sign-out-device", headers={**render, "Origin": "https://demo.onrender.com"}).status_code == 200
    assert c.get("/api/v1/session").status_code == 401


# Headers, the health check, robots, and the banner


@pytest.mark.parametrize("path", ["/app/", "/api/v1/ping", "/healthz", "/robots.txt", "/app/sw.js"])
def test_every_response_has_the_security_headers(web, path):
    h = web.client.get(path).headers
    assert h["x-robots-tag"] == "noindex, nofollow" and h["x-frame-options"] == "DENY" and h["x-content-type-options"] == "nosniff"
    assert h["referrer-policy"] == "no-referrer" and h["cross-origin-opener-policy"] == "same-origin"
    assert "microphone=(self)" in h["permissions-policy"] and "camera=()" in h["permissions-policy"]
    assert "strict-transport-security" not in h  # plain HTTP here


def test_robots_txt_disallows_everything(web):
    assert web.client.get("/robots.txt").text == "User-agent: *\nDisallow: /\n"


def test_the_health_check_says_ok_and_nothing_else(intake):
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen()
    try:
        port = listener.getsockname()[1]
        intake.service.config = intake.config.model_copy(update={"settings": intake.config.settings.model_copy(update={"hmis_base_url": f"http://127.0.0.1:{port}"})})
        r = Web(intake).client.get("/healthz")
        assert r.status_code == 200 and r.text == "ok" and "x-demo-epoch" not in r.headers and "set-cookie" not in r.headers
    finally:
        listener.close()


def test_the_health_check_fails_when_the_mock_hmis_is_down(intake):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]  # closed again: nothing listens there
    intake.service.config = intake.config.model_copy(update={"settings": intake.config.settings.model_copy(update={"hmis_base_url": f"http://127.0.0.1:{port}"})})
    r = Web(intake).client.get("/healthz")
    assert r.status_code == 503 and r.text == "unavailable"


@pytest.mark.parametrize("page", ["index.html", "offline.html"])
def test_the_shell_has_the_banner_and_noindex(page):
    html = (REPO_ROOT / "ui" / "web" / page).read_text(encoding="utf-8")
    assert "Demo with synthetic data. Do not enter real client information." in html
    assert '<meta name="robots" content="noindex, nofollow">' in html


def test_the_shell_names_no_local_address():
    for path in (REPO_ROOT / "ui" / "web").glob("*.*"):
        if path.suffix in (".html", ".js", ".webmanifest", ".css"):
            text = path.read_text(encoding="utf-8")
            assert "127.0.0.1" not in text and "localhost" not in text and "http://" not in text, path.name


def test_the_switch_is_offered_without_the_reset_route(intake):
    intake.service.config = load_config(overlay=HOSTED)
    web = Web(intake, base_url="https://demo.onrender.com")  # the hosted cookie is always Secure
    ping = web.client.get("/api/v1/ping")
    assert ping.headers["x-demo-switch"] == "1" and ping.headers["x-demo-epoch"]
    assert web.as_user("j.alvarez").post("/api/v1/demo/reset", json={"confirm": "reset demo"}).status_code == 404


# Starting the hosted demo


def clean_env(**extra) -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if not k.startswith(("LLM_", "DEMO_PASSWORD", "INTAKE_", "DICTATION_"))}
    return {**env, "PYTHONUTF8": "1", **extra}


def full_env() -> dict[str, str]:
    return clean_env(INTAKE_SEAL_PRIVATE_KEYS=new_private_key(), **{n: secrets.token_urlsafe(18) for n in REQUIRED[1:]})


def start_checks(env: dict[str, str]) -> subprocess.CompletedProcess:
    code = "import serve_hosted, sys; p = serve_hosted.problems(dict(__import__('os').environ)); print('\\n'.join(p)); sys.exit(1 if p else 0)"
    return subprocess.run([sys.executable, "-c", code], cwd=REPO_ROOT / "scripts", env=env, capture_output=True, text=True, timeout=60)


@pytest.mark.parametrize("missing", REQUIRED)
def test_it_refuses_to_start_without_each_required_variable_naming_it_only(missing):
    env = full_env()
    values = [env[n] for n in REQUIRED if n != missing]
    del env[missing]
    run = start_checks(env)
    assert run.returncode == 1 and missing in run.stdout
    assert not any(v[:20] in run.stdout + run.stderr for v in values)


def test_it_refuses_a_bad_sealing_key_without_showing_it():
    env = {**full_env(), "INTAKE_SEAL_PRIVATE_KEYS": "not-a-key-ZZSECRETZZ"}
    run = start_checks(env)
    assert run.returncode == 1 and "is not a valid sealing key" in run.stdout and "ZZSECRETZZ" not in run.stdout + run.stderr


@pytest.mark.parametrize("name", ["LLM_API_KEY", "LLM_BASE_URL", "INTAKE_PARSER"])
def test_it_refuses_a_language_model_setting_on_the_host(name):
    run = start_checks({**full_env(), name: "ZZVALUEZZ1234567890"})
    assert run.returncode == 1 and name in run.stdout and "ZZVALUEZZ" not in run.stdout + run.stderr


def test_the_real_entry_point_refuses_to_start_and_names_the_variable():
    env = full_env()
    del env["DEMO_PASSWORD_STAFF"]
    run = subprocess.run([sys.executable, str(SERVE)], cwd=REPO_ROOT, env={**env, "PORT": "1"}, capture_output=True, text=True, timeout=60)
    assert run.returncode != 0 and "DEMO_PASSWORD_STAFF is not set" in run.stderr


def test_it_never_reads_dotenv():
    text = SERVE.read_text(encoding="utf-8")
    assert text.index('os.environ["INTAKE_NO_DOTENV"] = "1"') < text.index("import subprocess")


def test_the_host_key_is_printed_once_and_never_written(tmp_path):
    env_file = REPO_ROOT / ".env"
    before = env_file.read_bytes() if env_file.exists() else None
    run = subprocess.run([sys.executable, str(REPO_ROOT / "scripts" / "make_seal_key.py"), "--print-for-host"], capture_output=True, text=True, timeout=120)
    key = run.stdout.strip().splitlines()[-1]
    from app.sealing import Sealer

    assert run.returncode == 0 and Sealer([key]).current()["key_id"] in run.stdout
    assert (env_file.read_bytes() if env_file.exists() else None) == before


def test_the_python_version_and_requirements_are_pinned():
    assert (REPO_ROOT / ".python-version").read_text(encoding="utf-8").strip() == f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
    lines = [ln for ln in (REPO_ROOT / "requirements-hosted.txt").read_text(encoding="utf-8").splitlines() if ln and not ln.startswith("#")]
    assert lines and all("==" in ln for ln in lines)
    names = {ln.split("==")[0].lower() for ln in lines}
    assert {"fastapi", "uvicorn", "cryptography", "httpx", "pydantic", "pyyaml"} <= names
    assert not names & {"pytest", "faster-whisper", "ctranslate2", "onnxruntime", "av"}


def test_the_operator_can_see_which_address_the_limits_use(intake):
    web = proxied(intake)
    c = web.new_client()
    seen = c.get("/api/v1/client-address", headers={"X-Forwarded-For": "6.6.6.6, 203.0.113.9"})
    assert seen.json() == {"address": "203.0.113.9"} and seen.headers["cache-control"] == "no-store"


def test_the_address_route_does_not_exist_without_the_proxy_setting(web):
    assert web.client.get("/api/v1/client-address").status_code == 404

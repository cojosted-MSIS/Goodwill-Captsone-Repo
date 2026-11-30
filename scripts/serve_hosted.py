"""The hosted demo's start command (Render): python scripts/serve_hosted.py

One service runs the whole demo (docs/DEPLOY.md):
- the mock HMIS, as a child process, on 127.0.0.1 only (never public), loaded fresh from the synthetic seed;
- the app, in this process, on 0.0.0.0 and the port in PORT (Render sets it; 10000 by default), with a new,
  empty database, so every start is a new demo;
- config/hosted.yaml on top of settings.yaml: the rule-based parser, email off, dictation off, the Demo only
  Simulate offline switch on, the demo reset route off, Secure cookies, and the proxy's headers trusted.

It never reads .env: the host's environment is the only source. It refuses to start, naming the variable and
never its value, if the sealing key or a required demo password is missing, or if a language model key is set.
One process and one worker: sessions and sign-in limits live in memory. Synthetic data only.
"""

from __future__ import annotations

import os

os.environ["INTAKE_NO_DOTENV"] = "1"  # before anything can read .env

import subprocess  # noqa: E402
import sys  # noqa: E402
import tempfile  # noqa: E402
import threading  # noqa: E402
import time  # noqa: E402
from pathlib import Path  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

HOSTED_CONFIG = ROOT / "config" / "hosted.yaml"
HMIS_HOST, HMIS_PORT = "127.0.0.1", 8765
SEAL_KEYS = "INTAKE_SEAL_PRIVATE_KEYS"
REQUIRED_PASSWORDS = ("DEMO_PASSWORD_J_ALVAREZ", "DEMO_PASSWORD_SUPERVISOR", "DEMO_PASSWORD_STAFF")
FORBIDDEN = ("LLM_API_KEY", "LLM_BASE_URL", "LLM_MODEL", "INTAKE_PARSER", "DICTATION_API_KEY")
FROM_RIGHT_ENV = "INTAKE_PROXY_CLIENT_FROM_RIGHT"  # optional: which X-Forwarded-For entry is the client (docs/DEPLOY.md)


def problems(env: dict[str, str]) -> list[str]:
    """What stops the hosted demo from starting, by variable name only. Never a value."""
    found = []
    if not env.get(SEAL_KEYS, "").strip():
        found.append(f"{SEAL_KEYS} is not set. Make a new key with: python scripts/make_seal_key.py --print-for-host")
    else:
        from app.sealing import Sealer

        try:
            Sealer.from_environment(None, {SEAL_KEYS: env[SEAL_KEYS]})
        except Exception:  # noqa: BLE001  (never show why: the message could quote the value)
            found.append(f"{SEAL_KEYS} is set but is not a valid sealing key. Make a new one with: python scripts/make_seal_key.py --print-for-host")
    found += [f"{name} is not set (choose a new password used nowhere else)." for name in REQUIRED_PASSWORDS if not env.get(name, "").strip()]
    found += [f"{name} is set, but the hosted demo never uses it. Remove it from the host." for name in FORBIDDEN if env.get(name, "").strip()]
    if env.get(FROM_RIGHT_ENV, "").strip() and env[FROM_RIGHT_ENV].strip() not in ("1", "2", "3"):
        found.append(f"{FROM_RIGHT_ENV} must be 1, 2, or 3.")
    return found


def hosted_config():
    from app.config_loader import load_config

    config = load_config(overlay=HOSTED_CONFIG)
    hops = os.environ.get(FROM_RIGHT_ENV, "").strip()
    if hops:
        web = config.settings.web
        proxy = web.proxy.model_copy(update={"client_address_from_right": int(hops)})
        config = config.model_copy(update={"settings": config.settings.model_copy(update={"web": web.model_copy(update={"proxy": proxy})})})
    return config


def run_mock_hmis_child() -> None:
    """The mock HMIS, as the child: loopback only, admin routes off, and it exits when its parent goes away
    (the parent holds this process's stdin; when the parent dies, for any reason, stdin closes)."""
    import uvicorn

    from mock_hmis.service import create_app

    def watch_parent() -> None:
        sys.stdin.read()
        os._exit(0)

    threading.Thread(target=watch_parent, daemon=True).start()
    database = ROOT / hosted_config().settings.hmis_queries.database  # the file the app reads, read-only
    uvicorn.run(create_app(enable_admin=False, db_path=str(database)), host=HMIS_HOST, port=HMIS_PORT, log_level="warning")


def start_mock_hmis() -> subprocess.Popen:
    child = subprocess.Popen([sys.executable, __file__, "--mock-hmis-child"], cwd=ROOT, stdin=subprocess.PIPE)
    from app.api import hmis_reachable

    for _ in range(300):
        if child.poll() is not None:
            sys.exit("The mock HMIS stopped while starting. Is port 8765 in use?")
        if hmis_reachable(f"http://{HMIS_HOST}:{HMIS_PORT}", timeout=0.2):
            return child
        time.sleep(0.1)
    child.kill()
    sys.exit("The mock HMIS did not start within 30 seconds.")


def watch_child(child: subprocess.Popen) -> None:
    """If the mock HMIS dies, stop everything, so the host restarts the whole service."""
    child.wait()
    print("The mock HMIS stopped. Stopping the app so the host restarts the service.", flush=True)
    os._exit(1)


def main() -> None:
    found = problems(dict(os.environ))
    if found:
        sys.exit("The hosted demo cannot start:\n  - " + "\n  - ".join(found))
    import uvicorn

    from app.api import build_service, create_app, run_housekeeping_every
    from app.auth import UserDirectory
    from app.sealing import Sealer

    config = hosted_config()
    port = int(os.environ.get("PORT", "10000"))
    child = start_mock_hmis()
    threading.Thread(target=watch_child, args=(child,), daemon=True).start()
    db = Path(tempfile.mkdtemp(prefix="hosted-demo-")) / "intake.db"  # new and empty at every start
    service = build_service(config=config, db_path=db, parser="rule_stub")
    users = UserDirectory(config, os.environ)
    app = create_app(service, users=users, sealer=Sealer.from_environment(config.settings, os.environ))
    run_housekeeping_every(service, config.settings.web.housekeeping_minutes * 60)
    missing = ", ".join(users.missing) or "none"
    print(f"Hosted demo: parser {service.parser.base.name}, email off, dictation {config.settings.dictation.provider}, "
          f"demo reset route off, Simulate offline switch on. Accounts without a password (cannot sign in): {missing}. "
          f"Mock HMIS on {HMIS_HOST}:{HMIS_PORT} only. App on 0.0.0.0:{port}.", flush=True)
    try:
        uvicorn.run(app, host="0.0.0.0", port=port, proxy_headers=False, workers=1)  # forwarded headers via web.proxy only
    finally:
        child.kill()


if __name__ == "__main__":
    if "--mock-hmis-child" in sys.argv:
        run_mock_hmis_child()
    else:
        main()

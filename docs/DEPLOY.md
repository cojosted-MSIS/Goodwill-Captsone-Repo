# Hosted demo on Render: plan

> **Status: plan approved on Nov 30, 2026, with the decisions below. Being built.** Once approved, this file becomes the deployment guide, with the exact Render steps, the checklist, and how to take the demo down.

One Render **web service** runs the whole demo: the outreach app (public) and the mock HMIS (private, on the same machine). Synthetic data only. Nothing here is a production setup: production hosting, sign-in, and keys are open questions for Goodwill IT (IT-1 to IT-6 in `docs/QUESTIONS.md`).

## 1. One service, two processes, one public port

A new entry point, `scripts/serve_hosted.py`, is the Render start command. It:

1. Checks the environment and **refuses to start** if the sealing key or a required demo password is missing, naming the variable, never printing a value.
2. Starts the **mock HMIS** as a child process on **127.0.0.1:8765** only. It is never bound to `0.0.0.0`, so the public internet cannot reach it. Render exposes only the port in `PORT`.
3. Starts the **app** in the same process as the script, on **0.0.0.0:$PORT** (Render sets `PORT`; locally the default is 10000).
4. Stops the mock HMIS when the app stops, and stops the app if the mock HMIS dies, so Render restarts the whole service rather than leaving half of it running.

The app reads the mock HMIS's SQLite file through its read-only connection (`hmis_queries.database`), so both must run on the same machine. One service guarantees that.

## 2. A single process and a single instance

Sessions, sign-in lockout counts, the dictation rate limit, and Idempotency-Key waits live in memory, in one process (IT-3). So:

- **One** uvicorn worker (no `--workers`).
- **One** Render instance: no scaling, and no autoscaling (free and Starter instances do not autoscale anyway).
- A restart signs everyone out. That is expected for a demo.

## 3. Fresh synthetic data at every start

- The mock HMIS reloads `sample-data/hmis_seed.yaml` every time it starts (it already does: `MockHmisStore.reset()`), into `data/mock_hmis.db`.
- The app gets a **new, empty database** at every start (a fresh file in a temporary folder), so drafts, the audit, and sessions start empty.
- A new demo marker comes with the new database, so a phone or laptop that used the demo before clears what it saved the next time it connects (the existing demo-reset behavior).
- Render's disk is temporary, so a restart, a redeploy, or a free instance waking up after it sleeps **always resets the demo**. Nothing persists, by design.

## 4. Health check

A new route, `GET /healthz`, returns `200` with the body `ok` and nothing else: no data, no version, no demo marker, no session. It returns `503` if the mock HMIS is not answering on 127.0.0.1, so Render restarts the service. Render's health check path is `/healthz`.

## 5. Python, dependencies, build, and start

| Item | Value |
|---|---|
| Python | **3.13.14** (the version the tests run on), pinned with a `.python-version` file in the repo root, which Render reads. |
| Dependency file | A new `requirements-hosted.txt` with exact versions (`==`) of the runtime packages from the tested `.venv`: FastAPI, uvicorn, httpx, pydantic, PyYAML, python-dotenv, jsonschema, cryptography, and their dependencies. **No** pytest, faster-whisper, or model. |
| Build command | `pip install -r requirements-hosted.txt` |
| Start command | `python scripts/serve_hosted.py` |

The repo is not installed as a package: the app finds `ui/web/`, `config/`, and `sample-data/` relative to the checkout, so it runs from the repo folder, as it does locally.

## 6. Hosted configuration

A small overlay, `config/hosted.yaml`, read only by `serve_hosted.py` on top of `config/settings.yaml`:

| Setting | Hosted value | Why |
|---|---|---|
| Parser | `rule_stub` | No REALLMS key on the host, and none anywhere in the hosted config. `INTAKE_PARSER` is ignored by the hosted entry point. |
| Email channel | off | The web app only. |
| Demo mode | on: the demo accounts and the Demo only "Simulate offline" switch | See decision A below. |
| Dictation | `off` by default; one setting turns it on | See section 9. |
| Draft content views | off | Demo-only views of draft contents are not needed. |
| Cookies | `cookie_secure: true` | Always Secure on the host. |
| Retention | `demo` | As locally. |

A test checks that `config/hosted.yaml` and `render.yaml` hold no secret values, no key-shaped strings, and no REALLMS key, URL, or `LLM_*` variable.

## 7. Environment variables to set in Render (names only)

| Name | Required | What it is |
|---|---|---|
| `INTAKE_SEAL_PRIVATE_KEYS` | Yes | The private key that opens notes sealed on a device. Generate a new one for the host with `python scripts/make_seal_key.py --print-for-host` (a new option that prints the value once, for pasting into Render, and does not touch `.env`). Never reuse your local key. |
| `DEMO_PASSWORD_J_ALVAREZ` | Yes | The worker account. |
| `DEMO_PASSWORD_SUPERVISOR` | Yes | The supervisor account. |
| `DEMO_PASSWORD_STAFF` | Yes | The staff account. |
| `DEMO_PASSWORD_M_CHEN` | No | A second worker, for showing two workers on one device. Unset: that account cannot sign in. |
| `PYTHON_VERSION` | No | Only if Render ignores `.python-version`: `3.13.14`. |
| `PORT` | Set by Render | Do not set it yourself. |

**Never set** `LLM_API_KEY`, `LLM_BASE_URL`, `LLM_MODEL`, or `INTAKE_PARSER` on the host. `INTAKE_MATCH_KEY` is not needed: in demo mode a random one is made in memory at each start.

## 8. Cookies and the origin check behind Render's HTTPS proxy

Render ends HTTPS at its proxy and forwards plain HTTP to the service, with `X-Forwarded-Proto: https` and the original `Host` header (`<name>.onrender.com`).

- **Today this is a problem.** Uvicorn trusts forwarded headers only from 127.0.0.1, so behind Render the app would see `http`. With `cookie_secure: auto` the session cookie would then go out **without** the Secure flag. It would still work, because the browser talks HTTPS to Render, but it is wrong.
- **The fix:** the hosted entry point runs uvicorn with `proxy_headers=True` and `forwarded_allow_ips="*"`. That is safe only because Render's proxy is the only way in. The hosted config also sets `cookie_secure: true`, so the cookie is Secure even if a header were missing. `SameSite=Strict` and `HttpOnly` are unchanged.
- **The Host header is kept** by Render, and the app does not rewrite it.
- **The sign-out-device origin check** compares the `Origin` header's host (`<name>.onrender.com`) with the `Host` header (`<name>.onrender.com`). Behind Render they match, so an offline sign-out still finishes on reconnection, and a request from another site is still refused. The browser sends `Origin` on this same-origin POST, as it does locally. I will prove both cases with a test that sends Render-style headers to the hosted app: same host passes, another host gets 403. If Render ever rewrote `Host` to an internal name, the check would refuse every device sign-out; the test and the instructions name that symptom so it can be spotted.
- **HSTS** is sent only when the request came over HTTPS.

## 9. Dictation on the host

Off by default (`dictation.provider: off` in `config/hosted.yaml`), so the hosted demo needs no model download and no extra memory. The button says dictation is not set up, and Scenario G uses the typed text. Turning it on is one setting (`dictation.provider: local` in `config/hosted.yaml`) plus adding `faster-whisper==1.2.1` and `av==18.0.0` to the build. I will **measure the memory** it needs (the model loaded and one transcription running) and write the number here. On Render's free and Starter instances (512 MB), it may not fit next to the app. The first start would also download the 148 MB model, every time the disk resets.

## 10. Security headers and search engines

Added for every response (and the existing Content-Security-Policy, `nosniff`, and `no-referrer` stay on the app's files):

- `X-Robots-Tag: noindex, nofollow`, plus `<meta name="robots" content="noindex, nofollow">` in `index.html` and `offline.html`, and a `/robots.txt` that disallows everything.
- `Strict-Transport-Security: max-age=31536000` (over HTTPS only), `X-Frame-Options: DENY`, `Cross-Origin-Opener-Policy: same-origin`, and `Permissions-Policy: microphone=(self), camera=(), geolocation=(), payment=(), usb=()`.
- `/api` answers stay `Cache-Control: no-store`.

## 11. The always-on banner

Every screen shows, at the top and always visible: **"Demo with synthetic data. Do not enter real client information."** It is in the static app shell (`index.html`), so it shows offline, signed out, and for every role. A screen test checks it.

## 12. The service worker and the manifest over HTTPS

Both use relative paths (`start_url` and `scope` are `./`, the worker registers `sw.js` relative to `/app/`), and nothing names `http://` or `127.0.0.1`. Service workers and the Web Crypto API need a secure context: `localhost` counts locally, and Render's HTTPS with a valid certificate counts when hosted. I will add a check that the shell holds no absolute local address. I will also try the offline browser test over a local HTTPS proxy with a self-signed certificate. If Chrome refuses a service worker on a self-signed certificate even with test flags, I will say so; the real HTTPS check then happens once on Render, with a short checklist in this file.

## 13. Testing it locally like production

- `scripts/serve_hosted.py` run locally with `PORT` and the required variables set (random passwords and a new key, made by the test, never printed).
- The existing real-browser tests (offline, sync, demo reset, simulate offline, dictation-off state) and the web demo with `--auto`, pointed at the hosted entry point instead of the usual two-process setup.
- New tests: startup refuses each missing variable by name and never prints a value; the mock HMIS is not reachable on any address other than 127.0.0.1; `/healthz` returns only `ok`; a restart reloads the seed and empties the app's database; Render-style proxy headers give Secure cookies and the origin check passes for the same host and refuses another; the security headers, `noindex`, and the banner are present; the hosted config holds no secrets and no REALLMS key.

## 14. render.yaml (optional blueprint)

A `render.yaml` with the service type, runtime, region, plan, build and start commands, health check path, and every environment variable **by name with `sync: false`**, so Render asks you for the values and none is in the repo.

## 15. The live REALLMS test

`tests/test_llm_live.py` gets a `live_reallms` marker that is skipped unless asked for (`pytest -m live_reallms`), so the normal suite never calls the external service. Documented in the README.

## 16. Documents I will write after your OK

- The rest of this file: the exact Render dashboard steps (new web service from GitHub, repo and branch `deploy-demo`, region, instance type, build and start commands, environment variables by name, health check path, where to find the URL), how to make the sealing key and where to paste it, how to rotate or revoke everything afterward, how to take the service down, and a pre-publish checklist (synthetic data only, new passwords used nowhere else, no REALLMS key on the host, the link shared only with Mayer and the team).
- `docs/DEMO_SHEET.md`: a one-page sheet for Mayer, covering the link placeholder, the accounts with password placeholders, what to try as worker, supervisor, and staff, what is simulated, and that the first load can take about a minute and the demo resets when the service restarts.

## Decisions (approved Nov 30, 2026)

- **A. The demo reset on the host.** Today the Simulate offline switch exists only when the demo reset is on, and with the reset on, **any signed-in worker can reset the demo for everyone** (`POST /api/v1/demo/reset`). I recommend separating the two: a new setting `demo.simulate_offline_switch`, on for the host, with the reset route **off** on the host (a restart resets the demo anyway). The alternative is to keep both on and accept that a reviewer could reset the demo mid-session.
- **B. Instance type.** I recommend **Free** for a short review: it costs nothing, but it sleeps after about 15 minutes idle, and the first visit then takes about a minute (the sheet says so). **Starter** (paid) does not sleep. Both have 512 MB of memory, which is enough with dictation off.
- **C. Region.** I recommend **Ohio (US East)**, the closest region to Indianapolis.
- **D. `DEMO_PASSWORD_M_CHEN`.** Optional (second worker). I recommend leaving it unset unless you want to show two workers on one device.

**Approved:** A, separate the switch from the reset (switch on, reset route off on the host). B, Free. C, Ohio (US East). D, leave `DEMO_PASSWORD_M_CHEN` unset.

**Added at approval:**
1. Trusting the proxy's forwarded headers is an explicit setting, **off by default** and on only in the hosted config. It is not a general change.
2. The sign-in lockout and the per-address attempt limit must see the real client address from the proxy's forwarded header, not the proxy's own address for everyone, and a forwarded header a client writes itself must not let it dodge the limit or lock out others. Both are tested.

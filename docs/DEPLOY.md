# Hosted demo on Render

One Render **web service** runs the whole demo: the outreach app (public) and the mock HMIS (private, on the same machine). **Synthetic data only.** This is a demo, not a production setup: production hosting, sign-in, and keys are open questions for Goodwill IT (IT-1 to IT-6 in `docs/QUESTIONS.md`).

Contents: [how it works](#how-it-works) · [before you publish](#before-you-publish-checklist) · [set it up in Render](#set-it-up-in-render-step-by-step) · [check it after deploying](#check-it-after-deploying) · [dictation on the host](#dictation-on-the-host) · [rotate, revoke, and take it down](#after-the-demo-rotate-revoke-and-take-it-down) · [test it locally like production](#test-it-locally-like-production) · [decisions](#decisions-approved-nov-30-2026)

## How it works

**One service, two processes.** The start command, `python scripts/serve_hosted.py`:

1. Checks the environment and **refuses to start** if the sealing key or a required password is missing or invalid, or if a language model setting is present. It names the variable and never prints a value. It never reads `.env`.
2. Starts the **mock HMIS** as a child process on **127.0.0.1:8765 only**. The public internet cannot reach it: Render exposes only `PORT`. Its admin routes (failure switch, reset) are off. It uses its own file, `data/hosted_mock_hmis.db` (git-ignored), so running the hosted demo locally never changes the local demo's data.
3. Runs the **app** on **0.0.0.0:$PORT**. Render sets `PORT`; locally the default is 10000.
4. If the mock HMIS dies, the app stops, and Render restarts the whole service. If the app is killed, the mock HMIS exits too: it watches its parent.

**One process, one instance.** Sessions, sign-in lockout counts, the dictation rate limit, and Idempotency-Key waits are in memory. So the service runs one worker on one instance (the Free instance never scales). A restart signs everyone out.

**A fresh demo at every start.** The mock HMIS reloads `sample-data/hmis_seed.yaml`, and the app starts with a new, empty database. A new demo marker comes with it, so a phone or laptop that used the demo before clears what it saved the next time it connects. A restart, a redeploy, or the Free instance waking up after sleeping **always resets the demo**.

**Health check.** `GET /healthz` returns `200 ok` and nothing else (no data, no version, no session). It returns `503 unavailable` if the mock HMIS is not answering.

**The hosted configuration** is `config/hosted.yaml`, read only by `serve_hosted.py` on top of `config/settings.yaml`:

| Setting | On the host |
|---|---|
| Parser | `rule_stub`: no language model, no key. No REALLMS setting or key exists anywhere in the hosted files. |
| Email channel | off |
| Demo | the Demo only **Simulate offline** switch on; the **demo reset route off** (a restart resets the demo); draft content views off |
| Dictation | `off` (see [Dictation on the host](#dictation-on-the-host)) |
| Cookies | `cookie_secure: true` (always Secure), with `HttpOnly` and `SameSite=Strict` as everywhere |
| Proxy | `web.proxy.trust_forwarded: true` (only here; off by default everywhere else) |

**Behind Render's HTTPS proxy.** Render ends HTTPS and forwards plain HTTP with `X-Forwarded-For`, `X-Forwarded-Proto`, and the original `Host`.

- The app trusts those headers **only** because `config/hosted.yaml` turns on `web.proxy.trust_forwarded`. Everywhere else the setting is off, and the plain entry point (`python -m app`) also tells uvicorn not to read forwarded headers.
- **The client address** for the sign-in limits is one entry of `X-Forwarded-For`, counted **from the right** (`client_address_from_right`, 1 by default). Render reportedly appends to whatever arrived instead of replacing it, so the leftmost entries can be written by the client itself. Counting from the right means a client cannot choose its own address: it cannot dodge the per-address attempt limit, and it cannot spend someone else's. Tests prove both. If Render puts another proxy (Cloudflare) in front and the rightmost entry turns out to be that proxy's address, set `INTAKE_PROXY_CLIENT_FROM_RIGHT=2` (see [Check it after deploying](#check-it-after-deploying)).
- The per-username lockout (5 failures in 15 minutes) works on the username whatever the address. Anyone who knows a demo username can lock it for 15 minutes by failing 5 times. That is the existing design (IT-3); for the demo, keep the link to the team.
- **The scheme** is the rightmost `X-Forwarded-Proto`, so the app knows it is HTTPS: HSTS is sent, and cookies are Secure (they are Secure on the host in any case).
- **The offline sign-out origin check** compares the `Origin` host with the `Host` header. Render keeps `Host` as `<name>.onrender.com`, so they match: an offline sign-out still finishes on reconnection, and a request from another site gets 403. A test sends Render-style headers both ways. If every offline sign-out were refused with "This request must come from the app", it would mean `Host` was being rewritten; Render does not do that.

**Security headers** on every response: `X-Robots-Tag: noindex, nofollow`, `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, `Cross-Origin-Opener-Policy: same-origin`, `Permissions-Policy: microphone=(self), camera=(), geolocation=(), payment=(), usb=()`, and `Strict-Transport-Security` over HTTPS. The app's files keep their strict Content-Security-Policy, and `/api` answers stay `no-store`. `/robots.txt` disallows everything, and the pages carry `<meta name="robots" content="noindex, nofollow">`.

**The banner.** Every screen shows, always: **"Demo with synthetic data. Do not enter real client information."** It is in the static app shell, so it shows signed out, offline, and for every role.

**The service worker and the manifest** use only relative paths, and no file in the app names `http://`, `localhost`, or `127.0.0.1` (a test checks). Service workers and the Web Crypto API need a secure context: Render's HTTPS provides it. The production-like local test confirms the app installs and its service worker takes control; the one thing only Render can show is the same over a real certificate (step 3 of [Check it after deploying](#check-it-after-deploying)).

**Files:** `scripts/serve_hosted.py` (start command), `config/hosted.yaml` (hosted settings), `requirements-hosted.txt` (exact versions of the runtime packages the tests run on, no test tools and no dictation), `.python-version` (`3.13.14`), `render.yaml` (optional blueprint, no secret values), `app/proxy.py` (the proxy setting).

## Before you publish: checklist

- [ ] **Synthetic data only.** Nobody enters real client information, ever. The banner says so; say it again when you share the link.
- [ ] **New passwords**, made for this demo and **used nowhere else**: not your local `.env` passwords, not any personal or university password. Long and random (a password manager's generator, 20 or more characters).
- [ ] **A new sealing key** made for the host (below). Not your local `.env` key.
- [ ] **No language model key on the host.** Do not add `LLM_API_KEY`, `LLM_BASE_URL`, `LLM_MODEL`, `INTAKE_PARSER`, or `DICTATION_API_KEY` in Render. The service refuses to start if one is set. REALLMS is an IU-only service and is never used on the host.
- [ ] **The link goes only to Mayer and the team**, never in a public channel, slide, or repository. The site is `noindex`, but anyone with the link can open the sign-in page.
- [ ] **Passwords are shared separately from the link** (for example, the link by email and the passwords in person or by a separate message), and never in the repository.
- [ ] You know how to **take it down** afterward (below).

## Set it up in Render, step by step

You need a Render account, and Render's GitHub app allowed to read `cojosted-MSIS/Goodwill-Captsone-Repo`. The repository belongs to an organization, so the first time an organization owner may have to approve Render's access.

**1. Make the sealing key (on your laptop).** In the repository folder:

```bash
python scripts/make_seal_key.py --print-for-host
```

It prints a key ID and then one long line: the key. It is shown once and written to no file, and your `.env` is not changed. Keep the window open until you have pasted the line in step 3, then clear the terminal. Do not run it where the screen is recorded or shared, and do not paste the key into a chat, an email, or a file.

**2. Choose three new passwords**, one each for the worker (`j.alvarez`), the supervisor (`outreach.supervisor`), and staff (`outreach.staff`). Keep them in your password manager only.

**3. Create the web service** in the Render dashboard (https://dashboard.render.com):

1. Click **New** (top right), then **Web Service**.
2. Under **Git Provider**, choose GitHub and select **cojosted-MSIS/Goodwill-Captsone-Repo**. Click **Connect**.
3. Fill in the form:

   | Field | Value |
   |---|---|
   | Name | `outreach-notes-demo` (this becomes part of the URL; any name works) |
   | Project | leave empty, or put it in a project of your choice |
   | Language | **Python 3** |
   | Branch | **deploy-demo** |
   | Region | **Ohio (US East)** |
   | Root Directory | leave empty |
   | Build Command | `pip install -r requirements-hosted.txt` |
   | Start Command | `python scripts/serve_hosted.py` |
   | Instance Type | **Free** |

4. Under **Environment Variables**, click **Add Environment Variable** for each of these. Type the name exactly; paste the value; never put a value anywhere else.

   | Name | Value |
   |---|---|
   | `INTAKE_SEAL_PRIVATE_KEYS` | the key line from step 1 |
   | `DEMO_PASSWORD_J_ALVAREZ` | the worker password from step 2 |
   | `DEMO_PASSWORD_SUPERVISOR` | the supervisor password |
   | `DEMO_PASSWORD_STAFF` | the staff password |
   | `PYTHON_VERSION` | `3.13.14` (Render also reads `.python-version`; setting both is harmless) |

   Do **not** add `PORT` (Render sets it), `DEMO_PASSWORD_M_CHEN` (left unset on purpose), or anything starting with `LLM_`.

5. Open **Advanced**:
   - **Health Check Path**: `/healthz`
   - **Auto-Deploy**: **Off** (so a later push to the branch does not change the demo while Mayer is using it; deploy by hand with **Manual Deploy**)
   - Leave everything else as it is. Do not add a disk.

6. Click **Deploy Web Service** (or **Create Web Service**). The build takes a few minutes. The log ends with a line starting `Hosted demo: parser rule_stub, email off, dictation off, demo reset route off, Simulate offline switch on.` If it says `The hosted demo cannot start:`, it names the missing or wrong variable: fix it under **Environment** and click **Manual Deploy**, then **Deploy latest commit**.

**4. Find the URL.** It is at the top of the service's page, under the name: `https://outreach-notes-demo.onrender.com` (with your name). The app is at that address followed by `/app/`.

**Using the blueprint instead (optional).** `render.yaml` describes the same service. In the dashboard: **New**, then **Blueprint**, choose the repository and branch `deploy-demo`, and Render asks for each secret (they are marked `sync: false`, so no value is in the file). Then continue at step 4.

## Check it after deploying

1. **Health:** open `https://<your-url>/healthz`. It shows `ok`.
2. **Sign in and look around:** open `https://<your-url>/app/` and sign in as `j.alvarez`. The banner is at the top of every screen, and the Simulate offline switch (marked Demo only) is under the status line.
3. **HTTPS, the service worker, and offline:** in Chrome, open DevTools (F12), **Application** tab, **Service workers**: it shows `sw.js` as activated and running. Then **Network**, choose **Offline**: the status line says Offline, a note can be saved on the device, and back online it uploads by itself.
4. **The client address the limits use:** open `https://<your-url>/api/v1/client-address`. It shows `{"address": "..."}`. Compare it with your own public address (for example from a "what is my IP" search).
   - If it is **your** address, the setting is right.
   - If it is not yours, and is the same for everyone (a proxy's address, often starting `104.`, `172.64` to `172.71`, or `162.158`), add the variable `INTAKE_PROXY_CLIENT_FROM_RIGHT` with the value `2`, deploy again, and check again.
   - Spoofing check: from a terminal, `curl -H "X-Forwarded-For: 1.2.3.4" https://<your-url>/api/v1/client-address` must still show your real address, not `1.2.3.4`.
5. **The demo marker:** in Render, click **Manual Deploy**, then **Restart service** (or wait for the Free instance to sleep and wake). Sign in again: the drafts from before are gone. That is the expected reset.

## Dictation on the host

Off by default: the button says dictation is not set up, and Scenario G uses the typed text. Measured on this laptop:

| | App process (peak) | Mock HMIS | Total |
|---|---|---|---|
| Dictation off | about 90 MB | about 60 MB | **about 150 MB** |
| Dictation on (base model loaded, two 30-second clips) | about 415 MB | about 60 MB | **about 475 MB** |

Render's Free instance has 512 MB, so with dictation on it would run within about 40 MB of the limit and could be stopped for running out of memory. Turning it on needs an instance with **at least 1 GB** (Render's Standard type, 2 GB, is the next size up from Starter's 512 MB), and:

1. In `config/hosted.yaml`, set `dictation: provider: "local"`.
2. Add `faster-whisper==1.2.1` and `av==18.0.0` to `requirements-hosted.txt` (about 90 MB more to install).
3. Expect the first clip after every start to wait while the 148 MB model downloads (the disk is reset at every start).

The production speech-to-text provider is a separate decision (GW-20).

## After the demo: rotate, revoke, and take it down

- **To take it down:** in Render, open the service, **Settings**, scroll to the bottom, and click **Delete Web Service** (type the name to confirm). The URL stops working at once, and the data was never kept anyway. To pause instead, click **Suspend Web Service** on the same page; **Resume** brings it back as a fresh demo.
- **Revoke the passwords:** they exist only in Render's environment and your password manager. Deleting the service deletes them. Delete them from your password manager too, and never reuse them.
- **Revoke the sealing key:** it exists only in Render's environment. Deleting the service deletes it. Nothing else holds it, and no note sealed with it survives a restart.
- **Rotate during the demo** (if a password or the key may have leaked): change the value under **Environment** and save; Render redeploys, which also resets the demo and signs everyone out. For the key, run `python scripts/make_seal_key.py --print-for-host` again and replace the old value (there is no need to keep the old key: queued notes do not survive a restart).
- **Render's GitHub access:** if Render should not keep reading the repository, remove it under GitHub, **Settings**, **Applications** (for the organization, an owner does this).

## Test it locally like production

```bash
# The hosted entry point, as on Render (PORT and the variables from your environment, never .env):
PORT=10000 INTAKE_SEAL_PRIVATE_KEYS=... DEMO_PASSWORD_J_ALVAREZ=... DEMO_PASSWORD_SUPERVISOR=... DEMO_PASSWORD_STAFF=... python scripts/serve_hosted.py

# The web demo against it (passwords and key from .env; needs DEMO_PASSWORD_SUPERVISOR there too):
python scripts/demo.py --hosted --auto 0 --no-browser --exit --offline-method devtools

# The tests: the hosted config, the proxy and the sign-in limits, headers, and the start checks:
pytest tests/test_hosted.py
# Real Chrome through the real start command (banner, installable app, offline with DevTools and the switch,
# Confirm, client details, dictation off, supervisor and staff, cookies, storage, and the network checks):
pytest tests/test_hosted_browser.py
# Any other browser scenario through the hosted entry point:
INTAKE_BROWSER_ENTRY=hosted pytest tests/test_offline_browser.py
```

The older offline browser tests go offline by stopping and restarting the server. On the host, a restart is a new demo and the device clears itself (by design), so those scenarios do not apply there; `tests/test_hosted_browser.py` covers offline on the host with DevTools network emulation and the Demo only switch, which is how offline happens on a hosted demo.

## Decisions (approved Nov 30, 2026)

- **A.** The Simulate offline switch is separate from the demo reset: the switch is on, and the reset route is off on the host (a restart resets the demo). Locally, `--demo-reset` still turns on both.
- **B.** Instance type: Free (sleeps after about 15 minutes idle; the first visit then takes about a minute).
- **C.** Region: Ohio (US East).
- **D.** `DEMO_PASSWORD_M_CHEN` is left unset (that account cannot sign in on the host).
- Trusting the proxy's forwarded headers is an explicit setting, off by default and on only in the hosted config.
- The sign-in limits see the real client address behind the proxy, and a forwarded header written by a client cannot dodge them or spend someone else's; both are tested.

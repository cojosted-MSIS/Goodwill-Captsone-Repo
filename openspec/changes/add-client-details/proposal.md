# Change: Client details after a lookup

## Why
After a lookup, a worker on the street needs a little more than a name and a last contact to prepare a visit: the client's current enrollment, what is open, and what happened at the last few visits. Today the only way to see that is to open HMIS itself.

## What Changes
- **ADD** a Client details screen, opened by a worker from a lookup result, for that one client. It shows the full name, the date of birth, the current enrollment (project and start date), the quadrant, the last contact date, the open items, and the most recent case notes and services (date, type, and the note text), newest first, at most `client_details.recent_limit` (10). Never an SSN, not even the last four digits, and never any field not on this list.
- **This deliberately relaxes the "minimal replies" rule for one explicit, audited action** [TBC with Goodwill and Horizon House]. The four query results (briefing, lookup, status, watchlist) and the email query replies stay minimal and unchanged.
- Read-only, through fixed allowlisted views (`v_client_details`, `v_enrollment_details`, `v_case_notes`, and the existing ones) on the read-only connection. No free text and no SQL from the model. The views have no SSN column, and SSN digits written in a case note are hidden before it is shown.
- The same visibility rule: a hidden record, or a client outside the worker's project, reads exactly like one that does not exist.
- Workers only: supervisors and staff get 403. Every view is audited with the client ID only, never a returned value.
- `Cache-Control: no-store`. Nothing from the screen is cached, stored on the device, or sealed. It is unavailable offline, and the offline screen says so.
- Synthetic case notes and services in the mock HMIS seed, a demo scenario E4, and screenshots at phone and desktop size.

## Impact
- Code: `app/client_details.py`, `app/hmis_reader.py`, `app/core.py`, `app/web_api.py`, `app/audit_text.py`, `app/config_loader.py`, `mock_hmis/store.py`, `ui/web/screens.js`, `ui/web/app.js`, `ui/web/style.css`, `config/settings.yaml`, `config/mappings.yaml`, `sample-data/hmis_seed.yaml`.
- Rules: `CLAUDE.md` records the one exception to minimal replies. `docs/QUESTIONS.md` asks Goodwill and Horizon House whether it is allowed (GW-19).
- No change to writes: nothing writes to HMIS except Confirm, and the mock HMIS routes stay POST only.

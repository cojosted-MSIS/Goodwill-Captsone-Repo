# Design: Client details after a lookup

## The exception to minimal replies
The read-only queries answer with minimal data: no SSN, no date of birth, no case note text. This change makes one exception, on purpose: a worker who has looked a client up may press **Open client details** for that client. It is one explicit action, by a worker, for one client the worker's project can see, and it is audited. Whether this is allowed in production is [TBC with Goodwill and Horizon House] (`docs/QUESTIONS.md`, GW-19). The lookup, briefing, status, and watchlist results, and the email query replies, do not change.

## What it shows, and only that
`app/client_details.py` builds the answer from a fixed list (`ALLOWED`): the full name, the date of birth, the current enrollment (project label and start date), the quadrant, the last contact date, the open items, and the most recent case notes and services, newest first, at most `client_details.recent_limit` (10, from config). A case note shows its date, "Case note", and its text; a service shows its date and "Service: <type label>". The code asserts the answer has exactly these keys.

## No SSN, by construction
- The new views (`v_client_details`, `v_enrollment_details`, `v_case_notes`) have no SSN column, and the details queries do not read `v_clients`, the one view that has the last four digits. A test checks that the view definitions name no SSN column.
- A worker could have written digits in a case note. Before a note is shown, every full number, masked number (`***-**-1234`), possible full number, and "SSN ... 1234" mention (`shared.ssn.digits_in_text` in `config/mappings.yaml`) is replaced with "[SSN hidden]". A test scans every visible seeded client's answer for its SSN digits and for the words SSN and social.

## Read-only and fixed
The four new statements are fixed text in `app/hmis_reader.py`, with every value bound. They run on the read-only connection with the authorizer that allows only the allowlisted views. The client ID is checked against `hmis_queries.client_id_pattern` before anything runs; an ID in another format reads like no record. No model is involved.

## Visibility and roles
The client row is read with the same `visible_to IN ('all', project)` rule as every query. If it is not found (it does not exist, it is hidden, or it belongs to another project), nothing else is read, and the answer is the same 404 with the same words. Workers only (`reads_as_worker`): supervisors and staff get 403, and no session gets 401.

## Audit
Each request writes one audit event, `client_details`, under a `QRY-` reference, with the actor, the time, and the client ID only (or "not in the HMIS format"). Never a returned value, and not whether the client was found. Staff see it in the query log as "Opened client details for <ID>. Only the client ID is recorded, never what was shown."

## Not kept anywhere
Every `/api` answer is already `no-store`, and the service worker never caches `/api`. The screen is rendered from the answer and not kept in the page state, IndexedDB, or the sealed queue. Offline, `#/clients/<ID>` shows: "Client details need a connection. Nothing from this screen is kept on this device, so it cannot be shown offline."

## The mock HMIS
Enrollments gain a `project` column (the seeded enrollments take `default_project_id` from the seed; entered enrollments take their `project_id`). Case notes gain a `seeded` flag, so the test counts of entered records are unchanged. The seed adds synthetic case notes and services: Jordan Sample has 12 entries, more than the limit, so the limit shows.

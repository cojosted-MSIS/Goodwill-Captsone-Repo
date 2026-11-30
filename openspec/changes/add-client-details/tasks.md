## 1. Tests first
- [x] 1.1 No SSN in any answer (every visible seeded client, and digits written in a case note)
- [x] 1.2 403 for supervisors and staff, 401 without a session
- [x] 1.3 A hidden record and a client in another project read exactly like no record
- [x] 1.4 No-store, the audit holds the client ID only, the row limit, and nothing is written to HMIS
- [x] 1.5 The lookup, briefing, status, and watchlist answers are unchanged
- [x] 1.6 Screen tests: no email wording, labels, the offline message, and the link from a lookup result only

## 2. Build
- [x] 2.1 Fixed views and queries in the mock HMIS and the reader; `client_details.recent_limit` in config
- [x] 2.2 `GET /api/v1/clients/{client_id}/details`, workers only, audited with the client ID only
- [x] 2.3 The Client details screen with the existing tokens (cards, chips, 48 px targets), and the offline screen
- [x] 2.4 Synthetic case notes and services in the seed

## 3. Demo and docs
- [x] 3.1 Scenario E4 and screenshots at phone and desktop size
- [x] 3.2 Record the exception to minimal replies in the proposal, this design, `CLAUDE.md`, and `docs/QUESTIONS.md` [TBC with Goodwill and Horizon House]
- [x] 3.3 Full tests, the email demo, the web demo end to end with `--auto`, `openspec validate --all --strict`, and the secret scan

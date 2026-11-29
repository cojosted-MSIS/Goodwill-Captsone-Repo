# Change: Dictation

## Why
Outreach workers write notes standing on the street, often on a phone. Speaking a note is faster than typing it. The worker must still read and correct every word: Transcription can mishear names, dates, and numbers, so the review screen remains the safeguard.

## What Changes
- **ADD** a microphone button on the note screens. The worker records a clip (up to 120 seconds); the server turns it into text; the text goes into the note box for the worker to edit. Nothing is drafted or sent until the worker presses Draft my note.
- **ADD** `POST /api/v1/dictation`: workers only, with the session and its CSRF token, rate limited, at most 120 seconds and 5 MB. The audio is handled in memory only: never written to disk, stored, logged, audited, cached by the service worker, or put in IndexedDB. The answer is the transcript text only, `no-store`.
- The transcript passes through the same SSN masking and refusal as typed text before it is returned. A refused transcript returns "Nothing was saved. Please say only the last four digits." and no text.
- A provider setting: `local` (default, faster-whisper on the server, model size `base` or `small`), `hosted` (an OpenAI-compatible service, off unless configured; whether audio may leave the server is [TBC with Goodwill]), and `off`.
- Offline, the button is disabled: "Dictation needs a connection. You can type your note now." Offline dictation goes in `docs/FUTURE.md`.
- The audit records a dictation event with the duration in seconds and the character count only.
- faster-whisper is an optional dependency (`pip install -e .[dictation]`), recorded in `docs/DEPENDENCIES.md`. It is not installed until the project owner approves the download.

## Impact
- Code: `app/dictation.py`, `app/web_api.py`, `app/api.py`, `app/config_loader.py`, `app/audit_text.py`, `config/settings.yaml`, `pyproject.toml`, `ui/web/app.js`, `ui/web/screens.js`, `ui/web/style.css`.
- Demo: Scenario G, with typed text to paste if the room is noisy. Screenshots of the microphone states.
- Docs: HANDOFF, FUTURE, QUESTIONS (where audio may be processed, whether a hosted provider is allowed, accuracy on names and numbers, consent), DEPENDENCIES.
- Nothing writes to HMIS except Confirm. The model never writes SQL. Speech to text drafts nothing.

## 1. Tests first
- [x] 1.1 A fake provider: the answer is the text only, no-store, nothing drafted
- [x] 1.2 Limits: 5 MB, 120 seconds, audio types only, empty clips, the rate limit
- [x] 1.3 401 without a session, 403 for supervisors and staff and without the CSRF token
- [x] 1.4 No file written after success or failure; no audio or transcript in the logs; the audit holds seconds and characters only
- [x] 1.5 The SSN masking and refusal apply to the transcript
- [x] 1.6 Screen tests for every microphone state: labels, no email wording, the offline message
- [x] 1.7 One real transcription of a synthetic clip, skipped with a clear message when faster-whisper is not installed

## 2. Build
- [x] 2.1 `app/dictation.py`: providers (local, hosted, off), in-memory transcription, the checks
- [x] 2.2 `GET` and `POST /api/v1/dictation`
- [x] 2.3 The microphone panel and recorder in the web app
- [x] 2.4 faster-whisper as an optional dependency, with licenses in `docs/DEPENDENCIES.md`
- [x] 2.5 Install faster-whisper and download the `base` model (approved Nov 29, 2026); pin PyAV 18.0.0, which faster-whisper 1.2.1 needs
- [x] 2.6 A real-browser test: Chrome's fake microphone fed from a synthetic WAV, record, stop, transcribe, the words in the note box, nothing stored; and the SSN refusal

## 3. Demo and docs
- [x] 3.1 Scenario G with typed fallback text, and screenshots of the microphone states
- [x] 3.2 HANDOFF, FUTURE (offline dictation and its security questions), QUESTIONS, DEPENDENCIES
- [x] 3.3 Full tests, the email demo, the web demo end to end with `--auto`, `openspec validate --all --strict`, and the secret scan

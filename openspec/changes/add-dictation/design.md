# Design: Dictation

## Flow
1. On a note screen, the worker presses **Dictate your note**. The browser asks for the microphone (only on localhost or HTTPS).
2. While recording, the panel shows a timer ("Recording 0:12 of 2:00") and **Stop recording**. It stops by itself at 120 seconds.
3. The clip (WebM/Opus where supported) is sent once to `POST /api/v1/dictation` with the session's CSRF token. The panel says "Turning your words into text".
4. The text is added to the note box. The panel says: "Done. Your words were added to the note below. Dictation can mishear names, dates, and numbers. Check them in your note, and again on the draft."
5. The worker edits and presses **Draft my note**, which goes through the usual SSN checks, sealing, and review. Dictation never drafts or sends anything.

States: checking, ready, recording, transcribing, done, failed (with a plain reason), denied (the microphone is blocked, with how to allow it), offline, and unavailable (not set up on the server, or no secure connection). Every control is a real button, at least 48 px, with a status line read out by screen readers.

## The audio is never kept
- Browser: the clip is held in page memory, sent once, and dropped. It is discarded when the worker leaves the screen, goes offline, signs out, or closes the page. It is never put in IndexedDB, local storage, or the sealed queue; the service worker never handles `/api`.
- Server: the body is read into memory with a running size check (5 MB); faster-whisper decodes it from memory (`io.BytesIO`), so no file is written. A test fails if any file is opened for writing or any temporary file is made during a request, after success or failure. Errors are logged by type only. The audio and the transcript are never in the audit.

## Checking the transcript
The transcript goes through `app/ssn_guard.guard`, the same as typed text: a full number is masked to its last four digits (and the app shows the same notice as for typed text), and an SSN in another form is refused. A refused transcript returns 422 with "Nothing was saved. Please say only the last four digits." and no text. A clip longer than 120 seconds by the provider's own measure, or with no words, returns no text.

## Limits and roles
Workers only (`writes_as_worker`: session plus CSRF token; supervisors and staff get 403; no session gets 401). Audio types only (415 otherwise). 5 MB (413) and 120 seconds. `dictation.clips_per_window` clips per worker per `dictation.window_minutes` (429 with Retry-After), in memory for one process.

## Providers
- `local` (default): faster-whisper with `dictation.local.model_size` (`base`, about 148 MB, or `small`, about 486 MB), int8 on the CPU, English. The model downloads once, on first use, into the Hugging Face cache (`%USERPROFILE%\.cache\huggingface\hub`) unless `download_root` is set. Without the package, dictation is unavailable and the app says so.
- `hosted`: an OpenAI-compatible `/audio/transcriptions` endpoint. Off unless `base_url`, `model`, and the key (`DICTATION_API_KEY`, from the environment only) are all set. Whether audio may leave the server is [TBC with Goodwill].
- `off`: no dictation.

## The production provider
The production speech-to-text provider is chosen by Goodwill and DeveloperTown with Goodwill IT (GW-20): for example a self-hosted model on Goodwill's own servers, or a vendor under an agreement that covers client data. If a hosted service is used, the audio of a worker describing a neighbor leaves Goodwill's control. The `dictation.provider` setting and the provider adapter (`app/dictation.py`, one small class per provider behind the same interface) make the swap a configuration change rather than a rewrite: an OpenAI-compatible service needs only `dictation.hosted` and its key; any other API needs one new adapter class, and nothing else changes.

## Accuracy
Transcription can mishear names, dates, and numbers, so the review screen remains the safeguard. Names are the weakest point; dates and numbers can come out in words or with the wrong digits. Nothing a worker dictates reaches HMIS without the draft review and Confirm.

## Audit
One event per clip, `dictation`, under a `DIC-` reference: the worker, the time, the duration in seconds, and the character count of the returned text (0 when nothing was returned). Nothing else.

## ADDED Requirements

### Requirement: Dictate a note
The web application SHALL let a signed-in worker dictate a note on the note screens. The transcript SHALL go into the note box for the worker to edit, and nothing SHALL be drafted or sent until the worker presses Draft my note. The microphone button SHALL show clear states (ready, recording with a timer and a stop button, transcribing, done or failed), explain a blocked microphone in plain language, and be usable by keyboard with large tap targets.

#### Scenario: A worker dictates
- **WHEN** a worker records a clip and stops
- **THEN** the words appear in the note box for the worker to edit
- **AND** no draft exists until the worker presses Draft my note

#### Scenario: Offline
- **WHEN** the device is offline
- **THEN** the button is disabled with "Dictation needs a connection. You can type your note now."

### Requirement: Transcribe without keeping the audio
`POST /api/v1/dictation` SHALL accept a clip only from a signed-in worker with the session's CSRF token, within the rate limit, at most 120 seconds and 5 MB. The audio SHALL be processed in memory and never stored, logged, audited, cached, or written to the device. The answer SHALL be the transcript text only, with `Cache-Control: no-store`. The audit SHALL record the duration in seconds and the character count only.

#### Scenario: Roles
- **WHEN** a request has no session, or comes from a supervisor or staff member
- **THEN** the server answers 401 or 403 and transcribes nothing

#### Scenario: Too large
- **WHEN** a clip is larger than 5 MB
- **THEN** the server answers 413 and transcribes nothing

#### Scenario: Nothing left behind
- **WHEN** a clip is transcribed, or fails
- **THEN** no file holds the audio, and no log or audit holds the audio or the transcript

### Requirement: Check the transcript like typed text
The server SHALL pass the transcript through the same SSN masking and refusal as typed text before returning it. A refused transcript SHALL return "Nothing was saved. Please say only the last four digits." and no transcript text.

#### Scenario: A full SSN is spoken
- **WHEN** the transcript holds a full SSN in another form than the masked pattern
- **THEN** the answer is the refusal message and holds no transcript text

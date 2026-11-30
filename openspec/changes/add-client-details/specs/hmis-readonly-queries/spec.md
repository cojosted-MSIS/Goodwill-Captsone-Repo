## ADDED Requirements

### Requirement: Client details after a lookup
The web application SHALL let a signed-in worker open a Client details screen for one client from a lookup result. It SHALL show only the full name, the date of birth, the current enrollment (project and start date), the quadrant, the last contact date, the open items, and the most recent case notes and services (date, type, and note text), newest first, at most the configured number. It SHALL never show an SSN, not even the last four digits.

#### Scenario: A worker opens client details
- **WHEN** a worker opens Client details for a client their project can see
- **THEN** the screen shows the allowed fields and at most the configured number of recent case notes and services, newest first
- **AND** no SSN digits appear, even ones written in a case note

#### Scenario: A hidden client
- **WHEN** a worker opens Client details for a hidden client or a client outside their project
- **THEN** the answer is exactly the same as for a client that does not exist

#### Scenario: Supervisors and staff
- **WHEN** a supervisor or staff member asks for client details
- **THEN** the server answers 403 and shows nothing

### Requirement: Read client details only through fixed views
Client details SHALL be read only through fixed allowlisted views on the read-only connection, with no free text and no SQL from the model. This relaxes the minimal-replies rule for one explicit, audited action [TBC with Goodwill and Horizon House]; the four query results and the email query replies SHALL stay minimal.

#### Scenario: The other answers are unchanged
- **WHEN** a worker asks a briefing, lookup, status, or watchlist question
- **THEN** the answer holds no date of birth, case note text, or full last name

### Requirement: Audit and keep nothing from client details
The system SHALL audit every Client details view with the client ID only, never a returned value. Its answers SHALL be `Cache-Control: no-store`, and nothing from the screen SHALL be cached, stored on the device, or sealed. The screen SHALL be unavailable offline, and the offline screen SHALL say so.

#### Scenario: A view is audited
- **WHEN** a worker opens Client details
- **THEN** the audit holds the worker, the time, and the client ID, and nothing that was shown

#### Scenario: Offline
- **WHEN** the worker opens Client details with no connection
- **THEN** the app says client details need a connection and that nothing from the screen is kept on the device

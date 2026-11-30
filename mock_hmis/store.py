"""Records held by the mock HMIS, in a SQLite database.

This stands in for HMIS's own database. The entry routes write to it through this class.
Nothing in the HTTP service reads it back. The intake system reads it only through the
read-only views below (see app/hmis_reader.py), on a connection that cannot write, which
stands in for read-only SQL access to the real HMIS [TBC with CHIP and the HMIS
administrator].

Synthetic seed data (sample-data/hmis_seed.yaml) is loaded on start and on reset.
Clients entered through the interface start at the client prefix plus 000001.
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
import tempfile
import threading
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import yaml

from .rules import IdPrefixes

DEFAULT_SEED = Path(__file__).resolve().parent.parent / "sample-data" / "hmis_seed.yaml"

# Views the intake system may read. Anything else is refused by its read-only connection.
READ_VIEWS = ("v_clients", "v_contacts", "v_id_documents", "v_housing_assessments", "v_enrollments", "v_services",
              "v_client_details", "v_enrollment_details", "v_case_notes")

SCHEMA = """
PRAGMA journal_mode = WAL;
CREATE TABLE IF NOT EXISTS clients (
    client_id TEXT PRIMARY KEY, first_name TEXT, last_name TEXT, date_of_birth TEXT, ssn_last4 TEXT,
    name_key TEXT, fields TEXT NOT NULL, visible_to TEXT NOT NULL DEFAULT 'all', seeded INTEGER NOT NULL DEFAULT 0,
    entered_date TEXT
);
CREATE TABLE IF NOT EXISTS enrollments (
    enrollment_id TEXT PRIMARY KEY, client_id TEXT NOT NULL, fields TEXT NOT NULL,
    visible_to TEXT NOT NULL DEFAULT 'all', entry_date TEXT, exit_date TEXT, seeded INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS ce_enrollments (
    ce_enrollment_id TEXT PRIMARY KEY, client_id TEXT NOT NULL, fields TEXT NOT NULL,
    visible_to TEXT NOT NULL DEFAULT 'all'
);
CREATE TABLE IF NOT EXISTS contacts (
    id INTEGER PRIMARY KEY, client_id TEXT NOT NULL, contact_date TEXT NOT NULL, quadrant TEXT,
    visible_to TEXT NOT NULL DEFAULT 'all'
);
CREATE TABLE IF NOT EXISTS id_documents (
    id INTEGER PRIMARY KEY, client_id TEXT NOT NULL, doc_type TEXT NOT NULL, status TEXT NOT NULL,
    status_date TEXT NOT NULL, visible_to TEXT NOT NULL DEFAULT 'all'
);
CREATE TABLE IF NOT EXISTS housing_assessments (
    id INTEGER PRIMARY KEY, client_id TEXT NOT NULL, status TEXT NOT NULL, status_date TEXT NOT NULL,
    visible_to TEXT NOT NULL DEFAULT 'all'
);
CREATE TABLE IF NOT EXISTS case_notes (
    case_note_id TEXT PRIMARY KEY, client_id TEXT NOT NULL, note_date TEXT, case_note TEXT, fields TEXT NOT NULL,
    visible_to TEXT NOT NULL DEFAULT 'all', seeded INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS services (
    service_id TEXT PRIMARY KEY, client_id TEXT NOT NULL, service_date TEXT, service_type TEXT, quadrant TEXT,
    fields TEXT NOT NULL, visible_to TEXT NOT NULL DEFAULT 'all', seeded INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS counters (name TEXT PRIMARY KEY, value INTEGER NOT NULL);
"""

# Recreated on every start, so an older database file gets the current views.
VIEWS = """
DROP VIEW IF EXISTS v_clients;
CREATE VIEW v_clients AS
    SELECT client_id, first_name, substr(last_name, 1, 1) AS last_initial, name_key, date_of_birth, ssn_last4,
           entered_date, visible_to
    FROM clients;
DROP VIEW IF EXISTS v_contacts;
CREATE VIEW v_contacts AS
    SELECT client_id, contact_date, quadrant, visible_to FROM contacts;
DROP VIEW IF EXISTS v_id_documents;
CREATE VIEW v_id_documents AS
    SELECT client_id, doc_type, status, status_date, visible_to FROM id_documents;
DROP VIEW IF EXISTS v_housing_assessments;
CREATE VIEW v_housing_assessments AS
    SELECT client_id, status, status_date, visible_to FROM housing_assessments;
DROP VIEW IF EXISTS v_enrollments;
CREATE VIEW v_enrollments AS
    SELECT client_id, entry_date, exit_date, visible_to FROM enrollments;
DROP VIEW IF EXISTS v_services;
CREATE VIEW v_services AS
    SELECT client_id, service_date, service_type, visible_to FROM services;
-- Client details (add-client-details): the full name and date of birth, never an SSN column.
DROP VIEW IF EXISTS v_client_details;
CREATE VIEW v_client_details AS
    SELECT client_id, first_name, last_name, date_of_birth, visible_to FROM clients;
DROP VIEW IF EXISTS v_enrollment_details;
CREATE VIEW v_enrollment_details AS
    SELECT client_id, project, entry_date, exit_date, visible_to FROM enrollments;
DROP VIEW IF EXISTS v_case_notes;
CREATE VIEW v_case_notes AS
    SELECT client_id, note_date, case_note, visible_to FROM case_notes;
"""

# Columns added after the first release, for database files made before them.
ADDED_COLUMNS = {
    "clients": [("entered_date", "TEXT")],
    "enrollments": [("entry_date", "TEXT"), ("exit_date", "TEXT"), ("seeded", "INTEGER NOT NULL DEFAULT 0"), ("project", "TEXT")],
    "services": [("seeded", "INTEGER NOT NULL DEFAULT 0")],
    "case_notes": [("seeded", "INTEGER NOT NULL DEFAULT 0")],
}

TABLES = ("clients", "enrollments", "ce_enrollments", "contacts", "id_documents", "housing_assessments", "case_notes",
          "services", "counters")


def name_key(first: Any, last: Any) -> str | None:
    """First and last name without case, spacing, or punctuation, for exact matching."""
    if not first or not last:
        return None
    return re.sub(r"[^a-z]", "", f"{first}{last}".lower()) or None


class MockHmisStore:
    def __init__(self, prefixes: IdPrefixes, db_path: str | Path | None = None,
                 seed_path: Path | None = DEFAULT_SEED, today: date | None = None) -> None:
        self._prefixes = prefixes
        if db_path is None:  # a private file per instance, so tests never share records
            fd, name = tempfile.mkstemp(prefix="mock-hmis-", suffix=".db")
            os.close(fd)
            db_path = name
        self.db_path = str(db_path)
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self._seed_path = seed_path
        self._today = today
        self._lock = threading.RLock()
        self._db = sqlite3.connect(self.db_path, check_same_thread=False)
        self._db.executescript(SCHEMA)
        for table, columns in ADDED_COLUMNS.items():
            have = {row[1] for row in self._db.execute(f"PRAGMA table_info({table})")}
            for name, kind in columns:
                if name not in have:
                    self._db.execute(f"ALTER TABLE {table} ADD COLUMN {name} {kind}")
        self._db.executescript(VIEWS)
        self.reset()

    # setup

    def reset(self) -> None:
        """Delete every record, restart the ID counter, and load the seed data again."""
        with self._lock, self._db:
            for table in TABLES:
                self._db.execute(f"DELETE FROM {table}")
            if self._seed_path is not None:
                self._load_seed(yaml.safe_load(Path(self._seed_path).read_text(encoding="utf-8")) or {})

    def _load_seed(self, data: dict) -> None:
        today = self._today or date.today()
        default_project = data.get("default_project_id")

        def day(days_ago: int) -> str:
            return (today - timedelta(days=int(days_ago))).isoformat()

        for c in data.get("clients", []):
            visible = c.get("visible_to", "all")
            dob = str(c["date_of_birth"])
            fields = {"first_name": c["first_name"], "last_name": c["last_name"], "date_of_birth": dob}
            entered = day(c.get("entered_days_ago", 365))
            self._db.execute(
                "INSERT INTO clients (client_id, first_name, last_name, date_of_birth, ssn_last4, name_key, fields,"
                " visible_to, seeded, entered_date) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1, ?)",
                (c["id"], c["first_name"], c["last_name"], dob, c.get("ssn_last4"),
                 name_key(c["first_name"], c["last_name"]), json.dumps(fields), visible, entered))
            # One program enrollment from the day the record was entered; exited when the seed says so.
            exited = c.get("exited_days_ago")
            self._db.execute(
                "INSERT INTO enrollments (enrollment_id, client_id, fields, visible_to, entry_date, exit_date, seeded, project)"
                " VALUES (?, ?, '{}', ?, ?, ?, 1, ?)",
                (f"SEED-E-{c['id'][-6:]}", c["id"], visible, entered, day(exited) if exited is not None else None,
                 c.get("project_id", default_project)))
            for n, note in enumerate(c.get("case_notes", [])):
                self._db.execute(
                    "INSERT INTO case_notes (case_note_id, client_id, note_date, case_note, fields, visible_to, seeded)"
                    " VALUES (?, ?, ?, ?, '{}', ?, 1)",
                    (f"SEED-N-{c['id'][-6:]}-{n}", c["id"], day(note["days_ago"]), note["text"], visible))
            for n, s in enumerate(c.get("services", [])):
                self._db.execute(
                    "INSERT INTO services (service_id, client_id, service_date, service_type, quadrant, fields,"
                    " visible_to, seeded) VALUES (?, ?, ?, ?, ?, '{}', ?, 1)",
                    (f"SEED-S-{c['id'][-6:]}-{n}", c["id"], day(s["days_ago"]), s["service_type"], s.get("quadrant"),
                     visible))
            for k in c.get("contacts", []):
                self._db.execute("INSERT INTO contacts (client_id, contact_date, quadrant, visible_to) VALUES (?, ?, ?, ?)",
                                 (c["id"], day(k["days_ago"]), k.get("quadrant"), visible))
            for d in c.get("id_documents", []):
                self._db.execute(
                    "INSERT INTO id_documents (client_id, doc_type, status, status_date, visible_to) VALUES (?, ?, ?, ?, ?)",
                    (c["id"], d["doc_type"], d["status"], day(d["days_ago"]), visible))
            for h in c.get("housing_assessments", []):
                self._db.execute(
                    "INSERT INTO housing_assessments (client_id, status, status_date, visible_to) VALUES (?, ?, ?, ?)",
                    (c["id"], h["status"], day(h["days_ago"]), visible))

    def _next_id(self, prefix: str) -> str:
        """The next identifier from one counter shared by every entry, skipping seeded IDs."""
        while True:
            self._db.execute("INSERT INTO counters VALUES ('entry', 1) ON CONFLICT(name) DO UPDATE SET value = value + 1")
            (value,) = self._db.execute("SELECT value FROM counters WHERE name = 'entry'").fetchone()
            candidate = f"{prefix}-{value:06d}"
            if not self._db.execute("SELECT 1 FROM clients WHERE client_id = ?", (candidate,)).fetchone():
                return candidate

    # entry operations (the HTTP service is the only caller)

    def add_client(self, fields: dict[str, Any]) -> str:
        with self._lock, self._db:
            client_id = self._next_id(self._prefixes.client)
            self._db.execute(
                "INSERT INTO clients (client_id, first_name, last_name, date_of_birth, ssn_last4, name_key, fields,"
                " entered_date) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (client_id, fields.get("first_name"), fields.get("last_name"), fields.get("date_of_birth"),
                 fields.get("ssn_last4"), name_key(fields.get("first_name"), fields.get("last_name")),
                 json.dumps(fields, default=str), (self._today or date.today()).isoformat()))
            return client_id

    def has_client(self, client_id: str) -> bool:
        with self._lock:
            return self._db.execute("SELECT 1 FROM clients WHERE client_id = ?", (client_id,)).fetchone() is not None

    def has_program_enrollment(self, client_id: str) -> bool:
        with self._lock:
            return self._db.execute("SELECT 1 FROM enrollments WHERE client_id = ?", (client_id,)).fetchone() is not None

    def add_enrollment(self, client_id: str, fields: dict[str, Any]) -> str:
        with self._lock, self._db:
            enrollment_id = self._next_id(self._prefixes.enrollment)
            self._db.execute("INSERT INTO enrollments (enrollment_id, client_id, fields, entry_date, project) VALUES (?, ?, ?, ?, ?)",
                             (enrollment_id, client_id, json.dumps(fields, default=str),
                              str(fields["enrollment_date"]) if fields.get("enrollment_date") else None, fields.get("project_id")))
            return enrollment_id

    def add_ce_enrollment(self, client_id: str, fields: dict[str, Any]) -> str:
        with self._lock, self._db:
            ce_id = self._next_id(self._prefixes.ce_enrollment)
            self._db.execute("INSERT INTO ce_enrollments (ce_enrollment_id, client_id, fields) VALUES (?, ?, ?)",
                             (ce_id, client_id, json.dumps(fields, default=str)))
            # The Coordinated Entry contact becomes a contact record, with the quadrant the entry
            # carries [TBC with CHIP: the real HMIS may have no place for a quadrant on a contact].
            if fields.get("information_date"):
                self._db.execute("INSERT INTO contacts (client_id, contact_date, quadrant) VALUES (?, ?, ?)",
                                 (client_id, str(fields["information_date"]), fields.get("service_area")))
            return ce_id

    def add_case_note(self, client_id: str, fields: dict[str, Any]) -> str:
        with self._lock, self._db:
            note_id = self._next_id(self._prefixes.case_note)
            self._db.execute(
                "INSERT INTO case_notes (case_note_id, client_id, note_date, case_note, fields) VALUES (?, ?, ?, ?, ?)",
                (note_id, client_id, fields.get("note_date"), fields.get("case_note"), json.dumps(fields, default=str)))
            return note_id

    def add_service(self, client_id: str, fields: dict[str, Any]) -> str:
        """A service, and the contact it records (with its quadrant), so briefings see the visit."""
        with self._lock, self._db:
            service_id = self._next_id(self._prefixes.service)
            self._db.execute(
                "INSERT INTO services (service_id, client_id, service_date, service_type, quadrant, fields)"
                " VALUES (?, ?, ?, ?, ?, ?)",
                (service_id, client_id, fields.get("service_date"), fields.get("service_type"), fields.get("service_area"),
                 json.dumps(fields, default=str)))
            if fields.get("service_date"):
                self._db.execute("INSERT INTO contacts (client_id, contact_date, quadrant) VALUES (?, ?, ?)",
                                 (client_id, str(fields["service_date"]), fields.get("service_area")))
            return service_id

    def has_case_note(self, case_note_id: str) -> bool:
        with self._lock:
            return self._db.execute("SELECT 1 FROM case_notes WHERE case_note_id = ?", (case_note_id,)).fetchone() is not None

    def has_service(self, service_id: str) -> bool:
        with self._lock:
            return self._db.execute("SELECT 1 FROM services WHERE service_id = ?", (service_id,)).fetchone() is not None

    def update_case_note(self, case_note_id: str, fields: dict[str, Any]) -> str:
        with self._lock, self._db:
            self._db.execute("UPDATE case_notes SET note_date = ?, case_note = ?, fields = ? WHERE case_note_id = ?",
                             (fields.get("note_date"), fields.get("case_note"), json.dumps(fields, default=str), case_note_id))
            return case_note_id

    def update_service(self, service_id: str, fields: dict[str, Any]) -> str:
        with self._lock, self._db:
            self._db.execute(
                "UPDATE services SET service_date = ?, service_type = ?, quadrant = ?, fields = ? WHERE service_id = ?",
                (fields.get("service_date"), fields.get("service_type"), fields.get("service_area"),
                 json.dumps(fields, default=str), service_id))
            return service_id

    def entry_fields(self, table: str, entry_id: str) -> dict[str, Any] | None:
        """The stored fields of a case note or service. For in-process tests only; no route returns it."""
        key = {"case_notes": "case_note_id", "services": "service_id"}[table]
        with self._lock:
            row = self._db.execute(f"SELECT fields FROM {table} WHERE {key} = ?", (entry_id,)).fetchone()
        return json.loads(row[0]) if row else None

    def possible_duplicate(self, match_on: list[str], fields: dict[str, Any]) -> bool:
        """True when an existing client matches on every match field. Blank values never match."""
        wanted = [_normalize(fields.get(name)) for name in match_on]
        if any(v is None for v in wanted):
            return False
        with self._lock:
            rows = self._db.execute("SELECT fields FROM clients").fetchall()
        return any([_normalize(json.loads(r[0]).get(name)) for name in match_on] == wanted for r in rows)

    def counts(self) -> dict[str, int]:
        """Totals of records entered through the interface (not the seed). For in-process tests only."""
        with self._lock:
            one = lambda sql: self._db.execute(sql).fetchone()[0]  # noqa: E731
            return {
                "clients": one("SELECT COUNT(*) FROM clients WHERE seeded = 0"),
                "enrollments": one("SELECT COUNT(*) FROM enrollments WHERE seeded = 0"),
                "ce_enrollments": one("SELECT COUNT(*) FROM ce_enrollments"),
            }

    def update_counts(self) -> dict[str, int]:
        """Totals of case notes and services entered for existing clients. For in-process tests only."""
        with self._lock:
            return {"case_notes": self._db.execute("SELECT COUNT(*) FROM case_notes WHERE seeded = 0").fetchone()[0],
                    "services": self._db.execute("SELECT COUNT(*) FROM services WHERE seeded = 0").fetchone()[0]}

    def close(self) -> None:
        with self._lock:
            self._db.close()


def _normalize(value: Any) -> Any:
    if value is None or value == "":
        return None
    return value.strip().lower() if isinstance(value, str) else value

"""Client details after a lookup (add-client-details).

A worker who has looked a client up may open one screen about that client. This deliberately relaxes
the minimal-replies rule for one explicit, audited action [TBC with Goodwill and Horizon House]. What it
may show is this list and nothing else: the full name, the date of birth, the current enrollment
(project and start date), the quadrant, the last contact date, the open items, and the most recent case
notes and services (date, type, and the note text), newest first, at most `client_details.recent_limit`.
Never an SSN, not even the last four digits: the views have no SSN column, and SSN digits written in a
case note are hidden before the text is shown.

Read-only, through fixed allowlisted views on the read-only connection (app/hmis_reader.py). No free
text and no SQL from the model. A record the worker's project cannot see reads exactly like one that does
not exist. Every view is audited with the client ID only, never a returned value. Nothing is cached,
kept, or sealed: the answer is shown once.
"""

from __future__ import annotations

import re
from datetime import date

from .config_loader import AppConfig
from .hmis_reader import ClientDetails
from .queries import QUADRANT_LABELS
from .review import display

NOT_FOUND = "No client was found with this client ID."
HIDDEN = "[SSN hidden]"
ALLOWED = ("client_id", "name", "date_of_birth", "enrollment", "quadrant", "last_contact", "open_items", "recent", "recent_limit")


def hide_ssn(text: str | None, config: AppConfig) -> str | None:
    """A case note's text with every SSN hidden: full numbers, masked numbers, and SSN digits, even only the last four."""
    if not text:
        return text
    ssn = config.mappings.shared.ssn
    text = re.sub(ssn.any_full_number, HIDDEN, text)
    text = re.sub(ssn.digits_in_text, HIDDEN, text, flags=re.IGNORECASE)
    return re.sub(ssn.possible_full_number, HIDDEN, text, flags=re.IGNORECASE)


def _day(iso: str | None) -> str | None:
    if not iso:
        return None
    try:
        return f"{date.fromisoformat(str(iso)[:10]):%m/%d/%Y}"
    except ValueError:
        return None


def project_label(config: AppConfig, project_id: str | None) -> str | None:
    if not project_id:
        return None
    return next((p.label for p in config.programs.projects.values() if p.project_id == project_id), project_id)


def view(d: ClientDetails, config: AppConfig) -> dict:
    """The screen's data: exactly the allowed fields."""
    recent = [{"date": _day(r.on),
               "type": "Case note" if r.kind == "case_note" else f"Service: {display(config, 'service_type', r.service_type)}" if r.service_type else "Service",
               "note": hide_ssn(r.text, config) if r.kind == "case_note" else None}
              for r in d.recent]
    out = {
        "client_id": d.client_id,
        "name": " ".join(p for p in (d.first_name, d.last_name) if p) or None,
        "date_of_birth": _day(d.date_of_birth),
        "enrollment": {"project": project_label(config, d.project), "start_date": _day(d.enrolled_on)} if d.project or d.enrolled_on else None,
        "quadrant": QUADRANT_LABELS.get(d.quadrant or "", None),
        "last_contact": _day(d.last_contact),
        "open_items": list(d.open_items),
        "recent": recent,
        "recent_limit": config.settings.client_details.recent_limit,
    }
    assert tuple(out) == ALLOWED
    return out

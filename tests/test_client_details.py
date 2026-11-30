"""add-client-details: the Client details screen after a lookup.

Specs: openspec/changes/add-client-details/specs/hmis-readonly-queries/spec.md. Read-only through fixed
allowlisted views, workers only, a hidden record reads exactly like none, audited with the client ID
only, no-store, never an SSN, and at most the configured number of recent entries. Synthetic data only.
"""

from __future__ import annotations

import json
import re

import pytest
import yaml

from app.client_details import ALLOWED, hide_ssn
from app.hmis_reader import READ_VIEWS
from mock_hmis.store import DEFAULT_SEED

from .conftest import REPO_ROOT

DETAILS = "/api/v1/clients/{}/details"
SEED = yaml.safe_load(DEFAULT_SEED.read_text(encoding="utf-8"))
VISIBLE = [c for c in SEED["clients"] if c.get("visible_to", "all") == "all"]


def details(web, client_id: str, user: str = "j.alvarez"):
    return web.as_user(user).get(DETAILS.format(client_id))


def store(web):
    return web.intake.hmis.app.state.store


# What it shows


def test_a_worker_sees_the_allowed_fields_and_nothing_else(web):
    out = details(web, "HMIS-C-000101")
    assert out.status_code == 200
    body = out.json()
    assert tuple(body) == ALLOWED
    assert body["name"] == "Jordan Sample" and body["date_of_birth"] == "06/12/1979"
    assert body["enrollment"]["project"] == "Horizon House Street Outreach (demo placeholder)" and body["enrollment"]["start_date"]
    assert body["quadrant"] == "SW" and body["last_contact"]
    assert body["open_items"] == ["ID document pending", "housing assessment scheduled"]
    for row in body["recent"]:
        assert set(row) == {"date", "type", "note"}


def test_recent_entries_are_newest_first_with_case_note_text(web):
    recent = details(web, "HMIS-C-000101").json()["recent"]
    dates = [tuple(int(x) for x in (r["date"][6:], r["date"][:2], r["date"][3:5])) for r in recent]
    assert dates == sorted(dates, reverse=True)
    assert recent[0]["type"] == "Case note" and "hygiene kit" in recent[0]["note"]
    assert any(r["type"].startswith("Service: ") and r["note"] is None for r in recent)


def test_recent_entries_stop_at_the_configured_limit(web):
    limit = web.intake.config.settings.client_details.recent_limit
    jordan = next(c for c in SEED["clients"] if c["id"] == "HMIS-C-000101")
    assert len(jordan["case_notes"]) + len(jordan["services"]) > limit  # the seed has more than the limit
    body = details(web, "HMIS-C-000101").json()
    assert len(body["recent"]) == limit and body["recent_limit"] == limit


def test_the_limit_comes_from_config():
    text = (REPO_ROOT / "config" / "settings.yaml").read_text(encoding="utf-8")
    assert re.search(r"client_details:\n(?:#.*\n)*\s+recent_limit: 10", text)


def test_entries_the_system_made_appear_too(web):
    store(web).add_case_note("HMIS-C-000102", {"note_date": "2026-10-07", "case_note": "Visit entered through the app. Gave socks."})
    recent = details(web, "HMIS-C-000102").json()["recent"]
    assert recent[0]["note"] == "Visit entered through the app. Gave socks."


# Never an SSN


def test_no_response_holds_an_ssn(web):
    w = web.as_user("j.alvarez")
    for c in VISIBLE:
        out = w.get(DETAILS.format(c["id"]))
        assert out.status_code == 200, c["id"]
        text = out.text.lower()
        assert "ssn" not in text and "social" not in text, c["id"]
        if c.get("ssn_last4"):
            assert c["ssn_last4"] not in out.text, c["id"]


def test_ssn_digits_written_in_a_case_note_are_hidden(web):
    for i, note in enumerate(("SSN ends 3302, confirmed with Casey.", "Her social is 123-45-6789.", "Last four 3302 checked.",
                              "Number on the card: ***-**-3302.", "Wrote 123456789 by mistake.", "ssn: 3302")):
        store(web).add_case_note("HMIS-C-000102", {"note_date": f"2026-10-0{i + 1}", "case_note": note})
    out = details(web, "HMIS-C-000102")
    assert "3302" not in out.text and "6789" not in out.text and "123456789" not in out.text
    assert out.text.count("[SSN hidden]") >= 6


def test_hiding_keeps_ordinary_numbers():
    from app.config_loader import load_config

    config = load_config()
    assert hide_ssn("Gave 2 bus passes for 10/14. Room 1204.", config) == "Gave 2 bus passes for 10/14. Room 1204."
    assert hide_ssn("SSN ends 4821.", config) == "[SSN hidden]."


def test_the_details_views_have_no_ssn_column():
    from mock_hmis.store import VIEWS

    for name in ("v_client_details", "v_enrollment_details", "v_case_notes"):
        assert name in READ_VIEWS
        definition = VIEWS.split(f"CREATE VIEW {name} AS", 1)[1].split(";", 1)[0]
        assert "ssn" not in definition.lower(), name


# Visibility


def test_a_hidden_record_reads_exactly_like_no_record(web):
    w = web.as_user("j.alvarez")
    hidden, other_project, nobody = (w.get(DETAILS.format(cid)) for cid in ("HMIS-C-000111", "HMIS-C-000122", "HMIS-C-999999"))
    assert hidden.status_code == other_project.status_code == nobody.status_code == 404
    assert hidden.json() == other_project.json() == nobody.json()
    assert "Hidden record" not in hidden.text and "Drew" not in hidden.text


def test_an_id_in_another_format_reads_like_no_record(web):
    w = web.as_user("j.alvarez")
    assert w.get(DETAILS.format("drop table")).json() == w.get(DETAILS.format("HMIS-C-999999")).json()


# Roles


@pytest.mark.parametrize("user", ["outreach.supervisor", "outreach.staff"])
def test_supervisors_and_staff_get_403(web, user):
    out = details(web, "HMIS-C-000101", user)
    assert out.status_code == 403 and "Jordan" not in out.text


def test_no_session_gets_401(web):
    out = web.new_client().get(DETAILS.format("HMIS-C-000101"))
    assert out.status_code == 401 and "Jordan" not in out.text


# Cache and audit


@pytest.mark.parametrize("client_id", ["HMIS-C-000101", "HMIS-C-000111"])
def test_answers_are_no_store(web, client_id):
    assert details(web, client_id).headers["cache-control"] == "no-store"


def test_each_view_is_audited_with_the_client_id_only(web):
    details(web, "HMIS-C-000101")
    details(web, "HMIS-C-000111")
    events = [e for e in web.intake.service.query_log() if e["event"] == "client_details"]
    assert [e["client_id"] for e in events] == ["HMIS-C-000101", "HMIS-C-000111"]
    extra = {k for e in events for k in e} - {"ref", "event", "at", "actor", "query_type", "client_id"}
    assert extra == set(), extra
    text = json.dumps(events)
    for value in ("Jordan", "Sample", "1979", "library", "Horizon House", "SW", "ID document"):
        assert value not in text, value


def test_staff_see_the_view_in_the_query_log_without_values(web):
    details(web, "HMIS-C-000101")
    log = web.as_user("outreach.staff").get("/api/v1/staff/queries").json()
    row = next(e for e in log if e["event"] == "client_details")
    assert "HMIS-C-000101" in row["what"] and "Only the client ID is recorded" in row["what"] and "Jordan" not in json.dumps(log)


def test_nothing_is_written_to_hmis(web):
    before = (store(web).counts(), store(web).update_counts())
    details(web, "HMIS-C-000101")
    assert (store(web).counts(), store(web).update_counts()) == before


# The other answers stay minimal


def test_lookup_and_the_other_queries_are_unchanged(web):
    w = web.as_user("j.alvarez")
    lookup = w.post("/api/v1/queries/lookup", json={"client_id": "HMIS-C-000101"}).json()["result"]
    row = lookup["groups"][0]["rows"][0]
    assert set(row) == {"client_id", "name", "last_contact", "quadrant", "detail"} and row["name"] == "Jordan S."
    for kind, body in (("briefing", {"quadrant": "SW"}), ("no-contact", {}), ("lookup", {"client_id": "HMIS-C-000101"}),
                       ("status", {"client_id": "HMIS-C-000101", "status_type": "id_document"})):
        text = w.post(f"/api/v1/queries/{kind}", json=body).text
        for word in ("1979", "hygiene", "Sample\"", "Horizon House Street Outreach", "Case note"):
            assert word not in text, (kind, word)

"""add-dictation: dictation end to end in real Chrome, with a fake microphone fed from a synthetic WAV file.

Runs tests/browser/dictation.mjs twice against a real app server with the real local model: a visit note,
which must be recorded, stopped, transcribed, and put in the note box; and a spoken full SSN, which must be
refused with no text anywhere. Then checks local and session storage, IndexedDB, the service worker cache,
every request, and the server log for the audio or the transcript, as the offline tests do. Skipped when
faster-whisper is not installed, or Chrome or Node is missing. Synthetic data only.
"""

from __future__ import annotations

import json

import pytest

from app.dictation import DICTATION_REFUSED, LocalWhisper

from .conftest import REPO_ROOT
from .test_offline_browser import SHELL_PATHS, run_scenario, without_setup

FIXTURES = REPO_ROOT / "tests" / "fixtures"
VISIT_WORDS = ("hygiene", "water")  # the clip says: "Visit with Jordan Sample. Gave water and a hygiene kit."


def needs_model() -> None:
    if not LocalWhisper.installed():
        pytest.skip("faster-whisper is not installed: run `pip install -e .[dictation]` for the dictation browser tests")


@pytest.fixture(scope="module")
def visit(tmp_path_factory):
    needs_model()
    return run_scenario("dictation.mjs", tmp_path_factory.mktemp("dictation-visit"), wav=str(FIXTURES / "dictation_visit.wav"), seconds=6)


@pytest.fixture(scope="module")
def refused(tmp_path_factory):
    needs_model()
    return run_scenario("dictation.mjs", tmp_path_factory.mktemp("dictation-ssn"), wav=str(FIXTURES / "dictation_ssn.wav"), seconds=9)


def everything_stored(out: dict) -> str:
    """What the browser kept, without the setup's random key and stamp, which may hold any digits by chance."""
    return json.dumps(without_setup(out["stored"]))


# Record, stop, transcribe, and the words in the note box


def test_the_panel_starts_ready(visit):
    assert "Dictate your note" in visit[0]["ready_text"]


def test_recording_shows_a_timer_and_a_stop_button(visit):
    out = visit[0]
    assert "Stop recording" in out["recording_text"] and "Recording 0:" in out["timer_text"] and "of 2:00" in out["timer_text"]


def test_the_transcript_appears_in_the_note_box(visit):
    out = visit[0]
    assert out["final_state"] == "done", out.get("final_text")
    box = out["note_box"].lower()
    assert all(word in box for word in VISIT_WORDS), out["note_box"]
    assert "mishear names, dates, and numbers" in out["final_text"]


def test_nothing_is_drafted_until_draft_my_note(visit):
    out = visit[0]
    assert out["drafts_after"] == []
    assert [r for r in out["requests"] if r["method"] == "POST"] == [{"url": r["url"], "method": "POST", "type": r["type"], "body": ""}
                                                                        for r in out["requests"] if r["url"].endswith("/api/v1/dictation")]


def test_the_clip_is_sent_once_as_audio(visit):
    posts = [r for r in visit[0]["requests"] if r["url"].endswith("/api/v1/dictation") and r["method"] == "POST"]
    assert len(posts) == 1 and posts[0]["type"].startswith("audio/")


def test_no_transcript_or_audio_is_stored_in_the_browser(visit):
    out = visit[0]
    text = everything_stored(out).lower()
    for word in (*VISIT_WORDS, "jordan"):
        assert word not in text, word
    assert out["stored"]["local"] == {} and out["stored"]["session"] == {}
    assert not any("dictation" in k.lower() or "audio" in k.lower() for k in out["stored"]["idb"])
    assert all(set(urls) <= SHELL_PATHS for urls in out["stored"]["cache"].values())


def test_no_other_request_carries_the_transcript(visit):
    for r in visit[0]["requests"]:
        assert not any(word in (r["body"] or "").lower() for word in VISIT_WORDS), r["url"]


def test_the_server_log_holds_no_transcript_or_audio(visit):
    log = visit[1]
    assert "POST /api/v1/dictation" in log  # the request is in the log, by its path only
    assert not any(word in log.lower() for word in (*VISIT_WORDS, "jordan sample"))
    for marker in ("RIFF", "WAVE", "OpusHead", "Eß£", "webm;codecs"):  # WAV, Opus, and WebM signatures
        assert marker not in log, marker


def test_no_content_security_violations(visit, refused):
    assert visit[0]["violations"] == [] and refused[0]["violations"] == []


# The SSN refusal, in a real browser


def test_a_spoken_full_ssn_is_refused_with_no_text(refused):
    out = refused[0]
    assert out["final_state"] == "failed" and DICTATION_REFUSED in out["final_text"]
    assert out["note_box"] == ""


def test_the_refused_digits_are_nowhere(refused):
    out, log, _ = refused
    for digits in ("7891", "234.567", "234 56"):
        assert digits not in out["note_box"] and digits not in out["page_text"] and digits not in everything_stored(out), digits
    assert "7891" not in log and "social security" not in log.lower()
    assert out["drafts_after"] == []

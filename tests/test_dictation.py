"""add-dictation: speech to text into the note box.

Specs: openspec/changes/add-dictation/specs/web-application/spec.md. Most tests use a fake provider; one
real transcription test uses a short synthetic clip and is skipped when faster-whisper is not installed.
The audio stays in memory: no file is written, nothing is logged or audited but seconds and characters,
and the transcript gets the same SSN masking and refusal as typed text. Synthetic data only.
"""

from __future__ import annotations

import builtins
import json
import logging
import tempfile
from dataclasses import dataclass, field

import pytest

from app import dictation as d
from app.config_loader import load_config

from .conftest import REPO_ROOT, Web

URL = "/api/v1/dictation"
CLIP = b"\x1aE\xdf\xa3" + b"synthetic-audio-bytes" * 50  # not real audio: the fake provider never decodes it
SPOKEN = "Met Kim Placeholder near the library. Gave water and a hygiene kit."
FIXTURE = REPO_ROOT / "tests" / "fixtures" / "dictation_sample.wav"


@dataclass
class FakeProvider:
    text: str = SPOKEN
    seconds: float = 6.0
    fail: bool = False
    name: str = "fake"
    calls: list = field(default_factory=list)

    def transcribe(self, audio: bytes, content_type: str) -> d.Heard:
        self.calls.append((len(audio), content_type))
        if self.fail:
            raise d.DictationFailed("bad clip")
        return d.Heard(self.text, self.seconds)


def make_web(intake, provider) -> Web:
    return Web(intake, dictation=provider)


@pytest.fixture
def fake():
    return FakeProvider()


@pytest.fixture
def dweb(intake, fake) -> Web:
    return make_web(intake, fake)


def post(client, body=CLIP, content_type="audio/webm", **headers):
    return client.post(URL, content=body, headers={"Content-Type": content_type, **headers})


def events(web, name="dictation"):
    return [e for e in web.intake.store.audit_events_for_prefix("DIC-") if e["event"] == name]


# The transcript


def test_the_answer_is_the_transcript_text_only(dweb, fake):
    out = post(dweb.as_user("j.alvarez"))
    assert out.status_code == 200 and out.json() == {"text": SPOKEN, "masked": 0}
    assert fake.calls == [(len(CLIP), "audio/webm")]


def test_nothing_is_drafted_or_sent(dweb):
    post(dweb.as_user("j.alvarez"))
    assert dweb.intake.store.drafts() == [] and dweb.intake.store.all_pending() == []


def test_the_answer_is_no_store(dweb):
    assert post(dweb.as_user("j.alvarez")).headers["cache-control"] == "no-store"


def test_a_full_ssn_in_the_transcript_is_masked_like_typed_text(intake):
    web = make_web(intake, FakeProvider(text="Kim said her SSN is 123-45-6789."))
    body = post(web.as_user("j.alvarez")).json()
    assert "123-45" not in body["text"] and "***-**-6789" in body["text"] and body["masked"] == 1


def test_an_ssn_in_another_form_is_refused_with_no_text(intake):
    web = make_web(intake, FakeProvider(text="Her social is 234 56 7891, she said."))
    out = post(web.as_user("j.alvarez"))
    assert out.status_code == 422 and out.json() == {"detail": "Nothing was saved. Please say only the last four digits."}
    assert "7891" not in out.text and "social" not in out.text.lower()
    assert events(web)[-1]["characters"] == 0


def test_nothing_heard(intake):
    out = post(make_web(intake, FakeProvider(text="  ")).as_user("j.alvarez"))
    assert out.status_code == 422 and "No words were heard" in out.json()["detail"]


# Limits


def test_a_clip_over_the_size_limit_is_refused(intake):
    fake = FakeProvider()
    web = make_web(intake, fake)
    big = b"x" * (web.intake.config.settings.dictation.max_bytes + 1)
    out = post(web.as_user("j.alvarez"), big)
    assert out.status_code == 413 and "too large" in out.json()["detail"] and fake.calls == []


def test_the_limits_are_120_seconds_and_5_mb():
    s = load_config().settings.dictation
    assert s.max_seconds == 120 and s.max_bytes == 5 * 1024 * 1024 and s.provider == "local" and s.local.model_size == "base"


def test_a_clip_over_the_time_limit_returns_no_text(intake):
    out = post(make_web(intake, FakeProvider(seconds=130)).as_user("j.alvarez"))
    assert out.status_code == 422 and "too long" in out.json()["detail"] and SPOKEN not in out.text


def test_only_audio_is_accepted(dweb):
    assert post(dweb.as_user("j.alvarez"), content_type="application/json").status_code == 415


def test_an_empty_clip_is_refused(dweb):
    assert post(dweb.as_user("j.alvarez"), b"").status_code == 400


def test_too_many_clips_are_rate_limited(intake):
    web = make_web(intake, FakeProvider())
    c = web.as_user("j.alvarez")
    allowed = web.intake.config.settings.dictation.clips_per_window
    assert all(post(c).status_code == 200 for _ in range(allowed))
    out = post(c)
    assert out.status_code == 429 and int(out.headers["retry-after"]) >= 1


# Who may dictate


def test_no_session_gets_401(dweb, fake):
    assert post(dweb.new_client()).status_code == 401 and fake.calls == []


@pytest.mark.parametrize("user", ["outreach.supervisor", "outreach.staff"])
def test_supervisors_and_staff_get_403(dweb, fake, user):
    assert post(dweb.as_user(user)).status_code == 403 and fake.calls == []


def test_a_missing_csrf_token_gets_403(dweb, fake):
    c = dweb.as_user("j.alvarez")
    del c.headers["X-CSRF-Token"]
    assert post(c).status_code == 403 and fake.calls == []


# Off, or not set up


def test_off_means_unavailable(intake):
    web = Web(intake, dictation=False)
    c = web.as_user("j.alvarez")
    assert c.get(URL).json() == {"available": False, "max_seconds": 120}
    out = post(c)
    assert out.status_code == 503 and "type your note" in out.json()["detail"]


def test_the_status_says_available(dweb):
    assert dweb.as_user("j.alvarez").get(URL).json() == {"available": True, "max_seconds": 120}


def test_providers_from_config(monkeypatch):
    config = load_config()
    s = config.settings
    off = config.model_copy(update={"settings": s.model_copy(update={"dictation": s.dictation.model_copy(update={"provider": "off"})})})
    assert d.build_provider(off) is None
    hosted = config.model_copy(update={"settings": s.model_copy(update={"dictation": s.dictation.model_copy(update={"provider": "hosted"})})})
    assert d.build_provider(hosted, env={}) is None  # off unless configured
    monkeypatch.setattr(d.LocalWhisper, "installed", staticmethod(lambda: False))
    assert d.build_provider(config) is None
    monkeypatch.setattr(d.LocalWhisper, "installed", staticmethod(lambda: True))
    assert isinstance(d.build_provider(config), d.LocalWhisper)


def test_a_failed_transcription_says_so_plainly(intake):
    web = make_web(intake, FakeProvider(fail=True))
    out = post(web.as_user("j.alvarez"))
    assert out.status_code == 422 and "could not be turned into text" in out.json()["detail"]


# Never kept


def watch_writes(monkeypatch) -> list[str]:
    """Record every file opened for writing, and refuse every temporary file, from now on."""
    written: list[str] = []
    real_open = builtins.open

    def watched_open(file, mode="r", *args, **kwargs):
        if any(m in str(mode) for m in "wax+"):
            written.append(str(file))
        return real_open(file, mode, *args, **kwargs)

    def refuse(*args, **kwargs):
        written.append("a temporary file")
        raise AssertionError("dictation made a temporary file")

    for name in ("mkstemp", "NamedTemporaryFile", "TemporaryFile", "SpooledTemporaryFile", "mkdtemp"):
        monkeypatch.setattr(tempfile, name, refuse)
    monkeypatch.setattr(builtins, "open", watched_open)
    return written


@pytest.mark.parametrize("fail", [False, True])
def test_no_audio_is_written_to_disk_after_success_or_failure(intake, monkeypatch, fail):
    c = make_web(intake, FakeProvider(fail=fail)).as_user("j.alvarez")
    written = watch_writes(monkeypatch)
    out = post(c)
    monkeypatch.undo()
    assert out.status_code == (422 if fail else 200)
    assert written == []


@pytest.mark.parametrize("fail", [False, True])
def test_no_audio_or_transcript_in_the_logs(intake, caplog, fail):
    caplog.set_level(logging.DEBUG)
    web = make_web(intake, FakeProvider(fail=fail))
    post(web.as_user("j.alvarez"))
    text = caplog.text + json.dumps([r.args for r in caplog.records], default=str)
    assert SPOKEN not in text and "synthetic-audio-bytes" not in text and "Placeholder" not in text


def test_the_audit_keeps_seconds_and_characters_only(dweb):
    post(dweb.as_user("j.alvarez"))
    (e,) = events(dweb)
    assert e["seconds"] == 6 and e["characters"] == len(SPOKEN) and e["actor"] == "j.alvarez"
    assert set(e) - {"ref", "at", "event", "actor"} == {"seconds", "characters"}
    assert "Placeholder" not in json.dumps(dweb.intake.store.audit_events_for_prefix(""))


def test_the_service_worker_never_caches_dictation():
    sw = (REPO_ROOT / "ui" / "web" / "sw.js").read_text(encoding="utf-8")
    assert "/api" in sw  # it names /api only to leave it alone
    app = (REPO_ROOT / "ui" / "web" / "app.js").read_text(encoding="utf-8")
    block = app[app.index("const RECORDING_TYPES"):app.index('// Demo only: the "Simulate offline" switch.')]
    assert "indexedDB" not in block and "device." not in block and "localStorage" not in block and "console." not in block


# The real model (optional)


def test_a_real_transcription_of_a_synthetic_clip():
    if not d.LocalWhisper.installed():
        pytest.skip("faster-whisper is not installed: run `pip install -e .[dictation]` to try the real model (it downloads about 148 MB the first time)")
    config = load_config()
    provider = d.build_provider(config)
    out = d.transcribe(provider, FIXTURE.read_bytes(), "audio/wav", config)
    words = (out.text or "").lower()
    assert "water" in words and "hygiene" in words, out.text
    assert 1 <= out.seconds <= 10

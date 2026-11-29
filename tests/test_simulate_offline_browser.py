"""fix-offline-demo-step: the demo-only "Simulate offline" switch, in real Chrome.

Runs tests/browser/simulate_offline.mjs twice against a real app server: with the demo mode on, the
switch is there, labeled Demo only, and makes the page behave as offline (a note is saved on the device,
no request leaves the page, and the note uploads when the switch is turned off). With the demo mode off,
the switch is absent from every screen. Synthetic data only.
"""

from __future__ import annotations

import pytest

from .conftest import REPO_ROOT
from .test_offline_browser import NOTE, SENTINEL, run_scenario


@pytest.fixture(scope="module")
def demo_on(tmp_path_factory):
    return run_scenario("simulate_offline.mjs", tmp_path_factory.mktemp("simulate-on"), app_args=["--demo-reset"], demo=True)


@pytest.fixture(scope="module")
def demo_off(tmp_path_factory):
    return run_scenario("simulate_offline.mjs", tmp_path_factory.mktemp("simulate-off"), demo=False)


def test_the_switch_is_absent_without_the_demo_mode(demo_off):
    out = demo_off[0]
    assert out["present"] is False
    for name in ("sign_in_html", "home_html", "html_#/new", "html_#/queries"):
        assert "simulate-offline" not in out[name] and "Simulate offline" not in out[name] and "Demo only" not in out[name], name


def test_the_switch_is_never_in_the_shell():
    shell = (REPO_ROOT / "ui" / "web" / "index.html").read_text(encoding="utf-8")
    assert "simulate-offline" not in shell and "Simulate offline" not in shell


def test_the_switch_is_there_and_labeled_demo_only_with_the_demo_mode(demo_on):
    out = demo_on[0]
    assert out["present"] is True
    assert "Demo only" in out["label"] and "Simulate offline: Off" in out["label"]
    assert out["target_height"] >= 48


def test_the_switch_makes_the_page_behave_as_offline(demo_on):
    out = demo_on[0]
    assert out["checked_on"] == "true"
    assert "You are offline" in out["text_offline"] or "You can write notes now" in out["text_offline"]
    assert out["button_offline"] == "Save on this device"
    assert "Saved on device" in out["saved_text"] and out["rows_offline"] == ["saved"]


def test_nothing_leaves_the_page_while_simulated(demo_on):
    assert demo_on[0]["requests_while_simulated"] == []


def test_turning_it_off_uploads_the_note(demo_on):
    out = demo_on[0]
    assert out["checked_off"] == "false" and out["rows_after"] == ["uploaded"]


def test_no_note_text_in_the_log(demo_on):
    assert SENTINEL not in demo_on[1] and NOTE not in demo_on[1]


def test_no_content_security_violations(demo_on, demo_off):
    assert demo_on[0]["violations"] == [] and demo_off[0]["violations"] == []

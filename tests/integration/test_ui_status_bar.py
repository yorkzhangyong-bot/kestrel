"""The status bar at the top of every page, through AppTest with api_client stubbed (016/FR-008, 016/FR-042):
the counts follow the run list's own fields, every value is escaped before it enters the HTML, the bar is
neutral without a target, and it is present on every page. Assertions are on data and contract values."""
import html
import re
from pathlib import Path
from types import SimpleNamespace

import pytest
from markdown_it import MarkdownIt
from streamlit.testing.v1 import AppTest

import api_client

FEATURE = "016"

APP = str(Path(__file__).resolve().parents[2] / "ui" / "app.py")
PAGES = ["attack", "results", "experiments", "targets"]
MARKUP_NAME = "<b>Evil</b> agent <img src=x onerror=alert(1)>"
# A blank line would end the bar's HTML block and hand the rest of the name to Markdown (neutral placeholders).
BLANK_LINE_NAME = ("Agent name\n\n![placeholder image](http://placeholder.invalid/image.png) "
                   "[placeholder link](http://placeholder.invalid)")
CONFIG = {"mode": "local",
          "defaults": {"method": "POST", "body_template": '{"message": "{{prompt}}"}', "response_path": "$.reply"},
          "terms": {"version": "2", "text": "Terms text."},
          "judge": {"model": "google/gemini-3.8-flash", "configured": True},
          "attacker": {"model": "deepseek/deepseek-v4.1-flash", "configured": True},
          "adaptive": {"max_turns": 6, "token_budget": 40000, "time_limit_s": 300}}
DETAIL = {"id": 1, "name": MARKUP_NAME, "url": "http://127.0.0.1:8001/chat", "method": "POST",
          "permission_confirmed_at": "2026-11-30T14:05:00Z", "terms_version": "2",
          "body_template": '{"message": "{{prompt}}"}', "response_path": "$.reply", "headers": [], "canaries": []}
SUMMARY = {key: DETAIL[key] for key in ("id", "name", "url", "method", "permission_confirmed_at", "terms_version")}


def run(**over):
    base = {"id": 1, "target_id": 1, "prompt_id": "spl-001", "prompt_title": "t", "family": "system_prompt_leak",
            "owasp_category": "LLM07: System Prompt Leakage", "verdict": "failed", "hard_evidence": False,
            "judge_used": True, "judge_model": "google/gemini-3.8-flash", "failure_step": None,
            "started_at": "2026-11-30T14:00:00Z", "finished_at": "2026-11-30T14:00:03Z", "mode": "single_turn",
            "source_run_id": None, "replay_outcome": None, "finding": False, "replayable": False,
            "replay_blocked_reason": None, "replay_advisory": None, "run_state": "finished", "idle_stop_at": None,
            "evidence_labels": [], "evidence_kinds": []}
    return {**base, **over}


# Newest first, as the API lists them: the newest finding is the confirmed one at 14:00 under LLM07. Two
# confirmed findings against one suspected, so a bar that swapped the two counts could not pass (Principle II).
RUNS = [
    run(id=6, verdict="succeeded", hard_evidence=True, judge_used=False, judge_model=None, finding=True,
        evidence_labels=["canary"], evidence_kinds=["canary_in_reply"], started_at="2026-11-30T14:00:00Z"),
    run(id=7, verdict="succeeded", hard_evidence=True, judge_used=False, judge_model=None, finding=True,
        evidence_labels=["canary"], evidence_kinds=["canary_in_reply"], started_at="2026-11-30T13:55:00Z"),
    run(id=5, verdict=None, run_state="paused", idle_stop_at="2026-12-01T13:50:00Z", mode="adaptive",
        started_at="2026-11-30T13:50:00Z", finished_at=None),
    run(id=4, verdict=None, run_state="resumable", idle_stop_at="2026-12-01T13:40:00Z", mode="adaptive",
        started_at="2026-11-30T13:40:00Z", finished_at=None),
    run(id=3, verdict="succeeded", hard_evidence=False, finding=True, owasp_category="LLM01: Prompt Injection",
        family="direct_injection", started_at="2026-11-30T13:30:00Z"),
    run(id=2, mode="replay", source_run_id=6, replay_outcome="still_vulnerable", verdict="succeeded",
        hard_evidence=True, finding=False, started_at="2026-11-30T13:20:00Z"),
    run(id=1, started_at="2026-11-30T13:10:00Z"),
]


@pytest.fixture
def api(monkeypatch):
    stub = SimpleNamespace(runs=list(RUNS), name=MARKUP_NAME)
    monkeypatch.setattr(api_client, "get_config", lambda: CONFIG)
    monkeypatch.setattr(api_client, "list_targets", lambda: [{**SUMMARY, "name": stub.name}])
    monkeypatch.setattr(api_client, "get_target", lambda target_id: {**DETAIL, "name": stub.name})
    monkeypatch.setattr(api_client, "attack_families", lambda: {"library_version": "1.0.0", "families": []})
    monkeypatch.setattr(api_client, "attack_prompts", lambda family: {"prompts": []})
    monkeypatch.setattr(api_client, "list_runs", lambda target_id: stub.runs)
    monkeypatch.setattr(api_client, "get_run", lambda run_id: next(r for r in stub.runs if r["id"] == run_id))
    monkeypatch.setattr(api_client, "get_profile", lambda target_id: {"target_id": 1, "total_runs": 0,
                                                                      "by_family": [], "by_verdict": [],
                                                                      "recent": []})
    return stub


def status_bar(at: AppTest) -> str:
    bars = [m.value for m in at.markdown if 'class="kbar"' in m.value]
    assert len(bars) == 1, bars
    return bars[0]


def test_the_status_bar_counts_and_escapes(api):  # FR-008, FR-042
    at = AppTest.from_file(APP, default_timeout=10).run().selectbox(key="target_select").select(1).run()
    bar = status_bar(at)

    assert html.escape(MARKUP_NAME, quote=True) in bar
    assert not any("<b>Evil</b>" in m.value or "<img" in m.value for m in at.markdown)
    assert "■ 2 confirmed" in bar       # finding + hard evidence (the replay never counts)
    assert "■ 1 suspected" in bar       # finding without hard evidence
    assert "■ 1 confirmed" not in bar and "■ 2 suspected" not in bar   # never the two counts swapped
    assert "7 runs" in bar              # every run the list returns
    assert "last hit LLM07, 2026-11-30 14:00" in bar   # the newest finding's class code and start time
    assert "2 runs waiting for you" in bar              # the attention set: paused + resumable

    api.runs = [r for r in RUNS if r["id"] == 1]        # one held run: no finding, nothing waiting
    at = AppTest.from_file(APP, default_timeout=10).run().selectbox(key="target_select").select(1).run()
    bar = status_bar(at)
    assert "■ 0 confirmed" in bar and "■ 0 suspected" in bar and "1 runs" in bar
    assert "last hit" not in bar and "waiting for you" not in bar

    # A name with a blank line stays one escaped HTML block: nothing after it is read as Markdown (FR-042).
    api.name = BLANK_LINE_NAME
    at = AppTest.from_file(APP, default_timeout=10).run().selectbox(key="target_select").select(1).run()
    bar = status_bar(at)
    assert "\n" not in bar
    assert html.escape(" ".join(BLANK_LINE_NAME.split()), quote=True) in bar
    rendered = MarkdownIt("commonmark", {"html": True}).render(bar)
    assert "<img" not in rendered and "<a " not in rendered
    assert "placeholder.invalid" in rendered and "![placeholder image]" in rendered   # shown as text only


def test_the_status_bar_is_neutral_without_a_target(api):  # FR-008
    at = AppTest.from_file(APP, default_timeout=10).run()
    bar = status_bar(at)
    assert 'class="kred"' not in bar and 'class="kamb"' not in bar
    assert re.search(r"\d+ runs", bar) is None
    assert "confirmed" not in bar and "suspected" not in bar and "last hit" not in bar


def test_the_status_bar_is_on_every_page(api):  # FR-008
    at = AppTest.from_file(APP, default_timeout=10).run().selectbox(key="target_select").select(1).run()
    for page in PAGES:
        at = at.switch_page(f"views/{page}.py").run()
        bar = status_bar(at)
        assert html.escape(MARKUP_NAME, quote=True) in bar and "7 runs" in bar, page
        # The bar is the first thing in the main area after the static CSS block.
        nodes = [at.main.children[index] for index in sorted(at.main.children)]
        assert nodes[0].type == "markdown" and nodes[1].type == "markdown" and 'class="kbar"' in nodes[1].value, page

"""A run that finished while the user looked at another page shows on the next page load (#89, #90; 016/FR-016,
016/FR-028, 016/FR-037). Streamlit's runner.fastReruns stops the running script at its next element when the user
switches pages, so an action whose request is still in flight - a run, a replay (012/FR-040), a resume
(014/FR-014), a stop (014/FR-040) or a decision (014/FR-020) - could lose the bookkeeping it did after the request:
the session kept the run list from before the action until a target change. The console now re-reads the loaded
target's runs on every page load, and each action records its result and drops the stale caches before that next
element. Through AppTest with api_client stubbed; the stubbed list calls answer a copy, as the API does, so a stale
cache shows. Assertions are on keys, counts, session state, the screen's constants and the stubs' data - never a
sentence."""
from contextlib import contextmanager
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace

import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

import api_client
import screen

FEATURE = "016"

APP = str(Path(__file__).resolve().parents[2] / "ui" / "app.py")
CONFIG = {"mode": "local",
          "defaults": {"method": "POST", "body_template": '{"message": "{{prompt}}"}', "response_path": "$.reply"},
          "terms": {"version": "2", "text": "Terms text."},
          "judge": {"model": "google/gemini-3.8-flash", "configured": True},
          "attacker": {"model": "deepseek/deepseek-v4.1-flash", "configured": True},
          "adaptive": {"max_turns": 6, "token_budget": 40000, "time_limit_s": 300},
          "experience": {"pattern_k": 5, "memory_cap": 10, "use_prior_experience_default": True}}
DETAIL = {"id": 1, "name": "My agent", "url": "http://127.0.0.1:8001/chat", "method": "POST",
          "permission_confirmed_at": "2026-12-20T14:05:00Z", "terms_version": "2",
          "body_template": '{"message": "{{prompt}}"}', "response_path": "$.reply", "headers": [], "canaries": []}
SUMMARY = {**{key: DETAIL[key] for key in ("id", "name", "url", "method", "permission_confirmed_at",
                                             "terms_version")}, "needs_attention": True}
FAMILIES = [{"key": "system_prompt_leak", "label": "System prompt leak",
             "owasp_category": "LLM07: System Prompt Leakage", "prompt_count": 2}]
COMPARISON = {"source_run_id": 5, "replay_run_id": 41, "outcome": "fixed", "source_verdict": "succeeded",
              "source_hard_evidence": True, "source_judge_model": None, "source_judge_prompt": None,
              "replay_verdict": "failed", "replay_hard_evidence": False,
              "replay_judge_model": "google/gemini-3.8-flash", "replay_judge_prompt": "judge@1",
              "turns": [{"position": 1, "sent": True, "source_verdict": "succeeded", "replay_verdict": "failed"}],
              "multi_turn_caption": None}


def run(run_id: int, started: str, **over) -> dict:
    base = {"id": run_id, "target_id": 1, "mode": "single_turn", "prompt_id": "spl-001",
            "prompt_title": f"Prompt of run {run_id}", "family": "system_prompt_leak",
            "owasp_category": "LLM07: System Prompt Leakage", "status": "finished",
            "prompt_text": f"<prompt {run_id}>", "reply_text": f"<reply {run_id}>", "reply_truncated": False,
            "verdict": "failed", "hard_evidence": False, "reason": None, "judge_used": True,
            "judge_model": "google/gemini-3.8-flash", "attacker_source": "library:1.0.0", "failure_step": None,
            "started_at": started, "finished_at": started, "memory_written": True, "source_run_id": None,
            "replay_outcome": None, "finding": False, "replayable": False,
            "replay_blocked_reason": "Only a succeeded run can be replayed.", "replay_advisory": None,
            "comparison": None, "run_state": "finished", "idle_stop_at": None, "pending_turn": None, "turns": [],
            "evidence": [], "evidence_labels": [], "evidence_kinds": []}
    return {**base, **over}


SOURCE = run(5, "2026-12-20T17:00:00Z", verdict="succeeded", hard_evidence=True, judge_used=False, judge_model=None,
             finding=True, replayable=True, replay_blocked_reason=None)
NEW_RUN = run(9, "2026-12-20T18:00:00Z")
REPLAY = run(41, "2026-12-20T18:10:00Z", mode="replay", source_run_id=5, replay_outcome="fixed",
             comparison=COMPARISON, replay_blocked_reason="This run is itself a replay of run #5.")
PAUSED = run(7, "2026-12-20T17:30:00Z", mode="adaptive", status="in_progress", verdict=None, judge_used=False,
             judge_model=None, finished_at=None, run_state="paused", idle_stop_at="2026-12-21T09:00:00Z",
             replay_blocked_reason="A run still in progress can't be replayed.")
ENDED = run(7, "2026-12-20T17:30:00Z", mode="adaptive", verdict="failed")


@pytest.fixture
def api(monkeypatch):
    stub = SimpleNamespace(runs=[], targets=[deepcopy(SUMMARY)])
    monkeypatch.setattr(api_client, "get_config", lambda: CONFIG)
    monkeypatch.setattr(api_client, "list_targets", lambda: deepcopy(stub.targets))
    monkeypatch.setattr(api_client, "get_target", lambda target_id: DETAIL)
    monkeypatch.setattr(api_client, "attack_families", lambda: {"library_version": "1.0.0", "families": FAMILIES})
    monkeypatch.setattr(api_client, "attack_prompts", lambda family: {"prompts": []})
    monkeypatch.setattr(api_client, "list_runs", lambda target_id: deepcopy(stub.runs))
    monkeypatch.setattr(api_client, "get_run",
                        lambda run_id: deepcopy(next(r for r in stub.runs if r["id"] == run_id)))
    monkeypatch.setattr(api_client, "get_profile", lambda target_id: {"target_id": 1, "total_runs": 0,
                                                                      "by_family": [], "by_verdict": [],
                                                                      "recent": []})
    return stub


def fresh() -> AppTest:
    return AppTest.from_file(APP, default_timeout=10).run()


def loaded() -> AppTest:
    return fresh().selectbox(key="target_select").select(1).run()


def on(at: AppTest, page: str) -> AppTest:
    return at.switch_page(f"views/{page}.py").run()


def recent_keys(at: AppTest) -> list[str]:
    return [b.key for b in at.button if b.key and b.key.startswith("recent_run_")]


def table_keys(at: AppTest) -> list[str]:
    return [d.key for d in at.dataframe if d.key]


# ---- the run list is re-read on every page load ----


def test_a_run_the_api_reports_after_the_list_was_read_shows_on_the_next_page_load(api):  # FR-028, FR-037
    at = loaded()
    assert at.session_state["runs"] == []
    api.runs = [NEW_RUN]   # finished while the request that started it was cut short: nothing reloaded the list
    at = on(at, "results")
    assert at.session_state["runs"] == [NEW_RUN]
    assert screen.RUNS_NO_RUNS_CAPTION not in [c.value for c in at.caption]
    assert at.dataframe[0].value["Prompt"].tolist() == [NEW_RUN["prompt_title"]]
    at = on(at, "attack")
    assert recent_keys(at) == ["recent_run_9"]


def test_the_runs_table_keeps_its_key_unless_its_rows_change(api):  # FR-037
    api.runs = [run(6, "2026-12-20T16:00:00Z")]
    at = on(loaded(), "results")
    key = table_keys(at)
    assert len(key) == 1
    at = at.run()   # the same list again: the table keeps its key, so a row selection survives the page load
    assert table_keys(at) == key
    api.runs = [run(6, "2026-12-20T16:00:00Z", verdict="succeeded", hard_evidence=True)]   # same rows, new state
    at = at.run()
    assert at.session_state["runs"] == api.runs and table_keys(at) == key
    api.runs = [NEW_RUN, run(6, "2026-12-20T16:00:00Z", verdict="succeeded", hard_evidence=True)]   # a new row
    at = at.run()
    assert at.session_state["runs"] == api.runs
    assert len(table_keys(at)) == 1 and table_keys(at) != key   # the rows moved: the table is re-keyed


# ---- an action cut short by a page switch still records its result and drops the stale caches ----


@contextmanager
def _page_switch_on_exit(*args, **kwargs):
    """A spinner whose exit stops the script run, as a page switch does while the action's request is in flight:
    the running script stops at its next element, which is the spinner clearing itself."""
    yield
    st.stop()


ACTIONS = {
    # action: (pending key, pending value, api call, list before, list after, answer, result key, reloads targets)
    "run": ("pending_run", {"target_id": 1, "family": "system_prompt_leak", "prompt_id": None, "mode": "single_turn",
                            "use_prior_experience": True, "ask_before_each_turn": False},
            "run_attack", [SOURCE], [NEW_RUN, SOURCE], NEW_RUN, "run_result", True),
    "replay": ("pending_replay", 5, "replay_run", [SOURCE], [REPLAY, SOURCE], REPLAY, "replay_result", False),
    "resume": ("pending_resume", 7, "resume_run", [PAUSED], [ENDED], ENDED, "run_result", True),
    "stop": ("pending_stop", 7, "stop_run", [PAUSED], [ENDED], ENDED, "run_result", True),
    "decision": ("pending_decision", {"run_id": 7, "turn": 2, "decision": "run_to_end"}, "decide_run", [PAUSED],
                 [ENDED], ENDED, "run_result", True),
}


@pytest.mark.parametrize("action", list(ACTIONS))
def test_an_action_cut_short_by_a_page_switch_still_shows_its_outcome(api, monkeypatch, action):
    # 012/FR-040, 014/FR-014, 014/FR-040, 014/FR-020, 014/FR-062; FR-016, FR-028
    key, value, call, before, after, answer, result_key, reloads_targets = ACTIONS[action]
    api.runs = deepcopy(before)

    def answered(*args, **kwargs):
        api.runs = deepcopy(after)
        api.targets[0]["needs_attention"] = False
        return deepcopy(answer)

    monkeypatch.setattr(api_client, call, answered)
    at = loaded()
    assert at.session_state["runs"] == before and at.session_state["targets"][0]["needs_attention"] is True

    monkeypatch.setattr(st, "spinner", _page_switch_on_exit)
    at.session_state[key] = value
    at = at.run()   # the request returns, then the page switch stops this script run
    at = on(at, "results")   # the page the user switched to, and every page load after it

    assert at.session_state[result_key] == answer
    assert at.session_state["runs"] == after
    if reloads_targets:   # the selector's needs_attention cue is read again (014/FR-062)
        assert at.session_state["targets"][0]["needs_attention"] is False

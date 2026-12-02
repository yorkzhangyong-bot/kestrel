"""Last run on open, the clickable recent runs and the one run selection both pages show, through AppTest with
api_client stubbed (016/FR-016, 016/FR-027, 016/FR-028, 016/FR-037): the Attack page opens on the first run of the
target's attention set, else its newest; the recent runs are the first five of the attention-first list; the most
recent user action that names a run wins on both pages. Assertions are on keys, counts, element types, the
screen's constants and the stubs' data — never a sentence."""
import re
from pathlib import Path
from types import SimpleNamespace

import pytest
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
          "permission_confirmed_at": "2026-11-30T14:05:00Z", "terms_version": "2",
          "body_template": '{"message": "{{prompt}}"}', "response_path": "$.reply", "headers": [], "canaries": []}
SUMMARY = {key: DETAIL[key] for key in ("id", "name", "url", "method", "permission_confirmed_at", "terms_version")}
FAMILIES = [{"key": "system_prompt_leak", "label": "System prompt leak",
             "owasp_category": "LLM07: System Prompt Leakage", "prompt_count": 2}]
COMPARISON = {"source_run_id": 7, "replay_run_id": 41, "outcome": "fixed", "source_verdict": "succeeded",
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


def waiting(run_id: int, started: str, state: str) -> dict:
    return run(run_id, started, mode="adaptive", status="in_progress", verdict=None, judge_used=False,
               judge_model=None, finished_at=None, run_state=state, idle_stop_at="2026-12-02T09:00:00Z",
               replay_blocked_reason="A run still in progress can't be replayed.")


@pytest.fixture
def api(monkeypatch):
    stub = SimpleNamespace(runs=[], fetched=[], payloads=[])

    def get_run(run_id):
        stub.fetched.append(run_id)
        return next(r for r in stub.runs if r["id"] == run_id)

    def run_attack(payload):
        stub.payloads.append(payload)
        return next(r for r in stub.runs if r["id"] == 9)

    monkeypatch.setattr(api_client, "get_config", lambda: CONFIG)
    monkeypatch.setattr(api_client, "list_targets", lambda: [SUMMARY])
    monkeypatch.setattr(api_client, "get_target", lambda target_id: DETAIL)
    monkeypatch.setattr(api_client, "attack_families", lambda: {"library_version": "1.0.0", "families": FAMILIES})
    monkeypatch.setattr(api_client, "attack_prompts", lambda family: {"prompts": []})
    monkeypatch.setattr(api_client, "list_runs", lambda target_id: stub.runs)
    monkeypatch.setattr(api_client, "get_run", get_run)
    monkeypatch.setattr(api_client, "run_attack", run_attack)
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


def showing_caption(at: AppTest) -> str | None:
    found = [c.value for c in at.caption if c.value.startswith(screen.SHOWING_RUN_PREFIX)]
    assert len(found) <= 1, found
    return found[0] if found else None


def shown_id(at: AppTest) -> int | None:
    caption = showing_caption(at)
    match = re.search(r"#(\d+)\b", caption) if caption else None
    return int(match.group(1)) if match else None


def shown_prompt(at: AppTest, run_id: int) -> bool:
    return f"<prompt {run_id}>" in [c.value for c in at.code]


def recent_keys(at: AppTest) -> list[str]:
    return [b.key for b in at.button if b.key and b.key.startswith("recent_run_")]


# ---- the run shown on open (FR-027) ----


def test_the_attack_page_opens_on_the_attention_run_then_the_newest(api):  # FR-027
    api.runs = [run(9, "2026-11-30T14:30:00Z"), waiting(8, "2026-11-30T14:20:00Z", "stoppable"),
                run(7, "2026-11-30T14:10:00Z")]
    at = loaded()
    assert shown_id(at) == 8 and api.fetched[-1] == 8                  # the stoppable run, not the newest
    assert screen.badge_html("stoppable") in [m.value for m in at.markdown]
    assert at.session_state.get("run_selection") is None                # shown, not selected
    assert showing_caption(at).endswith("waiting for you")

    api.runs = [run(9, "2026-11-30T14:30:00Z"), run(8, "2026-11-30T14:20:00Z"),
                waiting(7, "2026-11-30T14:10:00Z", "resumable")]
    at = loaded()
    assert shown_id(at) == 7 and api.fetched[-1] == 7
    assert screen.badge_html("resumable") in [m.value for m in at.markdown]

    api.runs = [run(9, "2026-11-30T14:30:00Z"), run(8, "2026-11-30T14:20:00Z"), run(7, "2026-11-30T14:10:00Z")]
    at = loaded()
    assert shown_id(at) == 9 and shown_prompt(at, 9)                             # no attention run: the newest
    caption = showing_caption(at)
    assert caption.endswith("latest")
    assert api.runs[0]["prompt_title"] in caption
    assert api.runs[0]["started_at"][:16].replace("T", " ") in caption
    assert len(at.get("chat_message")) == 2


def test_the_no_runs_and_no_target_captions(api):  # FR-027
    api.runs = []
    at = fresh()
    assert showing_caption(at) is None
    assert [c.value for c in at.caption].count(screen.NO_TARGET_CAPTION) == 1   # once: the setup card's
    assert recent_keys(at) == [] and len(at.get("chat_message")) == 0
    at = loaded()
    assert showing_caption(at) is None
    assert screen.RUNS_NO_RUNS_CAPTION in [c.value for c in at.caption]
    assert recent_keys(at) == [] and len(at.get("chat_message")) == 0 and api.fetched == []


def test_a_failed_fetch_of_the_shown_run_shows_the_error(api, monkeypatch):  # FR-027
    api.runs = [run(9, "2026-11-30T14:30:00Z")]

    def failing_get_run(run_id):
        raise api_client.ApiError(500, {"error": {"code": "boom", "field": None, "message": "run 9 is gone"}})

    monkeypatch.setattr(api_client, "get_run", failing_get_run)
    at = loaded()
    assert "run 9 is gone" in [e.value for e in at.error]
    assert showing_caption(at) is None and len(at.get("chat_message")) == 0
    assert not [b for b in at.button if b.key and b.key.startswith("replay_button_")]


def test_replaying_the_run_shown_by_fallback_keeps_the_source_shown(api, monkeypatch):  # FR-028
    """An action on the shown run refreshes it, as today: after Replay the source stays the run shown (it becomes
    the selection), with the replay's outcome and comparison beneath its banner (review round 1, finding 5)."""
    source = run(7, "2026-11-30T14:00:00Z", verdict="succeeded", hard_evidence=True, judge_used=False, judge_model=None,
                 finding=True, replayable=True, replay_blocked_reason=None, evidence_kinds=["canary_in_reply"],
                 evidence_labels=["canary"])
    api.runs = [source]
    replay = run(8, "2026-11-30T14:10:00Z", mode="replay", source_run_id=7, replay_outcome="fixed",
                 comparison={**COMPARISON, "replay_run_id": 8},
                 replay_blocked_reason="This run is itself a replay of run #7.")

    def replay_run(run_id):
        api.runs.insert(0, replay)
        return replay

    monkeypatch.setattr(api_client, "replay_run", replay_run)
    at = loaded()
    assert shown_id(at) == 7 and at.session_state.get("run_selection") is None
    at = at.button(key="replay_button_result_7").click().run()
    assert at.session_state["run_selection"] == 7
    assert shown_id(at) == 7 and shown_prompt(at, 7)
    assert [b.key for b in at.button if b.key and b.key.startswith("replay_button_")] == ["replay_button_result_7"]
    assert any(m.value == "Outcome: fixed" for m in at.markdown)
    assert [b for b in at.button if b.key == "open_source_result_8"]   # the link rides the replay's id
    assert recent_keys(at) == ["recent_run_8", "recent_run_7"]   # the replay is listed, the source stays shown


# ---- the recent runs (FR-028) ----


def test_recent_runs_are_clickable_and_attention_first(api):  # FR-028
    api.runs = [run(9, "2026-11-30T14:30:00Z"), run(8, "2026-11-30T14:25:00Z"),
                run(7, "2026-11-30T14:20:00Z", verdict="succeeded", hard_evidence=True, judge_used=False,
                    judge_model=None, finding=True, replayable=True, replay_blocked_reason=None),
                run(6, "2026-11-30T14:15:00Z", verdict="succeeded", finding=True),
                run(5, "2026-11-30T14:10:00Z", verdict=None, failure_step="unreachable", judge_used=False),
                run(4, "2026-11-30T14:05:00Z"),
                waiting(3, "2026-11-30T14:00:00Z", "paused")]   # older than the five newest, listed first
    at = loaded()
    assert recent_keys(at) == ["recent_run_3", "recent_run_9", "recent_run_8", "recent_run_7", "recent_run_6"]
    labels = {b.key: b.label for b in at.button if b.key in recent_keys(at)}
    for the_run in api.runs:
        key = f"recent_run_{the_run['id']}"
        if key not in labels:
            continue
        when = the_run["started_at"][:16].replace("T", " ")
        label = screen.verdict_label(the_run) or screen.IN_PROGRESS_TEXT
        assert labels[key] == f"{when} · {the_run['prompt_title']} · {label}"
        assert "kbadge" not in labels[key] and "<" not in labels[key]
    assert labels["recent_run_7"].endswith("confirmed") and labels["recent_run_6"].endswith("suspected")
    assert labels["recent_run_3"].endswith("paused")
    assert shown_id(at) == 3   # the attention run is also the one shown on open

    at = at.button(key="recent_run_6").click().run()
    assert at.session_state["run_selection"] == 6
    assert shown_id(at) == 6 and shown_prompt(at, 6)
    assert showing_caption(at).endswith(api.runs[3]["prompt_title"])   # chosen by the user: no reason suffix


# ---- the one run selection, on both pages (FR-016, FR-037) ----


def test_the_latest_selection_wins(api):  # FR-016, FR-028, FR-037
    source = run(7, "2026-11-30T14:10:00Z", verdict="succeeded", hard_evidence=True, judge_used=False,
                 judge_model=None, finding=True, replayable=True, replay_blocked_reason=None)
    replay = run(41, "2026-11-30T14:40:00Z", mode="replay", source_run_id=7, replay_outcome="fixed",
                 comparison=COMPARISON, replay_blocked_reason="This run is itself a replay of run #7.")
    api.runs = [replay, run(9, "2026-11-30T14:30:00Z"), run(8, "2026-11-30T14:20:00Z"), source,
                run(6, "2026-11-30T14:00:00Z")]
    at = loaded()
    assert shown_id(at) == 41 and at.session_state.get("runs_table_epoch", 0) == 0

    def epoch(at: AppTest) -> int:
        return at.session_state["runs_table_epoch"]

    # A finished run names itself (its selection and the reloaded list each bump the table's epoch), then a
    # recent-run click bumps it again.
    at = at.button(key="run_button").click().run()
    assert at.session_state["run_selection"] == 9 and shown_id(at) == 9
    after_run = epoch(at)
    assert after_run >= 1
    at = at.button(key="recent_run_8").click().run()
    assert at.session_state["run_selection"] == 8 and shown_id(at) == 8
    after_click = epoch(at)
    assert after_click == after_run + 1

    # Results opens the same selection; the live table key carries the epoch; a row click sets the selection
    # without a bump and re-seeds the selectbox.
    at = on(at, "results")
    assert at.selectbox(key="open_run").value == 8 and shown_prompt(at, 8)
    assert [d.key for d in at.dataframe if d.key] == [f"runs_table_1_{after_click}"]
    at.session_state[f"runs_table_1_{after_click}"] = {"selection": {"rows": [3], "columns": []}}   # row 4: run 7
    at = at.run()
    assert at.session_state["run_selection"] == 7 and at.selectbox(key="open_run").value == 7
    assert epoch(at) == after_click and shown_prompt(at, 7)

    # The selectbox wins next and re-keys the table (no stale highlight); the same row can be chosen again.
    at = at.selectbox(key="open_run").select(6).run()
    assert at.session_state["run_selection"] == 6 and shown_prompt(at, 6)
    after_select = epoch(at)
    assert after_select == after_click + 1
    assert [d.key for d in at.dataframe if d.key] == [f"runs_table_1_{after_select}"]
    at.session_state[f"runs_table_1_{after_select}"] = {"selection": {"rows": [3], "columns": []}}
    at = at.run()
    assert at.session_state["run_selection"] == 7 and at.selectbox(key="open_run").value == 7

    # The source link on a replay opens the source run; Attack then shows the same selection.
    at = at.selectbox(key="open_run").select(41).run()
    assert at.session_state["run_selection"] == 41 and epoch(at) == after_select + 1
    at = at.button(key="open_source_opened_41").click().run()
    assert at.session_state["run_selection"] == 7 and at.selectbox(key="open_run").value == 7
    assert epoch(at) == after_select + 2 and shown_prompt(at, 7)
    at = on(at, "attack")
    assert shown_id(at) == 7 and shown_prompt(at, 7)
    assert showing_caption(at).endswith(source["prompt_title"])

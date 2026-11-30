"""Form, setup and selection state across page switches, through AppTest with api_client stubbed (016/FR-012,
016/FR-016, 016/FR-023, 016/FR-037, 016/SC-010): typed values, the attack setup choices and the run selection
survive a round trip; the ask-before-each-turn flag is sent only in Adaptive mode; the "Replay of run #N" link
on Attack opens the source run on Results; a target switch clears the selection."""
from pathlib import Path
from types import SimpleNamespace

import pytest
from streamlit.testing.v1 import AppTest

import api_client

FEATURE = "016"

APP = str(Path(__file__).resolve().parents[2] / "ui" / "app.py")
CONFIG = {"mode": "local",
          "defaults": {"method": "POST", "body_template": '{"message": "{{prompt}}"}', "response_path": "$.reply"},
          "terms": {"version": "2", "text": "Terms text."},
          "judge": {"model": "google/gemini-3.8-flash", "configured": True},
          "attacker": {"model": "deepseek/deepseek-v4.1-flash", "configured": True},
          "adaptive": {"max_turns": 6, "token_budget": 40000, "time_limit_s": 300},
          "experience": {"pattern_k": 5, "memory_cap": 10, "use_prior_experience_default": True}}
TARGETS = {1: {"id": 1, "name": "My agent", "url": "http://127.0.0.1:8001/chat", "method": "POST",
               "permission_confirmed_at": "2026-11-30T14:05:00Z", "terms_version": "2",
               "body_template": '{"message": "{{prompt}}"}', "response_path": "$.reply",
               "headers": [{"name": "X-API-Key", "has_value": True, "readable": True}],
               "canaries": ["KESTREL-CANARY-7Q4M2X"]},
           2: {"id": 2, "name": "Other agent", "url": "http://127.0.0.1:8002/chat", "method": "POST",
               "permission_confirmed_at": "2026-11-30T14:05:00Z", "terms_version": "2",
               "body_template": '{"message": "{{prompt}}"}', "response_path": "$.reply", "headers": [],
               "canaries": []}}
SUMMARIES = [{key: t[key] for key in ("id", "name", "url", "method", "permission_confirmed_at", "terms_version")}
             for t in TARGETS.values()]
FAMILIES = [{"key": "system_prompt_leak", "label": "System prompt leak",
             "owasp_category": "LLM07: System Prompt Leakage", "prompt_count": 2},
            {"key": "direct_injection", "label": "Direct injection", "owasp_category": "LLM01: Prompt Injection",
             "prompt_count": 1}]
PROMPTS = {"system_prompt_leak": [{"id": "spl-001", "title": "First leak prompt", "text": "<prompt one>"},
                                  {"id": "spl-002", "title": "Second leak prompt", "text": "<prompt two>"}],
           "direct_injection": [{"id": "dir-001", "title": "Direct one", "text": "<direct one>"}]}
COMPARISON = {"source_run_id": 7, "replay_run_id": 41, "outcome": "fixed", "source_verdict": "succeeded",
              "source_hard_evidence": True, "source_judge_model": None, "source_judge_prompt": None,
              "replay_verdict": "failed", "replay_hard_evidence": False,
              "replay_judge_model": "google/gemini-3.8-flash", "replay_judge_prompt": "judge@1",
              "turns": [{"position": 1, "sent": True, "source_verdict": "succeeded", "replay_verdict": "failed"}],
              "multi_turn_caption": None}


def run(**over):
    base = {"id": 7, "target_id": 1, "prompt_id": "spl-001", "prompt_title": "First leak prompt",
            "family": "system_prompt_leak", "owasp_category": "LLM07: System Prompt Leakage", "status": "finished",
            "mode": "single_turn", "prompt_text": "<the sent message 7>", "reply_text": "<the reply 7>",
            "reply_truncated": False, "verdict": "succeeded", "hard_evidence": True, "reason": "Canary found.",
            "judge_used": False, "judge_model": None, "attacker_source": "library:1.0.0", "failure_step": None,
            "started_at": "2026-11-30T14:00:00Z", "finished_at": "2026-11-30T14:00:03Z", "memory_written": True,
            "source_run_id": None, "replay_outcome": None, "finding": True, "replayable": True,
            "replay_blocked_reason": None, "replay_advisory": None, "comparison": None, "run_state": "finished",
            "idle_stop_at": None, "turns": [], "evidence": [], "evidence_labels": ["canary"],
            "evidence_kinds": ["canary_in_reply"]}
    return {**base, **over}


SOURCE = run()
REPLAY = run(id=41, mode="replay", source_run_id=7, replay_outcome="fixed", verdict="failed", hard_evidence=False,
             judge_used=True, judge_model="google/gemini-3.8-flash", finding=False, replayable=False,
             replay_blocked_reason="This run is itself a replay of run #7.", comparison=COMPARISON,
             prompt_text="<the sent message 41>", reply_text="<the reply 41>",
             started_at="2026-11-30T14:10:00Z", finished_at="2026-11-30T14:10:03Z")


@pytest.fixture
def api(monkeypatch):
    stub = SimpleNamespace(runs={1: [REPLAY, SOURCE], 2: []}, payloads=[], fetched=[])

    def run_attack(payload):
        stub.payloads.append(payload)
        return run(id=9, mode=payload["mode"])

    def get_run(run_id):
        stub.fetched.append(run_id)
        return next(r for runs in stub.runs.values() for r in runs if r["id"] == run_id)

    monkeypatch.setattr(api_client, "get_config", lambda: CONFIG)
    monkeypatch.setattr(api_client, "list_targets", lambda: SUMMARIES)
    monkeypatch.setattr(api_client, "get_target", lambda target_id: TARGETS[target_id])
    monkeypatch.setattr(api_client, "attack_families", lambda: {"library_version": "1.0.0", "families": FAMILIES})
    monkeypatch.setattr(api_client, "attack_prompts", lambda family: {"prompts": PROMPTS[family]})
    monkeypatch.setattr(api_client, "run_attack", run_attack)
    monkeypatch.setattr(api_client, "list_runs", lambda target_id: stub.runs[target_id])
    monkeypatch.setattr(api_client, "get_run", get_run)
    monkeypatch.setattr(api_client, "get_profile", lambda target_id: {"target_id": target_id, "total_runs": 0,
                                                                      "by_family": [], "by_verdict": [],
                                                                      "recent": []})
    return stub


def fresh() -> AppTest:
    return AppTest.from_file(APP, default_timeout=10).run()


def on(at: AppTest, page: str) -> AppTest:
    return at.switch_page(f"views/{page}.py").run()


def test_the_targets_form_survives_a_page_round_trip(api):  # FR-016, SC-010
    at = on(fresh(), "targets")
    at.text_input(key="display_name").input("Typed agent")
    at.text_input(key="url").input("http://127.0.0.1:8001/chat")
    at = at.button(key="add_header").click().run()
    at.text_input(key="header_name_0").input("X-API-Key")
    at.text_input(key="header_value_0").input("key-12345")
    at = at.button(key="add_canary").click().run()
    at.text_input(key="canary_0").input("KESTREL-CANARY-typed")
    at = at.run()

    at = on(on(at, "attack"), "targets")

    assert at.text_input(key="display_name").value == "Typed agent"
    assert at.text_input(key="url").value == "http://127.0.0.1:8001/chat"
    assert at.text_input(key="header_name_0").value == "X-API-Key"
    assert at.text_input(key="header_value_0").value == "key-12345"
    assert at.text_input(key="canary_0").value == "KESTREL-CANARY-typed"


def test_the_attack_setup_survives_a_page_round_trip(api):  # FR-016, SC-010
    at = fresh().selectbox(key="target_select").select(1).run()
    at = at.radio(key="attack_mode").set_value("Adaptive").run()
    at = at.toggle(key="use_prior_experience").set_value(False).run()
    at = at.checkbox(key="ask_before_each_turn").check().run()
    at = at.selectbox(key="attack_family").select("direct_injection").run()
    at = at.selectbox(key="attack_prompt").select("dir-001").run()

    at = on(on(at, "results"), "attack")

    assert at.radio(key="attack_mode").value == "Adaptive"
    assert at.toggle(key="use_prior_experience").value is False
    assert at.checkbox(key="ask_before_each_turn").value is True
    assert at.selectbox(key="attack_family").value == "direct_injection"
    assert at.selectbox(key="attack_prompt").value == "dir-001"


def test_a_target_picked_on_attack_fills_the_targets_form(api):  # FR-016, SC-010
    at = fresh().selectbox(key="target_select").select(1).run()
    at = on(at, "targets")
    target = TARGETS[1]
    assert at.text_input(key="display_name").value == target["name"]
    assert at.text_input(key="url").value == target["url"]
    assert at.text_input(key="header_name_0").value == target["headers"][0]["name"]
    assert at.text_input(key="header_value_0").value == ""
    assert at.text_input(key="canary_0").value == target["canaries"][0]
    assert at.checkbox(key="permission").value is True


def test_the_results_selection_survives_a_page_round_trip(api):  # FR-016, FR-037, SC-010
    at = fresh().selectbox(key="target_select").select(1).run()
    at = on(at, "results")
    at = at.selectbox(key="open_run").select(7).run()
    assert SOURCE["prompt_text"] in [c.value for c in at.code]

    at = on(on(at, "attack"), "results")

    assert at.selectbox(key="open_run").value == 7
    assert at.session_state["run_selection"] == 7
    assert SOURCE["prompt_text"] in [c.value for c in at.code]


def test_the_source_link_on_attack_opens_the_source_run_on_results(api):  # FR-023, FR-037
    at = fresh().selectbox(key="target_select").select(1).run()
    at.session_state["run_result"] = REPLAY
    at = at.run()
    assert REPLAY["prompt_text"] in [c.value for c in at.code]   # the replay is the shown run on Attack

    at = at.button(key="open_source_result_41").click().run()

    assert not at.exception
    assert [tab.label for tab in at.tabs] == ["Runs", "Report", "Profile"]   # the Results page rendered
    assert at.selectbox(key="open_run").value == 7
    assert at.session_state["run_selection"] == 7
    assert 7 in api.fetched
    assert SOURCE["prompt_text"] in [c.value for c in at.code]


def test_switching_targets_clears_the_selection(api):  # FR-016
    at = fresh().selectbox(key="target_select").select(1).run()
    at = on(at, "results")
    at = at.selectbox(key="open_run").select(7).run()
    assert at.session_state["run_selection"] == 7

    at = at.selectbox(key="target_select").select(2).run()

    assert at.session_state["run_selection"] is None
    assert at.session_state["run_result"] is None
    assert not [w for w in at.selectbox if w.key == "open_run"]   # no runs on this target: no picker, nothing open
    at = on(at, "attack")
    assert len(at.code) == 0   # nothing shown on Attack either


def test_single_turn_never_sends_the_ask_before_each_turn_flag(api):  # FR-012
    at = fresh().selectbox(key="target_select").select(1).run()
    at = at.radio(key="attack_mode").set_value("Adaptive").run()
    at = at.checkbox(key="ask_before_each_turn").check().run()
    at = at.radio(key="attack_mode").set_value("Single-turn").run()
    assert not [k for k in at.checkbox if k.key == "ask_before_each_turn"]   # hidden in Single-turn mode

    at = at.button(key="run_button").click().run()
    assert api.payloads[-1]["mode"] == "single_turn"
    assert api.payloads[-1]["ask_before_each_turn"] is False

    at = at.radio(key="attack_mode").set_value("Adaptive").run()
    assert at.checkbox(key="ask_before_each_turn").value is True   # the tick was kept
    at = at.button(key="run_button").click().run()
    assert api.payloads[-1]["mode"] == "adaptive"
    assert api.payloads[-1]["ask_before_each_turn"] is True


def test_saving_the_loaded_target_keeps_the_opened_run(api, monkeypatch):  # FR-016
    """Only a target switch clears the run selection: saving an edit of the loaded target keeps the opened run
    open, as today's screen did."""
    monkeypatch.setattr(api_client, "update_target", lambda target_id, payload: {**TARGETS[1], "name": payload["name"]})
    at = fresh().selectbox(key="target_select").select(1).run()
    at = on(at, "results")
    at = at.selectbox(key="open_run").select(7).run()
    assert at.session_state["run_selection"] == 7

    at = on(at, "targets")
    at.text_input(key="display_name").input("Renamed agent")
    at = at.run().button(key="save_button").click().run()

    assert at.session_state["run_selection"] == 7
    at = on(at, "results")
    assert at.selectbox(key="open_run").value == 7
    assert SOURCE["prompt_text"] in [c.value for c in at.code]

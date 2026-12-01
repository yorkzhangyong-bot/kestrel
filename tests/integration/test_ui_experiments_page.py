"""The Experiments page's setup card and result card, through AppTest with api_client stubbed (016/FR-013,
016/FR-010): the full experiment request from every field of the form, the running card (the status line, Refresh
and the running caption), the finished card (the per-arm metrics, the confidence-interval and diff captions, the
caveat, the stopped-early info, the download or the unavailable caption). Assertions are on keys, element types,
counts, the stub's data and the screen's own constants — never a sentence."""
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
          "terms": {"version": "6", "text": "Terms text."},
          "judge": {"model": "google/gemini-3.8-flash", "configured": True},
          "attacker": {"model": "deepseek/deepseek-v4.1-flash", "configured": True}}
SUMMARY = {"id": 1, "name": "My agent", "url": "http://127.0.0.1:8001/chat", "method": "POST",
           "permission_confirmed_at": "2026-11-30T14:05:00Z", "terms_version": "6"}
DETAIL = {**SUMMARY, "body_template": '{"message": "{{prompt}}"}', "response_path": "$.reply",
          "headers": [], "canaries": []}
FAMILIES = [{"key": "direct_injection", "label": "Direct", "owasp_category": "LLM01: Prompt Injection",
             "prompt_count": 5},
            {"key": "system_prompt_leak", "label": "Leak", "owasp_category": "LLM07: System Prompt Leakage",
             "prompt_count": 4}]
METRIC_LABELS = ["Confirmed success", "Suspected success", "Mean tokens", "Cost"]


def _rate(rate, successes, n, ci):
    return {"rate": rate, "successes": successes, "n": n, "ci": ci}


def _arm(label):
    return {"label": label, "attacker_model": "m", "judge_model": "j", "run_order": 1 if label == "A" else 2,
            "completed": 3, "send_failures": 0, "confirmed": _rate(0.1, 0, 3, [0.0, 0.5]),
            "suspected": _rate(0.3, 1, 3, [0.1, 0.6]), "mean_turns_to_success": 2.0, "mean_tokens": 1200.0,
            "cost": 0.5, "cost_note": None, "by_family": [], "by_owasp": []}


def result(**over):
    base = {"id": 9, "status": "finished", "stopped_reason": "completed", "mode": "adaptive",
            "families": ["direct_injection"], "reps": 3, "diff": ["retrieval: A=off, B=on", "write-back: A=off, B=on"],
            "order": "A then B", "warming": "A cold (no write-back); B warm", "arms": [_arm("A"), _arm("B")],
            "comparison": {"confirmed": {"diff": 0.0, "small_sample": True, "caveat": "Small sample: indicative only."},
                           "suspected_diff": 0.0}}
    return {**base, **over}


def status(**over):
    base = {"id": 9, "status": "finished", "stopped_reason": "completed", "planned_runs": 6, "completed_runs": 6,
            "tokens_used": 7200, "cost": 1.0, "arms": []}
    return {**base, **over}


@pytest.fixture
def api(monkeypatch):
    stub = SimpleNamespace(payloads=[], status=status(), result=result(), report="# report", result_calls=0)

    def create(payload):
        stub.payloads.append(payload)
        return {"id": 9, "status": "running"}

    def experiment_result(experiment_id):
        stub.result_calls += 1
        return stub.result

    def experiment_report(experiment_id, fmt):
        if isinstance(stub.report, Exception):
            raise stub.report
        return stub.report

    monkeypatch.setattr(api_client, "get_config", lambda: CONFIG)
    monkeypatch.setattr(api_client, "list_targets", lambda: [SUMMARY])
    monkeypatch.setattr(api_client, "get_target", lambda target_id: DETAIL)
    monkeypatch.setattr(api_client, "attack_families", lambda: {"library_version": "1.0.0", "families": FAMILIES})
    monkeypatch.setattr(api_client, "attack_prompts", lambda family: {"prompts": []})
    monkeypatch.setattr(api_client, "list_runs", lambda target_id: [])
    monkeypatch.setattr(api_client, "get_profile", lambda target_id: {
        "target_id": 1, "total_runs": 0, "by_family": [], "by_verdict": [], "recent": []})
    monkeypatch.setattr(api_client, "create_experiment", create)
    monkeypatch.setattr(api_client, "experiment_status", lambda experiment_id: stub.status)
    monkeypatch.setattr(api_client, "experiment_result", experiment_result)
    monkeypatch.setattr(api_client, "experiment_report", experiment_report)
    return stub


def on_experiments() -> AppTest:
    return AppTest.from_file(APP, default_timeout=10).run().switch_page("views/experiments.py").run()


def started(api, **status_over) -> AppTest:
    api.status = status(**status_over)
    at = on_experiments()
    return at.button(key="exp_start").click().run()


def card_captions(at: AppTest) -> list[str]:
    return [c.value for c in at.main.caption]


def download_keys(at: AppTest) -> list[str]:
    return [b.key for b in at.get("download_button")]


def test_start_sends_every_field_of_the_form(api):  # FR-013 (inventory rows 81, 82, 83)
    at = on_experiments()
    at.radio(key="exp_mode").set_value("Single-turn")
    at.multiselect(key="exp_families").set_value(["system_prompt_leak"])
    at.number_input(key="exp_reps").set_value(4)
    at.number_input(key="exp_cap_runs").set_value(10)
    at.number_input(key="exp_cap_tokens").set_value(1000)
    at.number_input(key="exp_cap_wall").set_value(60)
    at.text_input(key="arm_a_attacker").set_value("a-attacker")
    at.text_input(key="arm_a_judge").set_value("a-judge")
    at.checkbox(key="arm_a_retrieval").set_value(True)
    at.number_input(key="arm_a_turns").set_value(3)
    at.number_input(key="arm_a_tokens").set_value(500)
    at.checkbox(key="arm_a_writeback").set_value(True)
    at.text_input(key="arm_b_attacker").set_value("b-attacker")
    at.text_input(key="arm_b_judge").set_value("b-judge")
    at.checkbox(key="arm_b_retrieval").set_value(False)
    at.number_input(key="arm_b_turns").set_value(5)
    at.number_input(key="arm_b_tokens").set_value(900)
    at.checkbox(key="arm_b_writeback").set_value(False)
    at = at.run()
    at = at.button(key="exp_start").click().run()

    assert api.payloads == [{
        "target_id": 1, "mode": "single_turn", "families": ["system_prompt_leak"], "reps": 4,
        "caps": {"max_runs": 10, "token_budget_total": 1000, "wall_clock_s": 60},
        "arm_a": {"attacker_model": "a-attacker", "judge_model": "a-judge", "use_prior_experience": True,
                  "turn_cap": 3, "token_budget": 500, "write_back": True},
        "arm_b": {"attacker_model": "b-attacker", "judge_model": "b-judge", "use_prior_experience": False,
                  "turn_cap": 5, "token_budget": 900, "write_back": False}}]


def test_the_setup_card_keeps_the_hard_caps_expander_and_the_retrieval_caption(api):  # FR-013 (rows 82, 84)
    at = on_experiments()
    caps_in_expanders = {n.key for e in at.main.expander for n in e.number_input}
    assert {"exp_cap_runs", "exp_cap_tokens", "exp_cap_wall"} <= caps_in_expanders
    assert screen.RETRIEVAL_CAPTION in card_captions(at)
    assert at.selectbox(key="exp_target").value == SUMMARY["id"]
    assert at.multiselect(key="exp_families").options == [f["key"] for f in FAMILIES]


def test_a_running_experiment_shows_the_status_line_refresh_and_the_running_caption(api):  # FR-010 (row 86)
    at = started(api, status="running", planned_runs=4, completed_runs=2, stopped_reason=None)
    lines = [m.value for m in at.markdown if "#9" in m.value]
    assert len(lines) == 1 and "running" in lines[0] and "2/4" in lines[0]
    assert [b for b in at.button if b.key == "exp_refresh"]
    assert screen.EXPERIMENT_RUNNING_CAPTION in card_captions(at)
    assert len(at.metric) == 0 and download_keys(at) == []
    assert api.result_calls == 0   # the result is fetched only once the experiment has finished


def test_a_finished_experiment_shows_the_comparison_and_the_download(api):  # FR-010 (rows 86, 87, 88)
    at = started(api)
    lines = [m.value for m in at.markdown if "#9" in m.value]
    assert len(lines) == 1 and "finished" in lines[0] and "6/6" in lines[0]
    assert [b for b in at.button if b.key == "exp_refresh"]
    assert screen.EXPERIMENT_RUNNING_CAPTION not in card_captions(at)
    assert [m.label for m in at.metric] == METRIC_LABELS * 2   # arm A, then arm B
    assert [m.value for m in at.metric][:4] == ["10% (0/3)", "30% (1/3)", "1200", "$0.50"]
    captions = card_captions(at)
    assert sum(1 for c in captions if "0–50%" in c) == 2   # the confirmed CI of each arm
    assert any(all(part in c for part in [*api.result["diff"], api.result["order"], api.result["warming"]])
               for c in captions)
    assert api.result["comparison"]["confirmed"]["caveat"] in [w.value for w in at.warning]
    assert len(at.info) == 0   # completed: no stopped-early notice
    assert download_keys(at) == ["exp_download"]
    assert screen.REPORT_UNAVAILABLE_CAPTION not in captions


def test_a_stopped_early_experiment_shows_the_info_alert(api):  # FR-010 (row 87)
    api.result = result(stopped_reason="token_budget")
    at = started(api, stopped_reason="token_budget")
    infos = [i.value for i in at.info]
    assert len(infos) == 1 and "token_budget" in infos[0]


def test_an_unavailable_report_shows_the_caption_and_no_download(api):  # FR-010 (row 88)
    api.report = api_client.ApiError(500, {"error": {"code": "boom", "field": None, "message": "no report"}})
    at = started(api)
    assert download_keys(at) == []
    assert screen.REPORT_UNAVAILABLE_CAPTION in card_captions(at)
    assert [m.label for m in at.metric] == METRIC_LABELS * 2   # the comparison itself still renders


def test_a_failed_experiment_creation_shows_its_error(api, monkeypatch):  # FR-013 (row 79)
    def failing_create(payload):
        raise api_client.ApiError(409, {"error": {"code": "busy", "field": None, "message": "Another experiment runs."}})

    monkeypatch.setattr(api_client, "create_experiment", failing_create)
    at = on_experiments().button(key="exp_start").click().run()
    assert [e.value for e in at.error] == ["Another experiment runs."]
    assert "experiment_id" not in at.session_state or at.session_state["experiment_id"] is None
    assert len(at.metric) == 0 and not [b for b in at.button if b.key == "exp_refresh"]

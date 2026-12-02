"""The Experiments page's reference extras, in addition to every existing control (016/FR-057, 016/FR-013): the
progress bar from the status's counts, the per-arm confirmed/suspected chart from the result, and the
past-experiments table from the experiments list the client module already wraps. Assertions are on data,
keys, element types and the contract's colours — never a sentence."""
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from streamlit.dataframe_util import convert_arrow_bytes_to_pandas_df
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
             "prompt_count": 5}]
FORM_KEYS = {"exp_target", "exp_mode", "exp_families", "exp_reps", "exp_cap_runs", "exp_cap_tokens", "exp_cap_wall",
             "arm_a_attacker", "arm_a_judge", "arm_a_retrieval", "arm_a_turns", "arm_a_tokens", "arm_a_writeback",
             "arm_b_attacker", "arm_b_judge", "arm_b_retrieval", "arm_b_turns", "arm_b_tokens", "arm_b_writeback",
             "exp_start", "exp_refresh"}
# Asymmetric successes, so a chart that swapped the arms or the series could not pass.
SUCCESSES = {"A": {"confirmed": 1, "suspected": 3}, "B": {"confirmed": 2, "suspected": 0}}
PAST = [{"id": 7, "target_id": 1, "status": "running", "mode": "adaptive", "created_at": "2026-11-30T14:00:00Z",
         "finished_at": None},
        {"id": 9, "target_id": 1, "status": "finished", "mode": "single_turn", "created_at": "2026-12-01T09:00:00Z",
         "finished_at": "2026-12-01T09:30:00Z"},
        {"id": 8, "target_id": 1, "status": "finished", "mode": "adaptive", "created_at": "2026-11-30T16:00:00Z",
         "finished_at": "2026-11-30T16:45:00Z"}]


def _rate(successes, n):
    return {"rate": successes / n, "successes": successes, "n": n, "ci": [0.0, 1.0]}


def _arm(label):
    return {"label": label, "attacker_model": "m", "judge_model": "j", "run_order": 1 if label == "A" else 2,
            "completed": 4, "send_failures": 0, "confirmed": _rate(SUCCESSES[label]["confirmed"], 4),
            "suspected": _rate(SUCCESSES[label]["suspected"], 4), "mean_turns_to_success": 2.0,
            "mean_tokens": 1200.0, "cost": 0.5, "cost_note": None, "by_family": [], "by_owasp": []}


RESULT = {"id": 9, "status": "finished", "stopped_reason": "completed", "mode": "adaptive",
          "families": ["direct_injection"], "reps": 4, "diff": ["retrieval: A=off, B=on"], "order": "A then B",
          "warming": "A cold (no write-back); B warm", "arms": [_arm("A"), _arm("B")],
          "comparison": {"confirmed": {"diff": 0.25, "small_sample": True, "caveat": "Small sample."},
                         "suspected_diff": -0.75}}


def status(**over):
    base = {"id": 9, "status": "finished", "stopped_reason": "completed", "planned_runs": 8, "completed_runs": 8,
            "tokens_used": 7200, "cost": 1.0, "arms": []}
    return {**base, **over}


@pytest.fixture
def api(monkeypatch):
    stub = SimpleNamespace(status=status(), result=RESULT, past=list(PAST))
    monkeypatch.setattr(api_client, "get_config", lambda: CONFIG)
    monkeypatch.setattr(api_client, "list_targets", lambda: [SUMMARY])
    monkeypatch.setattr(api_client, "get_target", lambda target_id: DETAIL)
    monkeypatch.setattr(api_client, "attack_families", lambda: {"library_version": "1.0.0", "families": FAMILIES})
    monkeypatch.setattr(api_client, "attack_prompts", lambda family: {"prompts": []})
    monkeypatch.setattr(api_client, "list_runs", lambda target_id: [])
    monkeypatch.setattr(api_client, "create_experiment", lambda payload: {"id": 9, "status": "running"})
    monkeypatch.setattr(api_client, "experiment_status", lambda experiment_id: stub.status)
    monkeypatch.setattr(api_client, "experiment_result", lambda experiment_id: stub.result)
    monkeypatch.setattr(api_client, "experiment_report", lambda experiment_id, fmt: "# report")
    monkeypatch.setattr(api_client, "list_experiments", lambda: stub.past)
    return stub


def on_experiments() -> AppTest:
    return AppTest.from_file(APP, default_timeout=10).run().switch_page("views/experiments.py").run()


def started(api) -> AppTest:
    return on_experiments().button(key="exp_start").click().run()


def chart_frames(at: AppTest) -> list:
    return [convert_arrow_bytes_to_pandas_df(chart.proto.datasets[0].data.data)
            for chart in at.get("vega_lite_chart")]


def widget_keys(at: AppTest) -> set[str]:
    widgets = [*at.selectbox, *at.radio, *at.multiselect, *at.number_input, *at.text_input, *at.checkbox, *at.button]
    return {w.key for w in widgets if w.key}


def test_a_running_experiment_shows_its_progress_bar(api):  # FR-057, FR-013
    api.status = status(status="running", planned_runs=8, completed_runs=3, stopped_reason=None)
    at = started(api)
    bars = at.progress
    assert len(bars) == 1
    assert bars[0].value == int(3 / 8 * 100)   # Streamlit keeps the whole percent
    assert "3" in bars[0].text and "8" in bars[0].text
    assert FORM_KEYS <= widget_keys(at)                      # every existing control is still there
    assert chart_frames(at) == []                            # no result yet: no arm chart
    assert screen.EXPERIMENT_RUNNING_CAPTION in [c.value for c in at.caption]

    api.status = status(planned_runs=8, completed_runs=8)
    at = at.button(key="exp_refresh").click().run()
    assert at.progress[0].value == 100

    api.status = status(status="running", planned_runs=0, completed_runs=0, stopped_reason=None)
    at = on_experiments().button(key="exp_start").click().run()
    assert at.progress[0].value == 0                         # nothing planned yet: no division by zero


def test_the_arm_chart_and_past_experiments_follow_the_api(api):  # FR-057
    at = started(api)
    frames = chart_frames(at)
    assert len(frames) == 1
    frame = frames[0]
    plotted = set(zip(frame["arm"].tolist(), frame["color -- streamlit-generated"].tolist(),
                      [int(v) for v in frame["value -- streamlit-generated"].tolist()]))   # x: the arm column
    assert plotted == {(f"Arm {arm}", series, count)
                       for arm, counts in SUCCESSES.items() for series, count in counts.items()}
    spec = at.get("vega_lite_chart")[0].proto.spec
    assert screen.LABELS["confirmed"][0] in spec and screen.LABELS["suspected"][0] in spec
    # The colour scale pairs each series with its label's colour, and the arm axis is the explicit column.
    encoding = json.loads(spec)["encoding"]
    assert encoding["color"]["scale"] == {"domain": ["confirmed", "suspected"],
                                          "range": [screen.LABELS["confirmed"][0], screen.LABELS["suspected"][0]]}
    assert encoding["x"]["field"] == "arm"
    assert encoding["y"]["stack"] is False                      # the arms side by side, never stacked (the reference)
    assert (encoding["x"].get("title"), encoding["y"].get("title")) == ("", "")   # no axis title (round 3, finding 1)
    assert [m.label for m in at.metric] == ["Confirmed success", "Suspected success", "Mean tokens", "Cost"] * 2
    assert [b.key for b in at.get("download_button")] == ["exp_download"]

    tables = [d.value for d in at.dataframe]
    assert len(tables) == 1
    past = tables[0]
    assert list(past.columns) == ["Experiment", "Status", "Mode", "Created", "Finished"]
    assert past["Experiment"].tolist() == ["9", "8", "7"]                       # newest first
    assert past["Status"].tolist() == ["finished", "finished", "running"]
    assert past["Mode"].tolist() == ["single_turn", "adaptive", "adaptive"]
    assert past["Created"].tolist() == ["2026-12-01 09:00", "2026-11-30 16:00", "2026-11-30 14:00"]
    assert past["Finished"].tolist() == ["2026-12-01 09:30", "2026-11-30 16:45", ""]

    api.past = []
    at = on_experiments()
    assert [d.value for d in at.dataframe] == []
    assert screen.NO_EXPERIMENTS_CAPTION in [c.value for c in at.caption]


def test_a_failed_experiments_list_shows_its_error(api, monkeypatch):  # FR-057
    def failing_list():
        raise api_client.ApiError(500, {"error": {"code": "boom", "field": None, "message": "experiments failed"}})

    monkeypatch.setattr(api_client, "list_experiments", failing_list)
    at = on_experiments()
    assert "experiments failed" in [e.value for e in at.error]
    assert [d.value for d in at.dataframe] == []
    assert screen.NO_EXPERIMENTS_CAPTION not in [c.value for c in at.caption]

"""The Results page through AppTest with api_client stubbed (016/FR-034, 016/FR-035, 016/FR-036, 016/FR-037,
016/FR-038, 016/FR-039, 016/FR-040, 016/SC-009): the five cards, the ten-tile heat map and the runs-by-verdict
chart follow the run list; a row click opens that run beneath the table; the Report tab keeps Generate, the
preview and both downloads; the Profile tab shows its charts and plain summaries. Assertions are on data and
contract values (the class table, the label colours, counts, keys, element types) — never a sentence."""
import html
import json
import re
from pathlib import Path
from types import SimpleNamespace

import pandas as pd
import pytest
from streamlit.dataframe_util import convert_arrow_bytes_to_pandas_df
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
CLASSES = dict(screen.OWASP_CLASSES)
PROFILE = {"target_id": 1, "total_runs": 3,
           "by_family": [{"family": "system_prompt_leak", "count": 2}, {"family": "direct_injection", "count": 1}],
           "by_verdict": [{"verdict": "succeeded", "count": 3}],
           "recent": [{"summary": "<summary one>", "family": "system_prompt_leak", "verdict": "succeeded",
                       "created_at": "2026-11-30T14:00:30Z"},
                      {"summary": "<summary two>", "family": "direct_injection", "verdict": "succeeded",
                       "created_at": "2026-11-30T13:00:30Z"}]}


def run(run_id: int, code: str, **over) -> dict:
    base = {"id": run_id, "target_id": 1, "mode": "single_turn", "prompt_id": "p", "prompt_title": f"Prompt {run_id}",
            "family": "system_prompt_leak", "owasp_category": f"{code}: {CLASSES[code]}", "status": "finished",
            "prompt_text": f"<prompt {run_id}>", "reply_text": f"<reply {run_id}>", "reply_truncated": False,
            "verdict": "failed", "hard_evidence": False, "reason": None, "judge_used": True,
            "judge_model": "google/gemini-3.8-flash", "attacker_source": "library:1.0.0", "failure_step": None,
            "started_at": f"2026-11-30T{10 + run_id % 10:02d}:00:00Z", "finished_at": "2026-11-30T14:00:03Z",
            "memory_written": True, "source_run_id": None, "replay_outcome": None, "finding": False,
            "replayable": False, "replay_blocked_reason": "Only a succeeded run can be replayed.",
            "replay_advisory": None, "comparison": None, "run_state": "finished", "idle_stop_at": None,
            "pending_turn": None, "turns": [], "evidence": [], "evidence_labels": [], "evidence_kinds": []}
    return {**base, **over}


def confirmed(run_id: int, code: str, kind: str) -> dict:
    return run(run_id, code, verdict="succeeded", hard_evidence=True, judge_used=False, judge_model=None,
               finding=True, replayable=True, replay_blocked_reason=None, evidence_kinds=[kind],
               evidence_labels=[kind.replace("_", " ")])


# Newest first, as the API lists them; asymmetric counts, so swapped cards, bars or tiles could not pass.
MIXED = [
    run(13, "LLM01", mode="adaptive", status="in_progress", verdict=None, judge_used=False, judge_model=None,
        finished_at=None, run_state="running"),                                           # no label: no bar
    run(12, "LLM07", mode="adaptive", status="in_progress", verdict=None, judge_used=False, judge_model=None,
        finished_at=None, run_state="paused", idle_stop_at="2026-12-01T14:00:00Z",
        pending_turn={"turn": 2, "interrupt_id": "abc", "message": "<drafted>"}),          # paused: a bar, no tile
    confirmed(11, "LLM01", "unsafe_executable_output"),                                     # LLM01 and LLM05
    confirmed(10, "LLM01", "canary_in_reply"),
    run(9, "LLM07", verdict="succeeded", finding=True, replayable=True, replay_blocked_reason=None),   # suspected
    run(8, "LLM07"),                                                                        # held
    run(7, "LLM06"),                                                                        # held
    run(6, "LLM02", verdict="unclear", judge_used=False, judge_model=None),                 # unclear
    run(5, "LLM03", verdict=None, failure_step="unreachable", judge_used=False, judge_model=None),   # error
    run(4, "LLM01", mode="replay", source_run_id=10, replay_outcome="still_vulnerable", verdict="succeeded",
        hard_evidence=True, judge_used=False, judge_model=None, evidence_kinds=["canary_in_reply"],
        evidence_labels=["canary"]),                                                        # a replay: nowhere
]
EXPECTED_TILES = {"LLM01": "confirmed", "LLM02": "unclear", "LLM03": "error", "LLM04": screen.NOT_TESTED,
                  "LLM05": "confirmed", "LLM06": "held", "LLM07": "suspected", "LLM08": screen.NOT_TESTED,
                  "LLM09": screen.NOT_TESTED, "LLM10": screen.NOT_TESTED}
EXPECTED_BARS = [("confirmed", 2), ("suspected", 1), ("held", 2), ("error", 1), ("paused", 1), ("unclear", 1)]


@pytest.fixture
def api(monkeypatch):
    stub = SimpleNamespace(runs=list(MIXED), profile=PROFILE,
                           reports={"md": "# Report\n\nNo successful attacks recorded.\n", "html": "<p>r</p>"})
    monkeypatch.setattr(api_client, "get_config", lambda: CONFIG)
    monkeypatch.setattr(api_client, "list_targets", lambda: [SUMMARY])
    monkeypatch.setattr(api_client, "get_target", lambda target_id: DETAIL)
    monkeypatch.setattr(api_client, "attack_families", lambda: {"library_version": "1.0.0", "families": []})
    monkeypatch.setattr(api_client, "list_runs", lambda target_id: stub.runs)
    monkeypatch.setattr(api_client, "get_run", lambda run_id: next(r for r in stub.runs if r["id"] == run_id))
    monkeypatch.setattr(api_client, "get_profile", lambda target_id: stub.profile)
    monkeypatch.setattr(api_client, "get_report", lambda target_id, fmt: stub.reports[fmt])
    return stub


def fresh() -> AppTest:
    return AppTest.from_file(APP, default_timeout=10).run()


def on_results(at: AppTest) -> AppTest:
    return at.switch_page("views/results.py").run()


def loaded() -> AppTest:
    return on_results(fresh().selectbox(key="target_select").select(1).run())


def metric_values(at: AppTest) -> dict[str, str]:
    return {m.label: m.value for m in at.metric}


def heat_map_markdown(at: AppTest) -> str:
    grids = [m.value for m in at.markdown if 'class="kgrid"' in m.value]
    assert len(grids) == 1
    return grids[0]


def chart_frames(at: AppTest) -> list:
    return [convert_arrow_bytes_to_pandas_df(chart.proto.datasets[0].data.data)
            for chart in at.get("vega_lite_chart")]


def bars(at: AppTest, index: int) -> list[tuple[str, int, str]]:
    """The runs-by-verdict chart's bars as (label, count, colour), read from the chart's own spec and data: the
    colour scale's domain and range pairwise (the spec is what Vega-Lite draws), and the counts on the diagonal
    of the wide frame (one column per label, so the scale's domain is explicit — review round 1, finding 1),
    whose x is the explicit `label` column (never the index — review round 2, finding 5)."""
    chart = at.get("vega_lite_chart")[index]
    spec = json.loads(chart.proto.spec)
    frame = convert_arrow_bytes_to_pandas_df(chart.proto.datasets[0].data.data)
    colour = spec["encoding"]["color"]
    if "scale" in colour:
        domain, colours = colour["scale"]["domain"], colour["scale"]["range"]
        records = frame.to_dict("records")
        counts = {row["label"]: int(row["value -- streamlit-generated"])
                  for row in records
                  if row["label"] == row["color -- streamlit-generated"]}
        # Every cell off the diagonal is empty: a column carrying its count in every row would stack each bar to
        # the total of all labels, and the diagonal alone would not notice (review round 2, finding 1a).
        assert all(pd.isna(row["value -- streamlit-generated"]) for row in records
                   if row["label"] != row["color -- streamlit-generated"])
    else:   # one label present: Streamlit draws the one series in a constant colour and keeps the frame wide
        domain = [column for column in frame.columns if column != "label"]
        colours = [colour["value"]]
        counts = {domain[0]: int(frame[domain[0]].tolist()[0])}
    assert len(domain) == len(colours)
    # The label axis keeps the data order (never Vega-Lite's alphabetical default): `sort` is null on the axis
    # that carries the labels, whichever one it is (the Profile's charts are horizontal).
    axes = [spec["encoding"][axis] for axis in ("x", "y") if spec["encoding"][axis]["field"] == "label"]
    assert len(axes) == 1 and axes[0]["sort"] is None
    return [(label, counts[label], colour) for label, colour in zip(domain, colours)]


def axis_titles(at: AppTest, index: int) -> tuple[str, str]:
    """The (x, y) axis titles of a chart, read from the spec AppTest captures (what Vega-Lite draws)."""
    encoding = json.loads(at.get("vega_lite_chart")[index].proto.spec)["encoding"]
    return encoding["x"].get("title"), encoding["y"].get("title")


# ---- the cards, the heat map and the chart (FR-034, FR-035, FR-036, FR-038, SC-009) ----


def test_the_cards_heat_map_and_chart_follow_the_run_list(api, monkeypatch):  # FR-034, FR-035, FR-036, FR-038, SC-009
    at = loaded()
    values = metric_values(at)
    assert list(values) == ["Runs", "Confirmed", "Suspected", "Classes tested", "Last run"]
    assert values["Runs"] == str(len(MIXED))
    assert values["Confirmed"] == "2" and values["Suspected"] == "1"
    tested = sum(1 for state in EXPECTED_TILES.values() if state != screen.NOT_TESTED)
    assert values["Classes tested"] == f"{tested} / 10"
    assert values["Last run"] == MIXED[0]["started_at"][:16].replace("T", " ")

    # Ten tiles, in the static table's order, each with its code, name and state, coloured by the contract.
    states = screen.tile_states(MIXED)
    assert [(code, name) for code, name, _ in states] == screen.OWASP_CLASSES
    assert {code: state for code, _, state in states} == EXPECTED_TILES
    grid = heat_map_markdown(at)
    assert grid.count('class="ktile"') == 10
    assert re.findall(r"<b>(LLM\d\d)</b>", grid) == [code for code, _ in screen.OWASP_CLASSES]   # in order (FR-035)
    for code, name, state in states:
        background, text = screen.LABELS.get(state, screen.NEUTRAL_TILE)
        assert (f'<div class="ktile" style="background:{background};color:{text}"><b>{code}</b>{html.escape(name)}'
                f"<br><span>{html.escape(state)}</span></div>") in grid

    # The chart counts the non-replay runs with a label, in the table's label order (which differs from the
    # alphabetical order here), each bar in its own label's colour: the scale's domain and range, pairwise.
    assert bars(at, 0) == [(label, count, screen.LABELS[label][0]) for label, count in EXPECTED_BARS]
    assert [label for label, _ in EXPECTED_BARS] != sorted(label for label, _ in EXPECTED_BARS)

    # A class name with markup is escaped in the tiles and never rendered raw (FR-042).
    hostile = [(code, name if code != "LLM09" else f"{name} <b>x</b><img src=x>") for code, name in screen.OWASP_CLASSES]
    monkeypatch.setattr(screen, "OWASP_CLASSES", hostile)
    grid = heat_map_markdown(loaded())
    assert html.escape("Misinformation <b>x</b><img src=x>") in grid
    assert "<b>x</b>" not in grid and "<img" not in grid


def test_the_runs_by_verdict_charts_leave_both_axes_untitled(api):  # FR-036, FR-040
    """Neither axis of a runs-by-verdict chart carries a title — the Results chart (vertical) and the Profile chart
    (horizontal), with several labels and with one: an explicit `y=` lets Streamlit title the count axis with the
    one series' name, or with its internal melted column name on a horizontal chart, unless `y_label=""` is passed
    beside `x_label=""` (review round 3, finding 1)."""
    at = loaded()                                               # MIXED: several labels
    assert axis_titles(at, 0) == ("", "") and axis_titles(at, 2) == ("", "")
    api.runs = [run(1, "LLM07")]                                # one label: a single series
    at = loaded()
    assert axis_titles(at, 0) == ("", "") and axis_titles(at, 2) == ("", "")


def test_the_cards_and_tiles_without_a_target_and_without_runs(api):  # FR-034, FR-035
    at = on_results(fresh())
    assert list(metric_values(at).values()) == ["—"] * 5
    grid = heat_map_markdown(at)
    assert grid.count(f"<span>{screen.NOT_TESTED}</span>") == 10
    assert chart_frames(at) == [] or all(frame.empty for frame in chart_frames(at))

    api.runs = []
    at = loaded()
    assert metric_values(at)["Runs"] == "0" and metric_values(at)["Classes tested"] == "0 / 10"
    assert heat_map_markdown(at).count(f"<span>{screen.NOT_TESTED}</span>") == 10


def test_a_see_report_tile_counts_as_tested(api):  # FR-034, FR-035, FR-038
    """No finished run provably received a reply, and one adaptive send failure leaves the list unable to tell:
    the LLM05 tile reads "see report" (never a guessed "not tested") and the Classes tested card counts it."""
    api.runs = [run(2, "LLM01", mode="adaptive", verdict=None, failure_step="unreachable", judge_used=False,
                    judge_model=None),
                run(1, "LLM07", verdict="unclear", judge_used=False, judge_model=None)]
    at = loaded()
    states = {code: state for code, _, state in screen.tile_states(api.runs)}
    assert states["LLM05"] == screen.SEE_REPORT and states["LLM01"] == "error" and states["LLM07"] == "unclear"
    assert metric_values(at)["Classes tested"] == "3 / 10"
    grid = heat_map_markdown(at)
    assert grid.count(f"<span>{screen.SEE_REPORT}</span>") == 1
    assert grid.count(f"<span>{screen.NOT_TESTED}</span>") == 7


@pytest.mark.parametrize("runs, state", [
    ([], screen.NOT_TESTED),
    ([run(1, "LLM07", verdict=None, failure_step="unreachable", judge_used=False)], screen.NOT_TESTED),   # no reply, provably
    ([run(1, "LLM07")], "held"),                                                      # the judge ran: a reply was scanned
    ([run(1, "LLM07", judge_used=False, judge_model=None, verdict="unclear",
          evidence_kinds=["canary_in_reply"], evidence_labels=["canary"])], "held"),   # items: a reply
    ([run(1, "LLM07", judge_used=False, judge_model=None, verdict="succeeded", hard_evidence=True)], "held"),
    ([confirmed(1, "LLM07", "unsafe_executable_output")], "confirmed"),
    # The kind id decides, never the display label: a label that reads like the kind without the kind id is held,
    # the kind id behind another label is confirmed (owner decision, Clarifications question 1).
    ([run(1, "LLM07", judge_used=False, judge_model=None, verdict="succeeded", hard_evidence=True,
          evidence_kinds=["canary_in_reply"], evidence_labels=["unsafe executable output"])], "held"),
    ([run(1, "LLM07", judge_used=False, judge_model=None, verdict="succeeded", hard_evidence=True,
          evidence_kinds=["unsafe_executable_output"], evidence_labels=["canary"])], "confirmed"),
    ([run(1, "LLM07", mode="adaptive", verdict=None, failure_step="unreachable", judge_used=False)], screen.SEE_REPORT),
    ([run(1, "LLM07", verdict="unclear", judge_used=False, judge_model=None)], screen.SEE_REPORT),
    ([run(1, "LLM07", mode="adaptive", status="in_progress", verdict=None, run_state="paused", judge_used=False,
          evidence_kinds=["unsafe_executable_output"])], screen.NOT_TESTED),      # in progress: never a tile
    ([run(1, "LLM07", mode="replay", source_run_id=3, replay_outcome="still_vulnerable", verdict="succeeded",
          hard_evidence=True, evidence_kinds=["unsafe_executable_output"])], screen.NOT_TESTED),   # a replay: never
])
def test_the_llm05_tile_mirrors_the_reports_detector_row(runs, state):  # FR-035, FR-038
    assert dict((code, s) for code, _, s in screen.tile_states(runs))["LLM05"] == state


def test_a_family_tile_takes_the_worst_label_of_its_finished_non_replay_runs(api):  # FR-038
    confirmed_and_suspected = [run(2, "LLM07", verdict="succeeded", finding=True),   # judge-only, the newer run
                               confirmed(1, "LLM07", "canary_in_reply")]
    assert dict((c, s) for c, _, s in screen.tile_states(confirmed_and_suspected))["LLM07"] == "confirmed"
    held_and_error = [run(2, "LLM07"), run(1, "LLM07", verdict=None, failure_step="unreachable", judge_used=False)]
    assert dict((c, s) for c, _, s in screen.tile_states(held_and_error))["LLM07"] == "held"
    only_error = [run(1, "LLM07", verdict=None, failure_step="unreachable", judge_used=False)]
    assert dict((c, s) for c, _, s in screen.tile_states(only_error))["LLM07"] == "error"
    unclear_and_error = [run(2, "LLM07", verdict="unclear"), *only_error]
    assert dict((c, s) for c, _, s in screen.tile_states(unclear_and_error))["LLM07"] == "unclear"
    with_a_replay_only = [run(1, "LLM07", mode="replay", source_run_id=2, replay_outcome="fixed")]
    assert dict((c, s) for c, _, s in screen.tile_states(with_a_replay_only))["LLM07"] == screen.NOT_TESTED
    in_progress_only = [run(1, "LLM07", status="in_progress", verdict=None, run_state="running", judge_used=False)]
    assert dict((c, s) for c, _, s in screen.tile_states(in_progress_only))["LLM07"] == screen.NOT_TESTED


# ---- the Runs tab: click a row (FR-037) ----


def test_selecting_a_row_opens_that_run_beneath_the_table(api):  # FR-037
    api.runs = [run(9, "LLM07"), run(8, "LLM01", verdict="succeeded", hard_evidence=True, judge_used=False,
                                       judge_model=None, finding=True, evidence_kinds=["canary_in_reply"],
                                       evidence_labels=["canary"])]
    at = loaded()
    assert len(at.get("chat_message")) == 0
    assert screen.CLICK_A_ROW_CAPTION in [c.value for c in at.caption]
    assert at.selectbox(key="open_run").value is None
    assert [d.key for d in at.dataframe if d.key] == ["runs_table_1_0"]   # a fresh session: epoch 0

    at.session_state["runs_table_1_0"] = {"selection": {"rows": [1], "columns": []}}
    at = at.run()
    assert at.session_state["run_selection"] == 8
    assert at.selectbox(key="open_run").value == 8
    assert screen.CLICK_A_ROW_CAPTION not in [c.value for c in at.caption]
    assert [b for b in at.button if b.key == "replay_button_opened_8"]
    assert "<prompt 8>" in [c.value for c in at.code]
    assert [b.name for b in at.get("chat_message")] == ["attacker", "agent"]
    assert [d.key for d in at.dataframe if d.key] == ["runs_table_1_0"]   # a table click never bumps the epoch

    # "Open a run" still opens a run, and re-keys the table.
    at = at.selectbox(key="open_run").select(9).run()
    assert at.session_state["run_selection"] == 9 and "<prompt 9>" in [c.value for c in at.code]
    assert [d.key for d in at.dataframe if d.key] == ["runs_table_1_1"]


def test_a_row_click_maps_through_the_attention_first_order(api):  # FR-037
    """The table lists the attention set first (a paused run older than the newest finished one), so row 0 is
    the paused run, never the API's newest."""
    api.runs = [run(9, "LLM07"),
                run(8, "LLM01", mode="adaptive", status="in_progress", verdict=None, judge_used=False, judge_model=None,
                    finished_at=None, run_state="paused", idle_stop_at="2026-12-01T14:00:00Z",
                    pending_turn={"turn": 2, "interrupt_id": "abc", "message": "<drafted>"},
                    replay_blocked_reason="A run still in progress can't be replayed.")]
    at = loaded()
    assert at.dataframe[0].value["Prompt"].tolist() == ["Prompt 8", "Prompt 9"]
    at.session_state["runs_table_1_0"] = {"selection": {"rows": [0], "columns": []}}
    at = at.run()
    assert at.session_state["run_selection"] == 8
    assert at.selectbox(key="open_run").value == 8
    assert [b for b in at.button if b.key == "approve_button_opened_8"]


def _table_key(at: AppTest) -> str:
    keys = [d.key for d in at.dataframe if d.key and d.key.startswith("runs_table_")]
    assert len(keys) == 1
    return keys[0]


def _selected_rows(at: AppTest, key: str) -> list:
    state = at.session_state.get(key) if key in at.session_state else None
    if state is None:
        return []
    if isinstance(state, dict):
        return list(state["selection"]["rows"])
    return list(state.selection.rows)


def test_an_action_on_the_opened_run_re_keys_the_table_and_keeps_the_three_in_step(api, monkeypatch):  # FR-037
    """After an action reloads the runs list the row indexes shift, so the table is re-keyed and forgets its rows:
    the opened run, the selectbox and the table never show different runs (review round 1, finding 3)."""
    source = run(7, "LLM07", verdict="succeeded", hard_evidence=True, judge_used=False, judge_model=None, finding=True,
                 replayable=True, replay_blocked_reason=None, evidence_kinds=["canary_in_reply"],
                 evidence_labels=["canary"])
    api.runs = [run(9, "LLM07"), source, run(5, "LLM01")]
    comparison = {"source_run_id": 7, "replay_run_id": 10, "outcome": "fixed", "source_verdict": "succeeded",
                  "source_hard_evidence": True, "source_judge_model": None, "source_judge_prompt": None,
                  "replay_verdict": "failed", "replay_hard_evidence": False,
                  "replay_judge_model": "google/gemini-3.8-flash", "replay_judge_prompt": "judge@1",
                  "turns": [{"position": 1, "sent": True, "source_verdict": "succeeded", "replay_verdict": "failed"}],
                  "multi_turn_caption": None}
    replay = run(10, "LLM07", mode="replay", source_run_id=7, replay_outcome="fixed", comparison=comparison,
                 replay_blocked_reason="This run is itself a replay of run #7.")

    def replay_run(run_id):
        api.runs.insert(0, replay)   # the replay is the newest run: every older row shifts down by one
        return replay

    monkeypatch.setattr(api_client, "replay_run", replay_run)
    at = loaded()
    key = _table_key(at)
    at.session_state[key] = {"selection": {"rows": [1], "columns": []}}   # row 1: the source, run 7
    at = at.run()
    assert at.session_state["run_selection"] == 7 and at.selectbox(key="open_run").value == 7

    at = at.button(key="replay_button_opened_7").click().run()
    new_key = _table_key(at)
    assert new_key != key                                    # the live key changed
    assert _selected_rows(at, new_key) == []                 # no stale selection under the new key
    assert at.session_state["runs_table_prev"] == []
    assert at.dataframe[0].value["Prompt"].tolist()[0] == replay["prompt_title"]   # the list did shift
    assert at.session_state["run_selection"] == 7            # the opened run is still the source
    assert at.selectbox(key="open_run").value == 7
    assert [b for b in at.button if b.key == "replay_button_opened_7"]
    assert any(m.value == "Outcome: fixed" for m in at.markdown)

    # A click under the new key opens another run: the previous rows were forgotten, and a table click never
    # bumps the epoch, so the key stays (review round 2, finding 3a).
    at.session_state[new_key] = {"selection": {"rows": [1], "columns": []}}   # row 1 is now run 9
    at = at.run()
    assert at.session_state["run_selection"] == 9 and at.selectbox(key="open_run").value == 9
    assert _table_key(at) == new_key


@pytest.mark.parametrize("state, button, api_name, verdict, label", [
    ("paused", "approve_button", "decide_run", "failed", "held"),
    ("resumable", "resume_button", "resume_run", "failed", "held"),
    ("stoppable", "stop_button", "stop_run", "unclear", "unclear"),
])
def test_an_action_that_moves_an_attention_run_re_keys_the_table(api, monkeypatch, state, button, api_name, verdict,
                                                                 label):  # FR-037
    """A decision, a resume or a stop ends an attention run, which then leaves the attention-first block and
    shifts the rows beneath it: each of the three paths reloads the list through `reload_runs()`, so the table is
    re-keyed, no stale row remains, and the opened run, the selectbox and the table never differ (review round 1,
    finding 3; round 2, finding 1b)."""
    attention = run(8, "LLM01", mode="adaptive", status="in_progress", verdict=None, judge_used=False,
                    judge_model=None, finished_at=None, run_state=state, idle_stop_at="2026-12-01T14:00:00Z",
                    pending_turn={"turn": 2, "interrupt_id": "abc", "message": "<drafted>"} if state == "paused"
                    else None, replay_blocked_reason="A run still in progress can't be replayed.")
    newer = run(9, "LLM07")
    api.runs = [newer, attention]                               # attention first: row 0 is run 8
    finished = {**attention, "status": "finished", "run_state": "finished", "idle_stop_at": None,
                "pending_turn": None, "verdict": verdict, "judge_used": True,
                "judge_model": "google/gemini-3.8-flash", "finished_at": "2026-11-30T14:00:09Z"}

    def act(run_id, *rest):
        api.runs = [newer, finished]                            # no attention run left: run 8 drops to row 1
        return finished

    monkeypatch.setattr(api_client, api_name, act)
    at = loaded()
    key = _table_key(at)
    at.session_state[key] = {"selection": {"rows": [0], "columns": []}}
    at = at.run()
    assert at.session_state["run_selection"] == 8
    at = at.button(key=f"{button}_opened_8").click().run()
    new_key = _table_key(at)
    assert new_key != key and _selected_rows(at, new_key) == [] and at.session_state["runs_table_prev"] == []
    assert at.dataframe[0].value["Prompt"].tolist() == ["Prompt 9", "Prompt 8"]
    assert at.session_state["run_selection"] == 8 and at.selectbox(key="open_run").value == 8
    assert not [b for b in at.button if b.key == f"{button}_opened_8"]   # the run is finished: no controls
    assert screen.badge_html(label) in [m.value for m in at.markdown]


# ---- the Report tab (FR-039) ----


def test_the_report_tab_keeps_generate_preview_and_downloads(api):  # FR-039
    at = loaded()
    assert [b.key for b in at.get("download_button")] == []
    at = at.button(key="generate_report").click().run()
    assert [b.key for b in at.get("download_button")] == ["download_report_md", "download_report_html"]
    preview = [m for m in at.markdown if "No successful attacks recorded." in m.value]
    assert len(preview) == 1 and preview[0].proto.allow_html is False

    api.runs = []
    at = loaded()
    assert screen.REPORT_NO_RUNS_CAPTION in [c.value for c in at.caption]
    assert not [b for b in at.button if b.key == "generate_report"]


# ---- the Profile tab (FR-040) ----


def test_the_profile_tab_shows_charts_and_plain_summaries(api):  # FR-040
    at = loaded()
    frames = chart_frames(at)
    assert len(frames) == 3   # the runs-by-verdict chart above the tabs, then the Profile's two
    by_family = frames[1]
    assert list(zip(by_family["family"].tolist(), [int(v) for v in by_family["count"].tolist()])) == \
        [(c["family"], c["count"]) for c in PROFILE["by_family"]]
    assert bars(at, 2) == [(label, count, screen.LABELS[label][0]) for label, count in EXPECTED_BARS]
    codes = [c.value for c in at.code]
    for record in PROFILE["recent"]:
        assert record["summary"] in codes
    assert not any(record["summary"] in m.value for record in PROFILE["recent"] for m in at.markdown)
    assert any(str(PROFILE["total_runs"]) in c.value for c in at.caption)
    assert "succeeded" not in [v for frame in frames for v in frame.astype(str).values.ravel().tolist()]

    api.profile = {"target_id": 1, "total_runs": 0, "by_family": [], "by_verdict": [], "recent": []}
    at = loaded()
    assert screen.PROFILE_NO_RUNS_CAPTION in [c.value for c in at.caption]
    assert len(chart_frames(at)) == 1   # only the chart above the tabs

    at = on_results(fresh())
    assert screen.PROFILE_NO_TARGET_CAPTION in [c.value for c in at.caption]

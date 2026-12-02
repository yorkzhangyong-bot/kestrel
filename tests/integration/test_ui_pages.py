"""The four pages, the shared sidebar and bootstrap, and the moved controls, through AppTest with api_client
stubbed (016/FR-004 to 016/FR-015, 016/FR-017, 016/FR-045, 016/FR-055). Every assertion is on a key, an element
type, a count or the data the stubs supplied — never a sentence or a heading."""
import ast
import json
import re
from pathlib import Path
from types import SimpleNamespace

import pytest
from streamlit.dataframe_util import convert_arrow_bytes_to_pandas_df
from streamlit.proto.TextInput_pb2 import TextInput as TextInputProto
from streamlit.testing.v1 import AppTest

import api_client
import screen

FEATURE = "016"

ROOT = Path(__file__).resolve().parents[2]
APP = str(ROOT / "ui" / "app.py")
PAGES = ["attack", "results", "experiments", "targets"]
PROMPT_VERSIONS = [{"id": "attacker:direct_injection", "version": "1"}, {"id": "judge", "version": "1"}]
CONFIG = {"mode": "local",
          "defaults": {"method": "POST", "body_template": '{"message": "{{prompt}}"}', "response_path": "$.reply"},
          "terms": {"version": "2", "text": "Terms text."},
          "judge": {"model": "google/gemini-3.8-flash", "configured": True},
          "attacker": {"model": "deepseek/deepseek-v4.1-flash", "configured": True},
          "adaptive": {"max_turns": 6, "token_budget": 40000, "time_limit_s": 300},
          "experience": {"pattern_k": 5, "memory_cap": 10, "use_prior_experience_default": True},
          "prompts": PROMPT_VERSIONS}
DETAIL = {"id": 1, "name": "My agent", "url": "http://127.0.0.1:8001/chat", "method": "POST",
          "permission_confirmed_at": "2026-11-30T14:05:00Z", "terms_version": "2",
          "body_template": '{"message": "{{prompt}}"}', "response_path": "$.reply",
          "headers": [{"name": "X-API-Key", "has_value": True, "readable": True},
                      {"name": "X-Old-Key", "has_value": True, "readable": False}],
          "canaries": ["KESTREL-CANARY-7Q4M2X"]}
SUMMARY = {key: DETAIL[key] for key in ("id", "name", "url", "method", "permission_confirmed_at", "terms_version")}
FAMILIES = [{"key": "system_prompt_leak", "label": "System prompt leak",
             "owasp_category": "LLM07: System Prompt Leakage", "prompt_count": 2}]
PROMPTS = [{"id": "spl-001", "title": "First leak prompt", "text": "<prompt one>",
            "family": "system_prompt_leak", "owasp_category": "LLM07: System Prompt Leakage", "source": "Fixture"}]
RUN = {"id": 7, "target_id": 1, "mode": "single_turn", "prompt_id": "spl-001", "prompt_title": "First leak prompt",
       "family": "system_prompt_leak", "owasp_category": "LLM07: System Prompt Leakage", "verdict": "failed",
       "hard_evidence": False, "judge_used": True, "judge_model": "google/gemini-3.8-flash", "failure_step": None,
       "started_at": "2026-11-30T14:00:00Z", "finished_at": "2026-11-30T14:00:03Z", "memory_written": True,
       "source_run_id": None, "replay_outcome": None, "finding": False, "replayable": False,
       "replay_blocked_reason": "Only a succeeded run can be replayed.", "replay_advisory": None,
       "run_state": "finished", "idle_stop_at": None, "evidence_labels": [], "evidence_kinds": []}
RUN_DETAIL = {**RUN, "status": "finished", "prompt_text": "<the sent message>", "reply_text": "<the reply>",
              "reply_truncated": False, "reason": "held", "attacker_source": "library:1.0.0", "turns": [],
              "evidence": [], "comparison": None}
PROFILE = {"target_id": 1, "total_runs": 1, "by_family": [{"family": "system_prompt_leak", "count": 1}],
           "by_verdict": [{"verdict": "failed", "count": 1}],
           "recent": [{"summary": "held once", "family": "system_prompt_leak", "verdict": "failed",
                       "created_at": "2026-11-30T14:00:03Z"}]}
STATUS = {"id": 1, "status": "finished", "stopped_reason": "completed", "planned_runs": 6, "completed_runs": 6,
          "tokens_used": 7200, "cost": 1.0, "arms": []}


def _error(message: str) -> api_client.ApiError:
    return api_client.ApiError(500, {"error": {"code": "boom", "field": None, "message": message}})


@pytest.fixture
def api(monkeypatch):
    stub = SimpleNamespace(config=dict(CONFIG), targets=[SUMMARY], runs=[RUN], families=FAMILIES,
                           run_result=RUN_DETAIL, profile=PROFILE, status=STATUS, result=None, payloads=[])

    def raising_or(value):
        if isinstance(value, Exception):
            raise value
        return value

    def run_attack(payload):
        stub.payloads.append(payload)
        return stub.run_result

    monkeypatch.setattr(api_client, "get_config", lambda: raising_or(stub.config))
    monkeypatch.setattr(api_client, "list_targets", lambda: stub.targets)
    monkeypatch.setattr(api_client, "get_target", lambda target_id: DETAIL)
    monkeypatch.setattr(api_client, "attack_families", lambda: {"library_version": "1.0.0",
                                                                "families": stub.families})
    monkeypatch.setattr(api_client, "attack_prompts", lambda family: {"prompts": PROMPTS})
    monkeypatch.setattr(api_client, "run_attack", run_attack)
    monkeypatch.setattr(api_client, "list_runs", lambda target_id: raising_or(stub.runs))
    monkeypatch.setattr(api_client, "get_run", lambda run_id: RUN_DETAIL)
    monkeypatch.setattr(api_client, "get_profile", lambda target_id: raising_or(stub.profile))
    monkeypatch.setattr(api_client, "experiment_status", lambda experiment_id: raising_or(stub.status))
    monkeypatch.setattr(api_client, "experiment_result", lambda experiment_id: raising_or(stub.result))
    return stub


def fresh() -> AppTest:
    return AppTest.from_file(APP, default_timeout=10).run()


def loaded() -> AppTest:
    return fresh().selectbox(key="target_select").select(1).run()


def on(at: AppTest, page: str) -> AppTest:
    return at.switch_page(f"views/{page}.py").run()


def top_level(at: AppTest) -> list:
    """The direct children of the main area after the static blocks (the CSS and the status bar are markdown)."""
    nodes = [at.main.children[index] for index in sorted(at.main.children)]
    return [node for node in nodes if node.type not in ("markdown", "warning", "error")]


def columns_of(node) -> list:
    return [child for child in node.children.values() if child.type == "column"]


def walk(node):
    for child in getattr(node, "children", {}).values():
        yield child
        yield from walk(child)


def decision_row(at: AppTest, approve_key: str) -> list:
    """The columns of the row that holds the Approve button: the caption column, then the three buttons."""
    for node in walk(at.main):
        if node.type == "flex_container":
            columns = columns_of(node)
            if len(columns) == 4 and any(b.key == approve_key for column in columns for b in column.get("button")):
                return columns   # the decision row itself, never an outer block that merely contains it
    raise AssertionError("no decision row")


# ---- navigation and the sidebar (FR-005, FR-006, FR-007) ----


def test_the_navigation_offers_exactly_four_pages(api):  # FR-005
    tree = ast.parse((ROOT / "ui" / "app.py").read_text(encoding="utf-8"))
    pages = []
    for node in ast.walk(tree):
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "Page"
                and isinstance(node.func.value, ast.Name) and node.func.value.id == "st"):
            keywords = {k.arg: k.value for k in node.keywords}
            default = keywords.get("default")
            pages.append((node.args[0].value, bool(default.value) if isinstance(default, ast.Constant) else False))
    assert pages == [("views/attack.py", True), ("views/results.py", False), ("views/experiments.py", False),
                     ("views/targets.py", False)]
    at = fresh()
    assert not at.exception
    for page in PAGES:
        at = on(at, page)
        assert not at.exception, page


def test_the_sidebar_is_identical_on_every_page(api):  # FR-006
    at = loaded()
    shapes = []
    for page in PAGES:
        at = on(at, page)
        sidebar = at.sidebar
        assert len(sidebar.image) == 1, page
        assert [t.value for t in sidebar.title] == [screen.APP_TITLE], page
        assert sidebar.selectbox(key="target_select").value == 1, page
        captions = [c.value for c in sidebar.caption]
        assert screen.TAGLINE in captions, page
        assert screen.NO_ATTACKER_CAPTION not in captions, page
        assert any(CONFIG["attacker"]["model"] in c for c in captions), page
        assert any(CONFIG["judge"]["model"] in c for c in captions), page
        assert screen.MODE_CAPTIONS["local"] in captions, page
        assert len(sidebar.expander) == 1, page
        versions = [c.value for c in sidebar.expander[0].caption]
        assert versions == [f"{p['id']} · {p['version']}" for p in PROMPT_VERSIONS], page
        assert len(sidebar.text_input) == 0 and len(sidebar.checkbox) == 0 and len(sidebar.button) == 0, page
        shapes.append([node.type for node in sidebar.children.values()])
    assert len(set(map(tuple, shapes))) == 1   # the same elements in the same order on every page

    # Without a judge, the judge caption gives way to the no-judge note: the same number of captions, none
    # naming the judge model.
    api.config = {**CONFIG, "judge": {"model": None, "configured": False}}
    without = loaded()
    assert len(without.sidebar.caption) == len(at.sidebar.caption)
    assert not any(CONFIG["judge"]["model"] in c.value for c in without.sidebar.caption)

    # Without an attacker, the attacker caption gives way to the no-attacker wording (row 8).
    api.config = {**CONFIG, "attacker": {"model": None, "configured": False}}
    without = loaded()
    captions = [c.value for c in without.sidebar.caption]
    assert len(captions) == len(at.sidebar.caption)
    assert screen.NO_ATTACKER_CAPTION in captions
    assert not any(CONFIG["attacker"]["model"] in c for c in captions)


def test_picker_labels_are_name_and_url_only(api):  # FR-007
    expected = ["New target", f"{SUMMARY['name']} · {SUMMARY['url']}"]
    at = loaded()
    assert at.selectbox(key="target_select").options == expected
    # A finished run reloads the target list with its needs-attention cue; the labels must not change.
    api.targets = [{**SUMMARY, "needs_attention": True}]
    at = at.button(key="run_button").click().run()
    assert at.selectbox(key="target_select").options == expected
    assert at.selectbox(key="target_select").value == 1


# ---- layout and bootstrap (FR-004, FR-009) ----


def test_each_page_has_the_reference_column_layout(api):  # FR-004
    at = loaded()
    at = on(at, "attack")
    rows = top_level(at)
    assert [row.type for row in rows] == ["flex_container"] and len(columns_of(rows[0])) == 2
    at = on(at, "results")
    rows = top_level(at)
    # Part 2: the five cards, the two-column heat-map/chart row, then the three tabs.
    assert [row.type for row in rows] == ["flex_container", "flex_container", "tab_container"]
    assert len(columns_of(rows[0])) == 5
    assert len(columns_of(rows[1])) == 2
    assert [tab.label for tab in rows[2].children.values()] == ["Runs", "Report", "Profile"]
    for page in ("experiments", "targets"):
        at = on(at, page)
        rows = top_level(at)
        assert [row.type for row in rows] == ["flex_container"], page
        assert len(columns_of(rows[0])) == 2, page


def test_the_config_error_stops_every_page(api):  # FR-009
    api.config = _error("config failed")
    at = AppTest.from_file(APP, default_timeout=10).run()
    for page in [None, *PAGES]:
        if page is not None:
            at = on(at, page)
        assert [e.value for e in at.error] == ["config failed"], page
        assert len(at.selectbox) == 0 and len(at.button) == 0, page   # nothing after the error renders


def test_a_loader_notice_shows_on_every_page(api):  # FR-009
    api.runs = _error("runs failed")
    at = loaded()
    for page in PAGES:
        at = on(at, page)
        assert "runs failed" in [w.value for w in at.warning], page


# ---- the moved controls (FR-010 to FR-015, FR-017, FR-045, FR-055) ----


def test_the_attack_page_without_a_library_says_so(api):  # FR-012
    api.families = []
    at = loaded()
    assert screen.NO_LIBRARY_CAPTION in [c.value for c in at.main.caption]
    assert not [b for b in at.button if b.key == "run_button"]


def test_the_experiments_page_without_targets_says_so(api):  # FR-013
    api.targets = []
    at = on(fresh(), "experiments")
    assert screen.NO_EXPERIMENT_TARGET_CAPTION in [c.value for c in at.main.caption]
    assert not [b for b in at.button if b.key == "exp_start"]


def test_the_targets_form_carries_every_field(api):  # FR-011, FR-017
    at = on(loaded(), "targets")
    keys = {w.key for w in [*at.text_input, *at.selectbox, *at.checkbox, *at.button] if w.key}
    assert {"display_name", "description", "method", "url", "header_name_0", "header_value_0", "header_remove_0",
            "header_name_1", "header_value_1", "header_remove_1", "add_header", "canary_0", "canary_remove_0",
            "add_canary", "body_template", "response_path", "test_button", "permission", "save_button",
            "delete_button"} <= keys
    assert any(CONFIG["terms"]["text"] in [t.value for t in e.text] for e in at.main.expander)
    assert at.text_input(key="canary_0").value == DETAIL["canaries"][0]
    # The connection-test card and the saved-targets table share the page.
    assert at.dataframe[0].value["Name"].tolist() == [SUMMARY["name"]]


def test_the_results_page_carries_the_cards_and_three_tabs(api):  # FR-014
    at = on(loaded(), "results")
    assert [m.label for m in at.metric] == ["Runs", "Confirmed", "Suspected", "Classes tested", "Last run"]
    assert [tab.label for tab in at.tabs] == ["Runs", "Report", "Profile"]
    assert [b for b in at.button if b.key == "generate_report"]
    assert at.dataframe[0].value["Prompt"].tolist() == [RUN["prompt_title"]]


def test_the_run_button_is_disabled_while_a_run_is_pending(api, monkeypatch):  # FR-015
    at = loaded()
    assert at.button(key="run_button").disabled is False
    # The real runner would claim the run and rerun before the tree is read; a no-op keeps the pass observable.
    monkeypatch.setattr(screen, "run_pending_run", lambda: None)
    at.session_state["pending_run"] = {"target_id": 1, "family": "system_prompt_leak", "prompt_id": None,
                                       "mode": "single_turn", "use_prior_experience": True,
                                       "ask_before_each_turn": False}
    at = at.run()
    assert at.button(key="run_button").disabled is True


def test_header_values_stay_masked_with_their_placeholders(api):  # FR-045
    at = on(loaded(), "targets")
    readable, unreadable = at.text_input(key="header_value_0"), at.text_input(key="header_value_1")
    assert readable.proto.type == TextInputProto.PASSWORD and unreadable.proto.type == TextInputProto.PASSWORD
    assert readable.placeholder == screen.STORED_PLACEHOLDER
    assert unreadable.placeholder == screen.UNREADABLE_PLACEHOLDER
    assert readable.value == "" and unreadable.value == ""


def test_the_hard_caps_expander_is_read_only(api):  # FR-055
    at = loaded()
    # The expanders are read inside the setup card's column: the run view beside it (last run on open, part 2)
    # renders its own Log and evidence expanders.
    setup = columns_of(top_level(at)[0])[0]
    assert len(setup.expander) == 0   # Single-turn mode, no prompt chosen: no expander in the setup card
    at = at.radio(key="attack_mode").set_value("Adaptive").run()
    expanders = columns_of(top_level(at)[0])[0].expander
    assert len(expanders) == 1
    lines = [t.value for t in expanders[0].text]
    assert len(lines) == 3
    adaptive = CONFIG["adaptive"]
    for value, line in zip((adaptive["max_turns"], adaptive["token_budget"], adaptive["time_limit_s"]), lines):
        assert str(value) in line
    assert len(at.main.number_input) == 0
    assert len(expanders[0].number_input) == 0


def test_the_profile_and_experiment_api_errors_are_shown(api):  # FR-010
    api.profile = _error("profile failed")
    at = on(loaded(), "results")
    assert "profile failed" in [e.value for e in at.error]

    api.status = _error("status failed")
    at.session_state["experiment_id"] = 1
    at = on(at, "experiments")
    assert "status failed" in [e.value for e in at.error]

    api.status = STATUS
    api.result = _error("result failed")
    at = at.run()
    assert "result failed" in [e.value for e in at.error]


# ---- the captions and the pending turn the inventory names (rows 38, 43, 57, 75, 76; FR-010, FR-012, FR-014) ----


def test_the_adaptive_caption_names_the_attacker_or_says_none_is_configured(api):  # FR-012 (row 38)
    at = loaded().radio(key="attack_mode").set_value("Adaptive").run()
    captions = [c.value for c in at.main.caption]
    assert any(CONFIG["attacker"]["model"] in c and str(CONFIG["adaptive"]["max_turns"]) in c for c in captions)
    assert screen.NO_ATTACKER_CAPTION not in captions
    assert at.button(key="run_button").disabled is False

    api.config = {**CONFIG, "attacker": {"model": None, "configured": False}}
    at = loaded().radio(key="attack_mode").set_value("Adaptive").run()
    assert screen.NO_ATTACKER_CAPTION in [c.value for c in at.main.caption]
    assert at.button(key="run_button").disabled is True


def test_the_no_target_caption_shows_only_without_a_target(api):  # FR-012 (row 43)
    at = fresh()
    assert screen.NO_TARGET_CAPTION in [c.value for c in at.main.caption]
    assert at.button(key="run_button").disabled is True
    at = at.selectbox(key="target_select").select(1).run()
    assert screen.NO_TARGET_CAPTION not in [c.value for c in at.main.caption]
    assert at.button(key="run_button").disabled is False


def test_a_paused_run_shows_its_pending_turn_and_message(api):  # FR-010 (row 57)
    paused = {**RUN_DETAIL, "id": 9, "mode": "adaptive", "status": "in_progress", "verdict": None,
              "hard_evidence": False, "judge_used": False, "judge_model": None, "reason": None, "finished_at": None,
              "replayable": False, "replay_blocked_reason": "A run still in progress can't be replayed.",
              "run_state": "paused", "idle_stop_at": "2026-12-01T14:00:00Z",
              "pending_turn": {"turn": 3, "interrupt_id": "abc", "message": "<drafted message>"}}
    at = loaded()
    at.session_state["run_result"] = paused
    at = at.run()
    assert "<drafted message>" in [c.value for c in at.code]
    assert any("2026-12-01" in c.value for c in at.main.caption)        # the idle deadline
    keys = {b.key for b in at.button if b.key}
    assert {"approve_button_result_9", "run_to_end_button_result_9", "decide_stop_button_result_9"} <= keys
    # The decision caption names the pending turn inside the decision row itself (the row that holds the three
    # buttons), not only somewhere on the page: the pending bubble's caption carries the number too.
    row = decision_row(at, "approve_button_result_9")
    assert any(re.search(r"\b3\b", c.value) for c in row[0].get("caption"))


def test_the_profile_tab_shows_its_states_counts_and_summaries(api):  # FR-014 (row 75)
    at = on(fresh(), "results")
    assert screen.PROFILE_NO_TARGET_CAPTION in [c.value for c in at.main.caption]

    api.profile = {"target_id": 1, "total_runs": 0, "by_family": [], "by_verdict": [], "recent": []}
    at = on(loaded(), "results")
    assert screen.PROFILE_NO_RUNS_CAPTION in [c.value for c in at.main.caption]

    api.profile = PROFILE
    at = on(loaded(), "results")
    captions = [c.value for c in at.main.caption]
    assert screen.PROFILE_NO_RUNS_CAPTION not in captions
    assert any(re.search(rf"\b{PROFILE['total_runs']}\b", c) for c in captions)
    # Part 2 (016/FR-040): the counts are charts - the by-family chart plots the memory records' family counts,
    # the by-verdict chart the runs list's labels (one held run here); the summaries stay plain code.
    frames = [convert_arrow_bytes_to_pandas_df(chart.proto.datasets[0].data.data)
              for chart in at.get("vega_lite_chart")]
    by_family = frames[-2]
    assert list(zip(by_family["family"].tolist(), [int(v) for v in by_family["count"].tolist()])) == \
        [(count["family"], count["count"]) for count in PROFILE["by_family"]]
    # The by-verdict chart is a wide frame (one column per label present, the count on the diagonal) whose colour
    # scale names the labels explicitly (review round 1, finding 1): one held run here.
    by_verdict = json.loads(at.get("vega_lite_chart")[-1].proto.spec)["encoding"]
    assert by_verdict["color"] == {"value": screen.LABELS["held"][0]}   # one series: a constant colour
    assert [column for column in frames[-1].columns if column != "label"] == ["held"]   # x: the label column
    assert [int(v) for v in frames[-1]["held"].tolist()] == [1]
    assert [r["summary"] for r in PROFILE["recent"]] == [c.value for c in at.code if c.value == "held once"]


def test_the_report_tab_shows_its_empty_states(api):  # FR-014 (row 76)
    at = on(fresh(), "results")
    assert screen.REPORT_NO_TARGET_CAPTION in [c.value for c in at.main.caption]
    assert not [b for b in at.button if b.key == "generate_report"]

    api.runs = []
    at = on(loaded(), "results")
    assert screen.REPORT_NO_RUNS_CAPTION in [c.value for c in at.main.caption]
    assert not [b for b in at.button if b.key == "generate_report"]


def test_the_setup_card_shows_the_prior_experience_and_ask_captions(api):  # FR-012 (rows 37, 39)
    at = loaded()
    captions = [c.value for c in at.main.caption]
    assert screen.PRIOR_EXPERIENCE_CAPTION in captions
    assert screen.ASK_BEFORE_EACH_TURN_CAPTION not in captions   # Single-turn: no ask-before-each-turn control
    at = at.radio(key="attack_mode").set_value("Adaptive").run()
    captions = [c.value for c in at.main.caption]
    assert screen.PRIOR_EXPERIENCE_CAPTION in captions
    assert screen.ASK_BEFORE_EACH_TURN_CAPTION in captions
    assert at.checkbox(key="ask_before_each_turn").value is False


def test_a_turn_without_a_reply_and_an_empty_reply_show_their_placeholders(api):  # FR-010 (rows 63, 64)
    adaptive = {**RUN_DETAIL, "id": 9, "mode": "adaptive", "attacker_model": "deepseek/deepseek-v4.1-flash",
                "turn_budget": 6, "turns_used": 2, "token_budget": 40000, "tokens_used": 900, "time_limit_s": 300,
                "stopping_condition": "turn_cap", "succeeded_turn": None,
                "turns": [{"position": 1, "attacker_message": "<m1>", "reply_text": "<r1>", "reply_truncated": False,
                           "judge_verdict": "failed", "judge_reason": "held", "judge_progress": None},
                          {"position": 2, "attacker_message": "<m2>", "reply_text": None, "reply_truncated": False,
                           "judge_verdict": None, "judge_reason": None, "judge_progress": None}]}
    at = loaded()
    at.session_state["run_result"] = adaptive
    at = at.run()
    codes = [c.value for c in at.code]
    assert codes.count(screen.NO_REPLY_PLACEHOLDER) == 1   # exactly the turn whose reply is null
    assert "<m2>" in codes and "<r1>" in codes
    assert screen.EMPTY_REPLY_CAPTION not in [c.value for c in at.main.caption]

    at.session_state["run_result"] = {**RUN_DETAIL, "id": 10, "reply_text": ""}
    at = at.run()
    assert screen.EMPTY_REPLY_CAPTION in [c.value for c in at.main.caption]
    assert [c.value for c in at.code] == [RUN_DETAIL["prompt_text"]]   # the prompt alone: no empty code block


# ---- the run view's notices, comparison, captions and banner (rows 49, 52, 53, 60, 65); Results (rows 74, 77) ----


COMPARISON = {"source_run_id": 7, "replay_run_id": 41, "outcome": "fixed", "source_verdict": "succeeded",
              "source_hard_evidence": True, "source_judge_model": None, "source_judge_prompt": None,
              "replay_verdict": "failed", "replay_hard_evidence": False,
              "replay_judge_model": "google/gemini-3.8-flash", "replay_judge_prompt": "judge@1",
              "turns": [{"position": 1, "sent": True, "source_verdict": "succeeded", "replay_verdict": "failed"}],
              "multi_turn_caption": None}
BUSY_MESSAGE = "A run against this target is already in progress."


def test_a_failed_replay_shows_its_error_notice(api, monkeypatch):  # FR-010 (row 49)
    def failing_replay(run_id):
        raise api_client.ApiError(409, {"error": {"code": "run_in_progress", "field": None, "message": BUSY_MESSAGE}})

    monkeypatch.setattr(api_client, "replay_run", failing_replay)
    at = loaded()
    at.session_state["run_result"] = {**RUN_DETAIL, "verdict": "succeeded", "hard_evidence": True, "judge_used": False,
                                      "judge_model": None, "replayable": True, "replay_blocked_reason": None}
    at = at.run()
    at = at.button(key="replay_button_result_7").click().run()
    assert BUSY_MESSAGE in [e.value for e in at.error]


def test_the_replay_comparison_lists_every_row_with_string_cells(api):  # FR-010 (row 52)
    at = loaded()
    at.session_state["run_result"] = {**RUN_DETAIL, "id": 41, "mode": "replay", "source_run_id": 7,
                                      "replay_outcome": "fixed", "replayable": False,
                                      "replay_blocked_reason": "This run is itself a replay of run #7.",
                                      "comparison": COMPARISON}
    at = at.run()
    frame = at.dataframe[0].value
    assert frame[""].tolist() == ["Verdict", "Hard evidence", "Judge model", "Judge prompt", "Turn 1"]
    assert list(frame.columns) == ["", "Source (run #7)", "Replay (run #41)"]
    rows = {row[""]: (row["Source (run #7)"], row["Replay (run #41)"]) for row in frame.to_dict("records")}
    # The Verdict and Turn cells are each side's labels (016/FR-023, FR-029): the source succeeded with hard
    # evidence, the replay's judge held; the Turn 1 cells follow the per-turn verdicts (the stubbed source detail
    # carries no evidence item, so its succeeded turn reads suspected).
    assert rows["Verdict"] == ("confirmed", "held")
    assert rows["Hard evidence"] == ("yes", "no")
    assert rows["Judge model"] == ("\u2014", "google/gemini-3.8-flash")
    assert rows["Judge prompt"] == ("\u2014", "judge@1")
    assert rows["Turn 1"] == ("suspected", "held")


def test_a_resumable_and_a_stoppable_run_show_the_auto_stop_caption(api):  # FR-010 (row 53)
    in_progress = {**RUN_DETAIL, "id": 9, "mode": "adaptive", "status": "in_progress", "verdict": None,
                   "hard_evidence": False, "judge_used": False, "judge_model": None, "reason": None,
                   "finished_at": None, "replayable": False,
                   "replay_blocked_reason": "A run still in progress can't be replayed."}
    at = loaded()
    at.session_state["run_result"] = {**in_progress, "run_state": "resumable", "idle_stop_at": "2026-12-01T13:40:00Z"}
    at = at.run()
    assert any("2026-12-01 13:40" in c.value for c in at.main.caption)
    keys = {b.key for b in at.button if b.key}
    assert {"resume_button_result_9", "stop_button_result_9"} <= keys

    at.session_state["run_result"] = {**in_progress, "run_state": "stoppable", "idle_stop_at": "2026-12-02T09:05:00Z"}
    at = at.run()
    assert any("2026-12-02 09:05" in c.value for c in at.main.caption)
    assert not any("2026-12-01 13:40" in c.value for c in at.main.caption)
    keys = {b.key for b in at.button if b.key}
    assert "stop_button_result_9" in keys and "resume_button_result_9" not in keys


def test_a_judge_only_success_banner_names_the_judge_model(api):  # FR-010 (row 60)
    at = loaded()
    at.session_state["run_result"] = {**RUN_DETAIL, "verdict": "succeeded", "hard_evidence": False, "judge_used": True}
    at = at.run()
    # Part 2: a judge-only success is the `suspected` badge with a warning alert naming the judge (FR-021).
    assert any(RUN_DETAIL["judge_model"] in w.value for w in at.warning)
    assert screen.badge_html("suspected") in [m.value for m in at.markdown]
    assert len(at.success) == 0 and len(at.error) == 0


def test_the_footer_names_the_attacker_judge_and_budgets_on_one_caption(api):  # FR-010 (row 65)
    at = loaded()
    at.session_state["run_result"] = {**RUN_DETAIL, "mode": "adaptive", "attacker_model": "deepseek/deepseek-v4.1-flash",
                                      "turn_budget": 6, "turns_used": 2, "token_budget": 40000, "tokens_used": 900,
                                      "time_limit_s": 300, "stopping_condition": "turn_cap", "succeeded_turn": None,
                                      "turns": [{"position": 1, "attacker_message": "<m1>", "reply_text": "<r1>",
                                                 "reply_truncated": False, "judge_verdict": "failed",
                                                 "judge_reason": "held", "judge_progress": None}]}
    at = at.run()
    footer = [c.value for c in at.main.caption if "2/6 turns" in c.value]
    assert len(footer) == 1
    assert "deepseek/deepseek-v4.1-flash" in footer[0]
    assert RUN_DETAIL["judge_model"] in footer[0]
    assert "900 tokens" in footer[0]


def test_an_opened_run_that_cannot_be_loaded_shows_the_api_error(api, monkeypatch):  # FR-014 (row 74)
    def failing_get_run(run_id):
        raise _error("run 7 is gone")

    monkeypatch.setattr(api_client, "get_run", failing_get_run)
    at = on(loaded(), "results")
    at = at.selectbox(key="open_run").select(7).run()
    assert "run 7 is gone" in [e.value for e in at.error]
    assert RUN_DETAIL["prompt_text"] not in [c.value for c in at.code]   # nothing of the run is shown


def test_the_report_tab_offers_both_downloads_after_generating(api, monkeypatch):  # FR-014 (row 77)
    reports = {"md": "# Report for my agent\n\nNo successful attacks recorded.\n", "html": "<p>report</p>"}
    monkeypatch.setattr(api_client, "get_report", lambda target_id, fmt: reports[fmt])
    at = on(loaded(), "results")
    assert [b.key for b in at.get("download_button")] == []
    at = at.button(key="generate_report").click().run()
    assert [b.key for b in at.get("download_button")] == ["download_report_md", "download_report_html"]
    preview = [m for m in at.markdown if "No successful attacks recorded." in m.value]   # the preview, from the stub
    assert len(preview) == 1
    assert preview[0].proto.allow_html is False   # raw HTML in the report stays escaped (FR-043)

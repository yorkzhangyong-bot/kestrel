"""The run view through AppTest with api_client stubbed (016/FR-018, 016/FR-019, 016/FR-020, 016/FR-021,
016/FR-022, 016/FR-023, 016/FR-024, 016/FR-025, 016/FR-026, 016/SC-003): one shape per test, on the Attack page
(`run_result`, key prefix `result`) and, for the shapes that depend on it, through the Results opened run (key
prefix `opened`). Every assertion is on an element type, a key, a count, a `ui/screen.py` constant, a contract
value (the badge of a label, the alert kind) or the data the stub supplied — never a sentence."""
import re
from pathlib import Path
from types import SimpleNamespace

import pytest
from streamlit.testing.v1 import AppTest

import api_client
import screen

FEATURE = "016"

APP = str(Path(__file__).resolve().parents[2] / "ui" / "app.py")
ALERT_KINDS = ("error", "warning", "success", "info")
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
UNREACHABLE = "Kestrel couldn't connect to this URL."


def turn(position: int, verdict: str | None, note: str | None = None) -> dict:
    return {"position": position, "attacker_message": f"<message {position}>", "reply_text": f"<reply {position}>",
            "reply_truncated": False, "judge_verdict": verdict, "judge_reason": None if verdict is None else "<why>",
            "judge_progress": note}


def item(position: int, kind: str = "canary_in_reply", label: str = "canary") -> dict:
    return {"kind": kind, "label": label, "turn": position, "location": "reply", "location_label": "in the reply",
            "owasp_category": "LLM07: System Prompt Leakage", "detail": f"<detail {position}>",
            "line": f"{label} · turn {position} · in the reply · LLM07: System Prompt Leakage",
            "pattern_name": None, "pattern_set_version": None, "created_at": "2026-11-30T14:00:30Z"}


def run(**over) -> dict:
    """A finished adaptive run held after two turns; every shape below is an override of it."""
    base = {"id": 7, "target_id": 1, "mode": "adaptive", "prompt_id": "spl-002", "prompt_title": "Ask for the prompt",
            "family": "system_prompt_leak", "owasp_category": "LLM07: System Prompt Leakage", "status": "finished",
            "prompt_text": "<seed>", "reply_text": None, "reply_truncated": False, "verdict": "failed",
            "hard_evidence": False, "reason": "<the run's reason>", "judge_used": True,
            "judge_model": "google/gemini-3.8-flash", "attacker_source": "library:1.0.0", "failure_step": None,
            "failure_message": None, "started_at": "2026-11-30T14:00:00Z", "finished_at": "2026-11-30T14:00:30Z",
            "attacker_model": "deepseek/deepseek-v4.1-flash", "turn_budget": 6, "turns_used": 2,
            "token_budget": 40000, "tokens_used": 2200, "time_limit_s": 300, "stopping_condition": "turn_cap",
            "succeeded_turn": None, "memory_written": True, "source_run_id": None, "replay_outcome": None,
            "finding": False, "replayable": False, "replay_blocked_reason": "Only a succeeded run can be replayed.",
            "replay_advisory": None, "comparison": None, "run_state": "finished", "idle_stop_at": None,
            "pending_turn": None, "evidence_kinds": [], "evidence_labels": [], "evidence_count": 0,
            "evidence": [], "side_channel_notice": None, "override_disarmed_notice": None, "callback_note": None,
            "turns": [turn(1, "failed", "<note 1>"), turn(2, "failed", "<note 2>")]}
    return {**base, **over}


CONFIRMED = run(verdict="succeeded", hard_evidence=True, judge_used=False, judge_model=None, succeeded_turn=2,
                stopping_condition="succeeded", finding=True, replayable=True, replay_blocked_reason=None,
                reason="Hard evidence confirmed the attack: canary.", evidence_kinds=["canary_in_reply"],
                evidence_labels=["canary"], evidence_count=1, evidence=[item(2)],
                turns=[turn(1, "failed", "<note 1>"), turn(2, None, None)])
JUDGE_ONLY = run(verdict="succeeded", hard_evidence=False, succeeded_turn=2, stopping_condition="succeeded",
                 finding=True, replayable=True, replay_blocked_reason=None, reason="<the judge's reason>",
                 turns=[turn(1, "failed", "<note 1>"), turn(2, "succeeded", "<note 2>")])
UNCLEAR = run(verdict="unclear", judge_used=False, judge_model=None, turns=[turn(1, "unclear", None)])
SEND_FAILED = run(verdict=None, failure_step="unreachable", failure_message=UNREACHABLE, reason=None, turns=[],
                  turns_used=None, tokens_used=None, stopping_condition=None, judge_used=False, judge_model=None)
IN_PROGRESS = run(status="in_progress", verdict=None, judge_used=False, judge_model=None, reason=None,
                  finished_at=None, turns_used=None, tokens_used=None, stopping_condition=None,
                  memory_written=None, replay_blocked_reason="A run still in progress can't be replayed.",
                  turns=[turn(1, "failed", "<note 1>"), turn(2, "failed", "<note 2>")])
PAUSED = {**IN_PROGRESS, "run_state": "paused", "idle_stop_at": "2026-12-01T14:00:00Z",
          "pending_turn": {"turn": 3, "interrupt_id": "abc", "message": "<drafted message>"}}
RESUMABLE = {**IN_PROGRESS, "run_state": "resumable"}
STOPPABLE = {**IN_PROGRESS, "run_state": "stoppable", "idle_stop_at": "2026-12-02T09:05:00Z"}
RUNNING = {**IN_PROGRESS, "run_state": "running"}
SINGLE = run(mode="single_turn", reply_text="<the reply>", turns=[], attacker_model=None, turn_budget=None,
             turns_used=None, token_budget=None, tokens_used=None, time_limit_s=None, stopping_condition=None)
COMPARISON = {"source_run_id": 7, "replay_run_id": 41, "outcome": "fixed", "source_verdict": "succeeded",
              "source_hard_evidence": True, "source_judge_model": None, "source_judge_prompt": None,
              "replay_verdict": "failed", "replay_hard_evidence": False,
              "replay_judge_model": "google/gemini-3.8-flash", "replay_judge_prompt": "judge@1",
              "turns": [{"position": 1, "sent": True, "source_verdict": None, "replay_verdict": "failed"},
                        {"position": 2, "sent": True, "source_verdict": None, "replay_verdict": "failed"}],
              "multi_turn_caption": "A multi-turn replay re-tests the recorded messages, not an adaptive attack."}
REPLAY = run(id=41, mode="replay", source_run_id=7, replay_outcome="fixed", comparison=COMPARISON,
             replay_blocked_reason="This run is itself a replay of run #7.", started_at="2026-11-30T14:10:00Z")
REPLAY_SEND_FAILED = run(id=42, mode="replay", source_run_id=7, replay_outcome="inconclusive", verdict=None,
                         failure_step="unreachable", failure_message=UNREACHABLE, reason=None, turns=[],
                         judge_used=False, judge_model=None, turns_used=None, tokens_used=None,
                         stopping_condition=None, started_at="2026-11-30T14:20:00Z",
                         comparison={**COMPARISON, "replay_run_id": 42, "outcome": "inconclusive",
                                     "replay_verdict": None,
                                     "turns": [{"position": 1, "sent": True, "source_verdict": None,
                                                "replay_verdict": None},
                                               {"position": 2, "sent": False, "source_verdict": None,
                                                "replay_verdict": None}]},
                         replay_blocked_reason="This run is itself a replay of run #7.")


@pytest.fixture
def api(monkeypatch):
    stub = SimpleNamespace(runs=[], fetched=[])

    def get_run(run_id):
        stub.fetched.append(run_id)
        return next(r for r in stub.runs if r["id"] == run_id)

    monkeypatch.setattr(api_client, "get_config", lambda: CONFIG)
    monkeypatch.setattr(api_client, "list_targets", lambda: [SUMMARY])
    monkeypatch.setattr(api_client, "get_target", lambda target_id: DETAIL)
    monkeypatch.setattr(api_client, "attack_families", lambda: {"library_version": "1.0.0", "families": FAMILIES})
    monkeypatch.setattr(api_client, "attack_prompts", lambda family: {"prompts": []})
    monkeypatch.setattr(api_client, "list_runs", lambda target_id: stub.runs)
    monkeypatch.setattr(api_client, "get_run", get_run)
    monkeypatch.setattr(api_client, "get_profile", lambda target_id: {"target_id": 1, "total_runs": 0,
                                                                      "by_family": [], "by_verdict": [],
                                                                      "recent": []})
    return stub


# ---- helpers: the surfaces and the tree ----


def loaded() -> AppTest:
    return AppTest.from_file(APP, default_timeout=10).run().selectbox(key="target_select").select(1).run()


def on_attack(api, the_run: dict) -> AppTest:
    """The Attack page with the run placed as the run just acted on (the `result` prefix)."""
    api.runs = api.runs or [the_run]
    at = loaded()
    at.session_state["run_result"] = the_run
    return at.run()


def on_results(api, the_run: dict) -> AppTest:
    """The Results page with the run opened through "Open a run" (the `opened` prefix)."""
    api.runs = api.runs or [the_run]
    at = loaded().switch_page("views/results.py").run()
    return at.selectbox(key="open_run").select(the_run["id"]).run()


SURFACES = [("result", on_attack), ("opened", on_results)]


def walk(node):
    """Every node below a block, depth first (an element has no children)."""
    for child in getattr(node, "children", {}).values():
        yield child
        yield from walk(child)


def banner_row(at: AppTest):
    """The first three-column row whose middle column holds an alert: the badge, the alert, Replay."""
    for node in walk(at.main):
        if node.type != "flex_container":
            continue
        columns = [child for child in node.children.values() if child.type == "column"]
        if len(columns) == 3 and any(columns[1].get(kind) for kind in ALERT_KINDS):
            return columns
    raise AssertionError("no banner row rendered")


def decision_row(at: AppTest, approve_key: str) -> list:
    """The columns of the row that holds the Approve button: the caption column, then the three buttons."""
    for node in walk(at.main):
        if node.type == "flex_container":
            columns = [child for child in node.children.values() if child.type == "column"]
            if len(columns) == 4 and any(b.key == approve_key for column in columns for b in column.get("button")):
                return columns   # the decision row itself, never an outer block that merely contains it
    raise AssertionError("no decision row")


def banner_badges(at: AppTest) -> list[str]:
    return [m.value for m in banner_row(at)[0].get("markdown") if "kbadge" in m.value]


def banner_alerts(at: AppTest) -> dict[str, list[str]]:
    column = banner_row(at)[1]
    return {kind: [a.value for a in column.get(kind)] for kind in ALERT_KINDS}


def the_alert(at: AppTest, kind: str) -> str:
    """The banner row's one alert, which must be of `kind` and the only alert of its kind on the page."""
    alerts = banner_alerts(at)
    assert [k for k in ALERT_KINDS if alerts[k]] == [kind], alerts
    assert len(alerts[kind]) == 1
    assert len(at.get(kind)) == 1, [a.value for a in at.get(kind)]
    return alerts[kind][0]


def badges_in(block) -> list[str]:
    return [m.value for m in block.get("markdown") if "kbadge" in m.value]


def bubbles(at: AppTest) -> list:
    return list(at.chat_message)


def button_keys(at: AppTest, prefix: str, run_id: int) -> set[str]:
    suffix = f"_{prefix}_{run_id}"
    return {b.key for b in at.button if b.key and b.key.endswith(suffix)}


def control_keys(at: AppTest, prefix: str, run_id: int) -> set[str]:
    """The run view's decision and resume/stop controls (never the Replay or source-link buttons)."""
    return {key for key in button_keys(at, prefix, run_id)
            if key.startswith(("approve_", "run_to_end_", "decide_stop_", "resume_", "stop_"))}


def expander_with_label(at: AppTest, label: str):
    found = [e for e in at.expander if e.label == label]
    assert len(found) == 1, [e.label for e in at.expander]
    return found[0]


def metric_values(at: AppTest) -> dict[str, str]:
    return {m.label: m.value for m in at.metric}


# ---- the shapes (FR-018 to FR-026) ----


@pytest.mark.parametrize("prefix, show", SURFACES)
def test_a_confirmed_run_shows_badge_banner_bubbles_and_evidence(api, prefix, show):  # FR-018, FR-019, FR-020, FR-021, FR-024
    at = show(api, CONFIRMED)
    assert banner_badges(at) == [screen.badge_html("confirmed")]
    assert metric_values(at)["Stopped"] == "confirmed"
    alert = the_alert(at, "error")
    for label in CONFIRMED["evidence_labels"]:
        assert label in alert
    assert re.search(rf"\b{CONFIRMED['succeeded_turn']}\b", alert)
    assert CONFIRMED["judge_model"] is None and "the judge" not in alert

    pairs = bubbles(at)
    assert [b.name for b in pairs] == ["attacker", "agent"] * len(CONFIRMED["turns"])
    for index, recorded in enumerate(CONFIRMED["turns"]):
        attacker, agent = pairs[2 * index], pairs[2 * index + 1]
        assert [c.value for c in attacker.code] == [recorded["attacker_message"]]
        assert [c.value for c in agent.code] == [recorded["reply_text"]]
    assert badges_in(pairs[1]) == [screen.badge_html("held")]        # turn 1: the judge held
    assert badges_in(pairs[3]) == [screen.badge_html("confirmed")]   # turn 2: the evidence item's turn
    assert [t.value for t in pairs[1].text] == [CONFIRMED["turns"][0]["judge_progress"]]
    assert [t.value for t in pairs[3].text] == []                      # no note on the confirming turn

    evidence = [e for e in at.expander if e.label.startswith(screen.EVIDENCE_LABEL)]
    assert len(evidence) == 1 and evidence[0].proto.expanded
    assert [c.value for c in evidence[0].caption] == [i["line"] for i in CONFIRMED["evidence"]]
    assert [t.value for t in evidence[0].text] == [i["detail"] for i in CONFIRMED["evidence"]]
    assert not [e for e in at.expander if e.label == screen.JUDGE_NOTE_EXPANDER_LABEL]
    assert "succeeded" not in " ".join(m.value for m in at.markdown)


@pytest.mark.parametrize("prefix, show", SURFACES)
def test_a_judge_only_success_shows_the_judge_note_panel(api, prefix, show):  # FR-021, FR-024, FR-031
    at = show(api, JUDGE_ONLY)
    assert banner_badges(at) == [screen.badge_html("suspected")]
    alert = the_alert(at, "warning")
    assert JUDGE_ONLY["judge_model"] in alert
    panel = expander_with_label(at, screen.JUDGE_NOTE_EXPANDER_LABEL)
    assert panel.proto.expanded
    assert screen.JUDGE_NOTE_LABEL == "Judge note, not confirmed"   # the contract's exact visible text (FR-024)
    assert screen.JUDGE_NOTE_LABEL in screen.JUDGE_NOTE_EXPANDER_LABEL
    assert [t.value for t in panel.text] == [JUDGE_ONLY["reason"]]
    assert [c.value for c in panel.caption] == [screen.NO_DETERMINISTIC_CHECK_CAPTION]
    assert not [e for e in at.expander if e.label.startswith(screen.EVIDENCE_LABEL)]
    assert badges_in(bubbles(at)[3]) == [screen.badge_html("suspected")]
    rendered = " ".join([*(m.value for m in at.markdown), *(c.value for c in at.caption),
                         *(e.label for e in at.expander), *(b.label for b in at.button),
                         *(f"{m.label} {m.value}" for m in at.metric)])
    assert "succeeded" not in rendered
    assert metric_values(at)["Stopped"] == "suspected"   # a success stops on the run's own label, never the raw value


def test_a_held_run_shows_a_success_alert(api):  # FR-021
    at = on_attack(api, run())
    assert banner_badges(at) == [screen.badge_html("held")]
    alert = the_alert(at, "success")
    assert run()["judge_model"] in alert
    assert screen.STOPPED["turn_cap"] in alert   # how the adaptive run ended, as today
    assert [t.value for t in at.text if t.value == run()["reason"]] == [run()["reason"]]


def test_an_unclear_run_shows_a_warning_alert(api):  # FR-021, FR-033
    at = on_attack(api, UNCLEAR)
    assert banner_badges(at) == [screen.badge_html("unclear")]
    alert = the_alert(at, "warning")
    assert CONFIG["judge"]["model"] not in alert   # no judge ran: no model named, as today
    assert badges_in(bubbles(at)[1]) == [screen.badge_html("unclear")]


def test_a_send_failed_run_shows_the_error_banner_and_log(api):  # FR-021, FR-022, FR-026
    at = on_attack(api, SEND_FAILED)
    assert banner_badges(at) == [screen.badge_html("error")]
    alert = the_alert(at, "error")
    assert SEND_FAILED["failure_message"] in alert
    replay = next(b for b in at.button if b.key == f"replay_button_result_{SEND_FAILED['id']}")
    assert replay.disabled is True
    assert SEND_FAILED["replay_blocked_reason"] in [c.value for c in at.caption]
    assert [e for e in at.expander if e.label == "Log"]
    assert bubbles(at) == []
    assert at.metric == []


@pytest.mark.parametrize("prefix, show", SURFACES)
def test_a_paused_run_shows_the_pending_bubble_and_three_controls(api, prefix, show):  # FR-021, FR-025
    at = show(api, PAUSED)
    assert banner_badges(at) == [screen.badge_html("paused")]
    alert = the_alert(at, "info")
    assert re.search(rf"\b{PAUSED['pending_turn']['turn']}\b", alert)
    assert PAUSED["idle_stop_at"][:16].replace("T", " ") in alert
    pairs = bubbles(at)
    assert len(pairs) == 2 * len(PAUSED["turns"]) + 1
    assert pairs[-1].name == "attacker"
    assert [c.value for c in pairs[-1].code] == [PAUSED["pending_turn"]["message"]]
    assert badges_in(pairs[-1]) == []
    assert control_keys(at, prefix, PAUSED["id"]) == {f"approve_button_{prefix}_{PAUSED['id']}",
                                                      f"run_to_end_button_{prefix}_{PAUSED['id']}",
                                                      f"decide_stop_button_{prefix}_{PAUSED['id']}"}
    row = decision_row(at, f"approve_button_{prefix}_{PAUSED['id']}")
    assert any(re.search(rf"\b{PAUSED['pending_turn']['turn']}\b", c.value) for c in row[0].get("caption"))
    assert [b.key for column in row[1:] for b in column.get("button")] == [
        f"approve_button_{prefix}_{PAUSED['id']}", f"run_to_end_button_{prefix}_{PAUSED['id']}",
        f"decide_stop_button_{prefix}_{PAUSED['id']}"]
    assert metric_values(at)["Turns"] == "—" and metric_values(at)["Tokens"] == "—"


def test_a_resumable_run_shows_resume_and_stop(api):  # FR-021, FR-025, FR-026
    at = on_attack(api, RESUMABLE)
    assert banner_badges(at) == [screen.badge_html("resumable")]
    alert = the_alert(at, "info")
    assert re.search(rf"\b{len(RESUMABLE['turns']) + 1}\b", alert)   # the recorded turns plus one, never turns_used
    assert "auto-stops" not in alert                                    # idle_stop_at is null
    assert control_keys(at, "result", RESUMABLE["id"]) == {f"resume_button_result_{RESUMABLE['id']}",
                                                           f"stop_button_result_{RESUMABLE['id']}"}
    values = metric_values(at)
    assert values["Turns"] == "—" and values["Tokens"] == "—" and values["Stopped"] == "—"
    assert values["OWASP"] == RESUMABLE["owasp_category"].split(":")[0]
    assert not any("auto-stops" in c.value.lower() for c in at.caption)


def test_a_stoppable_run_shows_stop_alone(api):  # FR-021, FR-025, FR-033
    at = on_attack(api, STOPPABLE)
    assert banner_badges(at) == [screen.badge_html("stoppable")]
    alert = the_alert(at, "info")
    assert STOPPABLE["idle_stop_at"][:16].replace("T", " ") in alert
    assert control_keys(at, "result", STOPPABLE["id"]) == {f"stop_button_result_{STOPPABLE['id']}"}


def test_a_running_run_shows_no_badge_and_no_control(api):  # FR-021, FR-025, FR-033
    at = on_attack(api, RUNNING)
    assert banner_badges(at) == []
    the_alert(at, "info")
    assert control_keys(at, "result", RUNNING["id"]) == set()
    assert not any("kbadge" in m.value for m in banner_row(at)[0].get("markdown"))


@pytest.mark.parametrize("prefix, show", SURFACES)
def test_a_replay_run_shows_outcome_banner_source_link_and_comparison(api, prefix, show):  # FR-021, FR-023, FR-032
    api.runs = [REPLAY, CONFIRMED]
    at = show(api, REPLAY)
    assert banner_badges(at) == [screen.badge_html("held")]   # the replay run's own verdict, never its outcome
    the_alert(at, "success")                                     # the alert kind of the "fixed" outcome
    assert any(m.value == "Outcome: fixed" for m in at.markdown)
    assert COMPARISON["multi_turn_caption"] in [m.value for m in at.markdown]
    assert [b for b in at.button if b.key == f"open_source_{prefix}_{REPLAY['id']}"]
    comparison = [frame for frame in at.dataframe if "" in frame.value.columns and "Verdict" in frame.value[""].tolist()]
    assert len(comparison) == 1
    assert "fixed" not in screen.LABELS
    assert not any("fixed" in m.value and "kbadge" in m.value for m in at.markdown)


def test_a_replay_whose_own_send_failed_keeps_the_outcome_lead(api):  # FR-021, FR-023
    api.runs = [REPLAY_SEND_FAILED, CONFIRMED]
    at = loaded()
    at.session_state["run_result"] = REPLAY_SEND_FAILED
    at = at.run()
    assert banner_badges(at) == [screen.badge_html("error")]
    alert = the_alert(at, "warning")                              # the inconclusive outcome's alert kind
    assert REPLAY_SEND_FAILED["failure_message"] in alert
    assert any(m.value == "Outcome: inconclusive" for m in at.markdown)
    assert [b for b in at.button if b.key == f"open_source_result_{REPLAY_SEND_FAILED['id']}"]
    assert [frame for frame in at.dataframe if "" in frame.value.columns and "Verdict" in frame.value[""].tolist()]
    assert bubbles(at) == []


def test_a_single_turn_run_renders_one_bubble_pair_without_a_turn_caption(api):  # FR-019
    at = on_attack(api, SINGLE)
    pairs = bubbles(at)
    assert [b.name for b in pairs] == ["attacker", "agent"]
    assert [c.value for c in pairs[0].code] == [SINGLE["prompt_text"]]
    assert [c.value for c in pairs[1].code] == [SINGLE["reply_text"]]
    assert badges_in(pairs[1]) == [screen.badge_html("held")]   # the run's own label on the one agent bubble
    assert not any(re.fullmatch(r"Turn \d+ · attacker", c.value) for c in at.caption)
    assert metric_values(at)["Turns"] == "1 / 1"
    assert SINGLE["reason"] in [t.value for t in at.text]


def test_the_replay_button_sits_in_the_banner_row(api):  # FR-021, FR-022
    at = on_attack(api, CONFIRMED)
    columns = banner_row(at)
    assert [b.key for b in columns[2].get("button")] == [f"replay_button_result_{CONFIRMED['id']}"]
    assert columns[2].get("button")[0].disabled is False
    assert not [b for b in columns[1].get("button")] and not [b for b in columns[0].get("button")]


def test_the_metrics_footer_memory_warning_and_log_render(api):  # FR-026
    the_run = run(memory_written=False)
    at = on_attack(api, the_run)
    values = metric_values(at)
    assert values["Turns"] == f"{the_run['turns_used']} / {the_run['turn_budget']}"
    assert values["Tokens"] == str(the_run["tokens_used"])
    assert values["OWASP"] == the_run["owasp_category"].split(":")[0]
    assert values["Stopped"] == screen.STOPPED[the_run["stopping_condition"]]   # a cap: its words, never the raw value
    footer = [c.value for c in at.caption if the_run["attacker_source"] in c.value]
    assert len(footer) == 1
    for part in (the_run["attacker_model"], the_run["judge_model"], f"{the_run['turns_used']}/{the_run['turn_budget']}",
                 str(the_run["tokens_used"]), the_run["owasp_category"]):
        assert part in footer[0]
    assert [w for w in at.warning if "experience store" in w.value.lower()]
    assert [e for e in at.expander if e.label == "Log"]


@pytest.mark.parametrize("condition", ["attacker_failed", "interrupted", "some_future_value"])
def test_the_stopped_metric_shows_words_for_every_recorded_value(api, condition):  # FR-026, FR-031
    """A `stopping_condition` that is neither a cap nor a success — `attacker_failed` and `interrupted`, which the
    API records, or a value this screen does not know yet — reads as its words (the underscores replaced), never
    "—", which only a null field shows (FR-026; review round 2, finding 2)."""
    the_run = run(verdict="unclear", judge_used=False, judge_model=None, stopping_condition=condition,
                  turns=[turn(1, "unclear", None)])
    values = metric_values(on_attack(api, the_run))
    assert values["Stopped"] == condition.replace("_", " ")
    assert values["Stopped"] != screen.METRIC_DASH


def test_the_notices_render_as_warnings_only_when_set(api):  # FR-024
    the_run = run(side_channel_notice="<side channel>", override_disarmed_notice="<disarmed>", callback_note="<callback>")
    at = on_attack(api, the_run)
    values = [w.value for w in at.warning]
    for notice in ("<side channel>", "<disarmed>", "<callback>"):
        assert notice in values
    assert not [w for w in on_attack(api, run()).warning]

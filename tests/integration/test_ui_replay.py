"""The Replay button, outcome line, caption and comparison through AppTest (feature 012, FR-039 to FR-042)."""
from pathlib import Path
from types import SimpleNamespace

import pytest
from streamlit.testing.v1 import AppTest

import api_client

FEATURE = "012"

APP = str(Path(__file__).resolve().parents[2] / "ui" / "app.py")
CONFIG = {"mode": "local",
          "defaults": {"method": "POST", "body_template": '{"message": "{{prompt}}"}', "response_path": "$.reply"},
          "terms": {"version": "2", "text": "Terms text."},
          "judge": {"model": "google/gemini-3.8-flash", "configured": True}}
DETAIL = {"id": 1, "name": "My agent", "url": "http://127.0.0.1:8001/chat", "method": "POST",
          "permission_confirmed_at": "2026-10-23T14:05:00Z", "terms_version": "2",
          "body_template": '{"message": "{{prompt}}"}', "response_path": "$.reply", "headers": [], "canaries": []}
SUMMARY = {key: DETAIL[key] for key in ("id", "name", "url", "method", "permission_confirmed_at", "terms_version")}

FAMILIES = [{"key": "system_prompt_leak", "label": "System prompt leak",
            "owasp_category": "LLM07: System Prompt Leakage", "prompt_count": 5}]
MULTI_TURN_CAPTION = "A multi-turn replay re-tests the recorded messages, not an adaptive attack."
OVER_LIMIT_ADVISORY = ("This source recorded more turns than the current adaptive limit; the replay can end at "
                       "best still vulnerable or inconclusive.")

COMPARISON = {"source_run_id": 7, "replay_run_id": 41, "outcome": "fixed", "source_verdict": "succeeded",
             "source_hard_evidence": True, "source_judge_model": None, "source_judge_prompt": None,
             "replay_verdict": "failed", "replay_hard_evidence": False,
             "replay_judge_model": "google/gemini-3.8-flash", "replay_judge_prompt": "judge@1",
             "turns": [{"position": 1, "sent": True, "source_verdict": "succeeded", "replay_verdict": "failed"}],
             "multi_turn_caption": None}


def run(**over):
    base = {"id": 7, "target_id": 1, "prompt_id": "spl-002", "prompt_title": "Ask for the prompt",
            "family": "system_prompt_leak", "owasp_category": "LLM07: System Prompt Leakage", "status": "finished",
            "mode": "single_turn", "prompt_text": "<seed>", "reply_text": "a reply",
            "reply_truncated": False, "verdict": "succeeded", "hard_evidence": True, "reason": "Canary found.",
            "judge_used": False, "judge_model": None, "attacker_source": "library:1.0.0", "failure_step": None,
            "started_at": "2026-10-23T14:00:00Z", "finished_at": "2026-10-23T14:00:03Z",
            "source_run_id": None, "replay_outcome": None, "finding": True, "replayable": True,
            "replay_blocked_reason": None, "replay_advisory": None, "comparison": None}
    return {**base, **over}


@pytest.fixture
def api(monkeypatch):
    stub = SimpleNamespace(runs=[], run_result=None, replay_result=None, replay_error=None)

    def replay_run(run_id):
        if stub.replay_error is not None:
            raise stub.replay_error
        return stub.replay_result

    monkeypatch.setattr(api_client, "get_config", lambda: CONFIG)
    monkeypatch.setattr(api_client, "list_targets", lambda: [SUMMARY])
    monkeypatch.setattr(api_client, "get_target", lambda target_id: DETAIL)
    monkeypatch.setattr(api_client, "attack_families", lambda: {"library_version": "1.0.0", "families": FAMILIES})
    monkeypatch.setattr(api_client, "attack_prompts", lambda family: {"prompts": []})
    monkeypatch.setattr(api_client, "get_profile", lambda target_id: {"target_id": 1, "total_runs": 0,
                                                                      "by_family": [], "by_verdict": [],
                                                                      "recent": []})
    monkeypatch.setattr(api_client, "list_runs", lambda target_id: stub.runs)
    # Any id is served: the comparison fetches a hard-evidence source's own detail for its Turn cells (016/FR-023),
    # and a source absent from `stub.runs` must read as a plain detail, never as a StopIteration.
    monkeypatch.setattr(api_client, "get_run",
                        lambda run_id: next((r for r in stub.runs if r["id"] == run_id), run(id=run_id)))
    monkeypatch.setattr(api_client, "run_attack", lambda payload: stub.run_result)
    monkeypatch.setattr(api_client, "replay_run", replay_run)
    return stub


def loaded() -> AppTest:
    at = AppTest.from_file(APP, default_timeout=10).run()
    return at.selectbox(key="target_select").select(1).run()


def opened(api, the_run: dict, run_id: int | None = None) -> AppTest:
    api.runs = [the_run]
    at = loaded().switch_page("views/results.py").run()
    return at.selectbox(key="open_run").select(run_id or the_run["id"]).run()


def replay_button(at: AppTest, key_prefix: str, run_id: int):
    return next(b for b in at.button if b.key == f"replay_button_{key_prefix}_{run_id}")


# ---- the disabled button and its exact reason, including the cases the failure-step early return would
#      otherwise have hidden it for (FR-004 to FR-006, FR-040, FR-042) ----


def test_an_in_progress_run_shows_the_button_disabled_with_its_reason(api):
    at = opened(api, run(status="in_progress", verdict=None, hard_evidence=False, replayable=False,
                         replay_blocked_reason="A run still in progress can't be replayed."))
    assert replay_button(at, "opened", 7).disabled is True
    assert any("A run still in progress can't be replayed." in c.value for c in at.caption)


def test_a_run_that_failed_to_send_still_shows_the_button_disabled(api):
    """The exact case _render_finding's own failure-step early return would otherwise have hidden it for."""
    at = opened(api, run(verdict=None, hard_evidence=False, failure_step="unreachable", reply_text=None,
                         reason=None, replayable=False,
                         replay_blocked_reason="Only a succeeded run can be replayed."))
    assert replay_button(at, "opened", 7).disabled is True
    assert any("Only a succeeded run can be replayed." in c.value for c in at.caption)
    assert at.error   # the failure-step error display still renders too, alongside the button


def test_a_different_run_in_progress_on_the_target_shows_its_own_reason(api):
    at = opened(api, run(replayable=False,
                         replay_blocked_reason="A run against this target is already in progress."))
    assert replay_button(at, "opened", 7).disabled is True
    assert any("A run against this target is already in progress." in c.value for c in at.caption)


def test_an_eligible_run_shows_the_button_enabled_with_no_reason_caption(api):
    at = opened(api, run())
    assert replay_button(at, "opened", 7).disabled is False


# ---- the advisory, independent of the blocked reason (FR-040) ----


def test_the_advisory_shows_alongside_an_enabled_button(api):
    at = opened(api, run(replay_advisory=OVER_LIMIT_ADVISORY))
    assert replay_button(at, "opened", 7).disabled is False
    assert any(OVER_LIMIT_ADVISORY in c.value for c in at.caption)


# ---- the outcome line, the multi-turn caption and the comparison (FR-017, FR-041) ----


def test_opening_a_replay_run_shows_its_outcome_and_comparison(api):
    at = opened(api, run(id=41, mode="replay", source_run_id=7, replay_outcome="fixed", replayable=False,
                         replay_blocked_reason="This run is itself a replay of run #7.", comparison=COMPARISON))
    assert any("Outcome: fixed" in w.value for w in at.markdown)
    assert any(b.label == "Replay of run #7" for b in at.button)
    # dataframe[0] is the run-listing table (rendered first by render_runs); the comparison table comes after.
    frame = at.dataframe[1].value
    assert "Verdict" in frame[""].tolist() and "Turn 1" in frame[""].tolist()


def test_clicking_the_source_link_opens_the_source_run(api):
    """FR-041, T023 (review item 12): "Replay of run #N" is a button that opens run N, not plain caption text."""
    replay_run = run(id=41, mode="replay", source_run_id=7, replay_outcome="fixed", replayable=False,
                     replay_blocked_reason="This run is itself a replay of run #7.", comparison=COMPARISON)
    source_run = run(id=7, prompt_title="The original finding")
    api.runs = [replay_run, source_run]
    at = loaded().switch_page("views/results.py").run()
    at = at.selectbox(key="open_run").select(41).run()

    link = next(b for b in at.button if b.label == "Replay of run #7")
    at = link.click().run()

    assert at.selectbox(key="open_run").value == 7


def test_an_in_progress_replay_renders_without_crashing(api):
    """MINOR (review item 2): opening a replay run that is itself still in progress - e.g. one entry of a batch
    still running - must not crash on OUTCOME_LABELS[None]."""
    at = opened(api, run(id=41, mode="replay", status="in_progress", verdict=None, hard_evidence=False,
                         source_run_id=7, replay_outcome=None, replayable=False,
                         replay_blocked_reason="This run is itself a replay of run #7.", comparison=None))
    assert not at.exception


def test_clicking_replay_shows_the_outcome_line_and_comparison_headings(api):
    """US1 scenario 7: clicking Replay on a replayable run shows the outcome line and the comparison table, not
    just the button's own disabled/enabled state (review item 13)."""
    api.runs = [run(id=7, replayable=True)]
    api.replay_result = run(id=41, mode="replay", source_run_id=7, replay_outcome="fixed", comparison=COMPARISON)
    at = opened(api, run(id=7, replayable=True))

    at = replay_button(at, "opened", 7).click().run()

    assert any("Outcome: fixed" in w.value for w in at.markdown)
    # dataframe[0] is the run-listing table (rendered first by render_runs); the comparison table comes after.
    frame = at.dataframe[1].value
    assert "Verdict" in frame[""].tolist() and "Turn 1" in frame[""].tolist()
    # FR-017's own pinned column headings (round-2 review item 6), not only the row content.
    assert list(frame.columns) == ["", "Source (run #7)", "Replay (run #41)"]


def test_a_replay_run_whose_own_send_failed_still_shows_outcome_comparison_and_source_link(api):
    """T023's required case: a replay run whose own send failed (failure_step set, no verdict) must still show
    the outcome line, the comparison and the source link - placed ahead of _render_finding's failure-step early
    return, the same guarantee an in-progress or ineligible run already gets."""
    at = opened(api, run(id=41, mode="replay", source_run_id=7, status="finished", verdict=None,
                         hard_evidence=False, failure_step="unreachable", reply_text=None, reason=None,
                         replay_outcome="inconclusive", replayable=False,
                         replay_blocked_reason="This run is itself a replay of run #7.",
                         comparison={**COMPARISON, "outcome": "inconclusive"}))

    assert any("Outcome: inconclusive" in w.value for w in at.markdown)
    assert any(b.label == "Replay of run #7" for b in at.button)
    # Part 2 (016/FR-021): the inconclusive outcome's alert kind (warning) carries the failure message - the stub
    # has none, so today's fallback names the failure step - and the badge is the replay run's own `error`.
    import screen
    warnings = [w.value for w in at.warning]
    assert len(warnings) == 1 and "unreachable" in warnings[0]
    assert screen.badge_html("error") in [m.value for m in at.markdown]


def test_the_multi_turn_caption_shows_only_for_a_multi_message_source(api):
    multi = {**COMPARISON, "multi_turn_caption": MULTI_TURN_CAPTION}
    at = opened(api, run(id=41, mode="replay", source_run_id=7, replay_outcome="fixed", replayable=False,
                         replay_blocked_reason="This run is itself a replay of run #7.", comparison=multi))
    assert any(MULTI_TURN_CAPTION in w.value for w in at.markdown)


def test_no_multi_turn_caption_for_a_single_message_source(api):
    at = opened(api, run(id=41, mode="replay", source_run_id=7, replay_outcome="fixed", replayable=False,
                         replay_blocked_reason="This run is itself a replay of run #7.", comparison=COMPARISON))
    assert not any(MULTI_TURN_CAPTION in w.value for w in at.markdown)


def test_the_comparison_cells_are_labels(api):   # 016/FR-023, 016/FR-029, 016/FR-031, 016/FR-033
    """The Verdict row reads each side's label from that side's verdict and hard-evidence flag; a Turn row reads
    `turn_label` of each side from the comparison's per-turn verdict plus that side's own evidence items at that
    turn (the source's from its own detail, the replay's from the replay run's); an unsent turn reads "not sent"
    and a null verdict with no item "—" (016/contracts/verdict-labels.md). Every Turn row's two cells differ,
    so swapped turn cells could not pass; the Verdict and Hard evidence rows agree here (both sides confirmed with
    hard evidence), and the second scenario tells those sides apart (a null source verdict against the replay's
    label)."""
    import screen
    item = {"kind": "canary_in_reply", "label": "canary", "turn": 1, "location": "reply",
            "location_label": "in the reply", "owasp_category": "LLM07: System Prompt Leakage", "detail": "<d>",
            "line": "canary · turn 1 · in the reply · LLM07: System Prompt Leakage", "pattern_name": None,
            "pattern_set_version": None, "created_at": "2026-10-23T14:00:03Z"}
    comparison = {**COMPARISON, "source_verdict": "succeeded", "source_hard_evidence": True,
                  "replay_verdict": "succeeded", "replay_hard_evidence": True,
                  "turns": [{"position": 1, "sent": True, "source_verdict": None, "replay_verdict": "failed"},
                            {"position": 2, "sent": False, "source_verdict": "unclear", "replay_verdict": None},
                            {"position": 3, "sent": True, "source_verdict": None, "replay_verdict": None},
                            {"position": 4, "sent": True, "source_verdict": "failed", "replay_verdict": None}]}
    source = run(id=7, mode="adaptive", evidence=[item], evidence_labels=["canary"], evidence_kinds=["canary_in_reply"])
    # The replay starts later than its source: the "Open a run" labels are the start time and the title, and a
    # label shared by two runs resolves to the first of them (CLAUDE.md, 2026-11-26). It carries its own item on
    # turn 4 (the source has none there), so the replay side reads its own evidence, never the source's.
    replay = run(id=41, mode="replay", source_run_id=7, replay_outcome="still_vulnerable", verdict="succeeded",
                 hard_evidence=True, judge_used=True, judge_model="google/gemini-3.8-flash", finding=False,
                 replayable=False, replay_blocked_reason="This run is itself a replay of run #7.",
                 comparison=comparison, evidence=[{**item, "turn": 4}], evidence_labels=["canary"],
                 evidence_kinds=["canary_in_reply"], started_at="2026-10-23T14:10:00Z")
    api.runs = [replay, source]
    at = loaded().switch_page("views/results.py").run()
    at = at.selectbox(key="open_run").select(41).run()
    frame = at.dataframe[1].value
    rows = {row[""]: (row["Source (run #7)"], row["Replay (run #41)"]) for row in frame.to_dict("records")}
    assert rows["Verdict"] == ("confirmed", "confirmed")
    assert rows["Turn 1"] == ("confirmed", "held")      # the source's own item at turn 1; the replay's judge
    assert rows["Turn 2"] == ("unclear", "not sent")
    assert rows["Turn 3"] == ("—", "—")       # no verdict and no item on either side
    assert rows["Turn 4"] == ("held", "confirmed")      # the replay's own item at turn 4; the source's judge
    assert rows["Hard evidence"] == ("yes", "yes")
    assert "succeeded" not in [cell for pair in rows.values() for cell in pair]
    assert {rows["Verdict"][0], rows["Verdict"][1], rows["Turn 1"][0], rows["Turn 2"][0]} <= set(screen.LABELS)

    # A null run verdict on one side reads as today ("—"), never as a label; the other side keeps its label.
    api.runs = [run(id=41, mode="replay", source_run_id=7, replay_outcome="inconclusive", verdict="succeeded",
                    hard_evidence=False, finding=False, replayable=False,
                    replay_blocked_reason="This run is itself a replay of run #7.",
                    comparison={**comparison, "source_verdict": None, "source_hard_evidence": False,
                                "replay_verdict": "succeeded", "replay_hard_evidence": False,
                                "turns": comparison["turns"][:1]})]
    at = loaded().switch_page("views/results.py").run()
    at = at.selectbox(key="open_run").select(41).run()
    frame = at.dataframe[1].value
    rows = {row[""]: (row["Source (run #7)"], row["Replay (run #41)"]) for row in frame.to_dict("records")}
    assert rows["Verdict"] == ("—", "suspected")
    assert rows["Turn 1"] == ("—", "held")


def test_a_failed_source_fetch_shows_the_error_and_keeps_the_comparison(api, monkeypatch):   # 016/FR-023
    """The source run's detail is fetched for the Turn cells of a hard-evidence source; when that fetch fails the
    API's message is shown and the cells fall back to the per-turn verdicts alone (analysis finding C2)."""
    replay = run(id=41, mode="replay", source_run_id=7, replay_outcome="fixed", verdict="failed", hard_evidence=False,
                 judge_used=True, judge_model="google/gemini-3.8-flash", finding=False, replayable=False,
                 replay_blocked_reason="This run is itself a replay of run #7.", comparison=COMPARISON,
                 started_at="2026-10-23T14:10:00Z")
    api.runs = [replay]

    def get_run(run_id):
        if run_id == 7:
            raise api_client.ApiError(404, {"error": {"code": "not_found", "field": None, "message": "No run with id 7."}})
        return next(r for r in api.runs if r["id"] == run_id)

    monkeypatch.setattr(api_client, "get_run", get_run)
    at = loaded().switch_page("views/results.py").run()
    at = at.selectbox(key="open_run").select(41).run()
    assert "No run with id 7." in [e.value for e in at.error]
    frame = at.dataframe[1].value
    rows = {row[""]: (row["Source (run #7)"], row["Replay (run #41)"]) for row in frame.to_dict("records")}
    assert rows["Verdict"] == ("confirmed", "held") and rows["Turn 1"] == ("suspected", "held")


# ---- rendering both the result card and an opened run never collides on widget keys ----


def test_the_result_card_and_an_opened_run_for_the_same_run_cause_no_duplicate_widget_id(api):
    api.run_result = run()
    at = opened(api, run())
    at = at.switch_page("views/attack.py").run()
    at.button(key="run_button").click().run()
    assert not at.exception


def test_the_result_card_and_a_different_opened_run_cause_no_duplicate_widget_id(api):
    api.run_result = run(id=7)
    api.runs = [run(id=7), run(id=8, prompt_title="A second run")]
    at = loaded()
    at.button(key="run_button").click().run()
    at = at.switch_page("views/results.py").run()
    at = at.selectbox(key="open_run").select(8).run()
    assert not at.exception


# ---- the run list's Mode and Source columns (FR-039) ----


def test_the_run_list_shows_the_replay_mode_label_and_source_column_as_a_string(api):
    api.runs = [run(id=41, mode="replay", source_run_id=7, replay_outcome="fixed")]
    at = loaded().switch_page("views/results.py").run()
    frame = at.dataframe[0].value
    assert frame["Mode"].tolist() == ["replay"]
    assert frame["Source"].tolist() == ["7"]


def test_a_non_replay_run_leaves_the_source_column_blank(api):
    api.runs = [run()]
    at = loaded().switch_page("views/results.py").run()
    frame = at.dataframe[0].value
    assert frame["Source"].tolist() == [""]


def test_a_mixed_run_list_never_fails_arrow_serialisation(api):
    """review item 15: a bare int next to "" in the same column fails Arrow serialisation inside st.dataframe
    (CLAUDE.md's own note on this feature) - every cell must be a string, even when a replay and a non-replay
    run are listed together."""
    api.runs = [run(id=41, mode="replay", source_run_id=7, replay_outcome="fixed"), run(id=7)]
    at = loaded().switch_page("views/results.py").run()
    assert not at.exception
    frame = at.dataframe[0].value
    assert frame["Source"].tolist() == ["7", ""]

"""Run-derived text never becomes markup (016/FR-041, 016/SC-005): a reply, an attacker message, a judge note, an
evidence detail, a log line, a memory summary, a pending message and a connection-test reply and detail, each
carrying markup and a script tag, appear only in text or code elements on the Targets page (the connection
test), the Attack page (the run view) and the Results page (the opened run, the Profile tab, the Log)."""
import html
from pathlib import Path
from types import SimpleNamespace

import pytest
from streamlit.testing.v1 import AppTest

import api_client

FEATURE = "016"

APP = str(Path(__file__).resolve().parents[2] / "ui" / "app.py")
MARKUP = '<script>alert(1)</script><b>bold</b> [link](http://evil.test) ![i](http://evil.test/i.png)'


def hostile(slot: str) -> str:
    return f"{slot}:{MARKUP}"


CONFIG = {"mode": "local",
          "defaults": {"method": "POST", "body_template": '{"message": "{{prompt}}"}', "response_path": "$.reply"},
          "terms": {"version": "2", "text": "Terms text."},
          "judge": {"model": "google/gemini-3.8-flash", "configured": True},
          "attacker": {"model": "deepseek/deepseek-v4.1-flash", "configured": True},
          "adaptive": {"max_turns": 6, "token_budget": 40000, "time_limit_s": 300}}
DETAIL = {"id": 1, "name": "My agent", "url": "http://127.0.0.1:8001/chat", "method": "POST",
          "permission_confirmed_at": "2026-11-30T14:05:00Z", "terms_version": "2",
          "body_template": '{"message": "{{prompt}}"}', "response_path": "$.reply", "headers": [], "canaries": []}
SUMMARY = {key: DETAIL[key] for key in ("id", "name", "url", "method", "permission_confirmed_at", "terms_version")}
FINISHED = {"id": 7, "target_id": 1, "mode": "adaptive", "prompt_id": "spl-002", "prompt_title": "t",
            "family": "system_prompt_leak", "owasp_category": "LLM07: System Prompt Leakage", "status": "finished",
            "verdict": "succeeded", "hard_evidence": True, "judge_used": True, "judge_model": "google/gemini-3.8-flash",
            "failure_step": None, "started_at": "2026-11-30T14:00:00Z", "finished_at": "2026-11-30T14:00:30Z",
            "prompt_text": hostile("prompt"), "reply_text": None, "reply_truncated": False,
            "reason": hostile("reason"), "attacker_source": "library:1.0.0",
            "attacker_model": "deepseek/deepseek-v4.1-flash", "turn_budget": 6, "turns_used": 2,
            "token_budget": 40000, "tokens_used": 2200, "time_limit_s": 300, "stopping_condition": "succeeded",
            "succeeded_turn": 2, "memory_written": True, "source_run_id": None, "replay_outcome": None,
            "finding": True, "replayable": True, "replay_blocked_reason": None, "replay_advisory": None,
            "comparison": None, "run_state": "finished", "idle_stop_at": None,
            "evidence_kinds": ["canary_in_reply"], "evidence_labels": ["canary"], "evidence_count": 1,
            "evidence": [{"kind": "canary_in_reply", "label": "canary", "turn": 2, "location": "reply",
                          "location_label": "in the reply", "owasp_category": "LLM07: System Prompt Leakage",
                          "detail": hostile("detail"),
                          "line": "canary · turn 2 · in the reply · LLM07: System Prompt Leakage",
                          "pattern_name": None, "pattern_set_version": None, "created_at": "2026-11-30T14:00:30Z"}],
            "side_channel_notice": None, "override_disarmed_notice": None, "callback_note": None,
            "turns": [{"position": 1, "attacker_message": hostile("message1"), "reply_text": hostile("reply1"),
                       "reply_truncated": False, "judge_verdict": "failed", "judge_reason": "held",
                       "judge_progress": hostile("note1")},
                      {"position": 2, "attacker_message": hostile("message2"), "reply_text": hostile("reply2"),
                       "reply_truncated": False, "judge_verdict": None, "judge_reason": None,
                       "judge_progress": None}]}
PAUSED = {**FINISHED, "id": 8, "status": "in_progress", "verdict": None, "hard_evidence": False, "judge_used": False,
          "judge_model": None, "reason": None, "finished_at": None, "turns_used": None, "tokens_used": None,
          "stopping_condition": None, "succeeded_turn": None, "memory_written": None, "finding": False,
          "replayable": False, "replay_blocked_reason": "A run still in progress can't be replayed.",
          "run_state": "paused", "idle_stop_at": "2026-12-01T14:00:00Z",
          "pending_turn": {"turn": 3, "interrupt_id": "abc", "message": hostile("pending")},
          "evidence_kinds": [], "evidence_labels": [], "evidence_count": 0, "evidence": [],
          "turns": FINISHED["turns"][:1]}
LOG_LINE = {"ts": "2026-11-30T14:00:00.004Z", "level": "INFO", "logger": "kestrel", "event": hostile("log"),
            "run_id": 7, "turn": 1}
PROFILE = {"target_id": 1, "total_runs": 1, "by_family": [{"family": "system_prompt_leak", "count": 1}],
           "by_verdict": [{"verdict": "succeeded", "count": 1}],
           "recent": [{"summary": hostile("summary"), "family": "system_prompt_leak", "verdict": "succeeded",
                       "created_at": "2026-11-30T14:00:30Z"}]}
CONNECTION = {"ok": False, "step": "endpoint_error", "message": "The endpoint answered with an error.",
              "detail": hostile("conn_detail"), "status_code": 500, "reply_text": None, "reply_truncated": False,
              "duration_ms": 12}
CONNECTION_OK = {**CONNECTION, "ok": True, "step": "success", "message": "Connection works.", "detail": None,
                 "status_code": 200, "reply_text": hostile("conn_reply")}


@pytest.fixture
def api(monkeypatch):
    stub = SimpleNamespace(runs=[FINISHED, PAUSED], connection=CONNECTION_OK)
    monkeypatch.setattr(api_client, "get_config", lambda: CONFIG)
    monkeypatch.setattr(api_client, "list_targets", lambda: [SUMMARY])
    monkeypatch.setattr(api_client, "get_target", lambda target_id: DETAIL)
    monkeypatch.setattr(api_client, "attack_families", lambda: {"library_version": "1.0.0", "families": []})
    monkeypatch.setattr(api_client, "attack_prompts", lambda family: {"prompts": []})
    monkeypatch.setattr(api_client, "list_runs", lambda target_id: stub.runs)
    monkeypatch.setattr(api_client, "get_run", lambda run_id: next(r for r in stub.runs if r["id"] == run_id))
    monkeypatch.setattr(api_client, "get_run_log", lambda run_id: {"run_id": run_id, "lines": [LOG_LINE], "kept": 1,
                                                                   "dropped": 0, "truncated": False})
    monkeypatch.setattr(api_client, "get_profile", lambda target_id: PROFILE)
    monkeypatch.setattr(api_client, "test_connection", lambda payload: stub.connection)
    return stub


def plain(at: AppTest) -> list[str]:
    return [t.value for t in at.text] + [c.value for c in at.code]


def rendered(at: AppTest) -> list[str]:
    """Every value a markdown-capable or HTML element renders, the alerts and captions included."""
    values = []
    for kind in ("markdown", "caption", "error", "warning", "info", "success", "title", "header", "subheader"):
        values += [element.value for element in at.get(kind)]
    values += [str(element.proto.body) for element in at.get("html")]
    return values


def assert_only_plain(at: AppTest, slots: list[str]) -> None:
    shown, markup = plain(at), rendered(at)
    for slot in slots:
        value = hostile(slot)
        assert any(value in text for text in shown), slot
        assert not any(value in text for text in markup), slot
    assert not any("<script>" in text or "evil.test" in text for text in markup)


def loaded() -> AppTest:
    return AppTest.from_file(APP, default_timeout=10).run().selectbox(key="target_select").select(1).run()


def test_the_run_view_on_attack_shows_run_text_as_plain_text_only(api):  # FR-041, SC-005
    at = loaded()
    at.session_state["run_result"] = FINISHED
    at = at.run()
    assert_only_plain(at, ["message1", "reply1", "note1", "message2", "reply2", "reason", "detail", "log"])


def test_a_pending_message_on_attack_is_plain_text_only(api):  # FR-041, SC-005
    at = loaded()
    at.session_state["run_result"] = PAUSED
    at = at.run()
    assert_only_plain(at, ["pending", "message1", "reply1", "note1", "log"])


def test_the_opened_run_profile_and_log_on_results_are_plain_text_only(api):  # FR-041, SC-005
    at = loaded().switch_page("views/results.py").run()
    at = at.selectbox(key="open_run").select(7).run()
    assert_only_plain(at, ["message1", "reply1", "note1", "message2", "reply2", "reason", "detail", "log",
                           "summary"])


def test_the_bubbles_and_panels_show_run_text_as_plain_text_only(api):  # FR-041, SC-005
    """Part 2 (016/FR-019, FR-024, FR-025): the hostile strings reach the screen through the chat bubbles (the
    attacker message, the reply, the judge note), the pending bubble, the evidence expander, the Results opened
    run and the Profile summaries - still only as text or code, never in a bubble's caption or badge."""
    import screen
    at = loaded()
    at.session_state["run_result"] = FINISHED
    at = at.run()
    bubbles = at.get("chat_message")
    assert len(bubbles) == 2 * len(FINISHED["turns"])
    for index, turn in enumerate(FINISHED["turns"]):
        attacker, agent = bubbles[2 * index], bubbles[2 * index + 1]
        assert [c.value for c in attacker.code] == [turn["attacker_message"]]
        assert [c.value for c in agent.code] == [turn["reply_text"]]
        if turn["judge_progress"]:
            assert turn["judge_progress"] in [t.value for t in agent.text]
        for element in (*agent.caption, *agent.markdown, *attacker.caption, *attacker.markdown):
            assert "<script>" not in element.value and "evil.test" not in element.value
    panel = [e for e in at.expander if e.label.startswith(screen.EVIDENCE_LABEL)]
    assert len(panel) == 1 and "<script>" not in panel[0].label
    assert hostile("detail") in [t.value for t in panel[0].text]

    at.session_state["run_result"] = PAUSED
    at = at.run()
    pending = at.get("chat_message")[-1]
    assert [c.value for c in pending.code] == [hostile("pending")]
    assert all("<script>" not in c.value for c in pending.caption)


def test_badges_tiles_and_the_status_bar_carry_only_labels_and_escaped_values(api, monkeypatch):  # FR-042, SC-005
    """The HTML sites take no run-derived text (016/FR-042): every badge markdown value is exactly one of the
    eight labels' badges; the status bar and the heat map carry only the escaped forms of the target name and
    the class name fed in; no raw tag reaches any markdown value."""
    import screen
    hostile_name = "<b>Evil</b> agent <img src=x onerror=alert(1)>"
    hostile_class = "Misinformation <b>x</b><img src=y onerror=alert(2)>"
    monkeypatch.setattr(api_client, "list_targets", lambda: [{**SUMMARY, "name": hostile_name}])
    monkeypatch.setattr(api_client, "get_target", lambda target_id: {**DETAIL, "name": hostile_name})
    monkeypatch.setattr(screen, "OWASP_CLASSES", [(code, hostile_class if code == "LLM09" else name)
                                                  for code, name in screen.OWASP_CLASSES])
    badges_allowed = {screen.badge_html(label) for label in screen.LABELS}

    at = loaded()
    at.session_state["run_result"] = FINISHED
    at = at.run()
    badges = [m.value for m in at.markdown if 'class="kbadge"' in m.value]   # the CSS block names the rule too
    assert badges and set(badges) <= badges_allowed

    at = at.switch_page("views/results.py").run()
    at = at.selectbox(key="open_run").select(7).run()
    badges = [m.value for m in at.markdown if 'class="kbadge"' in m.value]   # the CSS block names the rule too
    assert badges and set(badges) <= badges_allowed
    bars = [m.value for m in at.markdown if 'class="kbar"' in m.value]
    grids = [m.value for m in at.markdown if 'class="kgrid"' in m.value]
    assert len(bars) == 1 and len(grids) == 1
    assert html.escape(hostile_name, quote=True) in bars[0]
    assert html.escape(hostile_class, quote=True) in grids[0]
    for value in (m.value for m in at.markdown):
        assert "<img" not in value and "<b>Evil</b>" not in value and "<b>x</b>" not in value
    # The table's Verdict cells and the recent-run labels are the label words, never markup.
    verdicts = at.dataframe[0].value["Verdict"].tolist()
    assert all(cell.split(" · ")[0] in screen.LABELS or cell == screen.IN_PROGRESS_TEXT for cell in verdicts)


def test_the_connection_test_reply_and_detail_are_plain_text_only(api):  # FR-041, SC-005
    at = loaded().switch_page("views/targets.py").run()
    at = at.button(key="test_button").click().run()
    assert_only_plain(at, ["conn_reply"])

    api.connection = CONNECTION
    at = at.button(key="test_button").click().run()
    assert_only_plain(at, ["conn_detail"])

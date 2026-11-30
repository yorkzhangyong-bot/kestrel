"""The Targets page's right column, through AppTest with api_client stubbed (016/FR-011, 016/FR-010): the
connection-test card's prompt until a test runs, the saved-targets table with today's columns or its empty
caption, and the done message after a save and after a delete. Assertions are on element types, counts, the
stub's data and the screen's own constants — never a sentence."""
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
          "judge": {"model": "google/gemini-3.8-flash", "configured": True}}
DETAIL = {"id": 1, "name": "My agent", "url": "http://127.0.0.1:8001/chat", "method": "POST",
          "permission_confirmed_at": "2026-11-30T14:05:00Z", "terms_version": "2",
          "body_template": '{"message": "{{prompt}}"}', "response_path": "$.reply", "headers": [], "canaries": []}
SUMMARY = {key: DETAIL[key] for key in ("id", "name", "url", "method", "permission_confirmed_at", "terms_version")}
TABLE_COLUMNS = ["Name", "URL", "Method", "Permission confirmed", "Terms version"]
CONNECTION_OK = {"ok": True, "step": "success", "message": "Connection works.", "detail": None, "status_code": 200,
                 "reply_text": "Hi there", "reply_truncated": False, "duration_ms": 1234}


@pytest.fixture
def api(monkeypatch):
    stub = SimpleNamespace(targets=[SUMMARY])

    def save_target(payload):
        stub.targets = [SUMMARY]
        return DETAIL

    def update_target(target_id, payload):
        return {**DETAIL, "name": payload["name"]}

    def delete_target(target_id):
        stub.targets = []

    monkeypatch.setattr(api_client, "get_config", lambda: CONFIG)
    monkeypatch.setattr(api_client, "list_targets", lambda: stub.targets)
    monkeypatch.setattr(api_client, "get_target", lambda target_id: DETAIL)
    monkeypatch.setattr(api_client, "attack_families", lambda: {"library_version": "1.0.0", "families": []})
    monkeypatch.setattr(api_client, "list_runs", lambda target_id: [])
    monkeypatch.setattr(api_client, "get_profile", lambda target_id: {"target_id": 1, "total_runs": 0,
                                                                      "by_family": [], "by_verdict": [],
                                                                      "recent": []})
    monkeypatch.setattr(api_client, "test_connection", lambda payload: CONNECTION_OK)
    monkeypatch.setattr(api_client, "save_target", save_target)
    monkeypatch.setattr(api_client, "update_target", update_target)
    monkeypatch.setattr(api_client, "delete_target", delete_target)
    return stub


def on_targets() -> AppTest:
    return AppTest.from_file(APP, default_timeout=10).run().switch_page("views/targets.py").run()


def test_the_connection_card_prompts_until_a_test_runs(api):  # FR-011 (inventory row 30)
    at = on_targets()
    assert screen.CONNECTION_PROMPT_CAPTION in [c.value for c in at.main.caption]
    assert len(at.success) == 0
    at.text_input(key="url").input("http://127.0.0.1:8001/chat")
    at = at.run().button(key="test_button").click().run()
    assert screen.CONNECTION_PROMPT_CAPTION not in [c.value for c in at.main.caption]
    assert len(at.success) == 1 and str(CONNECTION_OK["status_code"]) in at.success[0].value
    assert [c.value for c in at.code] == [CONNECTION_OK["reply_text"]]


def test_the_saved_targets_table_lists_every_column_or_says_so(api):  # FR-011 (row 34)
    at = on_targets()
    assert len(at.dataframe) == 1
    frame = at.dataframe[0].value
    assert list(frame.columns) == TABLE_COLUMNS
    assert frame.to_dict("records") == [{"Name": SUMMARY["name"], "URL": SUMMARY["url"], "Method": SUMMARY["method"],
                                         "Permission confirmed": SUMMARY["permission_confirmed_at"][:10],
                                         "Terms version": SUMMARY["terms_version"]}]
    assert screen.NO_SAVED_TARGETS_CAPTION not in [c.value for c in at.main.caption]

    api.targets = []
    at = on_targets()
    assert len(at.dataframe) == 0
    assert screen.NO_SAVED_TARGETS_CAPTION in [c.value for c in at.main.caption]


def test_the_done_message_shows_after_a_save_and_after_a_delete(api):  # FR-011 (row 33)
    at = on_targets().selectbox(key="target_select").select(1).run()
    assert len(at.success) == 0
    at.text_input(key="display_name").input("Renamed")
    at = at.run().button(key="save_button").click().run()
    assert [s.value for s in at.success] == [screen.TARGET_SAVED_MESSAGE]

    at = at.button(key="delete_button").click().run()
    at = at.button(key="delete_confirm").click().run()
    assert [s.value for s in at.success] == [screen.TARGET_DELETED_MESSAGE]
    assert len(at.dataframe) == 0

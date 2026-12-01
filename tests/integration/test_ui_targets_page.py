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
          "body_template": '{"message": "{{prompt}}"}', "response_path": "$.reply",
          "headers": [{"name": "X-API-Key", "has_value": True, "readable": True}],
          "canaries": ["KESTREL-CANARY-7Q4M2X"]}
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


def _columns(at: AppTest) -> list:
    rows = [at.main.children[index] for index in sorted(at.main.children) if at.main.children[index].type == "flex_container"]
    return [child for child in rows[0].children.values() if child.type == "column"]


def form_card(at: AppTest):
    """The left column of the page's one two-column row: the form card (the connection-test card is the right one)."""
    return _columns(at)[0]


def connection_card(at: AppTest):
    """The right column: the connection-test card and the saved targets."""
    return _columns(at)[1]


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


def test_the_form_card_shows_its_captions_and_expanders(api):  # FR-011 (rows 12, 15, 18)
    at = on_targets().selectbox(key="target_select").select(1).run()
    assert screen.PURPOSE_CAPTION in [c.value for c in at.main.caption]
    expanders = {e.label: e for e in at.main.expander}
    headers = expanders[screen.AUTH_HEADERS_LABEL]
    assert [w.key for w in headers.text_input] == ["header_name_0", "header_value_0"]
    assert [b.key for b in headers.button] == ["header_remove_0", "add_header"]
    assert headers.proto.expanded is False   # collapsed until a header row carries an error
    canaries = expanders[screen.CANARIES_LABEL]
    assert [w.key for w in canaries.text_input] == ["canary_0"]
    assert [b.key for b in canaries.button] == ["canary_remove_0", "add_canary"]
    assert canaries.proto.expanded is True


def test_field_errors_show_beside_their_rows_and_open_the_auth_headers_expander(api, monkeypatch):
    """FR-011 (rows 12, 16, 19): a 422 on Save shows each field's error; the per-row header errors live inside the
    auth-headers expander, which opens for them (review round 2 finding 4) and stays open across a page switch."""
    errors = [{"field": "description", "message": "Keep the purpose to one line."},
              {"field": "canaries.0", "message": "A canary string must be at least 8 characters."},
              {"field": "settings.headers.0.name", "message": "Header names must be ASCII."},
              {"field": "settings.headers.0.value", "message": "Auth header values must be at least 4 characters."},
              {"field": "settings.body_template", "message": "The body template must contain {{prompt}}."},
              {"field": "settings.response_path", "message": "The response path must start with $."}]

    def failing_update(target_id, payload):
        raise api_client.ApiError(422, {"errors": errors})

    monkeypatch.setattr(api_client, "update_target", failing_update)
    at = on_targets().selectbox(key="target_select").select(1).run()
    at = at.button(key="save_button").click().run()

    # Every error renders beside its field inside the form card, in the form's own order: the purpose field,
    # the body template and the response path, then the auth-headers expander's rows, then the canaries row.
    in_form_order = [errors[0]["message"], errors[4]["message"], errors[5]["message"], errors[2]["message"],
                     errors[3]["message"], errors[1]["message"]]
    assert [e.value for e in form_card(at).error] == in_form_order
    headers = {e.label: e for e in at.main.expander}[screen.AUTH_HEADERS_LABEL]
    assert headers.proto.expanded is True
    assert [e.value for e in headers.error] == [errors[2]["message"], errors[3]["message"]]
    canaries = {e.label: e for e in at.main.expander}[screen.CANARIES_LABEL]
    assert [e.value for e in canaries.error] == [errors[1]["message"]]

    at = at.switch_page("views/attack.py").run().switch_page("views/targets.py").run()
    headers = {e.label: e for e in at.main.expander}[screen.AUTH_HEADERS_LABEL]
    assert headers.proto.expanded is True
    assert [e.value for e in headers.error] == [errors[2]["message"], errors[3]["message"]]
    assert [e.value for e in form_card(at).error] == in_form_order

    # Only a header-row error opens it: errors on other fields, settings fields included, leave it collapsed.
    others = [{"field": "description", "message": "Keep the purpose to one line."},
              {"field": "settings.url", "message": "Enter the endpoint URL."}]
    monkeypatch.setattr(api_client, "update_target",
                        lambda target_id, payload: (_ for _ in ()).throw(api_client.ApiError(422, {"errors": others})))
    at = at.button(key="save_button").click().run()
    headers = {e.label: e for e in at.main.expander}[screen.AUTH_HEADERS_LABEL]
    assert headers.proto.expanded is False
    assert [e.value for e in headers.error] == []
    assert [e.value for e in form_card(at).error] == [error["message"] for error in others]


def test_the_method_picker_offers_post_and_get(api):  # FR-011 (row 13)
    at = on_targets()
    assert at.selectbox(key="method").options == screen.METHODS == ["POST", "GET"]
    assert at.selectbox(key="method").value == CONFIG["defaults"]["method"]


def test_the_test_button_is_disabled_while_a_test_is_pending(api, monkeypatch):  # FR-011, FR-015 (row 23)
    at = on_targets()
    assert at.button(key="test_button").disabled is False
    # The real runner would send the test and rerun before the tree is read; a no-op keeps the pass observable.
    monkeypatch.setattr(screen, "run_pending_test", lambda: None)
    at.session_state["pending_test"] = {"form_id": "f", "target_id": None, "display_name": "", "settings": {}}
    at = at.run()
    assert at.button(key="test_button").disabled is True


def _delete_keys(at: AppTest) -> list[str]:
    return [b.key for b in at.button if b.key in ("delete_button", "delete_confirm", "delete_cancel")]


def test_delete_asks_with_a_warning_and_two_buttons(api):  # FR-011 (row 27)
    at = on_targets().selectbox(key="target_select").select(1).run()
    assert len(form_card(at).warning) == 0 and _delete_keys(at) == ["delete_button"]

    at = at.button(key="delete_button").click().run()
    assert len(form_card(at).warning) == 1
    assert _delete_keys(at) == ["delete_confirm", "delete_cancel"]

    at = at.button(key="delete_cancel").click().run()
    assert len(form_card(at).warning) == 0 and _delete_keys(at) == ["delete_button"]


def test_the_connection_card_shows_the_errors_that_belong_to_no_field(api, monkeypatch):  # FR-011 (row 29)
    message = "The connection test could not be scored."

    def failing_test(payload):
        raise api_client.ApiError(422, {"errors": [{"field": "test", "message": message}]})

    monkeypatch.setattr(api_client, "test_connection", failing_test)
    at = on_targets()
    at.text_input(key="url").input("http://127.0.0.1:8001/chat")
    at = at.run().button(key="test_button").click().run()
    assert [e.value for e in connection_card(at).error] == [message]
    assert [e.value for e in form_card(at).error] == []

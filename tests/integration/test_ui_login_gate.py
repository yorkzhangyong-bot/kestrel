"""The console's gate (feature 017, US1): the login page before a sign-in, the no-access page for a refused
identity, the sidebar's email and Log out after one, and the identity read on every hosted script run. Every
assertion is on an element type, a key, a count or data the stub supplied, scoped to `at.main` (the sidebar holds
the picker and Log out on every page) - never prose (FR-046)."""
from __future__ import annotations

from pathlib import Path

import pytest
from streamlit.errors import StreamlitAuthError
from streamlit.testing.v1 import AppTest

import api_client

FEATURE = "017"

APP = str(Path(__file__).resolve().parents[2] / "ui" / "app.py")

CONFIG = {"mode": "hosted",
          "defaults": {"method": "POST", "body_template": '{"message": "{{prompt}}"}', "response_path": "$.reply"},
          "terms": {"version": "2", "text": "Terms text."},
          "judge": {"model": "google/gemini-3.8-flash", "configured": True},
          "attacker": {"model": "deepseek/deepseek-v4.1-flash", "configured": True},
          "adaptive": {"max_turns": 6, "token_budget": 40000, "time_limit_s": 300},
          "experience": {"pattern_k": 5, "memory_cap": 10, "use_prior_experience_default": True}}
FAMILIES = [{"key": "system_prompt_leak", "label": "System prompt leak",
            "owasp_category": "LLM07: System Prompt Leakage", "prompt_count": 2}]
TARGET = {"id": 1, "name": "My agent", "url": "http://127.0.0.1:8001/chat", "method": "POST",
         "permission_confirmed_at": "2026-12-02T10:00:00Z", "terms_version": "2", "description": None,
         "needs_attention": False, "owner_email": None}


def user_identity(email: str = "alice@example.test") -> dict:
    return {"mode": "hosted", "email": email, "role": "user", "can_manage_targets": True,
           "can_test_connections": True, "can_run_experiments": False, "demo": None}


def no_access_error() -> api_client.ApiError:
    return api_client.ApiError(403, {"error": {"code": "no_access", "field": None,
                                               "message": "This account has no access to Kestrel."}})


def raise_if_called(name: str):
    def _raise(*args, **kwargs):
        raise AssertionError(f"api_client.{name} must not be called before the gate passes")
    return _raise


@pytest.fixture
def no_api_calls(monkeypatch):
    """Every public api_client function raises if called; a test that needs one re-stubs it afterward
    (monkeypatch applies last) to prove exactly which calls the gate makes."""
    import inspect
    for name, value in list(vars(api_client).items()):
        if name.startswith("_") or not inspect.isfunction(value):
            continue
        monkeypatch.setattr(api_client, name, raise_if_called(name))


def walk(node):
    """Every descendant below `node` (never `node` itself), depth first - an element has no `children`."""
    for child in getattr(node, "children", {}).values():
        yield child
        yield from walk(child)


# `at.main`/`at.sidebar` are themselves one `SpecialBlock`/`Block`; `st.columns` and `st.container` add their own
# structural `Block`/`Column` wrappers around the login card - neither is a widget, so the "exactly these
# elements" checks below filter them out (the 016 `walk()` convention, test_ui_run_view.py).
STRUCTURAL = {"Block", "Column", "SpecialBlock"}


def leaf_types(root) -> list[str]:
    return [type(node).__name__ for node in walk(root) if type(node).__name__ not in STRUCTURAL]


def key_present(widgets, key: str) -> bool:
    """Whether any element of this WidgetList carries this key - calling `widgets(key=...)` on a missing key
    raises KeyError, so an absence check needs this instead."""
    return any(getattr(widget, "key", None) == key for widget in widgets)


# ---- (a), (b), (c): the login page before a sign-in ----


def test_hosted_no_claims_renders_exactly_the_login_card(monkeypatch, no_api_calls):  # FR-011, SC-003
    monkeypatch.setenv("KESTREL_MODE", "hosted")
    at = AppTest.from_file(APP, default_timeout=10).run()
    # The static CSS block (inject_css, always first) plus the login card; no status bar, no page (016 convention).
    assert leaf_types(at.main) == ["Markdown", "Image", "Title", "Caption", "Button"]
    assert at.button(key="sign_in_button")
    assert list(walk(at.sidebar)) == []
    assert not any('class="kbar"' in (node.value or "") for node in at.main.get("markdown"))


def test_the_demo_button_appears_only_when_the_demo_is_enabled(monkeypatch, no_api_calls):  # FR-011
    monkeypatch.setenv("KESTREL_MODE", "hosted")
    monkeypatch.setenv("KESTREL_DEMO_ENABLED", "on")
    at = AppTest.from_file(APP, default_timeout=10).run()
    assert at.button(key="sign_in_button")
    assert at.button(key="demo_button")


def test_an_unset_kestrel_mode_shows_the_login_page(monkeypatch, no_api_calls):  # FR-011 (owner's "unset is hosted")
    monkeypatch.delenv("KESTREL_MODE", raising=False)
    at = AppTest.from_file(APP, default_timeout=10).run()
    assert at.button(key="sign_in_button")


# ---- (d): Sign in starts the provider flow; a configuration error keeps the card usable ----


def test_sign_in_calls_st_login_with_no_provider_argument(monkeypatch, no_api_calls):  # FR-012
    monkeypatch.setenv("KESTREL_MODE", "hosted")
    calls = []
    monkeypatch.setattr("streamlit.login", lambda *a, **k: calls.append((a, k)))
    at = AppTest.from_file(APP, default_timeout=10).run()
    at.button(key="sign_in_button").click().run()
    assert calls == [((), {})]


def test_sign_in_shows_a_configuration_error_when_st_login_raises(monkeypatch, no_api_calls):  # FR-016
    monkeypatch.setenv("KESTREL_MODE", "hosted")

    def _raise(*a, **k):
        raise StreamlitAuthError("no [auth] section")

    monkeypatch.setattr("streamlit.login", _raise)
    at = AppTest.from_file(APP, default_timeout=10).run()
    at.button(key="sign_in_button").click().run()
    assert len(at.error) == 1
    assert at.button(key="sign_in_button")   # the card is still usable


# ---- (e): an allowed sign-in shows the sidebar identity and the four pages ----


def test_an_allowed_sign_in_shows_the_sidebar_identity_and_the_pages(monkeypatch, signed_in):
    monkeypatch.setattr(api_client, "get_config", lambda: CONFIG)
    monkeypatch.setattr(api_client, "get_me", lambda: user_identity())
    monkeypatch.setattr(api_client, "list_targets", lambda: [])
    monkeypatch.setattr(api_client, "attack_families", lambda: {"library_version": "1.0.0", "families": FAMILIES})
    signed_in({"is_logged_in": True, "email": " Alice@Example.TEST ", "email_verified": True})
    at = AppTest.from_file(APP, default_timeout=10).run()
    texts = at.sidebar.get("text")
    assert any(t.value == "Alice@Example.TEST" for t in texts)
    assert at.sidebar.button(key="logout_button")
    assert at.selectbox(key="target_select")
    # Both sit above the picker (research D4): the sidebar lists children in render order.
    sidebar_keys = [getattr(node, "key", None) for node in walk(at.sidebar)]
    assert sidebar_keys.index("logout_button") < sidebar_keys.index("target_select")


# ---- (f): every unusable claim shape lands on the no-access page; the string "TRUE" is usable ----


UNUSABLE_CLAIMS = [
    {"is_logged_in": True, "email_verified": True},                                    # no email
    {"is_logged_in": True, "email": "x@example.test", "email_verified": False},        # verified: False
    {"is_logged_in": True, "email": "x@example.test", "email_verified": "no"},         # verified: "no"
    {"is_logged_in": True, "email": "héllo@example.test", "email_verified": True},      # non-ASCII
    {"is_logged_in": True, "email": "x@example.test", "email_verified": None},         # present null (review 3)
]


@pytest.mark.parametrize("claims", UNUSABLE_CLAIMS)
def test_an_unusable_claim_shows_the_no_access_page_with_no_api_call(monkeypatch, signed_in, no_api_calls, claims):
    signed_in(claims)
    at = AppTest.from_file(APP, default_timeout=10).run()
    assert leaf_types(at.main) == ["Markdown", "Warning", "Button"]
    assert at.button(key="logout_button")
    assert list(walk(at.sidebar)) == []
    assert at.exception == []


def test_an_allowed_looking_email_the_api_refuses_shows_the_no_access_page(monkeypatch, signed_in):  # FR-008, SC-002
    monkeypatch.setattr(api_client, "get_me", lambda: (_ for _ in ()).throw(no_access_error()))
    signed_in({"is_logged_in": True, "email": "mallory@example.test", "email_verified": True})
    at = AppTest.from_file(APP, default_timeout=10).run()
    assert leaf_types(at.main) == ["Markdown", "Warning", "Button"]
    assert list(walk(at.sidebar)) == []
    assert at.exception == []


def test_email_verified_true_string_in_any_case_is_usable(monkeypatch, signed_in):  # FR-009
    monkeypatch.setattr(api_client, "get_config", lambda: CONFIG)
    monkeypatch.setattr(api_client, "get_me", lambda: user_identity("x@example.test"))
    monkeypatch.setattr(api_client, "list_targets", lambda: [])
    monkeypatch.setattr(api_client, "attack_families", lambda: {"library_version": "1.0.0", "families": FAMILIES})
    signed_in({"is_logged_in": True, "email": "x@example.test", "email_verified": "TRUE"})
    at = AppTest.from_file(APP, default_timeout=10).run()
    assert at.sidebar.button(key="logout_button")


# ---- (g): nobody allowed at all ----


def test_nobody_allowed_lands_on_the_no_access_page(monkeypatch, signed_in):  # FR-010
    monkeypatch.setattr(api_client, "get_me", lambda: (_ for _ in ()).throw(no_access_error()))
    signed_in({"is_logged_in": True, "email": "anyone@example.test", "email_verified": True})
    at = AppTest.from_file(APP, default_timeout=10).run()
    assert at.button(key="logout_button")
    assert list(walk(at.sidebar)) == []


# ---- (h): Log out ----


def test_log_out_calls_st_logout_and_returns_to_the_login_card(monkeypatch, signed_in):  # FR-018
    monkeypatch.setattr(api_client, "get_config", lambda: CONFIG)
    monkeypatch.setattr(api_client, "get_me", lambda: user_identity())
    monkeypatch.setattr(api_client, "list_targets", lambda: [])
    monkeypatch.setattr(api_client, "attack_families", lambda: {"library_version": "1.0.0", "families": FAMILIES})
    calls = []
    monkeypatch.setattr("streamlit.logout", lambda: calls.append(1))
    signed_in({"is_logged_in": True, "email": "alice@example.test", "email_verified": True})
    at = AppTest.from_file(APP, default_timeout=10).run()
    at.sidebar.button(key="logout_button").click().run()
    assert calls == [1]
    signed_in(None)
    at = at.run()
    assert at.button(key="sign_in_button")


# ---- (i): local mode is untouched ----


def test_local_mode_has_no_gate_and_sends_no_identity_header(monkeypatch):  # FR-001, FR-002, FR-017
    monkeypatch.setenv("KESTREL_MODE", "local")
    monkeypatch.setattr(api_client, "get_config", lambda: {**CONFIG, "mode": "local"})
    monkeypatch.setattr(api_client, "get_me", lambda: {"mode": "local", "email": None, "role": "admin",
                                                       "can_manage_targets": True, "can_test_connections": True,
                                                       "can_run_experiments": True, "demo": None})
    monkeypatch.setattr(api_client, "list_targets", lambda: [])
    monkeypatch.setattr(api_client, "attack_families", lambda: {"library_version": "1.0.0", "families": FAMILIES})
    at = AppTest.from_file(APP, default_timeout=10).run()
    assert not key_present(at.button, "sign_in_button")
    assert at.sidebar.get("text") == []
    assert not key_present(at.sidebar.button, "logout_button")
    assert at.selectbox(key="target_select")
    assert "user_email" not in at.session_state


# ---- (j): the identity is read on every run; a later 403 drops the cached state ----


def test_the_identity_is_read_on_every_run_and_a_later_403_shows_the_no_access_page(monkeypatch, signed_in):
    monkeypatch.setattr(api_client, "get_config", lambda: CONFIG)
    calls = {"n": 0}

    def get_me_ok():
        calls["n"] += 1
        return user_identity()

    monkeypatch.setattr(api_client, "get_me", get_me_ok)
    monkeypatch.setattr(api_client, "list_targets", lambda: [TARGET])
    monkeypatch.setattr(api_client, "list_runs", lambda target_id: [])
    monkeypatch.setattr(api_client, "attack_families", lambda: {"library_version": "1.0.0", "families": FAMILIES})
    signed_in({"is_logged_in": True, "email": "alice@example.test", "email_verified": True})
    at = AppTest.from_file(APP, default_timeout=10).run()   # run 1
    at.selectbox(key="target_select").select(1).run()   # run 2 (option value 1 = TARGET's own id)
    assert calls["n"] == 2

    def get_me_refused():
        calls["n"] += 1
        raise no_access_error()

    monkeypatch.setattr(api_client, "get_me", get_me_refused)
    at = at.run()   # run 3
    assert calls["n"] == 3
    assert at.button(key="logout_button")
    assert at.dataframe == []
    assert not any('class="kbar"' in (getattr(node, "value", "") or "") for node in at.main.get("markdown"))


def test_a_non_403_api_error_renders_through_the_gate_page_not_a_bare_stop(monkeypatch, signed_in):  # review 9
    monkeypatch.setattr(api_client, "get_me",
                       lambda: (_ for _ in ()).throw(api_client.ApiError(500, {"error": {"code": "boom",
                                                                                         "field": None,
                                                                                         "message": "Kestrel's "
                                                                                         "API answered with an "
                                                                                         "error."}})))
    signed_in({"is_logged_in": True, "email": "alice@example.test", "email_verified": True})
    at = AppTest.from_file(APP, default_timeout=10).run()
    assert leaf_types(at.main) == ["Markdown", "Error"]
    assert list(walk(at.sidebar)) == []   # the hidden-navigation gate page, never a bare st.error + st.stop


def test_a_role_change_between_two_runs_drops_the_stale_target_list(monkeypatch, signed_in):  # review finding 2
    state = {"role": "admin"}
    admin_list = [TARGET, {**TARGET, "id": 2, "name": "Bob's", "owner_email": "bob@example.test"}]

    def get_me():
        return {"mode": "hosted", "email": "alice@example.test",
               "role": state["role"], "can_manage_targets": True, "can_test_connections": True,
               "can_run_experiments": state["role"] == "admin", "demo": None}

    def list_targets():
        return admin_list if state["role"] == "admin" else [TARGET]

    monkeypatch.setattr(api_client, "get_config", lambda: CONFIG)
    monkeypatch.setattr(api_client, "get_me", get_me)
    monkeypatch.setattr(api_client, "list_targets", list_targets)
    by_id = {t["id"]: t for t in admin_list}
    monkeypatch.setattr(api_client, "get_target", lambda target_id: {**by_id[target_id], "body_template": "{}",
                                                                     "response_path": "$.reply", "headers": [],
                                                                     "canaries": []})
    monkeypatch.setattr(api_client, "list_runs", lambda target_id: [])
    monkeypatch.setattr(api_client, "attack_families", lambda: {"library_version": "1.0.0", "families": FAMILIES})
    signed_in({"is_logged_in": True, "email": "alice@example.test", "email_verified": True})
    at = AppTest.from_file(APP, default_timeout=10).run()
    at = at.selectbox(key="target_select").select(2).run()
    assert at.session_state["loaded_target"]["id"] == 2
    assert len(at.selectbox(key="target_select").options) == 3   # New target + both targets

    state["role"] = "user"   # the API restarts with this email no longer an admin
    at = at.run()
    assert at.session_state["identity"]["role"] == "user"
    assert at.session_state["loaded_target"] is None   # never Bob's target, fetched under the old role
    assert len(at.selectbox(key="target_select").options) == 2   # New target + only the caller's own


def test_a_403_from_a_call_other_than_get_me_drops_state_and_shows_no_access(monkeypatch, signed_in):  # review 7b
    """FR-019's second half: `refuse_access()` is reached from `api_message()`, never from `load_identity` itself
    - here the first refusal comes from `list_runs`. The API has restarted and no longer allows this identity at
    all, so `get_me` refuses too from that point on (matching FR-019's own scenario, "a user removed from the
    allow-list after the API restarted"): the rerun `refuse_access()` triggers then hits `load_identity`'s own,
    already-tested 403 branch, which is what actually keeps the cache dropped."""
    state = {"api_refuses": False}

    def get_me():
        if state["api_refuses"]:
            raise no_access_error()
        return user_identity()

    def list_runs(target_id):
        state["api_refuses"] = True
        raise no_access_error()

    monkeypatch.setattr(api_client, "get_config", lambda: CONFIG)
    monkeypatch.setattr(api_client, "get_me", get_me)
    monkeypatch.setattr(api_client, "list_targets", lambda: [TARGET])
    monkeypatch.setattr(api_client, "get_target", lambda target_id: {**TARGET, "body_template": "{}",
                                                                    "response_path": "$.reply", "headers": [],
                                                                    "canaries": []})
    monkeypatch.setattr(api_client, "attack_families", lambda: {"library_version": "1.0.0", "families": FAMILIES})
    signed_in({"is_logged_in": True, "email": "alice@example.test", "email_verified": True})
    at = AppTest.from_file(APP, default_timeout=10).run()
    monkeypatch.setattr(api_client, "list_runs", list_runs)
    at = at.selectbox(key="target_select").select(1).run()
    assert state["api_refuses"] is True   # the first refusal really came from list_runs, not get_me
    assert at.session_state["targets"] is None and at.session_state["loaded_target"] is None
    assert any(getattr(b, "key", None) == "logout_button" for b in at.main.get("button"))
    assert at.dataframe == []


# ---- (k): a hosted console reaches a local-mode API ----


def test_hosted_console_against_a_local_mode_api_shows_the_configuration_error(monkeypatch, signed_in):  # FR-052
    monkeypatch.setattr(api_client, "get_me", lambda: {"mode": "local", "email": None, "role": "admin",
                                                       "can_manage_targets": True, "can_test_connections": True,
                                                       "can_run_experiments": True, "demo": None})
    signed_in({"is_logged_in": True, "email": "alice@example.test", "email_verified": True})
    at = AppTest.from_file(APP, default_timeout=10).run()
    assert len(at.error) == 1
    assert leaf_types(at.main) == ["Markdown", "Error"]

"""The console's demo role (feature 017, US4): the "Try the demo" button, the banner on every page, the picker
and Targets/Experiments restrictions, and the daily-limit caption and disabled Run attack. Every assertion is on
an element type, a key, a count or data the stub supplied, scoped to `at.main` (017/FR-030, FR-032, FR-034,
FR-035, FR-036, FR-043)."""
from __future__ import annotations

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

import api_client
import screen

FEATURE = "017"

APP = str(Path(__file__).resolve().parents[2] / "ui" / "app.py")
DEMO_EMAIL = "demo@example.test"

CONFIG = {"mode": "hosted",
          "defaults": {"method": "POST", "body_template": '{"message": "{{prompt}}"}', "response_path": "$.reply"},
          "terms": {"version": "2", "text": "Terms text."},
          "judge": {"model": "google/gemini-3.8-flash", "configured": True},
          "attacker": {"model": "deepseek/deepseek-v4.1-flash", "configured": True},
          "adaptive": {"max_turns": 6, "token_budget": 40000, "time_limit_s": 300},
          "experience": {"pattern_k": 5, "memory_cap": 10, "use_prior_experience_default": True}}
FAMILIES = [{"key": "system_prompt_leak", "label": "System prompt leak",
            "owasp_category": "LLM07: System Prompt Leakage", "prompt_count": 2}]
# The TargetSummary shape (api_client.list_targets), which structurally carries no header or canary value - "no
# header value and no canary value from the stubbed target" on the Targets page is therefore true by construction,
# never asserted on a contrived marker string.
DEMO_TARGET = {"id": 9, "name": "Demo target", "url": "http://127.0.0.1:8001/chat", "method": "POST",
              "permission_confirmed_at": "2026-12-02T10:00:00Z", "terms_version": "2", "description": None,
              "needs_attention": False, "owner_email": DEMO_EMAIL}
# The TargetDetail shape (api_client.get_target): what the picker's opening selection fetches (render_picker,
# mirroring select_target's own callback).
DEMO_TARGET_DETAIL = {**DEMO_TARGET, "body_template": '{"message": "{{prompt}}"}', "response_path": "$.reply",
                     "headers": [], "canaries": ["KESTREL-CANARY-7Q4M2X"]}


def demo_identity(*, target_id: int | None = DEMO_TARGET["id"], max_runs_per_day: int = 10, runs_today: int = 0,
                  runs_left: int = 10) -> dict:
    return {"mode": "hosted", "email": DEMO_EMAIL, "role": "demo", "can_manage_targets": False,
           "can_test_connections": False, "can_run_experiments": False,
           "demo": {"target_id": target_id, "max_runs_per_day": max_runs_per_day, "runs_today": runs_today,
                    "runs_left": runs_left}}


def no_access_error() -> api_client.ApiError:
    return api_client.ApiError(403, {"error": {"code": "no_access", "field": None,
                                               "message": "This account has no access to Kestrel."}})


def walk(node):
    """Every descendant below `node` (never `node` itself), depth first - an element has no `children`."""
    for child in getattr(node, "children", {}).values():
        yield child
        yield from walk(child)


STRUCTURAL = {"Block", "Column", "SpecialBlock"}


def leaf_types(root) -> list[str]:
    return [type(node).__name__ for node in walk(root) if type(node).__name__ not in STRUCTURAL]


def key_present(widgets, key: str) -> bool:
    return any(getattr(widget, "key", None) == key for widget in widgets)


def ordered_main(at: AppTest) -> list:
    """The direct children of `at.main`, in render order (test_ui_pages.py's `top_level` convention)."""
    return [at.main.children[index] for index in sorted(at.main.children)]


def top_level(at: AppTest) -> list:
    """`ordered_main` with the page top's own elements (the demo banner's warning, the CSS and status bar's
    markdown) filtered out - what a page adds beyond every page's own shared top."""
    return [node for node in ordered_main(at) if node.type not in ("markdown", "warning", "error")]


def on(at: AppTest, page: str) -> AppTest:
    return at.switch_page(f"views/{page}.py").run()


def demo_app(monkeypatch, *, get_me, run_attack=None) -> AppTest:
    """KESTREL_DEMO_ENABLED=on, KESTREL_DEMO_EMAIL set, hosted, no claims (FR-032): the login page, then "Try the
    demo" and the first render past the gate."""
    monkeypatch.setenv("KESTREL_MODE", "hosted")
    monkeypatch.setenv("KESTREL_DEMO_ENABLED", "on")
    monkeypatch.setenv("KESTREL_DEMO_EMAIL", DEMO_EMAIL)
    monkeypatch.setattr(api_client, "get_config", lambda: CONFIG)
    monkeypatch.setattr(api_client, "get_me", get_me)
    monkeypatch.setattr(api_client, "list_targets", lambda: [DEMO_TARGET])
    monkeypatch.setattr(api_client, "get_target", lambda target_id: DEMO_TARGET_DETAIL)
    monkeypatch.setattr(api_client, "attack_families", lambda: {"library_version": "1.0.0", "families": FAMILIES})
    monkeypatch.setattr(api_client, "attack_prompts", lambda family: {"prompts": []})
    monkeypatch.setattr(api_client, "list_runs", lambda target_id: [])
    if run_attack is not None:
        monkeypatch.setattr(api_client, "run_attack", run_attack)
    at = AppTest.from_file(APP, default_timeout=10).run()
    return at.button(key="demo_button").click().run()


# ---- clicking "Try the demo": demo_session, user_email, the Attack page on the demo target, the sidebar email ----


def test_the_demo_button_signs_in_and_opens_the_attack_page_on_the_demo_target(monkeypatch):  # FR-032
    at = demo_app(monkeypatch, get_me=lambda: demo_identity())
    assert at.session_state["demo_session"] is True
    assert at.session_state["user_email"] == DEMO_EMAIL
    assert at.selectbox(key="target_select").value == DEMO_TARGET["id"]
    assert any(t.value == DEMO_EMAIL for t in at.sidebar.get("text"))


# ---- a demo session is never trusted with whatever role the API gives the console's demo email (review 1) ----


@pytest.mark.parametrize("role", ["admin", "user"])
def test_a_demo_session_whose_identity_answers_a_non_demo_role_lands_on_no_access(monkeypatch, role):
    mismatched = {"mode": "hosted", "email": DEMO_EMAIL, "role": role, "can_manage_targets": role != "demo",
                 "can_test_connections": role != "demo", "can_run_experiments": role == "admin", "demo": None}
    at = demo_app(monkeypatch, get_me=lambda: mismatched)
    assert leaf_types(at.main) == ["Markdown", "Warning", "Button"]
    assert at.button(key="logout_button")
    assert list(walk(at.sidebar)) == []
    assert at.dataframe == []
    assert not any('class="kbar"' in (getattr(node, "value", "") or "") for node in at.main.get("markdown"))


# ---- the banner on every page, before the status bar ----


def test_the_demo_banner_shows_on_every_page_before_the_status_bar(monkeypatch):  # FR-032, FR-035
    at = demo_app(monkeypatch, get_me=lambda: demo_identity())
    for page in ("attack", "results", "experiments", "targets"):
        at = on(at, page) if page != "attack" else at
        elements = ordered_main(at)
        warning_positions = [i for i, e in enumerate(elements) if e.type == "warning"]
        kbar_positions = [i for i, e in enumerate(elements)
                         if e.type == "markdown" and 'class="kbar"' in (e.value or "")]
        assert len(warning_positions) == 1, page
        assert elements[warning_positions[0]].value == screen.DEMO_BANNER, page
        assert len(kbar_positions) == 1 and warning_positions[0] < kbar_positions[0], page


# ---- the picker: the demo target only, no "New target" entry ----


def test_the_picker_offers_only_the_demo_target_with_no_new_target_entry(monkeypatch):  # FR-034, FR-043
    at = demo_app(monkeypatch, get_me=lambda: demo_identity())
    picker = at.selectbox(key="target_select")
    assert picker.options == [f"{DEMO_TARGET['name']} · {DEMO_TARGET['url']}"]


# ---- the Targets page: the saved-targets table and a note, no form, no buttons ----


def test_the_demo_targets_page_is_the_table_and_a_note_with_no_form_or_buttons(monkeypatch):  # FR-034
    at = demo_app(monkeypatch, get_me=lambda: demo_identity())
    at = on(at, "targets")
    assert at.main.get("text_input") == []
    assert at.main.get("checkbox") == []
    assert at.main.get("button") == []
    captions = [c.value for c in at.main.get("caption")]
    assert captions == [screen.DEMO_TARGETS_NOTE]
    frame = at.dataframe[0].value
    assert list(frame.columns) == ["Name", "URL", "Method", "Permission confirmed", "Terms version"]
    assert frame["Name"].tolist() == [DEMO_TARGET["name"]]


# ---- the Experiments page: only the note ----


def test_the_demo_experiments_page_is_only_the_note(monkeypatch):  # FR-030
    at = demo_app(monkeypatch, get_me=lambda: demo_identity())
    at = on(at, "experiments")
    rest = top_level(at)
    assert len(rest) == 1
    assert rest[0].type == "caption" and rest[0].value == screen.EXPERIMENTS_ADMIN_ONLY_NOTE


# ---- the daily limit: Run attack disabled at runs_left == 0, and after a 429 ----


def test_run_attack_is_disabled_and_captioned_when_no_runs_are_left(monkeypatch):  # FR-036
    at = demo_app(monkeypatch, get_me=lambda: demo_identity(runs_today=10, runs_left=0))
    button = at.button(key="run_button")
    assert button.disabled is True
    captions = [c.value for c in at.main.get("caption")]
    assert screen.DEMO_LIMIT_CAPTION in captions


def test_a_429_from_run_attack_shows_the_message_and_disables_the_button_next(monkeypatch):  # FR-036
    state = {"attempted": False}

    def get_me():
        return demo_identity(runs_today=9 if not state["attempted"] else 10,
                             runs_left=1 if not state["attempted"] else 0)

    def run_attack(payload):
        state["attempted"] = True
        raise api_client.ApiError(429, {"error": {"code": "demo_limit_reached", "field": None,
                                                  "message": "The demo's daily run limit is reached. "
                                                            "It resets at 00:00 UTC."}})

    at = demo_app(monkeypatch, get_me=get_me, run_attack=run_attack)
    assert at.button(key="run_button").disabled is False
    at = at.button(key="run_button").click().run()
    assert any("00:00 UTC" in e.value for e in at.error)
    assert at.button(key="run_button").disabled is True


# ---- the demo switched off mid-session: the no-access page, no banner, no dataframe ----


def test_the_demo_switched_off_mid_session_shows_the_no_access_page(monkeypatch):  # FR-019
    calls = {"n": 0}

    def get_me():
        calls["n"] += 1
        if calls["n"] == 1:
            return demo_identity()
        raise no_access_error()

    at = demo_app(monkeypatch, get_me=get_me)
    assert at.main.get("warning")   # the demo banner, on the first (allowed) render
    at = at.run()   # a later run: the switch is read on get_me, not cached (FR-019)
    assert leaf_types(at.main) == ["Markdown", "Warning", "Button"]   # the no-access page only
    assert not any(w.value == screen.DEMO_BANNER for w in at.main.get("warning"))
    assert at.dataframe == []
    assert at.button(key="logout_button")


# ---- Log out: the demo session clears, the login card renders ----


def test_log_out_clears_the_demo_session_and_shows_the_login_card(monkeypatch):  # FR-018
    calls = []
    monkeypatch.setattr("streamlit.logout", lambda: calls.append(1))
    at = demo_app(monkeypatch, get_me=lambda: demo_identity())
    at = at.sidebar.button(key="logout_button").click().run()
    assert calls == []   # a demo session clears state directly; it never calls the provider's st.logout()
    assert not at.session_state.get("demo_session")
    assert at.button(key="sign_in_button")


# ---- KESTREL_DEMO_ENABLED unset: no demo_button ----


def test_with_the_demo_disabled_there_is_no_demo_button(monkeypatch):  # FR-031
    monkeypatch.setenv("KESTREL_MODE", "hosted")
    monkeypatch.delenv("KESTREL_DEMO_ENABLED", raising=False)
    at = AppTest.from_file(APP, default_timeout=10).run()
    assert at.button(key="sign_in_button")
    assert not key_present(at.button, "demo_button")


# ---- clicking "Try the demo" with no console KESTREL_DEMO_EMAIL: refused, never a blank-identity session ----


def test_demo_button_with_no_console_demo_email_shows_the_configuration_error(monkeypatch):  # review finding 9
    monkeypatch.setenv("KESTREL_MODE", "hosted")
    monkeypatch.setenv("KESTREL_DEMO_ENABLED", "on")
    monkeypatch.delenv("KESTREL_DEMO_EMAIL", raising=False)

    def raise_if_called():
        raise AssertionError("get_me must not be called: no session should ever be started")

    monkeypatch.setattr(api_client, "get_me", raise_if_called)
    at = AppTest.from_file(APP, default_timeout=10).run()
    at = at.button(key="demo_button").click().run()
    assert not at.session_state.get("demo_session")
    assert "user_email" not in at.session_state
    assert at.button(key="sign_in_button")   # still the login card, not a new session
    assert any(e.value == screen.LOGIN_CONFIG_ERROR for e in at.error)

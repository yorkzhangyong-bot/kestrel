"""Role mirroring across the console (feature 017, US3): the hosted admin's Owner column and note on Targets,
every role's Experiments gate, and the three label shapes `target_label` computes - the admin's extended label,
the plain `name · url` everyone else keeps, and local mode untouched even though its one role is "admin" too
(017/FR-028, FR-029, FR-030, FR-043)."""
from __future__ import annotations

from pathlib import Path

from streamlit.testing.v1 import AppTest

import api_client
import screen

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
ALICE, BOB = "alice@example.test", "bob@example.test"
# Two targets sharing a name and a URL, different owners (review finding 8): only the owner email can tell their
# admin labels apart.
TARGET_A = {"id": 1, "name": "Shop bot", "url": "http://agent.test/chat", "method": "POST",
           "permission_confirmed_at": "2026-12-02T10:00:00Z", "terms_version": "2", "description": None,
           "needs_attention": False, "owner_email": ALICE}
TARGET_B = {"id": 2, "name": "Shop bot", "url": "http://agent.test/chat", "method": "POST",
           "permission_confirmed_at": "2026-12-02T10:00:00Z", "terms_version": "2", "description": None,
           "needs_attention": False, "owner_email": BOB}
TARGET_UNOWNED = {"id": 3, "name": "Unowned", "url": "http://other.test/chat", "method": "POST",
                  "permission_confirmed_at": "2026-12-02T10:00:00Z", "terms_version": "2", "description": None,
                  "needs_attention": False, "owner_email": None}
TARGETS = [TARGET_A, TARGET_B, TARGET_UNOWNED]
DETAILS = {t["id"]: {**t, "body_template": '{"message": "{{prompt}}"}', "response_path": "$.reply", "headers": [],
                     "canaries": []}
          for t in TARGETS}


def admin_identity(*, mode: str = "hosted") -> dict:
    return {"mode": mode, "email": "admin@example.test", "role": "admin", "can_manage_targets": True,
           "can_test_connections": True, "can_run_experiments": True, "demo": None}


def user_identity() -> dict:
    return {"mode": "hosted", "email": ALICE, "role": "user", "can_manage_targets": True,
           "can_test_connections": True, "can_run_experiments": False, "demo": None}


def demo_identity() -> dict:
    return {"mode": "hosted", "email": "demo@example.test", "role": "demo", "can_manage_targets": False,
           "can_test_connections": False, "can_run_experiments": False,
           "demo": {"target_id": TARGET_A["id"], "max_runs_per_day": 10, "runs_today": 0, "runs_left": 10}}


def ordered_main(at: AppTest) -> list:
    return [at.main.children[index] for index in sorted(at.main.children)]


def top_level(at: AppTest) -> list:
    return [node for node in ordered_main(at) if node.type not in ("markdown", "warning", "error")]


def walk(node):
    """Every descendant below `node` (never `node` itself), depth first - an element has no `children`."""
    for child in getattr(node, "children", {}).values():
        yield child
        yield from walk(child)


STRUCTURAL = {"Block", "Column", "SpecialBlock"}


def leaves(root) -> list:
    """Every rendered element below `root`, in render order, with the columns/containers wrapping them (the
    Targets page's two-column layout) filtered out - what "directly above" means once nesting is set aside."""
    return [node for node in walk(root) if type(node).__name__ not in STRUCTURAL]


def base_app(monkeypatch, signed_in, *, get_me, mode: str = "hosted",
            email: str = "whoever@example.test") -> AppTest:
    monkeypatch.setenv("KESTREL_MODE", mode)
    monkeypatch.setattr(api_client, "get_config", lambda: {**CONFIG, "mode": mode})
    monkeypatch.setattr(api_client, "get_me", get_me)
    monkeypatch.setattr(api_client, "list_targets", lambda: TARGETS)
    monkeypatch.setattr(api_client, "get_target", lambda target_id: DETAILS[target_id])
    monkeypatch.setattr(api_client, "attack_families", lambda: {"library_version": "1.0.0", "families": FAMILIES})
    monkeypatch.setattr(api_client, "attack_prompts", lambda family: {"prompts": []})
    monkeypatch.setattr(api_client, "list_runs", lambda target_id: [])
    if mode == "hosted":
        signed_in({"is_logged_in": True, "email": email, "email_verified": True})
    return AppTest.from_file(APP, default_timeout=10).run()


def on(at: AppTest, page: str) -> AppTest:
    return at.switch_page(f"views/{page}.py").run()


# ---- the admin's Owner column and note on Targets (FR-029) ----


def test_the_admin_targets_page_shows_the_owner_column_and_the_note_above_it(monkeypatch, signed_in):
    at = base_app(monkeypatch, signed_in, get_me=admin_identity)
    at = on(at, "targets")
    elements = leaves(at.main)
    dataframe_index = next(i for i, e in enumerate(elements) if e.type == "dataframe")
    assert elements[dataframe_index - 1].type == "caption"
    assert elements[dataframe_index - 1].value == screen.ADMIN_TARGETS_NOTE
    frame = at.dataframe[0].value
    assert list(frame.columns) == ["Name", "URL", "Method", "Permission confirmed", "Terms version", "Owner"]
    assert frame["Owner"].tolist() == [ALICE, BOB, "—"]


def test_the_hosted_user_and_the_demo_targets_page_show_no_owner_column_or_note(monkeypatch, signed_in):
    for get_me in (user_identity, demo_identity):
        at = base_app(monkeypatch, signed_in, get_me=get_me)
        at = on(at, "targets")
        assert not any(c.value == screen.ADMIN_TARGETS_NOTE for c in at.main.get("caption"))
        if at.dataframe:   # the demo's own page always has one; the user's only once a target exists
            assert "Owner" not in at.dataframe[0].value.columns


def test_local_mode_shows_exactly_todays_five_columns_and_no_note(monkeypatch, signed_in):
    at = base_app(monkeypatch, signed_in, get_me=lambda: admin_identity(mode="local"), mode="local")
    at = on(at, "targets")
    assert not any(c.value == screen.ADMIN_TARGETS_NOTE for c in at.main.get("caption"))
    frame = at.dataframe[0].value
    assert list(frame.columns) == ["Name", "URL", "Method", "Permission confirmed", "Terms version"]


# ---- the Experiments gate: a note only for a non-admin, the admin's today's page (FR-030) ----


def test_the_hosted_users_experiments_page_is_only_the_note(monkeypatch, signed_in):
    at = base_app(monkeypatch, signed_in, get_me=user_identity)
    at = on(at, "experiments")
    rest = top_level(at)
    assert len(rest) == 1 and rest[0].type == "caption" and rest[0].value == screen.EXPERIMENTS_ADMIN_ONLY_NOTE
    assert at.main.get("button") == []
    assert at.main.get("selectbox") == []
    assert at.main.get("text_input") == []


def test_the_hosted_admins_experiments_page_has_the_start_button(monkeypatch, signed_in):
    at = base_app(monkeypatch, signed_in, get_me=admin_identity)
    at = on(at, "experiments")
    assert any(getattr(b, "key", None) == "exp_start" for b in at.main.get("button"))


# ---- labels: the admin's extended shape on both widgets, the plain shape everywhere else (FR-043) ----


def test_the_admins_picker_and_experiments_labels_are_the_extended_shape_and_differ(monkeypatch, signed_in):
    at = base_app(monkeypatch, signed_in, get_me=admin_identity)
    expected = ["Shop bot · http://agent.test/chat · alice@example.test",
               "Shop bot · http://agent.test/chat · bob@example.test",
               "Unowned · http://other.test/chat · no owner"]
    picker = at.selectbox(key="target_select")
    assert picker.options[1:] == expected   # options[0] is "New target"
    assert len(set(expected)) == 3   # the two "Shop bot" targets read apart by owner email alone

    at = on(at, "experiments")
    exp = at.selectbox(key="exp_target")
    assert exp.options == expected

    for target_id, label in zip((t["id"] for t in TARGETS), expected):
        at = at.selectbox(key="target_select").select(target_id).run()
        assert at.session_state["loaded_target"]["id"] == target_id
        at = on(at, "experiments")
        at = at.selectbox(key="exp_target").select(target_id).run()
        assert at.session_state["exp_target"] == target_id


def test_the_hosted_user_and_the_demo_pickers_use_the_plain_label(monkeypatch, signed_in):
    for get_me in (user_identity, demo_identity):
        at = base_app(monkeypatch, signed_in, get_me=get_me)
        picker = at.selectbox(key="target_select")
        plain = [f"{t['name']} · {t['url']}" for t in TARGETS]
        for option in picker.options:
            assert option == "New target" or option in plain


def test_local_mode_uses_the_plain_picker_label_and_todays_experiments_name(monkeypatch, signed_in):
    at = base_app(monkeypatch, signed_in, get_me=lambda: admin_identity(mode="local"), mode="local")
    picker = at.selectbox(key="target_select")
    assert picker.options == ["New target", *(f"{t['name']} · {t['url']}" for t in TARGETS)]
    at = on(at, "experiments")
    assert at.selectbox(key="exp_target").options == [t["name"] for t in TARGETS]


def test_no_label_changes_between_two_runs_for_the_same_role(monkeypatch, signed_in):
    at = base_app(monkeypatch, signed_in, get_me=admin_identity)
    before = at.selectbox(key="target_select").options
    at = at.run()
    after = at.selectbox(key="target_select").options
    assert before == after


# ---- the sidebar identity for every role (FR-017) ----


def test_the_sidebar_shows_the_email_and_logout_for_every_role(monkeypatch, signed_in):
    for get_me in (admin_identity, user_identity, demo_identity):
        email = get_me()["email"]
        at = base_app(monkeypatch, signed_in, get_me=get_me, email=email)
        assert any(t.value == email for t in at.sidebar.get("text"))
        assert at.sidebar.button(key="logout_button")

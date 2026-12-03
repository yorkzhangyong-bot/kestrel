"""Identity settings (017): the allow-list, the admin list, the demo's four settings, normalise_email and
Settings.role_for (017/FR-006, 017/FR-007, 017/FR-031)."""
import pytest

from kestrel.settings import SettingsError, load_settings, normalise_email

FEATURE = "017"


def test_normalise_email_strips_and_lower_cases():
    assert normalise_email("  Alice@Example.TEST  ") == "alice@example.test"


def test_allowed_emails_are_parsed_trimmed_lower_cased_with_empties_dropped():  # FR-006
    settings = load_settings({"KESTREL_ALLOWED_EMAILS": " Alice@Example.TEST ,, bob@example.test "})
    assert settings.allowed_emails == frozenset({"alice@example.test", "bob@example.test"})


def test_admin_emails_keep_their_order():  # FR-006
    settings = load_settings({"KESTREL_ADMIN_EMAILS": " Carol@Example.TEST , admin@example.test "})
    assert settings.admin_emails == ("carol@example.test", "admin@example.test")
    assert settings.admin_emails[0] == "carol@example.test"


@pytest.mark.parametrize("variable", ["KESTREL_ALLOWED_EMAILS", "KESTREL_ADMIN_EMAILS"])
def test_an_entry_without_an_at_sign_refuses_to_start(variable):  # FR-006
    with pytest.raises(SettingsError, match=variable):
        load_settings({variable: "not-an-email"})


# ---- the '*' wildcard (FR-006, issue #73): KESTREL_ALLOWED_EMAILS only, never KESTREL_ADMIN_EMAILS ----


def test_allowed_emails_wildcard_parses_without_an_at_sign():
    settings = load_settings({"KESTREL_ALLOWED_EMAILS": "*"})
    assert settings.allowed_emails == frozenset({"*"})


def test_allowed_emails_wildcard_mixed_with_other_entries_still_parses():
    settings = load_settings({"KESTREL_ALLOWED_EMAILS": "*, alice@example.test"})
    assert settings.allowed_emails == frozenset({"*", "alice@example.test"})


@pytest.mark.parametrize("value", ["*", "*,admin@example.test", "admin@example.test,*"])
def test_a_wildcard_in_admin_emails_refuses_to_start(value):
    with pytest.raises(SettingsError, match="KESTREL_ADMIN_EMAILS"):
        load_settings({"KESTREL_ADMIN_EMAILS": value})


def test_the_identity_defaults_are_empty_and_the_demo_is_off_with_a_default_limit_of_10():  # FR-006, FR-031
    settings = load_settings({})
    assert settings.allowed_emails == frozenset()
    assert settings.admin_emails == ()
    assert settings.demo_enabled is False
    assert settings.demo_email is None
    assert settings.demo_target_id is None
    assert settings.demo_max_runs == 10


@pytest.mark.parametrize("value", ["ON", "Off", "1", "true", ""])
def test_demo_enabled_accepts_only_on_or_off(value):  # FR-031
    if value == "":
        assert load_settings({"KESTREL_DEMO_ENABLED": value}).demo_enabled is False
        return
    with pytest.raises(SettingsError, match="KESTREL_DEMO_ENABLED"):
        load_settings({"KESTREL_DEMO_ENABLED": value})


def test_demo_on_without_a_demo_email_refuses_to_start():  # FR-031, FR-007
    with pytest.raises(SettingsError, match="KESTREL_DEMO_EMAIL"):
        load_settings({"KESTREL_DEMO_ENABLED": "on"})


def test_the_demo_email_on_the_admin_list_refuses_to_start():  # FR-007
    with pytest.raises(SettingsError, match="KESTREL_DEMO_EMAIL"):
        load_settings({"KESTREL_DEMO_ENABLED": "on", "KESTREL_DEMO_EMAIL": "demo@example.test",
                       "KESTREL_ADMIN_EMAILS": "demo@example.test"})


@pytest.mark.parametrize("value", ["0", "x", "-3"])
def test_an_invalid_demo_target_id_refuses_to_start(value):  # FR-031
    with pytest.raises(SettingsError, match="KESTREL_DEMO_TARGET_ID"):
        load_settings({"KESTREL_DEMO_TARGET_ID": value})


def test_a_valid_demo_target_id_parses_to_an_int():  # FR-031
    assert load_settings({"KESTREL_DEMO_TARGET_ID": "7"}).demo_target_id == 7


def test_demo_max_runs_must_be_a_positive_whole_number():  # FR-031
    with pytest.raises(SettingsError, match="KESTREL_DEMO_MAX_RUNS"):
        load_settings({"KESTREL_DEMO_MAX_RUNS": "0"})
    assert load_settings({"KESTREL_DEMO_MAX_RUNS": "3"}).demo_max_runs == 3


@pytest.mark.parametrize("mode", ["local", "hosted"])
@pytest.mark.parametrize("env", [
    {"KESTREL_ALLOWED_EMAILS": "nope"},
    {"KESTREL_ADMIN_EMAILS": "nope"},
    {"KESTREL_ADMIN_EMAILS": "*"},
    {"KESTREL_DEMO_ENABLED": "sure"},
    {"KESTREL_DEMO_ENABLED": "on"},
    {"KESTREL_DEMO_ENABLED": "on", "KESTREL_DEMO_EMAIL": "demo@example.test", "KESTREL_ADMIN_EMAILS": "demo@example.test"},
    {"KESTREL_DEMO_TARGET_ID": "x"},
    {"KESTREL_DEMO_MAX_RUNS": "0"},
])
def test_every_refusal_fires_in_both_modes(mode, env):  # FR-031: validated in both modes, a typo caught early
    with pytest.raises(SettingsError):
        load_settings({**env, "KESTREL_MODE": mode})


# ---- Settings.role_for (017/FR-006, FR-007, FR-031) ----


def _settings(**env):
    return load_settings(env)


def test_role_for_an_admin_is_admin_even_off_the_allow_list():
    settings = _settings(KESTREL_ADMIN_EMAILS="admin@example.test")
    assert settings.role_for("admin@example.test") == "admin"


def test_role_for_the_demo_email_is_demo_while_the_demo_is_on_even_when_also_allow_listed():
    settings = _settings(KESTREL_DEMO_ENABLED="on", KESTREL_DEMO_EMAIL="demo@example.test",
                         KESTREL_ALLOWED_EMAILS="demo@example.test")
    assert settings.role_for("demo@example.test") == "demo"


def test_role_for_an_allow_listed_email_is_user():
    settings = _settings(KESTREL_ALLOWED_EMAILS="alice@example.test")
    assert settings.role_for("alice@example.test") == "user"


def test_role_for_an_unknown_email_is_none():
    settings = _settings(KESTREL_ALLOWED_EMAILS="alice@example.test")
    assert settings.role_for("mallory@example.test") is None


def test_role_for_the_demo_email_is_none_while_the_demo_is_off_even_on_the_allow_list():  # review, finding 4
    # The demo email is configured (KESTREL_DEMO_EMAIL set) but the demo switch itself is off: this identity is
    # never allowed, whatever the allow-list says (FR-007) - not demoted to a plain "user".
    settings = _settings(KESTREL_DEMO_EMAIL="demo@example.test", KESTREL_ALLOWED_EMAILS="demo@example.test")
    assert settings.role_for("demo@example.test") is None


def test_role_for_any_email_is_user_when_the_allow_list_is_a_wildcard():  # FR-006, issue #73
    settings = _settings(KESTREL_ALLOWED_EMAILS="*")
    assert settings.role_for("anyone@example.test") == "user"
    assert settings.role_for("literally.anyone@elsewhere.test") == "user"


def test_role_for_an_admin_wins_over_a_wildcard_allow_list():  # FR-006, issue #73
    settings = _settings(KESTREL_ADMIN_EMAILS="admin@example.test", KESTREL_ALLOWED_EMAILS="*")
    assert settings.role_for("admin@example.test") == "admin"


def test_role_for_the_demo_email_off_still_beats_a_wildcard_allow_list():  # FR-006, FR-007, issue #73
    settings = _settings(KESTREL_DEMO_EMAIL="demo@example.test", KESTREL_ALLOWED_EMAILS="*")
    assert settings.role_for("demo@example.test") is None

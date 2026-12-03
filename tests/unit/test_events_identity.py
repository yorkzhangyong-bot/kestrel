"""The six catalogue entries feature 017 adds (contracts/log-records-delta.md, FR-040, FR-041)."""
from kestrel import events

FEATURE = "017"


def test_the_catalogue_carries_the_six_new_entries_with_their_exact_fields():
    assert events.CATALOGUE["auth.refused"] == ("reason_kind",)
    assert events.CATALOGUE["auth.nobody_allowed"] == ()
    assert events.CATALOGUE["demo.target_assigned"] == ("target_id",)
    assert events.CATALOGUE["demo.target_refused"] == ("target_id",)
    assert events.CATALOGUE["demo.target_missing"] == ("target_id",)
    assert events.CATALOGUE["owner.name_collision"] == ("target_id", "existing_target_id")


def test_the_catalogue_carries_the_wildcard_allow_list_warning():  # FR-006, issue #73
    assert events.CATALOGUE["auth.wildcard_allowed"] == ()


def test_auth_refused_renders_one_unscoped_line_with_no_run_id(json_log):
    events.emit("auth.refused", reason_kind="not_owner", scoped=False)
    lines = json_log.of("auth.refused")
    assert len(lines) == 1
    assert lines[0]["reason_kind"] == "not_owner"
    assert "run_id" not in lines[0]


def test_an_email_field_is_dropped_with_an_unknown_field_warning(json_log):
    events.emit("auth.refused", reason_kind="not_owner", email="alice@example.test", scoped=False)
    line = json_log.of("auth.refused")[0]
    assert "email" not in line
    unknown = json_log.of("log.unknown_field")
    assert any(entry["field"] == "email" and entry["for_event"] == "auth.refused" for entry in unknown)


def test_replay_batch_end_s_field_list_is_unchanged():
    assert events.CATALOGUE["replay.batch.end"] == (
        "target_id", "fixed_count", "still_vulnerable_count", "inconclusive_count", "duration_ms", "complete",
        "stop_reason", "error")

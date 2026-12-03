"""Owners on targets, the demo guard, adoption and the demo's daily claim-time count (feature 017, FR-020, FR-023,
FR-033, FR-036)."""
import sqlite3

import pytest
from cryptography.fernet import Fernet

from kestrel.secrets import Vault
from kestrel.store import DemoLimitReached, NameTaken, RunInProgress, TargetStore

FEATURE = "017"


@pytest.fixture
def vault() -> Vault:
    return Vault(Fernet.generate_key())


def _target(store, *, name="Shop bot", url="http://t/chat", owner_email=None):
    return store.create_target(name=name, url=url, method="POST", headers=[], body_template="{}",
                               response_path="$.reply", terms_version="10", owner_email=owner_email)


def test_create_target_stores_the_owner_and_defaults_to_none(tmp_path, vault):
    store = TargetStore(tmp_path / "data" / "kestrel.db", vault)
    owned = _target(store, owner_email="alice@example.test")
    unowned = _target(store, name="Other", owner_email=None)
    assert owned.owner_email == "alice@example.test"
    assert unowned.owner_email is None


def test_update_target_keeps_the_owner_whoever_updates_it(tmp_path, vault):
    store = TargetStore(tmp_path / "data" / "kestrel.db", vault)
    target = _target(store, owner_email="alice@example.test")
    updated = store.update_target(target.id, name="Shop bot v2", url="http://t2/chat", method="POST", headers=[],
                                  body_template="{}", response_path="$.reply", terms_version="10")
    assert updated.owner_email == "alice@example.test"


# ---- assign_demo_target (FR-033) ----


def test_assign_demo_target_assigns_an_unowned_an_admin_owned_and_an_already_demo_owned_target(tmp_path, vault):
    store = TargetStore(tmp_path / "data" / "kestrel.db", vault)
    unowned = _target(store, name="Unowned")
    admin_owned = _target(store, name="Admin owned", owner_email="admin@example.test")
    demo_owned = _target(store, name="Demo owned", owner_email="demo@example.test")

    for target in (unowned, admin_owned, demo_owned):
        result = store.assign_demo_target(target.id, "demo@example.test", admins=("admin@example.test",))
        assert result.outcome == "assigned" and result.existing_target_id is None
        assert store.get_target(target.id).owner_email == "demo@example.test"

    # Idempotent: assigning again changes nothing further and still reports "assigned".
    again = store.assign_demo_target(unowned.id, "demo@example.test", admins=("admin@example.test",))
    assert again.outcome == "assigned"


def test_assign_demo_target_refuses_a_target_owned_by_someone_else(tmp_path, vault):
    store = TargetStore(tmp_path / "data" / "kestrel.db", vault)
    alice_owned = _target(store, owner_email="alice@example.test")
    result = store.assign_demo_target(alice_owned.id, "demo@example.test", admins=("admin@example.test",))
    assert result.outcome == "refused" and result.existing_target_id is None
    assert store.get_target(alice_owned.id).owner_email == "alice@example.test"


def test_assign_demo_target_reports_missing_for_an_unknown_id(tmp_path, vault):
    store = TargetStore(tmp_path / "data" / "kestrel.db", vault)
    result = store.assign_demo_target(999, "demo@example.test")
    assert result.outcome == "missing" and result.existing_target_id is None


def test_assign_demo_target_reports_a_collision_and_leaves_the_owner_unchanged(tmp_path, vault):
    store = TargetStore(tmp_path / "data" / "kestrel.db", vault)
    demos_shop_bot = _target(store, name="Shop bot", owner_email="demo@example.test")
    collider = _target(store, name="Shop Bot", url="http://other/chat")   # same name_key, unowned
    result = store.assign_demo_target(collider.id, "demo@example.test", admins=())
    assert result.outcome == "collision" and result.existing_target_id == demos_shop_bot.id
    assert store.get_target(collider.id).owner_email is None


# ---- adopt_unowned (FR-020, review finding 17c) ----


def test_adopt_unowned_adopts_every_unowned_target_and_leaves_owned_ones_alone(tmp_path, vault):
    store = TargetStore(tmp_path / "data" / "kestrel.db", vault)
    unowned_1 = _target(store, name="A")
    unowned_2 = _target(store, name="B")
    already_owned = _target(store, name="C", owner_email="bob@example.test")

    result = store.adopt_unowned("alice@example.test")

    assert result.adopted == 2
    assert result.skipped == []
    assert store.get_target(unowned_1.id).owner_email == "alice@example.test"
    assert store.get_target(unowned_2.id).owner_email == "alice@example.test"
    assert store.get_target(already_owned.id).owner_email == "bob@example.test"


def test_adopt_unowned_skips_a_name_collision_and_is_idempotent(tmp_path, vault):
    store = TargetStore(tmp_path / "data" / "kestrel.db", vault)
    alices_shop_bot = _target(store, name="Shop bot", owner_email="alice@example.test")
    unowned_duplicate = _target(store, name="Shop Bot", url="http://other/chat")

    result = store.adopt_unowned("alice@example.test")
    assert result.adopted == 0
    assert result.skipped == [(unowned_duplicate.id, alices_shop_bot.id)]
    assert store.get_target(unowned_duplicate.id).owner_email is None

    again = store.adopt_unowned("alice@example.test")
    assert again.adopted == 0 and again.skipped == [(unowned_duplicate.id, alices_shop_bot.id)]


# ---- claim_run's demo count (FR-036, review findings 2, 14) ----


def _claim(store, target_id, **kwargs):
    return store.claim_run(target_id, prompt_id="p", prompt_title="t", prompt_text="x",
                           family="system_prompt_leak", owasp_category="LLM07: System Prompt Leakage",
                           attacker_source="library:1.0.0", **kwargs)


def test_claim_run_increments_the_demo_count_in_the_same_claim(tmp_path, vault):
    store = TargetStore(tmp_path / "data" / "kestrel.db", vault)
    target = _target(store, owner_email="demo@example.test")
    assert store.demo_runs_today("2026-12-02") == 0
    _claim(store, target.id, demo_day="2026-12-02", demo_max=10)
    assert store.demo_runs_today("2026-12-02") == 1


def test_two_targets_owned_by_the_demo_a_limit_of_one_the_second_claim_raises_and_writes_no_run_row(tmp_path, vault):
    store = TargetStore(tmp_path / "data" / "kestrel.db", vault)
    first = _target(store, name="A", owner_email="demo@example.test")
    second = _target(store, name="B", owner_email="demo@example.test")
    _claim(store, first.id, demo_day="2026-12-02", demo_max=1)
    assert store.demo_runs_today("2026-12-02") == 1
    with pytest.raises(DemoLimitReached):
        _claim(store, second.id, demo_day="2026-12-02", demo_max=1)
    assert store.demo_runs_today("2026-12-02") == 1   # unchanged
    assert store.list_runs(second.id) == []   # no run row was written


def test_a_refused_claim_never_counts(tmp_path, vault):
    store = TargetStore(tmp_path / "data" / "kestrel.db", vault)
    target = _target(store, owner_email="demo@example.test")
    _claim(store, target.id, demo_day="2026-12-02", demo_max=10)   # claims the one in-progress slot
    with pytest.raises(RunInProgress):
        _claim(store, target.id, demo_day="2026-12-02", demo_max=10)
    assert store.demo_runs_today("2026-12-02") == 1   # the refused second claim never counted


def test_claim_run_without_the_pair_never_touches_the_counter(tmp_path, vault):
    store = TargetStore(tmp_path / "data" / "kestrel.db", vault)
    target = _target(store, owner_email="alice@example.test")
    _claim(store, target.id)
    assert store.demo_runs_today("2026-12-02") == 0


# ---- unique_names_everywhere (local mode, research D29) ----


def test_unique_names_everywhere_refuses_a_duplicate_name_of_any_owner_before_any_write(tmp_path, vault):
    store = TargetStore(tmp_path / "data" / "kestrel.db", vault, unique_names_everywhere=True)
    _target(store, name="Shop bot", owner_email="alice@example.test")
    with pytest.raises(NameTaken):
        _target(store, name="shop bot", owner_email="bob@example.test")
    with pytest.raises(NameTaken):
        _target(store, name="shop bot", owner_email=None)
    # No partial write: only the one original target exists.
    db = sqlite3.connect(tmp_path / "data" / "kestrel.db")
    assert db.execute("SELECT COUNT(*) FROM targets").fetchone()[0] == 1


def test_without_unique_names_everywhere_the_per_owner_rule_applies(tmp_path, vault):
    store = TargetStore(tmp_path / "data" / "kestrel.db", vault, unique_names_everywhere=False)
    _target(store, name="Shop bot", owner_email="alice@example.test")
    bobs = _target(store, name="shop bot", owner_email="bob@example.test")   # different owner: allowed
    assert bobs.name == "shop bot"
    with pytest.raises(NameTaken):
        _target(store, name="SHOP BOT", owner_email="alice@example.test")   # same owner's duplicate: refused

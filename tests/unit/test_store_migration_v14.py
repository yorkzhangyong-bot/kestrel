"""Schema version 13 -> 14 (review finding 7) is additive: two nullable `runs` columns, `attacker_temperature` and
`model_timeout_s`, and no rebuild. Unlike the earlier per-version tests, which build the old database from a frozen
DDL snapshot, this one makes a version-13 database from a current store by dropping the two columns (SQLite's ALTER
TABLE DROP COLUMN, 3.35+): v13 and v14 differ in exactly those two columns, so the result is a v13 database.
"""
import sqlite3

from cryptography.fernet import Fernet

from kestrel.secrets import Vault
from kestrel.store import SCHEMA_VERSION, TargetStore

FEATURE = "003"
# FR-015: a run records its attacker configuration; schema 14 adds the temperature and the model timeout to it.


def _v13_database(path) -> None:
    """A version-13 database with one target and one finished run."""
    store = TargetStore(path, Vault(Fernet.generate_key().decode()))
    target = store.create_target(name="A", url="http://t/chat", method="POST", headers=[], body_template="{}",
                                 response_path="$.reply", terms_version="1")
    run_id = store.claim_run(target.id, prompt_id="p", prompt_title="t", prompt_text="<seed>",
                             family="system_prompt_leak", owasp_category="LLM07", attacker_source="library:1")
    store.finish_run(run_id, verdict="failed")
    db = sqlite3.connect(path)
    db.execute("ALTER TABLE runs DROP COLUMN attacker_temperature")
    db.execute("ALTER TABLE runs DROP COLUMN model_timeout_s")
    db.execute("UPDATE meta SET value = '13' WHERE key = 'schema_version'")
    db.commit()
    db.close()


def _columns(path) -> set[str]:
    db = sqlite3.connect(path)
    try:
        return {row[1] for row in db.execute("PRAGMA table_info(runs)")}
    finally:
        db.close()


def test_a_version_13_database_gains_the_two_nullable_columns(tmp_path):
    path = tmp_path / "kestrel.db"
    _v13_database(path)
    assert not {"attacker_temperature", "model_timeout_s"} & _columns(path)

    store = TargetStore(path, Vault(Fernet.generate_key().decode()))
    assert {"attacker_temperature", "model_timeout_s"} <= _columns(path)
    [old] = store.list_runs(1)
    assert old.verdict == "failed" and old.attacker_temperature is None and old.model_timeout_s is None
    with store.connect() as db:
        assert db.execute("SELECT value FROM meta WHERE key = 'schema_version'").fetchone()[0] == SCHEMA_VERSION


def test_a_new_claim_records_both_values(tmp_path):
    path = tmp_path / "kestrel.db"
    _v13_database(path)
    store = TargetStore(path, Vault(Fernet.generate_key().decode()))
    run_id = store.claim_run(1, prompt_id="p", prompt_title="t", prompt_text="<seed>", family="system_prompt_leak",
                             owasp_category="LLM07", attacker_source="library:1", mode="adaptive",
                             attacker_model="a/m", attacker_temperature=0.4, model_timeout_s=37.0)
    run = store.get_run(run_id)
    assert (run.attacker_temperature, run.model_timeout_s) == (0.4, 37.0)


def test_the_current_schema_version_is_14():
    assert SCHEMA_VERSION == "14"



def test_opening_a_version_14_database_again_changes_nothing(tmp_path):
    path = tmp_path / "kestrel.db"
    _v13_database(path)
    vault = Vault(Fernet.generate_key().decode())
    TargetStore(path, vault)
    before = _columns(path)
    store = TargetStore(path, vault)   # already at 14: the migration is a no-op
    assert _columns(path) == before
    with store.connect() as db:
        assert db.execute("SELECT value FROM meta WHERE key = 'schema_version'").fetchone()[0] == SCHEMA_VERSION

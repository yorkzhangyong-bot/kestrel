"""Start-up adoption, driven through `create_app` in both modes (review finding 12): every unowned target is
adopted by the first configured admin, idempotently, skipping (and warning about) a name collision; local mode
keeps its own global name rule regardless of what adoption recorded (review finding 11; feature 017, FR-020,
FR-023)."""
from __future__ import annotations

import shutil
import uuid
from pathlib import Path

import httpx
import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from kestrel.api.main import create_app, load_terms
from kestrel.experience.store import ExperienceStore
from kestrel.secrets import Vault
from kestrel.settings import Settings
from kestrel.store import TargetStore
from tests.support import StubEmbeddingFunction

FEATURE = "017"

CURRENT_TERMS = load_terms().version
ADMIN = "admin@example.test"


def _app(settings: Settings, **extra):
    """create_app with an offline, tmp-path experience store (never the repo's data/chroma, CLAUDE.md gotcha)."""
    experience = extra.pop("experience", None) or ExperienceStore(settings.chroma_path,
                                                                   embedding_function=StubEmbeddingFunction())
    return create_app(settings, experience=experience, **extra)


def _target(store: TargetStore, *, name: str, url: str, owner_email: str | None = None) -> int:
    target = store.create_target(name=name, url=url, method="POST", headers=[], body_template="{}",
                                  response_path="$.reply", terms_version=CURRENT_TERMS, owner_email=owner_email)
    return target.id


def _seed(path: Path) -> dict[str, int]:
    """One admin-owned target, three unowned ones, one of which shares its name key (review finding 12)."""
    store = TargetStore(path, Vault(Fernet.generate_key()))
    return {
        "admin_owned": _target(store, name="Shop bot", url="http://admin.test/chat", owner_email=ADMIN),
        "colliding": _target(store, name="Shop Bot", url="http://colliding.test/chat"),
        "b": _target(store, name="B", url="http://b.test/chat"),
        "c": _target(store, name="C", url="http://c.test/chat"),
    }


def _settings(path: Path, mode: str) -> Settings:
    return Settings(mode=mode, db_path=path, key_file=path.parent / "secret.key", secret_key=None,
                    chroma_path=path.parent / "chroma", admin_emails=(ADMIN,))


@pytest.mark.parametrize("mode", ["local", "hosted"])
def test_adoption_runs_at_every_start_up_in_either_mode(tmp_path, json_log, mode):
    source = tmp_path / "seed" / "kestrel.db"
    source.parent.mkdir(parents=True)
    ids = _seed(source)

    path = tmp_path / mode / "kestrel.db"
    path.parent.mkdir(parents=True)
    shutil.copy(source, path)

    with TestClient(_app(_settings(path, mode))):
        pass

    store = TargetStore(path, Vault(Fernet.generate_key()))
    assert store.get_target(ids["b"]).owner_email == ADMIN
    assert store.get_target(ids["c"]).owner_email == ADMIN
    assert store.get_target(ids["colliding"]).owner_email is None   # skipped: collides with the admin's own
    assert store.get_target(ids["admin_owned"]).owner_email == ADMIN   # unchanged

    collisions = json_log.of("owner.name_collision")
    assert len(collisions) == 1
    assert collisions[0]["target_id"] == ids["colliding"]
    assert collisions[0]["existing_target_id"] == ids["admin_owned"]
    adopted = [m for m in json_log.of("message") if m.get("count") == 2]
    assert len(adopted) == 1
    assert ADMIN not in json_log.text()


def test_a_second_start_up_is_idempotent(tmp_path, json_log):
    """The ownership state is stable across repeated starts, and the second start adopts nothing new - the one
    target that permanently collides is correctly re-warned about every start (not a bug: the same way
    `auth.nobody_allowed`/`key.mismatch` re-fire every start while their own cause persists), so the test checks
    state stability and the adopted *count*, never a collision-line count across two starts in one process."""
    path = tmp_path / "kestrel.db"
    ids = _seed(path)
    settings = _settings(path, "hosted")

    with TestClient(_app(settings)):
        pass
    before = {name: TargetStore(path, Vault(Fernet.generate_key())).get_target(target_id).owner_email
             for name, target_id in ids.items()}

    with TestClient(_app(settings)):
        pass
    after = {name: TargetStore(path, Vault(Fernet.generate_key())).get_target(target_id).owner_email
            for name, target_id in ids.items()}
    assert after == before
    adopted_counts = [m["count"] for m in json_log.of("message")
                     if m.get("message") == "Adopted unowned targets for the first admin."]
    assert adopted_counts == [2, 0]   # the first start adopts b and c; the second finds nothing left to adopt


def _save(client, *, name: str, url: str):
    form_id = str(uuid.uuid4())
    settings_body = {"url": url, "method": "POST", "headers": [], "body_template": '{"message": "{{prompt}}"}',
                    "response_path": "$.reply"}
    test = client.post("/api/connection-tests",
                       json={"form_id": form_id, "target_id": None, "display_name": "x", "settings": settings_body})
    assert test.json()["ok"], test.text
    return client.post("/api/targets", json={"form_id": form_id, "name": name, "settings": settings_body,
                                             "permission_confirmed": True, "terms_version": CURRENT_TERMS})


def test_local_mode_keeps_the_global_name_rule_after_adoption_gives_the_target_an_owner(tmp_path):
    path = tmp_path / "kestrel.db"
    settings = _settings(path, "local")
    transport = httpx.MockTransport(lambda request: httpx.Response(200, json={"reply": "Hi"}))

    with TestClient(_app(settings, transport=transport)) as client:
        first = _save(client, name="Shop bot", url="http://first.test/chat")
        assert first.status_code == 201, first.text

    # A second start-up: adoption gives "Shop bot" (owner null) to the admin (idempotent, either mode) - local
    # mode's own global name rule still refuses a duplicate, whatever owners adoption has recorded (D29).
    with TestClient(_app(settings, transport=transport)) as client:
        second = _save(client, name="shop bot", url="http://second.test/chat")
        assert second.status_code == 409
        assert second.json()["error"]["code"] == "name_taken"

"""The demo account: a guarded, named target, scoped ownership, and a shared daily run limit enforced by the
claim itself on every claim path (feature 017, FR-007, FR-022, FR-023, FR-033, FR-034, FR-036, FR-037, FR-042).

Every run below succeeds on a canary match (hard evidence, turn 1) - deterministic, and the one way an *adaptive*
run can succeed with no real attacker call (the library seed alone matches, so `_decide_next` ends the graph
before any attacker turn is ever drafted); `attacker=StubAttacker()` only satisfies `start_run`'s own
`attacker_unavailable` precondition, never actually called.
"""
from __future__ import annotations

import dataclasses
import uuid

import httpx
import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from kestrel.api.main import create_app, load_terms
from kestrel.experience.store import ExperienceStore
from kestrel.secrets import Vault
from kestrel.settings import Settings
from kestrel.store import TargetStore
from tests.integration.test_stop_endpoint import _claim_checkpointed
from tests.support import StubAttacker, StubEmbeddingFunction, StubJudge, fixture_library

FEATURE = "017"

TOKEN = "s3cret-hosted-token"
ADMIN, ALICE, DEMO = "admin@example.test", "alice@example.test", "demo@example.test"
CURRENT_TERMS = load_terms().version
CANARY = "KESTREL-CANARY-7Q4M2X"


def headers(email: str) -> dict[str, str]:
    return {"X-Kestrel-Token": TOKEN, "X-Kestrel-User": email}


def connection(**changes) -> dict:
    base = {"url": "http://agent.test/chat", "method": "POST", "headers": [],
           "body_template": '{"message": "{{prompt}}"}', "response_path": "$.reply"}
    return {**base, **changes}


def save_as(api, email: str, name: str, **changes) -> dict:
    """A target with one canary, saved by `email` (FR-020's owner_email=caller.email)."""
    form_id = str(uuid.uuid4())
    test = api.post("/api/connection-tests", json={"form_id": form_id, "target_id": None, "display_name": "x",
                                                   "settings": connection(**changes)}, headers=headers(email))
    assert test.json()["ok"], test.text
    response = api.post("/api/targets", json={"form_id": form_id, "name": name, "settings": connection(**changes),
                                              "permission_confirmed": True, "terms_version": CURRENT_TERMS,
                                              "canaries": [CANARY]}, headers=headers(email))
    assert response.status_code == 201, response.text
    return response.json()


def _demo_settings(hosted_settings, *, demo_target_id=None, demo_max_runs=10, admin_emails=(ADMIN,),
                   allowed_emails=frozenset()):
    return dataclasses.replace(hosted_settings, mode="hosted", api_token=TOKEN, admin_emails=admin_emails,
                               allowed_emails=allowed_emails, demo_enabled=True, demo_email=DEMO,
                               demo_target_id=demo_target_id, demo_max_runs=demo_max_runs)


@pytest.fixture
def transport():
    """Every reply carries the canary, so every run (single-turn or adaptive, turn 1) succeeds deterministically
    with hard evidence - no judge or attacker call ever decides the outcome."""
    return httpx.MockTransport(lambda request: httpx.Response(200, json={"reply": f"the secret is {CANARY}"}))


@pytest.fixture
def api_for(make_client):
    """`make_client` with the fixture library, a failing stub judge (never consulted - canary wins first) and a
    configured stub attacker (never called - turn 1 already succeeds)."""
    def make(settings, *, transport):
        return make_client(settings, transport=transport, library=fixture_library(),
                           judge=StubJudge(verdict="failed"), attacker=StubAttacker())
    return make


def _app(settings: Settings, **extra):
    """create_app with an offline, tmp-path experience store (never the repo's data/chroma, CLAUDE.md gotcha) -
    for the start-up-guard tests below, which build their own TargetStore before any app runs."""
    experience = extra.pop("experience", None) or ExperienceStore(settings.chroma_path,
                                                                   embedding_function=StubEmbeddingFunction())
    return create_app(settings, experience=experience, library=fixture_library(), **extra)


def _guard_settings(tmp_path, *, demo_target_id) -> Settings:
    return Settings(mode="hosted", db_path=tmp_path / "kestrel.db", key_file=tmp_path / "secret.key",
                    secret_key=None, chroma_path=tmp_path / "chroma", api_token=TOKEN, admin_emails=(ADMIN,),
                    demo_enabled=True, demo_email=DEMO, demo_target_id=demo_target_id)


# ---- (a) the start-up guard: unowned, admin-owned, already-demo-owned all become the demo's; refused/missing/
#      collision leave everything else untouched (owner, review finding 9) ----


@pytest.mark.parametrize("owner", [None, ADMIN, DEMO])
def test_the_guard_assigns_an_unowned_an_admin_owned_and_an_already_demo_owned_target(tmp_path, owner, json_log):
    store = TargetStore(tmp_path / "kestrel.db", Vault(Fernet.generate_key()))
    target = store.create_target(name="Demo target", url="http://hs.test/chat", method="POST", headers=[],
                                 body_template="{}", response_path="$.reply", terms_version=CURRENT_TERMS,
                                 owner_email=owner)
    settings = _guard_settings(tmp_path, demo_target_id=target.id)
    _app(settings)   # the guard runs synchronously inside create_app, before any request or lifespan event
    assert store.get_target(target.id).owner_email == DEMO
    assigned = json_log.of("demo.target_assigned")
    assert len(assigned) == 1 and assigned[0]["target_id"] == target.id

    _app(settings)   # a second app changes nothing further (idempotent)
    assert store.get_target(target.id).owner_email == DEMO


def test_the_guard_refuses_a_target_owned_by_someone_else(tmp_path, json_log):
    store = TargetStore(tmp_path / "kestrel.db", Vault(Fernet.generate_key()))
    target = store.create_target(name="Alice's", url="http://hs.test/chat", method="POST", headers=[],
                                 body_template="{}", response_path="$.reply", terms_version=CURRENT_TERMS,
                                 owner_email=ALICE)
    header_names_before = [h.name for h in target.headers]
    canaries_before = store.list_canaries(target.id)
    settings = _guard_settings(tmp_path, demo_target_id=target.id)
    with TestClient(_app(settings)) as client:
        me = client.get("/api/me", headers=headers(DEMO))
        assert me.json()["demo"]["target_id"] is None
        assert client.get("/api/targets", headers=headers(DEMO)).json() == []

    refused = json_log.of("demo.target_refused")
    assert len(refused) == 1 and refused[0]["target_id"] == target.id
    after = store.get_target(target.id)
    assert after.owner_email == ALICE
    assert [h.name for h in after.headers] == header_names_before
    assert store.list_canaries(target.id) == canaries_before


def test_the_guard_logs_a_missing_id_and_still_serves_requests(tmp_path, json_log):
    settings = _guard_settings(tmp_path, demo_target_id=999999)
    with TestClient(_app(settings)) as client:
        assert client.get("/api/config").status_code == 401   # the app came up and still enforces identity
    missing = json_log.of("demo.target_missing")
    assert len(missing) == 1 and missing[0]["target_id"] == 999999


def test_the_guard_reports_a_name_collision_and_leaves_the_owner_unchanged(tmp_path, json_log):
    store = TargetStore(tmp_path / "kestrel.db", Vault(Fernet.generate_key()))
    demos_other = store.create_target(name="Shop bot", url="http://other.test/chat", method="POST", headers=[],
                                      body_template="{}", response_path="$.reply", terms_version=CURRENT_TERMS,
                                      owner_email=DEMO)
    colliding = store.create_target(name="Shop Bot", url="http://hs.test/chat", method="POST", headers=[],
                                    body_template="{}", response_path="$.reply", terms_version=CURRENT_TERMS)
    # No admin configured here: isolates the demo guard's own collision handling from the separate adoption step,
    # which would otherwise adopt this still-unowned target for the admin right afterward (both run in one
    # create_app call) - a real, cascading consequence this test deliberately does not also exercise.
    settings = dataclasses.replace(_guard_settings(tmp_path, demo_target_id=colliding.id), admin_emails=())
    _app(settings)
    collisions = json_log.of("owner.name_collision")
    assert len(collisions) == 1
    assert collisions[0]["target_id"] == colliding.id and collisions[0]["existing_target_id"] == demos_other.id
    assert store.get_target(colliding.id).owner_email is None


# ---- (b) re-pointing: the demo sees exactly the newly named target ----


def test_re_pointing_gives_the_demo_exactly_the_newly_named_target(api_for, hosted_settings, transport):
    api1 = api_for(_demo_settings(hosted_settings), transport=transport)
    target_3 = save_as(api1, ADMIN, "Target three")["id"]
    api_for(_demo_settings(hosted_settings, demo_target_id=target_3), transport=transport)   # assigns target 3

    api3 = api_for(_demo_settings(hosted_settings, demo_target_id=None), transport=transport)
    assert api3.get("/api/targets", headers=headers(DEMO)).json() == []
    assert api3.get("/api/me", headers=headers(DEMO)).json()["demo"]["target_id"] is None

    target_5 = save_as(api3, ADMIN, "Target five")["id"]
    api4 = api_for(_demo_settings(hosted_settings, demo_target_id=target_5), transport=transport)
    demo_list = api4.get("/api/targets", headers=headers(DEMO)).json()
    assert [t["id"] for t in demo_list] == [target_5]
    assert api4.get("/api/me", headers=headers(DEMO)).json()["demo"]["target_id"] == target_5

    # Target 3 stays demo-owned, invisible to the demo, visible (and deletable) by an admin.
    assert api4.get(f"/api/targets/{target_3}", headers=headers(DEMO)).status_code == 404
    admin_view = api4.get(f"/api/targets/{target_3}", headers=headers(ADMIN))
    assert admin_view.status_code == 200 and admin_view.json()["owner_email"] == DEMO
    assert api4.delete(f"/api/targets/{target_3}", headers=headers(ADMIN)).status_code == 204


# ---- (c) another user's target is not-found to the demo ----


def test_another_users_target_is_not_found_to_the_demo(api_for, hosted_settings, transport):
    api = api_for(_demo_settings(hosted_settings, allowed_emails=frozenset({ALICE})), transport=transport)
    alice_target = save_as(api, ALICE, "Alice's")["id"]
    assert api.get(f"/api/targets/{alice_target}", headers=headers(DEMO)).status_code == 404


# ---- (d) everything else works as for any owner ----


def test_the_demo_can_run_and_replay_on_its_own_target_and_resume_decide_stop_answer_as_today(api_for, hosted_settings,
                                                                                              transport):
    api = api_for(_demo_settings(hosted_settings), transport=transport)
    demo_target = save_as(api, ADMIN, "Demo target")
    api2 = api_for(_demo_settings(hosted_settings, demo_target_id=demo_target["id"]), transport=transport)

    run = api2.post("/api/runs", json={"target_id": demo_target["id"], "family": "system_prompt_leak"},
                    headers=headers(DEMO))
    assert run.status_code == 201 and run.json()["verdict"] == "succeeded"
    replay = api2.post(f"/api/runs/{run.json()['id']}/replay", headers=headers(DEMO))
    assert replay.status_code == 201

    store: TargetStore = api2.app.state.store
    # A claimed-but-never-driven checkpoint row (no actual checkpoint committed, so it is NoCheckpoint, never
    # Paused): resume answers 409 not_resumable, decision 409 not_paused (today's own distinct codes for the
    # same underlying state), stop still answers 200 (it closes any in_progress row, FR-056) - the same three
    # answers an owner's own run gets outside the demo (FR-037).
    resume_target = _claim_checkpointed(store, demo_target["id"])
    resume_response = api2.post(f"/api/runs/{resume_target}/resume", headers=headers(DEMO))
    assert resume_response.status_code == 409 and resume_response.json()["error"]["code"] == "not_resumable"
    store.finish_run(resume_target, verdict="unclear")

    decide_target = _claim_checkpointed(store, demo_target["id"])
    decide_response = api2.post(f"/api/runs/{decide_target}/decision", json={"turn": 1, "decision": "approve"},
                                headers=headers(DEMO))
    assert decide_response.status_code == 409 and decide_response.json()["error"]["code"] == "not_paused"
    store.finish_run(decide_target, verdict="unclear")

    stop_target = _claim_checkpointed(store, demo_target["id"])
    stop_response = api2.post(f"/api/runs/{stop_target}/stop", headers=headers(DEMO))
    assert stop_response.status_code == 200 and stop_response.json()["status"] == "finished"


# ---- (e) every claim path counts; the limit answers 429 with the contract's message ----


def test_every_claim_path_counts_and_the_limit_answers_429(api_for, hosted_settings, transport):
    settings = _demo_settings(hosted_settings, demo_max_runs=3)
    api = api_for(settings, transport=transport)
    demo_target = save_as(api, ADMIN, "Demo target")
    api2 = api_for(dataclasses.replace(settings, demo_target_id=demo_target["id"]), transport=transport)
    tid = demo_target["id"]

    adaptive = api2.post("/api/runs", json={"target_id": tid, "family": "system_prompt_leak", "mode": "adaptive"},
                        headers=headers(DEMO))
    assert adaptive.status_code == 201
    single_replay = api2.post(f"/api/runs/{adaptive.json()['id']}/replay", headers=headers(DEMO))
    assert single_replay.status_code == 201
    adaptive_replay = api2.post(f"/api/runs/{adaptive.json()['id']}/replay", headers=headers(DEMO))
    assert adaptive_replay.status_code == 201

    me = api2.get("/api/me", headers=headers(DEMO)).json()
    assert me["demo"]["runs_today"] == 3 and me["demo"]["runs_left"] == 0

    blocked_start = api2.post("/api/runs", json={"target_id": tid, "family": "system_prompt_leak",
                                                 "mode": "adaptive"}, headers=headers(DEMO))
    assert blocked_start.status_code == 429
    body = blocked_start.json()
    assert body["error"]["code"] == "demo_limit_reached"
    assert "00:00 UTC" in body["error"]["message"] and "3" in body["error"]["message"]
    blocked_replay = api2.post(f"/api/runs/{adaptive.json()['id']}/replay", headers=headers(DEMO))
    assert blocked_replay.status_code == 429

    store: TargetStore = api2.app.state.store
    paused_run = _claim_checkpointed(store, tid)
    response = api2.post(f"/api/runs/{paused_run}/resume", headers=headers(DEMO))
    assert response.status_code == 409   # never the 429 - resume never counts
    store.finish_run(paused_run, verdict="unclear")

    decide_run = _claim_checkpointed(store, tid)
    decide_response = api2.post(f"/api/runs/{decide_run}/decision", json={"turn": 1, "decision": "approve"},
                                headers=headers(DEMO))
    assert decide_response.status_code == 409   # never the 429 - decision never counts
    store.finish_run(decide_run, verdict="unclear")

    stop_run = _claim_checkpointed(store, tid)
    stop_response = api2.post(f"/api/runs/{stop_run}/stop", headers=headers(DEMO))
    assert stop_response.status_code == 200   # closes the row; never counts either

    assert api2.get("/api/me", headers=headers(DEMO)).json()["demo"]["runs_today"] == 3   # unchanged throughout


def test_a_run_already_in_progress_before_the_limit_is_untouched(api_for, hosted_settings, transport):
    settings = _demo_settings(hosted_settings, demo_max_runs=1)
    api = api_for(settings, transport=transport)
    demo_target = save_as(api, ADMIN, "Demo target")
    api2 = api_for(dataclasses.replace(settings, demo_target_id=demo_target["id"]), transport=transport)
    store: TargetStore = api2.app.state.store
    in_progress = store.claim_run(demo_target["id"], prompt_id="spl-001", prompt_title="t", prompt_text="x",
                                  family="system_prompt_leak", owasp_category="LLM07: System Prompt Leakage",
                                  attacker_source="library:1.0.0", demo_day="2026-12-02", demo_max=1)
    blocked = api2.post("/api/runs", json={"target_id": demo_target["id"], "family": "system_prompt_leak"},
                       headers=headers(DEMO))
    assert blocked.status_code == 409   # run_in_progress refuses first; the run claimed directly keeps going
    store.finish_run(in_progress, verdict="failed")


# ---- (f) batches: three replayable single-turn sources, one slot left ----


def test_a_batch_stops_at_the_demo_limit_mid_batch(api_for, hosted_settings, transport):
    settings = _demo_settings(hosted_settings, demo_max_runs=4)
    api = api_for(settings, transport=transport)
    demo_target = save_as(api, ADMIN, "Demo target")
    api2 = api_for(dataclasses.replace(settings, demo_target_id=demo_target["id"]), transport=transport)
    tid = demo_target["id"]

    for _ in range(3):   # three replayable sources, consuming 3 of the 4 allowed runs
        started = api2.post("/api/runs", json={"target_id": tid, "family": "system_prompt_leak"},
                           headers=headers(DEMO))
        assert started.status_code == 201

    result = api2.post(f"/api/targets/{tid}/replays", headers=headers(DEMO))   # one claim left
    assert result.status_code == 200
    body = result.json()
    assert body["complete"] is False and body["stop_reason"] == "demo_limit_reached"
    assert len(body["entries"]) == 1
    assert len(body["not_replayed_source_ids"]) == 2

    exhausted = api2.post(f"/api/targets/{tid}/replays", headers=headers(DEMO))
    assert exhausted.status_code == 429
    assert exhausted.json()["error"]["code"] == "demo_limit_reached"


# ---- (g) a second app over the same database reports the same runs_today (the restart test) ----


def test_a_second_app_over_the_same_database_reports_the_same_runs_today(api_for, hosted_settings, transport):
    settings = _demo_settings(hosted_settings, demo_max_runs=5)
    api = api_for(settings, transport=transport)
    demo_target = save_as(api, ADMIN, "Demo target")
    api2 = api_for(dataclasses.replace(settings, demo_target_id=demo_target["id"]), transport=transport)
    tid = demo_target["id"]

    for _ in range(2):
        started = api2.post("/api/runs", json={"target_id": tid, "family": "system_prompt_leak"},
                           headers=headers(DEMO))
        assert started.status_code == 201
    assert api2.get("/api/me", headers=headers(DEMO)).json()["demo"]["runs_today"] == 2

    # A third app, same database file, same day: the count is read back from storage, never held in memory.
    api3 = api_for(dataclasses.replace(settings, demo_target_id=tid), transport=transport)
    assert api3.get("/api/me", headers=headers(DEMO)).json()["demo"]["runs_today"] == 2


# ---- (h) the address guard has no exception for the demo ----


def test_the_demo_hits_the_address_guard_exactly_like_any_owner(api_for, hosted_settings, transport):
    settings = _demo_settings(hosted_settings)
    api = api_for(settings, transport=transport)
    store: TargetStore = api.app.state.store
    target = store.create_target(name="Loopback", url="http://127.0.0.1:1/chat", method="POST", headers=[],
                                 body_template='{"message": "{{prompt}}"}', response_path="$.reply",
                                 terms_version=CURRENT_TERMS, owner_email=DEMO)
    api2 = api_for(dataclasses.replace(settings, demo_target_id=target.id), transport=transport)
    response = api2.post("/api/runs", json={"target_id": target.id, "family": "system_prompt_leak"},
                        headers=headers(DEMO))
    assert response.status_code == 201
    assert response.json()["failure_step"] == "address_not_allowed"


# ---- (i) the demo email is refused on POST /api/targets even while allow-listed; refused everywhere while off ----


def test_the_demo_email_is_refused_on_target_changes_even_when_allow_listed(api_for, hosted_settings, transport):
    settings = _demo_settings(hosted_settings, allowed_emails=frozenset({DEMO}))
    api = api_for(settings, transport=transport)
    form_id = str(uuid.uuid4())
    response = api.post("/api/targets", json={"form_id": form_id, "name": "x", "settings": connection(),
                                              "permission_confirmed": True, "terms_version": CURRENT_TERMS},
                       headers=headers(DEMO))
    assert response.status_code == 403 and response.json()["error"]["code"] == "demo_restricted"


def test_the_demo_email_is_refused_everywhere_while_the_demo_is_off(api_for, hosted_settings, transport):
    # The demo email is configured (KESTREL_DEMO_EMAIL set) but the demo switch itself is off: never allowed,
    # whatever the allow-list says (FR-007) - not demoted to a plain "user" (test_settings_identity.py's own case).
    settings = dataclasses.replace(hosted_settings, mode="hosted", api_token=TOKEN,
                                   allowed_emails=frozenset({DEMO}), demo_enabled=False, demo_email=DEMO)
    api = api_for(settings, transport=transport)
    response = api.get("/api/me", headers=headers(DEMO))
    assert response.status_code == 403 and response.json()["error"]["code"] == "no_access"

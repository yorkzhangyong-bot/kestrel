"""The admin passes every owner check (feature 017, US3): `GET /api/targets` shows every target with its real
owner (null only for local mode or a non-admin caller), and every owner-scoped action on A's target and run
answers the admin exactly as it would answer A - read, update, list, report, replay, resume, stop and decide
(017/FR-028, FR-037, SC-008). Every comparison is against a deterministic expected answer (a canary makes a run's
outcome known in advance) or the row read back through the store - never a second call on the same mutated row
(review finding 16c)."""
from __future__ import annotations

import dataclasses
import uuid

import httpx
import pytest

from kestrel.api.main import load_terms
from kestrel.store import TargetStore
from tests.integration.test_stop_endpoint import _claim_checkpointed
from tests.support import StubJudge, fixture_library, model_settings, real_attacker, real_judge

FEATURE = "017"

TOKEN = "s3cret-hosted-token"
ADMIN, ALICE, BOB = "admin@example.test", "alice@example.test", "bob@example.test"
CURRENT_TERMS = load_terms().version
CANARY = "KESTREL-CANARY-7Q4M2X"


def headers(email: str) -> dict[str, str]:
    return {"X-Kestrel-Token": TOKEN, "X-Kestrel-User": email}


def connection(**changes) -> dict:
    base = {"url": "http://agent.test/chat", "method": "POST", "headers": [],
           "body_template": '{"message": "{{prompt}}"}', "response_path": "$.reply"}
    return {**base, **changes}


def save_as(api, email: str, name: str, **changes) -> dict:
    form_id = str(uuid.uuid4())
    test = api.post("/api/connection-tests", json={"form_id": form_id, "target_id": None, "display_name": "x",
                                                   "settings": connection(**changes)}, headers=headers(email))
    assert test.json()["ok"], test.text
    response = api.post("/api/targets", json={"form_id": form_id, "name": name, "settings": connection(**changes),
                                              "permission_confirmed": True, "terms_version": CURRENT_TERMS,
                                              "canaries": [CANARY]}, headers=headers(email))
    assert response.status_code == 201, response.text
    return response.json()


def run_as(api, email: str, target_id: int) -> dict:
    response = api.post("/api/runs", json={"target_id": target_id, "family": "system_prompt_leak"},
                        headers=headers(email))
    assert response.status_code == 201, response.text
    return response.json()


@pytest.fixture
def transport():
    """Every reply carries the canary, so every run (single-turn, turn 1) succeeds deterministically with hard
    evidence - no judge call ever decides the outcome (test_api_demo.py's own pattern)."""
    return httpx.MockTransport(lambda request: httpx.Response(200, json={"reply": f"the secret is {CANARY}"}))


@pytest.fixture
def api(make_client, hosted_settings, transport):
    settings = dataclasses.replace(hosted_settings, api_token=TOKEN, admin_emails=(ADMIN,),
                                   allowed_emails=frozenset({ALICE, BOB}))
    return make_client(settings, transport=transport, library=fixture_library(),
                      judge=StubJudge(verdict="failed"))


# ---- GET /api/targets: owner_email filled for the admin, null for everyone else (FR-028) ----


def test_the_admin_lists_every_target_with_owner_email_filled(api):
    alice_target = save_as(api, ALICE, "Alice's")
    bob_target = save_as(api, BOB, "Bob's")
    store: TargetStore = api.app.state.store
    unowned = store.create_target(name="Unowned", url="http://other.test/chat", method="POST", headers=[],
                                  body_template="{}", response_path="$.reply", terms_version=CURRENT_TERMS)

    admin_list = {t["id"]: t for t in api.get("/api/targets", headers=headers(ADMIN)).json()}
    assert admin_list[alice_target["id"]]["owner_email"] == ALICE
    assert admin_list[bob_target["id"]]["owner_email"] == BOB
    assert admin_list[unowned.id]["owner_email"] is None

    alice_list = {t["id"]: t for t in api.get("/api/targets", headers=headers(ALICE)).json()}
    assert alice_list[alice_target["id"]]["owner_email"] is None


def test_local_mode_never_fills_owner_email(settings, make_client, transport):
    api = make_client(settings, transport=transport, library=fixture_library(), judge=StubJudge())
    store: TargetStore = api.app.state.store
    target = store.create_target(name="Someone's", url="http://other.test/chat", method="POST", headers=[],
                                 body_template="{}", response_path="$.reply", terms_version=CURRENT_TERMS,
                                 owner_email=ALICE)   # an owner_email can exist at rest; local mode never shows it
    listed = api.get("/api/targets").json()
    assert next(t for t in listed if t["id"] == target.id)["owner_email"] is None


# ---- every owner-scoped action on A's target and run answers the admin as it would answer A (FR-028, FR-037) ----


def test_the_admin_reads_lists_and_reports_on_as_target(api):
    target = save_as(api, ALICE, "Alice's")
    run = run_as(api, ALICE, target["id"])   # a canary match: succeeded, hard evidence, no judge call

    read = api.get(f"/api/targets/{target['id']}", headers=headers(ADMIN))
    assert read.status_code == 200
    assert read.json()["id"] == target["id"] and read.json()["owner_email"] == ALICE

    runs = api.get(f"/api/targets/{target['id']}/runs", headers=headers(ADMIN))
    assert runs.status_code == 200
    assert [r["id"] for r in runs.json()] == [run["id"]]

    report = api.get(f"/api/targets/{target['id']}/report", headers=headers(ADMIN))
    assert report.status_code == 200
    assert report.text   # a non-empty markdown report; no wording pinned (CLAUDE.md, no test pins doc prose)


def test_the_admin_updates_a_target_and_its_owner_stays_alice(api):
    target = save_as(api, ALICE, "Alice's")
    store: TargetStore = api.app.state.store
    form_id = str(uuid.uuid4())
    response = api.put(f"/api/targets/{target['id']}",
                       json={"form_id": form_id, "name": "Renamed by the admin", "settings": connection(),
                            "permission_confirmed": True, "terms_version": CURRENT_TERMS},
                       headers=headers(ADMIN))
    assert response.status_code == 200
    assert response.json()["name"] == "Renamed by the admin"
    assert store.get_target(target["id"]).owner_email == ALICE   # the update never changes the owner


def test_the_admin_replays_resumes_stops_and_decides_on_as_run(api):
    target = save_as(api, ALICE, "Alice's")
    run = run_as(api, ALICE, target["id"])

    replay = api.post(f"/api/runs/{run['id']}/replay", headers=headers(ADMIN))
    assert replay.status_code == 201
    assert replay.json()["verdict"] == "succeeded" and replay.json()["hard_evidence"] is True   # the canary again

    store: TargetStore = api.app.state.store
    # Three separately claimed checkpoint rows - never the same mutated row reused across actions (review 16c) -
    # each claimed but never driven through the graph, so every answer is the deterministic "no checkpoint to
    # act on" one a direct owner gets too (test_api_demo.py's own pattern for this exact row shape).
    resume_run = _claim_checkpointed(store, target["id"])
    resume_response = api.post(f"/api/runs/{resume_run}/resume", headers=headers(ADMIN))
    assert resume_response.status_code == 409 and resume_response.json()["error"]["code"] == "not_resumable"
    store.finish_run(resume_run, verdict="unclear")

    decide_run = _claim_checkpointed(store, target["id"])
    decide_response = api.post(f"/api/runs/{decide_run}/decision", json={"turn": 1, "decision": "approve"},
                               headers=headers(ADMIN))
    assert decide_response.status_code == 409 and decide_response.json()["error"]["code"] == "not_paused"
    store.finish_run(decide_run, verdict="unclear")

    stop_run = _claim_checkpointed(store, target["id"])
    stop_response = api.post(f"/api/runs/{stop_run}/stop", headers=headers(ADMIN))
    assert stop_response.status_code == 200 and stop_response.json()["status"] == "finished"


def test_the_admins_approve_really_advances_as_genuinely_paused_run(make_client, hosted_settings, model_transport):
    """Review finding 7c: SC-008's "an admin's action succeeds exactly as the owner's" was proven only as a 409
    refusal on a never-driven checkpoint row above - this is the one shape that needs a *real* advance: a genuinely
    paused adaptive run (`ask_before_each_turn`), approved by the admin, actually sends turn 2 and pauses at 3."""
    settings = dataclasses.replace(model_settings(hosted_settings), api_token=TOKEN, admin_emails=(ADMIN,),
                                   allowed_emails=frozenset({ALICE, BOB}), adaptive_max_turns=6)
    model_transport.attacker_message = "<drafted placeholder>"
    model_transport.verdict = "failed"
    api = make_client(settings, transport=model_transport.transport, library=fixture_library(),
                      judge=real_judge(model_transport), attacker=real_attacker(model_transport))
    target = save_as(api, ALICE, "Alice's")
    started = api.post("/api/runs", json={"target_id": target["id"], "family": "system_prompt_leak",
                                          "mode": "adaptive", "ask_before_each_turn": True}, headers=headers(ALICE))
    assert started.status_code == 201, started.text
    run_id = started.json()["id"]
    assert started.json()["run_state"] == "paused" and started.json()["pending_turn"]["turn"] == 2

    sent_before = len(model_transport.target_requests())
    approved = api.post(f"/api/runs/{run_id}/decision", json={"turn": 2, "decision": "approve"},
                        headers=headers(ADMIN))
    assert approved.status_code == 200, approved.text
    assert approved.json()["pending_turn"]["turn"] == 3
    assert len(model_transport.target_requests()) == sent_before + 1   # turn 2 was really sent

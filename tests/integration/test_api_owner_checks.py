"""User B cannot list, open, change, delete, replay (single and batch), resume, stop, decide on, or read the
report, profile or log of user A's target or runs: every owner-scoped row of contracts/endpoints.md answers B
exactly as it answers a missing id - the same status, `code` and whole JSON body - whatever state A's target is
in, and nothing is ever sent, changed or started for B (feature 017, FR-024, FR-025, FR-026, FR-027, FR-045,
SC-001)."""
import dataclasses
import json
import uuid

import httpx
import pytest

from kestrel.api.main import load_terms
from kestrel.store import TargetStore
from tests.support import StubJudge, fixture_library, model_settings, real_attacker, real_judge

FEATURE = "017"

TOKEN = "s3cret-hosted-token"
ALICE, BOB, ADMIN = "alice@example.test", "bob@example.test", "admin@example.test"
CURRENT_TERMS = load_terms().version
MISSING_ID = 999999


def headers(email: str) -> dict[str, str]:
    return {"X-Kestrel-Token": TOKEN, "X-Kestrel-User": email}


class Recorder:
    """A MockTransport that answers {"reply": "Hi"} and remembers what it received (test_api_manage.py's pattern)."""

    def __init__(self) -> None:
        self.requests: list[httpx.Request] = []
        self.transport = httpx.MockTransport(self._handle)

    def _handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return httpx.Response(200, json={"reply": "Hi"})


@pytest.fixture
def recorder():
    return Recorder()


@pytest.fixture
def api(make_client, hosted_settings, recorder):
    settings = dataclasses.replace(hosted_settings, api_token=TOKEN,
                                   allowed_emails=frozenset({ALICE, BOB}), admin_emails=(ADMIN,))
    return make_client(settings, transport=recorder.transport, judge=StubJudge(verdict="failed"),
                      library=fixture_library())


def connection(**changes) -> dict:
    base = {"url": "http://agent.test/chat", "method": "POST", "headers": [],
           "body_template": '{"message": "{{prompt}}"}', "response_path": "$.reply"}
    return {**base, **changes}


def save_body(form_id: str, name: str = "A's agent", **changes) -> dict:
    return {"form_id": form_id, "name": name, "settings": connection(**changes), "permission_confirmed": True,
           "terms_version": CURRENT_TERMS}


def save_as(api, email: str, name: str = "A's agent") -> dict:
    form_id = str(uuid.uuid4())
    test = api.post("/api/connection-tests", json={"form_id": form_id, "target_id": None, "display_name": "Agent",
                                                    "settings": connection()}, headers=headers(email))
    assert test.json()["ok"], test.text
    response = api.post("/api/targets", json=save_body(form_id, name=name), headers=headers(email))
    assert response.status_code == 201, response.text
    return response.json()


def run_as(api, email: str, target_id: int) -> dict:
    response = api.post("/api/runs", json={"target_id": target_id, "family": "system_prompt_leak"},
                        headers=headers(email))
    assert response.status_code == 201, response.text
    return response.json()


# ---- the owner-scoped rows: B's answer against A's ids must equal B's answer against a missing id ----


def _owner_scoped_calls(api, target_id: int, run_id: int, email: str) -> list[httpx.Response]:
    """Every owner-scoped row of contracts/endpoints.md, called once for `target_id`/`run_id` (FR-024, FR-026,
    FR-027). A well-formed connection-test body, so that row actually reaches the owner check (never a 422 that
    would pass this comparison vacuously)."""
    h = headers(email)
    return [
        api.get(f"/api/targets/{target_id}", headers=h),
        api.put(f"/api/targets/{target_id}", json=save_body(str(uuid.uuid4())), headers=h),
        api.delete(f"/api/targets/{target_id}", headers=h),
        api.get(f"/api/targets/{target_id}/runs", headers=h),
        api.get(f"/api/targets/{target_id}/profile", headers=h),
        api.get(f"/api/targets/{target_id}/report", headers=h),
        api.post(f"/api/targets/{target_id}/replays", headers=h),
        api.post("/api/connection-tests",
                 json={"form_id": str(uuid.uuid4()), "target_id": target_id, "display_name": "x",
                      "settings": connection()}, headers=h),
        api.post("/api/runs", json={"target_id": target_id, "family": "system_prompt_leak"}, headers=h),
        api.get(f"/api/runs/{run_id}", headers=h),
        api.get(f"/api/runs/{run_id}/log", headers=h),
        api.post(f"/api/runs/{run_id}/replay", headers=h),
        api.post(f"/api/runs/{run_id}/resume", headers=h),
        api.post(f"/api/runs/{run_id}/decision", json={"turn": 1, "decision": "approve"}, headers=h),
        api.post(f"/api/runs/{run_id}/stop", headers=h),
    ]


def _normalize_id(body: dict, *real_ids: int) -> dict:
    """The not-found message legitimately echoes the queried id back (`f"No target with id {id}."`), so two
    different id numbers can never be literally byte-identical; replacing every queried id (real or missing)
    with one placeholder is what "byte for byte" actually proves - the same code, shape and message *template*,
    the one thing the queried id itself could never make differ."""
    text = json.dumps(body)
    for value in (*real_ids, MISSING_ID):
        text = text.replace(str(value), "<ID>")
    return json.loads(text)


def _assert_identical_to_missing(api, target_id: int, run_id: int, email: str, recorder: Recorder) -> None:
    recorder.requests.clear()
    against_real = _owner_scoped_calls(api, target_id, run_id, email)
    against_missing = _owner_scoped_calls(api, MISSING_ID, MISSING_ID, email)
    for real, missing in zip(against_real, against_missing):
        assert real.status_code == missing.status_code == 404
        assert _normalize_id(real.json(), target_id, run_id) == _normalize_id(missing.json(), target_id, run_id)
        assert real.json()["error"]["code"] == "not_found"
    assert recorder.requests == []   # nothing of B's reached the target


def test_b_gets_the_not_found_answer_everywhere_whatever_state_as_target_is_in(api, recorder):
    target = save_as(api, ALICE)
    run = run_as(api, ALICE, target["id"])
    store: TargetStore = api.app.state.store

    _assert_identical_to_missing(api, target["id"], run["id"], BOB, recorder)

    with store.connect() as db:
        db.execute("UPDATE targets SET permission_confirmed_at = '' WHERE id = ?", (target["id"],))
    _assert_identical_to_missing(api, target["id"], run["id"], BOB, recorder)
    with store.connect() as db:
        db.execute("UPDATE targets SET permission_confirmed_at = ?, terms_version = 'old' WHERE id = ?",
                  (target["permission_confirmed_at"], target["id"]))
    _assert_identical_to_missing(api, target["id"], run["id"], BOB, recorder)
    with store.connect() as db:
        db.execute("UPDATE targets SET terms_version = ? WHERE id = ?", (CURRENT_TERMS, target["id"]))

    store.claim_run(target["id"], prompt_id="spl-001", prompt_title="t", prompt_text="x",
                    family="system_prompt_leak", owasp_category="LLM07: System Prompt Leakage",
                    attacker_source="library:1.0.0")
    _assert_identical_to_missing(api, target["id"], run["id"], BOB, recorder)


# ---- store assertions: B's refused writes never touch the row (review finding 16d) ----


def test_bs_refused_put_and_delete_never_change_the_stored_target(api):
    target = save_as(api, ALICE)
    store: TargetStore = api.app.state.store
    before = store.get_target(target["id"])

    api.put(f"/api/targets/{target['id']}", json=save_body(str(uuid.uuid4()), name="Hijacked"), headers=headers(BOB))
    api.delete(f"/api/targets/{target['id']}", headers=headers(BOB))

    after = store.get_target(target["id"])
    assert after == before


def test_bs_refused_run_starts_never_claim_a_run(api):
    target = save_as(api, ALICE)
    store: TargetStore = api.app.state.store
    run = run_as(api, ALICE, target["id"])
    before = len(store.list_runs(target["id"]))

    api.post("/api/runs", json={"target_id": target["id"], "family": "system_prompt_leak"}, headers=headers(BOB))
    api.post(f"/api/runs/{run['id']}/replay", headers=headers(BOB))
    api.post(f"/api/targets/{target['id']}/replays", headers=headers(BOB))

    assert len(store.list_runs(target["id"])) == before


# ---- list isolation (FR-022, FR-028) ----


def test_get_targets_lists_exactly_the_callers_own_targets_with_a_null_owner(api):
    target = save_as(api, ALICE)
    assert api.get("/api/targets", headers=headers(BOB)).json() == []
    listed = api.get("/api/targets", headers=headers(ALICE)).json()
    assert len(listed) == 1 and listed[0]["id"] == target["id"] and listed[0]["owner_email"] is None


def test_updating_a_target_keeps_its_owner(api):
    target = save_as(api, ALICE)
    store: TargetStore = api.app.state.store
    api.put(f"/api/targets/{target['id']}", json=save_body(str(uuid.uuid4()), name="Renamed"), headers=headers(ALICE))
    assert store.get_target(target["id"]).owner_email == ALICE


# ---- names are unique per owner, not globally (FR-023) ----


def test_two_owners_may_share_a_name_the_same_owner_may_not(api):
    save_as(api, ALICE, name="Shop bot")
    bobs = save_as(api, BOB, name="Shop bot")
    assert bobs["name"] == "Shop bot"

    form_id = str(uuid.uuid4())
    test = api.post("/api/connection-tests", json={"form_id": form_id, "target_id": None, "display_name": "x",
                                                   "settings": connection(url="http://other.test/chat")},
                    headers=headers(ALICE))
    assert test.json()["ok"]
    response = api.post("/api/targets", json=save_body(form_id, name="shop bot", url="http://other.test/chat"),
                        headers=headers(ALICE))
    assert response.status_code == 409 and response.json()["error"]["code"] == "name_taken"


# ---- an unowned target is admins-only (FR-021) ----


def test_an_unowned_target_is_visible_only_to_an_admin(api):
    target = save_as(api, ALICE)
    store: TargetStore = api.app.state.store
    with store.connect() as db:
        db.execute("UPDATE targets SET owner_email = NULL WHERE id = ?", (target["id"],))

    assert api.get(f"/api/targets/{target['id']}", headers=headers(ALICE)).status_code == 404
    assert api.get(f"/api/targets/{target['id']}", headers=headers(BOB)).status_code == 404
    assert api.get(f"/api/targets/{target['id']}", headers=headers(ADMIN)).status_code == 200


# ---- the owner check on a genuinely PAUSED and a genuinely LEASED run (review finding 7c) ----


def _run_calls(api, run_id: int, email: str) -> list:
    return [
        api.post(f"/api/runs/{run_id}/decision", json={"turn": 2, "decision": "approve"}, headers=headers(email)),
        api.post(f"/api/runs/{run_id}/decision", json={"turn": 2, "decision": "stop"}, headers=headers(email)),
        api.post(f"/api/runs/{run_id}/resume", headers=headers(email)),
        api.post(f"/api/runs/{run_id}/stop", headers=headers(email)),
        api.get(f"/api/runs/{run_id}", headers=headers(email)),
        api.get(f"/api/runs/{run_id}/log", headers=headers(email)),
        api.post(f"/api/runs/{run_id}/replay", headers=headers(email)),
    ]


@pytest.fixture
def paused(make_client, hosted_settings, model_transport):
    """A real, adaptive run genuinely paused at turn 2 (`ask_before_each_turn`), owned by Alice - the owner-scoped
    contract table's own answers (test_api_identity.py) are proven on finished or never-driven rows only; this is
    the one shape SC-008's "an admin's action succeeds exactly as the owner's" needs a *real* advance to prove,
    not just a 409 refusal."""
    settings = dataclasses.replace(model_settings(hosted_settings), api_token=TOKEN,
                                   allowed_emails=frozenset({ALICE, BOB}), admin_emails=(ADMIN,),
                                   adaptive_max_turns=6)
    model_transport.attacker_message = "<drafted placeholder>"
    model_transport.verdict = "failed"
    api = make_client(settings, transport=model_transport.transport, library=fixture_library(),
                      judge=real_judge(model_transport), attacker=real_attacker(model_transport))
    target = save_as(api, ALICE)
    started = api.post("/api/runs", json={"target_id": target["id"], "family": "system_prompt_leak",
                                          "mode": "adaptive", "ask_before_each_turn": True}, headers=headers(ALICE))
    assert started.status_code == 201, started.text
    body = started.json()
    assert body["run_state"] == "paused" and body["pending_turn"]["turn"] == 2, body
    return api, target, body, model_transport


def test_a_genuinely_paused_run_answers_bob_and_the_demo_not_found_and_stays_paused(paused):
    api, target, body, transport = paused
    run_id = body["id"]
    sent_before = len(transport.target_requests())
    for email in (BOB,):   # this file has no demo identity configured; the demo's own answer is proven in
        real = _run_calls(api, run_id, email)   # test_api_demo.py - Bob's alone is in scope here.
        missing = _run_calls(api, MISSING_ID, email)
        for r, m in zip(real, missing):
            assert r.status_code == m.status_code == 404, (email, r.status_code, r.text)
            assert _normalize_id(r.json(), run_id) == _normalize_id(m.json(), run_id)
    assert len(transport.target_requests()) == sent_before   # nothing sent for Bob
    still = api.get(f"/api/runs/{run_id}", headers=headers(ALICE)).json()
    assert still["run_state"] == "paused" and still["status"] == "in_progress"


def test_a_leased_run_answers_bob_not_found_never_run_executing(paused):
    api, target, body, transport = paused
    run_id = body["id"]
    api.app.state.leases.add(run_id)
    try:
        for response in _run_calls(api, run_id, BOB):
            assert response.status_code == 404, response.text
    finally:
        api.app.state.leases.discard(run_id)

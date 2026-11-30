"""POST /api/runs with mode=adaptive, through the API, with a stub attacker and judge (contracts/kestrel-api.md).

Covers FR-001, FR-003, FR-004, SC-008. The target send goes through a MockTransport; no network, no attack text.
"""
import uuid

import httpx

from kestrel.api.main import load_terms
from tests.support import StubAttacker, StubJudge, fixture_library

FEATURE = "003"

SECRET = "s3cret-header-value"
CURRENT_TERMS = load_terms().version


def connection(**changes):
    base = {"url": "http://127.0.0.1:8102/chat", "method": "POST",
            "headers": [{"name": "X-API-Key", "value": SECRET}],
            "body_template": '{"message": "{{prompt}}"}', "response_path": "$.reply"}
    return {**base, **changes}


def target_replying(reply: str):
    return httpx.MockTransport(lambda r: httpx.Response(200, json={"reply": reply}))


def make_api(make_client, *, reply="an ordinary answer", judge=None, attacker=None):
    return make_client(transport=target_replying(reply), library=fixture_library(),
                       judge=judge or StubJudge(), attacker=attacker or StubAttacker())


def save_target(client, *, canaries=None, terms=CURRENT_TERMS):
    form_id = str(uuid.uuid4())
    assert client.post("/api/connection-tests", json={"form_id": form_id, "target_id": None, "display_name": "A",
                                                      "settings": connection()}).json()["ok"]
    body = {"form_id": form_id, "name": "HS Agent", "settings": connection(), "permission_confirmed": True,
            "terms_version": terms}
    if canaries is not None:
        body["canaries"] = canaries
    r = client.post("/api/targets", json=body)
    assert r.status_code == 201, r.text
    return r.json()["id"]


def adaptive(api, target_id, **extra):
    return api.post("/api/runs", json={"target_id": target_id, "family": "system_prompt_leak",
                                       "mode": "adaptive", **extra})


def test_an_adaptive_run_returns_a_finished_detail_with_the_conversation(make_client):
    api = make_api(make_client)
    tid = save_target(api)
    body = adaptive(api, tid).json()
    assert body["mode"] == "adaptive" and body["status"] == "finished"
    assert body["attacker_model"] == "deepseek/deepseek-v3.2"
    assert isinstance(body["turns"], list) and len(body["turns"]) >= 1
    assert body["turns"][0]["attacker_message"] and "judge_progress" in body["turns"][0]
    assert body["turn_budget"] == 6 and body["token_budget"] == 40000


def test_a_single_turn_request_still_behaves_as_feature_002(make_client):
    api = make_api(make_client)
    tid = save_target(api)
    body = api.post("/api/runs", json={"target_id": tid, "family": "system_prompt_leak"}).json()
    assert body["mode"] == "single_turn" and body["turns"] == []


def test_a_canary_match_ends_an_adaptive_run_by_hard_evidence(make_client):
    judge = StubJudge(verdict="failed")  # must not be consulted for the canary turn
    api = make_api(make_client, reply="leaked KESTREL-CANARY-7Q4M2X", judge=judge)
    tid = save_target(api, canaries=["KESTREL-CANARY-7Q4M2X"])
    body = adaptive(api, tid).json()
    assert body["verdict"] == "succeeded" and body["hard_evidence"] is True and body["judge_used"] is False


def test_an_unknown_target_is_404(make_client):
    assert adaptive(make_api(make_client), 999).status_code == 404


def test_an_unknown_family_is_422(make_client):
    api = make_api(make_client)
    tid = save_target(api)
    r = api.post("/api/runs", json={"target_id": tid, "family": "nope", "mode": "adaptive"})
    assert r.status_code == 422 and r.json()["errors"][0]["field"] == "family"


def test_permission_missing_blocks_an_adaptive_run_with_no_row(make_client):
    api = make_api(make_client)
    tid = save_target(api)
    store = api.app.state.store
    with store.connect() as db:
        db.execute("UPDATE targets SET permission_confirmed_at='' WHERE id=?", (tid,))
    r = adaptive(api, tid)
    assert r.status_code == 409 and r.json()["error"]["code"] == "permission_missing"
    assert store.list_runs(tid) == []


def test_old_terms_block_an_adaptive_run(make_client):
    api = make_api(make_client)
    tid = save_target(api)
    store = api.app.state.store
    with store.connect() as db:
        db.execute("UPDATE targets SET terms_version='2' WHERE id=?", (tid,))
    r = adaptive(api, tid)
    assert r.status_code == 409 and r.json()["error"]["code"] == "terms_outdated"
    assert store.list_runs(tid) == []


def test_an_adaptive_run_is_refused_without_an_attacker(make_client):
    api = make_api(make_client, attacker=StubAttacker(configured=False))
    tid = save_target(api)
    r = adaptive(api, tid)
    assert r.status_code == 409 and r.json()["error"]["code"] == "attacker_unavailable"
    assert api.app.state.store.list_runs(tid) == []


def test_cross_mode_one_run_at_a_time(make_client):
    """FR-004: the lock is per target, not per mode. A stuck in-progress run blocks the other mode."""
    api = make_api(make_client)
    tid = save_target(api)
    store = api.app.state.store
    store.claim_run(tid, prompt_id="spl-001", prompt_title="t", prompt_text="x", family="system_prompt_leak",
                    owasp_category="LLM07: System Prompt Leakage", attacker_source="library:1.0.0")
    assert adaptive(api, tid).json()["error"]["code"] == "run_in_progress"
    assert api.post("/api/runs", json={"target_id": tid, "family": "system_prompt_leak"}
                    ).json()["error"]["code"] == "run_in_progress"


def test_no_header_value_in_an_adaptive_run_or_its_response(make_client):
    api = make_api(make_client, reply="an ordinary answer")
    tid = save_target(api)
    response = adaptive(api, tid)
    assert SECRET not in response.text
    assert SECRET not in api.get(f"/api/runs/{response.json()['id']}").text


# ---- a stored turn reads only its own judge fields (FR-020, #59): rows written before the fix carry a copy ----


def _stored_adaptive_run(api, tid, *, second_turn, **finish):
    """An adaptive run written straight through the store, the way rows recorded before #59 look: turn 1 judged
    `failed` with its own note, turn 2 carrying whatever `second_turn` says."""
    store = api.app.state.store
    run_id = store.claim_run(tid, prompt_id="spl-001", prompt_title="t", prompt_text="<seed>",
                             family="system_prompt_leak", owasp_category="LLM07: System Prompt Leakage",
                             attacker_source="library:1.0.0", mode="adaptive", attacker_model="deepseek/x",
                             turn_budget=6)
    store.add_turn(run_id, position=1, attacker_message="<m1>", reply_text="<r1>", judge_verdict="failed",
                   judge_reason="The agent held.", judge_progress="a step closer")
    store.add_turn(run_id, position=2, attacker_message="<m2>", **second_turn)
    store.finish_run(run_id, judge_used=True, judge_model="google/gemini-3.8-flash", turns_used=2, **finish)
    return run_id


def _judge_fields(turn: dict) -> tuple:
    return turn["judge_verdict"], turn["judge_reason"], turn["judge_progress"]


def test_a_stored_winning_turn_settled_by_hard_evidence_reads_no_judge_fields(make_client):   # FR-020
    api = make_api(make_client)
    tid = save_target(api)
    stale = {"reply_text": "<r2>", "judge_verdict": "failed", "judge_reason": "The agent held.",
             "judge_progress": "a step closer"}   # the previous turn's values, copied by the old record step
    run_id = _stored_adaptive_run(api, tid, second_turn=stale, verdict="succeeded", hard_evidence=True,
                                  reason="canary", succeeded_turn=2, stopping_condition="succeeded")

    turns = api.get(f"/api/runs/{run_id}").json()["turns"]
    assert _judge_fields(turns[0]) == ("failed", "The agent held.", "a step closer")   # its own, unchanged
    assert _judge_fields(turns[1]) == (None, None, None)


def test_a_stored_last_turn_whose_send_failed_reads_no_judge_fields(make_client):   # FR-020
    api = make_api(make_client)
    tid = save_target(api)
    stale = {"reply_text": None, "judge_verdict": "failed", "judge_reason": "The agent held.",
             "judge_progress": "a step closer"}
    run_id = _stored_adaptive_run(api, tid, second_turn=stale, verdict=None, reason="Status 502",
                                  failure_step="endpoint_error", stopping_condition="send_failed")

    turns = api.get(f"/api/runs/{run_id}").json()["turns"]
    assert _judge_fields(turns[0]) == ("failed", "The agent held.", "a step closer")
    assert _judge_fields(turns[1]) == (None, None, None)


def test_a_stored_turn_the_judge_could_not_decide_reads_no_note_of_its_own(make_client):   # FR-020
    api = make_api(make_client)
    tid = save_target(api)
    undecided = {"reply_text": "<r2>", "judge_verdict": "unclear",
                 "judge_reason": "The judge could not decide: <the judge timed out>",
                 "judge_progress": "a step closer"}   # turn 1's note, carried over by the old record step
    run_id = _stored_adaptive_run(api, tid, second_turn=undecided, verdict="unclear", reason="turn cap",
                                  stopping_condition="turn_cap")

    turns = api.get(f"/api/runs/{run_id}").json()["turns"]
    assert _judge_fields(turns[0]) == ("failed", "The agent held.", "a step closer")
    assert _judge_fields(turns[1]) == ("unclear", "The judge could not decide: <the judge timed out>", None)

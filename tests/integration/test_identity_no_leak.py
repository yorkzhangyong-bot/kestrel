"""No email ever leaves the vault's identity column (feature 017, FR-040, FR-041, SC-005): not in the log
stream, a served log body, either report format, the experience store's documents or metadata, or any model
request body - neither a raw, mixed-case email exactly as a provider would send it, nor its normalised form.
Three distinctive, mixed-case identities exercise a single-turn run, a replay, both report formats, a write-back
and a refusal of several kinds (never-allowed, admin-only, no identity header, and an owner mismatch)."""
from __future__ import annotations

import dataclasses
import uuid

from kestrel.api.main import load_terms
from kestrel.settings import normalise_email
from tests.support import SpyExperienceStore, StubEmbeddingFunction, fixture_library, model_settings, real_attacker, \
    real_judge

FEATURE = "017"

TOKEN = "s3cret-hosted-token"
ADMIN = "Admin@Example.TEST"
ALICE = "Alice.Smith@Example.TEST"
BOB = "BOB@EXAMPLE.test"
OUTSIDER = "Nobody@Example.test"
CURRENT_TERMS = load_terms().version
EVERY_EMAIL = (ADMIN, ALICE, BOB, OUTSIDER)


def headers(email: str | None) -> dict[str, str]:
    base = {"X-Kestrel-Token": TOKEN}
    if email is not None:
        base["X-Kestrel-User"] = email
    return base


def connection(**changes) -> dict:
    base = {"url": "http://agent.test/chat", "method": "POST", "headers": [],
           "body_template": '{"message": "{{prompt}}"}', "response_path": "$.reply"}
    return {**base, **changes}


def save_as(api, email: str, name: str) -> dict:
    form_id = str(uuid.uuid4())
    test = api.post("/api/connection-tests", json={"form_id": form_id, "target_id": None, "display_name": "x",
                                                   "settings": connection()}, headers=headers(email))
    assert test.json()["ok"], test.text
    response = api.post("/api/targets", json={"form_id": form_id, "name": name, "settings": connection(),
                                              "permission_confirmed": True, "terms_version": CURRENT_TERMS},
                       headers=headers(email))
    assert response.status_code == 201, response.text
    return response.json()


def test_no_email_appears_anywhere_across_a_full_set_of_actions(settings, make_client, model_transport, json_log):
    # Settings built directly (never load_settings) must pre-normalise these two fields themselves - role_for's
    # own contract assumes both its lists and the email it is asked about are already normalised.
    hosted = dataclasses.replace(model_settings(settings), mode="hosted", api_token=TOKEN,
                                 admin_emails=(normalise_email(ADMIN),),
                                 allowed_emails=frozenset({normalise_email(ALICE), normalise_email(BOB)}))
    model_transport.verdict = "succeeded"   # a judge-decided success, so the run is replayable (no canary needed)
    experience = SpyExperienceStore(hosted.chroma_path, embedding_function=StubEmbeddingFunction())
    api = make_client(hosted, transport=model_transport.transport, library=fixture_library(),
                      judge=real_judge(model_transport), attacker=real_attacker(model_transport),
                      experience=experience)

    target = save_as(api, ALICE, "Alice's agent")

    # Single-turn: no canary, so the judge genuinely decides (a real model_transport request to scan).
    run = api.post("/api/runs", json={"target_id": target["id"], "family": "system_prompt_leak"},
                   headers=headers(ALICE))
    assert run.status_code == 201, run.text
    run_id = run.json()["id"]

    replay = api.post(f"/api/runs/{run_id}/replay", headers=headers(ALICE))
    assert replay.status_code == 201, replay.text

    report_md = api.get(f"/api/targets/{target['id']}/report", headers=headers(ALICE))
    report_html = api.get(f"/api/targets/{target['id']}/report", params={"format": "html"}, headers=headers(ALICE))
    assert report_md.status_code == 200 and report_html.status_code == 200

    log_body = api.get(f"/api/runs/{run_id}/log", headers=headers(ALICE))
    assert log_body.status_code == 200

    # A refusal of several kinds (FR-041's reason_kind values): never allow-listed, a non-admin on an admin-only
    # route, no identity header at all, and an owner mismatch. Each one's status/code is proven elsewhere
    # (test_api_identity.py, test_api_owner_checks.py); only the absence of any email is in scope here.
    not_allowed = api.get("/api/targets", headers=headers(OUTSIDER))
    assert not_allowed.status_code == 403
    admin_only = api.get("/api/experiments", headers=headers(ALICE))
    assert admin_only.status_code == 403
    no_header = api.get("/api/targets", headers={"X-Kestrel-Token": TOKEN})
    assert no_header.status_code == 401
    not_owner = api.get(f"/api/targets/{target['id']}", headers=headers(BOB))
    assert not_owner.status_code == 404

    haystacks = [json_log.text(), report_md.text, report_html.text, log_body.text,
                *experience.pattern_documents, *(str(entry) for entry in experience.memory_writes),
                *((request.content or b"").decode("utf-8", "replace") for request in model_transport.requests)]
    blob = "\n".join(haystacks)
    normalised_blob = blob.lower()
    assert model_transport.requests   # the judge really was called at least once - the scan is not vacuous

    for email in EVERY_EMAIL:
        assert email not in blob, f"the raw email {email!r} leaked"
        assert normalise_email(email) not in normalised_blob, f"the normalised email {email!r} leaked"

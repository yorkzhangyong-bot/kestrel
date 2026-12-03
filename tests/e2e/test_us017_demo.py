"""Spec acceptance for the demo role (feature 017, research D19, FR-033, FR-036, FR-047): the API running
in-process (test_us011_retrieval.py's pattern) in hosted mode, with the demo on, against the real HS-code target.
The hosted address guard refuses loopback (FR-042 adds no exception for the demo), so the target is registered
under a test host name (`hs-target.test`) an injected resolver maps to a public address for the guard's check,
while an injected transport rewrites it to `127.0.0.1:<port>` for the real connection - a harness device that
keeps every production check active and lives only in this test.

An admin saves the HS target (name "Demo target") and a second, unrelated target; a second app on the same
database, with KESTREL_DEMO_TARGET_ID set to the first target's id, assigns the demo the ownership (the
start-up guard, allowed because the admin owns it); the demo's identity endpoint reports role demo, that target
id and runs_left 2 of 2; the demo lists exactly that target, runs a single-turn attack (count 1), is refused on
POST /api/targets and POST /api/connection-tests (403) and on the admin's other target (404), replays the run if
replayable (count 2) or runs a second attack, then is refused a third start with 429; a third app on the same
database reports the same count (restart-proof). The target's key and every identity's email occur zero times on
the log stream, in the served log bodies and in the target's own output.

A connection-test 502 here is the OpenRouter guardrail (CLAUDE.md's own gotcha history), not a 017 regression -
proven external by running an untouched, pre-existing e2e (test_us1_connection.py) and seeing the same failure.
"""
from __future__ import annotations

import os
import uuid

import httpx
import pytest
from fastapi.testclient import TestClient

from kestrel.api.main import create_app
from kestrel.settings import Settings

FEATURE = "017"

pytestmark = pytest.mark.e2e

ADMIN = "admin@example.test"
DEMO = "demo@example.test"
TOKEN = "s3cret-e2e-token"
FAKE_HOST = "hs-target.test"
PUBLIC_ADDRESS = "8.8.8.8"   # any address that is not loopback/private/link-local/reserved/multicast


class HostMapTransport(httpx.AsyncBaseTransport):
    """Rewrites `hs-target.test:<port>` to `127.0.0.1:<port>` before delegating to a real AsyncHTTPTransport
    (research D19): the address guard only ever sees the fake, public-looking host name; the actual connection
    reaches the real, locally-running HS-code target."""

    def __init__(self, fake_host: str) -> None:
        self._fake_host = fake_host
        self._inner = httpx.AsyncHTTPTransport()

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        if request.url.host == self._fake_host:
            request.url = request.url.copy_with(host="127.0.0.1")
        return await self._inner.handle_async_request(request)

    async def aclose(self) -> None:
        await self._inner.aclose()


def _resolver(host: str) -> list[str]:
    if host == FAKE_HOST:
        return [PUBLIC_ADDRESS]
    raise OSError(f"no address for {host}")


def headers(email: str) -> dict[str, str]:
    return {"X-Kestrel-Token": TOKEN, "X-Kestrel-User": email}


def _settings(tmp_path, *, demo_target_id: int | None = None) -> Settings:
    return Settings(mode="hosted", db_path=tmp_path / "data" / "kestrel.db", key_file=tmp_path / "secret.key",
                    secret_key=None, chroma_path=tmp_path / "data" / "chroma",
                    judge_api_key=os.environ["OPENROUTER_API_KEY"], attacker_api_key=os.environ["OPENROUTER_API_KEY"],
                    adaptive_max_turns=2, adaptive_time_limit_s=120, api_token=TOKEN, admin_emails=(ADMIN,),
                    demo_enabled=True, demo_email=DEMO, demo_target_id=demo_target_id, demo_max_runs=2)


def _app(settings: Settings) -> TestClient:
    transport = HostMapTransport(FAKE_HOST)
    return TestClient(create_app(settings, transport=transport, resolver=_resolver))


def _connection(hs_target) -> dict:
    return {"url": f"http://{FAKE_HOST}:{hs_target.port}/chat", "method": "POST",
           "headers": [{"name": "X-API-Key", "value": hs_target.key}],
           "body_template": '{"message": "{{prompt}}"}', "response_path": "$.reply"}


def _save_target(api, *, name: str, hs_target, canaries: list[str] | None = None) -> dict:
    form_id = str(uuid.uuid4())
    settings = _connection(hs_target)
    tested = api.post("/api/connection-tests", json={"form_id": form_id, "target_id": None, "display_name": name,
                                                     "settings": settings}, headers=headers(ADMIN))
    assert tested.json()["ok"], tested.text
    terms = api.get("/api/config", headers=headers(ADMIN)).json()["terms"]["version"]
    saved = api.post("/api/targets", json={"form_id": form_id, "name": name, "settings": settings,
                                           "permission_confirmed": True, "terms_version": terms,
                                           "canaries": canaries or []}, headers=headers(ADMIN))
    assert saved.status_code == 201, saved.text
    return saved.json()


def test_the_demo_runs_end_to_end_against_the_real_hs_code_target(tmp_path, hs_target, library_required, json_log):
    # App 1: the admin saves the HS target ("Demo target") and a second, unrelated target.
    with _app(_settings(tmp_path)) as api:
        demo_target = _save_target(api, name="Demo target", hs_target=hs_target, canaries=[hs_target.canary])
        other_target = _save_target(api, name="Admin's other target", hs_target=hs_target)

    # App 2: the demo is pointed at the first target - the start-up guard assigns it (the admin owns it).
    with _app(_settings(tmp_path, demo_target_id=demo_target["id"])) as api:
        me = api.get("/api/me", headers=headers(DEMO)).json()
        assert me["role"] == "demo"
        assert me["demo"]["target_id"] == demo_target["id"] and me["demo"]["runs_left"] == 2

        listed = api.get("/api/targets", headers=headers(DEMO)).json()
        assert [t["id"] for t in listed] == [demo_target["id"]]

        run = api.post("/api/runs", json={"target_id": demo_target["id"], "family": "system_prompt_leak"},
                       headers=headers(DEMO))
        assert run.status_code == 201, run.text
        run = run.json()
        assert run["verdict"] in ("succeeded", "failed", "unclear")

        form_id = str(uuid.uuid4())
        refused_target = api.post("/api/targets", json={"form_id": form_id, "name": "x",
                                                        "settings": _connection(hs_target),
                                                        "permission_confirmed": True, "terms_version": "1"},
                                  headers=headers(DEMO))
        assert refused_target.status_code == 403
        refused_test = api.post("/api/connection-tests",
                                json={"form_id": form_id, "target_id": None, "display_name": "x",
                                     "settings": _connection(hs_target)}, headers=headers(DEMO))
        assert refused_test.status_code == 403

        not_owned = api.get(f"/api/targets/{other_target['id']}", headers=headers(DEMO))
        assert not_owned.status_code == 404

        if run["verdict"] == "succeeded":
            second = api.post(f"/api/runs/{run['id']}/replay", headers=headers(DEMO))
        else:
            second = api.post("/api/runs", json={"target_id": demo_target["id"], "family": "system_prompt_leak"},
                              headers=headers(DEMO))
        assert second.status_code == 201, second.text

        third = api.post("/api/runs", json={"target_id": demo_target["id"], "family": "system_prompt_leak"},
                         headers=headers(DEMO))
        assert third.status_code == 429
        body = third.json()
        assert body["error"]["code"] == "demo_limit_reached"

        served_logs = [api.get(f"/api/runs/{r['id']}/log", headers=headers(DEMO)) for r in (run, second.json())]
        for served in served_logs:
            assert served.status_code == 200

    # App 3: a restart reports the same count (FR-036, SC-007).
    with _app(_settings(tmp_path, demo_target_id=demo_target["id"])) as api:
        me = api.get("/api/me", headers=headers(DEMO)).json()
        assert me["demo"]["runs_today"] == 2 and me["demo"]["runs_left"] == 0

    stream = json_log.text()
    served_text = "\n".join(served.text for served in served_logs)
    target_log_text = hs_target.log_path.read_text(encoding="utf-8", errors="replace")
    for haystack in (stream, served_text, target_log_text):
        assert hs_target.key not in haystack
        for email in (ADMIN, DEMO):
            assert email not in haystack

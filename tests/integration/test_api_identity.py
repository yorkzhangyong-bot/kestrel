"""The identity dependency over the whole application: the token step unchanged, the identity step, the role
gates, the documentation routes off in hosted mode, and the contract table's own completeness
(contracts/endpoints.md, 017/FR-001 to FR-010, FR-030, FR-034, FR-041)."""
from __future__ import annotations

import dataclasses
import re
from pathlib import Path

from tests.support import fixture_library

FEATURE = "017"

TOKEN = "s3cret-hosted-token"
CONTRACT = (Path(__file__).resolve().parents[2] / "specs" / "017-login-per-user-targets" / "contracts"
           / "endpoints.md")
DOC_PREFIXES = ("GET /openapi.json", "GET /docs", "GET /redoc", "GET /callback/")
NO_ACCESS_BODY = {"error": {"code": "no_access", "field": None, "message": "This account has no access to Kestrel."}}


def _hosted(settings, **kwargs):
    return dataclasses.replace(settings, mode="hosted", api_token=TOKEN, **kwargs)


HTTP_METHODS = ("GET", "POST", "PUT", "DELETE", "PATCH")


def _entries() -> list[str]:
    """Every `METHOD /path` named in the first backtick span of a row of contracts/endpoints.md's route table
    (the file's other tables - error codes, GET /api/me's own response fields - never start a row this way)."""
    entries = []
    for line in CONTRACT.read_text(encoding="utf-8").splitlines():
        match = re.match(r"\| `([^`]+)`", line)
        if match and match.group(1).split(" ", 1)[0] in HTTP_METHODS:
            entries.append(match.group(1))
    return entries


def served_rows() -> list[tuple[str, str]]:
    """Every distinct (method, path template) hosted mode serves, excluding the documentation routes."""
    rows: list[tuple[str, str]] = []
    seen = set()
    for entry in _entries():
        if entry.startswith(DOC_PREFIXES):
            continue
        method, path = entry.split(" ", 1)
        if (method, path) in seen:
            continue
        seen.add((method, path))
        rows.append((method, path))
    return rows


def _call(client, method: str, path: str, headers):
    url = path.replace("{id}", "999999")
    if method in ("POST", "PUT"):
        return client.request(method, url, json={}, headers=headers)
    return client.request(method, url, headers=headers)


# ---- (a) local mode: unauthenticated, GET /api/me reports the local admin, the doc routes are served ----


def test_local_mode_works_without_headers_and_me_reports_the_local_admin(client):  # FR-001, FR-005
    body = client.get("/api/me").json()
    assert body == {"mode": "local", "email": None, "role": "admin", "can_manage_targets": True,
                    "can_test_connections": True, "can_run_experiments": True, "demo": None}
    for path in ("/docs", "/redoc", "/openapi.json", "/docs/oauth2-redirect"):
        assert client.get(path).status_code == 200, path


# ---- (b) hosted: the token step is checked first, even with a valid identity header ----


def test_hosted_wrong_or_missing_token_is_401_even_with_a_valid_identity(make_client, settings):  # FR-003
    api = make_client(_hosted(settings, allowed_emails=frozenset({"alice@example.test"})))
    headers_no_token = {"X-Kestrel-User": "alice@example.test"}
    headers_wrong_token = {"X-Kestrel-Token": "wrong", "X-Kestrel-User": "alice@example.test"}
    assert api.get("/api/config", headers=headers_no_token).status_code == 401
    assert api.get("/api/config", headers=headers_no_token).json()["error"]["code"] == "unauthorized"
    assert api.get("/api/config", headers=headers_wrong_token).status_code == 401


# ---- (c) a valid token with no (or a repeated) identity header is 401 user_required everywhere served ----


def test_hosted_valid_token_no_identity_is_401_user_required_on_every_served_row(make_client, settings, json_log):
    api = make_client(_hosted(settings, allowed_emails=frozenset({"alice@example.test"})), library=fixture_library())
    for method, path in served_rows():
        response = _call(api, method, path, {"X-Kestrel-Token": TOKEN})
        assert response.status_code == 401, f"{method} {path}"
        assert response.json()["error"]["code"] == "user_required", f"{method} {path}"
    lines = json_log.of("auth.refused")
    assert lines and all(line["reason_kind"] == "user_required" for line in lines)
    assert "alice@example.test" not in json_log.text()


def test_two_identity_headers_is_401_user_required(make_client, settings):  # FR-003, SC-002
    api = make_client(_hosted(settings, allowed_emails=frozenset({"alice@example.test"})))
    headers = [("X-Kestrel-Token", TOKEN), ("X-Kestrel-User", "a@example.test"), ("X-Kestrel-User", "b@example.test")]
    response = api.get("/api/config", headers=headers)
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "user_required"


# ---- (d) an identity on neither list is 403 no_access everywhere served, with the contract's exact body ----


def test_an_identity_on_neither_list_is_403_no_access_everywhere_served(make_client, settings, json_log):
    api = make_client(_hosted(settings, allowed_emails=frozenset({"alice@example.test"})), library=fixture_library())
    headers = {"X-Kestrel-Token": TOKEN, "X-Kestrel-User": "mallory@example.test"}
    for method, path in served_rows():
        response = _call(api, method, path, headers)
        assert response.status_code == 403, f"{method} {path}"
        assert response.json() == NO_ACCESS_BODY, f"{method} {path}"
    lines = json_log.of("auth.refused")
    assert lines and all(line["reason_kind"] == "not_allowed" for line in lines)
    assert "mallory@example.test" not in json_log.text()


# ---- (e) normalisation: the identity header may carry capitals and padding; the stored/compared form never does ----


def test_the_identity_is_normalised_and_get_me_echoes_role_user(make_client, settings):  # FR-004, FR-005
    api = make_client(_hosted(settings, allowed_emails=frozenset({"alice@example.test"})))
    body = api.get("/api/me", headers={"X-Kestrel-Token": TOKEN, "X-Kestrel-User": " Alice@Example.TEST "}).json()
    assert body["email"] == "alice@example.test" and body["role"] == "user"


# ---- (f) an admin need not be allow-listed; the demo email is demo only while the demo is on ----


def test_an_admin_not_on_the_allow_list_is_allowed_with_role_admin(make_client, settings):  # FR-007
    api = make_client(_hosted(settings, admin_emails=("admin@example.test",)))
    body = api.get("/api/me", headers={"X-Kestrel-Token": TOKEN, "X-Kestrel-User": "admin@example.test"}).json()
    assert body["role"] == "admin"


def test_the_demo_email_is_demo_while_on_and_refused_while_off_even_if_allow_listed(make_client, settings):  # FR-007
    base = _hosted(settings, allowed_emails=frozenset({"demo@example.test"}), demo_email="demo@example.test")
    headers = {"X-Kestrel-Token": TOKEN, "X-Kestrel-User": "demo@example.test"}

    on = make_client(dataclasses.replace(base, demo_enabled=True))
    body = on.get("/api/me", headers=headers).json()
    assert body["role"] == "demo" and body["demo"] is not None

    off = make_client(dataclasses.replace(base, demo_enabled=False))
    response = off.get("/api/me", headers=headers)
    assert response.status_code == 403 and response.json()["error"]["code"] == "no_access"


# ---- (g) both lists empty and the demo off: one start-up warning, every sign-in refused ----


def test_nobody_allowed_logs_one_warning_and_refuses_every_sign_in(make_client, settings, json_log):  # FR-010
    api = make_client(_hosted(settings))
    lines = json_log.of("auth.nobody_allowed")
    assert len(lines) == 1
    for name in ("KESTREL_ALLOWED_EMAILS", "KESTREL_ADMIN_EMAILS", "KESTREL_DEMO_ENABLED"):
        assert name in lines[0]["message"]
    response = api.get("/api/me", headers={"X-Kestrel-Token": TOKEN, "X-Kestrel-User": "anyone@example.test"})
    assert response.status_code == 403 and response.json()["error"]["code"] == "no_access"


def test_wildcard_allowed_logs_one_warning_and_allows_any_sign_in(make_client, settings, json_log):  # FR-006, #73
    api = make_client(_hosted(settings, allowed_emails=frozenset({"*"})))
    lines = json_log.of("auth.wildcard_allowed")
    assert len(lines) == 1
    assert "KESTREL_ALLOWED_EMAILS" in lines[0]["message"]
    response = api.get("/api/me", headers={"X-Kestrel-Token": TOKEN, "X-Kestrel-User": "anyone@example.test"})
    assert response.status_code == 200 and response.json()["role"] == "user"


# ---- (h) the role gates: admin-only (experiments), demo-restricted (target changes, connection tests) ----


def test_experiments_endpoints_refuse_non_admin_and_the_demo_but_let_an_admin_through(make_client, settings):
    admin_email, user_email, demo_email = "admin@example.test", "alice@example.test", "demo@example.test"
    api = make_client(_hosted(settings, admin_emails=(admin_email,), allowed_emails=frozenset({user_email}),
                              demo_enabled=True, demo_email=demo_email),
                      library=fixture_library())
    admin_headers = {"X-Kestrel-Token": TOKEN, "X-Kestrel-User": admin_email}
    get_rows = ("/api/experiments", "/api/experiments/999999/status", "/api/experiments/999999/result",
               "/api/experiments/999999/report")
    for role_email in (user_email, demo_email):
        headers = {"X-Kestrel-Token": TOKEN, "X-Kestrel-User": role_email}
        assert api.post("/api/experiments", json={}, headers=headers).status_code == 403
        assert api.post("/api/experiments", json={}, headers=headers).json()["error"]["code"] == "admin_only"
        for path in get_rows:
            response = api.get(path, headers=headers)
            assert response.status_code == 403, path
            assert response.json()["error"]["code"] == "admin_only", path

    # The admin passes the gate: a fake id/target answers 404 next, never 403 (proves the gate, not full creation).
    for path in get_rows[1:]:
        assert api.get(path, headers=admin_headers).status_code == 404
    assert api.get("/api/experiments", headers=admin_headers).status_code == 200
    create_body = {"target_id": 999999, "mode": "single_turn",
                   "arm_a": {"attacker_model": "m1", "judge_model": "m2", "use_prior_experience": False},
                   "arm_b": {"attacker_model": "m1", "judge_model": "m2", "use_prior_experience": True}}
    created = api.post("/api/experiments", json=create_body, headers=admin_headers)
    assert created.status_code == 404 and created.json()["error"]["code"] == "not_found"


def test_demo_restricted_endpoints_refuse_the_demo_with_the_contracts_message_and_no_request_sent(make_client,
                                                                                                   settings):
    import httpx

    recorded: list[httpx.Request] = []

    def handle(request: httpx.Request) -> httpx.Response:
        recorded.append(request)
        return httpx.Response(200, json={"reply": "unreachable in this test"})

    demo_email = "demo@example.test"
    api = make_client(_hosted(settings, demo_enabled=True, demo_email=demo_email),
                      transport=httpx.MockTransport(handle))
    headers = {"X-Kestrel-Token": TOKEN, "X-Kestrel-User": demo_email}
    message = "The demo account can't change targets or run connection tests."

    responses = [
        api.post("/api/targets", json={}, headers=headers),
        api.put("/api/targets/999999", json={}, headers=headers),
        api.delete("/api/targets/999999", headers=headers),
        api.post("/api/connection-tests", json={}, headers=headers),
        api.post("/api/connection-tests", json={"target_id": 999999}, headers=headers),
    ]
    for response in responses:
        assert response.status_code == 403
        body = response.json()
        assert body == {"error": {"code": "demo_restricted", "field": None, "message": message}}
    assert recorded == []


# ---- (i) hosted mode never serves the documentation routes; every other route is classified in the contract ----


def test_hosted_mode_never_serves_the_documentation_routes(make_client, settings):  # FR-001
    api = make_client(_hosted(settings))
    for path in ("/docs", "/redoc", "/openapi.json", "/docs/oauth2-redirect"):
        assert api.get(path).status_code == 404, path
        assert api.get(path, headers={"X-Kestrel-Token": TOKEN}).status_code == 404, path


def _generic_path(path: str) -> str:
    """Every `{param_name}` path segment becomes `{id}`: the contract table names every placeholder generically,
    while FastAPI's own routes carry the handler's real parameter name (`target_id`, `run_id`, `experiment_id`)."""
    return re.sub(r"\{[^{}]+\}", "{id}", path)


def test_every_route_but_the_four_documentation_ones_is_classified_in_the_contract(client):
    doc_paths = {"/openapi.json", "/docs", "/redoc", "/docs/oauth2-redirect"}
    contract = set(_entries())
    for route in client.app.routes:
        path = getattr(route, "path", None)
        methods = getattr(route, "methods", None) or set()
        if path is None or path in doc_paths:
            continue
        for method in methods:
            if method == "HEAD":
                continue
            assert f"{method} {_generic_path(path)}" in contract, f"{method} {path}"

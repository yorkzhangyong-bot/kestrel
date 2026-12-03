"""The console sends the signed-in email as X-Kestrel-User next to the API token (feature 017, FR-002)."""
import httpx
import pytest

import api_client

FEATURE = "017"

# The real client function, taken at collection - before tests/conftest.py's autouse stub replaces it for each test
# (mirrors tests/unit/test_api_client_run_log.py).
REAL_GET_ME = api_client.get_me


@pytest.fixture
def api(monkeypatch):
    monkeypatch.setattr(api_client, "get_me", REAL_GET_ME)   # put the real one back (monkeypatch applies last)
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"mode": "hosted", "email": None, "role": "admin",
                                         "can_manage_targets": True, "can_test_connections": True,
                                         "can_run_experiments": True, "demo": None})

    def request(method, url, **kwargs):
        with httpx.Client(transport=httpx.MockTransport(handler)) as client:
            return client.request(method, url, **kwargs)

    monkeypatch.setattr(httpx, "request", request)
    monkeypatch.setenv("KESTREL_API_URL", "http://api.kestrel.test/")
    monkeypatch.setenv("KESTREL_API_TOKEN", "t0ken-for-tests")
    return seen


def test_headers_carry_only_the_token_with_no_session_email(api, monkeypatch):
    monkeypatch.setattr(api_client, "_session_email", lambda: None)
    headers = api_client._headers()
    assert headers == {"X-Kestrel-Token": "t0ken-for-tests"}


def test_headers_carry_the_identity_when_a_session_email_is_set(api, monkeypatch):
    monkeypatch.setattr(api_client, "_session_email", lambda: "alice@example.test")
    headers = api_client._headers()
    assert headers == {"X-Kestrel-Token": "t0ken-for-tests", "X-Kestrel-User": "alice@example.test"}


def test_get_me_requests_the_identity_endpoint_with_both_headers(api, monkeypatch):
    monkeypatch.setattr(api_client, "_session_email", lambda: "alice@example.test")
    body = api_client.get_me()
    assert body["role"] == "admin"
    (request,) = api
    assert request.method == "GET" and str(request.url) == "http://api.kestrel.test/api/me"
    assert request.headers["X-Kestrel-Token"] == "t0ken-for-tests"
    assert request.headers["X-Kestrel-User"] == "alice@example.test"


def test_session_email_returns_none_outside_a_script_run_context():
    """No Streamlit script is running here (research D3 fact 6): session_state is unavailable, not an error."""
    assert api_client._session_email() is None

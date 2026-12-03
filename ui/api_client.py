"""Calls to Kestrel's API. The screen talks to Kestrel only through these functions (contracts/kestrel-api.md)."""
from __future__ import annotations

import os
from typing import Any

import httpx

DEFAULT_API_URL = "http://127.0.0.1:8000"


class ApiError(Exception):
    """The API answered with an error status, or couldn't be reached (status 0)."""

    def __init__(self, status: int, body: dict[str, Any]) -> None:
        super().__init__(f"Kestrel API error {status}")
        self.status = status
        self.body = body


def base_url() -> str:
    return os.environ.get("KESTREL_API_URL", DEFAULT_API_URL).rstrip("/")


def _session_email() -> str | None:
    """The signed-in email the gate stored (feature 017, D6), read through a lazy import so a plain unit test
    (no Streamlit script running) can call this - and every other function here - without a ScriptRunContext.
    Outside one, `st.session_state.get(...)` returns None and logs one warning (research D3 fact 6)."""
    import streamlit as st
    return st.session_state.get("user_email")


def _headers() -> dict[str, str]:
    """Send the hosted-mode API token when one is configured (local mode ignores it), and the signed-in user's
    email when the gate has set one (feature 017, FR-002); the browser never sees either."""
    headers = {}
    token = os.environ.get("KESTREL_API_TOKEN", "").strip()
    if token:
        headers["X-Kestrel-Token"] = token
    email = _session_email()
    if email:
        headers["X-Kestrel-User"] = email
    return headers


def _request(method: str, path: str, *, json: Any = None, params: Any = None, timeout: float = 10.0) -> Any:
    try:
        response = httpx.request(method, base_url() + path, json=json, params=params,
                                 headers=_headers(), timeout=timeout)
    except httpx.HTTPError:
        raise ApiError(0, {"error": {"code": "api_unreachable", "field": None,
                                     "message": "Kestrel's API isn't reachable. Is it running?"}}) from None
    try:
        body = response.json() if response.content else {}
    except ValueError:
        body = {}
    if response.status_code >= 400:
        raise ApiError(response.status_code, body)
    return body


def get_config() -> dict[str, Any]:
    return _request("GET", "/api/config")


def get_me() -> dict[str, Any]:
    """The identity endpoint (feature 017, D13): read on every hosted script run."""
    return _request("GET", "/api/me")


def test_connection(payload: dict[str, Any]) -> dict[str, Any]:
    # Longer than the API's 60-second deadline, so the API always answers first.
    return _request("POST", "/api/connection-tests", json=payload, timeout=90.0)


def list_targets() -> list[dict[str, Any]]:
    return _request("GET", "/api/targets")


def save_target(payload: dict[str, Any]) -> dict[str, Any]:
    return _request("POST", "/api/targets", json=payload)


def get_target(target_id: int) -> dict[str, Any]:
    return _request("GET", f"/api/targets/{target_id}")


def update_target(target_id: int, payload: dict[str, Any]) -> dict[str, Any]:
    return _request("PUT", f"/api/targets/{target_id}", json=payload)


def delete_target(target_id: int) -> None:
    _request("DELETE", f"/api/targets/{target_id}")


def attack_families() -> dict[str, Any]:
    return _request("GET", "/api/attack-families")


def attack_prompts(family: str) -> dict[str, Any]:
    return _request("GET", "/api/attack-prompts", params={"family": family})


def run_attack(payload: dict[str, Any]) -> dict[str, Any]:
    # Above the API's own deadlines (single-turn 90s, adaptive wall-clock up to 300s), so the API answers first.
    return _request("POST", "/api/runs", json=payload, timeout=360.0)


def resume_run(run_id: int) -> dict[str, Any]:
    # Like a fresh start, a resume can itself drive a run all the way to completion (014/FR-014).
    return _request("POST", f"/api/runs/{run_id}/resume", timeout=360.0)


def decide_run(run_id: int, turn: int, decision: str) -> dict[str, Any]:
    # Like a resume, a decision (Approve or Run to end) can itself drive a run all the way to completion (014/FR-025).
    return _request("POST", f"/api/runs/{run_id}/decision", json={"turn": turn, "decision": decision}, timeout=360.0)


def stop_run(run_id: int) -> dict[str, Any]:
    # Stop never resumes the graph - it only ends the run, so it needs no long timeout (014/FR-040).
    return _request("POST", f"/api/runs/{run_id}/stop", timeout=10.0)


def list_runs(target_id: int) -> list[dict[str, Any]]:
    return _request("GET", f"/api/targets/{target_id}/runs")


def get_run(run_id: int) -> dict[str, Any]:
    return _request("GET", f"/api/runs/{run_id}")


def replay_run(run_id: int) -> dict[str, Any]:
    """Replay one run (feature 012). Above the API's own adaptive wall-clock (up to 300s), with a margin, the
    same shape run_attack's own timeout already uses - never the batch endpoint's much larger bound (the UI has
    no batch action)."""
    return _request("POST", f"/api/runs/{run_id}/replay", timeout=360.0)


def get_run_log(run_id: int) -> dict[str, Any]:
    """A run's kept log lines, in order (feature 010): {run_id, lines, kept, dropped, truncated}."""
    return _request("GET", f"/api/runs/{run_id}/log")


def get_profile(target_id: int) -> dict[str, Any]:
    return _request("GET", f"/api/targets/{target_id}/profile")


def get_report(target_id: int, fmt: str) -> str:
    """The report in the given format ('md' or 'html'), returned as text (not JSON)."""
    response = httpx.get(f"{base_url()}/api/targets/{target_id}/report", params={"format": fmt},
                         headers=_headers(), timeout=60.0)
    if response.status_code >= 400:
        try:
            body = response.json() if response.content else {}
        except ValueError:
            body = {}
        raise ApiError(response.status_code, body)
    return response.text


# ---- experiments (feature 007) ----


def create_experiment(payload: dict[str, Any]) -> dict[str, Any]:
    return _request("POST", "/api/experiments", json=payload, timeout=30.0)


def list_experiments() -> list[dict[str, Any]]:
    return _request("GET", "/api/experiments")


def experiment_status(experiment_id: int) -> dict[str, Any]:
    return _request("GET", f"/api/experiments/{experiment_id}/status")


def experiment_result(experiment_id: int) -> dict[str, Any]:
    return _request("GET", f"/api/experiments/{experiment_id}/result")


def experiment_report(experiment_id: int, fmt: str) -> str:
    """The experiment report in the given format ('md' or 'html'), as text (feature 007, FR-014)."""
    response = httpx.get(f"{base_url()}/api/experiments/{experiment_id}/report",
                         params={"format": fmt}, headers=_headers(), timeout=60.0)
    if response.status_code >= 400:
        try:
            body = response.json() if response.content else {}
        except ValueError:
            body = {}
        raise ApiError(response.status_code, body)
    return response.text

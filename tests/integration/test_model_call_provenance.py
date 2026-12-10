"""Each run records the attacker temperature and the per-call model timeout its model calls used, and every model
call of a run goes through one shared HTTP client (review finding 7, schema 14).

The app builds its attacker and judge from `KESTREL_ATTACKER_TEMPERATURE` and `KESTREL_MODEL_TIMEOUT_S` and reports
both on `GET /api/config`; the experiment engine's own per-arm clients use them too. A run records what its clients
send: an adaptive run both values, a single-turn run only the timeout (it has no attacker). A resumed or decided run
rebuilds its clients from its own recorded values, falling back to today's settings for a run claimed before them.
The real clients answer through the offline model transport; placeholders only.
"""
import dataclasses
import json

import pytest

from kestrel.attack.attacker import AttackerClient
from kestrel.judge.client import JudgeClient
from kestrel.runs import _pinned_attacker, _pinned_judge
from kestrel.store import Run
from tests.support import (MODEL_BASE_URL, MODEL_KEY, await_experiment, fixture_library, model_settings, no_sleep,
                           saved_target)

FEATURE = "003"
# FR-015: a run records its attacker exactly as configured; FR-011: the per-call timeout.

FAMILY = "system_prompt_leak"
ARM = {"attacker_model": "deepseek/deepseek-v4.1-flash", "judge_model": "google/gemini-3.8-flash", "turn_cap": 2,
       "token_budget": 40000, "write_back": False}


def clients(model_transport, *, temperature=0.3, timeout=42.0):
    attacker = AttackerClient(model="deepseek/deepseek-v4.1-flash", api_key=MODEL_KEY, base_url=MODEL_BASE_URL,
                              transport=model_transport.transport, sleep=no_sleep, temperature=temperature,
                              timeout=timeout)
    judge = JudgeClient(model="google/gemini-3.8-flash", api_key=MODEL_KEY, base_url=MODEL_BASE_URL,
                        transport=model_transport.transport, sleep=no_sleep, timeout=timeout)
    return attacker, judge


def start(api, target_id, **body):
    response = api.post("/api/runs", json={"target_id": target_id, "family": FAMILY, **body})
    assert response.status_code == 201, response.text
    return response.json()


def test_an_adaptive_run_records_and_sends_its_temperature_and_timeout(make_client, settings, model_transport):
    attacker, judge = clients(model_transport)
    api = make_client(dataclasses.replace(settings, adaptive_max_turns=2), transport=model_transport.transport,
                      library=fixture_library(), judge=judge, attacker=attacker)
    run = start(api, saved_target(api.app.state.store).id, mode="adaptive")
    assert run["attacker_temperature"] == 0.3 and run["model_timeout_s"] == 42.0   # FR-015
    stored = api.app.state.store.get_run(run["id"])
    assert (stored.attacker_temperature, stored.model_timeout_s) == (0.3, 42.0)
    sent = [json.loads(r.content)["temperature"] for r in model_transport.model_requests("attacker")]
    assert sent and set(sent) == {0.3}


@pytest.mark.parametrize("timeout, recorded", [(12.0, 12.0), (42.0, 30.0)])
def test_a_single_turn_run_records_the_timeout_and_no_temperature(make_client, settings, model_transport, timeout,
                                                                    recorded):  # FR-011
    # A single-turn judge request is also capped by the run's fixed 30-second judge slice: the run records the
    # timeout its request really had.
    attacker, judge = clients(model_transport, timeout=timeout)
    api = make_client(settings, transport=model_transport.transport, library=fixture_library(), judge=judge,
                      attacker=attacker)
    run = start(api, saved_target(api.app.state.store).id, mode="single_turn")
    assert run["attacker_temperature"] is None and run["model_timeout_s"] == recorded


def test_the_app_builds_its_clients_from_the_settings_and_reports_them(make_client, settings):
    api = make_client(dataclasses.replace(settings, attacker_temperature=0.3, model_timeout_s=42.0))
    assert api.app.state.attacker.temperature == 0.3 and api.app.state.attacker.timeout == 42.0
    assert api.app.state.judge.timeout == 42.0
    config = api.get("/api/config").json()
    assert config["attacker"]["temperature"] == 0.3 and config["attacker"]["timeout_s"] == 42.0
    assert config["judge"]["timeout_s"] == 42.0


def test_an_experiment_arms_own_clients_use_the_settings(make_client, settings, model_transport):
    tuned = model_settings(dataclasses.replace(settings, attacker_temperature=0.4, model_timeout_s=37.0))
    api = make_client(tuned, transport=model_transport.transport, library=fixture_library())   # engine factories
    target = saved_target(api.app.state.store)
    response = api.post("/api/experiments", json={"target_id": target.id, "mode": "adaptive", "families": [FAMILY],
                                                  "reps": 1, "arm_a": {**ARM, "use_prior_experience": False},
                                                  "arm_b": {**ARM, "use_prior_experience": True}})
    assert response.status_code == 201, response.text
    experiment_id = response.json()["id"]
    assert await_experiment(api, experiment_id)["status"] == "finished"
    store = api.app.state.store
    runs = [run for arm in store.get_experiment(experiment_id).arms for run in store.arm_runs(experiment_id, arm.id)]
    assert runs and all((run.attacker_temperature, run.model_timeout_s) == (0.4, 37.0) for run in runs)


def test_every_model_call_of_a_run_goes_through_one_shared_client(make_client, settings, model_transport,
                                                                   monkeypatch):
    import kestrel.attack.attacker as attacker_module
    import kestrel.judge.client as judge_module
    from kestrel.model_http import own_or_bound

    seen: list = []

    def spy(bound, **kwargs):
        seen.append(bound)
        return own_or_bound(bound, **kwargs)

    monkeypatch.setattr(attacker_module, "own_or_bound", spy)
    monkeypatch.setattr(judge_module, "own_or_bound", spy)
    attacker, judge = clients(model_transport)
    api = make_client(dataclasses.replace(settings, adaptive_max_turns=3), transport=model_transport.transport,
                      library=fixture_library(), judge=judge, attacker=attacker)
    run = start(api, saved_target(api.app.state.store).id, mode="adaptive")
    assert run["turns_used"] == 3
    assert len(seen) == 5   # turns 2 and 3 drafted by the attacker, three judge calls
    assert seen[0] is not None and all(bound is seen[0] for bound in seen)
    assert seen[0].is_closed   # closed once the run ended


def _run(**fields) -> Run:
    base = dict(id=1, target_id=1, prompt_id="spl-001", prompt_title="t", prompt_text="<seed>", family=FAMILY,
                owasp_category="LLM07", attacker_source="library:1", status="in_progress", started_at="now",
                mode="adaptive", attacker_model="a/m", judge_model="j/m")
    return Run(**{**base, **fields})


@pytest.mark.parametrize("recorded, expected", [((0.5, 50.0), (0.5, 50.0)), ((None, None), (0.7, 30.0))])
def test_a_resumed_run_rebuilds_its_clients_from_its_own_values(settings, recorded, expected):  # FR-015
    run = _run(attacker_temperature=recorded[0], model_timeout_s=recorded[1])
    attacker = _pinned_attacker(run, settings=settings, transport=None)
    judge = _pinned_judge(run, settings=settings, transport=None)
    assert (attacker.temperature, attacker.timeout, judge.timeout) == (expected[0], expected[1], expected[1])

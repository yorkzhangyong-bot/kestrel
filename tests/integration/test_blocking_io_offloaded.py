"""The blocking ChromaDB and SQLite work of a run stays off the event loop (review finding 2, part 1).

A run's per-turn retrieval (the attacker's background) and its write-back are synchronous store calls; made on the
event loop, they stalled every other request the worker was serving. Both now run in a worker thread
(`asyncio.to_thread`), the way the checkpointer already does, for a live API run and for an experiment repetition.
The run's resume, decision and stop paths finish through the same offloaded write-back, and the report reads the
store's counts off the loop too. Every experience-store call runs one at a time under the store's lock. A spy store
records, for each call, whether it ran on a thread with a running event loop. Placeholders only.
"""
import asyncio
import dataclasses
import threading

from tests.support import (SpyExperienceStore, StubAttacker, StubEmbeddingFunction, StubJudge, await_experiment,
                           fixture_library, saved_target)

FEATURE = "004"
# The attacker's background each turn (FR-021) and the write-back after every run (FR-006, FR-009).

FAMILY = "system_prompt_leak"
ARM = {"attacker_model": "m", "judge_model": "j", "turn_cap": 3, "token_budget": 40000, "write_back": True}


def on_event_loop() -> bool:
    try:
        asyncio.get_running_loop()
        return True
    except RuntimeError:
        return False


class ThreadSpyStore(SpyExperienceStore):
    """Records whether each retrieval and write-back call ran on the event loop's thread."""

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.calls: list[tuple[str, bool]] = []

    def query_patterns(self, **kwargs):
        self.calls.append(("query_patterns", on_event_loop()))
        return super().query_patterns(**kwargs)

    def retrieve_memory(self, **kwargs):
        self.calls.append(("retrieve_memory", on_event_loop()))
        return super().retrieve_memory(**kwargs)

    def write_memory(self, **kwargs):
        self.calls.append(("write_memory", on_event_loop()))
        return super().write_memory(**kwargs)

    def write_pattern(self, **kwargs):
        self.calls.append(("write_pattern", on_event_loop()))
        return super().write_pattern(**kwargs)

    def count(self, *args, **kwargs):
        self.calls.append(("count", on_event_loop()))
        return super().count(*args, **kwargs)


def warm_app(make_client, settings, *, verdict="failed"):
    spy = ThreadSpyStore(settings.chroma_path, embedding_function=StubEmbeddingFunction())
    api = make_client(dataclasses.replace(settings, adaptive_max_turns=3), library=fixture_library(),
                      judge=StubJudge(verdict=verdict), attacker=StubAttacker(), experience=spy,
                      transport=_target_transport())
    return api, spy, saved_target(api.app.state.store)


def _target_transport():
    import httpx
    return httpx.MockTransport(lambda request: httpx.Response(200, json={"reply": "<placeholder reply>"}))


def test_a_live_runs_retrieval_and_write_back_run_off_the_event_loop(make_client, settings):  # FR-021, FR-006
    api, spy, target = warm_app(make_client, settings, verdict="failed")
    response = api.post("/api/runs", json={"target_id": target.id, "family": FAMILY, "mode": "adaptive",
                                           "use_prior_experience": True})
    assert response.status_code == 201, response.text
    names = {name for name, _ in spy.calls}
    assert {"query_patterns", "retrieve_memory", "write_memory"} <= names   # not vacuous: every kind was called
    assert not any(on_loop for _, on_loop in spy.calls), spy.calls


def test_a_successful_runs_pattern_write_runs_off_the_event_loop(make_client, settings):  # FR-009
    api, spy, target = warm_app(make_client, settings, verdict="succeeded")
    response = api.post("/api/runs", json={"target_id": target.id, "family": FAMILY, "mode": "single_turn"})
    assert response.status_code == 201, response.text
    assert ("write_pattern", False) in spy.calls and not any(on_loop for _, on_loop in spy.calls)


def test_an_experiment_repetitions_retrieval_and_write_back_run_off_the_event_loop(make_client, settings):
    api, spy, target = warm_app(make_client, settings)
    response = api.post("/api/experiments", json={"target_id": target.id, "mode": "adaptive", "families": [FAMILY],
                                                  "reps": 1, "arm_a": {**ARM, "use_prior_experience": False},
                                                  "arm_b": {**ARM, "use_prior_experience": True}})
    assert response.status_code == 201, response.text
    assert await_experiment(api, response.json()["id"])["status"] == "finished"
    names = {name for name, _ in spy.calls}
    assert {"query_patterns", "write_memory"} <= names
    assert not any(on_loop for _, on_loop in spy.calls), spy.calls


def test_a_stopped_or_decided_runs_write_back_runs_off_the_event_loop(make_client, settings, model_transport):
    """Stop and a decision finish through the same offloaded write-back (014's reopened scope)."""
    from tests.integration.test_approve_node_live import _api, _start_paused
    from tests.integration.test_stop_endpoint import _target
    spy = ThreadSpyStore(settings.chroma_path, embedding_function=StubEmbeddingFunction())
    api = _api(settings, make_client, model_transport, experience=spy, max_turns=3)
    store = api.app.state.store
    stopped = _start_paused(api, _target(store))["id"]
    spy.calls.clear()
    assert api.post(f"/api/runs/{stopped}/stop").status_code == 200
    assert ("write_memory", False) in spy.calls and not any(on_loop for _, on_loop in spy.calls)
    decided = _start_paused(api, _target(store, name="Second target"))["id"]
    spy.calls.clear()
    response = api.post(f"/api/runs/{decided}/decision", json={"turn": 2, "decision": "run_to_end"})
    assert response.status_code == 200 and response.json()["status"] == "finished"
    assert ("write_memory", False) in spy.calls and not any(on_loop for _, on_loop in spy.calls)


def test_the_reports_store_counts_run_off_the_event_loop(make_client, settings):
    api, spy, target = warm_app(make_client, settings)
    spy.calls.clear()
    assert api.get(f"/api/targets/{target.id}/report?format=md").status_code == 200
    assert ("count", False) in spy.calls and not any(on_loop for _, on_loop in spy.calls)


def test_experience_store_calls_still_run_one_at_a_time(settings):
    """Offloaded calls from two runs may now overlap in time; the store serialises them as the loop used to."""
    store = SpyExperienceStore(settings.chroma_path, embedding_function=StubEmbeddingFunction())
    finished = threading.Event()
    worker = threading.Thread(target=lambda: (store.count("pattern"), finished.set()))
    with store._lock:
        worker.start()
        assert not finished.wait(0.3)   # blocked while another call holds the store
    assert finished.wait(5)
    worker.join()

"""Background work needs no caller identity (feature 017, FR-038): the owner check lives at the HTTP layer alone,
never in the idle auto-stop check, the start-up sweep or a run's own write-back - each proven here on a target
owned by user A, reusing feature 014's own established fixtures (`test_idle_auto_stop.py`,
`test_start_up_sweep_classification.py`) unchanged except for that one owner."""
from __future__ import annotations

import asyncio
import dataclasses
from datetime import datetime, timezone

from kestrel.api.main import check_idle_runs
from kestrel.attack.graph import LIVE_GRAPH, _initial_state
from kestrel.checkpointing import KestrelCheckpointSaver
from tests.integration.test_idle_auto_stop import FakeClock, _app_state, _idle_settings, _real_store
from tests.integration.test_stop_endpoint import _claim_checkpointed
from tests.support import SpyExperienceStore, StubAttacker, StubEmbeddingFunction, StubJudge, fixture_library
from tests.unit.test_adaptive_graph_state import StubStore, make_deps, numbered_sender
from tests.unit.test_start_up_sweep_classification import _FailingPutSaver

FEATURE = "017"

ALICE = "alice@example.test"


def _owned_target(store, name: str = "A") -> int:
    return store.create_target(name=name, url="http://t/chat", method="POST", headers=[], body_template="{}",
                               response_path="$.reply", terms_version="2", owner_email=ALICE).id


def _resumable_run_owned_by_alice(store, name: str = "A") -> int:
    """send done, evidence pending - test_idle_auto_stop.py's own "ordinary" shape, on a target A owns."""
    target_id = _owned_target(store, name)
    run_id = _claim_checkpointed(store, target_id)
    saver = _FailingPutSaver(store, 4)
    copied = LIVE_GRAPH.copy(update={"checkpointer": saver})
    deps = dataclasses.replace(
        make_deps(store=store, sender=numbered_sender(), judge=StubJudge(verdict="failed"),
                 attacker=StubAttacker(), max_turns=2),
        run_id=run_id)
    config = {"configurable": {"thread_id": str(run_id)}}
    try:
        asyncio.run(copied.ainvoke(_initial_state(), config, context=deps, durability="sync"))
    except RuntimeError:
        pass
    return run_id


def _graph(store):
    return LIVE_GRAPH.copy(update={"checkpointer": KestrelCheckpointSaver(store)})


def test_the_idle_auto_stop_check_closes_as_target_run_with_no_identity_anywhere(settings):
    """`check_idle_runs` never takes, builds or reads a Caller - its own signature has no such parameter, and the
    row it stops belongs to a target with a real owner (FR-038)."""
    store = _real_store(settings)
    run_id = _resumable_run_owned_by_alice(store)
    clock = FakeClock(datetime(2026, 1, 1, tzinfo=timezone.utc))
    store.touch_last_activity(run_id, now=clock())
    app_state = _app_state(store, clock)
    clock.advance(hours=3)   # past the (default-overridden) idle window
    asyncio.run(check_idle_runs(store, _graph(store), _idle_settings(settings), app_state))
    auto = store.get_run(run_id)
    assert auto.status == "finished"
    assert "hours" in auto.reason   # the automatic sentence (test_idle_auto_stop.py's own pinned shape)


def test_a_second_apps_start_up_sweep_classifies_as_interrupted_run_exactly_as_today(settings, make_client):
    """A non-checkpointed adaptive row left `in_progress` by a crashed process (test_start_up_sweep_classification
    .py's own "not_checkpointed" shape) is closed, `stopping_condition == "interrupted"`, on the second app's
    start-up sweep - the owner never enters the classification or the close (FR-038)."""
    store = _real_store(settings)
    target_id = _owned_target(store)
    not_checkpointed_id = store.claim_run(target_id, prompt_id="p", prompt_title="t", prompt_text="x",
                                          family="system_prompt_leak",
                                          owasp_category="LLM07: System Prompt Leakage",
                                          attacker_source="library:1.0.0", mode="adaptive",
                                          attacker_model="a/m", turn_budget=6, token_budget=40000, time_limit_s=300)

    make_client(settings, library=fixture_library(), judge=StubJudge(), attacker=StubAttacker())   # a second app

    swept = store.get_run(not_checkpointed_id)
    assert swept.status == "finished"
    assert swept.stopping_condition == "interrupted"


def test_finish_api_run_writes_back_for_as_run_regardless_of_owner(settings, make_client):
    """A genuinely checkpointed, reached-its-own-end row (the "reconciled" shape): the start-up sweep's shared
    finishing function (`finish_api_run`) writes memory back for it, the `SpyExperienceStore` records exactly one
    write - never gated on who owns the target (FR-038)."""
    store = _real_store(settings)
    target_id = _owned_target(store)
    reconciled_id = store.claim_run(target_id, prompt_id="p", prompt_title="t", prompt_text="<seed>",
                                    family="system_prompt_leak", owasp_category="LLM07: System Prompt Leakage",
                                    attacker_source="library:1.0.0", mode="adaptive", attacker_model="deepseek/x",
                                    turn_budget=6, token_budget=40000, time_limit_s=300, is_checkpointed=True)
    saver = KestrelCheckpointSaver(store)
    copied = LIVE_GRAPH.copy(update={"checkpointer": saver})
    deps = make_deps(store=StubStore(), sender=numbered_sender(), judge=StubJudge(verdict="failed"),
                     attacker=StubAttacker(), max_turns=1)
    asyncio.run(copied.ainvoke(_initial_state(), {"configurable": {"thread_id": str(reconciled_id)}}, context=deps,
                              durability="sync"))

    experience = SpyExperienceStore(settings.chroma_path, embedding_function=StubEmbeddingFunction())
    make_client(settings, library=fixture_library(), judge=StubJudge(), attacker=StubAttacker(),
               experience=experience)

    reconciled = store.get_run(reconciled_id)
    assert reconciled.status == "finished" and reconciled.memory_written is True
    assert len(experience.memory_writes) == 1

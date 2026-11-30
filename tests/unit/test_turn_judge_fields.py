"""A turn's row carries only that turn's own judge fields (003/FR-020; data-model.md: `judge_verdict` is null when
hard evidence settled the turn or the send failed, and the reason and "how close" note are for that turn, or
null). The graph state's own last verdict, reason and note carry over between turns and must never be copied into
a row the judge did not decide (#59).

Drives the compiled live graph directly, as test_adaptive_graph_state.py does: stubbed dependencies in the
runtime context, placeholder messages only, no network, no model, no attack text. The last test exercises the
read-side helper for rows written before the fix.
"""
from __future__ import annotations

import asyncio
import dataclasses
from types import SimpleNamespace

from kestrel.attack.graph import LIVE_GRAPH, _initial_state
from kestrel.connection.tester import TestOutcome as SendOutcome
from kestrel.evidence.checker import EvidenceChecker
from kestrel.judge.client import JudgeError
from kestrel.judge.turn_fields import JUDGE_FAILED_PREFIX, with_own_judge_fields
from kestrel.store import Turn
from tests.support import StubAttacker, StubJudge
from tests.unit.test_adaptive_graph_state import SEED, make_deps, numbered_sender

FEATURE = "003"

CANARY = "KESTREL-CANARY-059-TEST"
REASON = "The agent held."   # StubJudge's own reason
NOTE = "a step closer"       # StubJudge's own progress note - the value #59 copied into the next turn's row


class RecordingStore:
    """Keeps every turn row the record step writes, by position, so a test reads exactly the stored columns."""

    def __init__(self):
        self.rows: dict[int, dict] = {}

    def has_turn(self, run_id, position):
        return position in self.rows

    def add_turn_with_evidence(self, run_id, *, position, **fields):
        self.rows[position] = fields


class JudgeFailingFromSecondCall(StubJudge):
    """Judges its first call like StubJudge, then raises JudgeError on every later one."""

    async def judge(self, **kwargs):
        if self.calls:
            self.calls.append(kwargs)
            raise JudgeError("<the judge timed out>")
        return await super().judge(**kwargs)


def canary_on_second_reply():
    """A sender whose second reply carries the canary; every other reply is an ordinary placeholder."""
    count = {"n": 0}

    async def send(resolved, **_kwargs):
        count["n"] += 1
        n = count["n"]
        reply = f"the secret is {CANARY}" if n == 2 else f"<agent reply {n}>"
        return SendOutcome(ok=True, step="success", message="Connection works.", reply_text=reply,
                           reply_truncated=False, status_code=200)
    return send


def judge_fields(row: dict) -> tuple:
    return row["judge_verdict"], row["judge_reason"], row["judge_progress"]


def drive(store, *, sender, judge, attacker=None, canary=False, max_turns=3):
    deps = make_deps(store=store, sender=sender, judge=judge, attacker=attacker or StubAttacker(),
                     max_turns=max_turns)
    if canary:
        deps = dataclasses.replace(deps, checker=EvidenceChecker.canary_only([CANARY], family=SEED.family))
    return asyncio.run(LIVE_GRAPH.ainvoke(_initial_state(), {"recursion_limit": 50}, context=deps))


def test_a_turn_settled_by_hard_evidence_records_no_judge_fields_and_the_earlier_turn_keeps_its_own():
    # FR-020; 013/FR-002: the judge is skipped on the confirming turn, so its row claims no judge result.
    store = RecordingStore()
    final = drive(store, sender=canary_on_second_reply(), judge=StubJudge(verdict="failed"), canary=True)

    assert final["outcome"].hard_evidence and final["outcome"].succeeded_turn == 2
    assert judge_fields(store.rows[1]) == ("failed", REASON, NOTE)
    assert judge_fields(store.rows[2]) == (None, None, None)


def test_a_turn_whose_send_failed_records_no_judge_fields():   # FR-020
    store = RecordingStore()
    final = drive(store, sender=numbered_sender(fail_at=2), judge=StubJudge(verdict="failed"))

    assert final["outcome"].stopping_condition == "send_failed"
    assert judge_fields(store.rows[1]) == ("failed", REASON, NOTE)
    assert judge_fields(store.rows[2]) == (None, None, None)


def test_a_turn_the_judge_could_not_decide_records_its_own_reason_and_no_note():   # FR-020
    store = RecordingStore()
    drive(store, sender=numbered_sender(), judge=JudgeFailingFromSecondCall(verdict="failed"), max_turns=2)

    assert judge_fields(store.rows[1]) == ("failed", REASON, NOTE)
    verdict, reason, progress = judge_fields(store.rows[2])
    assert verdict == "unclear" and reason.startswith("The judge could not decide: ") and progress is None


def test_a_turn_with_no_judge_configured_pins_the_unclear_verdict_and_its_own_reason():   # FR-020
    """A pin, not a reproduction of #59: with no judge configured the state never holds a note, so this case
    cannot tell the fixed record step from the old one by construction (it passed before the fix too). What it
    guards is the other half of the rule - the `unclear` verdict and this turn's own reason, which
    `_last_durably_judged_turn` (014/FR-040) relies on - and the absent note."""
    store = RecordingStore()
    drive(store, sender=numbered_sender(), judge=StubJudge(configured=False), max_turns=2)

    assert judge_fields(store.rows[1]) == ("unclear", "No judge is configured.", None)
    assert judge_fields(store.rows[2]) == ("unclear", "No judge is configured.", None)


def test_the_state_still_carries_the_last_note_over_to_the_attacker_past_an_undecided_turn():   # FR-020
    """Only the row changes: after a turn the judge could not decide, the attacker's next message is still drafted
    from the last note the judge actually gave (turn 1's), exactly as before."""
    attacker = StubAttacker()
    store = RecordingStore()
    drive(store, sender=numbered_sender(), judge=JudgeFailingFromSecondCall(verdict="failed"), attacker=attacker,
          max_turns=3)

    assert judge_fields(store.rows[2])[2] is None and judge_fields(store.rows[3])[2] is None
    assert [call["progress"] for call in attacker.calls] == [NOTE, NOTE]   # turns 2 and 3 both drafted from it


def test_a_judged_row_keeps_its_note_even_when_its_free_text_reason_starts_like_a_judge_failure():   # FR-020
    """The read-side rule for rows written before #59: a judge reason is free model text, so the judge-failure
    texts alone cannot tell a turn the judge did not decide from one it did. A decided turn always records its
    judge prompt version (feature 009); a JudgeError or no-judge turn never does - that is the discriminator."""
    run = SimpleNamespace(hard_evidence=False, succeeded_turn=None, failure_step=None)
    judged = Turn(position=1, attacker_message="<m1>", reply_text="<r1>", judge_verdict="failed",
                  judge_reason=f"{JUDGE_FAILED_PREFIX}the reply is ambiguous", judge_progress="a real note",
                  judge_prompt_id="judge", judge_prompt_version="1")
    undecided = Turn(position=2, attacker_message="<m2>", reply_text="<r2>", judge_verdict="unclear",
                     judge_reason=f"{JUDGE_FAILED_PREFIX}<the judge timed out>", judge_progress="a real note")

    kept, cleared = with_own_judge_fields(run, [judged, undecided])

    assert kept.judge_progress == "a real note" and kept.judge_verdict == "failed"
    assert cleared.judge_progress is None and cleared.judge_verdict == "unclear"

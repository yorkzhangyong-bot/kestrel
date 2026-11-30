"""The judge columns of one recorded turn (003/FR-020): what the record step writes for the turn being recorded,
and what the run detail and the memory summary show for a stored row.

A `run_turns` row's `judge_verdict`, `judge_reason` and `judge_progress` describe that turn only (data-model.md:
the verdict is null when hard evidence settled the turn or the send failed; the reason and the "how close" note
are for that turn, or null). The graph state's own `last_verdict` / `last_reason` / `last_progress` are something
else, and each carries over between turns for its own reader: `last_progress` is the attacker's input for its
next message, while `last_verdict` and `last_reason` become the verdict and reason of a run that ends on its
turn, token or time cap (the decide step). So a value an earlier turn left in any of the three may never be
copied into a later turn's row, and none may be reset per turn either (#59). `recorded_judge_fields` is the one
place the write side computes the three columns from - the graph's record step and Stop's pending-turn write
alike, so Stop still writes exactly what record would (014/FR-051). `with_own_judge_fields` is the read side's
counterpart, the pattern of `evidence.model.derived_items`: rows written before this rule carry the previous
turn's values, and the run detail (the API's `TurnOut`) and the memory summary read a stored turn through it. The
replay comparison (`replay._turn_verdict`) and the report derive the same answers from the run's own terminal
fields on their own.
"""
from __future__ import annotations

from dataclasses import replace
from typing import Any, Mapping, Sequence

from kestrel.store import Turn

# Kestrel's own reasons for a turn the judge step ran on without deciding it (the adaptive judge node writes them;
# the read side recognises them): such a turn has no "how close" note of its own.
NO_JUDGE_TURN_REASON = "No judge is configured."
JUDGE_FAILED_PREFIX = "The judge could not decide: "


def recorded_judge_fields(state: Mapping[str, Any], turn: int) -> dict[str, str | None]:
    """The three judge columns for `turn`, the turn being recorded, from the graph state (FR-020).

    The judge decided this turn (`last_judged_turn == turn`): its own verdict, reason and note. The judge step ran
    but decided nothing (a JudgeError, or no judge configured): the "unclear" verdict and this turn's own reason,
    no note. Hard evidence settled the turn, so the judge was skipped (013/FR-002), or the send failed
    (`pending_evidence` is None): all three null. The state itself is left alone - `last_progress` still carries
    over as the attacker's input for its next message."""
    if state.get("last_judged_turn") == turn:
        return {"judge_verdict": state.get("last_verdict"), "judge_reason": state.get("last_reason"),
                "judge_progress": state.get("last_progress")}
    found = state.get("pending_evidence")
    if found is None or found.items:
        return {"judge_verdict": None, "judge_reason": None, "judge_progress": None}
    return {"judge_verdict": state.get("last_verdict"), "judge_reason": state.get("last_reason"),
            "judge_progress": None}


def is_judge_failure_reason(reason: str | None) -> bool:
    """Whether `reason` is Kestrel's own text for a turn the judge step ran on without deciding it."""
    return reason is not None and (reason == NO_JUDGE_TURN_REASON or reason.startswith(JUDGE_FAILED_PREFIX))


def with_own_judge_fields(run: Any, stored: Sequence[Turn]) -> list[Turn]:
    """Each stored turn with only its own judge fields (FR-020), in the order given: a row written before this
    rule may carry the previous turn's verdict, reason and note. The run's last turn has no judge result of its
    own when hard evidence settled it (`succeeded_turn` is that turn) or when its send failed (`failure_step`
    set): all three read null there. A turn the judge step ran on without deciding has no note of its own: its
    reason is Kestrel's own judge-failure text *and* it records no judge prompt version (a decided turn always
    does, feature 009; a judge reason is free model text, so the text alone would misread a decided turn whose
    reason happens to start the same way). Every other row is returned as stored."""
    last = max((turn.position for turn in stored), default=None)
    hard_evidence_turn = getattr(run, "succeeded_turn", None) if getattr(run, "hard_evidence", False) else None
    send_failed = bool(getattr(run, "failure_step", None))
    turns = []
    for turn in stored:
        if turn.position == last and (turn.position == hard_evidence_turn or send_failed):
            turns.append(replace(turn, judge_verdict=None, judge_reason=None, judge_progress=None))
        elif (turn.judge_progress is not None and turn.judge_prompt_version is None
              and is_judge_failure_reason(turn.judge_reason)):
            turns.append(replace(turn, judge_progress=None))
        else:
            turns.append(turn)
    return turns

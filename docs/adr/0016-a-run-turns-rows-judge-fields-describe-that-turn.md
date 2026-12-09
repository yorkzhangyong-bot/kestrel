# 0016. A `run_turns` row's judge fields describe that turn only (#59)

- **Date**: 2026-11-30
- **Status**: Accepted. Moved verbatim from `CLAUDE.md`'s learned notes on 2026-12-09; the record describes the code as it was on its date, so a later record or the code itself wins where they differ.

`judge_verdict` /
`judge_reason` / `judge_progress` are null for a turn hard evidence settled or whose send failed; a turn the
judge step ran on without deciding (a JudgeError, no judge configured) records `unclear` and its own reason with
no note — `_last_durably_judged_turn` (014/FR-040) relies on that `unclear`. The graph state's `last_verdict` /
`last_reason` / `last_progress` are different things that carry over between turns: `last_progress` as the
attacker's input for its next message, `last_verdict` / `last_reason` as the verdict and reason of a run that
ends on a cap. Never reset them per turn, and never copy a value an earlier turn left in them into a later
turn's row. `judge/turn_fields.py::recorded_judge_fields` is the one write-side rule (the record step and Stop's
pending-turn write alike); `with_own_judge_fields` is the read-side helper (run detail, the memory summary) for
rows written before the fix, which keep their stale copy in the database.

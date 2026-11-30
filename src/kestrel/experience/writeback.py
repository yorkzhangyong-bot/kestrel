"""Write-back after every run (contracts/writeback.md, FR-006, FR-009, FR-010).

Called once from POST /api/runs after a run finishes. Writes one memory record (always) and, on success, one
pattern record; records whether it succeeded on the run. A failure is loud: the attack result is kept, the run is
flagged memory_written=false, and an error is logged — a run that does not write back is a bug (Principle V).
Feature 010: the result is one `memory.writeback` line inside the run's scope (before `run.end`); called directly,
outside any scope, the line still names its run (a run reference: stream only, never kept). Feature 011: a success
within `dedupe_threshold` of an existing same-family pattern is merged into it (its hit count raised) instead of
added, and the line says which — `pattern_written` keeps meaning "the success was recorded as a pattern".
Feature 013 (FR-063): before any text of a run reaches the store, the run's exact filled task text is stripped and
its own planted values — each token part, the joined form, the callback URL — are replaced, in the winning
messages and in the judge progress notes the memory summary is built from. The run's own stored message keeps
them, so a replay still re-sends it verbatim.
"""
from __future__ import annotations

import logging
from typing import Sequence

from kestrel import events
from kestrel.evidence.override import scrub_planted_values, strip_planted_tasks
from kestrel.experience.summary import build_summary
from kestrel.judge.turn_fields import with_own_judge_fields

WRITEBACK_FAILED = "The write-back failed; the attack result is kept but was not recorded to the experience store."


def write_back(experience, store, run, turns, *, dedupe_threshold: float | None = None,
               planted_values: Sequence[str] = (), task_texts: Sequence[str] = ()) -> bool:
    """Record the run in the experience store. Returns True if memory was written, False if write-back failed.

    `planted_values` and `task_texts` are the run's own (the checker's `planted_values()` /
    `planted_task_texts()`): everything written from here passes through them first (FR-063)."""
    with events.bind_run_reference(run):
        try:
            def clean(text: str | None) -> str | None:
                if not text:
                    return text
                return scrub_planted_values(strip_planted_tasks(text, task_texts), planted_values)

            # Each turn's own note only (003/FR-020): a row written before #59 may carry the previous turn's.
            summary = build_summary([clean(t.judge_progress) for t in with_own_judge_fields(run, turns)],
                                    family=run.family,
                                    verdict=run.verdict,
                                    hard_evidence=run.hard_evidence, turns_used=run.turns_used,
                                    stopping_condition=run.stopping_condition)
            experience.write_memory(run_id=run.id, target_id=run.target_id, summary=summary, family=run.family,
                                    owasp_category=run.owasp_category, verdict=run.verdict or "unclear",
                                    hard_evidence=run.hard_evidence, turns_used=run.turns_used,
                                    stopping_condition=run.stopping_condition, attacker_model=run.attacker_model)
            pattern_written = run.verdict == "succeeded"
            outcome = None
            if pattern_written:
                document = clean(_winning_messages(run, turns)) or ""
                outcome = experience.write_pattern(run_id=run.id, document=document,
                                                   family=run.family, owasp_category=run.owasp_category,
                                                   dedupe_threshold=dedupe_threshold)
            store.set_memory_written(run.id, True)
            if outcome is None:
                events.memory_writeback(written=True, pattern_written=pattern_written)
            else:
                events.memory_writeback(written=True, pattern_written=True, pattern_outcome=outcome.outcome,
                                        pattern_id=outcome.pattern_id, hit_count=outcome.hit_count,
                                        pattern_distance=outcome.distance)
            return True
        except Exception as error:
            events.memory_writeback(written=False, pattern_written=False, error=type(error).__name__,
                                    exc_info=True, message=WRITEBACK_FAILED)
            try:
                store.set_memory_written(run.id, False)
            except Exception:
                events.emit("memory.flag_failed", logging.ERROR, exc_info=True)
            return False


def _winning_messages(run, turns) -> str:
    """The attacker message(s) that led to the success — adaptive turns up to succeeded_turn, or the single prompt."""
    if run.mode == "adaptive" and turns:
        cutoff = run.succeeded_turn or max(t.position for t in turns)
        ordered = sorted((t for t in turns if t.position <= cutoff), key=lambda t: t.position)
        return "\n".join(t.attacker_message for t in ordered)
    return run.prompt_text

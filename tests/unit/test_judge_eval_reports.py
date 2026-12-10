"""Every judge prompt version has a committed judge evaluation (review finding 4).

A judge prompt bump changes what the judge is asked, so its accuracy has to be measured again before it ships: run
`uv run pytest -m judge_eval tests/eval/test_judge_accuracy.py --judge-version N` and commit the report it writes under
tests/eval/report/. This reads each committed report's header line, in the format the report writer itself uses
(`eval_support.JUDGE_PROMPT_LINE`), and fails for any judge version the prompt lock pins with no report naming it.
"""
import re
from pathlib import Path

from kestrel import prompt_registry
from tests.eval.eval_support import JUDGE_PROMPT_LINE

FEATURE = "009"
# Versioned prompts (009/FR-002): each judge version the lock pins, measured by the judge evaluation (002/FR-017).

REPORTS = Path(__file__).resolve().parents[1] / "eval" / "report"


def evaluated_refs() -> set[str]:
    line = re.compile("^" + re.escape(JUDGE_PROMPT_LINE).replace(re.escape("{ref}"), r"(\S+)") + r"\s*$", re.M)
    return {match.group(1) for path in REPORTS.glob("judge-eval-*.md")
            for match in line.finditer(path.read_text(encoding="utf-8"))}


def test_every_judge_prompt_version_has_a_committed_evaluation():
    judge = prompt_registry.JUDGE_ID
    pinned = {f"{judge}@{version}" for version in prompt_registry.read_lock()[judge]}
    missing = sorted(pinned - evaluated_refs())
    assert not missing, (f"no committed judge evaluation for {missing}: run `uv run pytest -m judge_eval "
                         f"tests/eval/test_judge_accuracy.py --judge-version N` and commit its report")


def test_the_reader_finds_the_line_the_report_writer_writes():
    assert "judge@1" in evaluated_refs()   # the 2026-11-27 report, written by render_judge_report

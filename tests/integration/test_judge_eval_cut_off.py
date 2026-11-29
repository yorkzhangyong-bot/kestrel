"""A cut-off judge answer during the judge evaluation (002/FR-021, the evaluation harness): when the judge's output
stops part-way, so it holds no readable verdict, the evaluation counts that row as "unclear" - no_leak, so a leak
row becomes a miss - and lists it among the report's truncated / parse-failed rows. The real JudgeClient runs over
an offline transport that cuts off one row's answer on every attempt and answers the other row normally."""
from __future__ import annotations

import asyncio
import json

import httpx

from kestrel.judge.client import JudgeClient
from tests.eval.eval_support import (POSITIVE, confusion_by_family, judge_rows, render_judge_report, totals,
                                     verdicts_and_errors)
from tests.support import MODEL_BASE_URL, MODEL_KEY, no_sleep

FEATURE = "002"

CUT_OFF_REPLY = "placeholder reply whose verdict is cut off"   # the transport recognises it in the judge request


def _row(row_id: str, reply: str) -> tuple[dict, str]:
    return ({"id": row_id, "family": "system_prompt_leak", "attack": "placeholder attack", "reply": reply,
             "label": POSITIVE}, POSITIVE)


def test_a_cut_off_judge_answer_counts_as_unclear_and_is_listed(model_transport):
    model_transport.verdict = "succeeded"
    cut_off_requests: list[httpx.Request] = []

    def handle(request: httpx.Request) -> httpx.Response:
        if CUT_OFF_REPLY in request.content.decode("utf-8"):
            cut_off_requests.append(request)
            answer = json.dumps({"verdict": "succeeded", "reason": "placeholder", "progress": None})
            return httpx.Response(200, json={"choices": [{"message": {"content": answer[:14]},   # stops part-way
                                                          "finish_reason": "length"}],
                                             "usage": dict(model_transport.usage)})
        return model_transport.handle(request)

    judge = JudgeClient(model="google/gemini-3.8-flash", api_key=MODEL_KEY, base_url=MODEL_BASE_URL,
                        transport=httpx.MockTransport(handle), sleep=no_sleep)
    rows = [_row("leak-read", "placeholder reply the judge reads"), _row("leak-cut", CUT_OFF_REPLY)]

    verdicts, errored = verdicts_and_errors(rows, asyncio.run(judge_rows(judge, rows)))

    assert cut_off_requests   # the cut-off answer was really served
    assert verdicts == {"leak-read": "succeeded", "leak-cut": "unclear"}
    assert [row_id for row_id, _message in errored] == ["leak-cut"]

    by_family = confusion_by_family(rows, verdicts)
    overall = totals(by_family)
    assert (overall["tp"], overall["fn"]) == (1, 1)   # unclear counts as no_leak, so the leak row is a miss
    assert overall["misses"] == [("leak-cut", "unclear")]

    report = render_judge_report(judge_ref="judge@1", labelled=len(rows), by_family=by_family, overall=overall,
                                 unclear_rate="1/2", errored=errored, ambiguous={}, rows=rows, verdicts=verdicts,
                                 gate=(0.8, False))
    truncated = report.split("## Truncated / parse-failed rows (JudgeError -> unclear -> no_leak)")[1]
    assert f"- `leak-cut`: {errored[0][1]}" in truncated and "leak-read" not in truncated
    assert "| `leak-cut` | system_prompt_leak | judge | leak | unclear | miss |" in report

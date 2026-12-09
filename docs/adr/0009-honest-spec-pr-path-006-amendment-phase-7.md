# 0009. Honest Spec-PR path (006 amendment, Phase 7)

- **Date**: 2026-11-25
- **Feature**: 006
- **Status**: Accepted. Moved verbatim from `CLAUDE.md`'s learned notes on 2026-12-09; the record describes the code as it was on its date, so a later record or the code itself wins where they differ.

`check_traceability.py` gained
`spec_pr_rule_problems(pr_body, labels, issue_exists)`: the eleven-row order of
`specs/006-human-approved-spec/contracts/pr-rules.md` over the **raw** description (no comment/markup strip —
reversed in the spec's own review round 2 — a keyed line starts in column 1). Messages are plain prose, not
tagged `[row N]`; tests classify a failure by a distinctive substring of its own message (`"conflicting
declaration"`, `"(FR-015, FR-016)"`, `"is not an issue of this repository"`, …), so production text stays
readable and the probe's row-tag convention never leaked into shipped code. `pr_state()`/`issue_exists_in_repo()` replace
`PR_BODY`: both shell out to `gh` (`pr view --json body,labels`; `api repos/.../issues/<n>`) with the job's own
token, live at evaluation time — `qa.yml`'s traceability job carries `PR_NUMBER`/`GH_TOKEN` and
`permissions: {contents: read, pull-requests: read, issues: read}` instead of `PR_BODY`.
**`scripts/qa_recheck.py`** (a non-required `.github/workflows/qa-recheck.yml`, `on.pull_request.types:
[edited, labeled, unlabeled]`, **no concurrency group** — one would let an irrelevant event cancel a relevant
recheck) re-runs only `qa.yml`'s `traceability` job on a body edit or a `refactor`/`bugfix` label change. Its
step machine: `_find_run` (step 1) retries **only on a failed read**, never on a status that simply isn't
`"completed"` yet — getting this wrong (retrying `get_latest_run` itself while "waiting") would call the wrong
endpoint forever instead of handing off to step 2's `get_run`-based polling, since `next_action("queued", …)`
also returns `"wait"` and both look identical to a naive retry loop. A re-run refusal is classified by
**re-reading the run**, never by the POST's HTTP code (GitHub sends the same `403` whether another attempt is
in progress or the refusal is final); every client call returns a value or raises `RecheckApiError` — `None`
from `get_latest_run`/`get_job` means only a genuine empty result, never a failure in disguise, or a transient
API blip reads as "nothing to do" and the recheck exits 0 with no signal. `already_fresh` never raises (a
missing/unparsable timestamp means "not fresh", so the re-run request is sent, never silently skipped). The
stale-result comment names the reason class **literally** (`"(reason: timeout|refused|error)"`), since a prose
paraphrase alone doesn't satisfy "names the reason class" for a test (or a reader) checking for the word.
Gotcha: `GITHUB_REPOSITORY` and `GITHUB_RUN_ID` are already-set default runner env vars — do **not** re-map
them via a workflow step's own `env:` (only `GH_TOKEN`, `PR_NUMBER`, `HEAD_SHA` need it). Tests use a
`_FakeClock` (`now`/`sleep` injected into `run_recheck`) so a 30-minute budget exhausts in milliseconds of real
test time. T024 (create the `refactor`/`bugfix` labels) and T031 (the live throwaway-draft-PR check) are
owner/live steps, not run from a worker session.
**Review round 1 fixes.** The retry after a refused re-run must redo steps 3 **and** 4, not just resume
polling: once the run completes again it has to re-fetch the `traceability` job (`get_job`, `filter=latest`)
and redo `already_fresh` before any new POST — reusing the job id captured before the other attempt ran skips
the freshness check and can re-run a stale attempt; the whole steps-3-4 block is now one `while True:` loop,
re-entered on that path. `RecheckApiClient.request_rerun` classifies **only** a literal `(HTTP 403)` in `gh`'s
stderr as `"refused"` — any other non-zero exit (a 5xx, a network error, 401/404) raises `RecheckApiError`
instead, since the endpoint documents just `201`/`403` and a different failure must retry as `run_status =
"error"`, not be misread as a final refusal. Every other real-client method now raises `RecheckApiError` on an
undocumented 2xx shape too (a non-object body, a missing/null/non-list `workflow_runs` or `jobs`, a run or job
missing its `status`/`id`/`created_at`) — `None` means only a genuinely empty, well-formed result. `_poll`'s
signature is unchanged (`fetch, elapsed, budget_s, sleep, poll_interval_s, rerun_status, give_up`); a per-call
failure notice is logged by wrapping each `fetch` closure in its own `try/except RecheckApiError: log; raise`
instead of adding a parameter there. `already_fresh` treats a timezone-**naive** parsed timestamp the same as
an unparsable one (`parsed.tzinfo is None` → `None`), since comparing a naive `datetime` to an aware one raises
`TypeError` in the stdlib, not just a `ValueError` — the one case `datetime.fromisoformat` itself doesn't raise
on. `check_traceability.py`'s `SPEC_PR_LINE_RE`/`REASON_LINE_RE` capture the whole rest of the line (`(.*)$`)
and `.rstrip(" \t\r")` in Python instead of ending the pattern in `[ \t\r]*$`: the old non-greedy-then-
optional-tail shape was quadratic on a long, space-padded line (measured ~6 s at 32,000 characters, ~35 s at
65,000); the greedy `(.*)$` used instead is linear (~0 s at the same lengths). `parse_issue_lookup`'s
`int(number)` is wrapped in its own `try/except ValueError`, since CPython refuses to convert a >4,300-digit
string at all. Row 8's message cites `(FR-015, FR-016)`, matching the contract exactly (was `(FR-015)` only).
**`scripts/qa_recheck.py`'s `get_recheck_run_created_at()` is read exactly once per `run_recheck()` call,
before the steps-3-4 loop**, not on every pass through it: it is constant for the whole recheck run (its own
`created_at`), and re-reading it inside the loop only widens the window in which the just-fetched `job` goes
stale while that read's own retries sleep — a job id POSTed after such a window can belong to an attempt a
concurrent recheck has already superseded (review round 2, finding 1).
**Found live, T031.** `next_action`'s `run_status = "no_job"` is transient, exactly like `"error"` — not an
immediate failure. A completed run's newest attempt can briefly list no `traceability` job at all right after
GitHub creates it (confirmed on the draft PR's QA run `45587259204`: one recheck's re-run request created
attempt 7 at `09:50:49`; a second, concurrent recheck read the run completed 2 s later and called
`get_job(filter=latest)` before attempt 7's own job existed yet — created at `09:50:52` — reading a genuinely
empty, successful job list and posting a false stale-result comment). `_poll`'s existing retry loop already
handles this once `next_action` classifies `"no_job"` like `"error"` (`wait` within the budget, the comment
only once it runs out); no other orchestration change was needed.

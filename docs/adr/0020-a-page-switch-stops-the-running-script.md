# 0020. A page switch stops the running script; a finished run is not a recorded run (#89 to #94)

- **Date**: 2026-12-20
- **Feature**: 016 (the console's run list), with the browser suite of 011 and 016
- **Status**: Accepted

Six browser tests failed after the write-back moved off the event loop (PR #83): retrieval-controls 1, 2, 4, 5 and
6, and ui-redesign 20. On one machine the five retrieval-controls tests failed 13 runs of 15 against master and
passed 15 of 15 with only the API swapped to the commit before #83. One of the six findings is a console bug and
the other five are test bugs; #83 only made them visible.

- **A page switch stops the running script (#89, #90).** Streamlit's `runner.fastReruns` is on by default: a rerun
  request, which is what a page switch is, stops the running script at its next element and starts the new page's
  script at once. A runner that is blocked in an API call (a run, replay, resume, stop or decision) loses whatever
  it does after the call once a later element is reached: the spinner clearing itself is that element. The runners
  reloaded the run list and the targets after the spinner, so a run that finished while the user was on another
  page never showed in that session: Results said "0 runs" until a target change or a browser reload. The console
  now re-reads the loaded target's runs on every page load (`refresh_runs`, from `bootstrap`). It re-keys the Runs
  table only when the row order changed, the reason `reload_runs` re-keys it (review round 1, finding 3), so a list
  whose rows only changed state keeps the table's selection. Each runner also records its result and drops the
  stale caches inside the spinner, before its exit. Keep any state an action must leave behind ahead of the first
  element that follows its request. The offline seam is a fake `st.spinner` whose exit calls `st.stop()`, which
  makes the same stop request a page switch does (`tests/integration/test_ui_run_list_refresh.py`).
- **A finished run is not yet a recorded run (#91 to #93).** Since #83 the write-back runs in a worker thread, so
  `GET /api/runs/{id}` answers `finished` while `memory_written` is still `null` and the kept log has no
  `memory.writeback` or `run.end` line yet: 0.5 to 1.3 s on a laptop. The contracts allow it (004: `null` means not
  yet attempted; 010: the log answers the lines kept so far). A client that reads the recorded run waits for
  `memory_written` to be set and for `run.end` in the log, as retrieval-controls' `runFromUi` now does. Before #83
  the blocked event loop held every request until the write-back was done, which is why the tests passed then.
- **A banner check can pass on the previous run's banner (#92).** A second run with the same verdict leaves the
  banner unchanged, so `toHaveText('confirmed')` passes before the console has shown the second run. Wait for the
  run view to show the run's own id first (`KestrelApp.shownRunId`).
- **The browser suite shares one database across workers (#94).** CI runs it on two workers against one API, and
  the fixture names targets `QA 002 <millisecond timestamp>-...`, so name order is creation order. The Experiments
  target picker defaults to the first target by name: another worker's earlier target, whenever one exists. A test
  never relies on a default that other targets can change; it selects its own target.

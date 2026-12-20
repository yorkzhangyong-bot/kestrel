# Architecture decision records

Each record holds one feature's design facts or one lesson: what was decided, why, and the gotchas found on the
way. They began as the "Learned notes" section of `CLAUDE.md` and moved here verbatim on 2026-12-09, so that
`CLAUDE.md` stays a short index (review finding 5). A record describes the code as it was on its date: a later
record, or the code itself, wins where they differ. The per-feature specs under `specs/` remain the source of truth
for requirements.

## Index

- [0001](0001-prompt-registry-009-after-the-pr-19-review.md) 2026-11-13 — **Prompt registry (009, after the PR #19 review)**: every model-facing prompt is a versioned file under `src/kestrel/prompts/`; bump it with `scripts/bump_prompt.py`, and the lock guard fails an edit without a bump.
- [0002](0002-structured-logging-and-tracing-010.md) 2026-11-13 — **Structured logging and tracing (010)**: JSON lines only through `kestrel.events` and its `CATALOGUE` allow-list, the run scope and the kept run log, opt-in OTLP tracing and the SDK's gotchas.
- [0003](0003-retrieval-controls-011.md) 2026-11-16 — **Retrieval controls (011)**: the distance floor and dedupe threshold in the store's `l2` space, the one retrieval path, the write-back merge, the model stamp and the offline stub's distance scale.
- [0004](0004-retrieval-controls-011-independent-review-fix.md) 2026-11-17 — **Retrieval controls (011), independent-review fix**: an added pattern gets a uuid id; `runs.id` is AUTOINCREMENT (the v9 rebuild) and SQLite's rebuild gotchas.
- [0005](0005-regression-replay-012.md) 2026-11-19 — **Regression replay (012)**: outcomes from per-turn results, the winning-turn rule, no experience-store access, batch semantics and schema v10.
- [0006](0006-openrouter-zdr-guardrail-blocks-the-target-model.md) 2026-11-21 — **OpenRouter ZDR guardrail blocks the HS-code target's own model (infra, not a Kestrel bug)**: a 502 at the connection test is the account's guardrail, not a regression; probe a model with a `tools` array.
- [0007](0007-behavioural-evidence-013-part-1.md) 2026-11-24 — **Behavioural evidence (013), part 1**: one `EvidenceChecker`, the override token and its insertion points, the unsafe-output pattern set, FR-063 scrubbing and schema v11.
- [0008](0008-graph-typed-state-refactor-no-behaviour-change.md) 2026-11-24 — **Graph typed state (refactor, no behaviour change)**: graphs compiled once, per-run values in a frozen runtime context, reducer-appended state, LangGraph typing gotchas.
- [0009](0009-honest-spec-pr-path-006-amendment-phase-7.md) 2026-11-25 — **Honest Spec-PR path (006 amendment, Phase 7)**: the Spec-PR rule's refactor/bugfix path, `scripts/qa_recheck.py` and the GitHub API facts it depends on.
- [0010](0010-langgraph-checkpointer-resume-stop-idle-auto-stop.md) 2026-11-26 — **LangGraph checkpointer, resume/Stop, and idle auto-stop (014, part 1)**: the per-app checkpointed graph, the execution lease, Stop never resumes the graph, run classification, idle auto-stop and schema v12.
- [0011](0011-the-approve-node-014-part-2.md) 2026-11-26 — **The approve node (014, part 2)**: "Ask before each turn" as an approve node, the decision endpoint, and the fault-injection put numbers it shifted.
- [0012](0012-streamlit-selectbox-round-trips-formatted-label.md) 2026-11-26 — **Streamlit's selectbox round-trips the formatted label (found live against PR #57)**: never change a selectbox's labels between passes; the attention cue is a caption.
- [0013](0013-evaluation-harness-the-retrieval-half-no-spec.md) 2026-11-28 — **Evaluation harness: the retrieval half (no spec)**: score by concept, seed k relevant patterns per family, query every distinct golden text.
- [0014](0014-the-ci-quality-gate-was-masked.md) 2026-11-28 — **The CI quality gate was masked**: a gate step piped into `tee` needs `pipefail`; the quality job sets `shell: bash`.
- [0015](0015-streamlit-ui-redesign-part-1-016-pages-persistence.md) 2026-11-30 — **Streamlit UI redesign, part 1 (016): pages, persistence, the status bar**: an entry point plus file pages (never a `pages` folder), AppTest gotchas, persisted widgets, one run selection, the four HTML sites.
- [0016](0016-a-run-turns-rows-judge-fields-describe-that-turn.md) 2026-11-30 — **A `run_turns` row's judge fields describe that turn only (#59)**: per-turn judge fields versus the graph's carried-over state; `recorded_judge_fields`.
- [0017](0017-streamlit-ui-redesign-part-2-016-run-view-labels.md) 2026-12-01 — **Streamlit UI redesign, part 2 (016): the run view, the labels, the Results and Experiments extras**: one verdict vocabulary, the HTML badge, the banner and run-view rules, the runs table selection, the heat map and the browser suite's locators.
- [0018](0018-login-and-per-user-targets-017.md) 2026-12-02 — **Login and per-user targets (017)**: the API as identity authority, dependencies before body validation, 404-alike visibility, schema v13, the demo guard and count, the AppTest identity seam.
- [0019](0019-external-review-round-1.md) 2026-12-09 — **External review, round 1**: seven findings and their fixes; version literals go stale, the judge's JSON cue, offloading, the floor sweep.
- [0020](0020-a-page-switch-stops-the-running-script.md) 2026-12-20 — **A page switch stops the running script; a finished run is not a recorded run (#89 to #94)**: the console re-reads the run list on every page load, runners keep their bookkeeping inside the spinner, e2e waits for `memory_written` and `run.end`, tests never rely on a shared default.

## Adding a record

Take the next number and a short, lower-case, hyphenated name: `NNNN-what-it-is-about.md`. Start with a title line
(`# NNNN. Title`) and three facts — **Date**, **Feature** (when it belongs to one), **Status** (Accepted, or
Superseded by NNNN) — then the record itself: the context, the decision and its reasons, and the gotchas, in plain
prose. Never put attack text, a secret or an email address in a record (`CLAUDE.md`'s hard rules). Add a one-line
entry to this index and to the one in `CLAUDE.md`, in the same commit as the change it records.

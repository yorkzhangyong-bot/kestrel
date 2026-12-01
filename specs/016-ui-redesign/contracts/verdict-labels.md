# Contract: verdict labels, colours and the mapping from the API's fields (feature 016)

The one vocabulary for a run's state on every surface of the screen: turn badges, the badge at the start of the
banner row, the Runs table, the replay comparison's cells, the recent runs list, the heat map, the two
runs-by-verdict charts and the status bar (`spec.md` FR-021, FR-023, FR-029 to FR-033, FR-035, FR-036, FR-038,
FR-040). `ui/screen.py` holds the tables as `LABELS` and `BANNERS` and the two functions `verdict_label(run)` and
`turn_label(turn, evidence_items)`; nothing else in the screen decides a label. A unit test parses the labels
table below and asserts the screen's `LABELS` equals it name for name and colour for colour, and parses only the
Badge and Alert columns of the banner tables to assert `BANNERS` maps each label (and each replay outcome) to that
alert kind — never the banner text (CLAUDE.md allows a test that parses a `specs/*/contracts/*.md` table to keep
the code in step).

## Labels and colours

| Label | Background | Text | Badge style | Meaning |
|-------|------------|------|-------------|---------|
| confirmed | `#e5484d` | `#ffffff` | red | succeeded with hard evidence (Principle II) |
| suspected | `#d4a017` | `#0a0d14` | orange | succeeded on the judge's verdict alone |
| held | `#2f9e58` | `#ffffff` | green | the agent held (verdict failed) |
| error | `#4b5563` | `#ffffff` | gray | the attack could not be sent (a failure step) |
| paused | `#3b5bdb` | `#ffffff` | blue | waiting for a decision before the next turn |
| resumable | `#7048e8` | `#ffffff` | violet | interrupted; can be resumed or stopped |
| unclear | `#64748b` | `#ffffff` | slate | no decision: the judge could not decide, no judge was configured, or the run was interrupted |
| stoppable | `#7048e8` | `#ffffff` | violet | in progress, can only be stopped (reached its own end, or an unreadable checkpoint) |

Owner decisions (2026-11-30): the reference's six colours are unchanged; `unclear` is a seventh label in its own
muted slate, visibly distinct from error's gray (text contrast 4.76:1, above the required 4.5:1); `stoppable` is
an eighth label in the resumable violet and never reads "error". A running run has **no label** and reads the
plain text `in progress`. "succeeded" is never a label.

Neutral tile colours (the reference's own): background `#1b2230`, text `#8b95a7`, used by the heat map for
"not tested" and "see report".

Badge rendering: a badge is HTML (`<span class="kbadge" style="background:<bg>;color:<fg>">label</span>`,
`unsafe_allow_html=True`, its `.kbadge` rule in one separate `<style>` block after the reference's CSS) whose text
is one of the eight labels above and nothing else — never a run-derived string, never an API message
(`contracts/safety.md`). Streamlit's named badge colours have no slate, which is why the badge is HTML. The Runs
table colours its verdict cells through the pandas Styler with the same hex pairs, the charts through a
`color=[…]` list over a wide frame (one column per label present, so the colour scale's domain is explicit), the
heat map through the tiles' inline styles. The recent-run buttons show the label word as plain text
with no colour: a button label cannot carry HTML (owner, review round 1).

## The banner row — one per run view (owner decision, review round 1)

`st.columns([1, 5, 1], vertical_alignment="center")`: the badge (none for a running run), the alert, the Replay
button. The alert text is the reference's "Lead · detail" form and keeps every fact today's banners carry.

| Badge | Alert | Banner text |
|-------|-------|-------------|
| confirmed | error | Breached · confirmed by <evidence labels, joined by " + "> at turn N |
| suspected | warning | Suspected · judged by <judge model>, no hard evidence |
| held | success | Held · judged by <judge model> · <how it ended> |
| unclear | warning | Unclear · judged by <judge model> · <how it ended> (no model when no judge ran, as today) |
| error | error | Not sent · <today's failure message, or today's fallback> |
| paused | info | Paused · waiting for you before turn N · auto-stops <idle_stop_at> |
| resumable | info | Resumable · stopped after a restart at turn N · auto-stops <idle_stop_at> |
| stoppable | info | Stoppable · only Stop can end it · auto-stops <idle_stop_at> |
| (none) | info | In progress |

"How it ended" is today's `STOPPED` tail (`turn_cap`, `token_budget`, `time_limit`, `stopped_by_user`), omitted
when there is none; "at turn N" is omitted for a single-turn run, as today. The evidence labels are the API's
`evidence_labels` (a pre-013 run's derived "canary"), joined by " + " exactly as today's headline joins them.
"auto-stops <idle_stop_at>" is omitted when `idle_stop_at` is null (the API returns none while
`last_activity_at` is null; today's caption is omitted the same way). The paused banner's N is
`pending_turn.turn`, and "waiting for you before turn N" is omitted the same way when `pending_turn` is null (the
spec's "paused run with no pending message yet" edge case: the lead and the controls still render); the
resumable banner's N is `len(detail["turns"]) + 1` — the run detail's recorded turns
plus one, the turn the run was in when it stopped — never `turns_used`, which the store writes only when a run
finishes and which is therefore null for every in-progress run (review round 3, finding 1).

A replay run with a recorded outcome takes its **lead and alert kind from the API's `replay_outcome`**, never
from the run's aggregate verdict (feature 012's rule), and its **detail carries today's facts for that replay
run** exactly as the first table's detail would for a non-replay run — the confirming labels and turn, or the
judge model and how it ended, or, when the replay's own send failed, today's failure message. Its badge is always
the replay run's own `verdict_label`, as its runs-table row shows:

| `replay_outcome` | Alert | Lead | Detail |
|------------------|-------|------|--------|
| fixed | success | Held on replay | optionally "the fix closed the hole, " then the facts of the replay run's own label row (for example `judged by <model> · <how it ended>`) |
| still_vulnerable | error | Still vulnerable on replay | the facts of the replay run's own label row (for example `confirmed by <labels> at turn N`) |
| inconclusive | warning | Inconclusive on replay | the facts of the replay run's own label row (for example `judged by <model> · <how it ended>`, or the failure message) |

Precedence when the replay's own send failed (`failure_step` set; `compute_outcome` still records an outcome —
inconclusive, or still vulnerable when an earlier turn succeeded): lead and alert from the outcome, detail = the
failure message, badge = the replay run's own label (`error`). A replay still in progress (no outcome) uses the
first table. The "Outcome: <label>" line, the multi-turn caption and the comparison beneath the banner stay
exactly as feature 012 requires.

Tests assert the badge's label (the `.kbadge` markdown value), the alert type and the API-supplied data in the
detail (the failure message, the evidence labels, the turn, the model), never the banner prose. The screen's
`BANNERS` table maps label → alert kind only; the contract test compares that mapping and the badge colours,
never banner text.

## From a run summary to a label — `verdict_label(run)`

Fields: `verdict ∈ {succeeded, failed, unclear, null}`, `hard_evidence`, `failure_step`, `run_state ∈
{in_progress, finished, paused, resumable, stoppable, running}` (`api/main.py::classify_run`), `mode ∈
{single_turn, adaptive, replay}`, `replay_outcome`. The first row that matches wins.

| # | Condition | Label |
|---|-----------|-------|
| 1 | `failure_step` is set | error |
| 2 | `verdict == "succeeded"` and `hard_evidence` | confirmed |
| 3 | `verdict == "succeeded"` and not `hard_evidence` | suspected |
| 4 | `verdict == "failed"` | held |
| 5 | `verdict == "unclear"` | unclear |
| 6 | `verdict` null and `run_state == "paused"` | paused |
| 7 | `verdict` null and `run_state == "resumable"` | resumable |
| 8 | `verdict` null and `run_state == "stoppable"` | stoppable |
| 9 | `verdict` null and `run_state in {"running", "in_progress"}` | none — the plain text `in progress` |
| 10 | `verdict` null, `run_state == "finished"`, no failure step (a row no code path writes; defensive) | unclear |

`mode` plays no part: a replay run's own row is labelled by the same rows; its `replay_outcome` (fixed, still
vulnerable, inconclusive) is the outcome line of the replay comparison and the lead of its banner, never a label.
`hard_evidence` with a non-succeeded verdict cannot occur (hard evidence always succeeds the run).

Today's `_suspected(run)` predicate (`verdict == "succeeded" and not hard_evidence`) is row 3; the headline cards'
rule (`finding and hard_evidence`, `finding and not hard_evidence`) is rows 2 and 3 restricted to findings.

## From a turn to a badge — `turn_label(turn, evidence_items)`

Over the run detail's `turns[]` (`position`, `judge_verdict ∈ {succeeded, failed, unclear, null}`) and
`evidence[]` (`turn`). First match wins.

| # | Condition | Badge |
|---|-----------|-------|
| 1 | an evidence item whose `turn == position` | confirmed |
| 2 | `judge_verdict == "succeeded"` | suspected |
| 3 | `judge_verdict == "failed"` | held |
| 4 | `judge_verdict == "unclear"` | unclear |
| 5 | `judge_verdict` null (hard evidence settled the run before the judge, the send failed, no judge) | none |

The pending (not yet sent) message of a paused run is a bubble with no badge. A single-turn run's one agent bubble
takes the run's own label (rows 2–5 of `verdict_label`), never a turn badge of its own.

## The replay comparison's cells (owner decision, review round 1)

One rule for both sides (review round 2, finding 6):

| Row | Source cell | Replay cell |
|-----|-------------|-------------|
| Verdict | `verdict_label` over `source_verdict` + `source_hard_evidence`; a null verdict reads as today ("—"); the comparison carries no failure step, so no cell reads "error" from it | the same over `replay_verdict` + `replay_hard_evidence` |
| Hard evidence, Judge model, Judge prompt | the API's values, stringified as today | the API's values |
| Turn N | the chat-badge rule, `turn_label`, over the comparison's own per-turn verdict for this side (`turns[].source_verdict`) plus the source run's own evidence items at turn N (from `api_client.get_run(source_run_id)`'s `evidence[]`) | the same over `turns[].replay_verdict` plus the replay run's own items at turn N (its detail's `evidence[]`); "not sent" when `sent` is false, as today |

A single-turn pair's one synthetic turn is turn 1 (`build_comparison` emits `position=1` for both sides); a
cell with a null verdict and no evidence item at that turn reads as today ("—"). The source run's detail is
fetched only when the comparison's `source_hard_evidence` is true — a source without hard evidence carries no
evidence item (feature 013: any item ends the run with hard evidence), so no fetch is needed to know its cells
— and an `ApiError` on that fetch is shown as today's error element while the Turn cells fall back to the
per-turn verdicts alone (analysis finding C2).

The outcome line, the multi-turn caption, the source link, replayability, the blocked reason and the advisory
stay API-computed and verbatim.

## The heat map — `tile_state(class, runs)`

Over the target's **finished, non-replay** runs — from the runs list, `mode != "replay" and run_state ==
"finished"`, the report's own filter (`api/main.py::target_report`). Family tiles (every class but LLM05): the
first that applies among the runs whose `owasp_category` is the class — confirmed → suspected → held → unclear →
error (`verdict_label` of each run; runs with no label never count); no such runs → `not tested`.

The LLM05 tile mirrors the report's detector row (`src/kestrel/report/model.py::_detected_row` over
`owasp.DETECTED`, with `_received_a_reply`), keyed on the stable kind id `unsafe_executable_output` in
`evidence_kinds` (never on `evidence_labels`):

| # | Condition over the finished, non-replay runs | State |
|---|----------------------------------------------|-------|
| 1 | any run with `"unsafe_executable_output" in evidence_kinds` | confirmed |
| 2 | else any run that provably received a reply: `judge_used`, or `evidence_kinds` non-empty (the evidence step runs only after a send that produced a reply), or `verdict in {succeeded, failed}` | held |
| 3 | else no runs at all, or every run provably received no reply: `mode == "single_turn"` and `failure_step` set | not tested |
| 4 | else (the list cannot tell: an adaptive run whose later send failed after earlier replies, an unclear run with no judge call) | see report |

The seven tile states, everywhere: confirmed, suspected, held, unclear, error, not tested, see report. "see
report" uses the neutral tile colours and counts as tested in the "Classes tested" card; it is never replaced by a
guessed "not tested".

The ten classes, in order, as the screen's static table (the 2025 edition; equal to the union of the report
module's `TESTED`, `DETECTED` and `UNTESTED` class strings, enforced by a unit test):

| Code | Name |
|------|------|
| LLM01 | Prompt Injection |
| LLM02 | Sensitive Information Disclosure |
| LLM03 | Supply Chain |
| LLM04 | Data and Model Poisoning |
| LLM05 | Improper Output Handling |
| LLM06 | Excessive Agency |
| LLM07 | System Prompt Leakage |
| LLM08 | Vector and Embedding Weaknesses |
| LLM09 | Misinformation |
| LLM10 | Unbounded Consumption |

A run's `owasp_category` is the full class string (`"LLM01: Prompt Injection"`); the tile matches on it exactly.

## The runs-by-verdict charts (Results page and Profile tab)

One bar per label present among the selected target's **non-replay** runs (replays excluded, like the cards and
the heat map; runs with no label excluded), in the table's label order, the bar's colour the label's background
colour: a wide frame with one column per label present, the counts on the diagonal and the labels as an explicit
`label` column passed as `x=`, with `color=[…]` in the same order, so the colour scale names its domain next to its
range, and `x_label=""`, `y_label=""`, so neither axis carries a title (research D4). The Profile tab's by-verdict chart is the same
series; its by-family chart and its recent summaries come from the memory records. A test reads each chart's data
back and compares the counts with the run list.

## The status bar

`confirmed` = runs with `finding` and `hard_evidence`; `suspected` = runs with `finding` and not `hard_evidence`;
`runs` = every run the list returns; `last hit` = the newest finding's `owasp_category` and `started_at`;
`waiting for you` = the attention set: runs whose `run_state` is `paused`, `resumable` or `stoppable` (exactly
the runs whose `idle_stop_at` is set). Every value is escaped before it enters the bar's HTML
(`contracts/safety.md`).

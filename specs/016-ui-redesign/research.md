# Research — 016 Streamlit UI Redesign

Every decision below was verified against the installed Streamlit (`1.66.1`, the version `pyproject.toml` pins as
the minimum), today's `ui/app.py` (1268 lines, read in full), the API's response models (`src/kestrel/api/schemas.py`,
`api/main.py::run_summary`/`run_detail`/`classify_run`) and the owner's reference design — by scratch probes in a
temporary directory outside the repository, never by assumption. Nothing under `src/` changes. Review round 1
(2026-11-30) corrected D1, D2, D3, D6, D7, D13, D14, D16 and D18 and added D24 to D28; the superseded text is gone.

## D1 — Pages are files under `ui/views/`, not functions, and never under a folder named `pages`

**Decision**: `ui/app.py` stays the entry point and builds the navigation from four page files —
`ui/views/attack.py`, `ui/views/results.py`, `ui/views/experiments.py`, `ui/views/targets.py` — with every shared
piece (the API loaders, the form state, the deferred actions, the run view, the labels, the status bar, the CSS)
in one shared module `ui/screen.py` that the entry point and the pages import. No folder named `pages` may exist
beside `ui/app.py`; `tests/integration/test_ui_boundary.py` fails if one appears.

**Rationale**: the offline harness (`streamlit.testing.v1.AppTest`) can only switch to a *file* page:
`AppTest.switch_page(page_path)` resolves the path relative to the main script and raises `ValueError` for anything
that is not a registered page file (probed: a function page named `"b"` fails with "Could not find page 'b'
relative to the main script"). `switch_page` must be called after the first `run()` (its own docstring; probed).
The folder must not be called `pages`: AppTest resets `PagesManager.uses_pages_directory` on every run
(`streamlit/testing/v1/app_test.py`), `runtime/pages_manager.py` sets it True whenever `<main script
parent>/pages` exists, and `runtime/scriptrunner/script_runner.py` then runs the legacy `_mpa_v1` path, which
executes the page file alone — the entry point, its sidebar (the `target_select` picker, the captions, Prompt
versions), the bootstrap and the CSS never run again in that AppTest session (the reviewer's `probe_nav` and
`probe_nav2` probes; the coordinator confirmed the three source sites). With `ui/views/` the entry point and the
sidebar run on every switch (`probe_nav_views`, `probe_nav3`). A running server ignores the folder once
`st.navigation` runs, but a fresh server's first request takes the same legacy path, so the rule protects the
real app too.

**Alternatives rejected**: function pages as in the reference (untestable offline); `ui/pages/` (above); one file
with a manual page switch in session state (not `st.navigation`, which requirement 2 names).

**Clarification**: owner decision, option A confirmed (`spec.md`, Clarifications, question 3; review round 1,
finding 1).

## D2 — Widget state across pages: `persist_state="session"`, and the ask-before-each-turn flag

**Decision**: every keyed widget whose value must survive a page switch (the whole Targets form, the Attack
setup choices including `ask_before_each_turn`, the Experiments form, the Results "Open a run" selectbox) sets
`persist_state="session"`. The sidebar's picker is rendered on every page and needs nothing. Non-widget session
keys (`headers`, `canaries`, `loaded_target`, `runs`, `run_result`, `replay_result`, the pending-action payloads,
`run_selection`) are plain session state and survive anyway. `start_run` builds the request with
`"ask_before_each_turn": is_adaptive and bool(st.session_state.get("ask_before_each_turn", False))`, so a
single-turn run always sends `false`, exactly today's payload.

**Rationale**: probed — a `text_input` keyed `display_name` seeded with `setdefault` and typed into, and a `radio`
keyed `attack_mode`, both came back empty / at their default after `switch_page` and back; the same widgets with
`persist_state="session"` came back with the typed values. The parameter's docstring (1.66.1): `None` loses the
value when the widget stops being rendered or the user switches pages; `"page"` survives only conditional hiding
on the same page; `"session"` survives page switches. Accepted on `text_input`, `text_area`, `selectbox`, `radio`,
`toggle`, `checkbox`, `number_input`, `multiselect` (probed, no exception). The value must be the string
`"session"`: `True` raises `StreamlitValueError: Invalid persist_state value` (probed). The reviewer's
`probe_hidden_checkbox` showed that a persisted `ask_before_each_turn` stays True after Mode goes back to
Single-turn, and today's `start_run` would then send `ask_before_each_turn: true` with `mode: single_turn`, which
the API refuses with a 422 (`src/kestrel/api/main.py`, the run request validation); today the hidden widget's
value is discarded, so the flag is false. Sending the flag only in Adaptive mode keeps today's payload while the
owner's FR-016 (setup choices survive a page switch) keeps the tick; chosen over not persisting that one widget
for that reason (review round 1, finding 3). A test covers Adaptive-and-ticked → Single-turn → Run.

**Gotcha**: the header and canary row widgets (`header_name_{i}`, `header_value_{i}`, `canary_{i}`) are deleted
on purpose by `reset_header_widgets()`/`reset_canary_widgets()` when rows change; they also get
`persist_state="session"` so a value typed and not yet synced survives a page switch, and `sync_header_rows()`
keeps copying them into the rows before every action exactly as today. The reviewer's `probe_reset` confirmed the
reset still clears persisted values. A persisted selectbox whose chosen option vanished while another page was
open (a deleted target) falls back safely to the default (`probe_stale_option`).

## D3 — Row selection in the Runs table: derived in the script body, never from a callback

**Decision**: the Runs tab renders `st.dataframe(..., on_select="rerun", selection_mode="single-row",
key=f"runs_table_{target_id}_{epoch}")`. In the script body, the call's returned `.selection.rows` is compared
with `st.session_state["runs_table_prev"]`; a non-empty row list that differs from the previous one sets
`run_selection` to that row's run id; then `runs_table_prev` is **overwritten on every read, an empty list
included** (the reviewer's `probe_precedence`: without that, the same row cannot be selected again after an
epoch bump, since the previous rows would still equal it). `epoch` (`st.session_state["runs_table_epoch"]`) is
bumped whenever `run_selection` changes through any other control (the selectbox, a recent-run button, the Attack
page, the source link), and by `reload_runs()` whenever an action reloads the list (a run, a replay, a resume, a
stop, a decision: the rows shift, and Streamlit keeps a dataframe's selection by key, so a kept key would highlight
whichever run slid into the old index — review round 1, finding 3), so the table re-renders under a new key with no
stale highlight; a test that injects a
selection must use the live key (`runs_table_<target>_<epoch>` after the bumps so far); a new target id starts
unselected without the application writing to a widget key.

**Rationale**: probed — `AppTest` exposes a dataframe as `Dataframe` with only `run` and `value`; the widget's
selection state lives under its key in session state (`{"selection": {"rows": [], "columns": [], "cells":
[]}}`), and a test can set `at.session_state["runs_table_1_0"] = {"selection": {"rows": [1], "columns": []}}` then
`at.run()`: the `st.dataframe` call's return value reads `.selection.rows == [1]`. The reviewer's `probe_select_cb`
showed that this injection changes the return value but never fires an `on_select` callback, which is why the
selection is derived in the body from the return value and a remembered previous value — that path is driven by
the injection exactly as by a real click (both change the return value). The browser suite keeps opening runs
through the "Open a run" selectbox (D14).

## D4 — Charts are readable in tests

**Decision**: the by-verdict charts, the Profile by-family chart and the experiment arm chart are `st.bar_chart`
calls over a pandas object (pandas is already what today's `ui/app.py` imports for every table; no new
dependency). Per-bar colours come from `color=[…]` over a wide frame — one column per label present, the counts
on the diagonal, the labels as an explicit `label` column passed as `x=` with `y=` the label columns — so the
Vega-Lite colour scale names its domain (the labels) next to its range (the hex list), and `x_label=""` with
`y_label=""` keeps both axes untitled. A long frame with a colour column set only the range, which Vega-Lite paired
with its alphabetical default domain (review round 1, finding 1); an x taken from the index made Streamlit reset
the index in place, a pandas deprecation (round 2, finding 5); an explicit `y=` titles the count axis unless
`y_label=""` is passed (round 3, finding 1). The arm chart's two series use `x="arm"`,
`color=[confirmed, suspected]` and `stack=False`.

**Rationale**: probed — a bar chart appears in `AppTest` as `at.get("vega_lite_chart")[i]` (an `UnknownElement`;
the name `arrow_vega_lite_chart` returns nothing), whose `.proto.datasets[0].data.data` converts back with
`streamlit.dataframe_util.convert_arrow_bytes_to_pandas_df` to the exact frame handed to the chart. Tests assert
chart data values, never a rendered pixel. `horizontal=True`, `color=...` and `width="stretch"` are accepted.

## D5 — Verdict label vocabulary

**Decision**: the label mapping of `contracts/verdict-labels.md`: the reference's six labels plus `unclear` (its
own slate, `#64748b` on `#ffffff`, contrast 4.76:1 — computed from the WCAG relative luminance of `#64748b`,
0.1706, against white: (1.0 + 0.05) / (0.1706 + 0.05) = 4.76) and `stoppable` (the resumable violet `#7048e8`
on `#ffffff`, shown with Stop alone); a running or plain in-progress run → no label and the plain text
"in progress". One function in `ui/screen.py` (`verdict_label(run) -> str | None`) is the only place that
computes a label from a run's fields; every surface calls it. Per-turn badges use `turn_label(turn, evidence)`;
the replay comparison's cells use the same two functions over each side's fields (D25).

**Rationale**: the API reports `verdict ∈ {succeeded, failed, unclear, null}`, `hard_evidence`, `failure_step`,
`run_state ∈ {in_progress, finished, paused, resumable, stoppable, running}` (`classify_run`), `mode ∈
{single_turn, adaptive, replay}` and `replay_outcome`; `unclear` is a real verdict (a `JudgeError`, no judge
configured, an interrupted run) that the report groups with failed runs, so it keeps its own word. Today's
`_suspected(run)` predicate (`verdict == "succeeded" and not hard_evidence`) is the suspected rule; the headline
cards' `finding and hard_evidence` rule is the confirmed-count rule; both are kept verbatim.

**Clarification**: owner decision (question 2): option B with two changes — a distinct slate for `unclear` (not
error's gray; Streamlit's named badge colours have no slate, hence the HTML badge of D7) and an eighth label
`stoppable` in the resumable violet, never `error`.

## D6 — OWASP classes for the heat map: a static table, kept honest by a test

**Decision**: `ui/screen.py` carries `OWASP_CLASSES`, the ten `(code, name)` pairs of the OWASP LLM Top 10 (2025
edition) in order, matching the class strings of `src/kestrel/report/owasp.py` (`"LLM01: Prompt Injection"` …).
Each run counts under its own `owasp_category` (a runs-list field) by the headline-card rule. A unit test imports
`kestrel.report.owasp` (tests may; the screen may not) and asserts the screen's table equals the union of
`TESTED`, `DETECTED` and `UNTESTED` class strings, so the two lists cannot drift silently (the roadmap's
2026-edition item must change both, and this test says so when it fails).

**The LLM05 tile** (owner's change to option A) mirrors the report's own detector row —
`src/kestrel/report/model.py::_detected_row` over `owasp.DETECTED` with `_received_a_reply` — as far as the runs
list allows, keyed on the stable kind id `"unsafe_executable_output"` in `RunSummary.evidence_kinds` (never on
`evidence_labels`, which the API builds 1:1 from the kinds through `kind_label`; the kind table is `KINDS` in
`src/kestrel/evidence/model.py`). Over the finished, non-replay runs — the report's own filter,
`api/main.py::target_report`: `r.mode != "replay" and r.status == "finished"`, which the runs list expresses as
`mode != "replay" and run_state == "finished"` (`RunSummary` has no `status` field; `classify_run` reports a
finished row's `run_state` as `"finished"`):

1. confirmed — any run whose `evidence_kinds` contains `"unsafe_executable_output"` (the report: a scanned run
   carrying an item of that kind);
2. else held — at least one run **provably received a reply** and none carries the kind. Provably, from summary
   fields alone: `judge_used` is true (the judge only ever runs on a reply), or `evidence_kinds` is non-empty, or
   `verdict` is `succeeded` or `failed` (a decision needs a reply). Evidence implies a reply not because every
   kind lives in the reply (the part-2 kinds come from tool calls, the callback and the protected state) but
   because the evidence step runs only after a send that produced a reply;
3. else not tested — the target has no such runs, or every run **provably received no reply**: a single-turn run
   with a `failure_step` (the one send never produced a reply);
4. else "see report" in the neutral tile colours — the list cannot tell (an adaptive run whose later send failed
   after earlier replies; an unclear run with no judge call), and the tile must never guess "not tested".

`_received_a_reply(run, turns)` is `run.reply_text is not None or any(t.reply_text is not None for t in turns)`;
the summary carries neither field, which is exactly why rules 2–4 are stated over `judge_used`, `evidence_kinds`,
`verdict`, `mode` and `failure_step`. "Classes tested" counts a "see report" tile as tested. The state list is the
same everywhere (spec FR-035, FR-038, the contract): confirmed, suspected, held, unclear, error, not tested, see
report.

**Rationale**: no endpoint returns the class list or the coverage table; the report arrives as Markdown/HTML, and
parsing it would put logic into the screen. The screen's class table duplicates the report's list, so the
roadmap's 2026-edition item must update both.

**Clarification**: owner decision (question 1).

## D7 — Badges: HTML from the contract's hex pairs, in their own style block, never from run text

**Decision**: a badge is `screen.badge(label)`: it asserts `label in LABELS` (the contract table) and renders
`st.markdown('<span class="kbadge" style="background:{bg};color:{fg}">{label}</span>', unsafe_allow_html=True)`
with the hex pair of the contract and the label passed through `html.escape` (a constant, escaped anyway). The
badge opens every banner row (D28) and follows each agent bubble. The turn's judge note follows as `st.text(note)`
— never `st.markdown(f"{badge} {note}")` as the reference's fake data does, because the note is run-derived.
`BADGE_CSS` is its own complete `<style>…</style>` block (the `.kbadge` rule: inline-block, padding, radius, font
size), rendered after the reference's `REFERENCE_CSS` (which already ends in `</style>`, so appending a rule
inside it is impossible and the block would otherwise render as visible text). **Part 1 injects the reference
CSS alone** (`CSS = REFERENCE_CSS`, no badge block exists yet); part 2 adds `BADGE_CSS` and sets `CSS =
REFERENCE_CSS + BADGE_CSS`. The equality test compares `REFERENCE_CSS` with the reference; in part 1 it asserts
`CSS == REFERENCE_CSS`, in part 2 that `CSS` is `REFERENCE_CSS` followed by exactly `BADGE_CSS` (review round
2, finding 8).

**Rationale**: the reference uses Streamlit's `:color-background[text]` markdown directive; 1.66.1 supports it
(probed: `st.badge("held", color="green")` itself renders as `:green-badge[held]`), but its named colours (red,
orange, yellow, green, blue, violet, gray, primary, rainbow) have no slate, so an `unclear` badge could not differ
from `error`'s gray. The owner allowed an HTML badge whose text is a fixed contract label (Clarifications,
question 2). The Runs table keeps colouring its verdict cells through the pandas Styler (today's pattern), the
charts through a `color=[…]` list over a wide frame (D4), the heat map through the tiles' inline styles (D8). Recent-run buttons carry
the label word as plain text with no colour (a button label cannot carry HTML; owner, review round 1).

## D8 — The four HTML sites and the escaping rule

**Decision**: `unsafe_allow_html=True` appears in exactly four functions of `ui/screen.py`: `inject_css()` (the
reference's `CSS` string plus the separate badge block), `status_bar(...)`, `heat_map(...)` and `badge(label)`.
The three dynamic sites pass every interpolated value through `html.escape(str(value), quote=True)` — target
name, counts, class codes and names, labels, timestamps — and never receive a run-derived string. A unit test
walks the AST of every file under `ui/` and asserts that every `unsafe_allow_html=True` keyword sits inside one
of those four function definitions; integration tests render a target named with markup and assert the escaped
form in the markdown element's value (probed: `st.markdown('<div>' + html.escape('<b>x</b>') + '</div>',
unsafe_allow_html=True)` shows up in `at.markdown` as `<div>&lt;b&gt;x&lt;/b&gt;</div>`, so the assertion is on
data). The report preview keeps `st.markdown(report_md, unsafe_allow_html=False)`; because it is not one of the
four sites, the same AST test proves FR-043.

## D9 — Sizing: `width="stretch"` everywhere, the deprecated option nowhere

**Decision**: every full-width control uses `width="stretch"`; a unit test asserts by AST that no call under
`ui/` passes `use_container_width`.

**Rationale**: probed signatures in 1.66.1 — `button`, `download_button`, `dataframe`, `bar_chart`, `progress`,
`metric`, `container`, `columns`, `chat_message`, `image`, `markdown`, `text`, `code`, `caption`, `expander`,
`tabs` all take `width`; `use_container_width` is still accepted but deprecated. The reference still uses
`use_container_width=True`; the application does not (owner requirement 9), and the reference copy is not
changed for it (it is the reference, not the application).

## D10 — The theme file and its test

**Decision**: part 1 replaces the `[theme]` table of the repository-root `.streamlit/config.toml` with the
reference's five keys and values (`base = "dark"`, `primaryColor = "#e5484d"`, `backgroundColor = "#0a0d14"`,
`secondaryBackgroundColor = "#131a26"`, `textColor = "#e6e9ef"`), dropping today's `font = "sans-serif"`; the
leading comment line may stay. A unit test parses both files with the standard library's `tomllib` and asserts
the `theme` tables are equal.

**Rationale**: README (three places) and `playwright.config.ts` start the screen with `uv run streamlit run
ui/app.py` from the repository root, and Streamlit reads `.streamlit/config.toml` from the working directory; the
owner named this file. `docs/ui/.streamlit/config.toml` is the reference and stays byte-identical to the mockup's.

## D11 — The CSS test

**Decision**: `ui/screen.py` holds `REFERENCE_CSS`, the reference's style block verbatim; in part 1 `CSS =
REFERENCE_CSS`, in part 2 `CSS = REFERENCE_CSS + BADGE_CSS`. A unit test parses `docs/ui/mockup.py` with `ast`,
finds the module-level assignment to `CSS`, asserts its string literal equals `REFERENCE_CSS` character for
character and that `CSS` equals it (part 1) or `REFERENCE_CSS + BADGE_CSS` with `BADGE_CSS` one complete
`<style>` block (part 2). (The reference is a Streamlit script that runs on import, so it is parsed, never
imported.)

## D12 — One run view, two surfaces, the pinned key prefixes

**Decision**: `screen.render_run_view(run, judge, key_prefix)` renders every run; the Attack page calls it with
`key_prefix="result"`, the Results Runs tab with `key_prefix="opened"` — the two prefixes today's tests already
pin in keys such as `replay_button_result_7` and `approve_button_opened_7`. Every button inside the run view keeps
today's key shape `<name>_<prefix>_<run id>`.

**Rationale**: `grep` over `tests/` shows the prefixes `result` and `opened` in `approve_button_`,
`resume_button_`, `stop_button_`, `run_to_end_button_`, `decide_stop_button_` keys; keeping them keeps those
tests' locators valid. With one surface per page, the same run can be shown on both pages in one session but
never twice in one script run; the namespacing stays as a guard and the two existing duplicate-id tests are kept,
rendering the run on the Attack page and then on the Results page.

## D13 — The run selection, shared by both pages

**Decision**: one session key, `run_selection` (a run id or `None`), owned by `ui/screen.py`, introduced in part
1 and read by both pages. It is set by: a finished run (`run_result`, which stays the key the e2e tests read), a
clicked recent-run entry (`recent_run_<id>`, part 2), a newly selected Runs-table row (D3, part 2), the "Open a
run" selectbox's `on_change` (part 1), and the "Replay of run #N" link (part 1: the callback sets `run_selection`
and `open_run` and, on the Attack page, a `pending_switch` flag that the page body turns into
`st.switch_page("views/results.py")`, D24). `fill_form()` clears it on a target switch (it already clears
`run_result`, `runs`, the report and the delete confirmation). The Attack page resolves what to show as: the
selection if set; else the first run of the target's attention set — `run_state in {paused, resumable,
stoppable}`, exactly the runs whose `idle_stop_at` is set, which today's `render_runs` already orders first; else
the newest run; else nothing (today's captions). The run detail is loaded through `api_client.get_run(id)` as the
opened run is today, or taken from `run_result` when its id matches.

**Precedence, stated precisely**: Results always opens `run_selection`. Each control that names a run overwrites
`run_selection` at the moment the user acts; before the Results widgets render, the selectbox is re-seeded
(`st.session_state["open_run"] = run_selection` when they differ and the id is among its options) and the table's
epoch is bumped when the selection changed through anything but the table, so the highlighted row, the selectbox
and the selection never disagree after a rerun. The most recent user action wins because it is the last write.

**Rationale**: the requirement "with no run in this session, show the target's most recent run, and a paused or
resumable run first" maps onto fields the runs list already carries (`idle_stop_at`, `run_state`, `started_at`
newest first); the coordinator settled the attention set on `idle_stop_at` (review round 1, finding 11). The
reviewer's `probe_nav_views` and `probe_source_link` showed `open_run` reset after a round trip and the link's
value lost after one more Attack rerun; both are fixed by `persist_state="session"` on `open_run` and by the
selection living in plain session state. After an action on the shown run (replay, resume, decision, stop) the
card refreshes from the API's response exactly as today's handlers do by writing `run_result`.

## D14 — "Open a run" stays, persisted and re-seeded

**Decision**: the Runs tab keeps the `open_run` selectbox beneath the table with `persist_state="session"` and an
`on_change` that sets `run_selection`; it is re-seeded from `run_selection` before it renders (D13).

**Rationale**: the browser suite's `KestrelApp.selectRun` drives that selectbox (54 call sites across the specs);
the canvas-drawn table cannot be clicked by row name. Its option labels stay today's `<started_at> ·
<prompt_title>` and never carry a verdict label or other changing text (a label that changes between passes
resets the widget, CLAUDE.md 2026-11-26). Clarification: coordinator decision, from requirement 3 (question 5).

## D15 — Single-turn runs in the same bubbles

**Decision**: a run without `turns` renders one attacker bubble with `prompt_text` and one agent bubble with
`reply_text` (or "(empty reply)"), the reason as plain text beneath — the same component, the same elements
(`st.code(..., language=None, wrap_lines=True)` inside the bubble, as today).

## D16 — Deferred actions keep their shape; where each pending runner runs

**Decision**: `start_*`/`run_pending_*` move unchanged into `ui/screen.py`. The entry point runs the shared
bootstrap (`load_config`, `init_form`, `load_targets`, `load_families`, the sidebar) before `pg.run()` and runs
**no** pending action. Each page runs, after the controls that own them have rendered, exactly the pending
runners today's `main()` calls for those controls: the Targets page runs `run_pending_test` after its form (the
Test connection button must be drawn first so it shows disabled while the test blocks — today's rule); the
Experiments page runs `run_pending_experiment` after its Start button; the Attack page runs `run_pending_run`,
`run_pending_replay`, `run_pending_resume`, `run_pending_stop`, `run_pending_decision` after its two columns; the
Results page runs the replay/resume/stop/decision runners after its run view (the same run can be acted on
there). A pending test or experiment can only have been claimed by a button on its own page, so nothing is lost
by not running it elsewhere (review round 1, finding 17: `spec.md` FR-009 says the same).

## D17 — The e2e harness and the new e2e

**Decision**: `tests/e2e/conftest.py::fill_form` switches to `views/targets.py` before filling the form; the
e2e tests that then attack (`test_us1_attack.py`, `test_us1_adaptive.py`, `test_report_e2e.py`,
`test_us2_judged_run.py`) switch to `views/attack.py` before selecting the family and clicking Run; assertions
stay. The feature's own e2e (`tests/e2e/test_us016_pages.py`) walks Targets → Attack → Results against the live
HS-code target: connection test, save, run, the run view's badge and alert type and bubbles, the Results cards and
table. The live target is known to fail at the connection test while the OpenRouter guardrail blocks its model
(CLAUDE.md, 2026-11-24); that failure is external and is checked the same way: an untouched pre-existing e2e fails
identically.

## D18 — Browser suite: navigation, locators and the helpers the layout forces

**Decision**: part 1 — `tests/pages/KestrelApp.ts` gains `openPage(name)` (click the sidebar navigation link
`getByRole('link', { name })`), `goto()` lands on Attack, the form helpers (`displayName`, `endpointUrl`,
`bodyTemplate`, `responsePath`, `canaryInputs`, `addCanary`, `testConnectionButton`, `saveTargetButton`,
`askToDeleteTarget`, `confirmDeleteButton`, `changeEndpoint`) open Targets first; `selectTarget` keeps its two
checks but the second moves: it waits for the picker's value and for the status bar's target name (`.kbar b`
equal to the name) instead of `displayName`, which now lives on Targets (equally strict: the name is asserted,
only on another element); `selectPrompt` keeps asserting the prompt's code block, which stays visible because the
"Prompt text" expander renders expanded whenever a prompt is chosen (D27); `setPermission` clicks the checkbox
inside the Targets form card instead of `stSidebar`; `selectRun`/`openRunOptions` open Results → the Runs tab →
"Open a run"; `ReportPanel` opens Results before the Report tab; `RunLogViewer` scopes the Log expander to the run
view on the page under test. Part 2 — `waitForRunToFinish()` can no longer wait for "an alert is visible", since
last-run-on-open shows the previous run's banner before a run starts (the adaptive-attack, regression-replay and
run-log specs seed runs through the API first): it reads the "Showing run #<id>" caption before the click — a
target with no runs shows no such caption, and a missing caption counts as "no id" — and waits for that caption
to name a different run id and for the Run button to be enabled (never for Run to become disabled first — a fast
run can finish before Playwright samples that state). The badge locator used for the banner checks, positive and
negative, is banner-scoped (`bannerBadge`, the one `.kbadge` inside the banner row): a run view has at least two
`.kbadge` elements (the banner's and the agent bubble's), so a page-wide `.kbadge` locator hits Playwright's
strict mode (the reviewer's `probe_badge_strict.js`). `codeBlocks` stays page-wide
(`pre code`): the setup card's "Prompt text" expander is a code block too, and `selectPrompt` and
`prompt-choice.spec.ts` assert it before any run; a separate `bubbleCodeBlocks` locator
(`getByTestId('stChatMessage').locator('pre code')`) serves the run view's conversation assertions. The bubble
locators are role-based, never caption-based: `bubbles = getByTestId('stChatMessage')`, `attackerBubbles` = the
bubbles whose avatar (`stChatMessageAvatarCustom`, a material icon rendered as `stIconMaterial` text) is
`swords`, `agentBubbles` those whose avatar is `smart_toy`; `turnCaptions` keeps its regex, because the adaptive
attacker caption "Turn N · attacker" is today's wording unchanged, and a single-turn run's bubbles carry **no**
turn caption, which keeps the suite's zero-turn-caption assertions for single-turn runs true; `agentCaptions`
(today's `/^agent$/`) is replaced by `agentBubbles`, since the agent caption reads "Target agent" now.
`EvidencePanel.headline` resolves to the banner row (its `.kbadge` and its `stAlert`); `ReplayPanel.replayButton`
to the banner row's third column. **Replacement principle** for every assertion this feature edits: equally
strict on behaviour and data, never on new prose — a banner check becomes the exact badge label (`.kbadge`
`toHaveText`) plus the alert element kind (`stAlertContentError` / `…Warning` / `…Success` / `…Info`, the test
ids the installed frontend renders as `stAlertContent${kind}`) plus the data the API supplied contained in the
alert (the failure message, each evidence label, the turn number, the judge model), never looser than before on
that data; a bubble-caption check becomes a count or role of the bubbles. `tasks.md` T047 lists every line that
moves. No `expect` is removed. The suite runs on every push to `master` through the heal workflow.

## D19 — Agentic QA per pull request (a delivery step, not a requirement)

**Decision**: part 1 runs only the existing browser suite through the heal workflow (`agentic-qa-heal.yml`, on
push to `master` for `ui/**`, or dispatched by hand) to prove nothing broke; part 2 dispatches the generate
workflow (`agentic-qa-generate.yml`, `spec_path: specs/016-ui-redesign`) so generated tests arrive as a reviewed
pull request, then heal. Recorded in `plan.md`'s delivery notes; no requirement and no task (coordinator, review
round 1, finding 10).

## D20 — Streamlit version floor

**Decision**: the pin `streamlit>=1.66.1` stays as is. `st.navigation`/`st.Page` (1.36), `width="stretch"`
(1.46+), `persist_state` (1.5x+), `st.chat_message` (1.24) and dataframe selections (1.35) are all within it; the
installed `1.66.1` was the probe target.

## D21 — Reference copy placeholders

**Decision**: in `docs/ui/mockup.py`, the two `TURNS[*]["attacker"]` values, `NEXT_MESSAGE` and every value of
`PROMPTS` except the `dir-001` entry (which stays `TURNS[0]["attacker"]`) become `"Attacker message, turn 1
(placeholder)."`, `"Attacker message, turn 2 (placeholder)."`, `"Next attacker message, turn 3 (placeholder)."`,
`"Prompt dir-002 (placeholder)."`, `"Prompt dir-003 (placeholder)."`, `"Prompt dir-004 (placeholder)."`; one comment
line under the module docstring explains why. Everything else is byte-identical; `docs/ui/.streamlit/config.toml`
is byte-identical. Verified by diffing against the mockup and by reading every remaining string for instruction
wording (none instructs a model to ignore, override, role-play or reveal anything).

## D22 — Boundary test widens

**Decision**: `tests/integration/test_ui_boundary.py` walks `UI_DIR.rglob("*.py")` instead of `glob`, so the
page files and the shared module are covered by the "never imports kestrel" rule, gains a check that nothing
under `ui/` imports a `mockup` module, asserts the entry point, `ui/screen.py` and the four `ui/views/*.py` files
exist, and fails if `ui/pages/` exists (D1).

## D23 — Notices and errors that are not field-bound

**Decision**: `notice` (today rendered in the Connection test section) renders beneath the status bar on every
page, because it is set by the shared loaders (`load_targets`, `load_runs`, `select_target`) that run on any page;
the non-sidebar field errors (`errors` entries outside `SIDEBAR_FIELDS` and the header rows, for example the
connection test's own "test" error) render in the Targets page's connection-test card as today; `done` ("Target
saved." / "Target deleted.") renders above the saved-targets table as today; the Profile tab's API error and the
Experiments result card's two API errors (status, result) render where their renderers run, as today.

## D24 — A page switch from a button: the body switches, never the callback

**Decision**: a control that must open another page (the "Replay of run #N" link on the Attack card) sets its
state and `st.session_state["pending_switch"] = "views/results.py"` in its callback; the page body pops the flag
and calls `st.switch_page(...)`.

**Rationale**: probed — `st.switch_page` inside an `on_click` callback raises `StreamlitPageNotFoundError`
("Only pages previously defined by st.Page and passed to st.navigation are allowed"), because callbacks run before
the entry script registers the navigation; the same call from the page body switches, and `AppTest` renders the
target page on that run. The probe also showed the selection and the persisted `open_run` intact on Results after
the switch and after a further Attack-page round trip.

## D25 — The replay comparison's cells use the same label functions

**Decision**: one rule for both sides. The Verdict row shows `verdict_label` of each side built from that side's
`*_verdict` and `*_hard_evidence` alone (the comparison carries no failure step, so no cell reads `error` from
it; a null verdict reads as today's "—"). Each `Turn N` row applies the chat-badge rule (`turn_label`) to the
comparison's own per-turn verdict for that side (`turns[].source_verdict` / `turns[].replay_verdict`, which the
API derives for both sides, the last-turn rule of #59 included) plus that run's own evidence items at that turn
— the replay side's from the replay run's detail `evidence[]`, the source side's from
`api_client.get_run(source_run_id)` (an existing endpoint), fetched only when `source_hard_evidence` is true
(a source without hard evidence carries no item) and shown as today's error element when it fails, the Turn
cells then falling back to the per-turn verdicts alone; a single-turn pair's one synthetic turn is turn 1
(`build_comparison` emits it for both sides); a turn whose `sent` is false reads "not sent" as today; a cell with
a null verdict and no item reads as today's "—". The hard-evidence, judge-model and judge-prompt rows and the
outcome stay the API's values verbatim.

**Rationale**: owner decision (review round 1, finding 5): labels everywhere, with the per-turn cell built from the
turn's own evidence; feature 012's rules on replayability, blocked reasons, advisories and the outcome line are
untouched.

## D26 — The Profile tab's charts

**Decision**: the by-family chart plots the profile endpoint's `by_family` counts (memory records); the
by-verdict chart plots the target's non-replay runs from the runs list per verdict label in the label colours;
the recent summaries stay memory records. The memory records' `by_verdict` counts (raw verdicts, no
hard-evidence split) are not shown.

**Rationale**: owner decision (review round 1, finding 5); the memory store's verdict counts
(`src/kestrel/experience/store.py`) cannot be split into confirmed and suspected.

## D27 — The read-only "Hard caps" expander and the expanded "Prompt text" expander

**Decision**: in Adaptive mode the setup card shows an expander "Hard caps" with three plain-text lines
(`st.text`) — the turn cap, the token budget and the wall-clock seconds from `GET /api/config`'s `adaptive`
block — and no input; today's adaptive caption stays (coordinator, review round 1, finding 21). The "Prompt text"
expander renders `expanded=True` whenever a prompt is chosen, so the chosen prompt's code block is visible without
a click (keeps the browser suite's `selectPrompt` assertion as it is).

## D28 — The banner row

**Decision**: the banner row is `st.columns([1, 5, 1], vertical_alignment="center")`: the badge (`badge(label)`,
or nothing for a running run), the alert in the owner's "Lead · detail" form (`contracts/verdict-labels.md`), the
Replay button. The alert kind per label is the contract's (`BANNERS` maps label → alert kind; the text is
implementation, never a test subject). "auto-stops <time>" is part of the detail only when the API's
`idle_stop_at` is set (`api/main.py::idle_stop_at` returns `None` when `last_activity_at` is null; today's
caption is omitted then too); the resumable banner's turn N is `len(detail["turns"]) + 1` — the recorded turns
plus one, the turn the run was in when it stopped — never `turns_used`: the claim's INSERT in
`src/kestrel/store.py` leaves `turns_used` null and only `finish_run` writes it, and `api/main.py::run_detail`
passes it through, so it is null for every in-progress run and `None + 1` would raise (review round 3, finding
1); the paused banner's N is `pending_turn.turn`, and the "before turn N" clause is omitted when `pending_turn`
is null, as the auto-stops clause is. The metrics row shows "—" for `turns_used` and `tokens_used`
when they are null (every paused, resumable, stoppable or running run), as today's footer already omits them. A
replay run with a recorded outcome takes its lead and alert kind from `replay_outcome` (fixed → "Held on
replay", success; still_vulnerable → "Still vulnerable on replay", error; inconclusive → "Inconclusive on
replay", warning) and its detail carries the facts a non-replay banner would show for that replay run — the
confirming labels and turn, or the judge model and how it ended, or the failure message when the replay's own
send failed (`compute_outcome` still records an outcome for such a replay: inconclusive, or still vulnerable when
an earlier turn succeeded); a fixed replay's detail may start with the reference's "the fix closed the hole".
When the replay's own send failed: lead and alert from the outcome, detail = the failure message, badge = the
replay run's own `verdict_label` (`error`). The badge is always the replay run's own label. Tests assert the
badge's label (the `.kbadge` markdown value), the alert type and the API-supplied data inside the alert, never
the prose (review round 2, finding 1).

**Rationale**: owner decision (review round 1, finding 2): the reference's wording without "succeeded", every
fact today's banners carry kept, the label colour visible on the banner through the badge.

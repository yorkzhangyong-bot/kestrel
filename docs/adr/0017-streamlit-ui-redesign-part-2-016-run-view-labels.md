# 0017. Streamlit UI redesign, part 2 (016): the run view, the labels, the Results and Experiments extras

- **Date**: 2026-12-01
- **Feature**: 016
- **Status**: Accepted. Moved verbatim from `CLAUDE.md`'s learned notes on 2026-12-09; the record describes the code as it was on its date, so a later record or the code itself wins where they differ.

One vocabulary in `ui/screen.py`: `LABELS` (eight labels → hex pairs, the charts' bar order),
`BANNERS` (label, `None` for a running run and the three replay outcomes → alert kind), `verdict_label(run)`
(first row wins: a failure step is `error`; succeeded is `confirmed` with hard evidence, `suspected` without;
failed `held`; unclear `unclear`; no verdict → the run state's word for paused/resumable/stoppable, no label
for running/in_progress, `unclear` for a finished row with neither) and `turn_label(turn, items)` (an item on
the turn → `confirmed`, else the judge's own verdict for that turn, else nothing). `tests/unit/
test_ui_verdict_labels.py` parses `contracts/verdict-labels.md`'s tables, so an edit to a label, a colour or an
alert kind must land in the contract and the code together. **The badge is HTML**: `badge_html(label)` refuses
anything but a contract label (Streamlit's named badge colours have no slate for `unclear`); the four
`unsafe_allow_html=True` sites are `inject_css`, `status_bar`, `heat_map` and `badge`, and the safety test
fails on a fifth. `CSS = REFERENCE_CSS + BADGE_CSS`: the reference's block already ends in `</style>`, so the
badge rule is its own complete `<style>` block (a rule appended inside the reference string would render as
visible text). The CSS block names `.kbadge` too, so a test that counts badges filters markdown values on
`class="kbadge"`, never on the bare word. **Banner**: `banner(run, judge)` returns `(label, kind, "Lead ·
detail")`; a replay's lead and kind come from `replay_outcome` (fixed → success, still_vulnerable → error,
inconclusive → warning), its badge stays the run's own label; the paused banner's turn is `pending_turn.turn`
(omitted when null), the resumable banner's `len(turns) + 1` — never `turns_used`, which is null for every run
still in progress. **Run view** (`render_run_view(run, judge, key_prefix)`): the banner row is
`columns([1, 5, 1])`, the send-failed stop still renders the controls and the Log ahead of it, the metrics row
shows "—" for null fields and never the raw `stopping_condition` (a cap's `STOPPED` words; a success the run's own
label, since the API records `succeeded` for a judge-only success too — review round 1, finding 2; any other
recorded value, `attacker_failed` or `interrupted`, its underscores replaced — `STOPPED` gains no entry, the banners
read it as their tail, round 2, finding 2), the bubbles are
`st.chat_message("attacker"/"agent", avatar=":material/swords:"/
":material/smart_toy:")` (`:material/hourglass_top:` for a paused run's pending message), a single-turn run's
bubbles carry no "Turn N · attacker" caption, and a judge-only success keeps its reason for the "Judge note, not
confirmed" panel instead of repeating it after the turns. The single-turn footer is exactly today's `Attacker:
<source> · <class>` caption — `run-history.spec.ts` asserts it with `exact: true` — so the attacker/judge/budget
parts join it only for an adaptive run, as today's second caption did. **Run selection**: `set_run_selection(id,
from_table=)` is the one writer (the one exception: `fill_form` clears `run_selection` directly on a target-id
change, with `open_run` and `runs_table_prev`); anything but the Runs table bumps `runs_table_epoch`, which keys the table
(`runs_table_<target>_<epoch>`, `on_select="rerun"`, `selection_mode="single-row"`), so no stale highlight
survives, and `reload_runs()` — the one path `run_pending_run`, `run_pending_replay`, `run_pending_resume`,
`run_pending_stop` and `run_pending_decision` take to drop the cached list (`run_pending_test` and
`run_pending_experiment` never touch the runs) — bumps
it too and forgets `runs_table_prev`, because Streamlit keeps a dataframe's selection by key and a reloaded,
re-ordered list would otherwise leave the old row index highlighting another run (review round 1, finding 3);
the body compares the returned rows with `runs_table_prev` and overwrites it on every read; the
shown run on Attack is `run_selection` → `run_result` (a test or an action placed one without a selection) →
the attention set (`run_state` paused/resumable/stoppable, `attention_first`) → the newest, with a `Showing run
#<id> …` caption (`SHOWING_RUN_PREFIX`) whose reason suffix the browser helper never reads. A test that injects
a row writes `{"selection": {"rows": [i], "columns": []}}` under the table's *live* key. **AppTest gotchas
found in part 2**: the "Open a run" selectbox resolves a formatted label to the first option carrying it, so a
source and a replay fixture with the same start second and title open the source — give the replay a later
`started_at`; `at.progress[0].value` is the truncated whole percent (3/8 → 37); a wide frame handed to
`st.bar_chart(x="arm", y=[...], stack=False)` reads back long-form with its own `arm` column plus `color --
streamlit-generated` / `value -- streamlit-generated` (an index-based x would read back `index --
streamlit-generated` instead), the off-diagonal cells of the runs-by-verdict frame as NaN rows; a single-series
frame with `x=`, `y=`, `color=` reads back un-melted with its own column names and a constant
`color: {"value": …}` with no scale; the axis titles are `encoding["x"|"y"]["title"]` in the spec;
`at.chat_message[i].code` / `.markdown` / `.text` scope to one bubble;
an element has no `children`, so a tree walk uses `getattr(node, "children", {})`. The autouse offline stubs
in `tests/conftest.py` serve `get_run` (a minimal finished single-turn detail for any id) and
`list_experiments` (`[]`): the Attack page now fetches the shown run's detail on open, so a Results test that
opens run 7 sees its log asked twice (`[7, 7]`: once by Attack on open, once by the opened run). **Heat map**:
`tile_states(runs)` over the finished, non-replay runs; a family tile is the first of confirmed/suspected/held/
unclear/error among its class's `verdict_label`s; the LLM05 tile mirrors the report's `_detected_row` from
the stable kind id `unsafe_executable_output` in `evidence_kinds` — confirmed, else held when a run provably
received a reply (`judge_used`, items, or a decided verdict), else not tested (no runs, or only single-turn
send failures), else "see report" (never a guessed "not tested"); `OWASP_CLASSES` is the 2025 list, kept equal
to `kestrel.report.owasp` by `tests/unit/test_ui_owasp_classes.py` (the 2026-edition roadmap item changes
both). **Browser suite**: `bannerRow` is the *last* `stHorizontalBlock` containing an `stAlert` (the Attack
page's outer two-column block contains it too and comes first), `bannerBadge = bannerRow.locator('.kbadge')`
(a run view has at least two `.kbadge`s, so a page-wide locator hits strict mode), `alertKind(kind)` is
`bannerAlert.getByTestId('stAlertContent' + Kind)` (the frontend capitalises the kind: Error/Warning/Success/
Info), the bubbles are `stChatMessage` told apart by the `stChatMessageAvatarCustom` icon text (`swords` /
`smart_toy`), `runAttack()` records the "Showing run #N" id and `waitForRunToFinish()` waits for that caption
to name a different run plus Run enabled — never for an alert, which the last run on open shows before the
click; `EvidencePanel.heading` is the evidence expander (`details` whose summary starts with "Evidence"), the
subheader is gone. Playwright locally: `npm ci` in a fresh worktree, `npx playwright test --workers=2`.

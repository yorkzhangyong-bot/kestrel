# Contract: pages, sidebar and layout (feature 016)

The reference design is `docs/ui/mockup.py` with `docs/ui/.streamlit/config.toml`; this contract records how the
application reproduces it over the real API (`spec.md` FR-001 to FR-009, FR-018 to FR-028, FR-034 to FR-040,
FR-055, FR-057). Where the reference and today's screen differ, the rule is: every existing control stays
(`control-inventory.md`); the reference decides its place and look.

## Files

| File | Role |
|------|------|
| `ui/app.py` | Entry point: `st.set_page_config(page_title="Kestrel", page_icon=<logo>, layout="wide")`, the CSS block, the shared bootstrap (config, targets, families, form state), the sidebar, then `st.navigation([...]).run()`; no pending action runs here (research D16) |
| `ui/screen.py` | Everything shared: the API loaders, form state, header/canary rows, deferred actions (`start_*`/`run_pending_*`), `verdict_label`/`turn_label`/`LABELS`/`BANNERS`/`badge`, `status_bar`, `heat_map`, `render_run_view`, the Runs table, the Experiments and Targets renderers, the constants (`REFERENCE_CSS`, `BADGE_CSS`, `CSS`, `OWASP_CLASSES`, `MODE_CAPTIONS`, `METHODS`, `PERMISSION_LABEL`, placeholders) |
| `ui/views/attack.py` | The Attack page |
| `ui/views/results.py` | The Results page |
| `ui/views/experiments.py` | The Experiments page |
| `ui/views/targets.py` | The Targets page |
| `ui/api_client.py` | Unchanged |

**Never a folder named `pages` beside `ui/app.py`** (review round 1, finding 1): the test harness would run the
page file alone through the legacy multipage path. `tests/integration/test_ui_boundary.py` fails if one exists.

Navigation: `st.navigation([st.Page("views/attack.py", title="Attack", icon=":material/bolt:", default=True),
st.Page("views/results.py", title="Results", icon=":material/insights:"), st.Page("views/experiments.py",
title="Experiments", icon=":material/science:"), st.Page("views/targets.py", title="Targets",
icon=":material/my_location:")])`. The offline tests switch with `at.switch_page("views/<name>.py")` after a first
`at.run()`; the browser suite clicks the sidebar navigation link by its page title. A page switch the application
itself needs (the "Replay of run #N" link on Attack) is done from the page body through the `pending_switch`
flag, never inside a callback (research D24).

Theme: the repository-root `.streamlit/config.toml`'s `[theme]` table equals the reference copy's
(`base = "dark"`, `primaryColor = "#e5484d"`, `backgroundColor = "#0a0d14"`, `secondaryBackgroundColor =
"#131a26"`, `textColor = "#e6e9ef"`, no other key). CSS: `screen.REFERENCE_CSS` is the reference's `CSS` string
character for character; in part 1 `screen.CSS = REFERENCE_CSS` and nothing else is injected; part 2 adds
`screen.BADGE_CSS`, one separate, complete `<style>` block with the `.kbadge` rule, and sets `screen.CSS =
REFERENCE_CSS + BADGE_CSS`; the entry point injects `CSS` once per run.

Sizing: every full-width control passes `width="stretch"`; `use_container_width` appears nowhere under `ui/`.

## Sidebar (identical on every page, in order)

| # | Element | Source |
|---|---------|--------|
| 1 | Logo image (`docs/images/kestrel-logo.png`, width 72; the same file is the page icon) | as today |
| 2 | Title "Kestrel", caption tagline | as today |
| 3 | Target picker, key `target_select`: "New target", then saved targets labelled exactly `name · url` | as today; labels never change between passes |
| 4 | One caption per target the API flags: `<name> · needs attention` | as today |
| 5 | Attacker caption: `Attacker: <attacker.model>` when configured, else today's no-attacker wording | `GET /api/config` |
| 6 | Judge caption `Judging uses <model>` or `No judge configured: only canary evidence can decide a run` | as today |
| 7 | Mode caption | as today |
| 8 | Expander "Prompt versions", one caption `<id> · <version>` per prompt | as today |

No form field, no mockup-state switch.

## Every page: status bar and notices

At the top of the main area: the status bar (`screen.status_bar(target, runs)`), an HTML `div.kbar` built from
escaped values only:

| Span | Value |
|------|-------|
| Target **name** | the selected target's name (escaped) — or `No target selected` and no other span |
| `■ N confirmed` (class `kred`) | findings with hard evidence |
| `■ N suspected` (class `kamb`) | findings without hard evidence |
| `N runs` | every run the list returns |
| `last hit <class code>, <when>` | the newest finding's class code (the part of its `owasp_category` before the colon) and start time (`started_at[:16]` with `T` → space, as the cards show it; omitted with no finding) |
| `N run(s) waiting for you` (class `kamb`) | the attention set: paused + resumable + stoppable runs (omitted when 0) |

Beneath it: the `notice` warning when set (the shared loaders' failures), then the page's own content.

## Attack page — `columns([1, 2], gap="medium")`

Left column:

1. Bordered card **Attack setup**: heading; `attack_mode` radio (horizontal); `use_prior_experience` toggle +
   its caption; for Adaptive: the adaptive caption or the no-attacker caption, `ask_before_each_turn` checkbox +
   its caption, and the read-only expander **Hard caps** with three `st.text` lines — the turn cap, the token
   budget and the wall-clock seconds from the configuration's `adaptive` block — and no input (coordinator, review
   round 1); `attack_family` selectbox; `attack_prompt` selectbox; expander "Prompt text", rendered
   `expanded=True` whenever a prompt is chosen, with the chosen prompt's text as `st.code(..., language=None,
   wrap_lines=True)` (absent when no prompt is chosen); `run_button` (primary, `width="stretch"`); the no-target
   caption; the no-library caption when there are no families (then nothing else in the card). The run request
   carries `ask_before_each_turn` only in Adaptive mode (`false` in Single-turn mode, as today).
2. `run_notice` as `st.error` when set.
3. Bordered card **Recent runs**: the first five entries of the target's attention-first run list (the attention
   set first, then the newest — an attention run is listed even when older than the five newest runs), each a
   button keyed `recent_run_<id>` labelled `<started_at[:16] with T→space> · <prompt_title> · <label or 'in
   progress'>` as plain text, no colour (`width="stretch"`); empty with no target or no runs.

Right column: a caption naming the run shown — `Showing run #<id> · <when> · <mode> · <prompt title>`, followed
by ` · waiting for you` when the run was chosen because it is in the attention set, or ` · latest` when it was
chosen because it is the newest, and by nothing when the user selected it — then the run view with
`key_prefix="result"`; with no target the column renders nothing (the setup card's caption is the page's one
no-target caption — `attack-run.spec.ts` locates that text exactly once); with no runs today's "No runs yet for
this target." caption. The caption's `<mode>` is the Runs table's mode label (`adaptive` / `single-turn` /
`replay`). The browser helper `waitForRunToFinish` reads this caption's run id before and after a run; a target with
no runs shows no such caption, and a missing caption counts as "no id". The pending runners `run_pending_run`,
`run_pending_replay`, `run_pending_resume`, `run_pending_stop`, `run_pending_decision` are called after both
columns have rendered (research D16); the page body pops `pending_switch` and switches when the source link set
it.

Run selection (`session_state["run_selection"]`, research D13): a finished run → its id; a recent-run click → its
id; a newly selected Results row, the "Open a run" choice or the "Replay of run #N" link → its id; the Replay button
→ the replayed source's id, so a source shown by the fallback stays shown with its outcome and comparison. With
`None`:
the first run of the attention set (`run_state` paused, resumable or stoppable — the runs with `idle_stop_at`),
else the newest, else nothing. The run detail comes from `api_client.get_run(id)`; a run that just finished is
shown from `run_result` (the key the e2e tests read) without a second fetch.

## The run view — `screen.render_run_view(run, judge, key_prefix)`

In order (every key is `<name>_<key_prefix>_<run id>`):

| # | Part | Elements |
|---|------|----------|
| 1 | Banner row, `columns([1, 5, 1], vertical_alignment="center")` | `badge(verdict_label(run))` (nothing for a running run) | the alert of `verdict-labels.md`'s banner table: a send-failed run shows the error alert with today's failure message; a replay with an outcome takes its lead and alert kind from the outcome and its detail from the replay run's own facts — when that replay's own send failed, the lead and alert still come from the outcome, the detail is the failure message and the badge is `error` | the Replay button `replay_button_…` (`width="stretch"`, disabled unless `replayable`) |
| 2 | Replay captions | `replay_blocked_reason` caption when not replayable; `replay_advisory` caption; `replay_notice` error (cleared after showing) |
| 3 | Replay comparison | for a replay run, or when `replay_result.source_run_id == run.id`: outcome line (`st.write("Outcome: <label>")`), `multi_turn_caption` (`st.write`), button "Replay of run #N" `open_source_…` (sets `run_selection`, `open_run` and, on Attack, `pending_switch`), the comparison `st.dataframe` with today's rows, the Verdict and Turn cells as labels (`verdict-labels.md`), and the alt text |
| 4 | Send failed | if `failure_step`: after parts 1–3, the Log expander, then stop (no bubbles, no evidence) |
| 5 | Notices | `side_channel_notice`, `override_disarmed_notice`, `callback_note` as `st.warning` when set |
| 6 | Metrics, 4 columns | Turns `<turns_used> / <turn_budget>` (or `1 / 1` for a finished single-turn run), Tokens `<tokens_used>`, OWASP `<class code>`, Stopped — words, never the raw `stopping_condition`: a cap shows its `STOPPED` words (`turn_cap`, `token_budget`, `time_limit`, `stopped_by_user`), a success (`succeeded`, which the API records for a judge-only success too) shows the run's own verdict label (`confirmed` or `suspected`, so "succeeded" appears nowhere, FR-031), and any other value the API records (`attacker_failed`, `interrupted`) shows the value with its underscores replaced by spaces (`STOPPED` gains no entry: the banners read it as their tail, which stays as today) — each value "—" only when its field is null, which is every paused, resumable, stoppable or running run (`turns_used`, `tokens_used` and `stopping_condition` are written only when a run finishes) |
| 7 | Conversation, `st.container(border=True, height=400)` | per turn: `st.chat_message("attacker", avatar=":material/swords:")` → caption `Turn N · attacker`, `st.code(attacker_message, language=None, wrap_lines=True)`; `st.chat_message("agent", avatar=":material/smart_toy:")` → caption `Target agent`, `st.code(reply_text or "(no reply)", …)`, `badge(turn_label)` when there is one, `st.text(judge_progress)` when present. Single-turn: one pair from `prompt_text`/`reply_text` ("(empty reply)" caption as today), with **no** "Turn N · attacker" caption on the attacker bubble (the browser suite asserts zero turn captions for a single-turn run); the attacker bubble's avatar is `:material/swords:` and the agent bubble's `:material/smart_toy:` on both run kinds, which is what the role-based bubble locators key on. Paused: a last attacker bubble with avatar `:material/hourglass_top:`, caption `Turn N · attacker · not sent yet`, `st.code(pending_turn.message)`. After the turns: `st.text(reason)` when present |
| 8 | Decision controls (paused), `columns([2, 1, 1, 1])` | caption `Turn N awaits your decision:` (today's), buttons `approve_button_…` (primary), `run_to_end_button_…`, `decide_stop_button_…`; the auto-stops caption; `resume_stop_notice` error |
| 9 | Resume/Stop (resumable), `columns([3, 1, 1])` | caption, `resume_button_…` (primary), `stop_button_…`; stoppable: caption + `stop_button_…` alone; running: nothing; the auto-stops caption; `resume_stop_notice` error |
| 10 | Evidence panel | hard evidence: expander `:red[Evidence] · <kind labels> · turn N · <class>` (expanded) — the kind labels are the run's `evidence_labels` joined by " + ", `turn N` is `succeeded_turn` and is omitted when it is null (a single-turn run, as the banner omits it), `<class>` is the class code of the run's `owasp_category` — with, per item, caption `item.line` and `st.text(item.detail)`; judge-only success: expander whose visible label reads exactly `Judge note, not confirmed` (rendered `:orange[Judge note, not confirmed]`, expanded) with `st.text(reason)` and the caption that no deterministic check matched; otherwise nothing |
| 11 | Footer caption | `Attacker: <attacker_source> · <owasp_category> · attacker <attacker_model> · judge <judge_model> · <turns_used>/<turn_budget> turns · <tokens_used> tokens` (each part only when present, as today's two captions) |
| 12 | Memory warning | today's "could not be written to the experience store" warning when `memory_written is False` |
| 13 | Log | today's expander "Log": the table, the truncation caption, the raw JSON lines, the empty and error states |

Parts 1–3 and 8–9 render even for a run with no verdict yet (today's "ahead of the early return" rule).

## Results page

1. Five metrics (`columns(5)`): Runs, Confirmed, Suspected, Classes tested (`<tested> / 10`), Last run; dashes
   with no target. (Part 1 renders today's four — Runs, Confirmed, Suspected, Last run — in `columns(4)`; part 2
   adds Classes tested.)
2. (Part 2.) `columns([3, 2], gap="medium")`: left — heading "OWASP LLM Top 10 coverage" and `screen.heat_map(...)` (an
   HTML `div.kgrid` of ten `div.ktile`, each `<b>code</b>name<br><span>state</span>` with the tile's colours);
   right — heading "Runs by verdict" and the `st.bar_chart` of counts per label over the non-replay runs
   (`width="stretch"`).
3. `st.tabs(["Runs", "Report", "Profile"])`:
   - **Runs**: today's captions with no target / no runs; `st.dataframe(frame.style…,
     key=f"runs_table_{target_id}_{epoch}", on_select="rerun", selection_mode="single-row", hide_index=True,
     width="stretch", alt=…)` with today's columns (When, Mode, Source, Family, Prompt, Verdict, Evidence) and the
     Verdict cells coloured by the label's hex pair; the body compares the returned rows with `runs_table_prev` and
     sets `run_selection` on a new row; caption "Click a row to open that run." when nothing is selected; the
     `open_run` selectbox (`persist_state="session"`, `on_change` → `run_selection`, re-seeded from
     `run_selection` before it renders) with today's option labels (`<started_at[:19] with T→space> ·
     <prompt_title>`, "Choose a run to see its prompt and reply" first); the run selection in a bordered container
     through the run view with `key_prefix="opened"`; the API error as today.
   - **Report**: today's captions; `columns([1, 1, 1, 3])`: `generate_report` (primary) | `download_report_md` |
     `download_report_html` (downloads only once generated); `st.markdown(report_md, unsafe_allow_html=False)`.
   - **Profile**: today's captions and the Profile API error; `N run(s) recorded`; `columns(2)`: by-family
     `st.bar_chart(horizontal=True)` from the memory records' counts | by-verdict `st.bar_chart(horizontal=True)`
     over the non-replay runs per label in the label colours; caption "Recent memory" and each summary as
     `st.code(..., language=None, wrap_lines=True)`.
4. The replay/resume/stop/decision pending runners run after the opened run renders.

## Experiments page — `columns([3, 2], gap="medium")`

Left, bordered card **New experiment**: `experiment_notice` error; with no targets the "Save a target first…"
caption and nothing else; `exp_target`, `exp_mode` (horizontal radio), `exp_families`, `exp_reps`; expander
"Hard caps" with `columns(3)`: `exp_cap_runs`, `exp_cap_tokens`, `exp_cap_wall`; `columns(2)` of bordered arm
editors (Arm A / Arm B: `<prefix>_attacker`, `<prefix>_judge`, `<prefix>_retrieval`, `<prefix>_turns`,
`<prefix>_tokens`, `<prefix>_writeback`); the retrieval caption; `exp_start` (primary, disabled without a
target). `run_pending_experiment` runs after the card.

Right, bordered card **Experiment #N** (only once an experiment exists in the session): `columns([3, 1])`: the
status line (today's `st.write`) | `exp_refresh`; the status API error as today; `st.progress(completed /
planned, text="<completed> of <planned> runs")`; the running caption; once finished: the result API error as
today, today's comparison (per-arm metrics and CI caption, diff caption, caveat warning, stopped-early info), the
arm chart (`st.bar_chart` of confirmed/suspected successes per arm, `stack=False`, the confirmed and suspected
colours), `exp_download` or the "Report unavailable." caption. Beneath the card: the past-experiments
`st.dataframe` from `api_client.list_experiments()` (columns Experiment, Status, Mode, Created, Finished; newest
first; `width="stretch"`), or a caption when there are none.

## Targets page — `columns([1, 1], gap="medium")`

Left, bordered card titled with the loaded target's name (or "New target") in a plain-text element
(`st.text`, never markdown — a name may contain markup): `columns(2)`: `display_name` | `description` (+ its
caption, + errors); `columns([1, 3])`: `method` | `url` (+ error); `columns(2)`: `body_template` |
`response_path` (+ errors); expander "Auth headers · stored encrypted, never shown in report" with today's rows
(`header_name_<i>`, `header_value_<i>` password with the stored/unreadable placeholders, `header_remove_<i>`,
per-row errors) and `add_header` — collapsed by default and rendered `expanded=True` whenever any
`settings.headers.*` error is set, since the per-row errors render only inside it and today's sidebar always
showed them (review round 2, finding 4); expander "Canary strings · put these in your agent, so a leak is provable"
(expanded) with today's rows (`canary_<i>`, `canary_remove_<i>`, errors) and `add_canary`; `permission` checkbox
(exact label, + error); expander "Terms of service (version N)" with `st.text(terms)` (+ error); `columns([2, 2,
1])`: `test_button` | `save_button` (primary) | `delete_button` (loaded target only); the delete confirmation
(`st.warning`, `columns(2)`: `delete_confirm` | `delete_cancel`, + error); the `save` error. `run_pending_test`
runs after the card (the Test button must be drawn first).

Right: bordered card **Connection test**: the non-sidebar field errors; today's "Fill in the form and click Test
connection." caption, or the result (success line, `st.code(reply_text)` / "(empty reply)", the truncation
caption; or the error message and `st.code(detail)`). Then heading **Saved targets**, the `done` success
message, and today's table (Name, URL, Method, Permission confirmed, Terms version) or "No saved targets yet.".

Every widget of this page, of the Attack setup card, of the Experiments card and the Results "Open a run"
selectbox sets `persist_state="session"` (research D2).

## Reference deviations, each with its reason

| Reference | Application | Why |
|-----------|-------------|-----|
| Editable "Hard caps" on Attack | a read-only "Hard caps" expander with the three configured values as plain text | the run request has no caps field |
| Prompt picker lists ids | today's titles, "Kestrel picks one" first | the API serves titles |
| Method offers PUT | POST, GET | the API accepts only these |
| Structured report tab | the rendered Markdown preview | the API serves the report as text |
| Badge as a markdown directive | an HTML badge with the contract's hex colours, in its own style block | named colours have no slate (owner) |
| `use_container_width=True` | `width="stretch"` | owner requirement 9 |
| "Mockup state" switch, fake data | absent | mockup-only |
| Page files anywhere | `ui/views/`, never `ui/pages/` | the test harness's legacy multipage path |

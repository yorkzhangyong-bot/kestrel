# 0015. Streamlit UI redesign, part 1 (016): pages, persistence, the status bar

- **Date**: 2026-11-30
- **Feature**: 016
- **Status**: Accepted. Moved verbatim from `CLAUDE.md`'s learned notes on 2026-12-09; the record describes the code as it was on its date, so a later record or the code itself wins where they differ.

The screen is an entry
point `ui/app.py` (page config, `screen.inject_css()`, `screen.bootstrap()`, `screen.render_sidebar()`,
`st.navigation([...]).run()`), four **file** pages under `ui/views/` and one shared module `ui/screen.py`; a page
file is a docstring, two imports and one call (`screen.render_<page>_page(...)`). **Never a folder named `pages`** beside the
entry point: `AppTest` resets `PagesManager.uses_pages_directory` on every run and, when `ui/pages/` exists, runs
the page file alone through the legacy multipage path — the entry point, the sidebar, the bootstrap and the CSS
never run (`tests/integration/test_ui_boundary.py` fails on it). AppTest gotchas, all probed on 1.66.1:
`at.switch_page("views/x.py")` must follow a first `run()` and sticks — every later `run()` requests the page of
the **last `switch_page` call**, so after the app itself switches from the body (`st.switch_page` behind the
`pending_switch` flag the "Replay of run #N" link sets on Attack) the tree of that one run shows the target page,
but the next plain `run()` is back on the page last switched to; a test that continues on Results calls
`switch_page` again. A page switch in a **callback** raises `StreamlitPageNotFoundError`: set a flag in the
callback, switch in the page body. `st.columns` appear in `at.main.children` as one `flex_container` node whose
children are `column` nodes (`tabs` as `tab_container` → `tab`); the CSS block and the status bar are the first
two `markdown` nodes of main. `st.image(path)` resolves a relative path against the process cwd, not the script.
**Persistence**: every keyed widget of the target form, the attack setup, the experiments form and the "Open a
run" selectbox carries `persist_state="session"` (the string; `True` raises), so typed values survive a page
switch; writing a persisted widget's key from a callback while another page is open (what `fill_form` does) sets
it for the next render. The kept `ask_before_each_turn` tick stays True after Mode goes back to Single-turn, and
the API 422s a single-turn request with the flag true — `start_run` sends `is_adaptive and bool(tick)`. **Run
selection**: one session key `run_selection` both pages show, set by `remember_result` (run/resume/stop/decision
responses), the selectbox's `on_change` (`select_run`) and the source link (`open_source_run`), cleared with
`open_run` by `fill_form` **only when the target id changes** (a switch or a delete; a save of the loaded target
keeps them open — review round 1 finding 3; a persisted selectbox keeps its value across a same-options target
switch otherwise, which is why the clear covers `open_run` too);
`reseed_open_run` writes `open_run` before the selectbox renders so the picker and the opened run never
disagree; the Attack page shows `run_selection`, else `run_result` (a test can inject one without a selection).
The run view's key prefixes stay `result` (Attack) and `opened` (Results). **HTML**: `unsafe_allow_html=True`
only inside `inject_css` and `status_bar` in part 1 (`heat_map` and `badge` in part 2), enforced by
`tests/unit/test_ui_safety.py` over every file under `ui/`; the status bar escapes every value with
`html.escape(..., quote=True)` and reads only the target name and the run list's fields; run-derived text stays in
`st.text`/`st.code`. `test_ui_safety.py` also pins the `api_client` allow-list (24 functions + `ApiError` +
`base_url`), `width="stretch"` over `use_container_width`, and HTML only at the named sites — the
`unsafe_allow_html=True` keyword and any `st.html(...)`/`components.html(...)` call alike. The status bar collapses
every whitespace run in a value before escaping: a name with a blank line would end the HTML block and hand
the rest to Markdown, where an image or link would render (checked with markdown-it-py's CommonMark parser).
The Targets card's auth-headers expander is collapsed by default but opens (`expanded=True`) whenever any
`settings.headers.*` error is set: the per-row header errors render only inside it, and a collapsed expander
after a failed Save would hide them (today's sidebar always showed them; review round 2 finding 4).
**Part-2 probe facts, verified on 1.66.1 during planning (research D3, D4)**: `AppTest` exposes a dataframe
only as `Dataframe` with `run`/`value`; a selectable table's selection lives under its key in session state
(`{"selection": {"rows": [], "columns": [], "cells": []}}`), so a test sets
`at.session_state["runs_table_1_0"] = {"selection": {"rows": [1], "columns": []}}` and runs — the
`st.dataframe` call's return value then reads `.selection.rows == [1]`, but **no `on_select` callback fires**,
which is why part 2 derives the row selection in the script body from the return value and a remembered
previous value; a bar chart appears as `at.get("vega_lite_chart")[i]` (the name `arrow_vega_lite_chart`
returns nothing) and `.proto.datasets[0].data.data` converts back with
`streamlit.dataframe_util.convert_arrow_bytes_to_pandas_df` to the exact frame handed to the chart; a
long-format frame with a colour column of hex strings (`color="colour"`) makes the Vega-Lite colour scale
range exactly that hex list — but sets **no domain**, so Vega-Lite pairs that range with its alphabetical default
domain and every bar takes another label's colour (part-2 review round 1, finding 1): the runs-by-verdict charts
(Results and Profile) use a wide frame with one column per label, the counts on the diagonal, and `color=[...]`,
`sort=False`, whose scale names its domain; the tests read the scale's domain and range pairwise plus the empty
cells off the diagonal, never the data rows alone. Every chart passes its x as an explicit column (`x="label"`,
the arm chart `x="arm"`, with `x_label=""` — and `y_label=""` on the runs-by-verdict charts — for the untitled
axes the index gave): a chart that takes its x from the index makes Streamlit reset that index in place, pandas'
deprecated `inplace` — one `Pandas4Warning` per render, 199 lines in the offline suite before round 2, finding 5;
and an explicit `y=` otherwise titles the count axis with the one series' name or, on the horizontal Profile
chart, `value -- streamlit-generated` (round 3, finding 1; the vertical two-series arm chart gets "" either way). The pre-existing UI tests gained only a
`switch_page` each, except two structural assertions the split invalidated (the "Experiments" tab is a page; the
terms expander is no longer the page's only expander). **Browser suite**: `tests/pages/navigation.ts::openPage`
clicks the `stSidebarNav` link (accessible name = the page title; material icons are `aria-hidden`) and waits for
`aria-current="page"`; after `page.reload()` the session is new but the URL path keeps the page, so a spec that
then expects the Run button calls `openPage('Attack')` first; `selectTarget` asserts the target name in the
status bar (`.kbar b`) because the display name now lives on Targets; the run-view helpers (`selectRun`,
`ReplayPanel.selectRunByAge`, `ReportPanel.open`) open Results themselves and the form helpers open Targets. A
fresh worktree has no `node_modules`: `npm ci` before `npx playwright test --list`.

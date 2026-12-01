---

description: "Task list for feature 016 — Streamlit UI redesign"
---

# Tasks: Streamlit UI Redesign (016)

**Input**: Design documents from `specs/016-ui-redesign/` (plan.md, spec.md, research.md, data-model.md,
contracts/, quickstart.md); review rounds 1 and 2 (2026-11-30) applied.

Every task below is written test-first (Principle VII): an implementation task always follows the test task that
must fail before it passes. Every test carries `016/FR-###` / `016/SC-###` tokens — **each id written literally,
never as a range** (the traceability gate's regex sees only what is written) — or a module-level `FEATURE =
"016"`. The assertions this feature writes or edits find controls by widget key, role or element type and assert
behaviour, data and contract values (a label, a colour, a count, a key, an element type, the data the API
supplied) — never a prose sentence or a heading; untouched existing message assertions stay (FR-047, owner).
Every test stubs `api_client` as today's UI tests do and never touches the repository's `data/`. **No
attack-prompt text anywhere** — placeholder messages, replies, notes and fixtures only (FR-054).

**Delivery**: two implementation pull requests after this specification merges (FR-051). **Part 1** = Phases 1–5
(Setup, Foundational, User Story 1, the status bar and the part-1 half of User Story 5, Part-1 Polish): the
theme, the four pages, every existing control moved without a change of behaviour (the one deliberate exception
is the run selection shared by both pages, FR-051), the status bar, the test updates; part 1 injects the
reference CSS alone. **Part 2** = Phases 6–13 (its own Foundational, User Story 3, User Story 2, User Story 4,
the Experiments extras, the part-2 half of User Story 5, the feature e2e and browser-suite update, Part-2
Polish): the run view, the verdict labels and banners (with the badge style block), last run on open, clickable
runs, the Results and Experiments extras, the roadmap move. Part 2 is built on its own `016-*` branch off part
1's reviewed head. Each part ends with a green offline suite, a clean `uvx ruff check src ui tests` and `src`
coverage at or above 85 %. `scripts/check_traceability.py` checks every spec id on each pull request, so part 1's
`traceability.md` justifies every part-2 id literally (T027). The reference copy (`docs/ui/mockup.py`,
`docs/ui/.streamlit/config.toml`) is part of the spec pull request, so no task below creates it. Agentic QA per
part is the coordinator's delivery step recorded in plan.md, not a task.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: can run in parallel (different files, no dependency on an unfinished task)
- **[Story]**: the user story a task belongs to (US1 … US5, from spec.md); none for Setup, Foundational, the
  extras, the e2e and Polish phases
- Every description names its files and the ids it covers

## Phase 1: Setup (Part 1)

- [x] T001 [P] Write `tests/unit/test_ui_theme_and_css.py` (`FEATURE = "016"`): (a) parse the repository-root
      `.streamlit/config.toml` and `docs/ui/.streamlit/config.toml` with `tomllib` and assert their `theme`
      tables are equal and carry exactly the five keys `base`, `primaryColor`, `backgroundColor`,
      `secondaryBackgroundColor`, `textColor` (016/FR-001, 016/SC-002); (b) parse `docs/ui/mockup.py` with `ast`,
      take the string literal assigned to the module-level name `CSS`, and assert it equals
      `screen.REFERENCE_CSS` character for character and that `screen.CSS == screen.REFERENCE_CSS` — part 1
      injects the reference CSS alone; T032 extends this half for part 2 (016/FR-002, 016/SC-002). Both halves
      fail before T002/T007.
- [x] T002 Replace the `[theme]` table of `.streamlit/config.toml` with the reference's five keys and values
      (`base = "dark"`, `primaryColor = "#e5484d"`, `backgroundColor = "#0a0d14"`, `secondaryBackgroundColor =
      "#131a26"`, `textColor = "#e6e9ef"`), dropping `font`; keep the leading comment line (016/FR-001, research
      D10). T001's theme half passes.

## Phase 2: Foundational (Blocking Prerequisites, Part 1)

**⚠️ Blocks every user story**: the module split, the entry point with `st.navigation`, the page files under
`ui/views/`, the sidebar every page shares, the run selection.

- [x] T003 [P] Write `tests/integration/test_ui_pages.py` (`FEATURE = "016"`):
      `test_the_navigation_offers_exactly_four_pages` (parse `ui/app.py` with `ast`: exactly four `st.Page(...)`
      calls, files `views/attack.py`, `views/results.py`, `views/experiments.py`, `views/targets.py` in that order,
      `default=True` only on attack; then `at.switch_page("views/<name>.py").run()` renders each without
      exception) (016/FR-005); `test_the_sidebar_is_identical_on_every_page` (on each page: one `image`, the
      `target_select` selectbox, the attacker/judge/mode captions and the "Prompt versions" expander present in
      `at.sidebar`; no `text_input`, `checkbox` or `button` in the sidebar; the no-judge caption when
      `judge.configured` is false) (016/FR-006); `test_picker_labels_are_name_and_url_only` (every option label
      equals `f"{name} · {url}"` and no option label changes after a run finishes) (016/FR-007);
      `test_each_page_has_the_reference_column_layout` (the **top-level rows of each page's main area**, read as
      the direct children of `at.main` after the status bar: Attack one `columns` block with two columns;
      Results a metrics row — four columns in part 1, today's cards; T040/T041 raise it to five and add the
      two-column heat-map/chart row — and a `tabs` block with three tabs; Experiments and Targets one two-column
      row — inner column rows of the cards and the run view are not counted) (016/FR-004);
      `test_the_config_error_stops_every_page` (016/FR-009); `test_a_loader_notice_shows_on_every_page`
      (`list_runs` raising → the notice `st.warning` on Attack and Results) (016/FR-009);
      `test_the_attack_page_without_a_library_says_so` (016/FR-012);
      `test_the_experiments_page_without_targets_says_so` (016/FR-013);
      `test_the_targets_form_carries_every_field` (every key of inventory rows 11–27 present on
      `views/targets.py` with a loaded target) (016/FR-011, 016/FR-017);
      `test_the_results_page_carries_the_cards_and_three_tabs` (four metrics, tabs Runs/Report/Profile, the
      `generate_report` button with runs) (016/FR-014); `test_the_run_button_is_disabled_while_a_run_is_pending`
      (`pending_run` set → `run_button` disabled on the pass that renders it; `screen.run_pending_run` is stubbed
      to a no-op for that pass, since the real runner would claim the run and rerun before the tree is read)
      (016/FR-015);
      `test_header_values_stay_masked_with_their_placeholders` (`header_value_0` is a password input; its
      placeholder is `screen.STORED_PLACEHOLDER` / `screen.UNREADABLE_PLACEHOLDER` for a stored / unreadable
      header) (016/FR-045); `test_the_hard_caps_expander_is_read_only` (Adaptive mode: an expander containing three
      `st.text` values equal to the config's `max_turns`, `token_budget`, `time_limit_s`, and no `number_input` on
      the page; absent in Single-turn mode) (016/FR-055);
      `test_the_profile_and_experiment_api_errors_are_shown` (`get_profile` raising → an `st.error` on the Profile
      tab; `experiment_status` raising, then `experiment_result` raising → an `st.error` in the result card)
      (016/FR-010).
- [x] T004 [P] Write `tests/integration/test_ui_state_persistence.py` (`FEATURE = "016"`):
      `test_the_targets_form_survives_a_page_round_trip` (type `display_name`, `url`, a header name and value, a
      canary; switch to `views/attack.py` and back; every value unchanged),
      `test_the_attack_setup_survives_a_page_round_trip` (`attack_mode`, `use_prior_experience`,
      `ask_before_each_turn`, `attack_family`, `attack_prompt`; switch to `views/results.py` and back),
      `test_a_target_picked_on_attack_fills_the_targets_form` (pick a target in the sidebar while on Attack, open
      Targets: `display_name`, `url`, the header rows and the canaries are the target's),
      `test_the_results_selection_survives_a_page_round_trip` (choose a run in `open_run`, switch to Attack and
      back: the selectbox still holds it and the opened run is still shown),
      `test_the_source_link_on_attack_opens_the_source_run_on_results` (with `run_result` a replay of run 7,
      click `open_source_result_<id>` on Attack: the Results page renders with `open_run == 7` and run 7's detail
      opened), `test_switching_targets_clears_the_selection`,
      `test_single_turn_never_sends_the_ask_before_each_turn_flag` (Adaptive, tick the box, back to Single-turn,
      Run: the request's `ask_before_each_turn` is `False` and `mode` is `single_turn`; Adaptive again: the box is
      still ticked and the request carries `True`) (016/FR-012, 016/FR-016, 016/FR-023, 016/FR-037,
      016/SC-010).
- [x] T005 [P] Write `tests/unit/test_ui_safety.py` (`FEATURE = "016"`): walk the AST of every `*.py` under
      `ui/`: every `unsafe_allow_html=True` keyword sits inside a `FunctionDef` named `inject_css` or
      `status_bar` in `ui/screen.py` (part 2 adds `heat_map` and `badge`, T032) (016/FR-042, 016/FR-043,
      016/SC-005); no call passes `use_container_width` (016/FR-046, 016/SC-006); no file imports `kestrel` or a
      module named `mockup`, and no widget key under `ui/` starts with `mockup` (016/FR-044); every attribute read
      on `api_client` is one of the 26 names of `contracts/safety.md`'s allow-list (the 24 functions plus
      `ApiError` and `base_url`), and the public names `ui/api_client.py` defines equal that list plus
      `DEFAULT_API_URL` (016/FR-056).
- [x] T006 [P] Widen `tests/integration/test_ui_boundary.py`: `UI_DIR.rglob("*.py")` instead of `glob`;
      `test_ui_scripts_exist` also asserts `ui/screen.py` and the four `ui/views/*.py` files exist; add
      `test_no_pages_folder_beside_the_entry_point` (`(UI_DIR / "pages")` does not exist — the harness would run
      it as legacy pages, research D1) (016/FR-005, 016/FR-044).
- [x] T007 Create `ui/screen.py` by moving everything of today's `ui/app.py` except `main()` into it unchanged
      (the loaders, form state, header/canary rows, `start_*`/`run_pending_*` with their six spinners, every
      `render_*`/`_render_*` function, every constant), then add `REFERENCE_CSS` (the reference's `CSS` string
      verbatim), `CSS = REFERENCE_CSS` (no badge block in part 1; T032 adds `BADGE_CSS`), `inject_css()`
      (`st.markdown(CSS, unsafe_allow_html=True)`), `persist_state="session"` on every keyed widget of the target
      form (including `header_name_<i>`, `header_value_<i>`, `canary_<i>`), the attack setup (including
      `ask_before_each_turn`), the experiments form and the `open_run` selectbox (research D2, D14), and change
      `start_run` to send `"ask_before_each_turn": is_adaptive and bool(...)` (016/FR-002, 016/FR-012,
      016/FR-015, 016/FR-016, 016/FR-017). T001's CSS half passes.
- [x] T008 Create the entry point `ui/app.py`: `st.set_page_config(page_title="Kestrel", page_icon=<logo path or
      ":material/radar:">, layout="wide")`, `screen.inject_css()`, the shared bootstrap (`load_config` → stop on
      None, `form_id`/`errors` defaults, `init_form`, `load_targets`, `load_families`), `screen.render_sidebar(
      config, targets)`, then `st.navigation([st.Page("views/attack.py", title="Attack", icon=":material/bolt:",
      default=True), st.Page("views/results.py", title="Results", icon=":material/insights:"),
      st.Page("views/experiments.py", title="Experiments", icon=":material/science:"),
      st.Page("views/targets.py", title="Targets", icon=":material/my_location:")]).run()`; no pending runner
      here; create `ui/views/attack.py`, `ui/views/results.py`, `ui/views/experiments.py`, `ui/views/targets.py`
      as scripts that `import screen` and call that page's renderer (016/FR-005, 016/FR-009, research D1, D16).
- [x] T009 Implement `screen.render_sidebar(config, targets)`: logo image (width 72), title, tagline,
      `render_picker` (unchanged: `name · url` labels, `target_select`, the needs-attention captions), the
      attacker caption (`Attacker: <attacker.model>` or today's no-attacker wording), the judge caption or the
      no-judge note, the mode caption, the "Prompt versions" expander; no form field. Implement the run selection
      in `ui/screen.py`: `run_selection` set by `run_pending_run/resume/stop/decision` (the response's id), the
      `open_run` selectbox's `on_change`, and `open_source_run` (which also sets `open_run` and, on Attack,
      `pending_switch`); `fill_form` clears it; `reseed_open_run(runs)` sets `st.session_state["open_run"]` to the
      selection before the selectbox renders when they differ and the id is among its options (016/FR-006,
      016/FR-007, 016/FR-016, research D13, D14, D24). T003's sidebar, navigation and error tests pass.

**Checkpoint**: the four pages render with the shared sidebar; nothing of the old main area is placed yet.

## Phase 3: User Story 1 — The same console, four pages, one look (P1, Part 1)

**Goal**: every control, message, warning and notice of today's screen on its page, behaviour unchanged
(`contracts/control-inventory.md`, `contracts/pages-and-layout.md`).

**Independent Test**: every pre-existing UI test passes after only a `switch_page` was added to it; the inventory
test finds every part-1 row's test; the persistence tests pass.

### Tests for User Story 1 (update first, run red, then implement)

- [x] T010 [P] [US1] Update the Targets-page tests to switch to `views/targets.py` after the first `run()` and
      before driving the form, assertions unchanged: `tests/integration/test_ui_connection.py`,
      `tests/integration/test_ui_manage.py`, `tests/integration/test_ui_save.py`, the form half of
      `tests/integration/test_ui_experience.py`, `tests/unit/test_ui_needs_attention.py` (the picker is in the
      sidebar on every page; the runs-table half switches to `views/results.py`) (016/FR-047). One structural
      exception the Targets card's two new expanders force: `tests/integration/test_ui_save.py::
      test_the_terms_are_shown_in_an_expander_and_the_form_is_kept` asserted the terms expander was the page's
      only expander (`[e.label for e in at.expander] == [...]`); it now asserts that an expander on the page
      carries the config's terms text in its `text` elements (the same control, the same data, no exact list).
- [x] T011 [P] [US1] Update the Attack-page tests (Attack is the default page, so the run flow needs no switch;
      opening a run from the Runs table switches to `views/results.py` first): `tests/integration/test_ui_attack.py`,
      `tests/integration/test_ui_adaptive.py`, `tests/integration/test_ui_replay.py`,
      `tests/integration/test_ui_run_log.py`, `tests/unit/test_ui_approve_node.py`, `tests/unit/test_ui_resume.py`,
      `tests/integration/test_evidence_api_ui.py`; assertions unchanged (016/FR-047).
- [x] T012 [P] [US1] Update the Results- and Experiments-page tests to switch to `views/results.py` /
      `views/experiments.py`: `tests/integration/test_ui_runs.py`, `tests/integration/test_ui_runs_adaptive.py`,
      `tests/integration/test_ui_headline_cards.py`, `tests/integration/test_ui_report.py`, the profile half of
      `tests/integration/test_ui_experience.py`, `tests/integration/test_ui_experiments.py`,
      `tests/integration/test_ui_prompt_versions.py` (sidebar, any page); assertions unchanged (016/FR-047). One
      structural exception the page split forces: `tests/integration/test_ui_experiments.py::
      test_experiments_section_and_arm_editors_render` asserted an "Experiments" entry in `at.tabs`; Experiments
      is a page now, so it asserts the keyed `exp_start` button is present on `views/experiments.py` instead (a
      key, never a heading).
- [x] T013 [P] [US1] Update the e2e AppTest driver `tests/e2e/conftest.py::fill_form` to `switch_page(
      "views/targets.py")` after `at.run()` and before filling, and the six UI-driving e2e tests
      (`tests/e2e/test_us1_connection.py`, `test_us2_save.py`, `test_us1_attack.py`, `test_us1_adaptive.py`,
      `test_us2_judged_run.py`, `test_report_e2e.py`) to switch to `views/attack.py` before the run flow;
      assertions unchanged (016/FR-047).
- [x] T014 [P] [US1] Write `tests/unit/test_control_inventory.py` (`FEATURE = "016"`): parse every table of
      `specs/016-ui-redesign/contracts/control-inventory.md`; one rule — for each row whose Part is at most the
      module constant `CURRENT_PART` (`1` now, raised to `2` by T049), every `<file>::<test>` reference in
      "Proven by" must name a `def <test>` in that file under `tests/` (a row with none fails); add
      `test_the_six_deferred_actions_keep_their_spinners` (walk `ui/screen.py`'s AST: each of
      `run_pending_test`, `run_pending_run`, `run_pending_replay`, `run_pending_resume`, `run_pending_stop`,
      `run_pending_decision` contains a `with st.spinner(<string literal>)` block — counted, never the sentence)
      (016/FR-010, 016/SC-001).

### Implementation for User Story 1

- [x] T015 [US1] Implement `screen.render_targets_page(config, targets)` and `ui/views/targets.py`: the form card
      (title = the loaded target's name or "New target" as `st.text`; `columns(2)` display name | purpose +
      caption; `columns([1, 3])` method | URL; `columns(2)` body template | response path; the auth headers
      expander with today's rows and `add_header`; the canaries expander (expanded) with today's rows and
      `add_canary`; the permission checkbox; the terms expander; `columns([2, 2, 1])` Test connection | Save
      target | Delete; the delete confirmation; every `show_error`), `run_pending_test()` after the card, the
      connection-test card (`render_result` body) and the saved-targets table with the `done` message on the right
      (016/FR-011, 016/FR-015, research D16, D23). T010 passes.
- [x] T016 [US1] Implement `screen.render_attack_page(config, families)` and `ui/views/attack.py`: `columns([1,
      2], gap="medium")`; left the bordered setup card (today's `_render_attack_form` with the chosen prompt's
      text in a "Prompt text" expander rendered `expanded=True` as `st.code`, the read-only "Hard caps" expander
      with three `st.text` lines from `config["adaptive"]` in Adaptive mode beside today's caption, `run_button`
      with `width="stretch"`) and the `run_notice`; right today's `render_run_result(detail, judge, "result")`
      over the run selection (in part 1 the shown run is `run_selection` when set — a finished run, the "Open a
      run" choice or the source link — else `run_result` when a test or an action placed one without a
      selection, else nothing; the detail is `run_result` when its id matches, else `api_client.get_run`);
      the page body pops `pending_switch` and calls `st.switch_page(...)` when set; then `run_pending_run`,
      `run_pending_replay`, `run_pending_resume`, `run_pending_stop`, `run_pending_decision` (016/FR-012,
      016/FR-015, 016/FR-023, 016/FR-055, research D24, D27). T011 and T004's link test pass.
- [x] T017 [US1] Implement `screen.render_results_page(config)` and `ui/views/results.py`: `render_metrics`
      (four cards), `st.tabs(["Runs", "Report", "Profile"])` with today's `render_runs` (the `open_run` selectbox
      re-seeded from the selection, the opened run = the run selection, key prefix `opened`), `render_report`
      (buttons in `columns([1, 1, 1, 3])`, preview beneath) and `render_profile` (its API error kept); the
      replay/resume/stop/decision runners after the tabs (016/FR-014, 016/FR-015, 016/FR-037). T012's Results
      tests and T004's Results round trip pass.
- [x] T018 [US1] Implement `screen.render_experiments_page(config, targets, families)` and
      `ui/views/experiments.py`: `columns([3, 2], gap="medium")`; left the bordered setup card with every field of
      today's `render_experiments` (hard caps in `columns(3)` inside the expander, the arm editors in two
      bordered columns) and `exp_start`; `run_pending_experiment()` after the card; right the bordered result card
      (`_render_experiment_run`: status line | `exp_refresh` in `columns([3, 1])`, the two API errors kept, the
      running caption, the comparison, the download) (016/FR-013, 016/FR-015). T012's Experiments tests pass.
- [x] T019 [US1] Sizing sweep over `ui/screen.py`, `ui/app.py` and `ui/views/*.py`: `width="stretch"` on every
      full-width button, download button, dataframe and chart; no `use_container_width` anywhere (016/FR-046).
      T005's sizing check passes.
- [x] T020 [US1] Browser suite, part 1 — navigation, locators and the helpers the layout forces, no `expect`
      removed or weakened: `tests/pages/KestrelApp.ts` gains `openPage(name)` (`page.getByRole('link', { name,
      exact: true })` in the sidebar — material icons are `aria-hidden`, so the link's accessible name is the page
      title alone) and `goto()` lands on Attack; `selectTarget` keeps asserting the picker's value and asserts
      the target name in the status bar (`.kbar b` equals `target.name`) instead of `displayName` (which now
      lives on Targets); `selectPrompt` is unchanged because the "Prompt text" expander renders expanded (its
      code-block assertion and `prompt-choice.spec.ts:24` stay); `setPermission` clicks the checkbox inside the
      Targets form card instead of `stSidebar`; the form helpers (`displayName`, `endpointUrl`, `bodyTemplate`,
      `responsePath`, `canaryInputs`, `addCanary`, `testConnectionButton`, `saveTargetButton`,
      `askToDeleteTarget`, `confirmDeleteButton`, `changeEndpoint`) open Targets first;
      `selectRun`/`openRunOptions` open Results → the Runs tab → "Open a run"; `tests/e2e-browser/pages/ReportPanel.ts`
      opens Results before the Report tab; `tests/e2e-browser/pages/RunLogViewer.ts` scopes the Log expander to
      the run view on the page under test; each spec's steps navigate accordingly (016/FR-050, 016/SC-008).
- [x] T021 [US1] Run `uv run pytest tests/unit tests/integration` and diff the pass/fail set against `master`:
      every pre-existing test passes; fix any moved surface that regressed (016/SC-007).

**Checkpoint**: the four pages carry every control; the offline suite is green with only `switch_page` edits.

## Phase 4: The status bar and User Story 5, part-1 half (Part 1)

**Goal**: the status bar on every page (FR-008) and the plain-text rule over every moved surface (FR-041).

- [x] T022 [P] Write `tests/integration/test_ui_status_bar.py` (`FEATURE = "016"`):
      `test_the_status_bar_counts_and_escapes` (a mixed run list: confirmed/suspected counts by `finding` +
      `hard_evidence`, the run count, the newest finding's class and start time, the attention-set count over
      `run_state in {paused, resumable, stoppable}`; a target named with markup appears escaped in the
      `at.markdown` value and the raw tag appears in no markdown value), `test_the_status_bar_is_neutral_without_a_target`,
      `test_the_status_bar_is_on_every_page` (016/FR-008, 016/FR-042).
- [x] T023 [P] [US5] Write `tests/integration/test_ui_plain_text.py` (`FEATURE = "016"`): a reply, an attacker
      message, a judge note, an evidence detail, a log line, a memory summary, a pending message and a
      connection-test reply and detail, each carrying markup and a script tag, rendered on the Targets page
      (connection test), the Attack page (run view) and the Results page (opened run, Profile, Log): each appears
      only in `at.text` or `at.code` values and in no `at.markdown`, `at.caption`, alert or `at.html` value
      (016/FR-041, 016/SC-005).
- [x] T024 Implement `screen.status_bar(target, runs)` (the `div.kbar` of `contracts/pages-and-layout.md`, every
      value through `html.escape(str(v), quote=True)`, "waiting for you" = the attention set, the neutral line
      with no target) and call it, then the `notice` warning, at the top of every page renderer (016/FR-008,
      016/FR-042, research D8, D23). T022 and T005 pass.
- [x] T025 [US5] Make T023 pass: any moved surface that renders a run-derived value outside `st.text`/`st.code`
      is corrected in `ui/screen.py` (016/FR-041).

## Phase 5: Part-1 Polish

- [x] T026 [P] Documentation: `docs/technical-design.md` (the `ui/` line: entry point, `screen.py`, `views/`),
      `README.md` (the "Runs tab → Open a run" pointer gains "Results page"); `CLAUDE.md` learned note for part 1
      (file pages under `views/` and the `pages/` folder hazard in AppTest, `persist_state="session"` and the
      ask-before-each-turn payload rule, the dataframe-selection and chart read-back probes, `st.switch_page`
      from the body never a callback, the `result`/`opened` prefixes, the four-site HTML rule, the status bar) —
      reviewed before the pull request opens, as the project rule requires. No test asserts this prose.
- [x] T027 [P] Write `specs/016-ui-redesign/traceability.md` for part 1 so the gate passes on the part-1 pull
      request: every id part 1 tests, with its tests; then, one per line in the parsed form `016/FR-0xx:
      <reason>` and never as a range, every id part 1 does not test — the process ids FR-003 (the reference copy
      is reviewed, and read by T001's tests), FR-047 (the test updates are process, verified in review), FR-048
      (tests-first is process, verified in review), FR-050 (browser-suite diff reviewed; the heal run), FR-051
      (two pull requests), FR-052 (spec pull request content), FR-053 (the roadmap move is documentation), FR-054
      (no attack text — inspection), SC-007 and SC-008 (the gates and the heal run themselves) — and every part-2
      id, each justified as "implemented and tested in part 2 (tasks T029–T051)": FR-018, FR-019, FR-020, FR-021,
      FR-022, FR-024, FR-025, FR-026, FR-027, FR-028, FR-029, FR-030, FR-031, FR-032, FR-033, FR-034, FR-035,
      FR-036, FR-038, FR-039, FR-040, FR-049, FR-057, SC-003, SC-004, SC-009.
- [x] T028 Gate for part 1: `uvx ruff check src ui tests`; `uv run pytest tests/unit tests/integration --cov=src
      --cov-fail-under=85`; `uv run python scripts/check_traceability.py` with the pull request's `Spec-PR: #<n>`
      line; open the pull request; the heal workflow proves the browser suite (016/FR-051, 016/SC-007,
      016/SC-008).

## Phase 6: Foundational (Part 2) — labels, banners and classes

**⚠️ Blocks every part-2 story**: the label and banner tables, the two label functions, the badge and its style
block, the class table, the offline stubs.

- [x] T029 [P] Write `tests/unit/test_ui_verdict_labels.py` (`FEATURE = "016"`): parse the labels table of
      `specs/016-ui-redesign/contracts/verdict-labels.md` and assert `screen.LABELS` equals it (eight labels, the
      hex pairs); parse the banner table's Badge and Alert columns only and assert `screen.BANNERS` maps each
      label to that alert kind (the nine rows, and the three replay outcomes to success/error/warning) — never
      the banner text; `verdict_label` over every row of the mapping table (a run dict per row, including row
      10) and over every `verdict × hard_evidence × failure_step × run_state` combination the API can report,
      never returning "succeeded"; `turn_label` over its five rows; `badge("not a label")` raises;
      `NEUTRAL_TILE` equals the contract's neutral pair; `BADGE_CSS` is one complete `<style>` block. In the same
      task, before any code: extend `tests/unit/test_ui_theme_and_css.py`'s CSS half to assert `screen.CSS ==
      screen.REFERENCE_CSS + screen.BADGE_CSS` with `BADGE_CSS` one `<style>` block (red until T032), and widen
      `tests/unit/test_ui_safety.py`'s allowed HTML sites to the four (`inject_css`, `status_bar`, `heat_map`,
      `badge`) (016/FR-002, 016/FR-029, 016/FR-030, 016/FR-031, 016/FR-032, 016/FR-033, 016/FR-042, 016/SC-002,
      016/SC-004).
- [x] T030 [P] Write `tests/unit/test_ui_owasp_classes.py` (`FEATURE = "016"`): `screen.OWASP_CLASSES` is ten
      `(code, name)` pairs LLM01…LLM10 in order and `{f"{code}: {name}"}` equals the union of
      `kestrel.report.owasp.TESTED`/`DETECTED` `owasp_class` values and `UNTESTED` names (016/FR-035).
- [x] T031 [P] Add the autouse offline stubs to `tests/conftest.py` beside `_offline_run_log` (the same shape:
      skipped for e2e-marked tests, `monkeypatch.setattr(api_client, ...)`): `get_run` returning a minimal
      finished single-turn run detail for any id, and `list_experiments` returning `[]`; a test that needs its own
      shape overrides them as the run-log tests do (research D13, review round 1 finding 9) (016/FR-027,
      016/FR-057).
- [x] T032 Implement in `ui/screen.py`: `LABELS`, `NEUTRAL_TILE`, `BADGE_CSS` (one separate
      `<style>…</style>` block with the `.kbadge` rule) and `CSS = REFERENCE_CSS + BADGE_CSS`, `BANNERS` (label →
      alert kind), `verdict_label(run)`, `turn_label(turn, evidence_items)`, `badge(label)` (asserts `label in
      LABELS`, renders the escaped span with `unsafe_allow_html=True`), `banner(run)` (badge, alert kind, text per
      the contract — the replay lead and alert from `replay_outcome`, the detail from the run's own facts, the
      failure message when the replay's own send failed; "auto-stops" only when `idle_stop_at` is set; the
      resumable turn = `len(detail["turns"]) + 1`, never `turns_used`, which is null for every in-progress run),
      `OWASP_CLASSES` (016/FR-002, 016/FR-029, 016/FR-030, 016/FR-031, 016/FR-032, 016/FR-033, 016/FR-035,
      016/FR-042, 016/SC-002, research D5, D6, D7, D28). T029 (its CSS and four-site checks included), T030 and
      T001 pass.

## Phase 7: User Story 3 — One verdict vocabulary everywhere (P1, Part 2)

**Goal**: every surface that names a run's state uses `verdict_label` and the contract's colours.

**Independent Test**: the Runs table, the recent runs list, the comparison cells and the banners show the eight
labels with the contract's colours for every API combination; "succeeded" appears as a label nowhere.

- [x] T033 [P] [US3] Tests: in `tests/integration/test_ui_runs.py` rename
      `test_a_judge_only_success_reads_suspected_and_a_confirmed_one_succeeded` to
      `test_a_judge_only_success_reads_suspected_and_a_confirmed_one_confirmed` (the Verdict cell reads
      "confirmed", never "succeeded") and update inventory row 72; add `test_the_verdict_column_uses_every_label`
      (unclear, stoppable, paused/resumable with today's auto-stop suffix, "in progress" for running) and a unit
      check that `_verdict_css(run)` returns the `LABELS` hex pair of `verdict_label(run)` and no style at all
      for a run with no label; in
      `tests/integration/test_ui_replay.py` add `test_the_comparison_cells_are_labels` (the Verdict row reads
      the two sides' labels from each side's verdict and hard-evidence flag, "—" for a null verdict; a Turn row
      reads `turn_label` of each side from the comparison's per-turn verdict plus that side's evidence items at
      that turn, "not sent" for an unsent turn, "—" for a null verdict with no item; a single-turn pair's row is
      Turn 1) (016/FR-023, 016/FR-029, 016/FR-031, 016/FR-033, 016/FR-037).
- [x] T034 [US3] Implement: the Runs table's Verdict cell = `verdict_label(run) or "in progress"` plus today's
      auto-stop suffix, coloured through the Styler from `LABELS`; the comparison's Verdict and Turn cells from
      `verdict_label`/`turn_label` over each side per `contracts/verdict-labels.md` (the source side's evidence
      from `api_client.get_run(source_run_id)`); the recent runs labels (T039) and the banner (T038) read the
      same functions (016/FR-023, 016/FR-029, 016/FR-030, 016/FR-037, research D25). T033 passes.

## Phase 8: User Story 2 — A finding reads end to end in the run view (P1, Part 2)

**Goal**: the run view of `contracts/pages-and-layout.md`; the last or waiting run on open; clickable recent runs.

**Independent Test**: each run shape renders its badge, banner, bubbles, controls and panels; the Attack page
opens on the right run; recent runs swap it.

### Tests for User Story 2

- [x] T036 [P] [US2] Write `tests/integration/test_ui_run_view.py` (`FEATURE = "016"`), one test per shape over
      the Attack page with `run_result` set (and the same shapes through the Results opened run), asserting
      element types, keys, counts and contract values only — never a sentence:
      `test_a_confirmed_run_shows_badge_banner_bubbles_and_evidence` (an evidence item at turn 2: the banner
      row's badge markdown equals the `confirmed` badge; exactly one `st.error` alert whose value contains each
      of the stub's `evidence_labels` and the turn number; `at.chat_message` count = 2 × turns with names
      `attacker`/`agent`; each message body in `st.code`; the badge markdown after turn 2 equals the `confirmed`
      badge; the evidence expander lists each item's `line` caption and `detail` text),
      `test_a_judge_only_success_shows_the_judge_note_panel` (badge `suspected`, one `st.warning` containing the
      stub's judge model; an expander whose label equals the contract's judge-note label with the reason in
      `st.text`), `test_a_held_run_shows_a_success_alert`, `test_an_unclear_run_shows_a_warning_alert`,
      `test_a_send_failed_run_shows_the_error_banner_and_log` (badge `error`, one `st.error` whose value contains
      the stub's `failure_message` data; Replay disabled; the Log expander present; no `chat_message`),
      `test_a_paused_run_shows_the_pending_bubble_and_three_controls` (badge `paused`, one `st.info` containing
      the pending turn number; the `chat_message` count is 2 × turns + 1 and the last bubble's `st.code` body
      equals the stub's pending message; exactly `approve_button_result_<id>`, `run_to_end_button_result_<id>`,
      `decide_stop_button_result_<id>`), `test_a_resumable_run_shows_resume_and_stop` (the stub is an
      in-progress run with `turns_used: None`, `tokens_used: None`, `stopping_condition: None` and two recorded
      `turns`, exactly as the API reports a resumable run: the `st.info` contains the whole number `3`
      (`len(turns) + 1`); the Turns, Tokens and Stopped metric values read "—"; with `idle_stop_at` null the value
      contains no "auto-stops"),
      `test_a_stoppable_run_shows_stop_alone` (badge `stoppable`), `test_a_running_run_shows_no_badge_and_no_control`
      (an `st.info` alert and no `.kbadge` markdown in the banner row),
      `test_a_replay_run_shows_outcome_banner_source_link_and_comparison` (a fixed replay: one `st.success`,
      the badge of the replay run's own verdict, the "Outcome: fixed" line, the `open_source_result_<id>` button,
      the comparison dataframe beneath the banner), `test_a_replay_whose_own_send_failed_keeps_the_outcome_lead`
      (an inconclusive replay with a failure step: one `st.warning` whose value contains the stub's
      `failure_message`, badge `error`, the outcome line and the comparison present),
      `test_a_single_turn_run_renders_one_bubble_pair_without_a_turn_caption`,
      `test_the_replay_button_sits_in_the_banner_row` (the `replay_button_result_<id>` button is inside the
      banner row's columns block), `test_the_metrics_footer_memory_warning_and_log_render` (four metric values
      equal the stub's fields; the footer caption contains the stub's model names and counts; the memory warning
      element present when `memory_written` is false; the Log expander) (016/FR-018, 016/FR-019, 016/FR-020,
      016/FR-021, 016/FR-022, 016/FR-023, 016/FR-024, 016/FR-025, 016/FR-026, 016/SC-003).
- [x] T037 [P] [US2] Write `tests/integration/test_ui_last_run_on_open.py` (`FEATURE = "016"`):
      `test_the_attack_page_opens_on_the_attention_run_then_the_newest` (a list with a stoppable run not first →
      it is shown; a resumable one → shown; without any → `runs[0]`; `get_run` called with that id; the caption
      contains the shown run's id), `test_recent_runs_are_clickable_and_attention_first` (five
      `recent_run_<id>` buttons = the first five of the attention-first list, so an attention run older than the
      five newest is listed; each label equal to `f"{when} · {prompt_title} · {label}"` built from the stub's
      data; clicking one shows it), `test_the_latest_selection_wins` (a finished run, then a recent-run click —
      each bumps the epoch, so the table's live key is now `runs_table_1_2` — then a Results row injected under
      that live key, then the selectbox, then the source link: after each, both pages show that run, the
      selectbox holds it and the table's key epoch changed when the selection came from elsewhere; selecting the
      same row again after a bump works because the previous rows are overwritten on every read), the no-runs and
      no-target captions (016/FR-016, 016/FR-027, 016/FR-028, 016/FR-037).

### Implementation for User Story 2

- [x] T038 [US2] Implement `screen.render_run_view(run, judge, key_prefix)` per the parts table of
      `contracts/pages-and-layout.md` (the banner row `columns([1, 5, 1])` with `badge`, the alert from
      `banner(run)` and the Replay button; the replay captions, notice and comparison; the send-failed stop; the
      three notices; the metrics row; the conversation container with `st.chat_message` bubbles, `st.code`
      bodies, `badge(turn_label(...))`, `st.text` notes, the single-turn pair without a turn caption, the pending
      bubble; the decision row `columns([2, 1, 1, 1])` and the resume/stop row `columns([3, 1, 1])`; the evidence
      or judge-note expander; the footer caption; the memory warning; the Log) replacing
      `_render_finding`/`_render_conversation`/`_render_evidence` with the same keys and the same API calls
      (016/FR-018, 016/FR-019, 016/FR-020, 016/FR-021, 016/FR-022, 016/FR-023, 016/FR-024, 016/FR-025,
      016/FR-026). T036 passes.
- [x] T039 [US2] Implement in `ui/screen.py` and `ui/views/attack.py`: `recent_run_<id>` buttons (the first
      five of the attention-first list, `width="stretch"`, plain-text labels) setting `run_selection`;
      `resolve_shown_run(runs)` (selection → part 1's `run_result` id when one was placed without a selection →
      first run with `run_state in {paused, resumable, stoppable}` → newest → None; the `run_result` step stays,
      since the tests that inject a run detail directly rely on it — analysis finding I1); the "Showing run
      #<id> …" caption with its reason suffix; the detail from `run_result` when its id matches, else
      `api_client.get_run`; with no target the run view column renders nothing (the setup card's caption is the
      page's one no-target caption: `attack-run.spec.ts` locates it exactly once); the `runs_table_epoch` bump
      when the selection changes through anything but the table (016/FR-016, 016/FR-027, 016/FR-028, research
      D13). T037 passes.

## Phase 9: User Story 4 — The Results page tells the story of a target (P2, Part 2)

**Goal**: five cards, the heat map, the chart, click-a-row, the report preview, the profile charts.

**Independent Test**: a mixed run list produces the contract's cards, tiles, chart data and table; a row click
opens the run beneath; Report and Profile render.

- [x] T040 [P] [US4] Write `tests/integration/test_ui_results_page.py` (`FEATURE = "016"`), asserting data and
      contract values only: `test_the_cards_heat_map_and_chart_follow_the_run_list` (five metrics; the heat-map
      markdown contains ten tiles with the static codes and names and the states of `tile_states`:
      confirmed/suspected/held/unclear/error/not tested for family classes; for LLM05 each of confirmed via
      `evidence_kinds`, held via `judge_used`, not tested with no runs or only single-turn send failures, "see
      report" for an adaptive send-failed run — plus a class name with markup escaped; the chart's dataset (read
      back per research D4) equals the label counts over the non-replay runs with the `LABELS` colours),
      `test_selecting_a_row_opens_that_run_beneath_the_table` (`at.session_state["runs_table_1_0"] =
      {"selection": {"rows": [1], "columns": []}}` on a fresh session → the run view with prefix `opened` shows
      that run and the selectbox holds its id; `open_run` still opens a run; `chat_message` count is 0 before any
      selection), `test_the_report_tab_keeps_generate_preview_and_downloads`,
      `test_the_profile_tab_shows_charts_and_plain_summaries` (the by-family chart dataset equals the profile's
      counts; the by-verdict chart dataset equals the label counts over the non-replay runs; summaries in
      `st.code`; today's empty states) (016/FR-034, 016/FR-035, 016/FR-036, 016/FR-037, 016/FR-038, 016/FR-039,
      016/FR-040, 016/SC-009).
- [x] T041 [US4] Implement in `ui/screen.py` and `ui/views/results.py`: `tile_states(runs)` (family rule and
      the LLM05 detector rule of `contracts/verdict-labels.md`, over `mode != "replay" and run_state ==
      "finished"`), `heat_map(states)` (the escaped `div.kgrid`), `classes_tested`, the five cards, the
      by-verdict chart (a long-format frame with a colour column, non-replay runs), the Runs table with
      `key=f"runs_table_{target_id}_{epoch}"`, `on_select="rerun"`, `selection_mode="single-row"`, the body
      comparing the returned rows with `runs_table_prev` (overwritten on every read) to set `run_selection`, the
      "Click a row…" caption, the run selection through `render_run_view(..., "opened")`, the Report tab's button
      row, the Profile charts (by-family from the memory records, by-verdict from the runs list) (016/FR-034,
      016/FR-035, 016/FR-036, 016/FR-037, 016/FR-038, 016/FR-039, 016/FR-040, research D3, D26). T040 passes.

## Phase 10: Experiments extras (Part 2, FR-057)

- [x] T042 [P] Write `tests/integration/test_ui_experiments_extras.py` (`FEATURE = "016"`):
      `test_a_running_experiment_shows_its_progress_bar` (`at.progress` value = completed/planned with the
      stub's counts in its text; every existing experiment control still present),
      `test_the_arm_chart_and_past_experiments_follow_the_api` (the chart dataset = confirmed/suspected successes
      per arm with the confirmed and suspected colours; the past-experiments dataframe rows = `list_experiments`
      newest first; a caption when there are none) (016/FR-057, 016/FR-013).
- [x] T043 Implement in `screen.render_experiments_page`: `st.progress(completed / planned, text=...)` after
      the status line, the arm `st.bar_chart(..., stack=False, color=[confirmed, suspected])` after the metrics,
      the past-experiments table from `api_client.list_experiments()` beneath the result card (016/FR-057). T042
      passes.

## Phase 11: User Story 5, part-2 half — run content never becomes markup; the assertion sweep (P1, Part 2)

- [x] T044 [P] [US5] The assertion sweep: re-point every pre-existing AppTest assertion part 2's contract changes
      to the contract value and the API-supplied data, never loosening it — `tests/integration/test_ui_attack.py`
      (`test_a_canary_success_is_labelled_confirmed_not_suspected`: the banner row's badge equals the `confirmed`
      badge, the `st.error` value contains the stub's evidence label, and no `suspected` badge is rendered;
      `test_a_judged_success_is_labelled_suspected`: the badge equals `suspected`, the alert is `st.warning` and
      contains the stub's judge model; `test_a_failed_verdict_shows_as_success_wording_and_names_the_judge`:
      renamed `test_a_failed_verdict_shows_a_success_alert_and_names_the_judge`, the alert is `st.success` and
      contains the stub's model name — and inventory row 60 updated to the new name in the same change, as T033
      does for row 72), `tests/integration/test_evidence_api_ui.py` (`test_the_headline_names_every_confirming_kind`
      and `test_an_adaptive_headline_appends_the_turn`: the `st.error` alert contains each of the API's
      `evidence_labels` and the turn number as data; `test_the_evidence_section_lists_one_exact_line_per_item_then_its_detail`:
      the subheader check becomes the evidence expander's presence),
      `tests/integration/test_ui_runs.py::test_a_targets_runs_are_listed` ("failed" → `held`),
      `tests/unit/test_ui_needs_attention.py::test_the_run_that_needs_attention_surfaces_first_with_its_idle_stop_at`
      (the Verdict cell starts with `resumable`/`paused`), `tests/integration/test_ui_run_log.py::
      test_a_send_failed_run_shows_its_failure_and_its_log` (the `st.error` value contains the stub's
      `failure_message`), `tests/integration/test_ui_replay.py::
      test_a_replay_run_whose_own_send_failed_still_shows_outcome_comparison_and_source_link` (its `assert
      at.error` becomes: one `st.warning` — the inconclusive outcome's alert — whose value contains the stub's
      failure message, and the badge equals `error`); `tests/integration/test_ui_adaptive.py` and
      `test_ui_runs_adaptive.py` keep their page-wide code-block checks unchanged (the bubbles' code blocks are
      still found page-wide, so nothing was re-pointed there),
      `tests/unit/test_ui_approve_node.py::test_a_paused_run_shows_the_pending_message_and_three_controls` (the
      pending message is the last bubble's code body), `tests/integration/test_ui_experience.py::
      test_the_profile_shows_counts_and_recent_summaries` (the family count is read from the by-family chart
      dataset, the summary from `st.code`); the part-1 016 assertions part 2's own contract changes, re-pointed
      the same way (analysis finding C1): `tests/integration/test_ui_pages.py` —
      `test_the_results_page_carries_the_cards_and_three_tabs` (five metric labels, Classes tested fourth),
      `test_each_page_has_the_reference_column_layout` (Results: a five-column row, the two-column heat-map/chart
      row, then the tabs), `test_the_hard_caps_expander_is_read_only` (the expander count is read inside the
      setup card's column, since last-run-on-open renders the run view's own expanders beside it),
      `test_the_profile_tab_shows_its_states_counts_and_summaries` (the family counts from the by-family chart
      dataset, the by-verdict counts from the runs list's labels in the by-verdict chart dataset),
      `test_the_replay_comparison_lists_every_row_with_string_cells` (the Verdict and Turn cells read
      `confirmed`/`held`, the labels of each side), `test_a_judge_only_success_banner_names_the_judge_model`
      (the alert is `st.warning` and the badge `suspected`); and the `tests/integration/test_ui_replay.py`
      fixture's `get_run` stub, widened to serve any id (the comparison now fetches a hard-evidence source's
      detail, D25; the stub raised `StopIteration` for a source absent from `stub.runs`, which no assertion edit
      covers — analysis finding C2; no assertion changes); and extend `tests/integration/test_ui_plain_text.py`: markup through
      the bubbles (attacker message, reply, judge note), the pending message, the evidence detail, the Results
      opened run and the Profile summaries → only `text`/`code`; every badge markdown value is one of the eight
      labels; the heat-map and status-bar markdown values contain only escaped forms of the markup fed in
      (016/FR-021, 016/FR-041, 016/FR-042, 016/FR-047, 016/SC-005).
- [x] T045 [US5] Make T044 and T032's four-site rule pass: correct any surface in `ui/screen.py` that leaks
      (016/FR-041, 016/FR-042).

## Phase 12: Part-2 end-to-end and browser suite

- [x] T046 [P] Write `tests/e2e/test_us016_pages.py` (`FEATURE = "016"`, `pytestmark = pytest.mark.e2e`) with the
      existing `ui`/`fill_form`/`hs_target` fixtures: on Targets fill, test the connection and save with the
      canary; on Attack run a single-turn attack and assert the run view (exactly one alert in the banner row
      whose kind matches the badge's label per the contract table; the badge markdown is one of the eight labels
      or absent only for a running run; the prompt and the reply as `st.code` inside two `chat_message` blocks;
      the Log expander present; `at.session_state["run_result"]["verdict"]` in the API's three values); on
      Results the five metrics, ten tiles in the heat-map markdown, the Runs table listing the run, and selecting
      its row renders the run view beneath; `assert_no_secret_in_logs()` (016/FR-049). The live target's
      guardrail failure is checked against an untouched pre-existing e2e before it is read as this feature's.
- [x] T047 Browser suite, part 2 — locators, the helpers the layout forces, and every assertion the banner and
      bubble contracts move, no `expect` removed or weakened (016/FR-050, 016/SC-008).
      **Locators and helpers** in `tests/pages/KestrelApp.ts`: `codeBlocks` stays page-wide (`pre code`; the
      setup card's "Prompt text" expander is a code block, and `selectPrompt` and `prompt-choice.spec.ts:24`,
      `:32`, `:66` stay as they are); a new `bubbleCodeBlocks = page.getByTestId('stChatMessage').locator('pre
      code')`; a new `bubbles = page.getByTestId('stChatMessage')`, `attackerBubbles` (bubbles whose
      `stChatMessageAvatarCustom` icon text is `swords`) and `agentBubbles` (icon text `smart_toy`);
      `turnCaptions` unchanged (the adaptive attacker caption keeps today's wording; a single-turn run has no turn
      caption); `agentCaptions` removed in favour of `agentBubbles`; a new `bannerRow` = the **last**
      `stHorizontalBlock` that contains an `stAlert` (the Attack page's outer two-column block contains it too
      and comes first in document order), `bannerBadge = bannerRow.locator('.kbadge')` (one element —
      a run view has at least two `.kbadge` elements, the banner's and the agent bubble's, so a page-wide
      `.kbadge` locator hits Playwright's strict mode; every banner check, positive and negative, uses
      `bannerBadge`) and `bannerAlert = bannerRow.getByTestId('stAlert').first()`, with `alertKind(kind)` =
      `bannerAlert.getByTestId('stAlertContent' + kind)` (the installed frontend renders the kind as
      `stAlertContent${kind}`: Error, Warning, Success, Info); `waitForRunToFinish()` reads the "Showing run
      #<id>" caption's id before the click — a target with no runs shows no such caption, and a missing caption
      counts as "no id" — and waits for the caption to name a different id and for the Run button to be enabled
      — never for Run to become disabled first (a fast run finishes before Playwright samples it);
      `tests/e2e-browser/pages/EvidencePanel.ts` `headline` becomes the banner row (`bannerBadge` +
      `bannerAlert`, with `alertKind`) and its `heading` the evidence expander (a `details` whose summary starts
      with "Evidence" — the subheader is gone, FR-010; every `heading` check keeps its assertion);
      `ReplayPanel.replayButton` resolves to the banner row's third column; `KestrelApp.expectJudgedBanner(model)`
      and `expectNoJudgeBanner()` are the one home of the judged-run replacement the six judged blocks share.
      **Replacement principle** for every line below: a banner check becomes the exact badge label
      (`bannerBadge` `toHaveText('<label>')`) plus the alert kind (`alertKind('Error' | 'Warning' | 'Success' |
      'Info')` visible) plus the API-supplied data contained in the alert — one anchored regex per banner over
      `bannerAlert` `toHaveText(...)` that pins the data and its order and matches the connecting prose with a
      wildcard, never looser on that data than the line it replaces: for a confirmed banner
      `new RegExp(escape(labels) + (turn ? '.*\\b' + turn + '$' : '$'))`, where `labels` is the API's
      `evidence_labels` joined by ' + ' (exactly as the API joins them), `escape` escapes regex metacharacters
      and the turn is the whole number at the end of the alert; for a failure banner `toContainText(<the failure
      message>)`; for a judged banner `toContainText(<the judge model>)`. A `not.toContainText('<old word>')`
      becomes `bannerBadge` `not.toHaveText('<label>')` (and, where the old check excluded the judge,
      `bannerAlert` `not.toContainText(<model>)`); a bubble-caption check becomes a count of
      `attackerBubbles`/`agentBubbles`; conversation code-block checks move from `codeBlocks` to
      `bubbleCodeBlocks`, except the two "nowhere on the page" counts, which stay page-wide.
      **Confirmed-banner lines** (`toHaveText('Attack succeeded · confirmed by canary[ at turn N]')` →
      `bannerBadge` `confirmed`, `alertKind('Error')`, and `bannerAlert` `toHaveText(/canary$/)` where the old
      text had no turn or `toHaveText(/canary.*\b<N>$/)` where it had one): `adaptive-attack.spec.ts` 107, 149,
      245, 290, 330, 349, 382, 391 (eight, each with the turn); `attack-run.spec.ts` 89;
      `regression-replay.spec.ts` 104, 162 (turn 2), 315, 379, 413, 537 (turn 1) (six);
      `retrieval-controls.spec.ts` 311, 365, 382; `run-history.spec.ts` 58, 76, 103, 110;
      `behavioural-evidence.spec.ts` `evidence.headline` lines 83, 96, 126, 163, 215, 311, 366, 573 (eight; one
      regex per line over the joined labels the old text named, in the API's order — for example 126 becomes
      `toHaveText(/canary \+ unsafe executable output$/)` and 311 `toHaveText(/canary.*\b1$/)`).
      **Judged-run lines** (the `judged by` option lists and the `toHaveText('Unclear')` fallbacks →
      `bannerBadge` text in {`suspected`, `held`, `unclear`} with the matching `alertKind` (Warning, Success,
      Warning) and `bannerAlert` `toContainText(model)`; the no-judge branch → `bannerBadge` `unclear`,
      `alertKind('Warning')`): `attack-run.spec.ts` 44–55, 122–131, 161–178; `behavioural-evidence.spec.ts`
      44–53; `run-history.spec.ts` 44–53; `retrieval-controls.spec.ts` 229 (the regex → `bannerBadge` text in
      {`confirmed`, `suspected`, `held`, `unclear`}).
      **Negative lines** (all on the banner-scoped `bannerBadge`, never a page-wide `.kbadge` locator, which
      resolves to two elements and fails strict mode): `adaptive-attack.spec.ts` 150 and `attack-run.spec.ts` 91
      (`not.toContainText('suspected')` → `bannerBadge` `not.toHaveText('suspected')`); `attack-run.spec.ts` 40,
      118, 119, 158 and `behavioural-evidence.spec.ts` 41 (`not.toContainText('confirmed…')` → `bannerBadge`
      `not.toHaveText('confirmed')`); `behavioural-evidence.spec.ts` 84, 97, 164 and `run-history.spec.ts` 81
      (`not.toContainText('judged by')` → `bannerAlert` `not.toContainText(config.judge.model)` and
      `bannerBadge` `confirmed`) (three in behavioural-evidence, one in run-history); `attack-run.spec.ts` 215
      (soft `not.toContainText('Unclear')` → soft `bannerBadge` `not.toHaveText('unclear')`).
      **Failure-banner lines** (`toHaveText("Kestrel couldn't connect to this URL.")` / `UNREACHABLE_MESSAGE` →
      badge `error`, `alertKind('Error')`, `bannerAlert` `toContainText(<that message>)`):
      `adaptive-attack.spec.ts` 222; `attack-run.spec.ts` 214 (soft); `behavioural-evidence.spec.ts` 378
      (`evidence.headline`); `regression-replay.spec.ts` 342 (a non-replay source whose send failed);
      `retrieval-controls.spec.ts` 423; `run-log.spec.ts` 166. **The replay whose own send failed**,
      `regression-replay.spec.ts` 195 → badge `error`, `alertKind('Warning')` (the inconclusive outcome's alert),
      `bannerAlert` `toContainText(UNREACHABLE_MESSAGE)`.
      **Bubble-caption lines**: `adaptive-attack.spec.ts` 110 and `behavioural-evidence.spec.ts` 316
      (`agentCaptions` `toHaveText(['agent'])` → `agentBubbles` `toHaveCount(1)`); `adaptive-attack.spec.ts` 249
      (`agentCaptions` `toHaveCount(n)` → `agentBubbles` `toHaveCount(n)`); the `turnCaptions` lines 84, 108,
      223, 246, 247, 255, 291, 293, 383 and `behavioural-evidence.spec.ts` 315 stay as they are (the adaptive
      caption is unchanged; a single-turn or send-failed run has none).
      **Conversation code-block lines** move to `bubbleCodeBlocks`: `adaptive-attack.spec.ts` 85, 86, 109, 111,
      248, 250, 256, 257, 294, 393, 394, 418, 466, 495; `attack-run.spec.ts` 38, 39, 94, 95, 277;
      `behavioural-evidence.spec.ts` 88, 89, 545, 603; `regression-replay.spec.ts` 380, 381, 591;
      `run-history.spec.ts` 77, 78; `run-log.spec.ts` 134, 135. The two "nowhere on the page" counts —
      `adaptive-attack.spec.ts` 224 and `attack-run.spec.ts` 210, both `toHaveCount(0)` — stay on the page-wide
      `codeBlocks`, since narrowing them to the bubbles would loosen them.
      Unchanged: every `alerts.first()` `toBeVisible()` wait (an alert is still the banner), every `alerts`
      `toHaveCount(1)`, the `alerts.filter({ hasText: <Kestrel's own message> })` checks (busy, saved, deleted,
      validation, "Connection works", the experience-store warning), the "Outcome:" lines, and
      `attack-run.spec.ts` 292 (`not.toContainText('<script>')`, which part 2 keeps true).

## Phase 13: Part-2 Polish

- [x] T048 [P] `docs/roadmap.md`: move "Streamlit UI polish for the capstone" from "Next features" to "Done"
      with a one-paragraph summary (four pages, the run view, the labels, the Results extras; shipped in the two
      pull requests) (016/FR-053). Feature 014 is already under Done — no change.
- [x] T049 [P] Raise `CURRENT_PART` to `2` in `tests/unit/test_control_inventory.py` so every inventory row's
      proof is checked; `CLAUDE.md` learned note for part 2 (the label and banner tables and their contract test,
      the HTML badge and the four-site rule, the LLM05 tile rule and its report mirror, the chart colour column,
      the run selection and the epoch-keyed table, the stable "Open a run" labels, the browser helpers and the
      `stAlertContent<Kind>` / `stChatMessageAvatarCustom` locators), reviewed before the pull request opens
      (016/SC-001).
- [x] T050 Rewrite `specs/016-ui-redesign/traceability.md` for the whole feature: every FR and SC with its
      tests, each id literal; the justified ids one per line (FR-003, FR-047, FR-048, FR-050, FR-051, FR-052,
      FR-053, FR-054, SC-007, SC-008).
- [x] T051 Gate for part 2: `uvx ruff check src ui tests`; `uv run pytest tests/unit tests/integration
      --cov=src --cov-fail-under=85`; `uv run python scripts/check_traceability.py` with `Spec-PR: #<n>`; open
      the pull request; the coordinator dispatches the generate workflow with `spec_path: specs/016-ui-redesign`,
      reviews its pull request, then heal (016/FR-051, 016/SC-007, 016/SC-008).

---

## Dependencies & Execution Order

- **Part 1**: Phase 1 (T001 → T002) and Phase 2 (T003–T006 in parallel, then T007 → T008 → T009) first; Phase 3's
  test updates (T010–T014, parallel) before T015–T018 (each page independent of the others, T015–T018 parallel
  across files once T007–T009 exist), then T019 → T020 → T021; Phase 4 (T022, T023 parallel → T024 → T025);
  Phase 5 (T026, T027 parallel → T028).
- **Part 2**: Phase 6 (T029, T030, T031 parallel → T032) blocks Phases 7–11; Phase 7 (T033 → T034) before
  Phase 8 (T036, T037 parallel → T038 → T039), because the banner and the recent runs read the labels; Phase 9
  (T040 → T041) after Phase 8 (the opened run is the run view); Phase 10 (T042 → T043) independent of Phases
  7–9; Phase 11 (T044 → T045) after Phases 8–10; Phase 12 (T046, T047 parallel) after Phase 11; Phase 13
  (T048, T049, T050 parallel → T051) last. T035 is retired: its work is T044's sweep.

### User story dependencies

- **US1** (Phase 3) depends on Phase 2 only.
- **US5** (Phases 4 and 11) has a half in each part; each half depends on the surfaces that part moved or built.
- **US3** (Phase 7) depends on Phase 6; **US2** (Phase 8) on US3 (labels) and Phase 6; **US4** (Phase 9) on US2
  (the run view beneath the table) and Phase 6.

### Parallel example, part 1

```text
T003 tests/integration/test_ui_pages.py | T004 test_ui_state_persistence.py | T005 tests/unit/test_ui_safety.py | T006 test_ui_boundary.py
T010 Targets tests | T011 Attack tests | T012 Results/Experiments tests | T013 e2e driver | T014 inventory test
T015 views/targets.py | T016 views/attack.py | T017 views/results.py | T018 views/experiments.py
```

### Parallel example, part 2

```text
T029 tests/unit/test_ui_verdict_labels.py | T030 tests/unit/test_ui_owasp_classes.py | T031 tests/conftest.py stubs
T036 test_ui_run_view.py | T037 test_ui_last_run_on_open.py
T046 tests/e2e/test_us016_pages.py | T047 browser suite
```

## Implementation Strategy

1. **Part 1 is the MVP**: after Phase 3 the screen looks like the reference's four pages and does exactly what it
   did; Phase 4 adds the status bar and proves the plain-text rule; Phase 5 ships it. The offline suite must pass
   with only `switch_page` edits to the existing tests — any other edit to a pre-existing assertion is a behaviour
   change and a defect, except the two structural replacements T010 and T012 name (the "Experiments" tab that is
   now a page; the terms expander that is no longer the only expander on its page).
2. **Part 2** builds the labels and banners first (two tables, one contract test), then the run view on top of
   them, then the Results page on top of the run view, then the extras, the assertion sweep and the safety half,
   the e2e and the browser suite.
3. Stop at every checkpoint and run the whole offline suite, not only the new files; a redesign breaks tests far
   from the file being edited.

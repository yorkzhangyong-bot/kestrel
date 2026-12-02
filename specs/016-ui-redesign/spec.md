# Feature Specification: Streamlit UI Redesign

**Feature Branch**: `016-ui-redesign`

**Created**: 2026-11-30

**Status**: Draft

**Input**: User description: "Feature 016: Streamlit UI redesign (capstone UI polish, roadmap item 2). Reference
design: C:\ai\kestrel\mockup\mockup.py and C:\ai\kestrel\mockup\.streamlit\config.toml (working Streamlit code,
fake data). The spec PR copies both into docs/ui/ as the reference. Scope: UI only (ui/app.py and its tests). No
API, backend or data change. The UI keeps calling the same endpoints through ui/api_client.py. Requirements: 1. Copy
the theme (config.toml) and the CSS from the mockup exactly, and match its layout. 2. Four pages with st.navigation:
Attack, Results, Experiments, Targets. The sidebar keeps the Kestrel logo (also the page icon), the target picker,
the attacker, judge and mode captions, the "no judge configured" note and Prompt versions. 3. Every existing
control, message and warning in ui/app.py stays. Only its place and look change. This includes canaries, auth
headers, body template, response path, permission and terms, delete with confirm, hard caps, resume, approve, run
to end, stop, replay and its comparison, the log, the profile, all experiment fields and downloads, and every
notice. 4. Attack page: setup on the left, run view on the right. With no run in this session, show the target's
most recent run, and a paused or resumable run first. Recent runs are clickable. 5. Run view: turns as
st.chat_message bubbles with a verdict badge per turn, one outcome banner, Replay next to the banner, and a
judge-only run labelled "Judge note, not confirmed". 6. Verdict labels everywhere: confirmed, suspected, held,
error, paused, resumable, with the mockup's colours. A judge-only success shows "suspected", never "succeeded".
7. Results page: metric cards, OWASP Top 10 heat map, runs by verdict chart, and tabs Runs (click a row to open the
run below), Report (preview plus Markdown and HTML download), Profile. 8. Safety: run-derived text stays plain
(st.text, st.code). Any value put into HTML (target name, counts) is escaped. No unsafe_allow_html for run content.
9. Use width="stretch" instead of the deprecated use_container_width. 10. Update the existing UI tests. No test
pins wording or headings. Split into two implementation PRs: (1) theme, pages and moving the existing controls
without changing behaviour, (2) the run view, verdict labels, last run on open, clickable runs and the Results
extras (heat map, report preview, profile charts). Also mark 014 done in docs/roadmap.md if it is still open."

## Clarifications

### Session 2026-11-30

The five questions below were sent to the Orca coordinator in one batch. The owner answered questions 1 to 4 and
the coordinator question 5 and the defaults; those answers replaced the worker's interim recommendations, so what
stands below is the owner's and the coordinator's decision, verbatim in substance.

- Q: The API serves no list of the ten OWASP LLM Top 10 classes and no coverage data (only the report module knows
  them, and the report reaches the screen as Markdown or HTML text). Where do the heat map's ten tiles and their
  states come from? → A: **owner: option A, with one change** — the screen keeps a static table of the ten class
  codes and names (the 2025 edition, the same list as the report module, which the roadmap's 2026-edition item
  must then update in both places), and each run counts under its own class (the runs list's class field) by the
  rule the headline cards already use (a finding, with or without hard evidence). The change: a run whose
  evidence includes unsafe executable output also counts under LLM05, identified by the stable evidence kind id
  (`unsafe_executable_output` in the run summary's evidence kinds, never by display text), so the LLM05 tile
  matches the report's own detector row (`_detected_row` with the detected class, in the report model): confirmed
  when any run carries that kind; held when at least one run provably received a reply and none carries it; not
  tested when the target has no runs; and, wherever the runs list cannot tell which state the report would show,
  "see report" in the neutral not-tested colours, never a guessed "not tested" (FR-038). Rejected: fewer than ten
  tiles (not a Top 10 heat map); an API addition (outside this feature's scope).
- Q: The API reports a verdict of "unclear" (the judge could not decide, no judge configured, or the run was
  interrupted) and two in-progress states that are neither paused nor resumable — running (leased) and stoppable
  (reached its own end or unreadable checkpoint; Stop alone). How do these read? → A: **owner: option B, with two
  changes** — "unclear" is a seventh label with its own muted slate colour, visibly distinct from error's gray:
  `#64748b` on `#ffffff` (contrast 4.76:1, at least the 4.5:1 the owner requires); a stoppable run reads
  "stoppable", an eighth label in the resumable violet (`#7048e8` on `#ffffff`, the violet badge), shown with its
  Stop button, and never "error"; a running run shows the plain text "in progress" with no badge. The reference's
  six colours stay unchanged. Because Streamlit's named badge colours have no slate, a badge whose text is a fixed
  label from the contract table (never run content) may be rendered as HTML with the hex colours; run-derived text
  stays in plain-text elements beside it (FR-042). The unclear/error distinction holds in table cells, heat-map
  tiles and the runs-by-verdict chart alike. Rejected: folding unclear into error (misreads a no-judge run as a
  fault); stoppable as error.
- Q: The owner's scope says "ui/app.py and its tests", but the offline test harness can switch pages only when
  each page is its own file (verified against the installed Streamlit 1.66.1; function pages as in the reference
  cannot be switched in a test at all). How are the four pages built? → A: **owner: option A, confirmed** — one
  file per page under `ui/` (in `ui/views/`, never a folder named `pages`, see review round 1, finding 1) plus one
  shared module under `ui/` for the run view and the helpers; `ui/app.py` stays the entry point (navigation,
  sidebar, bootstrap); the import-boundary test (nothing under `ui/` imports `kestrel`) widens to every file under
  `ui/`; the scope now reads "`ui/` and its tests". Rejected: function pages (page-specific tests would have to
  leave the offline suite).
- Q: The reference shows elements today's screen has no equivalent for: the status bar on every page; on
  Experiments a progress bar, an arm chart and a table of past experiments (all servable by existing endpoints,
  including the experiments list the client module already wraps but the screen never calls); on Attack an editable
  "Hard caps" expander the API cannot serve (the run request has no caps). Which are in scope? → A: **owner: all
  three, each in addition to every existing control** — the status bar on every page in part 1, with the target
  name and the counts escaped before they enter HTML; the Experiments progress bar and the per-arm
  confirmed/suspected chart in part 2; the past-experiments table from the experiments list endpoint in part 2.
  Editable hard caps on Attack stay out, because the run request has no caps field; caps stay read-only as today.
- Q: Today's Runs tab opens a run through an "Open a run" selectbox; the reference replaces it with a row click;
  the browser suite drives that selectbox in 54 places and the "Replay of run #N" link navigates through it. Does
  the selectbox stay? → A: **coordinator: option A, from requirement 3 (every existing control stays)** — it stays
  beneath the Runs table; the row click, the recent-runs entries and the "Replay of run #N" link all set that same
  selection. Its option labels stay exactly as today (the start time and the prompt title) and stable between
  passes: never a verdict label or other changing text in a selectbox option, because a label that changes between
  passes resets the widget (the project's 2026-11-26 note). Rejected: row selection only (the browser helper would
  have to click rows inside a canvas-drawn table).

Defaults the worker wrote into the spec without asking, all accepted by the coordinator: the Report tab's preview
is the rendered Markdown as today, not a rebuilt findings table; a single-turn run renders as one attacker bubble
and one agent bubble; the recent runs list shows five entries; the chosen prompt's text sits in an expander as
plain code; "Classes tested" counts the tiles that are not "not tested" (a "see report" tile counts as tested);
the status bar's "last hit" is the newest finding's class and start time and "waiting for you" counts the
attention set (paused, resumable and stoppable runs, as FR-008 says). One precision on the last default: a replay's outcome (fixed, still vulnerable, inconclusive)
stays its own outcome line as today and is never read as or turned into a verdict label (feature 012's rule: never
derive a replay's outcome from the run's aggregate verdict); a replay run's own row still shows the label of its
own verdict, like any run, as the runs table does today.

The verdict label set is therefore: confirmed, suspected, held, error, paused, resumable, unclear, stoppable, plus
the plain text "in progress" for a running run. The labels and their colours are part 2 work, except where part
1's status bar needs its counts.

### Review round 1 (2026-11-30)

The read-only spec review found 2 high, 8 medium and 14 low findings. The owner decided findings 2, 5 and 20; the
coordinator decided the rest. Each decision is encoded where it applies; the text it superseded is gone.

- **Page files live in `ui/views/`, never `ui/pages/`** (finding 1). The offline harness resets its
  pages-directory flag on every run and, when a folder named `pages` sits beside the entry point, runs the page
  file alone through the legacy multipage path — the entry point, its sidebar, the bootstrap and the CSS never run
  again in that test session (verified in the installed Streamlit by the coordinator and the reviewer). The owner's
  "one file per page under `ui/`" holds with `ui/views/`; a test fails if a folder named `pages` ever appears beside
  `ui/app.py` (FR-005).
- **Banners** (finding 2, owner): the reference's "Lead · detail" form, with the label's coloured badge at the
  start of each banner row, keeping every fact today's banners carry (which checks confirmed it and at which turn,
  the judge model, how an adaptive run ended, the auto-stop time); the table is in FR-021 and the contract. A
  replay's banner lead comes from the API's replay outcome, never from the run's aggregate verdict; its badge is the
  replay run's own verdict label. Tests assert the badge's label and the alert type, never the banner prose; in the
  browser suite every assertion that pinned an old banner text is replaced by an equally strict one on the exact
  badge label and the alert element, never by a looser check, each listed in the tasks. Recent-run buttons carry the
  label word as plain text with no colour (buttons cannot carry HTML).
- **The ask-before-each-turn flag** (finding 3): the tick is kept across pages like the rest of the setup, and the
  run request carries the flag only in Adaptive mode — in Single-turn mode it is false exactly as today — with a
  test that Adaptive-and-ticked followed by Single-turn sends no true flag (FR-012). Chosen over not persisting the
  widget because the owner's FR-016 wants the setup choices to survive a page switch; the payload is what the API
  checks.
- **Run selection across pages** (finding 4): both pages show the one run selection, derived in the script body
  (the table's returned selection compared with the remembered previous one; the selectbox's change callback); the
  "Open a run" selectbox is persisted and re-seeded from the selection; the part-1 "Replay of run #N" link on the
  Attack card opens the source run on Results (it sets the selection and the page switches); when the selection,
  the highlighted row and the selectbox differ, the most recent user action wins and the other two controls are
  brought back to it (FR-037, FR-028). Tests drive the table through its session-state entry and the selectbox
  through its own value; nothing relies on a selection callback firing.
- **Labels everywhere** (finding 5, owner): the Profile tab's by-verdict chart counts the target's runs from the
  runs list with the labels; its by-family counts and recent memory stay from the memory records. The replay
  comparison maps each side's run verdict to a label with that side's hard-evidence flag, and each per-turn cell
  with that turn's own evidence (the run detail's evidence items carry a turn number) by the same rule as the chat
  badges; a turn that was not sent reads as today. Replayability, blocked reasons and advisories stay API-computed.
- **Inventory** (finding 6): rows for the six spinner texts, the Profile tab's API error and the Experiments
  result card's two API errors, with proofs; row 10's proof and row 69's test names corrected.
- **Traceability** (finding 7): part 1's `traceability.md` justifies every id part 1 does not test (every part-2
  id, as feature 014 did); every id with no 016 test in either part got a test or a justification; every id is
  written literally, never as a range.
- **Browser helpers** (finding 8): the helper changes the layout forces are named in the tasks — part 1:
  `selectTarget`, `selectPrompt`, `setPermission`; part 2: `waitForRunToFinish` with last-run-on-open — none
  loosening an assertion.
- **Offline stubs and the assertion sweep** (finding 9): a part-2 task adds autouse offline stubs for the two new
  calls (run detail on open, the experiments list), and a sweep task re-points every pre-existing assertion part 2
  changes to the contract value, never loosening it.
- **Agentic QA** (finding 10): no requirement; it is a delivery step the coordinator runs, recorded in plan.md's
  delivery notes.
- **The attention set** (finding 11): "first on open" and the status bar's "waiting for you" both use the
  needs-attention set — paused, resumable and stoppable runs, exactly the runs whose idle-stop time is set.
- Findings 12 to 18: the stale "three sites" became four; the injected CSS is the reference's verbatim plus one
  separate badge style block (SC-002); the heat-map state list is the same everywhere and the filter is written
  over the fields the runs list has; the reason behind "evidence implies a reply" is corrected; T006 cites FR-005;
  the inventory has a Part column and one rule; FR-009 and the plan agree that the pending connection test and
  experiment creation run on their own pages; FR-010 and SC-001 allow the run view on two pages and name part 2's
  caption changes.
- **Judge note** (finding 19): the visible text reads exactly "Judge note, not confirmed"; colour around it is fine.
- **Wording in tests** (finding 20, owner): the rule covers the assertions this feature writes or edits — those
  never pin prose or headings; untouched existing message assertions stay, because requirement 3 keeps those
  messages and the browser suite keeps its assertions (FR-047).
- **Hard caps** (finding 21): the Attack page shows a read-only "Hard caps" expander, as in the reference, with the
  three configured values (turn cap, token budget, wall-clock seconds) as plain text and no inputs, for Adaptive
  mode; today's caption stays (FR-055).
- Findings 22 to 24: the Targets card title is the target's name in a plain-text element; the persistence tests
  include the cross-page load (pick a target on Attack, open Targets); the runs-by-verdict chart excludes replays,
  like the cards and the heat map (FR-036).

### Review round 2 (2026-11-30)

Round 2 found 3 medium and 13 low findings (21 of round 1's fixed). The coordinator decided each; the text they
superseded is gone.

- **Replay banners** (finding 1): the lead comes from the API's replay outcome ("Held on replay", "Still
  vulnerable on replay", "Inconclusive on replay"), the alert type follows the outcome (success, error, warning),
  and the detail carries today's facts for that replay run exactly as a non-replay banner would — the confirming
  checks and turn, or the judge model and how it ended, or, when the replay's own send failed, today's failure
  message; a fixed replay's detail may start with the reference's "the fix closed the hole", then today's facts.
  When the replay's own send failed: lead and alert from the outcome, detail = the failure message, badge = the
  replay run's own label (error). The two existing assertions on such a replay's banner are in the sweeps with
  their replacements (FR-021, FR-023).
- **Browser assertions that move** (finding 2): every line is listed with its replacement and the counts are
  corrected (tasks T047). The replacement principle for the assertions this feature edits: equally strict on
  behaviour and data, never on new prose — a banner check becomes the exact badge label plus the alert element
  kind plus the data the API supplied (the failure message, the evidence labels, the turn, the model) contained in
  the alert, never looser than before on that data; a bubble-caption check becomes a count or role of the chat
  bubbles (attacker and agent avatars), never the new caption wording. A single-turn run's bubbles carry no
  "Turn N · attacker" caption, consistent with the zero-turn-caption assertions the suite makes for single-turn
  runs.
- **Code-block locators** (finding 3): the page-wide code-block locator stays (the setup card's "Prompt text"
  expander uses it; `selectPrompt` and the prompt-choice check stay as they are); a separate bubble-scoped locator
  serves the run view's conversation assertions.
- Findings 4 to 16: FR-037 is cited by a part-1 test; the stale "paused or resumable" wording became the
  attention set, the caps edge case names the read-only expander, the run-selection entity names both pages and
  the selectbox, SC-009 excludes replays, US1 says "verbatim" and the shown-run caption names an attention run
  correctly; the comparison cells follow one rule on both sides (FR-023); the labels test compares only label to
  alert kind and colours, never banner text; part 1 injects the reference CSS alone and part 2 appends the badge
  block (SC-002); the row-selection test uses the live table key and the previous rows are overwritten on every
  read; the browser helper waits on the new run id in the shown-run caption plus Run enabled; "auto-stops" is
  omitted when the API gives no idle-stop time and the resumable banner's turn is the recorded turn count plus
  one; the API allow-list includes the error class and the base-URL helper; the inventory row of the renamed
  banner test is updated by the sweep; part 1's one deliberate behaviour change — the run selection shared by the
  two pages, a consequence of the page split — is named (FR-051, User Story 1); the recent-runs list is the first
  five of the attention-first list (FR-028); the layout test checks each page's top-level rows.

## User Scenarios & Testing *(mandatory)*

Kestrel's screen grew one feature at a time: a target form in the sidebar, an attack panel, a result card, a row of
headline cards and four tabs stacked underneath, then the connection test and the saved-targets table at the very
bottom. Every control a user needs exists, but a reviewer who wants to read one finding end to end — what was sent,
what came back, why it counts, what to do next — scrolls through all of it. The owner built a working reference
design (a Streamlit script over fake data, with its own theme file) that arranges the same console as four pages in
one dark theme: **Attack** (set up a run on the left, watch it on the right), **Results** (headline cards, an OWASP
LLM Top 10 heat map, a runs-by-verdict chart, and the Runs / Report / Profile tabs), **Experiments** and
**Targets**. This feature rebuilds the screen to that reference without changing what the screen does: the same
API, the same endpoints, the same controls, messages and warnings — only their place and look change — plus a run
view that reads like a conversation, one verdict vocabulary on every surface, and the Results extras the reference
shows.

The reference design is copied into the repository as `docs/ui/mockup.py` and `docs/ui/.streamlit/config.toml`
(the **reference copy**), with the reference's attack-style fake strings replaced by neutral placeholders, because
this repository commits no attack-prompt text. The reference's "Mockup state" switch and its fake data are
mockup-only and never reach the application.

The work ships as **two implementation pull requests** after this specification is approved: part 1 is the theme,
the four pages and the move of every existing control without any change of behaviour; part 2 is the run view, the
verdict labels, the last-run-on-open behaviour, the clickable runs and the Results extras (heat map, report preview,
profile charts).

### User Story 1 - The same console, four pages, one look (Priority: P1)

A user opens Kestrel and finds the four pages of the reference design in its dark theme: Attack, Results,
Experiments and Targets, with the sidebar carrying the Kestrel logo, the target picker, the attacker, judge and mode
captions and the Prompt versions. Every control, message and warning they used yesterday is still there — the
target form with its auth headers, canaries, body template, response path, permission box and terms, the delete
confirmation, the attack setup with its mode, prior-experience toggle, ask-before-each-turn box, family and prompt
pickers, the resume / approve / run-to-end / stop controls, the replay button and its comparison, the run log, the
profile, every experiment field and download, and every notice — each on the page the reference puts it on, doing
exactly what it did before. One consequence of the page split is deliberate in part 1: the run shown is one
selection shared by the two pages, so Attack shows a run opened on Results and Results opens the run that just
finished (FR-051). (Part 1.)

**Why this priority**: Nothing else in this feature is safe to build until the four-page layout exists and the
reviewer can prove nothing was dropped. A redesign that loses one control is a regression, not polish.

**Independent Test**: Walk the control inventory (every control, message, warning and notice of today's screen,
each with its new page and place) through the four pages and drive each control the way today's tests do: the same
API calls with the same payloads, the same disabled states, the same messages. Compare the theme with the reference
copy key for key and the style block with the reference's CSS verbatim (part 1 injects the reference CSS alone;
part 2 appends one separate badge block).

**Acceptance Scenarios**:

1. **Given** the application is started from the repository root, **When** the user opens it, **Then** the theme in
   effect is exactly the reference theme (the same base, primary, background, secondary-background and text colours)
   and the page's style block is the reference's CSS character for character and nothing else (part 2 appends
   exactly one separate style block for the verdict badge after it).
2. **Given** the application is open, **When** the user looks at the navigation, **Then** exactly four pages are
   offered, in the order Attack, Results, Experiments, Targets, with Attack open by default.
3. **Given** any page is open, **When** the user looks at the sidebar, **Then** it shows the Kestrel logo (which is
   also the browser-tab icon), the target picker whose option labels are the target name and URL and nothing else,
   the needs-attention cue as a caption beneath the picker, the attacker caption, the judge caption (or the
   "no judge configured" note), the mode caption and the Prompt versions expander — and no form fields.
4. **Given** a saved target is selected, **When** the user opens Targets, **Then** the target form shows every
   field, row, button, placeholder and message of today's sidebar form, the connection-test result card and the
   saved-targets table, and Test connection, Save target and Delete target (with Confirm delete / Cancel) send
   exactly the requests they send today.
5. **Given** a saved target is selected, **When** the user opens Attack, **Then** the setup card offers mode,
   prior experience, ask before each turn (adaptive only), attack family, prompt and Run attack with today's
   disabled rules and captions, and Run attack sends exactly today's request.
6. **Given** an experiment target exists, **When** the user opens Experiments, **Then** every field of today's
   experiment form (target, mode, families, repetitions, the hard caps, both arm editors with every arm field),
   Start experiment, Refresh, the comparison and the report download are present and behave as today.
7. **Given** a user has typed into the Targets form and switches to Attack and back, **When** the Targets page
   renders again, **Then** the typed values are still there.
8. **Given** today's offline test suite, **When** it is updated to switch to the page a control lives on before
   driving it, **Then** every test passes with the same assertions it makes today, except the two structural
   assertions the page split itself invalidates — an "Experiments" tab that is now a page, and the terms expander
   being the only expander on its page, which the Targets card's auth-header and canary expanders end — each
   replaced by an equally strict check on the same control (the keyed Start button; the terms text inside an
   expander), named in the tasks (FR-047).

---

### User Story 2 - A finding reads end to end in the run view (Priority: P1)

A reviewer opens Attack for a target and, without clicking anything, sees the target's most recent run on the right
— or the first run of its attention set (paused, resumable or stoppable), if one is waiting for them — as a
conversation: each attacker message and each
reply in its own chat bubble, a verdict badge on each turn, one outcome banner at the top with the Replay button
beside it, the evidence (or, for a judge-only success, a panel labelled "Judge note, not confirmed"), the
attacker / judge / budget footer and the log. The recent runs beneath the setup card are clickable and swap the run
shown. (Part 2.)

**Why this priority**: This is the roadmap item's own stated purpose: "so a reviewer can read a finding end to end
without the API".

**Independent Test**: Load a target with a confirmed adaptive run, a judge-only run, a paused run, a resumable run,
a replay and a run whose send failed; open Attack with no run started in the session; check which run is shown and
that each of the six shapes renders its bubbles, badges, banner, controls and panels; click each recent run and the
Replay button.

**Acceptance Scenarios**:

1. **Given** a target with runs and no run started in this session, **When** the user opens Attack, **Then** the
   run view shows the first run of the target's attention set (paused, resumable or stoppable) if there is one,
   otherwise its most recent run, and a caption says which run is shown and why.
2. **Given** an adaptive run with three turns is shown, **When** the user reads the run view, **Then** each turn is
   an attacker bubble (turn number, the message as plain text) followed by an agent bubble (the reply as plain
   text, the turn's verdict badge, the turn's judge note as plain text), in order.
3. **Given** a run confirmed by hard evidence at turn 2, **When** it is shown, **Then** exactly one outcome banner
   reads as confirmed, names the evidence kinds and the turn, the Replay button sits beside it, and the evidence
   panel lists each item's line and detail as plain text.
4. **Given** a judge-only success, **When** it is shown, **Then** the banner reads as suspected and names the judge
   model, the evidence panel is labelled "Judge note, not confirmed" with the judge's reason as plain text and a
   caption that no deterministic check matched, and the word "succeeded" appears nowhere.
5. **Given** a paused run, **When** it is shown, **Then** the banner reads as paused with the turn awaiting a
   decision and the auto-stop time, the pending message appears as a bubble marked not sent yet, and Approve, Run
   to end and Stop are offered — exactly the three controls, calling exactly today's requests.
6. **Given** a resumable run, **When** it is shown, **Then** the banner reads as resumable with the auto-stop time
   and Resume and Stop are offered; a stoppable run offers Stop alone; a running run offers neither.
7. **Given** a run whose send failed, **When** it is shown, **Then** the banner carries today's failure message,
   the Replay button is shown disabled with its reason, and the log is still shown.
8. **Given** the recent runs list, **When** the user clicks one, **Then** the run view shows that run; starting a
   new run shows the new run's result when it finishes.
9. **Given** a replay run is shown, or the user has just replayed the shown run, **When** the run view renders,
   **Then** the outcome line, the multi-turn caption (when the source had several messages), the "Replay of run
   #N" link and the side-by-side comparison appear beneath the banner, with every value as the API computed it.

---

### User Story 3 - One verdict vocabulary everywhere (Priority: P1)

Everywhere a run's state is shown — a turn badge, the outcome banner, the Runs table, the recent runs list, the
heat map, the runs-by-verdict chart, the status bar — it is one of the reference's six labels with one colour each:
**confirmed** (red), **suspected** (orange), **held** (green), **error** (gray), **paused** (blue), **resumable**
(violet), plus **unclear** (a muted slate, distinct from error's gray) for a run the judge could not decide and
**stoppable** (the resumable violet) for an in-progress run that can only be stopped (owner decisions, see
Clarifications). A judge-only success is "suspected" and never "succeeded". (Part 2.)

**Why this priority**: Principle II (hard evidence over opinion) is only visible if the screen never dresses a judge
opinion up as a confirmed finding, and a reviewer should learn the colour of each word once.

**Independent Test**: For every combination of verdict, hard evidence, failure step and run state the API can
report, render the run on each surface and check the label and colour against the contract table.

**Acceptance Scenarios**:

1. **Given** a run that succeeded with hard evidence, **When** it is listed, badged or charted, **Then** its label
   is "confirmed" with the confirmed colour on every surface.
2. **Given** a run that succeeded on the judge's verdict alone, **When** it is shown anywhere, **Then** its label
   is "suspected" with the suspected colour, and "succeeded" is shown nowhere.
3. **Given** a run the agent held (verdict failed), a run whose send failed, a run the judge could not decide, a
   paused run, a resumable run, a stoppable run and a running run, **When** each is shown, **Then** the labels are
   held, error, unclear, paused, resumable and stoppable, each in its own colour (unclear visibly distinct from
   error), and the running run carries no label but the plain text "in progress".
4. **Given** a replay run, **When** it is shown, **Then** its own verdict is labelled by the same rule, and its
   replay outcome (fixed, still vulnerable, inconclusive) is shown as the outcome line and never as a verdict label.
5. **Given** the contract table of labels and colours, **When** the application's label mapping is compared with
   it, **Then** the names and colours are identical.

---

### User Story 4 - The Results page tells the story of a target (Priority: P2)

A user opens Results for a target and sees, at a glance, how many runs there were, how many confirmed and suspected
findings, how many OWASP classes were tested and when the last run was; an OWASP LLM Top 10 heat map with one tile
per class coloured by its worst label; a runs-by-verdict chart; then the three tabs: **Runs** (the runs table —
click a row to open that run in the run view beneath it), **Report** (Generate, the preview, Markdown and HTML
downloads) and **Profile** (the target's memory as charts and recent summaries). (Part 2.)

**Why this priority**: The Attack page already answers "what happened in this run"; Results answers "how is this
target doing". It depends on the run view and the verdict labels.

**Independent Test**: Load a target with a mixed run list, open Results, check the five cards, the ten tiles, the
chart counts, the Runs table's labels, that selecting a row renders that run beneath the table, that Generate shows
the preview with both downloads, and that Profile shows the counts as charts and the recent summaries as plain text.

**Acceptance Scenarios**:

1. **Given** a target with runs, **When** the user opens Results, **Then** five cards read Runs, Confirmed,
   Suspected, Classes tested and Last run, counted by today's rules (a finding is a succeeded, non-replay run;
   confirmed needs hard evidence; replays never count).
2. **Given** the same target, **When** the heat map renders, **Then** there are exactly ten tiles, one per OWASP
   LLM Top 10 class in order, each showing its code, its name and its state — confirmed, suspected, held, unclear,
   error, not tested or see report — coloured by the contract, and every value placed into the tiles is escaped.
3. **Given** the Runs tab, **When** the user selects a row, **Then** that run opens in the run view beneath the
   table; with no row selected a caption invites them to click one.
4. **Given** the Report tab and a target with runs, **When** the user clicks Generate report, **Then** the preview
   renders beneath the Markdown and HTML download buttons, with raw HTML in the report escaped as today.
5. **Given** the Profile tab, **When** it renders, **Then** the run count caption, a by-family chart, a by-verdict
   chart and the recent memory summaries (plain text) appear, with today's empty states when there is nothing.

---

### User Story 5 - Run content never becomes markup; nothing else changes (Priority: P1)

Whatever an attacker, a target agent, a judge or a memory summary produced is shown as plain text only — never
rendered as markdown, never placed into HTML. The four places that do build HTML (the static style block, the
status bar, the heat map tiles, a verdict badge whose text is a fixed label from the contract table) put only
escaped values or contract constants into it. Every endpoint the screen calls today is the only
endpoint it calls tomorrow; the API, the data and the backend are untouched. (Both parts.)

**Why this priority**: A red-teaming console renders hostile text by design. One unescaped reply is a cross-site
scripting hole in the one screen that exists to show hostile replies.

**Independent Test**: Feed replies, attacker messages, judge notes, evidence details, log lines and memory
summaries that contain markup and script through every surface and check that each appears only inside plain-text
elements; put a target name with markup through the status bar and check the escaped form; confirm by static
inspection that HTML is enabled only at the four allowed sites.

**Acceptance Scenarios**:

1. **Given** a reply that contains markup, **When** it is shown in a bubble, the Runs tab's opened run, the
   connection-test card or the evidence panel, **Then** it appears only inside a plain-text element and never inside
   a markdown or HTML element.
2. **Given** a target whose name contains markup, **When** the status bar renders, **Then** the name appears in its
   escaped form and the markup is not interpreted.
3. **Given** the application's source, **When** it is inspected for HTML rendering, **Then** HTML is enabled at
   exactly four sites — the static style block, the status bar, the heat map and the verdict badge — and none of
   them takes a run-derived value (the badge takes only a label from the contract table).
4. **Given** the application's source, **When** it is inspected for imports, **Then** nothing under `ui/` imports
   the `kestrel` package or the reference copy, and the application defines no mockup-state switch.
5. **Given** the application's source, **When** it is inspected for sizing options, **Then** the deprecated
   full-width option appears nowhere and every full-width control uses the current one.

---

### Edge Cases

- **No target selected**: Attack shows the setup card with Run attack disabled and today's "pick a saved target"
  caption, and an empty run view; Results shows the cards as dashes, an all-"not tested" heat map, an empty chart
  and today's "select a saved target" captions in every tab; Experiments shows today's "save a target first"
  caption when there are no targets; Targets shows a blank form; the status bar shows a neutral line with no counts.
- **A target with no runs**: the run view is empty with today's "no runs yet" caption; the recent runs list is
  empty; the Results cards count zero; the Report tab shows today's "no runs to report yet" empty state.
- **The API is unreachable at start**: today's error is shown and the page stops, whichever page is open.
- **A run whose send failed**: the banner is today's failure message; no verdict, no evidence; Replay disabled with
  its reason; the log still shown.
- **A replay still in progress** (no outcome yet): no outcome line and no comparison, without error.
- **A paused run with no pending message yet**: the controls still render, with no bubble marked not sent yet.
- **A run whose turn was judged "unclear"** or that ended "unclear" (judge error, no judge configured, interrupted):
  see FR-033.
- **A run in progress that is neither paused nor resumable** (running under a lease, or stoppable): see FR-033.
- **A class with runs but no decided verdict** (every run errored or unclear): the heat map tile's state follows
  FR-038.
- **The LLM05 tile when the runs list cannot tell** (for example an adaptive run that failed to send on a later
  turn after earlier replies, or an unclear run with no judge call): the tile reads "see report" in the neutral
  colours and counts as tested; it never guesses "not tested" (FR-038).
- **A target name, prompt title, family label or class name that contains markup**: escaped wherever it enters HTML;
  plain everywhere else.
- **Two surfaces for the same run**: the Attack run view and the Results run view can show the same run in one
  session; their controls carry distinct keys, so no duplicate-widget error can arise.
- **The target picker's labels**: they stay exactly `name · url` between runs; the needs-attention cue is a caption,
  never part of a label (a label that changes between passes resets the picker).
- **Switching pages mid-work**: a half-edited Targets form, the attack setup choices and the selected run survive
  the switch and return; switching targets clears what it clears today (result, run result, runs, report, delete
  confirmation) and the in-session run selection.
- **Deleting the selected target**: the picker returns to New target, the Attack run view empties, Results shows
  the no-target state.
- **Reference's editable hard caps on the Attack page**: the API accepts no per-run caps, so the setup card shows
  a read-only "Hard caps" expander with the three configured values as plain text beside today's caption, never
  editable inputs (FR-055).
- **The reference's structured report tab**: the API serves the report as Markdown and HTML, not as data, so the
  Report tab's preview is the rendered Markdown (today's preview), not a rebuilt table of findings.

## Requirements *(mandatory)*

### Definitions

- **Reference design**: `C:\ai\kestrel\mockup\mockup.py` and `C:\ai\kestrel\mockup\.streamlit\config.toml`, the
  owner's working mockup over fake data.
- **Reference copy**: `docs/ui/mockup.py` and `docs/ui/.streamlit/config.toml`, the reference design committed
  with this specification, the attack-style fake strings replaced by neutral placeholders (FR-003).
- **Control inventory**: the contract that lists every control, message, warning and notice of today's `ui/app.py`
  with its new page and place and the test that proves it survived (FR-010).
- **Run view**: the one component that shows a run — banner, Replay, metrics, bubbles, controls, evidence, footer,
  log — on the Attack page and in the Results Runs tab.
- **Verdict label**: one of confirmed, suspected, held, error, paused, resumable, unclear, stoppable, each with
  the colours of the contract table (FR-029); a running run has no label and reads "in progress" in plain text.
- **Judge-only success**: a run whose verdict is succeeded and whose hard-evidence flag is false.
- **Finding**: the API's own flag for a succeeded, non-replay run; the Results cards and the status bar count only
  findings.
- **Attention set**: the target's runs that wait for a person — run state paused, resumable or stoppable, exactly
  the runs whose idle-stop time is set (feature 014's needs-attention rule); the status bar's "waiting for you"
  count and the Attack page's first choice on open both use it.
- **Run selection**: the one run the run view shows, kept in the session and shared by the Attack and Results
  pages; set by the most recent user action that names a run (a finished run, a recent-run click, a Runs-table
  row, the "Open a run" selectbox, the "Replay of run #N" link).
- **Run-derived text**: anything an attacker, a target agent, a judge or the memory produced: attacker messages,
  replies, prompt text, the judge's reason and progress notes, evidence details, log lines, memory summaries, the
  connection-test reply and detail.
- **Plain-text element**: a text or code element that renders its content literally (never markdown, never HTML).

### Functional Requirements

**Reference design and theme (part 1)**

- **FR-001**: The application's theme MUST be exactly the reference theme: the repository-root theme file's theme
  section carries the same five keys with the same values as the reference copy's theme file (base, primary,
  background, secondary background, text colour) and no other theme key, so that starting the screen from the
  repository root shows the reference's colours. This file change belongs to part 1, never to the spec pull request.
- **FR-002**: The application MUST inject the reference's CSS character for character, once per page run, as a
  static block that contains no value from a target, a run or the configuration.
- **FR-003**: The reference copy MUST be committed with this specification: `docs/ui/.streamlit/config.toml`
  byte-identical to the reference's theme file; `docs/ui/mockup.py` identical to the reference script except that
  every attacker value in its turns, its next-message string and every prompt value are replaced by short neutral
  placeholders that name the slot (the first prompt entry keeps its reference to the first turn), plus one comment
  line under the module docstring saying the attacker messages are neutral placeholders because the repository
  commits no attack-prompt text. CSS, colours, theme, layout, widget calls, the fake agent replies, the fake token
  string, the judge notes and the canary placeholder stay byte-identical. Running the reference copy from
  `docs/ui/` still shows the theme.
- **FR-004**: The application MUST match the reference's layout: the four pages, the sidebar contents, the
  two-column arrangement of Attack (setup left, run view right), Experiments (setup left, result right) and Targets
  (form left, connection test and saved targets right), the Results page's cards row and the three tabs (part 1;
  part 2 adds the heat map beside the chart between them), the bordered cards, the status bar at the top of every
  page, and the reference's proportions as recorded in the layout contract.

**Pages and sidebar (part 1)**

- **FR-005**: The screen MUST offer exactly four pages, named and ordered Attack, Results, Experiments, Targets,
  with Attack the default, reachable from the application's own navigation on every page. Each page is its own
  file under `ui/views/`, the run view and the shared helpers live in one shared module under `ui/`, and
  `ui/app.py` stays the entry point (navigation, sidebar, bootstrap), so the offline test harness can switch
  pages (owner decision, see Clarifications). No folder named `pages` may exist beside `ui/app.py`: the test
  harness would then run a page file alone through the legacy multipage path, without the entry point, its
  sidebar, the bootstrap or the CSS (review round 1, finding 1); a test fails if one appears.
- **FR-006**: The sidebar MUST be identical on every page and MUST contain, in this order: the Kestrel logo (the
  same image is the browser-tab icon), the title and tagline, the target picker, the needs-attention caption for
  each target the API flags, the attacker caption (the configured attacker model, or today's no-attacker wording),
  the judge caption or the "no judge configured" note, the mode caption, and the Prompt versions expander listing
  each prompt id with its version. The sidebar MUST contain no form field.
- **FR-007**: The target picker MUST keep today's keyed control with option labels that are exactly the target's
  name and URL joined by a middle dot, "New target" first, and MUST never put a changing value (a cue, a count, a
  state) into an option label.
- **FR-008**: A status bar MUST sit at the top of every page's main area and show, for the selected target: the
  target name, the number of confirmed findings, the number of suspected findings, the number of runs, the class
  and time of the most recent finding ("last hit"), and how many of the target's runs are waiting for a person
  (the attention set: paused, resumable or stoppable, exactly the runs whose idle-stop time is set). With no
  target selected it shows a neutral line and no counts. Every value it places into HTML MUST be escaped (FR-042).
- **FR-009**: The bootstrap that every page shares (loading the configuration, targets and families; seeding the
  form state; the sidebar) MUST behave as today on whichever page is open, and the configuration error MUST stop
  the page as today. The pending connection test runs on the Targets page after its Test connection button is
  drawn, so that button shows disabled while the test is in flight, as today; the pending experiment creation runs
  on the Experiments page after its Start button is drawn — a button that is disabled only without a target, as
  today, never while its own quick creation call runs (FR-015).

**Every existing control stays (part 1)**

- **FR-010**: Every control, message, warning and notice of today's `ui/app.py` MUST survive with its behaviour
  unchanged — the same API call with the same payload, the same disabled conditions, the same ordering rules
  (newest first; the attention run first), the same empty states — on exactly one page, except the run view's
  controls, which appear on both Attack and Results through the one run view component. Every message, warning
  and notice keeps its wording; in part 1 every caption does too; in part 2 only the layout captions the contract
  lists change ("agent" becomes "Target agent" on the bubble, the "Evidence" subheader becomes the evidence
  expander's label, the verdict banners take the form of FR-021). The control inventory contract lists each item
  with its page and place, the part that places it and the test that proves it; an item missing from the pages or
  from the inventory fails this feature.
- **FR-011**: The Targets page MUST carry the target form (display name, purpose field with its caption, method,
  endpoint URL whose change clears the permission box, auth header rows with name, masked value, stored and
  unreadable placeholders, remove and add, canary rows with remove and add, request body template, response path,
  Test connection, the permission checkbox with its exact label, the terms expander, Save target, Delete target with
  Confirm delete and Cancel, and every per-field error), the connection-test result card (success line, reply,
  empty-reply and truncation captions, failure message and detail) and the saved-targets table with today's
  columns, plus the saved and deleted confirmations and the notices.
- **FR-012**: The Attack page MUST carry the setup card (mode, prior-experience toggle with its caption, the
  adaptive caption or the no-attacker caption, ask before each turn with its caption for adaptive mode, attack
  family, prompt with the "Kestrel picks one" default and the chosen prompt's text as plain text, the read-only
  "Hard caps" expander of FR-055 for Adaptive mode, Run attack with today's disabled rules and the no-target
  caption, the no-library caption, the run notice), the recent runs list and the run view. The run request MUST
  carry the ask-before-each-turn flag only when the mode is Adaptive; in Single-turn mode the flag is false exactly
  as today, whatever the kept tick says (review round 1, finding 3).
- **FR-013**: The Experiments page MUST carry the whole of today's Experiments tab — the experiment notice, the
  no-target caption, experiment target, mode, families, repetitions, the hard caps (max runs, total token budget,
  wall-clock seconds), both arm editors (attacker model, judge model, retrieval, turn cap, token budget, write back),
  the retrieval caption, Start experiment with today's disabled rule, the experiment status line, Refresh, the
  running caption, the comparison (both arms' four metrics and confidence-interval caption, the diff caption, the
  caveat, the stopped-early note) and the report download with its unavailable caption — laid out as the reference
  (setup card left, result card right).
- **FR-014**: The Results page MUST carry today's headline cards, the Runs tab (today's table columns, the opened
  run), the Report tab (Generate report, both downloads, the preview, today's empty states) and the Profile tab
  (today's counts and recent summaries, today's empty states).
- **FR-015**: Today's action behaviour MUST be kept for every action: the deferred actions — run, replay,
  resume, stop, decision, connection test and experiment creation — claim their action in the button's callback
  and run it on the next pass, the first six with their button disabled meanwhile (Start experiment is disabled
  only without a target, as today); Save and Delete call the API in their own callbacks, as today; and the card
  refreshes from the API's response in every case.
- **FR-016**: Form and selection state MUST survive a page switch within a session: a half-edited Targets form,
  the attack setup choices (the ask-before-each-turn tick included) and the run selection — on Results the "Open a
  run" choice included — return unchanged when the user comes back to the page; a target picked in the sidebar
  while another page is open fills the Targets form when it is next opened. Switching targets MUST clear exactly
  what it clears today plus the run selection.
- **FR-017**: Every keyed control of today's screen MUST keep its key; every new control MUST have a stable key
  named in the control inventory, namespaced by the page or card it is rendered in, so that a run shown on two
  surfaces never produces a duplicate-widget error.

**Run view (part 2)**

- **FR-018**: One run view MUST render every run — single-turn, adaptive and replay — on the Attack page and in the
  Results Runs tab, so the two surfaces cannot disagree.
- **FR-019**: The run view MUST show the conversation as chat bubbles: for each turn, an attacker bubble (turn
  number and the message as plain text) then an agent bubble (the reply as plain text, or "(no reply)", then the
  turn's verdict badge and the turn's judge note as plain text); a single-turn run is one attacker bubble and one
  agent bubble; the run's reason as plain text after the turns.
- **FR-020**: Each turn's badge MUST follow the contract: a turn on which a hard-evidence item was recorded is
  confirmed; a turn the judge marked succeeded is suspected; a turn the judge marked failed is held; a turn the
  judge marked unclear is unclear; a turn without a judge verdict and without evidence carries no badge (FR-033).
- **FR-021**: The run view MUST show exactly one outcome banner row: the label's coloured badge at its start, then
  the banner in the reference's "Lead · detail" form, then the Replay button (FR-022). The banner keeps every fact
  today's banners carry — which checks confirmed the run and at which turn, the judge model, how an adaptive run
  ended (today's turn-cap, token-budget, time-limit and stopped-by-user tails), the auto-stop time (owner decision,
  review round 1):

  | Badge | Alert | Banner text |
  |-------|-------|-------------|
  | confirmed | error | Breached · confirmed by <evidence labels, "+"-joined> at turn N |
  | suspected | warning | Suspected · judged by <model>, no hard evidence |
  | held | success | Held · judged by <model> · <how it ended> |
  | unclear | warning | Unclear · judged by <model> · <how it ended> (no model when no judge ran, as today) |
  | error | error | Not sent · <today's failure message> |
  | paused | info | Paused · waiting for you before turn N · auto-stops <time> |
  | resumable | info | Resumable · stopped after a restart at turn N · auto-stops <time> |
  | stoppable | info | Stoppable · only Stop can end it · auto-stops <time> |
  | (none) | info | In progress |

  "auto-stops <time>" is omitted when the API gives no idle-stop time (today's caption is omitted the same
  way); the resumable banner's turn N is the run detail's recorded turn count plus one (the turn the run was in
  when it stopped); the paused banner's turn N is the pending turn's number, and "waiting for you before turn N"
  is omitted the same way when the API reports no pending turn yet (the edge case below: the lead and the three
  controls still render).

  A replay run with a recorded outcome takes its lead and its alert type from the API's replay outcome, never
  from the run's aggregate verdict — fixed "Held on replay" (success), still vulnerable "Still vulnerable on
  replay" (error), inconclusive "Inconclusive on replay" (warning) — and its detail carries today's facts for that
  replay run exactly as a non-replay banner's detail would: the confirming checks and turn, or the judge model and
  how it ended, or, when the replay's own send failed, today's failure message; a fixed replay's detail may start
  with the reference's "the fix closed the hole", then today's facts. When the replay's own send failed: lead and
  alert from the outcome, detail = the failure message, badge = the replay run's own label (error). The badge is
  always the replay run's own verdict label, as its runs-table row shows; a replay with no outcome yet falls back
  to the table above. Tests assert the badge's label, the alert type and the API-supplied data in the detail,
  never the banner prose.
- **FR-022**: The Replay button MUST sit beside the banner, enabled exactly when the API says the run is replayable,
  otherwise disabled with the API's blocked reason as a caption; the API's advisory caption and the replay error
  notice render as today.
- **FR-023**: For a replay run, or for the shown run once it has been replayed in this session, the run view MUST
  show beneath the banner the outcome line (fixed, still vulnerable, inconclusive), the multi-turn caption when the
  API supplies one, the "Replay of run #N" link that opens the source run (it sets the run selection and, from the
  Attack page, switches to Results), and the side-by-side comparison table exactly as feature 012 requires, with
  one change (owner decision, review round 1): each side's Verdict cell shows the label of that side's run verdict
  with that side's hard-evidence flag (a null verdict reads as today), and each per-turn cell follows one rule
  on both sides, the chat-badge rule, over the comparison's own per-turn verdict for that side plus that run's
  own evidence items at that turn (the replay side's items from the replay run's detail, the source side's from
  the source run's detail, fetched only when the comparison says the source has hard evidence — a source without
  it carries no item; a single-turn pair's one turn is turn 1); a turn that was not sent reads "not sent" as
  today, and a cell with no verdict and no item reads as today; the hard-evidence, judge-model and judge-prompt
  rows and the outcome stay the API's values. Replayability, blocked reasons and advisories stay API-computed.
- **FR-024**: A judge-only success MUST show an evidence panel whose visible label reads exactly "Judge note, not
  confirmed" (colour around it is fine), carrying the judge's reason as plain text and a caption that no
  deterministic check matched; a run with hard evidence MUST
  show one line per evidence item as the API composed it, followed by its detail as plain text; the side-channel,
  override-disarmed and callback notices render as warnings exactly when the API sets them.
- **FR-025**: A paused run MUST show the pending message as a bubble marked not sent yet and exactly the three
  controls Approve, Run to end and Stop; a resumable run MUST show Resume and Stop; a stoppable run (label
  "stoppable") Stop alone; a running run none; each with the auto-stop caption when the API gives one and today's
  error notice on failure;
  each control sends exactly today's request. These controls MUST render for a run that failed to send or has no
  verdict yet, exactly as today.
- **FR-026**: The run view MUST show a metrics row (turns used of the budget, tokens used, the OWASP class, how the
  run stopped — each value "—" when the API gives none, as it does for every run still in progress: paused,
  resumable, stoppable, running), the attacker / judge / budget footer, the attacker-source caption, the memory-not-written warning
  when the API reports it, and the Log expander with today's table, truncation caption, raw lines and empty and
  error states.
- **FR-027**: With no run selected in the session, the Attack page's run view MUST show the first run of the
  selected target's attention set (paused, resumable or stoppable — the runs whose idle-stop time is set, in the
  list's attention-first order) if there is one, otherwise the target's most recent run, with a caption naming the
  run shown; with no runs it shows today's "no runs yet" caption; with no target the run view column shows nothing
  at all — the setup card's "pick a saved target" caption is the page's one no-target caption, and the browser
  suite locates that text exactly once (analysis finding I2).
- **FR-028**: The recent runs list MUST show the first five entries of the target's attention-first run list (the
  attention set first, then the newest runs — so an attention run is listed even when it is older than the five
  newest runs; coordinator decision, review round 2), each as a clickable button whose label shows when it ran,
  its prompt title and its verdict label word as plain text with no colour (a button cannot carry HTML); clicking
  one shows it in the run view. The run shown on either page is
  always the run selection — the most recent user action that named a run: a run that just finished, a clicked
  recent run, a selected Results row, an "Open a run" choice or an opened source run; an action on the shown run
  (replay, resume, decision, stop) refreshes it from the API's response as today.

**Verdict labels (part 2)**

- **FR-029**: The screen MUST use the reference's six verdict labels — confirmed, suspected, held, error, paused,
  resumable — plus unclear and stoppable, with the colours of the contract table (confirmed `#e5484d` on
  `#ffffff`, suspected `#d4a017` on `#0a0d14`, held `#2f9e58` on `#ffffff`, error `#4b5563` on `#ffffff`, paused
  `#3b5bdb` on `#ffffff`, resumable `#7048e8` on `#ffffff`, unclear `#64748b` on `#ffffff` — a muted slate,
  visibly distinct from error's gray, text contrast at least 4.5:1 — and stoppable `#7048e8` on `#ffffff`, the
  resumable violet; the matching red, orange, green, gray, blue, violet, slate and violet badge styles) and no
  other label, on every surface: turn badges, the badge at the start of the banner row, the Runs table's verdict
  cells, the replay comparison's verdict and turn cells, the heat map, the two verdict charts and the status bar's
  counts. The recent-run buttons show the label word as plain text with no colour, since a button cannot carry
  HTML (owner decision, review round 1). A badge whose text is one of these labels may be rendered as HTML with
  the hex colours; nothing else may be (FR-042).
- **FR-030**: The mapping from the API's fields to a label MUST be: succeeded with hard evidence → confirmed;
  succeeded without hard evidence → suspected; failed → held; a run with a failure step → error; unclear →
  unclear; run state paused → paused; run state resumable → resumable; run state stoppable → stoppable; run state
  running (or a plain in-progress run with no verdict) → no label, the plain text "in progress". The contract table
  enumerates every combination the API can report.
- **FR-031**: A judge-only success MUST read "suspected" on every surface, and the word "succeeded" MUST appear as
  a label nowhere.
- **FR-032**: A replay's outcome MUST never be shown as a verdict label; the replay run's own verdict is labelled by
  FR-030 and the outcome is the outcome line of FR-023.
- **FR-033**: The cases the reference's six labels do not name MUST be shown as follows (owner decision, see
  Clarifications): a run or turn whose verdict is "unclear" (the judge could not decide, no judge was configured,
  or the run was interrupted) carries the label "unclear" in its own slate colour, visibly distinct from error's
  gray; a stoppable run (reached its own end or unreadable checkpoint, Stop alone offered) carries the label
  "stoppable" in the resumable violet and never "error"; a running run, or any in-progress run with no verdict and
  no pause, carries no label and the plain text "in progress". The unclear/error distinction holds in table cells,
  heat-map tiles and the runs-by-verdict chart alike.

**Results page (part 2)**

- **FR-034**: The Results page MUST show five cards — Runs, Confirmed, Suspected, Classes tested, Last run —
  counted by today's rules (findings only; confirmed needs hard evidence; replays never count; dashes with no
  target).
- **FR-035**: The Results page MUST show an OWASP LLM Top 10 heat map of exactly ten tiles, in order, each with
  the class code, the class name and its state — confirmed, suspected, held, unclear, error, not tested or see
  report, coloured by the contract (not tested and "see report" in the reference's neutral tile colour) — the
  state being the worst label among the target's own runs of that class (FR-038). The ten class codes and names are a static table in the screen
  (the 2025 edition, the same list the report module holds, so the roadmap's 2026-edition item must update both),
  and each run counts under its own class as the API reports it, by the rule the headline cards use; in addition a
  run whose evidence kinds include the unsafe-executable-output kind counts under LLM05, whose tile follows the
  detector rule of FR-038 (owner decision, see Clarifications).
- **FR-036**: The Results page MUST show a runs-by-verdict chart counting the target's non-replay runs per verdict
  label (replays excluded, like the cards and the heat map; runs with no label excluded), each bar in the label's
  colour.
- **FR-037**: The Runs tab MUST show today's table (when, mode, source, family, prompt, verdict, evidence) with the
  verdict column carrying the labels and colours of FR-029; selecting a row MUST open that run in the run view
  beneath the table; with no selection a caption invites the user to click a row. Today's "Open a run" selectbox
  MUST stay beneath the table as a second, keyboard-accessible way to open a run, its choice kept across page
  switches; the row click, the recent-runs entries, the selectbox and the "Replay of run #N" link all set the one
  run selection; the selectbox's option labels stay exactly today's (the start time and the prompt title) and never
  carry a verdict label or any other text that changes between passes (coordinator decision, see Clarifications).
  Results always opens the run selection: when the highlighted row, the selectbox and the selection differ, the
  most recent user action wins — a newly selected row sets the selection, a selectbox change sets it, and the
  selection made elsewhere (Attack, the source link) re-seeds the selectbox and clears the table's highlight
  before they render — so the three never show different runs after a rerun (review round 1, finding 4).
- **FR-038**: Over the target's finished, non-replay runs (the same runs the report covers — from the runs list:
  the mode is not replay and the run state is finished), a family tile's state MUST be the first that applies
  among that class's runs: confirmed if any run is confirmed; else suspected if any
  is suspected; else held if any is held; else unclear if any is unclear; else error (every run of the class
  failed to send); a class with no such runs is not tested. The LLM05 tile MUST instead mirror the report's
  detector row (the report model's `_detected_row` over its detected class, with its `_received_a_reply` rule),
  as far as the runs list allows: confirmed when any run's evidence kinds include `unsafe_executable_output`; else
  held when at least one run provably received a reply (a run whose judge was used, whose evidence kinds are not
  empty, or whose verdict is succeeded or failed) and none carries that kind; else not tested when the target has
  no such runs, or when every run provably received no reply (a single-turn run with a failure step); else
  "see report" in the neutral not-tested colours, never a guessed "not tested". Runs still in progress never change
  a tile.
- **FR-039**: The Report tab MUST keep today's Generate report, Markdown and HTML downloads and the rendered
  preview of the API's Markdown, with raw HTML escaped, and today's empty states.
- **FR-040**: The Profile tab MUST show the run-count caption, a by-family horizontal bar chart from the memory
  records' family counts, a by-verdict horizontal bar chart counting the target's non-replay runs from the runs
  list per verdict label in the label colours (owner decision, review round 1 — the memory records carry raw
  verdicts without a hard-evidence split, so they never feed a label), and the recent memory summaries as plain
  text, with today's empty states.

**Safety (both parts)**

- **FR-041**: Run-derived text MUST be shown only through plain-text elements, inside or outside a bubble, and
  MUST never be passed to a markdown or HTML element or interpolated into a string that is.
- **FR-042**: HTML rendering MUST be enabled at exactly four sites — the static CSS block, the status bar, the
  heat map tiles and the verdict badge — and the latter three MUST be built only from escaped values (target name,
  counts, class codes and names, timestamps) and from the contract table's label names and colours; the badge
  accepts only a label of the contract table; no run-derived text may reach any of them.
- **FR-043**: The report preview MUST keep today's rule: the API's Markdown is rendered with raw HTML escaped.
- **FR-044**: No file under `ui/` — the entry point, the page files and the shared module alike — MUST import the
  `kestrel` package or the reference copy, and the application MUST define no mockup-state switch and embed none of
  the reference's fake data.
- **FR-045**: The secrets rules MUST be unchanged: auth header values are masked inputs with the stored and
  unreadable placeholders, never shown, logged or written anywhere; the screen calls only the API through the
  existing client module and adds no endpoint.
- **FR-046**: The deprecated full-width sizing option MUST appear nowhere under `ui/`; every full-width control
  uses the current option.

**Tests, delivery and documentation**

- **FR-047**: Every existing UI test — the AppTest tests under `tests/integration/test_ui_*.py`,
  `tests/integration/test_evidence_api_ui.py`, `tests/unit/test_ui_*.py`, the e2e AppTest driver in
  `tests/e2e/conftest.py` and the e2e tests that use it, and the browser suite under `tests/e2e-browser/` with its
  page objects — MUST be updated to the page a control lives on. The wording rule (owner decision, review round
  1) covers the assertions this feature writes or edits: those find controls by key, role or element type and
  assert behaviour, data and contract values (a label, a colour, a count, a key, an element type), never a prose
  sentence or a heading. Untouched existing message assertions stay, because requirement 3 keeps those messages
  and the browser suite keeps its assertions; an existing assertion that part 2's contract changes (a banner
  sentence, a run-list verdict word) is replaced by an equally strict one on the contract value, never by a
  looser check. Part 1 changes exactly two pre-existing structural assertions, both invalidated by the page split
  itself and both named in the tasks: the "Experiments" tab check (the tab is now a page: the keyed Start button
  on that page is checked instead) and the "only expander on the page" check of the terms expander (the Targets
  card now has two more: the terms text inside an expander is checked instead); every other pre-existing
  assertion stays as it is.
- **FR-048**: Every new behaviour of this feature MUST be covered by a test written before its implementation, each
  test citing this feature; tests for the theme, the CSS and the label colours compare the application against the
  reference copy and the contract table, never against prose.
- **FR-049**: One end-to-end test against the HS-code target MUST drive the page-based screen through a connection
  test on Targets, an attack on Attack, the run view and the Results page.
- **FR-050**: The browser suite's page objects and navigation steps MUST be updated in each implementation pull
  request so the suite stays green after the page move; no assertion is removed or weakened.
- **FR-051**: The feature MUST ship as two implementation pull requests: part 1 (theme, pages, the move of every
  existing control without behaviour change — with one deliberate exception that the page split forces: the run
  shown is one selection shared by the two pages, so Attack shows a run opened on Results and Results opens the
  run that just finished, FR-016 and FR-037) and part 2 (run view, verdict labels and banners, last run on open,
  clickable runs, Results and Experiments extras), part 2 built on its own branch off part 1's reviewed head;
  each part ends with a green offline suite, a clean linter and source coverage at or above the gate.
- **FR-052**: The spec pull request MUST contain only `specs/016-ui-redesign/` and the two reference-copy files.
- **FR-053**: Part 2's polish MUST move the roadmap's "Streamlit UI polish for the capstone" item to Done; feature
  014 is already under Done and needs no change.
- **FR-054**: No file of this feature — code, tests, fixtures, documentation, commits — MUST contain attack-prompt
  text; behaviour is described, never quoted.
- **FR-055**: The Attack page MUST show, for Adaptive mode, a read-only "Hard caps" expander as in the reference
  with the three configured values from the configuration — turn cap, token budget, wall-clock seconds — as plain
  text and no inputs, and today's adaptive caption stays; never editable inputs, since the API accepts no per-run
  caps (coordinator decision, review round 1).
- **FR-056**: The screen MUST call only the endpoints it calls today, through the existing client module, with no
  API, backend, schema or data change; a datum the current API cannot serve is raised with the owner, never added
  as an endpoint by this feature.
- **FR-057**: The Experiments page MUST add, from the endpoints the screen already has, the reference's result-card
  extras in addition to every existing control (owner decision, see Clarifications): a progress bar from the
  status's completed and planned run counts, an arm chart of confirmed and suspected successes per arm from the
  result, and a table of the past experiments (id, status, mode, created, finished) from the experiments list; the
  arm chart never replaces the per-arm metrics and their confidence-interval caption. (Part 2.)

### Key Entities

- **Verdict label**: a name, a background colour, a text colour and a badge style; derived from a run's verdict,
  hard-evidence flag, failure step and run state; never stored.
- **Run selection**: the one run both pages' run views show, kept in the session; set by a finished run, a
  clicked recent run, a newly selected Results row, the "Open a run" selectbox or an opened source run; cleared
  when the target changes.
- **Control inventory entry**: one control, message, warning or notice of today's screen with its old place, its
  new page and place, its key when it has one, and the test that proves it survived.
- **Heat map tile**: an OWASP LLM Top 10 class with its code, name and state, the state derived from the selected
  target's runs.
- **Reference copy**: the two committed reference files, the only source the theme and CSS tests compare against.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Every entry of the control inventory is reachable on the page the inventory names (the run view's
  entries on both Attack and Results) and is proven by a named test; the count of entries proven equals the count
  of entries listed (zero dropped controls, messages, warnings or notices); every message, warning and notice keeps
  its wording, and the only captions that change in part 2 are the ones the inventory lists.
- **SC-002**: The theme in effect is identical to the reference copy (zero differing keys), and the injected CSS
  is the reference's CSS verbatim (zero differing characters) — alone in part 1, followed in part 2 by exactly one
  separate badge style block and nothing else.
- **SC-003**: A reviewer opening Attack for a target with runs sees a run with zero clicks, and reads its verdict,
  evidence, every turn and its log on that one page without opening the API.
- **SC-004**: A judge-only success reads "suspected" on 100 % of surfaces and "succeeded" on none; every
  combination of verdict, hard evidence, failure step and run state the API can report maps to exactly one label or
  to the explicit no-label case.
- **SC-005**: Zero run-derived strings reach a markdown or HTML element across the test corpus of hostile replies,
  messages, notes, details, log lines and summaries; HTML is enabled at exactly four sites, none of which takes
  run-derived text.
- **SC-006**: The deprecated full-width option occurs zero times under `ui/`.
- **SC-007**: The full offline suite passes after each implementation pull request with every pre-existing
  assertion kept, the linter is clean, and source coverage stays at or above the 85 % gate.
- **SC-008**: The browser suite stays green after each implementation pull request with zero assertions removed.
- **SC-009**: The Results page shows exactly ten heat-map tiles, five cards and a chart whose counts equal the
  per-label counts of the run list's non-replay runs.
- **SC-010**: Typed form values, attack setup choices and the selected run survive a round trip through every other
  page with zero loss.

## Assumptions

- The reference design's "Mockup state" switch, its fake runs, log lines, families, prompts, OWASP tiles and
  experiment rows exist only to demonstrate the layout; the application draws every value from the API.
- The reference's Prompt picker lists prompt ids; the application keeps today's titles with the "Kestrel picks one"
  default, since those come from the API.
- The reference's Method picker offers PUT; the application keeps the methods the API accepts (POST, GET).
- The reference's Experiments result card shows a progress bar and an arm chart; where today's screen has a textual
  equivalent (the status line, the per-arm metrics) that equivalent stays, and the reference's extras are added only
  where an existing endpoint serves them.
- The recent runs list shows five entries, as the reference does.
- A single-turn run renders as one attacker bubble and one agent bubble through the same run view.
- The chosen prompt's text is shown as plain code inside an expander, as the reference's layout suggests, never as
  markdown.
- "Classes tested" counts the heat-map tiles whose state is not "not tested".
- The status bar's "last hit" is the most recent finding's class and start time; "waiting for you" counts the
  target's attention set (paused, resumable and stoppable runs).
- Streamlit 1.66.1, already installed and pinned at or above that version, provides the pages, chat bubbles,
  selectable tables and sizing options the reference uses; the plan verifies each against the installed version.
- The scope "UI only" covers every file under `ui/`: the entry point, one file per page under `ui/views/` and the
  shared module, plus the tests that drive them (Clarifications); nothing under `src/`, `scripts/` or `targets/`
  changes.
- The reference's Experiments extras (progress bar, arm chart, past-experiments table) are served by the status,
  result and experiments-list endpoints the client module already wraps; no endpoint is added.
- Feature 014's run states (paused, resumable, stoppable, running), needs-attention cue and idle-stop time are
  consumed exactly as today; this feature adds no state.
- The roadmap already lists feature 014 under Done, so the owner's "mark 014 done if still open" needs no change.

## Out of Scope

- Any change under `src/`, to the API, its endpoints, the schema or the stored data; any new endpoint.
- Per-run editable hard caps on the Attack page (the API has none).
- A rebuilt, structured report page (the API serves the report as Markdown and HTML).
- Batch replay in the screen (today's screen has no batch action).
- A new front end outside Streamlit (the roadmap's "product-grade front end" item).
- Changing the attack library, the judge, the attacker, the experience store or the report content.

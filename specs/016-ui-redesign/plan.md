# Implementation Plan: Streamlit UI Redesign

**Branch**: `016-ui-redesign` | **Date**: 2026-11-30 (review round 1 applied the same day) | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/016-ui-redesign/spec.md`

## Summary

Rebuild Kestrel's Streamlit screen to the owner's reference design (`docs/ui/mockup.py` with
`docs/ui/.streamlit/config.toml`): the reference theme and CSS, four pages (Attack, Results, Experiments,
Targets) with the sidebar reduced to the logo, the target picker, the attacker/judge/mode captions and the Prompt
versions, every existing control, message, warning and notice kept with its behaviour unchanged (an inventory
contract proves it), then a run view that reads as a conversation (chat bubbles, a badge per turn, one banner row
with the label's badge, the "Lead · detail" banner and Replay, "Judge note, not confirmed" for a judge-only
success, the target's last or waiting run shown on open, clickable recent runs), one verdict vocabulary of eight
labels with fixed colours, and the Results extras (five cards, a ten-tile OWASP heat map, a runs-by-verdict chart,
click-a-row, the report preview, profile charts) plus the Experiments extras (progress bar, arm chart, past
experiments). UI only: the screen keeps calling the same endpoints through `ui/api_client.py`; nothing under
`src/` changes. Two implementation pull requests after this spec is approved.

Technical approach (details in [research.md](research.md)): file-based pages under `ui/views/` — never a folder
named `pages`, which the offline harness would run through its legacy multipage path — with one shared module
`ui/screen.py` (D1); `persist_state="session"` on every widget whose value must survive a page switch, the
ask-before-each-turn flag sent only in Adaptive mode (D2); the Runs table's row selection derived in the script
body from the widget's returned selection, never from a callback (D3); charts read back from their Vega-Lite
datasets in tests (D4); one `verdict_label` function behind every surface, the replay comparison's cells included
(D5, D25); a static ten-class table kept equal to the report module's by a test, with the LLM05 tile mirroring the
report's detector row (D6); badges as HTML from the contract's hex pairs in their own style block, never from run
text (D7); exactly four HTML sites, each escaping every value (D8); `width="stretch"` everywhere (D9); the root
theme file equal to the reference's (D10) and the CSS compared to the reference by an AST-extracted literal (D11);
one run selection shared by both pages, re-seeding the "Open a run" selectbox and re-keying the table (D13, D14);
a page switch from the script body through a flag, never from a callback (D24); the banner row of the owner's
table (D28).

## Technical Context

**Language/Version**: Python 3.12 (unchanged)

**Primary Dependencies**: Streamlit 1.66.1 (installed; `streamlit>=1.66.1` pinned), pandas (already imported by
today's `ui/app.py`; a dependency of Streamlit), httpx through `ui/api_client.py` (unchanged). No new dependency
(Principle X). The standard library's `tomllib`, `ast` and `html` serve the theme test, the CSS/safety tests and
the escaping.

**Storage**: none touched (no schema or data change). Session state only (data-model.md).

**Testing**: pytest with Streamlit's `AppTest` (unit and integration, offline, stubbed `api_client`, with autouse
offline stubs for the calls a page makes on open); the e2e AppTest driver against the live HS-code target; the
Playwright browser suite (`tests/e2e-browser/`, page objects in `tests/pages/` and `tests/e2e-browser/pages/`).

**Target Platform**: the developer's browser against the local API (local mode), as today; Windows 11 dev box,
Linux CI.

**Project Type**: web application screen (Streamlit) over an existing FastAPI service.

**Performance Goals**: no regression in page responsiveness: at most the same API calls per script run as today
(one runs-list load per target, one run detail per shown run, one profile, one report on demand), plus one
`GET /api/experiments` on the Experiments page and one source-run detail when a replay comparison is shown.

**Constraints**: UI only (`ui/` and its tests); the screen holds no product logic beyond today's derived counts;
no `unsafe_allow_html` for run content; no attack-prompt text anywhere; stable selectbox labels; the pinned key
prefixes `result`/`opened`; the mockup's "Mockup state" switch and fake data never reach the application; no
`ui/pages/` folder.

**Scale/Scope**: `ui/app.py` (1268 lines) becomes an entry point of a few dozen lines plus `ui/screen.py`
(the shared ~1300 lines) and four page files; 19 existing UI test files (≈110 tests), the e2e driver and six
e2e tests, and the browser suite's page objects and five specs are updated; ~13 new test files.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Check | Status |
|-----------|-------|--------|
| I. Scope is security, not quality | A screen redesign; no quality metric is added, none blocked | PASS |
| II. Hard evidence over opinion | "confirmed" only with hard evidence; a judge-only success is "suspected" on every surface and "succeeded" is never shown as a label; the LLM05 tile follows the report's detector row | PASS |
| III. Every report states the attacker model | The run view's footer keeps attacker model, judge model, budgets used; the banners keep the judge model; the sidebar adds the attacker caption; the report is untouched | PASS |
| IV. Secrets never leave the vault | Header values stay masked inputs with the stored/unreadable placeholders; no auth value, URL of a secret or token reaches a page, a log line or HTML; the API is unchanged | PASS |
| V. Learn from every run | Untouched; the memory-not-written warning stays | PASS |
| VI. OWASP-mapped, fix-ready findings | The run view names the class; the heat map shows the ten classes; the report is untouched | PASS |
| VII. Tests first, thin slices | Every task is test-first; one e2e per feature (`tests/e2e/test_us016_pages.py`); the browser suite updated per PR | PASS |
| VIII. Only attack what you own | The permission box, the terms expander and the blocked-run messages stay on the Targets and Attack pages, behaviour unchanged | PASS |
| IX. Simple enough for a vibe coder | Four named pages, a run readable end to end without the API — the roadmap item's own purpose | PASS |
| X. Stack is fixed | No new dependency: Streamlit, pandas (already used), stdlib only | PASS |

Re-check after Phase 1 design: PASS — the design added no dependency, no endpoint and no stored data; the four
HTML sites are enumerated and tested; the labels contract keeps Principle II visible.

## Project Structure

### Documentation (this feature)

```text
specs/016-ui-redesign/
├── spec.md                      # the specification (clarified 2026-11-30; review round 1 encoded)
├── plan.md                      # this file
├── research.md                  # D1–D28, each verified against Streamlit 1.66.1 or the source
├── data-model.md                # session keys and derived values
├── quickstart.md                # run, check per page, test commands
├── contracts/
│   ├── control-inventory.md     # every control/message/warning/notice of today's screen → page, part, key, test
│   ├── verdict-labels.md        # the eight labels, colours, field mapping, banners, badges, comparison cells, tiles, charts, status bar
│   ├── pages-and-layout.md      # files, navigation, sidebar, each page's layout, the run view's parts
│   └── safety.md                # plain-text rule, run-derived fields, the four HTML sites, the API allow-list, the tests
├── checklists/requirements.md
├── tasks.md                     # /speckit-tasks output, split into part 1 and part 2
└── traceability.md              # part 1 writes it (every part-2 id justified); part 2 rewrites it for the whole feature
docs/ui/
├── mockup.py                    # the reference copy (neutral placeholders)
└── .streamlit/config.toml       # byte-identical to the mockup's theme file
```

### Source code (files this feature touches)

```text
.streamlit/config.toml           # part 1: [theme] = the reference's five keys (D10)
ui/
├── app.py                       # part 1: entry point — page config, CSS, bootstrap, sidebar, st.navigation
├── screen.py                    # part 1: everything shared (today's app.py minus main), run selection, status bar;
│                                # part 2: run view, labels, banners, badge, heat map, OWASP table, experiments extras
├── views/                       # never `pages/` (D1)
│   ├── attack.py                # part 1: setup card (with the read-only Hard caps expander) + run view; part 2: recent runs, last run on open
│   ├── results.py               # part 1: cards + tabs Runs/Report/Profile; part 2: Classes tested, heat map, chart, row click, charts
│   ├── experiments.py           # part 1: today's Experiments tab in the reference layout; part 2: progress, arm chart, past experiments
│   └── targets.py               # part 1: the form, the connection-test card, the saved-targets table
└── api_client.py                # unchanged (list_experiments already exists)
docs/
├── roadmap.md                   # part 2: "Streamlit UI polish for the capstone" → Done
└── technical-design.md          # part 1: the ui/ layout line
README.md                        # part 1: the "Runs tab → Open a run" pointer gains the page name
tests/
├── conftest.py                                                                              # part 2: autouse offline stubs for get_run and list_experiments
├── unit/test_ui_theme_and_css.py, test_ui_safety.py, test_control_inventory.py            # part 1 (new)
├── unit/test_ui_verdict_labels.py, test_ui_owasp_classes.py                                 # part 2 (new)
├── integration/test_ui_pages.py, test_ui_state_persistence.py, test_ui_status_bar.py,
│               test_ui_plain_text.py                                                        # part 1 (new)
├── integration/test_ui_run_view.py, test_ui_last_run_on_open.py, test_ui_results_page.py,
│               test_ui_experiments_extras.py                                                # part 2 (new)
├── integration/test_ui_*.py, test_evidence_api_ui.py, unit/test_ui_*.py                     # part 1: switch_page; part 2: the assertion sweep
├── integration/test_ui_boundary.py                                                          # part 1: rglob, no mockup import, no pages/ folder
├── e2e/conftest.py + the six UI-driving e2e tests                                           # part 1: switch_page
├── e2e/test_us016_pages.py                                                                  # part 2 (new)
└── e2e-browser/*.spec.ts, pages/*.ts, tests/pages/KestrelApp.ts                             # navigation, locators and the named helpers per part
CLAUDE.md                        # each part: the learned notes (per the project's rule)
```

**Structure Decision**: the existing `ui/` directory, grown from two files to an entry point, one shared module
and four page files under `ui/views/`; no new top-level directory, package or third-party package. The scope reads
"`ui/` and its tests" (owner, Clarifications question 3).

## Complexity Tracking

No constitution violation to justify.

## Delivery notes

- **Two pull requests** (`spec.md` FR-051): part 1 = theme, pages, the move of every existing control without a
  change of behaviour, the status bar, the run selection shared by both pages, the test updates; part 2 = the run
  view, the labels and banners, last run on open, clickable runs, the Results and Experiments extras, the feature
  e2e, the roadmap move. Part 2 is built on its own `016-*` branch off part 1's reviewed head. Each part ends with
  a green offline suite, `uvx ruff check src ui tests` clean and `src` coverage at or above 85 % (unchanged:
  `src/` is not touched).
- **Traceability on both pull requests**: `scripts/check_traceability.py` checks every spec id on every `016-*`
  pull request, so part 1's `traceability.md` justifies every id part 1 does not test — every part-2 id, written
  literally — and part 2 rewrites the file for the whole feature (review round 1, finding 7).
- **The theme file** `.streamlit/config.toml` changes in part 1 only; the spec pull request carries only
  `specs/016-ui-redesign/` and the two `docs/ui/` files (FR-052).
- **Agentic QA** (a delivery step the coordinator runs, not product behaviour — no requirement): part 1 runs
  only the existing browser suite through the heal workflow (`.github/workflows/agentic-qa-heal.yml`) to prove
  nothing broke; part 2 dispatches the generate workflow (`.github/workflows/agentic-qa-generate.yml` with
  `spec_path: specs/016-ui-redesign`), reviews the generated pull request, then heal.
- **Browser suite** (FR-050): each part updates page objects, navigation steps and the helpers the layout forces
  (`tasks.md` T020 and T047 name them); no `expect` is removed or weakened. Part 2's banner contract changes the
  wording of today's banners, so every browser assertion that pinned an old banner text is replaced by an
  equally strict assertion on the exact badge label, the alert element kind and the API-supplied data in the
  alert (T047 lists every line by file and number, with corrected counts), never by a looser "contains" check;
  bubble-caption checks become counts or roles of the chat bubbles; the page-wide code-block locator stays and a
  bubble-scoped one is added; the AppTest assertions part 2 changes are swept the same way (T044).
- **The CSS per part**: part 1 injects the reference CSS alone (`CSS == REFERENCE_CSS`); part 2 appends exactly
  one separate badge style block (SC-002).
- **Wording in tests** (FR-047, owner): the assertions this feature writes or edits never pin prose or headings;
  untouched existing message assertions stay.
- **Spec-PR line**: each implementation pull request's description carries `Spec-PR: #<the spec PR's number>`
  (and `spec-change:` if it edits a spec file alongside `ui/`).
- **Known external failure**: the live HS-code e2e fails at the connection test while the OpenRouter guardrail
  blocks the target's model (CLAUDE.md 2026-11-24); the feature's e2e is verified the same way the earlier ones
  were — an untouched pre-existing e2e failing identically proves the cause is external.

## Phase status

- Phase 0 (research): done — `research.md`; every decision probed against the installed Streamlit 1.66.1
  (page switching and the `pages/` folder hazard, `persist_state`, dataframe selection via session state and the
  absence of a callback, chart data read-back, HTML escaping in `at.markdown`, `width="stretch"` on every element
  used, `st.switch_page` from a body versus a callback) or read from the source (`run_summary`, `classify_run`,
  `_detected_row`, `_received_a_reply`, `KINDS`, `target_report`'s run filter, the run request validation).
- Phase 1 (design): done — `data-model.md`, `contracts/` (four files), `quickstart.md`; Constitution Check
  re-evaluated after design: PASS; review round 1 (24 findings) encoded on 2026-11-30.
- Phase 2 (tasks): `/speckit-tasks` → `tasks.md`, split into part 1 and part 2 with the phase membership stated
  in a Delivery paragraph and in every phase heading (the `specs/014-checkpoint-approve/tasks.md` precedent).

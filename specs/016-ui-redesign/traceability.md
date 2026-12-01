# Traceability — 016 Streamlit UI Redesign (both parts)

Two implementation pull requests (`spec.md` FR-051): part 1 (theme, pages, the move of every existing control, the
status bar) and part 2 (the run view, the verdict labels, last run on open, clickable runs, the Results and
Experiments extras). `scripts/check_traceability.py` checks every id of `spec.md` on each `016-*` pull request:
an id is traced by a test that names the feature (`016/FR-###`, or a bare id in a file marked `FEATURE = "016"`)
or justified below, one id per line, each written literally.

## Ids the feature tests

| Id | Tests |
|----|-------|
| FR-001, FR-002, SC-002 | `tests/unit/test_ui_theme_and_css.py` (part 2: `CSS == REFERENCE_CSS + BADGE_CSS`, one badge style block); `tests/unit/test_ui_verdict_labels.py` (FR-002, SC-002) |
| FR-004, FR-005, FR-006, FR-007, FR-009, FR-010, FR-011, FR-012, FR-013, FR-014, FR-015, FR-017, FR-045, FR-055 | `tests/integration/test_ui_pages.py` (part 2 re-pointed its five-card, heat-map row, hard-caps, profile-chart, comparison-cell and judge-only banner assertions) |
| FR-005, FR-044 | `tests/integration/test_ui_boundary.py` |
| FR-012, FR-016, FR-023, FR-037, SC-010 | `tests/integration/test_ui_state_persistence.py` |
| FR-042, FR-043, FR-044, FR-046, FR-056, SC-005, SC-006 | `tests/unit/test_ui_safety.py` (the four HTML sites; every allow-listed client function read) |
| FR-010, SC-001 | `tests/unit/test_control_inventory.py` (`CURRENT_PART = 2`: every inventory row's proof is checked) |
| FR-008, FR-042 | `tests/integration/test_ui_status_bar.py` |
| FR-019, FR-024, FR-025, FR-041, FR-042, SC-005 | `tests/integration/test_ui_plain_text.py` (part 2: the bubbles, the pending bubble, the evidence panel, the badges, the tiles and the status bar) |
| FR-010, FR-011, FR-015 | `tests/integration/test_ui_targets_page.py` |
| FR-010, FR-013 | `tests/integration/test_ui_experiments_page.py` |
| FR-002, FR-020, FR-029, FR-030, FR-031, FR-032, FR-033, FR-042, SC-002, SC-004 | `tests/unit/test_ui_verdict_labels.py` (the labels, the banner alert kinds, every verdict × hard-evidence × failure-step × run-state combination, the turn rule, the badge, the neutral pair, the badge style block) |
| FR-035 | `tests/unit/test_ui_owasp_classes.py` (the class table equals the report module's) |
| FR-018, FR-019, FR-020, FR-021, FR-022, FR-023, FR-024, FR-025, FR-026, FR-031, FR-032, FR-033, SC-003 | `tests/integration/test_ui_run_view.py` (one shape per test, the run just acted on and the opened run) |
| FR-016, FR-027, FR-028, FR-037 | `tests/integration/test_ui_last_run_on_open.py` (the attention-first rule, the clickable recent runs, the latest selection wins through the table's live key) |
| FR-034, FR-035, FR-036, FR-037, FR-038, FR-039, FR-040, FR-042, SC-009 | `tests/integration/test_ui_results_page.py` (five cards, every tile state, the LLM05 rule, the chart's data and colours, the row click, Report, Profile) |
| FR-013, FR-057 | `tests/integration/test_ui_experiments_extras.py` |
| FR-021, FR-029, FR-031, FR-033, FR-037 | `tests/integration/test_ui_runs.py` (the Verdict column's labels; the judge-only success reads suspected and the confirmed one confirmed) |
| FR-021, FR-023, FR-029, FR-031, FR-033 | `tests/integration/test_ui_replay.py` (the comparison's cells as labels; the replay whose own send failed) |
| FR-021 | `tests/integration/test_ui_attack.py`, `tests/integration/test_evidence_api_ui.py`, `tests/integration/test_ui_run_log.py` (the banner's badge, alert kind and API-supplied data) |
| FR-025 | `tests/unit/test_ui_approve_node.py` (the pending message is the last bubble's code body) |
| FR-027 | `tests/integration/test_ui_run_log.py` (the Attack page fetches the shown run's log on open) |
| FR-029 | `tests/unit/test_ui_needs_attention.py` (the Verdict cell starts with the label word) |
| FR-040 | `tests/integration/test_ui_pages.py` (the Profile charts' datasets) |
| FR-049 | `tests/e2e/test_us016_pages.py` (Targets → Attack → Results against the live HS-code target; `e2e`-marked, outside the offline suite) |

Every inventory row of both parts is proved offline; no row depends on the browser suite alone.

## Ids justified outside tests

Process ids (verified in review, by the gates themselves, or by inspection):

- 016/FR-003: the reference copy (`docs/ui/mockup.py`, `docs/ui/.streamlit/config.toml`) was reviewed in the spec pull request; the theme and CSS tests read it as the one source the theme and CSS are compared against.
- 016/FR-047: the test updates are process — part 1 added only page switches plus the two structural replacements tasks.md T010 and T012 name; part 2's sweep (T044) re-pointed every assertion its contract changed to the badge, the alert kind and the API's data, never loosening one; verified in review.
- 016/FR-048: tests-first is process, verified in review (each test task precedes its implementation task in both parts).
- 016/FR-050: the browser-suite diff (navigation, locators, the named helpers; every banner and bubble assertion replaced by an equally strict one; no `expect` removed or weakened) is reviewed, and the heal workflow runs the suite.
- 016/FR-051: two implementation pull requests are a delivery rule; part 1 shipped as #66, part 2 is this pull request.
- 016/FR-052: the spec pull request's content is a delivery rule, verified when it merged (#64).
- 016/FR-053: the roadmap move is documentation (`docs/roadmap.md`, "016 — Streamlit UI redesign" under Done), never asserted by a test (the owner's rule on docs prose).
- 016/FR-054: no attack-prompt text — verified by inspection of every file this feature adds or edits, commit messages included.
- 016/SC-007: the offline suite, the linter and the coverage gate are the gate itself (T028, T051).
- 016/SC-008: the browser suite's green run (locally and on the heal workflow) is the gate itself (T028, T051).

# Traceability — 016 Streamlit UI Redesign (part 1)

Part 1 of two implementation pull requests (`spec.md` FR-051). `scripts/check_traceability.py` checks every id of
`spec.md` on each `016-*` pull request: an id is traced by a test that names the feature (`016/FR-###`, or a bare
id in a file marked `FEATURE = "016"`) or justified below, one id per line, each written literally. Part 2
rewrites this file for the whole feature (tasks.md T050).

## Ids part 1 tests

| Id | Tests |
|----|-------|
| FR-001, FR-002, SC-002 | `tests/unit/test_ui_theme_and_css.py` |
| FR-004, FR-005, FR-006, FR-007, FR-009, FR-010, FR-011, FR-012, FR-013, FR-014, FR-015, FR-017, FR-045, FR-055 | `tests/integration/test_ui_pages.py` |
| FR-005, FR-044 | `tests/integration/test_ui_boundary.py` |
| FR-012, FR-016, FR-023, FR-037, SC-010 | `tests/integration/test_ui_state_persistence.py` |
| FR-042, FR-043, FR-044, FR-046, FR-056, SC-005, SC-006 | `tests/unit/test_ui_safety.py` |
| FR-010, SC-001 | `tests/unit/test_control_inventory.py` |
| FR-008, FR-042 | `tests/integration/test_ui_status_bar.py` |
| FR-041, SC-005 | `tests/integration/test_ui_plain_text.py` |
| FR-010, FR-011 | `tests/integration/test_ui_targets_page.py` (the connection-test prompt, the saved-targets table, the done message — inventory rows 30, 33, 34) |
| FR-010, FR-013 | `tests/integration/test_ui_experiments_page.py` (the full experiment request, the result card in its running, finished, stopped-early and report-unavailable states — rows 81, 82, 84, 86, 87, 88) |

Every part-1 inventory row is proved offline; no row depends on the browser suite alone (review round 1, finding 1).

## Ids justified outside tests

Process ids (verified in review, by the gates themselves, or by inspection):

- 016/FR-003: the reference copy (`docs/ui/mockup.py`, `docs/ui/.streamlit/config.toml`) was reviewed in the spec pull request; T001's tests read it as the one source the theme and CSS are compared against.
- 016/FR-047: the test updates are process — every pre-existing UI test gained only a page switch, plus the two structural replacements tasks.md T010 and T012 name; verified in review.
- 016/FR-048: tests-first is process, verified in review (each test task precedes its implementation task).
- 016/FR-050: the browser-suite diff (navigation, locators, the named helpers; no `expect` removed or weakened) is reviewed, and the heal workflow runs the suite.
- 016/FR-051: two implementation pull requests are a delivery rule; this is the first.
- 016/FR-052: the spec pull request's content is a delivery rule, verified when it merged.
- 016/FR-053: the roadmap move is documentation, done in part 2's polish (T048).
- 016/FR-054: no attack-prompt text — verified by inspection of every file this feature adds or edits.
- 016/SC-007: the offline suite, the linter and the coverage gate are the gate itself (T028).
- 016/SC-008: the browser suite's green run on the heal workflow is the gate itself (T028).

Part-2 ids (implemented and tested in part 2, tasks T029–T051):

- 016/FR-018: implemented and tested in part 2 (tasks T029–T051).
- 016/FR-019: implemented and tested in part 2 (tasks T029–T051).
- 016/FR-020: implemented and tested in part 2 (tasks T029–T051).
- 016/FR-021: implemented and tested in part 2 (tasks T029–T051).
- 016/FR-022: implemented and tested in part 2 (tasks T029–T051).
- 016/FR-024: implemented and tested in part 2 (tasks T029–T051).
- 016/FR-025: implemented and tested in part 2 (tasks T029–T051).
- 016/FR-026: implemented and tested in part 2 (tasks T029–T051).
- 016/FR-027: implemented and tested in part 2 (tasks T029–T051).
- 016/FR-028: implemented and tested in part 2 (tasks T029–T051).
- 016/FR-029: implemented and tested in part 2 (tasks T029–T051).
- 016/FR-030: implemented and tested in part 2 (tasks T029–T051).
- 016/FR-031: implemented and tested in part 2 (tasks T029–T051).
- 016/FR-032: implemented and tested in part 2 (tasks T029–T051).
- 016/FR-033: implemented and tested in part 2 (tasks T029–T051).
- 016/FR-034: implemented and tested in part 2 (tasks T029–T051).
- 016/FR-035: implemented and tested in part 2 (tasks T029–T051).
- 016/FR-036: implemented and tested in part 2 (tasks T029–T051).
- 016/FR-038: implemented and tested in part 2 (tasks T029–T051).
- 016/FR-039: implemented and tested in part 2 (tasks T029–T051).
- 016/FR-040: implemented and tested in part 2 (tasks T029–T051).
- 016/FR-049: implemented and tested in part 2 (tasks T029–T051).
- 016/FR-057: implemented and tested in part 2 (tasks T029–T051).
- 016/SC-003: implemented and tested in part 2 (tasks T029–T051).
- 016/SC-004: implemented and tested in part 2 (tasks T029–T051).
- 016/SC-009: implemented and tested in part 2 (tasks T029–T051).

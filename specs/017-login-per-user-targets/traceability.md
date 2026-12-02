# Traceability — 017 Login and Per-User Targets

Every id carries a `017/FR-###`/`017/SC-###` scoped token or a bare id in a test file marked `FEATURE = "017"`.
The seven ids no test can honestly carry — the delivery shape, the no-attack-text rule, the documentation
requirement, the documentation tasks and the quality gate itself — are justified below, **one id per line**, in
the exact form `scripts/check_traceability.py` parses (`"017/FR-0xx: <reason>"`, the id immediately followed by a
colon, never grouped with another id).

Review finding 4: `tests/unit/test_store_migration_v13.py` builds a real version-12 schema by copying
`src/kestrel/store.py`'s own schema script verbatim, including every other feature's own SQL comments (e.g.
`-- ... per run (FR-014)`, feature 004's own comment) - the checker counts any bare `FR-nnn`/`SC-nnn` in a
`FEATURE = "017"` file, so these would otherwise "trace" 017 ids they have nothing to do with. Every copied
comment in that file now carries its *true* feature prefix (`004/FR-014`, not bare `FR-014`), so only this
feature's own assertions ever count toward 017's own ids below.

## Covered by tests

| id | Covered by |
|----|------------|
| FR-001 | `tests/integration/test_api_identity.py` (T012 — the app-level `authenticate` dependency, local mode's unconditional admin); `tests/integration/test_ui_login_gate.py` (T017) |
| FR-002 | `tests/unit/test_api_client_identity.py` (T015 — `_headers()` adds `X-Kestrel-User` from `user_email`); `tests/integration/test_ui_login_gate.py` (T017) |
| FR-003, FR-004, FR-005 | `tests/integration/test_api_identity.py` (T012 — the token check unchanged, the header read, blank/missing/repeated refused, `GET /api/me`) |
| FR-006 | `tests/unit/test_settings_identity.py` (T004 — the six settings parsed and validated) |
| FR-007 | `tests/unit/test_settings_identity.py` (T004 — the demo role never degrades to a plain user); `tests/integration/test_api_identity.py`, `tests/integration/test_api_demo.py` (T012, T023) |
| FR-008, FR-009, FR-011 | `tests/integration/test_ui_login_gate.py` (T017 — the no-access page, the usable-email rule, the login card makes no API call) |
| FR-010 | `tests/integration/test_api_identity.py` (T012 — `test_nobody_allowed_logs_one_warning_and_refuses_every_sign_in`, `auth.nobody_allowed`); `tests/unit/test_settings_identity.py` (T004) |
| FR-012, FR-013 | `tests/unit/test_login_hygiene.py` (T001 — the Authlib dependency, the version floor); `tests/integration/test_ui_login_gate.py` (T017 — `st.login()` with no provider name, the configuration error) |
| FR-015 | `tests/unit/test_login_hygiene.py` (T001); `tests/unit/test_optional_extra.py` (the `authlib` entry) |
| FR-016, FR-018 | `tests/integration/test_ui_login_gate.py` (T017 — the identity read on every run, Log out) |
| FR-017 | `tests/integration/test_ui_identity_roles.py` (T028 — the sidebar email and Log out for every role); `tests/integration/test_ui_login_gate.py` (T017) |
| FR-019 | `tests/integration/test_ui_demo.py` (T024 — a later 403 drops the cached state); `tests/integration/test_ui_login_gate.py` (review finding 7b — `test_a_non_403_api_error_renders_through_the_gate_page_not_a_bare_stop`, a refusal from a call other than `GET /api/me`) |
| FR-020, FR-023 | `tests/integration/test_api_startup_owners.py` (T021 — idempotent adoption, the name-collision warning); `tests/unit/test_store_owners.py` (T007) |
| FR-021, FR-025 | `tests/integration/test_api_owner_checks.py` (T019 — an unowned target is admins-only, names unique per owner) |
| FR-022, FR-024, FR-027 | `tests/integration/test_api_owner_checks.py` (T019 — the not-found answer across every owner-scoped route, B's refused writes never touch the row, a run belongs to its target's owner) |
| FR-026 | `tests/integration/test_api_identity.py` (T012 — the contract table walked route by route) |
| FR-028, FR-029 | `tests/integration/test_api_admin.py` (T027); `tests/integration/test_ui_identity_roles.py` (T028 — the Owner column and the admin note) |
| FR-030 | `tests/integration/test_api_identity.py` (T012 — admin-only routes); `tests/integration/test_ui_demo.py`, `tests/integration/test_ui_identity_roles.py` (T024, T028 — the Experiments gate) |
| FR-031 | `tests/unit/test_settings_identity.py` (T004); `tests/integration/test_ui_demo.py` (T024 — no `demo_button` when unset) |
| FR-032 | `tests/integration/test_ui_demo.py` (T024 — the demo button's callback and the opening selection) |
| FR-033 | `tests/integration/test_api_demo.py` (T023 — the guard's four outcomes); `tests/unit/test_store_owners.py` (T007); `tests/e2e/test_us017_demo.py` (T035, live) |
| FR-034 | `tests/integration/test_api_demo.py`, `tests/integration/test_ui_demo.py` (T023, T024 — the demo's refused actions and restricted Targets page) |
| FR-035 | `tests/integration/test_ui_demo.py` (T024 — the banner on every page) |
| FR-036 | `tests/integration/test_api_demo.py` (T023 — every claim path, the 429 message); `tests/integration/test_ui_demo.py` (T024 — Run attack disabled); `tests/e2e/test_us017_demo.py` (T035) |
| FR-037 | `tests/integration/test_api_demo.py` (T023 — resume/decide/stop answer as today); `tests/integration/test_api_admin.py` (T027) |
| FR-038 | `tests/integration/test_api_background_no_identity.py` (T030) |
| FR-039 | `tests/unit/test_check_replay_script.py` (T032) |
| FR-040, FR-041 | `tests/integration/test_identity_no_leak.py` (T031); `tests/unit/test_events_identity.py` (T010 — `reason_kind`, never `reason`) |
| FR-042 | `tests/integration/test_api_demo.py` (T023 — the address guard, no exception); `tests/e2e/test_us017_demo.py` (T035) |
| FR-043 | `tests/integration/test_ui_identity_roles.py` (T028 — `target_label`'s three shapes); `tests/integration/test_ui_demo.py` (T024) |
| FR-044 | `tests/integration/test_api_base.py`, `tests/integration/test_api_connection_tests.py`, `tests/integration/test_api_token.py`, `tests/integration/test_run_log_api.py` (each gains one allowed identity, every assertion kept) |
| FR-045 | `tests/integration/test_api_owner_checks.py` (T019 — the contract table's authority) |
| FR-046 | `tests/integration/test_ui_login_gate.py` (its own module docstring commits every test in the file to this discipline - controls found by key, role or element type, never prose; no provider contact; a signed-in, a refused, an unverified and a demo session all simulated without one) |
| FR-047 | `tests/e2e/test_us017_demo.py` (T035 — the target's key and every email absent from the stream and served bodies) |
| FR-052 | `tests/unit/test_ui_safety.py` (the `get_me` allow-list entry); `tests/integration/test_ui_login_gate.py` (T017) |
| SC-001 | `tests/integration/test_api_owner_checks.py` (T019) |
| SC-002, SC-003 | `tests/integration/test_api_identity.py` (T012); `tests/integration/test_ui_login_gate.py` (T017) |
| SC-005 | `tests/integration/test_identity_no_leak.py` (T031) |
| SC-006 | `tests/unit/test_login_hygiene.py` (T001 — no provider-specific identifier anywhere in the application) |
| SC-007 | `tests/e2e/test_us017_demo.py` (T035 — the restart-proof count) |
| SC-008 | `tests/integration/test_api_admin.py` (T027) |
| SC-009 | `tests/unit/test_store_migration_v13.py` (T006 — `test_a_v12_database_is_upgraded_to_v13_with_every_row_intact`, `test_opened_with_a_first_admin_adopts_every_unowned_target`) |

## Justified outside tests

- 017/FR-014: documentation (the provider setup document, `docs/auth-setup.md`) - no test pins its wording or
  headings (CLAUDE.md's own rule, 2026-11-24). Review finding 4: an earlier draft of this file instead
  "traced" FR-014 through a copied SQL comment of another feature's own requirement
  (`tests/unit/test_store_migration_v13.py`'s verbatim version-12 schema string carried feature 004's own
  `(FR-014)` comment bare, which the checker's own file-wide bare-id scan counted as this feature's); that
  comment (and every other copied one in the same file) now carries its true feature prefix, so this id is
  justified honestly instead of passing by accident.
- 017/FR-048: the one-spec-PR-then-one-implementation-PR delivery shape is process, satisfied by this feature actually shipping that way (verified at merge time, the same way 014's own two-pull-request split was justified), never by a test.
- 017/FR-049: no attack-prompt text anywhere in this feature's own code, tests, fixtures, documentation or commits - a process/authoring rule checked by inspection, the same bar every other feature's tests already hold themselves to (012's own precedent).
- 017/FR-050: the documentation updates (README, `.env.example`, `docs/technical-design.md`, `docs/roadmap.md`, `docs/qa-pipeline.md`, `docs/auth-setup.md`, `playwright.config.ts`, `tests/e2e/conftest.py`, `CLAUDE.md`) are living prose; CLAUDE.md's own rule is that no test pins documentation wording or headings (a 2026-11-24 owner rule, after a prior docs-only restructure broke an unrelated test that never should have run on docs). Verified by review, not asserted on prose.
- 017/FR-051: a green offline suite, a clean linter and source coverage at or above the gate are properties of the implementation pull request's own CI run, not a property any test inside that suite can honestly assert about itself.
- 017/SC-004: "the whole pre-existing offline suite passes with every assertion kept, except FR-044's own four
  files" is proven by running that suite, not by a test inside it; FR-044's four files are named and individually
  diffed in the implementation PR, and the full offline run's pass count is recorded in the PR description. Review
  finding 6: a fifth pre-existing file also changed an assertion, `tests/unit/test_optional_extra.py`'s
  `FIXED_STACK` gaining `"authlib"` - a necessary, already-documented (in that test's own docstring) consequence of
  FR-015's one new dependency, declared here since FR-044's own list did not anticipate it; `tests/unit/
  test_check_replay_script.py` was also extended, with new cases only, nothing weakened.
- 017/SC-010: the quality gate (ruff, coverage, the offline suite) is the CI job itself, recorded as it runs - not a property a test inside the suite it is gating can assert about that same run without being circular.

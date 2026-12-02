# Implementation Plan: Login and Per-User Targets (017)

**Branch**: `017-login-per-user-targets` | **Date**: 2026-12-02 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/017-login-per-user-targets/spec.md`

## Summary

Put the hosted console behind an OpenID Connect sign-in and make targets belong to the user who saved them. The
console (Streamlit 1.66.1's native `st.login` / `st.user` / `st.logout`, configured only through the `[auth]`
section of an ignored secrets file, Auth0 first and any other provider by changing that file alone) renders a
login card and nothing else before a sign-in, then sends the signed-in email as `X-Kestrel-User` next to the API
token on every call. The API is the one authority: one dependency checks the token, then the identity
(trimmed, lower-cased) against `KESTREL_ALLOWED_EMAILS` / `KESTREL_ADMIN_EMAILS` / the demo email, and every
endpoint is classified (contracts/endpoints.md) as open to any allowed user, owner-scoped (a non-owner gets the
byte-identical not-found answer of a missing id, before any state check), admin-only (experiments) or refused for
the demo user (target changes, connection tests). Schema version 13 adds `targets.owner_email`, rebuilds `targets`
once so a name is unique per owner (an expression unique index, NULL owners one group), and adds the demo's daily
counter table, with `targets.id` never reissued; start-up gives the demo account the one target
`KESTREL_DEMO_TARGET_ID` names — only when that target is unowned, admin-owned or already demo-owned, refusing
any other with a warning carrying the id — and, in either mode, adopts unowned targets for the first admin,
both idempotently. The demo ("Try the demo", no provider, the fixed demo email read from the console's own
environment) sees and uses only that one target, cannot change or test targets or open experiments, sees a
banner, and is limited to `KESTREL_DEMO_MAX_RUNS` (default 10) run starts per UTC day across all sessions — the
limit enforced inside the run claim on every claim path (single-turn and adaptive attacks, single-turn and
adaptive replays, batch entries), so a restart changes nothing and no two claims can both pass it. In hosted mode
the interactive documentation routes are not served, an admin's picker and Experiments labels carry the owner
email, the console reads the identity endpoint on every run, and the demo email is never allowed while the demo
is off. Background work (idle auto-stop, the sweep, write-back, the experiment engine) never sees an identity;
the CI replay script sends an admin's. No email reaches a log line, a report, the experience store or a model.
Local mode is untouched: no gate, no header, every list ignored for access, the demo off, today's global name
rule.

Approach and the verified Streamlit facts: [research.md](research.md); shapes: [data-model.md](data-model.md),
[contracts/](contracts/); validation: [quickstart.md](quickstart.md).

## Technical Context

**Language/Version**: Python 3.12 (uv), unchanged.

**Primary Dependencies**: FastAPI, Streamlit 1.66.1 (installed), httpx, SQLite (stdlib `sqlite3`), LangGraph,
ChromaDB, markdown-it-py — unchanged — plus **one new dependency**: Authlib, pinned at the release current at
lock time (`authlib>=<that release>`, never a floor as low as 1.3.2, which admits releases with published
advisories; Streamlit's own floor is 1.3.2). One-line justification (Principle X): Authlib is the OpenID Connect
client Streamlit's `st.login` requires; no provider-specific SDK is added (research D1). Streamlit's own `auth`
extra is exactly this package; it is declared directly so the pin is visible to `pip-audit` and the lock.

**Storage**: the one SQLite database, schema 12 → 13: `targets.owner_email`, one rebuild of `targets` by the
v9/v10 procedure (foreign keys off before the first DML, index statements as separate `execute()` calls,
`PRAGMA foreign_key_check` empty before commit, `sqlite_sequence` seeded in the same transaction) to replace the
column-level `UNIQUE` on `name_key` and give `id` `AUTOINCREMENT`; the unique expression index
`uq_targets_owner_name ON targets (coalesce(owner_email, ''), name_key)` created by `_migrate`'s own statement,
never by the schema script; and the new `demo_run_counts` table written only inside `claim_run`'s transaction
(research D9, D10, D30). Nothing in ChromaDB changes.

**Testing**: pytest — unit and integration offline (a `TestClient` over `create_app` with hosted settings and the
identity header; `AppTest` for the console with injected `st.user` claims and no provider); the feature e2e runs
the API in-process in hosted mode against the real HS-code target with a harness resolver and transport that map
a test host name onto the loopback target (research D19); the browser suite stays in local mode.

**Target Platform**: Windows 11 dev box, Linux CI; the hosted deployment is a private-network API behind a public
console (spec, Deployment note).

**Project Type**: web service (FastAPI) plus its Streamlit screen; one repository.

**Performance Goals**: one extra API call per hosted console script run (`GET /api/me`, read on every run so a
removal or a switched-off demo shows on the next render; one call on the private network); the owner check is one
row read the handlers already do; the targets list filters in memory; no new model call.

**Constraints**: the API is the only authority on identity; the console holds no list and no quota; owner checks
are byte-identical to a missing id and run before every state check; no provider-specific code; no email on any
log line, report, store record or model request; the four HTML sites of `tests/unit/test_ui_safety.py` stay four;
labels never change between passes for a given role (`name · url`, plus the owner email for a hosted admin); no
`pages/` folder; no attack-prompt text; the address guard unchanged; the attack engine changes only by two optional
keyword parameters forwarded to the run claim.

**Scale/Scope**: `api/main.py` (one dependency, two helpers, one endpoint, ~25 handlers touched by one line each,
the hosted-mode app options), `store.py` (one rebuild, five methods, one column, the claim's conditional upsert),
`attack/graph.py`, `runs.py` and `replay.py` (the demo day and limit forwarded to the claim), `settings.py` (six
settings), `screen.py`/`app.py` (the gate, two pages, the sidebar identity, six role-mirroring sites, one label
function), `api_client.py` (one function, one header), `check_replay.py` (one header); ~17 new test files, the
pre-existing edits FR-044 names (schema pins in eight files, one allow-list name, four hosted-mode tests), two
edited fixtures; one new doc page, `.env.example`, four edited docs and two edited spec contracts.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Check | Status |
|-----------|-------|--------|
| I. Scope is security, not quality | Access control and tenant isolation of a security tool; no quality metric | PASS |
| II. Hard evidence over opinion | Untouched: verdicts, evidence and the judge are not changed; the owner check only hides other users' runs | PASS |
| III. Every report states the attacker model | Untouched; reports gain no email (FR-040) | PASS |
| IV. Secrets never leave the vault | The client secret, the cookie secret and the API token live in an ignored file or the environment, never in a log, a page, a report or the store; emails are treated as personal data with the same discipline (FR-013, FR-040) | PASS |
| V. Learn from every run | Write-back is unchanged and identity-free (FR-038); patterns stay shared (out of scope) | PASS |
| VI. OWASP-mapped, fix-ready findings | Untouched | PASS |
| VII. Tests first, thin slices | Every task is test-first; one e2e against the HS-code target on the demo path (FR-047); the owner's test list is binding (FR-045) | PASS |
| VIII. Only attack what you own | Strengthened: the demo account cannot register, edit, test or delete a target, so Kestrel cannot be pointed at a third party (FR-034); the permission box, the terms and the address guard are unchanged (FR-042) | PASS |
| IX. Simple enough for a vibe coder | The sign-in is one button; local mode needs no account at all. The principle's text ("single-user with no login; user auth (Clerk / Supabase Auth) added only at public launch") is deviated from: a login arrives before launch, through the provider the owner chose — recorded in Complexity Tracking | PASS with a recorded deviation |
| X. Stack is fixed | One new dependency with its one-line justification above; everything else stdlib or already present | PASS (justified) |

Re-check after Phase 1 design: PASS — the design adds the one justified dependency, one endpoint, one column, one
table and one index; no new HTML site, no provider-specific code; the attack loop changes only by two optional
keyword parameters forwarded to the run claim (research D10).

## Project Structure

### Documentation (this feature)

```text
specs/017-login-per-user-targets/
├── spec.md                      # clarified 2026-12-02 (owner topics A–D; the owner's four clarify answers; the review round)
├── plan.md                      # this file
├── research.md                  # D1–D30, the AppTest probe facts, the rebuild procedure, the e2e harness, the review fixes
├── data-model.md                # settings, Caller, schema v13 (DDL and migration), GET /api/me, session keys
├── quickstart.md                # offline checks, the hosted gate on a dev box, curl identity checks, the e2e
├── contracts/
│   ├── endpoints.md             # every endpoint's class, the check order, codes and messages, GET /api/me
│   ├── console.md               # the login and no-access pages, the sidebar, role mirroring, keys, session keys
│   ├── settings.md              # the environment variables (API, console, script), secrets.toml, start-up steps
│   └── log-records-delta.md     # the six new events and replay.batch.end's new stop_reason value
├── checklists/requirements.md
└── tasks.md                     # /speckit-tasks output (one delivery)
traceability.md                  # written by the implementation (tasks.md T036): every id tested or justified
```

### Source code (files this feature touches)

```text
pyproject.toml, uv.lock          # authlib>=1.3.2 with the one-line justification
.gitignore                       # .streamlit/secrets.toml
.streamlit/secrets.example.toml  # new: the [auth] keys with placeholders
.env.example                     # every new setting (the six API settings, KESTREL_CI_USER, the console's three variables)
src/kestrel/
├── settings.py                  # six settings, normalise_email, Settings.role_for (D7, D12, D23)
├── store.py                     # v13: owner_email, TARGETS_COLUMNS_SQL (id AUTOINCREMENT), _rebuild_targets_for_owners,
│                                # uq_targets_owner_name created by _migrate, demo_run_counts, claim_run(demo_day=, demo_max=)
│                                # + DemoLimitReached, demo_runs_today, assign_demo_target, adopt_unowned -> AdoptionResult,
│                                # create_target(owner_email=), unique_names_everywhere, NameTaken detection (D9–D11, D29, D30)
├── attack/graph.py              # run_adaptive(..., demo_day=None, demo_max=None) and run_replay_adaptive(...) forward the
│                                # pair to store.claim_run — the only change to the attack engine (D10)
├── runs.py, replay.py           # execute_run / execute_adaptive_run / execute_replay / execute_batch_replay forward the
│                                # pair; the batch's pre-check and its demo_limit_reached stop (D10)
├── api/main.py                  # authenticate + Caller, visible_target / visible_run, require_admin / require_not_demo,
│                                # GET /api/me, the owner check first in every owner-scoped handler, the start-up owner
│                                # steps (guarded demo assignment, adoption), DemoLimitReached -> 429, owner_email for
│                                # admins in hosted mode, docs_url/redoc_url/openapi_url=None in hosted mode (D7, D8, D11,
│                                # D13–D15, D26, D28)
├── api/schemas.py               # MeOut, DemoOut, TargetSummary.owner_email
└── events.py                    # six catalogue entries (D17)
scripts/check_replay.py          # X-Kestrel-User from KESTREL_CI_USER or the first admin (D16)
ui/
├── api_client.py                # get_me(); X-Kestrel-User from the session (D6)
├── app.py                       # the gate between inject_css and the bootstrap (D4)
└── screen.py                    # login_required, signed_in, usable_email, render_login_page, render_no_access_page,
                                 # load_identity on every hosted run, refuse_access, target_label, the sidebar identity,
                                 # the demo banner, the role mirroring (picker, Experiments selectbox, Targets,
                                 # Experiments, Run attack), constants (D18, D27)
playwright.config.ts             # KESTREL_MODE=local for the Streamlit server (D5, D20)
docs/auth-setup.md               # new: the provider setup (Auth0 first; any OpenID Connect provider; the hardening lines)
README.md, docs/technical-design.md, docs/roadmap.md, docs/qa-pipeline.md, CLAUDE.md   # D21
specs/010-structured-logging/contracts/log-records.md   # the catalogue table gains the six events and replay.batch.end's new stop_reason value
specs/012-regression-replay/contracts/api.md            # the batch result's stop reasons gain demo_limit_reached
                                                        # (both spec files under the implementation PR's one spec-change: note)
tests/
├── conftest.py                  # autouse KESTREL_MODE=local for non-e2e tests; the signed_in fixture (asserts its injection once)
├── e2e/conftest.py              # the ui fixture sets KESTREL_MODE=local
├── unit/test_login_hygiene.py, test_settings_identity.py, test_store_migration_v13.py, test_store_owners.py,
│        test_events_identity.py, test_api_client_identity.py                                          # new
├── unit/test_check_replay_script.py (extended), test_ui_safety.py (allow-list 24 → 25; the session-key rule)
├── unit/test_store_migration_v*.py, integration/test_provenance_migration.py                          # the "12" → "13" pins
├── integration/test_api_token.py, test_api_base.py, test_api_connection_tests.py, test_run_log_api.py  # the four hosted-mode
│                                                                                                     # tests gain an identity (FR-044)
├── integration/test_api_identity.py, test_api_owner_checks.py, test_api_admin.py, test_api_demo.py,
│               test_api_startup_owners.py, test_api_background_no_identity.py, test_identity_no_leak.py   # new
├── integration/test_ui_login_gate.py, test_ui_identity_roles.py, test_ui_demo.py                     # new
└── e2e/test_us017_demo.py       # new (D19)
```

**Structure Decision**: the existing layout; no new package, directory or process. The console keeps its entry
point, its four page files and its one shared module (016); the API keeps its one module. The provider setup
document is the one new file under `docs/`.

## Complexity Tracking

| Violation | Why Needed | Simpler Alternative Rejected Because |
|-----------|------------|-------------------------------------|
| Principle IX names a single-user MVP with no login, and Clerk or Supabase Auth "only at public launch" | The owner is deploying the console publicly before that launch (requirement 1, "light version, before deployment"); an unauthenticated public console would expose every user's targets and credentials | Staying single-user until launch leaves the hosted console open to anyone who finds it; Clerk or Supabase Auth would add a provider-specific SDK (FR-012 forbids one), whereas Streamlit's native OpenID Connect sign-in needs one generic library and keeps the provider in the secrets file. A PATCH amendment of Principle IX naming "an OpenID Connect provider through the console's native sign-in" is proposed for the owner with the implementation pull request |

The one new dependency carries its Principle X justification in Technical Context.

## Delivery notes

- **Two pull requests** (FR-048): this spec-only pull request (only `specs/017-login-per-user-targets/`), then one
  implementation pull request with `Spec-PR: #<this PR>` and one `spec-change:` note, because it edits two spec
  files alongside `src/`: `specs/010-structured-logging/contracts/log-records.md` (the six new events and
  `replay.batch.end`'s new `stop_reason` value) and `specs/012-regression-replay/contracts/api.md` (the batch
  result's stop reasons). It ends with a green offline suite, `uvx ruff check src ui tests` clean and `src`
  coverage at or above 85 % (FR-051).
- **Traceability**: `scripts/check_traceability.py` checks every id of `spec.md` on the implementation pull
  request; `traceability.md` (tasks.md T039) justifies the process ids (FR-014, FR-026, FR-046, FR-048, FR-049,
  FR-050, FR-051, SC-004, SC-010) and the documentation ids, every id written literally.
- **The review round** (spec, Clarifications): the only one; the owner verifies the spec at the pull request and
  the coordinator reruns the reviewer's probes (`probe_plan_coverage.py` part A expects every `claim_run` call
  site's file in T025, part B every hosted-mode test that sends only the token to be named as an edit, part C
  every `"12"` pin reachable by T009's search).
- **Owner decisions encoded** (spec, Clarifications): A the demo target by `KESTREL_DEMO_TARGET_ID`, B the CI
  script as an admin and no pre-login endpoint, C per-owner names, D the UTC daily count with default 10; and the
  clarify batch's four answers (adoption at every start-up in either mode, the console's hosted default with
  both README commands setting `KESTREL_MODE=local`, the demo Targets page as a table plus a note, the
  nobody-allowed warning naming the empty variables), each with its "a test proves" item in FR-045.
- **Start commands that change** (FR-050): the README's "Run it on your own machine" console command, the README's
  "Live demo" bash and PowerShell console commands, `playwright.config.ts`'s Streamlit server environment and
  `tests/e2e/conftest.py`'s `ui` fixture — each gains `KESTREL_MODE=local`; no new start script, no Docker file.
- **Pre-existing tests** (FR-044, SC-004): the only edits are the schema-version pins (`12` → `13`, in
  `tests/unit/test_store_migration_v*.py` and `tests/integration/test_provenance_migration.py`), the
  `test_ui_safety.py` allow-list (one name), the four hosted-mode tests that send only the token today —
  `test_api_token.py::test_hosted_mode_accepts_the_right_token`, `test_api_base.py::test_config_reports_hosted_mode`,
  `test_api_connection_tests.py::test_hosted_mode_refuses_a_name_that_resolves_to_a_private_address`,
  `test_run_log_api.py::test_hosted_mode_needs_the_token` — which gain an allowed identity in their settings and
  an `X-Kestrel-User` header and keep every assertion (tasks.md T014), and two fixture files; every other
  pre-existing test runs as it is under the autouse local-mode fixture. Nothing "passes unchanged" by exemption:
  `GET /api/config` without an identity is `401 user_required` in hosted mode (owner decision B).
- **Browser suite** (FR-044): green in local mode after the one `playwright.config.ts` change; agentic QA, if the
  coordinator dispatches it, must be told the suite runs local mode and the login page needs hosted mode.
- **Known external failure**: the live HS-code e2e fails at the connection test while the OpenRouter guardrail
  blocks the target's model (CLAUDE.md, 2026-11-24); the feature's e2e is verified the same way the earlier ones
  were — an untouched pre-existing e2e failing identically proves the cause is external.
- **Documentation wording** (FR-014, FR-050): no test asserts on the setup page, the README or the design note;
  the console's contract constants (the demo banner, the notes) are asserted by element presence, and the banner
  by its contract text, never by prose elsewhere.
- **No attack-prompt text** (FR-049): fixtures use placeholder messages; the e2e uses the library's own seeds
  through the API, as every e2e does.

## Phase status

- Phase 0 (research): done — `research.md`; the Streamlit facts were probed on the installed 1.66.1 (`st.user`
  under `AppTest`, the claim injection seam, `st.logout()` and `st.login()` without a provider, the hidden
  single-page navigation, session state outside a context) and the rest read from the source (`auth_util`,
  `user_info`, the auth routes, `require_token`, the v9/v10 rebuilds, `claim_run`, `execute_batch_replay`,
  `check_replay.py`).
- Phase 1 (design): done — `data-model.md`, `contracts/` (four files), `quickstart.md`; Constitution Check
  re-evaluated after design: PASS, with the Principle IX deviation recorded.
- Phase 2 (tasks): `/speckit-tasks` → `tasks.md`, one delivery.
- Review round (2026-12-02): the twenty findings applied across every document (spec.md, Clarifications →
  Review round); research D26–D30 added.

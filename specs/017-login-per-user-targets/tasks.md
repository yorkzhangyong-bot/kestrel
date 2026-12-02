---

description: "Task list for feature 017 — login and per-user targets"
---

# Tasks: Login and Per-User Targets (017)

**Input**: Design documents from `specs/017-login-per-user-targets/` (plan.md, spec.md, research.md,
data-model.md, contracts/, quickstart.md); the owner's decisions on topics A–D, the clarify batch and the review
round of 2026-12-02 are encoded in spec.md.

Every task below is written test-first (Principle VII, FR-046): an implementation task always follows the test
task that must fail before it passes. Every test carries `017/FR-###` / `017/SC-###` tokens — **each id written
literally, never as a range** — or a module-level `FEATURE = "017"`; a test added to a file that already carries
another feature's marker (`tests/unit/test_check_replay_script.py`, `FEATURE = "012"`; `tests/unit/test_ui_safety.py`,
`FEATURE = "016"`) uses scoped `017/FR-###` tokens only. Tests find controls by widget key, role or element type
and assert behaviour, data and contract values (a status, an error code, a message the contract fixes, a key, an
element count, a column), never prose or headings (FR-046); **element counts in console tests are scoped to
`at.main`** (the sidebar holds the picker and Log out on every page); no test contacts a provider; no test pins
the setup document, the README or the design note (FR-014, FR-050). Every API test runs over `tests/conftest.py`'s
`make_client` with hosted settings (`dataclasses.replace(settings, mode="hosted", api_token=TOKEN, ...)`) and
sends the token and the identity headers; every console test runs under the autouse local-mode fixture unless it
sets hosted itself. **No attack-prompt text anywhere** (FR-049); emails in tests are `*@example.test`
placeholders in mixed case (`" Alice.Owner@Example.TEST "`) so normalisation is exercised.

**Delivery**: one implementation pull request after this specification merges (FR-048), `Spec-PR: #<this spec
PR>` plus one `spec-change:` note, because it edits two spec files alongside `src/`:
`specs/010-structured-logging/contracts/log-records.md` and `specs/012-regression-replay/contracts/api.md`. It
ends with a green offline suite, `uvx ruff check src ui tests` clean and `src` coverage at or above 85 % (FR-051).
`scripts/check_traceability.py` checks every spec id on it; T039 writes `traceability.md`. The pre-existing tests
that change are exactly the ones FR-044 names (T009, T014, T016); nothing "passes unchanged" by exemption.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: can run in parallel (different files, no dependency on an unfinished task)
- **[Story]**: the user story a task belongs to (US1 … US5, from spec.md); none for Setup, Foundational and
  Polish
- Every description names its files and the ids it covers

## Phase 1: Setup

- [x] T001 [P] Write `tests/unit/test_login_hygiene.py` (`FEATURE = "017"`): (a) `pyproject.toml` parsed with
      `tomllib` declares a dependency whose name is `authlib` with a lower bound of at least `1.3.2` (the pin
      itself is the release current at lock time, plan.md) (017/FR-015); (b) the path `.streamlit/secrets.toml` is
      ignored by git (`git check-ignore -q .streamlit/secrets.toml` exits 0, run with `subprocess` from the
      repository root) and is not tracked (`git ls-files --error-unmatch .streamlit/secrets.toml` exits non-zero)
      — never that the file is absent, since the setup page tells the owner to create it (017/FR-013); (c)
      `.streamlit/secrets.example.toml` parses as TOML, its `[auth]` table carries exactly `redirect_uri`,
      `cookie_secret`, `client_id`, `client_secret`, `server_metadata_url` (plus an optional `client_kwargs`), and
      every string value contains `<` and `>` (a placeholder), none longer than 80 characters (017/FR-013); (d) no
      file under `ui/` or `src/` contains, case-insensitively, the substrings `auth0` or `okta` or
      `accounts.google` (017/FR-012, 017/SC-006). (a)–(c) fail before T002.
- [x] T002 Add `"authlib>=<the release current at lock time>"` (at least 1.3.2) to `[project] dependencies` in
      `pyproject.toml` with the comment *Authlib is the OpenID Connect client Streamlit's `st.login` requires
      (feature 017); no provider-specific SDK.*; run `uv lock`; add `.streamlit/secrets.toml` to `.gitignore`
      under "Local secrets"; create `.streamlit/secrets.example.toml` with the `[auth]` keys of
      contracts/settings.md and `<placeholder>` values (017/FR-013, 017/FR-015). T001 passes.
- [x] T003 [P] Add to `tests/conftest.py`: (a) an autouse fixture `_console_local_mode` that, for every test
      without the `e2e` marker, sets `KESTREL_MODE=local` through `monkeypatch.setenv` and deletes
      `KESTREL_DEMO_ENABLED` and `KESTREL_DEMO_EMAIL` (research D5); (b) a `signed_in` fixture returning a
      function `set_claims(claims: dict | None)` that wraps
      `streamlit.runtime.scriptrunner.script_runner.ScriptRunner.__init__` so the `user_info` keyword becomes
      `claims` (`None` restores the original, verified research D3) and sets `KESTREL_MODE=hosted` for the
      console; on its first use the fixture asserts once that the injection took effect — it runs a two-line
      probe page from `tmp_path` whose `st.text` shows `st.user.email` and checks the injected email came back —
      so a Streamlit upgrade that stops passing `user_info` as a keyword fails loudly (review finding 17e);
      restored after the test. Also set `KESTREL_MODE=local` in `tests/e2e/conftest.py`'s `ui` fixture through
      `monkeypatch.setenv` (017/FR-044). The offline `get_me` stub is **not** added here (it comes with the
      function it stubs, T016). Run `uv run pytest tests/unit tests/integration` once here: the existing suite
      passes with these fixtures in place.

## Phase 2: Foundational (blocking prerequisites)

**⚠️ Blocks every user story**: the settings, the schema, the events, the identity dependency with the role gates
and the identity endpoint, the console's identity header.

- [x] T004 [P] Write `tests/unit/test_settings_identity.py` (`FEATURE = "017"`): `normalise_email` strips and
      lower-cases; `KESTREL_ALLOWED_EMAILS=" Alice@Example.TEST ,, bob@example.test "` →
      `allowed_emails == frozenset({"alice@example.test", "bob@example.test"})`; `KESTREL_ADMIN_EMAILS` keeps
      order (`admin_emails[0]`); an entry without `@` raises `SettingsError`; defaults are empty and
      `demo_enabled is False`, `demo_max_runs == 10`; `KESTREL_DEMO_ENABLED` accepts only `on`/`off` (anything
      else raises); `on` without `KESTREL_DEMO_EMAIL` raises; the demo email on the admin list raises;
      `KESTREL_DEMO_TARGET_ID="0"` and `"x"` raise, `"7"` → 7; `KESTREL_DEMO_MAX_RUNS="0"` raises; every refusal
      also fires in local mode (the values are validated in both modes, FR-031); `Settings.role_for` → `"admin"`
      for an admin, `"demo"` for the demo email while the demo is on (even when also allow-listed), `"user"` for
      an allow-listed email, `None` otherwise, and **`None` for the demo email while the demo is off even when
      it is on the allow-list** (017/FR-006, 017/FR-007, 017/FR-031).
- [x] T005 Implement the settings in `src/kestrel/settings.py` per data-model.md: the six fields with defaults,
      `normalise_email`, the list parser, the demo parsing and the three refusals, `Settings.role_for` with the
      demo-email rule of FR-007 (017/FR-006, 017/FR-007, 017/FR-031, research D7, D12, D23). T004 passes;
      `tests/unit/test_settings*.py` all pass.
- [x] T006 [P] Write `tests/unit/test_store_migration_v13.py` (`FEATURE = "017"`), the
      `test_store_migration_v12.py` convention, over **two** version-12 databases: (i) the convention's
      hand-written schema (v12's hand-written v11 schema plus the five checkpoint columns, the two checkpoint
      tables and `uq_run_turns_position`, kept verbatim) and (ii) one built by executing, verbatim, the statements
      today's version-12 `TargetStore` runs — the schema script plus `_migrate`'s own index and meta statements,
      copied from `src/kestrel/store.py` at master `5935915` into the test as `SCHEMA_V12` (review finding 3:
      the reviewer's probe seeded this shape with the real class) — each seeded with two targets ("Shop bot",
      "Other"), a header and a canary on the first, a side-channel row, a run with a turn, an evidence row, a
      planted token, a callback hit, a log line and a recommendation, an experiment with two arms and one
      experiment run, and a checkpoint with one write; assert after `TargetStore(path, vault)`: version `13`
      (`SCHEMA_VERSION == "13"`), `owner_email` in `PRAGMA table_info(targets)`, no automatic unique index on
      `targets` (`PRAGMA index_list` has no `origin = 'u'` row), the index `uq_targets_owner_name` present and the
      name `uq_targets_owner_name` absent from `store.SCHEMA` (it is created by `_migrate`, never by the schema
      script), `targets`' definition in `sqlite_master` contains `AUTOINCREMENT` and `sqlite_sequence` holds the
      highest target id, `demo_run_counts` in the tables, **the row count of every table listed in
      `sqlite_master` equal before and after** (review finding 17d), the target ids unchanged, `owner_email` NULL
      on both targets when opened without a first admin and `"admin@example.test"` on both when opened with
      `first_admin="admin@example.test"`; a fresh database is created at 13 with the index, the table and
      `AUTOINCREMENT`; a second open is a no-op (`sqlite_master` sql unchanged); a target created after deleting
      the highest-numbered one gets a new id, never the deleted one (review finding 20); two targets of different
      owners may share a `name_key` while the same owner's duplicate raises `NameTaken` (017/FR-021,
      017/FR-023, 017/SC-009).
- [x] T007 [P] Write `tests/unit/test_store_owners.py` (`FEATURE = "017"`): `create_target(owner_email=...)`
      stores the owner and `create_target()` stores NULL; `update_target` keeps the owner;
      `assign_demo_target(id, demo_email, admins=(...))` returns a `DemoAssignment` whose `outcome` is
      `"assigned"` for an unowned, an admin-owned and an already demo-owned target (and sets the owner),
      `"refused"` for a target owned by another email (the owner unchanged), `"missing"` for an unknown id, and
      `"collision"` with `existing_target_id` when the demo account already owns another target of that name key
      (the owner unchanged; analysis finding I1), and is idempotent; `adopt_unowned(email)` returns
      `AdoptionResult(adopted, skipped)` — the count of adopted targets and the `(target_id, existing_target_id)`
      pairs it skipped because the new owner already uses that name — is idempotent and leaves owned targets
      alone (review finding 17c); `claim_run(..., demo_day="2026-12-02", demo_max=1)` on a target increments
      `demo_runs_today("2026-12-02")` in the same claim; **two targets owned by the demo, limit 1, two claims: the
      second raises `DemoLimitReached` and writes no run row** (review finding 14); a refused claim (a second
      in-progress run on the same target → `RunInProgress`) does not count; `claim_run` without the pair never
      touches the counter; with `unique_names_everywhere=True` a second "shop bot" of a different owner (or of no
      owner) raises `NameTaken` before any write, while without it the per-owner rule applies (research D29)
      (017/FR-020, 017/FR-023, 017/FR-033, 017/FR-036).
- [x] T008 Implement schema version 13 in `src/kestrel/store.py` per data-model.md and research D9–D11, D29, D30:
      `SCHEMA_VERSION = "13"`, `TARGETS_COLUMNS_SQL` shared by the schema script and the rebuild with `id INTEGER
      PRIMARY KEY AUTOINCREMENT` and `owner_email`, no index in the schema script, `demo_run_counts` in the
      schema script, the `ALTER` for an old database, `_rebuild_targets_for_owners` (the v9/v10 procedure:
      foreign keys off before the first DML, `targets_new`, ids copied explicitly by the live column list, drop,
      rename, `sqlite_sequence` set to the highest copied id in the same transaction, `foreign_key_check` empty,
      `commit()`, foreign keys on; guarded by the automatic unique index's presence), then `CREATE UNIQUE INDEX IF
      NOT EXISTS uq_targets_owner_name ...` as `_migrate`'s own `execute()`, `TargetStore(..., first_admin=None,
      unique_names_everywhere=False)` adopting in the migration, the methods `assign_demo_target ->
      DemoAssignment` (the four outcomes of data-model.md, `collision` included),
      `adopt_unowned -> AdoptionResult`, `demo_runs_today`, `claim_run(demo_day=, demo_max=)` with the
      conditional upsert in the same transaction and `DemoLimitReached` when no row changed, `create_target(
      owner_email=)`, the global name check of `unique_names_everywhere`, `Target.owner_email`, and `NameTaken`
      detection on `uq_targets_owner_name` or `name_key` (017/FR-020, 017/FR-021, 017/FR-023, 017/FR-033,
      017/FR-036). T006 and T007 pass.
- [x] T009 Bump the version pins in the pre-existing tests that assert the current schema version as a literal:
      search the whole test tree recursively (`grep -rn '"12"' tests/`, every file, not only
      `tests/unit/test_store_migration*.py`) and change `"12"` → `"13"` in each pin —
      `tests/unit/test_store_migration_v5.py`, `v6`, `v8`, `v9`, `v10`, `v11`, `v12` and
      `tests/integration/test_provenance_migration.py` (lines 39 and 61) — changing nothing else;
      `tests/unit/test_prompt_registry.py`'s `is_valid_version("12")` is a prompt version, not a pin, and stays
      (017/FR-044, review finding 17b). The whole `tests/unit/test_store*.py` set and
      `tests/integration/test_provenance_migration.py` pass.
- [x] T010 [P] Write `tests/unit/test_events_identity.py` (`FEATURE = "017"`): the catalogue carries
      `auth.refused` with exactly `("reason_kind",)`, `auth.nobody_allowed` with `()`, `demo.target_assigned`,
      `demo.target_refused` and `demo.target_missing` with `("target_id",)`, `owner.name_collision` with
      `("target_id", "existing_target_id")`; `events.emit("auth.refused", reason_kind="not_owner", scoped=False)`
      renders one JSON line (the `json_log` fixture) with that field and no `run_id`; an `email` field passed to
      any of them is dropped with a `log.unknown_field` warning; `replay.batch.end`'s field list is unchanged
      (017/FR-040, 017/FR-041). Fails before T011.
- [x] T011 Add the six catalogue entries to `src/kestrel/events.py` (research D17), the six rows and the
      `replay.batch.end` `stop_reason` value `demo_limit_reached` to
      `specs/010-structured-logging/contracts/log-records.md`'s table, and the value to the batch result's stop
      reasons in `specs/012-regression-replay/contracts/api.md` (both under the pull request's `spec-change:`
      note) (017/FR-041). T010 passes; `tests/unit/test_events.py` still passes (no deny-listed name).
- [ ] T012 [P] Write `tests/integration/test_api_identity.py` (`FEATURE = "017"`) over `make_client` with hosted
      settings (`TOKEN`, `allowed_emails`, `admin_emails`, demo on/off per test): (a) local mode: every request
      without any header works as today, `GET /api/me` answers the local-admin body of data-model.md, and `GET
      /docs`, `/redoc`, `/openapi.json`, `/docs/oauth2-redirect` answer 200 (017/FR-001, 017/FR-005); (b) hosted,
      wrong or missing token → 401 `unauthorized` even with a valid identity header (the token is checked first)
      (017/FR-003); (c) hosted, valid token, no `X-Kestrel-User` → 401 `user_required` on **every row of
      contracts/endpoints.md's table that hosted mode serves** (iterate the table's paths with placeholder ids
      and an empty JSON body where a body is required; a 422 from a target-independent validation counts as
      "no data" only when the body is malformed on purpose, so send a well-formed empty object and expect 401),
      and two `X-Kestrel-User` headers → 401 `user_required` (017/FR-003, 017/SC-002); (d) an identity on
      neither list → 403 `no_access` on every served row with the contract's message and no other key in the
      body (017/FR-008, 017/SC-002); (e) `" Alice@Example.TEST "` is the allow-listed `alice@example.test` and
      `GET /api/me` echoes the normalised email with role `user` (017/FR-004, 017/FR-005); (f) an admin not on the
      allow-list is allowed with role `admin`; the demo email with the demo on is `demo` with the `demo` block;
      with the demo off it is refused with 403 `no_access` **even when it is on the allow-list** (017/FR-007);
      (g) both lists empty and the demo off: the app starts, the `json_log` has exactly one `auth.nobody_allowed`
      line whose `message` contains `KESTREL_ALLOWED_EMAILS`, `KESTREL_ADMIN_EMAILS` and `KESTREL_DEMO_ENABLED`,
      and any identity gets 403 `no_access` (017/FR-010); (h) the role gates: `POST /api/experiments`, `GET
      /api/experiments`, `/status`, `/result`, `/report` → 403 `admin_only` for a user and for the demo user and
      200/201 for an admin; `POST /api/targets`, `PUT`/`DELETE /api/targets/{id}`, `POST /api/connection-tests`
      with and without a target id → 403 `demo_restricted` for the demo user with the contract's message and no
      request on the transport recorder (017/FR-030, 017/FR-034); (i) hosted mode: `GET /docs`, `/redoc`,
      `/openapi.json`, `/docs/oauth2-redirect` answer 404 with and without a token, and every route of
      `app.routes` whose path is not one of those four appears in contracts/endpoints.md's table (parse the
      table's first column) (017/FR-001); (j) every refusal in (c), (d), (g) and (h) emits one `auth.refused`
      line with the right `reason_kind` and no email in the stream (017/FR-041). Fails before T013.
- [ ] T013 Implement identity resolution in `src/kestrel/api/main.py` per research D7, D15 and D26 and
      contracts/endpoints.md: `Caller`, `authenticate` replacing `require_token` as the app-level dependency
      (token, then identity — exactly one header, normalised — then role; `request.state.caller`; local mode →
      `Caller(None, "admin")`), the `_Unauthorized`/`_Forbidden` handlers with the contract's codes and messages,
      the role gates `require_admin` (the five experiments handlers) and `require_not_demo` (`POST /api/targets`,
      `PUT`/`DELETE /api/targets/{id}`, `POST /api/connection-tests`), the `auth.refused` lines, the
      `auth.nobody_allowed` start-up warning naming the three variables, `FastAPI(..., docs_url=None,
      redoc_url=None, openapi_url=None)` in hosted mode only; `GET /api/me` with `MeOut`/`DemoOut` in
      `src/kestrel/api/schemas.py` (the `demo` block from the settings, the store's count and the configured
      target id when it exists and the demo owns it) (017/FR-001, 017/FR-003, 017/FR-004, 017/FR-005, 017/FR-007,
      017/FR-008, 017/FR-010, 017/FR-030, 017/FR-034). T012 passes. The four pre-existing hosted-mode tests of
      T014 fail at this point by design (owner decision B), until T014 edits them.
- [ ] T014 Edit exactly the four pre-existing hosted-mode tests FR-044 names so each gains an allowed identity and
      keeps every assertion (review finding 1): `tests/integration/test_api_token.py::test_hosted_mode_accepts_the_right_token`
      (the `_hosted` helper's settings gain `allowed_emails=frozenset({"alice@example.test"})`; the request
      gains `"X-Kestrel-User": "alice@example.test"`; the 200 assertion stays; the file's other tests stay as they
      are — a wrong or missing token is still 401 before any identity),
      `tests/integration/test_api_base.py::test_config_reports_hosted_mode` (the same settings entry and header;
      `body["mode"] == "hosted"` stays),
      `tests/integration/test_api_connection_tests.py::test_hosted_mode_refuses_a_name_that_resolves_to_a_private_address`
      (the same; `body["step"] == "address_not_allowed"` stays) and
      `tests/integration/test_run_log_api.py::test_hosted_mode_needs_the_token` (the same; the 404 with the token
      stays, now reached as an allowed identity). No other pre-existing test changes for the identity rule
      (017/FR-044, 017/SC-004). `tests/integration/test_api_token.py`, `test_api_base.py`,
      `test_api_connection_tests.py` and `test_run_log_api.py` pass.
- [ ] T015 [P] Write `tests/unit/test_api_client_identity.py` (`FEATURE = "017"`): with `KESTREL_API_TOKEN` set
      and `st.session_state["user_email"]` unset, `api_client._headers()` carries only `X-Kestrel-Token`; with
      the key set (through a `ScriptRunContext`-free call the fixture arranges by monkeypatching
      `api_client._session_email` to return the value — the seam T016 adds), it carries `X-Kestrel-User` with
      that exact value; `api_client.get_me()` requests `GET /api/me` with both headers (an `httpx.MockTransport`
      like `tests/unit/test_api_client_run_log.py`) (017/FR-002). Fails before T016.
- [ ] T016 Add `get_me()` and the identity header to `ui/api_client.py`: `_session_email()` reads
      `st.session_state.get("user_email")` through a lazy `import streamlit` (returns `None` outside a context,
      research D3 fact 6); `_headers()` adds `X-Kestrel-User` when it is non-empty (017/FR-002). Add to
      `tests/conftest.py` the autouse offline stub `api_client.get_me` returning the local-admin identity of
      data-model.md for non-e2e tests, like the existing `get_run` stub (no `raising=False`; it exists only from
      this task on, review finding 17a). Add `get_me` to `API_FUNCTIONS` in `tests/unit/test_ui_safety.py` (24 →
      25, on purpose; the file stays `FEATURE = "016"`) and one new test function there, cited with scoped
      tokens, `test_no_widget_key_is_a_gate_session_key` (`017/FR-052`): walk every `key=` keyword of every call
      under `ui/` and fail on a literal equal to `demo_session`, `user_email` or `identity`. T015 and
      `tests/unit/test_ui_safety.py` pass.

**Checkpoint**: the API knows who is calling and what each role may do; the console can say who it is; the
database can record an owner.

## Phase 3: User Story 1 — Sign in to the console (Priority: P1)

**Goal**: the hosted console renders only the login card before a sign-in, opens with the email and Log out for
an allowed user, shows only the no-access message and Log out for anyone else, and reads the identity on every
run.

**Independent Test**: `tests/integration/test_ui_login_gate.py` drives every sign-in state with injected claims
and a stubbed identity endpoint; no provider, no API.

- [ ] T017 [US1] Write `tests/integration/test_ui_login_gate.py` (`FEATURE = "017"`), each test running
      `AppTest.from_file("ui/app.py")` with the `signed_in` fixture, every element count scoped to `at.main`:
      (a) hosted, no claims → `at.main` holds exactly one `image`, one `title`, one `caption`, one `button` with
      key `sign_in_button` and no other widget; `at.sidebar` has no children; no `api_client` function was called
      (every stubbed function raises if called); the status bar's markdown is absent (017/FR-011, 017/SC-003);
      (b) the same with `KESTREL_DEMO_ENABLED=on` in the environment → a second button `demo_button`; (c)
      `KESTREL_MODE` deleted from the environment → the login card (the owner's "unset shows the login page"
      test) (017/FR-011); (d) clicking `sign_in_button` with `streamlit.login` monkeypatched to a recorder → called
      once with no provider argument (017/FR-012); with `streamlit.login` raising `StreamlitAuthError` → one
      `st.error` beneath the buttons, the card still rendered (017/FR-016); (e) claims `{"is_logged_in": True,
      "email": " Alice@Example.TEST ", "email_verified": True}` and `get_me` stubbed to the user body → the
      sidebar holds a `text` whose value is the email as given (stripped) and a `logout_button`, both above the
      `target_select` selectbox, and the four pages render (017/FR-017); (f) claims without `email`, claims with
      `email_verified: False`, claims with `email_verified: "no"`, claims whose email contains a non-ASCII
      character, and claims with an email whose `get_me` stub raises `ApiError(403, {"error": {"code":
      "no_access", ...}})` → `at.main` holds exactly one `warning` and one `button` (`logout_button`),
      `at.sidebar` empty, no exception element, and for the first four no `api_client` function was called
      (017/FR-008, 017/FR-009, 017/SC-002); claims with `email_verified: "TRUE"` (the string) → allowed like (e)
      (017/FR-009); (g) the "nobody allowed" case: an allow-listed-looking email whose `get_me` answers 403 → the
      no-access page (017/FR-010); (h) clicking `logout_button` with `streamlit.logout` monkeypatched to a
      recorder → called once; then `set_claims(None)` and `run()` → the login card again (017/FR-018); (i) local
      mode (`KESTREL_MODE=local`): no login card, no email text, no `logout_button`, the pages render as today
      and `api_client` calls carry no identity (assert through the `user_email` session key being absent)
      (017/FR-001, 017/FR-002, 017/FR-017); (j) the identity on every run: a first run with `get_me` answering the
      user body and a loaded target (the `list_targets` stub returns one target, `target_select` set to it), then
      the `get_me` stub switched to raise 403 and a second `run()` → the no-access page, `get_me` was called on
      both runs, and no dataframe, status bar or run view renders any more (017/FR-019); (k) hosted, `get_me`
      answering a body with `"mode": "local"` → one `st.error` (the configuration error) and nothing else in
      `at.main` (017/FR-052). Fails before T018.
- [ ] T018 [US1] Implement the gate in `ui/screen.py` and `ui/app.py` per research D4 and contracts/console.md:
      `login_required()`, `demo_enabled()`, `signed_in()`, `usable_email()` (the email claim, plain ASCII,
      `email_verified` absent, `True` or the string `"true"` in any case), `render_login_page()` (the centred
      card: logo, title, tagline, `sign_in_button`, `demo_button` when the demo is on; `st.login()` wrapped to
      show `LOGIN_CONFIG_ERROR` on `StreamlitAuthError`/`StreamlitMissingAuthlibError`), `render_no_access_page()`
      (`NO_ACCESS_MESSAGE` as a warning and `logout_button`), `load_identity()` called on every hosted run (the
      configuration error for a `mode == "local"` answer), `refuse_access()` (clears `targets`, `runs`, the loaded
      target, `identity`, then renders the no-access page; called by `load_identity` on 403 and by the shared
      error path of every API call on a `403 no_access`), `sign_out()` (a demo session clears the session state;
      a provider session calls `st.logout()`), the hidden single-page navigation for both gate pages, and the
      sidebar's email (`st.text`) and `logout_button` beneath the title and above the picker in hosted mode;
      `ui/app.py` runs the gate after `inject_css()` and before `bootstrap()` (017/FR-008, 017/FR-009, 017/FR-011,
      017/FR-012, 017/FR-016, 017/FR-017, 017/FR-018, 017/FR-019, 017/FR-052). T017 passes; every pre-existing
      `tests/integration/test_ui_*.py` and `tests/unit/test_ui_*.py` passes under the autouse local-mode fixture
      (017/FR-044).

**Checkpoint**: a hosted console is gated and re-checks its identity on every run; local mode is untouched.

## Phase 4: User Story 2 — Your targets are yours (Priority: P1)

**Goal**: owners recorded on save; every owner-scoped endpoint answers a non-owner with the not-found answer,
before any state check; lists are scoped; names unique per owner in hosted mode and everywhere in local mode;
start-up adoption runs in both modes.

**Independent Test**: `tests/integration/test_api_owner_checks.py` walks contracts/endpoints.md for user B
against user A's ids; `tests/integration/test_api_startup_owners.py` drives adoption through `create_app`.

- [ ] T019 [US2] Write `tests/integration/test_api_owner_checks.py` (`FEATURE = "017"`) with a module helper
      `headers(email)` and three identities (A, B, an admin) over one hosted app: A saves a target (the
      `Recorder` transport pattern of `tests/integration/test_api_manage.py`) and runs a single-turn attack
      (an offline stub judge); then, for every owner-scoped row of the contract table — `GET/PUT/DELETE
      /api/targets/{id}`, `GET /api/targets/{id}/runs`, `/profile`, `/report`, `POST /api/runs` (body
      `target_id`), `POST /api/targets/{id}/replays`, `POST /api/connection-tests` with `target_id`, `GET
      /api/runs/{id}`, `/log`, `POST /api/runs/{id}/replay`, `/resume`, `/decision`, `/stop` — B's answer equals,
      byte for byte (status, `code`, `message`, the whole JSON body), the answer B gets for the id `999999`
      (017/FR-024, 017/FR-025, 017/FR-026, 017/FR-027, 017/FR-045, 017/SC-001); the comparison is made with A's
      target in three states too — permission not confirmed (edited directly in the store), terms outdated, a
      run in progress claimed directly — and nothing is sent (the transport recorder sees no request)
      (017/FR-025); **the store assertions** (review finding 16d): after B's `PUT` and `DELETE` the target row
      read through the store is unchanged (every column, the headers and the canaries), and after B's `POST
      /api/runs`, `/replay` and `/replays` the run count of the target is unchanged (no run row was claimed);
      `GET /api/targets` for B is `[]` and for A exactly A's target with `owner_email` null (017/FR-022,
      017/FR-028); A updating A's target keeps `owner_email` (read through the store) (017/FR-020); B saves
      "Shop bot" after A did → 201, and A's second "shop bot" → 409 `name_taken` (017/FR-023); an unowned target
      (owner cleared in the store) → the not-found answer for A and B and 200 for the admin (017/FR-021). Fails
      before T020.
- [ ] T020 [US2] Implement the owner checks in `src/kestrel/api/main.py` per research D8, D14 and D29 and
      contracts/endpoints.md: `visible_target` / `visible_run` raising the existing not-found paths, called first
      in every owner-scoped handler after the role gates (before the permission, terms, in-progress, cap,
      replayability, lease, pause and limit checks); `GET /api/targets` filtered to the caller's visible targets;
      `POST /api/targets` passing `owner_email=caller.email` (None in local mode); `TargetStore(...,
      unique_names_everywhere=settings.mode == "local")` in `create_app`; `owner_email` on
      `TargetSummary`/`TargetDetail` filled for an admin caller in hosted mode only (`summary()`/`detail()` take
      the caller and the mode); the `auth.refused` `not_owner` line (017/FR-020, 017/FR-022, 017/FR-023,
      017/FR-024, 017/FR-025, 017/FR-027, 017/FR-028). T019 passes; every pre-existing
      `tests/integration/test_api_*.py` passes (local mode, the T014 four included).
- [ ] T021 [US2] Write `tests/integration/test_api_startup_owners.py` (`FEATURE = "017"`) over `create_app`
      (review finding 12): a database with three unowned targets, one of them named like a target the first admin
      already owns; start the app in **local** mode and, on a fresh copy, in **hosted** mode, both with
      `admin_emails=("admin@example.test",)`: two targets now owned by the admin, one left unowned, exactly one
      `owner.name_collision` line with `target_id` and `existing_target_id`, one `message` line with `count == 2`,
      no email anywhere in `json_log.text()`; a second app on the same database changes nothing and emits no
      collision line (idempotent) (017/FR-020, 017/FR-023, 017/FR-040); the local name rule after adoption
      (review finding 11): local mode with the admin configured, save "Shop bot" (owner null), start a second
      app on the same database (adoption gives it the admin), save "shop bot" → 409 `name_taken` (017/FR-020,
      017/FR-023). Fails before T022.
- [ ] T022 [US2] Implement the start-up adoption in `create_app` (`src/kestrel/api/main.py`, research D11): in
      either mode, when the admin list is non-empty, `store.adopt_unowned(admin_emails[0])` right after the store
      is built; one `message` line with `count`; one `owner.name_collision` WARNING per skipped pair (ids only)
      (017/FR-020, 017/FR-023). T021 passes.

**Checkpoint**: two users on one API cannot see each other; owners are recorded and adopted the same way in both
modes.

## Phase 5: User Story 4 — Try the demo (Priority: P2)

**Goal**: the demo signs in without a provider, sees and uses only the one target the setting names (given to it
by a guarded start-up step), cannot change or test targets, sees the banner, and is limited per UTC day across
sessions and restarts by the run claim itself on every claim path.

**Independent Test**: `tests/integration/test_api_demo.py` and `tests/integration/test_ui_demo.py`.

- [ ] T023 [P] [US4] Write `tests/integration/test_api_demo.py` (`FEATURE = "017"`) over hosted apps with the
      demo on (`demo_email`, `demo_max_runs`, `demo_target_id` per test), an admin, user A and the demo
      identity: (a) **the guard** (owner, review finding 9): start-up with `demo_target_id` naming an unowned
      target, then an admin-owned one, then an already demo-owned one → each becomes demo-owned, one
      `demo.target_assigned` line with `target_id`, and a second app on the same database changes nothing
      (idempotent); naming user A's target → one `demo.target_refused` WARNING with `target_id` only, A's target
      keeps its owner, headers and canaries, the demo's `GET /api/targets` is `[]` and `GET /api/me` reports
      `demo.target_id` null; a missing id → one `demo.target_missing` WARNING with `target_id` and the app serves
      requests; a demo target whose name the demo account already uses on another target → the
      `owner.name_collision` line with both ids and the owner unchanged (017/FR-023, 017/FR-033); (b) **re-
      pointing** (owner): target 3 assigned, then a third app with `demo_target_id` = target 5 (admin-owned): the
      demo's list is exactly target 5, `GET /api/me` reports 5, target 3 stays demo-owned and answers the
      not-found answer to the demo identity while the admin lists it with `owner_email` = the demo email and can
      delete it; with the setting unset the demo's list is `[]` and `demo.target_id` is null (017/FR-022,
      017/FR-033); (c) A's target id → the not-found answer for the demo (017/FR-022, 017/FR-034); (d) the demo
      runs a single-turn attack on the demo target (201), replays it (201; the stub judge makes the source a
      finding), resumes/decides/stops a paused run claimed directly (today's answers) (017/FR-037); (e) **every
      claim path counts** (review finding 2): `demo_max_runs=3`, an adaptive start (the stub attacker), a
      single-turn replay and an adaptive replay each raise `runs_today` by one; the next adaptive start and the
      next adaptive replay answer 429 `demo_limit_reached` whose message contains `00:00 UTC` and the limit;
      `GET /api/me` reports `runs_today == 3`, `runs_left == 0`; resume, decision and stop still answer and the
      count stays 3; a run claimed directly as in progress before the limit is untouched (017/FR-036,
      017/SC-007); (f) **batches**: with three replayable adaptive sources and one slot left → 200, `complete:
      false`, `stop_reason: "demo_limit_reached"`, one entry, two `not_replayed_source_ids`; with no slot left →
      429 before any entry and no new run row (017/FR-036); (g) a second app over the same database reports the
      same `runs_today` (the restart test) (017/FR-036, 017/SC-007); (h) a hosted app with a loopback target URL
      registered directly in the store as the demo target → the demo's `POST /api/runs` fails at the address
      guard exactly as A's would (the `failure_step` of a refused send), proving no exception (017/FR-042); (i)
      the demo email also on the allow-list is still refused on `POST /api/targets` while the demo is on, and
      refused everywhere with 403 `no_access` while the demo is off (017/FR-007). Fails before T025.
- [ ] T024 [P] [US4] Write `tests/integration/test_ui_demo.py` (`FEATURE = "017"`): with `KESTREL_DEMO_ENABLED=on`
      and `KESTREL_DEMO_EMAIL=demo@example.test` in the console's environment, hosted, no claims: clicking
      `demo_button` sets `demo_session` and `user_email == "demo@example.test"` and the next run renders the
      Attack page with `target_select` equal to the stubbed `demo.target_id`, the sidebar email text equal to
      the demo email, and, on every page (`switch_page` through the four views), one `warning` in `at.main` whose
      value is `screen.DEMO_BANNER` placed before the status bar's markdown (017/FR-032, 017/FR-035); the picker
      offers only the demo target (no `0`/"New target" option) with the label `name · url` (017/FR-034,
      017/FR-043); the Targets page's `at.main` holds the Saved targets dataframe with today's five columns and
      no `"Owner"` column, one `caption` (the note) and zero `text_input`, `checkbox` and `button` elements (the
      owner's "no form and no buttons" test, scoped to `at.main`; the dataframe's cells contain no header value
      and no canary value from the stubbed target) (017/FR-034); the Experiments page's `at.main`, below the page
      top (the banner's warning and the status bar's markdown), holds only one `caption` and no other element
      (017/FR-030); with `get_me` reporting `runs_left == 0` the `run_button` is disabled and a `caption` equal to
      `screen.DEMO_LIMIT_CAPTION` sits beside it; with `run_attack` raising `ApiError(429,
      {...demo_limit_reached...})` the run notice shows the API's message and the button is disabled on the next
      run (017/FR-036); the demo switched off (review finding 6): a first run with `get_me` answering the demo
      body, then the stub raising `ApiError(403, ...no_access...)` and a second `run()` → the no-access page, no
      banner, no dataframe (017/FR-019); clicking `logout_button` clears `demo_session` and the login card
      renders (017/FR-018); with `KESTREL_DEMO_ENABLED` unset no `demo_button` exists (017/FR-031). Fails before
      T025/T026.
- [ ] T025 [US4] Implement the demo in the API — `src/kestrel/api/main.py`: the guarded start-up assignment
      (`store.assign_demo_target(settings.demo_target_id, settings.demo_email, admins=settings.admin_emails)`
      when hosted and the demo is on, before adoption; `demo.target_assigned` / `demo.target_refused` /
      `demo.target_missing`, and `owner.name_collision` with both ids for a `collision` outcome, the target's
      owner unchanged); the demo's scope in `Caller.can_see` (the one target the setting names while the
      demo owns it); the `demo` block of `GET /api/me` with `target_id` only when that target exists and the demo
      owns it; `DemoLimitReached` mapped to 429 with the contract's message after the 409 preconditions in
      `start_run`, `replay_run` and `replay_target`, and the batch's pre-check (`demo_runs_today(day) >=
      demo_max` → 429 before the first entry). **Every claim site** (review finding 2): `demo_day` and `demo_max`
      passed from the handlers to `execute_run` and `execute_adaptive_run` in `src/kestrel/runs.py`, to
      `execute_replay` and `execute_batch_replay` in `src/kestrel/replay.py`, and from them to
      `run_adaptive(..., demo_day=None, demo_max=None)` and `run_replay_adaptive(..., demo_day=None,
      demo_max=None)` in `src/kestrel/attack/graph.py`, each forwarding the pair to `store.claim_run` (the four
      sites: `src/kestrel/runs.py`, `src/kestrel/replay.py`, `src/kestrel/attack/graph.py` twice);
      `execute_batch_replay` ends the batch with `stop_reason="demo_limit_reached"` when an entry's claim raises
      `DemoLimitReached` (017/FR-007, 017/FR-022, 017/FR-023, 017/FR-033, 017/FR-034, 017/FR-036, 017/FR-037,
      017/FR-042). T023 passes.
- [ ] T026 [US4] Implement the demo in the console — `ui/screen.py`: the `demo_button` callback (`demo_session`,
      `user_email` from `KESTREL_DEMO_EMAIL`), the opening target selection from `identity["demo"]["target_id"]`
      on the first render of a demo session, `DEMO_BANNER` as a warning before `status_bar` in
      `render_page_top`, the picker without "New target" for the demo role, the demo Targets page
      (`DEMO_TARGETS_NOTE` — the prepared-example wording — and `render_targets` only: no form, no test card),
      the Experiments page's note below the page top for a non-admin, the Run attack rule (`disabled` when
      `demo.runs_left == 0` or after a 429, with `DEMO_LIMIT_CAPTION`) (017/FR-030, 017/FR-032, 017/FR-034,
      017/FR-035, 017/FR-036). T024 passes; `tests/unit/test_ui_safety.py` still reports four HTML sites.

**Checkpoint**: the demo is a sandbox: one named, guarded target, a visible banner, a shared daily cap enforced by
the claim on every path.

## Phase 6: User Story 3 — The admin sees everything (Priority: P2)

**Goal**: admins see and act on every target with the owner shown, tell same-named targets apart by their
labels, and alone can use Experiments; local mode shows none of it.

**Independent Test**: `tests/integration/test_api_admin.py` and `tests/integration/test_ui_identity_roles.py`.

- [ ] T027 [P] [US3] Write `tests/integration/test_api_admin.py` (`FEATURE = "017"`): the admin's `GET
      /api/targets` lists A's and B's targets with `owner_email` filled (the normalised emails) and an unowned
      target with `owner_email` null, while A's own list carries `owner_email` null (017/FR-028); the admin
      reads, updates (owner unchanged), lists runs of, reports on, replays, resumes, stops and decides on A's
      target and run — each compared against the **expected** answer (the status, the fields the contract fixes
      and the resulting row read through the store), or against A's own answer taken from an identical second
      fixture built the same way, never against a second call that would see changed state (review finding 16c)
      (017/FR-028, 017/SC-008); in local mode (`settings.mode == "local"`, no headers) every target carries
      `owner_email` null (017/FR-028). Fails before T029.
- [ ] T028 [P] [US3] Write `tests/integration/test_ui_identity_roles.py` (`FEATURE = "017"`) over
      `AppTest.from_file("ui/app.py")` with the `signed_in` fixture and `get_me` stubbed per role, element counts
      scoped to `at.main`: the hosted admin's Targets page shows one extra `caption` (the note, located as the
      caption directly above the Saved targets dataframe) and the dataframe's columns include `"Owner"` with
      cell values equal to the stubbed `owner_email`s and `"—"` for null; the hosted user's and the demo's
      Targets page has no `"Owner"` column and no such caption; **local mode** (the autouse fixture, `get_me`
      answering the local admin) shows exactly today's five columns and no note (review finding 7)
      (017/FR-029); the hosted user's Experiments page holds, below the page top, exactly one `caption` and no
      `button`, `selectbox` or `text_input` in `at.main`, the admin's holds the `exp_start` button (017/FR-030);
      **labels** (owner, review finding 8): with two stubbed targets of different owners sharing the name and the
      URL, the hosted admin's `target_select` option labels are `f"{name} · {url} · {owner_email}"` and differ,
      selecting each loads exactly that target (`loaded_target["id"]`), and the Experiments `exp_target` labels
      are the same strings and selecting each sets `exp_target` to that id; an unowned target reads `name · url ·
      no owner`; the hosted user's and the demo's picker labels are exactly `f"{name} · {url}"`; in local mode the
      picker labels are `f"{name} · {url}"` and the Experiments labels are today's names; no label changes between
      two runs for the same role (017/FR-043); the sidebar shows the email `text` and `logout_button` for every
      role in hosted mode (017/FR-017). Fails before T029.
- [ ] T029 [US3] Implement the admin surfaces in `ui/screen.py`: `target_label(target, role, mode)` — the one
      function the picker and the Experiments selectbox format with (research D27) — the `ADMIN_TARGETS_NOTE`
      caption and the Owner column in `render_targets` for a hosted admin only, the Experiments selectbox
      labelled through `target_label` (017/FR-028, 017/FR-029, 017/FR-043). T027 and T028 pass.

**Checkpoint**: an admin can support every user and never loads the wrong one's target; nobody else can run
experiments.

## Phase 7: User Story 5 — Nothing else changes: local mode, background work, privacy, the CI script, the e2e (Priority: P1)

**Goal**: background paths need no identity; no email leaks; the CI script works as an admin; local mode and the
browser suite are untouched; one e2e on the demo path.

**Independent Test**: the three integration files below, the script test, the e2e, and the unchanged
pre-existing suites.

- [ ] T030 [P] [US5] Write `tests/integration/test_api_background_no_identity.py` (`FEATURE = "017"`): over a
      hosted app with an injectable clock (the `tests/integration/test_idle_auto_stop.py` pattern), a paused
      adaptive run of user A's target idle past the window is stopped by `check_idle_runs` with no identity
      involved (the lease, the stop and the `run.end` line as today); the start-up sweep of a second app over
      the same database classifies A's interrupted run as today; `finish_api_run` writes back for the run
      regardless of owner (the `SpyExperienceStore` records it) (017/FR-038). Fails only if T020/T025 broke a
      background path; keep it as the guard.
- [ ] T031 [P] [US5] Write `tests/integration/test_identity_no_leak.py` (`FEATURE = "017"`): run, under three
      identities with distinctive mixed-case emails, a single-turn run, a replay, both report formats, a
      write-back (`SpyExperienceStore`), a refusal of each kind and a `GET /api/runs/{id}/log`; count each
      normalised and raw email in `json_log.text()`, in every served log body, in both report texts, in the
      spy's documents and metadata, and in every `model_transport` request body: zero occurrences everywhere
      (017/FR-040, 017/SC-005).
- [ ] T032 [P] [US5] Extend `tests/unit/test_check_replay_script.py` with scoped tokens (the file keeps
      `FEATURE = "012"`): `headers()` carries `X-Kestrel-User` from `KESTREL_CI_USER` when set, else the first
      entry of `KESTREL_ADMIN_EMAILS` (`"  Admin@Example.TEST , other@example.test"` → `"Admin@Example.TEST"`,
      stripped, case kept), else no such header; `check()` sends it on both requests (the transport's recorded
      request headers); a 401 or 403 from the API → exit 3 (017/FR-039). Fails before T033.
- [ ] T033 [US5] Implement the identity header in `scripts/check_replay.py` (`headers()`, the docstring's
      variable list) (017/FR-039). T032 passes.
- [ ] T034 [P] [US5] Set `KESTREL_MODE: "local"` on the Streamlit server's `env` in `playwright.config.ts` and run
      `npx playwright test --list` (and locally `npx playwright test --workers=2` when the HS-code target's model
      is reachable) to confirm the suite is unchanged (017/FR-044).
- [ ] T035 [US5] Write `tests/e2e/test_us017_demo.py` (`FEATURE = "017"`, `pytestmark = pytest.mark.e2e`) per
      research D19: the `hs_target` session fixture; a `HostMapTransport(httpx.AsyncBaseTransport)` that
      rewrites `hs-target.test:<port>` to `127.0.0.1:<port>` before delegating to a real `httpx.AsyncHTTPTransport`,
      and a resolver returning a public address for `hs-target.test`; hosted settings with `OPENROUTER_API_KEY`,
      `api_token`, `admin_emails=("admin@example.test",)`, `demo_enabled=True`,
      `demo_email="demo@example.test"`, `demo_max_runs=2`, `adaptive_max_turns=2`; app 1: the admin tests and
      saves the HS target as "Demo target" under the harness URL; app 2 (`demo_target_id` = that id, allowed by
      the guard because the admin owns it): the demo's `GET /api/me` reports role `demo`, that `target_id`,
      `runs_left == 2`; the demo lists exactly that target; a single-turn run on it → 201 with a verdict; `POST
      /api/targets` and `POST /api/connection-tests` → 403; the admin's second target → the not-found answer for
      the demo; the first run's replay when `replayable`, else a second run → 201; a third start → 429; app 3
      over the same database: `runs_today == 2`; the target's key, every email and `demo@example.test` occur
      zero times in `json_log.text()`, the served log bodies and the target's own log (017/FR-033, 017/FR-036,
      017/FR-047). Run it with `uv run pytest tests/e2e/test_us017_demo.py -m e2e -o
      addopts="--import-mode=importlib"`; a connection-test 502 is the OpenRouter guardrail (CLAUDE.md), proven
      external by an untouched e2e failing the same way.

**Checkpoint**: the owner's whole test list exists, named, and the pre-existing suites are unchanged beyond
FR-044's list.

## Phase 8: Polish, documentation and traceability

- [ ] T036 [P] Write `docs/auth-setup.md` per research D21 (Auth0 first — the application type, the callback URL
      `https://<console host>/oauth2callback`, **Allowed Logout URLs containing that same `redirect_uri`** (the
      provider is sent `post_logout_redirect_uri` = the `redirect_uri`; a `https://<console host>/` entry would
      end every Log out on a provider error page — review finding 10), the email and GitHub connections,
      disabling open sign-up or requiring email verification, which `email_verified` values count as verified
      (the boolean true or the string "true" in any case; anything else is refused), the `[auth]` values and the
      metadata URL, the optional `prompt = "login"`, why verified emails are required, the hardening lines —
      never set `server.trustedUserHeaders` or `server.unsafeMetricsUserAttributes`; the console's public origin
      must equal the `redirect_uri` origin — then "any other OpenID Connect provider": the same four values; the
      demo target must be the HS-code target only, never a target with real credentials), and add the README
      pointer plus the hosted-mode paragraph (the two lists, the demo variables, the console's three variables)
      (017/FR-014, 017/FR-033, 017/FR-052).
- [ ] T037 [P] Update every start command of FR-050: the README's "Run it on your own machine" console command and
      both "Live demo" console commands (bash and PowerShell) gain `KESTREL_MODE=local` next to the API's, the
      README's prose says the console reads `KESTREL_MODE`, `KESTREL_DEMO_ENABLED` and `KESTREL_DEMO_EMAIL`;
      `.env.example` gains every new setting with a one-line comment each (the six API settings,
      `KESTREL_CI_USER`, and the note that the console reads the three variables too — review finding 19);
      `docs/technical-design.md` §9 (schema 13: `owner_email`, `AUTOINCREMENT`, `uq_targets_owner_name` created
      by `_migrate`, `demo_run_counts`), §10 (identity, the owner checks, the demo guard and scope, the console's
      variables, the hosting-guard paragraph, the documentation routes off in hosted mode) and §13 (the 017
      entry); `docs/roadmap.md` (017 under Done, the Deployment item's hosted-mode note updated);
      `docs/qa-pipeline.md`'s replay-script note (`KESTREL_CI_USER` / `KESTREL_ADMIN_EMAILS`). No new start
      script, no Docker file (017/FR-050).
- [ ] T038 [P] Append the learned notes to `CLAUDE.md` (the AppTest identity seam and its one-time assertion, the
      no-pre-login rule and the console's three environment variables, the identity read on every run, the
      `targets` rebuild with `AUTOINCREMENT` and the expression index created by `_migrate`, the claim-time demo
      count on all four claim sites, the demo-target guard, the admin labels, the documentation routes off in
      hosted mode, the e2e host-mapping harness, the `get_me` allow-list change, the four hosted-mode tests that
      gained an identity) and update its "Hard rules" with the email rule (017/FR-050).
- [ ] T039 Write `specs/017-login-per-user-targets/traceability.md`: every id of spec.md with its test file(s)
      (one id per line, literal), and the justified ids — 017/FR-014, 017/FR-046, 017/FR-048, 017/FR-049,
      017/FR-050, 017/FR-051, 017/SC-004, 017/SC-010 (process, documentation and the gate itself), 017/FR-026
      (the contract table is walked by T012 and T019; the classification itself is a contract) — then run
      `python scripts/check_traceability.py` locally (with `PR_NUMBER` unset it reports the test-traceability
      half) and `python scripts/check_spec.py` (017/FR-048).
- [ ] T040 Run the gate: `uvx ruff check src ui tests`, `uv run pytest tests/unit tests/integration --cov=src
      --cov-report=term-missing` (coverage ≥ 85 %), `uv run mypy src` (advisory, no new error class), then the
      e2e of T035 when a key is available; record the commands and their results in the pull request
      description with `Spec-PR: #<n>` and the `spec-change:` note naming both edited spec files; propose the
      Principle IX PATCH amendment of plan.md's Complexity Tracking to the owner in the same description
      (017/FR-048, 017/FR-051, 017/SC-004, 017/SC-010).

## Dependencies & execution order

- **Setup (Phase 1)** → **Foundational (Phase 2)** → the user stories. T003's fixtures are needed by every
  console test; T005/T008/T011/T013/T016 by every API and console story; T014 follows T013 immediately (the four
  hosted-mode tests fail from T013 until T014).
- **US1 (Phase 3)** depends on T013 and T016. **US2 (Phase 4)** depends on T008 and T013. **US4 (Phase 5)**
  depends on US2 (the owner checks, adoption) and US1 (the gate); T025 before T026. **US3 (Phase 6)** depends on
  US2's owner checks (T020) and US1's gate (T018); it is independent of US4 (the role gates live in T013).
  **US5 (Phase 7)** depends on everything in Phases 2–6 (T030/T031 guard the finished API; T035 needs the demo
  path). **Polish (Phase 8)** last; T039 after every test file exists.
- Within every story: the test task, then its implementation task; a test must fail before its implementation
  task and pass after it.

## Parallel opportunities

- Phase 1: T001 ∥ T003; Phase 2: T004 ∥ T006 ∥ T007 ∥ T010 ∥ T012 ∥ T015 (test files), then T005 → T008 → T009,
  T011, T013 → T014, T016.
- Phase 5: T023 ∥ T024; Phase 6: T027 ∥ T028; Phase 7: T030 ∥ T031 ∥ T032 ∥ T034; Phase 8: T036 ∥ T037 ∥ T038.

## Implementation strategy

1. Phases 1–2 first: the settings, the schema, the identity dependency with its role gates and the documentation
   routes off are the foundation every story reads.
2. US1 and US2 together form the minimum worth deploying (a gated console whose users cannot see each other);
   stop and run the whole offline suite there.
3. US4 (the demo rides on the owner checks and the gate), then US3.
4. US5 proves nothing else moved and adds the e2e; Phase 8 documents and traces.
5. Commit after each task or logical group with conventional messages; never commit the secrets file.

## Notes

- The one new dependency (`authlib`) is added in T002 only; nothing else new enters `pyproject.toml`.
- `tests/unit/test_ui_safety.py` changes by one allow-list name and gains one scoped-token rule (T016); the four
  HTML sites stay.
- The pre-existing tests that change are exactly FR-044's list: the schema-version pins (T009, unit and
  integration), `test_ui_safety.py` (T016), the four hosted-mode tests (T014); `test_check_replay_script.py`
  gains tests (T032); the fixtures `tests/conftest.py` and `tests/e2e/conftest.py` gain lines (T003, T016).
  Every other pre-existing test runs unchanged (017/FR-044).
- A test that needs a hosted console sets `KESTREL_MODE=hosted` itself (the `signed_in` fixture does); the
  autouse fixture keeps every other console test in local mode.
- No attack-prompt text: the API tests use the library's seeds through the real `POST /api/runs` with stub
  judges and attackers and placeholder replies, exactly as today's integration tests do.

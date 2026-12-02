# Research: Login and Per-User Targets (017)

Every decision below was checked against the installed Streamlit 1.66.1 (read from its source and probed through
`AppTest` on 2026-12-02 — the probe scripts lived in the worker's scratch directory, read-only against the main
checkout's virtual environment) or read from Kestrel's own source. Facts marked **verified** come from a probe
run; facts marked **source** come from reading code.

## D1. The sign-in mechanism and the one new dependency

**Decision**: Streamlit's native OpenID Connect sign-in — `st.login()`, `st.user`, `st.logout()` — configured
through the `[auth]` section of `.streamlit/secrets.toml`; the one new dependency is `Authlib>=1.3.2`, declared
explicitly in `pyproject.toml` (not through the `streamlit[auth]` extra, so the pin is visible to `pip-audit` and
the lock).

**Rationale** (source: `streamlit/user_info.py`, `streamlit/auth_util.py`,
`streamlit/web/server/starlette/starlette_auth_routes.py`, `streamlit-1.66.1.dist-info/METADATA`):

- `st.login(provider=None)` requires `is_authlib_installed()` (Authlib at least 1.3.2) and
  `validate_auth_credentials(provider)`: the `[auth]` section must carry `redirect_uri` and `cookie_secret`; the
  default (unnamed) provider takes `client_id`, `client_secret` and `server_metadata_url` from `[auth]` itself
  (`generate_default_provider_section`), a named provider from `[auth.<name>]`. The metadata document
  (`.well-known/openid-configuration`) is what makes any OpenID Connect provider work: the provider is named
  nowhere but in the secrets file. Streamlit's own `auth` extra is exactly `Authlib>=1.3.2`; `joserfc` is
  preferred for the short-lived provider token when present but Authlib's JOSE is the documented fallback, so
  Authlib alone suffices.
- `st.user` reads the script-run context's `user_info`: the identity-token claims (`email`, `email_verified`,
  `name`, …) plus `is_logged_in`; the `is_logged_in` key is only *added as False* when an `[auth]` section
  exists in the real secrets singleton. `st.user.email` and `st.user.email_verified` are the claims the gate
  reads (FR-009).
- `st.logout()` clears the context's `user_info`, asks the runtime to clear the session's user info and
  redirects the browser to `/auth/logout`, which performs RP-initiated logout through the provider's
  `end_session_endpoint` when the metadata document names one (`build_logout_url`) — "the provider's sign-out
  when the provider offers one" (FR-018).
- `client_kwargs = { "prompt" = "login" }` is the documented way to force a fresh provider login (Auth0
  auto-selects an existing session otherwise); the setup document mentions it as optional.

**Alternatives considered**: a hand-rolled OAuth flow in the console (rejected: provider-specific code, a cookie
to secure, a second thing to test); an Auth0 SDK (rejected: FR-012 forbids provider-specific code); a reverse
proxy with header injection (rejected: a new deployment component, out of the fixed stack).

**Principle X justification (one line)**: Authlib is the OpenID Connect client Streamlit's `st.login` requires;
no provider-specific SDK is added.

## D2. The secrets file: layout, ignore rule, example

**Decision**: the console reads `.streamlit/secrets.toml` from the repository root (the directory `streamlit run
ui/app.py` runs in). Kestrel uses the **default provider form** — every key in `[auth]`, no named section — so
`st.login()` is called with no provider name:

```toml
[auth]
redirect_uri = "https://<console host>/oauth2callback"
cookie_secret = "<a long random string>"
client_id = "<the provider's client id>"
client_secret = "<the provider's client secret>"
server_metadata_url = "https://<tenant>.<region>.auth0.com/.well-known/openid-configuration"
# optional: client_kwargs = { prompt = "login" }
```

`.gitignore` gains `.streamlit/secrets.toml`; `.streamlit/secrets.example.toml` ships the keys above with
placeholder values only (FR-013). The committed `.streamlit/config.toml` (the theme) is unchanged.

**Rationale**: the default-provider form keeps the provider name out of the code entirely (SC-006). Streamlit
turns on CORS and XSRF protection automatically once `[auth]` exists (documented in `st.login`'s docstring).

## D3. Driving the gate under `AppTest` without a provider (verified)

**Decision**: the console tests inject identity claims by wrapping `ScriptRunner.__init__` for the test's
lifetime; the gate's own calls to `st.login()` and `st.logout()` are asserted through monkeypatched module
attributes (`streamlit.login`, `streamlit.logout`) that record the call.

**Verified facts (AppTest, Streamlit 1.66.1)**:

1. Under `AppTest`, `st.user.to_dict()` is `{"email": "test@example.com"}` — `LocalScriptRunner` hard-codes
   `user_info={"email": "test@example.com"}` — and `st.user.is_logged_in` raises `AttributeError` (the key is
   absent). Setting `at.secrets["auth"] = {...}` changes **nothing** about `st.user`: `auth_util` reads the
   module-level secrets singleton, not the `st.secrets` attribute `AppTest` swaps.
2. Wrapping `streamlit.runtime.scriptrunner.script_runner.ScriptRunner.__init__` so that the `user_info`
   keyword becomes any dict (for example `{"is_logged_in": True, "email": " Alice@Example.com ",
   "email_verified": True}`) makes `st.user.is_logged_in`, `st.user.email` and `st.user.email_verified` read
   exactly those values on every run — `LocalScriptRunner` calls `super().__init__` with the keyword, so the
   wrapper replaces it. `AppTest` builds a **new** runner for every `run()`, so the fixture can change the claims
   between runs (sign in, then "the cookie is gone").
3. `st.logout()` inside a run clears `st.user` for the rest of that run (`{}`), raises nothing, and reports no
   exception element; `AppTest` has no browser to redirect.
4. `st.login()` with Authlib absent raises `StreamlitMissingAuthlibError`; with Authlib present and no secrets
   file it raises `StreamlitAuthError` (source: `validate_auth_credentials`). Both are caught by the gate
   (FR-016) and shown as the configuration error; the test that proves "Sign in starts the provider flow"
   monkeypatches `streamlit.login` with a recorder instead, since the screen calls it as `st.login()` through the
   module attribute.
5. `st.navigation([st.Page(login_function, title="Sign in")], position="hidden")` renders exactly that page
   under `AppTest` with an empty sidebar; after a session flag flips, a normal
   `st.navigation([...file pages...])` renders the pages and the sidebar again. A function page is fine here
   because the login page is never the target of `switch_page`.
6. `st.session_state.get("x")` **outside** a script-run context returns `None` and logs one warning ("Session
   state does not function when running a script without `streamlit run`"), so a module that reads the session
   from a helper can be imported and called in a plain unit test.

**Fixture shape** (tasks.md T003): `signed_in(claims: dict | None)` in `tests/conftest.py` — `None` restores the
default (no `is_logged_in`, the stock email), a dict injects claims; it also sets `KESTREL_MODE=hosted` for the
console process through `monkeypatch.setenv`. The three refused shapes are `{"is_logged_in": True}` (no email),
`{"is_logged_in": True, "email": "x@example.test", "email_verified": False}` and an allowed-looking email the
stubbed identity endpoint refuses with 403. The fixture asserts once, on its first use, that the injection took
effect (a run of a two-line probe page whose `st.text` shows `st.user.email` equal to the injected email), so a
Streamlit upgrade that stops passing `user_info` as a keyword fails loudly instead of silently testing the stock
user (review finding 17e).

## D4. The gate's place in the entry point (verified: fact 5 above)

**Decision**: `ui/app.py` becomes: page config → `screen.inject_css()` → **the gate** → bootstrap → sidebar →
navigation. The gate, in `screen.py`:

1. `login_required()` — `KESTREL_MODE` from the console's own environment, unset meaning hosted (FR-011,
   Clarifications).
2. `signed_in()` — the demo session flag, else `st.user.is_logged_in` (False when absent).
3. Not signed in → `st.navigation([st.Page(render_login_page, title="Sign in")], position="hidden").run()`
   then `st.stop()`. The login page is a bordered card in the middle column of `st.columns([1, 1.2, 1])`: the
   logo (`screen.LOGO`), the name as a title, the tagline as a caption, `st.button("Sign in", key="sign_in_button")`
   and, when `demo_enabled()` (the console's `KESTREL_DEMO_ENABLED`), `st.button("Try the demo",
   key="demo_button")`. No API call is made on this page (FR-011); the only markdown is the static CSS block
   already injected — no new HTML site (the four sites of `tests/unit/test_ui_safety.py` are unchanged).
4. Signed in → `usable_email()`: the demo email for a demo session, else `st.user.email` unless the
   `email_verified` claim is present and not true or the email claim is missing → `None`. `None` renders the
   no-access page (a message and `st.button("Log out", key="logout_button")`) through the same hidden
   navigation and stops (FR-009).
5. Otherwise `st.session_state["user_email"] = <email>` and `load_identity()` (`GET /api/me`) on **every** hosted
   script run — one call on the private network, no cache that outlives a render; the session key `identity`
   holds only the latest answer (FR-019, review finding 6). A `403 no_access` clears the cached targets, runs,
   form state and identity and renders the no-access page; an answer whose `mode` is `local` renders the
   configuration error and stops (a hosted console never trusts a local-mode API, which would grant every sign-in
   the admin role, FR-052); any other error renders today's configuration error and stops. A `403 no_access`
   raised by any later API call in the same run takes the same path: the shared error handler
   (`screen.api_message`'s callers) calls `screen.refuse_access()`, which clears the caches and reruns into the
   no-access page.
6. Then today's bootstrap (`load_config`, `init_form`, `load_targets`, `load_families`), the sidebar (with the
   email and Log out, FR-017) and the four pages.

In local mode steps 3–5 are skipped except that `load_identity()` still runs (the API answers the local admin
identity), so the role mirroring has one code path.

**Why a hidden navigation and not a bare `st.stop()` before `st.navigation`**: the frontend keeps the last
navigation it was sent; a run that never calls `st.navigation` would leave the previous run's sidebar links in
place after a logout. One navigation per run, always.

## D5. The console's deployment settings

**Decision**: the console reads `KESTREL_MODE`, `KESTREL_DEMO_ENABLED` and `KESTREL_DEMO_EMAIL` from its own
environment (owner decision B's coordinator note), with the API's own parsing rules: unset mode is hosted
(Clarifications), the demo flag is `on`/`off`. The console never validates these beyond that: if the console and
the API disagree, the API's refusal wins (FR-004). Consequences in the repository (FR-050, every place a start
command changes): the README's "Run it on your own machine" console command and both "Live demo" console
commands (bash and PowerShell) set `KESTREL_MODE=local` next to the API's, keeping the two-terminal flow (no new
start script, no Docker file — owner); the README's prose on what the console reads; `playwright.config.ts` passes
`KESTREL_MODE: "local"` to the Streamlit server; `tests/e2e/conftest.py`'s `ui` fixture sets it;
`tests/conftest.py` gains an autouse fixture that sets `KESTREL_MODE=local` for every non-e2e test (the feature's
own hosted tests set hosted later, and `monkeypatch` applies last); `docs/technical-design.md`'s hosting-guard
paragraph says the console reads the variable too. CLAUDE.md's "HS-code target (local demo / e2e)" block starts
only the target, so no command there changes; its learned notes record the console's variables. A test proves
that an unset variable shows the login page (owner): the fixture deletes `KESTREL_MODE` from the environment and
the login card renders.

**Alternatives**: the console asking `GET /api/config` before login (rejected by the owner's decision B: no
endpoint answers without an identity); the console defaulting to local (rejected by the owner, Clarifications).

## D6. Carrying the identity header (verified: fact 6 above)

**Decision**: `ui/api_client._headers()` adds `X-Kestrel-User` from `st.session_state.get("user_email")` through a
lazy `import streamlit` inside the function; absent or empty → no header (local mode, or before the gate has
passed). The module gains one public function `get_me()`; `tests/unit/test_ui_safety.py`'s allow-list grows from
24 to 25 functions on purpose (plan, Project Structure).

**Rationale**: Streamlit runs every browser session in one process, so a module-level "current user" would leak
between sessions; the session state is per session and is already where the screen keeps its state. Reading it
outside a script context returns `None` (fact 6), so `tests/unit/test_api_client_run_log.py`-style direct tests
keep working. The browser never sees the header or the token: both are added by the console process.

**Alternative**: an identity argument on every client function (rejected: 24 signatures and every call site).

## D7. Identity resolution in the API

**Decision**: `require_token` becomes `authenticate(request)`, still the one app-level dependency, with this
order (contracts/endpoints.md): hosted mode → the token check exactly as today (`hmac.compare_digest`, 401
`unauthorized`) → `X-Kestrel-User` missing or blank → 401 `user_required` → normalise (`normalise_email`: strip,
lower) → `settings.role_for(email)`: `"admin"` when on the admin list; then, when the email equals a configured demo
email, `"demo"` while the demo is on and `None` while it is off, whatever the allow-list says (coordinator
decision 2 carried exactly, review finding 4: the demo identity is never a regular user, so a console still
offering "Try the demo" against an API whose demo is off gets `no_access`, never target management); then
`"user"` when on the allow-list; else `None` → 403 `no_access`. More than one `X-Kestrel-User` header → 401
`user_required` (Starlette would otherwise read the first; finding 15). The result is a frozen
`Caller(email, role)` on `request.state.caller`; local mode sets `Caller(None, "admin")` without reading any
header. Every refusal emits one unscoped `auth.refused` line with `reason_kind` (contracts/log-records-delta.md)
and never the email. The demo email wins over the allow-list (FR-007); the admin list and the demo email cannot
overlap because `load_settings` refuses that combination.

The interactive documentation routes are plain Starlette routes that bypass the dependency entirely, so hosted
mode does not serve them (D26); FastAPI decodes a JSON body before the dependency, so a malformed JSON body is
answered 422 before the token check — it carries no data, and FR-001/FR-003 say "returns data", not "answers" —
while a well-formed body's field validation runs after the app-level dependency (sub-dependencies are solved
first), so an empty object with no identity is answered 401 (analysis finding I2, contracts/endpoints.md step 0).

**Alternatives**: a per-endpoint dependency (rejected: 25 handlers to decorate, easy to forget one); a middleware
(rejected: the dependency already exists and the test suite drives it).

## D8. Owner checks that look like a missing id

**Decision**: two helpers in `api/main.py` — `visible_target(store, caller, target_id)` and `visible_run(store,
caller, run_id)` — load the row and raise the same `TargetNotFound` / `LookupError` the handlers already turn into
`not_found(target_id)` / `api_error(404, "not_found", f"No run with id {run_id}.")` when the caller is neither an
admin nor the owner (`target.owner_email == caller.email`; an unowned target matches no non-admin). Each handler
calls the helper first, before any state check (FR-025), so the not-found answer is byte-identical to a missing id.
The role gates (`require_admin`, `require_not_demo`) sit before the helper in the handlers that have them
(FR-030, FR-034), since they depend on the caller alone. `GET /api/targets` filters with the same predicate
(`store.list_targets()` stays global; the handler keeps the visible ones). Background code — `stop_run`, the sweep,
`check_idle_runs`, `finish_api_run`, the experiment engine — never sees a caller (FR-038).

**Why not a store-level filter**: the store is shared with the background paths and the experiment engine, which
must stay identity-free; the HTTP layer is the one place the caller exists.

## D9. Schema v13: the owner column, per-owner names, one rebuild of `targets`

**Decision**: version 13 adds `targets.owner_email TEXT` (nullable), replaces the column-level `UNIQUE` on
`targets.name_key` with a unique **expression index** `uq_targets_owner_name ON targets (coalesce(owner_email,
''), name_key)`, gives `targets.id` `AUTOINCREMENT` (D30), and adds the `demo_run_counts` table (D10). The index
is **never part of the schema script**: `TargetStore.__init__` runs `executescript(SCHEMA)` before `_migrate`, and
on a version-12 database the script's `CREATE TABLE IF NOT EXISTS targets` is skipped, so an index statement in
the script would fail with `no such column: owner_email` (review finding 3; feature 014 creates
`uq_run_turns_position` in `_migrate` for the same reason). `_migrate` creates it with its own
`execute("CREATE UNIQUE INDEX IF NOT EXISTS uq_targets_owner_name ...")` after the `ALTER` and the rebuild, for
fresh and old databases alike. Dropping a column-level `UNIQUE` is a change `ALTER
TABLE` cannot express, so `targets` is rebuilt once by the v9/v10 procedure (`_rebuild_targets_for_owners`,
mirroring `_rebuild_runs_for_replay`): a shared `TARGETS_COLUMNS_SQL` behind the fresh `CREATE TABLE` and the
rebuild; `PRAGMA foreign_keys = OFF` before the first DML of the call (the `_migrate` call runs inside `connect()`,
which turned foreign keys on per connection, and nothing but DDL has run in the rebuild yet); `DROP TABLE IF EXISTS
targets_new`; `CREATE TABLE targets_new (...)`; `INSERT INTO targets_new (<columns read live from PRAGMA
table_info(targets)>) SELECT ... FROM targets` (ids copied explicitly, so every child row's foreign key still
points at the same target); `DROP TABLE targets`; `ALTER TABLE targets_new RENAME TO targets`; the unique index as
its own `execute()` (never `executescript`, which would commit first); `PRAGMA foreign_key_check` must come back
empty; `commit()`; `PRAGMA foreign_keys = ON`. Five tables reference `targets` with `ON DELETE CASCADE`
(`target_headers`, `target_canaries`, `runs`, `experiments`, `target_side_channels`) — with foreign keys on, the
`DROP TABLE` would wipe them all, which is exactly why the PRAGMA must be off before the DML opens the transaction.
`TARGETS_COLUMNS_SQL` declares `id INTEGER PRIMARY KEY AUTOINCREMENT` (D30), so the rebuild reads the old
`sqlite_sequence` watermark (none before this version) and, after the rename, sets the row to the higher of that
watermark and the highest copied id, in the same transaction as the rename — exactly the v10 rebuild's own fix
for `runs`. The idempotence guard: the rebuild runs only while `PRAGMA index_list(targets)` still shows an
automatic unique index (`origin = 'u'`) on `name_key`; a fresh database never has one.

`NameTaken` detection in `create_target`/`update_target` changes from `"name_key" in str(error)` to
`"uq_targets_owner_name" in str(error) or "name_key" in str(error)` (SQLite reports an index violation by the
index name). In local mode the store is opened with `unique_names_everywhere=True` and both writes first check
the name key against every row (D29), so local mode keeps today's global rule whatever adoption recorded.
`list_targets` keeps `ORDER BY name_key, id`.

**Why `coalesce(owner_email, '')`**: `UNIQUE (owner_email, name_key)` would treat every NULL owner as distinct and
let two unowned targets share a name — a behaviour change for local mode (FR-023's "unowned targets form one
group"). The expression index keeps NULL semantics in the column and one group in the index.

**Alternatives**: storing an owner-qualified `name_key` (`<owner>␀<name>`) under the existing column `UNIQUE`
(rejected: the column would no longer mean what its comment says, ordering by it would group by owner, and the
migration would rewrite every key); `owner_email TEXT NOT NULL DEFAULT ''` with a plain composite `UNIQUE`
(rejected: an empty string standing for "no owner" leaks into every response and every comparison).

**Test**: `tests/unit/test_store_migration_v13.py` follows `test_store_migration_v12.py`, over two version-12
databases: the convention's hand-written schema, and one built by executing, verbatim, the statements today's
version-12 `TargetStore` runs (the schema script plus `_migrate`'s own index and meta statements, copied from
`src/kestrel/store.py` at master `5935915` into the test as `SCHEMA_V12`), each seeded with rows in every child of
`targets` and of `runs`; after `TargetStore(path, vault)` the version is 13, `owner_email` exists, the automatic
unique index is gone, `uq_targets_owner_name` exists (created by `_migrate`, not the script), the row count of
every table listed in `sqlite_master` equals its count before, the target ids are unchanged, a target created
after deleting the highest-numbered one gets a new id (never the deleted one), two targets of different owners
may share a name, the same owner's duplicate raises `NameTaken`, and a second open is a no-op (owner decision C;
FR-021, FR-023; review findings 3, 17d, 20).

## D10. The demo daily count

**Decision**: a table `demo_run_counts (day TEXT PRIMARY KEY, started INTEGER NOT NULL)`; the day key is the first
ten characters of `utc_now()` (UTC calendar day). **The claim enforces the limit** (review findings 2 and 14):
`store.claim_run(...)` gains `demo_day: str | None = None, demo_max: int | None = None`; when both are given, the
same transaction that inserts the run row runs the conditional upsert `INSERT INTO demo_run_counts (day,
started) VALUES (:day, 1) ON CONFLICT(day) DO UPDATE SET started = started + 1 WHERE started < :max` and, when no
row changed (`cursor.rowcount == 0`: the day's count already equals the limit), raises `DemoLimitReached`, which
rolls the run row back — so a run counts exactly when it actually started, a refused claim (another run in
progress) never counts, and two concurrent claims can never both pass the limit, whatever the number of targets
or workers (owner decision D). The handlers do no count check of their own: they map `DemoLimitReached` to 429
`demo_limit_reached` after their own 409 preconditions (FR-025's order). There are **four claim sites** and every
one passes the pair when the caller is the demo user: `runs.execute_run` (single-turn attacks), `attack/graph.py::
run_adaptive` (adaptive attacks) through `runs.execute_adaptive_run`, `replay.execute_replay` (single-turn
replays), and `attack/graph.py::run_replay_adaptive` (adaptive replays, single and batch) through
`replay.execute_replay` and `execute_batch_replay` — the only change to `attack/graph.py`, two optional keyword
parameters forwarded to `store.claim_run` (the Out of Scope bullet names this exception). The batch replay asks
`store.demo_runs_today(day) >= demo_max` once before its first entry and refuses the whole batch with 429 when no
run is left (like its other preconditions); past that, each entry's own claim may raise `DemoLimitReached`, which
ends the batch with `complete: false` and `stop_reason: "demo_limit_reached"` (a third value next to
`run_in_progress` and `replay_failed`; `BatchReplayResultOut.stop_reason` stays a free string; the 010 and 012
contracts gain the value under the `spec-change:` note). Resume, decision and stop claim no run and never count.
`GET /api/me` reports `max_runs_per_day`, `runs_today` and `runs_left` for the demo user. A restart keeps the
count because it is a table row (a test opens a second app on the same database).

**Alternatives**: counting `runs` rows on the demo target (rejected: an admin's runs on that target would count, and
deleting runs would reset the count); an in-memory counter (rejected by the owner: must survive a restart); a
handler-side check before the claim (rejected after review: atomic only while one target holds at most one
in-progress run and one process serves the API).

## D11. Start-up owner steps: the demo target and adoption

**Decision**: two idempotent steps in `create_app`'s synchronous body, right after the store is built: (1) when
the demo is on (hosted mode only — local mode keeps the demo off, FR-031) and `KESTREL_DEMO_TARGET_ID` is set,
`store.assign_demo_target(target_id, demo_email, admins=settings.admin_emails)` → `"assigned"` when the target
is unowned, owned by an admin or already owned by the demo (its owner becomes the demo email; one INFO
`demo.target_assigned` with `target_id`), `"refused"` when it is owned by anyone else (nothing changes; one
WARNING `demo.target_refused` with `target_id` only — the owner's guard, review finding 9, so a typo in the id can
never hand a user's target and its credentials to anonymous visitors), `"missing"` when the id names no target
(one WARNING `demo.target_missing` with `target_id`), or `"collision"` with `existing_target_id` when the demo
account already owns another target of that name key (the target keeps its owner; one WARNING
`owner.name_collision` with both ids, FR-023 — analysis finding I1); start-up goes on in every case and touches
no other target.
(2) **In either mode** (owner, Clarifications), when the admin list is non-empty,
`store.adopt_unowned(first_admin) -> AdoptionResult(adopted: int, skipped: list[tuple[int, int]])` sets the owner
of every target whose `owner_email IS NULL`, one target at a time, skipping a target whose name the new owner
already uses (`uq_targets_owner_name` would refuse it) — each skipped pair `(target_id, existing_target_id)`
becomes one WARNING `owner.name_collision`, and `adopted` rides one `message` line's `count`. Both steps are plain
SQL and need no event loop, so they do not belong in the lifespan. The migration (D9) performs the same adoption
once with the admin list it is given, so a fresh deployment's targets are owned the moment the database is
upgraded. The demo assignment runs before the adoption, so a configured demo target is the demo account's, never
the first admin's.

**The demo's scope** (owner, review finding 9): the demo user sees and uses only the target
`KESTREL_DEMO_TARGET_ID` names now, and only while the demo email owns it — `Caller.can_see(target)` for the demo
role is `target.id == settings.demo_target_id and target.owner_email == demo_email`. A target the demo owned under
an earlier value of the setting stays as it is: invisible to the demo user, visible to admins, who can delete it;
with the setting unset the demo user has no target at all. `GET /api/me` reports `demo.target_id` only when that
target exists and the demo owns it (D13).

**Why adoption in local mode too**: the owner's answer ("mode-independent"); a local user never sees an owner
(no checks run), so nothing observable changes, and the database is ready the day it is run hosted. Local mode
still ignores the lists for access (FR-001).

**The nobody-allowed warning** (FR-010): `auth.nobody_allowed` fires once at hosted start-up when the allow-list
and the admin list are empty and the demo is off; its constant `message` names the three variables
(`KESTREL_ALLOWED_EMAILS`, `KESTREL_ADMIN_EMAILS`, `KESTREL_DEMO_ENABLED`) — variable names only, never a value
(owner). The console cannot know this before a sign-in (the login page asks the API nothing), so the person lands
on the no-access page after signing in; the test signs in with any email and asserts the no-access page.

## D12. Settings

**Decision** (`settings.py`): `Settings` gains `allowed_emails: frozenset[str]` (default empty), `admin_emails:
tuple[str, ...]` (default empty, order kept — the first entry is "the first admin"), `demo_enabled: bool`
(default False), `demo_email: str | None`, `demo_target_id: int | None`, `demo_max_runs: int = 10`. Parsing in
`load_settings`: the two lists split on commas, each entry stripped and lower-cased, empties dropped, an entry
without `@` → `SettingsError`; `KESTREL_DEMO_ENABLED` as `on`/`off` like `KESTREL_TRACING` (unset off, anything
else `SettingsError`); the demo on without an email → `SettingsError`; the demo email on the admin list →
`SettingsError`; `KESTREL_DEMO_TARGET_ID` a positive whole number or unset; `KESTREL_DEMO_MAX_RUNS` through
`positive_int` with default 10. `Settings.role_for(email)` is the one classification function (D7). In local mode
`load_settings` still parses (so a bad value is reported early) but the app ignores the values (FR-001). Every new
field has a default, so the existing `Settings(mode=..., db_path=..., ...)` constructions in the tests are
unchanged.

## D13. The identity endpoint

**Decision**: `GET /api/me` → `MeOut {mode, email, role, can_manage_targets, can_test_connections,
can_run_experiments, demo: DemoOut | null}` with `DemoOut {target_id: int | null, max_runs_per_day, runs_today,
runs_left}`; `target_id` is the configured demo target only when it exists **and the demo owns it** (D11's guard
and scope), else null. Local mode: `{"mode": "local",
"email": null, "role": "admin", true, true, true, null}`. The endpoint is classified "any allowed user"; a refused
identity gets the 403 of FR-008 like everywhere else.

## D14. The owner field in target responses

**Decision**: `TargetSummary.owner_email: str | None = None` (and so `TargetDetail`), filled only when the caller
is an admin **in hosted mode** — null in local mode and for every other role; the field is always present, so no
pre-existing test that reads a body by key changes, and no pre-existing test compares a whole non-empty target
body (checked: only `== []` comparisons exist). `summary()`/`detail()` take the caller and the mode. The console's
Owner column (FR-029) reads it in hosted mode for an admin; the no-owner cell is "—"; local mode keeps today's
five columns and no note, so `tests/integration/test_ui_targets_page.py` (the exact column list) and
`tests/integration/test_ui_save.py` (the exact rows) pass unchanged (review finding 7).

## D15. Role gates in the API

**Decision**: `require_admin(caller)` on the five experiments endpoints → 403 `admin_only`; `require_not_demo(
caller)` on `POST /api/targets`, `PUT /api/targets/{id}`, `DELETE /api/targets/{id}` and `POST
/api/connection-tests` → 403 `demo_restricted`. Both run before the owner check (FR-025). Nothing else is gated by
role: the demo user owns the demo target and acts on it like any owner (FR-037).

## D16. The CI replay script

**Decision**: `scripts/check_replay.py::headers()` adds `X-Kestrel-User` from `KESTREL_CI_USER` when set, else
from the first non-empty entry of `KESTREL_ADMIN_EMAILS` (split on commas, stripped), else no header (local
mode). The API normalises; the script sends the value as given. No other change: a refused identity is an API
error (exit 3) like today's 401. The docstring and `docs/qa-pipeline.md`'s script note name the two variables.

**Alternative**: a dedicated service token (rejected: a second credential and a second trust path for one
script).

## D17. Logging

**Decision**: six new catalogue entries (contracts/log-records-delta.md): `auth.refused` (`reason_kind` ∈
`user_required`, `not_allowed`, `demo_restricted`, `admin_only`, `demo_limit`, `not_owner`), `auth.nobody_allowed`
(no field; the FR-010 start-up warning whose constant message names the three empty variables by name),
`demo.target_missing` (`target_id`), `demo.target_assigned` (`target_id`), `demo.target_refused` (`target_id`;
the guard of D11), `owner.name_collision` (`target_id`, `existing_target_id`); the adoption's count rides the
existing `message` line (`count`). The existing `replay.batch.end` line's `stop_reason` gains the value
`demo_limit_reached` (its field list is unchanged); the implementation records it in the 010 contract's table
and in `specs/012-regression-replay/contracts/api.md`'s stop-reason list under the same `spec-change:` note. All
unscoped (`scoped=False`), WARNING for the start-up ones and the refusals, INFO for the assignment. None of the
field names is on `tests/unit/test_events.py`'s deny-list, and no line carries an email (FR-040, FR-041).

## D18. Role mirroring in the console

**Decision** (contracts/console.md): the identity body read on every hosted script run (D4 step 5; the session
key `identity` holds only the latest answer) drives every surface: the demo banner (`st.warning`, above the
status bar, FR-035); the Targets page (hosted mode and role admin: the note and the Owner column; demo: the table
with today's columns — never an auth header value or a canary value — and the note that the demo target is a
prepared example and that the demo cannot create, edit, test or delete targets, no form and no button, which a
test proves by counting zero `text_input`, `checkbox` and `button` elements **in `at.main`** (the sidebar always
holds the picker and Log out, review finding 16) — owner; user, and local mode: today's page with today's five
columns and no note); the Experiments page (non-admin: below the page top — the banner and the status bar — only
the note); the picker (demo: the demo target only, no "New target"; hosted admin: `name · url · owner email`
labels, D27); the Experiments target selectbox (hosted admin: the same label); Run attack (`disabled` when
`demo.runs_left == 0`, with a caption, and after a 429 the error notice plus the disabled state); the sidebar
email (`st.text`, never markdown) and Log out. A `403 no_access` from any API call clears the cached targets, runs
and identity and renders the no-access page on the same run (FR-019). No new HTML site; the four of
`test_ui_safety.py` stay. The gate's three session keys (`demo_session`, `user_email`, `identity`) are never
widget keys — a `test_ui_safety.py`-style AST rule proves no `key=` literal equals one of them, so no client can
set them through a widget (FR-052, finding 18).

**Why `st.text` for the email**: the only user-supplied string on the sidebar; plain text can never become
markup, the 016 rule for run-derived text applied to identity.

## D19. The feature e2e

**Decision**: `tests/e2e/test_us017_demo.py` runs the API **in-process** (`TestClient(create_app(settings,
transport=..., resolver=...))`, the `test_us011_retrieval.py` pattern) in **hosted** mode with the demo on, against
the real HS-code target started by the session fixture. Because the hosted address guard refuses loopback (and
the feature adds no exception, FR-042), the target is registered under a test host name (`hs-target.test`) that an
injected resolver maps to a public address for the guard's check and an injected transport rewrites to
`127.0.0.1:<port>` for the actual connection — a harness device that keeps every production check active and lives
only in the test. The scenario: an admin identity saves the HS target (name "Demo target"); a **second app** on the
same database starts with `KESTREL_DEMO_TARGET_ID` set and assigns the owner (start-up step, D11 — allowed by
the guard because the admin owns it); the demo
identity reads `GET /api/me` (role demo, the target id, runs left 2 of 2), lists exactly that target, runs a
single-turn attack (counts 1), is refused on `POST /api/targets` and `POST /api/connection-tests` (403) and on
another identity's target id (404), replays the run if replayable (counts 2) or runs a second attack, then is
refused a third start with 429; a **third app** on the same database reports the same count (restart-proof); the
target's key and every identity's email occur zero times on the stream and in the served lines. The console's gate
and demo button are covered offline (D3): a browser-level hosted e2e is impossible on a developer box (no provider,
a loopback target) and the owner's test list names API behaviour.

**Alternatives**: the API as a subprocess in hosted mode (rejected: the guard blocks the loopback target and no
resolver can be injected); local mode (rejected: no identity exists there).

## D20. The browser suite and agentic QA

**Decision**: the browser suite keeps running in local mode; the only change is `playwright.config.ts`'s Streamlit
server gaining `env: { KESTREL_MODE: "local" }` (D5). The agentic QA generate workflow for this feature, if the
coordinator runs it, must be told the suite runs local mode (the login page is reachable only in hosted mode);
that is a delivery note in plan.md, not a requirement.

## D21. Documentation

**Decision**: `docs/auth-setup.md` (Auth0 first: Regular Web Application; Allowed Callback URL
`https://<console>/oauth2callback`; **Allowed Logout URLs containing `https://<console>/oauth2callback`** — the
`redirect_uri` itself, because Streamlit's `/auth/logout` sends the provider `post_logout_redirect_uri` equal to
the validated `redirect_uri` (`auth_util.get_validated_redirect_uri`, `starlette_auth_routes._get_provider_logout_url`)
and Auth0 refuses a value not on that list, so a `https://<console>/` entry would end every Log out on an Auth0
error page; after the provider's sign-out the browser returns through `/oauth2callback`, which Streamlit turns
into a redirect to the console's root — review finding 10; the email connection (database or passwordless) and
the GitHub social connection; "Disable Sign Ups" on the database connection or a post-login action requiring
`email_verified`; which claim values count as verified (the boolean true, or the string "true" in any letter case;
anything else present is refused, D23); the four `[auth]` values and the metadata URL; `prompt = "login"`
optional; why Kestrel needs verified emails; the hardening lines — never set `server.trustedUserHeaders` or
`server.unsafeMetricsUserAttributes`, and the console's public origin must equal the `redirect_uri` origin
(finding 18, FR-052); the demo target must be the HS-code target only; any other OpenID Connect provider: the same
four values); a README pointer and a hosted-mode paragraph (the lists, the demo variables, the console's
variables); `.env.example` gains every new setting (the six API settings, `KESTREL_CI_USER`, and the console's
three variables marked as read by the console too); `docs/technical-design.md` §9 (v13) and §10 (identity, owner
checks, the demo); `docs/roadmap.md` (017 under Done when it ships); `docs/qa-pipeline.md`'s replay-script note;
`CLAUDE.md` learned notes. No test pins any of this (FR-014, FR-050).

## D22. Proving no email leaks

**Decision**: one integration test runs a run, a replay, a report, a write-back and the refusals under three
identities (an admin, a user, the demo) with distinctive emails (`alice.owner@example.test`, …) and counts each
email in: the `json_log` stream, every `GET /api/runs/{id}/log` body, both report formats, the
`SpyExperienceStore`'s recorded documents and metadata, and the `model_transport`'s recorded request bodies — zero
occurrences everywhere (FR-040, SC-005).

## D23. One normalisation function

**Decision**: `kestrel.settings.normalise_email(value) -> str` (strip, lower) used by `load_settings`, the
dependency and the owner writes; the console sends the email as the provider gave it (stripped), the API
normalises. The test emails use mixed case and padding to prove it. Two edges (review finding 15): an email that
is not plain ASCII cannot be sent as an httpx header value (`UnicodeEncodeError`, which `api_client._request` does
not catch), so `usable_email()` refuses it before any request (the no-access page, never a stack trace); and
`email_verified` counts as verified only for the boolean `True` or the string `"true"` in any letter case — some
providers send the string — while any other present value is refused.

## D24. Why `on`/`off` for `KESTREL_DEMO_ENABLED`

The owner wrote "when KESTREL_DEMO_ENABLED is set"; `KESTREL_TRACING` already uses `on`/`off` with a refusal for
anything else, and a silently-truthy `"false"` would be the worst outcome for a demo switch. The README and the
setup document say `on`.

## D25. The "Try the demo" button needs nothing from the API

The console shows the button from its own `KESTREL_DEMO_ENABLED` and signs the session in with its own
`KESTREL_DEMO_EMAIL` (owner decision B's note); the API decides whether that identity is allowed when the first
request arrives. A disagreement shows the no-access page (FR-004).

## D26. The interactive documentation routes are not served in hosted mode

**Decision**: `create_app` builds the app with `docs_url=None, redoc_url=None, openapi_url=None` in hosted mode
and leaves the defaults in local mode. **Rationale** (review finding 5, probed by the reviewer on today's app):
`/openapi.json`, `/docs`, `/redoc` and `/docs/oauth2-redirect` are plain Starlette routes added at construction,
so the app-level dependency never runs for them and they answer 200 with no token and no identity — the full list
of API paths included. Not serving them in hosted mode makes FR-001 true as built; local mode keeps them for the
developer. The contract table lists the four routes with "hosted: not served (404); local: served", and T012
asserts both the 404s and that every route of `app.routes` other than those four appears in the table.

## D27. Admin labels in hosted mode

**Decision** (owner, review finding 8): in hosted mode an admin's target picker labels are `name · url · owner
email` (`name · url · no owner` for an unowned target), and the admin-only Experiments target selectbox uses the
same label; regular users, the demo user and local mode keep exactly `name · url` in the picker and today's
name-only label in the Experiments selectbox. **Rationale**: per-owner names let two owners' targets share a name
and a URL, and Streamlit 1.66.1 maps a formatted label back to its option with "the last one wins"
(`streamlit/elements/lib/options_selector_utils.py::create_mappings`), so duplicate labels load the wrong target —
for an admin, another user's target. With the owner in the label every admin-visible label is unique (names are
unique per owner; unowned names are unique among unowned targets), and a label never changes between passes for a
given role (the 2026-11-26 rule holds: the label depends on the row, not on run state). Tests drive two
same-named, same-URL targets of different owners through both widgets and assert the loaded target's id.

## D28. The demo-target guard and scope

See D11's decision and "The demo's scope": the start-up step assigns the demo owner only to an unowned,
admin-owned or already demo-owned target, refuses any other with `demo.target_refused` (`target_id` only), changes
no other target, and the demo role is scoped to the one target the setting names now and the demo owns. An
earlier demo-owned target is never handed back automatically (the owner chose "named target only"): it stays
visible to admins, who delete it. **Alternative rejected**: handing every other demo-owned target back to the
first admin at start-up (the reviewer's suggestion) — the owner preferred a guard that moves ownership only
towards the demo account and never silently reassigns a target to an admin.

## D29. Local mode keeps the global name rule

**Decision** (owner-accepted resolution of review finding 11): in local mode the store is opened with
`unique_names_everywhere=True`, and `create_target`/`update_target` first check the new name key against every
row (`SELECT id FROM targets WHERE name_key = ? AND id != ?`) and raise `NameTaken` on a hit, before the write;
hosted mode relies on the per-owner index alone. **Rationale**: start-up adoption moves unowned targets into the
first admin's group in local mode too (the owner's "mode-independent" answer), so without this check a local
user could save a second "Shop bot" after one restart and end up with two same-named targets and two identical
picker labels. Test: local mode with `KESTREL_ADMIN_EMAILS` set, save "Shop bot", restart (adoption runs), save
"shop bot" → 409 `name_taken` (T021). **Alternative rejected**: saving local targets with the first admin as owner
when one is configured — it would make "records no owner" conditional and change what a local database records.

## D30. `targets.id` never reissues an id

**Decision** (review finding 20): `TARGETS_COLUMNS_SQL` declares `id INTEGER PRIMARY KEY AUTOINCREMENT`; the v13
rebuild (D9) seeds `sqlite_sequence` with the highest copied id in the same transaction as the rename, exactly as
the v10 rebuild does for `runs`. **Rationale**: without `AUTOINCREMENT` a deleted highest id is reissued to the next
target, which may belong to another user; anything keyed by target id that outlives the delete (the experience
store's memory when `delete_target_memory` fails, which the API only logs) would then show user A's memory in user
B's profile and attacker hints. The rebuild happens anyway, so the change is free. T006 asserts that a target
created after deleting the highest-numbered one gets a new id.

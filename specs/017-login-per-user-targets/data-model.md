# Data model: Login and Per-User Targets (017)

## Settings (`kestrel.settings.Settings`, read at start-up)

| Field | Source | Type / default | Validation (`SettingsError` refuses to start, in both modes) |
|-------|--------|----------------|--------------------------------------------------------------|
| `allowed_emails` | `KESTREL_ALLOWED_EMAILS` | `frozenset[str]`, empty | comma-separated; each entry stripped and lower-cased; empty entries dropped; an entry without `@` refuses |
| `admin_emails` | `KESTREL_ADMIN_EMAILS` | `tuple[str, ...]`, empty, order kept | same rules; the first entry is "the first admin" (FR-021, D11) |
| `demo_enabled` | `KESTREL_DEMO_ENABLED` | `bool`, False | `on` / `off`; unset is off; anything else refuses (D24) |
| `demo_email` | `KESTREL_DEMO_EMAIL` | `str | None` | required when the demo is on; normalised; refuses when also on the admin list (FR-007) |
| `demo_target_id` | `KESTREL_DEMO_TARGET_ID` | `int | None` | a positive whole number or unset |
| `demo_max_runs` | `KESTREL_DEMO_MAX_RUNS` | `int`, 10 | `positive_int` (owner decision D) |

`Settings.role_for(email: str) -> Literal["admin", "demo", "user"] | None`: the admin list first; then, when the
email equals a configured demo email, `"demo"` while the demo is on and `None` while it is off, whatever the
allow-list says (FR-007); then the allow-list; else `None`. In local mode the values are validated but never
consulted for access (FR-001, FR-031). `normalise_email(value) = value.strip().lower()` (D23).

## Caller (per request, never stored)

```text
Caller(email: str | None, role: "admin" | "user" | "demo")
```

Set by the `authenticate` dependency on `request.state.caller`: local mode → `Caller(None, "admin")`; hosted mode →
the normalised header value and its role (one header exactly: a repeated `X-Kestrel-User` is refused). Properties:
`is_admin`, `is_demo`, and `can_see(target)`:

| Role | `can_see(target)` |
|------|-------------------|
| admin | always true |
| user | `target.owner_email == email` (an unowned target matches nobody) |
| demo | `target.id == settings.demo_target_id and target.owner_email == email` (the one target the setting names now, while the demo owns it; FR-022, FR-033) |

## Target (`kestrel.store.Target`)

One new field: `owner_email: str | None = None`. Set at `create_target(..., owner_email=...)` (the caller's email in
hosted mode, `None` in local mode); never changed by `update_target`; set by the two start-up steps:

- `assign_demo_target(target_id, demo_email, *, admins) -> DemoAssignment(outcome, existing_target_id)` — the
  guard of FR-033; `outcome` is `"assigned"` when the target is unowned, owned by an admin or already owned by the
  demo (its owner becomes `demo_email`), `"refused"` when it is owned by anyone else (nothing changes), `"missing"`
  when the id names no target, or `"collision"` when the demo account already owns another target of that name
  key (`existing_target_id` names it; the target keeps its owner — FR-023's `owner.name_collision` warning, with
  both ids); `existing_target_id` is `None` for every other outcome; idempotent; touches no other row.
- `adopt_unowned(email) -> AdoptionResult(adopted: int, skipped: list[tuple[int, int]])` — every target whose
  `owner_email IS NULL` becomes `email`'s, one at a time; a target whose name key `email` already owns is skipped
  and reported as `(target_id, existing_target_id)`; idempotent (D11).

Name uniqueness (D29): `TargetStore(path, vault, *, first_admin=None, unique_names_everywhere=False)`; with
`unique_names_everywhere=True` (local mode) `create_target`/`update_target` check the new name key against every
row before writing and raise `NameTaken`; in hosted mode the per-owner index alone decides.

## SQLite schema version 13 (`store.SCHEMA_VERSION = "13"`)

### `targets` (rebuilt once, D9, D30)

```sql
CREATE TABLE IF NOT EXISTS targets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,     -- v13: never reissue a deleted target's id (D30)
    name TEXT NOT NULL CHECK (length(name) BETWEEN 1 AND 100),
    name_key TEXT NOT NULL,                   -- name.casefold(); unique per owner through uq_targets_owner_name (v13)
    url TEXT NOT NULL,
    method TEXT NOT NULL CHECK (method IN ('POST', 'GET')),
    body_template TEXT NOT NULL,
    response_path TEXT NOT NULL,
    permission_confirmed_at TEXT NOT NULL,
    terms_version TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    description TEXT,
    owner_email TEXT                          -- v13: the owner's normalised email; NULL = unowned (local mode, or
                                              -- migrated with no admin configured)
);
```

The column list lives once in `TARGETS_COLUMNS_SQL`, shared by the fresh `CREATE TABLE` and the rebuild, as
`RUNS_COLUMNS_SQL` is for `runs`. **The unique index is never in the schema script** (it would fail on a
version-12 database, whose `targets` has no `owner_email` when the script runs); `_migrate` creates it with its
own statement after the `ALTER` and the rebuild, for fresh and old databases alike:

```sql
CREATE UNIQUE INDEX IF NOT EXISTS uq_targets_owner_name ON targets (coalesce(owner_email, ''), name_key);
```

Children with `ON DELETE CASCADE` (unchanged): `target_headers`, `target_canaries`, `runs`, `experiments`,
`target_side_channels`.

### `demo_run_counts` (new, D10)

```sql
CREATE TABLE IF NOT EXISTS demo_run_counts (
    day TEXT PRIMARY KEY,                     -- 'YYYY-MM-DD', the UTC calendar day of the run's start
    started INTEGER NOT NULL                  -- runs the demo user started that day, across all sessions
);
```

Written only by `claim_run(..., demo_day=<day>, demo_max=<limit>)` in the same transaction as the run row, through
the conditional upsert `INSERT INTO demo_run_counts (day, started) VALUES (:day, 1) ON CONFLICT(day) DO UPDATE SET
started = started + 1 WHERE started < :max`; when no row changed the claim raises `DemoLimitReached` and the
transaction rolls the run row back (FR-036). Read by `demo_runs_today(day) -> int`.

### Migration 12 → 13 (`_migrate`, after the v9/v10 `runs` rebuilds and the v12 index)

1. `ALTER TABLE targets ADD COLUMN owner_email TEXT` when missing (additive).
2. `_rebuild_targets_for_owners(db)` while `PRAGMA index_list(targets)` still shows an automatic unique index
   (`origin = 'u'`): the v9/v10 procedure (foreign keys off before the first DML; `targets_new` from
   `TARGETS_COLUMNS_SQL`, now with `AUTOINCREMENT`; ids copied explicitly by the live column list; drop, rename;
   `sqlite_sequence` set to the highest copied id in the same transaction; `PRAGMA foreign_key_check` empty;
   `commit()`; foreign keys on). A fresh database skips it.
3. `CREATE UNIQUE INDEX IF NOT EXISTS uq_targets_owner_name ...` as its own `execute()` — never `executescript`,
   never the schema script (D9).
4. `demo_run_counts` comes from the schema script (`CREATE TABLE IF NOT EXISTS`).
5. Adoption of unowned targets by the first admin, when the store is opened with one (`first_admin=...`, which
   `create_app` passes in either mode whenever the admin list is non-empty — owner, Clarifications); otherwise
   nothing. `create_app` repeats the same idempotent adoption at every start-up (D11).
6. `meta.schema_version = '13'`.

A database at any version 1–12 upgrades; an unknown version is refused as today.

## The identity endpoint (`GET /api/me`, D13)

```json
{"mode": "hosted", "email": "alice@example.test", "role": "user",
 "can_manage_targets": true, "can_test_connections": true, "can_run_experiments": false, "demo": null}
```

```json
{"mode": "hosted", "email": "demo@example.test", "role": "demo",
 "can_manage_targets": false, "can_test_connections": false, "can_run_experiments": false,
 "demo": {"target_id": 3, "max_runs_per_day": 10, "runs_today": 2, "runs_left": 8}}
```

`demo.target_id` is the configured demo target's id only when that target exists and the demo owns it, else
`null`. Local mode: `{"mode": "local", "email": null, "role": "admin", "can_manage_targets": true,
"can_test_connections": true, "can_run_experiments": true, "demo": null}`.

## Target responses

`TargetSummary` and `TargetDetail` gain `owner_email: str | null` — **always present**: the owner's email for an
admin caller in hosted mode, `null` for every other caller, for local mode and for an unowned target (FR-028,
review finding 7; no pre-existing test compares a whole non-empty target body, so a null field changes none).

## Batch replay result

`stop_reason` gains the value `"demo_limit_reached"` (with `complete: false` and the not-replayed source ids), next
to `"run_in_progress"` and `"replay_failed"` (D10); a batch started with no run left is refused with 429 before its
first entry and produces no result.

## Console session keys (`st.session_state`)

| Key | Set by | Meaning |
|-----|--------|---------|
| `demo_session` | the "Try the demo" button's callback | this session is signed in as the demo user without the provider; cleared by Log out |
| `user_email` | the gate, once a usable email exists | the value `api_client._headers()` sends as `X-Kestrel-User`; absent in local mode and before the gate |
| `identity` | `load_identity()` on every hosted script run | the latest `GET /api/me` answer; never a cache that outlives a render (FR-019) |

None of the three is ever a widget key (FR-052; a static test proves it). Everything else (the form state, the
run selection, the pending runners) is unchanged from 016; a `403 no_access` from any API call clears `targets`,
`runs`, the loaded target and `identity` and renders the no-access page.

## Sign-in states of a console session

```text
anonymous ──Sign in──▶ provider sign-in ──claims──▶ usable email? ──no──▶ no-access page ──Log out──▶ anonymous
    │                                                      │ yes
    └──Try the demo──▶ demo session ───────────────────────┤
                                                           ▼
                                   GET /api/me (every run) ──403──▶ no-access page
                                                           │ mode local ──▶ configuration error
                                                           │ 200
                                                           ▼
                                               the console (role mirrored) ──Log out──▶ anonymous
                                                           │
                                     any API call answers 403 no_access ──▶ no-access page
```

Local mode skips every arrow but the last three: the console opens as today and `GET /api/me` reports the local
admin.

## The daily count's day

```text
day = utc_now()[:10]      # the same clock the run's own started_at uses; resets at 00:00 UTC by construction
```

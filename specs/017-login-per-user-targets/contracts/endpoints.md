# Contract: identity, roles and owner checks on every endpoint

This table is the authority FR-026 names: every route of `src/kestrel/api/main.py`, its class, and what each role
gets. The tests of `tests/integration/test_api_owner_checks.py`, `test_api_identity.py` and `test_api_demo.py`
walk it (T012 also asserts that every route of `app.routes` other than the four documentation routes is in it);
the reviewer reads it.

## The order of checks on every request (FR-003, FR-025)

0. **Request validation first**: FastAPI decodes a JSON body before any dependency runs, so a malformed JSON body
   is answered `422` before the token check; a well-formed body's or a query string's field errors are found
   after the token and identity checks (the app-level dependency is solved before the request's own fields) and
   before any handler code, so before the owner check. Either `422` carries no data and is identical for a missing
   and a foreign id; the malformed-body one is the one answer a request without an identity can receive besides
   the 401 below (a well-formed body with no identity is answered 401, whatever its fields).
1. **Token** (hosted mode only; unchanged): a missing or wrong `X-Kestrel-Token` → `401 unauthorized`, today's
   message. Local mode skips this step and sets the caller to the local admin (no email).
2. **Identity** (hosted mode only): `X-Kestrel-User` missing, blank, or **present more than once** → `401
   user_required`; the value is stripped and lower-cased; an identity that is neither on the admin list, nor the
   demo email while the demo is on, nor on the allow-list → `403 no_access`; the demo email is refused while the
   demo is off even when it is on the allow-list (FR-007). Local mode never reads the header.
3. **Role gate** (where the table says so): `admin_only` → `403 admin_only`; `demo_restricted` → `403
   demo_restricted`.
4. **Owner check** (owner-scoped endpoints): a caller who may not see the target (the run's target for a run id;
   see `Caller.can_see` in data-model.md — an unowned target matches no non-admin, the demo matches only the one
   target the setting names while the demo owns it) → the not-found answer, byte-identical to a missing id.
5. **The endpoint's own preconditions**, unchanged (permission, terms, run-in-progress, batch cap, replayability,
   lease and pause 409s).
6. **The daily limit** (demo user, the run-starting endpoints only): the run claim itself raises
   `DemoLimitReached` when the day's count already equals the limit — the counter and the run row are one
   transaction, so a refused start writes no run row — and the handler maps it to `429 demo_limit_reached`. A
   batch replay checks the count once before its first entry and refuses the whole batch with 429 when no run is
   left; past that, an entry's own claim may hit the limit and end the batch early with `stop_reason:
   "demo_limit_reached"`.
7. The action.

## Error codes and messages

| Status | `code` | `message` | Where |
|--------|--------|-----------|-------|
| 401 | `unauthorized` | unchanged: `This Kestrel runs in hosted mode; send a valid X-Kestrel-Token header, or set KESTREL_MODE=local.` | step 1 |
| 401 | `user_required` | `This Kestrel runs in hosted mode; send the signed-in user's email in exactly one X-Kestrel-User header.` | step 2 |
| 403 | `no_access` | `This account has no access to Kestrel.` | step 2 |
| 403 | `admin_only` | `Experiments are available to admins only.` | step 3 |
| 403 | `demo_restricted` | `The demo account can't change targets or run connection tests.` | step 3 |
| 404 | `not_found` | unchanged: `No target with id {id}.` / `No run with id {id}.` | step 4 — identical to a missing id |
| 429 | `demo_limit_reached` | `The demo account has used its {limit} runs for today; the limit resets at 00:00 UTC.` | step 6 |

All in the existing `{"error": {"code", "field": null, "message"}}` shape. The 404 is produced by the very same
helper as a missing id (`not_found(target_id)`, the run 404), so no byte differs (SC-001).

## Every route

Classes: **any** = any allowed user; **owner** = owner-scoped (step 4); **admin** = admin-only (step 3);
**no-demo** = refused for the demo user (step 3); **docs** = FastAPI's interactive documentation. "Counts" marks
the demo daily count (step 6).

| Route | Class | Regular user | Admin | Demo user | Notes |
|-------|-------|--------------|-------|-----------|-------|
| `GET /api/config` | any | 200 | 200 | 200 | unchanged body; requires an identity in hosted mode like everything else (owner decision B) |
| `GET /api/me` | any | 200, own identity | 200 | 200, with the `demo` block | new (D13) |
| `GET /api/attack-families` | any | 200 | 200 | 200 | |
| `GET /api/attack-prompts` | any | 200 | 200 | 200 | |
| `POST /api/connection-tests` (no `target_id`) | any, no-demo | 200 | 200 | 403 `demo_restricted` | |
| `POST /api/connection-tests` (with `target_id`) | owner, no-demo | 200 own / 404 other | 200 | 403 `demo_restricted` | the role gate precedes the owner check |
| `GET /api/targets` | any (scoped) | own targets only, `owner_email` null | every target, `owner_email` filled | the one target the setting names while the demo owns it, else `[]` | `owner_email` is filled for an admin in hosted mode only |
| `POST /api/targets` | any, no-demo | 201, owner = caller | 201, owner = admin | 403 `demo_restricted` | names unique per owner in hosted mode, everywhere in local mode (FR-023) |
| `GET /api/targets/{id}` | owner | 200 own / 404 other | 200 | 200 own / 404 other | |
| `PUT /api/targets/{id}` | owner, no-demo | 200 own / 404 other; owner kept | 200; owner kept | 403 `demo_restricted` | |
| `DELETE /api/targets/{id}` | owner, no-demo | 204 own / 404 other | 204 | 403 `demo_restricted` | |
| `POST /api/runs` | owner, counts | 201 own / 404 other | 201 | 201 own / 404 other / 429 at the limit | single-turn and adaptive alike; the limit after the 409 preconditions |
| `GET /api/targets/{id}/runs` | owner | own / 404 | 200 | own / 404 | |
| `GET /api/targets/{id}/profile` | owner | own / 404 | 200 | own / 404 | |
| `GET /api/targets/{id}/report` | owner | own / 404 | 200 | own / 404 | |
| `POST /api/targets/{id}/replays` | owner, counts per entry | own / 404 | 200 | own / 404; 429 when no run is left before the first entry; otherwise stops at the limit with `stop_reason: "demo_limit_reached"` | each entry counts when it starts, adaptive sources included |
| `GET /api/runs/{id}` | owner | own / 404 | 200 | own / 404 | |
| `GET /api/runs/{id}/log` | owner | own / 404 | 200 | own / 404 | |
| `POST /api/runs/{id}/replay` | owner, counts | own / 404 | 201 | own / 404 / 429 | single-turn and adaptive sources alike |
| `POST /api/runs/{id}/resume` | owner | own / 404 | 200 | own / 404 | never counts |
| `POST /api/runs/{id}/decision` | owner | own / 404 | 200 | own / 404 | never counts |
| `POST /api/runs/{id}/stop` | owner | own / 404 | 200 | own / 404 | never counts |
| `POST /api/experiments` | admin | 403 `admin_only` | 201 | 403 `admin_only` | |
| `GET /api/experiments` | admin | 403 | 200 | 403 | |
| `GET /api/experiments/{id}/status` | admin | 403 | 200 | 403 | |
| `GET /api/experiments/{id}/result` | admin | 403 | 200 | 403 | |
| `GET /api/experiments/{id}/report` | admin | 403 | 200 | 403 | |
| `GET /openapi.json` | docs | hosted: not served (404) | hosted: not served (404) | hosted: not served (404) | local: served, no token needed, as today (D26) |
| `GET /docs` | docs | hosted: not served (404) | hosted: not served (404) | hosted: not served (404) | local: served |
| `GET /redoc` | docs | hosted: not served (404) | hosted: not served (404) | hosted: not served (404) | local: served |
| `GET /docs/oauth2-redirect` | docs | hosted: not served (404) | hosted: not served (404) | hosted: not served (404) | local: served |
| `GET /callback/{token}` (when mounted, 013 part 2) | — | — | — | — | not present in this build; a listener route would stay outside the token and identity gate by its own design, unchanged by this feature |

"own / 404 other" means: the owner's answer is exactly today's; another user's answer is the not-found answer
(step 4) regardless of the target's state (FR-024, FR-025). Local mode: every row behaves as the Admin column with
`owner_email` null and no demo block, and the four documentation routes are served.

## `GET /api/me`

Request: the token and the identity like any call. Response `200 MeOut`:

| Field | Type | Meaning |
|-------|------|---------|
| `mode` | `"local" \| "hosted"` | the API's mode (a hosted console that receives `local` shows the configuration error, FR-052) |
| `email` | `string \| null` | the caller's normalised email; `null` in local mode |
| `role` | `"admin" \| "user" \| "demo"` | |
| `can_manage_targets` | bool | create, update, delete a target (false for the demo user) |
| `can_test_connections` | bool | false for the demo user |
| `can_run_experiments` | bool | true for admins only |
| `demo` | object \| null | present for the demo user: `target_id` (int when the configured demo target exists and the demo owns it, else null), `max_runs_per_day`, `runs_today`, `runs_left` (never negative) |

## Changed response shapes

- `TargetSummary` / `TargetDetail`: `owner_email: string | null`, always present; a value only for an admin in
  hosted mode (FR-028).
- `BatchReplayResultOut.stop_reason`: may be `"demo_limit_reached"` (FR-036).
- `RunDetail` / `RunSummary`: unchanged.

## The CI replay script (FR-039)

`scripts/check_replay.py` sends `X-Kestrel-User` from `KESTREL_CI_USER`, else the first entry of
`KESTREL_ADMIN_EMAILS`, else nothing; a `401`/`403` is an API error (exit 3) exactly like today's `401`.

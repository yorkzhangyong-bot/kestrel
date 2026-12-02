# Contract: log records added or changed by feature 017

Delta to `specs/010-structured-logging/contracts/log-records.md`; every new entry is added to `events.CATALOGUE` and
to that contract's table. All lines are unscoped (`scoped=False`): no `run_id`. No line carries an email, a URL, a
name or any free text (FR-040, FR-041); the field names below are not on `tests/unit/test_events.py`'s deny-list.

## New events

| Event | Level | Fields | When |
|-------|-------|--------|------|
| `auth.refused` | WARNING | `reason_kind` | a request was refused at the identity, role, owner or limit step; `reason_kind` ∈ `user_required`, `not_allowed`, `demo_restricted`, `admin_only`, `demo_limit`, `not_owner` |
| `auth.nobody_allowed` | WARNING | — (the constant `message`, which names `KESTREL_ALLOWED_EMAILS`, `KESTREL_ADMIN_EMAILS` and `KESTREL_DEMO_ENABLED` by name, never a value) | hosted-mode start-up with an empty allow-list, an empty admin list and the demo off (FR-010) |
| `demo.target_assigned` | INFO | `target_id` | start-up gave the configured demo target to the demo account (FR-033) |
| `demo.target_refused` | WARNING | `target_id` | `KESTREL_DEMO_TARGET_ID` names a target owned by someone other than an admin or the demo; nothing changed (owner, review finding 9) |
| `demo.target_missing` | WARNING | `target_id` | `KESTREL_DEMO_TARGET_ID` names no target; start-up continues (owner decision A) |
| `owner.name_collision` | WARNING | `target_id`, `existing_target_id` | adoption or the demo assignment skipped a target because the new owner already has one of that name (FR-023) |

The adoption's result rides the existing `message` line with `count` ("Adopted unowned targets for the first
admin.", `count` = targets adopted), like the start-up sweep's own lines.

## Changed values

| Event | Field | Change |
|-------|-------|--------|
| `replay.batch.end` | `stop_reason` | gains the value `demo_limit_reached` (a demo batch that hit the limit midway; `complete` is false); the field list is unchanged |

The implementation records the new value in `specs/010-structured-logging/contracts/log-records.md` (the
`replay.batch.end` row) and in `specs/012-regression-replay/contracts/api.md` (the batch result's stop reasons),
both under the implementation pull request's one `spec-change:` note.

The existing token refusal (`401 unauthorized`) gains no line (unchanged). An owner-check refusal logs
`reason_kind: not_owner` for the operator while the HTTP answer stays the not-found answer; the two surfaces are
separate by design.

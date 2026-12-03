# Feature Specification: Login and Per-User Targets

**Feature Branch**: `017-login-per-user-targets`

**Created**: 2026-12-02

**Status**: Draft

**Input**: User description: "Feature 017: login and per-user targets (light version, before deployment). Scope:
one spec PR and one implementation PR. Hosted mode only; local mode keeps working without login, as a single admin
user. 1. Login gate: Streamlit st.login with Auth0 as the OpenID Connect provider (email and GitHub sign-in),
configured in .streamlit/secrets.toml ([auth] section, never committed). Any other OIDC provider must work by
changing only the secrets. Document the Auth0 setup. Adds the Authlib dependency. 2. Allow-list:
KESTREL_ALLOWED_EMAILS (comma-separated, compared in lower case) and KESTREL_ADMIN_EMAILS, both environment
variables. A login not on the list sees a short "no access" message and a Log out button, nothing else. 3. Login
page: centred card on the existing theme, with the existing Kestrel logo, the name, the line "Red-team console for
AI agents", and one Sign in button. Nothing else of the app renders before login. 4. Sidebar after login: the
user's email and a Log out button. 5. Owner on targets: new owner_email column (schema migration); existing targets
get the first admin email. Saving a target records the logged-in email. 6. The UI sends the logged-in email as
X-Kestrel-User with the API token on every call. The API trusts that header only together with a valid token.
7. Owner checks in the API: targets, runs, reports, profile, replay, resume, stop and decisions return only the
user's own data, and 404 "not found" for anything else, so other users' targets are never revealed. 8. Admin: sees
every target, with an Owner column in Saved targets and a note that they see all users' targets. Experiments are
admin-only; other users see a short note. 9. Background jobs (idle auto-stop, restart sweep, CI replay script) skip
the owner check. 10. Deployment note in the spec: the API has no public address and is reachable only from the UI
over the private network. 11. Tests: user B cannot list, open, change, delete, replay, resume, stop or report on
user A's target or runs; a login not on the list gets nothing; local mode is unchanged. 12. Demo login: a second
button "Try the demo" on the login page, shown only when KESTREL_DEMO_ENABLED is set. It signs in without Auth0 as
the fixed user KESTREL_DEMO_EMAIL and opens on the prepared demo target (the HS code target). The demo user owns
only that target and: cannot create, edit or delete targets, so nobody can use Kestrel to attack other systems;
sees a banner "Demo mode: shared demo account"; is limited to KESTREL_DEMO_MAX_RUNS runs per day across all demo
sessions, after which Run attack is disabled with a short message; cannot open experiments. Tests: the demo user
cannot save a target or open another user's data, and the daily limit blocks further runs. Out of scope: owners on
shared patterns, per-user quotas, experiment ownership."

## Clarifications

### Coordinator decisions (2026-12-02, before clarification)

The coordinator derived twelve decisions from the owner's requirement, the project rules and the code before this
specification was written. They are encoded where they apply and listed here so a reader can tell a decision from
a default the worker chose.

1. **The API is the one authority on identity.** The API process reads the allow-list, the admin list and the demo
   settings, decides whether the email in the identity header is allowed, an admin or the demo user, and enforces
   the owner checks, the demo restrictions and the daily count. The console learns the caller's role and limits
   from the API (one small identity endpoint) and only mirrors them: it hides or disables controls and shows the
   notes. The console process owns only the OpenID Connect sign-in itself, which reads the secrets file. (The
   original last sentence of this decision, "the plan names every endpoint that answers before a sign-in", was
   replaced by the coordinator's note under topic B below: in hosted mode no endpoint answers a request without an
   identity, so there is no pre-login endpoint.)
2. **Who is allowed.** Emails are trimmed and compared in lower case. An admin email is allowed without also being
   listed in the allow-list. The demo email is allowed only while the demo is on. The demo email is never an admin:
   Kestrel refuses to start when the demo email is also an admin email. A sign-in with no email claim is not
   allowed. A sign-in whose `email_verified` claim is present and not true is not allowed (an unverified sign-up
   must never pass as an allowed email); a provider that sends no such claim is accepted, and the provider setup
   document says the provider must verify emails.
3. **Owner checks look exactly like a missing id**: the same status (404), the same error code and the same message
   as an id that does not exist, so no answer tells "exists but not yours" apart from "does not exist". This covers
   every endpoint that takes a target id or a run id, including starting a run on a target, the run log, single and
   batch replay, resume, decision and stop.
4. **Admins pass every owner check** (they see and can act on every target and run). Creating a target records the
   creator's email as its owner; updating a target keeps its owner (an admin editing another user's target does
   not take it over).
5. **Experiments are admin-only** in the console (other users see a short note) and in the API (every experiments
   endpoint refuses a non-admin; experiments are not per-user data, so the refusal is a 403, not a 404). Experiment
   ownership is out of scope.
6. **The demo user cannot run a connection test.** A connection test sends a request to whatever address its body
   names, which is the same "use Kestrel to attack other systems" risk as creating a target. The API refuses it for
   the demo user and the console hides or disables it. The demo user also cannot create, update or delete a target,
   and cannot reach any experiments endpoint.
7. **Local mode is unchanged**: no login page, no identity header, no allow-list, no owner checks, experiments
   available, and the demo is off whatever `KESTREL_DEMO_ENABLED` says. Every existing local-mode test passes
   unchanged, except edits that only follow the schema-version bump, as earlier migrations did. The specification
   defines what owner a target saved in local mode records, and what a target with no owner means in hosted mode.
8. **Emails are personal data.** They never appear in the log stream, the kept run log, reports, the experience
   store (documents or metadata), or anything sent to the attacker or judge models. They live in the database (the
   owner column and whatever the daily count needs) and in API responses to admins (the Owner column) and to the
   user about themselves.
9. **The address guard is unchanged.** Hosted mode keeps refusing local, private and metadata addresses for every
   user, the demo target included. The deployment note says the demo target (the HS-code target) needs an address
   the hosted guard accepts. No exception list in this feature.
10. **Two pull requests only**: the spec-only pull request, then one implementation pull request; the task list is
    one delivery with no part split.
11. **The target picker's option labels stay exactly `name · url`** (a selectbox label must never change between
    passes, the project's 2026-11-26 note). The Owner column lives in the Saved targets list on the Targets page
    only. *Amended after review (owner, 2026-12-02): in hosted mode admins see the owner email in the label —
    `name · url · owner email` — because per-owner names (topic C) let two owners' targets share a name and a
    URL, and Streamlit maps a duplicate label back to the wrong option; regular users, the demo user and local
    mode keep exactly `name · url`; the admin-only Experiments target selectbox uses the same label in hosted
    mode and keeps today's in local mode; a label never changes between passes for a given role (FR-043).*
12. **Secrets.** The secrets file goes into the ignore list; any example file carries placeholders only; the
    provider's client secret, the cookie secret and the API token are never committed, logged or shown. The
    provider setup document (a new page under `docs/` plus a README pointer) covers the application type, the
    callback and logout URLs, the email and GitHub connections, turning off open sign-up or requiring verification,
    and which values go into the auth section. No test pins its wording.

### Owner decisions on topics A to D (2026-12-02)

The owner decided four topics the coordinator had put to them; each "a test proves" item is a binding requirement
with a named test (FR-045).

- **A. The prepared demo target: a setting names it.** The operator registers the HS-code target as an admin, then
  sets `KESTREL_DEMO_TARGET_ID`. At start-up the API makes that one target owned by `KESTREL_DEMO_EMAIL`; no new
  form field; admins still see and manage it. The assignment changes only the target named by the setting and is
  safe to run on every start (idempotent). If the id does not exist, the API logs a warning carrying the id (never
  an email) and starts anyway. The demo target must be the HS-code target only, never a target with real
  credentials, because demo users can run attacks against it (FR-033).
- **B. The CI replay script signs as an admin.** `scripts/check_replay.py` sends `X-Kestrel-User` with an admin
  email, defaulting to the first `KESTREL_ADMIN_EMAILS` entry so the common case needs no extra setting (an
  override setting is optional; the plan decides). Admins pass every owner check. The API stays fail-closed: in
  hosted mode a request without `X-Kestrel-User` is refused, and a test proves it; local mode stays unchanged
  (FR-003, FR-039). **Coordinator note**: no endpoint answers a hosted-mode request that lacks the identity
  header, so there is no pre-login endpoint; the login page asks the API nothing. The console process reads the
  few deployment settings it needs before a sign-in from its own environment — the mode, whether the demo is on,
  and the demo email it signs the demo session in with. After a sign-in the API stays the only authority: if the
  console and the API disagree about a setting, the API's refusal wins (FR-011, FR-032).
- **C. Target names are unique per owner.** Two users may each have a target with the same name; a name is unique
  only among one owner's targets. A test proves that user A and user B can each save a target with the same name,
  that the same user saving a duplicate name still gets the 409, and that the migration keeps existing targets and
  their runs intact (FR-023).
- **D. The demo daily limit counts new runs per UTC day.** Every new run the demo user starts counts: attack runs
  and replays (a batch replay counts each run it starts and stops at the limit). Resume, approve and stop do not
  count. The count resets at 00:00 UTC. `KESTREL_DEMO_MAX_RUNS` defaults to 10 when unset. The counter is shared
  by all demo sessions and survives a restart (stored in the database, not in memory). When the limit is reached,
  the message tells the visitor it resets at 00:00 UTC. A test proves that a restart does not reset the count
  (FR-036).

### Session 2026-12-02

Four clarification questions were sent to the Orca coordinator in one batch (question `msg_10a80cdc5053`); the
owner answered all four the same day, choosing the recommended option each time and adding conditions. Every
"a test proves" item is a binding requirement with a named test (FR-045).

- Q: When should a target with no owner be given the first configured admin email — at every start-up, or only
  once in the version-13 migration? → A: **owner: option A — at every start-up, idempotent and mode-independent**:
  any unowned target gets the first configured admin email whenever one is configured, so the order "configure
  admins, then start" does not matter and a database first used in local mode (every target unowned) is owned by
  its admin the moment an admin is configured; the migration itself does the same once. A name collision with
  that admin's existing target leaves the target unowned and logs a warning with the ids — ids only, never an
  email (coordinator decision 8). Rejected: adoption only in the migration (targets migrated while no admin is
  configured would stay admins-only for good) (FR-020, FR-021).
- Q: When `KESTREL_MODE` is unset in the console's own environment, which mode does the console assume? → A:
  **owner: option A — hosted**, the same default as the API, so a deployment that forgets the variable on the
  console shows the login page instead of skipping it. Owner additions: both README start commands set
  `KESTREL_MODE=local`, in PowerShell and in bash — the console's command too, not only the API's — keeping the
  existing two-terminal flow, with no new start scripts and no Docker files in this feature; a test proves that
  an unset variable shows the login page; the harness plan stands (one autouse fixture sets local mode for the
  existing console tests, `playwright.config.ts` passes `KESTREL_MODE=local` to the Streamlit server, the e2e
  AppTest driver sets it); every place a start command changes is listed in FR-050. Rejected: local by default (a
  forgotten variable in a deployment would skip the login page; the API's refusal would still protect the data,
  but the console would look broken rather than gated) (FR-011, FR-050).
- Q: What does the demo user see on the Targets page? → A: **owner: option A — the saved-targets table (the demo
  target only) and a short note**; the form, Test connection, Save and Delete are not rendered. Owner additions:
  the note says the demo target is a prepared example and that the demo cannot create, edit, test or delete
  targets; the table shows none of the target's credentials or secrets — no auth header value and no canary value
  (today's columns, name, URL, method, permission date and terms version, are fine); a test proves the demo user
  sees no form and no buttons on the Targets page. Rejected: the full form rendered read-only (FR-034).
- Q: Hosted mode with an empty allow-list, an empty admin list and the demo off: what happens? → A: **owner:
  option A — the API starts, refuses every sign-in and logs one start-up warning**, consistent with the hosted
  token rule (fail closed per request, never a crash at start). Owner additions: the warning names which
  variables are empty (variable names only); a person who signs in while both lists are empty and the demo is off
  ends on the "no access" message with its Log out button — right after the sign-in, because the login page asks
  the API nothing and so cannot know the lists before a sign-in (the coordinator told the owner of this reading of
  "the login page should show the no-access message"); a test proves that nobody gets in when both lists are
  empty and the demo is off. Rejected: refusing to start (a demo-only or token-only smoke deployment would be
  impossible to bring up first and configure after) (FR-010).

The owner closed the batch: no further clarification unless the plan uncovers a real gap.

### Review round (2026-12-02, the only round)

The read-only spec review found 2 high, 11 medium and 7 low findings; the coordinator resolved every one, the
owner decided two of them, and each resolution is encoded where it applies (there is no second review round: the
owner verifies the spec at the pull request and the coordinator reruns the reviewer's probes).

- **Owner decision — admin labels** (finding 8): coordinator decision 11 is amended as recorded above; the
  owner's test: two same-named, same-URL targets of different owners get different labels, and selecting one loads
  that exact target, in the picker and in the Experiments selectbox (FR-043, FR-045).
- **Owner decision — the demo target, guarded and named** (finding 9): at start-up the demo owner is given only
  to the target `KESTREL_DEMO_TARGET_ID` names, and only when that target is unowned, owned by an admin or already
  owned by the demo; a target owned by another user is skipped with one warning carrying the target id only;
  start-up changes no other target. The demo user sees and uses only the target the setting names now (the API
  scopes the demo to "owned by the demo email and the id the setting names"); an older demo-owned target stays as
  it is, visible to admins, who can delete it; with the setting unset the demo user has no target; the identity
  endpoint reports the demo target's id only when that target exists and the demo owns it (FR-022, FR-033,
  FR-045).
- **The demo email is never allowed while the demo is off**, whatever the allow-list says, and a provider sign-in
  with that email is treated the same way (finding 4; coordinator decision 2 carried exactly) (FR-007).
- **The pre-existing tests that change** (finding 1): FR-044 and SC-004 name them — the schema-version pins in
  unit and integration tests, one allow-list name in the console safety test, and four hosted-mode tests that
  gain an allowed identity and keep every assertion; `GET /api/config` without an identity stays `401`.
- **No endpoint returns data without an identity** (finding 5): the interactive documentation routes are not
  served in hosted mode; a malformed body may be answered with a validation error first, which carries no data
  (FR-001, FR-003).
- **One identity rule for the console** (finding 6): in hosted mode the identity endpoint is read on every script
  run and a no-access refusal from any API call drops the cached targets, runs and identity and renders the
  no-access page (FR-019).
- **Owner data for admins in hosted mode only** (finding 7): the Owner column, the admin note and the owner field
  in API responses exist only for an admin in hosted mode; local mode keeps today's columns and bodies (FR-028,
  FR-029).
- **Local mode keeps today's global name rule** (finding 11): in local mode the API checks a new or renamed name
  against every target before writing, whatever owners adoption has recorded; hosted mode is per owner (FR-020,
  FR-023).
- **The run claim enforces the demo limit** (findings 2, 14): the counter is raised in the same transaction as
  the run row and only while below the limit, on every claim path — single-turn and adaptive runs, single-turn
  and adaptive replays, batch entries — and a batch started with no run left is refused before its first entry
  (FR-036).
- **Start-up adoption is tested through the application** in both modes (finding 12), the demo's provider
  logout URL is the console's `redirect_uri` (finding 10), the secrets-file test checks git, never the disk
  (finding 13), request edges are fixed (finding 15: validation before the owner check, a repeated identity
  header, a non-ASCII email, the values of `email_verified`), the console's gate state never lives in a widget
  key and a hosted console refuses a local-mode API (finding 18, FR-052), `targets.id` never reissues an id
  (finding 20, FR-021), and the documentation, contract and task-precision items of findings 16, 17 and 19 are
  applied in the plan and the tasks.
- **Worker decision, listed for the owner** (finding 19): `KESTREL_DEMO_ENABLED=on` enables the demo, `off` or
  unset disables it, and any other value refuses start-up — the `KESTREL_TRACING` convention — where the owner's
  requirement said "when `KESTREL_DEMO_ENABLED` is set" (FR-031).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Sign in to the console (Priority: P1)

A user opens the hosted console and sees only a login page: the Kestrel logo, the name, the line "Red-team console
for AI agents" and a Sign in button on a centred card in the existing theme. They sign in with their email or
GitHub account through the configured OpenID Connect provider. If their email is on the allow-list (or they are an
admin), the console opens as it does today, with their email and a Log out button in the sidebar. If it is not,
they see a short "no access" message and a Log out button, and nothing else.

**Why this priority**: Without the gate, the hosted console is open to anyone who finds it. Every other story
assumes a known, allowed user.

**Independent Test**: Drive the console in hosted mode with a simulated sign-in (no provider contacted, no API
contacted before the sign-in): before a sign-in only the login card renders; with an allowed email the sidebar
shows the email and Log out and the pages render; with an email that is not allowed, with no email, or with an
unverified email, only the no-access message and Log out render; Log out returns to the login page.

**Acceptance Scenarios**:

1. **Given** the console runs in hosted mode and nobody is signed in, **When** the page loads, **Then** exactly the
   login card renders — the logo, the name, the line "Red-team console for AI agents" and one Sign in button (plus
   "Try the demo" only while the demo is on) — with no sidebar, no navigation entries, no status bar, no target
   data and no run data, and the console has made no API request.
2. **Given** the login page, **When** the user clicks Sign in, **Then** the sign-in flow of the provider configured
   in the secrets file starts; no provider name or address is written in the application code, so another OpenID
   Connect provider works by changing the secrets file alone.
3. **Given** a sign-in whose email is on the allow-list, **When** the console loads, **Then** the sidebar shows that
   email and a Log out button above the target picker, and the four pages render as today.
4. **Given** a sign-in whose email is on neither list, **When** the console loads, **Then** it shows a short
   no-access message and a Log out button and nothing else, and no request carrying that identity returns any
   target, run, report or experiment data.
5. **Given** a sign-in with no email claim, or with an `email_verified` claim that is present and not true,
   **When** the console loads, **Then** it behaves exactly as for an email that is not allowed.
6. **Given** a signed-in user, **When** they click Log out, **Then** the session ends, the provider's sign-out runs
   when the provider offers one, and the login page shows again.
7. **Given** the console runs in local mode, **When** the page loads, **Then** no login page, no email and no Log
   out button appear, and the console behaves exactly as today.
8. **Given** an allowed user is signed in with a target loaded, **When** the API restarts with that email removed
   from the list and the console renders next, **Then** it shows the no-access message and Log out, and no target
   or run data is rendered any more.

---

### User Story 2 - Your targets are yours (Priority: P1)

A signed-in user saves a target; it is recorded as theirs. On every page they see only their own targets: the
picker, the status bar, the saved-targets table, the runs, the reports and the profile. Another user cannot list,
open, change, delete, attack, replay, resume, stop, decide on, or read the log, report or profile of that target or
its runs — every such attempt answers exactly as if the target or run did not exist. Two users may each name a
target the same way; a name is unique only among one user's own targets.

**Why this priority**: This is the point of the feature: two users on one hosted Kestrel must never see or touch
each other's targets, and must not even learn that another target exists.

**Independent Test**: Through the API, user A saves a target and runs an attack; user B calls every endpoint that
takes A's target id or run id and gets the not-found answer each time (identical status, code and message to a
missing id); B's target list is empty; B saves a target with A's target's name and succeeds; the console under B
shows no trace of A's target.

**Acceptance Scenarios**:

1. **Given** user A is signed in, **When** A saves a target, **Then** the target's owner is A's email, trimmed and
   in lower case.
2. **Given** targets of A and of B exist, **When** B lists targets, **Then** the list contains exactly B's targets,
   and the picker, the status bar and the saved-targets table show exactly those.
3. **Given** A's target with id N and A's run with id M, **When** B reads, updates or deletes target N, lists its
   runs, reads its profile or report, starts a run or a batch replay on it, runs a connection test naming it, or
   reads, replays, resumes, stops, decides on or reads the log of run M, **Then** every answer is the not-found
   answer — the same status, error code and message the API gives for an id that does not exist — and nothing is
   sent, changed or started.
4. **Given** A's target has a run in progress, or has not confirmed permission, or its terms are outdated, **When**
   B acts on it, **Then** the answer is still the not-found answer, never a message about the target's state.
5. **Given** A updates their own target, **When** the update is saved, **Then** the owner is unchanged.
6. **Given** A has a target named "Shop bot", **When** B saves a target named "Shop bot", **Then** it is saved;
   **When** A saves a second target named "shop bot", **Then** A gets today's "name taken" refusal.
7. **Given** user B is signed in, **When** B opens a page, **Then** every request the console makes carries B's
   identity, and the console never shows a target, run, report, profile or log that the API would refuse B.

---

### User Story 3 - The admin sees everything (Priority: P2)

An admin signs in and sees every user's targets, with an Owner column in Saved targets and a note that they see all
users' targets. They can open, change, delete, attack and replay any target or run. Only admins can use
Experiments; a regular user opening Experiments sees a short note. The CI replay script acts as an admin.

**Why this priority**: Somebody has to support the users, prepare the demo target and run the A/B harness; the
admin role keeps that possible without a second console.

**Independent Test**: With A's and B's targets in the database, an admin lists targets and gets both with their
owners; the admin acts on A's run successfully; the admin's Saved targets table has an Owner column and the note
renders; a regular user calling any experiments endpoint is refused and sees only the note on Experiments; the CI
replay script, sending an admin identity, batch-replays a target it does not own.

**Acceptance Scenarios**:

1. **Given** an admin is signed in in hosted mode, **When** they list targets, **Then** every target is listed,
   each with its owner's email (or no owner), and the picker offers every target with its `name · url · owner
   email` label; **Given** two targets of different owners with the same name and URL, **When** the admin selects
   either in the picker or in the Experiments target selectbox, **Then** the two labels differ and exactly the
   selected target is loaded.
2. **Given** an admin opens Targets, **When** the page renders, **Then** Saved targets carries an Owner column and
   the page shows a note that they see all users' targets; a regular user sees neither.
3. **Given** A's target, **When** an admin updates it, **Then** the owner stays A.
4. **Given** A's run, **When** an admin replays, resumes, stops or decides on it, **Then** the action runs exactly
   as it would for A.
5. **Given** a regular user or the demo user, **When** they call any experiments endpoint or open Experiments,
   **Then** the API refuses and the page shows a short note and nothing else of the page.
6. **Given** an admin, **When** they open Experiments, **Then** the page works as today.
7. **Given** a hosted API and the CI replay script configured with the token and an admin email, **When** the
   script runs against A's target, **Then** the batch replay runs and the script exits with the outcome's code;
   **Given** the script sends no identity, **Then** the API refuses and the script exits with its usage-or-API
   error code.
8. **Given** local mode (the local admin), **When** Targets renders, **Then** Saved targets shows exactly today's
   five columns and no note, and the picker labels are exactly `name · url`.

---

### User Story 4 - Try the demo (Priority: P2)

A visitor clicks "Try the demo" on the login page and is signed in, without the provider, as the fixed demo user.
The console opens on the Attack page with the prepared demo target selected and shows a banner "Demo mode: shared
demo account". The visitor can run attacks against that one target, read the runs, the report and the profile, and
replay findings, but cannot create, edit, delete or test a target, cannot open experiments, and, once the shared
daily run limit is used up, cannot start another run until 00:00 UTC.

**Why this priority**: A public demo is the reason for the hosted deployment; it must be impossible to turn it into
a tool against someone else's system.

**Independent Test**: In hosted mode with the demo on and the demo target named by its setting, the console under
the demo identity opens on the demo target with the banner; every target-changing action and the connection test
are absent from the console and refused by the API; experiments are refused; with the daily limit set to one, the
second run start of the day is refused by the API, the console shows Run attack disabled with a short message, and
the count survives an API restart.

**Acceptance Scenarios**:

1. **Given** the demo is off, **When** the login page renders, **Then** there is no "Try the demo" button and the
   demo email is not an allowed user.
2. **Given** the demo is on, **When** the visitor clicks "Try the demo", **Then** the console is signed in as the
   demo user without contacting the provider, the Attack page opens with the demo target selected, the sidebar
   shows the demo email and Log out, and every page shows the banner "Demo mode: shared demo account".
3. **Given** the demo session, **When** the visitor opens Targets, **Then** no target form, Test connection, Save or
   Delete is offered and the picker offers only the demo target; **When** any request to create, update, delete or
   test a target reaches the API under the demo identity, **Then** it is refused.
4. **Given** the demo session, **When** the visitor opens Experiments or any experiments endpoint is called under
   the demo identity, **Then** the page shows the short note and the API refuses.
5. **Given** another user's target or run, **When** the demo identity asks for it, **Then** the answer is the
   not-found answer.
6. **Given** the daily limit is reached across all demo sessions, **When** the visitor tries to start a run or a
   replay, **Then** the API refuses with a short message that says the limit resets at 00:00 UTC, Run attack is
   disabled with a short message, and a run already in progress is not interrupted.
7. **Given** the demo user has started runs today, **When** the API restarts, **Then** the count is unchanged.
8. **Given** the demo session, **When** the visitor clicks Log out, **Then** the demo session ends and the login
   page shows again.
9. **Given** `KESTREL_DEMO_TARGET_ID` names a target that is unowned, owned by an admin or already owned by the
   demo, **When** the API starts, **Then** that target is owned by the demo email and no other target changes;
   **Given** it names a target owned by another user, **Then** the API logs one warning carrying the id only, the
   target keeps its owner and the demo user has no target; **Given** it names no existing target, **Then** the API
   logs a warning with the id and starts.
10. **Given** the setting is re-pointed from one demo-owned target to another target, **When** the API restarts,
    **Then** the demo user sees and uses exactly the newly named target, the earlier demo-owned target is not
    visible to the demo user but is visible to an admin, who can delete it.
11. **Given** a demo session is open, **When** the API's demo is switched off and the console renders next,
    **Then** the console shows the no-access page and no target or run data.

---

### User Story 5 - Nothing else changes: local mode, background work, privacy, deployment (Priority: P1)

A developer keeps running Kestrel locally exactly as today: no login, no identity header, every target visible,
experiments available, the demo off. In the hosted deployment the idle auto-stop, the start-up sweep and the CI
replay script keep working, and no email reaches a log line, a report, the experience store or a model.

**Why this priority**: The offline suite, the browser suite and the local workflow are the project's safety net; a
feature that breaks them cannot ship.

**Independent Test**: The whole pre-existing offline suite passes with every assertion kept (the only edits are
the ones FR-044 names); the idle auto-stop and the sweep stop and classify runs of every owner with no identity;
the log stream, the kept run log, the report, the experience store and every model request contain zero
occurrences of the test emails.

**Acceptance Scenarios**:

1. **Given** local mode, **When** any existing test or flow runs, **Then** it behaves exactly as before this
   feature; targets saved in local mode record no owner; the console makes no identity header.
2. **Given** hosted mode with a paused run of A's target idle past the window, **When** the idle check ticks,
   **Then** the run is stopped exactly as today, with no identity involved; the start-up sweep behaves the same.
3. **Given** runs, reports, write-backs and model requests under several identities, **When** every log line,
   kept run log, report, experience document, experience metadata entry and model request is inspected, **Then**
   none contains an email.
4. **Given** the repository, **When** it is inspected, **Then** the secrets file is ignored, the example file has
   placeholders only, and no provider-specific identifier appears in the application code.
5. **Given** the existing database at schema version 12 with targets, runs, headers, canaries and experiments,
   **When** this version of Kestrel starts with an admin configured, **Then** the database is at version 13, every
   target has an owner column, existing targets are owned by the first configured admin email, and every row of
   every table survives.

---

### Edge Cases

- **Identity header with spaces or capitals**: `" Alice@Example.COM "` is the user `alice@example.com`; the owner
  recorded on save is the normalised form, and both lists are normalised the same way.
- **An allowed user removed from the list while signed in** (after the API restarts with the new list; the lists
  are read at start-up): the next request is refused; the console reads the identity endpoint on every script
  run, so its next render shows the no-access message and Log out and drops the cached targets and runs. An admin
  removed from the admin list becomes a regular user (if listed) or is refused.
- **The demo switched off while a demo session is open**: the demo email is no longer allowed; the next request is
  refused and the console's next render shows the no-access page.
- **The console and the API disagree about a setting** (the demo on in the console, off in the API; different demo
  emails): the API refuses the demo identity — the demo email is never allowed while the API's demo is off,
  whatever the allow-list says — and the console shows the no-access page, never data.
- **A repeated `X-Kestrel-User` header, or a non-ASCII email**: more than one identity header is refused as
  unauthenticated; the console treats a non-ASCII email as not usable (the no-access page, never a stack trace).
- **The hosted console reaches a local-mode API**: the identity endpoint reports local mode; the console shows the
  configuration error and nothing else (FR-052).
- **Two demo sessions start a run at the same moment**: the second gets today's "a run against this target is
  already in progress" refusal; only runs that actually started count toward the day's limit.
- **The daily limit is reached while a run is in progress**: the run finishes; only new starts are refused.
- **A batch replay by the demo user reaches the limit midway**: the batch stops at the limit, reports itself
  honestly incomplete with a stop reason, and every run it did start counts; a batch started with no run left is
  refused with the limit's refusal before its first entry.
- **The demo target is deleted by an admin**: the demo sign-in still works; the identity endpoint reports no demo
  target; the Attack page shows no target and Run attack is disabled, as for any user with no target; the next
  start-up logs the missing-id warning.
- **`KESTREL_DEMO_TARGET_ID` names another user's target**: refused at start-up with one warning carrying the id
  only; the target keeps its owner and its credentials; the demo user has no target.
- **The demo setting re-pointed or unset**: the demo user sees and uses only the target the setting names now; an
  earlier demo-owned target stays as it is, visible to admins, who can delete it; with the setting unset the demo
  user has no target.
- **An admin's picker with two same-named, same-URL targets of different owners**: the two labels differ by owner
  email, and selecting one loads exactly that target (FR-043).
- **A target with no owner in hosted mode**: visible to and usable by admins only; a regular user gets the
  not-found answer for its id and never sees it in a list.
- **A run of an unowned target**: the same — admins only.
- **An admin deletes another user's target**: allowed; its runs, memory and checkpoints go with it exactly as a
  delete does today.
- **A sign-in that is listed but whose `email_verified` claim is false**: the no-access page.
- **A hosted console with no auth section in the secrets file, or without the sign-in library**: Sign in shows a
  short configuration error on the login card instead of a stack trace; "Try the demo" still works when the demo
  is on.
- **Hosted mode with the token missing or wrong**: refused as today (401) before any identity is read; a valid
  token with no identity header is refused as unauthenticated by every endpoint hosted mode serves (the
  interactive documentation routes are not served at all in hosted mode).
- **Local mode with the allow-list, the admin list or the demo settings set**: every one of them is ignored for
  access (no gate, no owner checks, the demo off); the admin list's first entry still adopts unowned targets at
  start-up (FR-020), which no local user can observe.
- **Nobody allowed (both lists empty, the demo off) in hosted mode**: the API starts with one warning naming the
  empty variables; the login page still renders; every sign-in lands on the no-access page (FR-010).
- **The demo on without a demo email, or the demo email also an admin email**: Kestrel refuses to start with a
  clear settings error.
- **The migration runs when no admin email is configured**: existing targets stay unowned (admins only in hosted
  mode) until a later start-up with an admin configured adopts them (FR-020, FR-021).
- **Adoption or the demo assignment would give the new owner two targets of one name**: that target keeps its
  current owner and a warning carrying the target ids (never an email) is logged.
- **Two targets of different owners with the same name**: allowed in hosted mode (owner decision C); unowned
  targets form one group of their own, and in local mode the API checks a name against every target before
  writing, so local mode keeps today's uniqueness whatever owners adoption recorded (FR-023).
- **The identity cookie expires** (the console's own sign-in cookie, 30 days): the login page shows again; nothing
  stored in Kestrel is affected.
- **A guessed target or run id**: always the not-found answer for a non-owner, so ids cannot be enumerated; the
  list endpoints never include another user's items.
- **The same email signs in through two providers** (email and GitHub): one identity, one set of targets, because
  identity is the normalised email, not the provider account.
- **An admin's Owner column for an unowned target**: shows "—".

## Requirements *(mandatory)*

### Definitions

- **Hosted mode / local mode**: the two values of `KESTREL_MODE` (unset is hosted), exactly as today for the API.
- **Console deployment settings**: the values the console process reads from its own environment before a
  sign-in — the mode (`KESTREL_MODE`), whether the demo is on (`KESTREL_DEMO_ENABLED`) and the demo email
  (`KESTREL_DEMO_EMAIL`) — besides the API address and token it reads today.
- **Sign-in**: the OpenID Connect flow the console runs through the provider configured in the auth section of its
  secrets file; it yields the signed-in user's claims (email, `email_verified`, name, …).
- **Identity**: the signed-in user's email, trimmed and lower-cased. The console sends the signed-in email,
  trimmed, as the provider gave it in the `X-Kestrel-User` header; the API normalises it (trims and lower-cases)
  before any comparison, so the header may carry capitals and the identity never does.
- **Allow-list / admin list**: the normalised entries of `KESTREL_ALLOWED_EMAILS` and `KESTREL_ADMIN_EMAILS`.
- **Allowed user**: an identity on the allow-list, an admin, or the demo user while the demo is on (the demo email
  is never allowed while the demo is off, whatever the allow-list says).
- **Admin**: an identity on the admin list. **Regular user**: an allowed user who is neither an admin nor the demo
  user. **Demo user**: the identity equal to `KESTREL_DEMO_EMAIL` while `KESTREL_DEMO_ENABLED` is on.
- **Role**: `admin`, `user` or `demo` — what the identity endpoint reports; local mode reports `admin` with no
  email.
- **Owner**: the email recorded on a target when it was saved. An **unowned** target has none.
- **Owner check**: a caller may see or act on a target, or on a run of that target, only when the caller is an
  admin or the target's owner equals the caller's identity.
- **The not-found answer**: the exact status (404), error code and message the API gives today for a target id or
  a run id that does not exist.
- **The identity endpoint** (`GET /api/me`): the one endpoint the console reads the caller's role, email,
  permissions and demo limits from.
- **The demo target**: the target named by `KESTREL_DEMO_TARGET_ID` while the demo user owns it (the start-up
  guard of FR-033 gives the demo only an unowned, admin-owned or already demo-owned target).
- **The daily count**: the number of runs the demo user has started during the current UTC day across all
  sessions, kept in the database.
- **The provider setup document**: the new page under `docs/` that explains how to configure the OpenID Connect
  provider (Auth0 first).

### Functional Requirements

**Modes and identity**

- **FR-001**: In hosted mode every API request MUST carry a valid token and the identity of an allowed user; no
  endpoint returns data without an identity — the interactive documentation routes (`/docs`, `/redoc`,
  `/openapi.json`, `/docs/oauth2-redirect`) are not served in hosted mode, and a malformed request body may be
  answered with a validation error before any check, which carries no data. In local mode the API MUST behave
  exactly as today (the documentation routes included) — no login
  page, no identity header, no allow-list, no owner checks, experiments available, the demo off whatever
  `KESTREL_DEMO_ENABLED` says — as a single admin user with no email; the one thing local mode does with the
  lists is the adoption of unowned targets by the first configured admin (FR-020), which changes no behaviour a
  local user can see.
- **FR-002**: In hosted mode the console MUST send the signed-in user's email as `X-Kestrel-User` together with the
  `X-Kestrel-Token` header on every API call; in local mode it MUST NOT send the identity header.
- **FR-003**: The API MUST read the identity header only on a request whose token is valid; a missing or wrong
  token is refused exactly as today (401), before any identity is read. In hosted mode a request with a valid
  token and no identity header, or with more than one identity header, MUST be refused as unauthenticated (401)
  by every endpoint that hosted mode serves (a malformed body's validation error excepted, which carries no
  data); a test walks the contract table and proves it (owner decision B). Local mode is unchanged.
- **FR-004**: The API MUST be the one authority on identity: it decides from its settings and the normalised email
  whether the caller is allowed, an admin or the demo user, and it enforces the owner checks, the demo
  restrictions and the daily count. The console MUST hold no allow-list, admin list or quota of its own and MUST
  only mirror what the identity endpoint reports (hide or disable controls, show the notes); when the console's
  deployment settings and the API disagree, the API's refusal wins.
- **FR-005**: The identity endpoint MUST report the mode, the caller's email, the role, what the caller may do
  (manage targets, run connection tests, run experiments) and, for the demo user, the demo target's id (or none),
  the daily limit, the runs started today and the runs left; in local mode it MUST report the admin role with no
  email. A caller that is not allowed gets the refusal of FR-008 from this endpoint too.

**Who is allowed**

- **FR-006**: `KESTREL_ALLOWED_EMAILS` and `KESTREL_ADMIN_EMAILS` MUST be read at start-up as comma-separated
  lists; each entry is trimmed and lower-cased, empty entries are ignored, and an entry that is not an email
  address (no `@`) MUST refuse to start with a clear settings error.
- **FR-007**: An identity MUST be allowed when it is on the allow-list or on the admin list (an admin need not
  also be on the allow-list), or when it is the demo user while the demo is on. When `KESTREL_DEMO_EMAIL` is set,
  that identity is the demo user while the demo is on and is never allowed while the demo is off, whatever the
  allow-list says; a provider sign-in with that email is treated the same way (coordinator decision 2, carried
  exactly after review). Kestrel MUST refuse to start when the demo email is also on the admin list.
- **FR-008**: A request carrying an identity that is not allowed MUST be refused (403, one error code, a short
  message) by every endpoint, with no target, run, report, profile, log or experiment data in the answer. The
  console MUST then render exactly a short no-access message and a Log out button — no sidebar, no navigation
  entries, no status bar, no page content.
- **FR-009**: The console MUST treat a sign-in with no email claim, with an email that is not plain ASCII (it
  cannot travel in a request header), or whose `email_verified` claim is present and not verified — verified
  means the boolean true or the string "true" in any letter case; any other present value is refused — exactly as
  an identity that is not allowed: it renders the no-access page, never a stack trace, and makes no request
  carrying that identity. A provider that sends no `email_verified` claim is accepted. The provider setup
  document MUST say the provider must verify emails and which claim values count as verified.
- **FR-010**: Hosted mode with an empty allow-list, an empty admin list and the demo off MUST start and refuse
  every sign-in (fail closed, like the hosted token rule), logging one start-up warning that nobody can sign in,
  naming the empty variables by name only; a person who signs in then ends on the no-access page of FR-008 with
  its Log out button, right after the sign-in (the login page asks the API nothing, so the console cannot know the
  lists earlier). A test proves that nobody gets in when both lists are empty and the demo is off (owner,
  Clarifications).

**The login page and the sign-in**

- **FR-011**: In hosted mode, before a sign-in, the console MUST render exactly the login page: a centred card on
  the existing theme carrying the existing Kestrel logo, the name "Kestrel", the line "Red-team console for AI
  agents", one "Sign in" button and, only while the demo is on, one "Try the demo" button. Nothing else of the
  application renders: no sidebar, no navigation entries, no status bar, no page, no target or run data. The login
  page MUST make no API request; the console decides whether to show it from its own deployment settings (the mode
  from `KESTREL_MODE`, the demo from `KESTREL_DEMO_ENABLED`), and an unset `KESTREL_MODE` means hosted for the
  console exactly as it does for the API (owner, Clarifications), so the local test harness, the browser-suite
  configuration, the e2e driver and the README set or name the variable for the console process. A test proves
  that an unset variable shows the login page.
- **FR-012**: Sign in MUST start the sign-in flow of the provider configured in the auth section of the console's
  secrets file. The application MUST contain no provider-specific code, name, address or library — Auth0 is the
  first provider configured, and any other OpenID Connect provider MUST work by changing the secrets file alone.
- **FR-013**: The secrets file MUST be in the repository's ignore list; an example secrets file, if shipped, MUST
  carry placeholders only; the provider's client secret, the cookie secret and the API token MUST never be
  committed, logged, shown on a page or written to a report, the database or the experience store.
- **FR-014**: The provider setup document MUST be a new page under `docs/`, pointed to from the README, covering
  the provider application type, the callback and logout URLs, the email and GitHub connections, turning off open
  sign-up or requiring verification, the requirement that the provider verifies emails, and which values go into
  the auth section. No test pins its wording.
- **FR-015**: The feature MUST add the one library the console's sign-in needs (the OpenID Connect client that
  Streamlit's sign-in requires) with a one-line justification in the plan; no other new dependency.
- **FR-016**: A sign-in that cannot start (no auth section, a missing key, the library absent) MUST show a short
  configuration error on the login card instead of a stack trace; the login page stays usable and "Try the demo"
  keeps working when the demo is on.

**After sign-in**

- **FR-017**: After a sign-in, the sidebar MUST show the signed-in user's email and a Log out button on every page,
  beneath the logo and title and above the target picker; in local mode neither appears.
- **FR-018**: Log out MUST end the session and return to the login page; for a provider sign-in it runs the
  provider's sign-out when the provider offers one; for the demo it ends the demo session only.
- **FR-019**: In hosted mode the console MUST read the identity endpoint on every script run (the session holds
  only the latest answer), so the role, the permissions and the demo counts it mirrors are never older than the
  current render; a refusal from that endpoint, or a no-access refusal from any other API call, MUST drop the
  cached targets, runs and identity and render the no-access page on that same run (review, finding 6: one rule,
  no cache that outlives a removal or a switched-off demo).

**Owners on targets**

- **FR-020**: Every target MUST carry an owner column; saving a new target in hosted mode MUST record the caller's
  identity as its owner; updating a target MUST keep its owner, whoever updates it; a target saved in local mode
  records no owner. In local mode the API MUST check a new or renamed target's name against every target before
  writing (today's global rule, the same refusal), whatever owners adoption has recorded; in hosted mode the
  check is per owner (FR-023). At every start-up, in either mode, every unowned target MUST be adopted by the
  first configured admin email when one is configured — an idempotent step that changes nothing when every target
  has an owner or no admin is configured (owner, Clarifications); a test drives it through the application in
  both modes (review, finding 12).
- **FR-021**: The schema MUST move from version 12 to 13: the owner column on targets, the per-owner name rule of
  FR-023 and the daily count's storage. The migration MUST give every existing target the first configured admin
  email when one is configured at that moment; when none is configured the targets stay unowned until a later
  start-up with an admin configured adopts them (FR-020). Every row of every table MUST survive the migration (a
  test proves it, owner decision C), and a target's id MUST never be reissued once its row is gone (review,
  finding 20). In hosted mode an unowned target is visible to and usable by admins only.
- **FR-022**: The target list a regular user receives MUST contain exactly the targets they own; the demo user's
  list MUST contain exactly the target `KESTREL_DEMO_TARGET_ID` names when that target exists and the demo owns
  it, else nothing (FR-033); the picker, the status bar, the saved-targets table and every page follow that list.
- **FR-023**: In hosted mode a target name MUST be unique only among one owner's targets, compared ignoring case
  as today: two users may each have a target of the same name; the same owner saving a duplicate name gets
  today's "name taken" refusal (409); unowned targets form one group of their own. In local mode the API checks
  the name against every target before writing, so local mode keeps today's global rule whatever adoption has
  recorded (a test proves it: local mode with an admin configured, save "Shop bot", restart, save "shop bot" →
  409). A test proves all three hosted cases (owner decision C). At start-up, an adoption (FR-021) or the demo
  assignment (FR-033) that would give the new owner two targets of one name MUST leave that target's owner
  unchanged and log a warning carrying the target ids, never an email.

**Owner checks in the API**

- **FR-024**: Every endpoint that takes a target id or a run id — read, update and delete a target; list its runs;
  its profile; its report; start a run on it; batch-replay it; a connection test naming it; read, replay, resume,
  stop and decide on a run; a run's log — MUST answer a caller who is neither an admin nor the owner with the
  not-found answer: identical status, error code and message to an id that does not exist, with no other field
  that differs.
- **FR-025**: The owner check MUST run before every other precondition of the endpoint (permission, terms, a run in
  progress, the batch cap, replayability, the lease, the pause state, the daily limit), so a non-owner never
  receives a state message, and nothing is sent, changed, claimed or started for them. The role gates of FR-030
  and FR-034 (admin-only, refused for the demo user) depend on the caller alone and run before the owner check; the
  contract fixes the whole order: token, identity, role gate, owner check, the endpoint's own preconditions, the
  daily limit, the action.
- **FR-026**: Every route MUST be classified in the contract as one of: open to any allowed user (the
  configuration, the attack families and prompts, the scoped target list, a connection test without a target id,
  the identity endpoint), owner-scoped (FR-024), admin-only (every experiments endpoint), refused for the demo
  user (create, update and delete a target, a connection test, and the admin-only ones), or the interactive
  documentation routes (served in local mode only). The contract table is the authority the tests and the
  reviewer use, and a test proves every route of the application is in it.
- **FR-027**: A run MUST belong to its target's owner: every run-id endpoint applies the owner check to the run's
  target, and starting a run on a target the caller cannot see answers the not-found answer.

**Admins**

- **FR-028**: An admin MUST pass every owner check: the target list contains every target, the picker offers every
  target with its `name · url · owner email` label in hosted mode (FR-043), and every owner-scoped endpoint acts
  for the admin exactly as for the owner. The owner's email of a target MUST be returned only to an admin caller
  in hosted mode; every other target response carries the owner field as null (review, finding 7).
- **FR-029**: In hosted mode, for an admin, Saved targets MUST carry an Owner column (the owner's email, or "—"
  for an unowned target) and the Targets page MUST show a note that they see all users' targets; neither appears
  for any other role, nor in local mode, whose Targets page keeps exactly today's columns (a test proves it).
- **FR-030**: Every experiments endpoint MUST refuse a non-admin (403, one error code, a short message); the
  Experiments page MUST show a short note and nothing else of the page for a regular user and for the demo user,
  and work as today for an admin.

**Demo**

- **FR-031**: `KESTREL_DEMO_ENABLED` (`on`/`off`, unset is off; any other value refuses to start),
  `KESTREL_DEMO_EMAIL` (required when the demo is on; refuses to start when missing), `KESTREL_DEMO_TARGET_ID`
  (optional; a whole number naming the demo target) and `KESTREL_DEMO_MAX_RUNS` (a positive whole number, default
  10) MUST be read and validated at start-up in both modes (a bad value refuses to start in local mode too, so a
  typo is caught early); in local mode the values are then ignored for access and the demo is off.
- **FR-032**: "Try the demo" MUST sign the visitor in as the demo user without contacting the provider or the API,
  using the demo email the console reads from its own environment, and open the Attack page with the demo target
  selected (the identity endpoint names it). The demo session sends the demo email as its identity like any other
  sign-in; the API decides whether it is allowed.
- **FR-033**: At every hosted-mode start-up with the demo on, the API MUST give the demo email the ownership of
  the one target `KESTREL_DEMO_TARGET_ID` names, and only when that target is unowned, owned by an admin or
  already owned by the demo; a target owned by another user MUST be left exactly as it is, with one warning
  carrying the target id only; the step changes no other target and is safe to repeat; when the id names no
  target it MUST log a warning carrying the id and start anyway; when the setting is unset nothing happens
  (owner, review round). The demo user MUST see and use only the target the setting names now, and only while the
  demo owns it: an earlier demo-owned target stays as it is, visible to admins, who can delete it; with the
  setting unset the demo user has no target; the identity endpoint reports the demo target's id only when that
  target exists and the demo owns it. The demo target MUST be the HS-code target only — never a target with real
  credentials — because demo users can run attacks against it; the deployment note and the setup document say so.
  Tests prove that re-pointing the setting gives the demo exactly the newly named target, that a user-owned id is
  refused (the target keeps its owner; the warning carries the id only), and that the earlier demo-owned target is
  not visible to the demo user but is visible to an admin.
- **FR-034**: The API MUST refuse the demo user (403, one error code, a short message) on creating, updating and
  deleting a target and on the connection test, and refuse it on every experiments endpoint; the console MUST
  offer the demo user no target form, no Test connection, no Save and no Delete, and a picker with the demo target
  only (no "New target" entry); the demo user's Targets page is the saved-targets table (the demo target only,
  with today's columns — name, URL, method, permission date, terms version — and never an auth header value or a
  canary value) and a short note saying the demo target is a prepared example and that the demo cannot create,
  edit, test or delete targets. A test proves the demo user sees no form and no buttons on the Targets page
  (owner, Clarifications).
- **FR-035**: The console MUST show the banner "Demo mode: shared demo account" on every page for the demo user,
  above the status bar, and on no page for any other role.
- **FR-036**: The API MUST count every new run the demo user starts — single-turn and adaptive attack runs,
  single-turn and adaptive replays; a batch replay counts each run it starts and stops at the limit, reporting
  itself incomplete with a stop reason, and a batch started with no run left is refused with the limit's refusal
  before its first entry — per UTC day across all sessions, stored in the database so a restart does not reset
  it (a test proves it, owner decision D); resume, approve, run to end and stop do not count. The run claim itself
  MUST enforce the limit: the counter is raised in the same transaction as the run row and only while it is below
  `KESTREL_DEMO_MAX_RUNS`, on every path that claims a run, so a start that would exceed the limit writes no run
  row and is refused (429, one error code, a short message saying the limit resets at 00:00 UTC) after the
  endpoint's other preconditions, without interrupting a run in progress (review, findings 2 and 14); the
  identity endpoint reports the limit, the count and the runs left; the console MUST disable Run attack with a
  short message when no runs are left and after a refusal.
- **FR-037**: Everything else the demo user does on the demo target MUST work as for any owner: single-turn and
  adaptive runs, approve, run to end, stop, resume, replay, the runs list, the run log, the report and the profile.

**Background work and the CI script**

- **FR-038**: The idle auto-stop, the start-up sweep, a run's own write-back and the experiment engine MUST keep
  working with no caller identity: the owner check lives at the HTTP layer and never in those paths.
- **FR-039**: The CI replay script MUST send `X-Kestrel-User` with an admin email alongside the token, defaulting
  to the first entry of `KESTREL_ADMIN_EMAILS` so the common case needs no extra setting (an override setting is
  optional; the plan decides); admins pass every owner check, so the script keeps working against a hosted API;
  without an identity the API refuses it like any other caller (owner decision B).

**Privacy of emails**

- **FR-040**: No email MUST appear in the log stream, the kept run log, a report, an experience-store document or
  metadata entry, or anything sent to the attacker or judge models. Emails live only in the database (the owner
  column and the daily count's storage), in the identity endpoint's answer to the user about themselves, and in
  the owner field returned to admins.
- **FR-041**: Log lines MAY carry the role and a refusal kind (a new `auth.refused` line with a `reason_kind`
  field) and the start-up warnings of FR-023 and FR-033 carry target ids; all are added to the events catalogue
  and its contract; no line carries an email.

**Unchanged guards and console hardening**

- **FR-042**: The address guard MUST be unchanged: hosted mode refuses local, private and metadata addresses for
  every role, the demo target included; no exception list.
- **FR-043**: The target picker's option labels MUST be exactly `name · url` for regular users, the demo user and
  local mode, and `name · url · owner email` (`name · url · no owner` for an unowned target) for an admin in
  hosted mode; the admin-only Experiments target selectbox MUST use the same `name · url · owner email` label in
  hosted mode and keep today's label in local mode; a label never changes between passes for a given role
  (coordinator decision 11 as amended by the owner after review). The Owner column and the admin note live on the
  Targets page only. A test proves that two same-named, same-URL targets of different owners get different
  labels and that selecting one loads exactly that target, in the picker and in the Experiments selectbox.
- **FR-052**: The console's gate state — the demo-session flag, the identity email it sends and the latest
  identity answer — MUST live only in session keys that no widget ever uses (a static test proves no widget key
  equals one of them), and in hosted mode an identity answer that reports local mode MUST render the
  configuration error and nothing else, so a hosted console never trusts a local-mode API that would grant every
  sign-in the admin role. The deployment MUST never set Streamlit's `server.trustedUserHeaders` or
  `server.unsafeMetricsUserAttributes` options, and the console's public origin MUST equal the origin of the
  configured `redirect_uri`; the deployment note and the setup document say so (review, finding 18).

**Tests, delivery and documentation**

- **FR-044**: Every pre-existing test MUST pass with every assertion kept, except: the schema-version pins (`12`
  → `13` where a test pins the current version, in unit and integration tests alike); the one name added to the
  console safety test's API-client allow-list; and the four hosted-mode tests named in the tasks —
  `tests/integration/test_api_token.py::test_hosted_mode_accepts_the_right_token`,
  `tests/integration/test_api_base.py::test_config_reports_hosted_mode`,
  `tests/integration/test_api_connection_tests.py::test_hosted_mode_refuses_a_name_that_resolves_to_a_private_address`
  and `tests/integration/test_run_log_api.py::test_hosted_mode_needs_the_token` — which gain an allowed identity
  (an allow-list or admin-list entry in their settings and an `X-Kestrel-User` header) and keep every assertion
  (review, finding 1). The browser suite (local mode) MUST stay green with no assertion removed or weakened.
- **FR-045**: The owner's test list is binding; each item is a named test: user B cannot list, open, change,
  delete, replay (single and batch), resume, stop, decide on, or get the report, profile or log of user A's target
  or runs; a sign-in not on the list gets nothing from any endpoint and the console shows only the no-access
  message and Log out; a hosted request without an identity is refused; local mode is unchanged; user A and user B
  can each save a target of the same name while the same user's duplicate is refused; the migration keeps existing
  targets and their runs intact; the demo user cannot save, update or delete a target, cannot run a connection
  test, cannot open another user's data and cannot open experiments; the daily limit blocks further runs in the
  API and disables Run attack in the console; a restart does not reset the daily count; an unset `KESTREL_MODE`
  shows the console's login page; the demo user sees no form and no buttons on the Targets page; nobody gets in
  when both lists are empty and the demo is off; two same-named, same-URL targets of different owners get
  different labels in the picker and in the Experiments selectbox and selecting one loads that exact target;
  re-pointing `KESTREL_DEMO_TARGET_ID` gives the demo exactly the newly named target, a user-owned id is refused
  with the id-only warning, and the earlier demo-owned target is visible to an admin but not to the demo user; in
  local mode with an admin configured a second "shop bot" saved after a restart is refused; start-up adoption
  runs in both modes with the collision warning carrying both ids and no email; two claims under a limit of one
  make the second fail inside the store (review round).
- **FR-046**: Every new behaviour MUST be covered by a test written before its implementation, each test citing
  this feature; no test contacts the provider; the console tests simulate a signed-in, a refused, an unverified
  and a demo session without a provider; tests find controls by key, role or element type and assert behaviour and
  data, never prose or headings.
- **FR-047**: One end-to-end test against the HS-code target MUST run on the demo path in hosted mode — the API in
  hosted mode with the demo on and the HS-code target registered by an admin and named as the demo target —
  because a real provider cannot take part in a test.
- **FR-048**: The feature MUST ship as one spec-only pull request containing only `specs/017-login-per-user-targets/`
  and then one implementation pull request; the task list is one delivery.
- **FR-049**: No file of this feature — code, tests, fixtures, documentation, commits — MUST contain attack-prompt
  text.
- **FR-050**: The implementation MUST update the project documentation it affects (the README's hosted-mode and
  run instructions, the technical design's data model and security sections, the roadmap, the learned notes), with
  no test asserting on prose. Every start command of the console sets `KESTREL_MODE=local` next to the API's, in
  bash and in PowerShell, keeping the two-terminal flow with no new start script and no Docker file (owner,
  Clarifications); the places that change are: the README's "Run it on your own machine" console command, the
  README's "Live demo" bash and PowerShell console commands and its prose about which variables the console
  reads, `playwright.config.ts`'s Streamlit server environment, the e2e AppTest driver in `tests/e2e/conftest.py`,
  and the technical design's hosting-guard paragraph; CLAUDE.md's "HS-code target (local demo / e2e)" block
  starts only the target and needs no command change, but its learned notes record the console's variables.
- **FR-051**: The implementation pull request MUST end with a green offline suite, a clean linter and source
  coverage at or above the gate.

### Key Entities

- **Identity**: the normalised email of the caller, with its role (admin, user, demo) and permissions; derived at
  request time from the settings, never stored except as a target's owner.
- **Target owner**: the email recorded on a target at save time; null for a target saved in local mode or migrated
  with no admin configured; kept on every update; set at start-up for the demo target when the guard of FR-033
  allows it.
- **Allow-list and admin list**: two sets of normalised emails read from the environment at start-up.
- **Demo settings**: whether the demo is on, the demo email, the demo target's id and the daily limit.
- **Demo session**: a console session signed in as the demo user without the provider; ends on Log out.
- **Daily count**: the number of run starts by the demo user during the current UTC day, across all sessions,
  kept in the database.
- **Not-found answer**: the one answer every owner check returns, identical to a missing id.
- **Endpoint classification**: the contract table naming each route's class (any allowed user, owner-scoped,
  admin-only, refused for the demo user, documentation routes served in local mode only).

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: For every owner-scoped endpoint in the contract table, a caller who is not the owner receives an
  answer identical in status, error code and message to the answer for a nonexistent id — zero endpoints leak the
  existence or state of another user's target or run.
- **SC-002**: A sign-in that is not allowed renders exactly two things — the no-access message and Log out — and
  receives data from zero endpoints; a hosted request with no identity receives data from zero endpoints.
- **SC-003**: Before a sign-in the hosted console renders exactly the login card (one logo, the name, the one-line
  tagline, one or two buttons), makes zero API requests, and shows zero sidebar elements, navigation entries,
  status bars, targets or runs.
- **SC-004**: The whole pre-existing offline suite passes with every assertion kept, except the edits FR-044
  names — the schema-version pins (unit and integration), one allow-list name in the console safety test, and the
  four hosted-mode tests that gain an allowed identity and keep every assertion; the browser suite stays green
  with zero assertions removed.
- **SC-005**: Across the feature's test corpus (runs, reports, write-backs, model requests, refusals under several
  identities), the known test emails occur zero times in the log stream, the kept run log, the reports, the
  experience store's documents and metadata, and the model requests.
- **SC-006**: Switching the OpenID Connect provider requires zero application-code changes: the application
  contains no provider-specific identifier, and the secrets file is the only place a provider is named.
- **SC-007**: Under the demo identity, 100 % of the target-changing actions (create, update, delete, connection
  test) and experiments actions are refused by the API and absent from the console; the demo lists exactly one
  target (the one the setting names) or none; the first run start past the daily limit — single-turn or
  adaptive, attack or replay — is refused while a run already in progress completes; the count after an API
  restart equals the count before it.
- **SC-008**: An admin lists 100 % of the targets with each owner, and every owner-scoped action an admin takes on
  another user's target or run succeeds exactly as the owner's would.
- **SC-009**: A database at schema version 12 opens at version 13 with every target, run and child row intact and
  every pre-existing target owned by the first configured admin.
- **SC-010**: The implementation passes the quality gate: a clean linter, source coverage at or above 85 %, and a
  green offline suite.

## Assumptions

- Streamlit's native OpenID Connect sign-in (`st.login`, `st.user`, `st.logout`, the auth section of the secrets
  file) on the installed version 1.66.1 is the sign-in mechanism; the one library it requires is Authlib 1.3.2 or
  later, which the feature adds as the project's one new dependency, pinned at the release current at lock time
  (never a floor that admits releases with published advisories).
- The console's identity cookie lifetime is Streamlit's default (30 days); Kestrel adds no expiry of its own.
- Every setting of this feature is read at start-up, like every other setting; a change needs a restart.
- The API token stays the trust boundary between the console and the API; only the console process holds it, and
  the browser never sees it or the identity header.
- The console reads `KESTREL_MODE`, `KESTREL_DEMO_ENABLED` and `KESTREL_DEMO_EMAIL` from its own environment, set
  to the same values as the API's; in hosted mode the identity endpoint is read on every console script run (one
  call on the private network) and the session holds only the latest answer (FR-019).
- The owner field of a target is always present in a target response and is null except for an admin caller in
  hosted mode (FR-028).
- The demo target is registered once by an admin and named by `KESTREL_DEMO_TARGET_ID`, as the deployment note
  says; the demo's day is the UTC calendar day.
- The demo banner sits above the status bar on every page; the admin note sits above Saved targets on Targets.
- The browser suite keeps running in local mode, as `playwright.config.ts` starts the API today; the hosted login
  page is covered by the AppTest suite and the feature e2e.
- Hosted mode with the demo on and no auth section configured is a valid demo-only deployment: Sign in shows the
  configuration error of FR-016 and "Try the demo" works.
- A target saved in local mode records no owner until a start-up with an admin configured adopts it (FR-020,
  FR-021); a database moved to hosted mode without an admin configured keeps those targets admins-only.
- The console's unset `KESTREL_MODE` means hosted, like the API's; every existing console test runs under one
  autouse fixture that sets local mode, and the feature's own hosted-mode tests set hosted explicitly.

## Deployment note

The API has no public address. It listens on the private network only and is reachable solely from the console
process, which holds the API token and sends it with every call together with the identity header. The console is
the only public surface, behind the provider sign-in (or the demo button). The provider's callback URL and its
allowed logout URL are both the console's `redirect_uri`, `https://<console host>/oauth2callback`: after the
provider's sign-out the browser comes back through that path and the console redirects to its root, the login
card. The console's public origin must equal the origin of that `redirect_uri`, or the sign-in cookie is not
accepted. Never set Streamlit's `server.trustedUserHeaders` (a request header could then forge the identity) or
`server.unsafeMetricsUserAttributes` (emails would be published on the metrics endpoint) (FR-052). The client
secret, the cookie secret and the API token are set in the environment or a secret store, never in a committed
file. The console process and the API process carry the same
`KESTREL_MODE`, `KESTREL_DEMO_ENABLED` and `KESTREL_DEMO_EMAIL`; the allow-list, the admin list,
`KESTREL_DEMO_TARGET_ID` and `KESTREL_DEMO_MAX_RUNS` are environment variables of the API process. The demo target
is the HS-code target only — never a target with real credentials — registered once by an admin and then named by
`KESTREL_DEMO_TARGET_ID`; it must be reachable from the API at an address the hosted address guard accepts — not
loopback, not a private range, not a metadata address — because the guard has no exception list.

## Out of Scope

- Owners on shared attack patterns (the experience store stays shared).
- Per-user quotas (the daily limit applies to the demo user only).
- Experiment ownership (experiments are admin-only, not per-user data).
- An exception to the address guard for the demo target or anyone else.
- Any change to the attack engine, the judge, the attacker, the evidence checks, the report content or the
  experience store — except passing the demo's day key and limit from the run starters to the run claim, which
  the daily count needs on every claim path (FR-036).
- A second front end, user management pages, invitations, or self-service sign-up inside Kestrel (the provider
  owns accounts; Kestrel owns the two lists).
- New start scripts or Docker files (the two-terminal flow stays; owner, Clarifications).

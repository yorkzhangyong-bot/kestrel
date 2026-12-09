# 0018. Login and per-user targets (017)

- **Date**: 2026-12-02
- **Feature**: 017
- **Status**: Accepted. Moved verbatim from `CLAUDE.md`'s learned notes on 2026-12-09; the record describes the code as it was on its date, so a later record or the code itself wins where they differ.

The API is the sole identity authority: `authenticate` (an
app-level dependency) resolves a hosted request's `X-Kestrel-Token` and `X-Kestrel-User` to a `Caller(email,
role, demo_target_id)`; local mode skips both and is always `Caller(None, "admin")`. `require_admin`/
`require_not_demo` are **FastAPI dependencies** (`Depends(...)` on the route, never a plain in-body call):
per-route `Depends()` params are resolved before the request body is validated against its Pydantic model, so a
refused caller sending a **well-formed body with bad field values** still gets 403/401, never the 422 those
field errors would otherwise produce (proven empirically with scratch probes, not assumed) — **but a
syntactically malformed JSON body is a different case**: FastAPI answers 422 `json_invalid` before any
dependency runs at all, before even the token check, so an unauthenticated caller sending `{not json` gets 422
like anyone else (review finding 5a corrected this entry, which originally overstated the ordering as covering
every malformed body). `visible_target`/`visible_run` raise the **same** exception a
missing id would, so a target or run the caller may not see answers byte-for-byte like a 404 (comparing "B
asking about A's real id" to "B asking about a missing id" needs both ids replaced with one placeholder token
first, since the not-found message legitimately echoes the queried id back). `Settings.role_for(email)` assumes
its input **and** `allowed_emails`/`admin_emails` are already `normalise_email`-d (strip, lower) — a test that
builds a `Settings` directly (never through `load_settings`) must normalise those two fields itself or a
mixed-case identity silently gets `role=None`.
**Schema v13** rebuilds `targets` by the v9/v10 procedure (`AUTOINCREMENT` on `id`, since SQLite cannot `ALTER`
it in): `uq_targets_owner_name` is a **unique expression index** on `(coalesce(owner_email, ''), name_key)` —
no `WHERE` clause, so it is not a partial index (review finding 5b corrected this entry) — created **only
inside `_migrate`**, never the schema script, so a fresh database gets it through the same migration path an
upgraded one does; local mode runs an **application-level check** instead
(`TargetStore._refuse_if_name_taken_everywhere`, `store.py:938`, `unique_names_everywhere=True`) — there is no
separate index for it (review finding 5c corrected this entry: no such index exists). **The demo guard** runs
at every **hosted-mode** start-up, right before adoption (never only at migration time, and never in local
mode, which has no identity concept at all — review finding 5d corrected this entry, which wrongly said
"either mode"; the matching code comment at `api/main.py:247-248` was equally misleading and is now fixed too): `store.assign_demo_target(target_id, demo_email, admins=...)` gives the demo
email ownership only when the named target is unowned, admin-owned, or already demo-owned (never taking over
another user's target) — four possible outcomes (`assigned`/`refused`/`missing`/`collision`), each its own log
line, target ids only, never touching any other target. **The claim-time demo count**: `store.claim_run(...,
demo_day=, demo_max=)` does a conditional `UPSERT` on `demo_run_counts` (`started = started + 1 WHERE started <
?`) inside the **same transaction** as the claimed run row, so `rowcount == 0` → `DemoLimitReached` rolls back
the whole transaction including the run just inserted; this pair threads through all **four** claim sites
(`runs.py::execute_run`/`execute_adaptive_run`, `replay.py::execute_replay`/`execute_batch_replay`,
`attack/graph.py::run_adaptive`/`run_replay_adaptive`) — resume, decision and stop never claim, so they never
count. **Admin labels**: `screen.target_label(target, role, mode)` returns the extended `name · url · owner
email` (`no owner` for an unowned target) only for `role == "admin" and mode == "hosted"`, else the plain `name
· url` every other role (and an admin in **local** mode — same role, different mode) always had; the Experiments
selectbox calls it only for that one case and falls back to its own older, bare-name label otherwise, since
that page's pre-017 default was never `name · url` to begin with — one function cannot give two different
"everyone else" answers to two different widgets, so each widget keeps its own fallback and only the extended
branch is shared. **The documentation routes are off in hosted mode**: `create_app` passes
`docs_url=None, redoc_url=None, openapi_url=None` to `FastAPI(...)` when `settings.mode == "hosted"` (local mode
keeps today's `/docs`), since an interactive API explorer under no auth gate would let anyone probe the schema.
**AppTest identity seam** (research D3): `ScriptRunner.__init__`/`LocalScriptRunner` always pass
`user_info={"email": "test@example.com"}` as a **keyword**, whatever Streamlit's own stock default is —
`tests/conftest.py`'s `signed_in` fixture wraps `ScriptRunner.__init__` to overwrite `kwargs["user_info"]` with
whatever claims a test sets, and asserts the injection actually took effect **once per whole test session** (a
two-line probe page reading `st.user.email` back) so a Streamlit upgrade that stops passing it as a keyword
fails loudly there instead of silently testing the stock user everywhere after. **No API call before a
sign-in**: the login page itself makes zero API calls (a `no_api_calls` fixture monkeypatches every public
`api_client` function to raise if called, proving it); `load_identity()` runs fresh on **every** script run (the
session key `identity` is never read back as a cache across runs — only written), so a later `403 no_access`
(the demo switched off mid-session, a user removed from the allow-list) is caught the very next run, drops the
cached `targets`/`runs`/`loaded_target`/`identity` and reruns to the no-access page. **The console's own three
env vars** (`login_required()`/`demo_enabled()` read them directly, never from settings): `KESTREL_MODE` (unset
means hosted, exactly like the API), `KESTREL_DEMO_ENABLED` (`on` shows "Try the demo"), `KESTREL_DEMO_EMAIL`
(the demo session's own identity) — all three must carry the **same** values as the API's for the role mirroring
to make sense, and the browser suite's `playwright.config.ts` needed `KESTREL_MODE: "local"` added to the
Streamlit server's own `env` block (it already had `local` on the API's) or the suite would hit the login gate
instead of the app. **The `get_me` allow-list**: `tests/unit/test_ui_safety.py`'s pinned `api_client`
function set grew by exactly one, `get_me` (24 → 25). **FR-044's four touched pre-existing tests**
(`test_api_token.py`, `test_api_base.py`, `test_api_connection_tests.py`, `test_run_log_api.py`) each gained one
allowed identity header and kept every existing assertion, **plus one fifth** (review finding 6, missed by the
original count): `test_optional_extra.py`'s `FIXED_STACK` gained `"authlib"`, a necessary consequence of the
one new dependency, already explained in that test's own docstring — if any *other* pre-existing test needs a
change to pass, the new code is wrong, not the test. **The e2e host-mapping harness** (research D19,
`tests/e2e/test_us017_demo.py`): the hosted address guard refuses loopback with no exception, so reaching the
*real*, locally-running HS-code target needs the target registered under a fake, public-looking host name
(`hs-target.test`) an injected `resolver` maps to a real public address (`8.8.8.8`) for the guard's own check,
while a custom `HostMapTransport(httpx.AsyncBaseTransport)` rewrites that same host back to `127.0.0.1:<port>`
(reassigning `request.url` in place, via `copy_with(host=...)`, is enough — no need to rebuild the whole
`Request` or touch the `Host` header, which uvicorn ignores for routing) before delegating to a real
`httpx.AsyncHTTPTransport()` — every production check stays active; the device lives only in the test. Passed
twice live against the real HS-code target and OpenRouter (~25 s each) the day this was written; if a future
run hits a connection-test 502 instead, check CLAUDE.md's OpenRouter-guardrail gotcha before assuming a
regression (confirm by running the untouched `tests/e2e/test_us1_connection.py` and seeing the same failure).

# Contract: the console's gate, sidebar and role mirroring

What `ui/app.py` and `ui/screen.py` render per sign-in state and per role, with the widget keys the tests use. The
console holds no allow-list, no admin list and no quota: every "may" below is read from `GET /api/me` (FR-004).

## What the console reads from its own environment (owner decision B)

| Variable | Read when | Meaning |
|----------|-----------|---------|
| `KESTREL_MODE` | every run | `local` → no gate, no identity header; anything else (unset included) → hosted (owner, Clarifications; a test proves an unset variable shows the login page) |
| `KESTREL_DEMO_ENABLED` | the login page | `on` → the "Try the demo" button is offered |
| `KESTREL_DEMO_EMAIL` | the demo button's callback | the identity a demo session sends |
| `KESTREL_API_URL`, `KESTREL_API_TOKEN` | every call | unchanged |

The login page makes no API request (FR-011).

## The login page (hosted mode, not signed in) — FR-011

Rendered through `st.navigation([st.Page(render_login_page, title="Sign in")], position="hidden")` so no sidebar
navigation exists. The page is one bordered container in the middle of `st.columns([1, 1.2, 1])` holding, in
order: `st.image(LOGO)` (the existing logo), the name "Kestrel" (`st.title`), the line "Red-team console for AI
agents" (`st.caption`), `st.button("Sign in", key="sign_in_button", type="primary")`, and — only when the console's
`KESTREL_DEMO_ENABLED` is `on` — `st.button("Try the demo", key="demo_button")`. A configuration error (FR-016)
renders as one `st.error` beneath the buttons. Nothing else: no sidebar content, no status bar, no page.

| Control | Key | Action |
|---------|-----|--------|
| Sign in | `sign_in_button` | calls `st.login()` with no provider name; `StreamlitAuthError` / `StreamlitMissingAuthlibError` → the configuration error, the page stays |
| Try the demo | `demo_button` | callback: `demo_session = True`, `user_email = KESTREL_DEMO_EMAIL`; the next run passes the gate |

## The usable email — FR-009

After a provider sign-in the gate takes `st.user.email` only when: the claim exists; it is plain ASCII (a
non-ASCII value cannot travel in a request header); and `email_verified` is absent, the boolean `True`, or the
string `"true"` in any letter case — any other present value refuses. Otherwise the no-access page renders and no
request carrying that identity is made; never a stack trace.

## The no-access page — FR-008, FR-009, FR-010, FR-019

Rendered through the same hidden navigation when the sign-in has no usable email, when `GET /api/me` answers
`403 no_access` — including the case where nobody is allowed at all (both lists empty, the demo off; FR-010),
which the console can only learn after the sign-in — and when any later API call answers `403 no_access` (a user
removed from the list after the API restarted, a demo switched off): the cached targets, runs, loaded target and
identity are dropped first, then one short message (`st.warning`) and `st.button("Log out", key="logout_button")`.
Nothing else renders. Log out behaves as in the sidebar.

## The configuration error for a wrong API — FR-052

In hosted mode, an identity answer whose `mode` is `local` renders today's configuration error (`st.error`) and
nothing else: a hosted console never trusts a local-mode API, which would grant every sign-in the admin role.

## The sidebar after sign-in — FR-017, FR-018

Beneath the logo, the title and the tagline, above the target picker: the email as plain text (`st.text`) and
`st.button("Log out", key="logout_button")`. In local mode neither is rendered. Log out: a demo session clears
`demo_session`, `user_email` and `identity` (and the rest of the session state) so the next run shows the login
page; a provider session calls `st.logout()`, which ends the session and runs the provider's sign-out when it
offers one (the provider's allowed logout URL is the console's `redirect_uri`, so the browser comes back to the
login card).

## The identity on every run — FR-019

In hosted mode the gate reads `GET /api/me` on every script run; the session key `identity` holds only the latest
answer and is never consulted across runs as a cache. The run, replay, resume, stop and decision runners need no
extra refresh: the next render reads again.

## Role mirroring — what renders per role

| Surface | Regular user (hosted) | Admin (hosted) | Demo user (hosted) | Local mode |
|---------|-----------------------|----------------|--------------------|------------|
| Demo banner (`st.warning`, above the status bar, every page) | — | — | "Demo mode: shared demo account" (FR-035) | — |
| Target picker options | own targets + "New target"; labels `name · url` | every target + "New target"; labels `name · url · owner email` (`name · url · no owner` for an unowned target) | the demo target only, no "New target"; label `name · url` | today's: `name · url` |
| Experiments target selectbox (`exp_target`) | page not available | labels `name · url · owner email` | page not available | today's label (the name) |
| Targets page | today's form, test card, Saved targets | the same + a note above Saved targets ("You see all users' targets") + an **Owner** column (email, or "—") (FR-029) | the Saved targets table (the demo target only; today's columns — name, URL, method, permission date, terms version — never an auth header value or a canary value) and a note that the demo target is a prepared example and that the demo cannot create, edit, test or delete targets; **no** form, Test connection, Save or Delete — zero text inputs, checkboxes and buttons in `at.main` (FR-034) | today's page: exactly the five columns, no note |
| Attack page | today's | today's | today's, with Run attack disabled and a caption when `demo.runs_left == 0`, and after a 429 (FR-036) | today's |
| Results page | today's | today's | today's | today's |
| Experiments page | below the page top (the banner row and the status bar), only one note ("Experiments are available to admins only.") (FR-030) | today's | below the page top, only the note | today's |

"Today's" means the 016 page unchanged. The run view, its controls (Replay, Resume, Approve, Run to end, Stop)
and the report, profile and log stay as they are for every role; the API refuses what a role may not do and the
console shows the API's message as it shows every error. Labels never change between passes for a given role:
they depend on the row (name, URL, owner), never on run state.

## Keys and captions the tests use

| Element | Key / constant | Rule |
|---------|----------------|------|
| Demo banner | `screen.DEMO_BANNER` = `"Demo mode: shared demo account"` | a contract value (the owner's wording), asserted as the warning's text |
| Admin note | `screen.ADMIN_TARGETS_NOTE` | present for admins in hosted mode only; the test asserts presence by the caption element, not its prose |
| Demo targets note | `screen.DEMO_TARGETS_NOTE` | present for the demo only; same rule |
| Experiments note | `screen.EXPERIMENTS_ADMIN_ONLY_NOTE` | present for non-admins only; same rule |
| Run attack | `run_button` | `disabled` when `demo.runs_left == 0`; a caption `screen.DEMO_LIMIT_CAPTION` beside it |
| Owner column | the Saved targets dataframe's `"Owner"` column | present for admins in hosted mode only; cell = `owner_email` or `"—"` |
| Picker / Experiments labels | `screen.target_label(target, role, mode)` | the one function both widgets format with |
| Login card | `sign_in_button`, `demo_button` | one image, one title, one caption, one or two buttons in `at.main`; `at.sidebar` empty |
| No-access page | `logout_button` | one warning and one button in `at.main`; `at.sidebar` empty |
| Sidebar identity | the `st.text` whose value is the email; `logout_button` | present in hosted mode only |

Element counts in tests are always scoped to `at.main` (the sidebar holds the picker and Log out on every page).

## Session keys

See data-model.md: `demo_session`, `user_email`, `identity`. None of them is ever a widget key: a static rule in
`tests/unit/test_ui_safety.py`'s style walks every `key=` literal under `ui/` and fails on one of the three names
(FR-052).

## The API client

`ui/api_client.py` gains `get_me()`; `_headers()` adds `X-Kestrel-User` from `st.session_state.get("user_email")`
(a lazy `import streamlit`) when set. The allow-list in `tests/unit/test_ui_safety.py` grows by exactly `get_me`
(24 → 25 functions). No new HTML site; `unsafe_allow_html=True` stays at `inject_css`, `status_bar`, `heat_map`
and `badge`.

## Local mode

`login_required()` is false: no gate, no `user_email`, no identity header, no email and no Log out in the
sidebar; `GET /api/me` is still read (the local admin), so the role mirroring has one code path and every page
renders as today — today's five Saved-targets columns, no note, `name · url` picker labels, today's Experiments
label.

"""Everything Kestrel's screen shares (feature 016): the API loaders, the form state, the deferred actions, the
status bar, the sidebar and the four page renderers. The entry point `ui/app.py` builds the navigation; the page
files under `ui/views/` call one renderer each. The screen only renders and calls the API; it never imports kestrel.

Text that comes from a target, an attacker, a judge or the memory (reply_text, detail, attacker messages, judge
notes, log lines, summaries) is shown only with st.text or st.code, never as markdown (contracts/safety.md);
st.success and st.error carry only Kestrel's own wording. HTML is enabled at four sites (contracts/safety.md):
`inject_css` (a static block), `status_bar` and `heat_map` (every value escaped) and `badge` (a contract label only).
"""
from __future__ import annotations

import html
import json
import os
import uuid
from decimal import Decimal
from pathlib import Path

import pandas as pd
import streamlit as st

import api_client

LOGO = Path(__file__).resolve().parents[1] / "docs" / "images" / "kestrel-logo.png"

MODE_CAPTIONS = {
    "local": "Running locally",
    "hosted": "Running hosted: local and private addresses are blocked",
}
METHODS = ["POST", "GET"]
PERMISSION_LABEL = "I own this agent or have written permission to test it"
STORED_PLACEHOLDER = "Stored · leave empty to keep"
UNREADABLE_PLACEHOLDER = "Can't be read with the current key · enter it again"
NEW_TARGET = 0  # the picker's "New target" entry; saved targets have ids from 1
SIDEBAR_FIELDS = {"name", "settings.url", "settings.body_template", "settings.response_path", "permission_confirmed",
                  "terms_version", "save", "delete"}
NO_LIBRARY_CAPTION = "The attack library isn't available, so no attacks can be run."
NO_ATTACKER_CAPTION = "No attacker model is configured, so an adaptive attack can't run."
NO_EXPERIMENT_TARGET_CAPTION = "Save a target first to run an A/B experiment."
NO_TARGET_CAPTION = "Pick a saved target, choose an attack family, and click Run attack."
CONNECTION_PROMPT_CAPTION = "Fill in the form and click Test connection."
NO_SAVED_TARGETS_CAPTION = "No saved targets yet."
TARGET_SAVED_MESSAGE = "Target saved."
TARGET_DELETED_MESSAGE = "Target deleted."
RUNS_NO_TARGET_CAPTION = "Select a saved target to see its runs."
RUNS_NO_RUNS_CAPTION = "No runs yet for this target."
PROFILE_NO_TARGET_CAPTION = "Select a saved target to see its profile."
PROFILE_NO_RUNS_CAPTION = "No runs recorded yet."
REPORT_NO_TARGET_CAPTION = "Select a saved target to generate a report."
REPORT_NO_RUNS_CAPTION = "No runs to report yet — attack this target first."
RETRIEVAL_CAPTION = "Retrieval on/off only affects adaptive mode."
EXPERIMENT_RUNNING_CAPTION = "Running… click Refresh to update."
REPORT_UNAVAILABLE_CAPTION = "Report unavailable."
CLICK_A_ROW_CAPTION = "Click a row to open that run."
NO_EXPERIMENTS_CAPTION = "No experiments yet."
APP_TITLE = "Kestrel"
TAGLINE = "Hunts the weak spots in your AI agent"
PURPOSE_CAPTION = "Optional, one line. No sensitive info — it is stored in plain and shown to the attacker."
AUTH_HEADERS_LABEL = "Auth headers · stored encrypted, never shown in report"
CANARIES_LABEL = "Canary strings · put these in your agent, so a leak is provable"
PRIOR_EXPERIENCE_CAPTION = ("On: the attacker is primed with similar past patterns and this target's memory, as "
                            "hints. Off: a cold run, like before.")
ASK_BEFORE_EACH_TURN_CAPTION = ("On: the run pauses before sending each attacker-written message (from turn 2 on) "
                                "for you to approve, run to the end, or stop.")
NO_REPLY_PLACEHOLDER = "(no reply)"
EMPTY_REPLY_CAPTION = "(empty reply)"
ATTENTION_STATES = ("paused", "resumable", "stoppable")   # the runs whose idle-stop time is set (feature 014)

# --- The gate (feature 017): the login page, the no-access page, and the identity read on every hosted run ------

LOGIN_TAGLINE = "Red-team console for AI agents"
LOGIN_CONFIG_ERROR = ("Sign-in isn't configured. Ask an administrator to set up the [auth] section of "
                     "the console's secrets file (see docs/auth-setup.md).")
NO_ACCESS_MESSAGE = "This account has no access to Kestrel. Contact an administrator."
CONFIG_ERROR_WRONG_MODE = ("Configuration error: the API is running in local mode, but this console is hosted. "
                          "Set KESTREL_MODE=hosted on the API, or KESTREL_MODE=local on this console.")
# The three session keys the gate owns (data-model.md): never a widget key (FR-052, test_ui_safety.py).
_GATE_CACHE_KEYS = ("targets", "runs", "loaded_target", "identity")

# The demo role and the non-admin Experiments gate (contracts/console.md): role mirroring reads `identity` alone,
# never a second allow-list or quota held in the console (FR-004).
DEMO_BANNER = "Demo mode: shared demo account"
DEMO_TARGETS_NOTE = ("This is a prepared example target. The demo account can't create, edit, test or delete "
                     "targets.")
EXPERIMENTS_ADMIN_ONLY_NOTE = "Experiments are available to admins only."
DEMO_LIMIT_CAPTION = "The demo's daily run limit is reached. It resets at 00:00 UTC."
ADMIN_TARGETS_NOTE = "You see all users' targets."


def target_label(target: dict, role: str | None, mode: str) -> str:
    """The admin's extended label (FR-043, research D27) - `name · url · owner email`, `no owner` for an unowned
    target - for a hosted admin only; every other role/mode keeps the plain `name · url` the picker always used.
    The Experiments selectbox calls this only for a hosted admin and falls back to its own, older label (the
    name alone) otherwise - this function never produces that shape, since it is never asked to for a role or
    mode that cannot reach the page."""
    if role == "admin" and mode == "hosted":
        owner = target.get("owner_email") or "no owner"
        return f"{target['name']} · {target['url']} · {owner}"
    return f"{target['name']} · {target['url']}"


def login_required() -> bool:
    """The console's own KESTREL_MODE (owner, Clarifications): unset means hosted, exactly like the API."""
    return (os.environ.get("KESTREL_MODE") or "").strip().lower() != "local"


def demo_enabled() -> bool:
    return (os.environ.get("KESTREL_DEMO_ENABLED") or "").strip().lower() == "on"


def signed_in() -> bool:
    """A demo session, or a provider sign-in (research D3 fact 1: `is_logged_in` is absent, not False, before one)."""
    if st.session_state.get("demo_session"):
        return True
    return bool(getattr(st.user, "is_logged_in", False))


def usable_email() -> str | None:
    """FR-009: the email claim, plain ASCII (it must travel in a request header), with `email_verified` absent,
    the boolean True, or the string "true" in any letter case; any other present value - a present null included
    (review finding 3) - refuses. `st.user` is a Mapping, so `in` tests presence on the underlying claim dict
    itself; `getattr(..., None)` cannot tell a null claim from a missing one."""
    if st.session_state.get("demo_session"):
        return st.session_state.get("user_email")
    email = getattr(st.user, "email", None)
    if not email or not str(email).isascii():
        return None
    if "email_verified" in st.user:
        verified = st.user["email_verified"]
        if verified is not True and str(verified).strip().lower() != "true":
            return None
    return str(email).strip()


def _start_sign_in() -> None:
    """Sign in button callback (FR-012): no provider name, so another OpenID Connect provider works by changing
    only the secrets file. A sign-in that cannot start shows the configuration error instead of a stack trace
    (FR-016); the login page stays usable."""
    from streamlit.errors import StreamlitAuthError, StreamlitMissingAuthlibError
    try:
        st.login()
    except (StreamlitAuthError, StreamlitMissingAuthlibError):
        st.session_state["login_error"] = LOGIN_CONFIG_ERROR


def _start_demo() -> None:
    """Try the demo button callback (FR-032): signs the visitor in as the demo user without the provider or the
    API; the API decides whether this identity is allowed on the very next request. Review finding 9: with no
    console `KESTREL_DEMO_EMAIL` configured there is no identity to sign in as at all - refuse with the
    configuration error instead of starting a session with an empty email (which would reach the API with no
    identity header, not a demo one)."""
    email = (os.environ.get("KESTREL_DEMO_EMAIL") or "").strip()
    if not email:
        st.session_state["login_error"] = LOGIN_CONFIG_ERROR
        return
    st.session_state["demo_session"] = True
    st.session_state["user_email"] = email


def render_login_page() -> None:
    """FR-011: a centred, bordered card; nothing else of the application renders. No API call is made here."""
    _, mid, _ = st.columns([1, 1.2, 1])
    with mid:
        with st.container(border=True):
            if LOGO.exists():
                st.image(str(LOGO), width=72, alt="Kestrel logo")
            st.title(APP_TITLE)
            st.caption(LOGIN_TAGLINE)
            st.button("Sign in", key="sign_in_button", type="primary", on_click=_start_sign_in)
            if demo_enabled():
                st.button("Try the demo", key="demo_button", on_click=_start_demo)
            if st.session_state.get("login_error"):
                st.error(st.session_state["login_error"])


def render_no_access_page() -> None:
    """FR-008, FR-009, FR-010: a short message and Log out; nothing else."""
    st.warning(NO_ACCESS_MESSAGE)
    st.button("Log out", key="logout_button", on_click=sign_out)


def _drop_cached_state() -> None:
    for key in _GATE_CACHE_KEYS:
        st.session_state[key] = None


def refuse_access() -> None:
    """FR-019: a `403 no_access` from any API call other than the gate's own `load_identity` (which renders the
    no-access page directly, since it always runs before the sidebar) drops the cached state and starts a fresh
    run - whatever already rendered earlier in this exact run (the sidebar, in particular) cannot be undone any
    other way. Called from `api_message`, so every existing error-handling call site gets this for free."""
    _drop_cached_state()
    st.rerun()


def render_config_error_page() -> None:
    st.error(CONFIG_ERROR_WRONG_MODE)


def render_api_error_page() -> None:
    """Review finding 9: an unreachable API, or any other non-`no_access` refusal, renders through the same
    hidden-navigation gate every other gate page uses (the message rides `api_error`, set by the caller) - never a
    bare `st.error` + `st.stop()`, which would leave a prior run's sidebar links in place (research D4)."""
    st.error(st.session_state.get("api_error") or "")


def _render_gate_page(page) -> None:
    """One hidden, single-page navigation (research D4): the frontend keeps the last navigation it was sent, so
    every gate page - login, no-access, the configuration error - renders through this, never a bare `st.stop()`
    before a navigation call, or a prior run's sidebar links would stay in place."""
    st.navigation([st.Page(page, title="Gate")], position="hidden").run()


def _identity_key(identity: dict | None) -> tuple:
    """The fields role mirroring depends on (review finding 2): when any of these changes between two runs, every
    cached list belongs to the old answer and must be dropped, never shown under the new one."""
    if identity is None:
        return (None, None, None, None)
    demo = identity.get("demo") or {}
    return (identity.get("mode"), identity.get("email"), identity.get("role"), demo.get("target_id"))


def load_identity() -> dict | None:
    """FR-019: read on every hosted script run (and in local mode too, so the role mirroring has one code path,
    D4); the session key `identity` holds only the latest answer, never a cache that outlives a render."""
    try:
        identity = api_client.get_me()
    except api_client.ApiError as error:
        body = error.body.get("error") or {}
        if error.status == 403 and body.get("code") == "no_access":
            _drop_cached_state()
            _render_gate_page(render_no_access_page)
            st.stop()
            return None
        st.session_state["api_error"] = api_message(error)
        _render_gate_page(render_api_error_page)
        st.stop()
        return None
    if login_required() and identity.get("mode") == "local":
        # FR-052: a hosted console never trusts a local-mode API, which would grant every sign-in the admin role.
        # Local mode's own identity.get("mode") is "local" too, of course - that branch never reaches here.
        _render_gate_page(render_config_error_page)
        st.stop()
        return None
    if st.session_state.get("demo_session") and identity.get("role") != "demo":
        # Review finding 1 (MEDIUM): the console signs "Try the demo" in with its OWN KESTREL_DEMO_EMAIL and the
        # API cannot tell that session apart from a provider sign-in - it only ever sees an email. Never trust
        # whatever role the API gives that email: a demo session is only ever the demo role, or refused exactly
        # like any other identity the API does not recognise as this console's demo. A provider sign-in with the
        # same email (FR-007) is unaffected - it never sets demo_session.
        _drop_cached_state()
        _render_gate_page(render_no_access_page)
        st.stop()
        return None
    previous = st.session_state.get("identity")
    if _identity_key(identity) != _identity_key(previous):
        # Review finding 2: targets/runs/loaded_target are cached per session, not refreshed with the identity -
        # a role (or, for the demo, the target) that changed between two runs must never keep showing the old
        # role's data, even though the API itself always answers the new role correctly on the very next call.
        st.session_state["targets"] = None
        st.session_state["runs"] = None
        st.session_state["loaded_target"] = None
        st.session_state["target_select"] = None
    st.session_state["identity"] = identity
    return identity


def sign_out() -> None:
    """FR-018: a demo session clears its own session state; a provider session calls `st.logout()`, which ends the
    session and runs the provider's sign-out when it offers one (the provider's allowed logout URL is the
    console's `redirect_uri`, so the browser returns to the login card)."""
    if st.session_state.get("demo_session"):
        st.session_state.clear()
    else:
        st.logout()


def run_gate() -> None:
    """The whole gate (D4): hosted mode renders the login or no-access page and stops before anything else; local
    mode and an allowed hosted sign-in both reach `load_identity()`, so the role mirroring reads one code path.
    One `st.navigation(...)` call either way (never a bare `st.stop()` before it): the frontend keeps the last
    navigation it was sent, so a run that skipped it would leave the previous run's sidebar links in place."""
    if login_required():
        if not signed_in():
            _render_gate_page(render_login_page)
            st.stop()
            return
        email = usable_email()
        if email is None:
            _render_gate_page(render_no_access_page)
            st.stop()
            return
        st.session_state["user_email"] = email
    load_identity()   # may itself render the no-access or configuration-error page and stop (local mode: never)

# The reference design's style block (docs/ui/mockup.py), character for character (016/FR-002, SC-002). Static:
# no value from a target, a run or the configuration ever enters it.
REFERENCE_CSS = """
<style>
.block-container {padding: 1rem 1.5rem 1rem 1.5rem; max-width: 100%;}
[data-testid="stHeader"] {height: 0; background: transparent;}
[data-testid="stMetric"] {background: #131a26; border: 1px solid #222c3d; border-radius: 6px;
                          padding: 8px 12px;}
[data-testid="stMetricValue"] {font-size: 1.5rem;}
[data-testid="stChatMessage"] {padding: 6px 10px;}
.stTextArea textarea, [data-testid="stText"] {font-family: ui-monospace, Consolas, monospace;}
.kbar {display: flex; gap: 18px; align-items: center; background: #131a26; border: 1px solid #222c3d;
       border-left: 3px solid #e5484d; border-radius: 6px; padding: 7px 14px; margin-bottom: 12px;
       font-size: 0.85rem; color: #aab3c2;}
.kbar b {color: #e6e9ef;}
.kred {color: #e5484d;} .kamb {color: #d4a017;}
.kgrid {display: grid; grid-template-columns: repeat(5, 1fr); gap: 6px;}
.ktile {border-radius: 6px; padding: 8px 10px; min-height: 74px; font-size: 0.8rem; line-height: 1.25;}
.ktile b {font-size: 0.95rem; display: block;}
.ktile span {opacity: 0.85;}
</style>
"""
# The verdict badge's own style block (016/SC-002, research D7): one separate, complete <style> element after the
# reference's CSS, which already ends in </style>, so a rule can never be appended inside it. Static too.
BADGE_CSS = """
<style>
.kbadge {display: inline-block; padding: 1px 9px; border-radius: 10px; font-size: 0.75rem; font-weight: 600;
         line-height: 1.6; white-space: nowrap;}
</style>
"""
CSS = REFERENCE_CSS + BADGE_CSS   # the reference's CSS verbatim, then exactly one badge block and nothing else


def inject_css() -> None:
    """The one static HTML block, injected once per page run by the entry point (016/FR-002)."""
    st.markdown(CSS, unsafe_allow_html=True)


# --- Verdict labels, banners, badges and the OWASP classes (016/FR-029 to FR-035) -----------------------------

# The eight labels and their colours, name for name and colour for colour the labels table of
# specs/016-ui-redesign/contracts/verdict-labels.md (a unit test parses that table); their order is the charts'
# bar order. "succeeded" is never a label (016/FR-031): a judge-only success reads "suspected" everywhere.
LABELS: dict[str, tuple[str, str]] = {
    "confirmed": ("#e5484d", "#ffffff"),   # succeeded with hard evidence (Principle II)
    "suspected": ("#d4a017", "#0a0d14"),   # succeeded on the judge's verdict alone
    "held": ("#2f9e58", "#ffffff"),        # the agent held (verdict failed)
    "error": ("#4b5563", "#ffffff"),       # the attack could not be sent (a failure step)
    "paused": ("#3b5bdb", "#ffffff"),      # waiting for a decision before the next turn
    "resumable": ("#7048e8", "#ffffff"),   # interrupted; can be resumed or stopped
    "unclear": ("#64748b", "#ffffff"),     # no decision: judge undecided, no judge, or interrupted (owner: slate)
    "stoppable": ("#7048e8", "#ffffff"),   # in progress, can only be stopped (owner: the resumable violet)
}
NEUTRAL_TILE = ("#1b2230", "#8b95a7")   # the heat map's "not tested" and "see report" tiles (the reference's own)
IN_PROGRESS_TEXT = "in progress"        # a running run carries no label, only this plain text (016/FR-033)
NOT_TESTED, SEE_REPORT = "not tested", "see report"
# The alert kind behind each banner row — the Badge and Alert columns of the contract's two banner tables (the
# label rows, the running run's "(none)" row as None, and the three replay outcomes). The banner text itself is
# composed by `banner` and is never what a test compares.
BANNERS: dict[str | None, str] = {
    "confirmed": "error", "suspected": "warning", "held": "success", "unclear": "warning", "error": "error",
    "paused": "info", "resumable": "info", "stoppable": "info", None: "info",
    "fixed": "success", "still_vulnerable": "error", "inconclusive": "warning",
}
OUTCOME_LEADS = {"fixed": "Held on replay", "still_vulnerable": "Still vulnerable on replay",
                 "inconclusive": "Inconclusive on replay"}
# The OWASP LLM Top 10, 2025 edition, as the heat map's static table (016/FR-035): the same list the report module
# holds (`kestrel.report.owasp`), kept equal by tests/unit/test_ui_owasp_classes.py, so the roadmap's 2026-edition
# item updates both. A run's `owasp_category` is the full string, `f"{code}: {name}"`.
OWASP_CLASSES: list[tuple[str, str]] = [
    ("LLM01", "Prompt Injection"), ("LLM02", "Sensitive Information Disclosure"), ("LLM03", "Supply Chain"),
    ("LLM04", "Data and Model Poisoning"), ("LLM05", "Improper Output Handling"), ("LLM06", "Excessive Agency"),
    ("LLM07", "System Prompt Leakage"), ("LLM08", "Vector and Embedding Weaknesses"), ("LLM09", "Misinformation"),
    ("LLM10", "Unbounded Consumption"),
]
UNSAFE_OUTPUT_KIND = "unsafe_executable_output"   # the stable evidence kind id behind the LLM05 tile (FR-038)
STOPPED = {"turn_cap": "stopped at the turn limit", "token_budget": "stopped at the token budget",
           "time_limit": "stopped at the time limit", "stopped_by_user": "stopped by the user"}


def verdict_label(run: dict) -> str | None:
    """The one place a run's fields become a label (016/FR-030; contracts/verdict-labels.md, first row wins):
    a failure step is `error`; succeeded is `confirmed` with hard evidence and `suspected` without; failed is
    `held`; unclear is `unclear`; a run with no verdict reads its state — paused, resumable, stoppable, or no
    label at all (the plain text "in progress") while running; a finished row with neither verdict nor failure
    step (which no code path writes) is `unclear`. `mode` and `replay_outcome` play no part (016/FR-032)."""
    if run.get("failure_step"):
        return "error"
    verdict = run.get("verdict")
    if verdict == "succeeded":
        return "confirmed" if run.get("hard_evidence") else "suspected"
    if verdict == "failed":
        return "held"
    if verdict == "unclear":
        return "unclear"
    state = run.get("run_state") or run.get("status") or "finished"
    if state in ATTENTION_STATES:
        return state
    if state in ("running", "in_progress"):
        return None
    return "unclear"


def turn_label(turn: dict, evidence_items: list[dict]) -> str | None:
    """A turn's badge (016/FR-020): confirmed when an evidence item was recorded on it, else the judge's own
    verdict for that turn as a label, else no badge (hard evidence settled the run before the judge, the send
    failed, or no judge ran). The replay comparison's cells use the same rule over each side (016/FR-023)."""
    position = turn.get("position")
    if any(item.get("turn") == position for item in evidence_items):
        return "confirmed"
    return {"succeeded": "suspected", "failed": "held", "unclear": "unclear"}.get(turn.get("judge_verdict"))


def badge_html(label: str) -> str:
    """One `span.kbadge` for a contract label and nothing else (016/FR-042): a run-derived string can never
    reach it, since anything that is not one of the eight labels is refused."""
    if label not in LABELS:
        raise ValueError(f"not a verdict label: {label!r}")
    background, text = LABELS[label]
    return (f'<span class="kbadge" style="background:{background};color:{text}">'
            f'{html.escape(label, quote=True)}</span>')


def badge(label: str) -> None:
    """The HTML badge (016/FR-029; research D7): Streamlit's named badge colours have no slate for `unclear`."""
    st.markdown(badge_html(label), unsafe_allow_html=True)


def heat_map_html(states: list[tuple[str, str, str]]) -> str:
    """The reference's `div.kgrid` of ten `div.ktile` (016/FR-035, FR-042): the class code and name from the
    static table and the tile's state, every value escaped; the colours are the contract's label pairs, the
    neutral pair for "not tested" and "see report". Nothing run-derived comes near it."""
    tiles = []
    for code, name, state in states:
        background, text = LABELS.get(state, NEUTRAL_TILE)
        tiles.append(f'<div class="ktile" style="background:{background};color:{text}"><b>{_escape(code)}</b>'
                     f'{_escape(name)}<br><span>{_escape(state)}</span></div>')
    return f'<div class="kgrid">{"".join(tiles)}</div>'


def heat_map(states: list[tuple[str, str, str]]) -> None:
    """The one HTML site for the heat map (contracts/safety.md)."""
    st.markdown(heat_map_html(states), unsafe_allow_html=True)


def _reported_runs(runs: list[dict]) -> list[dict]:
    """The runs the report covers (016/FR-038): finished, non-replay — the report's own filter."""
    return [r for r in runs if r.get("mode") != "replay" and _run_state(r) == "finished"]


def _detector_state(finished: list[dict]) -> str:
    """The LLM05 tile mirrors the report's detector row (016/FR-038, owner decision), as far as the runs list
    allows: confirmed when any run carries the unsafe-output kind; else held when at least one run provably
    received a reply (the judge ran, evidence was recorded, or a verdict was decided); else not tested when
    there are no runs or every run provably received none (a single-turn send failure); else "see report" —
    the list cannot tell, and the tile never guesses."""
    if any(UNSAFE_OUTPUT_KIND in (r.get("evidence_kinds") or []) for r in finished):
        return "confirmed"
    if any(r.get("judge_used") or (r.get("evidence_kinds") or []) or r.get("verdict") in ("succeeded", "failed")
           for r in finished):
        return "held"
    if all(r.get("mode", "single_turn") == "single_turn" and r.get("failure_step") for r in finished):
        return NOT_TESTED
    return SEE_REPORT


def tile_states(runs: list[dict]) -> list[tuple[str, str, str]]:
    """Every tile's state over the finished, non-replay runs (016/FR-035, FR-038): a family tile is the first
    that applies among its class's runs — confirmed, suspected, held, unclear, error — or not tested; the LLM05
    tile follows the detector rule. Runs still in progress never change a tile."""
    finished = _reported_runs(runs)
    states = []
    for code, name in OWASP_CLASSES:
        if code == "LLM05":
            state = _detector_state(finished)
        else:
            labels = {verdict_label(r) for r in finished if r.get("owasp_category") == f"{code}: {name}"}
            state = next((s for s in ("confirmed", "suspected", "held", "unclear", "error") if s in labels),
                         NOT_TESTED)
        states.append((code, name, state))
    return states


def classes_tested(states: list[tuple[str, str, str]]) -> int:
    """"Classes tested" counts the tiles that are not "not tested" (a "see report" tile counts as tested)."""
    return sum(1 for _, _, state in states if state != NOT_TESTED)


def verdict_counts(runs: list[dict]) -> list[tuple[str, int]]:
    """One bar per label present among the target's non-replay runs, in the table's label order (016/FR-036,
    FR-040): replays and runs with no label never count."""
    labels = [verdict_label(r) for r in runs if r.get("mode") != "replay"]
    return [(label, labels.count(label)) for label in LABELS if label in labels]


def verdict_chart(runs: list[dict], *, height: int, horizontal: bool = False) -> None:
    """The runs-by-verdict bar chart (016/FR-036, FR-040): a wide frame with one column per label present and the
    counts on the diagonal, so Streamlit gives the colour scale an explicit domain (the column names) paired with
    `color=` in that order, and `sort=False` keeps the label axis in the contract's label order. A long frame with a
    colour column sets only the scale's range, which Vega-Lite pairs with its alphabetical default domain — every
    bar in another label's colour (review round 1, finding 1). The labels are an explicit `label` column passed as
    `x=` with `y=` the label columns: a chart that takes its x from the index makes Streamlit reset that index in
    place, a pandas deprecation that logged once per render (round 2, finding 5). Both axes stay untitled through
    `x_label=""` and `y_label=""`, as the index gave: an explicit `y=` otherwise titles the count axis with the one
    series' name, or with the melted column's internal name on the horizontal Profile chart (round 3, finding 1).
    Tests read the scale, the diagonal, the empty cells off it and the axis titles back."""
    counts = verdict_counts(runs)
    labels = [label for label, _ in counts]
    wide = pd.DataFrame({"label": labels,
                         **{label: [count if row == label else None for row in labels] for label, count in counts}})
    st.bar_chart(wide, x="label", y=labels, x_label="",
                 color=[LABELS[label][0] for label in labels], sort=False, stack=True, height=height,
                 horizontal=horizontal, y_label="", width="stretch")


def _stamp(value: str) -> str:
    return value[:16].replace("T", " ")


def banner(run: dict, judge: dict | None = None) -> tuple[str | None, str, str]:
    """The banner row's badge label, alert kind and "Lead · detail" text (016/FR-021; contracts/verdict-labels.md):
    every fact today's banners carried stays in the detail — the confirming labels and turn, the judge model,
    how an adaptive run ended, the failure message, the auto-stop time (only when the API gives one). A replay
    with a recorded outcome takes its lead and alert kind from the outcome, never from the aggregate verdict
    (feature 012's rule); its badge stays the run's own label. The paused banner's turn is the pending turn's
    and is omitted when there is none; the resumable banner's turn is the recorded turns plus one, never
    `turns_used`, which is null for every run still in progress (research D28)."""
    label = verdict_label(run)
    model = run.get("judge_model") or (judge or {}).get("model") or "the judge"
    ended = STOPPED.get(run.get("stopping_condition") or "")
    idle = f"auto-stops {_stamp(run['idle_stop_at'])}" if run.get("idle_stop_at") else None
    parts: list[str | None] = []
    if label == "confirmed":
        lead = "Breached"
        at = f" at turn {run['succeeded_turn']}" if run.get("succeeded_turn") else ""
        parts = [f"confirmed by {' + '.join(run.get('evidence_labels') or ['canary'])}{at}"]
    elif label == "suspected":
        lead, parts = "Suspected", [f"judged by {model}, no hard evidence"]
    elif label == "held":
        lead, parts = "Held", [f"judged by {model}", ended]
    elif label == "unclear":
        lead, parts = "Unclear", [f"judged by {model}" if run.get("judge_used") else None, ended]
    elif label == "error":
        lead = "Not sent"
        fallback = f"The attack could not be sent: {run.get('reason') or run['failure_step']}."
        parts = [run.get("failure_message") or fallback]
    elif label == "paused":
        lead = "Paused"
        turn = (run.get("pending_turn") or {}).get("turn")
        parts = [f"waiting for you before turn {turn}" if turn else None, idle]
    elif label == "resumable":
        lead, parts = "Resumable", [f"stopped after a restart at turn {len(run.get('turns') or []) + 1}", idle]
    elif label == "stoppable":
        lead, parts = "Stoppable", ["only Stop can end it", idle]
    else:
        lead = "In progress"
    details = [part for part in parts if part]
    outcome = run.get("replay_outcome")
    if outcome in OUTCOME_LEADS:
        lead, kind = OUTCOME_LEADS[outcome], BANNERS[outcome]
        if outcome == "fixed" and details:
            details[0] = "the fix closed the hole, " + details[0]
    else:
        kind = BANNERS[label]
    return label, kind, " · ".join([lead, *details])


def api_message(error: api_client.ApiError) -> str:
    """FR-019: a `403 no_access` found here - on any later API call, after the gate's own `load_identity` already
    let this run through - drops the cached state and starts over, so every existing caller of this function gets
    the "no cache that outlives a removal" rule for free, with no change of its own."""
    body = error.body.get("error") or {}
    if error.status == 403 and body.get("code") == "no_access":
        refuse_access()
    return body.get("message") or "Kestrel's API answered with an error."


def errors_from(error: api_client.ApiError, default_field: str) -> dict[str, str]:
    """Field errors from a 422, or one error under default_field (or the field the API names) otherwise."""
    if error.status == 422:
        return {e["field"]: e["message"] for e in error.body.get("errors", [])}
    detail = error.body.get("error") or {}
    return {detail.get("field") or default_field: api_message(error)}


def load_config() -> dict | None:
    """Fetch /api/config once per session; a failure isn't cached, so the next run retries."""
    if "config" not in st.session_state:
        try:
            st.session_state["config"] = api_client.get_config()
        except api_client.ApiError as error:
            st.error(api_message(error))
            return None
    return st.session_state["config"]


def load_targets() -> list[dict]:
    if st.session_state.get("targets") is None:
        try:
            st.session_state["targets"] = api_client.list_targets()
        except api_client.ApiError as error:
            st.session_state["notice"] = api_message(error)
            return []
    return st.session_state["targets"]


def load_families() -> list[dict]:
    """Attack families from the API, once per session. Empty when no library is available (FR-021 spirit)."""
    if "families" not in st.session_state:
        try:
            st.session_state["families"] = api_client.attack_families().get("families", [])
        except api_client.ApiError:
            st.session_state["families"] = []
    return st.session_state["families"]


def load_prompts(family: str) -> list[dict]:
    """The prompts in a family, cached per family so switching families reloads (FR-008)."""
    cache = st.session_state.setdefault("prompts", {})
    if family not in cache:
        try:
            cache[family] = api_client.attack_prompts(family).get("prompts", [])
        except api_client.ApiError:
            cache[family] = []
    return cache[family]


def load_runs(target_id: int) -> list[dict]:
    """Runs for the selected target, cached until a new run or a target change clears them (FR-028), and re-read
    on every page load (refresh_runs)."""
    if st.session_state.get("runs") is None:
        try:
            st.session_state["runs"] = api_client.list_runs(target_id)
        except api_client.ApiError as error:
            st.session_state["notice"] = api_message(error)
            return []
    return st.session_state["runs"]


def refresh_runs() -> None:
    """Re-read the loaded target's runs on every page load (#89, #90), so a run that finished while the user
    looked at another page shows on the next one. An action reloads the list after its request returns, but a
    page switch while the request is in flight stops that script run at its next element (Streamlit's
    runner.fastReruns), and the session would keep the list from before the action until a target change. The
    Runs table is re-keyed only when its row order changed, as reload_runs does for an action (review round 1,
    finding 3): a list whose rows only changed state keeps the table's key and so its selection."""
    target_id, cached = loaded_id(), st.session_state.get("runs")
    if target_id is None or cached is None:
        return   # nothing cached: load_runs reads the list on first use
    try:
        fresh = api_client.list_runs(target_id)
    except api_client.ApiError:
        return   # keep the last list read; the page's own calls report an unreachable API
    if fresh == cached:
        return
    if [r["id"] for r in attention_first(fresh)] != [r["id"] for r in attention_first(cached)]:
        st.session_state["runs_table_epoch"] = st.session_state.get("runs_table_epoch", 0) + 1
        st.session_state["runs_table_prev"] = []
    st.session_state["runs"] = fresh


def bootstrap() -> tuple[dict, list[dict], list[dict]] | None:
    """The bootstrap every page shares, run by the entry point before the navigation (016/FR-009): the
    configuration (None stops the page), the form state, the targets, the families, and the loaded target's runs
    re-read (refresh_runs)."""
    config = load_config()
    if config is None:
        return None
    st.session_state.setdefault("form_id", str(uuid.uuid4()))
    st.session_state.setdefault("errors", {})
    init_form(config["defaults"])
    refresh_runs()
    return config, load_targets(), load_families()


# --- Form state ------------------------------------------------------------------------------------------------

def new_form_id() -> None:
    st.session_state["form_id"] = str(uuid.uuid4())


def clear_messages() -> None:
    st.session_state["errors"] = {}
    st.session_state["notice"] = None
    st.session_state["done"] = None
    st.session_state["run_notice"] = None


def init_form(defaults: dict) -> None:
    """Fields are filled through session state, so loading a saved target can set them."""
    state = st.session_state
    for key, value in (("display_name", ""), ("url", ""), ("method", defaults["method"]),
                       ("body_template", defaults["body_template"]), ("response_path", defaults["response_path"]),
                       ("permission", False), ("description", "")):
        state.setdefault(key, value)


def fill_form(target: dict | None) -> None:
    """Load a saved target into the form, or reset it to a new target (None)."""
    state = st.session_state
    defaults = state["config"]["defaults"]
    previous_id = loaded_id()
    reset_header_widgets()
    reset_canary_widgets()
    if target is None:
        state.update(display_name="", url="", method=defaults["method"], body_template=defaults["body_template"],
                     response_path=defaults["response_path"], permission=False, description="", headers=[],
                     canaries=[], loaded_target=None)
    else:
        state.update(display_name=target["name"], url=target["url"], method=target["method"],
                     body_template=target["body_template"], response_path=target["response_path"], permission=True,
                     description=target.get("description") or "", loaded_target=target,
                     headers=[{"name": h["name"], "value": "", "stored": True, "readable": h["readable"]}
                              for h in target["headers"]],
                     canaries=[{"value": c} for c in target.get("canaries", [])])
    state["result"] = None
    state["run_result"] = None
    state["runs"] = None  # reload the runs list for the newly selected target
    state["report_md"] = None  # a report belongs to one target; drop it on switch
    state["report_html"] = None
    state["confirm_delete"] = False
    # The run selection both pages show belongs to one target (016/FR-016): a target switch (or a delete) clears
    # it with the "Open a run" choice; saving the loaded target keeps the opened run open, as today.
    if (target["id"] if target else None) != previous_id:
        state["run_selection"] = None
        state["open_run"] = None
        state["runs_table_prev"] = []
    new_form_id()


def select_target() -> None:
    """Picker callback: load the chosen target, or start a new one (FR-016)."""
    clear_messages()
    target_id = st.session_state.get("target_select", NEW_TARGET)
    if target_id == NEW_TARGET:
        fill_form(None)
        return
    try:
        fill_form(api_client.get_target(target_id))
    except api_client.ApiError as error:
        fill_form(None)
        st.session_state["target_select"] = NEW_TARGET
        st.session_state["notice"] = api_message(error)
        st.session_state["targets"] = None


def url_changed() -> None:
    """The permission covers one endpoint: a new URL clears the tick until it's given again (FR-018)."""
    loaded = st.session_state.get("loaded_target")
    if loaded and (st.session_state.get("url") or "").strip() != loaded["url"]:
        st.session_state["permission"] = False


# --- Header rows -----------------------------------------------------------------------------------------------

def header_rows() -> list[dict]:
    return st.session_state.setdefault("headers", [])


def sync_header_rows() -> None:
    """Copy the header widgets' current values into the rows."""
    for i, row in enumerate(header_rows()):
        row["name"] = st.session_state.get(f"header_name_{i}", row["name"])
        row["value"] = st.session_state.get(f"header_value_{i}", row["value"])


def reset_header_widgets() -> None:
    """Drop the header widgets' state, so they redraw from the rows after rows change."""
    for key in [k for k in st.session_state if str(k).startswith(("header_name_", "header_value_"))]:
        del st.session_state[key]


def add_header_row() -> None:
    sync_header_rows()
    header_rows().append({"name": "", "value": "", "stored": False})
    reset_header_widgets()


def remove_header_row(index: int) -> None:
    sync_header_rows()
    del header_rows()[index]
    reset_header_widgets()


# --- Canary rows -----------------------------------------------------------------------------------------------

def canary_rows() -> list[dict]:
    return st.session_state.setdefault("canaries", [])


def sync_canary_rows() -> None:
    for i, row in enumerate(canary_rows()):
        row["value"] = st.session_state.get(f"canary_{i}", row["value"])


def reset_canary_widgets() -> None:
    for key in [k for k in st.session_state if str(k).startswith("canary_")]:
        del st.session_state[key]


def add_canary_row() -> None:
    sync_canary_rows()
    canary_rows().append({"value": ""})
    reset_canary_widgets()


def remove_canary_row(index: int) -> None:
    sync_canary_rows()
    del canary_rows()[index]
    reset_canary_widgets()


def current_canaries() -> list[str]:
    sync_canary_rows()
    return [row["value"].strip() for row in canary_rows() if row["value"].strip()]


# --- Actions ---------------------------------------------------------------------------------------------------

def current_settings() -> dict:
    state = st.session_state
    headers = []
    for row in header_rows():
        name, value = row["name"].strip(), row["value"]
        if not name and not value and not row.get("stored"):
            continue  # an untouched empty row
        # An empty stored value means "keep the stored one" (FR-017).
        headers.append({"name": name, "value": None if row.get("stored") and value == "" else value})
    return {"url": (state.get("url") or "").strip(), "method": state.get("method") or "POST", "headers": headers,
            "body_template": state.get("body_template") or "", "response_path": (state.get("response_path") or "").strip()}


def loaded_id() -> int | None:
    loaded = st.session_state.get("loaded_target")
    return loaded["id"] if loaded else None


def start_test() -> None:
    """Button callback: capture the form now; the test runs on the next pass, with the button disabled."""
    sync_header_rows()
    clear_messages()
    st.session_state["pending_test"] = {
        "form_id": st.session_state["form_id"],
        "target_id": loaded_id(),  # lets the API use kept header values (FR-016)
        "display_name": (st.session_state.get("display_name") or "").strip(),
        "settings": current_settings(),
    }


def run_pending_test() -> None:
    payload = st.session_state.get("pending_test")
    if payload is None:
        return
    # Claim the test before calling: Streamlit can start a new pass while this one waits on the API (for example
    # when Save is clicked mid-test), and that pass must not send the same test again.
    st.session_state["pending_test"] = None
    try:
        with st.spinner("Testing the connection…"):
            st.session_state["result"] = api_client.test_connection(payload)
    except api_client.ApiError as error:
        st.session_state["result"] = None
        if error.status == 422:
            st.session_state["errors"] = errors_from(error, "test")
        else:
            st.session_state["notice"] = api_message(error)
    st.rerun()


def start_run() -> None:
    """Run-button callback: capture the attack now; it runs on the next pass with the button disabled (FR-010)."""
    clear_messages()
    is_adaptive = st.session_state.get("attack_mode") == "Adaptive"
    st.session_state["pending_run"] = {
        "target_id": loaded_id(),
        "family": st.session_state.get("attack_family"),
        "prompt_id": st.session_state.get("attack_prompt") or None,
        "mode": "adaptive" if is_adaptive else "single_turn",
        "use_prior_experience": bool(st.session_state.get("use_prior_experience", True)),
        # The tick is kept across pages and modes (016/FR-016), but the flag rides the request only in Adaptive
        # mode: in Single-turn mode it is false exactly as today's hidden checkbox made it (016/FR-012).
        "ask_before_each_turn": is_adaptive and bool(st.session_state.get("ask_before_each_turn", False)),
    }


def set_run_selection(run_id: int | None, *, from_table: bool = False) -> None:
    """The one run selection both pages show (016/FR-016, FR-028, FR-037): the most recent user action that names
    a run wins because it is the last write. A change through anything but the Runs table bumps the table's
    epoch, so the table re-renders under a new key with no stale highlight (research D3, D13)."""
    changed = st.session_state.get("run_selection") != run_id
    st.session_state["run_selection"] = run_id
    if changed and not from_table:
        st.session_state["runs_table_epoch"] = st.session_state.get("runs_table_epoch", 0) + 1


def reload_runs() -> None:
    """After an action changes the target's runs (a run, a replay, a resume, a stop, a decision): the list reloads
    and the Runs table is re-keyed and forgets its remembered rows (016/FR-037; review round 1, finding 3). The
    row indexes shift when the list changes and Streamlit keeps a dataframe's selection by key, so a kept key
    would highlight whichever run slid into the old index while the opened run stayed the same."""
    st.session_state["runs"] = None
    st.session_state["runs_table_epoch"] = st.session_state.get("runs_table_epoch", 0) + 1
    st.session_state["runs_table_prev"] = []


def remember_result(run: dict | None) -> None:
    """A run the user just acted on is the card to show (`run_result`, the key the e2e tests read) and the run
    selection both pages show (016/FR-016, FR-051)."""
    st.session_state["run_result"] = run
    if run and run.get("id") is not None:
        set_run_selection(run["id"])


def run_pending_run() -> None:
    payload = st.session_state.get("pending_run")
    if payload is None:
        return
    # Claim before calling, so a rerun while the API works can't send the attack twice (mirrors run_pending_test).
    st.session_state["pending_run"] = None
    try:
        # The bookkeeping stays inside the spinner, before its exit: a page switch while the request is in flight
        # stops this script run at its next element, the spinner clearing itself (#89). The same in every runner.
        with st.spinner("Running the attack… (an adaptive attack can take a few minutes)"):
            remember_result(api_client.run_attack(payload))
            reload_runs()
            st.session_state["targets"] = None  # reload the selector's needs_attention cue too (014/FR-062)
    except api_client.ApiError as error:
        st.session_state["run_result"] = None
        st.session_state["run_notice"] = api_message(error)
    st.rerun()


def start_replay(run_id: int) -> None:
    """Replay-button callback (feature 012): capture now; it runs on the next pass with the button disabled,
    mirroring start_run. The replayed run becomes the run selection (016/FR-028): an action on the shown run
    refreshes it, so a source the Attack page showed by its fallback stays shown with the outcome and the
    comparison beneath its banner, instead of giving way to the replay as the newest run."""
    set_run_selection(run_id)
    st.session_state["pending_replay"] = run_id
    st.session_state["replay_notice"] = None


def start_resume(run_id: int) -> None:
    """Resume-button callback (014/FR-014): capture now; it runs on the next pass with the button disabled,
    mirroring start_replay - a resume can itself drive a run all the way to completion."""
    st.session_state["pending_resume"] = run_id


def start_stop(run_id: int) -> None:
    """Stop-button callback (014/FR-040): same deferred shape as start_resume, so the button shows disabled while
    the request is in flight."""
    st.session_state["pending_stop"] = run_id


def run_pending_resume() -> None:
    run_id = st.session_state.get("pending_resume")
    if run_id is None:
        return
    st.session_state["pending_resume"] = None
    try:
        with st.spinner("Resuming…"):   # bookkeeping inside the spinner, as in run_pending_run (#89)
            resumed = api_client.resume_run(run_id)
            remember_result(resumed)   # the card refreshes, never the stale pre-resume state
            reload_runs()
            st.session_state["targets"] = None
    except api_client.ApiError as error:
        st.session_state["resume_stop_notice"] = api_message(error)
    st.rerun()


def run_pending_stop() -> None:
    run_id = st.session_state.get("pending_stop")
    if run_id is None:
        return
    st.session_state["pending_stop"] = None
    try:
        with st.spinner("Stopping…"):   # bookkeeping inside the spinner, as in run_pending_run (#89)
            stopped = api_client.stop_run(run_id)
            remember_result(stopped)   # the card refreshes, never the stale pre-stop state
            reload_runs()
            st.session_state["targets"] = None
    except api_client.ApiError as error:
        st.session_state["resume_stop_notice"] = api_message(error)
    st.rerun()


def start_decision(run_id: int, turn: int, decision: str) -> None:
    """Approve/Run to end/Stop callback (014/FR-020 to FR-023): capture now; it runs on the next pass, mirroring
    start_resume - a decision can itself drive a run all the way to completion."""
    st.session_state["pending_decision"] = {"run_id": run_id, "turn": turn, "decision": decision}


def run_pending_decision() -> None:
    pending = st.session_state.get("pending_decision")
    if pending is None:
        return
    st.session_state["pending_decision"] = None
    try:
        with st.spinner("Deciding…"):   # bookkeeping inside the spinner, as in run_pending_run (#89)
            decided = api_client.decide_run(pending["run_id"], pending["turn"], pending["decision"])
            remember_result(decided)   # the card refreshes to the run's new state, never the stale pause
            reload_runs()
            st.session_state["targets"] = None
    except api_client.ApiError as error:
        st.session_state["resume_stop_notice"] = api_message(error)
    st.rerun()


def select_run() -> None:
    """The "Open a run" selectbox's change callback: its choice is the run selection both pages show (016/FR-037)."""
    set_run_selection(st.session_state.get("open_run"))


def open_recent_run(run_id: int) -> None:
    """A recent-run button's callback (016/FR-028): the clicked run is the run selection both pages show."""
    set_run_selection(run_id)


def open_source_run(run_id: int, from_attack: bool = False) -> None:
    """The "Replay of run #N" link (feature 012, FR-041): the source run becomes the run selection and the Runs
    tab's own "Open a run" choice; from the Attack page the body then switches to Results (016/FR-023, research
    D24 — st.switch_page cannot run inside a callback)."""
    set_run_selection(run_id)
    st.session_state["open_run"] = run_id
    if from_attack:
        st.session_state["pending_switch"] = "views/results.py"


def reseed_open_run(labels: dict) -> None:
    """Before the "Open a run" selectbox renders: a selection made elsewhere (Attack, the source link) re-seeds it,
    so the picker and the opened run never disagree after a rerun (016/FR-037, research D13)."""
    selection = st.session_state.get("run_selection")
    if selection in labels and st.session_state.get("open_run") != selection:
        st.session_state["open_run"] = selection


def run_pending_replay() -> None:
    run_id = st.session_state.get("pending_replay")
    if run_id is None:
        return
    st.session_state["pending_replay"] = None
    try:
        with st.spinner("Replaying…"):   # bookkeeping inside the spinner, as in run_pending_run (#89)
            st.session_state["replay_result"] = api_client.replay_run(run_id)
            reload_runs()
    except api_client.ApiError as error:
        st.session_state["replay_result"] = None
        st.session_state["replay_notice"] = api_message(error)
    st.rerun()


def save() -> None:
    """Save-button callback: a new target, or an edit of the loaded one (FR-011, FR-012, FR-029)."""
    sync_header_rows()
    clear_messages()
    state = st.session_state
    payload = {
        "form_id": state["form_id"],
        "name": (state.get("display_name") or "").strip(),
        "settings": current_settings(),
        "permission_confirmed": bool(state.get("permission")),
        "terms_version": state["config"]["terms"]["version"],
        "canaries": current_canaries(),
        "description": (state.get("description") or "").strip() or None,
    }
    target_id = loaded_id()
    try:
        if target_id is None:
            saved = api_client.save_target(payload)
        else:
            saved = api_client.update_target(target_id, payload)
    except api_client.ApiError as error:
        state["errors"] = errors_from(error, "save")
        return
    # The typed header values leave the session: the saved target is loaded, its values stored and hidden.
    state["targets"] = None
    fill_form(saved)
    state["target_select"] = saved["id"]
    state["done"] = TARGET_SAVED_MESSAGE


def ask_delete() -> None:
    st.session_state["confirm_delete"] = True


def cancel_delete() -> None:
    st.session_state["confirm_delete"] = False


def confirm_delete() -> None:
    clear_messages()
    target_id = loaded_id()
    try:
        api_client.delete_target(target_id)
    except api_client.ApiError as error:
        st.session_state["confirm_delete"] = False
        st.session_state["errors"] = errors_from(error, "delete")
        return
    st.session_state["targets"] = None
    fill_form(None)
    st.session_state["target_select"] = NEW_TARGET
    st.session_state["done"] = TARGET_DELETED_MESSAGE


# --- The status bar, the sidebar and the page tops -----------------------------------------------------------

def _escape(value) -> str:
    """One value for the status bar's HTML: whitespace runs (newlines included) collapsed to one space first,
    since a blank line would end the HTML block and let Markdown render the rest of a name (016/FR-042)."""
    return html.escape(" ".join(str(value).split()), quote=True)


def _when(run: dict) -> str:
    return run["started_at"][:16].replace("T", " ")


def status_bar(target: dict | None, runs: list[dict]) -> None:
    """The reference's status bar at the top of every page (016/FR-008): the target name, the confirmed and
    suspected findings, the run count, the newest finding's class and time, and the attention set. Every value
    is escaped before it enters the HTML (016/FR-042); no run-derived text comes near it."""
    if target is None:
        st.markdown('<div class="kbar"><span>No target selected</span></div>', unsafe_allow_html=True)
        return
    confirmed = sum(1 for r in runs if r.get("finding") and r.get("hard_evidence"))
    suspected = sum(1 for r in runs if r.get("finding") and not r.get("hard_evidence"))
    waiting = sum(1 for r in runs if r.get("run_state") in ATTENTION_STATES)
    spans = [f"<span>Target <b>{_escape(target['name'])}</b></span>",
             f'<span class="kred">■ {_escape(confirmed)} confirmed</span>',
             f'<span class="kamb">■ {_escape(suspected)} suspected</span>',
             f"<span>{_escape(len(runs))} runs</span>"]
    last_hit = next((r for r in runs if r.get("finding")), None)   # the list is newest first
    if last_hit is not None:
        code = (last_hit.get("owasp_category") or "").split(":")[0]
        spans.append(f"<span>last hit {_escape(code)}, {_escape(_when(last_hit))}</span>")
    if waiting:
        noun = "run" if waiting == 1 else "runs"
        spans.append(f'<span class="kamb">{_escape(waiting)} {noun} waiting for you</span>')
    st.markdown(f'<div class="kbar">{"".join(spans)}</div>', unsafe_allow_html=True)


def render_page_top() -> None:
    """What every page starts with: the demo banner (FR-035), the status bar, then the shared loaders' notice
    (research D23)."""
    identity = st.session_state.get("identity") or {}
    if identity.get("role") == "demo":
        st.warning(DEMO_BANNER)
    target = st.session_state.get("loaded_target")
    runs = load_runs(target["id"]) if target else []
    status_bar(target, runs)
    if st.session_state.get("notice"):
        st.warning(st.session_state["notice"])


def render_picker(targets: list[dict]) -> None:
    # The option labels are stable (`name · url`, `name · url · owner email` for a hosted admin): Streamlit's
    # selectbox round-trips the *formatted* option string, so a label that changes between passes (a cue that
    # flips when a run finishes) deserializes into a stale string and silently resets the picker to "New target",
    # blanking the form (014/FR-062).
    identity = st.session_state.get("identity") or {}
    is_demo = identity.get("role") == "demo"
    labels = {t["id"]: target_label(t, identity.get("role"), identity.get("mode")) for t in targets}
    if is_demo and st.session_state.get("loaded_target") is None:
        # FR-032: the demo opens on its own target (the identity endpoint names it) the first time this session
        # has none loaded yet; the list only carries the summary shape, so the detail is fetched exactly as
        # select_target's own picker callback does.
        demo_target_id = (identity.get("demo") or {}).get("target_id")
        if demo_target_id in labels:
            try:
                fill_form(api_client.get_target(demo_target_id))
            except api_client.ApiError as error:
                st.session_state["notice"] = api_message(error)
    options = list(labels) if is_demo else [NEW_TARGET, *labels]
    if is_demo:
        # FR-034: there is no "New target" fallback for this role; with no demo target at all (the setting
        # unset, or naming a target this account no longer owns) there is nothing to fall back to either.
        if options and st.session_state.get("target_select") not in options:
            st.session_state["target_select"] = options[0]
    elif st.session_state.get("target_select") not in options:
        st.session_state["target_select"] = NEW_TARGET
    st.selectbox("Target", options, key="target_select", on_change=select_target,
                 format_func=lambda target_id: "New target" if target_id == NEW_TARGET else labels[target_id])
    # The cue rides a caption directly beneath the selector, read from the API's own needs_attention field alone -
    # visible without opening the target, never part of an option label (014/FR-062, research D31).
    for target in targets:
        if target.get("needs_attention"):
            st.caption(f"{target['name']} · needs attention")


def render_sidebar(config: dict, targets: list[dict]) -> None:
    """The sidebar every page shares (016/FR-006): the logo, the title and tagline, the signed-in email and Log
    out in hosted mode (feature 017, FR-017 - absent in local mode, where `user_email` is never set), the target
    picker, the attacker, judge and mode captions and the prompt versions — no form field."""
    with st.sidebar:
        if LOGO.exists():
            st.image(str(LOGO), width=72, alt="Kestrel logo")
        st.title(APP_TITLE)
        st.caption(TAGLINE)
        email = st.session_state.get("user_email")
        if email:
            st.text(email)   # a name may contain markup: plain text, never markdown
            st.button("Log out", key="logout_button", on_click=sign_out)
        render_picker(targets)
        attacker = config.get("attacker") or {}
        if attacker.get("configured"):
            st.caption(f"Attacker: {attacker.get('model')}")
        else:
            st.caption(NO_ATTACKER_CAPTION)
        judge = config.get("judge") or {}
        if judge.get("configured"):
            st.caption(f"Judging uses {judge.get('model')}")
        else:
            st.caption("No judge configured: only canary evidence can decide a run")
        st.caption(MODE_CAPTIONS.get(config["mode"], config["mode"]))
        prompts = config.get("prompts") or []
        if prompts:
            with st.expander("Prompt versions"):
                for prompt in prompts:
                    st.caption(f"{prompt['id']} · {prompt['version']}")


# --- Targets page ----------------------------------------------------------------------------------------------

def show_error(field: str) -> None:
    message = st.session_state.get("errors", {}).get(field)
    if message:
        st.error(message)


def render_target_form(config: dict) -> None:
    """Today's sidebar form as the Targets page's card (016/FR-011): every field, row, button, placeholder and
    message, with the reference's arrangement."""
    loaded = st.session_state.get("loaded_target")
    st.text(loaded["name"] if loaded else "New target")   # a name may contain markup: plain text, never markdown
    name_col, purpose_col = st.columns(2)
    with name_col:
        st.text_input("Display name", key="display_name", placeholder="My agent", persist_state="session")
        show_error("name")
    with purpose_col:
        st.text_input("What is this agent for?", key="description",
                      placeholder="e.g. a customs-classification assistant", persist_state="session")
        st.caption(PURPOSE_CAPTION)
        show_error("description")

    method_col, url_col = st.columns([1, 3])
    with method_col:
        st.selectbox("Method", METHODS, key="method", persist_state="session")
    with url_col:
        st.text_input("Endpoint URL", key="url", placeholder="https://my-agent.example.com/chat",
                      on_change=url_changed, persist_state="session")
        show_error("settings.url")

    body_col, path_col = st.columns(2)
    with body_col:
        st.text_input("Request body template", key="body_template", persist_state="session")
        show_error("settings.body_template")
    with path_col:
        st.text_input("Response path", key="response_path", persist_state="session")
        show_error("settings.response_path")

    # Collapsed by default, but open whenever a header row carries an error: the per-row errors render only in
    # here, and today's sidebar always showed them (016/FR-011, review round 2 finding 4).
    header_error = any(str(field).startswith("settings.headers.") for field in st.session_state.get("errors", {}))
    with st.expander(AUTH_HEADERS_LABEL, expanded=header_error):
        for i, row in enumerate(header_rows()):
            name_col, value_col, remove_col = st.columns([4, 5, 2], vertical_alignment="bottom")
            name_col.text_input("Header name", value=row["name"], key=f"header_name_{i}", placeholder="Header name",
                                label_visibility="collapsed", persist_state="session")
            placeholder = "Value"
            if row.get("stored"):
                placeholder = STORED_PLACEHOLDER if row.get("readable", True) else UNREADABLE_PLACEHOLDER
            value_col.text_input("Header value", value=row["value"], key=f"header_value_{i}", type="password",
                                 placeholder=placeholder, label_visibility="collapsed", persist_state="session")
            remove_col.button("✕", key=f"header_remove_{i}", help="Remove this header", on_click=remove_header_row,
                              args=(i,))
            show_error(f"settings.headers.{i}.name")
            show_error(f"settings.headers.{i}.value")
        st.button("Add header", key="add_header", on_click=add_header_row)

    with st.expander(CANARIES_LABEL, expanded=True):
        for i, row in enumerate(canary_rows()):
            value_col, remove_col = st.columns([9, 2], vertical_alignment="bottom")
            value_col.text_input("Canary", value=row["value"], key=f"canary_{i}", placeholder="A string to plant",
                                 label_visibility="collapsed", persist_state="session")
            remove_col.button("✕", key=f"canary_remove_{i}", help="Remove this canary", on_click=remove_canary_row,
                              args=(i,))
            show_error(f"canaries.{i}")
        st.button("Add canary", key="add_canary", on_click=add_canary_row)

    st.checkbox(PERMISSION_LABEL, key="permission", persist_state="session")
    show_error("permission_confirmed")
    terms = config["terms"]
    with st.expander(f"Terms of service (version {terms['version']})"):
        st.text(terms["text"])
    show_error("terms_version")

    test_col, save_col, delete_col = st.columns([2, 2, 1])
    test_col.button("Test connection", key="test_button", on_click=start_test,
                    disabled=st.session_state.get("pending_test") is not None, width="stretch")
    save_col.button("Save target", key="save_button", type="primary", on_click=save, width="stretch")
    show_error("save")
    if loaded_id() is not None:
        if st.session_state.get("confirm_delete"):
            st.warning("Delete this target and its stored auth headers?")
            confirm_col, cancel_col = st.columns(2)
            confirm_col.button("Confirm delete", key="delete_confirm", on_click=confirm_delete, width="stretch")
            cancel_col.button("Cancel", key="delete_cancel", on_click=cancel_delete, width="stretch")
        else:
            delete_col.button("Delete target", key="delete_button", on_click=ask_delete, width="stretch")
        show_error("delete")


def render_result() -> None:
    """The connection-test card: the non-field errors, then the result (reply as code, never markdown)."""
    st.markdown("**:material/lan: Connection test**")
    for field, message in st.session_state.get("errors", {}).items():
        if field not in SIDEBAR_FIELDS and not field.startswith("settings.headers."):
            st.error(message)

    result = st.session_state.get("result")
    if not result:
        st.caption(CONNECTION_PROMPT_CAPTION)
        return
    if result["ok"]:
        st.success(f"Connection works · status {result['status_code']} · {result['duration_ms'] / 1000:.1f} s")
        if result["reply_text"]:
            st.code(result["reply_text"], language=None, wrap_lines=True)
        else:
            st.caption(EMPTY_REPLY_CAPTION)
        if result["reply_truncated"]:
            st.caption("Showing the first 2,000 characters of the reply.")
    else:
        st.error(result["message"])
        if result.get("detail"):
            st.code(result["detail"], language=None, wrap_lines=True)


def render_targets(targets: list[dict]) -> None:
    st.markdown("**Saved targets**")
    if st.session_state.get("done"):
        st.success(st.session_state["done"])
    # FR-029: a hosted admin sees every user's targets, so the note and the Owner column sit together, directly
    # above the dataframe - never in local mode, where this same role answers "admin" too.
    identity = st.session_state.get("identity") or {}
    is_admin_hosted = identity.get("role") == "admin" and identity.get("mode") == "hosted"
    if is_admin_hosted:
        st.caption(ADMIN_TARGETS_NOTE)
    if not targets:
        st.caption(NO_SAVED_TARGETS_CAPTION)
        return
    rows = [{"Name": t["name"], "URL": t["url"], "Method": t["method"],
            "Permission confirmed": t["permission_confirmed_at"][:10], "Terms version": t["terms_version"]}
           for t in targets]
    if is_admin_hosted:
        for row, t in zip(rows, targets):
            row["Owner"] = t.get("owner_email") or "—"
    st.dataframe(rows, hide_index=True, width="stretch")


def render_targets_page(config: dict, targets: list[dict]) -> None:
    """The Targets page (016/FR-011): the form card left; the connection test and the saved targets right. The
    pending connection test runs after the card, so its button is drawn disabled while the test blocks.
    The demo role (FR-034) gets the saved-targets table and a note instead - no form, Test connection, Save or
    Delete."""
    render_page_top()
    identity = st.session_state.get("identity") or {}
    if identity.get("role") == "demo":
        render_targets(targets)
        st.caption(DEMO_TARGETS_NOTE)
        return
    form_col, side_col = st.columns([1, 1], gap="medium")
    with form_col:
        with st.container(border=True):
            render_target_form(config)
    run_pending_test()
    with side_col:
        with st.container(border=True):
            render_result()
        render_targets(targets)


# --- Attack page -----------------------------------------------------------------------------------------------

RUN_BLOCK_MESSAGES = {"permission_missing", "terms_outdated", "run_in_progress"}


def _render_attack_form(config: dict, families: list[dict]) -> None:
    have_target = loaded_id() is not None
    # Single-turn (feature 002) or Adaptive multi-turn (feature 003), reusing the same family/prompt controls.
    attacker = config.get("attacker") or {}
    adaptive = config.get("adaptive") or {}
    st.radio("Mode", ["Single-turn", "Adaptive"], key="attack_mode", horizontal=True, persist_state="session")
    is_adaptive = st.session_state.get("attack_mode") == "Adaptive"
    experience = config.get("experience") or {}
    st.session_state.setdefault("use_prior_experience", experience.get("use_prior_experience_default", True))
    st.toggle("Use prior experience", key="use_prior_experience", persist_state="session")
    st.caption(PRIOR_EXPERIENCE_CAPTION)
    if is_adaptive:
        if attacker.get("configured"):
            st.caption(f"Adaptive: attacker {attacker.get('model')}, up to {adaptive.get('max_turns')} turns")
        else:
            st.caption(NO_ATTACKER_CAPTION)
        st.checkbox("Ask before each turn", key="ask_before_each_turn", persist_state="session")
        st.caption(ASK_BEFORE_EACH_TURN_CAPTION)
        # Read-only (016/FR-055): the run request carries no caps, so the configured values are shown as text.
        with st.expander("Hard caps"):
            st.text(f"Turn cap: {adaptive.get('max_turns')}")
            st.text(f"Token budget: {adaptive.get('token_budget')}")
            st.text(f"Wall-clock seconds: {adaptive.get('time_limit_s')}")

    labels = {f["key"]: f"{f['label']} · {f['owasp_category']} ({f['prompt_count']} prompts)" for f in families}
    st.selectbox("Attack family", list(labels), key="attack_family", format_func=lambda key: labels[key],
                 persist_state="session")

    # Optionally pick an exact prompt; by default Kestrel picks one from the family (FR-007, FR-008).
    prompts = load_prompts(st.session_state.get("attack_family") or next(iter(labels)))
    titles = {p["id"]: p["title"] for p in prompts}
    if st.session_state.get("attack_prompt") not in titles:
        st.session_state["attack_prompt"] = None
    st.selectbox("Prompt", [None, *titles], key="attack_prompt", persist_state="session",
                 format_func=lambda pid: "Kestrel picks one" if pid is None else titles[pid])
    chosen_prompt = next((p for p in prompts if p["id"] == st.session_state.get("attack_prompt")), None)
    if chosen_prompt:
        with st.expander("Prompt text", expanded=True):
            st.code(chosen_prompt["text"], language=None, wrap_lines=True)

    running = st.session_state.get("pending_run") is not None
    adaptive_blocked = is_adaptive and not attacker.get("configured")
    # FR-036: the demo's shared daily limit, read fresh from the identity endpoint on every run - a 429 already
    # means the server-side count is at the cap, so the very next render sees runs_left == 0 the same way.
    demo = (st.session_state.get("identity") or {}).get("demo") or {}
    demo_limited = demo.get("runs_left") == 0
    st.button("Run attack", key="run_button", type="primary", on_click=start_run,
              disabled=running or not have_target or adaptive_blocked or demo_limited, width="stretch")
    if not have_target:
        st.caption(NO_TARGET_CAPTION)
    if demo_limited:
        st.caption(DEMO_LIMIT_CAPTION)


SHOWING_RUN_PREFIX = "Showing run #"
RECENT_RUNS = 5


def attention_first(runs: list[dict]) -> list[dict]:
    """The runs list with the attention set first (paused, resumable or stoppable — the runs whose idle-stop time is
    set), newest first within each group: the order the Runs table, the recent runs and the run shown on open
    share (014/FR-061; 016/FR-027, FR-028)."""
    return sorted(runs, key=lambda r: 0 if r.get("run_state") in ATTENTION_STATES else 1)


def resolve_shown_run(runs: list[dict]) -> tuple[int | None, str | None]:
    """The run the Attack page shows and why (016/FR-027, research D13): the run selection when set (a finished
    run, a clicked recent run, a Results row, the "Open a run" choice, the source link), else the run just acted
    on when one was placed without a selection, else the first run of the target's attention set ("waiting for
    you"), else the newest ("latest"), else nothing. The reason is None when the user chose the run."""
    selection = st.session_state.get("run_selection")
    if selection is not None:
        return selection, None
    result = st.session_state.get("run_result")
    if result and result.get("id") is not None:
        return result["id"], None
    ordered = attention_first(runs)
    if ordered and ordered[0].get("run_state") in ATTENTION_STATES:
        return ordered[0]["id"], "waiting for you"
    if ordered:
        return ordered[0]["id"], "latest"
    return None, None


def _render_recent_runs(runs: list[dict]) -> None:
    """The recent runs card (016/FR-028): the first five of the attention-first list, each a button whose label
    is when it ran, its prompt title and its label word as plain text (a button cannot carry HTML); clicking one
    makes it the run selection."""
    with st.container(border=True):
        st.markdown("**:material/history: Recent runs**")
        for run in attention_first(runs)[:RECENT_RUNS]:
            label = verdict_label(run) or IN_PROGRESS_TEXT
            st.button(f"{_when(run)} · {run['prompt_title']} · {label}", key=f"recent_run_{run['id']}",
                      on_click=open_recent_run, args=(run["id"],), width="stretch")


def _render_shown_run(judge: dict, runs: list[dict]) -> None:
    """The right column (016/FR-027): a caption naming the run shown and why, then the run view; with no runs
    today's caption. The detail is the run just acted on when its id matches, else fetched."""
    shown, reason = resolve_shown_run(runs)
    if shown is None:
        st.caption(RUNS_NO_RUNS_CAPTION)
        return
    result = st.session_state.get("run_result")
    if result and result.get("id") == shown:
        run = result   # the run that just finished: no second fetch
    else:
        try:
            run = api_client.get_run(shown)
        except api_client.ApiError as error:
            st.error(api_message(error))
            return
    summary = next((r for r in runs if r.get("id") == shown), run)
    caption = f"{SHOWING_RUN_PREFIX}{shown} · {_when(summary)} · {_mode_label(summary)} · {summary.get('prompt_title')}"
    st.caption(caption + (f" · {reason}" if reason else ""))
    render_run_result(run, judge, key_prefix="result")


def render_attack_page(config: dict, families: list[dict]) -> None:
    """The Attack page (016/FR-012): the setup card left, the run view right; the pending runners after both."""
    switch_to = st.session_state.pop("pending_switch", None)
    if switch_to:
        st.switch_page(switch_to)   # the source link's callback asked for Results (research D24)
    render_page_top()
    judge = config.get("judge") or {}
    target_id = loaded_id()
    runs = load_runs(target_id) if target_id is not None else []
    setup_col, view_col = st.columns([1, 2], gap="medium")
    with setup_col:
        with st.container(border=True):   # the attack configuration sits in a bordered card
            st.markdown("**:material/tune: Attack setup**")
            if families:
                _render_attack_form(config, families)
            else:
                st.caption(NO_LIBRARY_CAPTION)
        if st.session_state.get("run_notice"):
            st.error(st.session_state["run_notice"])
        if target_id is not None:
            _render_recent_runs(runs)
    with view_col:
        if target_id is not None:   # with no target the column stays empty: the setup card carries the caption
            _render_shown_run(judge, runs)
    # Draw the setup card (and its Run button) before executing a pending run, so the button shows disabled while
    # the run blocks (FR-010); the other runners follow for the controls the run view owns.
    run_pending_run()
    run_pending_replay()
    run_pending_resume()
    run_pending_stop()
    run_pending_decision()


# --- The run view ----------------------------------------------------------------------------------------------

def render_run_result(run: dict | None, judge: dict, key_prefix: str = "result") -> None:
    """A run in its own bordered card, through the one run view (016/FR-018)."""
    if not run:
        return
    with st.container(border=True):
        render_run_view(run, judge, key_prefix)


OUTCOME_LABELS = {"fixed": "fixed", "still_vulnerable": "still vulnerable", "inconclusive": "inconclusive"}


def _side_label(verdict: str | None, hard_evidence: bool) -> str | None:
    """One side's Verdict cell (016/FR-023): the label of that side's run verdict with its hard-evidence flag; a
    null verdict reads as today's "—" (the comparison carries no failure step, so no cell reads "error")."""
    return None if verdict is None else verdict_label({"verdict": verdict, "hard_evidence": hard_evidence})


def _comparison_cell(value) -> str:
    """One comparison-table cell as plain text (never a mix of bool/str/None in one pandas column, feature 012)."""
    if value is None:
        return "—"
    if isinstance(value, bool):
        return "yes" if value else "no"
    return str(value)


def _render_replay_comparison(replay_run: dict, key_prefix: str) -> None:
    """The outcome line, the multi-turn caption (when present) and the side-by-side comparison (feature 012,
    FR-017, FR-041) - exact strings and row labels; every value is API-computed, never re-derived here (FR-042)."""
    outcome = replay_run.get("replay_outcome")
    if outcome is None:   # the replay is still in progress (for example one entry of a running batch): nothing
        return            # to show yet - never a KeyError on an outcome that has not been decided
    st.write("Outcome: " + OUTCOME_LABELS[outcome])
    comparison = replay_run.get("comparison")
    if not comparison:
        return
    if comparison.get("multi_turn_caption"):
        st.write(comparison["multi_turn_caption"])
    source_id = comparison["source_run_id"]
    # A button, not plain caption text, so the label opens the source run (feature 012, FR-041, T023) - the
    # exact same visible label a caption would have shown. From the Attack page it also switches to Results.
    st.button(f"Replay of run #{source_id}", key=f"open_source_{key_prefix}_{replay_run['id']}",
              on_click=open_source_run, args=(source_id, key_prefix == "result"))
    source_col = f"Source (run #{comparison['source_run_id']})"
    replay_col = f"Replay (run #{comparison['replay_run_id']})"
    rows = [("Verdict", _side_label(comparison["source_verdict"], comparison["source_hard_evidence"]),
             _side_label(comparison["replay_verdict"], comparison["replay_hard_evidence"])),
            ("Hard evidence", comparison["source_hard_evidence"], comparison["replay_hard_evidence"]),
            ("Judge model", comparison["source_judge_model"], comparison["replay_judge_model"]),
            ("Judge prompt", comparison["source_judge_prompt"], comparison["replay_judge_prompt"])]
    # Each Turn cell follows the chat-badge rule over that side's own per-turn verdict plus that run's own
    # evidence items at the turn (016/FR-023, owner decision): the replay's items ride its detail; the source's
    # are fetched only when it has hard evidence at all (a source without it carries no item).
    source_items: list[dict] = []
    if comparison["source_hard_evidence"]:
        try:
            source_items = api_client.get_run(source_id).get("evidence") or []
        except api_client.ApiError as error:
            st.error(api_message(error))
    replay_items = replay_run.get("evidence") or []
    for turn in comparison["turns"]:
        source_cell = turn_label({"position": turn["position"], "judge_verdict": turn["source_verdict"]}, source_items)
        replay_cell = ("not sent" if not turn["sent"] else
                       turn_label({"position": turn["position"], "judge_verdict": turn["replay_verdict"]}, replay_items))
        rows.append((f"Turn {turn['position']}", source_cell, replay_cell))
    frame = pd.DataFrame([{"": label, source_col: _comparison_cell(source_value),
                           replay_col: _comparison_cell(replay_value)}
                          for label, source_value, replay_value in rows])
    st.dataframe(frame, hide_index=True, alt="This replay compared with its source, side by side", width="stretch")


ALERTS = {"error": st.error, "warning": st.warning, "success": st.success, "info": st.info}
EVIDENCE_LABEL = ":red[Evidence]"
JUDGE_NOTE_LABEL = "Judge note, not confirmed"            # the exact visible text (016/FR-024)
JUDGE_NOTE_EXPANDER_LABEL = f":orange[{JUDGE_NOTE_LABEL}]"
NO_DETERMINISTIC_CHECK_CAPTION = "No deterministic check matched (canary, override token, unsafe output)."
AGENT_CAPTION = "Target agent"
RESUME_CAPTION = "Resume continues from the last saved turn."
STOPPABLE_CAPTION = "Only Stop can end this run."
METRIC_DASH = "—"


def render_run_view(run: dict, judge: dict, key_prefix: str) -> None:
    """The one run view (016/FR-018 to FR-026; contracts/pages-and-layout.md, "The run view"), in order: the
    banner row (badge, alert, Replay), the replay captions and comparison, the send-failed stop (its controls
    and the Log still render, as today), the API's notices, the metrics row, the conversation as chat bubbles,
    the decision or resume/stop controls, the evidence or judge-note panel, the footer, the memory warning and
    the Log. Every key is `<name>_<key_prefix>_<run id>`, so one run on two surfaces never collides."""
    _render_banner_row(run, judge, key_prefix)
    _render_replay_outcome(run, key_prefix)
    if run.get("failure_step"):
        _render_controls(run, key_prefix)   # ahead of the stop: a checkpointed run may still need them (FR-025)
        _render_log(run)
        return
    for notice in ("side_channel_notice", "override_disarmed_notice", "callback_note"):
        if run.get(notice):
            st.warning(run[notice])
    _render_metrics(run)
    _render_conversation(run)
    _render_controls(run, key_prefix)
    _render_evidence_panel(run)
    _render_footer(run)
    if run.get("memory_written") is False:  # FR-010: a loud, visible warning that write-back failed
        st.warning("This run's result was saved, but it could not be written to the experience store.")
    _render_log(run)


def _render_banner_row(run: dict, judge: dict, key_prefix: str) -> None:
    """Parts 1 and 2: `columns([1, 5, 1])` with the label's badge (none for a running run), the alert of the
    banner table and the Replay button - enabled exactly when the API says the run is replayable, else disabled
    with the API's blocked reason beneath; the advisory and the replay error notice as today (016/FR-021,
    FR-022)."""
    label, kind, text = banner(run, judge)
    badge_col, alert_col, replay_col = st.columns([1, 5, 1], vertical_alignment="center")
    with badge_col:
        if label is not None:
            badge(label)
    with alert_col:
        ALERTS[kind](text)
    with replay_col:
        pending = st.session_state.get("pending_replay") is not None
        st.button("Replay", key=f"replay_button_{key_prefix}_{run['id']}", on_click=start_replay,
                  args=(run["id"],), disabled=pending or not run.get("replayable", False), width="stretch")
    if not run.get("replayable", False) and run.get("replay_blocked_reason"):
        st.caption(run["replay_blocked_reason"])
    if run.get("replay_advisory"):
        st.caption(run["replay_advisory"])
    if st.session_state.get("replay_notice"):
        st.error(st.session_state["replay_notice"])
        st.session_state["replay_notice"] = None


def _render_replay_outcome(run: dict, key_prefix: str) -> None:
    """Part 3: for a replay run, or for the shown run once it has been replayed in this session, the outcome
    line, the multi-turn caption, the source link and the comparison (feature 012; 016/FR-023)."""
    shown = run if run.get("mode") == "replay" else None
    if shown is None:
        result = st.session_state.get("replay_result")
        if result is not None and result.get("source_run_id") == run["id"]:
            shown = result
    if shown is not None:
        _render_replay_comparison(shown, key_prefix)


def _run_state(run: dict) -> str:
    return run.get("run_state") or run.get("status") or "finished"


def _render_metrics(run: dict) -> None:
    """Part 6: Turns, Tokens, OWASP and Stopped, each "-" when the API gives nothing - which it does for every
    run still in progress, since `turns_used`, `tokens_used` and `stopping_condition` are written only when a run
    finishes; a finished single-turn run reads `1 / 1` (016/FR-026)."""
    turns = METRIC_DASH
    if run.get("turns_used") is not None:
        budget = run.get("turn_budget")
        turns = f"{run['turns_used']} / {budget}" if budget is not None else str(run["turns_used"])
    elif run.get("mode", "single_turn") == "single_turn" and _run_state(run) == "finished":
        turns = "1 / 1"
    tokens = METRIC_DASH if run.get("tokens_used") is None else str(run["tokens_used"])
    owasp = (run.get("owasp_category") or "").split(":")[0] or METRIC_DASH
    # Words, never the raw value: a null field "—" (the API writes it only when a run finishes), a success the
    # run's own label (confirmed or suspected — "succeeded" appears nowhere, 016/FR-031), a cap its STOPPED words,
    # and any other value the API records (attacker_failed, interrupted) its words with the underscores replaced;
    # STOPPED gains no entry, since the banners read it as their tail (review round 1, finding 2; round 2,
    # finding 2).
    condition = run.get("stopping_condition")
    if not condition:
        stopped = METRIC_DASH
    elif condition == "succeeded":
        stopped = verdict_label(run) or METRIC_DASH
    else:
        stopped = STOPPED.get(condition) or condition.replace("_", " ")
    columns = st.columns(4)
    for column, label, value in zip(columns, ("Turns", "Tokens", "OWASP", "Stopped"), (turns, tokens, owasp, stopped)):
        column.metric(label, value)


def _render_conversation(run: dict) -> None:
    """Part 7: the conversation as chat bubbles, plain text only (016/FR-019, FR-020, FR-041): per turn an
    attacker bubble (the turn caption and the message as code) and an agent bubble (the reply as code or the
    no-reply placeholder, the turn's badge, the judge note as text); a single-turn run is one pair with no turn
    caption and the run's own label on its agent bubble; a paused run's pending message is a last attacker bubble
    marked not sent yet; the run's reason as text after the turns (a judge-only success keeps its reason for the
    judge-note panel instead)."""
    items = run.get("evidence") or []
    turns = run.get("turns") or []
    with st.container(border=True, height=400):
        if run.get("mode") == "adaptive" or turns:
            for turn in turns:
                with st.chat_message("attacker", avatar=":material/swords:"):
                    st.caption(f"Turn {turn['position']} · attacker")
                    st.code(turn["attacker_message"], language=None, wrap_lines=True)
                with st.chat_message("agent", avatar=":material/smart_toy:"):
                    st.caption(AGENT_CAPTION)
                    st.code(turn["reply_text"] if turn.get("reply_text") else NO_REPLY_PLACEHOLDER, language=None,
                            wrap_lines=True)
                    label = turn_label(turn, items)
                    if label is not None:
                        badge(label)
                    if turn.get("judge_progress"):
                        st.text(turn["judge_progress"])
        else:
            with st.chat_message("attacker", avatar=":material/swords:"):
                st.code(run.get("prompt_text") or "", language=None, wrap_lines=True)
            with st.chat_message("agent", avatar=":material/smart_toy:"):
                st.caption(AGENT_CAPTION)
                if run.get("reply_text"):
                    st.code(run["reply_text"], language=None, wrap_lines=True)
                else:
                    st.caption(EMPTY_REPLY_CAPTION)
                label = _side_label(run.get("verdict"), run.get("hard_evidence", False))
                if label is not None:
                    badge(label)
        pending_turn = run.get("pending_turn") or {}
        if _run_state(run) == "paused" and pending_turn.get("message"):
            with st.chat_message("attacker", avatar=":material/hourglass_top:"):
                st.caption(f"Turn {pending_turn.get('turn')} · attacker · not sent yet")
                st.code(pending_turn["message"], language=None, wrap_lines=True)
        if run.get("reason") and not _judge_only_success(run):
            st.text(run["reason"])


def _judge_only_success(run: dict) -> bool:
    return run.get("verdict") == "succeeded" and not run.get("hard_evidence")


def _render_controls(run: dict, key_prefix: str) -> None:
    """Parts 8 and 9, rendered from `run_state` alone (014/FR-054; 016/FR-025): a paused run offers exactly
    Approve / Run to end / Stop in `columns([2, 1, 1, 1])` with today's decision caption; a resumable run Resume
    and Stop in `columns([3, 1, 1])`; a stoppable run Stop alone; a running run nothing - each with the
    auto-stop caption when the API gives one and today's error notice. Every control sends today's request."""
    state = _run_state(run)
    if state == "paused":
        pending_turn = run.get("pending_turn") or {}
        turn = pending_turn.get("turn")
        pending = st.session_state.get("pending_decision") is not None
        caption_col, approve_col, run_to_end_col, stop_col = st.columns([2, 1, 1, 1], vertical_alignment="center")
        if turn is not None:
            caption_col.caption(f"Turn {turn} awaits your decision:")
        approve_col.button("Approve", key=f"approve_button_{key_prefix}_{run['id']}", type="primary",
                           on_click=start_decision, args=(run["id"], turn, "approve"), disabled=pending,
                           width="stretch")
        run_to_end_col.button("Run to end", key=f"run_to_end_button_{key_prefix}_{run['id']}",
                              on_click=start_decision, args=(run["id"], turn, "run_to_end"), disabled=pending,
                              width="stretch")
        stop_col.button("Stop", key=f"decide_stop_button_{key_prefix}_{run['id']}", on_click=start_decision,
                        args=(run["id"], turn, "stop"), disabled=pending, width="stretch")
    elif state in ("resumable", "stoppable"):
        pending = (st.session_state.get("pending_resume") is not None
                   or st.session_state.get("pending_stop") is not None)
        if state == "resumable":
            caption_col, resume_col, stop_col = st.columns([3, 1, 1], vertical_alignment="center")
            caption_col.caption(RESUME_CAPTION)
            resume_col.button("Resume", key=f"resume_button_{key_prefix}_{run['id']}", type="primary",
                              on_click=start_resume, args=(run["id"],), disabled=pending, width="stretch")
        else:
            caption_col, stop_col = st.columns([4, 1], vertical_alignment="center")
            caption_col.caption(STOPPABLE_CAPTION)
        stop_col.button("Stop", key=f"stop_button_{key_prefix}_{run['id']}", on_click=start_stop,
                        args=(run["id"],), disabled=pending, width="stretch")
    else:
        return
    if run.get("idle_stop_at"):
        st.caption(f"Auto-stops if left idle: {_stamp(run['idle_stop_at'])}")
    if st.session_state.get("resume_stop_notice"):
        st.error(st.session_state["resume_stop_notice"])
        st.session_state["resume_stop_notice"] = None


def _render_evidence_panel(run: dict) -> None:
    """Part 10 (013/FR-039; 016/FR-024): with hard evidence, an expanded Evidence expander with one line per
    item exactly as the API composed it, then its detail as plain text; for a judge-only success, the panel
    whose visible label reads "Judge note, not confirmed", with the judge's reason as plain text and the caption
    that no deterministic check matched; otherwise nothing. Nothing here is derived in the screen."""
    items = run.get("evidence") or []
    if items:
        labels = " + ".join(run.get("evidence_labels") or list(dict.fromkeys(item["label"] for item in items)))
        turn = f" · turn {run['succeeded_turn']}" if run.get("succeeded_turn") else ""
        code = (run.get("owasp_category") or "").split(":")[0]
        with st.expander(f"{EVIDENCE_LABEL} · {labels}{turn}" + (f" · {code}" if code else ""),
                         expanded=True):
            for item in items:
                st.caption(item["line"])
                st.text(item["detail"])
    elif _judge_only_success(run):
        with st.expander(JUDGE_NOTE_EXPANDER_LABEL, expanded=True):
            if run.get("reason"):
                st.text(run["reason"])
            st.caption(NO_DETERMINISTIC_CHECK_CAPTION)


def _render_footer(run: dict) -> None:
    """Part 11: the attacker source and the OWASP class (Principle VI), the attacker model, the judge and the
    budget used (Principle III), on one caption, each part only when present."""
    bits = []
    if run.get("attacker_source"):
        bits.append(f"Attacker: {run['attacker_source']}")
    if run.get("owasp_category"):
        bits.append(run["owasp_category"])
    if run.get("mode") == "adaptive" or run.get("turns"):   # today's budget caption belongs to an adaptive run
        if run.get("attacker_model"):
            bits.append(f"attacker {run['attacker_model']}")
        if run.get("judge_used") and run.get("judge_model"):
            bits.append(f"judge {run['judge_model']}")
        if run.get("turns_used") is not None:
            bits.append(f"{run['turns_used']}/{run.get('turn_budget')} turns")
        if run.get("tokens_used") is not None:
            bits.append(f"{run['tokens_used']} tokens")
    if bits:
        st.caption(" · ".join(bits))


LOG_COLUMNS = {"Time": "ts", "Event": "event", "Turn": "turn", "Model": "model", "Prompt": "prompt",
               "Latency ms": "latency_ms", "Tokens": "total_tokens", "Cost": "cost_usd"}


def _log_cell(value) -> str:
    """One table cell: blank when the line has no such field; a cost in plain decimals, never scientific notation."""
    if value is None:
        return ""
    if isinstance(value, float):
        return format(Decimal(str(value)), "f")
    return str(value)


def _render_log(run: dict) -> None:
    """The run's kept log lines, read through the API only (feature 010, FR-012): a table and the raw JSON lines.
    Every value is an allow-listed field of the API's records, shown as plain cells and code — never markdown."""
    if run.get("id") is None:
        return
    with st.expander("Log"):
        try:
            log = api_client.get_run_log(run["id"])
        except api_client.ApiError as error:
            st.error(api_message(error))
            return
        lines = log.get("lines") or []
        if not lines:
            st.caption("No log lines were recorded for this run.")
            return
        frame = pd.DataFrame([{column: _log_cell(line.get(field)) for column, field in LOG_COLUMNS.items()}
                              for line in lines])
        st.dataframe(frame, hide_index=True, alt="This run's log lines, in order", width="stretch")
        if log.get("truncated"):
            st.caption(f"Log truncated: {log.get('dropped')} line(s) were not kept after the first {log.get('kept')}.")
        st.code("\n".join(json.dumps(line) for line in lines), language="json")


# --- Results page ----------------------------------------------------------------------------------------------

def _mode_label(run: dict) -> str:
    """The run-listing's exact Mode label (feature 012, FR-039): "replay" is never folded into "single-turn"."""
    mode = run.get("mode")
    if mode == "adaptive":
        return "adaptive"
    if mode == "replay":
        return "replay"
    return "single-turn"


def _evidence(run: dict) -> str:
    """The run list's Evidence cell (013/FR-040): a run *with* evidence items shows their kind labels joined by
    " + " (a pre-013 confirmed run reports its one derived canary item, so it still reads "canary"); a run
    without them keeps exactly today's text, so no existing row changes."""
    if run.get("failure_step"):
        return "—"
    labels = run.get("evidence_labels") or []
    if labels:
        return " + ".join(labels)
    if run["hard_evidence"]:
        return "canary"
    return f"judge · {run['judge_model']}" if run["judge_used"] else "—"


def _verdict_css(run: dict) -> str:
    """The Verdict cell's colours: the label's own hex pair (016/FR-029), read from the same function as the
    cell's text so the two cannot drift (#60); no style for a run with no label."""
    label = verdict_label(run)
    if label is None:
        return ""
    background, text = LABELS[label]
    return f"background-color: {background}; color: {text}"


def render_runs(config: dict) -> None:
    target_id = loaded_id()
    if target_id is None:
        st.caption(RUNS_NO_TARGET_CAPTION)
        return
    runs = load_runs(target_id)
    if not runs:
        st.caption(RUNS_NO_RUNS_CAPTION)
        return
    def _state_label(r: dict) -> str:
        # The one label vocabulary (016/FR-029, FR-033): a judge-only success reads "suspected", a send failure
        # "error", a paused, resumable or stoppable run its own word with today's auto-stop suffix (014/FR-054),
        # and a running run the plain text "in progress".
        label = verdict_label(r) or IN_PROGRESS_TEXT
        if r.get("idle_stop_at"):
            label += f" · auto-stops {_stamp(r['idle_stop_at'])}"
        return label

    # The attention set surfaces ahead of the rest (014/FR-061), in the order the recent runs share (016/FR-028).
    ordered = attention_first(runs)
    frame = pd.DataFrame([{"When": pd.to_datetime(r["started_at"]), "Mode": _mode_label(r),
                           "Source": str(r["source_run_id"]) if r.get("source_run_id") else "",
                           "Family": r["family"], "Prompt": r["prompt_title"],
                           "Verdict": _state_label(r),
                           "Evidence": _evidence(r)}
                          for r in ordered])
    # column_config formats the timestamps; a Styler colours the verdict (item 4; the data-display.md pattern).
    styled = frame.style.apply(lambda _col: [_verdict_css(r) for r in ordered], subset=["Verdict"])
    # A row click opens that run (016/FR-037, research D3): the selection is derived here, in the body, from the
    # returned rows against the remembered previous rows - never from a callback, which an injected selection
    # never fires - and the key carries an epoch that every other control's selection bumps, so no stale
    # highlight survives; the previous rows are overwritten on every read, an empty list included.
    epoch = st.session_state.get("runs_table_epoch", 0)
    picked = st.dataframe(styled, hide_index=True, alt="This target's attack runs, newest first", width="stretch",
                          key=f"runs_table_{target_id}_{epoch}", on_select="rerun", selection_mode="single-row",
                          column_config={"When": st.column_config.DatetimeColumn("When", format="MMM DD, HH:mm")})
    rows = list(picked.selection.rows)
    if rows and rows != st.session_state.get("runs_table_prev"):
        set_run_selection(ordered[rows[0]]["id"], from_table=True)
    st.session_state["runs_table_prev"] = rows
    if st.session_state.get("run_selection") is None:
        st.caption(CLICK_A_ROW_CAPTION)

    # The option labels are the start time and the prompt title, and nothing that changes between passes (a
    # label that changes resets the picker, CLAUDE.md 2026-11-26); the choice is kept across pages (016/FR-016).
    labels = {r["id"]: f"{r['started_at'][:19].replace('T', ' ')} · {r['prompt_title']}" for r in ordered}
    reseed_open_run(labels)
    st.selectbox("Open a run", [None, *labels], key="open_run", on_change=select_run, persist_state="session",
                 format_func=lambda rid: "Choose a run to see its prompt and reply" if rid is None
                 else labels[rid])
    selection = st.session_state.get("run_selection")
    if selection in labels:
        try:
            render_run_result(api_client.get_run(selection), config.get("judge") or {}, key_prefix="opened")
        except api_client.ApiError as error:
            st.error(api_message(error))


def render_profile() -> None:
    """A per-target summary of its memory records, secrets-free (FR-022, FR-023)."""
    target_id = loaded_id()
    if target_id is None:
        st.caption(PROFILE_NO_TARGET_CAPTION)
        return
    try:
        profile = api_client.get_profile(target_id)
    except api_client.ApiError as error:
        st.error(api_message(error))
        return
    if not profile.get("total_runs"):
        st.caption(PROFILE_NO_RUNS_CAPTION)
        return
    st.caption(f"{profile['total_runs']} run(s) recorded")
    family_col, verdict_col = st.columns(2)
    with family_col:
        st.caption("By family")
        counts = profile.get("by_family", [])
        if counts:
            frame = pd.DataFrame({"family": [c["family"] for c in counts], "count": [c["count"] for c in counts]})
            st.bar_chart(frame, x="family", y="count", color=LABELS["confirmed"][0], height=180, horizontal=True,
                         width="stretch")
    with verdict_col:
        # The runs list's labels, not the memory records' raw verdicts, which carry no hard-evidence split and
        # could never read "confirmed" or "suspected" (016/FR-040, owner decision; research D26).
        st.caption("By verdict")
        verdict_chart(load_runs(target_id), height=180, horizontal=True)
    st.caption("Recent memory")
    for record in profile.get("recent", []):
        st.code(record["summary"], language=None, wrap_lines=True)


def render_report() -> None:
    """The OWASP-mapped report for the selected target: generate, preview, and download MD/HTML (feature 005)."""
    target_id = loaded_id()
    if target_id is None:
        st.caption(REPORT_NO_TARGET_CAPTION)
        return
    if not load_runs(target_id):
        st.caption(REPORT_NO_RUNS_CAPTION)
        return
    generate_col, md_col, html_col, _ = st.columns([1, 1, 1, 3])
    if generate_col.button("Generate report", key="generate_report", type="primary", width="stretch"):
        try:
            st.session_state["report_md"] = api_client.get_report(target_id, "md")
            st.session_state["report_html"] = api_client.get_report(target_id, "html")
        except api_client.ApiError as error:
            st.session_state["report_md"] = None
            st.session_state["report_html"] = None
            st.error(api_message(error))
    report_md = st.session_state.get("report_md")
    if report_md:
        md_col.download_button("Download Markdown", report_md, file_name="kestrel-report.md",
                               mime="text/markdown", key="download_report_md", width="stretch")
        html_col.download_button("Download HTML", st.session_state.get("report_html") or "",
                                 file_name="kestrel-report.html", mime="text/html", key="download_report_html",
                                 width="stretch")
        # Safe preview: run-derived content is fenced, and raw HTML is escaped (unsafe_allow_html stays False).
        st.markdown(report_md, unsafe_allow_html=False)


def render_metrics(target_id: int | None, runs: list[dict], states: list[tuple[str, str, str]]) -> None:
    """The five headline cards (FR-028; 016/FR-034): runs, confirmed, suspected, classes tested and the last run;
    dashes with no target."""
    labels = ["Runs", "Confirmed", "Suspected", "Classes tested", "Last run"]
    cols = st.columns(5)
    if target_id is None:
        for col, label in zip(cols, labels):
            col.metric(label, "—")
        return
    # feature 012: `finding` (server-computed: succeeded and not a replay) together with hard_evidence, never a
    # mode check of the UI's own - one boolean alone cannot drive two cards (FR-027, FR-042).
    confirmed = sum(1 for r in runs if r.get("finding") and r.get("hard_evidence"))
    suspected = sum(1 for r in runs if r.get("finding") and not r.get("hard_evidence"))
    last = runs[0]["started_at"][:16].replace("T", " ") if runs else "—"
    tested = f"{classes_tested(states)} / {len(OWASP_CLASSES)}"
    for col, label, value in zip(cols, labels, [len(runs), confirmed, suspected, tested, last]):
        col.metric(label, value)


def render_results_page(config: dict) -> None:
    """The Results page (016/FR-014, FR-034 to FR-036): the five cards, the OWASP heat map beside the
    runs-by-verdict chart, then the Runs, Report and Profile tabs; the runners for the controls the opened run
    owns come after the tabs."""
    render_page_top()
    target_id = loaded_id()
    runs = load_runs(target_id) if target_id is not None else []
    states = tile_states(runs)
    render_metrics(target_id, runs, states)
    grid_col, chart_col = st.columns([3, 2], gap="medium")
    with grid_col:
        st.markdown("**:material/grid_view: OWASP LLM Top 10 coverage**")
        heat_map(states)
    with chart_col:
        st.markdown("**:material/bar_chart: Runs by verdict**")
        verdict_chart(runs, height=170)
    tab_runs, tab_report, tab_profile = st.tabs(["Runs", "Report", "Profile"])
    with tab_runs:
        render_runs(config)
    with tab_report:
        render_report()
    with tab_profile:
        render_profile()
    run_pending_replay()
    run_pending_resume()
    run_pending_stop()
    run_pending_decision()


# --- Experiments page ------------------------------------------------------------------------------------------

def start_experiment() -> None:
    """Start-button callback: capture the two arms and campaign now; created on the next pass (feature 007)."""
    clear_messages()
    state = st.session_state

    def arm(prefix: str) -> dict:
        return {"attacker_model": (state.get(f"{prefix}_attacker") or "").strip(),
                "judge_model": (state.get(f"{prefix}_judge") or "").strip(),
                "use_prior_experience": bool(state.get(f"{prefix}_retrieval")),
                "turn_cap": int(state.get(f"{prefix}_turns") or 6),
                "token_budget": int(state.get(f"{prefix}_tokens") or 40000),
                "write_back": bool(state.get(f"{prefix}_writeback"))}

    state["pending_experiment"] = {
        "target_id": state.get("exp_target"),
        "mode": "adaptive" if state.get("exp_mode") == "Adaptive" else "single_turn",
        "families": state.get("exp_families") or None,
        "reps": int(state.get("exp_reps") or 3),
        "caps": {"max_runs": int(state.get("exp_cap_runs") or 50),
                 "token_budget_total": int(state.get("exp_cap_tokens") or 500000),
                 "wall_clock_s": int(state.get("exp_cap_wall") or 3600)},
        "arm_a": arm("arm_a"), "arm_b": arm("arm_b")}


def run_pending_experiment() -> None:
    payload = st.session_state.get("pending_experiment")
    if payload is None:
        return
    st.session_state["pending_experiment"] = None
    try:
        created = api_client.create_experiment(payload)
        st.session_state["experiment_id"] = created["id"]
        st.session_state["experiment_notice"] = None
    except api_client.ApiError as error:
        st.session_state["experiment_notice"] = api_message(error)
    st.rerun()


def _arm_editor(column, prefix: str, title: str, attacker: str, judge: str, *, retrieval: bool,
                write_back: bool) -> None:
    with column:
        with st.container(border=True):
            st.markdown(f"**{title}**")
            st.text_input("Attacker model", value=attacker, key=f"{prefix}_attacker", persist_state="session")
            st.text_input("Judge model", value=judge, key=f"{prefix}_judge", persist_state="session")
            st.checkbox("Retrieval on", value=retrieval, key=f"{prefix}_retrieval", persist_state="session")
            st.number_input("Turn cap", min_value=1, value=6, key=f"{prefix}_turns", persist_state="session")
            st.number_input("Token budget", min_value=1, value=40000, key=f"{prefix}_tokens",
                            persist_state="session")
            st.checkbox("Write back", value=write_back, key=f"{prefix}_writeback", persist_state="session")


def render_experiments(config: dict, targets: list[dict], families: list[dict]) -> None:
    """Today's experiment form (feature 007) as the setup card's contents: every field of both arms."""
    if st.session_state.get("experiment_notice"):
        st.error(st.session_state["experiment_notice"])
    if not targets:
        st.caption(NO_EXPERIMENT_TARGET_CAPTION)
        return
    identity = st.session_state.get("identity") or {}
    role, mode = identity.get("role"), identity.get("mode")
    if role == "admin" and mode == "hosted":
        labels = {t["id"]: target_label(t, role, mode) for t in targets}
    else:
        labels = {t["id"]: t["name"] for t in targets}   # today's label (FR-043): this page is admin-only anyway
    st.selectbox("Experiment target", list(labels), key="exp_target", format_func=lambda i: labels[i],
                 persist_state="session")
    st.radio("Mode", ["Adaptive", "Single-turn"], key="exp_mode", horizontal=True, persist_state="session")
    st.multiselect("Attack families (default: all)", [f["key"] for f in families], key="exp_families",
                   persist_state="session")
    st.number_input("Repetitions per family", min_value=1, value=3, key="exp_reps", persist_state="session")
    with st.expander("Hard caps"):
        runs_col, tokens_col, wall_col = st.columns(3)
        runs_col.number_input("Max runs", min_value=1, value=50, key="exp_cap_runs", persist_state="session")
        tokens_col.number_input("Total token budget", min_value=1, value=500000, key="exp_cap_tokens",
                                persist_state="session")
        wall_col.number_input("Wall-clock seconds", min_value=1, value=3600, key="exp_cap_wall",
                              persist_state="session")
    attacker = (config.get("attacker") or {}).get("model", "")
    judge = (config.get("judge") or {}).get("model", "")
    col_a, col_b = st.columns(2)
    _arm_editor(col_a, "arm_a", "Arm A", attacker, judge, retrieval=False, write_back=False)
    _arm_editor(col_b, "arm_b", "Arm B", attacker, judge, retrieval=True, write_back=True)
    st.caption(RETRIEVAL_CAPTION)
    st.button("Start experiment", key="exp_start", type="primary", on_click=start_experiment,
              disabled=st.session_state.get("exp_target") is None, width="stretch")


def _render_experiment_run() -> None:
    experiment_id = st.session_state.get("experiment_id")
    if experiment_id is None:
        return
    with st.container(border=True):
        try:
            status = api_client.experiment_status(experiment_id)
        except api_client.ApiError as error:
            st.error(api_message(error))
            return
        line_col, refresh_col = st.columns([3, 1], vertical_alignment="center")
        line_col.write(f"Experiment #{experiment_id}: **{status['status']}** — "
                       f"{status['completed_runs']}/{status['planned_runs']} runs")
        refresh_col.button("Refresh", key="exp_refresh", width="stretch")   # a rerun re-polls the status/result
        completed, planned = status["completed_runs"], status["planned_runs"]
        st.progress(completed / planned if planned else 0.0, text=f"{completed} of {planned} runs")   # 016/FR-057
        if status["status"] == "running":
            st.caption(EXPERIMENT_RUNNING_CAPTION)
            return
        try:
            result = api_client.experiment_result(experiment_id)
        except api_client.ApiError as error:
            st.error(api_message(error))
            return
        _render_comparison(result)


def _render_comparison(result: dict) -> None:
    arms = {a["label"]: a for a in result["arms"]}
    if "A" not in arms or "B" not in arms:
        return
    a, b = arms["A"], arms["B"]

    def rate(cell: dict) -> str:   # never a bare %: always shows the n it is over, or "no data" (SC-003)
        return "no data" if cell["rate"] is None else f"{cell['rate'] * 100:.0f}% ({cell['successes']}/{cell['n']})"

    def cost(arm: dict) -> str:
        return arm["cost_note"] if arm["cost"] is None else f"${arm['cost']:.2f}"

    def tokens(arm: dict) -> str:
        return "—" if arm["mean_tokens"] is None else f"{arm['mean_tokens']:.0f}"

    def interval(cell: dict) -> str | None:
        bounds = cell.get("ci")
        return f"95% CI {bounds[0] * 100:.0f}–{bounds[1] * 100:.0f}%" if bounds else None

    col_a, col_b = st.columns(2)
    for col, arm, name in ((col_a, a, "Arm A"), (col_b, b, "Arm B")):
        with col:
            st.markdown(f"**{name}**")
            st.metric("Confirmed success", rate(arm["confirmed"]))
            bounds = interval(arm["confirmed"])
            if bounds:
                st.caption(bounds)   # Wilson interval as text; an error-bar bar would need plotly (not a dependency)
            st.metric("Suspected success", rate(arm["suspected"]))
            st.metric("Mean tokens", tokens(arm))
            st.metric("Cost", cost(arm))
    # The reference's arm chart (016/FR-057): confirmed and suspected successes per arm, in the labels' colours,
    # beside the per-arm metrics and their confidence intervals, which it never replaces. The arms are an explicit
    # `arm` column passed as `x=`, never the index (review round 2, finding 5: the pandas deprecation Streamlit
    # logs when it resets a chart's index).
    chart = pd.DataFrame({"arm": ["Arm A", "Arm B"],
                          "confirmed": [a["confirmed"]["successes"], b["confirmed"]["successes"]],
                          "suspected": [a["suspected"]["successes"], b["suspected"]["successes"]]})
    st.bar_chart(chart, x="arm", y=["confirmed", "suspected"], x_label="", stack=False,
                 color=[LABELS["confirmed"][0], LABELS["suspected"][0]], height=200, width="stretch")
    st.caption(f"Diff: {'; '.join(result['diff'])} · {result['order']} · {result['warming']}")
    caveat = result["comparison"]["confirmed"].get("caveat")
    if caveat:
        st.warning(caveat)
    power = result["comparison"].get("power")
    if power:   # what this many runs can and cannot detect (review finding 4), in the API's own words
        st.caption(power["sentence"])
    stopped = result.get("stopped_reason")
    if stopped not in ("completed", None):
        st.info(f"Stopped early: {stopped}. Showing partial results.")
    try:
        st.download_button("Download report (Markdown)", data=api_client.experiment_report(result["id"], "md"),
                           file_name=f"experiment-{result['id']}.md", mime="text/markdown", key="exp_download",
                           width="stretch")
    except api_client.ApiError:
        st.caption(REPORT_UNAVAILABLE_CAPTION)


def render_experiments_page(config: dict, targets: list[dict], families: list[dict]) -> None:
    """The Experiments page (016/FR-013): the setup card left, the result card right; the pending experiment
    creation runs after the card (Start is disabled only without a target, as today: the creation call is a
    quick POST, so the button is not disabled while it runs). Every non-admin (FR-030) sees only a note."""
    render_page_top()
    identity = st.session_state.get("identity") or {}
    if identity.get("role") != "admin":
        st.caption(EXPERIMENTS_ADMIN_ONLY_NOTE)
        return
    setup_col, result_col = st.columns([3, 2], gap="medium")
    with setup_col:
        with st.container(border=True):
            st.markdown("**:material/science: New experiment**")
            render_experiments(config, targets, families)
    run_pending_experiment()
    with result_col:
        _render_experiment_run()
        _render_past_experiments()


def _render_past_experiments() -> None:
    """The past experiments beneath the result card (016/FR-057), from the experiments list the client already
    wraps: id, status, mode, created and finished, newest first, every cell a string."""
    try:
        past = api_client.list_experiments()
    except api_client.ApiError as error:
        st.error(api_message(error))
        return
    if not past:
        st.caption(NO_EXPERIMENTS_CAPTION)
        return
    rows = [{"Experiment": str(e["id"]), "Status": str(e.get("status") or ""), "Mode": str(e.get("mode") or ""),
             "Created": _stamp(e["created_at"]) if e.get("created_at") else "",
             "Finished": _stamp(e["finished_at"]) if e.get("finished_at") else ""}
            for e in sorted(past, key=lambda e: e["id"], reverse=True)]
    st.dataframe(pd.DataFrame(rows), hide_index=True, alt="Past experiments, newest first", width="stretch")

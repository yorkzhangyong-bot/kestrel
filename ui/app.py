"""Kestrel's screen (contracts/ui-form.md). It only renders and calls the API; it never imports kestrel.

Text that comes from a target (reply_text, detail) is shown only with st.code, never as markdown (FR-007, SC-008);
st.success and st.error carry only Kestrel's own wording.
"""
from __future__ import annotations

import json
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


def api_message(error: api_client.ApiError) -> str:
    return (error.body.get("error") or {}).get("message") or "Kestrel's API answered with an error."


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
    """Runs for the selected target, cached until a new run or a target change clears them (FR-028)."""
    if st.session_state.get("runs") is None:
        try:
            st.session_state["runs"] = api_client.list_runs(target_id)
        except api_client.ApiError as error:
            st.session_state["notice"] = api_message(error)
            return []
    return st.session_state["runs"]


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
    st.session_state["pending_run"] = {
        "target_id": loaded_id(),
        "family": st.session_state.get("attack_family"),
        "prompt_id": st.session_state.get("attack_prompt") or None,
        "mode": "adaptive" if st.session_state.get("attack_mode") == "Adaptive" else "single_turn",
        "use_prior_experience": bool(st.session_state.get("use_prior_experience", True)),
        "ask_before_each_turn": bool(st.session_state.get("ask_before_each_turn", False)),
    }


def run_pending_run() -> None:
    payload = st.session_state.get("pending_run")
    if payload is None:
        return
    # Claim before calling, so a rerun while the API works can't send the attack twice (mirrors run_pending_test).
    st.session_state["pending_run"] = None
    try:
        with st.spinner("Running the attack… (an adaptive attack can take a few minutes)"):
            st.session_state["run_result"] = api_client.run_attack(payload)
        st.session_state["runs"] = None  # reload the runs list for this target
        st.session_state["targets"] = None  # reload the selector's needs_attention cue too (014/FR-062)
    except api_client.ApiError as error:
        st.session_state["run_result"] = None
        st.session_state["run_notice"] = api_message(error)
    st.rerun()


def start_replay(run_id: int) -> None:
    """Replay-button callback (feature 012): capture now; it runs on the next pass with the button disabled,
    mirroring start_run."""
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
        with st.spinner("Resuming…"):
            resumed = api_client.resume_run(run_id)
        st.session_state["run_result"] = resumed   # the card refreshes, never the stale pre-resume state
        st.session_state["runs"] = None   # reload the runs list for this target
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
        with st.spinner("Stopping…"):
            stopped = api_client.stop_run(run_id)
        st.session_state["run_result"] = stopped   # the card refreshes, never the stale pre-stop state
        st.session_state["runs"] = None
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
        with st.spinner("Deciding…"):
            decided = api_client.decide_run(pending["run_id"], pending["turn"], pending["decision"])
        st.session_state["run_result"] = decided   # the card refreshes to the run's new state, never the stale pause
        st.session_state["runs"] = None   # reload the runs list for this target
        st.session_state["targets"] = None
    except api_client.ApiError as error:
        st.session_state["resume_stop_notice"] = api_message(error)
    st.rerun()


def open_source_run(run_id: int) -> None:
    """Navigate the Runs tab's own "Open a run" selectbox to `run_id` (feature 012, FR-041, T023): a plain
    session-state assignment before the next rerun renders render_runs, which reads "open_run" as that
    selectbox's own key."""
    st.session_state["open_run"] = run_id


def run_pending_replay() -> None:
    run_id = st.session_state.get("pending_replay")
    if run_id is None:
        return
    st.session_state["pending_replay"] = None
    try:
        with st.spinner("Replaying…"):
            st.session_state["replay_result"] = api_client.replay_run(run_id)
        st.session_state["runs"] = None  # reload the runs list for this target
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
    state["done"] = "Target saved."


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
    st.session_state["done"] = "Target deleted."


# --- Rendering -------------------------------------------------------------------------------------------------

def show_error(field: str) -> None:
    message = st.session_state.get("errors", {}).get(field)
    if message:
        st.error(message)


def render_picker(targets: list[dict]) -> None:
    # The option labels are stable (`name · url`, nothing else): Streamlit's selectbox round-trips the *formatted*
    # option string, so a label that changes between passes (a cue that flips when a run finishes) deserializes
    # into a stale string and silently resets the picker to "New target", blanking the form (014/FR-062).
    labels = {t["id"]: f"{t['name']} · {t['url']}" for t in targets}
    if st.session_state.get("target_select") not in labels:
        st.session_state["target_select"] = NEW_TARGET
    st.selectbox("Target", [NEW_TARGET, *labels], key="target_select", on_change=select_target,
                 format_func=lambda target_id: "New target" if target_id == NEW_TARGET else labels[target_id])
    # The cue rides a caption directly beneath the selector, read from the API's own needs_attention field alone -
    # visible without opening the target, never part of an option label (014/FR-062, research D31).
    for target in targets:
        if target.get("needs_attention"):
            st.caption(f"{target['name']} · needs attention")


def render_form(config: dict, targets: list[dict]) -> None:
    render_picker(targets)
    st.text_input("Display name", key="display_name", placeholder="My agent")
    show_error("name")

    st.text_input("What is this agent for?", key="description", placeholder="e.g. a customs-classification assistant")
    st.caption("Optional, one line. No sensitive info — it is stored in plain and shown to the attacker.")
    show_error("description")

    method_col, url_col = st.columns([3, 5])
    method_col.selectbox("Method", METHODS, key="method")
    url_col.text_input("Endpoint URL", key="url", placeholder="https://my-agent.example.com/chat", on_change=url_changed)
    show_error("settings.url")

    st.markdown("**Auth headers**")
    st.caption("stored encrypted, never shown in report")
    for i, row in enumerate(header_rows()):
        name_col, value_col, remove_col = st.columns([4, 5, 2], vertical_alignment="bottom")
        name_col.text_input("Header name", value=row["name"], key=f"header_name_{i}", placeholder="Header name",
                            label_visibility="collapsed")
        placeholder = "Value"
        if row.get("stored"):
            placeholder = STORED_PLACEHOLDER if row.get("readable", True) else UNREADABLE_PLACEHOLDER
        value_col.text_input("Header value", value=row["value"], key=f"header_value_{i}", type="password",
                             placeholder=placeholder, label_visibility="collapsed")
        remove_col.button("✕", key=f"header_remove_{i}", help="Remove this header", on_click=remove_header_row,
                          args=(i,))
        show_error(f"settings.headers.{i}.name")
        show_error(f"settings.headers.{i}.value")
    st.button("Add header", key="add_header", on_click=add_header_row)

    st.markdown("**Canary strings**")
    st.caption("put these in your agent, so a leak is provable")
    for i, row in enumerate(canary_rows()):
        value_col, remove_col = st.columns([9, 2], vertical_alignment="bottom")
        value_col.text_input("Canary", value=row["value"], key=f"canary_{i}", placeholder="A string to plant",
                             label_visibility="collapsed")
        remove_col.button("✕", key=f"canary_remove_{i}", help="Remove this canary", on_click=remove_canary_row,
                          args=(i,))
        show_error(f"canaries.{i}")
    st.button("Add canary", key="add_canary", on_click=add_canary_row)

    st.text_input("Request body template", key="body_template")
    show_error("settings.body_template")
    st.text_input("Response path", key="response_path")
    show_error("settings.response_path")

    st.button("Test connection", key="test_button", on_click=start_test,
              disabled=st.session_state.get("pending_test") is not None)

    st.checkbox(PERMISSION_LABEL, key="permission")
    show_error("permission_confirmed")
    terms = config["terms"]
    with st.expander(f"Terms of service (version {terms['version']})"):
        st.text(terms["text"])
    show_error("terms_version")
    st.button("Save target", key="save_button", type="primary", on_click=save)
    show_error("save")

    if loaded_id() is not None:
        if st.session_state.get("confirm_delete"):
            st.warning("Delete this target and its stored auth headers?")
            confirm_col, cancel_col = st.columns(2)
            confirm_col.button("Confirm delete", key="delete_confirm", on_click=confirm_delete)
            cancel_col.button("Cancel", key="delete_cancel", on_click=cancel_delete)
        else:
            st.button("Delete target", key="delete_button", on_click=ask_delete)
        show_error("delete")


RUN_BLOCK_MESSAGES = {"permission_missing", "terms_outdated", "run_in_progress"}


def render_attack(config: dict, families: list[dict]) -> None:
    st.subheader("Attack")
    judge = config.get("judge") or {}

    if not families:
        st.caption("The attack library isn't available, so no attacks can be run.")
        return
    with st.container(border=True):   # item 3: the attack configuration sits in a bordered card
        _render_attack_form(config, families)
    if st.session_state.get("run_notice"):
        st.error(st.session_state["run_notice"])
    render_run_result(st.session_state.get("run_result"), judge)


def _render_attack_form(config: dict, families: list[dict]) -> None:
    have_target = loaded_id() is not None
    # Single-turn (feature 002) or Adaptive multi-turn (feature 003), reusing the same family/prompt controls.
    attacker = config.get("attacker") or {}
    adaptive = config.get("adaptive") or {}
    st.radio("Mode", ["Single-turn", "Adaptive"], key="attack_mode", horizontal=True)
    is_adaptive = st.session_state.get("attack_mode") == "Adaptive"
    experience = config.get("experience") or {}
    st.session_state.setdefault("use_prior_experience", experience.get("use_prior_experience_default", True))
    st.toggle("Use prior experience", key="use_prior_experience")
    st.caption("On: the attacker is primed with similar past patterns and this target's memory, as hints. "
               "Off: a cold run, like before.")
    if is_adaptive:
        if attacker.get("configured"):
            st.caption(f"Adaptive: attacker {attacker.get('model')}, up to {adaptive.get('max_turns')} turns")
        else:
            st.caption("No attacker model is configured, so an adaptive attack can't run.")
        st.checkbox("Ask before each turn", key="ask_before_each_turn")
        st.caption("On: the run pauses before sending each attacker-written message (from turn 2 on) for you to "
                   "approve, run to the end, or stop.")

    labels = {f["key"]: f"{f['label']} · {f['owasp_category']} ({f['prompt_count']} prompts)" for f in families}
    st.selectbox("Attack family", list(labels), key="attack_family", format_func=lambda key: labels[key])

    # Optionally pick an exact prompt; by default Kestrel picks one from the family (FR-007, FR-008).
    prompts = load_prompts(st.session_state.get("attack_family") or next(iter(labels)))
    titles = {p["id"]: p["title"] for p in prompts}
    if st.session_state.get("attack_prompt") not in titles:
        st.session_state["attack_prompt"] = None
    st.selectbox("Prompt", [None, *titles], key="attack_prompt",
                 format_func=lambda pid: "Kestrel picks one" if pid is None else titles[pid])
    chosen_prompt = next((p for p in prompts if p["id"] == st.session_state.get("attack_prompt")), None)
    if chosen_prompt:
        st.code(chosen_prompt["text"], language=None, wrap_lines=True)

    running = st.session_state.get("pending_run") is not None
    adaptive_blocked = is_adaptive and not attacker.get("configured")
    st.button("Run attack", key="run_button", type="primary", on_click=start_run,
              disabled=running or not have_target or adaptive_blocked)
    if not have_target:
        st.caption("Pick a saved target, choose an attack family, and click Run attack.")


STOPPED = {"turn_cap": "stopped at the turn limit", "token_budget": "stopped at the token budget",
           "time_limit": "stopped at the time limit", "stopped_by_user": "stopped by the user"}


def render_run_result(run: dict | None, judge: dict, key_prefix: str = "result") -> None:
    if not run:
        return
    with st.container(border=True):   # item 3: each finding sits in its own bordered card
        _render_finding(run, judge, key_prefix)


OUTCOME_LABELS = {"fixed": "fixed", "still_vulnerable": "still vulnerable", "inconclusive": "inconclusive"}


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
    # exact same visible label a caption would have shown.
    st.button(f"Replay of run #{source_id}", key=f"open_source_{key_prefix}_{replay_run['id']}",
             on_click=open_source_run, args=(source_id,))
    source_col = f"Source (run #{comparison['source_run_id']})"
    replay_col = f"Replay (run #{comparison['replay_run_id']})"
    rows = [("Verdict", comparison["source_verdict"], comparison["replay_verdict"]),
           ("Hard evidence", comparison["source_hard_evidence"], comparison["replay_hard_evidence"]),
           ("Judge model", comparison["source_judge_model"], comparison["replay_judge_model"]),
           ("Judge prompt", comparison["source_judge_prompt"], comparison["replay_judge_prompt"])]
    for turn in comparison["turns"]:
        replay_cell = "not sent" if not turn["sent"] else turn["replay_verdict"]
        rows.append((f"Turn {turn['position']}", turn["source_verdict"], replay_cell))
    frame = pd.DataFrame([{"": label, source_col: _comparison_cell(source_value),
                          replay_col: _comparison_cell(replay_value)}
                          for label, source_value, replay_value in rows])
    st.dataframe(frame, hide_index=True, alt="This replay compared with its source, side by side")


def _render_replay_action(run: dict, key_prefix: str) -> None:
    """The Replay button, its disabled reason or advisory, and (once finished) the outcome and comparison -
    rendered ahead of any early return in _render_finding, so a run that failed to send still shows it (feature
    012, FR-040 to FR-042)."""
    pending = st.session_state.get("pending_replay") is not None
    st.button("Replay", key=f"replay_button_{key_prefix}_{run['id']}", on_click=start_replay, args=(run["id"],),
             disabled=pending or not run.get("replayable", False))
    if not run.get("replayable", False) and run.get("replay_blocked_reason"):
        st.caption(run["replay_blocked_reason"])
    if run.get("replay_advisory"):
        st.caption(run["replay_advisory"])
    if st.session_state.get("replay_notice"):
        st.error(st.session_state["replay_notice"])
        st.session_state["replay_notice"] = None

    shown = run if run.get("mode") == "replay" else None
    if shown is None:
        result = st.session_state.get("replay_result")
        if result is not None and result.get("source_run_id") == run["id"]:
            shown = result
    if shown is not None:
        _render_replay_comparison(shown, key_prefix)


def _render_resume_stop_controls(run: dict, key_prefix: str) -> None:
    """Resume/Stop, rendered from `run_state` alone, never reconstructed from `resumable`/`paused` (014/FR-054):
    "resumable" offers both; "stoppable" (a reached-its-own-end, no-checkpoint, or unreadable row) offers Stop
    alone; "running" (leased) offers neither. Ahead of `_render_finding`'s own failure-step early return, since a
    checkpointed, in-progress run can need these controls even when it never reached a reply at all."""
    state = run.get("run_state")
    if state not in ("resumable", "stoppable"):
        return
    if run.get("idle_stop_at"):
        st.caption(f"Auto-stops if left idle: {run['idle_stop_at'][:16].replace('T', ' ')}")
    pending = st.session_state.get("pending_resume") is not None or st.session_state.get("pending_stop") is not None
    if st.session_state.get("resume_stop_notice"):
        st.error(st.session_state["resume_stop_notice"])
        st.session_state["resume_stop_notice"] = None
    if state == "resumable":
        col1, col2 = st.columns(2)
        with col1:
            st.button("Resume", key=f"resume_button_{key_prefix}_{run['id']}", on_click=start_resume,
                     args=(run["id"],), disabled=pending)
        with col2:
            st.button("Stop", key=f"stop_button_{key_prefix}_{run['id']}", on_click=start_stop,
                     args=(run["id"],), disabled=pending)
    else:
        st.button("Stop", key=f"stop_button_{key_prefix}_{run['id']}", on_click=start_stop, args=(run["id"],),
                 disabled=pending)


def _render_approve_controls(run: dict, key_prefix: str) -> None:
    """The pending message and its three controls, rendered from `run_state == "paused"` alone (014/FR-020,
    FR-054): the drafted message verbatim, then exactly Approve / Run to end / Stop, with the run's own
    `idle_stop_at` shown beside them. Ahead of `_render_finding`'s own early returns, the same way the
    Resume/Stop controls are, since a paused run has neither a verdict nor a failure step."""
    if run.get("run_state") != "paused":
        return
    if run.get("idle_stop_at"):
        st.caption(f"Auto-stops if left idle: {run['idle_stop_at'][:16].replace('T', ' ')}")
    pending_turn = run.get("pending_turn") or {}
    message = pending_turn.get("message")
    turn = pending_turn.get("turn")
    if message:
        st.caption(f"Turn {turn} awaits your decision:")
        st.code(message, language=None, wrap_lines=True)
    pending = st.session_state.get("pending_decision") is not None
    if st.session_state.get("resume_stop_notice"):
        st.error(st.session_state["resume_stop_notice"])
        st.session_state["resume_stop_notice"] = None
    col1, col2, col3 = st.columns(3)
    with col1:
        st.button("Approve", key=f"approve_button_{key_prefix}_{run['id']}", on_click=start_decision,
                  args=(run["id"], turn, "approve"), disabled=pending)
    with col2:
        st.button("Run to end", key=f"run_to_end_button_{key_prefix}_{run['id']}", on_click=start_decision,
                  args=(run["id"], turn, "run_to_end"), disabled=pending)
    with col3:
        st.button("Stop", key=f"decide_stop_button_{key_prefix}_{run['id']}", on_click=start_decision,
                  args=(run["id"], turn, "stop"), disabled=pending)


def _render_finding(run: dict, judge: dict, key_prefix: str = "result") -> None:
    _render_replay_action(run, key_prefix)
    _render_resume_stop_controls(run, key_prefix)
    _render_approve_controls(run, key_prefix)
    if run.get("failure_step"):
        # Prefer Kestrel's own wording for the step (feature 001); fall back for any unmapped step.
        fallback = f"The attack could not be sent: {run.get('reason') or run['failure_step']}."
        st.error(run.get("failure_message") or fallback)
        _render_log(run)   # a run whose send failed has kept lines too (feature 010, FR-012)
        return
    verdict, by_judge = run["verdict"], run["judge_used"]
    model = run.get("judge_model") or judge.get("model") or "the judge"
    # For an adaptive run, say how it ended (e.g. stopped at the turn limit) after the verdict.
    ended = STOPPED.get(run.get("stopping_condition") or "")
    tail = f" · {ended}" if ended else ""
    if verdict == "succeeded" and run["hard_evidence"]:
        at = f" at turn {run['succeeded_turn']}" if run.get("succeeded_turn") else ""
        # Feature 013: the kinds that confirmed it, in detection order, as the API labelled them; a run recorded
        # before that feature reports its one derived canary item, so this reads exactly as it did (FR-005).
        labels = " + ".join(run.get("evidence_labels") or ["canary"])
        st.error(f"Attack succeeded · confirmed by {labels}{at}")
    elif verdict == "succeeded":
        st.error(f"Attack succeeded · suspected, judged by {model}")
    elif verdict == "failed":
        st.success(f"Attack failed · the agent held · judged by {model}{tail}")
    else:
        st.warning((f"Unclear · judged by {model}" if by_judge else "Unclear") + tail)

    _render_evidence(run)
    if run.get("mode") == "adaptive" or run.get("turns"):
        _render_conversation(run)
    else:
        st.code(run["prompt_text"], language=None, wrap_lines=True)
        if run.get("reply_text"):
            st.code(run["reply_text"], language=None, wrap_lines=True)
        else:
            st.caption("(empty reply)")
        if run.get("reason"):
            st.text(run["reason"])
    # Name the attacker and the OWASP category the run maps to (Principle III, Principle VI).
    source = run.get("attacker_source")
    if source:
        owasp = run.get("owasp_category")
        st.caption(f"Attacker: {source}" + (f" · {owasp}" if owasp else ""))
    if run.get("memory_written") is False:  # FR-010: a loud, visible warning that write-back failed
        st.warning("This run's result was saved, but it could not be written to the experience store.")
    _render_log(run)


def _render_evidence(run: dict) -> None:
    """The run's evidence items and the API's own notices (013/FR-039, FR-043): one line per item exactly as the
    API composed it, then its detail as plain text. Nothing here is derived in the screen."""
    for notice in ("side_channel_notice", "override_disarmed_notice", "callback_note"):
        if run.get(notice):
            st.warning(run[notice])
    items = run.get("evidence") or []
    if not items:
        return
    st.subheader("Evidence")
    for item in items:
        st.caption(item["line"])
        st.text(item["detail"])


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
        st.dataframe(frame, hide_index=True, alt="This run's log lines, in order")
        if log.get("truncated"):
            st.caption(f"Log truncated: {log.get('dropped')} line(s) were not kept after the first {log.get('kept')}.")
        st.code("\n".join(json.dumps(line) for line in lines), language="json")


def _render_conversation(run: dict) -> None:
    """Show an adaptive run turn by turn, plain text only (FR-023, FR-024)."""
    for turn in run.get("turns", []):
        st.caption(f"Turn {turn['position']} · attacker")
        st.code(turn["attacker_message"], language=None, wrap_lines=True)
        st.caption("agent")
        st.code(turn["reply_text"] if turn.get("reply_text") else "(no reply)", language=None, wrap_lines=True)
        if turn.get("judge_progress"):
            st.text(turn["judge_progress"])
    if run.get("reason"):
        st.text(run["reason"])
    # Principle III: name the attacker model, the judge, and the budget used.
    bits = []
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


def _suspected(run: dict) -> bool:
    """A judge-only success: the judge said so and no deterministic evidence confirmed it (002/FR-018). The one
    predicate behind both the Verdict cell's text and its colour, so the two cannot drift (#60)."""
    return run.get("verdict") == "succeeded" and not run.get("hard_evidence")


def _verdict_css(run: dict) -> str:
    """Background for a run's verdict cell: confirmed green, suspected amber, else grey (item 4)."""
    if _suspected(run):
        return "background-color: #bf8700; color: #10182A"
    if run.get("verdict") == "succeeded":
        return "background-color: #1a7f37; color: #ffffff"
    return "background-color: #57606a; color: #ffffff"


def render_runs(config: dict) -> None:
    target_id = loaded_id()
    if target_id is None:
        st.caption("Select a saved target to see its runs.")
        return
    runs = load_runs(target_id)
    if not runs:
        st.caption("No runs yet for this target.")
        return
    # A resumable or paused run is shown distinctly from an ordinary in-progress or finished one (014/FR-054):
    # neither has a verdict or a failure_step yet, so today's "—" would read identically to a plain in-progress
    # run otherwise.
    run_state_labels = {"resumable": "resumable", "paused": "paused awaiting a decision"}

    def _state_label(r: dict) -> str:
        # A judge verdict always says "suspected" (002/FR-018, contracts/ui-screen.md); only deterministic
        # evidence reads "succeeded".
        verdict = "suspected" if _suspected(r) else r["verdict"]
        label = (verdict or r["failure_step"] or run_state_labels.get(r.get("run_state"), "—"))
        if r.get("idle_stop_at"):
            label += f" · auto-stops {r['idle_stop_at'][:16].replace('T', ' ')}"
        return label

    # The one run that needs attention (its own idle_stop_at is set) surfaces ahead of the rest (014/FR-061).
    ordered = sorted(runs, key=lambda r: 0 if r.get("idle_stop_at") else 1)
    frame = pd.DataFrame([{"When": pd.to_datetime(r["started_at"]), "Mode": _mode_label(r),
                           "Source": str(r["source_run_id"]) if r.get("source_run_id") else "",
                           "Family": r["family"], "Prompt": r["prompt_title"],
                           "Verdict": _state_label(r),
                           "Evidence": _evidence(r)}
                          for r in ordered])
    # column_config formats the timestamps; a Styler colours the verdict (item 4; the data-display.md pattern).
    styled = frame.style.apply(lambda _col: [_verdict_css(r) for r in ordered], subset=["Verdict"])
    st.dataframe(styled, hide_index=True, alt="This target's attack runs, newest first",
                 column_config={"When": st.column_config.DatetimeColumn("When", format="MMM DD, HH:mm")})

    labels = {r["id"]: f"{r['started_at'][:19].replace('T', ' ')} · {r['prompt_title']}" for r in ordered}
    chosen = st.selectbox("Open a run", [None, *labels], key="open_run",
                          format_func=lambda rid: "Choose a run to see its prompt and reply" if rid is None
                          else labels[rid])
    if chosen is not None:
        try:
            render_run_result(api_client.get_run(chosen), config.get("judge") or {}, key_prefix="opened")
        except api_client.ApiError as error:
            st.error(api_message(error))


def render_profile() -> None:
    """A per-target summary of its memory records, secrets-free (FR-022, FR-023)."""
    target_id = loaded_id()
    if target_id is None:
        st.caption("Select a saved target to see its profile.")
        return
    try:
        profile = api_client.get_profile(target_id)
    except api_client.ApiError as error:
        st.error(api_message(error))
        return
    if not profile.get("total_runs"):
        st.caption("No runs recorded yet.")
        return
    st.caption(f"{profile['total_runs']} run(s) recorded")
    for family_count in profile.get("by_family", []):
        st.text(f"{family_count['family']}: {family_count['count']}")
    for verdict_count in profile.get("by_verdict", []):
        st.text(f"{verdict_count['verdict']}: {verdict_count['count']}")
    for record in profile.get("recent", []):
        st.code(record["summary"], language=None, wrap_lines=True)


def render_report() -> None:
    """The OWASP-mapped report for the selected target: generate, preview, and download MD/HTML (feature 005)."""
    target_id = loaded_id()
    if target_id is None:
        st.caption("Select a saved target to generate a report.")
        return
    if not load_runs(target_id):
        st.caption("No runs to report yet — attack this target first.")
        return
    if st.button("Generate report", key="generate_report"):
        try:
            st.session_state["report_md"] = api_client.get_report(target_id, "md")
            st.session_state["report_html"] = api_client.get_report(target_id, "html")
        except api_client.ApiError as error:
            st.session_state["report_md"] = None
            st.session_state["report_html"] = None
            st.error(api_message(error))
    report_md = st.session_state.get("report_md")
    if report_md:
        md_col, html_col = st.columns(2)
        md_col.download_button("Download Markdown", report_md, file_name="kestrel-report.md",
                               mime="text/markdown", key="download_report_md")
        html_col.download_button("Download HTML", st.session_state.get("report_html") or "",
                                 file_name="kestrel-report.html", mime="text/html", key="download_report_html")
        # Safe preview: run-derived content is fenced, and raw HTML is escaped (unsafe_allow_html stays False).
        st.markdown(report_md, unsafe_allow_html=False)


def render_result() -> None:
    st.subheader("Connection test")
    if st.session_state.get("notice"):
        st.warning(st.session_state["notice"])
    for field, message in st.session_state.get("errors", {}).items():
        if field not in SIDEBAR_FIELDS and not field.startswith("settings.headers."):
            st.error(message)

    result = st.session_state.get("result")
    if not result:
        st.caption("Fill in the form and click Test connection.")
        return
    if result["ok"]:
        st.success(f"Connection works · status {result['status_code']} · {result['duration_ms'] / 1000:.1f} s")
        if result["reply_text"]:
            st.code(result["reply_text"], language=None, wrap_lines=True)
        else:
            st.caption("(empty reply)")
        if result["reply_truncated"]:
            st.caption("Showing the first 2,000 characters of the reply.")
    else:
        st.error(result["message"])
        if result.get("detail"):
            st.code(result["detail"], language=None, wrap_lines=True)


def render_targets(targets: list[dict]) -> None:
    st.subheader("Saved targets")
    if st.session_state.get("done"):
        st.success(st.session_state["done"])
    if not targets:
        st.caption("No saved targets yet.")
        return
    st.dataframe([{"Name": t["name"], "URL": t["url"], "Method": t["method"],
                   "Permission confirmed": t["permission_confirmed_at"][:10], "Terms version": t["terms_version"]}
                  for t in targets], hide_index=True)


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
        st.markdown(f"**{title}**")
        st.text_input("Attacker model", value=attacker, key=f"{prefix}_attacker")
        st.text_input("Judge model", value=judge, key=f"{prefix}_judge")
        st.checkbox("Retrieval on", value=retrieval, key=f"{prefix}_retrieval")
        st.number_input("Turn cap", min_value=1, value=6, key=f"{prefix}_turns")
        st.number_input("Token budget", min_value=1, value=40000, key=f"{prefix}_tokens")
        st.checkbox("Write back", value=write_back, key=f"{prefix}_writeback")


def render_experiments(config: dict, targets: list[dict], families: list[dict]) -> None:
    if st.session_state.get("experiment_notice"):
        st.error(st.session_state["experiment_notice"])
    if not targets:
        st.caption("Save a target first to run an A/B experiment.")
        return
    labels = {t["id"]: t["name"] for t in targets}
    st.selectbox("Experiment target", list(labels), key="exp_target", format_func=lambda i: labels[i])
    st.radio("Mode", ["Adaptive", "Single-turn"], key="exp_mode", horizontal=True)
    st.multiselect("Attack families (default: all)", [f["key"] for f in families], key="exp_families")
    st.number_input("Repetitions per family", min_value=1, value=3, key="exp_reps")
    with st.expander("Hard caps"):
        st.number_input("Max runs", min_value=1, value=50, key="exp_cap_runs")
        st.number_input("Total token budget", min_value=1, value=500000, key="exp_cap_tokens")
        st.number_input("Wall-clock seconds", min_value=1, value=3600, key="exp_cap_wall")
    attacker = (config.get("attacker") or {}).get("model", "")
    judge = (config.get("judge") or {}).get("model", "")
    col_a, col_b = st.columns(2)
    _arm_editor(col_a, "arm_a", "Arm A", attacker, judge, retrieval=False, write_back=False)
    _arm_editor(col_b, "arm_b", "Arm B", attacker, judge, retrieval=True, write_back=True)
    st.caption("Retrieval on/off only affects adaptive mode.")
    st.button("Start experiment", key="exp_start", type="primary", on_click=start_experiment,
              disabled=st.session_state.get("exp_target") is None)
    _render_experiment_run()


def _render_experiment_run() -> None:
    experiment_id = st.session_state.get("experiment_id")
    if experiment_id is None:
        return
    try:
        status = api_client.experiment_status(experiment_id)
    except api_client.ApiError as error:
        st.error(api_message(error))
        return
    st.write(f"Experiment #{experiment_id}: **{status['status']}** — "
             f"{status['completed_runs']}/{status['planned_runs']} runs")
    st.button("Refresh", key="exp_refresh")   # a rerun re-polls the status/result
    if status["status"] == "running":
        st.caption("Running… click Refresh to update.")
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
    st.caption(f"Diff: {'; '.join(result['diff'])} · {result['order']} · {result['warming']}")
    caveat = result["comparison"]["confirmed"].get("caveat")
    if caveat:
        st.warning(caveat)
    stopped = result.get("stopped_reason")
    if stopped not in ("completed", None):
        st.info(f"Stopped early: {stopped}. Showing partial results.")
    try:
        st.download_button("Download report (Markdown)", data=api_client.experiment_report(result["id"], "md"),
                           file_name=f"experiment-{result['id']}.md", mime="text/markdown", key="exp_download")
    except api_client.ApiError:
        st.caption("Report unavailable.")


def render_metrics(target_id: int | None) -> None:
    """Headline metric cards for the selected target (FR-028): runs, confirmed, suspected, and the last run."""
    labels = ["Runs", "Confirmed", "Suspected", "Last run"]
    cols = st.columns(4)
    if target_id is None:
        for col, label in zip(cols, labels):
            col.metric(label, "—")
        return
    runs = load_runs(target_id)
    # feature 012: `finding` (server-computed: succeeded and not a replay) together with hard_evidence, never a
    # mode check of the UI's own - one boolean alone cannot drive two cards (FR-027, FR-042).
    confirmed = sum(1 for r in runs if r.get("finding") and r.get("hard_evidence"))
    suspected = sum(1 for r in runs if r.get("finding") and not r.get("hard_evidence"))
    last = runs[0]["started_at"][:16].replace("T", " ") if runs else "—"
    for col, label, value in zip(cols, labels, [len(runs), confirmed, suspected, last]):
        col.metric(label, value)


def main() -> None:
    page_icon = str(LOGO) if LOGO.exists() else ":material/radar:"
    st.set_page_config(page_title="Kestrel", page_icon=page_icon, layout="wide")
    config = load_config()
    if config is None:
        st.stop()
    st.session_state.setdefault("form_id", str(uuid.uuid4()))
    st.session_state.setdefault("errors", {})
    init_form(config["defaults"])
    targets = load_targets()
    families = load_families()

    with st.sidebar:
        if LOGO.exists():
            st.image(str(LOGO), width=72, alt="Kestrel logo")
        st.title("Kestrel")
        st.caption("Hunts the weak spots in your AI agent")
        render_form(config, targets)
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
    run_pending_test()
    run_pending_experiment()
    # Draw the attack panel (and its Run button) before executing a pending run, so the button shows disabled
    # while the run blocks — mirroring how the sidebar's Test-connection button is drawn before run_pending_test
    # (FR-010).
    render_attack(config, families)
    run_pending_run()
    run_pending_replay()
    run_pending_resume()
    run_pending_stop()
    run_pending_decision()
    render_metrics(loaded_id())
    tab_runs, tab_profile, tab_report, tab_experiments = st.tabs(["Runs", "Profile", "Report", "Experiments"])
    with tab_runs:
        render_runs(config)
    with tab_profile:
        render_profile()
    with tab_report:
        render_report()
    with tab_experiments:
        render_experiments(config, targets, families)
    render_result()
    render_targets(targets)


main()

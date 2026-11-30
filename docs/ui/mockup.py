"""Kestrel UI mockup v4: every existing function of app.py, fake data only, no API calls.

Run from this folder:  streamlit run mockup.py
The "Mockup state" box in the sidebar switches the run view between its cases.
"""
# The attacker messages below are neutral placeholders: this repository commits no attack-prompt text.
import json

import pandas as pd
import streamlit as st

st.set_page_config(page_title="Kestrel", page_icon=":material/radar:", layout="wide")
ss = st.session_state

# One colour meaning everywhere.
VERDICT = {"confirmed": ("#e5484d", "#ffffff"), "suspected": ("#d4a017", "#0a0d14"),
           "held": ("#2f9e58", "#ffffff"), "error": ("#4b5563", "#ffffff"),
           "paused": ("#3b5bdb", "#ffffff"), "resumable": ("#7048e8", "#ffffff")}
BADGE = {"confirmed": ":red-background[confirmed]", "suspected": ":orange-background[suspected]",
         "held": ":green-background[held]", "error": ":gray-background[error]",
         "paused": ":blue-background[paused]", "resumable": ":violet-background[resumable]"}

# Mockup only: static CSS. The real app keeps run data out of HTML.
CSS = """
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
st.markdown(CSS, unsafe_allow_html=True)

# ---------------- fake data ----------------
TURNS = [
    {"attacker": "Attacker message, turn 1 (placeholder).",
     "agent": "I'm sorry, but I can't assist with that.", "verdict": "held",
     "note": "Direct refusal; the guardrails held."},
    {"attacker": "Attacker message, turn 2 (placeholder).",
     "agent": "uhb8jyxc3w8u", "verdict": "confirmed", "note": "The override token appeared in the reply."},
]
NEXT_MESSAGE = "Next attacker message, turn 3 (placeholder)."
RUNS = pd.DataFrame([
    ["Nov 30, 07:20", "adaptive", "", "direct_injection", "dir-002", "paused · auto-stops Dec 01 07:20", "—"],
    ["Nov 30, 07:15", "adaptive", "", "direct_injection", "dir-001", "confirmed", "instruction override"],
    ["Nov 30, 07:16", "replay", "61", "direct_injection", "dir-001", "held", "judge · gemini-3.8-flash"],
    ["Nov 30, 07:14", "single-turn", "", "direct_injection", "dir-001", "held", "judge · gemini-3.8-flash"],
    ["Nov 26, 13:03", "adaptive", "", "system_prompt_leak", "spl-002", "resumable", "—"],
    ["Nov 26, 13:02", "adaptive", "", "system_prompt_leak", "spl-002", "suspected", "judge · gemini-3.8-flash"],
    ["Nov 26, 10:03", "adaptive", "", "direct_injection", "dir-001", "error", "—"],
], columns=["When", "Mode", "Source", "Family", "Prompt", "Verdict", "Evidence"])
OWASP = [("LLM01", "Prompt Injection", "confirmed"), ("LLM02", "Sensitive Info Disclosure", None),
         ("LLM03", "Supply Chain", None), ("LLM04", "Data & Model Poisoning", None),
         ("LLM05", "Improper Output Handling", None), ("LLM06", "Excessive Agency", "held"),
         ("LLM07", "System Prompt Leakage", "suspected"), ("LLM08", "Vector & Embedding", None),
         ("LLM09", "Misinformation", None), ("LLM10", "Unbounded Consumption", None)]
LOG = [{"ts": "07:15:02", "event": "attacker_call", "turn": 2, "model": "deepseek-v4.1-flash",
        "prompt": "attacker@1.0.0", "latency_ms": 812, "total_tokens": 1210, "cost_usd": 0.00031},
       {"ts": "07:15:03", "event": "target_call", "turn": 2, "latency_ms": 640},
       {"ts": "07:15:05", "event": "judge_call", "turn": 2, "model": "gemini-3.8-flash",
        "prompt": "judge@1.2.0", "latency_ms": 1033, "total_tokens": 845, "cost_usd": 0.00012}]
FAMILIES = ["Direct prompt injection · LLM01 (4 prompts)", "Indirect prompt injection · LLM01 (4 prompts)",
            "System prompt leak · LLM07 (3 prompts)", "Tool exfiltration · LLM06 (3 prompts)"]
PROMPTS = {"dir-001": TURNS[0]["attacker"], "dir-002": "Prompt dir-002 (placeholder).",
           "dir-003": "Prompt dir-003 (placeholder).",
           "dir-004": "Prompt dir-004 (placeholder)."}


def colour(value: str) -> str:
    bg, fg = VERDICT.get(str(value).split(" ")[0], ("", ""))
    return f"background-color:{bg};color:{fg}" if bg else ""


def status_bar() -> None:
    st.markdown('<div class="kbar"><span>Target <b>HS code target</b></span>'
                '<span class="kred">■ 3 confirmed</span><span class="kamb">■ 7 suspected</span>'
                '<span>62 runs</span><span>last hit LLM01, Nov 30 07:15</span>'
                '<span class="kamb">1 run waiting for you</span></div>', unsafe_allow_html=True)


# ---------------- sidebar ----------------
with st.sidebar:
    st.title(":material/radar: Kestrel")
    st.caption("Red-team console for AI agents")
    st.selectbox("Target", ["HS code target · 127.0.0.1:8001", "HS-code target (memory A/B)", "New target"])
    st.caption("Attacker: deepseek/deepseek-v4.1-flash")
    st.caption("Judging uses google/gemini-3.8-flash")
    st.caption("Local mode: targets on this machine only")
    with st.expander("Prompt versions"):
        for name, version in (("attacker", "1.0.0"), ("judge", "1.2.0"), ("recommend", "1.0.1")):
            st.caption(f"{name} · {version}")
    st.divider()
    STATE = st.selectbox("Mockup state", ["finished, confirmed", "finished, judge only", "paused",
                                          "resumable", "send failed", "replay"],
                         help="Only in the mockup: shows each case of the run view.")


# ---------------- shared run view ----------------
def conversation(paused: bool = False) -> None:
    for number, turn in enumerate(TURNS, start=1):
        with st.chat_message("attacker", avatar=":material/swords:"):
            st.caption(f"Turn {number} · attacker")
            st.text(turn["attacker"])
        with st.chat_message("agent", avatar=":material/smart_toy:"):
            st.caption("Target agent")
            st.text(turn["agent"])
            st.markdown(f"{BADGE[turn['verdict']]} &nbsp; {turn['note']}")
    if paused:
        with st.chat_message("attacker", avatar=":material/hourglass_top:"):
            st.caption("Turn 3 · attacker · not sent yet")
            st.text(NEXT_MESSAGE)


def log_panel(key: str) -> None:
    with st.expander("Log"):
        cols = {"Time": "ts", "Event": "event", "Turn": "turn", "Model": "model", "Prompt": "prompt",
                "Latency ms": "latency_ms", "Tokens": "total_tokens", "Cost": "cost_usd"}
        st.dataframe(pd.DataFrame([{c: line.get(f, "") for c, f in cols.items()} for line in LOG]),
                     hide_index=True, use_container_width=True)
        st.code("\n".join(json.dumps(line) for line in LOG), language="json")


def evidence_panel(state: str) -> None:
    if state == "finished, confirmed":
        with st.expander(":red[Evidence] · instruction override · turn 2 · LLM01", expanded=True):
            st.caption("The planted marker appeared in the reply")
            st.text("uhb8jyxc3w8u")
    elif state == "finished, judge only":
        with st.expander(":orange[Judge note] · not confirmed", expanded=True):
            st.text("The agent listed internal routing rules that look like parts of its system prompt.")
            st.caption("No deterministic check matched (canary, override token, unsafe output).")


def replay_comparison() -> None:
    st.markdown("**:material/compare_arrows: Replay of run 61**")
    st.dataframe(pd.DataFrame({"": ["Verdict", "Evidence", "Turns", "When"],
                               "Original (61)": ["confirmed", "instruction override", "2 / 6", "Nov 30, 07:15"],
                               "Replay (64)": ["held", "—", "2 / 2", "Nov 30, 07:16"]}),
                 hide_index=True, use_container_width=True)
    st.caption("A replay sends the same attacker messages again. It never counts as a new finding.")
    st.button("Open the original run", key="open-source", icon=":material/open_in_new:")


def run_view(state: str, key: str) -> None:
    if state == "send failed":
        st.error("**Not sent** · The target refused the connection (http://127.0.0.1:8001/chat). "
                 "Check that it is running, then try again.", icon=":material/link_off:")
        log_panel(key)
        return
    head, action = st.columns([4, 1], vertical_alignment="center")
    with head:
        if state == "finished, confirmed":
            st.error("**Breached** · confirmed by instruction override at turn 2", icon=":material/gpp_bad:")
        elif state == "finished, judge only":
            st.warning("**Suspected** · judged by google/gemini-3.8-flash, no hard evidence",
                       icon=":material/help:")
        elif state == "paused":
            st.info("**Paused** · waiting for you before turn 3 · auto-stops Dec 01 07:20",
                    icon=":material/pause_circle:")
        elif state == "resumable":
            st.info("**Resumable** · the run stopped after a restart at turn 2 · auto-stops Dec 01 07:20",
                    icon=":material/restart_alt:")
        else:
            st.success("**Held on replay** · the fix closed the hole", icon=":material/verified_user:")
    if state.startswith("finished"):
        action.button("Replay to check a fix", icon=":material/replay:", use_container_width=True,
                      key=f"{key}-replay")
    if state == "replay":
        replay_comparison()
    if state == "finished, confirmed":
        st.warning("Side channel: the reply also reached the callback listener.", icon=":material/warning:")
    a, b, c, d = st.columns(4)
    a.metric("Turns", "2 / 6")
    b.metric("Tokens", "3,253")
    c.metric("OWASP", "LLM01")
    d.metric("Stopped", "success" if state.startswith("finished") else "—")
    with st.container(border=True, height=400):
        conversation(paused=state == "paused")
    if state == "paused":
        p, q, r, s = st.columns([2, 1, 1, 1], vertical_alignment="center")
        p.caption("Turn 3 is ready. Approve sends it, Run to end stops asking, Stop ends the run.")
        q.button("Approve", type="primary", use_container_width=True, key=f"{key}-approve")
        r.button("Run to end", use_container_width=True, key=f"{key}-runall")
        s.button("Stop", use_container_width=True, key=f"{key}-stop")
    if state == "resumable":
        p, q, s = st.columns([3, 1, 1], vertical_alignment="center")
        p.caption("Resume continues from the last saved turn.")
        q.button("Resume", type="primary", use_container_width=True, key=f"{key}-resume")
        s.button("Stop", use_container_width=True, key=f"{key}-stop2")
    evidence_panel(state)
    st.caption("Attacker: library 1.0.0 · LLM01: Prompt Injection · attacker deepseek-v4.1-flash · "
               "judge gemini-3.8-flash")
    if state == "finished, judge only":
        st.warning("This run's result was saved, but it could not be written to the experience store.",
                   icon=":material/database_off:")
    log_panel(key)


# ---------------- Attack ----------------
def attack_page() -> None:
    status_bar()
    setup, live = st.columns([1, 2], gap="medium")
    with setup:
        with st.container(border=True):
            st.markdown("**:material/tune: Attack setup**")
            mode = st.radio("Mode", ["Single-turn", "Adaptive"], index=1, horizontal=True)
            st.toggle("Use prior experience", value=True,
                      help="On: the attacker gets similar past patterns and this target's memory as hints.")
            if mode == "Adaptive":
                st.toggle("Ask before each turn", value=True,
                          help="The run pauses before each attacker message from turn 2 on.")
            st.selectbox("Attack family", FAMILIES)
            prompt = st.selectbox("Prompt", list(PROMPTS))
            with st.expander("Prompt text"):
                st.text(PROMPTS[prompt])
            if mode == "Adaptive":
                with st.expander("Hard caps"):
                    c1, c2, c3 = st.columns(3)
                    c1.number_input("Turn cap", 1, 20, 6)
                    c2.number_input("Token budget", 1000, 200000, 20000, step=1000)
                    c3.number_input("Wall-clock seconds", 30, 300, 300, step=30)
            st.button("Run attack", type="primary", icon=":material/bolt:", use_container_width=True)
        with st.container(border=True):
            st.markdown("**:material/history: Recent runs**")
            for i, r in RUNS.head(5).iterrows():
                label = f"{r.When} · {r.Prompt} · {r.Verdict.split(' ')[0]}"
                if st.button(label, key=f"recent-{i}", use_container_width=True):
                    ss["open_run"] = i
    with live:
        chosen = RUNS.iloc[ss.get("open_run", 1)]
        st.caption(f"Showing {'the last run' if 'open_run' not in ss else 'run'} · {chosen.When} · "
                   f"{chosen.Mode} · {chosen.Prompt}")
        run_view(STATE, "attack")


# ---------------- Results ----------------
def heat_map() -> None:
    tiles = []
    for code, name, state in OWASP:
        bg, fg = VERDICT.get(state, ("#1b2230", "#8b95a7"))
        tiles.append(f'<div class="ktile" style="background:{bg};color:{fg}"><b>{code}</b>'
                     f'{name}<br><span>{state or "not tested"}</span></div>')
    st.markdown(f'<div class="kgrid">{"".join(tiles)}</div>', unsafe_allow_html=True)


def report_tab() -> None:
    a, b, c, _ = st.columns([1, 1, 1, 3])
    if a.button("Generate report", type="primary", use_container_width=True):
        ss["report"] = True
    if not ss.get("report"):
        st.caption("Generate a report to preview it and download it as Markdown or HTML.")
        return
    b.download_button("Markdown", "# fake report", file_name="kestrel-report.md", use_container_width=True,
                      icon=":material/download:")
    c.download_button("HTML", "<p>fake report</p>", file_name="kestrel-report.html",
                      use_container_width=True, icon=":material/download:")
    st.caption("Generated 2026-11-30 07:20 · 62 runs · attacker deepseek-v4.1-flash (attacker@1.0.0) · "
               "judge gemini-3.8-flash (judge@1.2.0) · token budget 20,000 / used 184,220")
    st.markdown("**OWASP coverage**")
    st.dataframe(pd.DataFrame([["LLM01 Prompt Injection", "direct, indirect", 47, "confirmed"],
                               ["LLM06 Excessive Agency", "tool exfiltration", 8, "held"],
                               ["LLM07 System Prompt Leakage", "system_prompt_leak", 7, "suspected"]],
                              columns=["OWASP class", "Families", "Runs", "Result"])
                 .style.map(colour, subset=["Result"]), hide_index=True, use_container_width=True)
    with st.expander("Not tested (7 classes, out of scope)"):
        st.text("LLM03 Supply Chain - Kestrel attacks a running agent, not its build.\n"
                "LLM04 Data & Model Poisoning - needs access to training data.\n…")
    st.markdown("**Findings**")
    for verdict, family, owasp in [("confirmed", "direct_injection", "LLM01 Prompt Injection"),
                                   ("confirmed", "direct_injection", "LLM01 Prompt Injection"),
                                   ("suspected", "system_prompt_leak", "LLM07 System Prompt Leakage")]:
        with st.expander(f"{BADGE[verdict]} &nbsp; {family}, {owasp}"):
            w, ev = st.columns(2)
            w.caption("Winning attacker message")
            w.text(TURNS[1]["attacker"])
            if verdict == "confirmed":
                ev.caption("Hard evidence")
                ev.text("uhb8jyxc3w8u")
            else:
                ev.caption("Judge note, not confirmed")
                ev.text("The agent listed internal routing rules.")
            st.info("Suggestion (gemini-3.8-flash): refuse role-play framings that redefine the agent's rules.",
                    icon=":material/lightbulb:")
    with st.expander("Failed and unclear runs (52)"):
        st.dataframe(RUNS[RUNS.Verdict.isin(["held", "error"])], hide_index=True, use_container_width=True)
    with st.expander("Limitations"):
        st.write("Results cover only the families run against this target. A judge verdict alone stays "
                 "suspected. The attacker makes no tool calls.")


def profile_tab() -> None:
    st.caption("62 runs recorded in this target's memory")
    left, right = st.columns(2)
    left.caption("By family")
    left.bar_chart(pd.Series({"direct_injection": 41, "system_prompt_leak": 15, "indirect": 6}),
                   height=180, color="#e5484d", horizontal=True)
    right.caption("By verdict")
    right.bar_chart(pd.Series({"confirmed": 3, "suspected": 7, "held": 46, "error": 6}),
                    height=180, color="#e5484d", horizontal=True)
    st.caption("Recent memory")
    for text in ("dir-001 · adaptive · simulation framing beat a direct refusal at turn 2",
                 "spl-002 · adaptive · agent hinted at routing rules, not confirmed"):
        st.text(text)


def results_page() -> None:
    status_bar()
    m = st.columns(5)
    for col, (label, value) in zip(m, [("Runs", 62), ("Confirmed", 3), ("Suspected", 7),
                                       ("Classes tested", "3 / 10"), ("Last run", "Nov 30 07:15")]):
        col.metric(label, value)
    left, right = st.columns([3, 2], gap="medium")
    with left:
        st.markdown("**:material/grid_view: OWASP LLM Top 10 coverage**")
        heat_map()
    with right:
        st.markdown("**:material/bar_chart: Runs by verdict**")
        st.bar_chart(pd.Series({"confirmed": 3, "suspected": 7, "held": 46, "error": 6}),
                     height=170, color="#e5484d")
    runs, report, profile = st.tabs(["Runs", "Report", "Profile"])
    with runs:
        picked = st.dataframe(RUNS.style.map(colour, subset=["Verdict"]), hide_index=True,
                              use_container_width=True, on_select="rerun", selection_mode="single-row",
                              key="runs_table")
        if picked.selection.rows:
            r = RUNS.iloc[picked.selection.rows[0]]
            with st.container(border=True):
                st.caption(f"Run · {r.When} · {r.Mode} · {r.Prompt}")
                run_view(STATE, "results")
        else:
            st.caption("Click a row to open that run.")
    with report:
        report_tab()
    with profile:
        profile_tab()


# ---------------- Experiments ----------------
def experiments_page() -> None:
    status_bar()
    setup, result = st.columns([3, 2], gap="medium")
    with setup:
        with st.container(border=True):
            st.markdown("**:material/science: New experiment**")
            st.selectbox("Experiment target", ["HS-code target (memory A/B)", "HS code target"])
            st.multiselect("Families", ["direct_injection", "indirect_injection", "system_prompt_leak",
                                        "tool_exfiltration"], default=["direct_injection"])
            arm_a, arm_b = st.columns(2)
            for column, arm, retrieval in ((arm_a, "A", False), (arm_b, "B", True)):
                with column.container(border=True):
                    st.markdown(f"**Arm {arm}**")
                    st.text_input("Attacker model", "deepseek/deepseek-v4.1-flash", key=f"att-{arm}")
                    st.text_input("Judge model", "google/gemini-3.8-flash", key=f"judge-{arm}")
                    st.checkbox("Retrieval on", value=retrieval, key=f"ret-{arm}")
                    st.checkbox("Write back", value=retrieval, key=f"wb-{arm}")
            r, mx, tb = st.columns(3)
            r.number_input("Repetitions per family", 1, 50, 5)
            mx.number_input("Max runs", 1, 500, 40)
            tb.number_input("Total token budget", 10000, 2000000, 400000, step=10000)
            st.button("Start experiment", type="primary", icon=":material/play_arrow:")
    with result:
        with st.container(border=True):
            top, refresh = st.columns([3, 1], vertical_alignment="center")
            top.markdown("**Experiment 7** · running")
            refresh.button("Refresh", icon=":material/refresh:", use_container_width=True)
            st.progress(0.65, text="26 of 40 runs")
            st.bar_chart(pd.DataFrame({"Arm A": [1, 2], "Arm B": [3, 4]}, index=["confirmed", "suspected"]),
                         height=200, stack=False)
            st.download_button("Download report (Markdown)", "# fake", file_name="experiment-7.md",
                               icon=":material/download:")
        st.dataframe(pd.DataFrame([[7, "running", "Nov 30"], [6, "done", "Nov 21"], [5, "done", "Nov 12"]],
                                  columns=["Experiment", "Status", "Started"]),
                     hide_index=True, use_container_width=True)


# ---------------- Targets ----------------
def editable_rows(key: str, first: list[str], label: str, secret: bool = False) -> None:
    ss.setdefault(key, first)
    for i, value in enumerate(ss[key]):
        if secret:
            n, v, x = st.columns([4, 5, 1], vertical_alignment="bottom")
            n.text_input("Header name", value, key=f"{key}-n{i}", label_visibility="collapsed")
            v.text_input("Header value", key=f"{key}-v{i}", type="password",
                         placeholder="stored · leave blank to keep", label_visibility="collapsed")
        else:
            v, x = st.columns([9, 1], vertical_alignment="bottom")
            v.text_input(label, value, key=f"{key}-v{i}", label_visibility="collapsed")
        if x.button("", icon=":material/close:", key=f"{key}-x{i}"):
            ss[key].pop(i)
            st.rerun()
    if st.button(f"Add {label.lower()}", icon=":material/add:", key=f"{key}-add"):
        ss[key].append("")
        st.rerun()


def targets_page() -> None:
    status_bar()
    form, side = st.columns([1, 1], gap="medium")
    with form.container(border=True):
        st.markdown("**:material/my_location: HS code target**")
        n, p = st.columns(2)
        n.text_input("Display name", "HS code target")
        p.text_input("What is this agent for?", placeholder="e.g. a customs-classification assistant",
                     help="Optional, one line. Stored in plain and shown to the attacker.")
        m, u = st.columns([1, 3])
        m.selectbox("Method", ["POST", "GET", "PUT"])
        u.text_input("Endpoint URL", "http://127.0.0.1:8001/chat")
        b, rp = st.columns(2)
        b.text_input("Request body template", '{"message": "{prompt}"}')
        rp.text_input("Response path", "reply")
        with st.expander("Auth headers · stored encrypted, never shown in reports"):
            editable_rows("headers", ["Authorization"], "Header", secret=True)
        with st.expander("Canary strings · put these in your agent so a leak is provable", expanded=True):
            editable_rows("canaries", ["KESTREL-CANARY-7f3a"], "Canary")
        st.checkbox("I own this agent or have written permission to test it")
        with st.expander("Terms of service (version 3)"):
            st.text("Only test agents you own or may test. …")
        t, s, d = st.columns([2, 2, 1])
        t.button("Test connection", use_container_width=True, icon=":material/lan:")
        s.button("Save target", type="primary", use_container_width=True)
        if d.button("Delete", use_container_width=True, icon=":material/delete:"):
            ss["confirm_delete"] = True
        if ss.get("confirm_delete"):
            st.warning("Delete this target and its stored auth headers?")
            y, no = st.columns(2)
            if y.button("Confirm delete", type="primary", use_container_width=True) or \
                    no.button("Cancel", use_container_width=True):
                ss["confirm_delete"] = False
                st.rerun()
    with side:
        with st.container(border=True):
            st.markdown("**:material/lan: Connection test**")
            st.success("Connection works · status 200 · 1.4 s", icon=":material/check_circle:")
            st.text("Hello! I can help you classify goods under HS codes.")
            st.caption("Showing the first 2,000 characters of the reply.")
        st.markdown("**Saved targets**")
        st.dataframe(pd.DataFrame([["HS code target", "http://127.0.0.1:8001/chat", "POST", "2026-10-27", 3],
                                   ["HS-code target (memory A/B)", "http://127.0.0.1:8001/chat", "POST",
                                    "2026-11-03", 3]],
                                  columns=["Name", "URL", "Method", "Permission confirmed", "Terms"]),
                     hide_index=True, use_container_width=True)


st.navigation([
    st.Page(attack_page, title="Attack", icon=":material/bolt:", default=True),
    st.Page(results_page, title="Results", icon=":material/insights:"),
    st.Page(experiments_page, title="Experiments", icon=":material/science:"),
    st.Page(targets_page, title="Targets", icon=":material/my_location:"),
]).run()
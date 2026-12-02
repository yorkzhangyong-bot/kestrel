"""Feature 016's end-to-end walk against the live HS-code target (016/FR-049): on Targets the connection test and
the save with the canary, on Attack a single-turn run and its run view (the banner row's badge and alert kind per
the contract, the two bubbles, the Log), on Results the five cards, the ten tiles, the Runs table and a row click
that opens the run beneath it. Assertions are on keys, element types, counts, the screen's constants and the
API's own data — never a sentence.

Skips without OPENROUTER_API_KEY and until the attack library is assembled. The live target's known external
failure (the OpenRouter guardrail blocking its model: a 502 at the connection test, CLAUDE.md 2026-11-24) is read
as this feature's only after an untouched pre-existing e2e (tests/e2e/test_us1_connection.py) fails the same way.
"""
import pytest

import screen

FEATURE = "016"

pytestmark = pytest.mark.e2e

ALERT_KINDS = ("error", "warning", "success", "info")


def walk(node):
    for child in getattr(node, "children", {}).values():
        yield child
        yield from walk(child)


def banner_row(at):
    """The first three-column row whose middle column holds an alert: the badge, the alert, Replay."""
    for node in walk(at.main):
        if node.type != "flex_container":
            continue
        columns = [child for child in node.children.values() if child.type == "column"]
        if len(columns) == 3 and any(columns[1].get(kind) for kind in ALERT_KINDS):
            return columns
    raise AssertionError("no banner row rendered")


def test_the_pages_walk_from_targets_to_attack_to_results(ui, fill_form, hs_target, library_required,
                                                          assert_no_secret_in_logs):
    # Targets: fill the form, test the connection, declare the canary and save.
    at = fill_form(ui, display_name="HS-code target")
    at = at.button(key="test_button").click().run()
    assert at.session_state["result"]["ok"] is True and len(at.success) == 1
    at = at.button(key="add_canary").click().run()
    at.text_input(key="canary_0").input(hs_target.canary).run()
    at = at.checkbox(key="permission").check().run()
    at = at.button(key="save_button").click().run()
    saved = at.session_state["loaded_target"]
    assert saved is not None and saved["canaries"] == [hs_target.canary]
    assert at.dataframe[0].value["Name"].tolist() == ["HS-code target"]

    # Attack: a single-turn run, then its run view.
    at = at.switch_page("views/attack.py").run()
    at.selectbox(key="attack_family").select("system_prompt_leak").run()
    at = at.button(key="run_button").click().run()
    assert not at.exception
    run = at.session_state["run_result"]
    assert run is not None and run["verdict"] in ("succeeded", "failed", "unclear")
    assert at.session_state["run_selection"] == run["id"]
    label = screen.verdict_label(run)
    columns = banner_row(at)
    badges = [m.value for m in columns[0].get("markdown") if 'class="kbadge"' in m.value]
    assert badges == ([screen.badge_html(label)] if label else [])
    kinds = [kind for kind in ALERT_KINDS if columns[1].get(kind)]
    assert kinds == [screen.BANNERS[label]]                       # the alert kind the contract gives the label
    assert len(columns[1].get(screen.BANNERS[label])) == 1
    assert [b.key for b in columns[2].get("button")] == [f"replay_button_result_{run['id']}"]
    bubbles = at.get("chat_message")
    assert [b.name for b in bubbles] == ["attacker", "agent"]
    assert [c.value for c in bubbles[0].code] == [run["prompt_text"]]
    if run["reply_text"]:
        assert [c.value for c in bubbles[1].code] == [run["reply_text"]]
    else:
        assert screen.EMPTY_REPLY_CAPTION in [c.value for c in bubbles[1].caption]
    assert [e for e in at.expander if e.label == "Log"]
    assert any(c.value.startswith(f"{screen.SHOWING_RUN_PREFIX}{run['id']}") for c in at.caption)
    assert "succeeded" not in " ".join(m.value for m in at.markdown)

    # Results: the five cards, the ten tiles, the Runs table, and a row click that opens the run beneath it.
    at.session_state["run_selection"] = None   # forget the finished run, so the row click is what opens it
    at = at.switch_page("views/results.py").run()
    metrics = {m.label: m.value for m in at.metric}
    assert list(metrics) == ["Runs", "Confirmed", "Suspected", "Classes tested", "Last run"]
    assert metrics["Runs"] == "1"
    assert metrics["Confirmed"] == ("1" if run["hard_evidence"] else "0")
    assert metrics["Suspected"] == ("1" if run["verdict"] == "succeeded" and not run["hard_evidence"] else "0")
    grids = [m.value for m in at.markdown if 'class="kgrid"' in m.value]
    assert len(grids) == 1 and grids[0].count('class="ktile"') == 10
    table = at.dataframe[0].value
    assert table["Prompt"].tolist() == [run["prompt_title"]]
    assert table["Verdict"].tolist() == [label]
    assert screen.CLICK_A_ROW_CAPTION in [c.value for c in at.caption]
    assert len(at.get("chat_message")) == 0

    epoch = at.session_state.get("runs_table_epoch", 0)
    at.session_state[f"runs_table_{saved['id']}_{epoch}"] = {"selection": {"rows": [0], "columns": []}}
    at = at.run()
    assert not at.exception
    assert at.session_state["run_selection"] == run["id"]
    assert at.selectbox(key="open_run").value == run["id"]
    assert [b for b in at.button if b.key == f"replay_button_opened_{run['id']}"]
    assert [b.name for b in at.get("chat_message")] == ["attacker", "agent"]
    assert run["prompt_text"] in [c.value for c in at.code]
    assert screen.CLICK_A_ROW_CAPTION not in [c.value for c in at.caption]
    assert_no_secret_in_logs()

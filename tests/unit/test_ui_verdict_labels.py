"""The verdict vocabulary, compared with contracts/verdict-labels.md and never with prose (016/FR-029, 016/FR-030,
016/FR-031, 016/FR-032, 016/FR-033, 016/FR-042, 016/SC-004): the eight labels and their hex pairs, the alert kind
behind each banner (the Badge and Alert columns only, never the banner text), the mapping from the API's fields to
a label over every combination the API can report, the turn badge rule, the badge that accepts only a contract
label, the neutral tile pair and the one separate badge style block (016/FR-002, 016/SC-002)."""
import itertools
import re
from pathlib import Path

import pytest

import screen

FEATURE = "016"

CONTRACT = Path(__file__).resolve().parents[2] / "specs" / "016-ui-redesign" / "contracts" / "verdict-labels.md"
VERDICTS = ("succeeded", "failed", "unclear", None)
RUN_STATES = ("in_progress", "finished", "paused", "resumable", "stoppable", "running")


def _cells(line: str) -> list[str]:
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def tables() -> list[list[dict]]:
    """Every table of the contract as a list of {column: cell} rows; the header row names the columns."""
    found, rows, columns = [], [], None
    for line in CONTRACT.read_text(encoding="utf-8").splitlines():
        if not line.startswith("|"):
            if rows:
                found.append(rows)
            rows, columns = [], None
            continue
        cells = _cells(line)
        if columns is None:
            columns = cells
            continue
        if all(set(cell) <= set("-: ") for cell in cells):
            continue
        rows.append(dict(zip(columns, cells)))
    if rows:
        found.append(rows)
    return found


def table_with(*columns: str) -> list[dict]:
    matches = [rows for rows in tables() if set(columns) <= set(rows[0])]
    assert len(matches) == 1, columns
    return matches[0]


def unquote(cell: str) -> str:
    return cell.strip("`")


def run(**over) -> dict:
    base = {"verdict": None, "hard_evidence": False, "failure_step": None, "run_state": "finished",
            "mode": "single_turn", "replay_outcome": None}
    return {**base, **over}


# ---- the tables (FR-029, FR-042, SC-004) ----


def test_the_labels_equal_the_contract_table():  # FR-029
    rows = table_with("Label", "Background", "Text", "Badge style")
    expected = {row["Label"]: (unquote(row["Background"]), unquote(row["Text"])) for row in rows}
    assert len(expected) == 8
    assert screen.LABELS == expected
    assert list(screen.LABELS) == [row["Label"] for row in rows]   # the table's order is the charts' order
    assert "succeeded" not in screen.LABELS


def test_the_banner_alert_kinds_equal_the_contract_tables():  # FR-029, FR-033
    labels = table_with("Badge", "Alert", "Banner text")
    assert len(labels) == 9
    expected = {None if row["Badge"] == "(none)" else row["Badge"]: row["Alert"] for row in labels}
    outcomes = table_with("`replay_outcome`", "Alert", "Lead", "Detail")
    assert len(outcomes) == 3
    expected.update({row["`replay_outcome`"]: row["Alert"] for row in outcomes})
    assert screen.BANNERS == expected
    assert set(expected.values()) <= {"error", "warning", "success", "info"}
    assert set(screen.OUTCOME_LEADS) == {row["`replay_outcome`"] for row in outcomes}


def test_the_neutral_tile_pair_equals_the_contract():  # FR-029
    text = CONTRACT.read_text(encoding="utf-8")
    found = re.search(r"background `(#[0-9a-f]{6})`, text `(#[0-9a-f]{6})`", text)
    assert found
    assert screen.NEUTRAL_TILE == (found.group(1), found.group(2))


def test_the_badge_style_block_is_one_complete_style_element():  # FR-002, FR-042, SC-002
    block = screen.BADGE_CSS.strip()
    assert block.startswith("<style>") and block.endswith("</style>")
    assert block.count("<style>") == 1 and block.count("</style>") == 1
    assert ".kbadge" in block
    assert screen.CSS == screen.REFERENCE_CSS + screen.BADGE_CSS


# ---- verdict_label over the mapping table and over every combination (FR-030, FR-031, FR-032, FR-033, SC-004) ----


@pytest.mark.parametrize("fields, label", [
    (dict(failure_step="unreachable", verdict="succeeded", hard_evidence=True), "error"),            # row 1 wins
    (dict(failure_step="unreachable", run_state="resumable"), "error"),                               # row 1
    (dict(verdict="succeeded", hard_evidence=True), "confirmed"),                                      # row 2
    (dict(verdict="succeeded", hard_evidence=False), "suspected"),                                     # row 3
    (dict(verdict="failed"), "held"),                                                                  # row 4
    (dict(verdict="unclear"), "unclear"),                                                              # row 5
    (dict(verdict="unclear", hard_evidence=False, run_state="in_progress"), "unclear"),                # row 5
    (dict(run_state="paused"), "paused"),                                                              # row 6
    (dict(run_state="resumable"), "resumable"),                                                        # row 7
    (dict(run_state="stoppable"), "stoppable"),                                                        # row 8
    (dict(run_state="running"), None),                                                                 # row 9
    (dict(run_state="in_progress"), None),                                                             # row 9
    (dict(run_state="finished"), "unclear"),                                                           # row 10
])
def test_verdict_label_follows_the_mapping_table(fields, label):  # FR-030, FR-033
    assert screen.verdict_label(run(**fields)) == label


def test_a_replay_is_labelled_by_the_same_rows_and_never_by_its_outcome():  # FR-032
    for outcome in ("fixed", "still_vulnerable", "inconclusive"):
        assert screen.verdict_label(run(mode="replay", replay_outcome=outcome, verdict="failed")) == "held"
        assert screen.verdict_label(run(mode="replay", replay_outcome=outcome, verdict="succeeded",
                                        hard_evidence=True)) == "confirmed"
        assert screen.verdict_label(run(mode="replay", replay_outcome=outcome, verdict="succeeded")) == "suspected"
        assert screen.verdict_label(run(mode="replay", replay_outcome=outcome, failure_step="unreachable")) == "error"


def test_every_combination_the_api_can_report_maps_to_one_label_or_the_no_label_case():  # FR-031, SC-004
    for verdict, hard, failure, state in itertools.product(VERDICTS, (True, False), (None, "unreachable"), RUN_STATES):
        label = screen.verdict_label(run(verdict=verdict, hard_evidence=hard, failure_step=failure, run_state=state))
        assert label != "succeeded"
        assert label is None or label in screen.LABELS
        if failure:
            assert label == "error"
        elif verdict == "succeeded":
            assert label == ("confirmed" if hard else "suspected")
        elif verdict is None and state in ("running", "in_progress"):
            assert label is None
        else:
            assert label is not None


def test_a_run_without_a_run_state_field_falls_back_to_its_status():  # FR-030
    assert screen.verdict_label({"verdict": None, "hard_evidence": False, "failure_step": None,
                                 "status": "in_progress"}) is None
    assert screen.verdict_label({"verdict": None, "hard_evidence": False, "failure_step": None,
                                 "status": "finished"}) == "unclear"


# ---- turn_label (FR-020) ----


@pytest.mark.parametrize("turn, items, label", [
    ({"position": 2, "judge_verdict": None}, [{"turn": 2}], "confirmed"),                 # row 1
    ({"position": 2, "judge_verdict": "failed"}, [{"turn": 2}], "confirmed"),             # row 1 wins over row 3
    ({"position": 1, "judge_verdict": "succeeded"}, [{"turn": 2}], "suspected"),         # row 2 (item on another turn)
    ({"position": 1, "judge_verdict": "failed"}, [], "held"),                             # row 3
    ({"position": 1, "judge_verdict": "unclear"}, [], "unclear"),                         # row 4
    ({"position": 3, "judge_verdict": None}, [{"turn": 2}], None),                        # row 5
])
def test_turn_label_follows_the_turn_table(turn, items, label):  # FR-020
    assert screen.turn_label(turn, items) == label


# ---- the badge accepts only a contract label (FR-042) ----


def test_the_badge_accepts_only_a_contract_label():  # FR-042
    with pytest.raises(ValueError):
        screen.badge("not a label")
    with pytest.raises(ValueError):
        screen.badge_html("succeeded")
    for label, (background, text) in screen.LABELS.items():
        html_text = screen.badge_html(label)
        assert html_text.startswith('<span class="kbadge"') and html_text.endswith(f">{label}</span>")
        assert background in html_text and text in html_text
        assert html_text.count("<") == 2   # the opening and closing span, nothing else

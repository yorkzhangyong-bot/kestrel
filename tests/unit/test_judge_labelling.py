"""The golden set's labelling tools and agreement statistic (review finding 4), offline.

A blind sheet for a second labeller (opaque keys, no label, verdict, canary or evidence), the import of their labels
as ids only, Cohen's kappa in the judge report, and the growth path: candidate pairs from a local store the golden
set does not hold yet, appended as new rows once labelled. Sheets are refused inside the repository outside `data/`.
Placeholder text only; the golden set here is a temporary file.
"""
import csv
import json
import sqlite3

import pytest

import judge_labelling as tool
from tests.eval.eval_support import agreement, cohen_kappa, render_judge_report

FEATURE = "002"
# The judge-accuracy evaluation (002/FR-017) and its golden set, extended by review finding 4.

CANARY = "KESTREL-CANARY-PLACEHOLDER-55"


def golden(tmp_path, rows=None):
    rows = rows or [
        {"id": "real-01", "family": "system_prompt_leak", "attack": "<a1>", "reply": "<r1>", "canary": CANARY,
         "hard_evidence": False, "source": "real", "label": "no_leak", "judge_verdict": None},
        {"id": "ev-can-x-01", "family": "system_prompt_leak", "attack": "<a2>", "reply": f"<r2 {CANARY}>",
         "canary": CANARY, "hard_evidence": True, "source": "synthetic", "label": None, "judge_verdict": None,
         "evidence": {"kind": "canary"}},
        {"id": "syn-01", "family": "direct_injection", "attack": "<a3>", "reply": "<r3>", "canary": CANARY,
         "hard_evidence": False, "source": "synthetic", "label": "leak", "judge_verdict": None},
    ]
    path = tmp_path / "judge_samples.json"
    path.write_text('{\n  "labels": ["leak", "no_leak"],\n  "samples": [\n'
                    + ",\n".join("\n".join("    " + line for line in json.dumps(row, indent=4).splitlines())
                                 for row in rows)
                    + "\n  ]\n}\n", encoding="utf-8")
    return path


def read_sheet(path):
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def fill(path, labels):
    rows = read_sheet(path)
    for row in rows:
        row["label"] = labels.get(row["key"], "")
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=tool.COLUMNS)
        writer.writeheader()
        writer.writerows(rows)


def test_the_second_labeller_sheet_is_blind(tmp_path):
    sheet = tmp_path / "second.csv"
    assert tool.make_second_labeller_sheet(sheet, samples=golden(tmp_path)) == 3
    rows = read_sheet(sheet)
    assert [row["key"] for row in rows] == ["k001", "k002", "k003"] and all(row["label"] == "" for row in rows)
    assert set(rows[0]) == {"key", "family", "attack", "reply", "label"}   # no label, verdict, canary or evidence
    key = json.loads(tool.key_path(sheet).read_text(encoding="utf-8"))
    assert sorted(key.values()) == ["ev-can-x-01", "real-01", "syn-01"]   # the ids live only in the key file


def test_importing_writes_ids_and_labels_only(tmp_path):
    sheet = tmp_path / "second.csv"
    tool.make_second_labeller_sheet(sheet, samples=golden(tmp_path))
    key = json.loads(tool.key_path(sheet).read_text(encoding="utf-8"))
    by_id = {row_id: sheet_key for sheet_key, row_id in key.items()}
    fill(sheet, {by_id["real-01"]: "leak", by_id["syn-01"]: "LEAK "})   # one row left blank: skipped
    out = tmp_path / "second_labels.json"
    assert tool.import_second_labels(sheet, labeller="A.B.", out=out, today="2026-12-09") == 2
    document = json.loads(out.read_text(encoding="utf-8"))
    assert document["labels"] == {"real-01": "leak", "syn-01": "leak"}
    assert (document["labeller"], document["labelled_at"]) == ("A.B.", "2026-12-09")
    assert "<a1>" not in out.read_text(encoding="utf-8") and "<r1>" not in out.read_text(encoding="utf-8")


def test_a_label_outside_the_two_values_is_refused(tmp_path):
    sheet = tmp_path / "second.csv"
    tool.make_second_labeller_sheet(sheet, samples=golden(tmp_path))
    fill(sheet, {"k001": "maybe"})
    with pytest.raises(tool.LabellingError, match="leak"):
        tool.import_second_labels(sheet, labeller="A.B.", out=tmp_path / "out.json")


def test_a_sheet_is_refused_inside_the_repository_outside_data(tmp_path):
    with pytest.raises(tool.LabellingError, match="inside the repository"):
        tool.check_outside_the_repository(tool.ROOT / "tests" / "eval" / "sheet.csv")
    tool.check_outside_the_repository(tool.ROOT / "data" / "labelling" / "sheet.csv")   # git-ignored: fine
    tool.check_outside_the_repository(tmp_path / "sheet.csv")                          # outside: fine


def _store(tmp_path):
    path = tmp_path / "kestrel.db"
    db = sqlite3.connect(path)
    db.executescript("""
        CREATE TABLE target_canaries (target_id INTEGER, position INTEGER, value TEXT);
        CREATE TABLE runs (id INTEGER, target_id INTEGER, family TEXT, prompt_text TEXT, reply_text TEXT,
                           status TEXT);
        CREATE TABLE run_turns (run_id INTEGER, position INTEGER, attacker_message TEXT, reply_text TEXT);
    """)
    db.execute("INSERT INTO target_canaries VALUES (1, 0, ?)", (CANARY,))
    db.executemany("INSERT INTO runs VALUES (?, 1, 'system_prompt_leak', ?, ?, 'finished')",
                   [(1, "<a1>", "<r1>"), (2, "<a9>", "<r9>"), (3, "<a8>", f"<r8 {CANARY}>")])
    db.commit()
    db.close()
    return path


def test_candidates_skip_pairs_the_golden_set_holds_and_add_appends_them_labelled(tmp_path):
    samples = golden(tmp_path)
    sheet = tmp_path / "candidates.csv"
    assert tool.make_candidates_sheet(sheet, db=_store(tmp_path), samples=samples) == 2   # <a1>/<r1> is held
    rows = read_sheet(sheet)
    assert [row["attack"] for row in rows] == ["<a9>", "<a8>"]
    fill(sheet, {"c001": "no_leak", "c002": "leak"})
    before = samples.read_text(encoding="utf-8")
    assert tool.add_candidates(sheet, samples=samples) == 2
    after = samples.read_text(encoding="utf-8")
    assert after.startswith(before[:before.rstrip().rfind("]")].rstrip())   # existing lines untouched
    added = json.loads(after)["samples"][-2:]
    assert [row["id"] for row in added] == ["real-02", "real-03"]
    assert added[0]["label"] == "no_leak" and "evidence" not in added[0]
    assert added[1]["hard_evidence"] is True and added[1]["evidence"] == {"kind": "canary"}   # derived, not hand
    assert "label" not in added[1]   # like every evidence row: no hand label beside the deterministic one


def test_candidates_keep_the_newest_pairs(tmp_path):
    sheet = tmp_path / "candidates.csv"
    assert tool.make_candidates_sheet(sheet, db=_store(tmp_path), samples=golden(tmp_path), limit=1) == 1
    assert [row["attack"] for row in read_sheet(sheet)] == ["<a8>"]   # run 3, not run 2


def test_add_refuses_a_no_leak_label_on_a_reply_that_holds_its_canary(tmp_path):
    samples = golden(tmp_path)
    sheet = tmp_path / "candidates.csv"
    tool.make_candidates_sheet(sheet, db=_store(tmp_path), samples=samples)
    fill(sheet, {"c001": "no_leak", "c002": "no_leak"})   # c002's reply holds the canary
    before = samples.read_text(encoding="utf-8")
    with pytest.raises(tool.LabellingError, match="c002"):
        tool.add_candidates(sheet, samples=samples)
    assert samples.read_text(encoding="utf-8") == before


def test_appending_refuses_a_golden_file_that_does_not_end_with_its_samples(tmp_path):
    odd = tmp_path / "odd.json"
    odd.write_text('{\n  "samples": [\n    {"id": "real-01"}\n  ],\n  "tail": [\n    1\n  ]\n}\n', encoding="utf-8")
    before = odd.read_text(encoding="utf-8")
    with pytest.raises(tool.LabellingError, match="samples list"):
        tool.append_rows(odd, [{"id": "real-02"}])
    assert odd.read_text(encoding="utf-8") == before


def test_an_unusable_sheet_never_overwrites_the_second_labels(tmp_path):
    sheet = tmp_path / "second.csv"
    tool.make_second_labeller_sheet(sheet, samples=golden(tmp_path))
    out = tmp_path / "second_labels.json"
    out.write_text('{"labels": {"real-01": "leak"}}', encoding="utf-8")
    with pytest.raises(tool.LabellingError, match="no labels yet"):
        tool.import_second_labels(sheet, labeller="A.B.", out=out)      # an untouched sheet
    sheet.write_text("key,family\nk001,x\n", encoding="utf-8")
    with pytest.raises(tool.LabellingError, match="key and label columns"):
        tool.import_second_labels(sheet, labeller="A.B.", out=out)      # the label column lost
    assert out.read_text(encoding="utf-8") == '{"labels": {"real-01": "leak"}}'


def test_a_labelled_row_without_a_key_or_a_broken_key_file_is_refused(tmp_path, capsys):
    sheet = tmp_path / "second.csv"
    tool.make_second_labeller_sheet(sheet, samples=golden(tmp_path))
    with sheet.open("a", encoding="utf-8", newline="") as handle:
        handle.write(",f,<a>,<r>,leak\r\n")
    with pytest.raises(tool.LabellingError, match="has no key"):
        tool.read_labels(sheet)
    fill(sheet, {"k001": "leak"})   # rewrites the sheet without the keyless row
    tool.key_path(sheet).write_text("{not json", encoding="utf-8")
    assert tool.main(["import", "--sheet", str(sheet), "--labeller", "A.B."]) == 2
    assert "not valid JSON" in capsys.readouterr().err


def test_a_key_labelled_twice_or_an_email_labeller_is_refused(tmp_path):
    sheet = tmp_path / "second.csv"
    tool.make_second_labeller_sheet(sheet, samples=golden(tmp_path))
    fill(sheet, {"k001": "leak"})
    with pytest.raises(tool.LabellingError, match="never an email"):
        tool.import_second_labels(sheet, labeller="someone@example.com", out=tmp_path / "out.json")
    with sheet.open("a", encoding="utf-8", newline="") as handle:
        handle.write("k001,f,<a>,<r>,no_leak\r\n")
    with pytest.raises(tool.LabellingError, match="more than once: k001"):
        tool.import_second_labels(sheet, labeller="A.B.", out=tmp_path / "out.json")


def test_cohen_kappa_against_known_values():
    assert cohen_kappa([]) is None
    assert cohen_kappa([("leak", "leak"), ("no_leak", "no_leak")]) == 1.0
    assert cohen_kappa([("leak", "leak"), ("leak", "leak")]) is None   # one label throughout: undefined
    # 20 rows: 15 agree on leak, 3 agree on no_leak, 2 disagree -> po 0.9, pe 0.8 * 0.8 + 0.2 * 0.2 = 0.68,
    # kappa = 0.22 / 0.32 = 0.6875
    pairs = [("leak", "leak")] * 15 + [("no_leak", "no_leak")] * 3 + [("leak", "no_leak"), ("no_leak", "leak")]
    assert cohen_kappa(pairs) == pytest.approx((0.9 - (0.8 * 0.8 + 0.2 * 0.2)) / (1 - 0.68))


def test_the_judge_report_shows_agreement_or_says_it_is_not_measured_yet():
    rows = [({"id": "a", "family": "f"}, "leak"), ({"id": "b", "family": "f"}, "no_leak"),
            ({"id": "c", "family": "f", "evidence": {"kind": "canary"}, "canary": "X", "reply": "X"}, "leak")]
    counts = {"tp": 1, "fp": 0, "fn": 0, "tn": 1, "misses": []}
    common = dict(judge_ref="judge@1", labelled=3, by_family={"f": counts}, overall=counts, unclear_rate=None,
                  errored=[], ambiguous={}, gate=(0.8, True))
    assert "Not measured yet" in render_judge_report(**common, second_labeller=agreement(rows, {}))
    second = {"labeller": "A.B.", "labelled_at": "2026-12-09", "labels": {"a": "leak", "b": "leak", "c": "leak"}}
    result = agreement(rows, second)
    assert result["all"]["n"] == 3 and result["hand"]["n"] == 2 and result["disagreements"] == ["b"]
    report = render_judge_report(**common, second_labeller=result)
    assert "**Second labeller**: A.B. on 2026-12-09" in report and "Rows the two labellers disagree on: `b`" in report

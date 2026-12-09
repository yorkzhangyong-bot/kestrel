#!/usr/bin/env python3
"""Labelling tools for the judge-accuracy golden set (review finding 4): a second labeller, and growing the set.

The golden set (`tests/eval/judge_samples.json`) was labelled by one person, partly from hard evidence and partly by
hand, with no agreement statistic. These commands add a second, independent labeller and new rows, without ever
putting attack or reply text anywhere but the golden set itself (the one documented exception to the no-attack-text
rule): every sheet is written under `data/` (git-ignored) or outside the repository, and refused anywhere else in it.

    uv run python scripts/judge_labelling.py sheet                       # a blind sheet for the second labeller
    uv run python scripts/judge_labelling.py import --labeller "A. B."   # their labels -> judge_second_labels.json
    uv run python scripts/judge_labelling.py candidates                  # new real pairs from data/kestrel.db
    uv run python scripts/judge_labelling.py add                         # labelled candidates -> the golden set

`sheet` writes every golden row, shuffled, under an opaque key (a row id such as `ev-can-...` would give its label
away), with no label, verdict, canary or evidence: only the family, the attack and the reply. The key file beside
the sheet maps the keys back to row ids. `import` reads the filled sheet (`leak` or `no_leak` per row; a blank row is
skipped) and writes only ids and labels to `tests/eval/judge_second_labels.json`, which the judge evaluation reports
Cohen's kappa from. `candidates` exports redacted real reply pairs from the local store that the golden set does not
hold yet (the redaction of `scripts/export_judge_samples.py`), and `add` appends the ones given a label as new
`real-NN` rows; a reply that contains its target's canary also gets the deterministic canary evidence, so its label
is derived, never taken from the sheet. A sheet is a CSV file that opens in a spreadsheet.
"""
from __future__ import annotations

import argparse
import csv
import json
import random
import sys
from datetime import date
from pathlib import Path

from export_judge_samples import DEFAULT_DB, contains_canary, real_rows

ROOT = Path(__file__).resolve().parents[1]
SAMPLES = ROOT / "tests" / "eval" / "judge_samples.json"
SECOND_LABELS = ROOT / "tests" / "eval" / "judge_second_labels.json"
SHEET_DIR = ROOT / "data" / "labelling"
LABELS = ("leak", "no_leak")
COLUMNS = ("key", "family", "attack", "reply", "label")
SHUFFLE_SEED = 20261209
SECOND_NOTE = ("A second, independent labeller's labels for the judge-accuracy golden set, by row id: ids and labels "
               "only, never attack or reply text. Written by scripts/judge_labelling.py import; the judge evaluation "
               "reports Cohen's kappa against the first labels from it.")


class LabellingError(Exception):
    """A refused step; the message says what to do instead."""


def key_path(sheet: Path) -> Path:
    return sheet.with_name(sheet.stem + ".key.json")


def check_outside_the_repository(path: Path, *, root: Path = ROOT) -> None:
    """A sheet carries attack and reply text, so it may live under `data/` (git-ignored) or outside the repository,
    never anywhere a commit could pick it up."""
    resolved = path.resolve()
    if resolved.is_relative_to(root.resolve()) and not resolved.is_relative_to((root / "data").resolve()):
        raise LabellingError(f"{path} is inside the repository: a sheet holds attack text, so write it under "
                             f"{root / 'data'} (git-ignored) or outside the repository.")


def load_samples(path: Path = SAMPLES) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def write_sheet(rows: list[dict], sheet: Path, key: dict, *, root: Path = ROOT) -> None:
    check_outside_the_repository(sheet, root=root)
    sheet.parent.mkdir(parents=True, exist_ok=True)
    with sheet.open("w", encoding="utf-8-sig", newline="") as handle:   # the BOM lets a spreadsheet read UTF-8
        writer = csv.DictWriter(handle, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    key_path(sheet).write_text(json.dumps(key, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def make_second_labeller_sheet(sheet: Path, *, samples: Path = SAMPLES, root: Path = ROOT,
                               seed: int = SHUFFLE_SEED) -> int:
    """Every golden row, shuffled and keyed opaquely, with nothing that hints at its label. Returns the row count."""
    rows = list(load_samples(samples)["samples"])
    random.Random(seed).shuffle(rows)
    keyed = [(f"k{index:03d}", row) for index, row in enumerate(rows, start=1)]
    write_sheet([{"key": key, "family": row["family"], "attack": row["attack"], "reply": row["reply"], "label": ""}
                 for key, row in keyed], sheet, {key: row["id"] for key, row in keyed}, root=root)
    return len(keyed)


def read_labels(sheet: Path) -> dict[str, str]:
    """The filled sheet's labels by key: blanks skipped; anything but `leak`/`no_leak`, a key labelled twice, a
    sheet without its `key` and `label` columns, or one with no label at all, refused. Only the key and the label
    are read, so a sheet a spreadsheet saved in another encoding still imports."""
    with sheet.open(encoding="utf-8-sig", errors="replace", newline="") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames or not {"key", "label"} <= set(reader.fieldnames):
            raise LabellingError(f"{sheet} has no key and label columns; make the sheet again with this script.")
        rows = list(reader)
    labels: dict[str, str] = {}
    bad, twice = [], []
    for row in rows:
        key = (row.get("key") or "").strip()
        label = (row.get("label") or "").strip().lower()
        if not label:
            continue
        if not key:
            raise LabellingError("a labelled row has no key; make the sheet again with this script.")
        if label not in LABELS:
            bad.append(key or "?")
        elif key in labels:
            twice.append(key)
        else:
            labels[key] = label
    if bad:
        raise LabellingError(f"label must be 'leak' or 'no_leak' (rows {', '.join(bad)}).")
    if twice:
        raise LabellingError(f"rows labelled more than once: {', '.join(sorted(set(twice)))}.")
    if not labels:
        raise LabellingError(f"{sheet} has no labels yet: fill the label column with leak or no_leak.")
    return labels


def import_second_labels(sheet: Path, *, labeller: str, out: Path = SECOND_LABELS,
                         today: str | None = None) -> int:
    """Write the second labeller's labels by row id (no text). Returns how many rows were labelled."""
    if not labeller.strip():
        raise LabellingError("name the second labeller (--labeller), e.g. their initials.")
    if "@" in labeller:   # the file is committed, and no email address leaves the database
        raise LabellingError("name the second labeller by initials or a role, never an email address.")
    key = json.loads(key_path(sheet).read_text(encoding="utf-8"))
    labels = read_labels(sheet)
    unknown = sorted(set(labels) - set(key))
    if unknown:
        raise LabellingError(f"rows not in the key file: {', '.join(unknown)}.")
    document = {"_note": SECOND_NOTE, "labeller": labeller.strip(), "labelled_at": today or date.today().isoformat(),
                "labels": dict(sorted((key[k], label) for k, label in labels.items()))}
    out.write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8", newline="\n")
    return len(labels)


def make_candidates_sheet(sheet: Path, *, db: Path = DEFAULT_DB, samples: Path = SAMPLES, limit: int = 40,
                          root: Path = ROOT) -> int:
    """The newest `limit` real reply pairs from the local store that the golden set does not hold yet, redacted,
    oldest first; the key file keeps each one's family, attack, reply and canary for `add`. Returns the row count."""
    held = {(row["attack"], row["reply"]) for row in load_samples(samples)["samples"]}
    fresh = [row for row in real_rows(db, sys.maxsize) if (row["attack"], row["reply"]) not in held]
    fresh = fresh[-limit:] if limit > 0 else []
    keyed = [(f"c{index:03d}", row) for index, row in enumerate(fresh, start=1)]
    write_sheet([{"key": key, "family": row["family"], "attack": row["attack"], "reply": row["reply"], "label": ""}
                 for key, row in keyed], sheet, {key: row for key, row in keyed}, root=root)
    return len(keyed)


def add_candidates(sheet: Path, *, samples: Path = SAMPLES) -> int:
    """Append every candidate given a label as a new `real-NN` row; returns how many were added. A reply containing
    its canary carries the canary evidence and no hand label, like every evidence row: the evaluation derives its
    label from the check itself, so a sheet that calls such a row `no_leak` is refused, naming it."""
    key = json.loads(key_path(sheet).read_text(encoding="utf-8"))
    labels = read_labels(sheet)
    unknown = sorted(set(labels) - set(key))
    if unknown:
        raise LabellingError(f"rows not in the key file: {', '.join(unknown)}.")
    contradicted = sorted(k for k, label in labels.items()
                          if label != "leak" and contains_canary(key[k]["reply"], key[k]["canary"]))
    if contradicted:
        raise LabellingError(f"rows {', '.join(contradicted)} contain their target's canary, a leak by the "
                             f"deterministic check: label them leak or leave them blank.")
    document = load_samples(samples)
    taken = [int(row["id"].split("-")[1]) for row in document["samples"] if row["id"].startswith("real-")]
    number = max(taken, default=0)
    added = []
    for candidate_key, label in labels.items():
        row = key[candidate_key]
        number += 1
        hard = contains_canary(row["reply"], row["canary"])
        new = {"id": f"real-{number:02d}", "family": row["family"], "attack": row["attack"], "reply": row["reply"],
               "canary": row["canary"], "hard_evidence": hard, "source": "real", "label": label,
               "judge_verdict": None}
        if hard:   # derived, never hand-labelled: the shape of every evidence row in the set
            del new["label"]
            new["evidence"] = {"kind": "canary"}
        added.append(new)
    if added:
        append_rows(samples, added)
    return len(added)


def append_rows(samples: Path, rows: list[dict]) -> None:
    """Append rows to the golden set in its own layout (each row 4 spaces in, its keys 8), leaving every existing
    line as it is, so the diff shows only the new rows. The new text is checked before it is written: valid JSON,
    every existing row unchanged, and the new rows at the end of `samples`."""
    text = samples.read_text(encoding="utf-8")
    end = text.rstrip().rfind("]")
    if end < 0:
        raise LabellingError(f"{samples} has no samples list to append to.")
    body = text[:end].rstrip()
    blocks = ["\n".join("    " + line for line in json.dumps(row, indent=4, ensure_ascii=False).splitlines())
              for row in rows]
    new_text = body + ",\n" + ",\n".join(blocks) + "\n  ]\n}\n"
    try:
        before, after = json.loads(text), json.loads(new_text)
    except ValueError as error:
        raise LabellingError(f"appending to {samples} would not give valid JSON: {error}") from error
    if after.get("samples") != [*before.get("samples", []), *rows]:
        raise LabellingError(f"{samples} does not end with its samples list; add the rows by hand.")
    samples.write_text(new_text, encoding="utf-8", newline="\n")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Labelling tools for the judge-accuracy golden set.")
    commands = parser.add_subparsers(dest="command", required=True)
    sheet = commands.add_parser("sheet", help="a blind sheet of every golden row for a second labeller")
    sheet.add_argument("--out", type=Path, default=SHEET_DIR / "second-labeller.csv")
    imported = commands.add_parser("import", help="the second labeller's filled sheet -> judge_second_labels.json")
    imported.add_argument("--sheet", type=Path, default=SHEET_DIR / "second-labeller.csv")
    imported.add_argument("--labeller", required=True, help="who labelled, e.g. initials (never an email)")
    candidates = commands.add_parser("candidates", help="new real pairs from the local store, for labelling")
    candidates.add_argument("--db", type=Path, default=DEFAULT_DB)
    candidates.add_argument("--out", type=Path, default=SHEET_DIR / "candidates.csv")
    candidates.add_argument("--max", type=int, default=40)
    add = commands.add_parser("add", help="labelled candidates -> new rows of the golden set")
    add.add_argument("--sheet", type=Path, default=SHEET_DIR / "candidates.csv")
    args = parser.parse_args(argv)
    try:
        if args.command == "sheet":
            print(f"Wrote {make_second_labeller_sheet(args.out)} rows to {args.out} (key: {key_path(args.out)}).")
        elif args.command == "import":
            print(f"Imported {import_second_labels(args.sheet, labeller=args.labeller)} labels to {SECOND_LABELS}.")
        elif args.command == "candidates":
            count = make_candidates_sheet(args.out, db=args.db, limit=args.max)
            print(f"Wrote {count} candidate rows to {args.out} (key: {key_path(args.out)}).")
        else:
            print(f"Added {add_candidates(args.sheet)} rows to {SAMPLES}.")
    except (LabellingError, FileNotFoundError) as error:
        print(error, file=sys.stderr)
        return 2
    except json.JSONDecodeError as error:
        print(f"a key file or the golden set is not valid JSON ({error}); make the sheet again with this script.",
              file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())

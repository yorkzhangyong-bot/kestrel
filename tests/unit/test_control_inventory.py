"""The control inventory's one rule (016/FR-010, 016/SC-001): every row of
specs/016-ui-redesign/contracts/control-inventory.md whose Part is at most CURRENT_PART names at least one
`<file>::<test>` proof, and every proof it names is a test function that exists in that file under tests/ — so a
row can never point at a test that was renamed or dropped. The six deferred actions keep their spinners
(a structural count over ui/screen.py's AST, never the sentence)."""
import ast
import re
from pathlib import Path

FEATURE = "016"

CURRENT_PART = 2   # both parts shipped: every row's proof is checked (tasks.md T049)
ROOT = Path(__file__).resolve().parents[2]
INVENTORY = ROOT / "specs" / "016-ui-redesign" / "contracts" / "control-inventory.md"
PROOF_RE = re.compile(r"`(tests/[^`:]+\.py)::([A-Za-z_][A-Za-z0-9_]*)`")
PENDING_RUNNERS = ["run_pending_test", "run_pending_run", "run_pending_replay", "run_pending_resume",
                   "run_pending_stop", "run_pending_decision"]


def _cells(line: str) -> list[str]:
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def inventory_rows() -> list[dict]:
    """Every data row of every table, as {column: cell}; a table's header row names its columns."""
    rows, columns = [], None
    for line in INVENTORY.read_text(encoding="utf-8").splitlines():
        if not line.startswith("|"):
            columns = None
            continue
        cells = _cells(line)
        if columns is None:
            columns = cells
            continue
        if all(set(cell) <= set("-: ") for cell in cells):
            continue   # the separator row
        rows.append(dict(zip(columns, cells)))
    return rows


def functions_defined_in(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return {node.name for node in tree.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))}


def test_every_row_of_the_current_part_names_proofs_that_exist():  # FR-010, SC-001
    rows = inventory_rows()
    assert len(rows) >= 100
    checked, missing = 0, []
    for row in rows:
        if int(row["Part"]) > CURRENT_PART:
            continue
        proofs = PROOF_RE.findall(row["Proven by"])
        assert proofs, f"row {row['#']} names no proof"
        for file, name in proofs:
            checked += 1
            path = ROOT / file
            if not path.is_file() or name not in functions_defined_in(path):
                missing.append(f"row {row['#']}: {file}::{name}")
    assert missing == []
    assert checked > 100


def test_the_six_deferred_actions_keep_their_spinners():  # FR-010, SC-001
    tree = ast.parse((ROOT / "ui" / "screen.py").read_text(encoding="utf-8"))
    functions = {node.name: node for node in tree.body if isinstance(node, ast.FunctionDef)}
    for name in PENDING_RUNNERS:
        spinners = 0
        for node in ast.walk(functions[name]):
            if not isinstance(node, ast.With):
                continue
            for item in node.items:
                call = item.context_expr
                if (isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute) and call.func.attr == "spinner"
                        and call.args and isinstance(call.args[0], ast.Constant) and isinstance(call.args[0].value, str)):
                    spinners += 1
        assert spinners == 1, name

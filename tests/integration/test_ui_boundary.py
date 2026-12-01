"""The screen only renders and calls the API: nothing in ui/ may import kestrel (plan, Structure Decision); since
feature 016 the rule covers every file under ui/ (the entry point, ui/screen.py and the page files under
ui/views/), and no folder named `pages` may sit beside the entry point (016/FR-005, 016/FR-044)."""
import ast
from pathlib import Path

UI_DIR = Path(__file__).resolve().parents[2] / "ui"


def test_ui_scripts_exist():
    assert (UI_DIR / "app.py").is_file()
    assert (UI_DIR / "api_client.py").is_file()
    assert (UI_DIR / "screen.py").is_file()
    for page in ("attack", "results", "experiments", "targets"):
        assert (UI_DIR / "views" / f"{page}.py").is_file(), page


def test_ui_never_imports_kestrel():
    offenders = []
    for path in sorted(UI_DIR.rglob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                names = [node.module]
            else:
                continue
            offenders += [f"{path.name}: {name}" for name in names if name == "kestrel" or name.startswith("kestrel.")]
    assert offenders == []


def test_no_pages_folder_beside_the_entry_point():  # 016/FR-005
    # AppTest resets its pages-directory flag on every run and, when ui/pages/ exists, runs a page file alone
    # through the legacy multipage path: the entry point, its sidebar, the bootstrap and the CSS never run.
    assert not (UI_DIR / "pages").exists()

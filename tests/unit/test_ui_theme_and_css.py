"""The reference theme and CSS, compared with the reference copy, never with prose (016/FR-001, 016/FR-002,
016/SC-002): the repository-root theme file carries exactly the reference's five keys and values, and the screen
injects the reference's CSS string character for character, followed in part 2 by exactly one separate badge
style block."""
import ast
import tomllib
from pathlib import Path

import screen

FEATURE = "016"

ROOT = Path(__file__).resolve().parents[2]
THEME_KEYS = {"base", "primaryColor", "backgroundColor", "secondaryBackgroundColor", "textColor"}


def _theme(path: Path) -> dict:
    return tomllib.loads(path.read_text(encoding="utf-8"))["theme"]


def _reference_css() -> str:
    """The string literal assigned to the module-level name CSS in the reference copy (parsed, never imported:
    the reference is a Streamlit script that runs on import)."""
    tree = ast.parse((ROOT / "docs" / "ui" / "mockup.py").read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "CSS" for t in node.targets):
            assert isinstance(node.value, ast.Constant) and isinstance(node.value.value, str)
            return node.value.value
    raise AssertionError("docs/ui/mockup.py assigns no module-level CSS string")


def test_the_root_theme_equals_the_reference_theme():  # FR-001, SC-002
    root = _theme(ROOT / ".streamlit" / "config.toml")
    reference = _theme(ROOT / "docs" / "ui" / ".streamlit" / "config.toml")
    assert root == reference
    assert set(root) == THEME_KEYS and set(reference) == THEME_KEYS


def test_the_injected_css_is_the_reference_css_verbatim():  # FR-002, SC-002
    assert screen.REFERENCE_CSS == _reference_css()
    # Part 2 appends exactly one separate, complete badge style block after the reference's CSS and nothing else.
    assert screen.CSS == screen.REFERENCE_CSS + screen.BADGE_CSS
    block = screen.BADGE_CSS.strip()
    assert block.startswith("<style>") and block.endswith("</style>")
    assert block.count("<style>") == 1 and block.count("</style>") == 1
    assert screen.CSS.count("<style>") == 2

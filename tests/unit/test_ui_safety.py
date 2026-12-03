"""Static safety rules over every file under ui/ (016/FR-042, 016/FR-043, 016/FR-044, 016/FR-046, 016/FR-056,
016/SC-005, 016/SC-006): HTML is enabled only inside the allowed functions of ui/screen.py, the deprecated
full-width option appears nowhere, nothing imports kestrel or the reference copy, no widget key is a mockup key,
and the screen reads only the allow-listed names of ui/api_client.py."""
import ast
from pathlib import Path

FEATURE = "016"

UI_DIR = Path(__file__).resolve().parents[2] / "ui"
# The four HTML sites of contracts/safety.md: the static CSS block, the status bar, the heat map and the badge.
HTML_SITES = {"inject_css", "status_bar", "heat_map", "badge"}
API_FUNCTIONS = {"get_config", "get_me", "test_connection", "list_targets", "save_target", "get_target",
                 "update_target", "delete_target", "attack_families", "attack_prompts", "run_attack", "resume_run",
                 "decide_run", "stop_run", "list_runs", "get_run", "replay_run", "get_run_log", "get_profile",
                 "get_report", "create_experiment", "list_experiments", "experiment_status", "experiment_result",
                 "experiment_report"}
API_ALLOWED = API_FUNCTIONS | {"ApiError", "base_url"}


def ui_files() -> list[Path]:
    files = sorted(UI_DIR.rglob("*.py"))
    assert files
    return files


def trees() -> list[tuple[Path, ast.Module]]:
    return [(path, ast.parse(path.read_text(encoding="utf-8"))) for path in ui_files()]


def _enclosing_functions(tree: ast.Module) -> dict[int, str]:
    """Map every node id to the name of the innermost function definition that contains it."""
    owner: dict[int, str] = {}

    def visit(node: ast.AST, current: str | None) -> None:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            current = node.name
        if current is not None:
            owner[id(node)] = current
        for child in ast.iter_child_nodes(node):
            visit(child, current)

    visit(tree, None)
    return owner


def _is_html_call(node: ast.Call) -> bool:
    """`st.html(...)`, `components.html(...)`, `st.components.v1.html(...)` and `getattr(st, "html")(...)` render
    HTML without the keyword."""
    if isinstance(node.func, ast.Attribute) and node.func.attr == "html":
        return True
    return (isinstance(node.func, ast.Name) and node.func.id == "getattr" and len(node.args) >= 2
            and isinstance(node.args[1], ast.Constant) and node.args[1].value == "html")


def _enables_html(keyword: ast.keyword) -> bool:
    """Any `unsafe_allow_html=` whose value is not the literal False — a variable, an expression, True."""
    return keyword.arg == "unsafe_allow_html" and not (isinstance(keyword.value, ast.Constant)
                                                       and keyword.value.value is False)


def test_html_is_enabled_only_at_the_allowed_sites():  # FR-042, FR-043, SC-005
    sites, html_calls = [], []
    for path, tree in trees():
        owner = _enclosing_functions(tree)
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            if _is_html_call(node):
                html_calls.append((path.name, owner.get(id(node))))
            for keyword in node.keywords:
                if _enables_html(keyword):
                    sites.append((path.name, owner.get(id(node))))
    assert sites, "the CSS block is injected with unsafe_allow_html=True"
    assert all(name == "screen.py" and function in HTML_SITES for name, function in sites), sites
    assert {function for _, function in sites} == HTML_SITES
    assert all(name == "screen.py" and function in HTML_SITES for name, function in html_calls), html_calls


def test_the_deprecated_full_width_option_appears_nowhere():  # FR-046, SC-006
    offenders = []
    for path, tree in trees():
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and any(k.arg == "use_container_width" for k in node.keywords):
                offenders.append(f"{path.name}:{node.lineno}")
    assert offenders == []
    assert not any("use_container_width" in path.read_text(encoding="utf-8") for path in ui_files())


def test_no_html_renderer_is_imported_from_components():  # FR-042
    """`from streamlit.components.v1 import html as anything` (or `from streamlit import html as anything`) would
    render HTML under another name."""
    offenders = []
    for path, tree in trees():
        for node in ast.walk(tree):
            if not (isinstance(node, ast.ImportFrom) and node.module):
                continue
            if node.module.startswith("streamlit.components"):
                offenders += [f"{path.name}: {node.module}.{alias.name}" for alias in node.names
                              if alias.name in ("html", "v1", "*")]
            elif node.module == "streamlit":
                offenders += [f"{path.name}: {node.module}.{alias.name}" for alias in node.names
                              if alias.name in ("html", "components", "*")]
    assert offenders == []


def test_nothing_under_ui_imports_kestrel_or_the_reference_copy():  # FR-044
    offenders = []
    for path, tree in trees():
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                names = [node.module]
            else:
                continue
            offenders += [f"{path.name}: {name}" for name in names
                          if name == "kestrel" or name.startswith("kestrel.") or name.split(".")[-1] == "mockup"]
    assert offenders == []


def test_no_widget_key_is_a_mockup_key():  # FR-044
    offenders = []
    for path, tree in trees():
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            for keyword in node.keywords:
                if keyword.arg == "key" and isinstance(keyword.value, ast.Constant) \
                        and str(keyword.value.value).startswith("mockup"):
                    offenders.append(f"{path.name}:{node.lineno}")
    assert offenders == []


def test_the_screen_reads_only_the_allow_listed_api_client_names():  # FR-056
    reads = set()
    for path, tree in trees():
        if path.name == "api_client.py":
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) \
                    and node.value.id == "api_client":
                reads.add(node.attr)
    assert reads <= API_ALLOWED, reads - API_ALLOWED
    assert API_FUNCTIONS <= reads   # every allow-listed function is read somewhere under ui/


def test_the_api_client_defines_exactly_the_allow_list():  # FR-056
    tree = ast.parse((UI_DIR / "api_client.py").read_text(encoding="utf-8"))
    public = set()
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.ClassDef)) and not node.name.startswith("_"):
            public.add(node.name)
        elif isinstance(node, ast.Assign):
            public.update(t.id for t in node.targets if isinstance(t, ast.Name) and not t.id.startswith("_"))
    assert public == API_ALLOWED | {"DEFAULT_API_URL"}


# The console's gate state (feature 017, FR-052): none of these three session keys is ever a widget key, so no
# client can set them through a widget. 017/FR-052.
GATE_SESSION_KEYS = {"demo_session", "user_email", "identity"}


def test_no_widget_key_is_a_gate_session_key():  # 017/FR-052
    offenders = []
    for path, tree in trees():
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            for keyword in node.keywords:
                if keyword.arg == "key" and isinstance(keyword.value, ast.Constant) \
                        and keyword.value.value in GATE_SESSION_KEYS:
                    offenders.append(f"{path.name}:{node.lineno}")
    assert offenders == []

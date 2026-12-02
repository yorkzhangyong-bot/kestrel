"""Login hygiene (017): the one new dependency, the secrets file's ignore rule, the example file's shape, and no
provider-specific identifier anywhere under ui/ or src/ (017/FR-012, 017/FR-013, 017/FR-015, 017/SC-006)."""
from __future__ import annotations

import re
import subprocess
import tomllib
from pathlib import Path

FEATURE = "017"

REPO_ROOT = Path(__file__).resolve().parents[2]
EXAMPLE_SECRETS = REPO_ROOT / ".streamlit" / "secrets.example.toml"
REAL_SECRETS = ".streamlit/secrets.toml"
AUTH_KEYS = {"redirect_uri", "cookie_secret", "client_id", "client_secret", "server_metadata_url"}
OPTIONAL_AUTH_KEYS = {"client_kwargs"}
PROVIDER_WORDS = ("auth0", "okta", "accounts.google")


def _dependency_spec(name: str) -> str:
    data = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    for entry in data["project"]["dependencies"]:
        match = re.match(r"^([A-Za-z0-9_.-]+)\s*(.*)$", entry)
        if match and match.group(1).lower() == name:
            return match.group(2)
    raise AssertionError(f"{name} is not declared in [project] dependencies")


def test_authlib_is_declared_with_a_floor_of_at_least_1_3_2():  # 017/FR-015
    spec = _dependency_spec("authlib")
    match = re.search(r">=\s*(\d+)\.(\d+)\.(\d+)", spec)
    assert match, f"authlib's dependency spec {spec!r} has no >= floor"
    assert tuple(int(part) for part in match.groups()) >= (1, 3, 2)


def test_the_secrets_file_is_git_ignored_and_not_tracked():  # 017/FR-013
    ignored = subprocess.run(["git", "check-ignore", "-q", REAL_SECRETS], cwd=REPO_ROOT)
    assert ignored.returncode == 0, ".streamlit/secrets.toml must be in the ignore list"
    tracked = subprocess.run(["git", "ls-files", "--error-unmatch", REAL_SECRETS], cwd=REPO_ROOT,
                             capture_output=True)
    assert tracked.returncode != 0, ".streamlit/secrets.toml must never be committed"


def test_the_example_secrets_file_carries_placeholders_only():  # 017/FR-013
    data = tomllib.loads(EXAMPLE_SECRETS.read_text(encoding="utf-8"))
    auth = data["auth"]
    keys = set(auth)
    assert AUTH_KEYS <= keys
    assert keys - AUTH_KEYS <= OPTIONAL_AUTH_KEYS
    for key in AUTH_KEYS:
        value = auth[key]
        assert isinstance(value, str)
        assert "<" in value and ">" in value, f"{key} must be a placeholder"
        assert len(value) <= 80


def test_no_provider_specific_identifier_appears_under_ui_or_src():  # 017/FR-012, 017/SC-006
    offenders = []
    for folder in ("ui", "src"):
        for path in (REPO_ROOT / folder).rglob("*.py"):
            text = path.read_text(encoding="utf-8").lower()
            for word in PROVIDER_WORDS:
                if word in text:
                    offenders.append(f"{path.relative_to(REPO_ROOT)}: {word}")
    assert offenders == []

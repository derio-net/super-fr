"""Tripwire: no test sets a per-kind `FR_SHIPPED_*_DIR` (spec 2026-11-28-s1-followups R14, #1700).

`FR_SHIPPED_WORKFLOWS_DIR`, `_VERIFICATIONS_DIR` and `_LENSES_DIR` are refused from fr 9.2
(R6). A test that sets one turns red the day a release crosses the gate, so tests set
`FR_SHIPPED_DEFAULTS_DIR` (see `tests/unit/shipped_env.py`). Unsetting one (`unset`,
`delenv`) and naming one in prose or an assertion are fine. Three files may set them, because
they test the refusal itself; the recorded transcript fixture is exempt (captured, never edited).
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

pytestmark = pytest.mark.own_artifacts

TESTS = Path(__file__).resolve().parents[1]
REPO_ROOT = TESTS.parent

ALLOWED = {
    "tests/unit/test_shipped_defaults_resolve.py",
    "tests/scenarios/config-homes.sh",
    "tests/scenarios/s1-followups.sh",
    "tests/unit/test_tripwire_shipped_env.py",
}
EXEMPT_DIRS = ("tests/fixtures/transcripts/",)

_NAME = r"FR_SHIPPED_(?:WORKFLOWS|VERIFICATIONS|LENSES)_DIR"
_SETTERS = (
    re.compile(rf"""(?:setenv|putenv)\(\s*["']{_NAME}["']"""),  # monkeypatch.setenv / os.putenv
    re.compile(rf"""environ\[\s*["']{_NAME}["']\s*\]\s*=(?!=)"""),  # os.environ[...] = / env[...] =
    re.compile(rf"""\w\[\s*["']{_NAME}["']\s*\]\s*=(?!=)"""),  # env["..."] = ...
    re.compile(rf"""["']{_NAME}["']\s*:"""),  # an env mapping's key
    re.compile(rf"""^\s*(?:export\s+)?{_NAME}="""),  # a line that assigns or exports it
)
_SHELL_INLINE = re.compile(rf"""(?:^|[\s;&|(]){_NAME}=""")  # `NAME=v cmd` inside a shell script


def sets_per_kind_variable(text: str, *, shell: bool = False) -> list[int]:
    """The 1-based line numbers of *text* that set a per-kind variable."""
    hits = []
    for number, line in enumerate(text.splitlines(), 1):
        if any(p.search(line) for p in _SETTERS) or (shell and _SHELL_INLINE.search(line)):
            hits.append(number)
    return hits


def test_the_scan_sees_every_way_of_setting_one() -> None:
    for line in (
        'monkeypatch.setenv("FR_SHIPPED_WORKFLOWS_DIR", str(d))',
        'os.environ["FR_SHIPPED_LENSES_DIR"] = str(d)',
        'env["FR_SHIPPED_VERIFICATIONS_DIR"] = str(d)',
        'env={"FR_SHIPPED_WORKFLOWS_DIR": str(d)}',
        "FR_SHIPPED_LENSES_DIR=/x",
        "export FR_SHIPPED_WORKFLOWS_DIR=/x",
    ):
        assert sets_per_kind_variable(line), line
    assert sets_per_kind_variable('FR_SHIPPED_LENSES_DIR="$d" fr lenses list', shell=True)


def test_the_scan_lets_unset_and_prose_through() -> None:
    for line in (
        'monkeypatch.delenv("FR_SHIPPED_WORKFLOWS_DIR", raising=False)',
        "unset FR_SHIPPED_DEFAULTS_DIR FR_SHIPPED_WORKFLOWS_DIR",
        '"FR_SHIPPED_VERIFICATIONS_DIR=/tmp/v fr verification walk --run w1",',
        "`$FR_SHIPPED_WORKFLOWS_DIR` is set on purpose",
        'assert "FR_SHIPPED_LENSES_DIR" not in message',
    ):
        assert not sets_per_kind_variable(line), line


def test_only_the_refusal_tests_set_a_per_kind_variable() -> None:
    offenders: dict[str, list[int]] = {}
    for path in sorted(TESTS.rglob("*")):
        rel = path.relative_to(REPO_ROOT).as_posix()
        if not path.is_file() or "__pycache__" in rel or rel in ALLOWED:
            continue
        if rel.startswith(EXEMPT_DIRS) or path.suffix not in {".py", ".sh", ".yaml", ".yml", ".md"}:
            continue
        hits = sets_per_kind_variable(path.read_text(errors="replace"), shell=path.suffix == ".sh")
        if hits:
            offenders[rel] = hits
    assert not offenders, (
        "set FR_SHIPPED_DEFAULTS_DIR (tests/unit/shipped_env.py), not a per-kind variable: "
        f"{offenders}"
    )

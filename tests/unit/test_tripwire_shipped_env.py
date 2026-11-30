"""Tripwire: no test sets a per-kind `FR_SHIPPED_*_DIR` (spec 2026-11-28-s1-followups R14, #1700).

`FR_SHIPPED_WORKFLOWS_DIR`, `_VERIFICATIONS_DIR` and `_LENSES_DIR` are refused from fr 9.2
(R6). A test that sets one turns red the day a release crosses the gate, so tests set
`FR_SHIPPED_DEFAULTS_DIR` (see `tests/unit/shipped_env.py`). Unsetting one (`unset`,
`delenv`) and naming one in prose or an assertion are fine. Three files may set them, because
they test the refusal itself; the recorded transcript fixture is exempt (captured, never edited).
"""

from __future__ import annotations

import ast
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
_NAME_RE = re.compile(rf"^{_NAME}$")
_CALLS = {"setenv", "putenv", "setdefault"}
# The text forms, over the WHOLE text so a call split across lines (what `ruff format`
# writes) is seen. `\s` spans a newline.
_SETTERS = (
    re.compile(rf"""(?:setenv|putenv|setdefault)\(\s*["']{_NAME}["']"""),
    re.compile(rf"""\w\[\s*["']{_NAME}["']\s*\]\s*=(?!=)"""),  # env["..."] = ...
    re.compile(rf"""["']{_NAME}["']\s*:"""),  # an env mapping's key
    re.compile(
        rf"""\b{_NAME}\s*=(?!=)"""
    ),  # a keyword (`dict(os.environ, NAME=v)`, `update(NAME=v)`)
)
_SHELL_INLINE = re.compile(rf"""(?:^|[\s;&|(]){_NAME}=""", re.MULTILINE)  # `NAME=v cmd`


def _is_name(node: ast.AST | None) -> bool:
    return (
        isinstance(node, ast.Constant)
        and isinstance(node.value, str)
        and bool(_NAME_RE.match(node.value))
    )


def _python_hits(tree: ast.AST) -> list[int]:
    """The lines of a Python module that set a per-kind variable: a call to
    `setenv`/`putenv`/`setdefault` naming one, a keyword argument spelled as one, a
    subscript store or a dict key, or a bare assignment. Names in strings and asserts are not."""
    hits: list[int] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            func = node.func
            called = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")
            if called in _CALLS and node.args and _is_name(node.args[0]):
                hits.append(node.lineno)
            hits += [k.value.lineno for k in node.keywords if k.arg and _NAME_RE.match(k.arg)]
        elif isinstance(node, ast.Subscript) and isinstance(node.ctx, ast.Store):
            if _is_name(node.slice):
                hits.append(node.lineno)
        elif isinstance(node, ast.Dict):
            hits += [k.lineno for k in node.keys if _is_name(k)]
        elif isinstance(node, ast.Assign):
            hits += [
                t.lineno for t in node.targets if isinstance(t, ast.Name) and _NAME_RE.match(t.id)
            ]
    return sorted(set(hits))


def _line_of(text: str, offset: int) -> int:
    return text.count("\n", 0, offset) + 1


def sets_per_kind_variable(text: str, *, shell: bool = False) -> list[int]:
    """The 1-based line numbers of *text* that set a per-kind variable.

    Python that parses is judged by its syntax tree. Anything else (a shell script, a
    fragment, a YAML file) is judged by patterns over the whole text, so a statement split
    over lines is seen. A shell script also counts `NAME=v cmd` and `export NAME=v`."""
    if not shell:
        try:
            return _python_hits(ast.parse(text))
        except SyntaxError:
            pass
    hits = {_line_of(text, m.start()) for p in _SETTERS for m in p.finditer(text)}
    if shell:
        hits |= {_line_of(text, m.start()) for m in _SHELL_INLINE.finditer(text)}
        hits |= {
            _line_of(text, m.start())
            for m in re.finditer(rf"^\s*export\s+{_NAME}\b", text, re.MULTILINE)
        }
    return sorted(hits)


def is_shell(path: Path) -> bool:
    """A shell script: a `.sh` file, or any file whose first line starts with `#!` (the
    fixture bins under tests/scenarios/fixtures have no extension)."""
    if path.suffix == ".sh":
        return True
    if path.suffix == ".py":
        return False
    try:
        with path.open("rb") as handle:
            return handle.readline().startswith(b"#!")
    except OSError:
        return False


def test_the_scan_sees_every_way_of_setting_one() -> None:
    for line in (
        'monkeypatch.setenv("FR_SHIPPED_WORKFLOWS_DIR", str(d))',
        'os.environ["FR_SHIPPED_LENSES_DIR"] = str(d)',
        'env["FR_SHIPPED_VERIFICATIONS_DIR"] = str(d)',
        'env={"FR_SHIPPED_WORKFLOWS_DIR": str(d)}',
        "FR_SHIPPED_LENSES_DIR=/x",
        "export FR_SHIPPED_WORKFLOWS_DIR=/x",
        'monkeypatch.setenv(\n    "FR_SHIPPED_LENSES_DIR", str(d)\n)',
        "env=dict(os.environ, FR_SHIPPED_LENSES_DIR=str(d))",
        "os.environ.update(FR_SHIPPED_LENSES_DIR=str(d))",
        'os.environ.setdefault("FR_SHIPPED_WORKFLOWS_DIR", str(d))',
        'os.environ.setdefault(\n    "FR_SHIPPED_VERIFICATIONS_DIR", "x")',
    ):
        assert sets_per_kind_variable(line, shell=False), line
    assert sets_per_kind_variable('FR_SHIPPED_LENSES_DIR="$d" fr lenses list', shell=True)


def test_a_file_with_a_shebang_is_shell_whatever_its_name(tmp_path: Path) -> None:
    bin_file = tmp_path / "fr"
    bin_file.write_text("#!/bin/sh\nFR_SHIPPED_LENSES_DIR=/x fr lenses list\n")
    assert is_shell(bin_file)
    assert not is_shell(tmp_path / "plain.txt")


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
        if rel.startswith(EXEMPT_DIRS):
            continue
        shell = is_shell(path)
        if not shell and path.suffix not in {".py", ".yaml", ".yml", ".md"}:
            continue
        hits = sets_per_kind_variable(path.read_text(errors="replace"), shell=shell)
        if hits:
            offenders[rel] = hits
    assert not offenders, (
        "set FR_SHIPPED_DEFAULTS_DIR (tests/unit/shipped_env.py), not a per-kind variable: "
        f"{offenders}"
    )

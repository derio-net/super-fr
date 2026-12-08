"""One authority decides queue requests (spec 2026-11-29-queue-overlap-authority R9, §D).

Read from the syntax tree: a queue request's requester and operator test go through
`QueueAuthority`, not through `viewer_login` or a login match spelled at the call site."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

pytestmark = pytest.mark.own_artifacts

SRC = Path(__file__).resolve().parents[2] / "packages/fr/src/fr"
QUEUE_CMD = SRC / "commands/triage_queue_cmd.py"
ENTRIES = SRC / "triage/operator_entries.py"


def _tree(path: Path) -> ast.Module:
    return ast.parse(path.read_text())


def _name(call: ast.Call) -> str:
    f = call.func
    return f.attr if isinstance(f, ast.Attribute) else f.id if isinstance(f, ast.Name) else ""


def _fn(tree: ast.Module, name: str) -> ast.FunctionDef:
    return next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == name)


def _adder_matches(fn: ast.FunctionDef) -> list[int]:
    adders = {"by", "login"}
    return [
        c.lineno
        for c in ast.walk(fn)
        if isinstance(c, ast.Call) and _name(c) == "matches" and c.args
        and isinstance(c.args[0], ast.Name) and c.args[0].id in adders
    ]  # fmt: skip


def test_no_queue_request_site_calls_viewer_login() -> None:
    for path in (QUEUE_CMD, ENTRIES):
        calls = [c.lineno for c in ast.walk(_tree(path))
                 if isinstance(c, ast.Call) and _name(c) == "viewer_login"]  # fmt: skip
        assert not calls, f"{path.name}:{calls} asks the forge for the viewer; use the authority"


def test_preapprove_takes_no_allowed_set() -> None:
    args = _fn(_tree(ENTRIES), "_preapprove").args
    names = [a.arg for a in (*args.args, *args.kwonlyargs)]
    assert "allowed" not in names


def test_no_adder_login_match_in_preapprove_or_queue_add() -> None:
    assert _adder_matches(_fn(_tree(ENTRIES), "_preapprove")) == []
    assert _adder_matches(_fn(_tree(QUEUE_CMD), "queue_add_command")) == []


def _calls(fn: ast.FunctionDef, *names: str) -> list[int]:
    return [c.lineno for c in ast.walk(fn) if isinstance(c, ast.Call) and _name(c) in names]


def test_no_login_match_of_any_shape_in_preapprove_or_queue_add() -> None:
    """Review p3-r3: not only `matches(by|login, ...)`: no `matches` or `allowed_authors` call
    at all in `_preapprove`, no `matches` call in `queue_add_command` (its PR-author check is
    `distrust`), and no `matches` import in the verb module, whatever the adder is called."""
    assert _calls(_fn(_tree(ENTRIES), "_preapprove"), "matches", "allowed_authors") == []
    assert _calls(_fn(_tree(QUEUE_CMD), "queue_add_command"), "matches") == []
    imported = [a.name for n in ast.walk(_tree(QUEUE_CMD)) if isinstance(n, ast.ImportFrom)
                for a in n.names]  # fmt: skip
    assert "matches" not in imported

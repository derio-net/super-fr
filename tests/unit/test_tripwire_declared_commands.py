"""R6 (spec 2026-11-29-release-app-hardening-2): a command a repo declares in
`.fr/triage.yaml` (`version.set`, `version.relock`, `mirrors`) runs only through the
contained runners, by structure, over every module of `fr.triage`."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

TRIAGE = Path(__file__).resolve().parents[2] / "packages" / "fr" / "src" / "fr" / "triage"
# `_run` is the git runner; `_run_isolated` is the contained runners' shared helper.
_ALLOWED_SUBPROCESS_FUNCS = {"_run", "_run_isolated", "run_mirror", "run_contained"}
_DECLARED = {"set_", "relock", "mirrors"}
# `Regen` is the record that carries the lists to the executor, not a runner.
_CONTAINED = {"run_contained", "run_mirror", "_run_version", "Regen"}


def _modules() -> list[Path]:
    return sorted(TRIAGE.rglob("*.py"))


def _imports_subprocess(tree: ast.AST) -> bool:
    for node in ast.walk(tree):
        if isinstance(node, ast.Import) and any(a.name == "subprocess" for a in node.names):
            return True
        if isinstance(node, ast.ImportFrom) and node.module == "subprocess":
            return True
    return False


def subprocess_import_breaches(source: str, name: str) -> list[str]:
    """(a) `subprocess` is imported nowhere but gitseam.py."""
    if name != "gitseam.py" and _imports_subprocess(ast.parse(source)):
        return [f"{name} imports subprocess"]
    return []


def _funcs(tree: ast.AST) -> list[ast.FunctionDef | ast.AsyncFunctionDef]:
    return [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef)]


def _uses_subprocess(func: ast.AST) -> bool:
    return any(isinstance(n, ast.Name) and n.id == "subprocess" for n in ast.walk(func))


def gitseam_function_breaches(source: str) -> list[str]:
    """(b) in gitseam.py only the runners (and their shared helper) call `subprocess`
    among the functions listed; others that do are the module's own git plumbing and must
    be named in `_GIT_PLUMBING` below; (c) the contained runners never call `_run`."""
    out: list[str] = []
    tree = ast.parse(source)
    for func in _funcs(tree):
        if func.name in _ALLOWED_SUBPROCESS_FUNCS or func.name in _GIT_PLUMBING:
            pass
        elif _uses_subprocess(func):
            out.append(f"{func.name} calls subprocess")
        if func.name in {"run_contained", "run_mirror"} and any(
            isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "_run"
            for n in ast.walk(func)
        ):
            out.append(f"{func.name} calls _run")
    return out


def declared_command_breaches(source: str) -> list[str]:
    """(d) in queue_exec.py `set_`, `relock` or `mirrors` reaches only the contained
    runners: any other call that takes one as an argument is a breach."""
    out: list[str] = []
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.Call):
            continue
        callee = node.func
        name = callee.attr if isinstance(callee, ast.Attribute) else getattr(callee, "id", "")
        args = [*node.args, *(k.value for k in node.keywords)]
        for arg in args:
            for sub in ast.walk(arg):
                if (
                    isinstance(sub, ast.Attribute)
                    and sub.attr in _DECLARED
                    and name not in _CONTAINED
                ):
                    out.append(f"{sub.attr} is passed to {name}")
    return out


# The module's git/process plumbing that predates the contained runners and is pinned by
# `tests/unit/test_forge_adapter_batch_ops.py`; a new name here needs the same argument.
_GIT_PLUMBING = {
    n.name
    for n in _funcs(ast.parse((TRIAGE / "gitseam.py").read_text(encoding="utf-8")))
    if _uses_subprocess(n) and n.name not in _ALLOWED_SUBPROCESS_FUNCS
}


@pytest.mark.parametrize("path", _modules(), ids=lambda p: str(p.relative_to(TRIAGE)))
def test_subprocess_is_imported_nowhere_but_gitseam(path: Path) -> None:
    assert subprocess_import_breaches(path.read_text(encoding="utf-8"), path.name) == []


def test_the_seams_subprocess_callers_are_the_known_runners() -> None:
    source = (TRIAGE / "gitseam.py").read_text(encoding="utf-8")
    assert gitseam_function_breaches(source) == []
    assert _ALLOWED_SUBPROCESS_FUNCS >= {"run_mirror", "run_contained"}


def test_the_declared_commands_reach_only_the_contained_runners() -> None:
    assert declared_command_breaches((TRIAGE / "queue_exec.py").read_text(encoding="utf-8")) == []


def test_the_contained_runners_exist() -> None:
    from fr.triage import gitseam

    assert callable(gitseam.run_contained) and callable(gitseam.run_mirror)


# ---- each rule fires on a planted source


def test_rule_a_fires_on_subprocess_outside_gitseam() -> None:
    assert subprocess_import_breaches("import subprocess\n", "evil.py") != []
    assert subprocess_import_breaches("from subprocess import run\n", "evil.py") != []
    assert subprocess_import_breaches("import subprocess\n", "gitseam.py") == []


def test_rule_b_fires_on_a_new_function_calling_subprocess() -> None:
    src = "import subprocess\ndef sneaky(c):\n    subprocess.run(c, shell=True)\n"
    assert gitseam_function_breaches(src) != []


def test_rule_c_fires_when_a_contained_runner_calls_run() -> None:
    for name in ("run_contained", "run_mirror"):
        assert gitseam_function_breaches(f"def {name}(a):\n    _run(a)\n") != []


def test_rule_d_fires_when_a_declared_command_goes_elsewhere() -> None:
    assert declared_command_breaches("def f(wt, v):\n    wt.run_fr(v.relock)\n") != []
    assert declared_command_breaches("def f(wt, v):\n    shell(v.set_)\n") != []
    assert declared_command_breaches("def f(wt, r):\n    wt.other(r.mirrors)\n") != []
    assert declared_command_breaches("def f(wt, v):\n    wt.run_contained(v.relock, 1)\n") == []

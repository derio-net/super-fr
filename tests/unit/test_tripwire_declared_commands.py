"""R6 (spec 2026-11-29-release-app-hardening-2): a command a repo declares in
`.fr/triage.yaml` (`version.set`, `version.relock`, `mirrors`) runs only through the
contained runners, by structure, over every module of `fr.triage`."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

pytestmark = pytest.mark.own_artifacts

TRIAGE = Path(__file__).resolve().parents[2] / "packages" / "fr" / "src" / "fr" / "triage"
# `_run` is the git runner; `_run_isolated` is the contained runners' shared helper.
# `run_program` (gates-and-queue R56) runs the repo's declared `queue.release_program` the way
# `run_mirror` runs a mirror: `mirror_env` as its whole environment, its own process group.
_ALLOWED_SUBPROCESS_FUNCS = {"_run", "_run_isolated", "run_mirror", "run_contained", "run_program"}
_DECLARED = {"set_", "relock", "mirrors"}
# `Regen` is the record that carries the lists to the executor, not a runner.
_CONTAINED = {"run_contained", "run_mirror", "_run_version", "Regen"}
# Callees that only test a declared list for presence (`bool`) or quote it in the text of a
# conflict hand-back brief (`conflict_brief`, queue_handback.py): neither runs a command.
# The wave driver's hand-back code that calls them moved into `fr.triage` with #1520.
_DESCRIBED = {"bool", "conflict_brief"}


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


# (d) A read of a declared command (`.set_`, `.relock`, `.mirrors`, or one named to
# `getattr`) is allowed only in the functions that hand it to a contained runner, or test it
# for presence: (module, enclosing function). `model.py` only defines the fields.
_ALLOWED_READS = {
    ("batch_merge.py", "unresolvable"),
    ("queue_exec.py", "_apply_slot"),
    ("queue_exec.py", "_regenerate"),
    ("queue_exec.py", "_resolve"),
    ("queue_exec.py", "_combine"),
    ("queue_exec.py", "_build"),
    # super-fr#2081: the landing proof makes the build's merge again, through the same `Regen`
    ("queue_exec.py", "_trees_unproven"),
    ("queue_exec.py", "_run_version"),
    # the wave driver (#1520): the executor's ports record (`mirrors=`, run by `run_mirror`
    # in queue_exec) and the conflict hand-back's presence test and brief text
    ("wave_driver_queue.py", "_queue_executor"),
    ("wave_driver_recovery.py", "_probe_conflict"),
    ("wave_driver_recovery.py", "_hand_back"),
}


def declared_command_breaches(source: str, name: str = "queue_exec.py") -> list[str]:
    """(d) in every `fr.triage` module a read of `set_`, `relock` or `mirrors` outside
    `_ALLOWED_READS` is a breach, and so is a call that takes one as an argument to anything
    but a contained runner (`_CONTAINED`); a `getattr` with the name as a literal is a read."""
    out: list[str] = []

    def walk(node: ast.AST, funcs: tuple[str, ...]) -> None:
        for child in ast.iter_child_nodes(node):
            inner = funcs
            if isinstance(child, ast.FunctionDef | ast.AsyncFunctionDef):
                inner = (*funcs, child.name)
            attr = None
            if isinstance(child, ast.Attribute) and child.attr in _DECLARED:
                attr = child.attr
            elif (
                isinstance(child, ast.Call)
                and isinstance(child.func, ast.Name)
                and child.func.id == "getattr"
                and len(child.args) >= 2
                and isinstance(child.args[1], ast.Constant)
                and child.args[1].value in _DECLARED
            ):
                attr = str(child.args[1].value)
            if (
                attr is not None
                and name != "model.py"
                and not any((name, f) in _ALLOWED_READS for f in inner)
            ):
                where = inner[-1] if inner else "<module>"
                out.append(f"{name}:{where} reads {attr}")
            if isinstance(child, ast.Call):
                callee = child.func
                called = (
                    callee.attr if isinstance(callee, ast.Attribute) else getattr(callee, "id", "")
                )
                for arg in [*child.args, *(k.value for k in child.keywords)]:
                    if (
                        isinstance(arg, ast.Attribute)
                        and arg.attr in _DECLARED
                        and called not in _CONTAINED | _DESCRIBED
                    ):
                        out.append(f"{name}: {arg.attr} is passed to {called}")
            walk(child, inner)

    walk(ast.parse(source), ())
    return out


# The seam's own git plumbing that calls `subprocess` besides the runners: pinned as a
# literal, so a new function that does fails (b) until it is named here and argued for.
_GIT_PLUMBING = {"git_ok"}


@pytest.mark.parametrize("path", _modules(), ids=lambda p: str(p.relative_to(TRIAGE)))
def test_subprocess_is_imported_nowhere_but_gitseam(path: Path) -> None:
    assert subprocess_import_breaches(path.read_text(encoding="utf-8"), path.name) == []


def test_the_seams_subprocess_callers_are_the_known_runners() -> None:
    source = (TRIAGE / "gitseam.py").read_text(encoding="utf-8")
    assert gitseam_function_breaches(source) == []
    assert _ALLOWED_SUBPROCESS_FUNCS >= {"run_mirror", "run_contained", "run_program"}


@pytest.mark.parametrize("path", _modules(), ids=lambda p: str(p.relative_to(TRIAGE)))
def test_the_declared_commands_reach_only_the_contained_runners(path: Path) -> None:
    assert declared_command_breaches(path.read_text(encoding="utf-8"), path.name) == []


def test_the_pinned_plumbing_is_what_gitseam_holds() -> None:
    tree = ast.parse((TRIAGE / "gitseam.py").read_text(encoding="utf-8"))
    held = {
        f.name
        for f in _funcs(tree)
        if _uses_subprocess(f) and f.name not in _ALLOWED_SUBPROCESS_FUNCS
    }
    assert held == _GIT_PLUMBING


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
    assert (
        declared_command_breaches("def _run_version(wt, v):\n    wt.run_contained(v.relock, 1)\n")
        == []
    )


def test_rule_d_fires_on_an_alias_a_getattr_and_another_module() -> None:
    alias = "def f(wt, v):\n    cmd = v.relock\n    wt.run_fr(cmd)\n"
    assert declared_command_breaches(alias) != []
    assert declared_command_breaches('def f(v):\n    return getattr(v, "relock")\n') != []
    assert declared_command_breaches("def f(v):\n    return v.set_\n", "other.py") != []
    assert declared_command_breaches("def _apply_slot(v):\n    return v.set_\n") == []

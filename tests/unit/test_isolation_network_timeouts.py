"""`_run_network` takes an optional cwd and stays bounded (isolation timeouts)."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

import pytest
from fr.isolation.local import LocalWorktreeDevcontainerTarget
from fr.isolation.types import IsolationError, IsolationState

from tests.unit.test_isolation import make_repo


class _Recorder:
    def __init__(self) -> None:
        self.cwds: list[Path | None] = []
        self.kwargs: list[dict[str, Any]] = []

    def __call__(
        self,
        argv: list[str],
        cwd: Path | None = None,
        check: bool = False,
        capture: bool = True,
        **kw: Any,
    ) -> subprocess.CompletedProcess[str]:
        # Select by argv: `_network_env` may probe `git config` first, which is
        # not the call under test (and is skipped when GIT_SSH* is set).
        if argv[:2] == ["git", "status"]:
            self.cwds.append(cwd)
            self.kwargs.append(kw)
        return subprocess.CompletedProcess(argv, 0, stdout="", stderr="")


def test_run_network_uses_given_cwd_and_a_timeout(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    other = tmp_path / "other"
    other.mkdir()
    rec = _Recorder()
    target = LocalWorktreeDevcontainerTarget(repo, runner=rec)
    target._run_network(["git", "status"], cwd=other)
    assert rec.cwds == [other]
    assert rec.kwargs[0]["timeout"] > 0


def test_run_network_defaults_to_repo_root(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    rec = _Recorder()
    target = LocalWorktreeDevcontainerTarget(repo, runner=rec)
    target._run_network(["git", "status"])
    assert rec.cwds == [target.repo_root]
    assert rec.kwargs[0]["timeout"] > 0


# --- phase 2: forge lookup and verify-merge fetches are bounded --------------


class _Scripted:
    """Records every call; answers by argv prefix. Never selects by position."""

    def __init__(self, answers: dict[tuple[str, ...], subprocess.CompletedProcess[str]]) -> None:
        self.answers = answers
        self.calls: list[tuple[list[str], Path | None, dict[str, Any]]] = []

    def __call__(
        self,
        argv: list[str],
        cwd: Path | None = None,
        check: bool = False,
        capture: bool = True,
        **kw: Any,
    ) -> subprocess.CompletedProcess[str]:
        self.calls.append((list(argv), cwd, kw))
        for prefix, res in self.answers.items():
            if tuple(argv[: len(prefix)]) == prefix:
                return res
        return subprocess.CompletedProcess(argv, 0, stdout="", stderr="")

    def select(self, *prefix: str) -> list[tuple[list[str], Path | None, dict[str, Any]]]:
        return [c for c in self.calls if tuple(c[0][: len(prefix)]) == prefix]


def _cp(rc: int = 0, out: str = "") -> subprocess.CompletedProcess[str]:
    return subprocess.CompletedProcess([], rc, stdout=out, stderr="")


@pytest.mark.parametrize(
    ("backend", "prefix"),
    [
        ("github", ("gh", "repo", "view")),
        ("gitlab", ("glab", "repo", "view")),
        ("gitea", ("tea", "api", "-i")),
    ],
)
def test_default_branch_lookup_is_bounded_and_falls_back_on_timeout(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, backend: str, prefix: tuple[str, ...]
) -> None:
    import fr._hosts as _hosts

    monkeypatch.setattr(_hosts, "detect_backend", lambda _p: backend)
    monkeypatch.setattr(_hosts, "declared_host", lambda _p: None)
    repo = make_repo(tmp_path)
    rec = _Scripted({("git", "symbolic-ref"): _cp(1), prefix: _cp(124)})
    target = LocalWorktreeDevcontainerTarget(repo, runner=rec)
    assert target._resolve_default_branch() == "main"
    (call,) = rec.select(*prefix)
    assert call[1] == target.repo_root
    assert call[2]["timeout"] > 0
    # the local symbolic-ref carries no timeout
    (sym,) = rec.select("git", "symbolic-ref")
    assert "timeout" not in sym[2]


def _state(repo: Path, tmp_path: Path) -> IsolationState:
    wt = tmp_path / "wt"
    wt.mkdir()
    return IsolationState(
        repo_root=repo,
        branch="feat/x",
        worktree=wt,
        profile="dev",
        created_at="2026-01-01T00:00:00",
    )


def _merged_answers(fetch_default: subprocess.CompletedProcess[str]) -> dict:
    return {
        ("gh", "pr", "view"): _cp(0, json.dumps({"state": "MERGED", "url": "u"})),
        ("git", "merge-base"): _cp(0, "abc\n"),
        ("git", "diff"): _cp(0, ""),
        ("git", "rev-parse"): _cp(0, "sha\n"),
        ("git", "fetch", "origin", "+refs/heads/main:refs/remotes/origin/main"): fetch_default,
    }


def test_verify_merge_fetch_is_bounded_and_a_timeout_is_not_verified(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import fr._hosts as _hosts

    monkeypatch.setattr(_hosts, "detect_backend", lambda _p: "github")
    monkeypatch.setattr(_hosts, "declared_host", lambda _p: None)
    repo = make_repo(tmp_path)
    st = _state(repo, tmp_path)
    ok = _Scripted(_merged_answers(_cp(0)))
    res = LocalWorktreeDevcontainerTarget(repo, runner=ok).verify_merge(st, "main")
    assert res["verified"] is True and res["fetched"] is True
    (fetch,) = ok.select("git", "fetch", "origin", "+refs/heads/main:refs/remotes/origin/main")
    assert fetch[2]["timeout"] > 0
    assert fetch[1] == st.worktree

    slow = _Scripted(_merged_answers(_cp(124)))
    res = LocalWorktreeDevcontainerTarget(repo, runner=slow).verify_merge(st, "main")
    assert res["fetched"] is False and res["verified"] is False


def test_verify_merge_reaped_fetches_are_bounded(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import fr._hosts as _hosts

    monkeypatch.setattr(_hosts, "detect_backend", lambda _p: "github")
    monkeypatch.setattr(_hosts, "declared_host", lambda _p: None)
    repo = make_repo(tmp_path)
    rec = _Scripted(_merged_answers(_cp(0)))
    target = LocalWorktreeDevcontainerTarget(repo, runner=rec)
    res = target.verify_merge_reaped("feat/x", "main")
    assert res["verified"] is True
    (dflt,) = rec.select("git", "fetch", "origin", "+refs/heads/main:refs/remotes/origin/main")
    refspec = "+refs/heads/feat/x:refs/remotes/origin/feat/x"
    (br,) = rec.select("git", "fetch", "origin", refspec)
    assert dflt[2]["timeout"] > 0 and br[2]["timeout"] > 0
    assert dflt[1] == target.repo_root and br[1] == target.repo_root

    # A timed-out branch fetch leaves the branch's remote state unknown: the
    # verdict is NOT verified unless `ls-remote` (itself bounded) confirms the
    # exact ref is gone (#665 Opus review C2 — this used to "change nothing").
    slow_fetch = {**_merged_answers(_cp(0)), ("git", "fetch", "origin", refspec): _cp(124)}
    for ls_rc, verified in ((124, False), (0, False), (2, True)):
        slow = _Scripted({**slow_fetch, ("git", "ls-remote"): _cp(ls_rc)})
        res = LocalWorktreeDevcontainerTarget(repo, runner=slow).verify_merge_reaped(
            "feat/x", "main"
        )
        assert res["verified"] is verified, ls_rc
        (ls,) = slow.select("git", "ls-remote")
        assert ls[0][-1] == "refs/heads/feat/x" and ls[2]["timeout"] > 0

    dead = _Scripted(
        {
            **_merged_answers(_cp(0)),
            ("git", "fetch", "origin", "+refs/heads/feat/x:refs/remotes/origin/feat/x"): _cp(124),
            ("git", "rev-parse"): _cp(1),
        }
    )
    with pytest.raises(IsolationError):
        LocalWorktreeDevcontainerTarget(repo, runner=dead).verify_merge_reaped("feat/x", "main")


def test_verify_merge_reaped_default_fetch_timeout_is_not_verified(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import fr._hosts as _hosts

    monkeypatch.setattr(_hosts, "detect_backend", lambda _p: "github")
    monkeypatch.setattr(_hosts, "declared_host", lambda _p: None)
    repo = make_repo(tmp_path)
    rec = _Scripted(_merged_answers(_cp(124)))
    res = LocalWorktreeDevcontainerTarget(repo, runner=rec).verify_merge_reaped("feat/x", "main")
    assert res["fetched"] is False and res["verified"] is False


def test_reap_hazard_fetch_is_bounded_and_timeout_is_unverifiable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """_reap_hazard's fetch to origin/<default> uses _run_network (bounded by
    network timeout) and returns an unverifiable hazard when it times out."""
    import fr._hosts as _hosts

    monkeypatch.setattr(_hosts, "detect_backend", lambda _p: "github")
    monkeypatch.setattr(_hosts, "declared_host", lambda _p: None)
    repo = make_repo(tmp_path)
    st = _state(repo, tmp_path)

    # Simulate a fetch timeout (exit 124) at origin/<default>.
    # The fetch is the ONLY call we care about here; ignore other cmds.
    answers = {
        ("git", "remote", "get-url"): _cp(0, "origin\n"),  # origin exists
        ("git", "fetch", "origin", "+refs/heads/main:refs/remotes/origin/main"): _cp(124),
    }
    rec = _Scripted(answers)
    target = LocalWorktreeDevcontainerTarget(repo, runner=rec)
    hazard = target._reap_hazard(st)

    # Assert the fetch was called with _run_network: a timeout exit code.
    (fetch,) = rec.select("git", "fetch", "origin", "+refs/heads/main:refs/remotes/origin/main")
    # _run_network always sets a timeout kwarg
    assert fetch[2]["timeout"] > 0
    # The cwd must be the worktree (where the branch exists)
    assert fetch[1] == st.worktree
    # Timeout -> unverifiable hazard
    assert hazard is not None
    assert hazard.kind == "unverifiable"
    assert "could not be checked against origin/main" in hazard.detail


ISOLATION_MODULES = [
    "fr.isolation.local",
    "fr.isolation.reap",
    "fr.isolation.runner",
    "fr.isolation.branchrefs",
    "fr.isolation.landing",
    "fr.isolation.gc",
]


@pytest.mark.parametrize("module", ISOLATION_MODULES)
def test_local_py_holds_no_forge_cli_argv(module: str) -> None:
    """The lookups run through the forge adapter (spec 2026-10-06-forge-remainder
    R3, Test Plan 7). R7's tripwire only sees `gh`, so this pins glab and tea
    too: no list literal in local.py (or a module split out of it, #1517) may
    start a forge CLI command."""
    import ast
    import importlib

    mod = importlib.import_module(module)

    tree = ast.parse(Path(mod.__file__).read_text(encoding="utf-8"))
    argvs = [
        node.lineno
        for node in ast.walk(tree)
        if isinstance(node, ast.List)
        and len(node.elts) > 1
        and isinstance(node.elts[0], ast.Constant)
        and node.elts[0].value in {"gh", "glab", "tea"}
    ]
    assert argvs == [], f"forge CLI argv in {module} at lines {argvs}"


def _local_imports(source: str, package: str = "fr.isolation") -> list[int]:
    """Lines of `source` (a module of `package`) that import `fr.isolation.local`,
    absolute or relative (`from .local import x`, `from . import local`)."""
    import ast

    target = "fr.isolation.local"
    offenders = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.ImportFrom):
            if node.level:
                parts = package.split(".")
                base = ".".join(parts[: len(parts) - node.level + 1])
                module = f"{base}.{node.module}" if node.module else base
            else:
                module = node.module or ""
            names = {a.name for a in node.names}
            if (
                module == target
                or module.startswith(f"{target}.")
                or (f"{module}.local" == target and "local" in names)
            ):
                offenders.append(node.lineno)
        elif isinstance(node, ast.Import):
            offenders += [node.lineno for a in node.names if a.name == target]
    return offenders


@pytest.mark.parametrize(
    "source",
    [
        "from fr.isolation.local import X\n",
        "from fr.isolation import local\n",
        "import fr.isolation.local\n",
        "import fr.isolation.local as L\n",
        "from .local import X\n",
        "from . import local\n",
        "from .. import isolation\nfrom ..isolation.local import X\n",
        "def f():\n    from .local import X\n",
    ],
)
def test_local_imports_sees_every_import_form(source: str) -> None:
    assert _local_imports(source) != []


def test_local_imports_passes_sibling_imports() -> None:
    assert (
        _local_imports("from .reap import GcAction\nfrom fr.isolation.runner import Runner\n") == []
    )


@pytest.mark.parametrize(
    "module",
    ["fr.isolation.runner", "fr.isolation.reap", "fr.isolation.branchrefs", "fr.isolation.landing"],
)
def test_split_modules_never_import_local(module: str) -> None:
    """R2 (#1517): the modules split out of local.py never import it back."""
    import importlib

    mod = importlib.import_module(module)
    offenders = _local_imports(Path(mod.__file__).read_text(encoding="utf-8"))
    assert not offenders, f"{module} imports fr.isolation.local at lines {offenders}"

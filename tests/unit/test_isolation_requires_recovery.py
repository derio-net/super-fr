"""A refusal's recovery works where it is printed (spec 2026-12-batch-prerequisite-ancestry R7, R8).

Every kind of start (a workspace, a local branch, a branch only on origin, a new branch, and
an external checkout on the branch, on another branch, or with no branch yet) is refused
through the real CLI, from `fr isolation up` and from `fr run start`, in a full clone, a
shallow one (`--depth 1`) and a `--single-branch` clone of another branch. The test then does
what the message says, one numbered step at a time, as someone who knows only the message:
it runs each printed command, waits where a step says to wait (the landing lands then),
resolves a merge where one stops, and runs the same command again as the last step says.
Each case ends in an accepted start on the branch, which holds the landing.
"""

from __future__ import annotations

import os
import re
import shlex
import subprocess
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from fr.cli import app
from fr.commands import isolation_cmd
from fr.isolation import requires
from fr.isolation.requires import Landing
from fr.isolation.types import load_state
from typer.testing import CliRunner

from tests.unit.test_isolation_external import _write_marker
from tests.unit.test_isolation_requires_up import _snapshot


@pytest.fixture(autouse=True)
def _hermetic(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    cfg = tmp_path / "gitcfg"
    cfg.mkdir()
    (cfg / "global").write_text("")
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(cfg / "global"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(cfg / "xdg"))
    for who in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{who}_NAME", "t")
        monkeypatch.setenv(f"GIT_{who}_EMAIL", "t@t")
    monkeypatch.setenv("FR_ISOLATION_TARGET", "worktree")
    monkeypatch.setattr(isolation_cmd, "_gc_spawner", lambda _root: None)

    class _NoForge:  # the lifecycle's forge lookup of the default branch answers nothing
        def default_branch(self, **_kw: Any) -> None:
            return None

    monkeypatch.setattr("fr.isolation.local.client_for", lambda _root: _NoForge())


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(cwd), *args], check=True, capture_output=True, text=True
    ).stdout.strip()


def _invoke(argv: list[str], **env: str) -> Any:
    return CliRunner().invoke(app, argv, env={**os.environ, **env})


def _flat(text: str) -> str:
    return " ".join(text.split())


def _commands(text: str) -> list[str]:
    return re.findall(r"`([^`]+)`", text)


def _refused(res: Any) -> str:
    assert res.exit_code == 2, res.output
    text = _flat(res.output)
    assert "No branch or worktree was made or switched" in text and "stays" in text
    assert "branch -D" not in text and "isolation down" not in text  # nothing is deleted
    assert "push" not in text  # origin is never written
    return text


def _steps(text: str) -> list[str]:
    body = text.split("To recover: ", 1)[1].split(" A landing recorded by mistake", 1)[0]
    steps = re.split(r" (?=\d+\. )", body)
    assert [s.split(". ", 1)[0] for s in steps] == [str(i) for i in range(1, len(steps) + 1)]
    return [s.split(". ", 1)[1] for s in steps]


Resolve = Callable[[Path], None]


def _follow(
    text: str,
    argv: list[str],
    *,
    land: Callable[[], None] | None = None,
    resolve: Resolve | None = None,
    env: dict[str, str] | None = None,
) -> Any:
    """Do what the numbered steps say, then the last one: run the same command again."""
    steps = _steps(text)
    *actions, last = steps
    for step in actions:
        cmds = [shlex.split(c) for c in _commands(step) if c.startswith("git -C ")]
        if "wait until" in step:  # the landing lands, then the step's own fetch
            assert land is not None, step
            land()
            fetches = [c for c in cmds if c[3:4] == ["fetch"]]
            checks = [c for c in cmds if c[3:4] == ["merge-base"]]
            assert fetches and checks, step
            for argv_ in [*fetches, *checks]:  # the proof it names now says it holds them
                subprocess.run(argv_, check=True, capture_output=True)
            continue
        assert cmds, f"a step with nothing to run: {step}"
        stopped = False
        for argv_ in cmds:
            if argv_[3:4] == ["commit"]:
                if stopped:
                    subprocess.run(argv_, check=True, capture_output=True)
                continue
            done = subprocess.run(argv_, capture_output=True, text=True)
            if done.returncode != 0 and argv_[3:4] == ["merge"] and resolve is not None:
                resolve(Path(argv_[2]))
                stopped = True
                continue
            assert done.returncode == 0, f"{step}\n{done.stdout}\n{done.stderr}"
    assert last.startswith("Run the same"), last
    again = list(argv)
    if argv[:2] == ["isolation", "up"]:
        flags = next(c for c in _commands(last) if c.startswith("--requires "))
        again += shlex.split(flags)
        if "without `--base" in last:
            i = again.index("--base")
            del again[i : i + 2]
    else:
        assert "--requires" not in last and "--base" not in last
    return _invoke(again, **(env or {}))


# ---------- the worlds ----------


@dataclass
class World:
    origin: Path
    upstream: Path
    clone: Path
    start: str  # the commit the clone's HEAD is at


def _world(tmp_path: Path, clone: str) -> World:
    origin = tmp_path / "origin.git"
    _git(tmp_path, "init", "-q", "--bare", "-b", "main", str(origin))
    up = tmp_path / "upstream"
    _git(tmp_path, "init", "-q", "-b", "main", str(up))
    _git(up, "remote", "add", "origin", f"file://{origin}")
    for name in ("a", "b"):  # two commits, so a --depth 1 clone is shallow
        (up / name).write_text(f"{name}\n")
        _git(up, "add", "-A")
        _git(up, "commit", "-qm", name)
    _git(up, "push", "-q", "origin", "main", "main:refs/heads/other")
    repo = tmp_path / "repo"
    how = {"full": [], "shallow": ["--depth", "1"], "single": ["--single-branch", "-b", "other"]}
    _git(tmp_path, "clone", "-q", *how[clone], f"file://{origin}", str(repo))
    if clone == "shallow":
        assert _git(repo, "rev-parse", "--is-shallow-repository") == "true"
    return World(origin, up, repo, _git(repo, "rev-parse", "HEAD"))


def _commit_landing(w: World, name: str = "landed.txt", text: str = "landed\n") -> str:
    (w.upstream / name).write_text(text)
    _git(w.upstream, "add", "-A")
    _git(w.upstream, "commit", "-qm", f"land {name}")
    return _git(w.upstream, "rev-parse", "HEAD")


def _lands(w: World) -> None:
    _git(w.upstream, "push", "-q", "origin", "main")


def _argv(command: str, w: World, *extra: str) -> list[str]:
    if command == "up":
        return ["isolation", "up", "--repo", str(w.clone), "--branch", "feat/x", *extra]
    return ["run", "start", "fr-goal", "--branch", "feat/x", "--run-id", "r1", *extra]


def _checkout(w: World, external: bool) -> Path:
    if external:
        return w.clone
    state = load_state(w.clone, "feat/x")
    assert state is not None
    return Path(state.worktree)


def _accepted(res: Any, w: World, land: str, external: bool) -> None:
    assert res.exit_code == 0, res.output
    _git(w.clone, "rev-parse", "--verify", "refs/heads/feat/x")  # the branch exists
    checkout = _checkout(w, external)
    assert _git(checkout, "rev-parse", "--abbrev-ref", "HEAD") == "feat/x"
    _git(checkout, "merge-base", "--is-ancestor", land, "HEAD")


KINDS = ["workspace", "local", "origin-only", "new", "ext-on", "ext-other", "ext-new"]
CASES = [
    *[(k, c) for k in KINDS for c in ("up", "run")],
    ("new --no-fetch", "up"),
    ("new --no-fetch", "run"),
    ("new --base", "up"),
]
# `fr run start` refuses a --single-branch clone of another branch before any record is read
# ("cannot find the default branch of remote `origin`"), so it has no start to check there.
MATRIX = [
    (kind, command, clone)
    for kind, command in CASES
    for clone in ("full", "shallow", "single")
    if not (command == "run" and clone == "single")
]


@pytest.mark.parametrize(("kind", "command", "clone"), MATRIX)
def test_each_printed_recovery_ends_in_an_accepted_start(
    kind: str, command: str, clone: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    w = _world(tmp_path, clone)
    external = kind.startswith("ext-")
    env = {"FR_REPO_ROOT": str(w.clone)}
    if external:
        monkeypatch.setenv("KUBERNETES_SERVICE_HOST", "10.0.0.1")  # the container evidence
        _write_marker(w.clone)
        if kind == "ext-on":
            _git(w.clone, "switch", "-q", "-c", "feat/x")
        elif kind == "ext-other":
            _git(w.clone, "branch", "feat/x")
    elif kind == "workspace":
        assert _invoke(_argv("up", w)).exit_code == 0  # before the record: as today
    elif kind == "local":
        _git(w.clone, "branch", "feat/x")
    elif kind == "origin-only":
        _git(w.upstream, "push", "-q", "origin", f"{w.start}:refs/heads/feat/x")
    land = _commit_landing(w)
    if kind != "new":  # a plain new branch fetches origin itself: it is refused only before
        _lands(w)
    requires.record(w.clone, "feat/x", [Landing(land, "batch-1")])
    extra = {"new --no-fetch": ["--no-fetch"], "new --base": ["--base", w.start]}.get(kind, [])
    argv = _argv(command, w, *extra)
    before = _snapshot(w.clone)

    text = _refused(_invoke(argv, **env))

    assert _snapshot(w.clone) == before
    if external:
        assert "--base" not in text
    res = _follow(text, argv, land=lambda: _lands(w), env=env)
    _accepted(res, w, land, external)


def _rename_default(w: World) -> None:
    for where in (w.origin, w.upstream):  # a bare repository's HEAD follows the rename
        _git(where, "branch", "-m", "main", "trunk")


def test_a_default_branch_origin_renamed_is_fetched_by_its_new_name(tmp_path: Path) -> None:
    w = _world(tmp_path, "full")  # its origin/HEAD says main
    argv = _argv("up", w)
    assert _invoke(argv).exit_code == 0
    _rename_default(w)
    land = _commit_landing(w)
    _git(w.upstream, "push", "-q", "origin", "trunk")
    requires.record(w.clone, "feat/x", [Landing(land, "batch-1")])

    res = _follow(_refused(_invoke(argv)), argv)

    _accepted(res, w, land, external=False)


@pytest.mark.parametrize("clone", ["full", "single"])  # origin/HEAD out of date, and unset
def test_a_no_fetch_rerun_finds_a_default_branch_not_called_main(
    clone: str, tmp_path: Path
) -> None:
    w = _world(tmp_path, clone)
    _rename_default(w)
    land = _commit_landing(w)
    requires.record(w.clone, "feat/x", [Landing(land, "batch-1")])
    argv = _argv("up", w, "--no-fetch")

    text = _refused(_invoke(argv))
    res = _follow(text, argv, land=lambda: _git(w.upstream, "push", "-q", "origin", "trunk"))

    _accepted(res, w, land, external=False)


def test_a_merge_that_stops_is_resolved_where_the_message_says(tmp_path: Path) -> None:
    w = _world(tmp_path, "full")
    _git(w.clone, "switch", "-q", "-c", "feat/x")
    (w.clone / "a").write_text("the branch's own\n")
    _git(w.clone, "commit", "-qam", "own")
    _git(w.clone, "switch", "-q", "main")
    land = _commit_landing(w, "a", "landed\n")  # the same file: the merge stops
    _lands(w)
    requires.record(w.clone, "feat/x", [Landing(land, "batch-1")])
    argv = _argv("up", w)

    text = _refused(_invoke(argv))

    def resolve(where: Path) -> None:
        assert where.name.endswith("--merge")  # the path the message names
        (where / "a").write_text("both\n")
        _git(where, "add", "a")

    res = _follow(text, argv, resolve=resolve)
    _accepted(res, w, land, external=False)
    assert (_checkout(w, False) / "a").read_text() == "both\n"
    assert _git(w.clone, "worktree", "list", "--porcelain").count("worktree ") == 2


# ---------- fr run start ----------


def test_a_stealth_run_start_is_run_again_as_it_was(tmp_path: Path) -> None:
    from tests.unit.stealth_repo import make_tracking

    w = _world(tmp_path, "full")
    track = make_tracking(tmp_path)
    land = _commit_landing(w)
    requires.record(w.clone, "feat/x", [Landing(land, "batch-1")])
    argv = ["run", "start", "fr-goal", "--branch", "feat/x", "--stealth", f"{track}@main"]
    env = {"FR_REPO_ROOT": str(w.clone)}

    text = _refused(_invoke(argv, **env))

    assert "Run the same `fr run start` again" in text
    res = _follow(text, argv, land=lambda: _lands(w), env=env)
    _accepted(res, w, land, external=False)
    state = load_state(w.clone, "feat/x")
    assert state is not None and state.placement == "stealth"


def test_run_start_adds_no_recovery_to_an_unreadable_record(tmp_path: Path) -> None:
    w = _world(tmp_path, "full")
    _git(w.clone, "config", "--add", "branch.feat/x.fr-requires", "")

    res = _invoke(_argv("run", w), FR_REPO_ROOT=str(w.clone))

    text = _flat(res.output)
    assert res.exit_code == 2, res.output
    assert "not a full commit id" in text
    assert "the same" not in text and "To recover" not in text


# ---------- the record stays, and a wrong landing comes out alone ----------


def test_a_landing_recorded_by_mistake_comes_out_alone(tmp_path: Path) -> None:
    w = _world(tmp_path, "full")
    wrong = "f" * 40
    requires.record(w.clone, "feat/x", [Landing(w.start, "batch-1")])
    before = _snapshot(w.clone)

    text = _refused(_invoke(_argv("up", w, "--requires", wrong)))

    assert _snapshot(w.clone) == before
    unset = next(c for c in _commands(text) if "--unset-all" in c and wrong in c)
    subprocess.run(shlex.split(unset), check=True)
    assert requires.required(w.clone, "feat/x") == (Landing(w.start, "batch-1"),)
    assert _invoke(_argv("up", w)).exit_code == 0

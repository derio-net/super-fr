"""`fr isolation up` refuses a checkout that lacks a landing recorded for its branch
(spec 2026-12-batch-prerequisite-ancestry R7, R15).

Devcontainer and host-worktree mode share `_git_worktree_add`, so each case runs through
it for both; external mode checks before `_ensure_branch` switches anything. git runs for
real against a bare `origin` in tmp_path. A refusal makes and switches no branch or
worktree and changes no file; a branch with no record gives exactly today's result and lines.
"""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

import pytest
from fr.isolation import local as local_mod
from fr.isolation import requires
from fr.isolation.external import ExternalTarget
from fr.isolation.hostworktree import HostWorktreeTarget
from fr.isolation.local import LocalWorktreeDevcontainerTarget
from fr.isolation.requires import Landing, RequiresError
from fr.isolation.types import load_state

from tests.unit.test_isolation import make_repo, make_repo_with_origin
from tests.unit.test_isolation_branch_classify import GitRunner, _commit, _err_lines, _git
from tests.unit.test_isolation_external import RecordingRunner, _write_marker

TARGETS = [LocalWorktreeDevcontainerTarget, HostWorktreeTarget]


@pytest.fixture(autouse=True)
def _hermetic_git(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    cfg = tmp_path / "gitcfg"
    cfg.mkdir()
    (cfg / "global").write_text("")
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(cfg / "global"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(cfg / "xdg"))
    for var in ("GIT_SSH_COMMAND", "GIT_SSH", "GIT_TERMINAL_PROMPT"):
        monkeypatch.delenv(var, raising=False)


def _world(tmp_path: Path) -> tuple[Path, str, str]:
    """A clone with origin; `land` is a commit of the clone that main lacks."""
    repo, _origin = make_repo_with_origin(tmp_path)
    main = _git(repo, "rev-parse", "main")
    _git(repo, "checkout", "-q", "-b", "land")
    land = _commit(repo, "landed.txt")
    _git(repo, "checkout", "-q", "main")
    return repo, main, land


def _snapshot(repo: Path, *checkouts: Path) -> tuple[str, ...]:
    out = [
        _git(repo, "for-each-ref", "--format=%(refname) %(objectname)", "refs/heads"),
        _git(repo, "worktree", "list", "--porcelain"),
        _git(repo, "rev-parse", "HEAD"),
        _git(repo, "status", "--porcelain", "--untracked-files=all"),
    ]
    for c in checkouts:
        out += [_git(c, "rev-parse", "HEAD"), _git(c, "status", "--porcelain")]
    return tuple(out)


def _add(cls: type, repo: Path, runner: Any, branch: str, **kw: Any) -> tuple[str | None, Path]:
    target = cls(repo, runner=runner)
    worktree = target._worktree_up_core(branch, None)
    return target._git_worktree_add(worktree, branch, **kw), worktree


def _require(repo: Path, branch: str, sha: str) -> None:
    requires.record(repo, branch, [Landing(sha, "batch-1")])


# ---------- a checkout that lacks a landing is refused ----------


@pytest.mark.parametrize("cls", TARGETS)
def test_a_reused_worktree_lacking_a_landing_is_refused(cls: type, tmp_path: Path) -> None:
    repo, _main, land = _world(tmp_path)
    _sha, wt = _add(cls, repo, GitRunner(), "feat/x")
    _require(repo, "feat/x", land)
    before = _snapshot(repo, wt)

    with pytest.raises(RequiresError) as e:
        _add(cls, repo, GitRunner(), "feat/x")

    assert _snapshot(repo, wt) == before
    text = str(e.value)
    assert land in text and "batch-1" in text and str(wt) in text
    assert f"git -C {wt} merge --no-edit" in text and "No branch or worktree was made" in text


@pytest.mark.parametrize("cls", TARGETS)
def test_a_local_branch_lacking_a_landing_is_refused(cls: type, tmp_path: Path) -> None:
    repo, main, land = _world(tmp_path)
    _git(repo, "branch", "feat/x", main)
    _require(repo, "feat/x", land)
    before = _snapshot(repo)

    with pytest.raises(RequiresError, match="local branch feat/x") as e:
        _add(cls, repo, GitRunner(), "feat/x")

    assert _snapshot(repo) == before
    assert main[:12] in str(e.value)


@pytest.mark.parametrize("cls", TARGETS)
def test_a_remote_branch_lacking_a_landing_is_refused(cls: type, tmp_path: Path) -> None:
    repo, main, land = _world(tmp_path)
    _git(repo, "push", "-q", "origin", f"{main}:refs/heads/feat/x")
    _require(repo, "feat/x", land)
    before = _snapshot(repo)

    with pytest.raises(RequiresError, match="origin/feat/x"):
        _add(cls, repo, GitRunner(), "feat/x")

    assert _snapshot(repo) == before


@pytest.mark.parametrize("cls", TARGETS)
def test_a_cold_start_lacking_a_landing_is_refused(cls: type, tmp_path: Path) -> None:
    repo, _main, land = _world(tmp_path)
    _require(repo, "feat/new", land)
    before = _snapshot(repo)

    with pytest.raises(RequiresError, match="origin/main") as e:
        _add(cls, repo, GitRunner(), "feat/new")

    assert _snapshot(repo) == before
    assert "wait until origin's default branch holds every landing" in str(e.value)


@pytest.mark.parametrize("cls", TARGETS)
def test_base_is_kept_and_its_commit_is_checked(cls: type, tmp_path: Path) -> None:
    repo, main, land = _world(tmp_path)
    _require(repo, "feat/new", land)
    before = _snapshot(repo)

    with pytest.raises(RequiresError, match="main"):
        _add(cls, repo, GitRunner(), "feat/new", base="main")
    assert _snapshot(repo) == before

    sha, wt = _add(cls, repo, GitRunner(), "feat/new", base="land")
    assert sha == land == _git(wt, "rev-parse", "HEAD")


@pytest.mark.parametrize("cls", TARGETS)
def test_a_start_holding_every_landing_goes_on_with_todays_lines(
    cls: type, tmp_path: Path, capsys: pytest.CaptureFixture
) -> None:
    repo, main, _land = _world(tmp_path)
    _require(repo, "feat/new", main)

    sha, wt = _add(cls, repo, GitRunner(), "feat/new")

    assert sha == main == _git(wt, "rev-parse", "HEAD")
    assert _err_lines(capsys) == [
        f"isolation: basing new branch feat/new on origin/main (fetched) ({main[:12]})"
    ]


# ---------- the local-HEAD fallback ----------


def _no_origin(tmp_path: Path) -> tuple[Path, GitRunner, dict[str, Any]]:
    return make_repo(tmp_path), GitRunner(), {}


def _unreachable(tmp_path: Path) -> tuple[Path, GitRunner, dict[str, Any]]:
    repo, _origin = make_repo_with_origin(tmp_path)
    _git(repo, "remote", "set-url", "origin", str(tmp_path / "unreachable.git"))
    return repo, GitRunner(), {}


def _failed_fetch(tmp_path: Path) -> tuple[Path, GitRunner, dict[str, Any]]:
    repo, _origin = make_repo_with_origin(tmp_path)
    return repo, GitRunner(fail=lambda a: a == ["git", "fetch", "origin"]), {}


def _no_fetch_no_ref(tmp_path: Path) -> tuple[Path, GitRunner, dict[str, Any]]:
    repo, _origin = make_repo_with_origin(tmp_path)
    _git(repo, "update-ref", "-d", "refs/remotes/origin/main")
    return repo, GitRunner(), {"no_fetch": True}


FALLBACKS = {
    "no-origin": (_no_origin, "no origin remote"),
    "unreachable": (_unreachable, "origin unreachable"),
    "failed-fetch": (_failed_fetch, "git fetch origin failed"),
    "no-fetch-no-ref": (_no_fetch_no_ref, "--no-fetch but no local origin/main tracking ref"),
}


@pytest.mark.parametrize("cls", TARGETS)
@pytest.mark.parametrize("case", sorted(FALLBACKS))
def test_with_a_record_the_local_head_fallback_is_refused_by_name(
    case: str, cls: type, tmp_path: Path
) -> None:
    make, reason = FALLBACKS[case]
    repo, runner, kw = make(tmp_path)
    _require(repo, "feat/new", _git(repo, "rev-parse", "HEAD"))  # even one HEAD holds
    before = _snapshot(repo)

    with pytest.raises(RequiresError, match="will not start feat/new from local HEAD") as e:
        _add(cls, repo, runner, "feat/new", **kw)

    assert reason in str(e.value)
    assert _snapshot(repo) == before


@pytest.mark.parametrize("cls", TARGETS)
@pytest.mark.parametrize("case", sorted(FALLBACKS))
def test_without_a_record_the_local_head_fallback_is_todays(
    case: str, cls: type, tmp_path: Path, capsys: pytest.CaptureFixture
) -> None:
    make, reason = FALLBACKS[case]
    repo, runner, kw = make(tmp_path)
    head = _git(repo, "rev-parse", "HEAD")

    sha, wt = _add(cls, repo, runner, "feat/new", **kw)

    assert sha == head == _git(wt, "rev-parse", "HEAD")
    lines = _err_lines(capsys)
    assert lines[-1] == f"WARNING: {reason} — basing feat/new on local HEAD ({head[:12]})"
    expected_before = {
        "no-origin": [],
        "failed-fetch": [],
        "no-fetch-no-ref": [
            "isolation: origin/feat/new not checked (--no-fetch, no local ref) — "
            "starting a new branch"
        ],
    }
    if case == "unreachable":
        assert len(lines) == 2
        assert lines[0].startswith("WARNING: origin could not be checked for feat/new (")
    else:
        assert lines[:-1] == expected_before[case]


# ---------- the driver's new branch ----------


@pytest.mark.parametrize("cls", TARGETS)
def test_a_local_branch_at_its_recorded_start_is_a_new_branch(
    cls: type, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo, _main, land = _world(tmp_path)
    _git(repo, "branch", "feat/x", land)
    requires.record(repo, "feat/x", [Landing(land, "batch-1")], start=land)
    seen: list[bool] = []
    monkeypatch.setattr(
        local_mod._preserve, "restore", lambda *_a, new_branch, **_k: seen.append(new_branch)
    )

    sha, wt = _add(cls, repo, GitRunner(), "feat/x")

    assert sha == land
    assert seen == [True]  # preserved records are pointed at, never applied
    # Its first worktree makes it the branch's own: a later down and up restores (p1-r6).
    assert requires.fr_start(repo, "feat/x") is None
    _git(repo, "worktree", "remove", str(wt))
    again, _wt = _add(cls, repo, GitRunner(), "feat/x")
    assert again is None
    assert seen == [True, False]


@pytest.mark.parametrize("cls", TARGETS)
def test_a_branch_without_a_record_reads_no_start(cls: type, tmp_path: Path) -> None:
    repo, main, _land = _world(tmp_path)
    _git(repo, "branch", "feat/x", main)
    runner = GitRunner()

    _add(cls, repo, runner, "feat/x")

    assert not [c for c in runner.calls if any("fr-start" in a for a in c)]  # p1-r7
    reads = [c for c in runner.calls if any("fr-requires" in a for a in c)]
    assert len(reads) == 1


@pytest.mark.parametrize("cls", TARGETS)
def test_a_local_branch_past_its_recorded_start_is_reused(
    cls: type, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo, main, land = _world(tmp_path)
    requires.record(repo, "land", [Landing(main, "batch-1")], start=main)
    seen: list[bool] = []
    monkeypatch.setattr(
        local_mod._preserve, "restore", lambda *_a, new_branch, **_k: seen.append(new_branch)
    )

    sha, wt = _add(cls, repo, GitRunner(), "land")

    assert sha is None
    assert seen == [False]
    assert _git(wt, "rev-parse", "HEAD") == land


# ---------- external mode ----------


def _external(tmp_path: Path, setup: str) -> tuple[Path, str]:
    repo = make_repo(tmp_path)
    main = _git(repo, "rev-parse", "main")
    _git(repo, "checkout", "-q", "-b", "land")
    land = _commit(repo, "landed.txt")
    _git(repo, "checkout", "-q", "main")
    if setup == "head-is-branch":
        _git(repo, "switch", "-q", "-c", "feat/x")
    elif setup == "branch-elsewhere":
        _git(repo, "branch", "feat/x", main)
    _write_marker(repo)
    _require(repo, "feat/x", land)
    return repo, land


@pytest.mark.parametrize("setup", ["head-is-branch", "branch-elsewhere", "new-branch"])
def test_external_mode_refuses_before_any_switch(setup: str, tmp_path: Path) -> None:
    repo, land = _external(tmp_path, setup)
    before = _snapshot(repo)
    runner = RecordingRunner()

    with pytest.raises(RequiresError) as e:
        ExternalTarget(repo, runner=runner).up(profile=None, branch="feat/x")

    assert not [c for c in runner.argv_for("git") if c[:2] == ["git", "switch"]]
    assert _snapshot(repo) == before
    assert load_state(repo, "feat/x") is None
    assert land in str(e.value)


def test_external_mode_with_every_landing_switches_as_today(tmp_path: Path) -> None:
    repo, land = _external(tmp_path, "new-branch")
    _git(repo, "switch", "-q", "land")
    runner = RecordingRunner()

    ExternalTarget(repo, runner=runner).up(profile=None, branch="feat/x")

    assert ["git", "switch", "-c", "feat/x"] in runner.argv_for("git")
    assert _git(repo, "rev-parse", "HEAD") == land


def test_a_record_git_cannot_read_fails_the_up(tmp_path: Path) -> None:
    repo, _main, _land = _world(tmp_path)
    _git(repo, "config", "--add", "branch.feat/x.fr-requires", "not-a-sha batch-1")

    with pytest.raises(RequiresError, match="not-a-sha"):
        _add(HostWorktreeTarget, repo, GitRunner(), "feat/x")

    assert not subprocess.run(
        ["git", "-C", str(repo), "branch", "--list", "feat/x"], capture_output=True, text=True
    ).stdout.strip()


# ---------- fr isolation up --requires ----------


def _cli_up(repo: Path, monkeypatch: pytest.MonkeyPatch, *args: str) -> Any:
    from fr.cli import app
    from fr.commands import isolation_cmd
    from typer.testing import CliRunner

    monkeypatch.setenv("FR_ISOLATION_TARGET", "worktree")
    monkeypatch.setattr(isolation_cmd, "_gc_spawner", lambda _root: None)
    return CliRunner().invoke(
        app, ["isolation", "up", "--repo", str(repo), "--branch", "feat/x", *args]
    )


def test_up_requires_records_then_checks_and_the_record_stays(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo, main, land = _world(tmp_path)
    before = _snapshot(repo)

    res = _cli_up(repo, monkeypatch, "--requires", main, "--requires", land)

    assert res.exit_code == 2, res.output
    assert land in res.output and "origin/main" in res.output
    assert _snapshot(repo) == before
    assert [ln.sha for ln in requires.required(repo, "feat/x")] == [main, land]

    again = _cli_up(repo, monkeypatch)  # no flag: the record still refuses
    assert again.exit_code == 2, again.output
    assert land in again.output
    assert _snapshot(repo) == before


def test_up_requires_a_contained_landing_goes_on(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo, main, _land = _world(tmp_path)

    res = _cli_up(repo, monkeypatch, "--requires", main)

    assert res.exit_code == 0, res.output
    assert load_state(repo, "feat/x") is not None


@pytest.mark.parametrize("value", ["abc123", "HEAD", "main", "G" * 40])
def test_up_requires_refuses_a_value_that_is_no_full_commit_id_before_writing(
    value: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo, main, _land = _world(tmp_path)
    before = _snapshot(repo)

    res = _cli_up(repo, monkeypatch, "--requires", main, "--requires", value)

    assert res.exit_code == 2, res.output
    assert "not a full commit id" in res.output
    assert requires.required(repo, "feat/x") == ()
    assert load_state(repo, "feat/x") is None
    assert _snapshot(repo) == before

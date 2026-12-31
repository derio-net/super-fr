"""A single-repo scope's driver defaults its clone to the working directory's own (spec
2026-11-30-queue-followups-2 R1-R3): `checkout_map` never stores None, `build_driver`
resolves the default, and the readers see the resolved path."""

from __future__ import annotations

import shutil
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from fr.commands import triage_batch_cmd
from fr.triage import ci_none
from fr.triage.checkouts import checkout_map
from fr.triage.model import Scope

from tests.unit.test_triage_batch_dispatch import FakeRunner
from tests.unit.test_triage_batch_drive_cmd import (  # noqa: F401 - fixtures
    REPO,
    DriveCheckout,
    World,
    _drive,
    _opened,
    _pr_open,
    _proposed,
    _state,
    checkout_fixture,
    runner_fixture,
    world_fixture,
)

SCOPE = Scope(kind="repo", target=REPO)


def test_checkout_map_leaves_an_unnamed_scope_repo_absent() -> None:
    assert checkout_map(None, SCOPE, {REPO}) == {}


def _build(tmp_path: Path, *, yes: bool) -> Any:
    return triage_batch_cmd.build_driver(
        SCOPE, tmp_path, batch_ids=None, checkout=None, max_inflight=3, yes=yes
    )


def test_build_driver_resolves_the_toplevel_when_its_origin_is_the_scope_repo(
    tmp_path: Path, world: World, checkout: DriveCheckout, runner: FakeRunner,
    monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    _proposed(world, tmp_path, 1)
    clone = checkout.path
    monkeypatch.setattr(triage_batch_cmd, "_default_toplevel", lambda: clone)
    driver = _build(tmp_path, yes=False)
    assert driver.checkout_paths[REPO.lower()] == clone


def _other_origin(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    stub = SimpleNamespace(path=tmp_path, origin_repo=lambda: "elsewhere/other")
    monkeypatch.setattr(triage_batch_cmd, "make_checkout", lambda path: stub)


def test_build_driver_refuses_under_yes_outside_a_clone(
    tmp_path: Path, world: World, runner: FakeRunner, monkeypatch: pytest.MonkeyPatch
) -> None:
    _proposed(world, tmp_path, 1)
    monkeypatch.setattr(triage_batch_cmd, "_default_toplevel", lambda: None)
    code, out = _drive(tmp_path, "--once", "--yes")
    assert code == 2 and f"--checkout {REPO}=PATH" in out


def test_build_driver_refuses_under_yes_in_a_clone_of_another_repo(
    tmp_path: Path, world: World, runner: FakeRunner, monkeypatch: pytest.MonkeyPatch
) -> None:
    _proposed(world, tmp_path, 1)
    _other_origin(monkeypatch, tmp_path)
    monkeypatch.setattr(triage_batch_cmd, "_default_toplevel", lambda: tmp_path)
    code, out = _drive(tmp_path, "--once", "--yes")
    assert code == 2 and f"--checkout {REPO}=PATH" in out


def test_plan_mode_outside_a_clone_does_not_refuse(
    tmp_path: Path, world: World, runner: FakeRunner, monkeypatch: pytest.MonkeyPatch
) -> None:
    _proposed(world, tmp_path, 1)
    monkeypatch.setattr(triage_batch_cmd, "_default_toplevel", lambda: None)
    driver = _build(tmp_path, yes=False)
    assert REPO.lower() not in driver.checkout_paths


def test_a_defaulted_driver_admits_a_delivered_pr(
    tmp_path: Path, world: World, checkout: DriveCheckout, runner: FakeRunner,
    monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    _pr_open(world, tmp_path)
    monkeypatch.setattr(triage_batch_cmd, "_default_toplevel", lambda: checkout.path)
    monkeypatch.setattr(ci_none, "ci_is_none", lambda path: True)
    world.checks[101] = []
    code, out = _drive(tmp_path, "--once", "--yes")
    assert code == 0, out
    assert _opened(world)
    assert "no clone" not in out


def test_a_defaulted_driver_reads_its_policy_from_the_clone(
    tmp_path: Path, world: World, checkout: DriveCheckout, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.settings import remote

    _proposed(world, tmp_path, 1)
    monkeypatch.setattr(triage_batch_cmd, "_default_toplevel", lambda: checkout.path)
    seen: list[str] = []
    monkeypatch.setattr(remote, "local_policy", lambda p: seen.append("local") or object())
    monkeypatch.setattr(remote, "remote_policy", lambda c, r: seen.append("remote") or object())
    driver = _build(tmp_path, yes=False)
    driver.policy(world.facts(), REPO)
    assert seen == ["local"]


def test_without_the_default_a_delivered_pr_is_not_admitted(
    tmp_path: Path, world: World, checkout: DriveCheckout, runner: FakeRunner,
    monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    # the contrast to the test above: with no clone found, the same PR is not opened
    _pr_open(world, tmp_path)
    monkeypatch.setattr(triage_batch_cmd, "_default_toplevel", lambda: None)
    monkeypatch.setattr(ci_none, "ci_is_none", lambda path: True)
    world.checks[101] = []
    code, out = _drive(tmp_path, "--once", "--yes")
    assert not _opened(world)
    assert code == 2 or "no clone" in out, out


def test_a_clone_with_no_forge_origin_is_named_in_the_refusal(tmp_path: Path) -> None:
    from fr.triage.checkouts import default_clone

    got = default_clone(
        SCOPE, {}, {REPO}, yes=True, toplevel=lambda: tmp_path, origin_of=lambda p: None
    )
    assert got == (
        f"the working directory's clone has no forge origin, not {REPO}: "
        f"give --checkout {REPO}=PATH"
    )


def test_a_clone_git_cannot_read_names_git_s_reason(tmp_path: Path) -> None:
    """l-errors-r5: a toplevel read git refused (dubious ownership, a timeout) is said with
    git's reason, never as "in no git clone"."""
    from fr.triage.checkouts import default_clone
    from fr.triage.gitseam import GitError

    def refused() -> Path:
        raise GitError("fatal: detected dubious ownership in repository at '/x'")

    got = default_clone(SCOPE, {}, {REPO}, yes=True, toplevel=refused, origin_of=lambda p: REPO)
    assert got == (
        "git could not read the working directory's clone: fatal: detected dubious ownership "
        f"in repository at '/x'; give --checkout {REPO}=PATH"
    )


def test_an_origin_read_failure_is_worded_cleanly(tmp_path: Path) -> None:
    from fr.triage.checkouts import default_clone
    from fr.triage.gitseam import GitError

    def broken(top: Path) -> str:
        raise GitError("fatal: bad config line 3")

    got = default_clone(SCOPE, {}, {REPO}, yes=True, toplevel=lambda: tmp_path, origin_of=broken)
    assert got == (
        "could not read the working directory's clone's origin: fatal: bad config line 3; "
        f"give --checkout {REPO}=PATH"
    )


def test_the_default_toplevel_is_none_only_outside_a_clone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Outside any clone: None. A clone git refuses to read: its reason, raised."""
    import subprocess

    from fr.triage import gitseam
    from fr.triage.errors import TriageError

    outside = tmp_path / "outside"
    outside.mkdir()
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    monkeypatch.chdir(outside)
    assert triage_batch_cmd._default_toplevel() is None

    clone = tmp_path / "clone"
    subprocess.run(["git", "init", "-q", str(clone)], check=True)
    monkeypatch.chdir(clone)
    real = gitseam._run

    def refusing(argv: list[str], cwd: Path, **kw: Any) -> str:
        if argv[1:] == ["rev-parse", "--show-toplevel"]:
            raise gitseam.GitError("fatal: detected dubious ownership in repository")
        return real(argv, cwd, **kw)

    monkeypatch.setattr(gitseam, "_run", refusing)
    with pytest.raises(TriageError, match="dubious ownership"):
        triage_batch_cmd._default_toplevel()


def _git(cwd: Path, *args: str) -> str:
    import os
    import subprocess

    env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid",
           "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}  # fmt: skip
    out = subprocess.run(["git", *args], cwd=cwd, env=env, check=True, capture_output=True,
                         text=True)  # fmt: skip
    return out.stdout.strip()


def test_a_defaulted_driver_reads_its_policy_from_a_real_clone_over_the_forge_copy(
    tmp_path: Path, world: World, checkout: DriveCheckout, monkeypatch: pytest.MonkeyPatch
) -> None:
    """l-tests-r1: no fake of `local_policy`. The driver's clone is a real git clone whose
    origin's default branch says `forge.comments: off`; the forge's copy says `on`. The
    policy the driver reads is the clone's."""
    origin = tmp_path / "origin.git"
    seed = tmp_path / "seed"
    _git(tmp_path, "init", "-q", "--bare", "-b", "main", str(origin))
    _git(tmp_path, "clone", "-q", str(origin), str(seed))
    (seed / ".fr").mkdir()
    (seed / ".fr" / "settings.yaml").write_text("forge:\n  comments: 'off'\n")
    _git(seed, "add", ".fr/settings.yaml")
    _git(seed, "commit", "-q", "-m", "settings")
    _git(seed, "push", "-q", "origin", "HEAD:refs/heads/main")
    shutil.rmtree(checkout.path / ".git")  # the fixture's empty repository, replaced by a clone
    _git(tmp_path, "clone", "-q", str(origin), str(checkout.path))
    world.files[".fr/settings.yaml"] = "forge:\n  comments: 'on'\n"

    _proposed(world, tmp_path, 1)
    monkeypatch.setattr(triage_batch_cmd, "_default_toplevel", lambda: checkout.path)
    driver = _build(tmp_path, yes=False)
    policy = driver.policy(world.facts(), REPO)

    assert not isinstance(policy, str), policy
    assert policy.first_block("comments") is not None  # the clone's `off`
    from fr.settings.remote import remote_policy

    assert remote_policy(world, REPO).first_block("comments") is None  # the forge's `on`


@pytest.mark.parametrize("named", [False, True])
def test_one_pass_resolves_the_working_directorys_clone_at_most_once(
    tmp_path: Path, world: World, checkout: DriveCheckout, runner: FakeRunner,
    monkeypatch: pytest.MonkeyPatch, named: bool,
) -> None:  # fmt: skip
    """#1864: the single-pass notice names the clone the driver itself found."""
    _proposed(world, tmp_path, 1)
    asked: list[Path] = []

    def toplevel() -> Path:
        asked.append(checkout.path)
        return checkout.path

    monkeypatch.setattr(triage_batch_cmd, "_default_toplevel", toplevel)
    given = ["--checkout", f"{REPO}={checkout.path}"] if named else []
    code, out = _drive(tmp_path, "--once", "--yes", *given)
    assert code == 2 and "single pass" in out
    assert f"--checkout {REPO}={checkout.path.resolve()}" in "".join(out.split("\n"))
    assert len(asked) == (0 if named else 1)


def test_the_notice_never_names_a_clone_the_driver_would_refuse(
    tmp_path: Path, world: World, checkout: DriveCheckout, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A clone of another repo is no default: with no batch to drive the pass still runs."""
    world.issues[1] = "open"
    _state(tmp_path, world)
    monkeypatch.setattr(checkout, "origin_repo", lambda: "elsewhere/other")
    monkeypatch.setattr(triage_batch_cmd, "_default_toplevel", lambda: checkout.path)
    seen: list[list[str]] = []
    real = triage_batch_cmd.single_pass_notice
    monkeypatch.setattr(
        triage_batch_cmd, "single_pass_notice", lambda argv: seen.append(argv) or real(argv)
    )
    _drive(tmp_path, "--once", "--yes")
    (argv,) = seen
    assert "--checkout" not in argv

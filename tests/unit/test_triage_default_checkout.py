"""A single-repo scope's driver defaults its clone to the working directory's own (spec
2026-11-30-queue-followups-2 R1-R3): `checkout_map` never stores None, `build_driver`
resolves the default, and the readers see the resolved path."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from fr.commands import triage_batch_cmd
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
    monkeypatch.setattr(triage_batch_cmd, "ci_is_none", lambda path: True)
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
    monkeypatch.setattr(triage_batch_cmd, "ci_is_none", lambda path: True)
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

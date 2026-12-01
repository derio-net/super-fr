"""A gate stage's workspace under quiet and stealth is never a devcontainer (review p5-r1).

The `fr` commands the stage runs inside a devcontainer cannot reach the artifact checkout:
the container mounts only the workspace and the git common dir, and an in-container `fr`
computes the `fr` worktree (or the stealth tracking clone) from the container's own HOME.
So both stages refuse a devcontainer workspace before anything is fetched, recorded or
brought up, naming `FR_ISOLATION_TARGET=worktree`, and `fr isolation up --acts-for` refuses
in devcontainer mode before it creates anything.
"""

from __future__ import annotations

import dataclasses
from pathlib import Path
from types import SimpleNamespace

import pytest
from fr.isolation.types import IsolationError
from fr.ops import gate as gate_mod
from fr.ops import placement as ops_placement
from fr.ops.gate import StageFailed

from tests.unit.test_ops_gate import _gate
from tests.unit.test_ops_gate import ops_root as ops_root  # noqa: F401 — the fixture


@pytest.fixture(autouse=True)
def _no_cloud(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("fr.cloud.detect", lambda: False)
    monkeypatch.delenv("FR_ISOLATION_TARGET", raising=False)


def _quiet(gate: gate_mod.Gate, placement: str = "quiet") -> None:
    gate.target = dataclasses.replace(
        gate.target, placement=placement, owner_branch="feat/x", feature_root=Path("/nowhere")
    )


def _no_pin(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    reached: list[str] = []

    def pin(g: object, fresh: bool) -> None:
        reached.append("pin")
        raise StageFailed("stop here", code=9)

    monkeypatch.setattr(ops_placement, "ensure_pin", pin)
    return reached


@pytest.mark.parametrize("placement", ["quiet", "stealth"])
@pytest.mark.parametrize("env", [None, "", "devcontainer"])
def test_stage_1_refuses_a_devcontainer_before_anything(
    ops_root: Path,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
    placement: str,
    env: str | None,
) -> None:
    if env is not None:
        monkeypatch.setenv("FR_ISOLATION_TARGET", env)
    reached = _no_pin(monkeypatch)
    gate, host, tree, forge, *_ = _gate(ops_root)
    _quiet(gate, placement)
    with pytest.raises(StageFailed) as caught:
        gate_mod.stage_1(gate)
    assert caught.value.code == 2
    assert "FR_ISOLATION_TARGET=worktree" in caught.value.why
    assert reached == [] and host.calls == [] and forge.calls == []  # nothing fetched or up


def test_stage_1_under_quiet_with_a_host_worktree_goes_on(
    ops_root: Path,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("FR_ISOLATION_TARGET", "worktree")
    reached = _no_pin(monkeypatch)
    gate, *_ = _gate(ops_root)
    _quiet(gate)
    with pytest.raises(StageFailed, match="stop here"):
        gate_mod.stage_1(gate)
    assert reached == ["pin"]


def test_a_reused_devcontainer_workspace_refuses_whatever_the_env(
    ops_root: Path,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("FR_ISOLATION_TARGET", "worktree")
    monkeypatch.setattr(
        "fr.isolation.types.load_state",
        lambda root, branch: SimpleNamespace(target="devcontainer", profile="ops"),
    )
    reached = _no_pin(monkeypatch)
    gate, *_ = _gate(ops_root)
    _quiet(gate)
    with pytest.raises(StageFailed, match="FR_ISOLATION_TARGET=worktree"):
        gate_mod.stage_1(gate)
    assert reached == []


def test_repo_placement_never_checks_the_isolation_mode(
    ops_root: Path,  # noqa: F811
) -> None:
    gate, *_ = _gate(ops_root)
    assert ops_placement.devcontainer_refusal(gate.target, gate.target.ops_branch) is None


def test_the_tester_walk_refuses_a_devcontainer_before_its_workspace(
    ops_root: Path,  # noqa: F811
) -> None:
    from fr.tester import gate as tg

    from tests.unit.test_tester_gate import _setup

    gate, host, tree, forge, _, _ = _setup(ops_root, devops=False)
    gate.target = dataclasses.replace(
        gate.target, placement="quiet", owner_branch="feat/x", feature_root=Path("/nowhere")
    )
    result = tg.run(gate)
    assert result.code == 2 and "FR_ISOLATION_TARGET=worktree" in result.why
    assert not [c for c in host.calls if c[0][:2] == ["isolation", "up"]]


def test_isolation_up_acting_for_a_feature_refuses_in_devcontainer_mode(tmp_path: Path) -> None:
    from fr.isolation.local import LocalWorktreeDevcontainerTarget

    def runner(*_a: object, **_k: object) -> object:
        raise AssertionError("ran a command before refusing")

    target = LocalWorktreeDevcontainerTarget(tmp_path, runner=runner)  # type: ignore[arg-type]
    with pytest.raises(IsolationError) as caught:
        target.up(profile=None, branch="chore/ops-x", acts_for="feat/x")
    assert "FR_ISOLATION_TARGET=worktree" in str(caught.value)
    assert list(tmp_path.iterdir()) == []

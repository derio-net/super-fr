"""A gate stage's workspace under quiet and stealth may be a devcontainer (spec
2026-12-01-gate-blockers-shared R13a; it replaces review p5-r1's refusal).

Stage 1 and the tester walk bring their workspace up in whatever mode `fr isolation up`
chooses: under devcontainer mode that up records the artifact checkout and mounts it
(`tests/unit/test_isolation_artifact_mount.py`), so neither stage refuses the mode.
"""

from __future__ import annotations

import dataclasses
from pathlib import Path

import pytest
from fr.ops import gate as gate_mod
from fr.ops import placement as ops_placement
from fr.ops.gate import StageFailed

from tests.unit.test_ops_gate import _gate
from tests.unit.test_ops_gate import ops_root as ops_root  # noqa: F401 — the fixture


@pytest.fixture(autouse=True)
def _devcontainer_mode(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("fr.cloud.detect", lambda: False)
    monkeypatch.setenv("FR_ISOLATION_TARGET", "devcontainer")


def test_stage_1_in_devcontainer_mode_goes_on_to_the_pin_under_quiet(
    ops_root: Path,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    placement = "quiet"
    reached: list[str] = []

    def pin(g: object, fresh: bool) -> None:
        reached.append("pin")
        raise StageFailed("stop here", code=9)

    monkeypatch.setattr(ops_placement, "ensure_pin", pin)
    gate, *_ = _gate(ops_root)
    gate.target = dataclasses.replace(
        gate.target, placement=placement, owner_branch="feat/x", feature_root=Path("/nowhere")
    )
    with pytest.raises(StageFailed, match="stop here"):
        gate_mod.stage_1(gate)
    assert reached == ["pin"]


def _stealth(gate: gate_mod.Gate) -> None:
    gate.target = dataclasses.replace(
        gate.target, placement="stealth", owner_branch="feat/x", feature_root=Path("/nowhere")
    )


@pytest.mark.parametrize("env", [None, "", "devcontainer"])
def test_stage_1_under_stealth_refuses_a_devcontainer_before_anything(
    ops_root: Path,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
    env: str | None,
) -> None:
    """Review p5b-r2 (operator decision): every stealth commit pushes to the tracking repo
    at once, which inside a container would need its credentials there."""
    if env is None:
        monkeypatch.delenv("FR_ISOLATION_TARGET")
    else:
        monkeypatch.setenv("FR_ISOLATION_TARGET", env)
    reached: list[str] = []
    monkeypatch.setattr(ops_placement, "ensure_pin", lambda g, fresh: reached.append("pin"))
    gate, host, tree, forge, *_ = _gate(ops_root)
    _stealth(gate)
    with pytest.raises(StageFailed) as caught:
        gate_mod.stage_1(gate)
    assert caught.value.code == 2 and "FR_ISOLATION_TARGET=worktree" in caught.value.why
    assert reached == [] and host.calls == [] and forge.calls == []


def test_stage_1_under_stealth_in_a_host_worktree_goes_on(
    ops_root: Path,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("FR_ISOLATION_TARGET", "worktree")

    def pin(g: object, fresh: bool) -> None:
        raise StageFailed("stop here", code=9)

    monkeypatch.setattr(ops_placement, "ensure_pin", pin)
    gate, *_ = _gate(ops_root)
    _stealth(gate)
    with pytest.raises(StageFailed, match="stop here"):
        gate_mod.stage_1(gate)


def test_the_tester_walk_under_stealth_refuses_a_devcontainer(
    ops_root: Path,  # noqa: F811
) -> None:
    from fr.tester import gate as tg

    from tests.unit.test_tester_gate import _setup

    gate, host, *_ = _setup(ops_root, devops=False)
    _stealth(gate)
    result = tg.run(gate)
    assert result.code == 2 and "FR_ISOLATION_TARGET=worktree" in result.why
    assert not [c for c in host.calls if c[0][:2] == ["isolation", "up"]]


def test_the_tester_walk_in_devcontainer_mode_is_not_refused_for_the_mode(
    ops_root: Path,  # noqa: F811
    tmp_path: Path,
) -> None:
    from fr.tester import gate as tg

    from tests.unit.test_tester_gate import _setup

    gate, *_ = _setup(ops_root, devops=False)
    gate.target = dataclasses.replace(
        gate.target, placement="quiet", owner_branch="feat/x", feature_root=tmp_path / "nowhere"
    )
    result = tg.run(gate)
    assert "FR_ISOLATION_TARGET" not in result.why  # it reaches the artifact checkout's read
    assert "feature root" in result.why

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


@pytest.mark.parametrize("placement", ["quiet", "stealth"])
def test_stage_1_in_devcontainer_mode_goes_on_to_the_pin(
    ops_root: Path,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
    placement: str,
) -> None:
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


def test_the_devcontainer_refusal_is_gone() -> None:
    assert not hasattr(ops_placement, "devcontainer_refusal")


def test_the_tester_walk_in_devcontainer_mode_is_not_refused_for_the_mode(
    ops_root: Path,  # noqa: F811
) -> None:
    from fr.tester import gate as tg

    from tests.unit.test_tester_gate import _setup

    gate, *_ = _setup(ops_root, devops=False)
    gate.target = dataclasses.replace(
        gate.target, placement="quiet", owner_branch="feat/x", feature_root=Path("/nowhere")
    )
    result = tg.run(gate)
    assert "FR_ISOLATION_TARGET" not in result.why  # it reaches the artifact checkout's read
    assert "feature root" in result.why

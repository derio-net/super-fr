"""The artifact pin under quiet and stealth (spec 2026-12-01-gate-blockers-shared R7, R8).

The artifact checkout is a REAL git clone of a local bare origin on branch `fr` (the quiet
`fr` worktree's stand-in); the gate's other ports are `test_ops_gate`'s fakes.
"""

from __future__ import annotations

import dataclasses
import json
from pathlib import Path

import pytest
from fr.ops import gate as gate_mod
from fr.ops import placement as ops_placement
from fr.ops.gate import HostGateState, StageFailed

from tests.unit.settings_repo import git
from tests.unit.test_ops_gate import HEAD, _gate
from tests.unit.test_ops_gate import ops_root as ops_root  # noqa: F401 — the fixture

FEATURE = "features/feat__x"


def _commit(repo: Path, rel: str, text: str, message: str = "c") -> str:
    path = repo / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", message)
    return git(repo, "rev-parse", "HEAD").strip()


@pytest.fixture
def artifact(tmp_path: Path) -> tuple[Path, Path]:
    """(a second clone that pushes, the artifact checkout), both on `fr`."""
    origin = tmp_path / "origin.git"
    git(tmp_path, "init", "-q", "--bare", "-b", "fr", str(origin))
    seed = tmp_path / "seed"
    git(tmp_path, "clone", "-q", str(origin), str(seed))
    git(seed, "checkout", "-q", "-b", "fr")
    _commit(seed, f"{FEATURE}/OWNER", "feat/x\n", "owner")
    git(seed, "push", "-q", "origin", "fr")
    checkout = tmp_path / "fr-wt"
    git(tmp_path, "clone", "-q", "-b", "fr", str(origin), str(checkout))
    return seed, checkout


def _head(repo: Path) -> str:
    return git(repo, "rev-parse", "HEAD").strip()


def _quiet(gate: gate_mod.Gate, checkout: Path) -> None:
    gate.target = dataclasses.replace(
        gate.target, placement="quiet", owner_branch="feat/x", feature_root=checkout / FEATURE
    )


# ------------------------------------------------------------- the artifact checkout


def test_fast_forward_brings_the_checkout_to_a_commit_pushed_elsewhere(
    artifact: tuple[Path, Path],
) -> None:
    seed, checkout = artifact
    pushed = _commit(seed, f"{FEATURE}/a.txt", "a\n")
    git(seed, "push", "-q", "origin", "fr")
    co = ops_placement.ArtifactCheckout(checkout, FEATURE)
    assert co.fetch_and_fast_forward() == pushed
    assert co.head() == pushed == _head(checkout)


def test_fast_forward_refuses_a_local_commit_the_remote_lacks(
    artifact: tuple[Path, Path],
) -> None:
    _, checkout = artifact
    local = _commit(checkout, f"{FEATURE}/b.txt", "b\n")
    co = ops_placement.ArtifactCheckout(checkout, FEATURE)
    with pytest.raises(StageFailed) as caught:
        co.fetch_and_fast_forward()
    assert caught.value.code == 2
    assert "origin" in caught.value.why
    assert _head(checkout) == local


def test_the_checkout_reads_files_and_ancestry(artifact: tuple[Path, Path]) -> None:
    seed, checkout = artifact
    first = _head(checkout)
    second = _commit(checkout, f"{FEATURE}/c.txt", "c\n")
    co = ops_placement.ArtifactCheckout(checkout, FEATURE)
    assert co.show(second, f"{FEATURE}/c.txt") == "c\n"
    assert co.show(first, f"{FEATURE}/c.txt") is None
    assert f"{FEATURE}/c.txt" in co.list_files(second, FEATURE)
    assert co.is_ancestor(first, second) and not co.is_ancestor(second, first)
    assert co.is_commit(first) and not co.is_commit("d" * 40)


def test_artifact_checkout_is_none_under_repo(ops_root: Path) -> None:
    gate, *_ = _gate(ops_root)
    assert ops_placement.artifact_checkout(gate) is None


def test_artifact_checkout_names_the_feature_root_below_its_toplevel(
    ops_root: Path, artifact: tuple[Path, Path]
) -> None:
    _, checkout = artifact
    gate, *_ = _gate(ops_root)
    _quiet(gate, checkout)
    co = ops_placement.artifact_checkout(gate)
    assert co is not None
    assert co.toplevel.resolve() == checkout.resolve()
    assert co.feature_rel == FEATURE


def test_artifact_checkout_refuses_a_quiet_target_with_no_feature_root(ops_root: Path) -> None:
    gate, *_ = _gate(ops_root)
    gate.target = dataclasses.replace(gate.target, placement="quiet", owner_branch="feat/x")
    with pytest.raises(StageFailed) as caught:
        ops_placement.artifact_checkout(gate)
    assert caught.value.code == 2


# ------------------------------------------------------------------ host state


def test_the_pin_and_the_seen_commit_round_trip(tmp_path: Path) -> None:
    state = HostGateState(tmp_path / "s.json")
    assert state.artifact_pin() is None and state.artifact_seen() is None
    state.set_artifact_pin("a" * 40)
    state.set_artifact_seen("b" * 40)
    state.mark(1, head=HEAD)
    again = HostGateState(tmp_path / "s.json")
    assert (again.artifact_pin(), again.artifact_seen()) == ("a" * 40, "b" * 40)
    assert again.stages() == {1}


def test_an_old_state_file_has_no_pin(tmp_path: Path) -> None:
    path = tmp_path / "s.json"
    path.write_text(json.dumps({"stages": [1, 2], "head": HEAD}))
    state = HostGateState(path)
    assert state.artifact_pin() is None and state.artifact_seen() is None


# ------------------------------------------------------------------ stage 1 (R7)


class _StopError(Exception):
    pass


def test_stage_1_records_the_pin_before_it_reads_any_evidence(
    ops_root: Path, artifact: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    seed, checkout = artifact
    pushed = _commit(seed, f"{FEATURE}/a.txt", "a\n")
    git(seed, "push", "-q", "origin", "fr")
    monkeypatch.setattr(ops_placement, "reuse_problem", lambda t, b: None)
    gate, host, *_ = _gate(ops_root)
    _quiet(gate, checkout)
    seen: list[tuple[str | None, int]] = []

    def apply_phase(g: gate_mod.Gate, phase: str, instance: str | None = None) -> None:
        seen.append((g.state.artifact_pin(), len(host.calls)))
        raise _StopError

    def materialise(ref: str, paths: list[str]) -> Path:  # the ops-gap read: evidence too
        seen.append((gate.state.artifact_pin(), -1))
        raise OSError("not read here")

    monkeypatch.setattr(gate_mod, "apply_phase", apply_phase)
    monkeypatch.setattr(host, "materialise", materialise)
    with pytest.raises(_StopError):
        gate_mod.stage_1(gate)
    assert [pin for pin, _ in seen] == [pushed, pushed]
    assert gate.state.artifact_seen() == pushed
    assert _head(checkout) == pushed

    # a rerun never moves the pin, whatever the artifact branch gained since
    _commit(seed, f"{FEATURE}/later.txt", "later\n")
    git(seed, "push", "-q", "origin", "fr")
    seen.clear()
    with pytest.raises(_StopError):
        gate_mod.stage_1(gate)
    assert gate.state.artifact_pin() == pushed
    assert [pin for pin, _ in seen] == [pushed, pushed]


def test_stage_1_refuses_when_the_artifact_branch_cannot_fast_forward(
    ops_root: Path, artifact: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    _, checkout = artifact
    _commit(checkout, f"{FEATURE}/b.txt", "b\n")  # never pushed
    monkeypatch.setattr(ops_placement, "reuse_problem", lambda t, b: None)
    gate, host, *_ = _gate(ops_root)
    _quiet(gate, checkout)
    with pytest.raises(StageFailed) as caught:
        gate_mod.stage_1(gate)
    assert caught.value.code == 2
    assert gate.state.artifact_pin() is None
    assert not [a for a, _ in host.calls if a[:2] == ["isolation", "up"]]


def test_stage_1_records_no_pin_under_repo(ops_root: Path) -> None:
    gate, *_ = _gate(ops_root)
    gate_mod.stage_1(gate)
    assert gate.state.artifact_pin() is None and gate.state.artifact_seen() is None


# ------------------------------------------------- the tester stage's own pin (R7)


@pytest.mark.parametrize(
    ("devops", "touched", "pinned"),
    [(False, False, True), (True, False, False), (False, True, False)],
    ids=["archive-walk-records", "ops-stage-owns-it", "walked-before-any-pin"],
)
def test_the_tester_walk_records_the_pin_only_when_it_owns_the_evidence_branch(
    ops_root: Path,
    artifact: tuple[Path, Path],
    devops: bool,
    touched: bool,
    pinned: bool,
) -> None:
    from fr.tester import gate as tg

    from tests.unit.test_tester_gate import _setup

    _, checkout = artifact
    gate, *_ = _setup(ops_root, devops=devops)
    _quiet(gate, checkout)
    if touched:
        gate.tester.mark_passed("tester")
    tg.record_pin(gate)
    assert (gate.state.artifact_pin() == _head(checkout)) is pinned
    assert (gate.state.artifact_pin() is None) is not pinned


def test_an_untouched_tester_state_is_one_with_no_start_pass_or_finish(tmp_path: Path) -> None:
    from fr.tester.state import HostTesterState

    state = HostTesterState(tmp_path / "t.json")
    assert state.untouched()
    state.start(1)
    assert not state.untouched()

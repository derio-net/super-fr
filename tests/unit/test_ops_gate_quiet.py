"""`fr ops gate` and `fr tester gate` find their run under quiet and stealth (spec
2026-12-01-gate-blockers-shared R11, R12, R17).

Every repo is a clone of a LOCAL bare origin: nothing touches the network or a forge.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fr.artifacts.paths import FEATURE_OWNER, FEATURES_DIR
from fr.commands.gate_cmd import RunLookupError
from fr.ops import placement as ops_placement
from fr.placement import quiet, stealth
from fr.run.model import IMPLEMENTED_RUNS_REL, RUNS_REL, RunState, StepRecord, dump_run_state

from tests.unit.settings_repo import make_repo
from tests.unit.test_placement_quiet import QUIET, push_quiet_switch


@pytest.fixture(autouse=True)
def _home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    stealth.reset_caches()
    return home


def _state(run: str = "run-1", branch: str = "feat/x") -> RunState:
    return RunState(
        run=run,
        workflow="fr-goal@1",
        branch=branch,
        started="2026-12-01T00:00:00+00:00",
        cursor="deliver",
        steps={"deliver": StepRecord(state="done")},
    )


def _put(feature: Path, rel: Path, state: RunState, owner: str | None) -> Path:
    path = feature / rel / f"{state.run}.yaml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(dump_run_state(state))
    if owner is not None:
        (feature / FEATURE_OWNER).write_text(owner + "\n")
    return path


def quiet_base(tmp_path: Path) -> tuple[Path, Path]:
    """(a quiet base clone on main, its fr worktree)."""
    root = make_repo(tmp_path)
    push_quiet_switch(root, QUIET)
    return root, quiet.ensure_worktree(root)


@pytest.mark.parametrize("rel", [RUNS_REL, IMPLEMENTED_RUNS_REL], ids=["live", "archived"])
def test_quiet_finds_the_run_in_its_feature_root(tmp_path: Path, rel: Path) -> None:
    root, fr_wt = quiet_base(tmp_path)
    path = _put(fr_wt / FEATURES_DIR / "feat__x", rel, _state(), "feat/x")
    found = ops_placement.locate_run(root, "run-1", None)
    assert found.placement == "quiet"
    assert found.path == path
    assert found.feature_id == "feat__x"
    assert found.feature_branch == "feat/x"
    assert found.state.run == "run-1"
    assert found.stealth_ref is None


def test_quiet_refuses_a_run_two_features_hold(tmp_path: Path) -> None:
    root, fr_wt = quiet_base(tmp_path)
    _put(fr_wt / FEATURES_DIR / "feat__x", RUNS_REL, _state(), "feat/x")
    _put(fr_wt / FEATURES_DIR / "feat__y", IMPLEMENTED_RUNS_REL, _state(), "feat/y")
    with pytest.raises(RunLookupError) as caught:
        ops_placement.locate_run(root, "run-1", None)
    assert "feat__x" in str(caught.value) and "feat__y" in str(caught.value)


def test_quiet_refuses_a_run_no_feature_holds_naming_stealth(tmp_path: Path) -> None:
    root, fr_wt = quiet_base(tmp_path)
    _put(fr_wt / FEATURES_DIR / "feat__x", RUNS_REL, _state("run-2"), "feat/x")
    with pytest.raises(RunLookupError, match="--stealth"):
        ops_placement.locate_run(root, "run-1", None)


def test_quiet_refuses_a_feature_with_no_owner(tmp_path: Path) -> None:
    root, fr_wt = quiet_base(tmp_path)
    _put(fr_wt / FEATURES_DIR / "feat__x", RUNS_REL, _state(), None)
    with pytest.raises(RunLookupError, match=FEATURE_OWNER):
        ops_placement.locate_run(root, "run-1", None)


def test_repo_placement_delegates_to_find_run(tmp_path: Path) -> None:
    from fr.run.model import save_run_state

    root = make_repo(tmp_path)
    path = save_run_state(root, _state())
    found = ops_placement.locate_run(root, "run-1", None)
    assert (found.placement, found.path, found.feature_id) == ("repo", path, None)
    assert found.feature_branch == "feat/x"
    assert found.state.run == "run-1"


def test_repo_placement_unknown_run_names_stealth(tmp_path: Path) -> None:
    root = make_repo(tmp_path)
    with pytest.raises(RunLookupError, match="--stealth"):
        ops_placement.locate_run(root, "run-1", None)


def test_stealth_with_a_ref_asks_the_tracking_clone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = make_repo(tmp_path)
    feature = tmp_path / "track" / "local--origin" / FEATURES_DIR / "feat__x"
    cursor = _put(feature, RUNS_REL, _state(), "feat/x")
    placement_file = cursor.with_name("run-1" + stealth.PLACEMENT_SUFFIX)
    placement_file.write_text("{}\n")
    asked: list[tuple[Path, stealth.StealthRef, str]] = []

    def find_run(r: Path, ref: stealth.StealthRef, run_id: str) -> Path:
        asked.append((r, ref, run_id))
        return placement_file

    monkeypatch.setattr(stealth, "find_run", find_run)
    ref = stealth.parse_ref("/srv/track.git@main")
    found = ops_placement.locate_run(root, "run-1", ref)
    assert asked == [(root, ref, "run-1")]
    assert (found.placement, found.path, found.stealth_ref) == ("stealth", cursor, ref)
    assert (found.feature_id, found.feature_branch) == ("feat__x", "feat/x")


def test_stealth_with_a_ref_that_lacks_the_run_refuses(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.settings import SettingsError

    root = make_repo(tmp_path)

    def find_run(r: Path, ref: stealth.StealthRef, run_id: str) -> Path:
        raise SettingsError("placement stealth: holds no run")

    monkeypatch.setattr(stealth, "find_run", find_run)
    with pytest.raises(RunLookupError, match="holds no run"):
        ops_placement.locate_run(root, "run-1", stealth.parse_ref("/srv/t.git@main"))


def test_a_gate_target_defaults_to_repo_and_the_runs_branch() -> None:
    from fr.ops.gate import GateTarget

    t = GateTarget(_state(), "o/r", 5, "docs/superpowers/plans/p", "ops", Path("/x"))
    assert (t.placement, t.feature_branch, t.stealth_ref) == ("repo", "feat/x", None)
    t = GateTarget(
        _state(), "o/r", 5, "docs/superpowers/plans/p", "ops", Path("/x"), "quiet", "feat/o"
    )
    assert t.feature_branch == "feat/o"


# ------------------------------------------------------------------ the commands (R17)


def _delivered(run: str = "run-1") -> RunState:
    return RunState(
        run=run,
        workflow="fr-goal@1",
        branch="feat/x",
        started="2026-12-01T00:00:00+00:00",
        cursor="deliver",
        steps={
            "plan": StepRecord(state="done", emitted={"plan": "docs/superpowers/plans/p"}),
            "deliver": StepRecord(
                state="done", emitted={"pr": "https://github.com/derio-net/super-fr/pull/5"}
            ),
        },
    )


@pytest.fixture
def quiet_gate(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    from fr.commands import ops_gate_cmd, tester_cmd

    from tests.unit.test_ops_gate import FakeForge

    root, fr_wt = quiet_base(tmp_path)
    _put(fr_wt / FEATURES_DIR / "feat__x", RUNS_REL, _delivered(), "feat/x")
    monkeypatch.chdir(root)
    monkeypatch.setenv("FR_TESTER_GATE_DIR", str(tmp_path / "tester-state"))
    for mod in (ops_gate_cmd, tester_cmd):
        monkeypatch.setattr(mod, "_interactive", lambda: True)
        monkeypatch.setattr(mod, "_forge", lambda url: FakeForge())
    monkeypatch.setattr(ops_gate_cmd, "_profile", lambda root, named: "ops")
    monkeypatch.setattr("fr._hosts.origin_slug", lambda root: "derio-net/super-fr")
    monkeypatch.setattr("fr._hosts.origin_hostname", lambda root: "github.com")
    return root


@pytest.mark.parametrize("group", ["ops", "tester"])
def test_the_gate_commands_find_a_quiet_run(quiet_gate: Path, group: str) -> None:
    from fr.cli import app
    from typer.testing import CliRunner

    result = CliRunner().invoke(app, [group, "gate", "--run", "run-1"])
    assert "not available under placement quiet" not in result.output
    assert "no run 'run-1'" not in result.output
    assert "PR #5" in result.output, result.output


@pytest.mark.parametrize("group", ["ops", "tester"])
def test_the_gate_commands_name_stealth_for_an_unknown_run(quiet_gate: Path, group: str) -> None:
    from fr.cli import app
    from typer.testing import CliRunner

    result = CliRunner().invoke(app, [group, "gate", "--run", "nope"])
    assert result.exit_code == 2
    assert "--stealth" in result.output


def test_another_writer_still_refuses_under_quiet(quiet_gate: Path) -> None:
    from fr.cli import app
    from typer.testing import CliRunner

    result = CliRunner().invoke(app, ["debt", "archive-pr"])
    assert result.exit_code != 0
    assert "not available under placement quiet" in result.output

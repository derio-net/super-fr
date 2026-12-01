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
from tests.unit.test_ops_gate import ops_root as ops_root  # noqa: F401 — the fixture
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


# ------------------------------------- fail closed until phase 5 publishes (spec R14)


@pytest.mark.parametrize("group", ["ops", "tester"])
def test_yes_refuses_under_quiet_before_anything_runs(
    quiet_gate: Path, group: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.cli import app
    from fr.commands import ops_gate_cmd, tester_cmd
    from typer.testing import CliRunner

    def no_host(*_a: object, **_k: object) -> None:
        raise AssertionError("the command reached a host port")

    for mod in (ops_gate_cmd, tester_cmd):
        monkeypatch.setattr(mod, "HostCheckout", no_host)
    fr_wt = quiet.worktree_path(quiet_gate)
    before = (quiet.head_branch(fr_wt), (fr_wt / ".git").read_text())
    result = CliRunner().invoke(app, [group, "gate", "--run", "run-1", "--yes"])
    assert result.exit_code == 2, result.output
    assert f"`fr {group} gate` does not yet publish under placement quiet: preview only" in (
        result.output
    )
    assert (quiet.head_branch(fr_wt), (fr_wt / ".git").read_text()) == before
    assert not list((Path.home() / ".cache/fr/worktrees").glob("*/chore__*"))


def test_the_ops_engine_refuses_a_stage_outside_repo(ops_root: Path) -> None:
    import dataclasses

    from fr.ops import gate as gate_mod

    from tests.unit.test_ops_gate import _gate

    gate, host, tree, forge, _, said = _gate(ops_root)
    gate.target = dataclasses.replace(gate.target, placement="quiet", owner_branch="feat/o")
    result = gate_mod.run(gate)
    assert (result.ok, result.code) == (False, 2)
    assert "does not yet publish under placement quiet" in result.why
    assert host.calls == [] and tree.calls == [] and forge.calls == []


def test_the_tester_engine_refuses_a_walk_outside_repo() -> None:
    from types import SimpleNamespace

    from fr.tester import gate as tg

    said: list[str] = []
    gate = SimpleNamespace(target=SimpleNamespace(placement="stealth"), say=said.append)
    result = tg.run(gate)  # type: ignore[arg-type]
    assert (result.ok, result.code) == (False, 2)
    assert said == ["`fr tester gate` does not yet publish under placement stealth: preview only"]


# --------------------------------------------------- the workspace acts for (R13)


@pytest.mark.parametrize(
    ("placement", "ref", "extra"),
    [
        ("repo", None, []),
        ("quiet", None, ["--acts-for", "feat/o"]),
        ("stealth", "/srv/t.git@main", ["--acts-for", "feat/o", "--stealth", "/srv/t.git@main"]),
    ],
)
def test_stage_1_brings_the_ops_workspace_up_acting_for_the_feature(
    ops_root: Path,
    placement: str,
    ref: str | None,
    extra: list[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import dataclasses

    monkeypatch.setattr(ops_placement, "reuse_problem", lambda t, b: None)  # fake host
    # no artifact checkout: the pin and its exclusions are test_ops_gate_artifact_pin's
    monkeypatch.setattr(ops_placement, "artifact_checkout", lambda g: None)

    from fr.ops import gate as gate_mod

    from tests.unit.test_ops_gate import HEAD, PRIMARY, _gate

    gate, host, *_ = _gate(ops_root)
    gate.target = dataclasses.replace(
        gate.target,
        placement=placement,
        owner_branch="feat/o",
        stealth_ref=stealth.parse_ref(ref) if ref else None,
    )
    gate_mod.stage_1(gate)
    (up,) = [a for a, _ in host.calls if a[:2] == ["isolation", "up"]]
    assert up == ["isolation", "up", "--repo", str(PRIMARY), "--profile", "ops", "--branch",
                  "chore/ops-p", "--base", HEAD, *extra]  # fmt: skip


@pytest.mark.parametrize(
    ("placement", "extra"), [("repo", []), ("quiet", ["--acts-for", "feat/o"])]
)
def test_the_tester_archive_workspace_acts_for_the_feature(
    ops_root: Path, placement: str, extra: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    import dataclasses

    monkeypatch.setattr(ops_placement, "reuse_problem", lambda t, b: None)  # fake host
    monkeypatch.setattr(ops_placement, "artifact_checkout", lambda g: None)

    from fr.tester import gate as tg

    from tests.unit.test_tester_gate import ARCHIVE_BRANCH, _setup

    gate, host, *_ = _setup(ops_root, devops=False)
    gate.target = dataclasses.replace(gate.target, placement=placement, owner_branch="feat/o")
    tg.workspace(gate)
    (up,) = [c[0] for c in host.calls if c[0][:2] == ["isolation", "up"]]
    assert up[up.index("--branch") + 1] == ARCHIVE_BRANCH
    assert up[up.index("--base") + 2 :] == extra


# ------------------------------------- a reused workspace is checked too (R13, p3-r1)


def _quiet_target(root: Path) -> object:
    from fr.ops.gate import GateTarget

    return GateTarget(
        _delivered(), "o/r", 5, "docs/superpowers/plans/x", "ops", root, "quiet", "feat/x"
    )


def _quiet_feature(tmp_path: Path) -> Path:
    root, fr_wt = quiet_base(tmp_path)
    state = _delivered()
    state.steps["plan"] = StepRecord(state="done", emitted={"plan": "docs/superpowers/plans/x"})
    _put(fr_wt / FEATURES_DIR / "feat__x", RUNS_REL, state, "feat/x")
    return root


def test_a_reused_workspace_that_acts_for_nothing_is_a_problem(tmp_path: Path) -> None:
    from fr.isolation.hostworktree import HostWorktreeTarget

    root = _quiet_feature(tmp_path)
    HostWorktreeTarget(root).up(profile=None, branch="chore/ops-x")  # before --acts-for
    why = ops_placement.reuse_problem(_quiet_target(root), "chore/ops-x")
    assert why is not None
    assert "acts for nothing" in why
    assert "--acts-for feat/x" in why and "fr isolation down --branch chore/ops-x" in why


def test_a_reused_workspace_acting_for_the_feature_is_fine(tmp_path: Path) -> None:
    from fr.isolation.hostworktree import HostWorktreeTarget

    root = _quiet_feature(tmp_path)
    HostWorktreeTarget(root).up(profile=None, branch="chore/ops-x", acts_for="feat/x")
    assert ops_placement.reuse_problem(_quiet_target(root), "chore/ops-x") is None


def test_a_reused_workspace_acting_for_another_feature_is_a_problem(tmp_path: Path) -> None:
    import dataclasses

    from fr.isolation.hostworktree import HostWorktreeTarget

    root = _quiet_feature(tmp_path)
    HostWorktreeTarget(root).up(profile=None, branch="chore/ops-x", acts_for="feat/x")
    other = dataclasses.replace(_quiet_target(root), owner_branch="feat/y")  # type: ignore[type-var]
    why = ops_placement.reuse_problem(other, "chore/ops-x")
    assert why is not None and "'feat/x'" in why and "'feat/y'" in why


def test_repo_placement_never_checks_reuse(tmp_path: Path) -> None:
    import dataclasses

    target = dataclasses.replace(_quiet_target(tmp_path), placement="repo")  # type: ignore[type-var]
    assert ops_placement.reuse_problem(target, "chore/ops-x") is None


def test_the_ops_engine_refuses_a_workspace_the_reuse_check_refuses(
    ops_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import dataclasses

    from fr.ops import gate as gate_mod

    from tests.unit.test_ops_gate import _gate

    gate, *_ = _gate(ops_root, up=True)
    gate.target = dataclasses.replace(gate.target, placement="quiet", owner_branch="feat/o")
    monkeypatch.setattr(ops_placement, "reuse_problem", lambda t, b: f"{b} acts for nothing")
    with pytest.raises(gate_mod.StageFailed) as caught:
        gate.tree()
    assert caught.value.code == 2 and "chore/ops-p acts for nothing" in caught.value.why
    monkeypatch.setattr(ops_placement, "reuse_problem", lambda t, b: None)
    assert gate.tree() is not None


def test_the_tester_engine_refuses_a_workspace_the_reuse_check_refuses(
    ops_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import dataclasses

    from fr.ops.gate import StageFailed

    from tests.unit.test_tester_gate import _setup

    gate, *_ = _setup(ops_root, devops=True)
    gate.target = dataclasses.replace(gate.target, placement="quiet", owner_branch="feat/o")
    monkeypatch.setattr(ops_placement, "reuse_problem", lambda t, b: f"{b} acts for nothing")
    with pytest.raises(StageFailed) as caught:
        gate.tree()
    assert caught.value.code == 2 and "acts for nothing" in caught.value.why


# ------------------------------------------- the engine reads no command module (p3-r3)


def test_run_lookup_lives_beside_the_cursors(tmp_path: Path) -> None:
    from fr.commands import gate_cmd
    from fr.run import cursors

    assert gate_cmd.RunLookupError is cursors.RunLookupError
    assert issubclass(cursors.RunNotFoundError, cursors.RunLookupError)
    with pytest.raises(cursors.RunNotFoundError):
        cursors.find_run(make_repo(tmp_path), "run-1")


def test_an_unreadable_cursor_is_no_not_found(tmp_path: Path) -> None:
    from fr.run import cursors
    from fr.run.model import RUNS_REL as RUNS

    root = make_repo(tmp_path)
    (root / RUNS).mkdir(parents=True)
    (root / RUNS / "run-1.yaml").write_text("run: [unclosed\n")
    with pytest.raises(cursors.RunLookupError) as caught:
        ops_placement.locate_run(root, "run-1", None)
    assert not isinstance(caught.value, cursors.RunNotFoundError)
    assert "--stealth" not in str(caught.value)


def test_the_placement_module_imports_no_command_module() -> None:
    import ast
    import inspect

    tree = ast.parse(inspect.getsource(ops_placement))
    names = [
        n.module if isinstance(n, ast.ImportFrom) else a.name
        for n in ast.walk(tree)
        if isinstance(n, ast.Import | ast.ImportFrom)
        for a in (n.names if isinstance(n, ast.Import) else [n])  # type: ignore[attr-defined]
    ]
    assert not [m for m in names if m and m.startswith("fr.commands")]

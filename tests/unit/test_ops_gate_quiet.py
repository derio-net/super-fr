"""`fr ops gate` and `fr tester gate` find their run under quiet and stealth (spec
2026-12-01-gate-blockers-shared R11, R12, R17).

Every repo is a clone of a LOCAL bare origin: nothing touches the network or a forge.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.commands.gate_cmd import RunLookupError
from fr.ops import placement as ops_placement
from fr.placement import quiet, stealth
from fr.run.model import RUNS_REL, RunState, StepRecord, dump_run_state

from tests.unit.settings_repo import feature_id_of, git, make_repo, plant, plant_old
from tests.unit.test_ops_gate import ops_root as ops_root  # noqa: F401 — the fixture
from tests.unit.test_ops_gate_quiet_writes import placed as placed  # noqa: F401 — the fixture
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


def _put(top: Path, name: str, state: RunState, branch: str | None) -> Path:
    """The run *state*, which was called `state.run` before the feature *name* of *branch* got
    its id, in the placement whose root is *top*."""
    here = plant(top, name, branch, {f"runs/{name}/run.yaml": dump_run_state(state)})
    with (here / "feature.yaml").open("a") as f:
        f.write(f"formerly:\n  plans: {{p: p}}\n  runs: {{{name}: {state.run}}}\n")
    return here / f"runs/{name}/run.yaml"


def quiet_base(tmp_path: Path) -> tuple[Path, Path]:
    """(a quiet base clone on main, its fr worktree)."""
    root = make_repo(tmp_path)
    push_quiet_switch(root, QUIET)
    return root, quiet.ensure_worktree(root)


@pytest.mark.parametrize("run", ["run-1", feature_id_of("x")], ids=["old id", "id"])
def test_quiet_finds_the_run_in_its_feature(tmp_path: Path, run: str) -> None:
    root, fr_wt = quiet_base(tmp_path)
    path = _put(fr_wt, "x", _state(), "feat/x")
    found = ops_placement.locate_run(root, run, None)
    assert (found.placement, found.path) == ("quiet", path)
    assert (found.feature_id, found.feature_branch) == (feature_id_of("x"), "feat/x")
    assert found.feature_root == path.parents[2]
    assert found.stealth_ref is None


def test_quiet_finds_the_run_on_a_branch_nobody_converted(tmp_path: Path) -> None:
    root, fr_wt = quiet_base(tmp_path)
    old = plant_old(fr_wt, "feat/x", {f"{RUNS_REL}/run-1.yaml": dump_run_state(_state())})
    found = ops_placement.locate_run(root, "run-1", None)
    assert (found.feature_root, found.feature_branch) == (old, "feat/x")


def test_ops_evidence_on_a_branch_nobody_converted_is_not_written_through_a_link(
    tmp_path: Path,
) -> None:
    """gh#2027: `fr ops` still writes the plan journal there."""
    from fr.artifacts.paths import KIND_DIRS
    from fr.ops.placement_writes import ops_journal
    from fr.settings import SettingsError

    root, fr_wt = quiet_base(tmp_path)
    old = plant_old(fr_wt, "feat/x", {f"{KIND_DIRS['plan']}/p/_meta.yaml": "slug: p\n"})
    git(root, "checkout", "-q", "-b", "feat/x")
    journal = ops_journal(root, "p")
    assert journal.is_relative_to(old)
    (tmp_path / "outside").mkdir()
    journal.parent.parent.mkdir(parents=True, exist_ok=True)
    journal.parent.symlink_to(tmp_path / "outside")
    with pytest.raises(SettingsError, match="is a link"):
        ops_journal(root, "p")


def test_quiet_refuses_a_run_two_features_hold(tmp_path: Path) -> None:
    root, fr_wt = quiet_base(tmp_path)
    _put(fr_wt, "x", _state(), "feat/x")
    _put(fr_wt, "y", _state(), "feat/y")
    with pytest.raises(RunLookupError) as caught:
        ops_placement.locate_run(root, "run-1", None)
    assert feature_id_of("x") in str(caught.value) and feature_id_of("y") in str(caught.value)


def test_quiet_refuses_a_run_no_feature_holds_naming_stealth(tmp_path: Path) -> None:
    root, fr_wt = quiet_base(tmp_path)
    _put(fr_wt, "x", _state("run-2"), "feat/x")
    with pytest.raises(RunLookupError, match="--stealth"):
        ops_placement.locate_run(root, "run-1", None)


def test_quiet_refuses_a_feature_that_names_no_branch(tmp_path: Path) -> None:
    root, fr_wt = quiet_base(tmp_path)
    _put(fr_wt, "x", _state(), None)
    with pytest.raises(RunLookupError, match="records no branch"):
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


def _tracking(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """The placement's root in a stand-in for the clone of the tracking repo."""
    track = tmp_path / "track"
    git(tmp_path, "init", "-q", "-b", "main", str(track))
    git(track, "commit", "-q", "--allow-empty", "-m", "c")
    monkeypatch.setattr(stealth, "worktree_path", lambda r, ref: track)
    return track / "local--origin"


def test_stealth_with_a_ref_asks_the_tracking_clone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = make_repo(tmp_path)
    cursor = _put(_tracking(tmp_path, monkeypatch), "x", _state(), "feat/x")
    ref = stealth.parse_ref("/srv/track.git@main")
    found = ops_placement.locate_run(root, "run-1", ref)
    assert (found.placement, found.path, found.stealth_ref) == ("stealth", cursor, ref)
    assert (found.feature_id, found.feature_branch) == (feature_id_of("x"), "feat/x")


def test_stealth_with_a_ref_that_lacks_the_run_refuses(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = make_repo(tmp_path)
    _put(_tracking(tmp_path, monkeypatch), "x", _state("run-2"), "feat/x")
    with pytest.raises(RunLookupError, match=r"no run 'run-1' in any feature of the stealth ref"):
        ops_placement.locate_run(root, "run-1", stealth.parse_ref("/srv/t.git@main"))


def test_a_gate_target_defaults_to_repo_and_the_runs_branch() -> None:
    from fr.ops.gate import GateTarget

    t = GateTarget(_state(), "o/r", 5, f"{ARTIFACT_ROOT}/plans/p", "ops", Path("/x"))
    assert (t.placement, t.feature_branch, t.stealth_ref) == ("repo", "feat/x", None)
    t = GateTarget(
        _state(), "o/r", 5, f"{ARTIFACT_ROOT}/plans/p", "ops", Path("/x"), "quiet", "feat/o"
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
            "plan": StepRecord(state="done", emitted={"plan": f"{ARTIFACT_ROOT}/plans/p"}),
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
    _put(fr_wt, "x", _delivered(), "feat/x")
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


def test_the_archive_sweep_is_a_no_op_under_quiet(quiet_gate: Path) -> None:
    """R24, R8: the weekly job runs `fr debt archive-pr --yes` on every repo; under quiet it
    has nothing to push (it was a refusal, which failed the job)."""
    from fr.cli import app
    from typer.testing import CliRunner

    for argv in (["debt", "archive-pr"], ["debt", "archive-pr", "--yes"]):
        result = CliRunner().invoke(app, argv)
        assert result.exit_code == 0, result.output
        assert "skipped: nothing to archive by pull request under placement quiet" in result.output


# ------------------------------------------- --yes runs under quiet (spec R14, R17)


@pytest.mark.parametrize("group", ["ops", "tester"])
def test_yes_reaches_the_engine_under_quiet(
    quiet_gate: Path, group: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The fail-closed guard is gone once the stages publish through the placement: `--yes`
    builds the gate and runs the engine (stubbed here: the engines' quiet writes are
    `test_ops_gate_quiet_writes`'s)."""
    from fr.cli import app
    from fr.ops import gate as gate_mod
    from fr.tester import gate as tester_mod
    from typer.testing import CliRunner

    ran: list[str] = []

    def run(g: object) -> gate_mod.GateResult:
        ran.append(g.target.placement)  # type: ignore[attr-defined]
        return gate_mod.GateResult(True, ())

    monkeypatch.setattr(gate_mod if group == "ops" else tester_mod, "run", run)
    result = CliRunner().invoke(app, [group, "gate", "--run", "run-1", "--yes"])
    assert "does not yet publish" not in result.output
    assert ran == ["quiet"], result.output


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
    monkeypatch.setenv("FR_ISOLATION_TARGET", "worktree")  # a host worktree (review p5-r1)
    # no artifact checkout: the pin and its exclusions are test_ops_gate_artifact_pin's
    monkeypatch.setattr(ops_placement, "artifact_checkout", lambda g: None)

    import shutil

    from fr.ops import gate as gate_mod

    from tests.unit.test_ops_gate import HEAD, PLAN, PRIMARY, _gate

    feature = None
    if placement != "repo":  # the plan is the feature root's; the product holds none
        feature = ops_root.parent / "feature"
        shutil.copytree(ops_root / PLAN, feature / PLAN)
        shutil.rmtree(ops_root / PLAN)
    gate, host, *_ = _gate(ops_root)
    gate.target = dataclasses.replace(
        gate.target,
        placement=placement,
        owner_branch="feat/o",
        stealth_ref=stealth.parse_ref(ref) if ref else None,
        feature_root=feature,
    )
    monkeypatch.setattr(gate_mod, "apply_phase", lambda g, phase: None)  # the up is the point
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
        _delivered(), "o/r", 5, f"{ARTIFACT_ROOT}/plans/x", "ops", root, "quiet", "feat/x"
    )


def _quiet_feature(tmp_path: Path) -> Path:
    root, fr_wt = quiet_base(tmp_path)
    state = _delivered()
    state.steps["plan"] = StepRecord(
        state="done", emitted={"plan": f"{ARTIFACT_ROOT}/plans/{feature_id_of('x')}--x"}
    )
    _put(fr_wt, "x", state, "feat/x")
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


# ------------------- the walkers close the feature out on fr (spec 2026-12-03 R8, R8a, R9)


@pytest.fixture
def walker_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """The gate stages run under quiet only in a host worktree (review p5-r1)."""
    monkeypatch.setenv("FR_ISOLATION_TARGET", "worktree")


def _closeout_calls(tree: object) -> list[list[str]]:
    return [c[1][0] for c in tree.calls if c[0] == "fr" and c[1][0][:2] == ["closeout", "feature"]]  # type: ignore[attr-defined]


def _archive_calls(tree: object) -> list[list[str]]:
    return [c[1][0] for c in tree.calls if c[0] == "fr" and c[1][0][:1] == ["archive"]]  # type: ignore[attr-defined]


HELD_REASON = "features/2026-12/x/spec.md: Test Plan step 2 has no recorded outcome: Read the log."
HELD_COMMAND = "fr closeout outcome --run r1 --step 2 --ran --evidence '<what it showed>'"


def _closes(gate: object, result: object = None, *, seen: list[int] | None = None) -> list:  # type: ignore[type-arg]
    """The walker's in-process close-out (review p8-r1), recorded instead of run: closed,
    or *result*; *seen* gets the placement pushes made before it was asked."""
    from fr.closeout import CloseOut

    calls: list = []  # type: ignore[type-arg]
    placed_pushes = seen

    def close_out(root, feature):  # type: ignore[no-untyped-def]
        calls.append((Path(root), feature))
        if placed_pushes is not None:
            placed_pushes.append(len(calls))
        return result or CloseOut(state="closed", feature="2026-12-x", merged="a" * 40,
                                  commit="b" * 40)  # fmt: skip

    gate.close_out = close_out  # type: ignore[attr-defined]
    return calls


def _held_close_out(gate: object) -> list:  # type: ignore[type-arg]
    """The close-out held, its reasons as `close_out` returns them: structured, never parsed
    from a stream (review p8-r1)."""
    from fr.closeout import CloseOut, Hold

    held = CloseOut(state="held", feature="2026-12-x", holds=(Hold(HELD_REASON, (HELD_COMMAND,)),))
    return _closes(gate, held)


def test_the_last_ops_stage_closes_the_feature_out_with_no_branch_and_no_pr(
    ops_root: Path,  # noqa: F811
    placed,  # type: ignore[no-untyped-def]  # noqa: F811
    walker_env: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from fr.ops import gate as gate_mod

    from tests.unit.test_ops_gate import FakeForge, _gate, _host, _record_stages
    from tests.unit.test_ops_gate_quiet_writes import _product_writes, _quiet

    _record_stages(ops_root, 1, 2, 3, 4, 5, 6, 7)
    gate, host, tree, forge, _, said = _gate(ops_root, up=True, forge=FakeForge(state="MERGED"))
    _quiet(gate, ops_root)
    monkeypatch.setattr(gate_mod, "held_after_last_devops", lambda g: [])
    pushed_at: list[int] = []
    calls = _closes(gate)
    real = gate.close_out  # type: ignore[attr-defined]
    gate.close_out = lambda root, feature: (pushed_at.append(placed.pushes), real(root, feature))[1]  # type: ignore[attr-defined]

    gate_mod.stage_8(gate)

    assert calls == [(Path(tree.path), "feat/x")]  # in process, in the workspace
    assert _closeout_calls(tree) == [] and _archive_calls(tree) == []
    assert pushed_at and pushed_at[0] >= 1  # the evidence is on fr before the close-out reads it
    assert _product_writes(tree) == []  # chore/ops-x is never committed or pushed
    assert not [c for c in forge.calls if c[0] == "pr_create"]
    assert 8 in _host(ops_root).stages()
    assert any("closed out 2026-12-x" in line for line in said), said


def test_a_held_close_out_leaves_the_last_ops_stage_to_run_again(
    ops_root: Path,  # noqa: F811
    placed,  # type: ignore[no-untyped-def]  # noqa: F811
    walker_env: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from fr.ops import gate as gate_mod

    from tests.unit.test_ops_gate import FakeForge, _gate, _host, _record_stages
    from tests.unit.test_ops_gate_quiet_writes import _quiet

    _record_stages(ops_root, 1, 2, 3, 4, 5, 6, 7)
    gate, host, tree, forge, _, said = _gate(ops_root, up=True, forge=FakeForge(state="MERGED"))
    _quiet(gate, ops_root)
    monkeypatch.setattr(gate_mod, "held_after_last_devops", lambda g: [])
    _held_close_out(gate)

    with pytest.raises(gate_mod.StageFailed) as exc:  # R9: a held close-out is a stop
        gate_mod.stage_8(gate)

    assert exc.value.code == 1
    assert HELD_REASON in exc.value.why and HELD_COMMAND in exc.value.why
    assert 8 not in _host(ops_root).stages()  # a rerun closes out once it clears
    text = "\n".join([*said, exc.value.why])
    assert HELD_REASON in text and HELD_COMMAND in text  # each step and its command
    assert "closed out" not in text
    assert not [c for c in forge.calls if c[0] == "pr_create"]


def test_fr_ops_gate_exits_non_zero_when_the_close_out_is_held(
    ops_root: Path,  # noqa: F811
    placed,  # type: ignore[no-untyped-def]  # noqa: F811
    walker_env: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Review p8-r2: the whole walk (`run`, whose `code` is `fr ops gate`'s exit) stops
    non-zero on a held close-out, naming each held step and the command that records it."""
    from fr.ops import gate as gate_mod

    from tests.unit.test_ops_gate import FakeForge, _gate, _record_stages
    from tests.unit.test_ops_gate_quiet_writes import _quiet

    _record_stages(ops_root, 1, 2, 3, 4, 5, 6, 7)
    gate, host, tree, forge, _, said = _gate(ops_root, up=True, forge=FakeForge(state="MERGED"))
    _quiet(gate, ops_root)
    monkeypatch.setattr(gate_mod, "held_after_last_devops", lambda g: [])
    monkeypatch.setattr(gate_mod, "walk_instances", lambda g: ())
    monkeypatch.setattr(gate_mod.placement_writes, "require_clean", lambda co: None)
    _held_close_out(gate)

    result = gate_mod.run(gate)

    assert not result.ok and result.code == 1 and result.failed == 8
    text = "\n".join(said)
    assert HELD_REASON in text and HELD_COMMAND in text
    assert "closed out" not in text


def test_the_tester_walker_that_passes_the_last_instance_closes_the_feature_out(
    ops_root: Path,  # noqa: F811
    placed,  # type: ignore[no-untyped-def]  # noqa: F811
    walker_env: None,
) -> None:
    from fr.tester import gate as tg

    from tests.unit.test_ops_gate_quiet_writes import _product_writes, _tester_quiet

    gate, tree, forge = _tester_quiet(ops_root, ["gate:tester-passed"])
    calls = _closes(gate)
    result = tg._publish(gate, tree, "tester")
    assert result.ok, result.why
    assert calls == [(Path(tree.path), "feat/x")]
    assert _closeout_calls(tree) == [] and _archive_calls(tree) == []
    assert _product_writes(tree) == []  # chore/archive-x is never committed or pushed
    assert not forge.open_prs
    assert placed.commits and placed.pushes == 1  # outcomes on fr, then the close-out


def test_a_tester_walker_before_the_last_instance_does_not_close_out(
    ops_root: Path,  # noqa: F811
    placed,  # type: ignore[no-untyped-def]  # noqa: F811
    walker_env: None,
) -> None:
    from fr.tester import gate as tg

    from tests.unit.test_ops_gate_quiet_writes import _tester_quiet

    gate, tree, forge = _tester_quiet(ops_root, ["gate:tester-passed", "gate:ops-post"])
    calls = _closes(gate)
    tg._publish(gate, tree, "tester")
    assert calls == [] and _closeout_calls(tree) == [] and _archive_calls(tree) == []


def test_a_held_close_out_leaves_the_tester_instance_unfinished(
    ops_root: Path,  # noqa: F811
    placed,  # type: ignore[no-untyped-def]  # noqa: F811
    walker_env: None,
) -> None:
    from fr.tester import gate as tg

    from tests.unit.test_ops_gate_quiet_writes import _tester_quiet

    gate, tree, forge = _tester_quiet(ops_root, ["gate:tester-passed"])
    _held_close_out(gate)
    result = tg._publish(gate, tree, "tester")
    assert not result.ok and result.code == 1
    assert HELD_REASON in (result.why or "") and HELD_COMMAND in (result.why or "")
    assert "closed out" not in (result.why or "")
    assert "tester" not in gate.tester.finished()
    assert not forge.open_prs


def test_quiet_finds_the_run_from_a_clone_with_no_fr_worktree_yet(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Gates-and-queue R29f (found by the walk of finding 94e8da04ce0a): the post-merge unit
    runs on a host with none of the pre-merge unit's state, so a fresh clone, whose `fr`
    worktree does not exist yet, finds the run on `origin/fr` (the worktree is made from it)."""
    root, fr_wt = quiet_base(tmp_path)
    _put(fr_wt, "x", _state(), "feat/x")
    git(fr_wt, "add", "-A")
    git(fr_wt, "-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-qm", "run")
    git(fr_wt, "push", "-q", "origin", "fr")
    origin = git(root, "remote", "get-url", "origin").strip()
    clone = tmp_path / "second"
    git(tmp_path, "clone", "-q", origin, str(clone))
    monkeypatch.setenv("HOME", str(tmp_path / "home-2"))
    (tmp_path / "home-2").mkdir()
    assert not quiet.worktree_path(clone).exists()

    found = ops_placement.locate_run(clone, "run-1", None)
    assert (found.placement, found.feature_branch) == ("quiet", "feat/x")
    assert found.path.is_file()

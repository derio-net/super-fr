"""The gate stages' writes under quiet and stealth (spec 2026-12-01-gate-blockers-shared R14).

Every write path of both walkers is driven under a quiet target with `test_ops_gate`'s fakes:
the product ops branch is never committed or pushed and no housekeeping PR is opened; the
evidence goes through the placement's own commit and push (`fr.ops.placement_writes`,
recorded here). The placement's commit itself is exercised against a real git checkout.
"""

from __future__ import annotations

import dataclasses
from pathlib import Path
from typing import Any

import pytest
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.ops import gate as gate_mod
from fr.ops import placement as ops_placement
from fr.ops import placement_writes
from fr.ops.gate import Gate, StageFailed

from tests.unit.settings_repo import git
from tests.unit.test_ops_gate import (
    PLAN,
    PRIMARY,
    FakeForge,
    FakeTree,
    _gate,
    _host,
    _record_stages,
)
from tests.unit.test_ops_gate import ops_root as ops_root  # noqa: F401 — the fixture

FEATURE, OTHER = "features/2026-12/x", "features/2026-12/y"
CLAIM = (
    "fr_schema: 1\nbranch: feat/x\nformerly:\n  spec: 2026-10-22-s\n  plans: {p: p}\n"
    "  runs: {x: run-1}\n"
)
"""Feature x, whose spec, plan and run still go by the names the stage's fakes give them."""


@pytest.fixture(autouse=True)
def _host_worktree(monkeypatch: pytest.MonkeyPatch) -> None:
    """The gate stages run under quiet only in a host worktree (review p5-r1)."""
    monkeypatch.setenv("FR_ISOLATION_TARGET", "worktree")


@dataclasses.dataclass
class Placed:
    """What the placement's own writes were asked to do."""

    commits: list[str] = dataclasses.field(default_factory=list)
    pushes: int = 0
    co: Any = None
    closes: list[tuple[Path, str, int]] = dataclasses.field(default_factory=list)
    """Each in-process close-out asked (review p8-r1): root, feature, pushes before it."""


@pytest.fixture
def placed(ops_root: Path, monkeypatch: pytest.MonkeyPatch) -> Placed:  # noqa: F811
    """A quiet target's artifact checkout (a stand-in: its git is never asked), and the
    placement's commit and push recorded instead of run."""
    out = Placed(co=ops_placement.ArtifactCheckout(ops_root, FEATURE))
    monkeypatch.setattr(ops_placement, "artifact_checkout", lambda g: out.co)
    monkeypatch.setattr(ops_placement, "reuse_problem", lambda t, b: None)

    def commit(gate: Gate, tree: Any, co: Any, message: str) -> None:
        out.commits.append(message)

    def push(gate: Gate, tree: Any, co: Any) -> None:
        out.pushes += 1

    def close_out(root: Path, feature: str) -> Any:
        from fr.closeout import CloseOut

        out.closes.append((Path(root), feature, out.pushes))
        return CloseOut(state="closed", feature="2026-12-x", merged="a" * 40, commit="b" * 40)

    monkeypatch.setattr(placement_writes, "commit_evidence", commit)
    monkeypatch.setattr(placement_writes, "push_placement", push)
    monkeypatch.setattr(placement_writes, "close_out_in_process", close_out)
    return out


def _feature_root(ops_root: Path) -> Path:  # noqa: F811
    """The run's feature root beside the product workspace: the plan lives there only."""
    import shutil

    feature = ops_root.parent / "features/feat__x"
    if not (feature / PLAN).is_dir():
        shutil.copytree(ops_root / PLAN, feature / PLAN)
    return feature


def _quiet(gate: Gate, ops_root: Path, *, move_plan: bool = True) -> Gate:  # noqa: F811
    import shutil

    feature = _feature_root(ops_root)
    if move_plan and (ops_root / PLAN).is_dir():
        shutil.rmtree(ops_root / PLAN)  # under quiet the product holds no plan
    gate.target = dataclasses.replace(
        gate.target, placement="quiet", owner_branch="feat/x", feature_root=feature
    )
    return gate


def _product_writes(tree: FakeTree) -> list[tuple[str, Any]]:
    return [c for c in tree.calls if c[0] in ("commit", "push", "rebase")]


# --------------------------------------------------------------- Gate.finish / publish


@pytest.mark.parametrize(("n", "pushes"), [(1, 0), (2, 0), (3, 1), (8, 1)])
def test_finish_commits_through_the_placement_and_never_the_ops_branch(
    ops_root: Path,  # noqa: F811
    placed: Placed,
    n: int,
    pushes: int,
) -> None:
    gate, host, tree, *_ = _gate(ops_root, up=True)
    _quiet(gate, ops_root)
    gate.finish(tree, n, "body")
    assert _product_writes(tree) == []  # no product commit, no push of the ops branch
    assert len(placed.commits) == 1 and f"DevOps stage {n}" in placed.commits[0]
    assert placed.pushes == pushes  # FIRST_PUSHED_STAGE holds for the artifact branch too
    assert n in _host(ops_root).stages()
    journal = (ops_root / f"{ARTIFACT_ROOT}/journals/plans/p.md").read_text()
    assert f"gate-stage-{n}" in journal  # the audit entry is still written


def test_finish_under_repo_still_commits_and_pushes_the_ops_branch(
    ops_root: Path,  # noqa: F811
    placed: Placed,
) -> None:
    gate, host, tree, *_ = _gate(ops_root, up=True)
    placed.co = None  # repo placement: no artifact checkout
    gate.finish(tree, 3, "body")
    assert [c[0] for c in _product_writes(tree)] == ["commit", "push"]
    assert placed.commits == [] and placed.pushes == 0


def test_a_failed_placement_push_leaves_the_stage_unrecorded(
    ops_root: Path,  # noqa: F811
    placed: Placed,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    gate, host, tree, *_ = _gate(ops_root, up=True)
    _quiet(gate, ops_root)

    def refused(*_a: object) -> None:
        raise RuntimeError("fr: rejected")

    monkeypatch.setattr(placement_writes, "push_placement", refused)
    with pytest.raises(StageFailed) as caught:
        gate.finish(tree, 4, "body")
    assert "rejected" in caught.value.why and "artifact branch" in caught.value.why
    assert 4 not in _host(ops_root).stages()


def test_publish_pushes_the_placement_and_no_lease(
    ops_root: Path,  # noqa: F811
    placed: Placed,
) -> None:
    gate, host, tree, *_ = _gate(ops_root, up=True)
    _quiet(gate, ops_root)
    gate.publish(tree)
    assert placed.pushes == 1
    assert tree.leases == [] and gate.state.pushed() is None


# ------------------------------------------------------------------------- stage 3


def test_stage_3_resets_the_ops_branch_and_never_rebases(
    ops_root: Path,  # noqa: F811
    placed: Placed,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _record_stages(ops_root, 1, 2)
    # the stand-in checkout has no git to read the pin from; the plan has a pre-merge op
    # (the pin read itself: test_ops_gap_quiet_fold, review p3-r10)
    monkeypatch.setattr(gate_mod, "_has_pre_merge_op_at_pin", lambda g, t: True)
    gate, host, tree, *_ = _gate(ops_root, up=True, forge=FakeForge(state="MERGED"))
    _quiet(gate, ops_root)
    gate_mod.stage_3(gate)
    assert ("reset", "origin/main") in tree.calls
    assert _product_writes(tree) == []
    assert 3 in _host(ops_root).stages()


def test_stage_3_names_a_failed_reset(
    ops_root: Path,  # noqa: F811
    placed: Placed,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _record_stages(ops_root, 1, 2)
    # the stand-in checkout has no git to read the pin from; the plan has a pre-merge op
    # (the pin read itself: test_ops_gap_quiet_fold, review p3-r10)
    monkeypatch.setattr(gate_mod, "_has_pre_merge_op_at_pin", lambda g, t: True)
    gate, host, tree, *_ = _gate(ops_root, up=True, forge=FakeForge(state="MERGED"))
    _quiet(gate, ops_root)
    tree.reset_error = "local changes would be overwritten"
    with pytest.raises(StageFailed) as caught:
        gate_mod.stage_3(gate)
    assert "local changes" in caught.value.why and "chore/ops-p" in caught.value.why
    assert 3 not in _host(ops_root).stages()


# ------------------------------------------------------------------------- stage 8


def _hk() -> gate_mod.Housekeeping:
    return gate_mod.Housekeeping("ops", "t", "The DevOps stage", "e", "fr ops gate --yes")


def test_the_archive_records_the_merge_and_opens_no_pr(
    ops_root: Path,  # noqa: F811
    placed: Placed,
) -> None:
    gate, host, tree, forge, _, said = _gate(ops_root, up=True, forge=FakeForge(state="MERGED"))
    _quiet(gate, ops_root)
    held = gate_mod.archive_and_publish(gate, tree, _hk(), open_when_held=True)
    assert held == []  # the plan directory is not checked: it stays in place
    # spec 2026-12-03 R8: the close-out records the merge, in process; no `fr archive`
    assert not [
        c for c in tree.calls if c[0] == "fr" and c[1][0][:1] in (["archive"], ["closeout"])
    ]
    assert placed.closes == [(Path(tree.path), "feat/x", 1)]  # after the evidence's push
    assert not [c for c in forge.calls if c[0] == "pr_create"]
    assert _product_writes(tree) == []
    assert placed.commits and placed.pushes == 1  # evidence first, then the placement's push
    assert any("no housekeeping PR" in line for line in said)


def test_a_failed_archive_is_the_stages_failure(
    ops_root: Path,  # noqa: F811
    placed: Placed,
) -> None:
    gate, host, tree, *_ = _gate(ops_root, up=True, forge=FakeForge(state="MERGED"))
    _quiet(gate, ops_root)
    from fr.closeout import CloseOutRefused

    def refused(root: Path, feature: str) -> Any:
        raise CloseOutRefused("the fr branch cannot be read")

    gate.close_out = refused  # type: ignore[method-assign]
    with pytest.raises(StageFailed, match="close-out of feat/x was refused") as exc:
        gate_mod.archive_and_publish(gate, tree, _hk(), open_when_held=True)
    assert exc.value.code == 2
    assert placed.pushes == 1  # the evidence was pushed first: the close-out reads it there


def test_stage_8_under_quiet_records_the_stage_with_no_housekeeping_pr(
    ops_root: Path,  # noqa: F811
    placed: Placed,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _record_stages(ops_root, 1, 2, 3, 4, 5, 6, 7)
    gate, host, tree, forge, _, said = _gate(ops_root, up=True, forge=FakeForge(state="MERGED"))
    _quiet(gate, ops_root)
    tree.fr_archive_moves = False
    monkeypatch.setattr(gate_mod, "held_after_last_devops", lambda g: [])
    gate_mod.stage_8(gate)
    assert 8 in _host(ops_root).stages()
    assert not [c for c in forge.calls if c[0] == "pr_create"]
    assert _product_writes(tree) == []
    assert any("no housekeeping PR" in line for line in said)


# ---------------------------------------------------------------- the tester walker


def _tester_quiet(ops_root: Path, labels: list[str]) -> tuple[Any, Any, Any]:  # noqa: F811
    from tests.unit.test_tester_gate import _setup

    gate, host, tree, forge, _, _ = _setup(ops_root, labels=labels)
    gate.target = dataclasses.replace(
        gate.target, placement="quiet", owner_branch="feat/x", feature_root=ops_root
    )
    gate.passed_here.add("tester")
    tree.fr_archive_moves = False
    return gate, tree, forge


def test_the_tester_walkers_last_publish_archives_through_the_placement(
    ops_root: Path,  # noqa: F811
    placed: Placed,
) -> None:
    from fr.tester import gate as tg

    gate, tree, forge = _tester_quiet(ops_root, ["gate:tester-passed"])
    result = tg._publish(gate, tree, "tester")
    assert result.ok, result.why
    assert _product_writes(tree) == []
    assert placed.closes == [(Path(tree.path), "feat/x", 1)]  # spec 2026-12-03 R8, in process
    assert not forge.open_prs
    assert placed.commits and placed.pushes == 1


def test_the_tester_walkers_publish_before_the_last_pushes_only_the_placement(
    ops_root: Path,  # noqa: F811
    placed: Placed,
) -> None:
    from fr.tester import gate as tg

    gate, tree, forge = _tester_quiet(ops_root, ["gate:tester-passed", "gate:ops-post"])
    tg._publish(gate, tree, "tester")
    assert _product_writes(tree) == []
    assert not [c for c in tree.calls if c[0] == "fr" and c[1][0][:1] == ["archive"]]
    assert placed.commits and placed.pushes == 1


# ------------------------------------------------------- the guard is gone (R14, R17)


def test_the_ops_engine_no_longer_refuses_a_stage_outside_repo(
    ops_root: Path,  # noqa: F811
    placed: Placed,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    gate, host, tree, forge, _, said = _gate(ops_root)
    _quiet(gate, ops_root)
    monkeypatch.setattr(ops_placement, "ensure_pin", lambda g, fresh: None)
    monkeypatch.setattr(placement_writes, "require_clean", lambda co: None)
    result = gate_mod.run(gate)
    assert "does not yet publish" not in (result.why or "")
    assert host.calls  # the stage ran


# --------------------------------------------- the placement's commit (real git)


def _artifact_repo(tmp_path: Path) -> Path:
    repo = tmp_path / "fr-wt"
    git(tmp_path, "init", "-q", "-b", "fr", str(repo))
    for where, claim in {FEATURE: CLAIM, OTHER: "fr_schema: 1\nbranch: feat/y\n"}.items():
        (repo / where).mkdir(parents=True)
        (repo / where / "feature.yaml").write_text(claim)
    git(repo, "add", "-A")
    git(repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "seed")
    return repo


def _stage_gate() -> Any:
    from types import SimpleNamespace

    from tests.unit.test_ops_gate import _state

    return SimpleNamespace(target=SimpleNamespace(slug="p", run=_state(), evidence=("plan", "p")))


SPEC_JOURNAL = f"{FEATURE}/spec-journal.md"
PLAN_JOURNAL = f"{FEATURE}/plans/p/journal.md"
FRAGMENT = f"{FEATURE}/acceptance.yaml"


def _write(repo: Path, rel: str, text: str = "x\n") -> None:
    (repo / rel).parent.mkdir(parents=True, exist_ok=True)
    (repo / rel).write_text(text)


def _record_commits(monkeypatch: pytest.MonkeyPatch) -> list[tuple[Path, list[Path], str]]:
    from fr.artifacts.commit import CommitOutcome

    asked: list[tuple[Path, list[Path], str]] = []

    def commit_records(
        root: Path, paths: list[Path], message: str, *, quiet: bool
    ) -> CommitOutcome:
        asked.append((root, list(paths), message))
        return CommitOutcome(committed=True, reason="")

    monkeypatch.setattr("fr.records_commit.commit_records", commit_records)
    return asked


def test_commit_evidence_commits_only_the_stages_own_paths(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = _artifact_repo(tmp_path)
    for rel in (PLAN_JOURNAL, SPEC_JOURNAL, FRAGMENT):
        _write(repo, rel)
    _write(repo, f"{OTHER}/feature.yaml", "another feature's edit\n")  # not this feature
    asked = _record_commits(monkeypatch)
    co = ops_placement.ArtifactCheckout(repo, FEATURE)
    placement_writes.commit_evidence(_stage_gate(), FakeTree(tmp_path / "ws"), co, "chore(ops): x")
    ((root, paths, message),) = asked
    assert root == tmp_path / "ws"  # the workspace: its commit seam routes to the placement
    assert sorted(p.relative_to(repo).as_posix() for p in paths) == sorted(
        [PLAN_JOURNAL, SPEC_JOURNAL, FRAGMENT]
    )
    assert message == "chore(ops): x"


@pytest.mark.parametrize(
    "stray",
    [f"{FEATURE}/feature.yaml", f"{FEATURE}/notes.md", f"{FEATURE}/plans/p/ops.yaml"],
)
def test_a_stray_uncommitted_file_under_the_feature_root_refuses_and_commits_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, stray: str
) -> None:
    repo = _artifact_repo(tmp_path)
    _write(repo, PLAN_JOURNAL)
    _write(repo, stray, (CLAIM if stray.endswith("feature.yaml") else "") + "# laundered\n")
    asked = _record_commits(monkeypatch)
    co = ops_placement.ArtifactCheckout(repo, FEATURE)
    with pytest.raises(StageFailed) as caught:
        placement_writes.commit_evidence(_stage_gate(), FakeTree(tmp_path), co, "m")
    assert caught.value.code == 2 and stray in caught.value.why
    assert asked == []


def test_commit_evidence_with_nothing_written_commits_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = _artifact_repo(tmp_path)

    def never(*_a: object, **_k: object) -> None:
        raise AssertionError("committed with nothing to commit")

    monkeypatch.setattr("fr.records_commit.commit_records", never)
    co = ops_placement.ArtifactCheckout(repo, FEATURE)
    placement_writes.commit_evidence(_stage_gate(), FakeTree(tmp_path), co, "m")


def test_a_refused_placement_commit_refuses(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.artifacts.commit import CommitOutcome

    repo = _artifact_repo(tmp_path)
    _write(repo, PLAN_JOURNAL)
    monkeypatch.setattr(
        "fr.records_commit.commit_records",
        lambda *a, **k: CommitOutcome(committed=False, reason="refusing to commit: dirty"),
    )
    co = ops_placement.ArtifactCheckout(repo, FEATURE)
    with pytest.raises(StageFailed, match="refusing to commit: dirty"):
        placement_writes.commit_evidence(_stage_gate(), FakeTree(tmp_path), co, "m")


def test_a_stage_starts_only_on_a_clean_feature_root(tmp_path: Path) -> None:
    """Anything uncommitted under the feature root before the stage runs was written by
    someone else: the stage refuses, naming it, rather than commit it later as its own."""
    repo = _artifact_repo(tmp_path)
    co = ops_placement.ArtifactCheckout(repo, FEATURE)
    placement_writes.require_clean(co)
    _write(repo, PLAN_JOURNAL)
    with pytest.raises(StageFailed) as caught:
        placement_writes.require_clean(co)
    assert caught.value.code == 2 and PLAN_JOURNAL in caught.value.why


def test_every_stage_checks_the_feature_root_before_it_acts(
    ops_root: Path,  # noqa: F811
    placed: Placed,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    gate, *_ = _gate(ops_root)
    _quiet(gate, ops_root)
    order: list[str] = []
    monkeypatch.setattr(placement_writes, "require_clean", lambda co: order.append("clean"))
    stage = gate_mod.Stage(9, "x", "x", lambda g, r: False, lambda g: order.append("act"))
    gate_mod._act(gate, stage)
    assert order == ["clean", "act"]


def test_the_tester_walk_checks_the_feature_root_before_it_reads(
    ops_root: Path,  # noqa: F811
    placed: Placed,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from fr.tester import gate as tg

    gate, tree, forge = _tester_quiet(ops_root, ["gate:tester"])

    def dirty(co: object) -> None:
        raise StageFailed("uncommitted: x", code=2)

    monkeypatch.setattr(placement_writes, "require_clean", dirty)
    result = tg.run(gate)
    assert result.code == 2 and "uncommitted: x" in result.why


# ------------------------------------- the ops calls name the plan the stage reads


def test_every_ops_call_under_quiet_names_the_absolute_plan_dir(
    ops_root: Path,  # noqa: F811
    placed: Placed,
) -> None:
    gate, host, tree, *_ = _gate(ops_root, up=True)
    _quiet(gate, ops_root)
    plan = str(_feature_root(ops_root) / PLAN)
    gate.trust(tree)
    gate_mod._status_rows(gate, "pre-merge")
    host.live.update(pre="OPEN", mut="DONE")
    gate.prompt.confirms = [True] * 4  # type: ignore[attr-defined]
    with pytest.raises(StageFailed):
        gate_mod.apply_phase(gate, "pre-merge")  # the fake applies `pre` and stops later
    trust = [c[1][0] for c in tree.calls if c[0] == "fr" and c[1][0][:2] == ["ops", "trust"]]
    assert trust and all(a[a.index("--plan") + 1] == plan for a in trust)
    ops_calls = [a for a, _ in host.calls if a[:2] == ["isolation", "exec"] and "ops" in a]
    assert ops_calls
    for argv in ops_calls:
        assert argv[argv.index("--plan") + 1] == plan, argv


def test_the_records_are_pushed_before_each_op_runs_under_quiet(
    ops_root: Path,  # noqa: F811
    placed: Placed,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Spec 2026-12-12-fr-branch-layout R19: an op may convert the branch, which refuses over
    commits that its remote lacks."""
    gate, host, *_ = _gate(ops_root, up=True)
    _quiet(gate, ops_root, move_plan=False)
    monkeypatch.setattr(gate_mod, "_excluded", lambda gate, tree: lambda op: frozenset())
    seen: list[tuple[int, int]] = []
    real = host.fr

    def fr(args: Any, *, terminal: bool = False) -> Any:
        if "apply" in args:
            seen.append((len(placed.commits), placed.pushes))
        return real(args, terminal=terminal)

    monkeypatch.setattr(host, "fr", fr)
    gate_mod.apply_phase(gate, "pre-merge")
    assert seen == [(n, n) for n in range(1, len(seen) + 1)] and seen


def test_the_ops_calls_under_repo_still_name_the_relative_plan(
    ops_root: Path,  # noqa: F811
) -> None:
    gate, host, tree, *_ = _gate(ops_root, up=True)
    gate_mod._status_rows(gate, "pre-merge")
    (argv,) = [a for a, _ in host.calls if a[:2] == ["isolation", "exec"]]
    assert argv[argv.index("--plan") + 1] == PLAN
    assert str(PRIMARY) in argv


def test_a_plan_the_product_workspace_also_holds_refuses_under_quiet(
    ops_root: Path,  # noqa: F811
    placed: Placed,
) -> None:
    gate, host, tree, *_ = _gate(ops_root, up=True)
    _quiet(gate, ops_root, move_plan=False)  # the product still carries docs/…/plans/p
    # ... and its copy differs from the feature root's: two plans, so the stage refuses (a
    # byte-equal copy is the same plan: tests/unit/test_ops_gate_plan_dir_quiet.py)
    ops_yaml = ops_root / PLAN / "ops.yaml"
    ops_yaml.write_text(ops_yaml.read_text() + "\n# changed on the product branch\n")
    with pytest.raises(StageFailed) as caught:
        gate.trust(tree)
    assert caught.value.code == 2 and PLAN in caught.value.why
    assert not [c for c in tree.calls if c[0] == "fr"]


@pytest.mark.parametrize(("placement", "pushed"), [("quiet", True), ("stealth", False)])
def test_push_placement_pushes_fr_alone_under_quiet(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, placement: str, pushed: bool
) -> None:
    calls: list[tuple[Any, ...]] = []

    def atomic_push(
        root: Path, fr_root: Path, remote: str, branch: str, *, code: bool
    ) -> list[str]:
        calls.append((fr_root, remote, code))
        return ["fr"]

    monkeypatch.setattr("fr.git_policy.push.atomic_push", atomic_push)
    co = ops_placement.ArtifactCheckout(tmp_path, FEATURE)
    target = dataclasses.make_dataclass("T", [("placement", str)])(placement)
    gate = dataclasses.make_dataclass("G", [("target", Any)])(target)
    placement_writes.push_placement(gate, FakeTree(tmp_path), co)  # type: ignore[arg-type]
    # stealth: the tracking clone's own commit pushed already, fatal on failure (R24)
    assert calls == ([(tmp_path, "origin", False)] if pushed else [])


def test_the_preview_says_where_a_quiet_runs_writes_go(
    ops_root: Path,  # noqa: F811
    placed: Placed,
) -> None:
    gate, *_ = _gate(ops_root)
    _quiet(gate, ops_root)
    lines = gate_mod.preview(gate)
    assert any("under placement quiet" in ln and "no housekeeping PR" in ln for ln in lines)
    gate, *_ = _gate(ops_root)
    assert not any("under placement" in ln for ln in gate_mod.preview(gate))


def test_an_uncommitted_walk_in_another_features_fragment_refuses_the_stage_start(
    tmp_path: Path,
) -> None:
    """l-security-r1: the pin's walks are read from every feature's fragments, so the
    clean-start check covers them all, not only the run's feature root."""
    repo = _artifact_repo(tmp_path)
    other = f"{OTHER}/acceptance.yaml"
    _write(repo, other, "rows: []\n")
    co = ops_placement.ArtifactCheckout(repo, FEATURE)
    with pytest.raises(StageFailed) as caught:
        placement_writes.require_clean(co)
    assert caught.value.code == 2 and other in caught.value.why


def test_another_features_uncommitted_non_fragment_file_is_not_the_stages_concern(
    tmp_path: Path,
) -> None:
    repo = _artifact_repo(tmp_path)
    _write(repo, f"{OTHER}/feature.yaml", "fr_schema: 1\nbranch: feat/z\n")
    placement_writes.require_clean(ops_placement.ArtifactCheckout(repo, FEATURE))


def test_finish_keeps_a_refusals_exit_code(
    ops_root: Path,  # noqa: F811
    placed: Placed,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """l-errors-r1: a stray-file refusal (exit 2) stays exit 2 through Gate.finish."""
    gate, host, tree, *_ = _gate(ops_root, up=True)
    _quiet(gate, ops_root)

    def refused(*_a: object) -> None:
        raise StageFailed("uncommitted files the stage does not write (x)", code=2)

    monkeypatch.setattr(placement_writes, "commit_evidence", refused)
    with pytest.raises(StageFailed) as caught:
        gate.finish(tree, 4, "body")
    assert caught.value.code == 2 and "does not write" in caught.value.why


def _workspace_lookup_breaks(host: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    def broken(branch: str) -> None:
        raise ValueError("state file unreadable")

    monkeypatch.setattr(host, "workspace", broken)


def test_a_failed_workspace_lookup_never_replaces_a_stages_own_stop(
    ops_root: Path,  # noqa: F811
    placed: Placed,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """l-errors-r2: keep_partial is best effort, its workspace lookup included."""
    gate, host, *_ = _gate(ops_root)
    _quiet(gate, ops_root)
    monkeypatch.setattr(placement_writes, "require_clean", lambda co: None)
    _workspace_lookup_breaks(host, monkeypatch)

    def act(g: Gate) -> None:
        raise StageFailed("the stage's own stop", code=1)

    with pytest.raises(StageFailed, match="the stage's own stop"):
        gate_mod._act(gate, gate_mod.Stage(9, "x", "x", lambda g, r: False, act))


def test_a_failed_workspace_lookup_never_replaces_a_walks_result(
    ops_root: Path,  # noqa: F811
    placed: Placed,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from fr.tester import gate as tg

    gate, tree, forge = _tester_quiet(ops_root, ["gate:tester"])
    monkeypatch.setattr(placement_writes, "require_clean", lambda co: None)
    monkeypatch.setattr(tg, "_walk", lambda g: gate_mod.GateResult(True, (7,)))
    _workspace_lookup_breaks(gate.host, monkeypatch)
    result = tg._run(gate)
    assert result.ok


def test_the_clean_start_refusal_names_an_earlier_failed_keep(tmp_path: Path) -> None:
    repo = _artifact_repo(tmp_path)
    _write(repo, PLAN_JOURNAL)
    with pytest.raises(StageFailed, match="earlier stop"):
        placement_writes.require_clean(ops_placement.ArtifactCheckout(repo, FEATURE))


# ------------------------------- operator text names where evidence is (l-docs-accuracy-r3)


def test_the_evidence_place_follows_the_placement(
    ops_root: Path,  # noqa: F811
    placed: Placed,
) -> None:
    gate, *_ = _gate(ops_root)
    assert gate.evidence_where == "chore/ops-p"
    _quiet(gate, ops_root)
    assert gate.evidence_where == "the artifact branch"


def test_stage_6_pass_notes_name_the_artifact_branch_under_quiet(
    ops_root: Path,  # noqa: F811
    placed: Placed,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    gate, host, tree, *_ = _gate(ops_root, up=True)
    _quiet(gate, ops_root)
    for name, value in (("_refresh", None), ("_pass_labelled", False), ("_say_owed", [])):
        monkeypatch.setattr(gate_mod, name, lambda *a, _v=value, **k: _v)
    monkeypatch.setattr(gate_mod, "tester_steps", lambda *a, **k: [])
    gate.instance = "ops-post"
    tree.gate_pass_code = 0  # the pass succeeds: its argv is the point
    gate_mod.stage_6(gate)
    (args,) = [c[1][0] for c in tree.calls if c[0] == "fr" and c[1][0][:2] == ["gate", "pass"]]
    notes = args[args.index("--notes") + 1]
    assert "recorded on the artifact branch" in notes and "chore/ops-p" not in notes


def test_the_tester_walkers_messages_name_the_artifact_branch_under_quiet(
    ops_root: Path,  # noqa: F811
    placed: Placed,
) -> None:
    from fr.tester import gate as tg

    gate, tree, forge = _tester_quiet(ops_root, ["gate:tester-passed", "gate:ops-post"])
    said: list[str] = []
    gate.say = said.append
    tg._publish(gate, tree, "tester")
    line = next(x for x in said if "passed and pushed" in x)
    assert "pushed to the artifact branch" in line and "chore/ops-p" not in line

"""The stages' refresh under quiet and stealth (spec 2026-12-01-gate-blockers-shared R15).

The artifact checkout is a REAL clone of a local bare origin on branch `fr`; a second clone
(`seed`) pushes what lands on the artifact branch meanwhile. The gate's other ports are
`test_ops_gate`'s fakes, whose `show` refuses any ref but the PR head: a refresh that read the
product tree for an artifact commit fails loudly.
"""

from __future__ import annotations

import dataclasses
from pathlib import Path

import pytest
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.journal.model import JournalEntry, append_journal_entry
from fr.ops import gate as gate_mod
from fr.ops import placement as ops_placement
from fr.ops.gate import HostGateState, Restart, StageFailed
from fr.ops.refresh import refresh

from tests.unit.settings_repo import git
from tests.unit.test_ops_gate import OPS, PLAN, FakePrompt, _gate
from tests.unit.test_ops_gate import ops_root as ops_root  # noqa: F401 — the fixture
from tests.unit.test_ops_gate_quiet import _home as _home  # noqa: F401 — HOME per test

FEATURE, OTHER = "features/2026-12/x", "features/2026-12/y"
CLAIM = (
    "fr_schema: 1\nbranch: feat/x\nformerly:\n  spec: 2026-10-22-s\n  plans: {p: p}\n"
    "  runs: {x: run-1}\n"
)
"""Feature x, whose spec, plan and run still go by the names the stage's fakes give them."""
SPEC_TEXT = "# S\n\n## Test Plan\n\n- [devops] walk the stage\n"


def _commit(repo: Path, files: dict[str, str], message: str = "c") -> str:
    for rel, text in files.items():
        path = repo / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", message)
    return git(repo, "rev-parse", "HEAD").strip()


def _push(repo: Path) -> None:
    git(repo, "push", "-q", "origin", "fr")


@pytest.fixture
def quiet(
    tmp_path: Path,
    ops_root: Path,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> tuple[gate_mod.Gate, object, Path, Path, str]:
    """(the gate at stage 5, its fake ops workspace, the seed clone, the artifact
    checkout, the pin): the run's plan and spec on the artifact branch, pinned."""
    origin = tmp_path / "origin.git"
    git(tmp_path, "init", "-q", "--bare", "-b", "fr", str(origin))
    seed = tmp_path / "seed"
    git(tmp_path, "clone", "-q", str(origin), str(seed))
    git(seed, "checkout", "-q", "-b", "fr")
    _commit(
        seed,
        {
            f"{FEATURE}/feature.yaml": CLAIM,
            f"{FEATURE}/plans/p/ops.yaml": OPS,
            f"{FEATURE}/spec.md": SPEC_TEXT,
        },
    )
    _push(seed)
    checkout = tmp_path / "fr-wt"
    git(tmp_path, "clone", "-q", "-b", "fr", str(origin), str(checkout))
    pin = git(checkout, "rev-parse", "HEAD").strip()
    import shutil

    shutil.rmtree(ops_root / PLAN)  # under quiet the product workspace holds no plan
    gate, host, tree, *_ = _gate(ops_root, up=True, prompt=FakePrompt(confirms=[True]))
    steps = gate.target.run.steps
    emitted = {"spec": f"{ARTIFACT_ROOT}/specs/2026-12-x.md"}  # what a reader of its cursor gets
    emitter = steps["brainstorm"].model_copy(update={"emitted": emitted})
    run = gate.target.run.model_copy(update={"steps": {**steps, "brainstorm": emitter}})
    gate.target = dataclasses.replace(
        gate.target,
        run=run,
        placement="quiet",
        owner_branch="feat/x",
        feature_root=checkout / FEATURE,
    )
    gate.state.set_artifact_pin(pin)
    gate.state.set_artifact_seen(pin)
    monkeypatch.setattr(ops_placement, "reuse_problem", lambda t, b: None)
    return gate, tree, seed, checkout, pin


def _changed_op(seed: Path) -> str:
    sha = _commit(
        seed, {f"{FEATURE}/plans/p/ops.yaml": OPS.replace("summary: after merge", "summary: v2")}
    )
    _push(seed)
    return sha


def _product_writes(tree: object) -> list[object]:
    return [c for c in tree.calls if c[0] in ("commit", "push", "merge", "rebase", "reset")]  # type: ignore[attr-defined]


def test_no_change_on_the_artifact_branch_continues_silently(quiet: tuple) -> None:  # type: ignore[type-arg]
    gate, tree, seed, checkout, pin = quiet
    _commit(seed, {f"{OTHER}/spec.md": "# Y\n"})  # another feature's commit
    _push(seed)
    refresh(gate, tree, 5)
    assert gate.prompt.asked == []  # type: ignore[attr-defined]
    assert gate.state.artifact_seen() == pin
    assert _product_writes(tree) == []


def test_a_changed_op_asks_fast_forwards_and_reopens_it(quiet: tuple) -> None:  # type: ignore[type-arg]
    gate, tree, seed, checkout, pin = quiet
    tip = _changed_op(seed)
    with pytest.raises(Restart, match="back to stage 4"):
        refresh(gate, tree, 5)
    (asked,) = gate.prompt.asked  # type: ignore[attr-defined]
    assert "changed: post" in asked and "artifact branch" in asked
    assert git(checkout, "rev-parse", "HEAD").strip() == tip  # fast-forwarded
    assert gate.state.artifact_seen() == tip
    assert gate.state.artifact_pin() == pin  # the pin never moves
    assert gate.state.reopened()[0] == frozenset({"post"})
    assert 4 in gate.state.forgotten()
    assert _product_writes(tree) == []  # nothing merged into the product ops branch
    assert [c for c in tree.calls if c[0] == "fr" and c[1][0][:2] == ["ops", "trust"]]


def test_a_changed_test_plan_at_stage_6_goes_back_to_stage_5(quiet: tuple) -> None:  # type: ignore[type-arg]
    gate, tree, seed, checkout, pin = quiet
    tip = _commit(seed, {f"{FEATURE}/spec.md": SPEC_TEXT + "- [devops] and this\n"})
    _push(seed)
    with pytest.raises(Restart, match="Test Plan"):
        refresh(gate, tree, 6)
    assert gate.state.artifact_seen() == tip
    assert gate.state.reopened()[0] == frozenset()


def test_the_next_refresh_compares_from_the_confirmed_commit(quiet: tuple) -> None:  # type: ignore[type-arg]
    gate, tree, seed, checkout, pin = quiet
    _changed_op(seed)
    with pytest.raises(Restart):
        refresh(gate, tree, 5)
    gate.prompt = FakePrompt()  # nothing more is confirmed
    refresh(gate, tree, 5)  # the changed op is now what the stage saw: nothing asked
    assert gate.prompt.asked == []  # type: ignore[attr-defined]


def test_a_declined_update_moves_nothing(quiet: tuple) -> None:  # type: ignore[type-arg]
    gate, tree, seed, checkout, pin = quiet
    _changed_op(seed)
    gate.prompt = FakePrompt(confirms=[False])
    with pytest.raises(StageFailed, match="declined"):
        refresh(gate, tree, 5)
    assert git(checkout, "rev-parse", "HEAD").strip() == pin
    assert gate.state.artifact_seen() == pin
    assert gate.state.reopened()[0] == frozenset()


def test_an_update_that_cannot_fast_forward_leaves_it_pending(quiet: tuple) -> None:  # type: ignore[type-arg]
    gate, tree, seed, checkout, pin = quiet
    tip = _changed_op(seed)
    _commit(checkout, {f"{OTHER}/spec.md": "# Y\n"})  # a local commit origin lacks
    with pytest.raises(StageFailed) as caught:
        refresh(gate, tree, 5)
    assert caught.value.code == 2
    assert gate.state.artifact_seen() == pin
    assert gate.state.pending_merge() == tip
    assert gate.state.reopened()[0] == frozenset({"post"})  # reopened before the update


def test_a_pending_update_is_settled_through_the_artifact_checkout(quiet: tuple) -> None:  # type: ignore[type-arg]
    """Review p4-r7: the pending commit's plan journal is read from the artifact branch,
    never from the product tree (whose fake `show` refuses any ref but the PR head)."""
    gate, tree, seed, checkout, pin = quiet
    journal = seed / FEATURE / "plans/p/journal.md"
    journal.parent.mkdir(parents=True, exist_ok=True)
    append_journal_entry(
        journal,
        "p",
        JournalEntry(
            kind="op",
            scope="plan",
            id="op-post-1",
            created="2026-12-01T00:00:00+00:00",
            title="op post: done",
            body="x",
        ),  # fmt: skip
    )
    pending = _commit(seed, {})
    _push(seed)
    gate.state.set_reopened({"post"}, set())
    gate.state.set_pending_merge(pending)
    refresh(gate, tree, 5)
    assert gate.state.pending_merge() is None
    assert "op-post-1" in gate.state.reopened()[1]


def test_the_runbook_config_is_read_for_the_workspace_not_a_snapshot(
    quiet: tuple,  # type: ignore[type-arg]
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from fr.ops import load

    gate, tree, seed, checkout, pin = quiet
    _changed_op(seed)
    real = load.load_ops
    roots: list[Path] = []

    def load_ops(plan_dir: Path, repo_root: Path, **kw: object) -> object:
        roots.append(repo_root)
        return real(plan_dir, repo_root, **kw)  # type: ignore[arg-type]

    monkeypatch.setattr(load, "load_ops", load_ops)
    with pytest.raises(Restart):
        refresh(gate, tree, 5)
    assert roots and set(roots) == {tree.path}  # type: ignore[attr-defined]


def test_no_pin_refuses_naming_artifact_pin(quiet: tuple, tmp_path: Path) -> None:  # type: ignore[type-arg]
    gate, tree, seed, checkout, pin = quiet
    gate.state = HostGateState(tmp_path / "fresh.json")  # nothing recorded
    with pytest.raises(StageFailed) as caught:
        refresh(gate, tree, 5)
    # no stage wrote yet, so stage 1 records it (l-docs-accuracy-r2: never a `<sha>` stub)
    assert caught.value.code == 2 and "stage 1 records it itself" in caught.value.why


# ----------------------------- stage 1's ops-gap check reads the artifact pin (p5-r2)

GAPPED_SPEC = (
    "# S\n\n## Verification\n\nstrategy: none\ngate: devops\n\n## Test Plan\n\n"
    "- run `pulumi up` on the stack\n"
)


def _pin_at(gate: gate_mod.Gate, checkout: Path, seed: Path, sha: str) -> None:
    git(checkout, "fetch", "-q", "origin")
    git(checkout, "merge", "-q", "--ff-only", sha)
    gate.state.set_artifact_pin(sha)
    gate.state.set_artifact_seen(sha)


@pytest.fixture
def worktree_mode(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FR_ISOLATION_TARGET", "worktree")
    monkeypatch.setattr(ops_placement, "ensure_pin", lambda g, fresh: None)


def test_stage_1_refuses_an_ops_gap_the_artifact_branch_carries(
    quiet: tuple,  # type: ignore[type-arg]
    worktree_mode: None,
) -> None:
    gate, tree, seed, checkout, pin = quiet
    git(seed, "rm", "-q", f"{FEATURE}/plans/p/ops.yaml")
    sha = _commit(seed, {f"{FEATURE}/spec.md": GAPPED_SPEC})
    _push(seed)
    _pin_at(gate, checkout, seed, sha)
    with pytest.raises(StageFailed) as caught:
        gate_mod.stage_1(gate)
    assert caught.value.code == 2
    assert "ops gap" in caught.value.why and "pulumi up" in caught.value.why
    assert sha[:12] in caught.value.why  # read at the pin, not the PR head
    assert not [a for a, _ in gate.host.calls if a[:2] == ["isolation", "up"]]  # type: ignore[attr-defined]


def test_stage_1_refuses_a_spec_missing_at_the_pin(
    quiet: tuple,  # type: ignore[type-arg]
    worktree_mode: None,
) -> None:
    gate, tree, seed, checkout, pin = quiet
    git(seed, "rm", "-q", f"{FEATURE}/spec.md")
    sha = _commit(seed, {})
    _push(seed)
    _pin_at(gate, checkout, seed, sha)
    with pytest.raises(StageFailed) as caught:
        gate_mod.stage_1(gate)
    assert caught.value.code == 2 and "specs/2026-12-x.md" in caught.value.why
    assert "not checked" not in caught.value.why
    assert not [a for a, _ in gate.host.calls if a[:2] == ["isolation", "up"]]  # type: ignore[attr-defined]


def test_stage_1_with_no_gap_at_the_pin_goes_on(
    quiet: tuple,  # type: ignore[type-arg]
    worktree_mode: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    gate, tree, seed, checkout, pin = quiet
    said: list[str] = []
    gate.say = said.append
    monkeypatch.setattr(gate_mod, "apply_phase", lambda g, phase: None)
    monkeypatch.setattr(gate, "finish", lambda *a, **k: None)
    gate_mod.stage_1(gate)
    assert not any("not checked" in line for line in said), said


# ------------------------- the update lands exactly on the commit it diffed (p5-r3)


class _MovingPrompt(FakePrompt):
    """Confirms, and while the operator reads the question something else happens."""

    def __init__(self, during: object) -> None:
        super().__init__(confirms=[True, True, True])
        self.during = during

    def confirm(self, text: str) -> bool:
        if self.during is not None:
            self.during()  # type: ignore[operator]
            self.during = None
        return super().confirm(text)


def test_the_update_fast_forwards_to_the_diffed_tip_not_a_newer_one(
    quiet: tuple,  # type: ignore[type-arg]
) -> None:
    gate, tree, seed, checkout, pin = quiet
    tip = _changed_op(seed)

    def newer() -> None:  # origin moves on after the diff
        _commit(seed, {f"{OTHER}/spec.md": "# Y\n"})
        _push(seed)

    gate.prompt = _MovingPrompt(newer)
    with pytest.raises(Restart):
        refresh(gate, tree, 5)
    assert git(checkout, "rev-parse", "HEAD").strip() == tip
    assert gate.state.artifact_seen() == tip


def test_a_checkout_moved_past_the_tip_is_diffed_again(
    quiet: tuple,  # type: ignore[type-arg]
) -> None:
    gate, tree, seed, checkout, pin = quiet
    _changed_op(seed)

    def moved() -> None:  # another fr command moves the shared checkout past the tip
        _commit(seed, {f"{FEATURE}/plans/p/ops.yaml": OPS.replace(
            "summary: after merge", "summary: v2").replace(
            "summary: rewrite the other thing", "summary: rewritten")})  # fmt: skip
        _push(seed)
        git(checkout, "pull", "-q", "--ff-only", "origin", "fr")

    gate.prompt = _MovingPrompt(moved)
    with pytest.raises(Restart):
        refresh(gate, tree, 5)
    head = git(checkout, "rev-parse", "HEAD").strip()
    assert gate.state.artifact_seen() == head  # what was diffed and confirmed last
    asked = gate.prompt.asked  # type: ignore[attr-defined]
    assert len(asked) == 2 and "changed: mut, post" in asked[1]
    assert gate.state.reopened()[0] == frozenset({"post", "mut"})


def test_a_move_past_the_tip_that_changes_nothing_more_is_not_asked_again(
    quiet: tuple,  # type: ignore[type-arg]
) -> None:
    gate, tree, seed, checkout, pin = quiet
    _changed_op(seed)

    def moved() -> None:
        _commit(seed, {f"{OTHER}/spec.md": "# Y\n"})
        _push(seed)
        git(checkout, "pull", "-q", "--ff-only", "origin", "fr")

    gate.prompt = _MovingPrompt(moved)
    with pytest.raises(Restart):
        refresh(gate, tree, 5)
    assert len(gate.prompt.asked) == 1  # type: ignore[attr-defined]
    assert gate.state.artifact_seen() == git(checkout, "rev-parse", "HEAD").strip()


# ------------------------------- a refused gap never keeps this run's pin (p5b-r3)


def test_a_gap_refused_then_fixed_pins_the_fixed_tip(
    quiet: tuple,  # type: ignore[type-arg]
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    gate, tree, seed, checkout, pin = quiet
    monkeypatch.setenv("FR_ISOLATION_TARGET", "worktree")
    fresh = HostGateState(gate.state.path.with_name("fresh.json"))  # type: ignore[attr-defined]
    fresh.set_cut(gate.state.cut() or "")  # type: ignore[arg-type]
    gate.state = fresh
    git(seed, "rm", "-q", f"{FEATURE}/plans/p/ops.yaml")
    _commit(seed, {f"{FEATURE}/spec.md": GAPPED_SPEC})
    _push(seed)
    with pytest.raises(StageFailed, match="ops gap") as caught:
        gate_mod.stage_1(gate)
    assert "stage record" not in caught.value.why  # no hand-editing of host state
    assert gate.state.artifact_pin() is None and gate.state.artifact_seen() is None
    fixed = _commit(seed, {f"{FEATURE}/plans/p/ops.yaml": OPS})  # the gap fixed there
    _push(seed)
    monkeypatch.setattr(gate_mod, "apply_phase", lambda g, phase: None)
    monkeypatch.setattr(gate, "finish", lambda *a, **k: None)
    gate_mod.stage_1(gate)  # passes the gap check
    assert gate.state.artifact_pin() == fixed


def test_a_gap_refusal_keeps_a_pin_an_earlier_run_recorded(
    quiet: tuple,  # type: ignore[type-arg]
    worktree_mode: None,
) -> None:
    gate, tree, seed, checkout, pin = quiet
    git(seed, "rm", "-q", f"{FEATURE}/plans/p/ops.yaml")
    sha = _commit(seed, {f"{FEATURE}/spec.md": GAPPED_SPEC})
    _push(seed)
    _pin_at(gate, checkout, seed, sha)
    with pytest.raises(StageFailed, match="ops gap"):
        gate_mod.stage_1(gate)
    assert gate.state.artifact_pin() == sha


# --------------------------------------- a checkout that never stops moving (p5b-r6)


def test_an_update_whose_checkout_keeps_moving_refuses_and_stays_pending(
    quiet: tuple,  # type: ignore[type-arg]
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from fr.ops.refresh import MAX_MOVES

    gate, tree, seed, checkout, pin = quiet
    _changed_op(seed)
    moves: list[str] = []

    def always_past(self: ops_placement.ArtifactCheckout, sha: str) -> str:
        git(checkout, "fetch", "-q", "origin")
        git(checkout, "merge", "-q", "--ff-only", sha)
        moves.append(_commit(checkout, {f"{OTHER}/evidence/m{len(moves)}": "x\n"}))
        return moves[-1]  # another fr command moved it past *sha* again

    monkeypatch.setattr(ops_placement.ArtifactCheckout, "fast_forward_to", always_past)
    with pytest.raises(StageFailed, match="keeps moving") as caught:
        refresh(gate, tree, 5)
    assert caught.value.code == 2 and len(moves) == MAX_MOVES
    assert gate.state.pending_merge() is not None
    assert gate.state.artifact_seen() == pin


def test_a_failed_read_at_the_artifact_pin_refuses_never_not_checked(
    quiet: tuple,  # type: ignore[type-arg]
    worktree_mode: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """l-errors-r5: under an artifact checkout the gap check's read failing is a refusal."""
    gate, tree, seed, checkout, pin = quiet

    def broken(_co: object, ref: str, rels: list[str]) -> Path:
        raise OSError("disk says no")

    monkeypatch.setattr(ops_placement.ArtifactCheckout, "materialise", broken)
    said: list[str] = []
    gate.say = said.append
    with pytest.raises(StageFailed) as caught:
        gate_mod.stage_1(gate)
    assert caught.value.code == 2 and "disk says no" in caught.value.why
    assert not any("not checked" in line for line in said)
    assert not [a for a, _ in gate.host.calls if a[:2] == ["isolation", "up"]]  # type: ignore[attr-defined]


# ------------------- gh#2003: a workspace cut before the removal of fr's files landed


@pytest.fixture
def moved(quiet: tuple, tmp_path: Path) -> tuple:  # type: ignore[type-arg]
    """(the gate, its REAL ops workspace, the product's seed clone): `main` still holds the
    plan and `.fr/`, and so does the ops branch cut from it."""
    from fr.commands.ops_gate_cmd import OpsWorkspace

    gate, *_ = quiet
    gate.said = []
    gate.say = gate.said.append
    origin = tmp_path / "product.git"
    git(tmp_path, "init", "-q", "--bare", "-b", "main", str(origin))
    seed = tmp_path / "product-seed"
    git(tmp_path, "clone", "-q", str(origin), str(seed))
    git(seed, "checkout", "-q", "-b", "main")
    _commit(seed, {f"{PLAN}/ops.yaml": OPS, ".fr/triage.yaml": "a: 1\n", "app.txt": "one\n",
                   "scripts/validate-plans.sh": "v1\n", ".gitignore": "*.env\n"})  # fmt: skip
    git(seed, "push", "-q", "origin", "main")
    ops = tmp_path / "ops-ws"
    git(tmp_path, "clone", "-q", str(origin), str(ops))
    git(ops, "config", "user.name", "t")  # the merge commit is the operator's: a runner has none
    git(ops, "config", "user.email", "t@example.com")
    git(ops, "checkout", "-q", "-b", "chore/ops-p")
    tree = OpsWorkspace(ops)
    tree.trusted_at = []

    def fr(args: list[str], *, terminal: bool = False) -> tuple[int, str]:
        assert args[:2] == ["ops", "trust"] and terminal
        tree.trusted_at.append(tree.head())
        return 0, ""

    tree.fr = fr
    return gate, tree, seed


def _land_the_removal(seed: Path) -> str:
    git(seed, "rm", "-rq", PLAN, ".fr")
    git(seed, "commit", "-qm", "remove fr's files")
    git(seed, "push", "-q", "origin", "main")
    return git(seed, "rev-parse", "HEAD").strip()


def test_the_workspace_moves_to_the_default_branch_once_the_removal_landed(moved: tuple) -> None:  # type: ignore[type-arg]
    gate, tree, seed = moved
    old = _commit(tree.path, {f"{PLAN}/ops.yaml": OPS + "# evidence of the repo placement\n"})
    refresh(gate, tree, 5)
    assert tree.trusted_at == []
    assert tree.head() == old  # the default branch still holds them: nothing to leave behind
    removal = _land_the_removal(seed)
    refresh(gate, tree, 5)
    moved_to = tree.head()
    assert git(tree.path, "diff", removal, "HEAD") == "" and tree.branch() == "chore/ops-p"
    # forward only (review d-r9): a push from before the move is still the branch's own
    assert tree.is_ancestor(old) and tree.is_ancestor(removal)
    assert tree.product_changes("main") == ([], [])  # and nothing is left for a code PR
    assert not (tree.path / PLAN).exists() and not (tree.path / ".fr").exists()
    assert any(old[:12] in line for line in gate.said)  # type: ignore[attr-defined]
    refresh(gate, tree, 6)
    assert tree.head() == moved_to and tree.trusted_at == [moved_to]  # asked on the moved tree


@pytest.mark.parametrize("path", ["app.txt", "scripts/validate-plans.sh"])
def test_an_ops_own_product_commit_is_never_dropped(moved: tuple, path: str) -> None:  # type: ignore[type-arg]
    """The second is a path only fr writes that stays in the product (review d-r4)."""
    gate, tree, seed = moved
    mine = _commit(tree.path, {path: "two\n"})
    _land_the_removal(seed)
    with pytest.raises(StageFailed, match=rf"{path}.*merge origin/main") as exc:
        refresh(gate, tree, 5)
    assert exc.value.code == 2 and tree.head() == mine
    git(tree.path, "merge", "-q", "--no-edit", "origin/main")  # what the refusal asks for
    refresh(gate, tree, 5)
    assert (tree.path / path).read_text() == "two\n"


def test_an_uncommitted_edit_of_a_removed_file_refuses(moved: tuple) -> None:  # type: ignore[type-arg]
    gate, tree, seed = moved
    (tree.path / PLAN / "ops.yaml").write_text("mine\n")
    _land_the_removal(seed)
    with pytest.raises(StageFailed, match="cannot bring") as exc:
        refresh(gate, tree, 5)
    assert exc.value.code == 2
    assert (tree.path / PLAN / "ops.yaml").read_text() == "mine\n"


def test_an_ignored_file_the_default_branch_now_tracks_is_not_overwritten(moved: tuple) -> None:  # type: ignore[type-arg]
    """review d-r5: `git reset --keep` writes over an ignored file without a word."""
    gate, tree, seed = moved
    (tree.path / "local.env").write_text("mine\n")
    (seed / "local.env").write_text("theirs\n")
    git(seed, "add", "-f", "local.env")
    _land_the_removal(seed)
    before = tree.head()
    with pytest.raises(StageFailed, match=r"local\.env is here, in no commit"):
        refresh(gate, tree, 5)
    assert (tree.path / "local.env").read_text() == "mine\n" and tree.head() == before


def test_stage_8_takes_a_removal_that_landed_after_stage_7(
    moved: tuple,  # type: ignore[type-arg]
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """review d-r8: its code PR step refused the old evidence commits as fr's own files."""
    from fr.ops import product_pr

    gate, tree, seed = moved
    _commit(tree.path, {f"{PLAN}/ops.yaml": OPS + "# evidence of the repo placement\n"})
    _land_the_removal(seed)
    carried: list[int | None] = []
    real = product_pr.carry
    monkeypatch.setattr(product_pr, "carry", lambda g, t: carried.append(real(g, t)))
    monkeypatch.setattr(gate, "tree", lambda: tree)
    monkeypatch.setattr(gate_mod, "held_after_last_devops", lambda g: ["tester"])
    monkeypatch.setattr(gate, "finish", lambda *a, **k: None)
    gate_mod.stage_8(gate)
    assert carried == [None] and not (tree.path / PLAN).exists()


def test_what_an_open_code_pr_carries_is_never_dropped(moved: tuple) -> None:  # type: ignore[type-arg]
    """review d-r16: counted from the carried head there was no change to see, and the next
    push took it out of the open pull request."""
    gate, tree, seed = moved
    mine = _commit(tree.path, {"app.txt": "two\n"})
    gate.state.set_carried(mine)
    _land_the_removal(seed)
    with pytest.raises(StageFailed, match=r"app\.txt.*merge origin/main"):
        refresh(gate, tree, 5)
    assert tree.head() == mine


def test_an_ignored_file_where_the_default_branch_has_a_folder_is_kept(moved: tuple) -> None:  # type: ignore[type-arg]
    """review d-r17: the new path `d.env/f` does not exist yet, its parent is the file."""
    gate, tree, seed = moved
    (tree.path / "d.env").write_text("mine\n")
    (seed / "d.env").mkdir()
    (seed / "d.env" / "f").write_text("theirs\n")
    git(seed, "add", "-f", "d.env/f")
    _land_the_removal(seed)
    with pytest.raises(StageFailed, match=r"d\.env is here, in no commit"):
        refresh(gate, tree, 5)
    assert (tree.path / "d.env").read_text() == "mine\n"


@pytest.mark.parametrize("flag", ["-f", "-N"])
def test_a_staged_new_file_where_the_default_branch_has_a_folder_is_kept(
    moved: tuple,  # type: ignore[type-arg]
    flag: str,
) -> None:
    """review d-r21: no commit holds it, so the index knowing it is not enough."""
    gate, tree, seed = moved
    (tree.path / "notes").write_text("mine\n")
    git(tree.path, "add", flag, "notes")
    (seed / "notes").mkdir()
    (seed / "notes" / "f").write_text("theirs\n")
    git(seed, "add", "notes/f")
    _land_the_removal(seed)
    with pytest.raises(StageFailed, match="notes is here, in no commit"):
        refresh(gate, tree, 5)
    assert (tree.path / "notes").read_text() == "mine\n"


def test_an_ignored_file_below_a_folder_the_default_branch_made_a_file_is_kept(
    moved: tuple,  # type: ignore[type-arg]
) -> None:
    gate, tree, seed = moved
    (tree.path / "out").mkdir()
    (tree.path / "out" / "d.env").write_text("mine\n")
    (seed / "out").write_text("theirs\n")
    git(seed, "add", "out")
    _land_the_removal(seed)
    with pytest.raises(StageFailed, match=r"out/d\.env is here, in no commit"):
        refresh(gate, tree, 5)
    assert (tree.path / "out" / "d.env").read_text() == "mine\n"


@pytest.mark.parametrize("case", ["link", "rename"])
def test_what_a_commit_holds_never_stops_the_move(moved: tuple, case: str) -> None:  # type: ignore[type-arg]
    """review d-r22 (a tracked link the default branch made a folder, whose target has a file of
    the same name) and d-r23 (a rename by case alone, on a disk that ignores case)."""
    gate, tree, seed = moved
    (seed / "real").mkdir()
    (seed / "real" / "a").write_text("a\n")
    (seed / "lnk").symlink_to("real")
    (seed / "low.txt").write_text("x\n")
    git(seed, "add", "real", "lnk", "low.txt")
    git(seed, "commit", "-qm", "before")
    git(seed, "push", "-q", "origin", "HEAD:main")
    git(tree.path, "pull", "-q", "--ff-only", "origin", "main")
    if case == "link":
        (seed / "lnk").unlink()
        (seed / "lnk").mkdir()
        (seed / "lnk" / "a").write_text("a\n")
        git(seed, "add", "-A", "lnk")
    else:
        git(seed, "mv", "low.txt", "Low.txt")
    _land_the_removal(seed)
    refresh(gate, tree, 5)
    assert not (tree.path / PLAN).exists()
    names = {p.name for p in tree.path.iterdir()}
    assert (tree.path / "lnk" / "a").is_file() if case == "link" else "Low.txt" in names
    assert (tree.path / "real" / "a").read_text() == "a\n"


# ---------------- the ops-pre unit's refresh (spec 2026-12-batch-premerge-ops-coverage R21)


def _changed_pre_op(seed: Path) -> str:
    sha = _commit(
        seed,
        {f"{FEATURE}/plans/p/ops.yaml": OPS.replace("create the thing", "create it again")},
    )
    _push(seed)
    return sha


def test_a_pre_merge_op_changed_after_stage_1_asks_reopens_and_goes_back_to_stage_1(
    quiet: tuple,  # type: ignore[type-arg]
) -> None:
    from fr.ops.refresh import refresh_pre

    gate, tree, seed, checkout, pin = quiet
    gate.state.mark(1, head="a" * 40)
    tip = _changed_pre_op(seed)
    with pytest.raises(Restart, match="back to stage 1"):
        refresh_pre(gate, tree)
    (asked,) = gate.prompt.asked  # type: ignore[attr-defined]
    assert "changed: pre" in asked
    assert gate.state.reopened()[0] == frozenset({"pre"})
    assert 1 not in gate.state.stages() and gate.state.artifact_seen() == tip
    assert gate.state.artifact_pin() == pin


def test_the_stages_unpushed_records_are_sent_with_the_update(quiet: tuple) -> None:  # type: ignore[type-arg]
    """Stage 1 and `fr ops prove` commit their records and leave them unpushed, so an op changed
    elsewhere finds the checkout and origin apart: the records are replayed over the change."""
    from fr.ops.refresh import refresh_pre

    gate, tree, seed, checkout, pin = quiet
    gate.state.mark(1, head="a" * 40)
    git(checkout, "config", "user.name", "t")
    git(checkout, "config", "user.email", "t@example.invalid")
    record = f"{FEATURE}/plans/p/journal.md"
    _commit(checkout, {record: "# p\n"}, "chore(ops): p op-pre-1")
    tip = _changed_pre_op(seed)
    with pytest.raises(Restart, match="back to stage 1"):
        refresh_pre(gate, tree)
    head = git(checkout, "rev-parse", "HEAD").strip()
    assert (checkout / record).exists() and head == gate.state.artifact_seen()
    assert git(checkout, "rev-parse", "HEAD~1").strip() == tip
    assert git(seed, "ls-remote", "origin", "refs/heads/fr").split()[0] == head
    assert len(gate.prompt.asked) == 1  # type: ignore[attr-defined]


def test_a_post_merge_op_that_moved_is_no_drift_for_the_ops_pre_unit(quiet: tuple) -> None:  # type: ignore[type-arg]
    from fr.ops.refresh import refresh_pre

    gate, tree, seed, checkout, pin = quiet
    gate.state.mark(1, head="a" * 40)
    _changed_op(seed)  # `post` only
    refresh_pre(gate, tree)
    assert gate.prompt.asked == [] and 1 in gate.state.stages()  # type: ignore[attr-defined]


def test_declining_the_ops_pre_refresh_stops_it(quiet: tuple) -> None:  # type: ignore[type-arg]
    from fr.ops.refresh import refresh_pre

    gate, tree, seed, checkout, pin = quiet
    gate.state.mark(1, head="a" * 40)
    _changed_pre_op(seed)
    gate.prompt = FakePrompt(confirms=[False])
    with pytest.raises(StageFailed, match="declined"):
        refresh_pre(gate, tree)
    assert 1 in gate.state.stages() and gate.state.reopened()[0] == frozenset()


def test_nothing_changed_says_nothing_to_the_ops_pre_unit(quiet: tuple) -> None:  # type: ignore[type-arg]
    from fr.ops.refresh import refresh_pre

    gate, tree, seed, checkout, pin = quiet
    said: list[str] = []
    gate.say = said.append
    refresh_pre(gate, tree)
    assert said == [] and gate.prompt.asked == []  # type: ignore[attr-defined]


def test_under_repo_the_ops_pre_refresh_compares_nothing(ops_root: Path) -> None:  # noqa: F811
    from fr.ops.refresh import refresh_pre

    gate, host, tree, *_ = _gate(ops_root, up=True)
    refresh_pre(gate, tree)
    assert host.calls == [] and gate.prompt.asked == []  # type: ignore[attr-defined]


def test_a_planless_runs_ops_pre_refresh_reads_no_plan(quiet: tuple) -> None:  # type: ignore[type-arg]
    """p2-r1: a debug run's ops are its pinned declaration; the artifact branch moving says
    nothing to its ops-pre unit."""
    from fr.ops.refresh import refresh_pre

    gate, tree, seed, checkout, pin = quiet
    gate.target = dataclasses.replace(gate.target, plan_rel=None, debug_journal="bug")
    gate.state.mark(1, head="a" * 40)
    _changed_pre_op(seed)
    refresh_pre(gate, tree)
    assert gate.prompt.asked == [] and 1 in gate.state.stages()  # type: ignore[attr-defined]


def test_the_ops_pre_unit_goes_back_to_stage_1_and_passes(
    quiet: tuple,  # type: ignore[type-arg]
    worktree_mode: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """p2-r14: through `run(gate, "ops-pre")`: the artifact branch moved a pre-merge op after
    stage 1, the unit asks, reopens it, runs stage 1 again and passes; a second move after
    the op was closed again asks again and does not hold the new record as before it."""
    from fr.ops.gate import run

    gate, tree, seed, checkout, pin = quiet
    gate.host.live.update(pre="DONE", mut="DONE")  # type: ignore[attr-defined]
    # stage 1's ops and its evidence commit are `test_ops_gate`'s; here it closes them and
    # records itself as `finish` does
    monkeypatch.setattr(gate_mod, "apply_phase", lambda g, phase: None)
    monkeypatch.setattr(
        gate, "finish", lambda t, n, body, head=None, done=True: gate.state.mark(n, head=head)
    )
    gate.state.mark(1, head="a" * 40)
    _changed_pre_op(seed)
    gate.prompt = FakePrompt()  # every question confirmed
    first = run(gate, "ops-pre")
    assert any("changed: pre" in q for q in gate.prompt.asked), gate.prompt.asked  # type: ignore[attr-defined]
    assert 1 in first.ran, first
    assert gate.state.reopened()[0] == frozenset()  # stage 1 closed it again
    sha = _commit(
        seed,
        {f"{FEATURE}/plans/p/ops.yaml": OPS.replace("create the thing", "create it a third time")},
    )
    _push(seed)
    gate.prompt = FakePrompt()
    second = run(gate, "ops-pre")
    assert gate.state.artifact_seen() == sha and 1 in second.ran, second


def test_the_ops_pre_unit_stops_after_its_restart_limit(
    quiet: tuple,  # type: ignore[type-arg]
    worktree_mode: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """p2-r14 with real drift: each time the operator confirms an update, another push changes
    the pre-merge op again, so every pass restarts until the limit stops it."""
    from fr.ops.gate import run

    gate, tree, seed, checkout, pin = quiet
    gate.host.live.update(pre="DONE", mut="DONE")  # type: ignore[attr-defined]
    monkeypatch.setattr(gate_mod, "apply_phase", lambda g, phase: None)
    monkeypatch.setattr(
        gate, "finish", lambda t, n, body, head=None, done=True: gate.state.mark(n, head=head)
    )
    gate.state.mark(1, head="a" * 40)
    pushed = [0]

    class Moving(FakePrompt):
        def confirm(self, text: str) -> bool:
            self.asked.append(text)
            if "changed: pre" in text:  # another feature moves it while this is read
                pushed[0] += 1
                _commit(seed, {f"{FEATURE}/plans/p/ops.yaml": OPS.replace(
                    "create the thing", f"create it {pushed[0]} times")})  # fmt: skip
                _push(seed)
            return True

    _changed_pre_op(seed)
    gate.prompt = Moving()
    result = run(gate, "ops-pre")
    assert result.failed == 2 and "again" in result.why, result
    assert pushed[0] == gate_mod.MAX_RESTARTS + 1

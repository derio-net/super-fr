"""The devops promotion and the pre-merge hold (spec 2026-10-22-fr-ops R13, R14, §H)."""

from __future__ import annotations

from pathlib import Path

import pytest
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.gates import POST_MERGE_GATES, PRE_MERGE_HOLD_GATES
from fr.ops.load import plan_has_ops
from fr.run.model import RunState, StepRecord
from fr.verification.exit import exit_for_spec, run_exit
from fr.verification.labels import desired_labels

from tests.unit.requirements_support import row, write_matrix

SPEC = f"{ARTIFACT_ROOT}/specs/s.md"
PLAN = f"{ARTIFACT_ROOT}/plans/p"
OPS = """schema_version: 1
ops:
  - id: create-key
    summary: create the key
    phase: {phase}
"""
LEGACY_STEP = """\
- id: P1.T1.S1
  text: |
    Do it.
    ```yaml
    # manual-operation
    id: legacy-op
    why_manual: needs a UI
    ```
"""


def _repo(tmp_path: Path, *, gate: str = "developer", ops: str | None = None) -> RunState:
    (tmp_path / f"{ARTIFACT_ROOT}/specs").mkdir(parents=True)
    (tmp_path / SPEC).write_text(f"# S\n\n## Verification\n\nstrategy: none\ngate: {gate}\n")
    write_matrix(tmp_path, [row(SPEC, rid="r1")])
    (tmp_path / PLAN).mkdir(parents=True)
    if ops is not None:
        (tmp_path / PLAN / "ops.yaml").write_text(OPS.format(phase=ops))
    return RunState(
        run="r",
        workflow="fr-goal@1",
        branch="feat/x",
        started="2026-10-22T00:00:00+00:00",
        cursor="deliver",
        steps={
            "brainstorm": StepRecord(state="done", emitted={"spec": SPEC}),
            "plan": StepRecord(state="done", emitted={"plan": PLAN}),
        },
    )


def test_a_plan_without_ops_keeps_its_exit_exactly(tmp_path: Path) -> None:
    state = _repo(tmp_path)
    exit_ = run_exit(tmp_path, state)
    assert exit_.gates == frozenset({"developer"}) and not exit_.is_gated
    assert exit_.gates == exit_for_spec(tmp_path, SPEC).gates
    assert not plan_has_ops(tmp_path, tmp_path / PLAN)


@pytest.mark.parametrize(("phase", "gate"), [("pre-merge", "ops-pre"), ("post-merge", "ops-post")])
def test_any_op_adds_its_ops_gate_beside_the_declared_gate(
    tmp_path: Path, phase: str, gate: str
) -> None:
    """Spec 2026-12-09-gates-and-queue R29a: a pre-merge op adds `ops-pre`, a post-merge
    one `ops-post`. `is_gated` is R6's post-merge question, so `ops-pre` alone is not."""
    state = _repo(tmp_path, ops=phase)
    exit_ = run_exit(tmp_path, state)
    assert exit_.gates == frozenset({"developer", gate})
    assert exit_.run_gate == "developer" and exit_.is_gated == (gate == "ops-post")
    names = {lb.name for lb in desired_labels(exit_.kinds, exit_.gates)}
    assert f"gate:{gate}" in names


def test_a_declared_tester_gate_is_kept_beside_devops(tmp_path: Path) -> None:
    state = _repo(tmp_path, gate="tester", ops="post-merge")
    assert run_exit(tmp_path, state).gates == frozenset({"tester", "ops-post"})


def test_a_legacy_step_block_counts_as_an_op(tmp_path: Path) -> None:
    state = _repo(tmp_path)
    (tmp_path / PLAN / "01.yaml").write_text(
        "phase: 1\ntitle: t\ntasks:\n  - id: P1.T1\n    title: t\n    steps:\n"
        + "\n".join("      " + ln for ln in LEGACY_STEP.splitlines())
        + "\n"
    )
    assert plan_has_ops(tmp_path, tmp_path / PLAN)
    assert "ops-post" in run_exit(tmp_path, state).gates


def test_an_archived_plan_still_promotes(tmp_path: Path) -> None:
    state = _repo(tmp_path, ops="post-merge")
    archived = tmp_path / f"{ARTIFACT_ROOT}/implemented/plans/p"
    archived.parent.mkdir(parents=True)
    (tmp_path / PLAN).rename(archived)
    assert "ops-post" in run_exit(tmp_path, state).gates


def test_an_unreadable_ops_yaml_holds_rather_than_drops_the_gate(tmp_path: Path) -> None:
    state = _repo(tmp_path)
    (tmp_path / PLAN / "ops.yaml").write_text("schema_version: 1\nops: [ {id: \n")
    assert "ops-post" in run_exit(tmp_path, state).gates


def test_a_plan_path_outside_the_checkout_holds_both_ops_gates(tmp_path: Path) -> None:
    """gh#1829, review d-r9: a refusal for every reader of the exit, never a traceback."""
    state = _repo(tmp_path / "ws")
    outside = StepRecord(state="done", emitted={"plan": "../outside"})
    state = state.model_copy(update={"steps": {**state.steps, "plan": outside}})
    exit_ = run_exit(tmp_path / "ws", state)
    assert {"ops-pre", "ops-post"} <= exit_.gates and exit_.promotion_unknown


def test_the_gate_constants() -> None:
    assert PRE_MERGE_HOLD_GATES == frozenset({"ops-pre"})
    assert POST_MERGE_GATES == frozenset({"tester", "ops-post"})


def _queue_view(
    labels: tuple[str, ...], released: frozenset[str] = frozenset()
) -> tuple[list[str], list[str]]:
    """What the pass does with a green, approved batch PR carrying *labels*: the queue's
    entries and the held reports (the retired train's `held` lines, kept: R22)."""
    from datetime import UTC, datetime

    from fr.triage.approval import Approved
    from fr.triage.batch import QueueEntry
    from fr.triage.batch_drive import LivePr, Snapshot, drive_pass
    from fr.triage.model import Batch, CursorPosition, PullRequest
    from fr.triage.wave_queue import QueueConfig

    batch = Batch.model_validate({
        "id": "b1", "title": "b1", "ids": ["super-fr#1"], "wave": 1,
        "events": [{"kind": "dispatch", "at": "2026-11-20T09:00:00Z", "runner": "fake",
                    "handle": "h", "branch": "feat/batch-b1"}],
    })  # fmt: skip
    pr = PullRequest(repo="o/r", number=1001, title="t", state="OPEN", is_draft=False,
                     merged_at=None, created_at="2026-11-20T09:30:00+00:00", url="u",
                     head_ref="feat/batch-b1", head_oid="h1", labels=list(labels))  # fmt: skip
    live = LivePr(number=1001, state="OPEN", draft=False, head="h1", labels=labels)
    snap = Snapshot(
        batches=(batch,), stages={"b1": "pr-open"}, queue=(QueueEntry(batch, pr),),
        live={"b1": live}, repos={"b1": "o/r"}, now=datetime(2026, 11, 20, 12, tzinfo=UTC),
        approvals={"b1": Approved("h1")}, wave_queues={"o/r": QueueConfig()},
        cursors={"b1": ("h1", CursorPosition(run="r", step="deliver", kind="deliver-done",
                                             pre_ops=False), "read")},
        queue_released=released, scope_id="s-1", bases={"o/r": "m" * 40},  # R28: built at once
    )  # fmt: skip
    plan = drive_pass(snap)
    opened = [a.kind for q in plan.queues for a in q.actions if a.kind == "queue-build"]
    return opened, [a.detail for a in plan.actions if a.kind == "held"]


def test_the_merge_path_holds_a_pr_labelled_gate_ops_pre() -> None:
    entries, held = _queue_view(("approved-fr", "gate:ops-pre"))
    assert entries == []  # the DevOps stage owns that merge, not the queue
    assert any("gate:ops-pre" in h and "fr ops gate" in h for h in held)


def test_the_merge_path_lets_a_settled_ops_pre_pass_through() -> None:
    """R29c: the pass admits once the driver settled it (its label from a write-access adder
    with its marker, at the current diff); the label alone admits nothing."""
    labels = ("approved-fr", "gate:ops-pre", "gate:ops-pre-passed")
    entries, held = _queue_view(labels, released=frozenset({"b1"}))
    assert entries == ["queue-build"] and held == []
    entries, held = _queue_view(labels)
    assert entries == [] and any("gate:ops-pre" in h for h in held)


def test_the_merge_path_does_not_hold_on_ops_post() -> None:
    """R29a: `ops-post` is walked after the merge, so it holds no merge."""
    entries, held = _queue_view(("approved-fr", "gate:ops-post"))
    assert entries == ["queue-build"] and held == []


def test_a_gate_tester_label_does_not_hold_the_merge() -> None:
    entries, held = _queue_view(("approved-fr", "gate:tester"))
    assert entries == ["queue-build"] and held == []


def test_p2_r5_gates_off_promotes_no_devops_gate(tmp_path: Path) -> None:
    """R8: under `gates: off` a plan with ops is still not promoted to `ops-post`."""
    from fr.verification.exit import _promote

    from tests.unit.settings_repo import git

    state = _repo(tmp_path, ops="pre-merge")
    assert run_exit(tmp_path, state).ops_promoted is True
    git(tmp_path, "init", "-q", "-b", "main")
    (tmp_path / ".fr").mkdir()
    (tmp_path / ".fr" / "settings.yaml").write_text("artifacts:\n  gates: off\n")
    git(tmp_path, "add", "-A")
    git(tmp_path, "commit", "-qm", "settings")
    exit_ = run_exit(tmp_path, state)
    assert "ops-post" not in exit_.gates and exit_.ops_promoted is False
    assert _promote(exit_, tmp_path, state) is exit_


# --- per-environment promotion (spec 2026-11-29-tester-gate-walker R2a) -----------------

ENV_OPS = """schema_version: 1
ops:
  - id: deploy-staging
    summary: deploy to staging
    phase: post-merge
    env: staging
  - id: deploy-prod
    summary: deploy to prod
    phase: post-merge
    env: prod
"""


def _env_repo(tmp_path: Path, ops: str, gate: str = "developer") -> RunState:
    state = _repo(tmp_path, gate=gate)
    spec = tmp_path / SPEC
    spec.write_text(spec.read_text() + "environments: staging, prod\n")
    (tmp_path / PLAN / "ops.yaml").write_text(ops)
    return state


def test_env_scoped_ops_promote_their_instances_only(tmp_path: Path) -> None:
    exit_ = run_exit(tmp_path, _env_repo(tmp_path, ENV_OPS))
    assert exit_.gates == frozenset({"developer", "ops-post@staging", "ops-post@prod"})
    assert "ops-post" not in exit_.gates
    assert exit_.is_gated and exit_.ops_promoted


def test_an_unscoped_pre_merge_op_promotes_ops_pre(tmp_path: Path) -> None:
    ops = ENV_OPS + "  - id: seal\n    summary: seal it\n    phase: pre-merge\n"
    exit_ = run_exit(tmp_path, _env_repo(tmp_path, ops))
    assert exit_.gates == frozenset({"developer", "ops-pre", "ops-post@staging", "ops-post@prod"})


def test_exit_gated_holds_for_a_run_gated_only_by_tester_at_prod(tmp_path: Path) -> None:
    state = _repo(tmp_path, gate="tester@prod")
    spec = tmp_path / SPEC
    spec.write_text(spec.read_text() + "environments: prod\n")
    exit_ = run_exit(tmp_path, state)
    assert exit_.gates == frozenset({"tester@prod"})
    assert exit_.is_gated
    assert exit_.envs == ("prod",)


def test_an_unreadable_ops_carrier_marks_the_promotion_unknown(tmp_path: Path) -> None:
    """l-errors-r4: the exit carries the unknown promotion to every ledger reader."""
    state = _repo(tmp_path)
    (tmp_path / PLAN / "ops.yaml").write_text("ops: [\n")
    exit_ = run_exit(tmp_path, state)
    assert "ops-post" in exit_.gates and exit_.promotion_unknown
    # p4-r1: an unreadable carrier is not a gate-remap failure.
    assert exit_.remap_problem is None
    ok = tmp_path / "ok"
    assert not run_exit(ok, _repo(ok, ops="post-merge")).promotion_unknown

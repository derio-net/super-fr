"""`fr ops gate` per gate instance (spec 2026-11-29-tester-gate-walker R7, R8, R8a, R22).

Stages 1-3 run once; stages 4-6 run once per devops instance in R3's order, recorded per
instance in the host state; a held tester instance before the next devops instance is a
hand-off (`GateResult.handoff`); stage 7 hands off or passes each tester instance; stage 8
archives only when no held tester instance follows the last devops instance; both walkers
share the ops branch's push lease. The fakes are `tests/unit/test_ops_gate.py`'s.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path

import pytest
from fr.ops import gate as gate_mod
from fr.ops.evidence import record_op
from fr.ops.gate import Gate, GateTarget, HostGateState, run

from tests.unit.test_ops_gate import (
    HEAD,
    PLAN,
    PRIMARY,
    REPO,
    SPEC,
    FakeForge,
    FakeHost,
    FakePrompt,
    FakeTree,
    _devops_only_spec,
    _gate,
    _gate_passes,
    _host,
    _record_stages,
    _state,
    _tester_walked,
    auto_remote,
)
from tests.unit.test_ops_gate import ops_root as ops_root  # noqa: F401 — the fixture

ENV_OPS = """schema_version: 3
ops:
  - {id: post-staging, summary: deploy staging, phase: post-merge, env: staging,
     check: 'false', apply: deploy}
  - {id: post-prod, summary: deploy prod, phase: post-merge, env: prod, check: 'false',
     apply: deploy}
"""
ENV_LABELS = [
    "gate:ops-post@staging",
    "gate:tester@staging",
    "gate:ops-post@prod",
    "gate:tester@prod",
]
HANDOFF = "fr tester gate --run run-1"


def _env_spec(root: Path, steps: Sequence[str]) -> None:
    body = "\n".join(f"- {s}" for s in steps)
    (root / SPEC).write_text(
        "# S\n\n## Verification\n\nstrategy: none\nenvironments: staging, prod\n"
        f"gate: developer\n\n## Test Plan\n\n{body}\n"
    )


FOUR_STEPS = (
    "[ops-post@staging] deploy staging",
    "[tester@staging] print on staging",
    "[ops-post@prod] deploy prod",
    "[tester@prod] print on prod",
)


class EnvHost(FakeHost):
    """The fake host over post-merge ops named `post-<env>`."""

    def __init__(self, tree: FakeTree, *, up: bool = False) -> None:
        super().__init__(tree, up=up)
        self.live = {"post-staging": "OPEN", "post-prod": "OPEN"}

    def fr(self, args: Sequence[str], *, terminal: bool = False) -> tuple[int, str]:
        args = list(args)
        if args[:2] == ["isolation", "exec"]:
            inner = args[args.index("--") + 1 :]
            verb = inner[1:3]
            if verb == ["ops", "status"] and "--phase" in inner and "--ready" not in inner:
                self.calls.append((args, terminal))
                post = inner[inner.index("--phase") + 1] == "post-merge"
                rows = [
                    {"op": o, "state": s, "label": s, "reason": "", "summary": o,
                     "identity": None, "how": "checked" if s == "DONE" else None}
                    for o, s in self.live.items()
                    if o.startswith("post") == post
                ]  # fmt: skip
                return 1, json.dumps(rows)
            if verb == ["ops", "apply"]:
                self.calls.append((args, terminal))
                op = inner[3]
                phase = "post-merge" if op.startswith("post") else "pre-merge"
                record_op(self.tree.path, "p", op=op, result="done", phase=phase)
                self.live[op] = "DONE"
                return 0, f"{op}: applied"
        return super().fr(args, terminal=terminal)


def _env_root(ops_root: Path, steps: Sequence[str] = FOUR_STEPS) -> Path:
    _env_spec(ops_root, steps)
    (ops_root / PLAN / "ops.yaml").write_text(ENV_OPS)
    _record_stages(ops_root, 1, 3)
    return ops_root


def _env_gate(
    ops_root: Path, labels: Sequence[str] = ENV_LABELS, forge: FakeForge | None = None
) -> tuple[Gate, EnvHost, FakeTree, FakeForge, list[str]]:
    tree = FakeTree(ops_root)
    host = EnvHost(tree, up=True)
    if forge is None:
        forge = FakeForge(state="MERGED")
        forge.pr["labels"] = list(labels)
    said: list[str] = []
    target = GateTarget(run=_state(), repo=REPO, pr=5, plan_rel=PLAN, profile="ops",
                        primary=PRIMARY)  # fmt: skip
    _host(ops_root).set_cut(HEAD)
    gate = Gate(target, host, forge, FakePrompt(), said.append, _host(ops_root), auto_remote())
    return gate, host, tree, forge, said


def _applied(host: FakeHost) -> list[str]:
    out = []
    for argv, _ in host.calls:
        if argv[:2] == ["isolation", "exec"]:
            inner = argv[argv.index("--") + 1 :]
            if inner[1:3] == ["ops", "apply"]:
                out.append(inner[3])
    return out


def _passed_instances(tree: FakeTree) -> list[str]:
    return [a[a.index("--gate") + 1] for a in _gate_passes(tree)]


def _fr_calls(tree: FakeTree) -> list[list[str]]:
    return [v[0] for k, v in tree.calls if k == "fr"]


# ------------------------------------------------------------------ host state (T1)


def test_state_records_stages_per_instance(tmp_path: Path) -> None:
    state = HostGateState(tmp_path / "s.json")
    state.mark(1, head=HEAD)
    state.mark(4, instance="ops-post@staging")
    state.mark(5, instance="ops-post@staging")
    assert state.stages(instance="ops-post@staging") == {4, 5}
    assert state.stages(instance="ops-post@prod") == set()
    assert state.stages() == {1}  # the flat record: stages 1-3, 7, 8 and the unscoped instance
    data = json.loads((tmp_path / "s.json").read_text())
    assert data["stages_by_instance"] == {"ops-post@staging": [4, 5]}

    old = HostGateState(tmp_path / "old.json")  # a file written before instances
    (tmp_path / "old.json").write_text(json.dumps({"stages": [1, 3, 4, 5]}))
    assert old.stages(instance="ops-post") == {1, 3, 4, 5}
    assert old.stages(instance="ops-post@staging") == set()


def test_forget_drops_the_instances_stages_from_n(tmp_path: Path) -> None:
    state = HostGateState(tmp_path / "s.json")
    for n in (4, 5, 6):
        state.mark(n, instance="ops-post@staging")
    state.forget(5)
    assert state.stages(instance="ops-post@staging") == {4}


def test_stage_4_applies_only_the_instances_ops(ops_root: Path) -> None:
    _env_root(ops_root)
    gate, host, tree, forge, _ = _env_gate(ops_root)
    gate.instance = "ops-post@staging"
    gate_mod.stage_4(gate)
    assert _applied(host) == ["post-staging"]
    assert _host(ops_root).stages(instance="ops-post@staging") == {4}
    assert 4 not in _host(ops_root).stages()


def test_stage_6_done_reads_the_instance_passed_label(ops_root: Path) -> None:
    _env_root(ops_root)
    gate, *_ = _env_gate(ops_root, labels=["gate:ops-post@prod", "gate:ops-post-passed"])
    done = gate_mod.STAGE_BY_NUMBER[6].done
    gate.instance = "ops-post@prod"
    assert not done(gate, set())
    gate, *_ = _env_gate(ops_root, labels=["gate:ops-post@prod", "gate:ops-post@prod-passed"])
    gate.instance = "ops-post@prod"
    assert not done(gate, set())  # a label alone never marks stage 6 done (R6)
    assert done(gate, {6})


def test_a_run_without_envs_walks_exactly_as_before(ops_root: Path) -> None:
    _devops_only_spec(ops_root)
    _record_stages(ops_root, 1, 3)
    for op in ("pre", "mut"):
        record_op(ops_root, "p", op=op, result="done", phase="pre-merge")
    gate, host, tree, forge, prompt, said = _gate(
        ops_root, up=True, forge=FakeForge(state="MERGED")
    )
    result = run(gate)
    assert result.ok and result.ran == (4, 5, 6, 7, 8) and result.handoff is None, said
    assert _passed_instances(tree) == ["ops-post", "tester"]
    assert ["archive", "--branch", "feat/x", "--no-issues"] in _fr_calls(tree)
    data = json.loads(_host(ops_root).path.read_text())
    assert data["stages"] == [1, 3, 4, 5, 6, 7, 8] and "stages_by_instance" not in data


# ------------------------------------------------------------------- hand-off (T2)


def test_stops_after_a_devops_instance_when_a_tester_instance_is_next(ops_root: Path) -> None:
    _env_root(ops_root)
    gate, host, tree, forge, said = _env_gate(ops_root)
    result = run(gate)
    assert result.ok and not result.waiting and result.code == 0, said
    assert result.handoff == HANDOFF
    assert HANDOFF in said[-1]
    assert result.ran == (4, 5, 6, 7)
    assert _applied(host) == ["post-staging"]
    assert _passed_instances(tree) == ["ops-post@staging"]
    assert _host(ops_root).stages(instance="ops-post@staging") == {4, 5, 6}
    assert _host(ops_root).stages(instance="ops-post@prod") == set()
    assert not [a for a in _fr_calls(tree) if a[:1] == ["archive"]]


def test_a_rerun_while_the_tester_instance_is_held_hands_off_again(ops_root: Path) -> None:
    _env_root(ops_root)
    gate, host, *_ = _env_gate(ops_root)
    run(gate)
    gate, host, tree, forge, said = _env_gate(ops_root)
    result = run(gate)
    assert result.ok and result.handoff == HANDOFF and result.ran == ()
    assert _applied(host) == []


def test_a_rerun_after_the_tester_pass_resumes_at_stage_4_of_the_next_instance(
    ops_root: Path,
) -> None:
    _env_root(ops_root)
    gate, host, tree, *_ = _env_gate(ops_root)
    run(gate)
    tree.fr(["closeout", "outcome", "--run", "run-1", "--step", "2", "--ran"])  # the walker's
    gate, host, tree, forge, said = _env_gate(
        ops_root, labels=[*ENV_LABELS, "gate:tester@staging-passed"]
    )
    result = run(gate)
    assert result.ran[:3] == (4, 5, 6), said
    assert _applied(host) == ["post-prod"]
    assert _passed_instances(tree) == ["ops-post@prod"]
    assert _host(ops_root).stages(instance="ops-post@prod") == {4, 5, 6}
    # tester@prod still owes step 4: the walk ends handing it off, and stage 8 only pushes
    assert result.ok and result.handoff == HANDOFF and HANDOFF in said[-1]
    assert not [a for a in _fr_calls(tree) if a[:1] == ["archive"]]
    assert not [c for c in forge.calls if c[0] == "pr_create"]
    assert ("push", "chore/ops-p") in tree.calls


def test_no_instance_says_anything_to_the_queue(ops_root: Path) -> None:
    """R29g: no ops-post instance writes `fr-queue:postmerge-done` or its marker."""
    _env_root(ops_root, ("[ops-post@staging] deploy staging", "[ops-post@prod] deploy prod"))
    gate, host, tree, forge, said = _env_gate(
        ops_root, labels=["gate:ops-post@staging", "gate:ops-post@prod"]
    )
    result = run(gate)
    assert result.ok, said
    assert _passed_instances(tree) == ["ops-post@staging", "ops-post@prod"]
    assert not any("postmerge-done" in str(c[1]) for c in forge.calls)


def test_stage_7_auto_passes_each_tester_instance_that_owns_nothing(ops_root: Path) -> None:
    _env_root(ops_root, ("[ops-post@staging] deploy staging", "[ops-post@prod] deploy prod"))
    gate, host, tree, forge, said = _env_gate(ops_root)
    result = run(gate)
    assert result.ok and result.handoff is None, said
    assert _passed_instances(tree) == ["ops-post@staging", "tester@staging", "ops-post@prod",
                                       "tester@prod"]  # fmt: skip
    assert _host(ops_root).stages(instance="tester@staging") == {7}


def test_the_stage_7_handoff_names_fr_tester_gate(ops_root: Path) -> None:
    gate, host, tree, forge, _, said = _gate(ops_root, up=True, forge=FakeForge(state="MERGED"))
    gate_mod.stage_7(gate)
    assert any("gate:tester stays" in line for line in said)
    assert any(HANDOFF in line for line in said)


# ------------------------------------------------------- the evidence branch (T3)


def test_stage_8_archives_only_when_no_held_instance_follows(ops_root: Path) -> None:
    _record_stages(ops_root, 1, 3, 4, 5, 6, 7)
    gate, host, tree, forge, _, said = _gate(ops_root, up=True, forge=FakeForge(state="MERGED"))
    result = run(gate)  # gate:tester stays: the Test Plan's tester step has no outcome
    assert result.ran == (8,) and result.ok and result.handoff == HANDOFF, said
    assert ("push", "chore/ops-p") in tree.calls
    assert not [a for a in _fr_calls(tree) if a[:1] == ["archive"]]
    assert not [c for c in forge.calls if c[0] == "pr_create"]
    assert 8 not in _host(ops_root).stages()  # a rerun archives once nothing is held


def test_a_hand_passed_tester_instance_is_archived_by_the_next_rerun(ops_root: Path) -> None:
    """p3-r1: the push-only stage 8 is not recorded, so after the tester instance is
    passed by hand (`fr closeout outcome` + `fr gate pass`) a rerun archives and opens the
    housekeeping PR; until then the DevOps brief (which reads stage 8) is not finished."""
    _record_stages(ops_root, 1, 3, 4, 5, 6, 7)
    gate, host, tree, forge, _, said = _gate(ops_root, up=True, forge=FakeForge(state="MERGED"))
    assert run(gate).handoff == HANDOFF
    assert 8 not in _host(ops_root).stages()

    tree.fr(["closeout", "outcome", "--run", "run-1", "--step", "2", "--ran"])  # by hand
    forge.pr["labels"].append("gate:tester-passed")
    gate, host, tree2, forge, _, said = _gate(ops_root, up=True, forge=forge)
    result = run(gate)
    assert result.ok and result.ran == (8,) and result.handoff is None, said
    assert ["archive", "--branch", "feat/x", "--no-issues"] in _fr_calls(tree2)
    assert ("pr_create", {"head": "chore/ops-p", "base": "main"}) in forge.calls
    assert 8 in _host(ops_root).stages()


def test_stage_8_archives_and_opens_the_pr_when_last(ops_root: Path) -> None:
    _record_stages(ops_root, 1, 3, 4, 5, 6, 7)
    forge = FakeForge(state="MERGED")
    _tester_walked(ops_root, forge)
    gate, host, tree, forge, _, said = _gate(ops_root, up=True, forge=forge)
    result = run(gate)
    assert result.ok and result.handoff is None, said
    assert ["archive", "--branch", "feat/x", "--no-issues"] in _fr_calls(tree)
    assert ("pr_create", {"head": "chore/ops-p", "base": "main"}) in forge.calls


def test_publish_pushes_with_the_shared_lease(ops_root: Path) -> None:
    gate, host, tree, *_ = _gate(ops_root, up=True)
    gate.state.set_pushed("e" * 40)  # the tester walker's last push
    gate.publish(tree)
    assert tree.leases == ["e" * 40]
    assert gate.state.pushed() == tree.head()


def test_a_refresh_that_reopens_both_instances_keeps_the_second_distrusting_its_label(
    ops_root: Path,
) -> None:
    """Walking the first devops instance after a refresh never makes the second's stale
    `gate:<instance>-passed` label read as passed: reopened ops and forgotten stages are
    settled per instance (R7)."""
    _env_root(ops_root)
    state = _host(ops_root)
    for inst in ("ops-post@staging", "ops-post@prod"):
        for n in (4, 5, 6):
            state.mark(n, instance=inst)
    state.set_reopened({"post-staging", "post-prod"}, set())
    state.forget(4)
    labels = [*ENV_LABELS, "gate:ops-post@staging-passed", "gate:ops-post@prod-passed"]
    gate, host, tree, forge, said = _env_gate(ops_root, labels=labels)
    done6 = gate_mod.STAGE_BY_NUMBER[6].done

    gate.instance = "ops-post@staging"
    gate_mod.stage_4(gate)  # applies and settles only staging's reopened op
    assert _applied(host) == ["post-staging"]
    assert gate.state.reopened()[0] == {"post-prod"}
    state.mark(6, instance="ops-post@staging")  # staging's stage 6 done again

    gate.instance = "ops-post@prod"
    assert not done6(gate, gate.state.stages("ops-post@prod"))  # its op is still reopened
    gate.state.clear_reopened({"post-prod"})
    assert 6 in gate.state.forgotten("ops-post@prod")  # and its stage 6 still forgotten
    assert not done6(gate, gate.state.stages("ops-post@prod"))
    assert 6 not in gate.state.forgotten("ops-post@staging")


def test_an_old_state_files_forgotten_stages_hold_for_every_instance(tmp_path: Path) -> None:
    path = tmp_path / "old.json"
    path.write_text(json.dumps({"stages": [1, 3], "forgotten": [4, 5, 6, 7, 8]}))
    state = HostGateState(path)
    assert 6 in state.forgotten() and 6 in state.forgotten("ops-post@prod")
    state.mark(6, instance="ops-post@staging")
    assert 6 in state.forgotten("ops-post@prod") and 6 in state.forgotten()
    assert 6 not in state.forgotten("ops-post@staging")

    # p3-r3: the unscoped instance doing stage 6 again leaves every scoped one forgotten
    path.write_text(json.dumps({"stages": [1, 3], "forgotten": [4, 5, 6, 7, 8]}))
    state.mark(6, instance="ops-post")
    assert 6 not in state.forgotten("ops-post")
    assert 6 in state.forgotten("ops-post@prod")


def test_a_forgotten_record_of_the_wrong_shape_forgets_every_stage(tmp_path: Path) -> None:
    """Never fail open: an unreadable per-instance record holds every stage forgotten."""
    path = tmp_path / "bad.json"
    path.write_text(json.dumps({"forgotten_by_instance": ["6"]}))
    assert {6, 7} <= HostGateState(path).forgotten("ops-post@prod")
    path.write_text(json.dumps({"forgotten_scoped": [6], "forgotten": []}))
    assert 6 in HostGateState(path).forgotten("tester@prod")


def test_a_passed_label_does_not_hide_owed_or_forgotten_tester_work(ops_root: Path) -> None:
    """p3-r4: a `gate:tester@<env>-passed` label from before a refresh never releases the
    instance while it owes a step (one the refresh added) or its stage 7 was forgotten."""
    _env_root(ops_root)
    labels = [*ENV_LABELS, "gate:tester@staging-passed"]
    gate, *_ = _env_gate(ops_root, labels=labels)
    assert gate.tester_held("tester@staging")  # step 2 has no outcome
    gate.tree().fr(["closeout", "outcome", "--run", "run-1", "--step", "2", "--ran"])
    assert not gate.tester_held("tester@staging")
    gate.state.forget(4)  # a refresh: stage 7 must run again before the label is trusted
    assert gate.tester_held("tester@staging")
    gate.state.mark(7, instance="tester@staging")
    assert not gate.tester_held("tester@staging")


def test_a_hand_swapped_tester_pass_leaves_the_instance_held(ops_root: Path) -> None:
    """only-operator-approves R8: a `gate:tester@<env>-passed` label with no `fr:gate-pass`
    comment is no pass, so the walker holds the instance, also with its hold label gone."""
    _env_root(ops_root)
    gate, *_ = _env_gate(ops_root, labels=[*ENV_LABELS, "gate:tester@staging-passed"])
    gate.tree().fr(["closeout", "outcome", "--run", "run-1", "--step", "2", "--ran"])
    assert not gate.tester_held("tester@staging")  # fr's own pass, with its comment
    gate.forge.swapped = frozenset({"gate:tester@staging-passed"})  # type: ignore[attr-defined]
    gate.forge.pr["labels"].remove("gate:tester@staging")  # type: ignore[attr-defined]
    assert gate.tester_held("tester@staging")
    assert "gate:tester@staging" in gate.labels(fresh=True)


def test_the_preview_says_when_the_instances_cannot_be_read(
    ops_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """l-errors-r9: the default walk shown in place of an unreadable one is named so."""
    _env_root(ops_root)
    gate, *_ = _env_gate(ops_root)

    def broken(gate: Gate) -> tuple[str, ...]:
        raise gate_mod.StageFailed("step 2 names no instance", code=2)

    monkeypatch.setattr(gate_mod, "walk_instances", broken)
    text = "\n".join(gate_mod.preview(gate))
    assert "gate instances unreadable: step 2 names no instance; --yes refuses" in text


def test_r6_a_scoped_pass_label_the_host_has_not_recorded_is_rechecked_by_stage_6(
    ops_root: Path,
) -> None:
    _env_root(ops_root)
    labels = [*ENV_LABELS, "gate:ops-post@prod-passed"]
    gate, host, tree, forge, said = _env_gate(ops_root, labels=labels)
    gate.state.mark(1, head=HEAD)
    gate.state.mark(3)
    gate.state.mark(4, instance="ops-post@prod")
    gate.state.mark(5, instance="ops-post@prod")
    gate.instance = "ops-post@prod"
    assert not gate_mod.STAGE_BY_NUMBER[6].done(gate, gate.state.stages("ops-post@prod"))
    result = gate_mod.run(gate)
    assert 6 in result.ran or result.failed == 6, (result, said)

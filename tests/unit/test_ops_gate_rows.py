"""The ops-pre unit and the rows its ops name (spec 2026-12-batch-premerge-ops-coverage R14,
R15, R16): stage 2 passes only on a walk of each named row that neither the PR head nor the
artifact pin carries, and on a proof bound to this build and to the op's text. The ports are
`test_ops_gate`'s fakes; the ops workspace's files are real."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml
from fr.ops import gate as gate_mod
from fr.ops.evidence import record_op
from fr.ops.gate import run
from fr.run.model import save_run_state

from tests.unit.acceptance_helpers import FRAGMENTS_REL
from tests.unit.requirements_support import row, write_matrix
from tests.unit.test_ops_gate import (
    HEAD,
    PLAN,
    SPEC,
    FakeForge,
    _gate,
    _labelled,
    _plan_folder,
    _record_stages,
    _state,
)

OTHER = "b" * 40
OPS = """schema_version: 4
ops:
  - {id: walk-r1, summary: walk r1 live, phase: pre-merge, check: proof, rows: [r1]}
  - {id: post, summary: after merge, phase: post-merge, check: 'false', apply: deploy}
"""
SPEC_TEXT = (
    "# S\n\n## Verification\n\nstrategy: candidate\n- r1: prerelease — a person walks it\n"
    "- r2: prerelease — a person walks it\n\n## Test Plan\n\n- [tester] click the page\n"
)
WALK = {"strategy": "prerelease", "harness": "operator", "model": "human", "outcome": "pass",
        "at": "2026-12-30T10:00:00Z", "evidence": "ops: walk-r1 (op-walk-r1-1)"}  # fmt: skip


@pytest.fixture
def rows_root(tmp_path: Path) -> Path:
    root = tmp_path / "ops"
    (root / SPEC).parent.mkdir(parents=True)
    (root / SPEC).write_text(SPEC_TEXT)
    write_matrix(root, [row(SPEC, rid="r1", status="walk-owed")])
    (root / PLAN).mkdir(parents=True)
    (root / PLAN / "ops.yaml").write_text(OPS)
    _plan_folder(root)
    save_run_state(root, _state())
    return root


def _fragment(root: Path) -> Path:
    (path,) = (root / FRAGMENTS_REL).glob("*.yaml")
    return path


def _set_row(root: Path, **fields: object) -> None:
    path = _fragment(root)
    data = yaml.safe_load(path.read_text())
    data["rows"][0].update(fields)
    path.write_text(yaml.safe_dump(data, sort_keys=False))


def _proof(root: Path, *, head: str = HEAD, text: str | None = None) -> None:
    from fr.ops.load import load_ops
    from fr.ops.trust import op_text

    (lo,) = [x for x in load_ops(root / PLAN, root).ops if x.op.id == "walk-r1"]
    bound = {"head": head, "text": text or op_text(lo.op), "harness": "operator", "model": "human"}
    record_op(root, "p", op="walk-r1", result="proof", phase="pre-merge", attested_by="operator",
              **bound)  # fmt: skip


def _stage_2(root: Path, *, forge: FakeForge | None = None):  # type: ignore[no-untyped-def]
    """The gate at stage 2: stage 1 recorded, the walk op's live status DONE (proof)."""
    _record_stages(root, 1)
    gate, host, tree, forge, prompt, said = _gate(root, up=True, forge=forge)
    host.live = {"walk-r1": "DONE", "post": "OPEN"}
    host.how = {"walk-r1": "proof"}
    return gate, host, tree, forge, prompt, said


def test_stage_2_refuses_a_named_row_with_no_walk_whatever_its_status(rows_root: Path) -> None:
    _proof(rows_root)
    _set_row(rows_root, status="walked")  # a status alone walks nothing (R14)
    gate, host, tree, forge, prompt, said = _stage_2(rows_root)
    result = run(gate, "ops-pre")
    assert result.failed == 2 and "row r1 (named by walk-r1)" in result.why, result.why
    assert not _labelled(forge, "gate:ops-pre-passed")


def test_a_walk_the_pr_head_carries_does_not_count(rows_root: Path) -> None:
    _proof(rows_root)
    _set_row(rows_root, walks=[WALK], status="walked")
    gate, host, tree, forge, prompt, said = _stage_2(rows_root)
    rel = _fragment(rows_root).relative_to(rows_root).as_posix()
    tree.head_files[rel] = _fragment(rows_root).read_text()  # the PR carries the walk
    result = run(gate, "ops-pre")
    assert result.failed == 2 and "row r1" in result.why, result.why


def test_a_walk_on_the_ops_branch_passes(rows_root: Path) -> None:
    _proof(rows_root)
    _set_row(rows_root, walks=[WALK])  # status still walk-owed: it never counts
    gate, host, tree, forge, prompt, said = _stage_2(rows_root)
    result = run(gate, "ops-pre")
    assert result.ok, said
    assert _labelled(forge, "gate:ops-pre-passed")


def test_a_proof_from_a_head_with_other_product_code_does_not_count(rows_root: Path) -> None:
    _proof(rows_root, head=OTHER)
    _set_row(rows_root, walks=[WALK])
    gate, host, tree, forge, prompt, said = _stage_2(rows_root)
    result = run(gate, "ops-pre")
    assert result.failed == 2, said
    assert "the build moved" in result.why and OTHER[:12] in result.why
    assert "fr ops prove walk-r1 --plan" in result.why and "--note" in result.why
    assert "isolation exec" in result.why


def test_a_proof_from_a_clean_succession_counts(rows_root: Path) -> None:
    _proof(rows_root, head=OTHER)
    _set_row(rows_root, walks=[WALK])
    gate, host, tree, forge, prompt, said = _stage_2(rows_root)
    host.successors = {OTHER: (HEAD,)}
    assert run(gate, "ops-pre").ok, said


def test_a_proof_from_a_head_with_the_same_code_tree_counts(
    rows_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Under `repo` a moved head that changed only fr's own files (an op in `ops.yaml`) keeps
    the proof made before it: the code trees are the same (R15)."""
    monkeypatch.setattr("fr.run.code_tree.code_tree", lambda repo, rev="HEAD": "same tree")
    _proof(rows_root, head=OTHER)
    _set_row(rows_root, walks=[WALK])
    gate, host, tree, forge, prompt, said = _stage_2(rows_root)
    assert run(gate, "ops-pre").ok, said


def test_a_moved_head_still_asks_for_the_workspace_to_be_cut_again(rows_root: Path) -> None:
    _proof(rows_root)
    _set_row(rows_root, walks=[WALK])
    forge = FakeForge()
    forge.pr["head_oid"] = OTHER
    gate, host, tree, forge, prompt, said = _stage_2(rows_root, forge=forge)
    result = run(gate, "ops-pre")
    assert result.failed == 2 and "head moved" in result.why and "isolation down" in result.why


def test_an_op_that_moved_says_so_and_prints_the_command(rows_root: Path) -> None:
    _proof(rows_root, text="0" * 64)
    _set_row(rows_root, walks=[WALK])
    gate, host, tree, forge, prompt, said = _stage_2(rows_root)
    host.live["walk-r1"] = "OPEN"  # `fr ops status` reads the proof as not counting
    host.how = {}
    result = run(gate, "ops-pre")
    assert result.failed == 2
    assert "the op moved, not the build" in result.why
    assert "fr ops prove walk-r1 --plan" in result.why


def test_the_dod_ops_pre_group_lists_the_rows(rows_root: Path) -> None:
    from fr.run.dod import definition_of_done

    def group() -> dict[str, bool]:
        dod = definition_of_done(rows_root, _state())
        (pre,) = [g for g in dod.groups if g.name == "gate:ops-pre"]
        return {i.what: i.discharged for i in pre.items}

    _set_row(rows_root, status="walked")
    assert group()["row r1 (ops-pre)"] is False
    _set_row(rows_root, walks=[WALK])
    assert group()["row r1 (ops-pre)"] is True


def test_a_delivered_run_with_an_uncovered_row_is_warned_and_passes(rows_root: Path) -> None:
    write_matrix(
        rows_root,
        [{**row(SPEC, rid="r1", status="walk-owed"), "walks": [WALK]},
         row(SPEC, rid="r2", status="walk-owed")],
    )  # fmt: skip
    _proof(rows_root)
    gate, host, tree, forge, prompt, said = _stage_2(rows_root)
    result = run(gate, "ops-pre")
    assert result.ok, said
    assert any(line.startswith("warning:") and "r2 (prerelease)" in line for line in said)


def test_the_gate_applies_a_closed_op_that_names_rows_again_for_its_walk(
    rows_root: Path,
) -> None:
    """R13 inside the stage: a closed, recorded op that names rows still goes through
    `fr ops apply`, which runs nothing for it and writes the walk its closure owes."""
    _proof(rows_root)
    gate, host, tree, forge, prompt, said = _gate(rows_root, up=True)
    host.live = {"walk-r1": "DONE", "post": "OPEN"}
    host.how = {"walk-r1": "proof"}
    applied: list[str] = []
    real = host.fr

    def fr(args, *, terminal=False):  # type: ignore[no-untyped-def]
        inner = list(args)[list(args).index("--") + 1 :] if "--" in args else []
        if inner[1:3] == ["ops", "apply"]:
            applied.append(inner[3])
            return 0, f"{inner[3]}: DONE (proof) — already done; its rows walked"
        return real(args, terminal=terminal)

    host.fr = fr  # type: ignore[method-assign]
    gate_mod.apply_phase(gate, "pre-merge")
    assert applied == ["walk-r1"]

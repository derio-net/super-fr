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
    assert group()["row r1 (ops-pre)"] is False  # no op entry backs the walk (p2-r3)
    _proof(rows_root)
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


# --- review p2-r2, p2-r3, p2-r5 to p2-r8, p2-r11, p2-r12 -----------------------------------


def test_a_walk_whose_proof_is_from_another_build_does_not_count(rows_root: Path) -> None:
    """p2-r3: h2 walked on an old build, h1 proved again on this one: no pass."""
    _set_row(rows_root, harnesses=["h1", "h2"])
    _proof(rows_root, head=OTHER)  # op-walk-r1-1
    _proof(rows_root)  # op-walk-r1-2
    _set_row(rows_root, walks=[
        {**WALK, "harness": "h2", "evidence": "ops: walk-r1 (op-walk-r1-1)"},
        {**WALK, "harness": "h1", "evidence": "ops: walk-r1 (op-walk-r1-2)"},
    ])  # fmt: skip
    gate, host, tree, forge, prompt, said = _stage_2(rows_root)
    result = run(gate, "ops-pre")
    assert result.failed == 2 and "h2" in result.why, result.why
    assert "--harness h2 --model" in result.why  # p2-r11: the command per owed harness
    assert "--harness h1" not in result.why


def test_the_dod_drops_a_walk_whose_entry_a_later_open_record_took_back(rows_root: Path) -> None:
    from fr.run.dod import definition_of_done

    _proof(rows_root)
    _set_row(rows_root, walks=[WALK])
    record_op(rows_root, "p", op="walk-r1", result="open", phase="pre-merge", reason="redo")
    (pre,) = [g for g in definition_of_done(rows_root, _state()).groups if g.name == "gate:ops-pre"]
    assert {i.what: i.discharged for i in pre.items}["row r1 (ops-pre)"] is False


def test_an_all_na_row_names_rows_without_op(rows_root: Path) -> None:
    (rows_root / PLAN / "ops.yaml").write_text(OPS.replace(
        "check: proof, rows: [r1]}", "check: 'false', na_if: 'true', rows: [r1]}"))  # fmt: skip
    record_op(rows_root, "p", op="walk-r1", result="na", phase="pre-merge")
    gate, host, tree, forge, prompt, said = _stage_2(rows_root)
    host.live["walk-r1"] = "N/A"
    result = run(gate, "ops-pre")
    assert result.failed == 2 and "rows_without_op: {r1: <reason>}" in result.why, result.why


def test_a_record_with_no_head_says_so_not_that_the_op_moved(rows_root: Path) -> None:
    record_op(rows_root, "p", op="walk-r1", result="proof", phase="pre-merge",
              attested_by="operator")  # fmt: skip
    gate, host, tree, forge, prompt, said = _stage_2(rows_root)
    host.live["walk-r1"] = "OPEN"
    host.how = {}
    result = run(gate, "ops-pre")
    assert "recorded before fr bound it" in result.why and "the op moved" not in result.why


def test_a_checked_op_whose_record_the_pr_head_carries_is_applied_again(rows_root: Path) -> None:
    """p2-r7: the stage asks for a new entry, so a new walk can count."""
    (rows_root / PLAN / "ops.yaml").write_text(OPS.replace("check: proof", "check: 'true'"))
    record_op(rows_root, "p", op="walk-r1", result="done", phase="pre-merge")
    gate, host, tree, forge, prompt, said = _gate(rows_root, up=True)
    tree.snapshot_head()  # the PR carries that record
    host.live = {"walk-r1": "DONE", "post": "OPEN"}
    applies = []
    real = host.fr

    def fr(args, *, terminal=False):  # type: ignore[no-untyped-def]
        if "apply" in args:
            applies.append(list(args))
        return real(args, terminal=terminal)

    host.fr = fr  # type: ignore[method-assign]
    gate_mod.apply_phase(gate, "pre-merge")
    (argv,) = applies
    assert "--again" in argv and argv[argv.index("--run") + 1] == "run-1", argv


def test_stage_1_clears_the_pre_merge_ops_it_closed_from_the_reopened(rows_root: Path) -> None:
    """p2-r6: a second refresh must not exclude a proof made after the first reopened it."""
    _proof(rows_root)
    gate, host, tree, forge, prompt, said = _gate(rows_root, up=True)
    host.live = {"walk-r1": "DONE", "post": "OPEN"}
    host.how = {"walk-r1": "proof"}
    gate.state.set_reopened({"walk-r1", "post"}, {"op-walk-r1-1"})
    gate_mod.stage_1(gate)
    assert gate.state.reopened()[0] == frozenset({"post"})


def test_the_real_host_keeps_a_proof_over_a_clean_merge_of_main(tmp_path: Path) -> None:
    """p2-r2, with real git: on an open PR a clean merge of the default branch keeps the
    diff; a commit that changes a file does not."""
    from fr.commands.ops_gate_cmd import HostCheckout

    from tests.unit.settings_repo import git, make_repo

    root = make_repo(tmp_path)
    git(root, "checkout", "-q", "-b", "feat/x")
    (root / "a.txt").write_text("a\n")
    git(root, "add", "-A")
    git(root, "commit", "-qm", "pr")
    proved = git(root, "rev-parse", "HEAD").strip()
    git(root, "checkout", "-q", "main")
    (root / "m.txt").write_text("m\n")
    git(root, "add", "-A")
    git(root, "commit", "-qm", "main moves")
    git(root, "push", "-q", "origin", "main")
    git(root, "checkout", "-q", "feat/x")
    git(root, "fetch", "-q", "origin")
    git(root, "merge", "-q", "--no-edit", "origin/main")
    merged = git(root, "rev-parse", "HEAD").strip()
    host = HostCheckout(root)
    assert host.pr_succession(proved, merged)
    (root / "a.txt").write_text("changed\n")
    git(root, "commit", "-qam", "code moves")
    assert not host.pr_succession(proved, git(root, "rev-parse", "HEAD").strip())


def test_a_workspace_left_on_an_older_head_is_brought_to_the_new_one(
    rows_root: Path, tmp_path: Path
) -> None:
    """p2-r5, with real git: the evidence commit is kept and a proof binds to the new head;
    where the merge cannot go through, the printed command, run as printed, does it."""
    import re
    import shlex
    import subprocess

    from fr.ops.binding import pr_head
    from fr.ops.gate import StageFailed

    from tests.unit.settings_repo import git, make_repo

    class Tree:
        def __init__(self, path: Path) -> None:
            self.path = path

        def head(self) -> str:
            return git(self.path, "rev-parse", "HEAD").strip()

        def is_ancestor(self, sha: str) -> bool:
            done = subprocess.run(["git", "-C", str(self.path), "merge-base", "--is-ancestor",
                                   sha, "HEAD"], check=False)  # fmt: skip
            return done.returncode == 0

        def merge_commit(self, sha: str, message: str) -> str:
            git(self.path, "merge", "-q", "--no-edit", "-m", message, sha)
            return self.head()

    (tmp_path / "r").mkdir()
    root = make_repo(tmp_path / "r")
    git(root, "checkout", "-q", "-b", "feat/x")
    (root / "a.txt").write_text("1\n")
    git(root, "add", "-A")
    git(root, "commit", "-qm", "h1")
    git(root, "checkout", "-q", "-b", "chore/ops-p")
    (root / "evidence.md").write_text("proof\n")
    git(root, "add", "-A")
    git(root, "commit", "-qm", "evidence")
    git(root, "checkout", "-q", "feat/x")
    (root / "a.txt").write_text("2\n")
    git(root, "commit", "-qam", "h2")
    h2 = git(root, "rev-parse", "HEAD").strip()
    git(root, "push", "-q", "origin", "feat/x")
    git(root, "checkout", "-q", "chore/ops-p")
    gate, *_ = _gate(rows_root)
    (root / "a.txt").write_text("uncommitted\n")  # the merge cannot go through
    with pytest.raises(StageFailed) as caught:
        gate_mod._hold_head(gate, Tree(root), h2)  # type: ignore[arg-type]
    (command,) = re.findall(r"`(git -C \S+ merge --no-edit \S+)`", caught.value.why)
    git(root, "stash", "-q")  # "commit or stash what is uncommitted there"
    subprocess.run(shlex.split(command), check=True, capture_output=True)
    assert pr_head(root, "feat/x") == h2 and (root / "evidence.md").exists()
    git(root, "reset", "-q", "--hard", "HEAD~1")  # back on h1 + evidence
    gate_mod._hold_head(gate, Tree(root), h2)  # type: ignore[arg-type]
    assert pr_head(root, "feat/x") == h2 and (root / "evidence.md").exists()


def test_the_rows_without_op_hint_applied_as_printed_clears_the_row(rows_root: Path) -> None:
    import re

    (rows_root / PLAN / "ops.yaml").write_text(OPS.replace(
        "check: proof, rows: [r1]}", "check: 'false', na_if: 'true', rows: [r1]}"))  # fmt: skip
    record_op(rows_root, "p", op="walk-r1", result="na", phase="pre-merge")
    gate, host, tree, forge, prompt, said = _stage_2(rows_root)
    host.live["walk-r1"] = "N/A"
    first = run(gate, "ops-pre")
    assert "take `r1` out of the `rows:` of walk-r1" in first.why, first.why
    (left,) = re.findall(r"`(rows_without_op: \{r1: <reason>\})`", first.why)
    text = (rows_root / PLAN / "ops.yaml").read_text().replace(", rows: [r1]", "")
    (rows_root / PLAN / "ops.yaml").write_text(text + left.replace("<reason>", "lab only") + "\n")
    gate, host, tree, forge, prompt, said = _stage_2(rows_root)
    host.live["walk-r1"] = "N/A"
    assert run(gate, "ops-pre").ok, said


def test_a_proof_from_a_head_with_the_same_code_tree_counts_real_git(tmp_path: Path) -> None:
    """R15 with real git and the real code tree: a head that changed only fr's own files keeps
    the proof; one that changed product code does not."""
    from types import SimpleNamespace

    from fr.artifacts.paths import ARTIFACT_ROOT

    from tests.unit.settings_repo import git, make_repo

    root = make_repo(tmp_path)
    proved = git(root, "rev-parse", "HEAD").strip()
    (root / ARTIFACT_ROOT / "plans").mkdir(parents=True)
    (root / ARTIFACT_ROOT / "plans" / "ops.yaml").write_text("schema_version: 4\n")
    git(root, "add", "-A")
    git(root, "commit", "-qm", "an op added")
    head = git(root, "rev-parse", "HEAD").strip()
    gate = SimpleNamespace(pinned_head=lambda: head,
                           host=SimpleNamespace(pr_succession=lambda a, b: False))  # fmt: skip
    tree = SimpleNamespace(path=root)
    assert not gate_mod.build_moved(gate, tree, proved)  # type: ignore[arg-type]
    (root / "README.md").write_text("code\n")
    git(root, "commit", "-qam", "code")
    head = git(root, "rev-parse", "HEAD").strip()
    assert gate_mod.build_moved(gate, tree, proved)  # type: ignore[arg-type]

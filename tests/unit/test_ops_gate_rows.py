"""The ops-pre unit and the rows its ops name (spec 2026-12-batch-premerge-ops-coverage R14,
R15, R16): stage 2 passes only on a walk of each named row that neither the PR head nor the
artifact pin carries, and on a proof bound to this build and to the op's text. The ports are
`test_ops_gate`'s fakes; the ops workspace's files are real. The tests that take `make_rig` run
the unit and the commands it prints over real workspaces (`test_ops_publish`)."""

from __future__ import annotations

import re
import shlex
from pathlib import Path
from typing import Any

import pytest
import yaml
from fr.ops import gate as gate_mod
from fr.ops.evidence import record_op
from fr.ops.gate import run
from fr.run.model import save_run_state

from tests.unit.acceptance_helpers import FRAGMENTS_REL
from tests.unit.ops_unit_support import Answers, gate_of, isolated_fr, operator
from tests.unit.requirements_support import row, write_matrix
from tests.unit.settings_repo import git, land_on_main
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
from tests.unit.test_ops_publish import WALK as WALK_OP
from tests.unit.test_ops_publish import make_rig, ops_text

__all__ = ["make_rig", "operator"]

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


def test_a_proof_from_a_head_the_build_still_is_counts(rows_root: Path) -> None:
    _proof(rows_root, head=OTHER)
    _set_row(rows_root, walks=[WALK])
    gate, host, tree, forge, prompt, said = _stage_2(rows_root)
    host.successors = {OTHER: (HEAD,)}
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


def test_a_workspace_left_on_an_older_head_is_brought_to_the_new_one(
    rows_root: Path, tmp_path: Path
) -> None:
    """p2-r5, with real git: the evidence commit is kept and a proof binds to the new head;
    where the merge cannot go through, the printed command, run as printed, does it."""
    import re
    import shlex
    import subprocess

    from fr.commands.ops_gate_cmd import OpsWorkspace
    from fr.ops.binding import pr_head
    from fr.ops.gate import StageFailed

    from tests.unit.settings_repo import git, make_repo

    (tmp_path / "r").mkdir()
    root = make_repo(tmp_path / "r")
    git(root, "checkout", "-q", "-b", "feat/x")
    (root / "a.txt").write_text("1\n")
    git(root, "add", "-A")
    git(root, "commit", "-qm", "h1")
    h1 = git(root, "rev-parse", "HEAD").strip()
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
    gate.state.set_cut(h1)
    (root / "a.txt").write_text("uncommitted\n")  # the merge cannot go through
    with pytest.raises(StageFailed) as caught:
        gate_mod._hold_head(gate, OpsWorkspace(root), h2)
    (command,) = re.findall(r"`(git -C \S+ merge --no-edit \S+)`", caught.value.why)
    git(root, "stash", "-q")  # "commit or stash what is uncommitted there"
    subprocess.run(shlex.split(command), check=True, capture_output=True)
    assert pr_head(root, "feat/x") == h2 and (root / "evidence.md").exists()
    git(root, "reset", "-q", "--hard", "HEAD~1")  # back on h1 + evidence
    gate_mod._hold_head(gate, OpsWorkspace(root), h2)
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


# --- the unit over real workspaces: the commands it prints, and acceptance rows off -----------


def _unit(rig: Any) -> Any:
    gate, _ = gate_of(rig.root, "r1", rig.forge, Answers())
    return run(gate, "ops-pre")


def _run_first_printed(rig: Any, why: str) -> list[str]:
    """Run the first `fr` command *why* prints, as printed; all of them."""
    printed = re.findall(r"`fr (isolation exec [^`]+)`", why)
    assert printed, why
    code, out = isolated_fr(shlex.split(printed[0]), rig.root)
    assert code == 0, out
    return printed


def _live_walks(root: Path) -> list[dict[str, Any]]:
    (live,) = [r for r in yaml.safe_load(_fragment(root).read_text())["rows"] if r["id"] == "live"]
    return list(live.get("walks") or [])


def test_stage_2_prints_the_attestation_a_harness_still_owes(operator: None, make_rig: Any) -> None:
    """R16, l-tests-r6: the op is closed, attested on one of the row's two harnesses."""
    rig = make_rig(ops_text(WALK_OP.replace(", check: proof", "")))
    _set_row(rig.root, harnesses=["h1", "h2"])
    git(rig.root, "commit", "-qam", "feat: two harnesses")
    git(rig.root, "push", "-q", "origin", "feat/walk")
    rig.forge.pr["head_oid"] = git(rig.root, "rev-parse", "HEAD").strip()
    stopped = _unit(rig)
    assert stopped.failed == 1, stopped
    assert len(_run_first_printed(rig, stopped.why)) == 2  # one per harness: h1's is run

    held = _unit(rig)
    assert held.failed == 2 and "still owed on h2" in held.why, held
    (command,) = _run_first_printed(rig, held.why)
    assert "fr ops attest walk-live" in command and "--harness h2" in command

    assert _unit(rig).ok
    assert [w["harness"] for w in _live_walks(rig.ops_workspace)] == ["h1", "h2"]


def test_stage_2_prints_the_check_recorded_again(operator: None, make_rig: Any) -> None:
    """R16, l-tests-r6: a walk changed by hand is not the one `fr ops` wrote, so it does not
    count, though the op is closed; only a new record brings a new walk."""
    rig = make_rig(ops_text(WALK_OP.replace("check: proof", "check: 'true'")))
    assert _unit(rig).ok
    ops = rig.ops_workspace
    text = _fragment(ops).read_text()
    assert "model: op:walk-live" in text
    _fragment(ops).write_text(text.replace("model: op:walk-live", "model: someone"))
    git(ops, "commit", "-qam", "chore: a walk by hand")

    held = _unit(rig)
    assert held.failed == 2 and "row live (named by walk-live)" in held.why, held
    (command,) = _run_first_printed(rig, held.why)
    assert "fr ops apply walk-live" in command

    assert _unit(rig).ok
    assert [w["evidence"] for w in _live_walks(ops)] == [
        "ops: walk-live (op-walk-live-1)", "ops: walk-live (op-walk-live-2)"
    ]  # fmt: skip


def test_with_acceptance_rows_off_an_op_that_names_one_closes_and_passes(
    operator: None, make_rig: Any
) -> None:
    """R8, l-tests-r7: no walk is written and none is asked for."""
    rig = make_rig(ops_text(WALK_OP))
    git(rig.root, "checkout", "-q", "main")
    land_on_main(rig.root, "artifacts:\n  acceptance: off\n")
    git(rig.root, "checkout", "-q", "feat/walk")
    rig.pass_the_gate("walk-live")
    assert _live_walks(rig.ops_workspace) == []
    assert "gate:ops-pre-passed" in rig.forge.pr["labels"]


# --- what the unit says ----------------------------------------------------------------------


def test_a_build_that_cannot_be_read_is_not_said_to_have_changed(rows_root: Path) -> None:
    """l-errors-r3: the proof does not count, and the stage says what it could not read."""
    from fr.ops.gate import StageFailed

    _proof(rows_root, head=OTHER)
    _set_row(rows_root, walks=[WALK])
    gate, host, tree, forge, prompt, said = _stage_2(rows_root)

    def unread(proved: str, head: str, at: Path) -> bool:
        raise StageFailed("git timed out after 30s")

    host.proof_covers = unread  # type: ignore[method-assign]
    result = run(gate, "ops-pre")
    assert result.failed == 2, said
    assert "git timed out after 30s" in result.why and "run this again" in result.why
    assert "changed" not in result.why and "the build moved, the op did not" not in result.why


@pytest.mark.parametrize("head", ["--output=x", "abc1234", "A" * 40])
def test_a_recorded_head_that_is_no_full_sha_never_reaches_git(rows_root: Path, head: str) -> None:
    """l-security-r3: it comes from a journal the PR may have written."""
    _proof(rows_root, head=head)
    _set_row(rows_root, walks=[WALK])
    gate, host, tree, forge, prompt, said = _stage_2(rows_root)
    host.proof_covers = lambda *a: pytest.fail("asked git")  # type: ignore[method-assign]
    result = run(gate, "ops-pre")
    assert result.failed == 2 and "no full commit sha" in result.why, result.why


def test_a_row_whose_strategy_does_not_resolve_is_warned_about(rows_root: Path) -> None:
    """l-errors-r5: unknown is never covered, and the pass of a delivered run goes on. The
    control characters of its id do not reach the screen (l-security-r4)."""
    write_matrix(
        rows_root,
        [{**row(SPEC, rid="r1", status="walk-owed"), "walks": [WALK]},
         {**row(SPEC, rid="a\x1b[2J\x1b[Hforged", status="walk-owed"),
          "verify": "gone-strategy"}],
    )  # fmt: skip
    _proof(rows_root)
    gate, host, tree, forge, prompt, said = _stage_2(rows_root)
    assert run(gate, "ops-pre").ok, said
    (line,) = [s for s in said if s.startswith("warning:") and "gone-strategy" in s]
    assert "a[2J[Hforged" in line and "does not resolve" in line and "cannot be told" in line
    assert not any("\x1b" in s for s in said)


def test_a_coverage_that_cannot_be_read_is_warned_about(rows_root: Path) -> None:
    """R14, l-tests-r8: the run delivered, so an unread section warns and the pass goes on."""
    _proof(rows_root)
    _set_row(rows_root, walks=[WALK])
    (rows_root / SPEC).write_text(SPEC_TEXT.replace("- r2: prerelease", "- r2 prerelease"))
    gate, host, tree, forge, prompt, said = _stage_2(rows_root)
    assert run(gate, "ops-pre").ok, said
    (line,) = [s for s in said if s.startswith("warning:")]
    assert "whether each pre-merge row has an op cannot be told: cannot read the rows of" in line


def test_what_an_earlier_head_carried_stays_out_after_a_new_cut(rows_root: Path) -> None:
    """l-security-r1: step outcomes and walks of every head the host state knows."""
    from fr.artifacts.paths import ARTIFACT_ROOT
    from fr.ops import placement

    from tests.unit.test_ops_gate import SPEC_SLUG

    gate, host, tree, forge, prompt, said = _stage_2(rows_root)
    gate.state.add_asked(OTHER)
    gate.state.set_cut(HEAD)
    _set_row(rows_root, walks=[WALK])
    fragment = _fragment(rows_root).relative_to(rows_root).as_posix()
    outcome = (
        "<!-- fr:journal kind=discovery scope=spec id=test-plan-step-1 "
        "created=2026-12-01T00:00:00+00:00 -->\n### test-plan-step-1 · discovery · ran\n\nx\n"
    )
    then = {fragment: _fragment(rows_root).read_text(),
            f"{ARTIFACT_ROOT}/journals/specs/{SPEC_SLUG}.md": outcome}  # fmt: skip
    tree.show = lambda ref, path: then.get(path) if ref == OTHER else None  # type: ignore[method-assign]
    tree.list_files = lambda ref, folder: [p for p in then if ref == OTHER and p.startswith(folder)]  # type: ignore[method-assign]
    carried = placement.exclusions(gate, tree)
    assert "test-plan-step-1" in carried.entries_spec
    assert [w.evidence for w in carried.walks["r1"]] == [WALK["evidence"]]

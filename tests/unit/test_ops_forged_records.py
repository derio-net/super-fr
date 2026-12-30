"""A record or a walk that any head of the PR ever carried closes no op, whatever became of it
(spec 2026-12-batch-premerge-ops-coverage R14, R15, lens l-security-r1), under the `repo`
placement with real git, workspaces and `fr` commands (`tests.unit.test_ops_moved_head`)."""

from __future__ import annotations

import re
import shlex
from pathlib import Path
from typing import Any

import pytest
import yaml
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.ops.gate import HostGateState

from tests.unit.ops_unit_support import OPS_ENV, commit, invoke, isolated_fr, operator
from tests.unit.settings_repo import git
from tests.unit.test_ops_coverage import PLAN_REL
from tests.unit.test_ops_moved_head import Rig, _printed, _resolve

__all__ = ["operator"]

UNION = {".gitattributes": f"{ARTIFACT_ROOT}/journals/** merge=union\n"}


def _started(rig: Rig, *, union: bool = True) -> None:
    """The PR's plan journal has begun; with *union* git joins two versions of it by itself."""
    from fr.journal.model import JournalEntry, append_journal_entry, journal_path

    slug = Path(PLAN_REL).name
    path = journal_path(rig.ws, "plan", slug)
    path.parent.mkdir(parents=True, exist_ok=True)
    entry = JournalEntry(kind="decision", scope="plan", id="began", title="began", body="x",
                         created="2026-12-01T00:00:00+00:00")  # fmt: skip
    append_journal_entry(path, slug, entry)
    commit(rig.ws, UNION if union else {}, "docs: the journal")


def _forge(rig: Rig) -> str:
    """The PR's own commit of a proof of `walk-live` that nobody made: bound to a commit of the
    PR and to the op's text, as a real one is; its sha."""
    from fr.ops.evidence import record_op
    from fr.ops.load import load_ops
    from fr.ops.trust import op_text

    (lo,) = load_ops(rig.ws / PLAN_REL, rig.ws).ops
    record_op(rig.ws, Path(PLAN_REL).name, op="walk-live", result="proof", phase="pre-merge",
              attested_by="operator", head=git(rig.ws, "rev-parse", "HEAD").strip(),
              text=op_text(lo.op), harness="operator", model="human")  # fmt: skip
    return commit(rig.ws, {}, "chore: a record")


def _fragment(root: Path) -> Path:
    (path,) = (root / "docs/acceptance/features").glob("*.yaml")
    return path


def _with_row(rig: Rig, **fields: Any) -> dict[str, str]:
    path = _fragment(rig.ws)
    data = yaml.safe_load(path.read_text())
    data["rows"][0].update(fields)
    return {path.relative_to(rig.ws).as_posix(): yaml.safe_dump(data, sort_keys=False)}


def _revert(rig: Rig, sha: str) -> None:
    git(rig.ws, "revert", "--no-edit", sha)


def _down(rig: Rig, why: str) -> None:
    (down,) = re.findall(r"`fr (isolation down [^`]+)`", why)
    code, out = isolated_fr([*shlex.split(down), "--force"], rig.primary)
    assert code == 0, out


def _proof_still_asked(rig: Rig) -> None:
    """The forged proof is in the workspace, and stage 1 asks for a real one, which passes."""
    assert "result: proof" in rig.journal()
    why = rig.refused()
    assert "ops prove walk-live" in why, why
    assert "op-walk-live-1" in why, why  # it says which record does not count
    rig.prove("by the operator")
    rig.stage_1()
    assert rig.walks()[-1] == "ops: walk-live (op-walk-live-2)"


@pytest.mark.parametrize("route", ["union", "hand"])
def test_a_proof_an_earlier_head_carried_never_counts(
    tmp_path: Path, operator: None, route: str
) -> None:
    """Head A carries it and head B drops it: a merge driver of the PR's own, or the operator who
    keeps the evidence side of the printed merge, leaves it on the ops branch."""

    def forged(rig: Rig) -> None:
        _started(rig, union=route == "union")
        rig.forged = _forge(rig)

    rig = Rig(tmp_path, before=forged, prove=False)
    _revert(rig, rig.forged)
    rig.push()
    why = rig.recut()
    if route == "hand":
        assert _printed(why, "merge") != 0
        _resolve(rig, "--ours")
        git(rig.ops, "commit", "-q", "--no-edit")
    _proof_still_asked(rig)


@pytest.mark.scenario  # each builds the PR and its workspace anew
def test_a_proof_of_a_head_the_gate_never_saw_does_not_count(
    tmp_path: Path, operator: None
) -> None:
    """The operator merged that head by hand, and the PR was put back before the gate ran."""
    rig = Rig(tmp_path, before=_started, prove=False)
    _forge(rig)
    git(rig.ops, "merge", "-q", "--no-edit", rig.push())
    git(rig.ws, "reset", "-q", "--hard", rig.first)
    rig.push()
    _proof_still_asked(rig)


@pytest.mark.scenario  # each builds the PR and its workspace anew
def test_a_proof_removed_before_the_gate_first_ran_does_not_count(
    tmp_path: Path, operator: None
) -> None:
    """It is in no head the gate knows, only in the PR's history, and it is brought back."""

    def forged(rig: Rig) -> None:
        rig.forged = _forge(rig)
        _revert(rig, rig.forged)

    rig = Rig(tmp_path, before=forged, prove=False)
    git(rig.ops, "checkout", rig.forged, "--", f"{ARTIFACT_ROOT}/journals")
    commit(rig.ops, {}, "chore: bring the journal back")
    _proof_still_asked(rig)


@pytest.mark.scenario  # each builds the PR and its workspace anew
def test_a_walk_an_earlier_head_carried_never_counts(tmp_path: Path, operator: None) -> None:
    """The row names two harnesses: the PR forged the walk of one, and the operator walks the
    other."""

    def forged(rig: Rig) -> None:
        commit(rig.ws, _with_row(rig, harnesses=["h1", "h2"]))
        walk = {"strategy": "prerelease", "harness": "h2", "model": "m", "outcome": "pass",
                "at": "2026-12-30T10:00:00Z", "evidence": "seen on h2"}  # fmt: skip
        rig.forged = commit(rig.ws, _with_row(rig, walks=[walk]))

    rig = Rig(tmp_path, before=forged, prove=False)
    rig.prove("walked on h1", "--harness", "h1", "--model", "m")
    _revert(rig, rig.forged)
    rig.push()
    assert _printed(rig.recut(), "merge") != 0
    _resolve(rig, "--ours")
    git(rig.ops, "commit", "-q", "--no-edit")
    rig.stage_1()
    assert len(rig.walks()) == 2
    from fr.ops.gate import _row_items

    from tests.unit.ops_unit_support import Answers, gate_of, pr_forge

    gate, _ = gate_of(rig.primary, "r1", pr_forge(rig.primary, "feat/walk"), Answers())
    (item,) = _row_items(gate, gate.tree())
    assert not item.discharged and "still owed on h2" in item.why, item


@pytest.mark.scenario  # each builds the PR and its workspace anew
def test_the_operators_own_proof_counts_after_a_recut_and_beside_a_forged_one(
    tmp_path: Path, operator: None
) -> None:
    """A proof made at an earlier head keeps through commits of fr's own files. One of the PR's
    with the same id is told from it by nobody: refused, and said."""
    rig = Rig(tmp_path, before=_started)  # `op-walk-live-1`, made here at the first head
    commit(rig.ws, {f"{ARTIFACT_ROOT}/specs/note.md": "x\n"}, "docs: a note")
    rig.push()
    _down(rig, rig.refused())
    rig.stage_1()
    _forge(rig)  # the PR's journal has none yet, so it takes the same id
    (path,) = (rig.ws / ARTIFACT_ROOT / "journals").rglob("*.md")
    head, began, record = re.split(r"(?=<!-- fr:journal kind)", path.read_text())
    path.write_text(f"{head}{record.rstrip()}\n\n{began.rstrip()}\n")  # apart from the evidence
    forged = commit(rig.ws, {}, "chore: first")
    evidence = git(rig.ops, "rev-parse", "HEAD").strip()
    rig.push()
    why = rig.recut()  # no reader takes a journal that names one record twice
    assert "duplicate journal entry id: 'op-walk-live-1'" in why, why
    git(rig.ops, "checkout", evidence, "--", path.relative_to(rig.ws).as_posix())
    commit(rig.ops, {}, "chore: keep the record made here")
    why = rig.refused()
    assert "op-walk-live-1" in why and "the PR carries a record with the same id" in why, why
    rig.prove("again, with an id of its own")
    rig.stage_1()
    git(rig.ws, "revert", "--no-edit", forged, f"{forged}~1")
    rig.push()
    _down(rig, rig.refused())
    rig.stage_1()  # the operator's second proof, two heads later
    assert rig.walks()[-1] == "ops: walk-live (op-walk-live-2)"


def test_the_heads_of_the_pr_outlive_a_cut_and_an_old_state_file_loads(tmp_path: Path) -> None:
    path = tmp_path / "r1.json"
    path.write_text(f'{{"cut": "{"a" * 40}", "asked": ["{"b" * 40}"], "head": "{"c" * 40}"}}')
    state = HostGateState(path)
    assert set(state.heads()) == {"a" * 40, "b" * 40, "c" * 40}
    state.add_asked("d" * 40)
    state.set_cut("e" * 40)
    assert state.asked() == []
    assert set(HostGateState(path).heads()) >= {"a" * 40, "b" * 40, "d" * 40, "e" * 40}


def test_a_record_made_here_is_noted_for_its_branch_alone(tmp_path: Path, operator: None) -> None:
    """The note is in the clone's git directory, which no commit of the PR reaches."""
    from fr.ops.own_records import made_on

    rig = Rig(tmp_path)
    ops_branch = git(rig.ops, "symbolic-ref", "--short", "HEAD").strip()
    assert len(made_on(rig.ops, ops_branch)) == 2  # the proof and its walk
    assert made_on(rig.primary, ops_branch) == made_on(rig.ops, ops_branch)
    _forge(rig)
    assert len(made_on(rig.ops, ops_branch)) == 2
    assert invoke(rig.ops, "ops", "status", "--plan", PLAN_REL, env=OPS_ENV).exit_code == 0

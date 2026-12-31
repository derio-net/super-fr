"""A record or a walk that any head of the PR ever carried closes no op, whatever became of it
(spec 2026-12-batch-premerge-ops-coverage R14, R15, lens l-security-r1), under the `repo`
placement with real git, workspaces and `fr` commands (`tests.unit.test_ops_moved_head`)."""

from __future__ import annotations

import contextlib
import re
import shlex
from pathlib import Path
from typing import Any

import pytest
import yaml
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.ops.gate import HostGateState

from tests.unit.ops_unit_support import (
    OPS_ENV,
    Answers,
    commit,
    gate_of,
    invoke,
    isolated_fr,
    operator,
    pr_forge,
    publish,
)
from tests.unit.settings_repo import git
from tests.unit.test_ops_coverage import PLAN_REL, SPEC_REL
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


# --- an earlier head that cannot be read (l-errors-r6) ---------------------------------------


def _files(rig: Rig) -> dict[str, str]:
    """The three files a gate reads at a head, as repo paths."""
    from fr.archive import spec_slug_of

    return {
        "fragment": _fragment(rig.ws).relative_to(rig.ws).as_posix(),
        "journal": f"{ARTIFACT_ROOT}/journals/specs/{spec_slug_of(Path(SPEC_REL))}.md",
        "phase": f"{PLAN_REL}/02.yaml",
    }


def _outcome(*, created: bool = True) -> str:
    """A Test Plan outcome of step 1; without *created* no reader takes the journal."""
    at = " created=2026-12-01T00:00:00+00:00" if created else ""
    return (
        f"<!-- fr:journal kind=discovery scope=spec id=test-plan-step-1{at} -->\n"
        "### test-plan-step-1 · discovery · Test Plan step 1: ran\n\nforged\n"
    )


def _manual_phase(at: str) -> str:
    return (
        "schema_version: 4\nphase: {number: 2, title: Look, tag: manual, depends_on: []}\n"
        f"state:\n  completion: {{at: '{at}', note: seen, observed_prs: []}}\n"
    )


def _with_a_step(rig: Rig) -> None:
    """The run's spec has one Test Plan step the ops-post gate walks."""
    spec = rig.ws / SPEC_REL
    text = spec.read_text().replace(
        "strategy: candidate\n", "strategy: candidate\ngate: ops-post\n"
    )
    spec.write_text(text + "\n## Test Plan\n\n1. [ops-post] Look at the page\n")
    commit(rig.ws, {}, "docs: the test plan")


def _broken_then_repaired(rig: Rig, broken: dict[str, str], *, rewritten: bool = False) -> str:
    """The PR gains *broken* at one head, which the gate is asked about, and loses it at the next
    (*rewritten*: by a force-push), to which the printed commands bring the workspace; the broken
    head."""
    commit(rig.ws, broken, "feat: a file that does not parse")
    bad = rig.push()
    assert "was cut from" in rig.refused()
    if rewritten:
        git(rig.ws, "reset", "-q", "--hard", "HEAD~1")
        commit(rig.ws, {f"{ARTIFACT_ROOT}/specs/note.md": "x\n"}, "docs: a note")
    else:
        _revert(rig, "HEAD")
    rig.push()
    _down(rig, rig.refused())
    rig.stage_1()
    return bad


def _gate(rig: Rig, forge: Any = None) -> tuple[Any, list[str]]:
    return gate_of(rig.primary, "r1", forge or pr_forge(rig.primary, "feat/walk"), Answers())


def _exclusions(rig: Rig) -> tuple[Any, list[str]]:
    from fr.ops import placement

    gate, said = _gate(rig)
    return placement.exclusions(gate, gate.tree()), said


def _broken(rig: Rig) -> dict[str, str]:
    """Each of the three files, broken: the fragment and the phase file by a line, the journal by
    an entry with no time."""
    files = _files(rig)
    return {
        files["fragment"]: "rows: [: broken\n" + (rig.ws / files["fragment"]).read_text(),
        files["journal"]: _outcome(created=False),
        files["phase"]: "phase: [: broken\n",
    }


def test_a_file_an_earlier_head_broke_does_not_hold_the_pass(
    tmp_path: Path, operator: None
) -> None:
    """The PR repaired it and the printed re-cut was run: stages 1 and 2 pass, by the notes."""
    from fr.ops.gate import run

    rig = Rig(tmp_path)
    _broken_then_repaired(rig, _broken(rig))
    forge = pr_forge(rig.primary, "feat/walk")
    publish(rig.ws, "r1", forge)
    gate, said = _gate(rig, forge)
    result = run(gate, "ops-pre")
    assert result.ok, (result, said)


@pytest.mark.scenario  # each builds the PR and its workspace anew
@pytest.mark.parametrize("case", ["kept", "gone", "dropped"])
def test_the_post_merge_unit_passes_an_earlier_head_it_cannot_read(
    tmp_path: Path, operator: None, monkeypatch: pytest.MonkeyPatch, case: str
) -> None:
    """Every file broken at that head, or the head gone from the clone. The forged outcome a merge
    kept from it never counts: the step is asked, and what the stage records does count. With
        nothing kept, the first record takes the id the broken file has; the printed command makes
        another."""
    from fr.ops.gate import _say_done, run

    rig, gone = Rig(tmp_path, before=_with_a_step), case == "gone"
    bad = _broken_then_repaired(rig, _broken(rig), rewritten=gone)
    if case != "dropped":
        commit(rig.ops, {_files(rig)["journal"]: _outcome()}, "chore: what a hand merge kept")
    if gone:
        _lose(rig, bad)
    git(rig.ws, "push", "-q", "origin", "HEAD:main")
    forge = pr_forge(rig.primary, "feat/walk")
    publish(rig.ws, "r1", forge)
    forge.passed_at(forge.pr["head_oid"], "r1", _digest(forge))
    forge.pr.update(state="MERGED")
    calls: list[list[str]] = []

    def fr(args: Any, cwd: Path, *, terminal: bool = False) -> tuple[int, str]:
        calls.append(list(args))
        if list(args[:2]) in (["isolation", "verify-merge"], ["gate", "pass"]):
            return 0, ""  # the forge's answers, which have their own tests
        return isolated_fr(args, cwd, terminal=terminal)

    monkeypatch.setattr("fr.triage.gitseam.run_this_fr", fr)
    gate, said = _gate(rig, forge)
    result = run(gate, "ops-post")
    if case == "dropped":
        assert result.failed == 6, (result, said)
        (command,) = re.findall(r"fr (isolation exec .* closeout outcome .*)", result.why)
        code, out = isolated_fr(shlex.split(command), rig.primary)
        assert code == 0, out
        gate, said = _gate(rig, forge)
        calls[:] = [shlex.split(command.split(" -- fr ")[1])]
        result = run(gate, "ops-post")
    assert result.ok, (result, said)
    (outcome,) = [c for c in calls if c[:2] == ["closeout", "outcome"]]
    assert "--supersede" in outcome
    assert ["gate", "pass"] in [c[:2] for c in calls]
    warned = [s for s in said if s.startswith("warning:") and bad[:12] in s]
    assert len(warned) == len(set(warned)) == (1 if gone else 2), said
    assert _say_done(gate) is None, said  # the Definition of Done reads the ticks too


def _digest(forge: Any) -> str:
    from fr.verification.lifecycle import parse_owed

    (owed,) = [o for c in forge.comments if (o := parse_owed(c["body"])) is not None]
    return str(owed.digest)


def _lose(rig: Rig, sha: str) -> None:
    """*sha*'s commit is in this clone no more, as after a prune."""
    path = rig.primary / ".git/objects" / sha[:2] / sha[2:]
    path.unlink()


@pytest.mark.scenario  # each builds the PR and its workspace anew
@pytest.mark.parametrize(
    "written",
    [
        "at: '2026-12-01T10:00:00Z'",
        'at: "\\u0032026-12\\x2d01T10:00:\\\n        00Z"',
        "at: 2026-12-01T10:00:00Z",
    ],
)
def test_what_an_unreadable_file_may_carry_never_counts_and_a_new_record_does(
    tmp_path: Path, operator: None, written: str
) -> None:
    """Each kind, kept by a merge: the walk however its file wrote it, the tick, the outcome."""
    rig = Rig(tmp_path)
    files = _files(rig)
    walk = {"strategy": "live", "harness": "operator", "model": "human", "outcome": "pass",
            "at": "2026-12-01T10:00:00Z", "evidence": "forged"}  # fmt: skip
    _broken_then_repaired(rig, {
        files["fragment"]: f"rows: [: broken\n  - {written}\n",
        files["journal"]: _outcome() + _outcome(created=False),
        files["phase"]: "phase: [: broken\n" + _manual_phase("2026-12-01T10:00:00Z"),
    })  # fmt: skip
    data = yaml.safe_load(_fragment(rig.ops).read_text())
    mine = {**walk, "at": "2026-12-02T10:00:00Z", "evidence": "walked"}
    data["rows"][1]["walks"] = [walk, mine]
    kept = {files["fragment"]: yaml.safe_dump(data, sort_keys=False),
            files["journal"]: _outcome(),
            files["phase"]: _manual_phase("2026-12-01T10:00:00Z")}  # fmt: skip
    commit(rig.ops, kept, "chore: what a hand merge kept")

    carried, said = _exclusions(rig)
    assert [w.evidence for w in carried.walks["plain"]] == ["forged"]
    assert carried.entries_spec == {"test-plan-step-1"} and carried.manual_ticks == {2}
    assert len([s for s in said if "cannot be read" in s]) == 3, said

    commit(rig.ops, {files["phase"]: _manual_phase("2026-12-02T10:00:00Z")}, "chore: ticked here")
    assert _exclusions(rig)[0].manual_ticks == set()


@pytest.mark.scenario  # each builds the PR and its workspace anew
def test_a_head_that_is_gone_leaves_out_what_was_there_and_nothing_later(
    tmp_path: Path, operator: None
) -> None:
    rig = Rig(tmp_path)
    files = _files(rig)
    bad = _broken_then_repaired(rig, {"extra.py": "x\n"}, rewritten=True)
    commit(rig.ops, {files["journal"]: _outcome()}, "chore: what a hand merge kept")
    _lose(rig, bad)
    carried, said = _exclusions(rig)
    assert carried.entries_spec == {"test-plan-step-1"}
    assert [s for s in said if bad[:12] in s], said
    later = _outcome().replace("step-1", "step-1-2")
    commit(rig.ops, {files["journal"]: _outcome() + "\n" + later,
                     files["phase"]: _manual_phase("2026-12-02T10:00:00Z")})  # fmt: skip
    carried, _ = _exclusions(rig)
    assert carried.entries_spec == {"test-plan-step-1"} and carried.manual_ticks == set()


@pytest.mark.scenario  # each builds the PR and its workspace anew
@pytest.mark.parametrize("which", ["fragment", "journal", "phase"])
def test_the_current_head_that_cannot_be_read_refuses_and_is_named(
    tmp_path: Path, operator: None, which: str
) -> None:
    """The workspace's own copy is repaired, so only the head is broken; the printed way out is a
    repair on the PR."""
    from fr.ops.gate import StageFailed

    rig = Rig(tmp_path)
    rel, sets = _files(rig)[which], {"fragment": "walks", "journal": "entries_spec"}
    good = (rig.ws / rel).read_text() if (rig.ws / rel).is_file() else None
    commit(rig.ws, {rel: _broken(rig)[rel]}, "feat: a file that does not parse")
    bad = rig.push()
    _down(rig, rig.refused())
    with contextlib.suppress(StageFailed):  # the workspace has the broken file too
        rig.stage_1()
    fixed = good if good is not None else _manual_phase("2026-12-02T10:00:00Z")
    commit(rig.ops, {rel: fixed if which != "journal" else _outcome()}, "chore: repaired here")
    read = sets.get(which, "manual_ticks")
    with pytest.raises(StageFailed) as caught:
        getattr(_exclusions(rig)[0], read)
    assert bad[:12] in caught.value.why and rel in caught.value.why, caught.value.why
    assert "repair it there, push, and run this again" in caught.value.why

    _revert(rig, "HEAD")
    rig.push()
    _down(rig, rig.refused())
    try:
        rig.stage_1()
    except StageFailed as exc:  # the repair made here and the PR's: the printed merge joins them
        assert _printed(exc.why, "merge") != 0
        _resolve(rig, "--ours")
        git(rig.ops, "commit", "-q", "--no-edit")
        rig.stage_1()
    getattr(_exclusions(rig)[0], read)

"""The verbs are one-entry records (spec 2026-09-25-lean-cost-aware-process
§5.C.6, §7 item 11): each builds a single-entry record and hands it to the
same apply engine `fr run resolve --record` uses, keeping its flags, exit
codes and refusals, and printing one line on success."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.cli import app
from fr.record import apply as engine
from fr.version_floor import CEILING_VERSION
from typer.testing import CliRunner

from tests.unit.acceptance_helpers import fragments_text, write_matrix_fragments

pytestmark = pytest.mark.own_artifacts

SLUG = "2026-09-25-verbs"
PLAN_REL = f"{ARTIFACT_ROOT}/plans/{SLUG}"


def _git(root: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(root), *args], check=True, capture_output=True, text=True
    ).stdout


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    from fr.plan_ops import PhaseSpec, create

    root = (tmp_path / "repo").resolve()
    subprocess.run(["git", "init", "-q", "-b", "main", str(root)], check=True)
    _git(root, "config", "user.email", "t@example.com")
    _git(root, "config", "user.name", "T")
    (root / "seed").write_text("seed\n")
    _git(root, "add", "-A")
    _git(root, "commit", "-qm", "seed")
    _git(root, "checkout", "-qb", "feat/verbs")
    (root / "docs").mkdir()
    (root / "docs" / "spec.md").write_text(
        "# spec\n\n## Implementation Plans\n\n| Plan | Repo | File | Depends on |\n|--|--|--|--|\n"
    )
    create(
        repo_root=root,
        slug=SLUG,
        spec="docs/spec.md",
        target_repo="derio-net/super-fr",
        fr_version=f">=3.0.0,<{CEILING_VERSION}",
        phases=[
            PhaseSpec(
                number=1,
                title="P1",
                tasks=({"number": 1, "title": "t", "steps": [{"id": "P1.T1.S1", "text": "do"}]},),
                skeleton=True,
            )
        ],
        prose="# p\n",
    )
    (root / "docs" / "acceptance").mkdir()
    write_matrix_fragments(root, "# the registry\norg: derio-net\nrepo: super-fr\nrows:\n")
    _git(root, "add", "-A")
    _git(root, "commit", "-qm", "plan", "--no-verify")
    return root


def _fr(root: Path, argv: list[str]):
    return CliRunner().invoke(app, argv, env={**os.environ, "FR_REPO_ROOT": str(root)})


@pytest.fixture
def spy(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str | None, object]]:
    calls: list[tuple[str | None, object]] = []
    real = engine.apply_record

    def recording(repo_root, run_id, record, **kw):
        calls.append((run_id, record))
        return real(repo_root, run_id, record, **kw)

    monkeypatch.setattr(engine, "apply_record", recording)
    return calls


def _one_line(result) -> str:
    assert result.exit_code == 0, result.output
    lines = result.stdout.splitlines()
    assert len(lines) == 1, result.stdout
    return lines[0]


def _clean(root: Path) -> None:
    assert _git(root, "status", "--porcelain", "--", "docs").strip() == "", _git(
        root, "status", "--porcelain"
    )


JOURNAL_ADD = [
    "journal", "add", "--scope", "plan", "--slug", SLUG, "--kind", "finding",
    "--state", "open", "--phase", "1", "--id", "f1", "--title", "a finding",
]  # fmt: skip


def test_journal_add_is_a_one_entry_record(repo: Path, spy) -> None:
    line = _one_line(_fr(repo, JOURNAL_ADD))

    assert "f1" in line
    [(run_id, record)] = spy
    assert run_id is None and [e.id for e in record.journal] == ["f1"]
    _clean(repo)


def test_journal_add_keeps_its_refusals(repo: Path, spy) -> None:
    assert _fr(repo, JOURNAL_ADD).exit_code == 0
    again = _fr(repo, JOURNAL_ADD)
    assert again.exit_code == 2
    assert "already exists" in again.output
    untagged = _fr(repo, [a for a in JOURNAL_ADD if a not in ("--phase", "1")])
    assert untagged.exit_code == 2 and "--phase N or --global" in untagged.output


def test_journal_resolve_is_a_one_entry_record(repo: Path, spy) -> None:
    assert _fr(repo, JOURNAL_ADD).exit_code == 0
    spy.clear()
    resolve = [
        "journal", "resolve", "--scope", "plan", "--slug", SLUG, "--id", "f1",
        "--state", "fixed", "--note", "done", "--phase", "1",
    ]  # fmt: skip
    line = _one_line(_fr(repo, resolve))

    assert line == "f1 → fixed (record f1-resolved)"
    [(run_id, record)] = spy
    assert run_id is None and [r.id for r in record.resolves] == ["f1"]
    _clean(repo)
    missing = _fr(repo, [*resolve[:7], "nope", *resolve[8:]])
    assert missing.exit_code == 2


def test_plan_edit_tick_and_complete_are_one_entry_records(repo: Path, spy) -> None:
    line = _one_line(_fr(repo, ["plan", "edit", str(repo / PLAN_REL), "--tick", "P1.T1.S1"]))
    assert line == "ticked P1.T1.S1 → x"
    [(_, record)] = spy
    assert [t.id for t in record.tick_items()] == ["P1.T1.S1"]
    _clean(repo)

    spy.clear()
    line = _one_line(_fr(repo, ["plan", "edit", str(repo / PLAN_REL), "--complete-phase", "1"]))
    assert line.startswith("phase 1: marked complete")
    [(_, record)] = spy
    assert record.complete is not None and record.complete.phase == 1
    _clean(repo)

    unknown = _fr(repo, ["plan", "edit", str(repo / PLAN_REL), "--tick", "P1.T9.S9"])
    assert unknown.exit_code == 2


def test_plan_edit_rewrites_only_the_state_block_it_changes(repo: Path) -> None:
    """gh#502: a tick re-dumped the whole phase file, so a hand-styled scalar
    elsewhere was restyled and one flipped state became a whole-file diff."""
    phase = repo / PLAN_REL / "01.yaml"
    text = phase.read_text()
    styled = text.replace("text: |-\n      do\n", 'text: "do,\\n  styled by hand"\n')
    assert styled != text, "fixture shape moved; restyle a scalar it still has"
    phase.write_text("# kept: a comment the dumper would drop\n" + styled)
    _git(repo, "commit", "-qam", "hand edit")
    head = phase.read_text()[: phase.read_text().index("state:\n")]

    for argv in (["--tick", "P1.T1.S1"], ["--complete-phase", "1"]):
        assert _fr(repo, ["plan", "edit", str(repo / PLAN_REL), *argv]).exit_code == 0
        assert phase.read_text().startswith(head), f"{argv[0]} rewrote outside `state:`"

    changed = _git(repo, "diff", "--numstat", "HEAD~2", "--", str(phase)).split()
    assert int(changed[0]) + int(changed[1]) <= 6, changed


def test_acceptance_add_and_set_status_are_one_entry_records(repo: Path, spy) -> None:
    add = [
        "acceptance", "add", "--id", "row-a", "--capability", "c", "--acceptance", "a",
        "--origin", f"super-fr:{ARTIFACT_ROOT}/specs/spec.md", "--status", "not-implemented",
    ]  # fmt: skip
    line = _one_line(_fr(repo, add))
    assert line == "added row row-a (not-implemented)"
    [(_, record)] = spy
    assert [a.id for a in record.acceptance] == ["row-a"]
    _clean(repo)

    spy.clear()
    move = ["acceptance", "set-status", "--id", "row-a", "--status", "unwired", "--notes", "why"]
    line = _one_line(_fr(repo, move))
    assert line == "row-a: not-implemented → unwired"
    assert len(spy) == 1
    _clean(repo)

    assert _fr(repo, add).exit_code == 2  # duplicate id, refused as before
    assert _fr(repo, [*move[:3], "nope", *move[4:]]).exit_code == 2


def test_run_resolve_record_routes_through_the_engine(tmp_path: Path, spy) -> None:
    from tests.unit.record_support import (
        RUN,
        commit_all,
        fr,
        implement_record,
        started_run,
        write_record,
    )

    root = started_run(tmp_path)
    record = write_record(root, implement_record())
    commit_all(root)
    argv = ["run", "resolve", RUN, "--step", "implement-phase", "--item", "phase/1"]
    out = fr(root, [*argv, "--record", str(record)])

    assert out.exit_code == 0, out.output
    [(run_id, _)] = spy
    assert run_id == RUN


# --- p3-r5: a record's acceptance entry is create-only OR move-only ----------


def _row_record(**fields: object):
    from fr.record.model import AcceptanceItem, StepRecord

    return StepRecord(acceptance=(AcceptanceItem.model_validate(fields),))


def test_a_record_acceptance_entry_with_capability_is_create_only(repo: Path) -> None:
    create = {
        "id": "row-a", "capability": "c", "acceptance": "a",
        "origin": (f"super-fr:{ARTIFACT_ROOT}/specs/spec.md",), "status": "not-implemented",
    }  # fmt: skip
    target = engine.RecordTarget(message="m")
    engine.apply_record(repo, None, _row_record(**create), target=target)
    matrix = fragments_text(repo)

    # The same entry again is a no-op (a retry heals, p3-r3) …
    engine.apply_record(repo, None, _row_record(**create), target=target)
    assert fragments_text(repo) == matrix
    # … but a create naming an existing id with anything different is refused.
    with pytest.raises(engine.RecordRefusedError, match="already exists"):
        engine.apply_record(
            repo, None, _row_record(**{**create, "capability": "other"}), target=target
        )
    assert fragments_text(repo) == matrix


def test_a_record_acceptance_entry_without_capability_is_move_only(repo: Path) -> None:
    target = engine.RecordTarget(message="m")
    with pytest.raises(engine.RecordRefusedError, match="no such row"):
        engine.apply_record(
            repo, None, _row_record(id="nope", status="unwired", notes="why"), target=target
        )
    assert "nope" not in fragments_text(repo)


# --- p3-r8: completing a phase runs the refactor gate, verb or record --------


def _two_step_plan(root: Path) -> Path:
    from fr.plan_ops import PhaseSpec, create

    slug = "2026-09-25-gaps"
    create(
        repo_root=root,
        slug=slug,
        spec="docs/spec.md",
        target_repo="derio-net/super-fr",
        fr_version=f">=3.0.0,<{CEILING_VERSION}",
        phases=[
            PhaseSpec(
                number=1,
                title="P1",
                tasks=(
                    {
                        "number": 1,
                        "title": "t",
                        "steps": [
                            {"id": "P1.T1.S1", "text": "RED: a test"},
                            {"id": "P1.T1.S2", "text": "GREEN: pass it"},
                        ],
                    },
                ),
                skeleton=True,
            )
        ],
        prose="# p\n",
    )
    _git(root, "add", "-A")
    _git(root, "commit", "-qm", "gaps plan", "--no-verify")
    return root / ARTIFACT_ROOT / "plans" / slug


def test_complete_phase_verb_refuses_a_task_with_no_refactor_reason(repo: Path) -> None:
    plan = _two_step_plan(repo)
    for step in ("P1.T1.S1", "P1.T1.S2"):
        assert _fr(repo, ["plan", "edit", str(plan), "--tick", step]).exit_code == 0

    refused = _fr(repo, ["plan", "edit", str(plan), "--complete-phase", "1"])
    assert refused.exit_code == 2, refused.output
    assert "P1.T1" in refused.output and "refactor" in refused.output

    # Back-compat: a `no-refactor-because` journal entry is the reason.
    why = [
        "journal", "add", "--scope", "plan", "--slug", plan.name, "--kind", "discovery",
        "--phase", "1", "--title", "no-refactor-because P1.T1", "--body", "nothing to clean",
    ]  # fmt: skip
    assert _fr(repo, why).exit_code == 0
    done = _fr(repo, ["plan", "edit", str(plan), "--complete-phase", "1"])
    assert done.exit_code == 0, done.output


def test_journal_add_with_no_run_journals_a_reviewer_grammar_id(repo: Path) -> None:
    """Review p1-r2: with no run on the branch the verb has nothing to judge a
    reviewer-grammar id against, so a standalone journal keeps working."""
    argv = [*JOURNAL_ADD[:-4], "--id", "p1-r9", "--title", "a standalone finding"]
    line = _one_line(_fr(repo, argv))

    assert "p1-r9" in line

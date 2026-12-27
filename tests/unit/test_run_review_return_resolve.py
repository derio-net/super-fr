"""The review-phase reviewer-return check at resolve (spec
2026-10-02-opencode-observe-2 §E, R7/R8): every `review-findings` id a phase
reviewer RETURNED must be a plan-journal finding against the phase with the
reviewer's scope tag — on every harness whose return fr can read: OpenCode's
child sessions (the committed run-tree fixture, moved to the unit's clock) and
a Claude Code transcript alike.

A reviewer is a child named in the record's `reviewer` evidence, or one whose
return carries the fence. Any other child — a helper the orchestrator
dispatched while receiving the review — owes nothing.

In the fixture's window: ses_gen1 (`general`) returns a block with p2a-r1 (in)
and p2a-r2 (out); ses_gen2 (`general`) returns prose and no block; ses_exec
(the phase executor) is still running."""

from __future__ import annotations

import datetime as _dt
import json
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.run import units
from fr.run.model import load_run_state
from fr.run.telemetry import parse_timestamp

from tests.unit.opencode_fixture import opencode_env, shifted, with_copied_child, with_resumed_child
from tests.unit.opencode_v2 import to_v2
from tests.unit.test_run_cli import _invoke_as_harness, _invoke_measurable, _squash
from tests.unit.test_run_evidence_separate_context import _later
from tests.unit.transcript_sessions import (
    AGENT_ID,
    TOOL_USE_ID,
    agent_result_row,
    dispatched_at,
    write_session,
)

pytestmark = pytest.mark.own_artifacts

_PHASE_SHAPE = """
workflow: grouped
schema: 1
unit: run
steps:
  - id: plan
    kind: agent
    emits: [plan]
  - id: implement
    kind: agent
    needs: [plan]
    for_each: phase
    emits: [journal:plan]
    steps:
      - id: code
        kind: agent
        agent: super-fr:fr-phase-executor
        needs: [plan]
        emits: [journal:plan]
      - id: peer-review
        kind: agent
        needs: [journal:plan]
        emits: [journal:plan]
        evidence: [review, reviewer, findings]
  - id: deliver
    kind: agent
    needs: [journal:plan]
"""
PLAN = "2026-05-09-two-phases"
_REVIEW_ARGV = ["run", "resolve", "r1", "--step", "peer-review", "--item"]


def _plan_journal(repo: Path, *entries: dict[str, object]) -> None:
    from fr.journal.model import JournalEntry, append_journal_entry, journal_path

    from tests.unit.requirements_support import now

    for e in entries:
        append_journal_entry(
            journal_path(repo, "plan", PLAN),
            PLAN,
            JournalEntry(scope="plan", created=now(), **e),  # type: ignore[arg-type]
        )


def _journal_add(repo: Path, shipped: Path, slug: str, *entries: dict[str, object]) -> None:
    """Entries a reviewer journals while its review is open, through `fr journal add`: the
    one writer an issued attempt accepts for its own journal input (spec
    2026-12-batch-workflow-solo §C: any other change to an issued input is drift)."""
    from tests.unit.test_run_cli import _invoke

    scope = "plan" if slug == PLAN else "debug"
    for e in entries:
        argv = ["journal", "add", "--scope", scope, "--slug", slug, "--kind", str(e["kind"])]
        argv += ["--id", str(e["id"]), "--title", str(e["title"])]
        for key, flag in (
            ("phase", "--phase"),
            ("state", "--state"),
            ("review_scope", "--review-scope"),
            ("resolves", "--resolves"),
            ("body", "--body"),
        ):
            if e.get(key) not in (None, ""):
                argv += [flag, str(e[key])]
        out = _invoke(repo, shipped, argv)
        assert out.exit_code == 0, out.output


def _two_phase_plan(repo: Path) -> str:
    import shutil

    from tests.unit.test_run_cli import _FIXTURE_PLAN

    plan_dir = repo / ARTIFACT_ROOT / "plans" / PLAN
    shutil.copytree(_FIXTURE_PLAN, plan_dir)
    meta = plan_dir / "_meta.yaml"
    meta.write_text(meta.read_text().replace("2026-05-09-fixture-minimal", PLAN))
    second = (plan_dir / "01.yaml").read_text()
    second = second.replace("number: 1", "number: 2").replace("P1.", "P2.")
    second = second.replace("depends_on: []", "depends_on: [1]").replace("  skeleton: true\n", "")
    (plan_dir / "02.yaml").write_text(second)
    return f"{ARTIFACT_ROOT}/plans/{PLAN}"


def _at_phase_two_review(tmp_path: Path) -> tuple[Path, Path, str]:
    """`phase/2/peer-review` opened, phase 1 implemented and reviewed. Returns
    when the phase-2 review unit opened."""
    from tests.unit.test_run_cli import _invoke, _repo, _started_grouped_with_plan, _write_shape

    repo = _repo(tmp_path)
    shipped = tmp_path / "shipped"
    _write_shape(shipped, "grouped", _PHASE_SHAPE)
    _started_grouped_with_plan(repo, shipped, _two_phase_plan(repo))
    _plan_journal(
        repo,
        {"kind": "review", "id": "rev-p1", "phase": 1, "title": "phase 1 review"},
        {"kind": "review", "id": "rev-p2", "phase": 2, "title": "phase 2 review"},
    )
    for n in (1, 2):
        ok = _invoke(repo, shipped, ["run", "advance", "r1"])
        assert ok.exit_code == 0, ok.output
        code = ["run", "resolve", "r1", "--step", "code", "--item", f"phase/{n}"]
        ok = _invoke(repo, shipped, [*code, "--state", "done", "--agent", f"impl-{n}"])
        assert ok.exit_code == 0, ok.output
        ok = _invoke(repo, shipped, ["run", "advance", "r1"])
        assert ok.exit_code == 0, ok.output
        if n == 1:
            argv = [*_REVIEW_ARGV, "phase/1", "--state", "done"]
            evidence = ["--evidence", "review=rev-p1", "--evidence", "reviewer=rv-1"]
            ok = _invoke(repo, shipped, [*argv, *evidence])
            assert ok.exit_code == 0, ok.output
    attempt = units.last_attempt(load_run_state(repo, "r1"), "phase/2/peer-review")
    assert attempt is not None
    return repo, shipped, attempt.dispatched


def _set_return(db: Path, child: str, text: str) -> None:
    """`child` returns `text`: its own text parts dropped and its dispatching
    `task` part's `<task_result>` rewritten (the backend's fallback)."""
    with closing(sqlite3.connect(db)) as con:
        for pid, raw in con.execute("SELECT id, data FROM part").fetchall():
            data = json.loads(raw)
            if not isinstance(data, dict):
                continue
            if (
                data.get("type") == "text"
                and con.execute(
                    "SELECT 1 FROM part WHERE id=? AND session_id=?", (pid, child)
                ).fetchone()
            ):
                con.execute("DELETE FROM part WHERE id=?", (pid,))
                continue
            state = data.get("state") or {}
            if data.get("tool") == "task" and state.get("metadata", {}).get("sessionId") == child:
                state["output"] = (
                    f'<task id="{child}" state="completed"><task_result>{text}</task_result></task>'
                )
                con.execute("UPDATE part SET data=? WHERE id=?", (json.dumps(data), pid))
        con.commit()
    to_v2(db)


def _block(*lines: str) -> str:
    return "Reviewed phase 2.\n\n```review-findings\n" + "\n".join(lines) + "\n```\n"


def _review_window(tmp_path: Path, opened: str, returns: dict[str, str] | None = None) -> Path:
    """The fixture moved so ses_gen1/ses_gen2 (and the executor) fall inside the
    review window and the spec reviewer ses_rev before it; `returns` rewrites
    what a child returned."""
    start = parse_timestamp(opened)
    assert start is not None
    db = shifted(tmp_path, start - _dt.timedelta(seconds=100))
    for child, text in (returns or {}).items():
        _set_return(db, child, text)
    return db


def _phase_review(repo: Path, shipped: Path, env: dict[str, str | None], reviewer: str):
    argv = [*_REVIEW_ARGV, "phase/2", "--state", "done"]
    evidence = ["--evidence", "review=rev-p2", "--evidence", f"reviewer={reviewer}"]
    return _invoke_as_harness(repo, shipped, [*argv, *evidence], env)


def _finding(fid: str, scope: str, *, state: str = "fixed") -> list[dict[str, object]]:
    return [
        {"kind": "finding", "id": fid, "phase": 2, "title": fid, "state": "open",
         "review_scope": scope},
        {"kind": "finding", "id": f"{fid}-resolved", "phase": 2, "title": f"resolves {fid}",
         "state": state, "resolves": fid},
    ]  # fmt: skip


def _review_evidence(repo: Path) -> dict[str, str]:
    return units.evidence_of(load_run_state(repo, "r1").steps["implement"], "phase/2/peer-review")


# --- OpenCode ------------------------------------------------------------------


def test_an_honest_review_with_a_helper_child_resolves(tmp_path: Path) -> None:
    """ses_gen2 is a helper: not named, no block — it owes nothing."""
    repo, shipped, opened = _at_phase_two_review(tmp_path)
    _journal_add(
        repo, shipped, PLAN, *_finding("p2a-r1", "in"), *_finding("p2a-r2", "out", state="refuted")
    )
    db = _review_window(tmp_path, opened)

    result = _phase_review(repo, shipped, opencode_env(db), "ses_gen1")

    assert result.exit_code == 0, result.output
    assert "unobserved" not in _review_evidence(repo)


def test_the_pr_body_renders_the_review_phase_findings_with_their_resolution(
    tmp_path: Path,
) -> None:
    """R8: once R7 puts the reviewer's findings in the plan journal, the PR
    body's findings sections carry each with how it was resolved."""
    from fr.record.pr_body import render_pr_body

    repo, shipped, opened = _at_phase_two_review(tmp_path)
    _journal_add(
        repo, shipped, PLAN, *_finding("p2a-r1", "in"), *_finding("p2a-r2", "out", state="refuted")
    )
    db = _review_window(tmp_path, opened)
    assert _phase_review(repo, shipped, opencode_env(db), "ses_gen1").exit_code == 0

    body = render_pr_body(repo, load_run_state(repo, "r1"))

    inside = body.index("p2a-r1")
    assert "fixed" in body[inside : inside + 400]
    outside = body.index("p2a-r2")
    assert "refuted" in body[outside : outside + 400]


def test_a_named_reviewer_with_no_block_is_refused(tmp_path: Path) -> None:
    repo, shipped, opened = _at_phase_two_review(tmp_path)
    _journal_add(
        repo, shipped, PLAN, *_finding("p2a-r1", "in"), *_finding("p2a-r2", "out", state="refuted")
    )
    db = _review_window(tmp_path, opened)

    result = _phase_review(repo, shipped, opencode_env(db), "ses_gen2")

    assert result.exit_code == 2, result.output
    out = _squash(result.output)
    assert "ses_gen2 returned no review-findings block" in out
    assert "peer-review" in out
    assert "findings" not in _review_evidence(repo)


def test_a_named_reviewer_with_a_malformed_block_is_refused(tmp_path: Path) -> None:
    repo, shipped, opened = _at_phase_two_review(tmp_path)
    db = _review_window(tmp_path, opened, {"ses_gen1": _block("p2a-r1 | maybe | x")})

    result = _phase_review(repo, shipped, opencode_env(db), "ses_gen1")

    assert result.exit_code == 2, result.output
    assert "ses_gen1: review-findings block line" in _squash(result.output)


def test_every_returned_id_missing_from_the_journal_is_named(tmp_path: Path) -> None:
    """#816, take 10 B: three reviewers raised six findings, none were filed."""
    repo, shipped, opened = _at_phase_two_review(tmp_path)
    db = _review_window(tmp_path, opened)
    with_copied_child(db, "ses_gen2", "ses_gen3")
    _set_return(db, "ses_gen2", _block("p2b-r1 | in | z", "p2b-r2 | out | w"))
    _set_return(db, "ses_gen3", _block("p2c-r1 | in | v", "p2c-r2 | in | u"))

    result = _phase_review(repo, shipped, opencode_env(db), "ses_gen1")

    assert result.exit_code == 2, result.output
    out = _squash(result.output)
    for fid in ("p2a-r1", "p2a-r2", "p2b-r1", "p2b-r2", "p2c-r1", "p2c-r2"):
        assert fid in out
    assert "not in the plan journal" in out
    assert "reviewer ses_gen1" in out


def test_an_id_returned_by_two_reviewers_is_refused(tmp_path: Path) -> None:
    repo, shipped, opened = _at_phase_two_review(tmp_path)
    _journal_add(
        repo, shipped, PLAN, *_finding("p2a-r1", "in"), *_finding("p2a-r2", "out", state="refuted")
    )
    db = _review_window(tmp_path, opened, {"ses_gen2": _block("p2a-r1 | in | same id")})

    result = _phase_review(repo, shipped, opencode_env(db), "ses_gen1")

    assert result.exit_code == 2, result.output
    assert "p2a-r1 is returned by both ses_gen1 and ses_gen2" in _squash(result.output)


def test_a_finding_journaled_with_another_scope_is_refused(tmp_path: Path) -> None:
    repo, shipped, opened = _at_phase_two_review(tmp_path)
    _journal_add(
        repo, shipped, PLAN, *_finding("p2a-r1", "out"), *_finding("p2a-r2", "out", state="refuted")
    )
    db = _review_window(tmp_path, opened)

    result = _phase_review(repo, shipped, opencode_env(db), "ses_gen1")

    assert result.exit_code == 2, result.output
    out = _squash(result.output)
    assert "p2a-r1" in out and "review_scope" in out


def test_a_finding_against_another_phase_does_not_count(tmp_path: Path) -> None:
    repo, shipped, opened = _at_phase_two_review(tmp_path)
    p1 = [{**e, "phase": 1} for e in _finding("p2a-r1", "in")]
    _journal_add(repo, shipped, PLAN, *p1, *_finding("p2a-r2", "out", state="refuted"))
    db = _review_window(tmp_path, opened)

    result = _phase_review(repo, shipped, opencode_env(db), "ses_gen1")

    assert result.exit_code == 2, result.output
    out = _squash(result.output)
    assert "not in the plan journal" in out and "p2a-r1" in out


def test_an_unexported_session_notes_the_return_unobserved(tmp_path: Path) -> None:
    repo, shipped, opened = _at_phase_two_review(tmp_path)
    db = _review_window(tmp_path, opened)

    result = _phase_review(repo, shipped, opencode_env(db, session=None), "ses_gen1")

    assert result.exit_code == 0, result.output
    assert "could not read what the phase reviewers returned" in _squash(result.stderr)
    assert "reviewer-return" in _review_evidence(repo)["unobserved"].split(",")


# --- Claude Code ---------------------------------------------------------------


def _cc_review(tmp_path: Path, returned: str):
    root = tmp_path / "projects"
    repo, shipped, opened = _at_phase_two_review(tmp_path)
    session = dispatched_at(root, _later(opened), session_id="s-x", usage={}, agent_type="general")
    row_ = agent_result_row(_later(opened), tool_use_id=TOOL_USE_ID, text=returned)
    with session.open("a") as handle:
        handle.write(json.dumps(row_) + "\n")
    argv = [*_REVIEW_ARGV, "phase/2", "--state", "done"]
    evidence = ["--evidence", "review=rev-p2", "--evidence", f"reviewer={AGENT_ID}"]
    return repo, _invoke_measurable(repo, shipped, [*argv, *evidence], root, "s-x")


def test_a_claude_code_reviewer_with_no_block_is_refused(tmp_path: Path) -> None:
    _repo, result = _cc_review(tmp_path, "Looks fine to me.")

    assert result.exit_code == 2, result.output
    assert f"{AGENT_ID} returned no review-findings block" in _squash(result.output)


def test_a_claude_code_returned_id_missing_from_the_journal_is_refused(tmp_path: Path) -> None:
    _repo, result = _cc_review(tmp_path, "Reviewed.\n\n```review-findings\np2-r1 | in | a gap\n```")

    assert result.exit_code == 2, result.output
    out = _squash(result.output)
    assert "p2-r1" in out and "not in the plan journal" in out


def test_a_claude_code_reviewer_that_raised_nothing_resolves(tmp_path: Path) -> None:
    repo, result = _cc_review(tmp_path, "Reviewed.\n\n```review-findings\nnone\n```")

    assert result.exit_code == 0, result.output
    assert "unobserved" not in _review_evidence(repo)


# --- the brief -------------------------------------------------------------------


def test_every_shipped_review_phase_brief_carries_the_review_findings_rule(
    tmp_path: Path,
) -> None:
    """Both shipped shapes share the `review-phase` step id; each one's brief
    carries the rule with this phase's N (spec §E). The briefs are built against a
    fixture repo: this checkout's own `.fr/ci.yaml` (quiet: on `fr-config`, read only
    after asking the forge whether that branch is protected) is not this test's."""
    import subprocess
    from types import SimpleNamespace

    from fr.run.brief import build_member_brief
    from fr.workflow.model import parse_manifest

    repo = tmp_path / "repo"
    for argv in (
        ["init", "-q", str(repo)],
        [
            "-C",
            str(repo),
            "-c",
            "user.name=t",
            "-c",
            "user.email=t@example.invalid",
            "-c",
            "commit.gpgsign=false",
        ]
        + ["commit", "-q", "--allow-empty", "-m", "seed"],
    ):
        subprocess.run(["git", *argv], check=True, capture_output=True)
    shipped = Path(__file__).parents[2] / "plugins" / "super-fr" / "defaults" / "workflows"
    for name in ("fr-goal", "fr-goal-light"):
        manifest = parse_manifest((shipped / f"{name}.yaml").read_text())
        group = next(s for s in manifest.steps if any(m.id == "review-phase" for m in s.steps))
        member = next(m for m in group.steps if m.id == "review-phase")
        state = SimpleNamespace(run="r1", workflow=name, issue=None, steps={}, reshape_history=())

        brief = build_member_brief(  # type: ignore[arg-type]
            member, group, "phase/3", state, None, repo_root=repo
        )

        rule = brief["review_findings"]
        assert "```review-findings" in rule, name
        assert "p3-r<k>" in rule and "p3a-r<k>" in rule, name
        executor = next(m for m in group.steps if m.id == "implement-phase")
        assert "review_findings" not in build_member_brief(
            executor,
            group,
            "phase/3",
            state,  # type: ignore[arg-type]
            None,
            repo_root=repo,
        ), name


def test_a_finding_filed_against_a_later_phase_counts(tmp_path: Path) -> None:
    """Review p2-r3: the manifest's convention files a finding that belongs to
    a later phase against THAT phase, where it gates that phase's review — so a
    returned id journaled against phase N or later is accounted for; only an
    EARLIER phase does not count (it could no longer gate anything)."""
    repo, shipped, opened = _at_phase_two_review(tmp_path)
    later = [{**e, "phase": 3} for e in _finding("p2a-r1", "in")]
    _journal_add(repo, shipped, PLAN, *later, *_finding("p2a-r2", "out", state="refuted"))
    db = _review_window(tmp_path, opened)

    result = _phase_review(repo, shipped, opencode_env(db), "ses_gen1")

    assert result.exit_code == 0, result.output


def test_a_resumed_reviewer_is_one_reviewer(tmp_path: Path) -> None:
    """Review p2-r1: sending the reviewer back (a second `task` call reusing
    its session) is one child, not two — no "returned by both X and X"."""
    repo, shipped, opened = _at_phase_two_review(tmp_path)
    _journal_add(
        repo, shipped, PLAN, *_finding("p2a-r1", "in"), *_finding("p2a-r2", "out", state="refuted")
    )
    db = with_resumed_child(_review_window(tmp_path, opened), "ses_gen1")

    result = _phase_review(repo, shipped, opencode_env(db), "ses_gen1")

    assert result.exit_code == 0, result.output


# --- every dispatched reviewer (spec 2026-11-29-batch-ci-evidence-truth R8, R9) ---
#
# A flat review step that names a dispatched reviewer (`spec-review`,
# `spec-plan-review`, fr-debugging's `review`) owes the reviewer's returned
# block too: `s<k>` in the spec journal, `d-r<k>` in the debug journal, each a
# finding with no phase created since the step opened, with the reviewer's tag.
# Driven through a Claude Code transcript: the reviewer's dispatch, then the
# parent-side result carrying what it returned.

_DEBUG_SLUG = "2026-11-29-broken-thing"
_DEBUG_REL = f"{ARTIFACT_ROOT}/journals/debug/{_DEBUG_SLUG}.md"
_DEBUG_SHAPE = """
workflow: debugshape
schema: 1
unit: run
steps:
  - id: debug
    kind: agent
    emits: [debug, journal:debug]
  - id: review
    kind: agent
    needs: [debug]
    emits: [journal:debug]
    evidence: [review, reviewer, findings]
"""


def _reviewer_returned(root: Path, opened: str, text: str | None) -> None:
    """The session dispatched one reviewer after `opened`; it returned `text`
    (`None`: its return is not readable yet)."""
    session = dispatched_at(root, _later(opened), session_id="s-x", usage={}, agent_type="general")
    if text is None:
        return
    row_ = agent_result_row(_later(opened), tool_use_id=TOOL_USE_ID, text=text)
    with session.open("a") as handle:
        handle.write(json.dumps(row_) + "\n")


def _flat_finding(fid: str, scope: str, **extra: object) -> list[dict[str, object]]:
    return [
        {"kind": "finding", "id": fid, "title": fid, "state": "open", "review_scope": scope,
         **extra},
        {"kind": "finding", "id": f"{fid}-fixed", "title": f"resolves {fid}", "state": "fixed",
         "resolves": fid, **extra},
    ]  # fmt: skip


def _at_the_debug_review(tmp_path: Path, root: Path) -> tuple[Path, Path, str]:
    from fr.journal.model import JournalEntry, append_journal_entry, journal_path

    from tests.unit.requirements_support import now
    from tests.unit.test_run_cli import _repo, _write_shape
    from tests.unit.test_run_evidence_separate_context import _run

    repo = _repo(tmp_path)
    shipped = tmp_path / "shipped"
    _write_shape(shipped, "debugshape", _DEBUG_SHAPE)
    append_journal_entry(
        journal_path(repo, "debug", _DEBUG_SLUG),
        _DEBUG_SLUG,
        JournalEntry(scope="debug", kind="discovery", id="seed", title="seed", created=now()),
    )
    start = ["run", "start", "debugshape", "--branch", "b", "--run-id", "r1"]
    assert _run(repo, shipped, start, root, "s-x").exit_code == 0
    assert _run(repo, shipped, ["run", "advance", "r1"], root, "s-x").exit_code == 0
    debug = ["run", "resolve", "r1", "--step", "debug", "--state", "done"]
    result = _run(repo, shipped, [*debug, "--emitted", f"debug={_DEBUG_REL}"], root, "s-x")
    assert result.exit_code == 0, result.output
    assert _run(repo, shipped, ["run", "advance", "r1"], root, "s-x").exit_code == 0
    attempt = units.last_attempt(load_run_state(repo, "r1"), "step/review")
    assert attempt is not None
    return repo, shipped, attempt.dispatched


def _debug_review(repo: Path, shipped: Path, root: Path):
    from tests.unit.test_run_evidence_separate_context import _run

    argv = ["run", "resolve", "r1", "--step", "review", "--state", "done"]
    evidence = ["--evidence", "review=d-review", "--evidence", f"reviewer={AGENT_ID}"]
    return _run(repo, shipped, [*argv, *evidence], root, "s-x")


_D_REVIEW = {"kind": "review", "id": "d-review", "title": "independent review"}


def test_a_debug_reviewer_returned_id_missing_from_the_debug_journal_is_refused(
    tmp_path: Path,
) -> None:
    root = tmp_path / "projects"
    repo, shipped, opened = _at_the_debug_review(tmp_path, root)
    _reviewer_returned(root, opened, "Reviewed.\n\n```review-findings\nd-r1 | in | x\n```")
    _journal_add(repo, shipped, _DEBUG_SLUG, _D_REVIEW)

    result = _debug_review(repo, shipped, root)

    assert result.exit_code == 2, result.output
    out = _squash(result.output)
    assert "d-r1" in out and "not in the debug journal" in out


def test_a_debug_finding_journaled_with_the_other_tag_is_refused(tmp_path: Path) -> None:
    root = tmp_path / "projects"
    repo, shipped, opened = _at_the_debug_review(tmp_path, root)
    _reviewer_returned(root, opened, "Reviewed.\n\n```review-findings\nd-r1 | in | x\n```")
    _journal_add(repo, shipped, _DEBUG_SLUG, _D_REVIEW, *_flat_finding("d-r1", "out"))

    result = _debug_review(repo, shipped, root)

    assert result.exit_code == 2, result.output
    out = _squash(result.output)
    assert "d-r1" in out and "review_scope" in out


def test_a_debug_reviewer_whose_findings_are_journaled_resolves(tmp_path: Path) -> None:
    root = tmp_path / "projects"
    repo, shipped, opened = _at_the_debug_review(tmp_path, root)
    _reviewer_returned(root, opened, "Reviewed.\n\n```review-findings\nd-r1 | in | x\n```")
    _journal_add(repo, shipped, _DEBUG_SLUG, _D_REVIEW, *_flat_finding("d-r1", "in"))

    result = _debug_review(repo, shipped, root)

    assert result.exit_code == 0, result.output
    record = load_run_state(repo, "r1").steps["review"]
    assert "unobserved" not in units.evidence_of(record, "step/review")


def test_a_debug_reviewer_returning_phase_ids_is_refused_naming_the_grammar(
    tmp_path: Path,
) -> None:
    root = tmp_path / "projects"
    repo, shipped, opened = _at_the_debug_review(tmp_path, root)
    _reviewer_returned(root, opened, "Reviewed.\n\n```review-findings\np1-r1 | in | x\n```")
    _journal_add(repo, shipped, _DEBUG_SLUG, _D_REVIEW)

    result = _debug_review(repo, shipped, root)

    assert result.exit_code == 2, result.output
    assert "d-r<k>" in _squash(result.output)


def _spec_review_case(tmp_path: Path, returned: str | None):
    from tests.unit.test_run_evidence_separate_context import _at_the_spec_review

    root = tmp_path / "projects"
    write_session(root, session_id="s-x")
    repo, shipped, opened = _at_the_spec_review(tmp_path, root=root)
    _reviewer_returned(root, opened, returned)
    return root, repo, shipped, opened


def _spec_resolve(repo: Path, shipped: Path, root: Path):
    from tests.unit.test_run_evidence_separate_context import _spec_review

    return _spec_review(repo, shipped, root, "s-x", "review=sr-1", f"reviewer={AGENT_ID}")


_S_BLOCK = "Spec reviewed.\n\n```review-findings\ns1 | in | a gap\n```"
_S_REVIEW = {"kind": "review", "id": "sr-1", "title": "spec review"}


def test_a_spec_reviewer_returned_id_missing_from_the_spec_journal_is_refused(
    tmp_path: Path,
) -> None:
    from tests.unit.test_run_evidence_separate_context import _spec_journal

    root, repo, shipped, _ = _spec_review_case(tmp_path, _S_BLOCK)
    _spec_journal(repo, _S_REVIEW)

    result = _spec_resolve(repo, shipped, root)

    assert result.exit_code == 2, result.output
    out = _squash(result.output)
    assert "s1" in out and "not in the spec journal" in out


def test_a_spec_finding_journaled_with_the_other_tag_is_refused(tmp_path: Path) -> None:
    from tests.unit.test_run_evidence_separate_context import _spec_journal

    root, repo, shipped, _ = _spec_review_case(tmp_path, _S_BLOCK)
    _spec_journal(repo, _S_REVIEW, *_flat_finding("s1", "out"))

    result = _spec_resolve(repo, shipped, root)

    assert result.exit_code == 2, result.output
    out = _squash(result.output)
    assert "s1" in out and "review_scope" in out


def test_a_spec_review_rerun_does_not_match_an_earlier_attempts_finding(
    tmp_path: Path,
) -> None:
    """R9: only findings created since the step opened count — the first
    attempt's `s1` is not the re-run reviewer's `s1`."""
    from tests.unit.test_run_evidence_separate_context import _spec_journal

    root, repo, shipped, opened = _spec_review_case(tmp_path, _S_BLOCK)
    at = parse_timestamp(opened)
    assert at is not None
    before = (at - _dt.timedelta(minutes=5)).replace(microsecond=0).isoformat()
    _spec_journal(repo, _S_REVIEW, *_flat_finding("s1", "in", created=before))

    result = _spec_resolve(repo, shipped, root)

    assert result.exit_code == 2, result.output
    out = _squash(result.output)
    assert "s1" in out and "not in the spec journal" in out


def test_a_spec_reviewer_whose_findings_are_journaled_after_it_opened_resolves(
    tmp_path: Path,
) -> None:
    from tests.unit.test_run_evidence_separate_context import (
        _spec_journal,
        _spec_review_evidence,
    )

    root, repo, shipped, _ = _spec_review_case(tmp_path, _S_BLOCK)
    _spec_journal(repo, _S_REVIEW, *_flat_finding("s1", "in"))

    result = _spec_resolve(repo, shipped, root)

    assert result.exit_code == 0, result.output
    assert "unobserved" not in _spec_review_evidence(repo)


def test_a_spec_review_rerun_numbering_on_from_the_journal_resolves(tmp_path: Path) -> None:
    """Review p2-r1: attempt 1 took `s1` and `s2`; the re-run reviewer numbers on (`s3`),
    which the orchestrator can journal, and the resolve passes."""
    from tests.unit.test_run_evidence_separate_context import _spec_journal

    block = "Spec reviewed.\n\n```review-findings\ns3 | in | a gap\n```"
    root, repo, shipped, opened = _spec_review_case(tmp_path, block)
    at = parse_timestamp(opened)
    assert at is not None
    before = (at - _dt.timedelta(minutes=5)).replace(microsecond=0).isoformat()
    _spec_journal(
        repo,
        _S_REVIEW,
        *_flat_finding("s1", "in", created=before),
        *_flat_finding("s2", "out", created=before),
        *_flat_finding("s3", "in"),
    )

    result = _spec_resolve(repo, shipped, root)

    assert result.exit_code == 0, result.output


def test_the_flat_rule_tells_the_reviewer_to_number_on_from_the_journal() -> None:
    from fr.run.evidence.target import EvidenceTarget
    from fr.run.review_return import review_findings_rule_for

    for scope, ids in (("spec", "s<k>"), ("debug", "d-r<k>")):
        rule = review_findings_rule_for(EvidenceTarget(scope, None))
        assert f"highest {ids} already in the {scope} journal" in rule


def test_a_spec_reviewer_whose_return_is_unreadable_is_warned_unobserved(
    tmp_path: Path,
) -> None:
    from tests.unit.test_run_evidence_separate_context import (
        _spec_journal,
        _spec_review_evidence,
    )

    root, repo, shipped, _ = _spec_review_case(tmp_path, None)
    _spec_journal(repo, _S_REVIEW)

    result = _spec_resolve(repo, shipped, root)

    assert result.exit_code == 0, result.output
    assert "its return is not readable yet" in _squash(result.stderr)
    assert "reviewer-return" in _spec_review_evidence(repo)["unobserved"].split(",")


def _spec_review_with_foreign_child(tmp_path: Path):
    """An OpenCode spec review whose named reviewer `ses_rev` raised nothing while an
    UNNAMED child in the window (`ses_gen1`) returned a phase reviewer's block."""
    from tests.unit.test_run_evidence_separate_context import (
        _AGENT_SPEC_SHAPE,
        _REVIEW,
        _at_the_spec_review,
        _spec_journal,
    )

    repo, shipped, opened = _at_the_spec_review(tmp_path, shape=_AGENT_SPEC_SHAPE)
    start = parse_timestamp(opened)
    assert start is not None
    db = shifted(tmp_path, start)
    _set_return(db, "ses_rev", "Spec reviewed.\n\n```review-findings\nnone\n```")
    _set_return(db, "ses_gen1", "Reviewed phase 1.\n\n```review-findings\np1-r1 | in | x\n```")
    _spec_journal(repo, _REVIEW)
    argv = ["run", "resolve", "r1", "--step", "spec-review", "--state", "done"]
    evidence = ["--evidence", "review=sr-1", "--evidence", "reviewer=ses_rev"]
    return _invoke_as_harness(repo, shipped, [*argv, *evidence], opencode_env(db))


def test_an_unnamed_child_in_another_reviews_grammar_is_skipped_and_warned(
    tmp_path: Path,
) -> None:
    """Review p3-r2: the unnamed child's phase block is not this spec review's, so the
    resolve passes, but the skip is visible: the warning names the child."""
    result = _spec_review_with_foreign_child(tmp_path)

    assert result.exit_code == 0, result.output
    err = _squash(result.stderr)
    assert "ses_gen1" in err and "another review's ids" in err
    assert "not checked against this journal" in err


def test_without_the_skip_the_foreign_child_would_refuse(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The skip is load-bearing: with `_foreign_block` answering no, the same window
    refuses on the unnamed child's block."""
    import fr.run.evidence.review as review

    monkeypatch.setattr(review, "_foreign_block", lambda text, own: False)
    result = _spec_review_with_foreign_child(tmp_path)

    assert result.exit_code == 2, result.output
    assert "ses_gen1" in _squash(result.output)

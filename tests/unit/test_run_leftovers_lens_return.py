"""The lens leftovers phase and the return to the phase step (spec
2026-12-01-run-leftovers-phase R10).

`return_to_phases` is pure over a cursor and a manifest. The run-level tests drive the
record suite's started run (a fresh workspace, never this checkout) through
`lens-review` with a lens leftover.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fr.run.model import Attempt, RunState, StepRecord, UnitRecord
from fr.run.verdict import RunRefusal
from fr.workflow.model import parse_manifest

pytestmark = pytest.mark.own_artifacts

SHAPE = """
workflow: lensed
schema: 1
unit: run
steps:
  - id: plan
    kind: agent
    emits: [plan]
  - id: implement
    kind: agent
    for_each: phase
    needs: [plan]
    steps:
      - id: implement-phase
        kind: agent
        needs: [plan]
      - id: review-phase
        kind: agent
        needs: [plan]
        evidence: [review, reviewer, findings]
  - id: journal-check
    kind: cli
    needs: [plan]
    run: fr journal check --scope plan --plan-dir {{ artifacts.plan }} --require-reviews
{extra}  - id: lens-review
    kind: agent
    needs: [plan]
    emits: [journal:plan]
    evidence: [lenses, review, reviewer, findings]
  - id: deliver
    kind: agent
    needs: [plan]
"""

EXTRA = """  - id: extra-check
    kind: cli
    needs: [plan]
    run: "true"
"""

CLOSED = Attempt(dispatched="2026-12-01T10:00:00+00:00", returned="2026-12-01T10:05:00+00:00",
                 outcome="done")  # fmt: skip


def _manifest(extra: str = ""):  # noqa: ANN202
    return parse_manifest(SHAPE.replace("{extra}", extra))


def _done(**units: UnitRecord) -> StepRecord:
    return StepRecord(state="done", at="2026-12-01T10:06:00+00:00", units=units or None)


def _at_lenses(extra: bool = False) -> RunState:
    phases = {
        f"phase/1/{m}": UnitRecord(state="done", attempts=(CLOSED,), evidence={"review": "r"})
        for m in ("implement-phase", "review-phase")
    }
    steps = {
        "plan": _done(),
        "implement": StepRecord(state="done", at="2026-12-01T10:06:00+00:00",
                                members=["implement-phase", "review-phase"], units=phases),
        "journal-check": StepRecord(state="done", at="2026-12-01T10:07:00+00:00", exit=0,
                                    stdout="ok"),
        "lens-review": StepRecord(
            state="running", at="2026-12-01T10:08:00+00:00",
            units={"step/lens-review": UnitRecord(attempts=(CLOSED,),
                                                  evidence={"lenses": "tests=1:l-tests-r1"})},
        ),
        "deliver": StepRecord(state="pending"),
    }  # fmt: skip
    if extra:
        steps["extra-check"] = StepRecord(state="done", at="2026-12-01T10:07:30+00:00", exit=0)
    return RunState(run="r1", workflow="lensed@1", branch="b", started="2026-12-01T09:00:00+00:00",
                    cursor="lens-review", steps=steps)  # fmt: skip


@pytest.mark.parametrize("extra", [False, True])
def test_return_to_phases_reopens_the_phase_step_and_rewinds_up_to_the_lenses_step(
    extra: bool,
) -> None:
    from fr.run.steps import return_to_phases

    state = _at_lenses(extra)

    back = return_to_phases(state, _manifest(EXTRA if extra else ""))

    assert back.cursor == "implement"
    assert back.steps["implement"].state == "running"
    assert back.steps["implement"].units == state.steps["implement"].units
    rewound = ["journal-check", "lens-review", *(["extra-check"] if extra else [])]
    for sid in rewound:
        record = back.steps[sid]
        assert record.state == "pending", sid
        assert record.exit is None and record.stdout is None, sid
        for key, unit in (record.units or {}).items():
            assert unit.evidence is None, (sid, key)
            assert unit.attempts == state.steps[sid].units[key].attempts  # type: ignore[index]
    for sid in ("plan", "deliver"):
        assert back.steps[sid] == state.steps[sid], sid


def test_return_to_phases_refuses_a_shape_with_no_phase_group() -> None:
    from fr.run.steps import return_to_phases

    no_group = SHAPE.replace("    for_each: phase\n", "")
    flat = no_group.split("    steps:\n      - id: implement-phase")
    text = flat[0] + "\n  - id: journal-check" + flat[1].split("  - id: journal-check", 1)[1]

    with pytest.raises(RunRefusal):
        return_to_phases(_at_lenses(), parse_manifest(text.replace("{extra}", "")))


@pytest.mark.parametrize("extra", [False, True])
def test_return_target_is_the_phase_step_through_the_lens_step(extra: bool) -> None:
    from fr.run.steps import return_target

    manifest = _manifest(EXTRA if extra else "")

    assert return_target(manifest, "lens-review") == (
        "implement", "journal-check", *(["extra-check"] if extra else []), "lens-review"
    )  # fmt: skip
    assert return_target(manifest, "plan") is None
    assert return_target(manifest, "review-phase") is None


def test_return_to_phases_refuses_a_shape_with_no_lenses_step() -> None:
    from fr.run.steps import return_to_phases

    text = SHAPE.replace("evidence: [lenses, review, reviewer, findings]", "evidence: [review]")

    with pytest.raises(RunRefusal):
        return_to_phases(_at_lenses(), parse_manifest(text.replace("{extra}", "")))


# ── the CLI: lens-review's resolve returns the run once ──────────────────────

LENS_STEP = ["run", "resolve", "r1", "--step", "lens-review", "--record"]


def _reviewed_phase(root: Path, item: str, ticks: list[str], *, lens: bool) -> None:
    """Resolve *item*'s implement-phase and review-phase through their records."""
    from tests.unit.record_support import (
        RUN,
        _record_version,
        commit_all,
        fr,
        implement_record,
        issued_ticket,
        write_record,
    )

    journal: list[dict[str, object]] = []
    if lens:
        journal.append({"kind": "lens", "lens": "tests", "title": "the fix needs tests"})
    impl = implement_record(item=item, ticks=ticks, refactor=None, journal=journal or None,
                            resolves=None)  # fmt: skip
    if item == "phase/1":
        impl["refactor"] = {"P1.T1": "none: one function, nothing to extract"}
    impl["ticket"] = issued_ticket(root, "implement", f"{item}/implement-phase")
    rec = write_record(root, impl)
    out = fr(root, ["run", "resolve", RUN, "--step", "implement-phase", "--item", item,
                    "--record", str(rec)])  # fmt: skip
    assert out.exit_code == 0, out.output
    n = item.split("/")[1]
    review = write_record(
        root,
        {"schema_version": _record_version(), "run": RUN, "step": "review-phase", "item": item,
         "outcome": "done",
         "journal": [{"kind": "review", "id": f"r-p{n}", "title": "review", "body": "none"}],
         "evidence": {"review": f"r-p{n}", "reviewer": f"reviewer-{n}"},
         "ticket": issued_ticket(root, "implement", f"{item}/review-phase")},
    )  # fmt: skip
    commit_all(root, f"phase {n} review record")
    out = fr(root, ["run", "resolve", RUN, "--step", "review-phase", "--item", item,
                    "--record", str(review)])  # fmt: skip
    assert out.exit_code == 0, out.output


def _at_lens_review(tmp_path: Path) -> Path:
    """The started run past phase 1 (which added the `tests` lens) and journal-check,
    with `lens-review` briefed."""
    from tests.unit.record_support import reissue, started_run

    root = started_run(tmp_path)
    from tests.unit.test_run_leftovers_phase import _commit, _estimate

    _estimate(root, 1000)
    _commit(root, "estimate")
    reissue(root)  # the plan changed under the open attempt (2026-12-batch-workflow-solo §C)
    _reviewed_phase(root, "phase/1", ["P1.T1.S1", "P1.T1.S2", "P1.T2.S1"], lens=True)
    state = _state(root)
    assert state.cursor == "lens-review" and state.steps["lens-review"].state == "running"
    return root


def _state(root: Path) -> RunState:
    from fr.run.model import load_run_state

    return load_run_state(root, "r1")


def _lens_record(root: Path, n: int, *, leftover: bool = True, reviewer: str = "tests=lens-1"):  # noqa: ANN202
    """A lens-review record: review entry `lr-<n>` and the finding `l-tests-r<n>`, the
    reviewer's `in`, resolved out of scope when *leftover* (else fixed)."""
    from tests.unit.record_support import RUN, _record_version, commit_all, write_record

    fid = f"l-tests-r{n}"
    path = write_record(
        root,
        {"schema_version": _record_version(), "run": RUN, "step": "lens-review",
         "outcome": "done",
         "journal": [
             {"kind": "review", "id": f"lr-{n}", "title": "lens review", "body": "tests",
              "global": True},
             {"kind": "finding", "id": fid, "title": "no test for the empty list",
              "body": "add one", "review_scope": "in", "global": True},
         ],
         "resolves": [{"id": fid, "state": "out-of-scope" if leftover else "fixed",
                       "body": "later" if leftover else "covered"}],
         "evidence": {"review": f"lr-{n}", "reviewer": reviewer},
         # a second lens review is a new attempt, answered by its ticket (§C)
         "ticket": _lens_ticket(root)},
    )  # fmt: skip
    commit_all(root, f"lens review {n} record")
    return path


def test_a_bad_lens_return_is_refused_before_any_leftovers_phase(tmp_path: Path) -> None:
    from tests.unit.record_support import PLAN_REL, fr, snapshot

    root = _at_lens_review(tmp_path)
    record = _lens_record(root, 1, reviewer="security=lens-1")
    before = snapshot(root)

    out = fr(root, [*LENS_STEP, str(record)])

    assert out.exit_code == 2, out.output
    assert "security" in out.output and "tests" in out.output, out.output
    assert not (root / PLAN_REL / "02.yaml").exists()
    assert snapshot(root) == before


def test_a_lens_leftover_returns_the_run_to_a_lens_leftovers_phase(tmp_path: Path) -> None:
    from fr.journal.model import journal_path, parse_journal
    from fr.run import units

    from tests.unit.record_support import PLAN_REL, SLUG, fr, git

    root = _at_lens_review(tmp_path)
    record = _lens_record(root, 1)

    out = fr(root, [*LENS_STEP, str(record)])

    assert out.exit_code == 0, out.output
    assert (root / PLAN_REL / "02.yaml").is_file()
    entries = parse_journal(journal_path(root, "plan", SLUG).read_text())
    marker = next(e for e in entries if e.id == "leftovers-lens")
    assert "l-tests-r1" in marker.body and "lr-1" in marker.body
    state = _state(root)
    assert state.cursor == "implement"
    assert state.steps["implement"].state == "running"
    for sid in ("journal-check", "lens-review"):
        assert state.steps[sid].state == "pending", sid
    lens_unit = units.unit_record(state.steps["lens-review"], "step/lens-review")
    assert lens_unit is not None and lens_unit.evidence is None
    assert lens_unit.attempts and all(a.returned for a in lens_unit.attempts)
    brief = out.output.strip().splitlines()[-1]
    assert '"phase/2"' in brief and '"implement-phase"' in brief
    assert git(root, "status", "--porcelain").strip() == ""

    status = fr(root, ["run", "status", "r1"])
    assert status.exit_code == 0, status.output
    assert "implement" in status.output
    idle = fr(root, ["run", "check", "r1", "--idle"])
    assert idle.exit_code == 0, idle.output


def test_after_the_lens_leftovers_phase_the_checks_run_again_and_deliver_refuses_a_second(
    tmp_path: Path,
) -> None:
    from tests.unit.record_support import SLUG, fr

    root = _at_lens_review(tmp_path)
    out = fr(root, [*LENS_STEP, str(_lens_record(root, 1))])
    assert out.exit_code == 0, out.output
    fixed = fr(root, ["journal", "resolve", "--scope", "plan", "--slug", SLUG, "--id",
                      "l-tests-r1", "--state", "fixed", "--note", "a test covers it"])  # fmt: skip
    assert fixed.exit_code == 0, fixed.output
    _reviewed_phase(root, "phase/2", ["P2.T1.S1", "P2.T1.S2", "P2.T1.S3"], lens=False)
    state = _state(root)
    assert state.steps["implement"].state == "done"
    assert state.steps["journal-check"].state == "done"
    assert state.cursor == "lens-review" and state.steps["lens-review"].state == "running"

    out = fr(root, [*LENS_STEP, str(_lens_record(root, 2))])

    assert out.exit_code == 0, out.output
    state = _state(root)
    assert state.steps["lens-review"].state == "done"
    assert state.cursor == "deliver"
    from fr.run.deliver import deliver_run_leftovers_gate

    with pytest.raises(RunRefusal) as refused:
        deliver_run_leftovers_gate(root, state)
    assert "l-tests-r2" in " ".join(s.text for s in refused.value.lines)


# ── a shape with no phase step to return to (review p3-r1) ───────────────────


def _within_budget(repo: Path, shipped: Path) -> str:
    """Phase 1 declares an estimate, so fr would generate the phase rather than ask. The
    plan changed under the open `lens-review`, which is issued again over it (spec
    2026-12-batch-workflow-solo §C); returns when the new attempt opened."""
    import yaml
    from fr.run import units

    from tests.unit.lens_review_support import PLAN_REL
    from tests.unit.record_support import commit_all
    from tests.unit.test_run_cli import _invoke

    phase = repo / PLAN_REL / "01.yaml"
    doc = yaml.safe_load(phase.read_text())
    doc["phase"]["estimate_lines"] = 1000
    phase.write_text(yaml.safe_dump(doc, sort_keys=False))
    commit_all(repo, "estimate")
    out = _invoke(repo, shipped, ["run", "advance", "r1", "--redispatch"])
    assert out.exit_code == 0, out.output
    commit_all(repo, "reissued")
    attempt = units.last_attempt(_state(repo), "step/lens-review")
    assert attempt is not None and attempt.ticket is not None
    return attempt.dispatched


def _lens_ticket(repo: Path) -> str:
    from tests.unit.record_support import issued_ticket

    ticket = issued_ticket(repo, "lens-review")
    assert ticket
    return ticket


def _no_group_at_lens_review(tmp_path: Path):  # noqa: ANN202
    """`lens-review` of a shape with no grouped phase step before it
    (`lens_review_support.LENS_SHAPE`), its one returned finding `l-security-r1` a
    reviewer-`in` one resolved out of scope by the run (a leftover), all committed."""
    from tests.unit.lens_review_support import at_lens_review, finding, plan_journal
    from tests.unit.opencode_fixture import opencode_env
    from tests.unit.record_support import commit_all
    from tests.unit.test_lenses_review_resolve import GOOD, REVIEW
    from tests.unit.test_run_review_return_resolve import _review_window

    repo, shipped, opened = at_lens_review(tmp_path, lenses=("security", "tests"))
    opened = _within_budget(repo, shipped)
    out = {"kind": "finding", "id": "l-security-r1-resolved", "title": "resolves it",
           "state": "open", "resolves": "l-security-r1", "out_of_scope": True}  # fmt: skip
    plan_journal(repo, REVIEW, finding("l-security-r1", "in")[0], out)
    commit_all(repo, "lens review journal")
    env = opencode_env(_review_window(tmp_path, opened, GOOD))
    return repo, shipped, env


def _no_leftovers_phase_written(repo: Path, before: str) -> None:
    from fr.journal.model import journal_path, parse_journal

    from tests.unit.lens_review_support import PLAN, PLAN_REL
    from tests.unit.record_support import git

    plan = repo / PLAN_REL
    assert sorted(p.name for p in plan.glob("[0-9][0-9].yaml")) == ["01.yaml"]
    entries = parse_journal(journal_path(repo, "plan", PLAN).read_text())
    assert not any(e.id.startswith("leftovers-") for e in entries), [e.id for e in entries]
    assert not any("-reopen-" in e.id for e in entries), [e.id for e in entries]
    assert git(repo, "status", "--porcelain").strip() == ""
    added = git(repo, "log", "--format=", "--name-only", f"{before}..HEAD").split()
    assert f"{PLAN_REL}/02.yaml" not in added, added
    for sha in git(repo, "rev-list", f"{before}..HEAD").split():  # no commit holds them
        diff = git(repo, "show", "--format=", sha)
        assert "leftovers-lens" not in diff and "-reopen-" not in diff, diff


def test_a_lens_leftover_with_no_phase_step_generates_nothing_plain_flag(
    tmp_path: Path,
) -> None:
    from tests.unit.lens_review_support import RESOLVE
    from tests.unit.record_support import head
    from tests.unit.test_lenses_review_resolve import MAP
    from tests.unit.test_run_cli import _invoke_as_harness

    repo, shipped, env = _no_group_at_lens_review(tmp_path)
    before = head(repo)

    argv = [*RESOLVE, "--state", "done", "--evidence", "review=lens-rev", "--evidence", MAP]
    argv += ["--ticket", _lens_ticket(repo)]
    out = _invoke_as_harness(repo, shipped, argv, env)

    assert out.exit_code == 0, out.output
    assert "no grouped `for_each: phase` step" in " ".join(out.output.split())
    _no_leftovers_phase_written(repo, before)
    state = _state(repo)
    assert state.steps["lens-review"].state == "done"
    assert state.cursor == "deliver"


def test_a_lens_leftover_with_no_phase_step_generates_nothing_record(tmp_path: Path) -> None:
    from tests.unit.lens_review_support import RESOLVE, at_lens_review
    from tests.unit.opencode_fixture import opencode_env
    from tests.unit.record_support import _record_version, commit_all, head, write_record
    from tests.unit.test_lenses_review_resolve import GOOD
    from tests.unit.test_run_cli import _invoke_as_harness
    from tests.unit.test_run_review_return_resolve import _review_window

    repo, shipped, opened = at_lens_review(tmp_path, lenses=("security", "tests"))
    opened = _within_budget(repo, shipped)
    record = write_record(
        repo,
        {"schema_version": _record_version(), "run": "r1", "step": "lens-review",
         "outcome": "done",
         "journal": [
             {"kind": "review", "id": "lens-rev", "title": "lens review", "body": "both",
              "global": True},
             {"kind": "finding", "id": "l-security-r1", "title": "a shell string",
              "body": "quote it", "review_scope": "in", "global": True},
         ],
         "resolves": [{"id": "l-security-r1", "state": "out-of-scope", "body": "later"}],
         "evidence": {"review": "lens-rev", "reviewer": "security=ses_gen1,tests=ses_gen2"},
         "ticket": _lens_ticket(repo)},
    )  # fmt: skip
    commit_all(repo, "lens review record")
    env = opencode_env(_review_window(tmp_path, opened, GOOD))
    before = head(repo)

    out = _invoke_as_harness(repo, shipped, [*RESOLVE, "--record", str(record)], env)

    assert out.exit_code == 0, out.output
    assert "no grouped `for_each: phase` step" in " ".join(out.output.split())
    _no_leftovers_phase_written(repo, before)
    state = _state(repo)
    assert state.steps["lens-review"].state == "done"
    assert state.cursor == "deliver"

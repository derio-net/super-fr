"""Which acceptance rows need an op, which have one, and the refusal (spec
2026-12-batch-premerge-ops-coverage R2, R5, R6, R8, R12): `fr.ops.coverage` decides it once,
over data, for every caller."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml
from fr.acceptance.model import Row
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.ops.coverage import (
    Coverage,
    CoverageError,
    OwedRow,
    coverage,
    coverage_message,
    owed_rows,
    run_coverage,
)
from fr.ops.model import Op
from fr.run.model import RunState, StepRecord
from fr.verification.rows import SpecVerification
from fr.verification.spec_section import RowLine, Section

from tests.unit.acceptance_helpers import FRAGMENTS_REL
from tests.unit.clean_product import CleanProduct, clean_quiet, clean_stealthy
from tests.unit.placement_product import _home
from tests.unit.settings_repo import git, make_repo

__all__ = ["_home", "clean_quiet", "clean_stealthy"]


def _row(rid: str, **extra: object) -> Row:
    data: dict[str, object] = {
        "id": rid,
        "capability": "Cap",
        "acceptance": f"{rid} holds",
        "status": "walk-owed",
    }
    data.update(extra)
    return Row.model_validate(data)


def _op(oid: str, rows: tuple[str, ...] = (), check: str | None = "proof") -> Op:
    return Op(id=oid, summary=oid, phase="pre-merge", check=check, rows=rows)


def _section(strategy: str | None = None, **lines: str) -> Section:
    return Section(
        strategy=strategy, rows={rid: RowLine(s, "a reason") for rid, s in lines.items()}
    )


def test_owed_rows_are_pre_merge_operator_rows_by_any_route(tmp_path: Path) -> None:
    section = _section("client-live", by_line="prerelease", agent_line="candidate")
    verification = SpecVerification(tmp_path, section)
    rows = [
        _row("by_verify", verify="prerelease"),
        _row("by_line"),
        _row("by_default"),
        _row("agent_line"),
        _row("agent", verify="candidate"),
        _row("post", verify="live"),
        _row("nothing", verify="none"),
    ]
    got = {r.id: r.strategy for r in owed_rows(rows, verification)}
    assert got == {"by_verify": "prerelease", "by_line": "prerelease", "by_default": "client-live"}


def test_without_a_section_only_a_rows_own_verify_counts(tmp_path: Path) -> None:
    rows = [_row("own", verify="client-live"), _row("none")]
    assert [r.id for r in owed_rows(rows, SpecVerification(tmp_path))] == ["own"]


def test_a_repo_authored_operator_strategy_is_owed(tmp_path: Path) -> None:
    strategies = tmp_path / ".fr" / "verifications"
    strategies.mkdir(parents=True)
    (strategies / "lab-walk.yaml").write_text(
        "verification: lab-walk\nschema: 1\nwhen: pre-merge\ndriver: operator\n"
    )
    rows = [_row("lab", verify="lab-walk", harnesses=["claude-code"])]
    (owed,) = owed_rows(rows, SpecVerification(tmp_path))
    assert (owed.id, owed.strategy, owed.harnesses, owed.walked) == (
        "lab",
        "lab-walk",
        ("claude-code",),
        False,
    )
    assert owed.acceptance == "lab holds"


def test_an_unresolvable_strategy_is_refused_never_covered(tmp_path: Path) -> None:
    """p1-r4: unknown is never "nothing owed": the row is kept, refused and named."""
    (owed,) = owed_rows([_row("x", verify="no-such")], SpecVerification(tmp_path))
    assert owed.id == "x" and owed.strategy == "no-such" and owed.error
    found = coverage([owed], [], {}, None)
    assert found.unresolved == (owed,) and not found.missing and found.refused
    message = coverage_message(found)
    assert message is not None and "`x` (no-such)" in message and "does not resolve" in message
    named = coverage([owed], [_op("a", ("x",))], {}, None)
    assert named.refused and not named.problems  # an op naming it is no unknown id


def test_a_walked_row_is_owed_and_says_so(tmp_path: Path) -> None:
    (owed,) = owed_rows(
        [_row("w", verify="prerelease", status="walked")], SpecVerification(tmp_path)
    )
    assert owed.walked


LIVE = OwedRow("live", "prerelease")
CLIENT = OwedRow("client", "client-live")


def test_a_row_is_covered_by_one_op_or_by_several() -> None:
    got = coverage([LIVE, CLIENT], [_op("a", ("live",)), _op("b", ("live", "client"))], {}, None)
    assert got.covered == {"live": ("a", "b"), "client": ("b",)}
    assert not got.missing and not got.problems and not got.refused


def test_a_row_is_left_out_by_a_reason_or_by_none() -> None:
    got = coverage([LIVE, CLIENT], [], {"live": "the walk needs a lab"}, None)
    assert got.left_out == {"live": "the walk needs a lab"}
    assert got.missing == (CLIENT,)
    every = coverage([LIVE, CLIENT], [], {}, "nothing to walk by hand")
    assert every.left_out == {
        "live": "nothing to walk by hand",
        "client": "nothing to walk by hand",
    }
    assert not every.missing and not every.refused


def test_a_row_with_neither_is_missing() -> None:
    got = coverage([LIVE], [_op("other")], {}, None)
    assert got.missing == (LIVE,) and got.refused


def test_a_walked_row_is_never_missing_and_may_keep_its_op() -> None:
    walked = OwedRow("live", "prerelease", walked=True)
    assert not coverage([walked], [], {}, None).refused
    kept = coverage([walked], [_op("a", ("live",))], {}, None)
    assert kept.covered == {"live": ("a",)} and not kept.refused


def test_an_unknown_id_is_a_problem_in_rows_and_in_rows_without_op() -> None:
    got = coverage([LIVE], [_op("a", ("live", "ghost"))], {"phantom": "r"}, None)
    assert any("`ghost`" in p and "`a`" in p for p in got.problems), got.problems
    assert any("`phantom`" in p and "rows_without_op" in p for p in got.problems), got.problems
    assert got.refused


def test_a_row_both_covered_and_left_out_is_a_problem() -> None:
    got = coverage([LIVE], [_op("a", ("live",))], {"live": "r"}, None)
    assert any("`live`" in p and "both" in p for p in got.problems), got.problems


def test_a_blank_reason_is_a_problem() -> None:
    got = coverage([LIVE], [], {"live": "  "}, None)
    assert any("reason" in p for p in got.problems), got.problems


def test_a_check_cannot_walk_a_row_that_names_harnesses() -> None:
    harnessed = OwedRow("live", "prerelease", ("claude-code",))
    checked = coverage([harnessed], [_op("a", ("live",), check="test -f x")], {}, None)
    assert any("`a`" in p and "harnesses" in p for p in checked.problems), checked.problems
    for close in ("proof", None):
        assert not coverage([harnessed], [_op("a", ("live",), check=close)], {}, None).problems


def test_the_message_names_each_row_its_strategy_the_file_and_the_stub() -> None:
    from dataclasses import replace

    got = coverage([LIVE, CLIENT], [_op("a", ("ghost",))], {}, None)
    text = coverage_message(replace(got, stub="fr ops stub --plan p"))
    assert text is not None
    for needed in ("`live` (prerelease)", "`client` (client-live)", "ops.yaml", "fr ops stub"):
        assert needed in text, text
    assert "`ghost`" in text
    debug = coverage_message(replace(got, where="the debug followup", stub="fr ops stub --run r"))
    assert debug is not None
    assert "the debug followup" in debug and "fr ops stub --run r" in debug


def test_nothing_to_say_is_none() -> None:
    assert coverage_message(Coverage()) is None


def test_a_covering_op_that_still_has_the_stub_check_is_refused() -> None:
    """p1-r11: the op `fr ops stub` writes covers its row only once someone finished it."""
    found = coverage([LIVE], [_op("walk-live", ("live",), check="TODO")], {}, None)
    assert found.unfinished == ("walk-live",) and found.refused
    message = coverage_message(found)
    assert message is not None and "`walk-live`" in message and "check: TODO" in message


@pytest.mark.parametrize("none", [None, "n"])
def test_an_empty_run_is_covered(none: str | None) -> None:
    assert not coverage([], [], {}, none).refused


# --- run_coverage: the inputs bound for a run (R2, R7, R8) ------------------------------

SPEC_REL = f"{ARTIFACT_ROOT}/specs/2026-12-01-walk-design.md"
PLAN_REL = f"{ARTIFACT_ROOT}/plans/2026-12-01-walk"
SPEC = """# Walk

## Requirements

| ID | Requirement |
|----|-------------|
| R1 | It walks. |

## Verification

strategy: candidate
- live: prerelease — only a real session shows it
"""


def _fragment(root: Path, feature: str, rows: list[dict], amendments: list[dict] = ()) -> None:  # type: ignore[assignment]
    path = root / FRAGMENTS_REL / f"{feature}.yaml"
    path.parent.mkdir(parents=True, exist_ok=True)
    data = {"schema_version": 2, "feature": feature, "repo": "o/r", "rows": rows,
            "amendments": list(amendments)}  # fmt: skip
    path.write_text(yaml.safe_dump(data, sort_keys=False))


def _row_of(rid: str, spec: str = "2026-12-01-walk", **extra: object) -> dict:
    return {"id": rid, "capability": "c", "acceptance": f"{rid} holds",
            "origin": [f"spec:{spec}#R1"], "status": "walk-owed", **extra}  # fmt: skip


def _planned(root: Path, ops: str | None) -> RunState:
    (root / SPEC_REL).parent.mkdir(parents=True, exist_ok=True)
    (root / SPEC_REL).write_text(SPEC)
    _fragment(root, "2026-12-01-walk", [_row_of("live"), _row_of("plain")])
    plan = root / PLAN_REL
    plan.mkdir(parents=True, exist_ok=True)
    if ops is not None:
        (plan / "ops.yaml").write_text(ops)
    return RunState(
        run="r1", workflow="fr-goal@2", branch="feat/walk", started="2026-12-01T00:00:00+00:00",
        cursor="deliver",
        steps={
            "design": StepRecord(state="done", emitted={"spec": SPEC_REL}),
            "plan": StepRecord(state="done", emitted={"plan": PLAN_REL}),
        },
    )  # fmt: skip


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = make_repo(tmp_path)
    git(root, "remote", "set-head", "origin", "main")
    git(root, "checkout", "-q", "-b", "feat/walk")
    monkeypatch.chdir(root)
    return root


def test_a_planned_run_binds_its_spec_rows_and_its_plans_ops(repo: Path) -> None:
    found = run_coverage(repo, _planned(repo, None))
    assert found is not None and [r.id for r in found.missing] == ["live"]
    ops = (
        "schema_version: 4\nops:\n"
        "  - {id: w, summary: s, phase: pre-merge, check: proof, rows: [live]}\n"
    )
    covered = run_coverage(repo, _planned(repo, ops))
    assert covered is not None and covered.covered == {"live": ("w",)} and not covered.refused
    left = run_coverage(
        repo, _planned(repo, "schema_version: 4\nrows_without_op: {live: lab only}\n")
    )
    assert left is not None and left.left_out == {"live": "lab only"} and not left.refused


def _debug(root: Path, followup: str) -> RunState:
    from fr.artifacts.layout import layout_for
    from fr.run.followup import declaration_path

    path = declaration_path(layout_for(root), "d1")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(followup)
    return RunState(
        run="d1", workflow="fr-debugging@2", branch="feat/walk",
        started="2026-12-01T00:00:00+00:00", cursor="deliver", steps={},
    )  # fmt: skip


FOLLOWUP = (
    "schema_version: 2\ntester:\n- {id: t, phase: pre-merge, action: connect, expect: online}\n"
)


def test_a_files_none_leaves_out_every_owed_row_of_a_run(repo: Path) -> None:
    """R5, l-tests-r5: read from the plan's `ops.yaml` and from a debug run's followup."""
    planned = run_coverage(repo, _planned(repo, "schema_version: 4\nnone: no lab this month\n"))
    assert planned is not None and [r.id for r in planned.rows] == ["live"]
    assert planned.left_out == {"live": "no lab this month"} and not planned.refused
    _fragment(repo, "2026-12-01-walk", [_row_of("fix", verify="client-live")])
    debug = run_coverage(repo, _debug(repo, "schema_version: 2\nnone: no client here\n"))
    assert debug is not None and [r.id for r in debug.rows] == ["fix"]
    assert debug.left_out == {"fix": "no client here"} and not debug.refused


def test_a_debug_run_answers_for_the_rows_its_branch_adds_and_amends(repo: Path) -> None:
    earlier = [
        _row_of("old", "2026-11-01-earlier", verify="client-live"),
        _row_of("untouched", "2026-11-01-earlier", verify="client-live"),
    ]
    _fragment(repo, "2026-11-01-earlier", earlier)
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "earlier")
    git(repo, "push", "-q", "origin", "HEAD:main")
    git(repo, "fetch", "-q", "origin")
    _fragment(repo, "2026-12-01-fix", [_row_of("new", "2026-12-01-fix", verify="prerelease")])
    amend = {"row": "old", "op": "set-status", "base": 0, "why": "w", "status": "walk-owed",
             "notes": "n"}  # fmt: skip
    _fragment(repo, "2026-11-01-earlier", earlier, [amend])
    found = run_coverage(repo, _debug(repo, FOLLOWUP))
    assert found is not None
    assert {r.id for r in found.missing} == {"new", "old"}
    covered = FOLLOWUP + "rows_without_op: {new: lab only, old: done by hand}\n"
    left = run_coverage(repo, _debug(repo, covered))
    assert left is not None and not left.refused


@pytest.fixture(params=["clean_quiet", "clean_stealthy"])
def placed(request: pytest.FixtureRequest) -> CleanProduct:
    product: CleanProduct = request.getfixturevalue(request.param)
    return product


def test_quiet_and_stealth_bind_a_planned_and_a_debug_run(placed: CleanProduct) -> None:
    """p1-r13: in a real placement the planned run reads its spec rows and its plan's ops from
    the feature root, and a debug run the rows of its own feature."""
    from fr.artifacts.layout import layout_for, repo_rel
    from fr.run.followup import declaration_path

    placed.feature("a")
    git(placed.root, "checkout", "-q", "feat/a")
    fid = placed.feature_id("a")
    row = {"id": "live", "capability": "c", "acceptance": "it holds", "status": "walk-owed",
           "verify": "prerelease"}  # fmt: skip
    placed.write_fragment("a", [row])
    placed.write(
        "a",
        {
            "spec.md": "# a\n\n## Requirements\n\nR1. It holds.\n",
            "plans/p/_meta.yaml": "slug: p\n",
            "plans/p/ops.yaml": "schema_version: 4\nrows_without_op: {live: only a lab walks it}\n",
        },
    )
    started = "2026-12-01T00:00:00+00:00"
    planned = RunState(
        run="r1", workflow="fr-goal@2", branch="feat/a", started=started, cursor="deliver",
        steps={
            "design": StepRecord(state="done", emitted={"spec": repo_rel("spec", fid)}),
            "plan": StepRecord(state="done", emitted={"plan": repo_rel("plan", f"{fid}--p")}),
        },
    )  # fmt: skip
    found = run_coverage(placed.root, planned)
    assert found is not None and [r.id for r in found.rows] == ["live"]
    assert found.left_out == {"live": "only a lab walks it"} and not found.refused
    path = declaration_path(layout_for(placed.root), fid)  # the feature's own run
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(FOLLOWUP)
    debug = RunState(run=fid, workflow="fr-debugging@2", branch="feat/a", started=started,
                     cursor="deliver", steps={})  # fmt: skip
    owed = run_coverage(placed.root, debug)
    assert owed is not None and [r.id for r in owed.missing] == ["live"] and owed.refused


@pytest.mark.parametrize("feature", ["acceptance", "gates"])
def test_acceptance_or_gates_off_leave_nothing_to_check(
    repo: Path, monkeypatch: pytest.MonkeyPatch, feature: str
) -> None:
    """R8 turns off the refusals; with gates off (acceptance on) the rows are still listed
    (p1-r2)."""
    monkeypatch.setattr("fr.settings.disabled", lambda root, f: f == feature)
    planned = run_coverage(repo, _planned(repo, None))
    debug = run_coverage(repo, _debug(repo, FOLLOWUP))
    if feature == "acceptance":
        assert planned is None and debug is None
        return
    assert planned is not None and [r.id for r in planned.missing] == ["live"]
    assert not planned.refused and coverage_message(planned) is None
    assert debug is not None and not debug.refused


def test_a_recorded_plan_missing_from_the_checkout_raises(repo: Path) -> None:
    """p1-r10: a plan the run recorded and nobody can find is a read error, never no ops."""
    import shutil

    state = _planned(repo, None)
    shutil.rmtree(repo / PLAN_REL)
    with pytest.raises(CoverageError, match="plan"):
        run_coverage(repo, state)


def test_a_debug_run_with_no_acceptance_rows_needs_no_merge_base(repo: Path) -> None:
    """p1-r5: a repo that never wrote a fragment has no row to read, so no history is asked."""
    git(repo, "checkout", "-q", "--orphan", "alone")
    git(repo, "commit", "-q", "--allow-empty", "-m", "unrelated")
    found = run_coverage(repo, _debug(repo, FOLLOWUP))
    assert found is not None and found.rows == () and not found.refused


def test_an_unreadable_fragment_raises(repo: Path) -> None:
    state = _planned(repo, None)
    (repo / FRAGMENTS_REL / "2026-12-01-walk.yaml").write_text("rows: [: broken\n")
    with pytest.raises(CoverageError, match="cannot read"):
        run_coverage(repo, state)


def test_an_unreadable_section_raises(repo: Path) -> None:
    state = _planned(repo, None)
    (repo / SPEC_REL).write_text(SPEC.replace("- live: prerelease", "- live prerelease"))
    with pytest.raises(CoverageError, match="cannot read"):
        run_coverage(repo, state)


def test_unreadable_plan_ops_raise(repo: Path) -> None:
    state = _planned(repo, "schema_version: 4\nops: [: broken\n")
    with pytest.raises(CoverageError, match="ops"):
        run_coverage(repo, state)


def test_no_merge_base_raises(repo: Path) -> None:
    git(repo, "checkout", "-q", "--orphan", "alone")
    git(repo, "commit", "-q", "--allow-empty", "-m", "unrelated")
    _fragment(repo, "2026-12-01-fix", [_row_of("new", "2026-12-01-fix", verify="prerelease")])
    with pytest.raises(CoverageError, match="no common history.*unshallow"):
        run_coverage(repo, _debug(repo, FOLLOWUP))


def test_the_fix_for_an_unresolved_row_is_its_verify_not_the_stub() -> None:
    """p1-r16: the stub and a reason clear no unresolved strategy."""
    found = coverage([OwedRow("x", "no-such", error="unknown")], [], {}, None)
    message = coverage_message(found)
    assert message is not None and "verify:" in message and "fr ops stub" not in message

"""Where a run is stopped while a row a person walks before the merge has no op (spec
2026-12-batch-premerge-ops-coverage R3, R4, R6, R7, R12): `fr plan self-review`, the
spec-review warning, the `debug` resolve and `deliver`."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import yaml
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.parser import parse as parse_plan
from fr.plan_ops import self_review
from fr.run.verdict import RunRefusal, Say

from tests.unit.acceptance_helpers import write_matrix_fragments
from tests.unit.test_ops_coverage import FOLLOWUP, _debug, _planned, repo
from tests.unit.test_plan_acceptance_links import _create_plan, _repo

__all__ = ["repo"]

SPEC_REL = f"{ARTIFACT_ROOT}/specs/2026-07-04-toy.md"
ORIGIN = f"own:{SPEC_REL}#R1"


def _row(rid: str, extra: str = "") -> str:
    return (
        f"  - id: {rid}\n"
        '    capability: "Cap"\n'
        f'    acceptance: "{rid}"\n'
        f'    origin: ["{ORIGIN}"]\n'
        "    status: walk-owed\n"
        f"{extra}"
    )


def _review(tmp_path: Path, ops: str | None, *, harnesses: bool = False) -> list[str]:
    root = _repo(tmp_path, matrix=True)
    live = "    verify: prerelease\n    scenario: s.sh\n"
    if harnesses:
        live += "    harnesses: [claude-code]\n"
    write_matrix_fragments(
        root, "schema_version: 4\norg: derio-net\nrepo: own\nrows:\n" + _row("live", live)
    )
    (root / SPEC_REL).write_text(
        "# Toy\n\n## Requirements\n\nR1. x\n\n"
        "## Implementation Plans\n\n| Plan | Repo | File | Depends on |\n|--|--|--|--|\n"
    )
    plan_dir = _create_plan(root)
    if ops is not None:
        (plan_dir / "ops.yaml").write_text(ops)
    return [i.message for i in self_review(parse_plan(plan_dir)) if i.severity == "error"]


def _premerge(errors: list[str]) -> list[str]:
    return [e for e in errors if "pre-merge rows" in e or "rows the ops" in e]


OP = "  - {id: walk-live, summary: Walk it, phase: pre-merge, check: proof, rows: [live]}\n"


def test_self_review_refuses_a_row_with_no_op(tmp_path: Path) -> None:
    (error,) = _premerge(_review(tmp_path, None))
    assert "`live` (prerelease)" in error and "ops.yaml" in error and "fr ops stub" in error


def test_self_review_passes_a_covered_or_left_out_row(tmp_path: Path) -> None:
    assert _premerge(_review(tmp_path / "a", "schema_version: 4\nops:\n" + OP)) == []
    left = "schema_version: 4\nrows_without_op: {live: only a lab walks it}\n"
    assert _premerge(_review(tmp_path / "b", left)) == []


@pytest.mark.parametrize(
    ("ops", "says"),
    [
        ("schema_version: 4\nops:\n" + OP.replace("[live]", "[live, ghost]"), "`ghost`"),
        ("schema_version: 4\nrows_without_op: {phantom: r}\nops:\n" + OP, "`phantom`"),
        ("schema_version: 4\nrows_without_op: {live: r}\nops:\n" + OP, "both"),
    ],
)
def test_self_review_refuses_each_wrong_row(tmp_path: Path, ops: str, says: str) -> None:
    (error,) = _premerge(_review(tmp_path, ops))
    assert says in error, error


def test_self_review_refuses_a_check_on_a_harnessed_row(tmp_path: Path) -> None:
    ops = "schema_version: 4\nops:\n" + OP.replace("check: proof", "check: 'true'")
    (error,) = _premerge(_review(tmp_path, ops, harnesses=True))
    assert "harnesses" in error and "`walk-live`" in error


def test_self_review_warns_of_a_scenario_that_only_prints(tmp_path: Path) -> None:
    """R25: the scenario of a pre-merge row prints instructions and acts on nothing."""
    from tests.unit.test_ops_lint import PRINTS

    def warnings(root: Path, script: str) -> list[str]:
        _review(root, None)
        (root / "s.sh").write_text(script)
        plan = parse_plan(root / ARTIFACT_ROOT / "plans" / "2026-07-04-toy")
        return [i.message for i in self_review(plan) if i.severity == "warn"]

    (warning,) = [w for w in warnings(tmp_path / "a", PRINTS) if "only prints" in w]
    assert "`live` (prerelease)" in warning and "`s.sh`" in warning and "rows:" in warning
    acting = PRINTS.replace("instructions\n", "instructions\nfr verification walk --run r\n")
    assert not [w for w in warnings(tmp_path / "b", acting) if "only prints" in w]


# --- deliver and the spec-review warning ------------------------------------------------


def _refusal(call: object) -> str:
    with pytest.raises(RunRefusal) as refused:
        call()  # type: ignore[operator]
    assert refused.value.exit_code == 2
    return "\n".join(s.text for s in refused.value.lines)


def test_deliver_refuses_a_planned_run_with_a_row_and_no_op(repo: Path) -> None:
    from fr.run.deliver import deliver_coverage_gate

    said = _refusal(lambda: deliver_coverage_gate(repo, _planned(repo, None)))
    assert "`live` (prerelease)" in said and "fr ops stub --plan" in said
    ops = "schema_version: 4\nops:\n" + OP
    deliver_coverage_gate(repo, _planned(repo, ops))  # covered: no refusal


def test_deliver_refuses_a_debug_run_naming_the_followup(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.ops.coverage import OwedRow
    from fr.run.deliver import deliver_coverage_gate

    monkeypatch.setattr(
        "fr.ops.coverage.feature_rows", lambda root: [OwedRow("live", "client-live")]
    )
    said = _refusal(lambda: deliver_coverage_gate(repo, _debug(repo, FOLLOWUP)))
    assert "`live` (client-live)" in said and "debug followup" in said
    assert "fr ops stub --run d1" in said
    left = FOLLOWUP + "rows_without_op: {live: no client to walk}\n"
    deliver_coverage_gate(repo, _debug(repo, left))


def test_deliver_refuses_an_unreadable_input_naming_it(repo: Path) -> None:
    from fr.run.deliver import deliver_coverage_gate

    state = _planned(repo, "schema_version: 4\nops: [: broken\n")
    said = _refusal(lambda: deliver_coverage_gate(repo, state))
    assert "cannot be checked" in said and "ops" in said


def test_the_pr_body_lists_a_debug_runs_rows(repo: Path) -> None:
    """R23, l-tests-r3: the rendered body, beside a tester step and under a file's `none:`."""
    from fr.artifacts.layout import layout_for
    from fr.record.pr_body import render_pr_body
    from fr.run.model import parse_run_state

    from tests.unit.ops_unit_support import debug_run
    from tests.unit.settings_repo import git
    from tests.unit.test_ops_coverage import _fragment, _row_of

    git(repo, "push", "-q", "-u", "origin", "feat/walk")
    _fragment(
        repo,
        "2026-12-01-walk",
        [_row_of("live", verify="client-live"), _row_of("lab", verify="prerelease")],
    )

    def owed(op: dict[str, Any] | None = None, **declared: Any) -> list[str]:
        debug_run(repo, "d1", op, **declared)
        state = parse_run_state(layout_for(repo).path("run", "d1").read_text())
        body = render_pr_body(repo, state)
        section = body.split("## Pre-merge verification owed\n")[1].split("\n## ")[0]
        return section.strip().splitlines()

    op = {"id": "walk-live", "summary": "s", "phase": "pre-merge", "check": "proof",
          "rows": ["live"]}  # fmt: skip
    step = yaml.safe_load(FOLLOWUP)["tester"]
    tester, live, lab = owed(op, tester=step, rows_without_op={"lab": "no lab here"})
    assert "`t`" in tester and "connect" in tester
    assert "`live` (client-live) — live holds" in live and "`walk-live`" in live
    assert "fr ops gate --run d1 --gate ops-pre" in live
    assert "`lab` (prerelease)" in lab and "not walked before this merge: no lab here" in lab
    for line, name in zip(owed(none="nobody is around"), ("live", "lab"), strict=True):
        assert f"`{name}` (" in line and "not walked before this merge: nobody is around" in line


def test_spec_review_warns_of_rows_that_will_need_ops(repo: Path) -> None:
    from fr.run.deliver import warn_premerge_rows

    state = _planned(repo, None)
    del state.steps["plan"]
    said: list[Say] = []
    warn_premerge_rows(repo, state, said.append)
    (warning,) = said
    assert warning.text.startswith("warning:") and "will need ops" in warning.text
    assert "`live`" in warning.text


# --- the debug resolve: refused before anything is written (R7) ---------------------------


def debug_at_its_step(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[Path, Any, Path, dict[str, Any]]:
    """A debug run `r` at its `debug` step, its record written and not resolved, whose feature
    adds the `client-live` row `live`: `(root, cli, record path, record fields)`."""
    from fr.artifacts.layout import repo_rel
    from fr.journal.model import append_journal_entry
    from fr.ops.coverage import OwedRow
    from fr.record.model import RECORD_SCHEMA_VERSION, record_path

    from tests.unit.shipped_env import defaults_root
    from tests.unit.test_fr_debugging_shape import _entry
    from tests.unit.test_run_cli import _brief_of, _invoke, _write_shape
    from tests.unit.test_run_cli import _repo as _run_repo
    from tests.unit.test_solo_debug import SHAPE

    root, shipped = _run_repo(tmp_path), tmp_path / "shipped"
    monkeypatch.chdir(root)
    monkeypatch.setenv("HOME", str(tmp_path / "user"))
    _write_shape(shipped, "fr-debugging", SHAPE)
    monkeypatch.setenv("FR_SHIPPED_DEFAULTS_DIR", str(defaults_root(shipped, "workflows")))
    monkeypatch.setattr("fr.ops.coverage.feature_rows", lambda r: [OwedRow("live", "client-live")])

    def cli(*args: str):  # type: ignore[no-untyped-def]
        return _invoke(root, shipped, list(args))

    assert cli("run", "start", "fr-debugging", "--branch", "b", "--run-id", "r").exit_code == 0
    ticket = _brief_of(cli("run", "advance", "r").output)["unit"]["ticket"]
    journal = repo_rel("journal-debug", "bug")
    append_journal_entry(root / journal, "bug", _entry("root-cause", "cause"))
    append_journal_entry(root / journal, "bug", _entry("finding", "defect", state="fixed"))
    fields = {
        "schema_version": RECORD_SCHEMA_VERSION, "run": "r", "step": "debug", "ticket": ticket,
        "outcome": "done", "emitted": {"debug": journal},
        "followup": yaml.safe_load(FOLLOWUP),
    }  # fmt: skip
    path = record_path(root, "r", "debug")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(fields))
    return root, cli, path, fields


def test_the_debug_resolve_refuses_an_uncovered_row_and_writes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.artifacts.layout import layout_for
    from fr.run.followup import declaration_path

    root, cli, path, fields = debug_at_its_step(tmp_path, monkeypatch)
    refused = cli("run", "resolve", "r", "--step", "debug", "--record", str(path))
    assert refused.exit_code == 2, refused.output
    assert "`live` (client-live)" in refused.output and "fr ops stub --run r" in refused.output
    assert not declaration_path(layout_for(root), "r").exists()
    fields["followup"]["rows_without_op"] = {"live": "no client to walk"}  # type: ignore[index]
    path.write_text(yaml.safe_dump(fields))
    passed = cli("run", "resolve", "r", "--step", "debug", "--record", str(path))
    assert passed.exit_code == 0, passed.output


# --- the review's findings ------------------------------------------------------------------


def test_self_review_binds_the_shapes_default_strategy(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """p1-r1: a row with no `verify:` and no section line takes the shape's default, as
    `deliver` reads it, so self-review sees the gap first."""
    from types import SimpleNamespace

    monkeypatch.setattr(
        "fr.workflow.resolve.workflow_for_plan",
        lambda plan, *a, **k: SimpleNamespace(verification="client-live"),
    )
    root = _repo(tmp_path, matrix=True)
    install = root / ".fr" / "candidate-install"
    install.parent.mkdir(parents=True, exist_ok=True)
    install.write_text("#!/bin/sh\n")
    install.chmod(0o755)
    write_matrix_fragments(
        root,
        "schema_version: 4\norg: derio-net\nrepo: own\nrows:\n" + _row("plain") + _row("other"),
    )
    (root / SPEC_REL).write_text(
        "# Toy\n\n## Requirements\n\nR1. x\n\n## Verification\n\n- other: none — nothing\n\n"
        "## Implementation Plans\n\n| Plan | Repo | File | Depends on |\n|--|--|--|--|\n"
    )
    plan_dir = _create_plan(root)
    errors = [i.message for i in self_review(parse_plan(plan_dir)) if i.severity == "error"]
    assert any("`plain` (client-live)" in e for e in _premerge(errors)), errors


def test_self_review_reports_an_unresolved_strategy_once(tmp_path: Path) -> None:
    """p1-r4: self-review's own Verification check names it; coverage does not again."""
    root = _repo(tmp_path, matrix=True)
    write_matrix_fragments(
        root,
        "schema_version: 4\norg: derio-net\nrepo: own\nrows:\n"
        + _row("typo", "    verify: client-lvie\n"),
    )
    (root / SPEC_REL).write_text(
        "# Toy\n\n## Requirements\n\nR1. x\n\n"
        "## Implementation Plans\n\n| Plan | Repo | File | Depends on |\n|--|--|--|--|\n"
    )
    errors = [
        i.message for i in self_review(parse_plan(_create_plan(root))) if i.severity == "error"
    ]
    assert len([e for e in errors if "client-lvie" in e]) == 1, errors


def _typo_run(repo: Path, ops: str | None = None):  # type: ignore[no-untyped-def]
    from tests.unit.test_ops_coverage import _fragment, _row_of

    state = _planned(repo, ops)
    _fragment(repo, "2026-12-01-walk", [_row_of("typo", verify="client-lvie")])
    return state


def test_deliver_refuses_an_unresolved_strategy(repo: Path) -> None:
    """p1-r4: unknown is never covered at deliver."""
    from fr.run.deliver import deliver_coverage_gate

    said = _refusal(lambda: deliver_coverage_gate(repo, _typo_run(repo)))
    assert "`typo` (client-lvie)" in said and "does not resolve" in said


def test_the_debug_resolve_refuses_an_unresolved_strategy(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """p1-r4: a typo in a debug row's `verify:` does not switch R7 off."""
    from fr.ops.coverage import owed_rows
    from fr.run.followup import parse_followup, refuse_uncovered
    from fr.verification.rows import SpecVerification

    from tests.unit.test_ops_coverage import _row

    rows = owed_rows([_row("typo", verify="client-lvie")], SpecVerification(repo))
    monkeypatch.setattr("fr.ops.coverage.feature_rows", lambda root: rows)
    with pytest.raises(ValueError, match="does not resolve"):
        refuse_uncovered(repo, "d1", parse_followup(FOLLOWUP))


def test_deliver_refuses_an_op_that_still_has_the_stub_check(repo: Path) -> None:
    """p1-r11: a late stub nobody finished does not pass deliver."""
    from fr.run.deliver import deliver_coverage_gate

    said = _refusal(
        lambda: deliver_coverage_gate(
            repo, _planned(repo, "schema_version: 4\nops:\n" + OP.replace("proof", "TODO"))
        )
    )
    assert "`walk-live`" in said and "check: TODO" in said


# --- fix check round 1 -----------------------------------------------------------------------


def test_with_gates_off_no_refusing_caller_reads_an_input(
    repo: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """p1-r15: R8 turns R3, R4, R6 and R7 off, so an unreadable input refuses nothing."""
    from fr.ops.coverage import CoverageError
    from fr.parser import Plan
    from fr.plan_review.checks import _premerge_coverage_issues
    from fr.run.deliver import deliver_coverage_gate, warn_premerge_rows
    from fr.run.followup import parse_followup, refuse_uncovered

    def unreadable(*a: object, **k: object) -> object:
        raise CoverageError("cannot read anything")

    for name in ("run_coverage", "plan_coverage", "debug_coverage", "feature_rows"):
        monkeypatch.setattr(f"fr.ops.coverage.{name}", unreadable)
    monkeypatch.setattr("fr.settings.disabled", lambda root, f: f == "gates")
    state = _planned(repo, "schema_version: 4\nops: [: broken\n")
    deliver_coverage_gate(repo, state)
    said: list[Say] = []
    warn_premerge_rows(repo, state, said.append)
    assert said == []
    refuse_uncovered(repo, "d1", parse_followup(FOLLOWUP))
    plan = Plan.__new__(Plan)
    object.__setattr__(plan, "repo_root", repo)
    assert _premerge_coverage_issues(plan) == []

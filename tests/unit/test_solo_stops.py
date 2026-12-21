"""Standalone selection, resumption and proof without a prior cursor."""

import hashlib
import re
from pathlib import Path

import pytest
import yaml
from fr.isolation.hostworktree import HostWorktreeTarget
from fr.run import units
from fr.run.model import load_run_state

from tests.unit.acceptance_helpers import FRAGMENTS_REL
from tests.unit.record_support import snapshot
from tests.unit.requirements_support import DESIGN_SHAPE_SECTION, REQUIREMENTS_SECTION
from tests.unit.settings_repo import git, make_repo
from tests.unit.spec_review_support import spec_review_evidence
from tests.unit.test_run_adopt import _commit_all, _write_plan, _write_spec
from tests.unit.test_run_cli import (
    _GROUPED_SHAPE,
    _brief_of,
    _invoke,
    _repo,
    _started_grouped_with_plan,
    _walk_grouped_with_plan,
    _write_shape,
)

CLI = """workflow: solo
schema: 2
unit: run
coordinator: {station: editor, reason: Consistency}
steps:
  - {id: edit/one, kind: cli, station: engine, run: echo edited}
  - {id: check, kind: cli, station: engine, run: touch ../second}
"""


def test_first_rows_and_review_correction_keep_the_issued_tickets(tmp_path: Path):
    root = HostWorktreeTarget(make_repo(tmp_path)).up(profile=None, branch="feat/book").worktree
    shipped = tmp_path / "shipped"
    shipped.mkdir()

    def run(*args, expected=0):
        out = _invoke(root, shipped, list(args))
        assert out.exit_code == expected, (out.output, out.exception)
        return out.output

    def resolve(brief, record, expected=0):
        path = root / brief["record"]["path"]
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(yaml.safe_dump(record))
        return run(
            "run",
            "resolve",
            "r",
            "--step",
            record["step"],
            "--record",
            str(path),
            "--no-advance",
            expected=expected,
        )

    run(
        "run",
        "start",
        "fr-goal",
        "--branch",
        "feat/book",
        "--run-id",
        "r",
        "--driver",
        "standalone",
        "--stop-after",
        "spec-review",
    )
    gate = _brief_of(run("run", "advance", "r"))
    before = git(root, "rev-parse", "HEAD")
    assert "brainstorm record" in run("acceptance", "init", expected=2)
    assert git(root, "rev-parse", "HEAD") == before
    assert not (root / FRAGMENTS_REL).exists()
    spec = _write_spec(root)
    path = root / spec
    path.write_text(path.read_text() + REQUIREMENTS_SECTION + DESIGN_SHAPE_SECTION)
    slug = path.stem.removesuffix("-design")
    row = {
        "id": "widget",
        "capability": "Build",
        "acceptance": "The widget is built.",
        "status": "not-implemented",
        "origin": [f"spec:{slug}#R1"],
    }
    record = yaml.safe_load(gate["record"]["template"])
    record.update(emitted={"spec": spec}, acceptance=[row], evidence={"answered_by": "agent"})
    resolve(gate, record)
    fragment = yaml.safe_load((root / FRAGMENTS_REL / f"{slug}.yaml").read_text())
    assert fragment["rows"][0]["origin"] == row["origin"]
    assert not (root / ".gitignore").exists()
    assert not (root / ".claude").exists()

    review = _brief_of(run("run", "advance", "r"))
    unit = review["unit"]
    assert "issued product" in run("acceptance", "init", "--with-ci", expected=2)
    assert not (root / ".github").exists()
    record = yaml.safe_load(review["record"]["template"])
    record["evidence"] = {"review": "checked", "reviewer": "spec-reviewer-1"}
    record["journal"] = [
        {"kind": "review", "id": "checked", "title": "Spec review", "body": "See s1."},
        {"kind": "finding", "id": "s1", "review_scope": "in", "title": "Missing unit"},
    ]
    record["resolves"] = [{"id": "s1", "state": "fixed", "body": "Named the unit."}]
    path.write_text(path.read_text().replace("widget is built", "widget is built in seconds"))
    corrected = path.read_bytes()
    after = hashlib.sha256(corrected).hexdigest()
    assert "input changed" in resolve(review, record, expected=2)
    change = {"before": "0" * 64, "after": after}
    record["edits"] = {"spec": change}
    assert "preimage" in resolve(review, record, expected=2)
    change["before"] = unit["inputs"]["spec"]
    path.write_bytes(corrected + b"third party edit\n")
    assert "input changed" in resolve(review, record, expected=2)
    path.write_bytes(corrected)
    record["emitted"] = {"spec": spec}
    assert "replacement spec" in resolve(review, record, expected=2)
    del record["emitted"]
    for refusal in (
        {"journal": record["journal"][:1], "resolves": []},
        {"journal": [record["journal"][0], dict(record["journal"][1], review_scope="out")]},
        {"resolves": [dict(record["resolves"][0], id="s2")]},
    ):
        assert "fixed in-scope finding" in resolve(review, record | refusal, expected=2)
    assert "successful return" in resolve(review, record | {"outcome": "blocked"}, expected=2)
    assert "not owned" in resolve(review, record | {"edits": {"plan": change}}, expected=2)
    resolve(review, record)
    state = load_run_state(root, "r")
    assert state.paused and state.cursor == "plan"
    for step, issued in (("brainstorm", gate["unit"]), ("spec-review", unit)):
        (attempt,) = units.attempts(state.steps[step], f"step/{step}")
        assert attempt.ticket.id == issued["ticket"] and attempt.outcome == "done"
    assert git(tmp_path / "origin.git", "show", f"feat/book:{spec}") == corrected.decode()
    assert "paused" in run("run", "advance", "r")
    planning = _brief_of(run("run", "advance", "r", "--continue"))
    assert planning["unit"]["inputs"]["spec"] == after
    plan_record = yaml.safe_load(planning["record"]["template"])
    plan_record["edits"] = {"spec": {"before": after, "after": after}}
    assert "not owned" in resolve(planning, plan_record, expected=2)


def test_cli_pause_is_durable_and_terminal_stop_does_not_pause(tmp_path: Path):
    root, shipped = _repo(tmp_path), tmp_path / "shipped"
    _write_shape(shipped, "solo", CLI)
    start = _invoke(
        root,
        shipped,
        ["run", "start", "solo", "--branch", "b", "--run-id", "r", "--stop-after", "edit/one"],
    )
    assert start.exit_code == 0, start.output
    for _ in range(2):
        result = _invoke(root, shipped, ["run", "advance", "r"])
        assert result.exit_code == 0 and "paused" in result.output, result.output
        assert not (tmp_path / "second").exists()
    run = load_run_state(root, "r")
    assert run.paused and run.cursor == "check" and run.steps["check"].state == "pending"
    assert units.attempts(run.steps["edit/one"], "step/edit/one")[0].outcome == "done"
    pickup = _invoke(root, shipped, ["pickup", "--run", "r"])
    assert (
        "editor" in pickup.output
        and "Consistency" in pickup.output
        and "--continue" in pickup.output
    )
    idle = _invoke(root, shipped, ["run", "check", "r", "--idle"])
    assert idle.exit_code == 0 and "paused" in idle.output
    refused = _invoke(
        root, shipped, ["run", "advance", "r", "--continue", "--stop-after", "edit/one"]
    )
    assert refused.exit_code == 2 and load_run_state(root, "r").paused
    result = _invoke(root, shipped, ["run", "advance", "r", "--continue", "--stop-after", "check"])
    assert result.exit_code == 0 and (tmp_path / "second").exists(), result.output
    assert not load_run_state(root, "r").paused
    pickup = _invoke(root, shipped, ["pickup", "--run", "r"])
    assert pickup.exit_code == 0 and "Next: complete" in pickup.output, pickup.output


def test_member_stop_validates_phase_and_suspends_before_next_member(tmp_path: Path):
    root, shipped = _repo(tmp_path), tmp_path / "shipped"
    _write_shape(shipped, "grouped", _GROUPED_SHAPE)
    _started_grouped_with_plan(root, shipped)
    args = ["run", "advance", "r1", "--stop-after", "implement"]
    for wrong in [
        ["--stop-member", "code"],
        ["--stop-phase", "1"],
        ["--stop-phase", "2", "--stop-member", "code"],
        ["--stop-phase", "1", "--stop-member", "wrong"],
    ]:
        assert _invoke(root, shipped, args + wrong).exit_code == 2
    result = _invoke(root, shipped, args + ["--stop-phase", "1", "--stop-member", "code"])
    assert result.exit_code == 0, result.output
    before = load_run_state(root, "r1")
    refused = _invoke(
        root, shipped, ["run", "resolve", "r1", "--step", "implement", "--state", "done"]
    )
    assert refused.exit_code == 2 and "selected member" in refused.output, refused.output
    assert load_run_state(root, "r1") == before
    result = _invoke(
        root,
        shipped,
        ["run", "resolve", "r1", "--step", "code", "--item", "phase/1", "--state", "done"],
    )
    assert result.exit_code == 0, result.output
    assert "paused" in _invoke(root, shipped, args[:3]).output
    record = load_run_state(root, "r1").steps["implement"]
    assert not units.attempts(record, "phase/1/peer-review")
    assert (
        _brief_of(_invoke(root, shipped, args[:3] + ["--continue"]).output)["step"] == "peer-review"
    )


def test_whole_group_stop_requires_the_actual_members(tmp_path: Path):
    root, shipped = _repo(tmp_path), tmp_path / "shipped"
    _write_shape(shipped, "grouped", _GROUPED_SHAPE)
    _started_grouped_with_plan(root, shipped)
    first = _invoke(root, shipped, ["run", "advance", "r1", "--stop-after", "implement"])
    assert _brief_of(first.output)["step"] == "code"
    result = _invoke(
        root, shipped, ["run", "resolve", "r1", "--step", "implement", "--state", "done"]
    )
    assert result.exit_code == 2 and "member" in result.output, result.output
    assert load_run_state(root, "r1").cursor == "implement"


def test_retagged_member_stop_holds_before_return_or_redispatch(tmp_path: Path):
    from tests.unit.test_run_adopt import _with_manual_phase

    root, shipped = _repo(tmp_path), tmp_path / "shipped"
    _write_shape(shipped, "grouped", _GROUPED_SHAPE)
    plan = _write_plan(root, phases=2)
    _walk_grouped_with_plan(root, shipped, str(plan.relative_to(root)))
    selected = _invoke(
        root,
        shipped,
        [
            "run",
            "advance",
            "r1",
            "--stop-after",
            "implement",
            "--stop-phase",
            "2",
            "--stop-member",
            "code",
        ],
    )
    assert _brief_of(selected.output)["item"] == "phase/1", selected.output
    _with_manual_phase(plan, 2)
    before = load_run_state(root, "r1")
    for args in (
        ["advance", "r1", "--redispatch"],
        ["resolve", "r1", "--step", "code", "--item", "phase/1", "--state", "done"],
    ):
        result = _invoke(root, shipped, ["run", *args])
        assert result.exit_code == 2 and "not an agentic phase" in result.output, result.output
        assert load_run_state(root, "r1") == before


def test_flat_review_uses_its_own_attempt_and_excludes_the_phase_author():
    from fr.run.evidence.review import verify_reviewer
    from fr.run.evidence.target import EvidenceTarget
    from fr.run.model import Attempt, RunState, StepRecord
    from fr.run.verdict import RunRefusal

    def loop(who, when):
        record = StepRecord(state="running")
        return units.with_attempt_appended(
            record,
            "phase/1",
            Attempt(
                dispatched=when,
                agent=who,
                agent_type="worker",
            ),
        )

    state = RunState(
        run="r",
        branch="work",
        workflow="flat@2",
        started="then",
        cursor="check",
        steps={"write": loop("writer", "first"), "check": loop("reader", "second")},
    )
    assert units.last_attempt(state, "phase/1").dispatched == "second"
    with pytest.raises(RunRefusal, match="IMPLEMENTED"):
        verify_reviewer(
            "phase/1",
            "writer",
            state,
            target=EvidenceTarget("plan", 1),
            opened="second",
            warn=lambda _: None,
        )


def test_flat_solo_iteration_opens_and_closes_a_phase_attempt(tmp_path: Path):
    root, shipped = _repo(tmp_path), tmp_path / "shipped"
    _write_shape(
        shipped,
        "grouped",
        """workflow: grouped
schema: 2
unit: run
steps:
  - {id: plan, kind: agent, station: architect, skill: plan, emits: [plan]}
  - {id: edit, kind: agent, station: developer, skill: edit, for_each: phase, needs: [plan]}
""",
    )
    _walk_grouped_with_plan(root, shipped)
    first = _invoke(root, shipped, ["run", "advance", "r1"])
    assert _brief_of(first.output)["item"] == "phase/1"
    resolve = [
        "run",
        "resolve",
        "r1",
        "--step",
        "edit",
        "--state",
        "done",
        "--ticket",
        _brief_of(first.output)["unit"]["ticket"],
    ]
    assert _invoke(root, shipped, resolve).exit_code == 2
    result = _invoke(root, shipped, resolve + ["--item", "phase/1"])
    assert result.exit_code == 0, result.output
    record = load_run_state(root, "r1").steps["edit"]
    assert record.state == "done" and units.unit_keys(record) == ("phase/1",)
    assert units.attempts(record, "phase/1")[0].outcome == "done"


@pytest.mark.parametrize(
    ("shape", "stop"),
    [
        ("fr-goal", "spec-review"),
        ("fr-goal-light", "spec-plan-review"),
        ("fr-goal", "plan-review"),
        ("fr-goal", "plan"),
    ],
)
def test_document_preview_rechecks_inputs_without_inventing_review(tmp_path: Path, shape, stop):
    root, shipped = _repo(tmp_path), tmp_path / "shipped"
    shipped.mkdir()
    spec = _write_spec(root)
    target = root / spec if stop in ("spec-review", "plan") else _write_plan(root, phases=1)
    if stop in ("plan-review", "plan"):
        spec_review_evidence(root, spec)
    _commit_all(root)
    args = ["run", "adopt", str(target), "--workflow", shape, "--run-id", "r", "--stop-after", stop]
    before = snapshot(root)
    result = _invoke(root, shipped, [*args, "--preview"])
    assert result.exit_code == 0 and stop in result.output, result.output
    assert snapshot(root) == before
    token = re.search(r"--expect ([a-f0-9]{64})", result.output)[1]
    original = (root / spec).read_text()
    (root / spec).write_text(original + "changed\n")
    apply = [*args, "--expect", token]
    assert _invoke(root, shipped, apply).exit_code == 2
    (root / spec).write_text(original)
    result = _invoke(root, shipped, apply)
    assert result.exit_code == 0, result.output
    run = load_run_state(root, "r")
    assert run.cursor == stop and run.steps[stop].state == "pending"
    assert run.stop_after.step == stop and not run.steps[stop].units


@pytest.mark.parametrize(
    ("shape", "stop"), [("fr-goal", "plan-review"), ("fr-goal-light", "spec-plan-review")]
)
def test_review_does_not_restart_a_progressed_plan(tmp_path: Path, shape: str, stop: str):
    root, shipped = _repo(tmp_path), tmp_path / "shipped"
    shipped.mkdir()
    spec = _write_spec(root)
    plan = _write_plan(root, phases=1, complete=1)
    spec_review_evidence(root, spec)
    _commit_all(root)
    out = _invoke(
        root,
        shipped,
        [
            "run",
            "adopt",
            str(plan),
            "--workflow",
            shape,
            "--stop-after",
            stop,
            "--preview",
        ],
    )
    assert out.exit_code == 2 and "completed work" in out.output, out.output


def test_plan_check_cannot_infer_a_prerequisite_review(tmp_path: Path):
    root, shipped = _repo(tmp_path), tmp_path / "shipped"
    shipped.mkdir()
    _write_spec(root)
    plan = _write_plan(root, phases=1)
    _commit_all(root)
    out = _invoke(
        root, shipped, ["run", "adopt", str(plan), "--stop-after", "plan-review", "--preview"]
    )
    assert out.exit_code == 2 and "spec-review" in out.output, out.output


@pytest.mark.parametrize("target", ["brainstorm", "spec-review", "plan", "plan-review"])
def test_standalone_selects_design_or_plan_before_any_work(tmp_path: Path, target: str) -> None:
    root, shipped = _repo(tmp_path), tmp_path / "shipped"
    shipped.mkdir()
    result = _invoke(
        root,
        shipped,
        [
            "run",
            "start",
            "fr-goal",
            "--branch",
            "b",
            "--run-id",
            "r",
            "--driver",
            "standalone",
            "--stop-after",
            target,
        ],
    )
    assert result.exit_code == 0, result.output
    state = load_run_state(root, "r")
    assert state.driver == "standalone" and state.stop_after.step == target
    assert state.cursor == "brainstorm" and not state.steps["brainstorm"].answered_by


def test_selecting_a_review_does_not_authorise_its_prerequisites(tmp_path: Path) -> None:
    root, shipped = _repo(tmp_path), tmp_path / "shipped"
    shipped.mkdir()
    start = _invoke(
        root, shipped, ["run", "start", "fr-debugging", "--branch", "b", "--run-id", "r"]
    )
    assert start.exit_code == 0, start.output
    result = _invoke(root, shipped, ["run", "advance", "r", "--stop-after", "review"])
    assert result.exit_code == 2 and "debug" in result.output
    assert load_run_state(root, "r").steps["debug"].state == "pending"


@pytest.mark.parametrize("extra", [[], ["--supersede"], ["--supersede", "--yes"]])
def test_no_cursor_cannot_skip_spec_review_to_write_a_plan(tmp_path: Path, extra) -> None:
    root, shipped = _repo(tmp_path), tmp_path / "shipped"
    shipped.mkdir()
    spec = _write_spec(root)
    _commit_all(root)
    before = snapshot(root)
    out = _invoke(root, shipped, ["run", "adopt", str(root / spec), "--stop-after", "plan", *extra])
    assert out.exit_code == 2 and ("--supersede" if extra else "spec-review") in out.output, (
        out.output
    )
    assert snapshot(root) == before


@pytest.mark.parametrize(
    ("author", "review"),
    [("spec, report", "review, reviewer, findings"), ("spec", "review, reviewer, findings, tests")],
)
def test_documents_cannot_prove_extra_obligations(tmp_path: Path, author: str, review: str) -> None:
    root, shipped = _repo(tmp_path), tmp_path / "shipped"
    _write_shape(
        shipped,
        "extra",
        f"""workflow: extra
schema: 1
unit: run
steps:
  - {{id: brainstorm, kind: agent, emits: [{author}]}}
  - {{id: spec-review, kind: agent, emits: [journal:spec], evidence: [{review}]}}
  - {{id: plan, kind: agent, emits: [plan]}}
  - {{id: plan-review, kind: cli, run: echo check}}
""",
    )
    spec = _write_spec(root)
    plan = _write_plan(root, phases=1)
    spec_review_evidence(root, spec)
    _commit_all(root)
    args = [
        "run",
        "adopt",
        str(plan),
        "--workflow",
        "extra",
        "--stop-after",
        "plan-review",
        "--preview",
    ]
    refused = _invoke(root, shipped, args)
    assert refused.exit_code == 2 and "does not prove" in refused.output, refused.output


def test_phase_review_requires_completed_implementation(tmp_path: Path) -> None:
    root, shipped = _repo(tmp_path), tmp_path / "shipped"
    _write_shape(shipped, "grouped", _GROUPED_SHAPE.replace("peer-review", "review-phase"))
    _walk_grouped_with_plan(root, shipped)
    args = ["run", "advance", "r1"]
    selector = ["--stop-after", "implement", "--stop-phase", "1", "--stop-member", "review-phase"]
    refused = _invoke(root, shipped, args + selector)
    assert refused.exit_code == 2 and "not next" in refused.output, refused.output
    assert _brief_of(_invoke(root, shipped, args).output)["step"] == "code"
    result = _invoke(
        root,
        shipped,
        [
            "run",
            "resolve",
            "r1",
            "--step",
            "code",
            "--item",
            "phase/1",
            "--state",
            "done",
        ],
    )
    assert result.exit_code == 0, result.output
    issued = _invoke(root, shipped, args + selector)
    assert _brief_of(issued.output)["step"] == "review-phase"
    run = load_run_state(root, "r1")
    assert run.stop_after.phase == 1 and run.stop_after.member == "review-phase"


def test_phase_review_requires_the_spec_even_after_implementation(tmp_path: Path) -> None:
    from fr.run.model import save_run_state

    root, shipped = _repo(tmp_path), tmp_path / "shipped"
    shipped.mkdir()
    spec = _write_spec(root)
    plan = _write_plan(root, phases=1)
    _commit_all(root)
    adopted = _invoke(root, shipped, ["run", "adopt", str(plan), "--run-id", "r"])
    assert adopted.exit_code == 0, adopted.output
    run = load_run_state(root, "r")
    run.steps["implement"] = units.with_unit_state(
        run.steps["implement"], "phase/1/implement-phase", "done"
    )
    save_run_state(root, run)
    _commit_all(root)
    (root / spec).unlink()
    result = _invoke(
        root,
        shipped,
        [
            "run",
            "advance",
            "r",
            "--stop-after",
            "implement",
            "--stop-phase",
            "1",
            "--stop-member",
            "review-phase",
        ],
    )
    assert result.exit_code == 2 and "missing or unowned spec" in result.output, result.output
    assert not units.attempts(load_run_state(root, "r").steps["implement"], "phase/1/review-phase")


def test_missing_input_cannot_authorize_an_existing_review(tmp_path: Path) -> None:
    root, shipped = _repo(tmp_path), tmp_path / "shipped"
    shipped.mkdir()
    spec = _write_spec(root)
    _commit_all(root)
    args = ["run", "adopt", str(root / spec), "--run-id", "r", "--stop-after", "spec-review"]
    preview = _invoke(root, shipped, [*args, "--preview"])
    token = re.search(r"--expect ([a-f0-9]{64})", preview.output)[1]
    result = _invoke(root, shipped, [*args, "--expect", token])
    assert result.exit_code == 0, result.output
    second = _invoke(root, shipped, [*args, "--preview"])
    assert second.exit_code == 2 and "reuse fr run advance r" in second.output
    (root / spec).unlink()
    refused = _invoke(root, shipped, ["run", "advance", "r", "--stop-after", "spec-review"])
    assert refused.exit_code == 2 and "spec" in refused.output
    assert not load_run_state(root, "r").steps["spec-review"].units


def test_incompatible_rebind_cannot_discard_the_selected_stop(tmp_path: Path) -> None:
    from fr.run.model import RunStateError
    from fr.run.steps import rebind_shape, resolve_manifest_for_state

    root, shipped = _repo(tmp_path), tmp_path / "shipped"
    shipped.mkdir()
    result = _invoke(
        root,
        shipped,
        [
            "run",
            "start",
            "fr-goal",
            "--branch",
            "b",
            "--run-id",
            "r",
            "--stop-after",
            "spec-review",
        ],
    )
    assert result.exit_code == 0, result.output
    state = load_run_state(root, "r")
    with pytest.raises(RunStateError, match="spec-review"):
        rebind_shape(
            state, resolve_manifest_for_state(root, state), "brainstorm", "fr-goal-light", root
        )


@pytest.mark.parametrize(
    "args", [["adopt", "absent", "--stop-after", "spec-review", "--preview"], ["reshape", "absent"]]
)
def test_preview_does_not_try_to_repair_placement(tmp_path: Path, monkeypatch, args) -> None:
    from fr.placement import modes, straggler

    root, shipped = _repo(tmp_path), tmp_path / "shipped"
    shipped.mkdir()
    monkeypatch.setattr(modes, "refused", lambda _: "local straggler")
    monkeypatch.setattr(straggler, "fold_in", lambda _: pytest.fail("preview tried to write"))
    out = _invoke(root, shipped, ["run", *args])
    missing = "requires a live, owned spec" if args[0] == "adopt" else "absent"
    assert out.exit_code == 2 and missing in out.output, out.output


def test_preview_is_not_a_migration_trigger(tmp_path: Path, monkeypatch) -> None:
    from fr.artifacts.paths import ARTIFACT_ROOT

    root, shipped = _repo(tmp_path), tmp_path / "shipped"
    shipped.mkdir()
    spec = _write_spec(root)
    stale = root / ARTIFACT_ROOT / "runs" / "old.yaml"
    stale.parent.mkdir(parents=True, exist_ok=True)
    stale.write_text(
        "schema_version: 13\nrun: old\nbranch: other\nworkflow: fr-goal@1\n"
        "started: earlier\ncursor: brainstorm\nsteps:\n  brainstorm: {state: pending}\n"
    )
    _commit_all(root)
    monkeypatch.delenv("FR_SKIP_MIGRATION", raising=False)
    before = snapshot(root)
    result = _invoke(
        root,
        shipped,
        [
            "run",
            "adopt",
            str(root / spec),
            "--stop-after",
            "spec-review",
            "--preview",
        ],
    )
    assert result.exit_code == 2 and "migrate" in result.output, result.output
    assert snapshot(root) == before

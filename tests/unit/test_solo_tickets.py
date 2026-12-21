"""One read-only decision and one right to return, including after a lost session."""

import json
from pathlib import Path

from fr.run import units
from fr.run.model import load_run_state, run_path

from tests.unit.record_support import snapshot
from tests.unit.test_run_cli import _brief_of, _invoke, _repo, _write_shape

SHAPE = """workflow: solo
schema: 2
unit: run
steps:
  - {id: edit, kind: agent, station: editor, skill: [read, correct]}
  - {id: publish, kind: cli, station: engine, run: echo ok}
"""


def start(tmp_path, text=SHAPE):
    root, shipped = _repo(tmp_path), tmp_path / "shipped"
    _write_shape(shipped, "solo", text)

    def run(*args):
        return _invoke(root, shipped, list(args))

    result = run("run", "start", "solo", "--branch", "b", "--run-id", "r")
    assert result.exit_code == 0, (result.output, result.exception)
    return root, shipped, run


def status(run):
    result = run("run", "status", "r", "--json")
    assert result.exit_code == 0, (result.output, result.exception)
    return json.loads(result.stdout)["unit"]


def test_read_only_decision_and_lost_attempt(tmp_path: Path):
    root, _, run = start(tmp_path)
    before = snapshot(root)
    ready = status(run)
    assert ready == json.loads(run("pickup", "--run", "r", "--json").stdout)["unit"]
    assert ready["action"] == "driver" and ready["skills"] == ["read", "correct"]
    assert not ready["remote_ready"] and str(tmp_path) not in json.dumps(ready)
    assert before == snapshot(root)
    issued = _brief_of(run("run", "advance", "r").output)["unit"]
    held = status(run)
    assert issued == held and held["wake"] == "return or abandon"
    assert issued["contract"] == ready["contract"] and issued["attempt"] == 1
    assert run("run", "advance", "r").exit_code == 2
    assert status(run) == held
    run_path(root, "r").unlink()
    error = run("run", "status", "r", "--json")
    assert error.exit_code == 2 and "r" in error.output and str(root) not in error.output


def test_contract_is_normalized_and_rechecked(tmp_path):
    root, shipped, run = start(tmp_path)
    before = status(run)
    _write_shape(shipped, "solo", SHAPE + "description: different\n")
    assert before["contract"] == status(run)["contract"]
    changed = SHAPE.replace("read, correct", "correct, read")
    _write_shape(shipped, "solo", changed)
    assert "skill" in str(status(run)["changes"])
    issued = _brief_of(run("run", "advance", "r").output)["unit"]
    assert issued["contract"] != before["contract"]
    assert units.last_attempt(load_run_state(root, "r"), "step/edit").ticket.changes
    _write_shape(shipped, "solo", changed.replace("editor", "designer"))
    wait = status(run)
    assert "station" in str(wait["changes"]) and wait["wake"] == "restore or abandon"
    assert wait["station"] == issued["station"] and wait["skills"] == issued["skills"]
    for args in (["resolve", "--state", "done"], ["claim", "--agent", "child"]):
        result = run("run", args[0], "r", "--step", "edit", *args[1:], "--ticket", issued["ticket"])
        assert result.exit_code == 2 and "station" in result.output, result.output
    _write_shape(shipped, "solo", changed)
    assert status(run) == issued
    _write_shape(shipped, "solo", changed.replace("editor", "designer"))
    reissued = _brief_of(run("run", "advance", "r", "--redispatch").output)["unit"]
    assert reissued["contract"] != issued["contract"]
    assert reissued["station"] == "designer" and reissued["wake"] == "return or abandon"
    assert reissued["attempt"] == 2


def test_claim_does_not_make_an_old_return_current(tmp_path):
    root, _, run = start(
        tmp_path, SHAPE.replace("station: editor", "station: editor, agent: reader")
    )

    def issue():
        return _brief_of(run("run", "advance", "r").output)["unit"]

    first = issue()
    claim = ["run", "claim", "r", "--step", "edit"]
    assert (
        run(
            *claim, "--ticket", first["ticket"], "--revision", first["revision"], "--abandoned"
        ).exit_code
        == 0
    )
    second = issue()
    assert second["attempt"] == 2 and second["ticket"] != first["ticket"]
    resolve = ["run", "resolve", "r", "--step", "edit", "--state", "done", "--agent", "child"]
    for args in (resolve, [*claim, "--agent", "child"]):
        assert run(*args, "--ticket", first["ticket"]).exit_code == 2
        assert run(*args).exit_code == 2
    claiming = [*claim, "--ticket", second["ticket"], "--agent", "child"]
    assert run(*claiming, "--revision", first["revision"]).exit_code == 2
    assert run(*claiming).exit_code == 2
    assert run(*claiming, "--revision", second["revision"]).exit_code == 0
    assert run(*claiming, "--revision", second["revision"]).exit_code == 2
    held = status(run)
    assert held["revision"] != second["revision"]
    cursor = run_path(root, "r")
    original = cursor.read_bytes()
    cursor.write_bytes(original + b"# competing writer\n")
    resolve += ["--ticket", second["ticket"]]
    assert run(*resolve).exit_code == 2
    cursor.write_bytes(original)
    result = run(*resolve)
    assert result.exit_code == 0, (result.output, result.exception)
    before = snapshot(root)
    assert run(*resolve).exit_code == 0
    assert run(*resolve[:-4], "--ticket", second["ticket"]).exit_code == 2
    assert snapshot(root) == before
    history = units.attempts(load_run_state(root, "r").steps["edit"], "step/edit")
    assert [a.outcome for a in history] == ["abandoned", "done"]
    assert history[1].ticket.transitions[0].predecessor == second["revision"]


def test_only_owned_input_edits_are_accepted(tmp_path):
    import hashlib

    import yaml

    from tests.unit.test_run_adopt import _write_spec

    shape = SHAPE.replace("skill: [read, correct]", "skill: write, emits: [spec]").replace(
        "  - {id: publish",
        "  - {id: revise, kind: agent, station: editor, skill: revise,"
        " needs: [spec], emits: [spec]}\n  - {id: publish",
    )
    root, _, run = start(tmp_path, shape)
    spec = _write_spec(root)
    first = _brief_of(run("run", "advance", "r").output)["unit"]
    result = run(
        "run",
        "resolve",
        "r",
        "--step",
        "edit",
        "--state",
        "done",
        "--ticket",
        first["ticket"],
        "--emitted",
        f"spec={spec}",
    )
    assert result.exit_code == 0, result.output
    brief = _brief_of(run("run", "advance", "r").output)
    record = yaml.safe_load(brief["record"]["template"])
    path = root / brief["record"]["path"]
    assert record["ticket"] == brief["unit"]["ticket"]
    original = (root / spec).read_text()
    (root / spec).unlink()
    unavailable = status(run)
    assert any(b.startswith("unreadable or unowned spec: ") for b in unavailable["blockers"])
    assert (
        run(
            "run",
            "claim",
            "r",
            "--step",
            "revise",
            "--agent",
            "helper",
            "--ticket",
            record["ticket"],
        ).exit_code
        == 2
    )
    (root / spec).write_text(original + "correction\n")
    record["emitted"] = {"spec": str(spec)}
    args = ["run", "resolve", "r", "--step", "revise", "--record", str(path), "--no-advance"]
    path.write_text(yaml.safe_dump(record))
    assert run(*args).exit_code == 2
    record["edits"] = {
        "spec": {
            "before": brief["unit"]["inputs"]["spec"],
            "after": hashlib.sha256((root / spec).read_bytes()).hexdigest(),
        }
    }
    path.write_text(yaml.safe_dump(record))
    before = (root / spec).read_bytes()
    (root / spec).write_bytes(before + b"foreign\n")
    assert run(*args).exit_code == 2 and path.exists()
    (root / spec).write_bytes(before)
    result = run(*args)
    assert result.exit_code == 0, (result.output, result.exception)
    assert not path.exists()


def test_projection_does_not_copy_host_text_from_the_workflow(tmp_path):
    shape = SHAPE.replace(
        "unit: run",
        f"unit: run\ncoordinator: {{station: writer, reason: 'file={tmp_path}/private'}}",
    )
    _, _, run = start(tmp_path, shape)
    unit = status(run)
    assert unit["coordinator"]["station"] == "writer"
    assert str(tmp_path) not in json.dumps(unit)


def test_command_preflight_can_be_repaired_before_dispatch(tmp_path, monkeypatch):
    shape = SHAPE.replace(
        "  - {id: edit, kind: agent, station: editor, skill: [read, correct]}\n", ""
    )
    root, _, run = start(tmp_path, shape)
    monkeypatch.setenv("FR_CLI_STEP_TIMEOUT", "invalid")
    refused = run("run", "advance", "r")
    assert refused.exit_code == 2 and "FR_CLI_STEP_TIMEOUT" in refused.output
    assert not units.attempts(load_run_state(root, "r").steps["publish"], "step/publish")
    monkeypatch.delenv("FR_CLI_STEP_TIMEOUT")
    assert run("run", "advance", "r").exit_code == 0
    assert status(run)["action"] == "complete"


def test_replaced_command_must_be_approved_again(tmp_path):
    shape = SHAPE.replace(
        "  - {id: edit, kind: agent, station: editor, skill: [read, correct]}\n", ""
    )
    shape = shape.replace("run: echo ok", "gate: operator, run: echo ok")
    root, shipped, run = start(tmp_path, shape)
    assert run("run", "advance", "r").exit_code == 0
    issued = status(run)
    cleared = run(
        "run",
        "resolve",
        "r",
        "--step",
        "publish",
        "--ticket",
        issued["ticket"],
        "--state",
        "done",
        "--answered-by",
        "agent",
    )
    assert cleared.exit_code == 0, (cleared.output, cleared.exception)
    _write_shape(shipped, "solo", shape.replace("echo ok", "touch surprise"))
    assert status(run)["wake"] == "operator response"
    blocked = run("run", "advance", "r")
    assert blocked.exit_code == 0 and "blocked" in blocked.output, blocked.output
    assert status(run)["ticket"] != issued["ticket"]
    assert not (root / "surprise").exists()


def test_legacy_abandonment_does_not_authorize_a_tokenless_return(tmp_path):
    root, _, run = start(
        tmp_path,
        """workflow: solo
schema: 1
unit: run
steps:
  - {id: edit, kind: agent}
""",
    )
    assert run("run", "advance", "r").exit_code == 0
    assert run("run", "claim", "r", "--step", "edit", "--abandoned").exit_code == 0
    late = run("run", "resolve", "r", "--step", "edit", "--state", "done")
    assert late.exit_code == 2 and "no matching open ticket" in late.output
    assert load_run_state(root, "r").steps["edit"].state == "running"


def test_named_child_must_have_finished(tmp_path, monkeypatch):
    from fr.run import staffing
    from fr.run.observed import ChildDispatch

    _, _, run = start(tmp_path, SHAPE.replace("station: editor", "station: editor, agent: reader"))
    assert run("run", "advance", "r").exit_code == 0
    args = [
        "run",
        "resolve",
        "r",
        "--step",
        "edit",
        "--ticket",
        status(run)["ticket"],
        "--state",
        "done",
        "--agent",
        "child",
    ]
    observed = [ChildDispatch("child", "reader", None, None)]
    monkeypatch.setattr(staffing, "dispatches_since", lambda _: observed)
    refused = run(*args)
    assert refused.exit_code == 2 and "no observed return" in refused.output
    observed[0] = ChildDispatch("child", "reader", None, "complete")
    assert run(*args).exit_code == 0


def test_interrupted_cli_never_runs_again_and_cannot_be_claimed(tmp_path, monkeypatch):
    from fr.commands import run_cmd

    root, _, run = start(
        tmp_path,
        SHAPE.replace("  - {id: edit, kind: agent, station: editor, skill: [read, correct]}\n", ""),
    )
    attempts = []

    def interrupt(*_):
        attempts.append("invoked")
        raise KeyboardInterrupt

    monkeypatch.setattr(run_cmd, "run_step", interrupt)
    assert run("run", "advance", "r").exit_code != 0
    wait = status(run)
    assert wait["wake"] == "inspect command effect"
    assert (
        run(
            "run", "claim", "r", "--step", "publish", "--abandoned", "--ticket", wait["ticket"]
        ).exit_code
        == 2
    )
    assert run("run", "advance", "r").exit_code == 2
    assert attempts == ["invoked"]


def test_human_result_and_pr_preserve_one_chain(tmp_path, monkeypatch):
    import pytest
    from fr.placement.quiet import run_lock
    from fr.run import returns
    from fr.run.model import RunStateError, save_run_state

    from tests.unit.shipped_env import defaults_root

    root, shipped, run = start(tmp_path, SHAPE.replace("id: edit", "id: deliver"))
    monkeypatch.setenv("FR_SHIPPED_DEFAULTS_DIR", str(defaults_root(shipped)))
    issued = _brief_of(run("run", "advance", "r").output)["unit"]
    with run_lock(root):
        state = load_run_state(root, "r")
        updated = returns.with_pr(root, state, "https://example.invalid/pull/42")
        save_run_state(root, updated)
        attempt = units.last_attempt(updated, issued["key"])

        def human(predecessor):
            return returns.transition(
                root,
                updated,
                issued["key"],
                attempt,
                token=issued["ticket"],
                predecessor=predecessor,
                event="human",
                results={"tester-pre": "proof"},
            )

        with pytest.raises(RunStateError, match="predecessor"):
            human(issued["revision"])
        save_run_state(root, human(attempt.ticket.revision))
        from tests.unit.test_run_adopt import _commit_all

        _commit_all(root)
    result = run(
        "run", "resolve", "r", "--step", "deliver", "--state", "done", "--ticket", issued["ticket"]
    )
    assert result.exit_code == 0, (result.output, result.exception)
    state = load_run_state(root, "r")
    assert [t.event for t in units.last_attempt(state, issued["key"]).ticket.transitions] == [
        "evidence",
        "human",
    ]
    assert state.pr.endswith("/42")


def test_driver_cannot_stand_in_for_named_child(tmp_path):
    root, _, run = start(
        tmp_path,
        SHAPE.replace("station: editor", "station: editor, agent: reader")
        + "coordinator: {station: producer, reason: One voice}\n",
    )
    issued = _brief_of(run("run", "advance", "r").output)["unit"]
    assert issued["agent"] == "reader" and issued["skills"] == ["read", "correct"]
    args = [
        "run",
        "resolve",
        "r",
        "--step",
        "edit",
        "--ticket",
        issued["ticket"],
        "--state",
        "done",
    ]
    assert run(*args).exit_code == 2
    result = run(*args, "--agent", "child")
    assert result.exit_code == 0, (result.output, result.exception)
    handoff = status(run)["handoff"]
    assert handoff["coordinator"]["reason"] == "One voice" and handoff["next_action"] == "publish"
    assert (
        units.evidence_of(load_run_state(root, "r").steps["edit"], "step/edit")["unobserved"]
        == "dispatch"
    )


def test_skill_only_review_requires_an_independent_return(tmp_path):
    shape = SHAPE.replace("station: editor", "station: reviewer")
    _, _, run = start(tmp_path, shape)
    assert status(run)["action"] == "dispatch"
    issued = _brief_of(run("run", "advance", "r").output)["unit"]
    result = run(
        "run", "resolve", "r", "--step", "edit", "--ticket", issued["ticket"], "--state", "done"
    )
    assert result.exit_code == 2 and "review" in result.output


def test_missing_skill_holds_without_dispatch(tmp_path):
    root, _, run = start(tmp_path)
    held = run("run", "advance", "r", "--missing-skill", "correct")
    assert held.exit_code == 2 and "correct" in held.output
    assert not units.attempts(load_run_state(root, "r").steps["edit"], "step/edit")
    assert "correct" in str(status(run)["blockers"])
    assert run("run", "advance", "r").exit_code == 2
    assert run("run", "advance", "r", "--available").exit_code == 0


def test_second_reader_cannot_reauthorize_a_competing_write(tmp_path):
    import pytest
    from fr.run.model import RunStateConflictError, save_run_state

    root, _, run = start(tmp_path)
    assert run("run", "advance", "r").exit_code == 0
    original = load_run_state(root, "r")
    competing = original.model_copy(update={"base_branch": "other"})
    save_run_state(root, competing)
    load_run_state(root, "r")
    with pytest.raises(RunStateConflictError):
        save_run_state(root, original)
    assert load_run_state(root, "r").base_branch == "other"


def test_reviewer_id_from_an_earlier_child_is_refused(tmp_path):
    root, _, run = start(
        tmp_path,
        SHAPE.replace(
            "  - {id: publish",
            "  - {id: assess, kind: agent, station: reviewer, skill: critique, "
            "emits: [journal:spec], evidence: [review, reviewer, findings]}\n  - {id: publish",
        ),
    )
    issue = _brief_of(run("run", "advance", "r").output)["unit"]
    result = run(
        "run",
        "resolve",
        "r",
        "--step",
        "edit",
        "--state",
        "done",
        "--agent",
        "author",
        "--ticket",
        issue["ticket"],
    )
    assert result.exit_code == 0, result.output
    second = _brief_of(run("run", "advance", "r").output)["unit"]
    refused = run(
        "run",
        "resolve",
        "r",
        "--step",
        "assess",
        "--state",
        "done",
        "--ticket",
        second["ticket"],
        "--evidence",
        "reviewer=author",
    )
    assert refused.exit_code == 2 and "self-review" in refused.output
    assert load_run_state(root, "r").steps["assess"].state == "running"

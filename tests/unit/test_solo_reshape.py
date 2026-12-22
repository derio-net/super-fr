"""A shipped upgrade does not rebind an in-flight cursor or credit new work."""

import pytest
import yaml
from fr.run.model import Attempt, RunState, RunStateError, StepRecord, UnitRecord, parse_run_state
from fr.run.reshape import ReshapeError, reshape
from fr.run.steps import resolve_manifest_checked_schema, resolve_manifest_for_state
from fr.verification.rows import raw_shape_default
from fr.workflow.model import WorkflowError, parse_manifest

from tests.unit.shipped_env import defaults_root


def _legacy() -> RunState:
    return RunState(
        run="r",
        branch="fix/x",
        started="then",
        workflow="fr-debugging@1",
        cursor="deliver",
        steps={
            "debug": StepRecord(state="done", emitted={"debug": "history.md"}),
            "review": StepRecord(
                state="done", units={"step/review": UnitRecord(evidence={"reviewer": "child"})}
            ),
            "deliver": StepRecord(state="pending"),
        },
    )


def _upgrade(tmp_path, monkeypatch):
    old = resolve_manifest_checked_schema(tmp_path, _legacy())
    data = old.model_dump(mode="json", by_alias=True, exclude_none=True)
    data.update(schema=2, continuation="delivery")
    for step in data["steps"]:
        step["station"] = "reviewer" if step["id"] == "review" else "developer"
        # what schema 2 declares beyond the frozen graph, as the shipped shape does
        if step["id"] == "debug":
            step["emits"] = [*step["emits"], "followup"]
        else:
            step["needs"] = [*step["needs"], "followup"]
    shipped = tmp_path / "shipped"
    shipped.mkdir()
    (shipped / "fr-debugging.yaml").write_text(yaml.safe_dump(data))
    monkeypatch.setenv("FR_SHIPPED_DEFAULTS_DIR", str(defaults_root(shipped, "workflows")))
    return old, data


def test_old_run_takes_its_own_verification_and_refuses_ambiguous_override(tmp_path, monkeypatch):
    old, data = _upgrade(tmp_path, monkeypatch)
    state = _legacy()
    assert resolve_manifest_checked_schema(tmp_path, state) == old
    assert raw_shape_default(tmp_path, state) == "candidate"
    override = tmp_path / ".fr" / "workflows" / "fr-debugging.yaml"
    override.parent.mkdir(parents=True)
    override.write_text(yaml.safe_dump(data))
    with pytest.raises((RunStateError, WorkflowError), match="restore"):
        resolve_manifest_checked_schema(tmp_path, state)
    from fr.verification.exit import run_exit
    from fr.verification.spec_section import SectionError

    with pytest.raises(SectionError, match="restore"):
        run_exit(tmp_path, state)
    override.write_text("workflow: fr-debugging\nschema: 1\nunit: run\nverification: client-live\n")
    assert raw_shape_default(tmp_path, state) == "client-live"


@pytest.mark.parametrize("missing", ["spec", "plan"])
def test_reshape_requires_owned_prefix_inputs(tmp_path, missing):
    from fr.run.model import save_run_state
    from fr.workflow.resolve import recorded_workflow

    from tests.unit.test_run_adopt import _commit_all, _write_plan, _write_spec
    from tests.unit.test_run_cli import _invoke, _repo, _write_shape
    from tests.unit.test_run_reshape import _state

    root, shipped = _repo(tmp_path), tmp_path / "shipped"
    old = recorded_workflow("fr-goal@1", root)
    data = old.model_dump(mode="json", by_alias=True, exclude_none=True)
    data.update(schema=2, continuation="delivery")
    for step in data["steps"]:
        step["station"] = "engine" if step["kind"] == "cli" or step["steps"] else "developer"
        if step["steps"]:
            for key in ("agent", "tier"):
                step.pop(key, None)
            for member in step["steps"]:
                member["station"] = "developer"
    _write_shape(shipped, "fr-goal", yaml.safe_dump(data))
    spec = _write_spec(root)
    plan = _write_plan(root, phases=1)
    state = _state(old, cursor="plan-review")
    state.steps["spec-review"] = StepRecord(state="done")
    state.steps["brainstorm"] = StepRecord(state="done", emitted={"spec": spec})
    state.steps["plan"] = StepRecord(state="done", emitted={"plan": str(plan.relative_to(root))})
    path = save_run_state(root, state)
    _commit_all(root)
    original = path.read_bytes()
    target = root / spec if missing == "spec" else plan
    target.rename(target.with_name("lost"))
    for extra in ([], ["--yes"]):
        out = _invoke(root, shipped, ["run", "reshape", state.run, *extra])
        assert out.exit_code == 2 and f"missing or unowned {missing}" in out.output, out.output
        assert path.read_bytes() == original


def test_reopen_preserves_fix_and_history_without_granting_review(tmp_path, monkeypatch):
    old, data = _upgrade(tmp_path, monkeypatch)
    state = _legacy()
    new = reshape(state, parse_manifest(yaml.safe_dump(data)), source=old)
    assert new.workflow == "fr-debugging@2" and new.run == state.run
    assert new.cursor == "debug" and new.declaration_only
    assert new.steps["debug"].emitted == state.steps["debug"].emitted
    assert new.steps["review"] == StepRecord(state="pending")
    assert new.reshape_history[-1].steps == state.steps
    assert new.steps["deliver"].state == "pending"


def test_a_delivered_fix_reopens_with_its_history_and_no_proof(tmp_path, monkeypatch):
    """gh#2174: a head that moved after deliver needs a new review, of the same run."""
    _, data = _upgrade(tmp_path, monkeypatch)
    target = parse_manifest(yaml.safe_dump(data))
    state = _legacy().model_copy(update={"workflow": "fr-debugging@2"})
    state.steps["deliver"] = StepRecord(state="done", emitted={"pr": "https://x/pull/1"})
    new = reshape(state, target, source=target, reopen_debug=True)
    assert new.cursor == "debug" and new.declaration_only and new.run == state.run
    assert new.steps["debug"] == StepRecord(state="pending", emitted={"debug": "history.md"})
    assert new.steps["review"] == new.steps["deliver"] == StepRecord(state="pending")
    assert new.reshape_history[-1].steps == state.steps


def test_a_merged_fix_is_never_reopened(tmp_path, monkeypatch):
    from fr.run.reshape import reshape_current
    from fr.settings import SettingsError

    _upgrade(tmp_path, monkeypatch)
    monkeypatch.setattr("fr.run.reshape.require_owned", lambda *a: None)
    state = _legacy().model_copy(update={"workflow": "fr-debugging@2"})
    state.steps["deliver"] = StepRecord(state="done", emitted={"pr": "https://x/pull/1"})
    monkeypatch.setattr("fr.artifacts.paths.outside_repo", lambda root: "quiet")
    merged: object = object()
    monkeypatch.setattr("fr.placement.ledger.own_merged", lambda root: merged)
    with pytest.raises(ReshapeError, match="merged"):
        reshape_current(tmp_path, state, reopen_debug=True)

    def unread(root):
        raise SettingsError("the forge could not be read")

    monkeypatch.setattr("fr.placement.ledger.own_merged", unread)
    with pytest.raises(ReshapeError, match="cannot tell"):
        reshape_current(tmp_path, state, reopen_debug=True)
    monkeypatch.setattr("fr.placement.ledger.own_merged", lambda root: None)
    assert reshape_current(tmp_path, state, reopen_debug=True).cursor == "debug"

    from types import SimpleNamespace

    from fr.ghclient import UnsupportedForgeOperation

    monkeypatch.setattr("fr.artifacts.paths.outside_repo", lambda root: None)  # `repo`: d-r3

    def unsupported(branch):  # GitLab and Gitea list no PRs by head (d-r9)
        raise UnsupportedForgeOperation("list_prs_by_head", "glab")

    glab = SimpleNamespace(merged_prs=unsupported)
    forge = SimpleNamespace(merged_prs=lambda branch: ["one"] if branch == "fix/x" else [])
    for answer, why in (
        ((forge, ""), "has merged"),
        ((None, "unreadable"), "cannot tell"),
        ((glab, ""), "cannot tell"),
    ):
        monkeypatch.setattr("fr.placement.merged.forge_for", lambda root, a=answer: a)
        with pytest.raises(ReshapeError, match=why):
            reshape_current(tmp_path, state, reopen_debug=True)


def test_declaration_retry_keeps_original_journal(tmp_path, monkeypatch):
    from fr.run.steps import complete_step

    old, data = _upgrade(tmp_path, monkeypatch)
    target = parse_manifest(yaml.safe_dump(data))
    state = reshape(_legacy(), target, source=old)
    failed = complete_step(state, target, "debug", "failed")
    assert failed.steps["debug"].emitted == {"debug": "history.md"}
    done = complete_step(failed, target, "debug", "done")
    assert done.cursor == "review" and done.steps["debug"].emitted == {"debug": "history.md"}
    with pytest.raises(RunStateError, match="original debug journal"):
        complete_step(failed, target, "debug", "done", emitted={"debug": "other.md"})


@pytest.mark.parametrize("base", ["HEAD", "refs/heads/main", "../bad"])
def test_invalid_legacy_target_never_acquires_a_new_stamp(tmp_path, base):
    from fr.artifacts.run_cursor import UnreadableRunCursorError
    from fr.artifacts.run_solo import check_source

    state = _legacy().model_copy(update={"schema_version": 13, "base_branch": base})
    path = tmp_path / "run.yaml"
    original = state.model_dump_json(exclude_none=True)
    path.write_text(original)
    with pytest.raises(UnreadableRunCursorError, match="invalid merge target"):
        check_source(path)
    assert path.read_text() == original


def test_old_fix_must_transition_before_delivery_but_stays_readable(tmp_path, monkeypatch):
    old, _ = _upgrade(tmp_path, monkeypatch)
    state = _legacy()
    with pytest.raises(RunStateError, match="reshape"):
        resolve_manifest_for_state(tmp_path, state)
    assert resolve_manifest_checked_schema(tmp_path, state) == old
    state.steps["deliver"] = StepRecord(state="done")
    assert resolve_manifest_for_state(tmp_path, state) == old


def test_a_debug_transition_cannot_add_work_inside_the_reopening(tmp_path, monkeypatch):
    old, data = _upgrade(tmp_path, monkeypatch)
    data["steps"].append({"kind": "cli", "id": "late", "station": "engine", "run": "echo late"})
    with pytest.raises(ReshapeError, match="debug"):
        reshape(_legacy(), parse_manifest(yaml.safe_dump(data)), source=old)


@pytest.mark.parametrize("drift", ["needs", "gate", "open", "future", "order"])
def test_unsafe_transitions_do_not_transfer_proof(tmp_path, monkeypatch, drift):
    old, data = _upgrade(tmp_path, monkeypatch)
    state = _legacy()
    if drift == "needs":
        data["steps"][1]["needs"] = []
    elif drift == "gate":
        data["steps"][0]["gate"] = "operator"
    elif drift == "open":
        state.steps["deliver"] = StepRecord(
            state="running",
            units={"step/deliver": UnitRecord(attempts=(Attempt(dispatched="now"),))},
        )
    elif drift == "order":
        data["steps"].reverse()
    else:
        with pytest.raises(RunStateError):
            parse_run_state(state.model_copy(update={"schema_version": 9999}).model_dump_json())
        return
    with pytest.raises(ReshapeError):
        reshape(state, parse_manifest(yaml.safe_dump(data)), source=old)

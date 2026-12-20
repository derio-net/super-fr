"""A shipped upgrade does not rebind an in-flight cursor or credit new work."""

from pathlib import Path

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
        run="r", branch="fix/x", started="then", workflow="fr-debugging@1", cursor="deliver",
        steps={
            "debug": StepRecord(state="done", emitted={"debug": "history.md"}),
            "review": StepRecord(state="done", units={"step/review": UnitRecord(evidence={"reviewer": "child"})}),
            "deliver": StepRecord(state="pending"),
        },
    )


def _upgrade(tmp_path, monkeypatch):
    old = resolve_manifest_checked_schema(tmp_path, _legacy())
    data = old.model_dump(mode="json", by_alias=True, exclude_none=True)
    data.update(schema=2, continuation="delivery")
    for step in data["steps"]:
        step["station"] = "reviewer" if step["id"] == "review" else "developer"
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
    override.write_text("workflow: fr-debugging\nschema: 1\nunit: run\nverification: client-live\n")
    assert raw_shape_default(tmp_path, state) == "client-live"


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
        state.steps["deliver"] = StepRecord(state="running", units={
            "step/deliver": UnitRecord(attempts=(Attempt(dispatched="now"),))
        })
    elif drift == "order":
        data["steps"].reverse()
    else:
        with pytest.raises(RunStateError):
            parse_run_state(state.model_copy(update={"schema_version": 9999}).model_dump_json())
        return
    with pytest.raises(ReshapeError):
        reshape(state, parse_manifest(yaml.safe_dump(data)), source=old)

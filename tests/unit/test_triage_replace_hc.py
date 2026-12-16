"""`fr triage batch replace` on a herdr-core batch (spec 2026-12-herdr-core-runner R9-R11).

The runner is faked as in `test_triage_batch_replace.py`; `test_hc_replacement.py` covers
fr_herdr's side."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from fr.triage.batch import effective_handle, last_dispatch, save_batches
from fr.triage.model import DispatchEvent, ReplacementEvent, load_judgements
from fr_dispatch.protocols import ReplacementResult

from tests.unit.test_triage_batch_replace import env as replacement_env
from tests.unit.test_triage_batch_replace import invoke


def _redispatch(target, runner: str) -> None:
    path = target / "judgements.yaml"
    j = load_judgements(path)
    b = j.batches[0]
    event = DispatchEvent(
        kind="dispatch",
        at=datetime(2026, 9, 26, tzinfo=UTC),
        runner=runner,
        handle="t9" if runner == "herdr-core" else "p1",
        branch="feat/original",
        reserved_version="6.0.0",
    )
    save_batches(path, [b.model_copy(update={"events": [event]})], read=j.batches)


@pytest.fixture
def env(tmp_path, monkeypatch):
    return replacement_env.__wrapped__(tmp_path, monkeypatch)


@pytest.fixture
def core(env, monkeypatch):
    """A batch dispatched to herdr-core; the runner loaded is recorded."""
    from fr.commands import triage_batch_cmd as cmd

    _redispatch(env[0], "herdr-core")
    loaded: list[str] = []
    runner = env[2]
    monkeypatch.setattr(cmd, "load_runner", lambda name: (loaded.append(name), runner)[1])
    return (*env, loaded)


def test_a_herdr_core_batch_is_replaced_by_its_own_runner(core):
    result = invoke(core, "--model", "sonnet", "--reason", "cost", "--discard-drafts", "--yes")
    assert result.exit_code == 0, result.output
    assert core[4] == ["herdr-core"]
    request = core[2].request
    assert (request.pane, request.model, request.discard_draft) == ("t9", "sonnet", True)
    batch = load_judgements(core[0] / "judgements.yaml").batches[0]
    assert batch.launch.runner == "herdr-core"  # the runner in place stays the batch's
    events = [e for e in batch.events if isinstance(e, ReplacementEvent)]
    assert {e.new.runner for e in events} == {"herdr-core"}


@pytest.mark.parametrize("to", ["herdr", "herdr-core"])
def test_an_in_place_runner_change_is_refused(env, core, to):
    if to == "herdr-core":
        _redispatch(env[0], "herdr")  # else core's batch is on herdr-core
    result = invoke(core, "--model", "sonnet", "--to", to, "--reason", "move", "--yes")
    assert result.exit_code == 2, result.output
    assert "--recover" in result.output
    assert "execute" not in core[3].calls


def test_recover_claude_is_admitted_for_herdr_core(core):
    result = invoke(core, "--recover", "--harness", "claude", "--model", "sonnet", "--reason", "x")
    assert result.exit_code == 0, result.output
    assert core[2].request.recover and core[2].request.harness == "claude"


def test_classic_recover_claude_is_still_refused(env):
    result = invoke(env, "--recover", "--harness", "claude", "--model", "sonnet", "--reason", "x")
    assert result.exit_code == 2, result.output
    assert "claude" in result.output and "herdr-core" in result.output
    assert env[3].calls == []


def test_recover_to_herdr_core_from_herdr_reaches_the_hc_runner(env, monkeypatch):
    from fr.commands import triage_batch_cmd as cmd

    loaded: list[str] = []
    runner = env[2]
    monkeypatch.setattr(cmd, "load_runner", lambda name: (loaded.append(name), runner)[1])
    result = invoke(
        env,
        "--recover",
        "--to",
        "herdr-core",
        "--source-gone",
        "--harness",
        "claude",
        "--model",
        "sonnet",
        "--reason",
        "server gone",
    )
    assert result.exit_code == 0, result.output
    assert loaded == ["herdr-core"]
    request = env[2].request
    assert (request.from_runner, request.source_gone, request.pane) == ("herdr", True, "p1")


def test_cross_host_success_moves_the_batch_onto_herdr_core(env, monkeypatch):
    from fr.commands import triage_batch_cmd as cmd

    runner = env[2]
    monkeypatch.setattr(cmd, "load_runner", lambda name: runner)
    env[3].result = ReplacementResult(True, "uptake-confirmed", "target", pane="t7", session="s-1")
    result = invoke(
        env,
        "--recover",
        "--to",
        "herdr-core",
        "--harness",
        "claude",
        "--model",
        "sonnet",
        "--reason",
        "server gone",
        "--yes",
    )
    assert result.exit_code == 0, result.output
    batch = load_judgements(env[0] / "judgements.yaml").batches[0]
    *_, moved, redispatch = batch.events
    assert isinstance(moved, ReplacementEvent) and moved.result == "success"
    assert (moved.old.runner, moved.new.runner) == ("herdr", "herdr-core")
    assert isinstance(redispatch, DispatchEvent)
    assert (redispatch.runner, redispatch.handle) == ("herdr-core", "t7")
    assert (redispatch.branch, redispatch.reserved_version) == ("feat/original", "6.0.0")
    assert last_dispatch(batch) == redispatch and effective_handle(batch) == "t7"
    assert batch.launch.runner == "herdr-core"
    # a later in-place replacement uses herdr-core
    loaded: list[str] = []
    monkeypatch.setattr(cmd, "load_runner", lambda name: (loaded.append(name), runner)[1])
    env[3].result = ReplacementResult(True, "uptake-confirmed", "target")
    again = invoke(env, "--model", "opus", "--reason", "again", "--discard-drafts", "--yes")
    assert again.exit_code == 0, again.output
    assert loaded == ["herdr-core"] and env[2].request.pane == "t7"


def test_source_gone_needs_recover_to_herdr_core(env):
    result = invoke(env, "--model", "sonnet", "--source-gone", "--reason", "x")
    assert result.exit_code == 2, result.output
    assert "--source-gone" in result.output


def test_a_repair_may_finish_a_move_and_nothing_else_moves_a_batch():
    from fr.triage.replace_runner import runners_for

    assert runners_for("herdr", "herdr-core", False, True) == ("herdr", "herdr-core")
    assert runners_for("herdr-core", None, False) == ("herdr-core", "herdr-core")
    for args in (("herdr-core", "herdr", True), ("fake", None, False)):
        with pytest.raises(ValueError):
            runners_for(*args)

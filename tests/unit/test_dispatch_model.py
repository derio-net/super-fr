"""`fr run dispatch-model` — the model a dispatched subagent should run on (spec
2026-12-15-omp-harness R12, §E).

omp drops the `model` of an agent a Claude plugin ships, so the extension's
`before_subagent_spawn` asks fr which model the run bound for the agent it is about
to spawn: `Attempt.bound` of the run's ONE open attempt whose `agent_type`, minus a
tier suffix, is the agent. Zero or several open attempts answer nothing (null).
"""

from __future__ import annotations

import json
from pathlib import Path

from fr.run.dispatch_model import dispatch_model
from fr.run.model import RunState, current_run_schema_version, dump_run_state, run_path

from tests.unit.test_run_cli import _invoke, _repo

_NOW = "2026-12-15T10:00:00+00:00"


def _attempt(agent_type: str | None, bound: str | None, *, closed: bool = False) -> dict:
    attempt: dict = {
        "dispatched": _NOW,
        "agent_type": agent_type,
        "tier": "hard",
        "bound": bound,
    }
    if closed:
        attempt |= {"returned": _NOW, "outcome": "done"}
    return attempt


def _state(*units: list[dict], branch: str = "b", run: str = "r1") -> RunState:
    """One step `implement` holding one unit per `attempts` list."""
    return RunState.model_validate(
        {
            "schema_version": current_run_schema_version(),
            "run": run,
            "workflow": "fr-goal@1",
            "branch": branch,
            "started": _NOW,
            "cursor": "implement",
            "steps": {
                "implement": {
                    "state": "running",
                    "units": {
                        f"phase/{n}": {"state": "running", "attempts": attempts}
                        for n, attempts in enumerate(units, start=1)
                    },
                }
            },
        }
    )


def test_one_open_tiered_attempt_names_its_bound_model() -> None:
    state = _state([_attempt("fr-phase-executor-hard", "anthropic/x")])

    assert dispatch_model([state], "fr-phase-executor") == "anthropic/x"


def test_an_untiered_agent_type_matches_too() -> None:
    state = _state([_attempt("fr-phase-executor", "anthropic/y")])

    assert dispatch_model([state], "fr-phase-executor") == "anthropic/y"


def test_a_plugin_qualified_agent_type_matches() -> None:
    state = _state([_attempt("super-fr:fr-spec-reviewer-standard", "anthropic/z")])

    assert dispatch_model([state], "fr-spec-reviewer") == "anthropic/z"


def test_no_open_attempt_answers_nothing() -> None:
    assert dispatch_model([_state([])], "fr-phase-executor") is None
    assert dispatch_model([], "fr-phase-executor") is None


def test_two_open_attempts_answer_nothing() -> None:
    state = _state(
        [_attempt("fr-phase-executor-hard", "anthropic/x")],
        [_attempt("fr-phase-executor-standard", "anthropic/w")],
    )

    assert dispatch_model([state], "fr-phase-executor") is None


def test_two_open_attempts_in_two_runs_answer_nothing() -> None:
    first = _state([_attempt("fr-phase-executor-hard", "anthropic/x")], run="r1")
    second = _state([_attempt("fr-phase-executor-hard", "anthropic/x")], run="r2")

    assert dispatch_model([first, second], "fr-phase-executor") is None


def test_a_closed_attempt_never_matches() -> None:
    state = _state([_attempt("fr-phase-executor-hard", "anthropic/x", closed=True)])

    assert dispatch_model([state], "fr-phase-executor") is None


def test_another_agents_open_attempt_never_matches() -> None:
    state = _state([_attempt("fr-spec-reviewer-hard", "anthropic/x")])

    assert dispatch_model([state], "fr-phase-executor") is None


def test_an_attempt_with_no_bound_model_answers_nothing() -> None:
    state = _state([_attempt("fr-phase-executor-hard", None)])

    assert dispatch_model([state], "fr-phase-executor") is None


def test_an_orchestrator_run_attempt_with_no_agent_type_never_matches() -> None:
    state = _state([_attempt(None, "anthropic/x")])

    assert dispatch_model([state], "fr-phase-executor") is None


# --- the command -------------------------------------------------------------


def _write(repo: Path, state: RunState) -> None:
    path = run_path(repo, state.run)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(dump_run_state(state))


def test_the_command_prints_the_bound_model_as_json(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    _write(repo, _state([_attempt("fr-phase-executor-hard", "anthropic/x")]))

    result = _invoke(
        repo, tmp_path, ["run", "dispatch-model", "--agent", "fr-phase-executor", "--json"]
    )

    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout) == {"model": "anthropic/x"}


def test_the_command_prints_null_with_no_run_on_the_branch(tmp_path: Path) -> None:
    repo = _repo(tmp_path)

    result = _invoke(
        repo, tmp_path, ["run", "dispatch-model", "--agent", "fr-phase-executor", "--json"]
    )

    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout) == {"model": None}


def test_the_command_ignores_a_run_on_another_branch(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    _write(repo, _state([_attempt("fr-phase-executor-hard", "anthropic/x")], branch="other"))

    result = _invoke(
        repo, tmp_path, ["run", "dispatch-model", "--agent", "fr-phase-executor", "--json"]
    )

    assert json.loads(result.stdout) == {"model": None}

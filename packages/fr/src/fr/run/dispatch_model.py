"""The model a dispatched subagent should run on (spec 2026-12-15-omp-harness R12, §E).

omp drops the `model` of an agent a Claude plugin ships, so fr-goal's tier binding
reaches a `task` subagent only through the extension's `before_subagent_spawn`, which may
return `{model}`. The extension asks `fr run dispatch-model --agent <name> --json`; the
answer is `Attempt.bound` of the ONE open attempt whose `agent_type`, minus a plugin
qualifier and a `-mechanical|-standard|-hard` tier suffix, is `<name>` — and nothing
(`None`) when there is none or more than one. fr does not guess between two holders.

Pure: the cursors in, a model or `None` out. The command lives in `run_cmd.py`.
"""

from __future__ import annotations

from collections.abc import Iterable

from fr.run.liveness import open_attempts
from fr.run.model import RunState
from fr.run.observed import agent_name


def dispatch_model(states: Iterable[RunState], agent: str) -> str | None:
    """`Attempt.bound` of the one open attempt across `states` dispatched to `agent`,
    else `None` (no such attempt, several, or one with no bound model)."""
    wanted = agent_name(agent)
    holders = [
        attempt
        for state in states
        for _step, _key, attempt in open_attempts(state)
        if attempt.agent_type is not None and agent_name(attempt.agent_type) == wanted
    ]
    if len(holders) != 1:
        return None
    return holders[0].bound or None

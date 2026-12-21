"""Solo means one driver, not one context for both author and reviewer."""

from __future__ import annotations

import os
from collections.abc import Mapping

from fr.run import units
from fr.run.evidence.review import dispatches_since, same_agent
from fr.run.historical import HISTORICAL_REVIEWER
from fr.run.model import RunState, RunStateError, workflow_schema
from fr.run.telemetry import run_session
from fr.run.unobserved import note_unobserved
from fr.workflow.model import Step


def independent(state: RunState, key: str, agent: str) -> None:
    """Exclude the driver, former reviewers and implementers, including before reshape."""
    if agent == HISTORICAL_REVIEWER or agent == run_session(os.environ):
        raise RunStateError(f"{key}: a fresh independent reviewer dispatch is required")

    def unused(evidence: Mapping[str, str]) -> None:
        reviewers = evidence.get("reviewer", "")
        if any(agent == part.rsplit("=", 1)[-1].strip() for part in reviewers.split(",")):
            raise RunStateError(f"{key}: reviewer dispatch already used")

    current = units.open_attempt(state.steps[state.cursor], key)
    for records in (state.steps, *(history.steps for history in state.reshape_history or ())):
        for record in records.values():
            for previous in units.unit_keys(record):
                unused(units.evidence_of(record, previous))
                for attempt in units.attempts(record, previous):
                    if attempt.ticket and attempt.ticket.prior_evidence:
                        unused(attempt.ticket.prior_evidence)
                    if agent == attempt.session or (
                        attempt is not current and agent == attempt.agent
                    ):
                        raise RunStateError(f"{key}: self-review or reused dispatch")


def validate(
    state: RunState, step: Step, key: str, offered: Mapping[str, str], holder: str | None
) -> str | None:
    """Check identity before the normal evidence gates; return an observation gap, if any."""
    if workflow_schema(state) != 2:
        return None
    attempt = units.open_attempt(state.steps[state.cursor], key)
    if not attempt:
        raise RunStateError(f"{key}: no issued attempt")
    child = holder or attempt.agent
    if step.role == "reviewer" or "reviewer" in step.evidence:
        if not {"review", "reviewer", "findings"}.issubset(step.evidence):
            raise RunStateError(
                f"{key}: independent review requires review, reviewer and findings evidence"
            )
        reviewer = offered.get("reviewer")
        if reviewer and "lenses" not in step.evidence:
            if child and reviewer != child:
                raise RunStateError(f"{key}: reviewer does not match the claimed child")
            independent(state, key, reviewer)
        return None  # The journal/return gates (one per lens for a lens review) check the dispatch.
    if not step.agent:
        return None
    if not child or child in (attempt.session, run_session(os.environ)):
        raise RunStateError(
            f"{key}: dispatch {step.agent} in this workspace and claim its child id"
        )
    independent(state, key, child)
    observed = dispatches_since(attempt.dispatched)
    if observed is None:
        note_unobserved("dispatch")
        return f"{key}: named dispatch unobservable; child identity recorded as claimed only"
    matches = [d for d in observed if d.agent_id == child and same_agent(d.agent_type, step.agent)]
    if len(matches) != 1:
        raise RunStateError(f"{key}: no matching {step.agent} dispatch for {child}")
    if not matches[0].returned:
        raise RunStateError(f"{key}: no observed return from {child}; wait for completion")
    return None

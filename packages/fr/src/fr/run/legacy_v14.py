"""Frozen last run cursor before fix checks (run version 14). No live vocabulary.

The 14 -> 15 hop (`fr.artifacts.run_fix_check`) reads a cursor with this before it moves the
stamp: a held ticket's transitions are one of the five events version 14 knew.
"""

from typing import Any, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class TransitionV14(_Frozen):
    predecessor: str
    event: Literal["claim", "evidence", "human", "plan-table", "journal"]
    results: dict[str, str]


class TicketV14(_Frozen):
    id: str
    number: int
    contract: str
    space: str
    repo: str
    feature: str
    station: str
    terms: dict[str, Any]
    references: dict[str, str]
    prior_evidence: dict[str, str] | None = None
    effect: Literal["agent", "gate", "command"]
    inputs: dict[str, str]
    product_head: str
    code_tree: str
    changes: tuple[str, ...]
    predecessor: str
    revision: str
    transitions: tuple[TransitionV14, ...] = ()
    receipt: str | None = None
    results: dict[str, str] | None = None
    refusal: Literal["blocked", "failed"] | None = None
    reason: str | None = None
    reported: dict[str, str] | None = None


class AttemptV14(_Frozen):
    dispatched: str
    ticket: TicketV14 | None = None
    agent: str | None = None
    agent_type: str | None = None
    harness: Literal["claude-code", "opencode", "hermes", "omp", "codex", "copilot-cli"] | None = (
        None
    )
    model: str | None = None
    tier: str | None = None
    bound: str | None = None
    session: str | None = None
    returned: str | None = None
    outcome: Literal["done", "failed", "abandoned"] | None = None
    synthesized: Literal[True] | None = None

    @model_validator(mode="after")
    def _claims(self) -> Self:
        if (self.returned is None) != (self.outcome is None):
            raise ValueError("a return needs its outcome")
        if self.synthesized and self.model_dump(exclude_none=True).keys() - {
            "dispatched",
            "synthesized",
        }:
            raise ValueError("a synthesized attempt has no identity or outcome")
        return self


class UnitV14(_Frozen):
    state: Literal["pending", "running", "done", "failed", "manual"] | None = None
    attempts: tuple[AttemptV14, ...] = ()
    evidence: dict[str, str] | None = None


class StepV14(_Frozen):
    state: Literal["pending", "running", "done", "failed", "blocked"]
    at: str | None = None
    gate: Literal["cleared"] | None = None
    answered_by: Literal["operator", "agent"] | None = None
    emitted: dict[str, str] | None = None
    exit: int | None = None
    stdout: str | None = None
    members: list[str] | None = None
    units: dict[str, UnitV14] | None = None


class StopAfterV14(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)
    step: str
    phase: int | None = None
    member: str | None = None


class CoordinatorV14(_Frozen):
    station: str = Field(pattern=r"^[a-z][a-z0-9-]{0,62}$")
    reason: str = Field(pattern=r"\S")


class HandoffV14(_Frozen):
    result: str
    coordinator: CoordinatorV14 | None = None
    artifacts: tuple[str, ...]
    open_decisions: tuple[str, ...]
    next_action: str


class ShapeHistoryV14(_Frozen):
    workflow: str
    cursor: str
    steps: dict[str, StepV14]


class RunStateV14(_Frozen):
    schema_version: int = 1
    run: str
    workflow: str
    branch: str
    started: str
    cursor: str
    steps: dict[str, StepV14]
    reshape_history: tuple[ShapeHistoryV14, ...] | None = None
    execution: dict[str, str] | None = None
    missing_capability: str | None = None
    stop_after: StopAfterV14 | None = None
    paused: Literal[True] | None = None
    handoff: HandoffV14 | None = None
    declaration_only: Literal[True] | None = None
    driver: Literal["standalone"] | None = None
    fr_version: str | None = None
    issue: int | None = None
    pr: str | None = None
    base_branch: str | None = None

    @field_validator("base_branch")
    @classmethod
    def _safe_base_branch(cls, value: str | None) -> str | None:
        from fr.artifacts.paths import unsafe_branch

        if value is not None:
            why = unsafe_branch(value)
            if why is not None or value == "HEAD" or value.startswith("refs/"):
                raise ValueError(f"invalid merge target {value!r}: {why or 'use a branch name'}")
        return value

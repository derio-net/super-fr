"""Frozen last pre-solo run cursor. No live attempt or harness vocabulary."""

from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, field_validator, model_validator


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class AttemptV13(_Frozen):
    dispatched: str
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


class UnitV13(_Frozen):
    state: Literal["pending", "running", "done", "failed", "manual"] | None = None
    attempts: tuple[AttemptV13, ...] = ()
    evidence: dict[str, str] | None = None


class StepV13(_Frozen):
    state: Literal["pending", "running", "done", "failed", "blocked"]
    at: str | None = None
    gate: Literal["cleared"] | None = None
    answered_by: Literal["operator", "agent"] | None = None
    emitted: dict[str, str] | None = None
    exit: int | None = None
    stdout: str | None = None
    members: list[str] | None = None
    units: dict[str, UnitV13] | None = None


class RunStateV13(_Frozen):
    schema_version: int = 1
    run: str
    workflow: str
    branch: str
    started: str
    cursor: str
    steps: dict[str, StepV13]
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

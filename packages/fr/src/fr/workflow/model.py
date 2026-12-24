"""Workflow shape manifest schema + parser — spec §4.A, Phase 6.

A shape is a YAML manifest declaring the decomposition **unit**
(`run`/`phase`/`spec`, §4.E), the runner **capabilities** it `requires`
(§4.F — validated against the closed set in `fr.workflow.check`, NOT here;
see that module's docstring for why), and an ordered list of **steps**.

Mirrors `fr/types.py` conventions: pydantic `BaseModel`, `frozen=True`,
`extra="forbid"` — a closed-world schema where an unrecognised key is a bug
report, not silently dropped data.

`parse_manifest` is the single entry point every caller (resolution, `fr
workflow check`, later phases' `fr run`) goes through, and it raises exactly
one exception type — `WorkflowError` — for every kind of structural failure
(malformed YAML, non-mapping top level, an unsupported `schema:`, an unknown
top-level or step key, a wrong-typed field). Callers never need to catch
`yaml.YAMLError` or pydantic's `ValidationError` directly.
"""

from __future__ import annotations

from typing import Annotated, Literal, Self

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

from fr.yamlio import load_foreign

SUPPORTED_SCHEMAS = (1, 2)
SPEC_REVIEWS = ("spec-review", "spec-plan-review")
"""The shipped shapes' independent spec reviews: `spec-review` on fr-goal and
`spec-plan-review` (spec and plan together) on fr-goal-light."""
DOCUMENT_REVIEWS = frozenset({*SPEC_REVIEWS, "plan-review"})
"""The reviews a document is entered at (`--stop-after`): the spec reviews and the
mechanical plan check."""
Station = Annotated[str, Field(pattern=r"^[a-z][a-z0-9-]{0,62}$")]
_LEGACY_ROLES = {
    "brainstorm": "product-owner",
    "plan": "architect",
    "debug": "developer",
    "implement-phase": "developer",
    "implement": "developer",
    "deliver": "developer",
    "spec-review": "reviewer",
    "spec-plan-review": "reviewer",
    "review": "reviewer",
    "review-phase": "reviewer",
    "lens-review": "reviewer",
}


class Coordinator(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    station: Station
    reason: str = Field(pattern=r"\S")

    @field_validator("station")
    @classmethod
    def _human_role(cls, station: str) -> str:
        if station == "engine":
            raise ValueError("the engine cannot be a coordinator")
        return station


class WorkflowError(Exception):
    """Raised for any structurally invalid workflow manifest."""


class Step(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str
    kind: Literal["cli", "agent"]
    station: Station | None = None

    @property
    def role(self) -> str:
        """A missing station is a legacy default, never dispatch evidence."""
        if self.station is not None:
            return self.station
        if self.kind == "cli" or self.steps:
            return "engine"
        return _LEGACY_ROLES.get(self.id, "generalist")

    def staffing_brief(self) -> dict[str, str | bool]:
        return {"station": self.role, "station_defaulted": self.station is None, "staffing": "solo"}

    @property
    def iterates(self) -> bool:
        """Only schema 2 dispatches a flat loop per phase; schema 1 merely tracks items."""
        return bool(self.steps) or (self.station is not None and self.for_each == "phase")

    run: str | None = None
    # One skill, or several IN ORDER — the dispatched agent loads each. A plain
    # string stays a plain string (in the model and in the brief), so every
    # manifest and every brief consumer written before the list form is
    # untouched. The list exists because some work is two disciplines, not one:
    # a review is REQUESTED and then RECEIVED, and a step that could only name
    # the first left the second to the implementing agent's discretion. It is a
    # field, not a second member step, for `evidence`'s reason below: drift
    # compares member ids. Read it through `skills`.
    skill: str | tuple[str, ...] | None = None
    agent: str | None = None
    needs: tuple[str, ...] = ()
    emits: tuple[str, ...] = ()
    gate: Literal["operator"] | None = None
    tier: str | None = None
    # Obligations this step must EVIDENCE before it can be resolved `done`
    # (spec 2026-09-20-unit-record-unification §4.E). Each name is verified by
    # `fr run resolve --evidence <name>=<journal-entry-id>`, and the verified
    # id is stored on the unit. `review` is the one name fr knows how to
    # verify — against the plan journal, by gh#517's own rule — so a step
    # declaring anything else is refused at resolve time rather than recorded
    # unverified.
    #
    # **Opt-in, per step, empty by default**, which is the whole compatibility
    # story: a shape declaring none resolves EXACTLY as it did before this
    # field existed, so repo-authored workflows are untouched until they ask.
    # It is also a FIELD, not a step: drift (`run_cmd._check_step_drift`)
    # compares step and member IDS, so adding this to a shipped shape cannot
    # strand a cursor already in flight the way adding a step does.
    evidence: tuple[str, ...] = ()

    @field_validator("skill")
    @classmethod
    def _a_skill_names_something(
        cls, value: str | tuple[str, ...] | None
    ) -> str | tuple[str, ...] | None:
        if value is None:
            return None
        names = (value,) if isinstance(value, str) else value
        if not names or any(not name.strip() for name in names):
            raise ValueError("`skill` must name at least one skill, and none may be blank")
        if len(set(names)) != len(names):
            raise ValueError(f"`skill` names the same skill twice: {list(names)}")
        return value

    @property
    def skills(self) -> tuple[str, ...]:
        """`skill`, whichever form it was written in, as an ordered tuple."""
        if self.skill is None:
            return ()
        return (self.skill,) if isinstance(self.skill, str) else self.skill

    # Legal for `unit: run` (spec example: `implement`'s `for_each: phase`);
    # an error for `unit: phase` (items are already per-phase) — that
    # unit-dependent conflict is a SEMANTIC check, enforced by
    # `fr.workflow.check.check_workflow`, not here (a Step alone doesn't
    # know its manifest's `unit`).
    for_each: Literal["phase"] | None = None
    # Ordered member steps inside a `for_each: phase` scope (the per-phase
    # implement+review loop). Empty on every pre-nesting manifest, so the flat
    # shape is the degenerate case. Depth and placement rules (members only
    # under `for_each`, no member `for_each`/`steps` of its own) are SEMANTIC
    # checks in `fr.workflow.check.check_workflow`, not here.
    steps: tuple[Step, ...] = ()


class WorkflowManifest(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    workflow: str
    # Wire key is `schema:` (spec §4.A). Named `schema_version` on the
    # Python side — `BaseModel.schema` is a deprecated pydantic v1 method
    # name and shadowing it emits a warning, the same reason `types.py`'s
    # `PlanMeta` uses `schema_version` for `NN.yaml`'s `schema_version:` key.
    schema_version: Literal[1, 2] = Field(alias="schema")
    staffing: Literal["solo"] = "solo"
    coordinator: Coordinator | None = None
    continuation: Literal["delivery"] | None = None
    description: str = ""
    unit: Literal["run", "phase", "spec"]
    requires: tuple[str, ...] = ()
    # The shape's default verification strategy (spec 2026-10-06 R5); resolved
    # by `check_workflow`, not here — the name's meaning lives in
    # `fr.verification.resolve`.
    verification: str | None = None
    steps: tuple[Step, ...] = ()

    @model_validator(mode="after")
    def _execution(self) -> Self:
        if self.schema_version == 1 and self.model_fields_set & {
            "staffing",
            "coordinator",
            "continuation",
        }:
            raise ValueError("staffing, coordinator and continuation require schema 2")
        for group in self.steps:
            for step in (group, *group.steps):
                if self.schema_version == 1:
                    if "station" in step.model_fields_set:
                        raise ValueError("station requires schema 2")
                    if "spec:edit" in step.emits:
                        raise ValueError("spec:edit requires schema 2")
                    continue
                problem = _execution_problem(step, member=step is not group)
                if problem:
                    raise ValueError(f"step {step.id!r}: {problem}")
                if "pr" in step.emits and self.continuation != "delivery":
                    raise ValueError("emitting a PR requires continuation: delivery")
        return self


def _execution_problem(step: Step, *, member: bool) -> str | None:
    """Check at the parse boundary, including every reload before execution."""
    if not step.id.strip() or step.station is None:
        return "a nonblank id and station are required"
    if "spec:edit" in step.emits:
        if "spec" not in step.needs or "spec" in step.emits:
            return "spec:edit requires a spec input and cannot also emit a replacement spec"
        if "journal:spec" not in step.emits or not {"review", "reviewer", "findings"}.issubset(
            step.evidence
        ):
            return "spec:edit requires a spec journal and independent review evidence"
    if member or step.for_each:
        if step.kind == "cli" or step.gate:
            return "CLI steps and operator gates cannot iterate"
    if step.kind == "cli" or step.steps:
        if step.station != "engine":
            return "CLI and group stations must be engine"
        if step.agent is not None or step.skill is not None or step.tier is not None:
            return "put the agent, skills and tier on an executing agent step"
        if step.kind == "cli":
            if not (step.run or "").strip() or step.steps:
                return "CLI steps require a nonblank command and no members"
            if step.evidence or step.emits:
                return "CLI steps record command results only; move evidence and emits to an agent"
        elif step.run is not None or step.evidence:
            return "groups cannot run commands or own evidence"
    elif step.station == "engine" or step.run is not None:
        return "an executing agent needs a non-engine station and no command"
    elif not step.agent and not step.skills or step.agent is not None and not step.agent.strip():
        return "name a nonblank agent or at least one skill"
    return None


def parse_manifest(text: str) -> WorkflowManifest:
    """Parse + validate YAML `text` into a `WorkflowManifest`.

    Raises `WorkflowError` — never a raw `yaml.YAMLError` or pydantic
    `ValidationError` — for: invalid YAML, a non-mapping top level, a
    `schema:` outside `SUPPORTED_SCHEMAS` (message names the supported
    version explicitly, ahead of generic pydantic validation so the message
    reads as "wrong version" rather than "wrong literal value"), or any
    other schema violation (unknown top-level/step key, missing required
    field, wrong type).
    """
    try:
        raw = load_foreign(text)
    except yaml.YAMLError as e:
        raise WorkflowError(f"invalid YAML: {e}") from e

    if not isinstance(raw, dict):
        raise WorkflowError("workflow manifest must be a YAML mapping at the top level")

    schema = raw.get("schema")
    if type(schema) is not int or schema not in SUPPORTED_SCHEMAS:
        raise WorkflowError(
            f"unsupported workflow schema: {schema!r} (fr supports schema: 1 and 2)"
        )

    try:
        return WorkflowManifest.model_validate(raw)
    except ValidationError as e:
        raise WorkflowError(f"invalid workflow manifest: {e}") from e

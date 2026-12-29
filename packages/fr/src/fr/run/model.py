"""Run state schema, path resolution, and serialize/parse — spec §4.B, Phase 7.

A run's step cursor is git-tracked, a sibling of `journals/`:

    docs/fr/runs/<run-id>.yaml

It is the *control* log — which step, what it emitted, whether it
succeeded — while `fr.journal` stays the *content* log (decisions,
findings, discoveries). The two are deliberately separate (spec §4.B):
one is what happened, the other is where we are.

Design mirrors `fr.journal.model` / `fr.workflow.model`:
  - pydantic `BaseModel`, `frozen=True`, `extra="forbid"` — closed-world
    schema, an unrecognised key (or step `state`) is a bug report, not
    silently dropped/coerced data.
  - `parse_run_state` is the ONE entry point every caller goes through,
    raising exactly one exception type — `RunStateError` — for every kind
    of structural failure. Callers never catch `yaml.YAMLError` or
    pydantic's `ValidationError` directly.
"""

from __future__ import annotations

import contextlib
import os
import re
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any, Final, Literal

import yaml
from pydantic import (
    BaseModel,
    ConfigDict,
    PrivateAttr,
    ValidationError,
    field_validator,
    model_validator,
)

from fr.artifacts.atomic import write_text_atomic
from fr.artifacts.emitted import kept, named
from fr.artifacts.layout import Layout, layout_for
from fr.artifacts.paths import KIND_DIRS
from fr.workflow.model import Coordinator
from fr.yamlio import load_foreign

StepState = Literal["pending", "running", "done", "failed", "blocked"]
"""A step's lifecycle in run state — distinct from `fr.item_state.ItemState`
(the dispatch-queue vocabulary for a `WorkItem`); this is per-STEP progress
inside one run's cursor, not a tracker projection."""

AnsweredBy = Literal["operator", "agent"]
"""Who cleared an operator gate (spec `2026-09-18-harness-parity-matrix` §3.D.2).

Two values, not three. Where fr can read the session it DERIVES the answer;
where it cannot, this records a *claim* and the caller must make one:
`fr run resolve` has no default (spec 2026-10-02-opencode-observe-2 §F, R10),
so nothing is silently recorded as "a human answered" — or as "nobody did"."""

RUNS_REL = Path(KIND_DIRS["run"])
IMPLEMENTED_RUNS_REL = Path(KIND_DIRS["run-archived"])


class RunStateError(Exception):
    """Raised for any structurally invalid run-state file."""


DispatchOutcome = Literal["done", "failed", "abandoned"]
"""How a dispatch ended, reported at `fr run resolve`/`claim --abandoned` time
(spec `2026-09-20-dispatch-holder-identity-design.md` §4.A).

`abandoned` is not a lifecycle state `StepState` also has — it describes the
DISPATCH, not the step: §1.C found there is no way to retire a non-returning
agent from the outside, so `abandoned` is the honest terminal state for "this
dispatch is never coming back", recorded while the step itself goes back to
`running` for a fresh attempt."""


class Transition(BaseModel):
    """The predecessor of a change made by the holder, never a new issue.

    `fix-check` opens a round of a held review over a fix (spec
    2026-12-batch-review-convergence R1): `round`, `from`, `to` (commits), `tree` (the code
    tree at `to`), `findings`, `opened`, `session`, and beyond the limit the operator's
    `request` and what it `allowed` (R7), and `replaced`: what the checker of the void round it
    replaced raised (`<id>:<scope>`). The same round printed again from another session
    is another `fix-check` with that `session`. `fix-checked` records the answer fr read for
    it: `round`, `checker`, `answers`, and `taken_back` when the change it covered was undone
    since: it counts and its answers stand, but the checked commit is the earlier one.
    `fix-unread` closes a round that counts and has no one answer (`round`, `tree`, `why`):
    fr can no longer read it, or its checkers differ. It checks nothing. Both keep the
    findings its checkers `raised` (`<id>:<scope>`), which the resolve requires. Run version 15
    (`fr.artifacts.run_fix_check`)."""

    model_config = ConfigDict(frozen=True, extra="forbid")
    predecessor: str
    event: Literal[
        "claim",
        "evidence",
        "human",
        "plan-table",
        "journal",
        "fix-check",
        "fix-checked",
        "fix-unread",
    ]
    results: dict[str, str]


class Ticket(BaseModel):
    """An issue, its audited changes, and the digest of the accepted request."""

    model_config = ConfigDict(frozen=True, extra="forbid")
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
    transitions: tuple[Transition, ...] = ()
    receipt: str | None = None
    results: dict[str, str] | None = None
    refusal: Literal["blocked", "failed"] | None = None
    reason: str | None = None
    reported: dict[str, str] | None = None
    extra_round: dict[str, str] | None = None
    """A whole review issued beyond the limit of rounds: the operator's `request`, and what it
    `allowed` (spec 2026-12-batch-review-convergence R7). A review issued again at no cost
    carries the answer he gave before it here too, `Mark follow-ups` included, so he is asked
    once. Run version 15."""
    journaled: int | None = None
    """How many entries the review's own journal held when this review was issued, those kept
    from an abandoned one included (spec 2026-12-batch-review-convergence R15, R16). A journal
    only grows, so the entries before it are earlier than this review and the ones after it are
    its own: `fr.run.review_lineage.lineage`. None for a unit that is no such review, and for
    one issued before run version 15."""

    @property
    def pins_product(self) -> bool:
        """Review and delivery proof cover code, not later bookkeeping commits."""
        return (
            self.effect == "gate"
            or self.station == "reviewer"
            or "reviewer" in self.terms["evidence"]
            or self.terms["step"] == "deliver"
        )

    def product_changed(self, tree: str) -> bool:
        return tree != self.checked_tree and self.pins_product

    @property
    def answered_rounds(self) -> tuple[tuple[Transition, Transition], ...]:
        """Each answered fix check: the (last) `fix-check` of its round and its `fix-checked`."""
        opened: dict[str, Transition] = {}
        answered: list[tuple[Transition, Transition]] = []
        for change in self.transitions:
            number = change.results.get("round", "")
            if change.event == "fix-check":
                opened[number] = change
            elif change.event == "fix-checked" and number in opened:
                answered.append((opened.pop(number), change))
        return tuple(answered)

    @property
    def pending_round(self) -> Transition | None:
        """The round opened and not answered yet, if any (the last `fix-check` of it)."""
        pending: Transition | None = None
        for change in self.transitions:
            if change.event == "fix-check":
                pending = change
            elif change.event in ("fix-checked", "fix-unread"):
                pending = None
        return pending

    @property
    def round_sessions(self) -> tuple[str, ...]:
        """The sessions the pending round was opened and printed again in, oldest first."""
        pending = self.pending_round
        if pending is None:
            return ()
        opened = pending.results["opened"]
        return tuple(
            dict.fromkeys(
                c.results.get("session", "")
                for c in self.transitions
                if c.event == "fix-check" and c.results["opened"] == opened
            )
        )

    @property
    def unread_trees(self) -> tuple[str, ...]:
        """The code tree of each round that was counted without an answer (`fix-unread`)."""
        return tuple(c.results["tree"] for c in self.transitions if c.event == "fix-unread")

    @property
    def standing_rounds(self) -> tuple[tuple[Transition, Transition], ...]:
        """The answered fix checks whose change is still there."""
        return tuple(r for r in self.answered_rounds if "taken_back" not in r[1].results)

    @property
    def checked_head(self) -> str:
        """The commit the last answered fix check that stands ended at, else the issued one."""
        checked = self.standing_rounds
        return checked[-1][0].results["to"] if checked else self.product_head

    @property
    def checked_tree(self) -> str:
        """The code tree of `checked_head`: what the review and its checks covered."""
        checked = self.standing_rounds
        return checked[-1][0].results["tree"] if checked else self.code_tree

    @property
    def expected_inputs(self) -> dict[str, str]:
        """Apply only the changes made by checked artifact writers."""
        if not self.transitions:
            return self.inputs
        expected = self.inputs.copy()
        for change in self.transitions:
            if change.event in ("plan-table", "journal"):
                expected.update(change.results)
        return expected


class Attempt(BaseModel):
    """One attempt to hold a unit — `DispatchRecord` plus `session` (spec
    `2026-09-20-unit-record-unification-design.md` §4.A).

    A unit's attempts (`UnitRecord.attempts`) are kept oldest first and never
    overwritten: a failed unit that is retried, or one `--redispatch`ed over a
    lost agent, keeps every prior attempt — the forensic trail gh-503 asked
    for. Which side of the dispatch-holder spec's §3 line each field sits on:

    - **fr knows it** — `dispatched`, fr's own timestamp of the act of
      dispatching.
    - **fr derives it** — `agent_type`, `model`, `session`.
    - **reported, unverifiable** — `agent`, `harness`, `returned`, `outcome`.
      An unreported `agent` is recorded as absent, never guessed.

    What an attempt COST is no longer here: run 7 moved `estimate` and
    `measured` into the run's usage file (spec
    `2026-09-25-lean-cost-aware-process-design.md` §5.B.4), and the v5/v6 shape
    that carried them is frozen as `fr.run.legacy.AttemptV6`.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    dispatched: str
    ticket: Ticket | None = None
    agent: str | None = None
    agent_type: str | None = None
    harness: str | None = None
    model: str | None = None
    """The model that RAN: observed from a transcript, or claimed with
    `--model`. On an attempt written before run version 9 a subagent
    attempt's `model` may hold the tier's binding instead (gh#637)."""

    tier: str | None = None
    """The tier a SUBAGENT attempt was dispatched at (spec
    2026-10-06-cost-evidence §D, R7). `None` on an orchestrator-run attempt
    and on every attempt written before run version 9 ("not recorded")."""

    bound: str | None = None
    """The model `tier` resolved to at dispatch — what SHOULD run. Never
    overwritten by `resolve`; `model` holds what did."""

    session: str | None = None
    """The harness session id fr derived when it OPENED this attempt (§4.D.1).

    Recorded so a transcript is looked up by `(session, agent)` in the
    *recorded* session's directory rather than the current one. Absent on
    every attempt written before this field existed, and on any harness with
    no session concept — which reads as "not observable from here", never as
    zero. No hostname is recorded: a missing session directory already says
    "elsewhere", and a hostname in a public repo's committed cursor is
    identity nobody needs."""

    returned: str | None = None
    outcome: DispatchOutcome | None = None

    synthesized: Literal[True] | None = None
    """`True` on the ONE kind of attempt fr did not record when it happened:
    the attempt the 4 -> 5 migration creates for a unit that had a cost
    snapshot and no dispatch record (spec §4.F — every cursor that predates
    the dispatch record, which is most of them). Absent everywhere else.

    **A synthesized attempt never carries a HOLD.** It existed so the unit's
    estimate and measurement had an attempt to hang off (run 7 moved both into
    the usage file), with `dispatched` = the moment fr briefed it, which is the
    only fact fr has.
    It has no `returned`, and that must NOT read as "still held": the unit may
    be `done`, or `failed` and waiting to be retried, and treating it as held
    made `advance` refuse to retry a failed unit of an in-flight run the
    moment the run was migrated, and made `fr run check` report every finished
    unit of every older cursor as open. It has no `agent_type`, and that must
    NOT read as "the orchestrator ran it" — which is what an absent
    `agent_type` means on an attempt fr DID record. Nothing else on the
    record can tell the two apart, so the record says it.

    The witness (`fr.run.units.open_attempt`) skips it, so a migrated unit
    behaves exactly as it did while its cost lived in the v4 `accounting` map,
    which no witness ever read. Stated, not invented: closing it instead would
    have needed a `returned` timestamp fr never had.
    """

    @field_validator("harness")
    @classmethod
    def _check_harness(cls, value: str | None) -> str | None:
        """Validated against `fr.harness.model.HARNESSES`, imported rather
        than re-listed — `DispatchRecord`'s rule, kept."""
        from fr.harness.model import HARNESSES

        if value is not None and value not in HARNESSES:
            raise ValueError(f"harness {value!r} must be one of {HARNESSES}")
        return value

    @model_validator(mode="after")
    def _returned_and_outcome_are_one_fact(self) -> Attempt:
        """`outcome` is set exactly when `returned` is — `DispatchRecord`'s
        invariant, kept verbatim. A half-closed record reads as still-held or
        as held-forever depending on which half a reader happens to look at,
        which is the double-dispatch hazard wearing a disguise."""
        if (self.returned is None) != (self.outcome is None):
            raise ValueError(
                "`returned` and `outcome` are set together or not at all "
                f"(returned={self.returned!r}, outcome={self.outcome!r}); a record with "
                "exactly one of them is neither open nor closed"
            )
        return self

    @model_validator(mode="after")
    def _a_synthesized_attempt_claims_nothing_fr_did_not_know(self) -> Attempt:
        """A synthesized attempt is `dispatched` + cost and NOTHING else.

        Identity or a close on one would be a claim nobody made — and it would
        also make the record ambiguous again: is this a hold, or not? The
        marker only means something while the answer stays "never"."""
        if self.synthesized:
            claimed = [
                name
                for name in (
                    "ticket",
                    "agent",
                    "agent_type",
                    "harness",
                    "model",
                    "tier",
                    "bound",
                    "session",
                    "returned",
                    "outcome",
                )
                if getattr(self, name) is not None
            ]
            if claimed:
                raise ValueError(
                    f"a synthesized attempt carries only `dispatched` and its cost, but this "
                    f"one also sets {', '.join(claimed)}"
                )
        return self


UnitState = Literal["pending", "running", "done", "failed", "manual"]
"""A unit's state — the values the v4 `StepRecord.items` map carried as bare
strings, named (spec §4.B).

`manual` is gh#496's marker for a `tag: manual` phase the fan-out will never
dispatch; it is a state a unit can be IN, not an outcome, which is why it sits
here rather than in `DispatchOutcome`. There is no `blocked`: a gate blocks a
STEP, never one of its units."""


class UnitRecord(BaseModel):
    """One unit of one step — its state, every attempt to hold it, and the
    evidence it produced (spec §4.A) — the value type of `StepRecord.units`.

    This is the whole point of the unit-record spec: `items`, `dispatch` and
    the top-level `accounting` map were three key spaces over ONE identity,
    kept in step by call sites that each re-derived the join. Collapsing them
    means a unit's state cannot drift from its history, and a write that
    forgets one half stops being expressible.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    state: UnitState | None = None
    """`None` exactly for a `step/<step-id>` unit — a flat `kind: agent`
    step, whose `StepRecord.state` is that fact's ONE home (§4.B). A fact with
    two homes is what this spec exists to stop."""

    attempts: tuple[Attempt, ...] = ()
    """Oldest first; the OPEN attempt is the last one whose `returned` is
    `None` (a `synthesized` one never counts), and there is at most one.
    Empty is a real, honest state: a phase `fr run adopt` found already
    complete was never dispatched by fr, and inventing an attempt to look
    uniform would be fabrication."""

    evidence: dict[str, str] | None = None
    """Obligation name -> journal entry id, verified when the unit resolved
    (§4.E). `None` on every unit resolved before the evidence gate existed —
    visible debt reported as `done, unevidenced`, never a retroactive
    failure."""


class StepRecord(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    state: StepState
    at: str | None = None
    gate: Literal["cleared"] | None = None
    """An operator gate the operator has answered (`fr run resolve`).

    Separate from `state` on purpose: a gate is an *authorization*, not a
    lifecycle position, and the two are independent — a `cli` step whose gate
    was cleared goes back to `pending` so `advance` still executes it and its
    exit code is still the verdict. Sticky for the life of the run (carried
    across `fr.run.steps.complete_step`), so a retry after a failure does not silently
    re-block on a question already answered. Absent (`None`) on every step of
    every pre-existing run file, which is exactly "not answered"."""

    answered_by: AnsweredBy | None = None
    """Who answered that gate — set only when a gate is CLEARED.

    The same shape as `gate` above and for the same reason: it is an
    authorization, not a lifecycle position. So it is `None` on every step
    that has no gate, on a gate that was *declined* (a declined gate was not
    cleared), and on every step of every run file written before this field
    existed — which is exactly "no gate was cleared here".

    It is the only durable trace of the failure this field was added for
    (spec §1): a `gate: operator` step self-resolving on a harness with no
    operator-question tool. Carried across `fr.run.steps.complete_step` like `gate`, or
    the record would go quiet the moment a cleared `cli` gate's step actually
    ran — and `fr run check` reads it, so quiet means unreported."""

    emitted: dict[str, str] | None = None
    exit: int | None = None
    stdout: str | None = None

    members: list[str] | None = None
    """Member-step ids of a grouped `for_each` step, recorded at build.

    Lets `_check_step_drift` tell a member added/removed after `fr run
    start` from the ordinary case — without it a shape edit inside the nest
    would advance silently against a step list the cursor was never computed
    for. Absent (`None`) on grouped steps of pre-existing run files, where
    the member check is skipped rather than guessed.
    """

    units: dict[str, UnitRecord] | None = None
    """Every unit of this step — its state, every attempt to hold it, and its
    cost — under ONE key (spec `2026-09-20-unit-record-unification-design.md`
    §4.A). Replaces `items` (state), `dispatch` (attempts) and the top-level
    `RunState.accounting` (cost): three key spaces over one identity, kept in
    step by call sites that each re-derived the join, which is how a unit's
    state came to drift from its history.

    Three key forms, each with a rule `fr.artifacts.structure.validate_run`
    enforces (§4.B):

    - `phase/<n>/<member-id>` — a grouped `for_each` member. Carries `state`.
    - `step/<step-id>` — a flat `kind: agent` step. Carries **no** `state`:
      `StepRecord.state` above is that fact's one home. The `step/` prefix is
      load-bearing, not cosmetic — a repo-authored step id may itself contain
      a `/` (`fr.workflow.check.check_workflow` constrains no characters), so
      without a namespace the key spaces are not provably disjoint.
    - `phase/<n>` — a phase fr never dispatches AS a phase: gh#496's
      `state: manual` marker, or a unit of a flat `for_each` step that
      `fr run adopt` recorded. Carries `state`; never any attempts.

    Keys are the plan-relative tail of the work-item identity grammar, not a
    full work-item id: composing `<repo>/<spec>/<plan>/phase/<n>` is
    `fr_dispatch.work_item`'s job and `fr` may not import it
    (`tests/unit/test_import_direction.py`). The run file already records
    which plan it is about, in `emitted.plan`.

    Only `fr.run.units` reads or writes this map; everything else speaks of
    units, states, attempts and cost through that module. **A shape change**
    (`current_version=5`, migration `fr.artifacts.run_unit_record`): this is a
    field REMOVAL on an `extra="forbid"` model, so the prior shape is frozen
    in `fr.run.legacy` and every migration reads with that, never with this.
    """


UNIT_RECORD_SCHEMA_VERSION = 5
"""The `run` artifact version `StepRecord.units` FIRST appears in.

Not a second declaration of the kind's `current_version` — that lives in
`fr.artifacts.registry` and only there, and may move past this. This says
which version a cursor must declare before it is allowed to carry `units`, so
`validate_run` can report the one state that would otherwise go unnoticed: a
v5 body under an older stamp (the 4 -> 5 migration's crash window, or a bad
merge), which raises in any fr that believes the stamp."""


def current_run_schema_version() -> int:
    """The `run` artifact version this `fr` writes.

    Read from `fr.artifacts.registry` rather than restated here:
    `.claude/rules/artifact-versioning.md` makes the registry the ONE place a
    kind's `current_version` may be declared, so a future bump moves one
    number and every run fr creates is still born stamped with it. A run that
    is stale from birth would make the first `fr` command in any
    non-interactive context (CI, a pod, an agent's Bash tool) refuse.

    Imported inside the function, like `fr.artifacts.structure` does in the
    other direction: the registry is imported at CLI entry before every
    command and must not drag the run models in with it.
    """
    from fr.artifacts.registry import artifact_kind

    return artifact_kind("run").current_version


class StopAfter(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)
    step: str
    phase: int | None = None
    member: str | None = None

    @model_validator(mode="after")
    def _paired(self) -> StopAfter:
        if (self.phase is None) != (self.member is None) or (
            self.phase is not None and self.phase < 1
        ):
            raise ValueError("a member stop needs a positive phase and member together")
        return self


class Handoff(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    result: str
    coordinator: Coordinator | None = None
    artifacts: tuple[str, ...]
    open_decisions: tuple[str, ...]
    next_action: str


class ShapeHistory(BaseModel):
    """Prior position and proof, never a source of executable workflow instructions."""

    model_config = ConfigDict(frozen=True, extra="forbid")
    workflow: str
    cursor: str
    steps: dict[str, StepRecord]


class RunState(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    _read_from: tuple[Path, str, str | None] | None = PrivateAttr(default=None)
    """`(resolved path, run as read, digest)` of the cursor `read_run_state` read (None:
    built or parsed from text). Never serialized, so the cursor's shape is unchanged;
    `model_copy` carries it, and equality ignores it. While the state still calls itself the
    run its file said, the save refuses to write it anywhere but that file (#2055): a cursor
    whose `run:` is not its file's is never written over that run's cursor, however many
    cursors the command read. A copy given another `run` is a new run, and saves as one."""

    def __eq__(self, other: object) -> bool:
        """Field equality, as pydantic's, without the private read origin: a state read from
        disk equals the same state built in memory."""
        if not isinstance(other, BaseModel):
            return NotImplemented
        return type(self) is type(other) and self.__dict__ == other.__dict__

    def __hash__(self) -> int:
        return hash((type(self), *self.__dict__.values()))

    schema_version: int = 1
    """The artifact version this cursor was written for (spec §3.A of the
    migration framework).

    Defaulted to the pre-framework version, NOT to the current one: a run file
    with no `schema_version` key is a pre-framework file, and saying so is what
    lets the migration runner find it. fr's own writers (`fr run start`,
    `fr run adopt`) pass `current_run_schema_version()` explicitly.

    Optional and defaulted because it must be: `extra="forbid"` means an fr
    that does not know this key *raises* rather than ignoring it, so the stamp
    the migration writes would otherwise make a file unreadable by the very fr
    that wrote it (`.claude/rules/artifact-versioning.md`)."""

    run: str
    workflow: str  # "<shape-name>@<schema-version>" e.g. "fr-goal@1"
    branch: str
    started: str  # ISO 8601; kept as a string for round-trip stability
    cursor: str  # the step id currently active (running/blocked) or next-up
    steps: dict[str, StepRecord]
    reshape_history: tuple[ShapeHistory, ...] | None = None
    execution: dict[str, str] | None = None
    missing_capability: str | None = None
    stop_after: StopAfter | None = None
    paused: Literal[True] | None = None
    handoff: Handoff | None = None
    declaration_only: Literal[True] | None = None
    driver: Literal["standalone"] | None = None
    """Who drives the run (gh#761): absent when the pipeline (`/fr-goal`)
    does; `standalone` when standalone fr-brainstorming started the cursor.
    A standalone brainstorm asks one question per turn by design, so its
    operator gate needs an answered question but is not held to fr-goal's
    two-round cap. Run version 8 (`fr.artifacts.run_driver`)."""
    fr_version: str | None = None
    """The `fr` version `fr run start` ran under (spec 2026-10-07-cloud-triage
    §G, R16). Absent on a cursor started before run version 10
    (`fr.artifacts.run_fr_version`), which the triage driver's drift check
    reports as unknown and never re-homes (R17). No plugin version beside it:
    the plugin is lockstepped with `fr`."""
    issue: int | None = None
    """The forge issue this run works on (spec 2026-11-04-repo-feature-settings
    R14), set by `fr run start --issue <n>`. When set, fr's commit subjects use
    the `git.commit.with_issue` template. Run version 11
    (`fr.artifacts.run_issue`)."""
    pr: str | None = None
    """The PR `fr pr create` opened for this run (R12), its url. Under
    `git.pr: ask`, `deliver` accepts only this PR. Run version 11."""
    base_branch: str | None = None
    """Explicit merge target recorded before lens review; absent keeps the remote default.

    Set by `fr run target --base`, never inferred from an arbitrary common
    ancestor or the feature branch's tracking branch. Run version 12.
    """

    @field_validator("base_branch")
    @classmethod
    def _safe_base_branch(cls, value: str | None) -> str | None:
        from fr.artifacts.paths import unsafe_branch

        if value is not None:
            why = unsafe_branch(value)
            if why is not None or value == "HEAD" or value.startswith("refs/"):
                raise ValueError(f"invalid merge target {value!r}: {why or 'use a branch name'}")
        return value


def workflow_schema(state: RunState) -> int | None:
    """The schema version of *state*'s workflow, the number after `@` (`fr-goal@2` -> 2).

    The one reader of it: schema 2 is the typed (solo) shape, schema 1 the frozen one.
    None when `workflow` carries no numeric version."""
    _, at, version = state.workflow.rpartition("@")
    return int(version) if at and version.isdigit() else None


RUN_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
"""What a run id may contain. Deliberately narrow (review r5-e1).

A run id becomes THREE things: a file stem (`runs/<id>.yaml`), a segment of a
`WorkItem` id (`<repo>/run/<id>`, §4.D) and a token in copy-pasted shell
(`fr run advance <id>`). The intersection of what all three tolerate is
alphanumerics, dot, dash and underscore — and a first character that is
alphanumeric, so an id can never be read as a CLI option or a git pathspec.
"""

RUN_ID_MAX_LENGTH = 128
"""Long enough for `<date>-<flattened-branch>` with a very long branch; short
enough to stay under every filesystem's 255-byte name limit once `.yaml` and
any suffix are added."""


def validate_run_id(run_id: str) -> str:
    """`run_id` unchanged, or `RunStateError` if it is not a safe single segment.

    A run id becomes a **path segment** (`docs/fr/runs/<id>.yaml`)
    and an **item id segment** (`<repo>/run/<id>`, §4.D). Neither `fr run
    start --run-id` nor `fr run adopt --run-id` checked it, so (verified
    live, review r5-b1):

    - `--run-id ../../../escaped` exited 0 and wrote the run file OUTSIDE
      `runs/` — a caller-controlled path traversal, with the escape hidden
      because the success line prints the id, not the path;
    - `--run-id weird/id` wrote `runs/weird/id.yaml`, which
      `find_run_for_plan`'s non-recursive `glob("*.yaml")` cannot see (so
      `fr archive` would strand it) and which `fr_dispatch.work_item.
      run_item_id` rejects outright (so the run can never be dispatched).

    The rule is an ALLOWLIST, not a list of the characters that happened to
    break something (review r5-e1). A denylist of `/` and `..` still admits a
    leading `-` (git reads it as a pathspec and argparse as an option), a
    backslash (a separator on the other platform, and an escape in most
    shells), a NUL or control character (unrepresentable in a filename and
    invisible in a terminal), and whitespace (a token that silently becomes
    two). `RUN_ID_RE` admits none of them.

    Mirrors `run_item_id`'s constraint and is strictly stricter; duplicated
    rather than imported because `fr` may not import `fr_dispatch`
    (`tests/unit/test_import_direction.py`). `derive_run_id` is written to
    satisfy it, so this only ever fires on an operator-supplied override.
    """
    if not run_id:
        raise RunStateError("run id must not be empty")
    if len(run_id) > RUN_ID_MAX_LENGTH:
        raise RunStateError(
            f"run id is {len(run_id)} characters; the limit is {RUN_ID_MAX_LENGTH} "
            "(it becomes a filename)"
        )
    if not RUN_ID_RE.match(run_id):
        raise RunStateError(
            f"run id {run_id!r} must match {RUN_ID_RE.pattern} — it names a file in "
            f"{KIND_DIRS['run']}/ and a segment of the work-item id, so it may "
            "contain only letters, digits, '.', '-' and '_' and must start with a "
            "letter or digit"
        )
    if run_id in (".", ".."):  # pragma: no cover — RUN_ID_RE already rejects both
        raise RunStateError(f"run id {run_id!r} is a directory reference, not a name")
    return run_id


def existing_run_id_colliding_with(repo_root: Path, run_id: str) -> str | None:
    """An existing run whose id differs from `run_id` only by CASE, if any.

    macOS (APFS, case-insensitive by default) and Windows treat `Run-1.yaml`
    and `run-1.yaml` as ONE file, so `fr run start --run-id Run-1` would
    silently overwrite an existing `run-1` — while the `path.exists()` guard
    passed on Linux and the two runs then diverged per platform (review
    r5-e1). Detecting the collision explicitly makes the behaviour the same
    everywhere, and the same as the operator's intuition: two runs whose ids
    differ only by case are one run with a typo.
    """
    wanted = run_id.casefold()
    for held in sorted(layout_for(repo_root).held("run")):
        if held != run_id and held.casefold() == wanted:
            return held
    return None


def run_path(repo_root: Path, run_id: str) -> Path:
    """Active run-state path: ``docs/fr/runs/<run-id>.yaml``."""
    return layout_for(repo_root).path("run", run_id)


def archived_run_path(repo_root: Path, run_id: str) -> Path:
    """Archived run-state path (mirrors ``implemented/plans`` / ``implemented/journals``), in
    the one placement that archives: `repo`."""
    return layout_for(repo_root).path("run-archived", run_id)


def run_paths(repo_root: Path, run_id: str) -> tuple[Path, ...]:
    """Where the cursor of the run *run_id* may be: the active place, then the archived one
    under `repo`."""
    layout = layout_for(repo_root, read_only=True)
    kinds = ("run", "run-archived") if layout.archives else ("run",)
    return tuple(layout.path(kind, run_id) for kind in kinds)


class _CursorDumper(yaml.SafeDumper):
    """`SafeDumper`, except a multi-line string asks for a block literal."""


def _represent_str(dumper: yaml.SafeDumper, value: str) -> yaml.ScalarNode:
    # A cursor is git-tracked and read in diffs. The default renders a string
    # ending in a newline as a quoted scalar folded over three lines — valid
    # YAML that looks broken — and a failed step's output as one blob of `\n`
    # escapes. `|` is a HINT: the emitter still falls back to a quoted scalar
    # for what a block literal cannot carry (a leading space, a space before a
    # newline, a control character), so the round trip stays exact either way.
    style = "|" if "\n" in value else None
    return dumper.represent_scalar("tag:yaml.org,2002:str", value, style=style)


_CursorDumper.add_representer(str, _represent_str)


def dump_cursor_yaml(data: dict[str, Any]) -> str:
    """The ONE way a run cursor's mapping becomes text.

    Both writers call it — `dump_run_state` and the 4 -> 5 body rewrite
    (`fr.artifacts.run_unit_record`). A second spelling of these options is how
    a migrated cursor would restyle itself on its first native save: a diff
    nobody wrote. A block literal is never folded, whatever the line length —
    folding is what `>` is for — so `width` stays at the default and no
    single-line scalar already on disk is re-wrapped by this.
    """
    return yaml.dump(
        data,
        Dumper=_CursorDumper,
        sort_keys=False,
        allow_unicode=True,
        default_flow_style=False,
    )


def dump_run_state(state: RunState) -> str:
    """Canonical run-state YAML.

    `exclude_none` drops unset optional step fields (`at`/`emitted`/`exit`/
    `stdout`) rather than padding them as `null:` — a freshly started run
    (all steps `pending`) stays readable, and round-tripping the result
    through `parse_run_state` reproduces this exact text (unset fields
    default back to `None`).
    """
    data = state.model_dump(mode="json", exclude_none=True)
    # A unit fr never dispatched — an adopted `done` phase, a `manual` marker,
    # a still-`pending` member — dumps as `{state: …}` and nothing else.
    # `exclude_none` cannot do it (an empty tuple is not `None`), and padding
    # every such unit with `attempts: []` would both bury the units that DO
    # have a history and make a native dump differ from what the 4 -> 5
    # rewrite writes for the same unit.
    for record in data["steps"].values():
        for unit in (record.get("units") or {}).values():
            if not unit.get("attempts"):
                unit.pop("attempts", None)
    _each_emitted(data, lambda key, value: kept(key, value, state.run))
    return dump_cursor_yaml(data)


def parse_run_state(text: str) -> RunState:
    """Parse + validate YAML `text` into a `RunState`.

    Raises `RunStateError` — never a raw `yaml.YAMLError` or pydantic
    `ValidationError` — for: invalid YAML, a non-mapping top level, or any
    schema violation (unknown top-level/step key, missing required field,
    an unrecognised step `state`).
    """
    try:
        raw = load_foreign(text)
    except yaml.YAMLError as e:
        raise RunStateError(f"invalid YAML: {e}") from e

    if not isinstance(raw, dict):
        raise RunStateError("run state must be a YAML mapping at the top level")
    _refuse_a_newer_cursor(raw)
    _emitted_below_the_new_root(raw)
    run = raw.get("run")
    if isinstance(run, str):
        _each_emitted(raw, lambda key, value: named(key, value, run))

    try:
        return RunState.model_validate(raw)
    except ValidationError as e:
        raise RunStateError(f"invalid run state: {e}") from e


EMITTED_PATHS: Final = ("spec", "plan", "debug")


def _emitted_below_the_new_root(raw: dict[str, Any]) -> None:
    """A live cursor written before the artifact root's rename names the old root in its
    `emitted` paths (spec 2026-12-09-quiet-cutover R48). The rename changes no byte, so
    every reader is given them below the new root here, in memory, the one seam every
    reader of a cursor passes; the file keeps its bytes until its next write."""
    from fr.artifacts.paths import from_old_root

    _each_emitted(raw, lambda key, value: from_old_root(value) or value)


def _each_emitted(raw: dict[str, Any], change: Callable[[str, str], str]) -> None:
    """Give each step's `emitted` path to *change*, with its key, and keep what it returns."""
    history = raw.get("reshape_history")
    if isinstance(history, list):
        for prior in history:
            if isinstance(prior, dict) and "reshape_history" not in prior:
                _each_emitted(prior, change)
    steps = raw.get("steps")
    if not isinstance(steps, dict):
        return
    for record in steps.values():
        emitted = record.get("emitted") if isinstance(record, dict) else None
        if not isinstance(emitted, dict):
            continue
        for key in EMITTED_PATHS:
            value = emitted.get(key)
            if isinstance(value, str):
                emitted[key] = change(key, value)


def _refuse_a_newer_cursor(raw: dict[str, Any]) -> None:
    """A cursor stamped past what this fr writes was started by a newer fr: say so,
    rather than the closed-world model's "extra inputs" or "field required" — and, in a
    Claude Code cloud session, how to get a current fr (spec 2026-10-07-cloud-triage R23)."""
    declared = raw.get("schema_version")
    if not isinstance(declared, int) or isinstance(declared, bool):
        return
    supported = current_run_schema_version()
    if declared <= supported:
        return
    from fr import __version__, cloud

    # The remedy block is the CLI boundary's, once however many cursors refuse (p7-r3).
    cloud.note_remedy([cloud.FR_ITEM])
    raise RunStateError(
        f"run state is schema {declared}, written by a newer fr; fr {__version__} reads up "
        f"to {supported} — upgrade fr"
    )


class RunStateConflictError(RunStateError):
    """The cursor changed on disk after this process read it (super-fr#1511).

    Two `fr run` commands on one run each load the cursor, change it and save
    it; without a check the later save silently drops the earlier one's
    update. The save refuses instead, and writes nothing."""


_OBSERVED: dict[Path, str | None] = {}
"""Per process: the digest of the cursor bytes this process last read or wrote
at each path (`None`: it saw the file absent). The save compares the file on
disk against it — optimistic concurrency, so nothing is held across a command,
and a command that re-enters `fr run resolve` in process (a step record's
apply) sees its own inner write as its own. The CLI clears it per invocation
(`forget_observed_run_states`), so it means "since this command read it"."""


def _observed_key(path: Path) -> Path:
    return Path(path).resolve()


def _digest(text: str | None) -> str | None:
    import hashlib

    return None if text is None else hashlib.sha256(text.encode("utf-8")).hexdigest()


def forget_observed_run_states() -> None:
    """Start a new command: nothing read yet."""
    _OBSERVED.clear()


@contextlib.contextmanager
def _runs_dir_lock(directory: Path) -> Iterator[None]:
    """Serialise the compare-and-replace between processes: an advisory
    `flock` on the runs directory itself, so no lock file sits beside the
    cursors. A filesystem that cannot lock (some container bind mounts) still
    gets the compare, only with its tiny window unguarded."""
    import fcntl

    try:
        fd = os.open(directory, os.O_RDONLY)
    except OSError:
        yield
        return
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
        except OSError:
            yield
            return
        try:
            yield
        finally:
            with contextlib.suppress(OSError):
                fcntl.flock(fd, fcntl.LOCK_UN)
    finally:
        os.close(fd)


def save_run_state(repo_root: Path, state: RunState) -> Path:
    """Write `state` to its canonical path, creating parent dirs as needed.

    Refuses with `RunStateConflictError`, writing nothing, when this process
    read the cursor and another has changed (or removed) it since. A cursor
    this process never read is written unchecked, as a new run's is."""
    path = run_path(repo_root, state.run)
    path.parent.mkdir(parents=True, exist_ok=True)
    text = dump_run_state(state)
    key = _observed_key(path)
    with _runs_dir_lock(path.parent):
        origin = state._read_from
        if origin is not None and origin[1] == state.run and origin[0] != key:
            raise RunStateConflictError(
                f"run {state.run}: this command read that state from {origin[0]}, a cursor "
                f"whose run: is not its file's, so it is never written to {path}. Nothing was "
                "written: fix the cursor's run: field (or its file name), then run this command "
                "again."
            )
        # A second reader (including a hook or sibling in this process) must not
        # move the predecessor of an already checked attempt to the new bytes.
        pinned = origin is not None and origin[:2] == (key, state.run) and state.execution
        if pinned or key in _OBSERVED:
            try:
                current: str | None = path.read_text()
            except FileNotFoundError:
                current = None
            if _digest(current) != (origin[2] if pinned and origin else _OBSERVED[key]):
                what = "was removed" if current is None else "changed on disk"
                raise RunStateConflictError(
                    f"run {state.run}: the cursor {what} after this command read it — "
                    "another fr command wrote it. Nothing was written; run this command "
                    "again to act on the current cursor."
                )
        write_text_atomic(path, text)
    _OBSERVED[key] = _digest(text)
    state._read_from = (key, state.run, _OBSERVED[key])
    return path


def read_run_state(path: Path) -> RunState:
    """Read + parse the cursor at `path`, noting what was read for the save's
    lost-update check. Every reader that may lead to a save uses this."""
    text = Path(path).read_text()
    state = parse_run_state(text)
    _OBSERVED[_observed_key(path)] = _digest(text)
    state._read_from = (_observed_key(path), state.run, _OBSERVED[_observed_key(path)])
    return state


def read_from(state: RunState, text: str) -> bool:
    """Whether *state* was read from *text*, the bytes of a cursor decoded as they stand
    (`read_run_state` reads every line end as one)."""
    origin = state._read_from
    said = text.replace("\r\n", "\n").replace("\r", "\n")
    return origin is not None and origin[2] == _digest(said)


def load_run_state(
    repo_root: Path, run_id: str, *, read_only: bool = False, layout: Layout | None = None
) -> RunState:
    """Read + parse the run state for `run_id`. Raises `RunStateError` if absent, and when
    the cursor's `run:` is no name of its file (`fr.run.cursors.refuse_misnamed`, #2055): a
    state that calls itself another run would be saved over that run's cursor. A converted
    cursor whose `run:` is its own old id is read, and saves back to its own file."""
    from fr.run import cursors
    from fr.settings import SettingsError

    layout = layout or layout_for(repo_root, read_only=read_only)
    path = layout.path("run", run_id)
    if not path.is_file():
        raise RunStateError(f"no run state at {path}")
    state = read_run_state(path)
    if state.run == run_id:
        return state
    try:  # the layout that found the file judges its name: no second one per load (#2063)
        cursors.refuse_misnamed(layout, run_id, path, state.run, feature=None)
    except (cursors.RunLookupError, SettingsError) as exc:
        raise RunStateError(str(exc)) from exc
    return state

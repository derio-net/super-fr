"""The `record` artifact: one step's bookkeeping, as data (spec
`2026-09-25-lean-cost-aware-process-design.md` §5.C.1).

A record lives at `docs/fr/runs/<run-id>.records/<step>[__<item>].yaml`
while its step is in progress. It is committed with the agent's normal commits
(so a stale session can be resumed from it) and deleted by the `fr run resolve
--record` that applies it, in that resolve's one commit.

Which sections a record may carry is read from the step's `emits:` — never from
a table in code about fr-goal's step names — so a repo-overridden manifest gets
the same rules without a line of code (§5.C.2.1, `fr.workflow.artifacts`).

The one-entry records the verbs build (`fr journal add`, `fr plan edit --tick`,
`fr acceptance set-status`, …) use the same model with `run: null`: they carry
every field the verb's own flags can express, which is why a few entry fields
here are richer than the §5.C.1 example shows.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Annotated, Any, Literal

import yaml
from pydantic import (
    BaseModel,
    ConfigDict,
    Discriminator,
    Field,
    StrictInt,
    StrictStr,
    Tag,
    TypeAdapter,
    ValidationError,
    field_validator,
    model_validator,
)

from fr.acceptance.model import Visual, Walk, check_issue_refs, check_status, check_verify
from fr.artifacts.paths import KIND_DIRS
from fr.journal.model import FindingState, JournalKind, ReviewScope
from fr.run.followup import Followup
from fr.run.model import AnsweredBy
from fr.workflow.artifacts import ALWAYS_RECORD_SECTIONS, record_sections

__all__ = [
    "RECORD_SCHEMA_VERSION",
    "RECORDS_SUFFIX",
    "AcceptanceEntry",
    "AcceptanceItem",
    "AmendmentItem",
    "CompleteItem",
    "JournalItem",
    "QuestionRounds",
    "RecordError",
    "Resolution",
    "StepRecord",
    "TickItem",
    "VisualEvidence",
    "VisualShot",
    "allowed_sections",
    "load_record",
    "own_record",
    "parse_record",
    "present_sections",
    "record_path",
    "records_dir",
]

RECORD_SCHEMA_VERSION = 16
"""Bumped 1 -> 2 for `questions` (spec
`2026-09-26-dynamic-brainstorm-question-rounds-design.md` §3.B) — a shape
change under `.claude/rules/artifact-versioning.md`. Migration:
`fr.artifacts.record_questions`. Bumped 2 -> 3 for `JournalItem.input`,
`AcceptanceItem.verify` and `ResolutionState` + `unconfirmed` (spec
`2026-09-28-requirements-traceability-design.md` §H). Migration:
`fr.artifacts.record_input_unconfirmed`. Bumped 3 -> 4 for
`AcceptanceItem.visual` and `StepRecord.visual` (spec
`2026-09-28-ui-visual-evidence-design.md` §G). Migration:
`fr.artifacts.record_visual`. Bumped 4 -> 5 for `JournalItem.delegated` (spec
`2026-09-29-spec-fidelity-invention-design.md` §E). Migration:
`fr.artifacts.record_delegated`. Bumped 5 -> 6 for `StepRecord.shape` (spec
`2026-09-29-fr-goal-light-path-design.md` §A). Migration:
`fr.artifacts.record_shape`. Bumped 6 -> 7 REMOVING `JournalItem.delegated` and
the `unconfirmed` resolution state (spec
`2026-09-29-spec-is-the-contract-design.md` §C). Migration:
`fr.artifacts.record_contract`; versions 1-6 are read through the frozen
`fr.record.legacy.RecordV6`. Bumped 7 -> 8 for `AcceptanceItem.verify` naming a
strategy and `scenario`/`issues`/`harnesses`/`walk` (spec
`2026-10-06-verification-strategies-design.md` §B). Migration:
`fr.artifacts.record_strategies`; version 7 is read through the frozen
`fr.record.legacy.RecordV7`. Bumped 8 -> 9 because the acceptance status
`skipped` split into `unwired`/`walk-owed`/`walked`/`manual` (spec
`2026-10-11-debt-engine-design.md` §D, R27). Migration:
`fr.artifacts.record_status_split`; version 8 is read through the frozen
`fr.record.legacy.RecordV8`. Bumped 9 -> 10 for `JournalItem.gate` and
`JournalItem.narrows`, a decision's Owner gate, and `JournalItem.filed_as`,
`fr journal file`'s record (spec `2026-10-14-exit-gates-design.md` §C, R10,
R12). Migration:
`fr.artifacts.record_exit_gates`, stamp only — nothing is removed or moved.
Bumped 10 -> 11 for the `acceptance:` section's amendment item (`AmendmentItem`,
spec `2026-11-04-repo-feature-settings-design.md` R16, R19). Migration:
`fr.artifacts.record_amendments`, stamp only. Bumped 11 -> 12 for the `lens`
journal item and `JournalItem.lens` (spec `2026-11-12-review-lenses-design.md`
§3.B, R4). Migration: `fr.artifacts.record_lens`, stamp only. Bumped 12 -> 13 for
the `answer-reopened-scope` value of `QuestionRounds.trigger` (spec
`2026-11-29-batch-ci-evidence-truth-design.md` R14, Design E). Migration:
`fr.artifacts.record_reopened`, stamp only. Bumped 13 -> 14 for issued tickets and input
edits (`fr.artifacts.record_ticket`). Bumped 14 -> 15 for `JournalItem.same_as`, a finding
that came back (spec `2026-12-batch-review-convergence` R16). Migration:
`fr.artifacts.record_same_as`, stamp only. Bumped 15 -> 16 because the debug record's
`followup` may carry `rows:` and `rows_without_op:` (spec
`2026-12-batch-premerge-ops-coverage`). Migration: `fr.artifacts.ops_rows`, stamp only."""
RECORDS_SUFFIX = ".records"
RUNS_REL = Path(KIND_DIRS["run"])

Outcome = Literal["done", "failed", "blocked"]
ResolutionState = Literal["fixed", "refuted", "deferred", "out-of-scope"]

_TICK_ID_RE = re.compile(r"^P\d+\.T\d+\.S\d+$")
_TASK_ID_RE = re.compile(r"^P\d+\.T\d+$")


class RecordError(Exception):
    """A record that does not parse, does not validate, or is not allowed."""


class _Strict(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", populate_by_name=True)


class TickItem(_Strict):
    """A tick with a state other than the default `x`, or with a note — the
    long form the `fr plan edit --tick --state - --note` verb needs."""

    id: StrictStr
    state: Literal["x", "-"] = "x"
    note: StrictStr | None = None

    @model_validator(mode="after")
    def _skip_needs_a_note(self) -> TickItem:
        if not _TICK_ID_RE.match(self.id):
            raise ValueError(f"tick id must look like P<n>.T<m>.S<k>, got {self.id!r}")
        if self.state == "-" and not self.note:
            raise ValueError(f"{self.id}: a skipped step (state '-') needs a note")
        return self


class CompleteItem(_Strict):
    """`fr plan edit --complete-phase N [--note]` as a record entry."""

    phase: int
    note: StrictStr | None = None


class JournalItem(_Strict):
    """One journal entry. `id` is optional (fr derives one, as `fr journal add`
    does); a `finding` with no `state` is `open`; `phase` defaults to the
    record's item for a plan-scope journal."""

    kind: JournalKind
    id: StrictStr | None = None
    title: StrictStr
    body: StrictStr = ""
    state: FindingState | None = None
    phase: int | None = None
    is_global: bool = Field(False, alias="global")
    review_scope: ReviewScope | None = None
    resolves: StrictStr | None = None
    answered_by: AnsweredBy | None = None
    tracked_by: StrictStr | None = None
    out_of_scope: bool = False
    input: bool = False
    """A spec-journal `discovery` holding the operator's brief, stored verbatim
    at brainstorm for the record (spec 2026-09-29 §C, R3); `JournalEntry`'s
    validator refuses it anywhere else."""
    gate: StrictStr | None = None
    """A `decision`'s owning gate role (spec 2026-10-14 exit-gates R12)."""
    narrows: tuple[StrictStr, ...] = ()
    """The issues a `decision` narrows (R12); `JournalEntry` checks each ref."""
    filed_as: StrictStr | None = None
    """On an `open` record resolving an `owed` entry: the issue `fr journal file`
    filed it as (spec 2026-10-14 R10). Still owed until discharged."""
    lens: StrictStr | None = None
    """On a `lens` item: the effective lens the step adds to the feature (spec
    2026-11-12-review-lenses R4). fr assigns the entry's id and stamps its step."""
    supersedes: StrictStr | None = None
    imported: StrictStr | None = None
    """An epic decision's provenance tokens (spec 2026-11-29-epics-architect R5), for
    `fr journal add --scope epic`'s one-entry record. They move no record version:
    `JournalEntry` accepts them on an epic-scope decision only, and no workflow step
    emits `journal:epic`, so no record file this fr accepts can carry them."""
    same_as: StrictStr | None = None
    """On a `finding` a reviewer returned with `(same as <id>)`: the earlier finding it is
    (spec 2026-12-batch-review-convergence R16, record version 15)."""

    @model_validator(mode="after")
    def _lens_coupling(self) -> JournalItem:
        if self.kind != "lens":
            if self.lens is not None:
                raise ValueError("`lens` is only valid on a `kind: lens` item")
            return self
        if self.lens is None:
            raise ValueError("a `kind: lens` item names its lens (`lens: <id>`)")
        if self.id is not None:
            raise ValueError(
                "fr assigns a lens entry's id (`lens-<id>-<n>`); drop `id` from the item"
            )
        return self

    @field_validator("kind")
    @classmethod
    def _never_an_op(cls, kind: str) -> str:
        """`JournalKind` minus `op` (spec 2026-10-22-fr-ops §D, R17): an `op` entry
        is written only by `fr ops`, so a record can never carry one."""
        if kind == "op":
            raise ValueError("an `op` entry is written only by `fr ops`, never by a step record")
        return kind


class Resolution(_Strict):
    """Closing one finding — `fr journal resolve` as a record entry."""

    id: StrictStr
    state: ResolutionState
    body: StrictStr = Field(min_length=1)
    phase: int | None = None
    tracked_by: StrictStr | None = None
    answered_by: AnsweredBy | None = None

    @model_validator(mode="after")
    def _deferral_names_its_issue(self) -> Resolution:
        if self.state == "deferred" and not self.tracked_by:
            raise ValueError(f"{self.id}: state deferred needs tracked_by (#N or a URL)")
        if self.tracked_by is not None and self.state != "deferred":
            raise ValueError(f"{self.id}: tracked_by is only for state deferred")
        return self


class AcceptanceItem(_Strict):
    """One acceptance row. An id the matrix does not carry is CREATED (needs
    `capability` and `acceptance`); an id it does carry has its status moved
    in place (needs `notes`, the reason) and `levels` added to its evidence."""

    id: StrictStr
    capability: StrictStr | None = None
    acceptance: StrictStr | None = None
    origin: tuple[StrictStr, ...] = ()
    levels: dict[str, tuple[StrictStr, ...]] = {}
    status: StrictStr
    notes: StrictStr | None = None
    verify: StrictStr | None = None
    """The row's verification strategy, or `none` (spec
    2026-10-06-verification-strategies §B, R7). On a move, absent keeps the
    row's value. Whether it resolves is checked where the repo is known
    (`apply_record`)."""
    visual: Visual | None = None
    """A user-visible UI requirement's evidence obligation (spec
    2026-09-28-ui-visual-evidence-design.md §A). `fr acceptance set-status`
    never sets this — it is create-only, like `capability`/`acceptance`."""
    scenario: StrictStr | None = None
    """The row's walk scenario, repo-relative (R10). On a move, absent keeps it."""
    issues: tuple[StrictStr, ...] = ()
    """`owner/repo#n` issues whose promise the row carries (R13); a move ADDS them."""
    harnesses: tuple[StrictStr, ...] = ()
    """Harnesses the row's promise covers (R14); a move ADDS them."""
    walk: Walk | None = None
    """One walk to APPEND to the row's `walks` (R14) — `set-status --walk`."""

    @model_validator(mode="after")
    def _v8_fields_are_well_formed(self) -> AcceptanceItem:
        check_status(self.status)
        check_verify(self.verify)
        check_issue_refs(self.issues)
        return self


AmendmentOp = Literal["reword", "set-status", "add-level", "drop-level", "retire"]
"""`fr.acceptance.fragment.AMENDMENT_OPS` as a type (pinned equal below)."""


class AmendmentItem(_Strict):
    """An amendment of a row another feature (or an earlier plan of this one) owns
    (spec 2026-11-04 R16): written to the run's feature fragment, or the verb's.
    `base` omitted is the row's revision when the record applies (R17). The op's
    fields are those of `fr.acceptance.fragment`'s amendment of the same op, and
    validated by it, so an op carrying another op's field is refused."""

    row: StrictStr
    op: AmendmentOp
    base: StrictInt | None = Field(default=None, ge=0)
    why: StrictStr = Field(min_length=1)
    acceptance: StrictStr | None = None
    capability: StrictStr | None = None
    status: StrictStr | None = None
    notes: StrictStr | None = None
    walk: Walk | None = None
    issues: tuple[StrictStr, ...] = ()
    verify: StrictStr | None = None
    scenario: StrictStr | None = None
    level: StrictStr | None = None
    ref: StrictStr | None = None

    @model_validator(mode="after")
    def _is_a_fragment_amendment(self) -> AmendmentItem:
        self.to_amendment(self.base or 0)
        return self

    def to_amendment(self, base: int) -> Any:
        """The fragment amendment this item writes, based on *base*; raises
        `ValueError` naming what the op refuses."""
        from fr.acceptance.fragment import Amendment

        data = self.model_dump(exclude_none=True)
        data["base"] = base
        if not data.get("issues"):
            data.pop("issues", None)
        try:
            return TypeAdapter(Amendment).validate_python(data)
        except ValidationError as e:
            problems = "; ".join(
                f"{'.'.join(str(p) for p in err['loc'][1:]) or self.op}: {err['msg']}"
                for err in e.errors()
            )
            raise ValueError(f"amendment {self.op} of row {self.row}: {problems}") from None


def _entry_kind(value: Any) -> str:
    """An `acceptance:` entry naming an `op` is an amendment; anything else a row."""
    if isinstance(value, dict):
        return "amendment" if "op" in value else "row"
    return "amendment" if isinstance(value, AmendmentItem) else "row"


AcceptanceEntry = Annotated[
    Annotated[AcceptanceItem, Tag("row")] | Annotated[AmendmentItem, Tag("amendment")],
    Discriminator(_entry_kind),
]
"""One `acceptance:` entry: a row to create or move, or an amendment (record 11)."""


class VisualShot(_Strict):
    """One screenshot: what it shows, of the row's named states/interactions
    (spec 2026-09-28-ui-visual-evidence-design.md §B)."""

    path: StrictStr
    shows: tuple[StrictStr, ...] = Field(min_length=1)


class VisualEvidence(_Strict):
    """One row's visual evidence for this step: the (optional) capture script
    and the shots taken, each naming what it shows (spec 2026-09-28
    §B/§D)."""

    row: StrictStr
    script: StrictStr | None = None
    shots: tuple[VisualShot, ...] = Field(min_length=1)


class QuestionRounds(_Strict):
    """How many operator question rounds a cleared gate took (spec
    `2026-09-26-dynamic-brainstorm-question-rounds-design.md` §3.B).

    `rounds` is `Literal[1, 2]`, so a round 3 is unrepresentable by design —
    there is no value this field can hold that means "three rounds happened".
    `trigger`/`reason` are required when `rounds: 2` (the second round must
    explain itself) and forbidden when `rounds: 1` (the default needs no
    justification)."""

    rounds: Literal[1, 2] = 1
    trigger: Literal["design-risk", "operator-request", "answer-reopened-scope"] | None = None
    reason: StrictStr | None = None

    @model_validator(mode="after")
    def _round_two_explains_itself(self) -> QuestionRounds:
        if self.rounds == 2:
            if self.trigger is None:
                raise ValueError("questions.trigger is required when rounds: 2")
            if not (self.reason or "").strip():
                raise ValueError("questions.reason is required when rounds: 2")
        else:
            if self.trigger is not None:
                raise ValueError("questions.trigger is only for rounds: 2")
            if self.reason is not None:
                raise ValueError("questions.reason is only for rounds: 2")
        return self


class OwnedEdit(_Strict):
    before: StrictStr
    after: StrictStr


class StepRecord(_Strict):
    """The §5.C.1 record. Every section is optional; which ones a step may
    carry is `allowed_sections`' business, not the model's."""

    schema_version: int = RECORD_SCHEMA_VERSION
    ticket: StrictStr | None = None
    edits: dict[StrictStr, OwnedEdit] = {}
    followup: Followup | None = None
    run: StrictStr | None = None
    step: StrictStr | None = None
    item: StrictStr | None = None
    outcome: Outcome | None = None
    shape: StrictStr | None = None
    """The workflow shape this run continues on (spec
    `2026-09-29-fr-goal-light-path-design.md` §A, R1). Only the run's first
    step may carry it; `apply_record` rebinds the cursor onto the named shape
    when it begins with that same step. Same-shape is a no-op."""
    no_questions: bool = False
    """`fr run resolve --no-questions`: clear the step's operator gate WITHOUT
    having asked the operator — the explicit, recorded bypass (needs `reason`)."""
    reason: StrictStr | None = None
    """`--reason`: why no operator decision was needed (with `no_questions`)."""
    questions: QuestionRounds | None = None
    """`questions: {rounds, trigger, reason}` (spec
    `2026-09-26-dynamic-brainstorm-question-rounds-design.md` §3.B): how many
    operator question rounds this gate's resolve took. Absent means one round.
    Mutually exclusive with `no_questions` — a gate is either cleared by
    asking, or explicitly cleared without asking."""
    ticks: tuple[StrictStr | TickItem, ...] = ()
    complete: CompleteItem | None = None
    refactor: dict[StrictStr, StrictStr] = {}
    journal: tuple[JournalItem, ...] = ()
    resolves: tuple[Resolution, ...] = ()
    acceptance: tuple[AcceptanceEntry, ...] = ()
    visual: tuple[VisualEvidence, ...] = ()
    """Per-row visual evidence for this step (spec 2026-09-28-ui-visual-
    evidence-design.md §B): which screenshots were taken and what each shows.
    Sits in the `evidence` section group, like `evidence`/`emitted`."""
    emitted: dict[StrictStr, StrictStr] = {}
    evidence: dict[StrictStr, StrictStr] = {}

    @model_validator(mode="after")
    def _ids_are_shaped(self) -> StepRecord:
        if self.schema_version != RECORD_SCHEMA_VERSION:
            raise ValueError(
                f"schema_version {self.schema_version} — this fr reads record "
                f"version {RECORD_SCHEMA_VERSION}"
            )
        if self.questions is not None and self.no_questions:
            raise ValueError("questions and no_questions are mutually exclusive")
        for tick in self.ticks:
            if isinstance(tick, str) and not _TICK_ID_RE.match(tick):
                raise ValueError(f"tick id must look like P<n>.T<m>.S<k>, got {tick!r}")
        for task in self.refactor:
            if not _TASK_ID_RE.match(task):
                raise ValueError(f"refactor key must be a task id P<n>.T<m>, got {task!r}")
            if not self.refactor[task].strip():
                raise ValueError(f"refactor reason for {task} is empty")
        return self

    def tick_items(self) -> list[TickItem]:
        return [TickItem(id=t) if isinstance(t, str) else t for t in self.ticks]


# `ticks` and `complete` are one section for the manifest's purposes: both are
# plan state, both need `plan:ticks`.
_SECTION_FIELDS: dict[str, tuple[str, ...]] = {
    "ticks": ("ticks", "complete"),
    "refactor": ("refactor",),
    "journal": ("journal",),
    "resolves": ("resolves",),
    "acceptance": ("acceptance",),
    "outcome": ("outcome", "no_questions", "reason", "questions"),
    "evidence": ("evidence", "emitted", "visual"),
}


def present_sections(record: StepRecord) -> set[str]:
    """The sections this record actually fills — what `allowed_sections` is
    checked against. An empty section is not present."""
    out: set[str] = set()
    for section, fields in _SECTION_FIELDS.items():
        if any(getattr(record, f) not in (None, (), {}) for f in fields):
            out.add(section)
    return out


def allowed_sections(step: Any, group: Any = None) -> frozenset[str]:
    """The sections a record for `step` may carry (§5.C.2.1): read from the
    step's own `emits:`, falling back to its group's when it declares none —
    the same fallback `fr run resolve --emitted` uses."""
    emits = tuple(step.emits) or (tuple(group.emits) if group is not None else ())
    return frozenset(record_sections(emits)) | ALWAYS_RECORD_SECTIONS


def records_dir(repo_root: Path, run_id: str) -> Path:
    """The step-record directory of run *run_id*: beside its cursor, as the layout says."""
    from fr.artifacts.layout import layout_for

    return layout_for(repo_root).path("records", run_id)


def own_record(home: Path, record_file: Path) -> Path | None:
    """*record_file* as its path below the records directory *home*, with no `..` and no link
    in it (gh#2223): the one spelling every later check compares. None when it lies elsewhere,
    and for a record that is itself a link, whatever it points at."""
    real, folder = home.resolve(), record_file.parent.resolve()
    if record_file.name == ".." or not folder.is_relative_to(real):
        return None
    path = home / folder.relative_to(real) / record_file.name
    return None if path.is_symlink() else path


def record_path(repo_root: Path, run_id: str, step: str, item: str | None = None) -> Path:
    """`<run>.records/<step>[__<item>].yaml`, `/` in an item spelled `-`."""
    name = step if item is None else f"{step}__{item.replace('/', '-')}"
    return records_dir(repo_root, run_id) / f"{name}.yaml"


def _problems(e: ValidationError) -> str:
    parts = []
    for err in e.errors():
        loc = ".".join(str(p) for p in err["loc"]) or "record"
        parts.append(f"{loc}: {err['msg']}")
    return "; ".join(parts)


def parse_record(text: str, where: str = "record") -> StepRecord:
    """Parse and validate a record, or raise `RecordError` naming every problem."""
    try:
        from fr.yamlio import StrictLoader

        data = yaml.load(text, Loader=StrictLoader)  # noqa: S506
    except yaml.YAMLError as e:
        raise RecordError(f"{where}: not valid YAML: {e}") from e
    if data is None:
        data = {}
    if not isinstance(data, dict):
        raise RecordError(f"{where}: top level must be a mapping, got {type(data).__name__}")
    try:
        return StepRecord.model_validate(data)
    except ValidationError as e:
        raise RecordError(f"{where}: {_problems(e)}") from e


def load_record(path: Path) -> StepRecord:
    try:
        text = path.read_text()
    except OSError as e:
        raise RecordError(f"{path}: cannot read: {e}") from e
    return parse_record(text, str(path))


def _pin_ops() -> None:
    from typing import get_args

    from fr.acceptance.fragment import AMENDMENT_OPS

    assert get_args(AmendmentOp) == AMENDMENT_OPS


_pin_ops()

"""Journal entry schema, scope→path resolution, and serialize/parse.

Design rules mirror ``fr/types.py``:
  - ``frozen=True``    -- entries are immutable values.
  - ``extra="forbid"`` -- closed-world schema; an unknown field fails loud.

Storage format (Phase 1, task 3): each entry is one Markdown block introduced
by an HTML-comment delimiter carrying the machine header, e.g.::

    <!-- fr:journal kind=finding scope=plan id=f1 created=2026-07-22T10:00:00 phase=2 state=open -->
    ### f1 · finding · title
    body...

The comment keeps the header out of the rendered Markdown while remaining
deterministically parseable; the body below is what a human reads.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, get_args

from pydantic import BaseModel, ConfigDict, ValidationError, field_validator, model_validator

from fr.artifacts.layout import Layout, layout_for, repo_rel
from fr.artifacts.paths import KIND_DIRS
from fr.gates import GATES, read_old_gate
from fr.run.model import AnsweredBy
from fr.run.review_return import reviewer_id_grammars

JournalKind = Literal[
    "decision",
    "review",
    "discovery",
    "finding",
    "repro",
    "hypothesis",
    "ruled-out",
    "root-cause",
    # An action the operator OWES (spec 2026-10-11-debt-engine §E, R20): what,
    # why, how it is completed, and its owed key, as `key: value` body lines
    # (`owed_body`). It folds apart from findings — see `open_owed_ids`.
    # Journal kind 2: an fr that predates it cannot parse the entry at all.
    "owed",
    # One manual operation's recorded outcome (spec 2026-10-22-fr-ops §D, R7):
    # `key: value` body lines (`op_body`), folded latest-wins by `fr ops status`.
    # Written only by `fr ops`, never through a step record. Journal kind 3.
    "op",
    # A review lens a step added to the feature (spec 2026-11-12-review-lenses
    # R4, R5): header `lens=<id>` and, through a step record, `step=<step-id>`;
    # the title is the reason. Nothing resolves it. Journal kind 4.
    "lens",
]
# `epic` (journal kind 5, spec 2026-11-29-epics-architect R5): an epic's decisions log.
JournalScope = Literal["spec", "plan", "debug", "epic"]
FindingState = Literal["fixed", "refuted", "open"]
# The reviewer's classification of a finding it raised (spec 2026-09-24 §A).
ReviewScope = Literal["in", "out"]
_REVIEW_SCOPE_LABEL: dict[str, str] = {"in": "in scope", "out": "out of scope"}
# What the FOLD can say about a finding. Two of its states are carried by a
# TOKEN, never written as a `state=` value, because an older fr would reject an
# unknown value and fail to parse the whole journal:
#   - `deferred`     — an `open` resolution record carrying `tracked_by=`;
#   - `out-of-scope` — an `open` resolution record carrying `out_of_scope=true`.
# `parse_journal` projects tokens by name, so an older reader drops the token
# and reads the finding as still open — fail closed, and no journal stamp bump.
# The same rule retired `unconfirmed=true` and `delegated=true` (spec
# 2026-09-29-spec-is-the-contract §C): this fr ignores both tokens.
EffectiveFindingState = Literal["fixed", "refuted", "open", "deferred", "out-of-scope"]

# Where deferred work may be tracked: `#N`, `owner/repo#N`, or an http(s) URL.
# A reference, not prose — so a deferral always says where the work went.
TRACKED_BY_RE = re.compile(r"^(#\d+|[\w.-]+/[\w.-]+#\d+|https?://\S+)$")

# One owed item, one key (spec §A): a Test Plan step, a manual phase, a
# walk-owed row, or a labelled issue that carries no fr key. The key rides in
# an issue's `<!-- fr-owed:<key> -->` marker, so it is never free text: no
# spaces, no `-->`, and no leading `-` (it can reach an argv).
OWED_KEY_RE = re.compile(
    r"^(spec:[\w.][\w.-]*#step\d+|plan:[\w.][\w.-]*#p\d+|row:[\w.][\w.-]*"
    r"|issue:[\w.][\w.-]*/[\w.-]+#\d+)$"
)
STEP_OUTCOME_RE = re.compile(r"^test-plan-step-(\d+)(?:-\d+)?$")
"""The id `fr closeout outcome` gives the outcome of Test Plan step <n>."""
OWED_FIELDS = ("what", "why", "how", "owed_key")
"""The body lines an `owed` entry carries, in this order (spec §E)."""

OP_BINDING_KEYS = ("head", "text", "harness", "model")
"""What a proof or an attestation of an op that names rows is bound to (spec
2026-12-batch-premerge-ops-coverage R11, R15): the PR head it was made on, the digest of the
op's definition, and who walked its rows. Journal kind 8."""
OP_BODY_KEYS = ("op", "result", "identity", "reason", "phase", "attested_by", *OP_BINDING_KEYS)
"""The body lines an `op` entry may carry, in this order (spec 2026-10-22-fr-ops
R7). The ONE key set: `op_body` writes it and `op_fields` folds it, so the writer
and the fold cannot disagree. Never secret material."""
OP_RESULTS = ("done", "na", "open", "failed", "attested", "proof")
"""The values `result:` takes (R7). `na` records an op `apply` found N/A by its
`na_if`; it closes the op only while the op carries `na_if`."""
# Entry kinds a journal stamped below the current version cannot hold: the write
# that appends one stamps the journal in the same write (`_at_current_stamp`).
_STAMPING_KINDS = frozenset({"owed", "op", "lens"})


def is_epic_material(entry: JournalEntry) -> bool:
    """Whether *entry* needs journal schema 5 (spec 2026-11-29-epics-architect R5): an
    epic-scope entry, or one carrying `supersedes=` or `imported=`. The one test the
    4 -> 5 hop, the structure validator and the stamping writer share."""
    return entry.scope == "epic" or entry.supersedes is not None or entry.imported is not None


JOURNALS_REL = Path(KIND_DIRS["journal"])
IMPLEMENTED_JOURNALS_REL = Path(KIND_DIRS["journal-archived"])

# Each scope gets its own subdirectory so a bare `ls journals/` tells you which
# journal is which at a glance (a debug-slug and a plan-slug can otherwise look
# identical). Mirrors the `specs/` + `plans/` split of the parent tree.
# Derived from `JournalScope` (a type-level vocabulary), so the scopes are listed once
# and no runtime literal re-enumerates artifact kinds (test_tripwire_artifact_kinds.py).
SCOPE_DIRS: dict[str, str] = {
    scope: scope if scope == "debug" else f"{scope}s" for scope in get_args(JournalScope)
}

# Specs are written `<YYYY-MM-DD-slug>-design.md`, but the spec-scope journal is
# keyed by the bare feature slug (`journals/specs/<slug>.md`). Own the suffix in
# one place so the archive sweep and any journal reader agree (#417).
_SPEC_FILENAME_SUFFIX = "-design"


def spec_journal_slug(spec_stem: str) -> str:
    """The spec-scope journal slug for a spec file's stem.

    A spec `2026-07-24-x-design.md` (stem `2026-07-24-x-design`) owns the
    journal `journals/specs/2026-07-24-x.md`, so strip a trailing ``-design``.
    A stem without the suffix (an older or hand-named spec) maps to itself, so
    the helper is safe to apply to every spec.
    """
    if spec_stem.endswith(_SPEC_FILENAME_SUFFIX):
        return spec_stem[: -len(_SPEC_FILENAME_SUFFIX)]
    return spec_stem


class JournalParseError(Exception):
    """Raised when a journal file cannot be parsed into entries."""

    file: Path | None = None
    """Which of a journal's files it is, when the message names it (`read_journal`)."""


class JournalEntry(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: JournalKind
    scope: JournalScope
    id: str
    created: str  # ISO 8601; kept as a string for round-trip stability
    phase: int | None = None
    title: str
    body: str = ""
    # Present ONLY on `finding` entries (fixed | refuted | open).
    state: FindingState | None = None
    # A RESOLUTION RECORD names the finding it speaks about (spec §3.G.1). The
    # journal is an audit log: `fr journal resolve` appends one of these rather
    # than rewriting the finding, because a finding mutated in place erases
    # that it was ever open. `effective_finding_states` folds them.
    resolves: str | None = None
    # A DEFERRAL: an `open` resolution record naming the issue that now carries
    # a finding that is valid but not this change's to fix. The fold reads it as
    # `deferred` (closed for the gate, never "refuted"). Header token
    # `tracked_by=`, appended last — ignored by an fr that predates it, exactly
    # as `resolves=` was (see test_a_header_token_this_fr_does_not_know_...).
    tracked_by: str | None = None
    # OUT OF SCOPE: an `open` resolution record saying the finding is true but
    # not caused by this change (spec 2026-09-24 §A). Folds to `out-of-scope`;
    # header token `out_of_scope=true`, serialized only when set.
    out_of_scope: bool = False
    # OPERATOR INPUT: a spec-scope `discovery` holding the operator's brief
    # verbatim (after redaction), stored at brainstorm for the record (spec
    # 2026-09-29-spec-is-the-contract §C, R3). Nothing after brainstorm reads
    # it. Header token `input=true`, serialized only when set, so an older fr
    # reads a plain discovery.
    input: bool = False
    # The REVIEWER's in/out tag, copied onto the finding when the orchestrator
    # journals it. Kept beside the fold's verdict so a finding the reviewer
    # called in-scope and the orchestrator moved out renders as reclassified.
    review_scope: ReviewScope | None = None
    # Who authorized this resolution — the run model's vocabulary, so a gate
    # and a journal can never disagree about what "operator" means. Required
    # (`operator`) on a `fixed` record that follows an effective out-of-scope:
    # see `unauthorized_fixes`.
    answered_by: AnsweredBy | None = None
    # FILED: an `open` resolution record naming the issue an `owed` entry was
    # filed as at archive (spec 2026-10-11-debt-engine §E). Still owed — the
    # fold reads it as open. Header token `filed_as=`, appended last.
    filed_as: str | None = None
    # The OWNER GATE on a `decision` (spec 2026-10-14 exit-gates R12): the role
    # that owns it (`gate=`) and the issues it narrows (`narrows=`, comma-
    # separated). With `decided_by=operator` the decision is the operator's;
    # without it, the agent's. A decision carrying `remainder_tracked_by=`
    # FILES the remainder of the narrowing with the same `narrows=` set (`fr
    # journal file`). Header tokens, serialized only when set, read by name.
    #
    # Why not `answered_by=` / `tracked_by=` (review p3-r1): a released fr
    # (<= 5.26) already KNOWS those two tokens and its validator refuses them
    # off a resolution record, so a decision carrying them would make the whole
    # journal unparseable to it. Token names no released fr knows are skipped
    # by its named projection, so the journal stamp does not move.
    gate: str | None = None
    narrows: tuple[str, ...] = ()
    decided_by: AnsweredBy | None = None
    remainder_tracked_by: str | None = None
    # A `lens` entry's lens id and, when it came through a step record, the step
    # that added it (fr stamps it from the record, never from the agent). Header
    # tokens `lens=` and `step=`, appended last, serialized only when set.
    lens: str | None = None
    step: str | None = None
    # An EPIC decision's provenance (journal kind 5, spec 2026-11-29-epics-architect
    # R5, R7): `supersedes=<entry id>` names the decision this one replaces, and
    # `imported=<scope>:<slug>#<entry id>` the entry in another journal it was copied
    # from (a copied decision was not answered here, so it may not claim
    # `decided_by=operator`). Header tokens, appended last, serialized only when set.
    supersedes: str | None = None
    imported: str | None = None
    # A FINDING THAT CAME BACK (journal kind 7, spec 2026-12-batch-review-convergence R16):
    # `same-as=<id>` names the earlier finding of the same journal this one is, returned
    # again by a review issued again. The fold counts the two as one finding with this one's
    # state (`superseded`). Header token `same-as`, appended last, serialized only when set.
    same_as: str | None = None

    @field_validator("title", "body")
    @classmethod
    def _no_embedded_header(cls, text: str) -> str:
        """Indent a line that opens like a journal header (a pasted entry). At the start of a
        line it would be read back as an entry of its own, with whatever id and operator claim
        it names. Here, because many writers append entries."""
        if _DELIM_PREFIX not in text:
            return text
        return "".join(
            f" {line}" if line.startswith(_DELIM_PREFIX) else line
            for line in text.splitlines(keepends=True)
        )

    @field_validator("gate", mode="before")
    @classmethod
    def _old_gate_name(cls, v: object) -> object:
        """An old gate name reads as its new one (spec 2026-12-09-gates-and-queue R29b)."""
        return read_old_gate(v) if isinstance(v, str) else v

    @model_validator(mode="after")
    def _one_kind_tokens(self) -> JournalEntry:
        """Tokens valid on one entry kind only (`input`, `lens`, `step`), from one table."""
        for token, (kind, scopes, why) in _ONE_KIND_TOKENS.items():
            if getattr(self, token) in (None, False):
                continue
            if self.kind != kind or (scopes is not None and self.scope not in scopes):
                raise ValueError(f"`{token}` is only valid on {why}")
        if self.supersedes is not None and (
            not self.supersedes
            or any(c.isspace() for c in self.supersedes)
            or self.supersedes == self.id
        ):
            raise ValueError(
                "`supersedes` must name another entry of this journal by its "
                f"whitespace-free id, got {self.supersedes!r}"
            )
        if self.imported is not None and not IMPORTED_RE.match(self.imported):
            raise ValueError(
                "`imported` must be <scope>:<slug>#<entry id> with a scope of "
                f"{', '.join(get_args(JournalScope))}, got {self.imported!r}"
            )
        if self.imported is not None and self.decided_by is not None:
            raise ValueError(
                "`imported` and `decided_by` are exclusive: a decision copied from another "
                "journal was not answered here, so it says where it came from instead"
            )
        if self.kind == "lens":
            from fr.lenses.model import LENS_ID_RE

            if self.lens is None:
                raise ValueError("a `lens` entry names its lens (`lens=<id>`)")
            if not LENS_ID_RE.match(self.lens):
                raise ValueError(f"lens id {self.lens!r} must match {LENS_ID_RE.pattern}")
            if not self.title.strip():
                raise ValueError("a `lens` entry's title is the reason, and it is empty")
            if self.step is not None and (not self.step or any(c.isspace() for c in self.step)):
                raise ValueError(f"`step` must be a whitespace-free step id, got {self.step!r}")
        return self

    @model_validator(mode="after")
    def _finding_state_coupling(self) -> JournalEntry:
        if self.kind == "finding" and self.state is None:
            raise ValueError("a `finding` entry requires a `state` (fixed|refuted|open)")
        if self.kind != "finding" and self.state is not None:
            raise ValueError(f"`state` is only valid on `finding` entries, not `{self.kind}`")
        if self.resolves is not None:
            if self.kind != "finding":
                raise ValueError(
                    f"`resolves` is only valid on `finding` entries, not `{self.kind}` "
                    "— a resolution record carries the state it resolves the finding to"
                )
            if any(c.isspace() for c in self.resolves) or not self.resolves:
                raise ValueError(
                    f"`resolves` must be a non-empty whitespace-free journal id, "
                    f"got {self.resolves!r}"
                )
            if self.resolves == self.id:
                raise ValueError(
                    f"entry `{self.id}` cannot resolve itself — a resolution record is a "
                    "SEPARATE entry naming the finding it closes"
                )
        if self.gate is not None or self.narrows:
            if self.kind != "decision":
                raise ValueError(
                    "`gate` and `narrows` are only valid on a `decision` — they record "
                    "who owns it and which issues it narrows"
                )
            if self.gate is not None and self.gate not in GATES:
                raise ValueError(
                    f"`gate` must be one of {', '.join(sorted(GATES))}, got {self.gate!r}"
                )
            for ref in self.narrows:
                if not (ref.isascii() and ref.isprintable() and TRACKED_BY_RE.match(ref)):
                    raise ValueError(
                        "`narrows` must name issues — `#N`, `owner/repo#N` or an http(s) "
                        f"URL — got {ref!r}"
                    )
        if (self.decided_by is not None or self.remainder_tracked_by is not None) and (
            self.kind != "decision"
        ):
            raise ValueError(
                "`decided_by` and `remainder_tracked_by` are only valid on a `decision`"
            )
        if self.remainder_tracked_by is not None:
            if not self.narrows:
                raise ValueError(
                    "`remainder_tracked_by` is only valid on a `decision` carrying "
                    "`narrows`: it says where the rest of the narrowed issues went"
                )
            if not (
                self.remainder_tracked_by.isascii()
                and self.remainder_tracked_by.isprintable()
                and TRACKED_BY_RE.match(self.remainder_tracked_by)
            ):
                raise ValueError(
                    "`remainder_tracked_by` must name an issue — `#N`, `owner/repo#N` or "
                    f"an http(s) URL — got {self.remainder_tracked_by!r}"
                )
        if self.tracked_by is not None:
            if self.resolves is None or self.state != "open":
                raise ValueError(
                    "`tracked_by` is only valid on an `open` resolution record (a "
                    "deferral): it says the finding is still real, and where it went"
                )
            if not TRACKED_BY_RE.match(self.tracked_by):
                raise ValueError(
                    "`tracked_by` must name an issue — `#N`, `owner/repo#N` or an "
                    f"http(s) URL — got {self.tracked_by!r}"
                )
        if self.filed_as is not None:
            if (
                self.resolves is None
                or self.state != "open"
                or self.tracked_by is not None
                or self.out_of_scope
            ):
                raise ValueError(
                    "`filed_as` is only valid on an `open` resolution record: it says "
                    "the owed action it names is still owed, and where it was filed"
                )
            if not (
                self.filed_as.isascii()
                and self.filed_as.isprintable()
                and TRACKED_BY_RE.match(self.filed_as)
            ):
                raise ValueError(
                    "`filed_as` must name an issue — `#N`, `owner/repo#N` or an "
                    f"http(s) URL — got {self.filed_as!r}"
                )
        if self.out_of_scope and (
            self.resolves is None or self.state != "open" or self.tracked_by is not None
        ):
            raise ValueError(
                "`out_of_scope` is only valid on an `open` resolution record that is not "
                "a deferral: it says the finding is true but not this change's"
            )
        if self.review_scope is not None and (self.kind != "finding" or self.resolves):
            raise ValueError(
                "`review_scope` is only valid on a `finding` entry that is not a "
                "resolution record — it is the reviewer's tag on what it raised"
            )
        if self.same_as is not None and (
            self.kind != "finding" or self.resolves or self.same_as == self.id
        ):
            raise ValueError(
                "`same_as` is only valid on a `finding` entry that is not a resolution record, "
                "and names an earlier finding, never itself"
            )
        if self.answered_by is not None and self.resolves is None:
            raise ValueError(
                "`answered_by` is only valid on a resolution record — it says who "
                "authorized moving the finding it names"
            )
        # The delimiter header is space-delimited `key=value` tokens, so an id
        # with whitespace would corrupt the round-trip (F3, review 2026-07-23).
        if not self.id or any(c.isspace() for c in self.id):
            raise ValueError(
                f"journal id must be a non-empty whitespace-free token, got {self.id!r}"
            )
        return self


_ONE_KIND_TOKENS: dict[str, tuple[str, tuple[str, ...] | None, str]] = {
    "input": (
        "discovery",
        ("spec", "epic"),
        "a spec- or epic-scope `discovery` entry: it holds the operator's input, which only "
        "a spec or an epic journal carries",
    ),
    "lens": ("lens", None, "a `lens` entry: it names the lens the entry adds"),
    "step": ("lens", None, "a `lens` entry: it names the step that added the lens"),
    "supersedes": (
        "decision",
        ("epic",),
        "an epic-scope `decision` entry: it names the epic decision this one replaces",
    ),
    "imported": (
        "decision",
        ("epic",),
        "an epic-scope `decision` entry: it names the journal entry the decision was copied from",
    ),
}
"""Token → (the one kind it is valid on, the scopes or `None` for any, the reason)."""

IMPORTED_RE = re.compile(
    rf"^({'|'.join(map(re.escape, get_args(JournalScope)))}):[\w.][\w.-]*#[^\s#]+$"
)
"""`imported=<scope>:<slug>#<entry id>` (spec 2026-11-29-epics-architect R5)."""


def journal_kinds(scope: str) -> tuple[str, str]:
    """The artifact kinds of a *scope*'s journal: the active one, then the archived one."""
    return f"journal-{SCOPE_DIRS[scope]}", f"journal-archived-{SCOPE_DIRS[scope]}"


def journal_path(repo_root: Path, scope: JournalScope, slug: str) -> Path:
    """Active journal path: ``docs/fr/journals/<scope-dir>/<slug>.md``.

    The scope names a subdirectory (``specs`` / ``plans`` / ``debug``) so the
    tree is glanceable and a debug-slug can never be mistaken for a plan-slug.
    An epic's is written below the epic root (spec 2026-12-09-epics-off-repo R2).
    """
    return layout_for(repo_root).path(journal_kinds(scope)[0], slug)


def archived_journal_path(repo_root: Path, scope: JournalScope, slug: str) -> Path:
    """Archived journal path (mirrors ``implemented/plans`` / ``implemented/specs``)."""
    return layout_for(repo_root).path(journal_kinds(scope)[1], slug)


def journal_files(
    repo_root: Path, scope: JournalScope, slug: str, *, layout: Layout | None = None
) -> list[Path]:
    """The files that hold a journal, in the order they are read, whether or not they are
    there. Under `repo` one: the live place, or the archived one when only that is there.
    Under quiet and stealth two: the feature's own, then what was recorded after it merged
    (R9 of spec 2026-12-12-fr-branch-layout), whichever feature of the repository that is. A
    name no feature has is a `SettingsError`, as a name two have is."""
    layout = layout if layout is not None else layout_for(repo_root, read_only=True)
    return layout.journal_parts(journal_kinds(scope)[0], slug)


def journal_write_path(repo_root: Path, scope: JournalScope, slug: str) -> Path:
    """Where an entry goes now: `journal_path`, and once the journal's feature merged, the part
    that is recorded after it (R5), since nothing else of a merged feature changes. What git
    alone can tell of a merge decides; whoever knows of a squash merge asks
    `fr.placement.ledger.own_merged` itself. The journal of another branch's feature that has
    not merged is refused: its own branch writes it."""
    from fr.placement.ledger import known_merged
    from fr.settings import SettingsError

    layout = layout_for(repo_root)
    kind = journal_kinds(scope)[0]
    path = layout.path(kind, slug)
    if scope == "epic" or layout.archives:
        return path
    home = layout.home_of(path)
    if home is None:
        return path
    if known_merged(repo_root, home.feature):
        if scope == "debug":
            raise SettingsError(
                f"{home.feature} has merged, and nothing is added to a debug journal after the "
                f"merge: write {slug!r} on a branch that starts from the merge, which has a "
                "feature of its own"
            )
        return layout.after_merge(home.feature, kind, slug)
    if home.feature not in layout.own_parts:
        raise SettingsError(
            f"the {scope} journal {slug!r} is {home.feature}'s, another branch's feature that "
            "has not merged: write it from that branch's workspace"
        )
    return path


def journal_read_rels(scope: JournalScope, slug: str) -> tuple[Path, Path]:
    """A journal's live and archived places below the artifact root of a `repo` checkout, read
    from none: what a reader of a commit (a PR head, the artifact pin) looks up below the root
    it reads."""
    active, archived = journal_kinds(scope)
    return Path(repo_rel(active, slug)), Path(repo_rel(archived, slug))


def resolve_journal_read_path(repo_root: Path, scope: JournalScope, slug: str) -> Path:
    """The first of `journal_files` that is there, else the first: for a reader of the journal
    of work under way, which has one file. A journal outlives its spec or plan, so a reader
    that may come after the merge reads every file (`journal_files`, `journal_text`)."""
    files = journal_files(repo_root, scope, slug)
    return next((f for f in files if f.exists()), files[0])


def journal_text(repo_root: Path, scope: JournalScope, slug: str) -> str | None:
    """The whole journal as one text, its parts in order; None when there is none. A part
    that cannot be read raises `OSError`."""
    texts = [f.read_text() for f in journal_files(repo_root, scope, slug) if f.is_file()]
    if not texts:
        return None
    joined = texts[0]
    for later in texts[1:]:  # each part opens with the journal's own header
        at = later.find(_DELIM_PREFIX)
        joined = joined.rstrip("\n") + "\n\n" + (later[at:] if at >= 0 else "")
    return joined


def entries_at(path: Path) -> list[JournalEntry]:
    """The entries of the journal file at *path*, read leniently: a path that is not a
    file, one that cannot be read and one that does not parse all hold no entries (the
    journal's own `fr journal check` and `fr validate artifacts` report a malformed
    file). A reader that must fail closed uses `resolve_journal_read_path` and
    `parse_journal` itself."""
    if not path.is_file():
        return []
    try:
        return parse_journal(path.read_text())
    except JournalParseError, OSError:
        return []


def journal_entries(repo_root: Path, scope: JournalScope, slug: str) -> list[JournalEntry]:
    """The entries of the *scope* journal *slug*, read leniently as `entries_at` says, from
    every file that holds it (`journal_files`)."""
    return [e for path in journal_files(repo_root, scope, slug) for e in entries_at(path)]


def journal_read_problem(repo_root: Path, scope: JournalScope, slug: str) -> str | None:
    """Why the *scope* journal *slug*, read as `journal_entries` reads it, holds
    no entries because it cannot be read (`<path>: <reason>`, the path relative to
    *repo_root*); None when it is absent or parses. Lets a lenient reader's caller say
    "journal unreadable" instead of "nothing recorded" (super-fr#1886)."""
    for path in journal_files(repo_root, scope, slug):
        if (problem := journal_file_problem(repo_root, path)) is not None:
            return problem
    return None


def read_journal(
    repo_root: Path, scope: JournalScope, slug: str
) -> tuple[list[JournalEntry], Path | None]:
    """The entries of a journal from every file that holds it, for a reader that fails closed:
    `JournalParseError` (naming the file) or `OSError`. The path is the
    file it goes on in (the last one that is there), None when the journal was never written."""
    entries: list[JournalEntry] = []
    there = [path for path in journal_files(repo_root, scope, slug) if path.exists()]
    for path in there:
        try:
            entries += parse_journal(path.read_text())
        except JournalParseError as e:
            shown: Path | str = path
            if path.is_relative_to(repo_root):
                shown = path.relative_to(repo_root)
            elif scope == "epic":  # it may be read from a copy, gone when the command ends
                shown = layout_for(repo_root, read_only=True).name_of(path)
            named = JournalParseError(f"{shown}: {e}")
            named.file = path
            raise named from e
    return entries, there[-1] if there else None


def journal_file_problem(repo_root: Path, path: Path) -> str | None:
    """Why the journal file at *path* cannot be read (`<path>: <reason>`); None when it is
    absent or parses."""
    if not path.is_file():
        return None
    try:
        parse_journal(path.read_text())
    except (JournalParseError, OSError) as exc:
        shown = path.relative_to(repo_root) if path.is_relative_to(repo_root) else path
        return f"{shown}: {exc}"
    return None


# --- serialization -------------------------------------------------------

_DELIM_PREFIX = "<!-- fr:journal "
_DELIM_SUFFIX = " -->"
# Header fields serialized into the delimiter comment, in a stable order.
# `resolves` is appended LAST so every journal written before phase 7 keeps
# the byte-for-byte header it already has; an fr that predates the field reads
# the token and ignores it (`parse_journal` names the fields it wants), so an
# older reader sees a resolution record as an ordinary fixed/refuted finding.
_HEADER_FIELDS = (
    "kind",
    "scope",
    "id",
    "created",
    "phase",
    "state",
    "resolves",
    "tracked_by",
    "out_of_scope",
    "review_scope",
    "answered_by",
    "input",
    "filed_as",
    "gate",
    "narrows",
    "decided_by",
    "remainder_tracked_by",
    "lens",
    "step",
    "supersedes",
    "imported",
    "same_as",
)
_TOKENS = {"same_as": "same-as"}
"""Header tokens spelled otherwise than their field."""


def serialize_entry(entry: JournalEntry) -> str:
    """Render one entry as a delimiter comment + a Markdown body block."""
    parts: list[str] = []
    for field in _HEADER_FIELDS:
        value = getattr(entry, field)
        if isinstance(value, tuple):  # `narrows`: comma-separated, only when set
            value = ",".join(value) or None
        # `False` is the default of a boolean token: omitting it keeps every
        # entry that does not set it byte-identical to what an older fr wrote.
        if value is None or value is False:
            continue
        parts.append(f"{_TOKENS.get(field, field)}={'true' if value is True else value}")
    header = _DELIM_PREFIX + " ".join(parts) + _DELIM_SUFFIX
    phase_bit = f" (phase {entry.phase})" if entry.phase is not None else ""
    state_bit = f" [{entry.state}]" if entry.state is not None else ""
    if entry.remainder_tracked_by is not None:
        state_bit = f" [filed → {entry.remainder_tracked_by}]"
    elif entry.tracked_by is not None:
        state_bit = f" [deferred → {entry.tracked_by}]"
    elif entry.filed_as is not None:
        state_bit = f" [filed → {entry.filed_as}]"
    elif entry.out_of_scope:
        state_bit = " [out-of-scope]"
    if entry.review_scope is not None:
        state_bit += f" (reviewer: {_REVIEW_SCOPE_LABEL[entry.review_scope]})"
    if entry.same_as is not None:
        state_bit += f" (same as {entry.same_as})"
    heading = f"### {entry.id} · {entry.kind}{state_bit} · {entry.title}{phase_bit}"
    body = entry.body.rstrip("\n")
    return f"{header}\n{heading}\n\n{body}\n" if body else f"{header}\n{heading}\n"


def _parse_header(line: str) -> dict[str, str]:
    inner = line[len(_DELIM_PREFIX) : -len(_DELIM_SUFFIX)].strip()
    fields: dict[str, str] = {}
    for token in inner.split(" "):
        if not token:
            continue
        key, sep, value = token.partition("=")
        if not sep:
            raise JournalParseError(f"malformed journal header token: {token!r}")
        fields[key] = value
    return fields


def parse_journal(text: str) -> list[JournalEntry]:
    """Parse a journal file body into entries, in file order.

    Content before the first delimiter (a title/preamble) is ignored, so a
    journal can carry a human header. A delimiter with an unparseable header
    raises ``JournalParseError``.
    """
    entries: list[JournalEntry] = []
    entry_ids: set[str] = set()
    lines = text.splitlines()
    i = 0
    n = len(lines)
    while i < n:
        line = lines[i]
        if not (line.startswith(_DELIM_PREFIX) and line.rstrip().endswith(_DELIM_SUFFIX)):
            i += 1
            continue
        fields = _parse_header(line.rstrip())
        # Body = the lines up to the next delimiter (or EOF), minus the
        # auto-generated `### ...` heading and surrounding blank lines.
        j = i + 1
        block: list[str] = []
        while j < n and not lines[j].startswith(_DELIM_PREFIX):
            block.append(lines[j])
            j += 1
        # Drop the heading line (first non-blank) and blank padding.
        while block and block[0].strip() == "":
            block.pop(0)
        if block and block[0].startswith("### "):
            block.pop(0)
        while block and block[0].strip() == "":
            block.pop(0)
        while block and block[-1].strip() == "":
            block.pop()
        # NAMED KEYS, NEVER `JournalEntry(**fields)` — this projection is
        # load-bearing, not style. `JournalEntry` is `extra="forbid"` (like
        # `RunState`), so splatting would make every future optional header
        # token a BREAKING change: an older fr would raise on a journal it used
        # to read. Because the fields are named here, an unknown token stays in
        # `fields` and never reaches the model, which is why a real fr 4.4.0
        # renders a journal full of `resolves=` records at exit 0 while the same
        # test against the run kind fails loudly. `test_journal_model.py::
        # test_a_header_token_this_fr_does_not_know_is_ignored_not_fatal` is the
        # guard; a refactor to `**fields` fails it immediately.
        try:
            entry = JournalEntry(
                kind=fields["kind"],  # type: ignore[arg-type]
                scope=fields["scope"],  # type: ignore[arg-type]
                id=fields["id"],
                created=fields["created"],
                phase=_phase_token(fields.get("phase")),
                title=_title_from_heading(text, fields["id"]),
                body="\n".join(block),
                state=fields.get("state"),  # type: ignore[arg-type]
                resolves=fields.get("resolves"),
                tracked_by=fields.get("tracked_by"),
                out_of_scope=fields.get("out_of_scope") == "true",
                review_scope=_review_scope_token(fields.get("review_scope")),
                answered_by=_answered_by_token(fields.get("answered_by")),
                input=fields.get("input") == "true",
                filed_as=fields.get("filed_as"),
                gate=_gate_token(fields.get("gate")),
                narrows=_narrows_token(fields.get("narrows")),
                decided_by=_answered_by_token(fields.get("decided_by")),
                remainder_tracked_by=fields.get("remainder_tracked_by"),
                lens=fields.get("lens"),
                step=fields.get("step"),
                supersedes=fields.get("supersedes"),
                imported=fields.get("imported"),
                same_as=fields.get("same-as"),
            )
            if entry.id in entry_ids:
                raise JournalParseError(f"duplicate journal entry id: {entry.id!r}")
            entry_ids.add(entry.id)
            entries.append(entry)
        except KeyError as e:
            raise JournalParseError(f"journal entry missing required field: {e}") from e
        except ValueError as e:
            # A hand edit bypasses the writers' checks, so a token invalid for
            # its entry (`input=` on a plan entry, `phase=two`, ...) reaches the
            # validator here; name the entry rather than let it escape raw (gh#763).
            raise JournalParseError(
                f"journal entry {fields.get('id', '?')!r}: {_validation_text(e)}"
            ) from e
        i = j
    return entries


def _phase_token(value: str | None) -> int | None:
    if value is None:
        return None
    if not value.isdigit():
        raise ValueError(f"`phase` must be a phase number, got {value!r}")
    return int(value)


def _narrows_token(value: str | None) -> tuple[str, ...]:
    """`narrows=a,b` as a tuple; an empty value is no narrowing. A ref that is
    not an issue reference is a parse error naming the entry: `narrows` feeds a
    refusal (R11), so dropping it would fail open."""
    return tuple(ref for ref in (value or "").split(",") if ref)


def _gate_token(value: str | None) -> str | None:
    """A `gate=` role this fr does not know (a newer vocabulary) reads as ABSENT,
    as `review_scope=` does: the token is a record, and one unknown role must not
    make the whole journal unparseable."""
    value = read_old_gate(value) if value is not None else None  # R29b
    return value if value in GATES else None


def _validation_text(e: ValueError) -> str:
    """The validator's own sentence(s), without pydantic's envelope."""
    if isinstance(e, ValidationError):
        return "; ".join(err["msg"].removeprefix("Value error, ") for err in e.errors())
    return str(e)


def _review_scope_token(value: str | None) -> ReviewScope | None:
    """A `review_scope=` value this fr does not know is dropped, not fatal: the
    tag is display-only, and one bad token must not make the whole journal (and
    every gate reading it) unparseable."""
    return "in" if value == "in" else "out" if value == "out" else None


def _answered_by_token(value: str | None) -> AnsweredBy | None:
    """An `answered_by=` value this fr does not know reads as ABSENT — which is
    the fail-closed direction: whatever it claims, it is not `operator`."""
    return "operator" if value == "operator" else "agent" if value == "agent" else None


def journal_now() -> str:
    """The `created` stamp for a new entry: UTC, second precision, WITH its
    offset (`...+00:00`).

    Every journal writer calls this. A naive stamp loses the writer's zone, and
    the reader can only assume its own: a review written in a UTC container
    and read on a UTC+9 host lands nine hours early (super-fr#625). The offset
    is not a shape change, because `created` is a string and every released
    reader already parses an aware value.
    """
    import datetime as _dt

    return _dt.datetime.now(_dt.UTC).replace(microsecond=0).isoformat()


def journal_stamp_as_utc(created: str) -> str:
    """A journal `created` stamp as an aware UTC ISO string.

    Stamps from `journal_now` carry their offset and convert exactly. Older
    stamps are naive LOCAL wall-clock time. Those are read in THIS process's
    zone, which is the best guess left and is correct only when the writer
    shared it. `fr.run.telemetry.parse_timestamp` would read them as UTC
    instead, so a record written at 21:00 in UTC+3 would open a question
    window three hours late. An unparseable stamp is returned unchanged, so
    the reader reports it as unreadable rather than guessing.
    """
    import datetime as _dt

    try:
        parsed = _dt.datetime.fromisoformat(created)
    except ValueError:
        return created
    return parsed.astimezone(_dt.UTC).isoformat()


def _title_from_heading(text: str, entry_id: str) -> str:
    """Recover an entry's title from its ``### <id> · <kind>[ ...] · <title>`` heading."""
    for line in text.splitlines():
        if line.startswith(f"### {entry_id} · "):
            # title is the segment after the last ' · ', minus any trailing
            # ` (phase N)` suffix the serializer appended.
            title = line.split(" · ", 2)[-1]
            if title.endswith(")") and " (phase " in title:
                title = title[: title.rindex(" (phase ")]
            return title
    return ""


# --- effective finding state (the fold) ----------------------------------


def _record_state(e: JournalEntry) -> EffectiveFindingState | None:
    """What one resolution record says about the finding it names: the token
    carried states first (they are written as `state=open`), then `state`."""
    if e.tracked_by is not None:
        return "deferred"
    if e.out_of_scope:
        return "out-of-scope"
    return e.state


def effective_finding_states(entries: list[JournalEntry]) -> dict[str, EffectiveFindingState]:
    """Each finding id → the state its LAST record gives it (spec §3.G.1).

    A *record* for a finding is either the finding entry itself or a later
    resolution record naming it through `resolves`. Entries arrive in file
    order, which for an append-only journal is chronological, so the fold is a
    left-to-right overwrite: resolved, then re-opened by a later record, reads
    open again.

    A record carrying `resolves` speaks about the finding it names and NOT
    about itself — otherwise resolving one finding would open a new one — so it
    never contributes its own id to the map. A record naming an id that has no
    entry still folds (a hand-spliced journal must not crash the gate);
    `fr journal resolve` refuses to write one.

    A journal with no resolution records — every journal written before this
    existed — folds to exactly each finding's own `state`.

    A deferral (an `open` record with `tracked_by`) folds to `deferred`: not
    open, so the gate passes; not fixed or refuted, so nothing claims the work
    was done or the finding was wrong. A later record still wins.
    An out-of-scope record (an `open` record with `out_of_scope`) folds to
    `out-of-scope` the same way, and for the same reasons.
    """
    return _fold(entries)[0]


def finding_states_and_reopens(
    entries: list[JournalEntry],
) -> tuple[dict[str, EffectiveFindingState], list[str]]:
    """`(effective states, ids re-opened along the way)` from the ONE fold: a
    finding is re-opened when a record says `open` for a finding whose
    effective state at that point was closed (fixed, refuted, deferred or
    out-of-scope). In first-reopen order, each id once."""
    fold = _fold_full(entries)
    return fold.states, fold.reopened


def _fold(
    entries: list[JournalEntry],
) -> tuple[dict[str, EffectiveFindingState], list[str]]:
    fold = _fold_full(entries)
    return fold.states, fold.flagged


@dataclass(frozen=True)
class _Fold:
    """What the ONE walk learns: each finding's effective state, the
    unauthorized fixes, the re-opened ids, whether the last record that set
    `out-of-scope` carried the operator, each finding's reviewer tag, and the
    finding ids in first-appearance order."""

    states: dict[str, EffectiveFindingState]
    flagged: list[str]
    reopened: list[str]
    out_by_operator: dict[str, bool]
    review_scope: dict[str, ReviewScope | None]
    order: list[str]


def _fold_full(entries: list[JournalEntry]) -> _Fold:
    """The ONE walk over a journal's finding records: (effective states,
    unauthorized fixes, ...). Every public reader is a projection of it, so the
    state a gate sees and the guard on how it got there cannot disagree about
    which record came last. Every write path lands here equally — `fr journal
    resolve`, `fr journal add --resolves`, or a hand edit.
    """
    states: dict[str, EffectiveFindingState] = {}
    flagged: dict[str, None] = {}  # insertion-ordered set
    reopened: dict[str, None] = {}
    out_by_operator: dict[str, bool] = {}
    review_scope: dict[str, ReviewScope | None] = {}
    order: dict[str, None] = {}
    for e in entries:
        if e.resolves is None:
            if e.kind == "finding" and e.state is not None:
                states[e.id] = e.state
                review_scope.setdefault(e.id, e.review_scope)
                order.setdefault(e.id, None)
            continue
        fid = e.resolves
        new = _record_state(e)
        if new is None:
            continue
        order.setdefault(fid, None)
        if new != "fixed" or e.answered_by == "operator":
            flagged.pop(fid, None)
        elif states.get(fid) == "out-of-scope":
            flagged[fid] = None
        if new == "open" and states.get(fid, "open") != "open":
            reopened[fid] = None
        if new == "out-of-scope":
            out_by_operator[fid] = e.answered_by == "operator"
        states[fid] = new
    for old, newest in superseded(entries).items():
        if newest in states:
            states[old] = states[newest]
            out_by_operator[old] = out_by_operator.get(newest, False)
    return _Fold(
        states=states,
        flagged=list(flagged),
        reopened=list(reopened),
        out_by_operator=out_by_operator,
        review_scope=review_scope,
        order=list(order),
    )


def superseded(entries: list[JournalEntry]) -> dict[str, str]:
    """Each finding a later finding came back as (`same-as`), mapped to the newest one of its
    line, through a chain of links (spec 2026-12-batch-review-convergence R16): fr counts them
    as ONE finding, with the newest one's state, and every reader that lists or files findings
    one by one shows and files only the newest. A link to no finding of this journal, to a
    later one, or in a ring is no link (`fr.run.review_lineage` refuses writing one)."""
    order = {e.id: i for i, e in enumerate(entries) if e.kind == "finding" and e.resolves is None}
    later: dict[str, str] = {}
    for e in entries:
        old = e.same_as
        if old is not None and old in order and order[old] < order.get(e.id, -1):
            later[old] = e.id  # the last link to a finding wins
    ends: dict[str, str] = {}
    for old in later:
        newest, seen = old, {old}
        while newest in later and later[newest] not in seen:
            newest = later[newest]
            seen.add(newest)
        ends[old] = newest
    return ends


def unauthorized_fixes(entries: list[JournalEntry]) -> list[str]:
    """Findings claimed `fixed` out of an effective `out-of-scope` without the
    operator, in the order the claim was made (spec 2026-09-24 §A).

    Out-of-scope says the orchestrator judged the work not this change's;
    fixing it anyway puts that work back into the change — the scope ratchet
    the state exists to stop — so only the operator may. The rule sits in the
    FOLD, not the write path, because two verbs write resolution records
    (`fr journal resolve` and `fr journal add --resolves`) and a hand edit is a
    third; `fr journal check` and the review-phase findings gate both read it.

    The journal is append-only, so an unauthorized fix is cured by a later
    `fixed` record carrying `answered_by=operator`, and cleared by any record
    that moves the finding off `fixed`.
    """
    return _fold(entries)[1]


def _reviewer_returned(fid: str) -> bool:
    """Is `fid` in a reviewer's grammar (phase, debug, spec — its frozen legacy
    spelling too — or lens)? The patterns are read from the one list,
    `fr.run.review_return.reviewer_id_grammars`, never re-spelled."""
    return any(rx.match(fid) is not None for rx in reviewer_id_grammars())


def runs_own_finding(fid: str, review_scope: str | None) -> bool:
    """Is finding `fid` this run's to fix: a reviewer tagged it `in`, or the run wrote it
    itself (an id outside every reviewer grammar)?"""
    return review_scope == "in" or not _reviewer_returned(fid)


def leftover_ids(entries: list[JournalEntry]) -> list[str]:
    """The run's own LEFTOVERS, in first-appearance order (spec
    2026-12-01-run-leftovers-phase R1): findings whose effective state is
    `out-of-scope`, whose last out-of-scope record does not carry
    `answered_by=operator`, and which the reviewer tagged `in` or the run
    authored (an id outside every reviewer grammar). A reviewer-grammar id
    tagged `out` is a true out-of-scope finding, not a leftover.

    THE one definition: journal-check, deliver and both filers read it."""
    fold = _fold_full(entries)
    gone = superseded(entries)
    return [
        fid
        for fid in fold.order
        if fid not in gone
        and fold.states.get(fid) == "out-of-scope"
        and not fold.out_by_operator.get(fid, False)
        and runs_own_finding(fid, fold.review_scope.get(fid))
    ]


MARKED_PREFIX = "review-rounds-"
"""The id of the decision fr writes for findings the operator had marked at a review's limit
of rounds: the request he answered (spec 2026-12-batch-review-convergence R8). Reserved: only
the review's return writes it (`fr.run.review_limit.marking_entries`)."""


def known_open_defects(entries: list[JournalEntry]) -> list[str]:
    """The findings the operator marked as follow-ups at a review's limit of rounds, in
    first-appearance order: named by such a decision, one `- <id>` line each, and still out
    of scope by his answer. `deliver` does not ask for them to be filed, the PR body lists
    them, and close-out files each. A finding that came back as a later one (`superseded`) is
    the later one."""
    named = {
        line.removeprefix("- ").strip()
        for e in entries
        if e.kind == "decision" and e.id.startswith(MARKED_PREFIX) and e.decided_by == "operator"
        for line in e.body.splitlines()
        if line.startswith("- ")
    }
    if not named:
        return []
    fold = _fold_full(entries)
    gone = superseded(entries)
    named |= {gone[fid] for fid in named if fid in gone}
    return [
        fid
        for fid in fold.order
        if fid in named
        and fid not in gone
        and fold.states.get(fid) == "out-of-scope"
        and fold.out_by_operator.get(fid, False)
    ]


def open_finding_ids(entries: list[JournalEntry]) -> list[str]:
    """Findings whose EFFECTIVE state is open, in first-appearance order.

    First-appearance, not resolution order, so the gate's message stays stable
    as records accumulate.
    """
    states = effective_finding_states(entries)
    owed = _owed_ids(entries)
    ordered: list[str] = []
    seen: set[str] = set(superseded(entries))  # each line of findings counts once, as its newest
    for e in entries:
        if e.kind != "finding":
            continue
        fid = e.resolves if e.resolves is not None else e.id
        if fid in seen or fid in owed:
            continue
        seen.add(fid)
        if states.get(fid) == "open":
            ordered.append(fid)
    return ordered


def _owed_ids(entries: list[JournalEntry]) -> set[str]:
    return {e.id for e in entries if e.kind == "owed"}


def open_owed_ids(entries: list[JournalEntry]) -> list[str]:
    """`owed` entries still owed, in file order (spec §E, R20).

    The sibling of `open_finding_ids`, over the SAME fold: a resolution record
    naming an owed entry speaks about it exactly as one naming a finding does,
    so `fixed` (discharged) closes it and an `open` record carrying `filed_as`
    leaves it owed. An owed entry no record names is owed. A Test Plan step owed
    more than once is owed once, by its latest entry (`owed_superseded`).
    """
    states = effective_finding_states(entries)
    superseded = owed_superseded(entries)
    return [
        e.id
        for e in entries
        if e.kind == "owed"
        and e.resolves is None
        and e.id not in superseded
        and states.get(e.id, "open") == "open"
    ]


def owed_steps(entries: list[JournalEntry]) -> dict[str, int | str]:
    """Owed id -> the Test Plan step it is owed for: the number an outcome's id gives
    (`test-plan-step-<n>`, whatever name of the spec its key holds, for a spec may be renamed),
    also for another entry with the key of such an outcome; else its own
    `spec:<slug>#step<n>` key. An owed row, phase or issue is of no step."""
    owed = [(e.id, owed_key(e)) for e in entries if e.kind == "owed" and e.resolves is None]
    numbers = {eid: int(m[1]) for eid, _ in owed if (m := STEP_OUTCOME_RE.match(eid))}
    keyed = {eid: key for eid, key in owed if key is not None and key.startswith("spec:")}
    of_key = {keyed[eid]: n for eid, n in numbers.items() if eid in keyed}
    return {**{eid: of_key.get(key, key) for eid, key in keyed.items()}, **numbers}


def owed_superseded(entries: list[JournalEntry]) -> dict[str, str]:
    """Owed id -> the later owed entry of the same Test Plan step (`owed_steps`) that replaces
    it: the outcome of a step is recorded again, while two owed rows or issues with one key are
    two obligations."""
    steps = owed_steps(entries)
    latest: dict[int | str, str] = {}
    superseded: dict[str, str] = {}
    for e in entries:
        if e.resolves is not None or e.id not in steps:
            continue
        step = steps[e.id]
        if step in latest:
            superseded[latest[step]] = e.id
        latest[step] = e.id
    return superseded


def owed_latest(entries: list[JournalEntry], owed: str) -> str:
    """The latest owed entry of the Test Plan step that *owed* is for; itself when none
    replaced it."""
    superseded = owed_superseded(entries)
    while owed in superseded:
        owed = superseded[owed]
    return owed


def owed_filed_as(entries: list[JournalEntry]) -> dict[str, str]:
    """Owed id -> the issue that tracks it: the first of `owed_issues`."""
    return {eid: refs[0] for eid, refs in owed_issues(entries).items()}


def owed_issues(entries: list[JournalEntry]) -> dict[str, list[str]]:
    """Owed id -> the issues its discharge closes: the one its LAST `filed_as` record names,
    then those of the entries of its step it replaced, back to the last discharge. So a step
    that is owed again is not filed twice, and no issue of it is left open once it is
    discharged."""
    owed = _owed_ids(entries)
    refs: dict[str, str] = {}
    for e in entries:
        if e.resolves in owed and e.filed_as is not None:
            refs[e.resolves] = e.filed_as
    replaced = {later: earlier for earlier, later in owed_superseded(entries).items()}
    issues = {eid: [ref] for eid, ref in refs.items()}
    for i, e in enumerate(entries):
        earlier = replaced.get(e.id) if e.kind == "owed" and e.resolves is None else None
        if earlier is None or earlier not in issues:
            continue
        if effective_finding_states(entries[:i]).get(earlier, "open") == "open":
            issues[e.id] = list(dict.fromkeys([*issues.get(e.id, []), *issues[earlier]]))
    return issues


def owed_body(*, what: str, why: str, how: str, key: str) -> str:
    """The body of an `owed` entry — one `key: value` line per field. Raises
    `ValueError` on a key that is not one of the four owed-key shapes."""
    if not OWED_KEY_RE.match(key):
        raise ValueError(
            f"owed key {key!r} is not spec:<slug>#step<n>, plan:<name>#p<n>, row:<id> "
            "or issue:<owner/repo#n>"
        )
    values = {"what": what, "why": why, "how": how, "owed_key": key}
    return "\n".join(f"{name}: {' '.join(values[name].split())}" for name in OWED_FIELDS)


def owed_fields(entry: JournalEntry) -> dict[str, str]:
    """The `owed_body` fields of an entry (missing ones absent)."""
    found: dict[str, str] = {}
    for line in entry.body.splitlines():
        name, sep, value = line.partition(": ")
        if sep and name in OWED_FIELDS and name not in found:
            found[name] = value.strip()
    return found


def owed_key(entry: JournalEntry) -> str | None:
    """The entry's owed key when it is well-formed, else `None`."""
    key = owed_fields(entry).get("owed_key")
    return key if key and OWED_KEY_RE.match(key) else None


def op_body(**values: str | None) -> str:
    """The body of an `op` entry — one `key: value` line per given key, in
    `OP_BODY_KEYS` order. Raises `ValueError` on an unknown key, a missing `op`
    or `result`, an unknown result, or a value spanning lines."""
    unknown = sorted(set(values) - set(OP_BODY_KEYS))
    if unknown:
        raise ValueError(f"unknown op body key(s): {', '.join(unknown)}")
    if not values.get("op"):
        raise ValueError("an op entry names its `op`")
    if values.get("result") not in OP_RESULTS:
        raise ValueError(
            f"op result {values.get('result')!r} is not one of {', '.join(OP_RESULTS)}"
        )
    lines = []
    for name in OP_BODY_KEYS:
        value = values.get(name)
        if value is None:
            continue
        if "\n" in value or "\r" in value:
            raise ValueError(f"op body `{name}` must be one line")
        lines.append(f"{name}: {value.strip()}")
    return "\n".join(lines)


def op_fields(entry: JournalEntry) -> dict[str, str]:
    """The `op_body` fields of an entry (missing ones absent, first one wins)."""
    found: dict[str, str] = {}
    for line in entry.body.splitlines():
        name, sep, value = line.partition(": ")
        if sep and name in OP_BODY_KEYS and name not in found:
            found[name] = value.strip()
    return found


def phase_finding_states(
    entries: list[JournalEntry], phase: int
) -> dict[str, EffectiveFindingState]:
    """Every finding FILED AGAINST `phase` -> its effective state, in
    first-appearance order.

    The phase is the ORIGINAL entry's, never a resolution record's: a record
    speaks about the finding it names, and `fr journal resolve` does not ask
    for a phase. The state is the same fold `fr journal check` gates on
    (`effective_finding_states`), so `fr run resolve`'s `findings` obligation
    and the end-of-run gate cannot disagree about what "open" means — one rule,
    two moments.

    A finding filed with no phase (`--global`) belongs to no review, so it is
    in no phase's map. It stays `fr journal check`'s business.
    """
    states = effective_finding_states(entries)
    return {
        e.id: states[e.id]
        for e in entries
        if e.kind == "finding" and e.resolves is None and e.phase == phase and e.id in states
    }


def append_journal_entry(path: Path, slug: str, entry: JournalEntry) -> None:
    """The ONE writer — `fr journal add`, `fr journal resolve`, and any test
    fixture built through `fr.test_support.build_plan_journal` all land here,
    so none of them can disagree about separators, the file header, or the
    serialized shape. A test fixture built by calling this (rather than
    formatting Markdown by hand) is a CAPTURE of the real serializer's
    output, not a guess that can drift from it."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(appended_journal_text(path.read_text() if path.exists() else None, slug, entry))


def appended_journal_text(prior: str | None, slug: str, entry: JournalEntry) -> str:
    """The text a journal holds after `entry` is appended to `prior` (`None`
    = no file yet) — the in-memory half of `append_journal_entry`, which the
    step-record engine uses to build every write before any byte moves."""
    block = serialize_entry(entry)
    if prior is None:
        return f"{journal_header(slug)}\n{block}"
    # An owner gate (`gate=`) stamps too (gates-and-queue review p2-r3): a released fr reads
    # `gate=ops-post` as no owner gate at all, so the write must say the journal is past it.
    if (
        entry.kind in _STAMPING_KINDS
        or is_epic_material(entry)
        or entry.gate is not None
        or entry.same_as is not None
    ):
        prior = _at_current_stamp(prior)
    sep = "" if prior.endswith("\n\n") else ("\n" if prior.endswith("\n") else "\n\n")
    return prior + sep + block


def _at_current_stamp(text: str) -> str:
    """`text` stamped at the journal kind's current version when it is stamped
    below it (review p3-r7): an `owed` entry needs journal schema 2 and an `op`
    entry schema 3, and an archived journal is never migrated, so the write that
    adds one stamps it — in the same write, never a second one."""
    from fr.artifacts.registry import (
        _journal_stamp_line,
        _journal_stamp_match,
        artifact_kind,
    )

    current = artifact_kind("journal").current_version
    m = _journal_stamp_match(text)
    if m is not None:
        if int(m.group(1)) >= current:
            return text
        stamped = text[: m.start()] + _journal_stamp_line(current) + text[m.end() :]
        return _gate_names_rewritten(stamped)
    return _gate_names_rewritten(_journal_stamp_line(current) + "\n" + text)


def _gate_names_rewritten(text: str) -> str:
    """*text*, already stamped, with the old gate name rewritten (gates-and-queue R29b): a
    stamp of 6 or more certifies a body with none. It runs after the stamp is written, so no
    offset taken before it is reused; the rewrite touches only header `gate=` tokens and
    the exit baseline, never the stamp line."""
    from fr.artifacts.gate_names import rewrite_journal

    return rewrite_journal(text)


def journal_header(slug: str) -> str:
    """A NEW journal's first lines: the stamp at the journal kind's current
    version, then the title. A journal fr creates is written for the fr that
    creates it — unstamped it would read as version 1 and be stale on arrival."""
    from fr.artifacts.registry import artifact_kind

    version = artifact_kind("journal").current_version
    return f"<!-- fr:journal-schema={version} -->\n# Journal: {slug}\n"


def resolution_record_id(finding_id: str, taken: set[str]) -> str:
    """`<finding>-resolved`, then `-2`, `-3`… — predictable, and never a
    duplicate id (which `fr validate artifacts` fails a journal for)."""
    base = f"{finding_id}-resolved"
    if base not in taken:
        return base
    n = 2
    while f"{base}-{n}" in taken:
        n += 1
    return f"{base}-{n}"


_CARRIED_OPEN = frozenset({"deferred", "out-of-scope"})
"""Resolution states written `state=open` plus a header token, so an older fr
reads the finding as open (fail closed) rather than failing to parse."""


def resolution_entry(
    *,
    target: JournalEntry,
    scope: JournalScope,
    taken: set[str],
    created: str,
    state: str,
    body: str,
    phase: int | None = None,
    tracked_by: str | None = None,
    answered_by: AnsweredBy | None = None,
    filed_as: str | None = None,
) -> JournalEntry:
    """The resolution record that closes `target` — THE one builder, used by
    the step-record engine (`fr journal resolve`, `resolves:`) and by `fr
    archive`'s write-back, so the two cannot drift. Raises `ValueError` when
    the combination is not a valid entry."""
    return JournalEntry(
        kind="finding",
        scope=scope,
        id=resolution_record_id(target.id, taken),
        created=created,
        phase=phase,
        title=f"resolves {target.id}: {target.title}",
        body=body,
        state="open" if state in _CARRIED_OPEN else state,  # type: ignore[arg-type]
        resolves=target.id,
        tracked_by=tracked_by,
        out_of_scope=state == "out-of-scope",
        answered_by=answered_by,
        filed_as=filed_as,
    )


def reviews_phase(entry: JournalEntry, phase: int) -> bool:
    """Is `entry` a recorded review OF `phase`? (spec §B)

    **The one predicate, and there must never be a second.** Two gates read
    it: gh#517's `fr journal check --require-reviews` (via `reviewed_phases`
    below, for a plan with no run cursor) and the evidence gate on
    `fr run resolve --state done` (for a plan that has one,
    2026-09-20-unit-record-unification §4.E). A second spelling of "reviewed"
    is how a `finding` comes to satisfy one gate and not the other — and then
    "review skipped" and "review passed clean" are the same state again, with
    extra steps, which is gh#430 verbatim.

    An entry "names" a phase only through `phase=N`: a `review` entry with no
    `phase` does not count toward ANY phase, and a non-`review` entry (a
    `finding`, even one tagged with the same `phase=N`) does not count either,
    however closely findings and reviews are related. This is deliberately
    narrower than "any activity happened during phase N" — this repo's own
    journals carry 5 unphased plan-scope `review` entries (spec §B, D2's
    evidence), predating the `--phase` convention; treating them as blanket
    cover would let one undated review satisfy every phase a plan ever grows,
    which is the exact hole these gates exist to close.
    """
    return entry.kind == "review" and entry.phase == phase


def reviewed_phases(entries: list[JournalEntry]) -> set[int]:
    """Phase numbers that already have a recorded review (spec §B).

    The fold of `reviews_phase` over `entries` — it holds no rule of its own,
    so the gate that asks "which phases are reviewed?" and the gate that asks
    "is THIS entry a review of phase N?" cannot answer differently.
    """
    return {e.phase for e in entries if e.phase is not None and reviews_phase(e, e.phase)}


def _handoff_line(entry: JournalEntry, effective_state: str | None = None) -> str:
    """One-line collapse of an entry: id, kind, state, title, phase.

    `effective_state` overrides the entry's OWN state for display. A journal is
    an append-only log, so each record correctly states what was true when it
    was written and `serialize_entry` must keep printing that — but a handoff
    reports CURRENT state, and a finding written `open` that a later record
    closed is not open now. Showing the entry's own field there tells a phase-6
    executor to chase ten bugs that no longer exist, which is the cost this
    whole bound exists to remove (super-fr#464). Defaults to the entry's own
    state so non-finding callers are unaffected.
    """
    state = entry.state if effective_state is None else effective_state
    state_bit = f" [{state}]" if state is not None else ""
    phase_bit = f" (phase {entry.phase})" if entry.phase is not None else " (unphased)"
    return f"- {entry.id} · {entry.kind}{state_bit} · {entry.title}{phase_bit}"


OP_TRUST_ID_RE = re.compile(r"^op-trust-(\d+)$")
"""The id of an `fr ops trust` decision (`fr.ops.trust`, spec 2026-10-22-fr-ops R19)."""


def _is_op_record(entry: JournalEntry) -> bool:
    """An `op` entry, or an `op-trust-<n>` decision (`fr.ops.trust`)."""
    return entry.kind == "op" or (entry.kind == "decision" and bool(OP_TRUST_ID_RE.match(entry.id)))


def compose_handoff(
    entries: list[JournalEntry],
    *,
    phase: int,
    scope: str,
    slug: str,
    depends_on: tuple[int, ...] = (),
) -> str:
    """Compose the curated executor handoff for `phase` from parsed `entries`.

    **State first, then dependency** — a three-way decision, in this order:

    1. a finding whose EFFECTIVE state is open renders in full, wherever it is
       tagged: it is actionable anywhere;
    2. any other finding — effectively `fixed` or `refuted` — collapses to one
       line, *regardless of phase*: no phase relationship makes a closed bug
       actionable again. A resolution record collapses with it, with ONE
       exception: a record that RE-OPENS its target renders in full, because
       there the "it is history" rationale is simply false and collapsing it
       drops the only text saying why the finding is live again;
    3. every non-finding kind (decisions, discoveries, reviews, and the
       debug-scope kinds) keeps the dependency rule: it renders in full when
       untagged or tagged to this phase or one it depends on, and collapses
       otherwise.

    Rule 2 running *ahead of* the dependency test is the bound. Before it, state
    only routed a finding into `## Open findings`; past that, `{phase,
    *depends_on}` decided, so a `fixed` finding on a dependency phase rendered
    in full — and real plans depend on their predecessors, so the old
    docstring's "a phase-10 executor stops re-reading 39 fixed findings in full"
    held only for the non-dependency ones. Measured on a real SEVEN-phase
    journal (the category breakdown is spec §5.A3; §2 has the size-by-phase
    table), that left 38,020 chars across 30 closed findings inside phase 6's
    83,132-char handoff, describing bugs that no longer existed — the measured
    saving is 34,022. Now a closed entry costs O(1) characters however long its
    body is.

    The collapsed line reports the entry's EFFECTIVE state, not the state its
    own record carries. The journal is an append-only log, so a record rightly
    says what was true when it was written; a handoff reports what is true now.

    Decisions and discoveries stay dependency-scoped deliberately: a decision is
    never "closed" — it still constrains the phase that depends on it — and a
    discovery is a trap paid for once. Only findings have a lifecycle that makes
    them historical, so only findings collapse on state.

    Handoff size still GROWS with phase number, and that is not a bug to fix
    later (spec §5.A3): what remains is decisions and discoveries a later phase
    genuinely needs, and dropping them is the one failure the handoff contract
    ("missing anything → STOP, do not guess") exists to prevent.

    Empty sections are omitted; the raw-render pointer is always present, so the
    full file is one command away.

    Pure — no I/O. `fr journal handoff` resolves the journal and the plan's
    `depends_on`, then calls this.
    """
    relevant = {phase, *depends_on}
    # EFFECTIVE state, not each entry's own: a finding resolved by a later
    # record has stopped being actionable, and re-showing it in full is the
    # noise the fold exists to remove. This is the same fold `fr journal check`
    # gates on (`open_finding_ids`) — deliberately reused rather than
    # reimplemented, so the handoff and the gate can never disagree about what
    # is still open. The collapsed line keeps id, title, state and phase, so the
    # handoff still says both what was found and what became of it.
    still_open = set(open_finding_ids(entries))
    # The FULL fold, not just its open subset: the collapsed line reports
    # effective state, and `refuted` must survive as `refuted`. Reading
    # `e.state` instead printed the record's own label, so a finding written
    # `refuted` and later closed by a `fixed` resolution record still read
    # `[refuted]` — the same defect the phase-2 review fixed in the
    # open->fixed direction, which only looked fixed because the fallback
    # happened to say `fixed`.
    effective = effective_finding_states(entries)
    open_findings: list[str] = []
    context: list[str] = []
    collapsed: list[str] = []
    for e in entries:
        section: list[str]
        if e.kind == "finding":
            # STATE first — this is the bound. An open finding is actionable
            # anywhere; any other finding (fixed, refuted, or a resolution
            # record) is history, and no phase relationship makes a closed bug
            # actionable again. `relevant` is never consulted for a finding.
            # A resolution record is history — UNLESS it re-opens. Re-opening
            # is a first-class CLI path (`fr journal add --resolves <id>
            # --state open`), and collapsing one drops the only text saying
            # why the finding is actionable again, while the original report
            # still renders in full labelled with its old state. So ask the
            # fold about the finding this entry SPEAKS FOR: its target when it
            # resolves one, itself otherwise. Still one fold, and still O(1)
            # for closed entries, because a re-opened finding is by definition
            # open.
            speaks_for = e.resolves if e.resolves is not None else e.id
            renders_full = speaks_for in still_open
            section = open_findings
        elif _is_op_record(e):
            # `fr ops` evidence and trust (spec 2026-10-22-fr-ops R7, R19): written
            # unphased, many per run, and machine state rather than context a phase
            # executor acts on — rendered in full they would land in every handoff.
            renders_full = False
            section = context
        else:
            # Dependency rule, deliberately unchanged: decisions and
            # discoveries are never "closed" and carry forward value.
            renders_full = e.phase is None or e.phase in relevant
            section = context
        if renders_full:
            section.append(serialize_entry(e))
        elif e.kind == "finding":
            # Display the EFFECTIVE state: this entry reached the collapse
            # branch, so the fold says it is closed whatever its own field
            # reads. Ask the fold, never the record.
            collapsed.append(_handoff_line(e, effective.get(e.id) or e.state))
        else:
            collapsed.append(_handoff_line(e))
    parts = [f"# Handoff (phase {phase})"]
    if open_findings:
        parts.append("## Open findings\n\n" + "\n".join(open_findings))
    if context:
        parts.append("## Relevant context\n\n" + "\n".join(context))
    if collapsed:
        parts.append("## Earlier history\n\n" + "\n".join(collapsed))
    parts.append(
        f"## Full journal\n\nRaw render: `fr journal render --scope {scope} --slug {slug}`"
    )
    return "\n\n".join(parts) + "\n"

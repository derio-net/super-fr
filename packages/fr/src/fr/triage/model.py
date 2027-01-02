"""Triage state: scope, state directory, and the two files (spec §3.B, §3.D).

`facts.json` is what `collect` read from the forge; `judgements.yaml` is the
agent's half. Both carry `schema: 1`, and a reader refuses any other value with
a message naming the file rather than guessing. Neither is an artifact kind:
they live under fr's cache root, never in a repo.

`Scope` is the ONE home of scope naming, and `state_dir` the one home of the
state directory, so the command and the directory can never disagree.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Annotated, Any, Final, Literal, NamedTuple

import yaml
from pydantic import (
    AfterValidator,
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    PrivateAttr,
    StrictBool,
    StrictInt,
    ValidationError,
    field_validator,
    model_serializer,
    model_validator,
)

from fr.config.space import PRODUCT_TRIAGE_STATE
from fr.epic.index import index_data
from fr.gates import PRE_MERGE_GATE, PRE_MERGE_NOT_WRITTEN, Gate, read_old_gate
from fr.isolation.types import _home
from fr.issue_relations import QualifiedIssue
from fr.triage.errors import NewerStateSchema, TriageError
from fr.triage.stage import Stage, derive_stage

# The version this fr WRITES for facts.json, on EVERY scope. 4 added the `group` scope kind
# (wave-driver §H), and since then every scope's file carries keys a schema-3 reader
# (closed-world) rejects: `viewer`, `judged_prs`, per-PR `author`/`cross_repo`, per-config
# `post_merge`/`pr_authors`, nullable `checks`. 5 is the same story for per-config `mirrors`
# (verification-strategies §G; `to_json` is a full `model_dump`, so every file carries it): a
# schema-4 reader would answer "invalid facts" where "re-run collect" is owed. (`export`, per
# config, was in the same position at 4; it is left as it is.) Stamping a file lower would
# turn that reader's "unsupported schema; re-run collect" into "invalid facts" (gh#885).
# 6 is the same story for per-config `post_merge_restart` and `idle_session_minutes`
# (driver-sessions §C): a schema-5 reader would answer "invalid facts" where "re-run collect"
# is owed. 7 adds per-issue `claims` (2026-10-06-triage-claims §3.H, R12): every file carries
# the key (`to_json` dumps it, `[]` included), which a closed-world schema-6 reader rejects, so
# the stamp moves for the same reason. 8 adds per-config `merge_method` (2026-10-07-cloud-triage
# §A): `to_json` dumps it, `null` included, which a closed-world schema-7 reader rejects; the
# same unreleased 8 adds the scope's `visibility` map (§B), `{}` included. 9 adds closed issues
# still labelled `fr:in-progress` and the skew fields (board-truth §B). 10 adds per-PR
# `labels` (2026-10-11-merge-train-safety §A): `to_json` dumps it, `null` included, which a
# closed-world schema-9 reader rejects; a file below 10 reads `labels` as None, which never
# approves. 3 to 9 still load, and the first collect upgrades them. Independent of
# JUDGEMENTS_SCHEMA.
# 11 adds per-issue `author` (debt-engine R14: only the workflow bot's or a trusted login's
# debt digest counts): `to_json` dumps it, `null` included, which a closed-world schema-10
# reader rejects; a file below 11 reads `author` as None, so its digests are untrusted.
# 12 adds (2026-10-14-exit-gates §D Facts) the labels of each unfinished batch's MERGED PR
# (the gate ledger: `PullRequest.labels`, until now open PRs only), the run cursor's
# position at an open batch PR's head (`PullRequest.cursor`, read through `gitseam`), and
# per-config `TriageConfig.exit` (R4): `to_json` dumps `cursor` and `exit`, `null`
# included, which a closed-world schema-11 reader rejects; a file below 12 reads both as
# None, so no batch reads as gated and no cursor position is known.
# 13 adds (2026-11-01-gate-backfill §I, R13) `gated_prs` (the merged PRs still holding a
# `gate:*` label, batch or not) and `gated_unread` (repos whose gate-labelled PRs could not
# be read): `to_json` dumps both, `[]` included, which a closed-world schema-12 reader
# rejects; a file below 13 reads both as `[]`, so no gate-labelled PR outside a batch shows.
# 14 adds (gh#1210) each `StaleInProgress`'s `claims` (the un-released markers that hold
# a closed issue, so `scope retire` can settle a retired scope's): `to_json` dumps it,
# `[]` included, which a closed-world schema-13 reader rejects; a file below 14 reads it
# as `[]`, so retire finds no closed issue to settle until the next collect.
# The stamp is spelled ONCE, here (gh#1300): the reads and `Facts.schema_` derive from
# it, and one test (`test_triage_model.py`) pins it. A bump edits this line and adds a
# comment above it; a schema below 3 stays unreadable.
# 15 adds (2026-11-17-triage-intake R1) `Issue.author_association` (OWNER, MEMBER, ...): the
# intake trust gate reads it, and `to_json` dumps it, `null` included, which a closed-world
# schema-14 reader rejects; a file below 15 reads it as None, so an outside author's issue is
# never admitted by it (the rule fails closed) and its body is withheld on the next collect.
# 16 adds (2026-11-19-wave-merge-queue §Config) per-config `TriageConfig.queue`, the wave merge
# queue's block: `to_json` dumps it, `null` included, which a closed-world schema-15 reader
# rejects; a file below 16 reads it as None, so no repo is driven by the queue until collect.
# 17 adds (2026-11-22-triage-hardening R1, R5, R7) `Issue.content_digest`, `admit_digest`,
# `admit_read`, `admit_unread` and `Facts.ignored_claims`: `to_json` dumps them, which a
# closed-world schema-16 reader rejects; a file below 17 reads them as their defaults, so a
# `ready-fr` issue in it is ineligible until the next collect, and `load_facts` withholds its
# ineligible issues' titles and bodies.
# 18 adds (2026-11-24-ci-economy R8, R14) per-config `TriageConfig.generated`, the globs of the
# files the repo's `mirrors:` write in whole: `to_json` dumps it, `[]` included, which a
# closed-world schema-17 reader rejects; a file below 18 reads it as `[]`, so no conflicted
# path is taken as generated until the next collect.
# 19 adds (2026-11-24-batch-merge-readiness §A, R1) `PullRequest.cursor_read`, whether the run
# cursor at an open batch PR's head was read (`read`, `unread`, `no-clone`): `to_json` dumps
# it, `null` included, which a closed-world schema-18 reader rejects; a file below 19 reads it
# as None (never asked), so no batch PR reads as delivered until the next collect.
# `PullRequest.cursor_detail` (the cause of an `unread` read) rides in the same unreleased 19.
# 20 adds (2026-11-19-event-driven-a-la-carte R20) `state_repo_declared`, the state repo a
# one-repo scope's settings name: `to_json` dumps it, which a closed-world schema-19 reader
# rejects; a file below 20 reads it as empty, so no mismatch is reported until collect.
# 21 adds (2026-11-27-board-session-state R4) per-config `lane_owners`, the logins that own each
# Needs-you lane: `to_json` dumps it, which a closed-world schema-20 reader rejects; a file below
# 21 reads it as empty, so every lane shows `owner: unassigned` until the next collect.
# 22 marks (2026-11-28-triage-privacy R4, R6) two changes of what collect stores, with no new
# field: an issue's `content_digest` now pins the issue's outside comments with its title and
# body (admit markers are version 2), and a PR's title is kept only for a trusted author. A file
# below 22 loads with every issue's admission unread and its ineligible issues' text, and every
# untrusted PR's title, withheld, so a `ready-fr` issue in it is ineligible until the next collect.
# 23 adds (2026-11-30-queue-followups-2 R5) the unstated `queue.release`: `QueueBlock.release`
# is `None` when `.fr/triage.yaml` leaves it out, and `to_json` dumps it as `null`, which a
# closed-world schema-22 reader rejects; a file below 23 carries `workflow` in full and reads
# as stated. The same unreleased 23 adds (R8e) `QueueBlock.trust_merge_ref`, dumped as `false`
# when left out; a file below 23 reads it as false, the witness off.
# 24 adds (2026-12-09-gates-and-queue R29b, p1-r4) `CursorPosition.pre_ops`, whether the run's
# plan at the PR head has a pre-merge op: `to_json` dumps it, which a closed-world schema-23
# reader rejects; a file below 24 reads it as True, so an old `gate:devops` on an open PR holds
# its merge until the next collect, fail closed. The same unreleased 24 (gates-and-queue R35a,
# R56, R57; decision d-p9-facts24) adds `queue.release: train`, `QueueBlock.release_program`
# and `release_owed_hours`, dumped by `to_json`, and (lens l-errors-r7)
# `CursorPosition.pre_ops_unread`, the doubt behind a True `pre_ops`; `release_workflow` and
# `release_wait_hours` (R28 removed their use) are read from a file of any number and ignored.
# The same unreleased 24 (review t8-a2) adds `passed_prs`, the merged PRs whose gates only a
# pass label settles; a file below 24 reads it as `[]`, so the waiting list reads no such PR
# until the next collect.
# 25 adds CursorPosition.planless_debug, the placement evidence for one delivered debug
# fix. Older facts carry no evidence; their missing-plan holds stand until a fresh read.
# 26 adds native parent evidence and trusted epic indexes; earlier facts have neither.
# 27 adds TriageConfig.approvers, dumped as null when a repo has no list; earlier facts read as
# having none until the next collect. The same unreleased 27 (only-operator-approves R8) adds
# `PullRequest.passes_counted` and `updated_at`, dumped as null when not read, and
# `Facts.passed_cut`; a file
# below 27 reads a merged batch PR's pass label as not judged, so its gate is unknown, and no
# pass-label list as cut, until the next collect.
# 28 adds (2026-12-batch-epic-relationships R10) `EpicIndex.links`, the relationships an epic
# index discloses: `to_json` dumps it, `[]` included, which a closed-world schema-27 reader
# rejects; a file below 28 reads it as `[]`, so no prerequisite in another chart warns until
# the next collect, and one below 28 that holds links is refused.
# 29 adds (2026-12-batch-queue-delivery-evidence R7) `CursorPosition.queue_evidence`, whether
# the run's `deliver` evidence relies on the merge queue: `to_json` dumps it, which a
# closed-world schema-28 reader rejects; a file below 29 reads it as True
# (`Facts._queue_evidence_before_29`), so such a batch holds until the next collect.
FACTS_SCHEMA: Final[int] = 29
QUEUE_EVIDENCE_SCHEMA: Final[int] = 29
_PR_GROUPS: Final = frozenset({"prs", "batch_prs", "judged_prs", "gated_prs", "passed_prs"})
"""The `Facts` lists of collected PRs (an issue's own `prs` beside them)."""
FACTS_READS: tuple[int, ...] = tuple(range(3, FACTS_SCHEMA + 1))
# 23 allows a ranked feature to name a chart (`chart`), and to carry its own `assessed_at` and
# `parked` (2027-01-batch-roadmap-priority R3, R19).
# 22 adds the queue's `queue_timeout` event, a confirmed CI timeout's retry or hold
# (2026-12-batch-ci-reliability R11-R13, R19).
# 21 adds a batch's `waivers`: each a prerequisite of its `after` the operator let it start
# without, at the stage it was waived at (2026-12-batch-prerequisite-ancestry R9).
# 20 adds an approval's `fragment`, the digest of the PR's change fragment on `fr` when it was
# recorded, and `voided_by: fragment` on a void the change fragment caused, both on a batch's
# `approval` and the queue's (2026-12-batch-release-fragment-pin R6, R7).
# 19 adds the driver's `baselines:` (2026-12-batch-landing-evidence R5), the commit each merged
# gated PR landed with, or why none can be told.
# 18 allows a ranked feature to name an epic instead of a list of members.
# 17 (2026-12-09-gates-and-queue R29: a
# queue entry is a batch or an operator's PR; the close-out, archive, export and housekeeping
# kinds of a file stamped 16 or lower are read through `fr.triage.legacy` as `legacy`; 16 was
# the `queue_trusted` event,
# 2026-11-30-queue-followups-2 R10; 15 was the `handback_owed` event,
# 2026-11-30-batch-driver-truth R8; 14 was the `conflict` event's `onto`
# and `reissue`, 2026-11-24-wave-queue-gaps R16; 13 was the wave merge queue's
# `queues:` list and its events, a batch's `deferred` and `requeued` events and an
# approval's `patch_id`, 2026-11-19-wave-merge-queue R24; 12 was recovery ownership/session
# metadata; 11 added the `archive_conflict` event,
# 2026-10-14-merge-truth §E; 10 was the `closeout_handback` and `closeout_hold` events and
# the collected close-outs, 2026-10-14-exit-gates R15/R27; 9 was the `update`, `approval`,
# `red_handback` and `enqueue` events, 2026-10-11-merge-train-safety §B; 8 was the
# `claim_taken` event, gh#1120;
# 7 was audited replacement; 6 was spec 2026-10-06-triage-claims
# §3.H: the `claims_released` event; 5 was 2026-10-06-verification-strategies §G: the
# `conflict` event; 4 was
# 2026-10-05-triage-pages-goal §G: `exports:`; 3 was 2026-10-02-wave-driver §A: `wave`,
# `after`; 2 was 2026-09-25-triage-batches §3.A); the loader reads every version in
# JUDGEMENTS_READS.
JUDGEMENTS_SCHEMA: Literal[23] = 23
JUDGEMENTS_READS: tuple[int, ...] = tuple(range(1, JUDGEMENTS_SCHEMA + 1))

ScopeKind = Literal["repo", "org", "group"]
SCOPE_NAME_LIMIT = 80
Cx = Literal["XS", "S", "S-M", "M", "L", "-"]
PrState = Literal["OPEN", "CLOSED", "MERGED"]
IssueState = Literal["open", "closed"]
TruncatedList = Literal["repos", "issues", "prs", "closed-in-progress", "gated-prs"]
AnchorKind = Literal["issue", "spec", "debug", "unanchored"]
Delivery = Literal["delivers", "partial", "drift", "unanchored"]
Kind = Literal["defect", "feature", "parked"]
Severity = Literal["low", "med", "high"]

# The hidden first line of the comment a batch dispatch posts on each member
# (spec 2026-09-25-triage-batches §3.E). `collect` dates a dispatch by it, so the
# grammar lives here, beside the field it fills. A withdrawal uses a DIFFERENT
# prefix: `<!-- fr-batch:` never matches `<!-- fr-batch-withdrawn:`.
BATCH_MARKER_PREFIX = "<!-- fr-batch:"
WITHDRAWN_MARKER_PREFIX = "<!-- fr-batch-withdrawn:"


def batch_marker(item_id: str) -> str:
    """The dispatch marker for the run item *item_id* (`<repo>/run/batch-<id>`)."""
    return f"{BATCH_MARKER_PREFIX}{item_id} -->"


def withdrawn_marker(item_id: str) -> str:
    """The marker that opens a `batch cancel` comment for *item_id*."""
    return f"{WITHDRAWN_MARKER_PREFIX}{item_id} -->"


# "<repo-name>#<number>" in both scopes (spec §3.D): one code path.
KEY_RE = re.compile(r"^[A-Za-z0-9._-]+#[0-9]+$")

# A batch id is a slug (spec 2026-09-25-triage-batches §3.A): it becomes the
# branch `feat/batch-<id>` and the item id `<repo>/run/batch-<id>`.
BATCH_ID_RE = re.compile(r"^[a-z][a-z0-9-]{0,39}$")
Bump = Literal["patch", "minor", "major"]
# What a batch's run is (spec 2026-09-27-triage-batch-launch §B): `goal` dispatches
# `/fr-goal`, `debug` dispatches `/fr-debugging`. `goal` is the default so every
# schema-2 file written before this field existed still loads unchanged.
BatchSkill = Literal["goal", "debug"]


def normalize_key(key: str) -> str:
    """The canonical form of a judgement key: lowercase (spec §3.D, review r-p2-case).

    GitHub repo names are case-insensitive, so `Super-FR#5` and `super-fr#5`
    are one issue. EVERY key — built by `issue_key`, loaded from
    `judgements.yaml`, passed to `collect` — goes through here, and `check` and
    `render` compare through it too. One function, so no two readers disagree.
    """
    return key.lower()


def _bad_keys(keys: list[object]) -> list[object]:
    """The entries of *keys* that do not match the key grammar `<repo-name>#<number>`."""
    return [k for k in keys if not isinstance(k, str) or not KEY_RE.match(k)]


def _keys(v: list[str], what: str) -> list[str]:
    """Validate the key grammar of *v*, then normalise it (one rule for every key list)."""
    bad = _bad_keys(list(v))
    if bad:
        raise ValueError(f"{what} must be '<repo-name>#<number>', got {bad!r}")
    return [normalize_key(k) for k in v]


@dataclass(frozen=True)
class Scope:
    """What is being triaged: one repo, every non-archived repo of an owner, or a
    group of repos (owners may differ; wave-driver §H)."""

    kind: ScopeKind
    target: str  # "OWNER/REPO" (repo), "OWNER" (org), "A/B,C/D" sorted (group)
    repos: tuple[str, ...] = ()  # a group's OWNER/REPO list; empty for repo and org

    @classmethod
    def group(cls, repos: Iterable[str]) -> Scope:
        """A group scope over *repos*: lowercased, sorted and de-duplicated, so input
        casing and order never change `target`, `repos` or `name`."""
        unique = sorted({r.lower() for r in repos})
        return cls(kind="group", target=",".join(unique), repos=tuple(unique))

    @property
    def name(self) -> str:
        """Directory-safe scope name: `<owner>--<repo>`, `<owner>`, or a group's sorted
        `owner--repo` slugs joined by `+` (spec §3.B, wave-driver §H).

        Lowercase, so `--repo Derio-Net/Super-FR` names the same state
        directory as `--repo derio-net/super-fr` (review r-p2-case). A group name
        over 80 characters is cut and ends in an eight-character hash of the whole.
        """
        if self.kind != "group":
            return self.target.replace("/", "--").lower()
        full = "+".join(sorted(r.replace("/", "--").lower() for r in self.repos))
        if len(full) <= SCOPE_NAME_LIMIT:
            return full
        digest = hashlib.sha256(full.encode("utf-8")).hexdigest()[:8]
        return f"{full[: SCOPE_NAME_LIMIT - 9]}-{digest}"

    @property
    def owner(self) -> str:
        return self.target.split("/", 1)[0]


STATE_EXCLUDE = f"{PRODUCT_TRIAGE_STATE}/"
"""The `info/exclude` line an fr below S1 wrote into a clone to keep its state out of git;
the move removes it (spec 2026-11-19 R18 rule 4, `fr.triage.state_home`)."""


def legacy_state_dir(scope: Scope) -> Path:
    """`$HOME/.cache/fr/triage/<scope>/`: the scope's state directory, a git repository of
    its own (spec 2026-11-19 R17), and where `drive.lock` always lived. Resolved through
    `_home()` like every other fr cache path; `XDG_CACHE_HOME` is deliberately not read
    (spec-review r1). The name predates S1, when the state lived in the workspace."""
    return _home() / ".cache" / "fr" / "triage" / scope.name


def state_dir(
    scope: Scope,
    override: Path | None = None,
    *,
    workspace: Path | None = None,
    prepare: bool = True,
) -> Path:
    """`--dir` if given, else `~/.cache/fr/triage/<scope>/` (spec 2026-11-19 R17, §G), from
    any working directory.

    The clone of *workspace* (`--workspace`), else of the working directory, is only where an
    fr below S1 may have left the scope's state (`<clone>/.fr/triage-state/<scope>/`): the
    first use moves it into the cache (R18, `fr.triage.state_home.settle`), and refuses
    (`TriageError`) when it may not. A `--workspace` that is no clone is refused, naming it.
    The cache's first use makes it a git repository whose `info/exclude` ignores everything,
    so the state ref is built and pushed there with no product clone; a cache an fr below S1
    wrote is refused instead (`state_home.refuse_older`): only the move makes it one. The
    scope's move lock is then held shared for the rest of the process, so no move runs
    while this command writes (`state_home.hold_shared`).
    With `prepare=False`, only resolve the path: nothing is moved or created. Replacement
    previews use this without changing other commands' defaults.
    """
    from fr.triage import gitseam, state_home

    if override is not None:
        return override
    start = workspace if workspace is not None else Path.cwd()
    root = gitseam.toplevel(start) if start.is_dir() else None
    if root is None and workspace is not None:
        raise TriageError(
            f"{workspace} is in no git clone, and --workspace names the clone whose old "
            "triage state is moved: pass a clone, or --dir to name a directory outright"
        )
    target = legacy_state_dir(scope)
    if not prepare:
        return target  # pure resolution: nothing moved, nothing created
    if root is not None and not _same_dir(root, target):
        state_home.settle(scope.name, root, target)
    state_home.hold_shared(target)  # no move runs while this command writes (p6-r7)
    state_home.refuse_older(target, root)
    state_home.ensure_repo(target)
    return target


def _same_dir(a: Path, b: Path) -> bool:
    try:
        return a.resolve() == b.resolve()
    except OSError:
        return False


def issue_key(repo: str, number: int) -> str:
    """The judgement key for `OWNER/REPO` issue *number*: `<repo-name>#<number>`, normalised."""
    return normalize_key(f"{repo.split('/', 1)[-1]}#{number}")


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, populate_by_name=True)


# ---------------------------------------------------------------- facts.json


CursorKind = Literal["gate", "deliver-done", "manual", "none"]
NO_PLAN_EMITTED = "a run emitted no plan"
PLANLESS_MOVED = (
    "the PR's head holds a change that the planless fix's review did not read: run "
    "`fr run reshape <id> --reopen-debug --yes` in the fix's workspace, then review and deliver "
    "it again"
)
"""Why a delivered planless fix is held at a head its review does not cover (gh#2174)."""
PLANLESS_UNREAD = (
    "git could not tell whether the planless fix's review covers the PR's head; it is read again "
    "on a later pass"
)
PLANLESS_CHANGED = (
    "the planless fix's run names a plan since it was collected, so that answer is out of date; "
    "it is read again on a later pass"
)
PLANLESS_HELD = frozenset({PLANLESS_MOVED, PLANLESS_UNREAD, PLANLESS_CHANGED})
"""The doubts `fr ops gate` cannot settle: whoever prints a hold says these instead."""


class PlanlessDebug(_Strict):
    """What the placement proved, not permission to merge. `batch_pr` supplies the
    independent dispatch and author checks, including on a carried fact."""

    run: str
    branch: str
    head: str
    pr: str


class CursorPosition(_Strict):
    """Where a batch's run stands at its PR's head (exit-gates R17, R18): blocked on the
    step gate of `step` (`gate`), `deliver` done (`deliver-done`), a `tag: manual` unit
    of `step` next (`manual`, `unit` names it), or none of those (`none`)."""

    run: str
    step: str
    kind: CursorKind
    unit: str | None = None
    pre_ops: bool = True
    """Whether the run's plan at this head has an op of `phase: pre-merge`, or cannot be read
    (spec 2026-12-09-gates-and-queue R29a, R29b; `fr.triage.cursor.plan_pre_ops`): what an
    old `gate:devops` on the open PR means before its merge. True unless read False, so a
    cursor that does not say holds the merge, fail closed."""
    pre_ops_unread: str | None = None
    """Why `pre_ops` is True by doubt rather than by a pre-merge op read in the plan (lens
    l-errors-r7): the board and the queue name it on the hold; None when the plan was read."""
    planless_debug: PlanlessDebug | None = None
    queue_evidence: bool = False
    """Whether `deliver`'s `tests` evidence relies on the merge queue (`;landing=queue`, spec
    2026-12-batch-queue-delivery-evidence R7): such a batch is admitted only in a pass that
    proved the queue enforced. Set by `fr.triage.cursor.cursor_position`; a facts file older
    than `QUEUE_EVIDENCE_SCHEMA` reads it as True."""


CursorRead = Literal["read", "unread", "no-clone"]
"""Whether the run cursor at a PR's head was read (2026-11-24-batch-merge-readiness R1):
`read` (a position, or none naming the branch), `unread` (the head or a cursor could not be
read) or `no-clone` (the driver has no clone of the repo)."""


class CursorAnswer(NamedTuple):
    """One read of the run cursor at a PR's head (batch-merge-readiness R1): the folded
    *position*, the *read* status and, for an `unread` read, its cause (*detail*: which read
    failed and why), so a failure never reaches the page or the driver without its reason."""

    position: CursorPosition | None
    read: CursorRead
    detail: str = ""


CursorReader = Callable[["PullRequest"], CursorAnswer]
"""The run cursor's folded position at an open batch PR's head (exit-gates R18), its read
status and cause (batch-merge-readiness R1): built by the command layer over a
`gitseam.Checkout` (`fr.triage.cursor.read_cursor`), so `collect` itself starts no
process."""


class PullRequest(_Strict):
    repo: str  # OWNER/REPO the PR lives in — not necessarily the issue's
    number: int
    title: str
    state: PrState
    is_draft: bool
    merged_at: str | None = None
    # When the PR was opened (`createdAt`): dates it against a batch's last
    # dispatch, so a PR from an earlier dispatch is not this one's (r2p-f1).
    created_at: str | None = None
    url: str
    head_ref: str = ""
    head_oid: str = ""  # open PRs only (the open-PR list carries headRefOid)
    # Who opened the PR, and whether from a fork (`isCrossRepository`). None is
    # "never read", which no attribution trusts (gh#936).
    author: str | None = None
    cross_repo: bool | None = None
    files: list[str] = []  # open PRs only: the paths the PR touches
    # Open PRs only — `None` when the record came from `list_prs(state=all)`,
    # which carries none of them, so a default can never pass for data (#648).
    checks: dict[str, int] | None = None
    mergeable: str | None = None
    merge_state: str | None = None
    review: str | None = None
    # The PR's label names, `None` when never read, which never approves
    # (2026-10-11-merge-train-safety §A, facts schema 10). Read for open PRs, and from
    # schema 12 for an unfinished batch's MERGED PR too: its `gate:*` labels are the gate
    # ledger (2026-10-14-exit-gates R13, R14).
    labels: list[str] | None = None
    # Which of a merged batch PR's post-merge pass labels count (`fr.triage.ops_pre_pass.
    # vouched_passes`, facts schema 27), judged by collect; None when not judged or the read
    # failed. Readers ask `gate_labels`, never this field.
    passes_counted: list[str] | None = None
    # When the forge last changed the PR (a gate-labelled list's `updatedAt`): collect carries
    # a `passes_counted` that counted every pass while it and the labels are the same
    # (only-operator-approves R8).
    updated_at: str | None = None
    # The run cursor's position at this PR's head (exit-gates R18, facts schema 12): an
    # open batch PR only; None when never read or no cursor names the PR's branch.
    cursor: CursorPosition | None = None
    # Whether that cursor was read (batch-merge-readiness R1, facts schema 19); None when
    # never asked. The head it was read at is `head_oid`.
    cursor_read: CursorRead | None = None
    # Why an `unread` read failed (the read that failed and its error), None otherwise: it
    # rides in schema 19 with `cursor_read`, so the page and the driver name the cause.
    cursor_detail: str | None = None
    anchor: AnchorKind = "unanchored"
    anchor_path: str | None = None
    anchor_body: str = ""
    anchor_reason: str | None = None

    def gate_labels(self) -> list[str] | None:
        """This PR's labels as every reader of its gates sees them (spec
        2026-12-batch-only-operator-approves R8): each pass label that does not count replaced
        by its hold (`fr.labels.without_unvouched_passes`). None when the labels were not read,
        or they carry a pass label whose count was not (`passes_counted`)."""
        from fr.labels import post_merge_passes, without_unvouched_passes

        if self.labels is None:
            return None
        if not post_merge_passes(self.labels):
            return list(self.labels)
        if self.passes_counted is None:
            return None
        return without_unvouched_passes(self.labels, self.passes_counted)


class IssueClaim(_Strict):
    """One signer's latest un-released claim marker on an issue, live or expired, as
    collect read it (spec 2026-10-06-triage-claims §3.H). Only a trusted author's marker
    is recorded (R17). Stamps are ISO-8601 UTC strings, like every facts time."""

    signer: str
    batch: str
    claimed: str
    heartbeat: str
    expires: str
    comment_id: int
    created_at: str  # the comment's; R4 orders by it


def _qualified_key(ref: str) -> str:
    return str(QualifiedIssue.parse(ref))


QualifiedKey = Annotated[str, AfterValidator(_qualified_key)]
RelatedState = Literal["open", "closed", "unknown"]


class NativeParent(_Strict):
    """Native membership, not index rows. An empty incomplete list proves nothing."""

    state: RelatedState
    complete: bool
    children: dict[QualifiedKey, RelatedState] = {}

    @property
    def unfinished(self) -> bool:
        return not self.complete or any(state != "closed" for state in self.children.values())


class EpicSubFeature(_Strict):
    id: str
    issue: str | None
    needs: list[str]


class EpicLink(_Strict):
    """One relationship as the index discloses it (`fr.epic.index.LinkData`)."""

    id: str
    kind: str
    from_: str | None = Field(alias="from")
    binding: StrictBool
    epic: str | None
    child: str | None
    issue: str | None


class EpicIndex(_Strict):
    # A grant can admit this author's index for one pass, never for saved facts.
    _owner_only: bool = PrivateAttr(default=False)
    slug: str
    sub_features: list[EpicSubFeature]
    links: list[EpicLink] = []

    @model_validator(mode="after")
    def _valid_index(self) -> EpicIndex:
        index_data(self.model_dump(by_alias=True), self.slug, facts=True)
        return self


class Issue(_Strict):
    repo: str  # OWNER/REPO
    number: int
    title: str
    state: IssueState
    labels: list[str] = []
    url: str
    created_at: str | None = None
    updated_at: str | None = None
    closed_at: str | None = None
    body: str = ""
    prs: list[PullRequest] = []  # most advanced first
    # createdAt of the latest fr-batch dispatch marker comment; read only for
    # issues labelled fr:in-progress (spec §3.E stale dispatch).
    dispatch_marker_at: str | None = None
    # The claims on the issue (facts schema 7): read only for issues labelled fr:claimed or
    # fr:in-progress, from the same comment read as `dispatch_marker_at`.
    claims: list[IssueClaim] = []
    # The login that opened the issue (facts schema 11); None when never read.
    author: str | None = None
    # The author's association with the repo (`OWNER`, `MEMBER`, `COLLABORATOR`,
    # `CONTRIBUTOR`, `NONE`, ...), facts schema 15; None when never read (intake R1).
    author_association: str | None = None
    # Facts schema 17 (2026-11-22-triage-hardening R5): the digest of the issue's own full
    # title and body (`fr.triage.admit.content_digest`, before any truncation or
    # withholding), the digest of the latest trusted admit marker, whether the comments were
    # read for it, and the read's failure text when they were not (None on success).
    content_digest: str | None = None
    admit_digest: str | None = None
    admit_read: bool = False
    admit_unread: str | None = None
    native: NativeParent | None = None

    @property
    def key(self) -> str:
        return issue_key(self.repo, self.number)

    @property
    def stage(self) -> Stage:
        """Derived from the facts on every read, never stored (spec §3.E)."""
        return derive_stage(self, self.prs)


class Skipped(_Strict):
    repo: str
    reason: str


class IgnoredClaims(_Strict):
    """The claim markers collect ignored on one issue because their authors are not
    trusted (2026-11-22-triage-hardening R7, facts schema 17): the fix is to list each
    account that drives a scope in the repo's `pr_authors`."""

    repo: str
    number: int
    authors: list[str]

    @property
    def key(self) -> str:
        return issue_key(self.repo, self.number)


class Unviewed(_Strict):
    """A judged issue, or one named by a `duplicate_of`, whose `view_issue` failed
    (review r-p2-unviewed).

    A deleted issue, a rate limit, a 5xx and a token without access all fail
    the same way, and only the forge could tell them apart. So none of them is
    dropped: `check` reports these as unreachable, never as orphaned.
    """

    key: str  # normalised judgement key
    reason: str


class Truncation(_Strict):
    """A list that returned exactly its limit, so it may have been cut short."""

    source: TruncatedList
    target: str  # the repo (issues, prs) or owner (repos) listed
    limit: int

    def describe(self, target: str) -> str:
        """One plain-words sentence (no final stop) for this warning, naming its remedy.

        *target* is `self.target` already escaped for wherever it prints; CLI and
        board share this wording (review r-p3-copy). Only the PR history and the
        gate-labelled PR list have a flag; the issue and repo lists have none, and
        the sentence says so rather than inventing one.
        """
        if self.source == "closed-in-progress":
            return (
                f"a closed fr:in-progress / fr:claimed list for {target} returned exactly "
                f"its limit "
                f"({self.limit}), so the closed-but-in-progress set may be incomplete; "
                "no flag raises this limit"
            )
        if self.source == "prs":
            return (
                f"the PR history (open and closed PRs) for {target} returned exactly its "
                f"limit ({self.limit}), so older PRs' issue links may be missing; open PRs are "
                "listed separately; raise it with --pr-limit"
            )
        remedy = (
            "raise it with --pr-limit"
            if self.source == "gated-prs"
            else "no flag raises this limit"
        )
        return (
            f"the {_LIST_WORDS[self.source]} for {target} returned exactly its limit "
            f"({self.limit}), so it may be cut short; {remedy}"
        )


_LIST_WORDS: dict[str, str] = {
    "issues": "issue list",
    "repos": "repo list",
    "closed-in-progress": "closed fr:in-progress / fr:claimed list",
    "gated-prs": "gate-labelled merged PR list",
}


class Launch(_Strict):
    """How a batch is launched: runner, harness and model (spec §3.B).

    Every field is optional: a batch stores only what was given explicitly,
    and dispatch resolves the rest from `defaults.launch` (§3.I), never by
    picking one itself.
    """

    runner: str | None = None
    harness: str | None = None
    model: str | None = None


class VersionSource(_Strict):
    file: str
    key: str


class VersionBlock(_Strict):
    """`.fr/triage.yaml`'s `version:` — the opt-in to reservations (spec §3.D).

    `set` and `relock` run in a git-less export of the combination, like `mirrors:` (spec
    2026-11-29-release-app-hardening-2 R4-R5): no driver credentials (a named environment and an
    empty HOME), a timeout and a process-group kill. Only the declared `files` and lockfiles
    may change; any other change hands the entry back. This is not a sandbox: the command keeps
    the OS user, the filesystem and the network. A command that needs git, or a relock against
    a registry that needs credentials, fails and hands the entry back.
    """

    source: VersionSource
    files: list[str]
    set_: str = Field(alias="set")
    relock: str | None = None


class ConfigDefaults(_Strict):
    launch: Launch = Launch()


LaneIgnoreCause = Literal["unknown-key", "not-a-list", "not-a-login", "not-a-mapping"]


class IgnoredLane(_Strict):
    """One thing `lane_owners:` held that the board ignores, and why (l-errors-r4): `key`
    names it (`review`, `developer`, `developer[1]`, `lane_owners`), `cause` says which rule."""

    key: str
    cause: LaneIgnoreCause


class LaneOwners(_Strict):
    """`.fr/triage.yaml`'s `lane_owners:` (spec 2026-11-27-board-session-state R4): who owns
    each Needs-you lane, for display. Display-only, so a key that is not one of the four
    lanes never refuses the repo's config: it is moved into `ignored` and the board names it."""

    developer: list[str] = []
    reviewer: list[str] = []
    tester: list[str] = []
    devops: list[str] = []
    # The note the board shows. Stored under a name no config file would write, so the
    # parsed model round-trips through the facts file while a user's own `ignored:` key is
    # just another unknown key. Read it as `.ignored` (keys) or `.ignored_causes`.
    fr_ignored_keys: list[IgnoredLane] = []

    @property
    def ignored(self) -> list[str]:
        return [i.key for i in self.fr_ignored_keys]

    @property
    def ignored_causes(self) -> list[IgnoredLane]:
        return self.fr_ignored_keys

    @model_validator(mode="before")
    @classmethod
    def _ignore_unknown_lanes(cls, data: object) -> object:
        """Display-only, so nothing in it refuses the repo's config: null is empty, a lone
        string is one login, a null lane is empty, a non-string item and any key that is
        not a lane (a user-written `ignored:` included) is dropped into the note with its
        cause, and a value that is no mapping at all is an empty block."""
        if data is None:
            return {}
        if not isinstance(data, dict):
            return {"fr_ignored_keys": [{"key": "lane_owners", "cause": "not-a-mapping"}]}
        lanes = ("developer", "reviewer", "tester", "devops")
        kept: dict[str, object] = {}
        moved: dict[tuple[str, str], None] = {}
        carried = data.get("fr_ignored_keys")
        if isinstance(carried, list):
            for c in carried:
                if isinstance(c, IgnoredLane):
                    c = c.model_dump()
                if isinstance(c, dict) and isinstance(c.get("key"), str):
                    moved[(c["key"], str(c.get("cause")))] = None
        for key, value in data.items():
            if key == "fr_ignored_keys":
                continue
            if key not in lanes:
                moved[(str(key), "unknown-key")] = None
                continue
            if value is None:
                items: list[object] = []
            elif isinstance(value, str):
                items = [value]
            elif isinstance(value, (list, tuple)):
                items = list(value)
            else:
                moved[(str(key), "not-a-list")] = None
                continue
            kept[key] = [i for i in items if isinstance(i, str)]
            for n, i in enumerate(items):
                if not isinstance(i, str):
                    moved[(f"{key}[{n}]", "not-a-login")] = None
        kept["fr_ignored_keys"] = [{"key": k, "cause": c} for k, c in sorted(moved)]
        return kept


class ExitBlock(_Strict):
    """`.fr/triage.yaml`'s `exit:` (spec 2026-10-14 exit-gates R4): the repo's
    remap of a strategy kind's gate. It holds whatever the kind's `when` is."""

    gates: dict[str, Literal["none", Gate]] = {}

    @field_validator("gates", mode="before")
    @classmethod
    def _old_gate_names(cls, v: object) -> object:
        """An old gate name reads as its new one, and `ops-pre` is refused: it is never
        written by hand (spec 2026-12-09-gates-and-queue R29b)."""
        if not isinstance(v, dict):
            return v
        read = {k: read_old_gate(g) if isinstance(g, str) else g for k, g in v.items()}
        for k, g in read.items():
            if g == PRE_MERGE_GATE:
                raise ValueError(f"`exit:` remaps {k!r} to {PRE_MERGE_NOT_WRITTEN}")
        return read


def queue_release_refusal(release: str | None) -> str | None:
    """D27: read the old spelling without treating it as permission to start work."""
    if release == "workflow":
        return (
            "`queue.release: workflow` in .fr/triage.yaml is retired; "
            "set `queue.release: train` to release with the queue or `queue.release: none` "
            "to run the queue without releases"
        )
    return None


class QueueBlock(_Strict):
    """`.fr/triage.yaml`'s `queue:` (spec 2026-11-19-wave-merge-queue § Config): the repo's
    merges go through the wave driver's own merge queue. `ci` has no default on purpose:
    a block without it is refused by the driver, naming the line to add (R7)."""

    ci: Literal["push", "none"] | None = None
    depth: int = Field(default=2, ge=1)
    land: Literal["push", "merge"] = "push"
    check_wait_minutes: int = Field(default=60, ge=1)
    # None: left out, which behaves as `none` but is reported (R35).
    # `train` (spec 2026-12-09-gates-and-queue R35a): each slot of a train ends with its release
    # commit, made by `release_program`; it needs `land: push` (`queue_refusal`).
    release: Literal["workflow", "none", "train"] | None = None
    # R56: the repo's release program, an argument list (never a shell string), run from the copy
    # at the tip of `main` with no forge credential: `[python3, scripts/release_program.py]`
    release_program: Annotated[list[Annotated[str, Field(min_length=1)]], Field(min_length=1)] | (
        None
    ) = None
    # How long a release may stay owed before the board says so (R52); hours
    release_owed_hours: int = Field(default=24, ge=1)
    stall_hours: int = Field(default=4, ge=1)
    # The merge-ref witness (spec 2026-11-30-queue-followups-2 R8e) is opt-in: true only where
    # the repo's `pull_request` CI tests the merge commit (`actions/checkout`'s default), never
    # the PR head. False: no slot is ever proven by its PR's CI.
    trust_merge_ref: bool = False

    @model_validator(mode="before")
    @classmethod
    def _retired_release_keys(cls, data: object) -> object:
        """`release_workflow` and `release_wait_hours` went with the hold (gates-and-queue R28):
        a facts file or `.fr/triage.yaml` that still names them is read, and the keys ignored."""
        if isinstance(data, dict) and ("release_workflow" in data or "release_wait_hours" in data):
            data = {k: v for k, v in data.items()
                    if k not in ("release_workflow", "release_wait_hours")}  # fmt: skip
        return data


class TriageConfig(_Strict):
    """`.fr/triage.yaml` of one repo, read at its default branch (spec §3.I).

    An absent file is `TriageConfig()`: no launch defaults, no reservations,
    a 3-day stale-dispatch threshold.
    """

    # In-memory provenance only. A value from facts.json is never an owner authorization.
    _owner_repo: str | None = PrivateAttr(default=None)
    defaults: ConfigDefaults = ConfigDefaults()
    version: VersionBlock | None = None
    stale_dispatch_days: int = Field(default=3, ge=0)
    # The command the wave driver runs once per merged batch, from the repo's
    # fast-forwarded checkout (wave-driver R14). An argument list, never a shell
    # string: a string is refused, and nothing is ever handed to a shell.
    post_merge: list[str] = []
    # The logins whose PRs on a batch branch are the batch's (gh#936). Empty means
    # the user `collect` ran as (`Facts.viewer`); a list REPLACES that default.
    pr_authors: list[str] = []
    # The logins that may approve a merge. None (no key): every login with write access may.
    # Not one of `config.protection.GUARDED_TRIAGE_KEYS`, which says why.
    approvers: list[str] | None = None

    @field_validator("approvers")
    @classmethod
    def _approvers_name_logins(cls, v: list[str] | None) -> list[str] | None:
        if v is not None and (not v or any(not login.strip() for login in v)):
            raise ValueError("`approvers:` is a list of at least one forge login, none blank")
        return v

    # The commands that regenerate this repo's generated mirrors, each an argument list
    # (spec 2026-10-06-verification-strategies §G): a conflict hand-back's brief names
    # them, so a session regenerates a mirror instead of hand-resolving it.
    mirrors: list[Annotated[list[str], Field(min_length=1)]] = []
    # The path globs (`fnmatch`, `*` spans `/`) of the files those `mirrors:` write in whole
    # (spec 2026-11-24-ci-economy R8): the wave merge queue takes the combination's side of
    # such a file when it conflicts, then runs the mirrors to regenerate it (R9, R11).
    generated: list[str] = []
    # After a pass in which `post_merge` succeeded, the wave driver asks the close-out's
    # runner to restart its idle sessions, once (driver-sessions §B, R6). `none` is off.
    post_merge_restart: Literal["none", "idle"] = "none"
    # How long a session may sit idle before the board calls it stale (driver-sessions §D).
    idle_session_minutes: int = Field(default=60, ge=1)
    # Retired (spec 2026-12-03-metadata-off-product-branch R16): the driver no longer exports
    # the triage state into the repo. The key stays so a collected facts.json that dumped
    # `export: null` still loads; a set one is refused (`_export_is_retired`).
    export: None = None

    @field_validator("export", mode="before")
    @classmethod
    def _export_is_retired(cls, v: object) -> object:
        if v is not None:
            raise ValueError(
                "`export:` is no longer read: a scope's durable state is its "
                "`fr-triage/<scope-id>` branch alone, and nothing is exported into the repo "
                "(spec 2026-12-03-metadata-off-product-branch R16); remove the key"
            )
        return v

    # The merge method to use when the forge names no default (spec 2026-10-07-cloud-triage
    # §A): REST has no `viewerDefaultMergeMethod`, so a repo allowing several methods needs
    # this, or `--method`, to merge. The forge's own default still wins where it names one.
    merge_method: Literal["merge", "squash", "rebase"] | None = None
    # The repo's remap of each strategy kind's gate (spec 2026-10-14 exit-gates R4).
    exit: ExitBlock | None = None
    # The wave merge queue (spec 2026-11-19-wave-merge-queue): None, the repo's merges are
    # not the queue's.
    queue: QueueBlock | None = None
    # Who owns each Needs-you lane (spec 2026-11-27-board-session-state R4). Display-only, so
    # it is not one of `config.protection.GUARDED_TRIAGE_KEYS`.
    lane_owners: LaneOwners = LaneOwners()


def trusted_logins(config: TriageConfig, viewer: str | None) -> frozenset[str]:
    """The logins a repo trusts, lowercased (gh#936, triage-claims R17): its
    `pr_authors` when it lists any, else *viewer* (the user `collect` ran as). Empty
    when neither is known, so nothing is trusted. Guards batch PRs; claims use
    `claim_trusted`."""
    logins = config.pr_authors or ([viewer] if viewer else [])
    return frozenset(login.lower() for login in logins)


def claim_trusted(config: TriageConfig, viewer: str | None) -> frozenset[str]:
    """The logins whose claim markers count on a repo, lowercased (triage-claims R17):
    *viewer* (the user `collect` ran as) AND the repo's `pr_authors`. Unlike
    `trusted_logins`, a `pr_authors` list never drops the viewer, or this host's own
    claims would not count. Author association (OWNER/MEMBER/COLLABORATOR) is the other
    half of R17, read per comment by `fr.triage.claims.read_claims`."""
    logins = [*config.pr_authors, *([viewer] if viewer else [])]
    return frozenset(login.lower() for login in logins)


def parse_triage_config(data: object) -> tuple[TriageConfig, tuple[str, ...]]:
    """`.fr/triage.yaml`'s parsed body as config, and the top-level keys it ignored.

    Every triage read is lenient (R4, gh#998): a merge can land a key the running `fr`
    predates before the release that knows it. Unknown TOP-LEVEL keys are dropped and
    named (collect records them, the skew banner and `check` show them); a known key
    with a bad value, or an unknown key nested in a known block, is still refused. An
    `approvers:` with nothing after it is a list that names no login, never "no list".
    """
    if not isinstance(data, dict):
        return TriageConfig.model_validate(data), ()
    known = {f.alias or name for name, f in TriageConfig.model_fields.items()}
    ignored = tuple(sorted(str(k) for k in data if k not in known))
    kept = {k: v for k, v in data.items() if k in known}
    if "approvers" in kept and kept["approvers"] is None:
        kept["approvers"] = []
    return TriageConfig.model_validate(kept), ignored


InProgressState = Literal["stale", "release-pending", "held"]


class StaleInProgress(_Strict):
    """A CLOSED issue still labelled `fr:in-progress` or `fr:claimed` (board-truth §B R2;
    post-merge truth R3). `stale` is safe to clean; `release-pending` carries this scope's
    own un-released claim (the next `claim sync --yes` or drive pass releases it and takes
    both labels off); `held` carries another scope's (`fr triage scope retire` settles it
    once that scope is retired)."""

    key: str
    title: str
    url: str
    closed_at: str | None = None
    state: InProgressState
    # The un-released claim markers read from its comments (a `fr:claimed` hit only),
    # schema 14: `scope retire` releases a retired scope's from them (gh#1210).
    claims: list[IssueClaim] = []


class GatedUnread(_Strict):
    """A repo whose gate-labelled merged PRs `collect` could not read (gate-backfill R13):
    the forge failed, or the backend has no such read. The board lists it, so an empty
    gate lane never passes for "nothing is held"."""

    repo: str
    why: str
    unsupported_backend: str | None = None
    """The backend when the read is UNSUPPORTED there (glab, tea: a permanent absence, not a
    transient failure), taken by `collect` from the `UnsupportedForgeOperation` behind the
    error, never parsed from `why`; None for a real read failure."""

    def describe(self) -> str:
        return f"gate-labelled PRs of {self.repo} not read: {self.why}"


class Facts(_Strict):
    """What `collect` read from the forge for one scope.

    `repos` is the SCOPE: every repo `collect` set out to read, including the
    ones it then skipped. It is not the repos collected — for that, and for any
    "N repos" a reader presents, use `collected` (review r-p2-repos-doc).
    """

    schema_: StrictInt = Field(FACTS_SCHEMA, alias="schema")  # one of FACTS_READS
    scope: str
    kind: ScopeKind
    collected_at: str
    repos: list[str]
    issues: list[Issue]
    prs: list[PullRequest] = []
    skipped: list[Skipped] = []
    unviewed: list[Unviewed] = []
    warnings: list[Truncation] = []
    # PRs found by head branch for batches at `dispatched` (spec §3.A): a merged
    # PR that lost every Closes line is linked to no member, so only this finds it.
    batch_prs: list[PullRequest] = []
    # PRs a judgement names that no other list here carries: closed or merged and
    # linked to no collected issue (gh#902). A judgement may rank a PR; it is never
    # an issue, so it is kept here rather than in `issues`.
    judged_prs: list[PullRequest] = []
    # `.fr/triage.yaml` per OWNER/REPO; a repo without the file has no entry.
    config: dict[str, TriageConfig] = {}
    # The forge login `collect` ran as: the default allowed batch PR author (gh#936).
    viewer: str | None = None
    # OWNER/REPO -> `public` | `private` | `internal` for every collected repo whose
    # visibility the forge answered (cloud-triage §B, §C): the state-repo decision and
    # the privacy guard read it; a repo missing here is read live by the guard.
    visibility: dict[str, str] = {}
    # Closed issues still labelled `fr:in-progress` or `fr:claimed` (board-truth §B, R2), schema 9.
    stale_in_progress: list[StaleInProgress] = []
    # OWNER/REPO -> the top-level `.fr/triage.yaml` keys a lenient read dropped (R4,
    # schema 9; the skew banner reads it).
    config_ignored: dict[str, list[str]] = {}
    # Merged PRs of a collected repo still holding `gate:tester` or `gate:ops-post` (read by
    # label, so a PR outside every batch is found), and the repos that read failed for
    # (gate-backfill §I, schema 13).
    gated_prs: list[PullRequest] = []
    gated_unread: list[GatedUnread] = []
    # Merged PRs that carry a post-merge `gate:*-passed` label and hold no gate by their labels
    # (review t8-a2, schema 24; read by pass label too from schema 27, so a PR whose hold label
    # was swapped for its pass is found): the waiting list holds one again when its pass does
    # not count (`fr.triage.ops_pre_pass.vouched_passes`). No gated card shows them.
    passed_prs: list[PullRequest] = []
    # OWNER/REPO -> the update time the newest-updated-first list of merged PRs carrying a pass
    # label reached back to, where one such list returned its limit (only-operator-approves R8,
    # schema 27): the waiting list is unread there unless that is before the last final.
    passed_cut: dict[str, str] = {}

    def gated_counted(self, *, unread: bool) -> list[PullRequest]:
        """The merged PRs of `gated_prs` and `passed_prs` that a gate holds by their counted
        labels (`PullRequest.gate_labels`), each with those labels. A PR whose count was not
        read, and which a gate would hold if no pass counted, is listed with its labels as they
        are when *unread*, else left out."""
        from fr.labels import gate_held, without_unvouched_passes

        out: list[PullRequest] = []
        for p in [*self.gated_prs, *self.passed_prs]:
            labels = p.gate_labels()
            if labels is None and p.labels is not None:
                if unread and gate_held(without_unvouched_passes(p.labels, ())):
                    out.append(p)
            elif labels is not None and gate_held(labels):
                out.append(p.model_copy(update={"labels": labels}))
        return out

    # Claim markers ignored as untrusted, per issue (2026-11-22-triage-hardening R7, schema 17).
    ignored_claims: list[IgnoredClaims] = []
    # OWNER/REPO -> the state repo that repo's `.fr/settings.yaml` names as
    # `triage.state_repo` (spec 2026-11-19 R20, schema 19): read for a one-repo scope by an
    # explicit collect, carried by the loops; `fr triage check` compares it with the record.
    state_repo_declared: dict[str, str] = {}
    # Parent evidence for issues outside the issue list (e.g. a closed parent of an open child).
    other_parents: dict[QualifiedKey, NativeParent] = {}
    epics: dict[QualifiedKey, EpicIndex] = {}

    def native_parents(self) -> dict[str, NativeParent]:
        return {
            **self.other_parents,
            **{
                str(QualifiedIssue(i.repo, i.number)): i.native
                for i in self.issues
                if i.native is not None
            },
        }

    def collected_prs(self, repo: str | None = None) -> list[PullRequest]:
        """Every PR collect filed, of every state: top-level `prs`, each issue's `prs`,
        `batch_prs`, `judged_prs`, `gated_prs` and `passed_prs`, in that order, each (repo,
        number) once with the first copy winning. *repo* filters case-blind. Callers filter by state
        (spec 2026-12-01-restart-fresh-sessions R10)."""
        want = repo.lower() if repo is not None else None
        seen: set[tuple[str, int]] = set()
        out: list[PullRequest] = []
        pools = (
            self.prs,
            (p for issue in self.issues for p in issue.prs),
            self.batch_prs,
            self.judged_prs,
            self.gated_prs,
            self.passed_prs,
        )
        for pool in pools:
            for pr in pool:
                key = (pr.repo.lower(), pr.number)
                if key in seen or (want is not None and key[0] != want):
                    continue
                seen.add(key)
                out.append(pr)
        return out

    def find_pr(self, repo: str, number: int) -> PullRequest | None:
        """The collected PR *number* of *repo* (case-blind), whichever list holds it."""
        return next((p for p in self.collected_prs(repo) if p.number == number), None)

    @field_validator("schema_")
    @classmethod
    def _a_readable_schema(cls, value: int) -> int:
        if value not in FACTS_READS:
            raise ValueError(f"facts schema {value} is not one this fr reads ({FACTS_READS})")
        return value

    @model_validator(mode="after")
    def _group_needs_schema_4(self) -> Facts:
        """The `group` kind exists only from schema 4 (wave-driver §H); an older
        reader cannot hold it, so a schema-3 file naming it is refused."""
        if self.kind == "group" and self.schema_ < 4:
            raise ValueError("`kind: group` needs schema 4")
        return self

    @model_validator(mode="after")
    def _relationships_need_schema_26(self) -> Facts:
        if self.schema_ < 26 and (
            self.other_parents or self.epics or any(i.native is not None for i in self.issues)
        ):
            raise ValueError("epic relationships need facts schema 26")
        return self

    @model_validator(mode="before")
    @classmethod
    def _queue_evidence_before_29(cls, data: object) -> object:
        """A cursor in a file older than `QUEUE_EVIDENCE_SCHEMA` was collected before fr
        could say whether its evidence relies on the merge queue: what is not known holds
        until it is collected again (R7)."""
        if not isinstance(data, dict):
            return data
        schema = data.get("schema")
        if not isinstance(schema, int) or schema >= QUEUE_EVIDENCE_SCHEMA:
            return data

        def held(group: object) -> object:
            if not isinstance(group, list):
                return group
            return [
                {**pr, "cursor": {**pr["cursor"], "queue_evidence": True}}
                if isinstance(pr, dict) and isinstance(pr.get("cursor"), dict)
                and "queue_evidence" not in pr["cursor"]
                else pr
                for pr in group
            ]  # fmt: skip

        out = {k: held(v) if k in _PR_GROUPS else v for k, v in data.items()}
        issues = out.get("issues")
        if isinstance(issues, list):
            out["issues"] = [{**i, "prs": held(i["prs"])} if isinstance(i, dict) and "prs" in i
                             else i for i in issues]  # fmt: skip
        return out

    @model_validator(mode="after")
    def _links_need_schema_28(self) -> Facts:
        if self.schema_ < 28 and any(index.links for index in self.epics.values()):
            raise ValueError("epic index links need facts schema 28")
        return self

    @model_validator(mode="after")
    def _planless_needs_schema_25(self) -> Facts:
        if self.schema_ < 25:
            for group in (
                self.prs,
                self.batch_prs,
                self.judged_prs,
                self.gated_prs,
                self.passed_prs,
                *(i.prs for i in self.issues),
            ):
                if any(p.cursor and p.cursor.planless_debug for p in group):
                    raise ValueError("planless debug evidence needs facts schema 25")
        return self

    def matches(self, scope: Scope) -> bool:
        """Whether these facts were collected for *scope*: same kind, same name. A
        `--dir` can point any command at any directory, so a reader checks (gh#886)."""
        return self.kind == scope.kind and self.scope == scope.name

    def config_for(self, repo: str) -> TriageConfig:
        """*repo*'s collected config, or the defaults when it declares none."""
        from fr.triage.config_trust import select

        config = self.config.get(repo)
        if config is None:
            return TriageConfig()
        select(repo, config)
        return config

    def release_refusal(self, repo: str) -> str | None:
        """Why the repo's collected release mode refuses work, if any."""
        config = self.config.get(repo)
        return queue_release_refusal(config.queue.release) if config and config.queue else None

    def release_refusals(self) -> dict[str, str]:
        return {
            repo: why
            for repo in sorted(self.config)
            if (why := self.release_refusal(repo)) is not None
        }

    @property
    def collected(self) -> list[str]:
        """The repos actually read: `repos` minus the `skipped` ones, in scope order."""
        skipped = {s.repo for s in self.skipped}
        return [r for r in self.repos if r not in skipped]

    def to_json(self) -> dict[str, Any]:
        """The `facts.json` document, with `schema` spelled as on disk."""
        from fr.triage.config_trust import for_disk

        return for_disk(self)


# ----------------------------------------------------------- judgements.yaml


class Tier(_Strict):
    n: int
    title: str
    description: str = ""


class Judgement(_Strict):
    tier: int
    theme: str = ""
    cx: Cx = "-"
    verified: bool = False
    detail: str = ""
    note: str = ""
    delivery: Delivery | None = None
    delivery_note: str = ""
    # What the issue is, for the board's closing order (wave-driver R9). Optional on
    # every schema: a file that never says loads exactly as before.
    kind: Kind | None = None
    # How bad it is, and what it duplicates (triage-pages-goal R11), and which issues it
    # was judged different from (triage-dedupe R3). Optional on every schema, the `kind`
    # precedent: a file that never says loads exactly as before. The cross-key rules live
    # on `Judgements`, which knows every key.
    severity: Severity | None = None
    duplicate_of: str | None = None
    distinct_from: list[str] = []

    @field_validator("duplicate_of")
    @classmethod
    def _duplicate_of_is_a_key(cls, v: str | None) -> str | None:
        if v is None:
            return v
        return _keys([v], "duplicate_of")[0]

    @field_validator("distinct_from")
    @classmethod
    def _distinct_from_are_keys(cls, v: list[str]) -> list[str]:
        keys = _keys(v, "distinct_from")
        dupes = sorted({k for k in keys if keys.count(k) > 1})
        if dupes:
            raise ValueError(f"distinct_from lists {dupes} more than once")
        return keys


CHART_RE = re.compile(r"^([A-Za-z0-9._-]+):([a-z0-9]+(?:-[a-z0-9]+)*)$")
"""A ranked entry's `chart`: `<repo-name>:<slug>`."""


class Feature(_Strict):
    """A ranked group of issues delivered as one feature (wave-driver R9). It names its members
    by `ids`, by `epic` (an issue) or by `chart` (`<repo-name>:<slug>`), at most one of the
    three; `assessed_at` and `parked` are the entry's own (roadmap-priority R3, R8, R10)."""

    rank: int
    title: str
    ids: list[str] = []
    epic: str | None = None
    chart: str | None = None
    why: str = ""
    start: str = ""  # how to start it, e.g. `/fr-goal ...`; shown, never run
    assessed_at: date | None = None
    parked: str | None = None

    @field_validator("ids")
    @classmethod
    def _ids_are_keys(cls, v: list[str]) -> list[str]:
        return _keys(v, "feature ids")

    @field_validator("epic")
    @classmethod
    def _epic_is_a_key(cls, v: str | None) -> str:
        if v is None or not KEY_RE.fullmatch(v) or "#0" in v:
            raise ValueError("feature epic must be '<repo-name>#<positive number>'")
        int(v.partition("#")[2])  # Refuse numbers that cannot be read at collection time.
        return normalize_key(v)

    @field_validator("chart")
    @classmethod
    def _chart_is_a_reference(cls, v: str | None) -> str:
        m = CHART_RE.fullmatch(v) if v is not None else None
        if m is None:
            raise ValueError("feature chart must be '<repo-name>:<slug>'")
        return f"{normalize_key(m[1])}:{m[2]}"

    @field_validator("assessed_at", mode="before")
    @classmethod
    def _assessed_on_a_day(cls, v: object) -> object:
        day = isinstance(v, date) and not isinstance(v, datetime)
        if not day and not (isinstance(v, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", v)):
            raise ValueError("feature assessed_at must be a date, YYYY-MM-DD, with no time")
        return v

    @field_validator("parked")
    @classmethod
    def _parked_says_why(cls, v: str | None) -> str:
        if v is None or not v.strip():
            raise ValueError("feature parked must say why")
        return v

    @model_validator(mode="after")
    def _one_membership_source(self) -> Feature:
        named = [k for k in ("ids", "epic", "chart") if k in self.model_fields_set]
        if len(named) > 1:
            raise ValueError(f"a feature names one of ids, epic and chart, not {named}")
        return self

    @property
    def source(self) -> Literal["ids", "epic", "chart"]:
        """Which of `ids`, `epic` and `chart` names the entry's members; an entry that names
        none is a group with no issue."""
        return "epic" if self.epic is not None else "chart" if self.chart is not None else "ids"

    @property
    def ref(self) -> str | None:
        """The epic's issue key or the chart reference the entry names; None for a group."""
        return self.epic if self.epic is not None else self.chart

    @model_serializer(mode="wrap")
    def _write_membership_source(
        self, handler: Callable[[Feature], dict[str, Any]]
    ) -> dict[str, Any]:
        data = handler(self)
        if self.source != "ids":
            data.pop("ids", None)
        for key in ("epic", "chart", "assessed_at", "parked"):
            if data.get(key) is None:
                data.pop(key, None)
        return data


class Pattern(_Strict):
    title: str
    ids: list[str] = []
    body: str = ""

    @field_validator("ids")
    @classmethod
    def _ids_are_keys(cls, v: list[str]) -> list[str]:
        """Same grammar and normaliser as judgement keys, so a typo is loud (r-p2-pattern-ids)."""
        return _keys(v, "pattern ids")


class DispatchEvent(_Strict):
    """A batch was handed to a runner (spec §3.A). Written by the engine only."""

    kind: Literal["dispatch"]
    at: AwareDatetime
    runner: str
    handle: str  # opaque to triage; never posted to the forge
    branch: str
    reserved_version: str | None = None  # absent when the repo declares no version block


class CancelEvent(_Strict):
    """A batch was withdrawn (spec §3.E cancel). Written by the engine only."""

    kind: Literal["cancel"]
    at: AwareDatetime
    reason: str = ""


class CloseoutEvent(_Strict):
    """A batch's close-out was started (wave-driver §A). Needs judgements schema 3.
    Written by the engine only."""

    kind: Literal["closeout"]
    at: AwareDatetime
    runner: str
    handle: str  # opaque to triage; never posted to the forge
    run: str | None = None  # the run id the brief named (`fr pickup --run`), if any
    archive: str | None = None  # the housekeeping branch the close-out will push
    # The archive PR the driver merged (review rg-6): a later event repeats the
    # close-out with this set, so the batch reads as finished without the PR in view.
    archived: int | None = None


class PostMergeEvent(_Strict):
    """The repo's `post_merge` command succeeded for this batch's merge (wave-driver
    R14). Needs judgements schema 3. Written by the engine only."""

    kind: Literal["post_merge"]
    at: AwareDatetime


ConflictDelivery = Literal["session", "fresh", "held"]


class ConflictEvent(_Strict):
    """Drive met a real merge conflict at *head* and handed it back (spec
    2026-10-06-verification-strategies §G; R20-R22). Needs judgements schema 5.
    Written by the engine only.

    `delivered`: `session`, the brief was sent to the batch's idle session; `fresh`, a
    new conflict session was started; `held`, the hand-back bound was reached and the
    operator owns it. `handle` is the item messaged (session) or the runner's handle
    for the started item (fresh); None when held."""

    kind: Literal["conflict"]
    at: AwareDatetime
    head: str
    paths: list[str] = Field(min_length=1)  # the paths merge refused to resolve
    delivered: ConflictDelivery
    handle: str | None = None
    # schema 14 (2026-11-24-wave-queue-gaps R2, R3): the commit the brief named, and a brief
    # re-issued at the same head because that commit stopped leading to `main` (no budget)
    onto: str | None = None
    reissue: bool = False


class ClaimsReleasedEvent(_Strict):
    """This scope released its claims on *keys*, members of this batch (spec
    2026-10-06-triage-claims §3.H, R10), so a later pass owes them nothing. Needs
    judgements schema 6. Written by the engine only."""

    kind: Literal["claims_released"]
    at: AwareDatetime
    keys: list[str] = Field(min_length=1)

    @field_validator("keys")
    @classmethod
    def _keys_are_keys(cls, v: list[str]) -> list[str]:
        return _keys(v, "claims_released keys")


class ClaimTakenEvent(_Strict):
    """`fr triage claim take` replaced another scope's claim on *keys* with this scope's
    claim for this batch (gh#1120). A taken member is owed its claim from then on, wave or
    not, so `claim sync` refreshes it rather than releasing it. Needs judgements schema 8.
    Written by the engine only."""

    kind: Literal["claim_taken"]
    at: AwareDatetime
    keys: list[str] = Field(min_length=1)

    @field_validator("keys")
    @classmethod
    def _keys_are_keys(cls, v: list[str]) -> list[str]:
        return _keys(v, "claim_taken keys")


class ReplacementEvent(_Strict):
    """Runner-operation audit, never a new dispatch or lifecycle transition (schema 7)."""

    kind: Literal["replacement"]
    at: AwareDatetime
    attempt: str = Field(min_length=1)
    result: Literal["attempt", "success", "failure"]
    reason: str = Field(min_length=1)
    old: Launch
    new: Launch
    handle: str = Field(min_length=1)
    pane: str = Field(min_length=1)
    name: str = Field(min_length=1)
    branch: str = Field(min_length=1)
    detail: str = ""
    reconciled: bool = False
    recover: bool = False
    target_pane: str | None = Field(default=None, min_length=1)
    session: str | None = Field(default=None, min_length=1)

    @model_validator(mode="after")
    def _recovery_success_has_ownership(self) -> ReplacementEvent:
        if (
            self.recover
            and self.result == "success"
            and (not self.target_pane or self.target_pane == self.pane or not self.session)
        ):
            raise ValueError("recovery success requires a new actual pane and observed session id")
        return self


class UpdateEvent(_Strict):
    """fr pushed an update to this batch's PR #*pr*: from *head_before* to *head_after*,
    with the base at *base* as fetched at the time (2026-10-11-merge-train-safety §B,
    R8). Approval and red recovery read these. Needs judgements schema 9. Written by
    the engine only."""

    kind: Literal["update"]
    at: AwareDatetime
    pr: int
    head_before: str = Field(min_length=1)
    head_after: str = Field(min_length=1)
    base: str = Field(min_length=1)
    # The PR's patch-id at *head_after* (2026-11-19-wave-merge-queue R12): an approval holds
    # while the live patch-id equals one fr recorded since it. None when unread, and on an
    # update recorded before schema 13.
    patch_id: str | None = None


VoidCause = Literal["fragment"]


class ApprovalEvent(_Strict):
    """fr recorded the operator's `approved-fr` label on PR #*pr* at *head*; *voided_at*
    is the head that voided it, None while it is live (§A, R2). Needs judgements schema
    9. Written by the engine only."""

    kind: Literal["approval"]
    at: AwareDatetime
    pr: int
    head: str = Field(min_length=1)
    voided_at: str | None = None
    # The PR's patch-id at *head* (2026-11-19-wave-merge-queue R12): the approval holds
    # while the live patch-id equals it. None on an approval recorded before schema 13,
    # which `reaches()` reads instead; "" is an empty diff's patch-id.
    patch_id: str | None = None
    # The digest of the PR's change fragment on `fr` (`fr.triage.approved_fragment`, spec
    # 2026-12-batch-release-fragment-pin R6): the approval holds while the fragment's digest
    # equals it. None on an approval recorded before schema 20, or under `repo`.
    fragment: str | None = None
    # `fragment` on a void the change fragment caused (R7): its head did not move, so it is
    # no label removed.
    voided_by: VoidCause | None = None


RedDelivery = Literal["session", "none"]


class RedHandbackEvent(_Strict):
    """The driver handed red PR #*pr* at *head* back to its session, naming the failing
    *checks* (§C, R10). Needs judgements schema 9. Written by the engine only."""

    kind: Literal["red_handback"]
    at: AwareDatetime
    pr: int
    head: str = Field(min_length=1)
    checks: list[str] = []
    delivered: RedDelivery


class HandbackOwedEvent(_Strict):
    """The wave queue ejected PR #*pr* at *head* for *reason* and owes its session the
    hand-back (R8, written BEFORE the `queue_eject`, so a failed message is retried each
    pass until a later event discharges it, R9). The rest is the eject's own detail, enough
    to rebuild the hand-back. Needs judgements schema 15. Written by the engine only."""

    kind: Literal["handback_owed"]
    at: AwareDatetime
    pr: int
    head: str = Field(min_length=1)
    reason: Literal["conflict", "red"]
    detail: str = ""
    checks: list[str] = []
    paths: list[str] = []
    base: str = ""
    slots: list[int] = []
    decision: str = ""


class EnqueueEvent(_Strict):
    """The driver put PR #*pr* at *head* into the base's merge queue with the base at
    *base* (§D, R13). Needs judgements schema 9. Written by the engine only."""

    kind: Literal["enqueue"]
    at: AwareDatetime
    pr: int
    head: str = Field(min_length=1)
    base: str = Field(min_length=1)
    # What this event records about the PR at *head*: `enqueued` (the write), `ejected` (it
    # left the queue unmerged with the base unmoved: a need, said once), `dequeued` (fr took
    # it out when its approval went), `refused` (the forge refused the enqueue; *detail* has
    # its words). Only `enqueued` means "in the queue".
    outcome: Literal["enqueued", "ejected", "dequeued", "refused"] = "enqueued"
    detail: str = ""


class CloseoutHandbackEvent(_Strict):
    """The driver handed collected close-out *item*'s PR #*pr* back at *head* to its
    session (exit-gates R15, R27): a conflict or failing checks, named in *reason*.
    Recorded on EACH member batch; the budget of one is counted per *item*, across its
    members. `delivered`: `session`, the prompt was sent; `none`, no session could take
    it, so the operator owns it. Needs judgements schema 10. Written by the engine only."""

    kind: Literal["closeout_handback"]
    at: AwareDatetime
    item: str = Field(min_length=1)
    pr: int
    head: str = Field(min_length=1)
    reason: str = ""
    delivered: RedDelivery = "session"


class CloseoutHoldEvent(_Strict):
    """A close-out of this batch was held (*item*: the feature id, or an older collected
    close-out's item), as *reason* says (exit-gates R15; metadata-off-product-branch R9).
    The driver's in-process close-out tries it again once the feature's inputs change (a
    refusal, on each pass that reads the repo); one the removed `fr triage batch closeout` verb
    wrote reads the same. Needs judgements schema 10. Written by the engine only."""

    kind: Literal["closeout_hold"]
    at: AwareDatetime
    item: str = Field(min_length=1)
    reason: str = Field(min_length=1)


class CollectedCloseout(_Strict):
    """One collected close-out (exit-gates R15, §D): the driver's start marker for work
    item *item* on *branch*, recorded before its session starts (gh#883), and what became
    of its PR. Which batches it closed out is the verb's to record (their `closeout`
    events name *branch*), never this marker's: *planned* is only what the session was
    briefed with. `closed`: the PR was closed unmerged, or the verb opened none, so the
    close-out ended without an archive. Needs judgements schema 10. Engine-written."""

    repo: str
    item: str = Field(min_length=1)
    branch: str = Field(min_length=1)
    at: AwareDatetime
    runner: str = "hand"
    handle: str = ""
    planned: list[str] = []
    pr: int | None = None
    merged: bool = False
    closed: bool = False
    # What the verb, on the operator's host, recorded after its push: the ONLY things the
    # driver merges without `approved-fr` (the trust anchor, R15). `head` the pushed SHA,
    # `members` the batches the PR carries, `files` its exact diff against the default
    # branch as `<status>\t<path>` (renames split into D and A), `closes` the issues its
    # body closes. None/empty until recorded.
    head: str | None = None
    members: list[str] = []
    files: list[str] = []
    closes: list[str] = []
    # The heads its PR was handed back at (R27): the budget is the item's, members or not.
    handed: list[str] = []


class ArchiveConflictEvent(_Strict):
    """The forge reported batch's archive PR #*pr* conflicting at *head*, and the driver
    handed it to the close-out (2026-10-14-merge-truth §E, R12). Needs judgements schema
    11. Written by the engine only. Counted apart from a batch PR's `conflict` events,
    which name refused paths and raise the `merge-conflict` Need; this one does neither.

    `delivered`: `session`, the brief was sent to the idle close-out session; `fresh`, a
    new archive-conflict session was started; `held`, the hand-back bound was reached and
    the operator owns it. `handle` is the item messaged or started; None when held."""

    kind: Literal["archive_conflict"]
    at: AwareDatetime
    head: str = Field(min_length=1)
    pr: int
    delivered: ConflictDelivery
    handle: str | None = None


class DeferredEvent(_Strict):
    """An older fr's `fr triage batch defer` took this batch out of wave *wave*'s queue and its
    drain (spec 2026-11-19-wave-merge-queue R24, R29). Still read; it moves nothing since the
    queue has no waves (2026-12-09-gates-and-queue R28). Needs judgements schema 13."""

    kind: Literal["deferred"]
    at: AwareDatetime
    wave: int | None = None


class RequeuedEvent(_Strict):
    """An older fr's `fr triage batch requeue` asked for this batch to join wave *wave*'s
    queue (spec 2026-11-19-wave-merge-queue R24, R29). Still read; it moves nothing since the
    queue has no waves (2026-12-09-gates-and-queue R28). Needs judgements schema 13."""

    kind: Literal["requeued"]
    at: AwareDatetime
    wave: int | None = None


QueueEntryKind = Literal["operator", "legacy"]
"""Schema 17 (spec 2026-12-09-gates-and-queue R29): a PR the operator added, or `legacy`, an
entry of a kind R29 removed, read from an older file (`fr.triage.legacy`) and never planned."""
LegacyEntryKind = Literal["closeout", "export", "archive", "housekeeping"]


class QueueEntryRef(_Strict):
    """One queue entry (spec 2026-11-19-wave-merge-queue R24, R32; gates-and-queue R29): a
    batch, by its id, or any other PR by its number and *kind*. Exactly one of the two forms.
    A `legacy` entry names the kind it was (*was*), and only it does."""

    batch: str | None = None
    pr: int | None = None
    kind: QueueEntryKind | None = None
    was: LegacyEntryKind | None = None

    @model_validator(mode="after")
    def _a_batch_or_a_pr_and_its_kind(self) -> QueueEntryRef:
        as_pr = self.pr is not None or self.kind is not None
        if (self.batch is not None) == as_pr:
            raise ValueError("a queue entry names a batch id, or a PR number and its kind")
        if as_pr and (self.pr is None or self.kind is None):
            raise ValueError("a queue entry's PR needs both `pr` and `kind`")
        if (self.kind == "legacy") != (self.was is not None):
            raise ValueError("a `legacy` queue entry names the kind it `was`, and only it does")
        return self


class QueueOpenEvent(_Strict):
    """The queue opened: the hold was pushed `open` (spec 2026-11-19-wave-merge-queue R24,
    R17). Needs judgements schema 13. Written by the engine only."""

    kind: Literal["queue_open"]
    at: AwareDatetime


class QueueSlotRelease(_Strict):
    """The release commit a slot of a train ends with (spec 2026-12-09-gates-and-queue R35a,
    R56): *sha*, its *kind* and *version* (semver). The slot's combination without it is the
    event's own `sha`. Needs judgements schema 17."""

    sha: str = Field(min_length=1)
    kind: Literal["final", "rc"]
    version: str = Field(min_length=1)


class QueueBuiltEvent(_Strict):
    """Slot *slot* holds combination *sha*: *base*, every entry ahead, then *entry* at
    *head* with *patch_id* (spec 2026-11-19-wave-merge-queue R24, R4). Needs judgements
    schema 13. Written by the engine only."""

    kind: Literal["queue_built"]
    at: AwareDatetime
    slot: int = Field(ge=1)
    sha: str = Field(min_length=1)
    entry: QueueEntryRef
    head: str = Field(min_length=1)
    patch_id: str
    base: str = Field(min_length=1)
    # The commit this combination was built on: *base* for the queue's first entry, else
    # the combination of the entry ahead. The planner rebuilds each slot's chain from it
    # (`fr.triage.wave_queue`); None reads as *base*.
    parent: str | None = None
    # R35a: the release commit on top of *sha* that the slot branch holds, CI tests and the
    # landing pushes; None: the slot carries no release (*sha* is what was pushed)
    release: QueueSlotRelease | None = None
    # gates-and-queue R53: this build is the second test of a red slot without the release
    # it carried (*retest_of*), whose checks *retest_checks* failed with it; green, the
    # release is at fault. Needs judgements schema 17.
    retest_of: QueueSlotRelease | None = None
    retest_checks: list[str] = []


class QueueEjectEvent(_Strict):
    """*entry* left the queue unlanded, for *reason* (spec 2026-11-19-wave-merge-queue
    R24). Needs judgements schema 13. Written by the engine only."""

    kind: Literal["queue_eject"]
    at: AwareDatetime
    entry: QueueEntryRef
    reason: Literal["conflict", "red", "operator"]
    detail: str = ""
    # The head *entry* left at: it re-enters once its head moves (R6, R13). A conflict met
    # at build has no `queue_built` for that head, so the planner cannot rebuild it from the
    # events ahead. Schema 13 like the event itself (`queues:` needs 13); None on an event
    # written without it, which the planner reads from the last build or the batch's
    # `conflict` event (`fr.triage.wave_queue.replay`).
    head: str | None = None
    # The failing check names of a `red` eject (gates-and-queue p5-r11): the state line reads
    # them. Written by fr 17 and later only, under judgements schema 17, which no released
    # fr reads; an event without it is read from its `detail` as before.
    checks: list[str] = []


class QueueLandEvent(_Strict):
    """The queue moved `main` to *main*, landing *entries* (spec 2026-11-19-wave-merge-queue
    R24). Needs judgements schema 13. Written by the engine only."""

    kind: Literal["queue_land"]
    at: AwareDatetime
    main: str = Field(min_length=1)
    # none: a release-only train landed its release commit alone (gates-and-queue R52;
    # schema 17)
    entries: list[QueueEntryRef] = []


class QueueDrainEvent(_Strict):
    """The queue drained at *main*: the hold was pushed `drained` (spec
    2026-11-19-wave-merge-queue R24, R17). Needs judgements schema 13. Engine-written."""

    kind: Literal["queue_drain"]
    at: AwareDatetime
    main: str | None = None


class QueueHaltEvent(_Strict):
    """The queue stopped landing: a landing was *held* (the remote refused the push, or it
    was not a fast-forward: R10, R22, R34) or *stopped* (a forge merge refused, or left a
    tree the queue never tested: R11). Written under `queue.land: <land>` with the default
    branch at *main*; the planner lands nothing more while both still hold, so the halt
    lifts when the operator changes `queue.land` or moves the default branch (spec
    2026-11-19-wave-merge-queue R11, R22, R24, R34), or runs `fr triage queue retry`. A
    *refused* halt (gates-and-queue R35d: a rule or a permission refused the push) does not
    lift when the default branch moves. Needs judgements schema 13 (`refused`: 17)."""

    kind: Literal["queue_halt"]
    at: AwareDatetime
    state: Literal["held", "stopped"]
    detail: str = Field(min_length=1)
    land: Literal["push", "merge"]
    main: str | None = None
    # gates-and-queue R35d: the remote refused the train's push for a reason other than a
    # stale tip (a rule, a permission): the halt holds when `main` moves, until the operator's
    # `fr triage queue retry`. Needs judgements schema 17.
    refused: bool = False


class QueueSlotLostEvent(_Strict):
    """The push of combination *sha* to slot *slot* lost its lease: another writer had
    moved the slot to *found* (None: deleted it). The combination never reached its slot,
    so the planner builds it again, leased on *found*, and a restarted driver never
    re-pushes *sha* (spec 2026-11-19-wave-merge-queue R4, R24). Needs judgements schema 13."""

    kind: Literal["queue_slot_lost"]
    at: AwareDatetime
    slot: int = Field(ge=1)
    sha: str = Field(min_length=1)
    found: str | None = None


class QueueClearedEvent(_Strict):
    """The release cleared the hold, or the driver cleared it under `release: none` (spec
    2026-11-19-wave-merge-queue R24, R18). Needs judgements schema 13. Engine-written."""

    kind: Literal["queue_cleared"]
    at: AwareDatetime
    detail: str = ""


class QueueRetryEvent(_Strict):
    """The operator asked a halted queue to go on (`fr triage queue retry`): every
    `queue_halt` before it no longer stops the queue, so the planner rebuilds and tries the
    landing again; a new refusal is a new halt (spec 2026-11-19-wave-merge-queue R24, R28).
    Needs judgements schema 13. Written by the verb only."""

    kind: Literal["queue_retry"]
    at: AwareDatetime
    detail: str = ""


class QueueReleaseEvent(_Strict):
    """The DevOps stage released `gate:ops-post`-held *entry* (its `fr-queue:release` label)
    at *head* and *patch_id* (spec 2026-11-19-wave-merge-queue R24, R26). *voided* records
    that the release was voided (its diff moved after it; the label was removed): *patch_id*
    is then the one it pinned. An empty *patch_id* is a real release at an empty diff.
    Needs judgements schema 13. Written by the engine only."""

    kind: Literal["queue_release"]
    at: AwareDatetime
    entry: QueueEntryRef
    head: str = Field(min_length=1)
    patch_id: str
    voided: bool = False


class QueuePostmergeDoneEvent(_Strict):
    """The DevOps stage's post-merge ops for *entry* completed (its `fr-queue:postmerge-done`
    label), lifting the barrier (spec 2026-11-19-wave-merge-queue R24, R26). Needs
    judgements schema 13. Written by the engine only."""

    kind: Literal["queue_postmerge_done"]
    at: AwareDatetime
    entry: QueueEntryRef


class QueueApprovalEvent(_Strict):
    """fr recorded `approved-fr` on non-batch *entry* at *head* and *patch_id*; *voided_at*
    is the head that voided it (spec 2026-11-19-wave-merge-queue R24, R12, R32). Needs
    judgements schema 13. Written by the engine only."""

    kind: Literal["approval"]
    at: AwareDatetime
    entry: QueueEntryRef
    head: str = Field(min_length=1)
    patch_id: str | None = None
    voided_at: str | None = None
    fragment: str | None = None  # `ApprovalEvent.fragment` (schema 20)
    voided_by: VoidCause | None = None  # `ApprovalEvent.voided_by` (schema 20)


class QueueTrustedEvent(_Strict):
    """Combination *sha* in slot *slot* (tree *tree*, entry *head* over *base*) is proven by
    its PR's CI: the merge-ref commit *source* holds the same tree, and the gate *checks* ran
    on `pull_request` runs created at or after *since* (and after the merge-ref commit was
    written; that bound is enforced, not recorded), when the queue recorded `main` at
    *base* (spec 2026-11-30-queue-followups-2 R8, R10). The combination reads green while its
    own checks do not fail. Needs judgements schema 16. Written by the engine only, under
    --yes."""

    kind: Literal["queue_trusted"]
    at: AwareDatetime
    slot: int = Field(ge=1)
    sha: str = Field(min_length=1)
    tree: str = Field(min_length=1)
    source: str = Field(min_length=1)
    head: str = Field(min_length=1)
    base: str = Field(min_length=1)
    since: AwareDatetime
    checks: list[str] = Field(min_length=1)


class QueueConflictEvent(_Strict):
    """Building *entry* at *head* onto *onto* met a conflict in *paths* (*detail*: why it
    cannot be built at all, "" for a plain conflict). The planner ejects it on the next pass
    while its head holds (spec 2026-11-19-wave-merge-queue R6). Durable since
    2026-12-09-gates-and-queue R34, so a driver that runs one process per pass meets it as a
    long-lived one does. Needs judgements schema 17. Written by the engine only."""

    kind: Literal["queue_conflict"]
    at: AwareDatetime
    entry: QueueEntryRef
    head: str = Field(min_length=1)
    paths: list[str] = []
    detail: str = ""
    onto: str = ""


class QueueTrialEvent(_Strict):
    """A trial merge of *entry*'s *head* onto *target* left *paths* conflicted (none: clean),
    queue-overlap-authority R5, R6; each (head, target) is tried once. Durable since
    2026-12-09-gates-and-queue R34. Needs judgements schema 17. Written by the engine only."""

    kind: Literal["queue_trial"]
    at: AwareDatetime
    entry: QueueEntryRef
    head: str = Field(min_length=1)
    target: str = Field(min_length=1)
    paths: list[str] = []


class QueueWaitEvent(_Strict):
    """The landing push of *sha* first waited, at `at`, on a check the default branch
    requires and that has not reported on it yet (gh#1905); after `queue.check_wait_minutes`
    the queue is held. Durable since 2026-12-09-gates-and-queue R34. A landing or a halt ends
    every wait. A *sha* behind a prefix of `fr.triage.queue_facts` (`PROOF`, `PROVEN`, `RERUN`,
    `UNREAD`, `READ`) is another wait on that commit. Behind `PUSHED` it is no wait: `resume`
    pushed that slot commit at `at`, which a landing or a halt does not undo. Needs judgements
    schema 17.
    Written by the engine only."""

    kind: Literal["queue_wait"]
    at: AwareDatetime
    sha: str = Field(min_length=1)


class QueueMergedEvent(_Strict):
    """Every PR of the landing that moved the default branch to *main* read merged on the
    forge, so it is never read back again (wave-merge-queue R35, l-errors-r3). Durable since
    2026-12-09-gates-and-queue R34. Needs judgements schema 17. Written by the engine only."""

    kind: Literal["queue_merged"]
    at: AwareDatetime
    main: str = Field(min_length=1)


class QueueTrainOpenEvent(_Strict):
    """A train closed (spec 2026-12-09-gates-and-queue R35b): *members* (entry refs, front
    first, at most `queue.depth`) are built, tested and landed on *base*, the default branch's
    tip when it closed; nothing else is built until it ends. A train built again on a moved
    `main` (R35d) is a new `train_open` with the same members. Needs judgements schema 17.
    Written by the engine only."""

    kind: Literal["train_open"]
    at: AwareDatetime
    base: str = Field(min_length=1)
    members: list[QueueEntryRef] = Field(min_length=1)


class QueueTrainEndEvent(_Strict):
    """The open train ended (R35b): it landed its green prefix and handed back its first red
    slot's PR, or no member was left. The next pass closes the next train. Needs judgements
    schema 17. Written by the engine only."""

    kind: Literal["train_end"]
    at: AwareDatetime
    detail: str = ""
    # R53: the release (its version) the train found at fault, and the checks that failed with
    # it; "" when no release was at fault
    release_fault: str = ""
    checks: list[str] = []


class QueueReleaseTrainEvent(_Strict):
    """A release-only train closed (spec 2026-12-09-gates-and-queue R52): a release was owed for
    `main` as it stood at *base* while no PR was ready, so slot *slot* holds the release commit
    *release* on *base* alone. It is tested and landed like any train and ends with `train_end`.
    Needs judgements schema 17. Written by the engine only."""

    kind: Literal["release_train"]
    at: AwareDatetime
    base: str = Field(min_length=1)
    slot: int = Field(ge=1)
    release: QueueSlotRelease


class QueueReleaseBlockedEvent(_Strict):
    """The release at *version* was found at fault by two trains in a row (R53): *checks*
    failed with it and passed without it. Until a `release_retry`, a train carries no release
    commit, so PRs keep landing. Needs judgements schema 17. Written by the engine only."""

    kind: Literal["release_blocked"]
    at: AwareDatetime
    version: str = Field(min_length=1)
    checks: list[str] = []


class QueueReleaseRetryEvent(_Strict):
    """The operator's `fr triage queue release` (R52, R53): `--retry` lifts a release block;
    `--version` (*version*, semver) asks for a release-only train with that number, which the
    next pass forms. Needs judgements schema 17. Written by the verb only."""

    kind: Literal["release_retry"]
    at: AwareDatetime
    version: str | None = None
    by: str = ""
    # review p10-r1: `--cancel` drops an asked release (pending or refused); no block is lifted
    cancel: bool = False


class QueueTimeoutRun(_Strict):
    """One run of a confirmed CI timeout (spec 2026-12-batch-ci-reliability R10): its id, its
    attempt and the jobs that ran out of time."""

    run: int = Field(ge=1)
    attempt: int = Field(ge=1)
    jobs: list[str] = Field(min_length=1)


class QueueTimeoutEvent(_Strict):
    """A confirmed CI timeout of the candidate at *sha* (spec 2026-12-batch-ci-reliability R11,
    R12, R13, R19): *entry* at *head*, or for a release-only train the release at *version* on
    *base*; *runs* each with its attempt and its timed-out jobs. A plain one is one retry,
    written before the forge is asked to re-run those runs' failed jobs. *asked* is the first
    request the forge answered for that retry, written once it answered (*refused*: its cleaned
    refusal, "" when the re-run started or was running already); the wait for the re-run to
    show runs from it. *held* is the infrastructure hold, for its *cause*: the retries are
    `spent`, or a re-run asked for was `unstarted` within `queue.check_wait_minutes` (*refused*
    as the forge answered); it stands until the operator's `fr triage queue retry` or (for an
    entry) a new head. *excused* are the failed checks the timeout excused as the cut-off jobs'
    gates, as the forge named them (l-security-r2): a late ordinary job reads the same, so the
    hold names them. `fr.triage.wave_queue.replay` folds them. Needs judgements schema 22.
    Written by the engine only."""

    kind: Literal["queue_timeout"]
    at: AwareDatetime
    sha: str = Field(min_length=1)
    entry: QueueEntryRef | None = None
    head: str | None = None
    base: str | None = None
    version: str | None = None
    runs: list[QueueTimeoutRun] = Field(min_length=1)
    held: bool = False
    asked: bool = False
    cause: Literal["spent", "unstarted"] | None = None
    refused: str = ""
    excused: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _one_thing_said_whole(self) -> QueueTimeoutEvent:
        if self.held and self.asked:
            raise ValueError("a queue timeout is a retry, its ask or its hold, not two")
        if self.held != (self.cause is not None):
            raise ValueError("a queue timeout's hold, and only its hold, names its cause")
        if self.refused and not (self.asked or self.cause == "unstarted"):
            raise ValueError("only an ask, or a hold of a re-run never started, was refused")
        return self

    @model_validator(mode="after")
    def _an_entry_at_its_head_or_a_release_on_its_base(self) -> QueueTimeoutEvent:
        entry = (self.entry is not None, bool(self.head), self.version is None, self.base is None)
        release = (self.entry is None, self.head is None, bool(self.version), bool(self.base))
        if not (all(entry) or all(release)):
            raise ValueError(
                "a queue timeout names an entry and its head, or a release's version and base"
            )
        return self


class QueueReleaseRefusedEvent(_Strict):
    """The release program refused the release the operator asked for (review p10-r1): the ask
    is dropped so PR trains go on, and one Need names *reason* until the operator asks again or
    runs `fr triage queue release --cancel`. Needs judgements schema 17. Written by the driver."""

    kind: Literal["release_refused"]
    at: AwareDatetime
    version: str = Field(min_length=1)
    reason: str


QueueEvent = Annotated[
    QueueOpenEvent
    | QueueBuiltEvent
    | QueueEjectEvent
    | QueueLandEvent
    | QueueDrainEvent
    | QueueHaltEvent
    | QueueSlotLostEvent
    | QueueClearedEvent
    | QueueRetryEvent
    | QueueReleaseEvent
    | QueuePostmergeDoneEvent
    | QueueApprovalEvent
    | QueueTrustedEvent
    | QueueConflictEvent
    | QueueTrialEvent
    | QueueWaitEvent
    | QueueMergedEvent
    | QueueTrainOpenEvent
    | QueueTrainEndEvent
    | QueueReleaseTrainEvent
    | QueueReleaseBlockedEvent
    | QueueReleaseRetryEvent
    | QueueReleaseRefusedEvent
    | QueueTimeoutEvent,
    Field(discriminator="kind"),
]


class QueueAddEvent(_Strict):
    """`fr triage queue add --pr <pr>` by forge login *by*: *repo*'s PR *pr* joins *scope*'s
    queue as an operator entry, or, for a batch PR of the scope, is only *preapproved*
    (spec 2026-11-24-wave-queue-gaps R11, R13, R16). Needs judgements schema 14."""

    kind: Literal["queue_add"]
    at: AwareDatetime
    repo: str = Field(min_length=1)
    scope: str = Field(min_length=1)
    pr: int = Field(ge=1)
    by: str = Field(min_length=1)
    preapproved: bool = False


class QueueRemoveEvent(_Strict):
    """`fr triage queue remove --pr <pr>` by forge login *by*: the add of *pr* ends (spec
    2026-11-24-wave-queue-gaps R11, R16). Needs judgements schema 14."""

    kind: Literal["queue_remove"]
    at: AwareDatetime
    repo: str = Field(min_length=1)
    scope: str = Field(min_length=1)
    pr: int = Field(ge=1)
    by: str = Field(min_length=1)


QueueRequest = Annotated[QueueAddEvent | QueueRemoveEvent, Field(discriminator="kind")]


def _time_ordered(events: list[Any], what: str) -> list[Any]:
    """*events*, refused when one precedes the event before it."""
    for earlier, later in zip(events, events[1:], strict=False):
        if later.at < earlier.at:
            raise ValueError(
                f"{what} events must be time-ordered: {later.kind} at {later.at} "
                f"follows {earlier.kind} at {earlier.at}"
            )
    return events


class BaselineRecord(_Strict):
    """The commit a merged gated PR landed with, as the driver found it (spec
    2026-12-batch-landing-evidence R5): what was read and where. *head* is the PR's merged
    head, *merge_commit* the commit its merge made on the base, *merged_at* the forge's own
    merge time. *commit* is the placement branch's commit at that time under quiet and
    stealth, the merge commit under `repo`; *feature* and *run* are what was read there.
    A record whose commit can never be told holds the *reason* instead. Needs judgements
    schema 19. Engine-written."""

    repo: str = Field(min_length=1)  # OWNER/REPO
    pr: int
    head: str = Field(min_length=1)
    merge_commit: str = Field(min_length=1)
    merged_at: str = Field(min_length=1)
    placement: Literal["repo", "quiet", "stealth"]
    commit: str | None = None
    feature: str | None = None
    run: str | None = None
    reason: str | None = None
    runs: list[str] = []
    """With a reason: the runs on the branch that could be the PR's, when more than one could,
    so a later pass names them as the first did (`fr gate pass --run`)."""

    @model_validator(mode="after")
    def _a_commit_or_a_reason(self) -> BaselineRecord:
        if (self.commit is None) == (self.reason is None):
            raise ValueError("a baseline record holds either a commit or a reason")
        return self


class QueueRecord(_Strict):
    """One merge queue (spec 2026-11-19-wave-merge-queue R24): *repo*'s queue in *scope*,
    started from *base*, and its events in order. A restarted driver resumes from these and
    the forge. Needs judgements schema 13. Since schema 17 a record names no wave (one
    continuous queue per repo, 2026-12-09-gates-and-queue R28, R57): an older file's `wave`
    is dropped by `fr.triage.legacy`."""

    repo: str = Field(min_length=1)  # OWNER/REPO
    scope: str = Field(min_length=1)
    base: str = Field(min_length=1)
    events: list[QueueEvent] = []

    @field_validator("events")
    @classmethod
    def _events_are_time_ordered(cls, v: list[QueueEvent]) -> list[Any]:
        return _time_ordered(v, "queue")


SCHEMA_13_EVENTS = frozenset(
    {
        "queue_open",
        "queue_built",
        "queue_eject",
        "queue_land",
        "queue_drain",
        "queue_halt",
        "queue_slot_lost",
        "queue_cleared",
        "queue_retry",
        "queue_release",
        "queue_postmerge_done",
        "deferred",
        "requeued",
    }
)
"""The event kinds only a schema 13 `judgements.yaml` may carry (wave-merge-queue R24). A
queue's `approval` is in no set: `queues:` itself needs schema 13."""

SCHEMA_15_EVENTS = frozenset({"handback_owed"})
"""The event kinds only a schema 15 `judgements.yaml` may carry (batch-driver-truth R8)."""

SCHEMA_16_EVENTS = frozenset({"queue_trusted"})
"""The event kinds only a schema 16 `judgements.yaml` may carry (queue-followups-2 R10)."""

SCHEMA_17_EVENTS: frozenset[str] = frozenset(
    {
        "queue_conflict",
        "queue_trial",
        "queue_wait",
        "queue_merged",
        "train_open",
        "train_end",
        "release_train",
        "release_blocked",
        "release_retry",
        "release_refused",
    }
)
"""The event kinds only a schema 17 `judgements.yaml` may carry (gates-and-queue R34, R57): the
facts a queue decision reads that a driver once kept in memory (build conflicts, trial results,
check waits, read-back landings), a train's start and end (R35b), a release-only train (R52) and
a release's block and retry (R53) and an asked release's refusal (review p10-r1).
17's other shape changes are the entry kinds (R29), a halt's
`refused` (R35d), a slot's `release` and retest (R35a, R53), a train end's `release_fault` and a
landing with no entry (R52)."""

SCHEMA_22_EVENTS: frozenset[str] = frozenset({"queue_timeout"})
"""The event kinds only a schema 22 `judgements.yaml` may carry (2026-12-batch-ci-reliability
R11): a confirmed CI timeout's retry or hold."""

SCHEMA_3_EVENTS = frozenset({"closeout", "post_merge"})
"""The event kinds only a schema 3 `judgements.yaml` may carry (wave-driver §A)."""
SCHEMA_5_EVENTS = frozenset({"conflict"})
"""The event kinds only a schema 5 `judgements.yaml` may carry (verification-strategies §G)."""
SCHEMA_6_EVENTS = frozenset({"claims_released"})
"""The event kinds only a schema 6 `judgements.yaml` may carry (triage-claims §3.H)."""
SCHEMA_8_EVENTS = frozenset({"claim_taken"})
"""The event kinds only a schema 8 `judgements.yaml` may carry (gh#1120)."""
SCHEMA_9_EVENTS = frozenset({"update", "approval", "red_handback", "enqueue"})
"""The event kinds only a schema 9 `judgements.yaml` may carry (merge-train-safety §B)."""
SCHEMA_10_EVENTS = frozenset({"closeout_handback", "closeout_hold"})
"""The event kinds only a schema 10 `judgements.yaml` may carry (exit-gates R27)."""
SCHEMA_11_EVENTS = frozenset({"archive_conflict"})
"""The event kinds only a schema 11 `judgements.yaml` may carry (merge-truth §E)."""

# Every schema-gated event kind, with the judgements schema it first appears in: the one
# table `Judgements` refuses a too-low stamp from.
_EVENT_SCHEMAS: tuple[tuple[int, frozenset[str]], ...] = (
    (3, SCHEMA_3_EVENTS),
    (5, SCHEMA_5_EVENTS),
    (6, SCHEMA_6_EVENTS),
    (7, frozenset({"replacement"})),
    (8, SCHEMA_8_EVENTS),
    (9, SCHEMA_9_EVENTS),
    (10, SCHEMA_10_EVENTS),
    (11, SCHEMA_11_EVENTS),
    (13, SCHEMA_13_EVENTS),
    (15, SCHEMA_15_EVENTS),
    (16, SCHEMA_16_EVENTS),
    (17, SCHEMA_17_EVENTS),
    (22, SCHEMA_22_EVENTS),
)


BatchEvent = Annotated[
    DispatchEvent
    | CancelEvent
    | CloseoutEvent
    | PostMergeEvent
    | ConflictEvent
    | ClaimsReleasedEvent
    | ReplacementEvent
    | ClaimTakenEvent
    | UpdateEvent
    | ApprovalEvent
    | RedHandbackEvent
    | EnqueueEvent
    | CloseoutHandbackEvent
    | CloseoutHoldEvent
    | ArchiveConflictEvent
    | DeferredEvent
    | RequeuedEvent
    | HandbackOwedEvent,
    Field(discriminator="kind"),
]


WaivableStage = Literal["merged", "partial", "obsolete", "cancelled", "abandoned", "left-scope"]
"""The finished stages a prerequisite may be waived at (2026-12-batch-prerequisite-ancestry R9):
`fr.triage.batch.CLOSED_OUT`."""


class Waiver(_Strict):
    """The operator let a batch start without *prerequisite*'s landing (spec
    2026-12-batch-prerequisite-ancestry R9). It counts only while the prerequisite stays at
    *stage*; it never lifts an `ops-post` hold. Not an event: a batch with no events reads as
    never dispatched. Needs judgements schema 21. Written by `fr triage batch waive` only."""

    prerequisite: str
    stage: WaivableStage
    reason: str = Field(min_length=1)
    at: AwareDatetime

    @field_validator("reason")
    @classmethod
    def _reason_is_said(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("a waiver needs a reason")
        return v


class Batch(_Strict):
    """A group of judged issues delivered as one run (spec §3.A).

    Structural rules hold here, from the file alone: the id is a slug, `ids` is
    non-empty, each id is a key (normalised like `Pattern.ids`) and all name one
    repo, and `events` is time-ordered. That every member is judged is the
    enclosing `Judgements`' rule; the open-batch rule needs facts, so it is
    `fr.triage.batch`'s.
    """

    id: str
    title: str
    ids: list[str] = Field(min_length=1)
    rationale: str = ""
    order: int | None = None
    wave: int | None = None
    after: list[str] = []  # ids of batches it waits for, `batch.dependency_state_at` (schema 3)
    bump: Bump = "patch"
    skill: BatchSkill = "goal"
    launch: Launch = Launch()
    events: list[BatchEvent] = []
    waivers: list[Waiver] = []  # prerequisites it may start without (schema 21)

    @field_validator("id", mode="before")
    @classmethod
    def _id_is_a_slug(cls, v: object) -> object:
        """Lowercased first, so `Lifecycle` and `lifecycle` are one batch id."""
        if not isinstance(v, str) or not BATCH_ID_RE.match(v.lower()):
            raise ValueError(f"batch id must match {BATCH_ID_RE.pattern}, got {v!r}")
        return v.lower()

    @field_validator("ids")
    @classmethod
    def _ids_are_keys_of_one_repo(cls, v: list[str]) -> list[str]:
        keys = _keys(v, "batch ids")
        twice = sorted({k for k in keys if keys.count(k) > 1})
        if twice:
            # Review r2p-f5: caught here, or the open-batch rule later reports the
            # batch clashing with itself ("is in x, x").
            raise ValueError(f"a batch lists {', '.join(twice)} more than once")
        repos = sorted({k.rpartition("#")[0] for k in keys})
        if len(repos) > 1:
            raise ValueError(f"a batch's members must be in one repo, got {repos}")
        return keys

    @field_validator("after")
    @classmethod
    def _after_are_slugs(cls, v: list[str]) -> list[str]:
        """Lowercased like `id`, a slug each, listed once."""
        out = [x.lower() if isinstance(x, str) else x for x in v]
        bad = [x for x in out if not isinstance(x, str) or not BATCH_ID_RE.match(x)]
        if bad:
            raise ValueError(f"`after` names batch ids (slugs), got {bad!r}")
        twice = sorted({x for x in out if out.count(x) > 1})
        if twice:
            raise ValueError(f"`after` lists {', '.join(twice)} more than once")
        return out

    @field_validator("events")
    @classmethod
    def _events_are_time_ordered(cls, v: list[BatchEvent]) -> list[Any]:
        return _time_ordered(v, "batch")

    @field_validator("waivers")
    @classmethod
    def _one_waiver_per_prerequisite(cls, v: list[Waiver]) -> list[Waiver]:
        named = [w.prerequisite for w in v]
        twice = sorted({p for p in named if named.count(p) > 1})
        if twice:
            raise ValueError(f"a batch waives {', '.join(twice)} more than once")
        return v

    @property
    def repo_name(self) -> str:
        """The `<repo-name>` part every member key shares."""
        return self.ids[0].rpartition("#")[0]


class Export(_Strict):
    """One wave's state export by the driver (spec 2026-10-05-triage-pages-goal §G).
    Needs judgements schema 4. Written by the engine only.

    `pr` is None when the export changed nothing, so no PR was opened; `merged` is set
    once the driver merged the PR."""

    wave: str  # the wave key, `str(batch.wave)`
    repo: str  # OWNER/REPO
    at: AwareDatetime  # when the export was recorded
    pr: int | None = None
    # The SHA the merge is pinned to: the commit the driver pushed, or the head of the
    # PR it adopted. A commit anyone else pushes to the branch never merges (R13).
    head: str | None = None
    merged: bool = False
    # The PR was closed without a merge (p4-r6): the entry no longer covers its wave,
    # which is owed again and re-exported on a fresh PR.
    closed: bool = False

    @field_validator("wave", mode="before")
    @classmethod
    def _wave_key(cls, v: object) -> object:
        """A wave written as a number is the same key as its string."""
        return str(v) if isinstance(v, int) and not isinstance(v, bool) else v


class Judgements(_Strict):
    """`judgements.yaml`. Schema 1 files load as zero batches (spec §3.A)."""

    schema_: Literal[
        1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23
    ] = Field(1, alias="schema")
    ranked_at: date | None = None
    tiers: list[Tier] = []
    issues: dict[str, Judgement] = {}
    patterns: list[Pattern] = []
    batches: list[Batch] = []
    features: list[Feature] = []  # manually listed groups at any stamp, epic groups from 18
    exports: list[Export] = []  # the driver's per-wave state exports; schema 4
    closeouts: list[CollectedCloseout] = []  # collected close-out start markers; schema 10
    queues: list[QueueRecord] = []  # the wave merge queues (wave-merge-queue R24); schema 13
    queue_requests: list[QueueRequest] = []  # operator entries (wave-queue-gaps R11); 14
    baselines: list[BaselineRecord] = []  # each merged PR's landing (batch-landing-evidence); 19

    @model_validator(mode="before")
    @classmethod
    def _old_queues_through_the_frozen_reader(cls, data: object) -> object:
        """A file stamped 16 or lower reads its `queues:` through `fr.triage.legacy` (gates-and-
        queue R29, R57): an entry of a removed kind comes out `legacy`."""
        if not isinstance(data, dict) or "queues" not in data:
            return data
        stamp = data.get("schema", data.get("schema_", 1))
        if type(stamp) is int and stamp < 17:
            from fr.triage.legacy import upgrade_queues

            return {**data, "queues": upgrade_queues(data["queues"])}
        return data

    @field_validator("issues", mode="before")
    @classmethod
    def _keys_are_repo_hash_number(cls, v: object) -> object:
        """Validate the key grammar, then normalise; a case-only collision is a conflict."""
        if not isinstance(v, dict):
            return v  # pydantic reports the wrong type
        bad = _bad_keys(list(v))
        if bad:
            raise ValueError(f"judgement keys must be '<repo-name>#<number>', got {bad!r}")
        out: dict[str, object] = {}
        seen: dict[str, str] = {}
        for key, value in v.items():
            canon = normalize_key(key)
            if canon in seen:
                raise ValueError(
                    f"judgement keys {seen[canon]!r} and {key!r} conflict: keys are "
                    "case-insensitive, so they name the same issue"
                )
            seen[canon] = key
            out[canon] = value
        return out

    def duplicate_targets(self) -> set[str]:
        """Every key some judgement names as its original (`duplicate_of`)."""
        return {j.duplicate_of for j in self.issues.values() if j.duplicate_of}

    @model_validator(mode="after")
    def _duplicate_fields_are_coherent(self) -> Judgements:
        """`distinct_from` never names the issue itself, and no key is in both fields (spec
        triage-dedupe §3.A). A `duplicate_of` self reference is the next validator's; a
        chain loads and `check` reports it as `duplicate_chained` (triage-pages-goal)."""
        for key, j in self.issues.items():
            if key in j.distinct_from:
                raise ValueError(f"{key}: distinct_from names the issue itself")
            if j.duplicate_of and j.duplicate_of in j.distinct_from:
                raise ValueError(
                    f"{key}: {j.duplicate_of} is in both duplicate_of and distinct_from"
                )
        return self

    @model_validator(mode="after")
    def _no_judgement_duplicates_itself(self) -> Judgements:
        own = sorted(k for k, j in self.issues.items() if j.duplicate_of == k)
        if own:
            raise ValueError(f"{own} name their own key as duplicate_of")
        return self

    @model_validator(mode="after")
    def _tiers_are_declared(self) -> Judgements:
        declared = {t.n for t in self.tiers}
        undeclared = sorted({j.tier for j in self.issues.values()} - declared)
        if undeclared:
            raise ValueError(f"judgements name undeclared tiers {undeclared}")
        return self

    @model_validator(mode="after")
    def _batch_members_are_judged_and_ids_unique(self) -> Judgements:
        """Every member is judged, and batch ids are unique (ids are already
        lowercased, so this is the case-insensitive check spec §3.A asks for)."""
        seen: set[str] = set()
        for batch in self.batches:
            if batch.id in seen:
                raise ValueError(
                    f"batch ids must be unique (case-insensitively): {batch.id!r} appears twice"
                )
            seen.add(batch.id)
            unjudged = [k for k in batch.ids if k not in self.issues]
            if unjudged:
                raise ValueError(f"batch {batch.id!r}: members {unjudged} are not judged")
        return self

    @model_validator(mode="after")
    def _one_baseline_per_pr(self) -> Judgements:
        if self.baselines and self.schema_ < 19:
            raise ValueError(
                f"`baselines:` needs schema 19, but this file is stamped schema {self.schema_}"
            )
        twice = [k for k, n in Counter((b.repo, b.pr) for b in self.baselines).items() if n > 1]
        if twice:
            named = ", ".join(f"{repo}#{pr}" for repo, pr in twice)
            raise ValueError(f"`baselines:` holds more than one record for {named}")
        return self

    @model_validator(mode="after")
    def _epic_features_need_schema_18(self) -> Judgements:
        if self.schema_ < 18 and any(f.epic is not None for f in self.features):
            raise ValueError("ranked epic features need judgements schema 18")
        return self

    @model_validator(mode="after")
    def _entry_keys_need_schema_23(self) -> Judgements:
        if self.schema_ < 23 and any(
            f.chart is not None or f.assessed_at is not None or f.parked is not None
            for f in self.features
        ):
            raise ValueError(
                "a ranked feature's chart, assessed_at and parked need judgements schema 23"
            )
        return self

    @model_validator(mode="after")
    def _batches_need_schema_2(self) -> Judgements:
        """Batches exist only under schema 2 or 3 (spec §3.A); `wave` and `after`
        only under 3 (wave-driver §A). A stamp below what a file carries is a writer
        that forgot to restamp, and an older reader cannot hold it, so it is refused
        rather than loaded."""
        if self.batches and self.schema_ < 2:
            raise ValueError(
                f"`batches:` needs schema 2 or 3, but this file is stamped schema {self.schema_}"
            )
        if self.schema_ < 3 and any(b.wave is not None or b.after for b in self.batches):
            raise ValueError(
                f"`wave` and `after` need schema 3, but this file is stamped schema {self.schema_}"
            )
        if self.closeouts and self.schema_ < 10:
            raise ValueError(
                f"`closeouts:` needs schema 10, but this file is stamped schema {self.schema_}"
            )
        if self.exports and self.schema_ < 4:
            raise ValueError(
                f"`exports:` needs schema 4, but this file is stamped schema {self.schema_}"
            )
        if self.queue_requests and self.schema_ < 14:
            raise ValueError(
                f"`queue_requests:` needs schema 14, but this file is stamped schema {self.schema_}"
            )
        _time_ordered(list(self.queue_requests), "queue_requests")
        if self.queues and self.schema_ < 13:
            raise ValueError(
                f"`queues:` needs schema 13, but this file is stamped schema {self.schema_}"
            )
        if self.schema_ < 13 and any(
            isinstance(e, ApprovalEvent) and e.patch_id is not None
            for b in self.batches
            for e in b.events
        ):
            raise ValueError("an approval's `patch_id` needs schema 13")
        if self.schema_ < 13 and any(
            isinstance(e, UpdateEvent) and e.patch_id is not None
            for b in self.batches
            for e in b.events
        ):
            raise ValueError("an update's `patch_id` needs schema 13")
        approvals: list[ApprovalEvent | QueueApprovalEvent] = [
            *(e for b in self.batches for e in b.events if isinstance(e, ApprovalEvent)),
            *(e for q in self.queues for e in q.events if isinstance(e, QueueApprovalEvent)),
        ]
        if self.schema_ < 20 and any(
            e.fragment is not None or e.voided_by is not None for e in approvals
        ):
            raise ValueError("an approval's `fragment` and `voided_by` need schema 20")
        if self.schema_ < 21 and any(b.waivers for b in self.batches):
            raise ValueError(
                f"a batch's `waivers` need schema 21; this file is stamped schema {self.schema_}"
            )
        if self.schema_ < 14 and any(
            isinstance(e, ConflictEvent) and (e.onto is not None or e.reissue)
            for b in self.batches
            for e in b.events
        ):
            raise ValueError("a conflict's `onto` and `reissue` need schema 14")
        if self.schema_ < 17 and any(
            isinstance(e, QueueHaltEvent) and e.refused for q in self.queues for e in q.events
        ):
            raise ValueError("a halt's `refused` needs schema 17")
        if self.schema_ < 17 and any(
            isinstance(e, QueueBuiltEvent) and e.release is not None
            for q in self.queues
            for e in q.events
        ):
            raise ValueError("a slot's `release` needs schema 17")
        if self.schema_ < 17 and any(
            (isinstance(e, QueueBuiltEvent) and e.retest_of is not None)
            or (isinstance(e, QueueLandEvent) and not e.entries)
            for q in self.queues
            for e in q.events
        ):
            raise ValueError("a slot's retest and a landing with no entry need schema 17")
        carried: set[str] = {e.kind for b in self.batches for e in b.events}
        carried |= {e.kind for q in self.queues for e in q.events}
        if self.schema_ < 12 and any(
            isinstance(e, ReplacementEvent) and (e.recover or e.target_pane or e.session)
            for b in self.batches
            for e in b.events
        ):
            raise ValueError("recovery ownership metadata needs schema 12")
        for needs, kinds in _EVENT_SCHEMAS:
            late = sorted(carried & kinds)
            if self.schema_ < needs and late:
                raise ValueError(
                    f"`{'`, `'.join(late)}` events need schema {needs}, but this file is "
                    f"stamped schema {self.schema_}"
                )
        return self


# ------------------------------------------------------------------- loaders


def _check_schema(
    path: Path, data: object, expected: int | tuple[int, ...], remedy: str = ""
) -> dict[str, Any]:
    if not isinstance(data, dict):
        raise TriageError(f"{path}: expected a mapping at the top level")
    accepted = (expected,) if isinstance(expected, int) else expected
    value = data.get("schema")
    # `type(...) is int`, not `==`: True == 1 == 1.0, and pydantic's Literal[1]
    # accepts all three, so `schema: true` would otherwise load (r-p2-schema-strict).
    if type(value) is not int or value not in accepted:
        suffix = f"; {remedy}" if remedy else ""
        reads = " or ".join(str(v) for v in accepted)
        if type(value) is int and value > max(accepted):
            raise NewerStateSchema(
                path,
                value,
                max(accepted),
                f"{path}: unsupported schema {value}, written by a newer fr (this fr reads up "
                f"to {max(accepted)}); install an fr that reads schema {value}",
            )
        raise TriageError(
            f"{path}: unsupported schema {value!r} (this fr reads schema {reads}){suffix}"
        )
    return data


def load_facts(path: Path) -> Facts:
    """Read `facts.json`, refusing a bad schema or shape with *path* in the message."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise TriageError(f"{path}: cannot read facts: {exc}") from exc
    # A facts.json collected before R16 may carry a set `export` in a repo's config; the key
    # is retired, so it is dropped here (the refusal stays for `.fr/triage.yaml` itself).
    configs = data.get("config") if isinstance(data, dict) else None
    for conf in configs.values() if isinstance(configs, dict) else ():
        if isinstance(conf, dict):
            conf.pop("export", None)
    try:
        facts = Facts.model_validate(_check_schema(path, data, FACTS_READS, "re-run collect"))
    except ValidationError as exc:
        raise TriageError(f"{path}: invalid facts: {exc}") from exc
    if facts.schema_ < 22:
        # A file written before the association was read kept an outside author's body
        # (triage-intake R3), one written before 16 kept every ineligible issue's title
        # and the text of issues the label alone admitted (2026-11-22-triage-hardening R1),
        # and one below 22 holds digests that did not pin comments and PR titles of any
        # author (2026-11-28-triage-privacy R4, R6): judge it as collect does, with every
        # admission unread, so no reader sees outsider text.
        from fr.triage.collect import _withhold_untrusted

        unread = [i.model_copy(update={"admit_read": False}) for i in facts.issues]
        facts = _withhold_untrusted(facts.model_copy(update={"issues": unread}))
    from fr.triage.config_trust import restore_collected

    return restore_collected(facts)


def load_scope_facts(path: Path, scope: Scope) -> Facts:
    """`load_facts`, refusing facts collected for any scope but *scope* (gh#886)."""
    facts = load_facts(path)
    if not facts.matches(scope):
        raise TriageError(
            f"{path}: these facts are for the {facts.kind} scope {facts.scope}, not the "
            f"{scope.kind} scope {scope.name}; collect this scope, or point --dir at its "
            "own state directory"
        )
    return facts


def parse_judgements(data: object, path: Path) -> Judgements:
    """Validate loaded YAML against the supported schemas and the judgements model."""
    return Judgements.model_validate(_check_schema(path, data, JUDGEMENTS_READS))


def load_judgements(path: Path) -> Judgements:
    """Read `judgements.yaml`, refusing a bad schema or shape with *path* in the message."""
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        raise TriageError(f"{path}: cannot read judgements: {exc}") from exc
    try:
        return parse_judgements(data, path)
    except ValidationError as exc:
        raise TriageError(f"{path}: invalid judgements: {exc}") from exc

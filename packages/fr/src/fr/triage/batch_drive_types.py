"""The drive pass's value types: the verdicts, the action kinds, a live PR, an admitted queue
entry and an action (spec 2026-11-27-triage-leaves-split R1). Split out of `batch_drive` so
its leaves can build actions without importing the pass, which re-exports every name here.

Standard library only.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal

ChecksVerdict = Literal["green", "pending", "failing"]
ActionKind = Literal[
    "adopt",
    "dispatch",
    "blocked",
    "held",
    "warn",
    "foreign",
    "close",
    "dedupe",
    "claim",
    "refresh",
    "release",
    "settle",
    "conflict-probe",
    "archive-conflict",
    "awaiting-live",
    "gate-pass",
    "gate-held",
    "ledger-unread",
    "post-merge",
    "closeout-held",
    "eject-handback",
    "closeout-fr",
    "ci-rerun",
]


@dataclass(frozen=True)
class RerunVerdict:
    """What a failing head's CI asks (batch-driver-resilience R11-R13): `rerun` the failed jobs
    of *runs*, `wait` for a re-run under way, or `red` (hand the PR back). Decided by
    `fr.triage.ci_rerun.rerun_verdict`; the type lives here so a live PR can carry it."""

    kind: Literal["rerun", "wait", "red"]
    runs: tuple[int, ...] = ()


EXPORT_PREFIX = "chore/triage-state-"  # + `<scope id>-wave-<N>` (gh#1101)
"""The head of a retired per-wave state-export PR (spec 2026-12-03-metadata-off-product-branch
R16: the driver opens none now). Kept to recognise one that is still open as no batch's PR
and no archive's: it is not in `ARCHIVE_PREFIXES`."""

CONFLICTING = "CONFLICTING"
"""The forge's `mergeable` for a PR that cannot merge cleanly (merge-truth R12)."""


@dataclass(frozen=True)
class LivePr:
    """A PR as the forge shows it now: a batch PR, or an archive PR candidate."""

    number: int
    state: str  # OPEN | MERGED | CLOSED
    draft: bool
    head: str
    checks: ChecksVerdict = "green"
    failing: tuple[str, ...] = ()
    head_ref: str = ""
    files: tuple[str, ...] = ()
    # From the repo itself, by an allowed author (`fr.triage.batch.distrust`). False
    # unless the command checked it: an archive PR is attributed only when True (gh#936).
    trusted: bool = False
    # The branch the PR merges into, as the forge says now; "" when not read. An archive
    # PR is merged only into the default branch.
    base: str = ""
    # Its labels as read now; None when not read. `gate:ops-pre` without `-passed` holds
    # the merge (fr-ops R14): the planner plans no merge or enqueue for it.
    labels: tuple[str, ...] | None = None
    # GitHub's `mergeable` (MERGEABLE | CONFLICTING | UNKNOWN) and `mergeStateStatus`, ""
    # when not read. A CONFLICTING archive PR is never merged (merge-truth R12).
    mergeable: str = ""
    merge_state: str = ""
    url: str = ""  # the PR's page; "" when not read (batch-merge-readiness R6's links)
    # What its failing CI asks (batch-driver-resilience R12): re-run, wait, or hand back red;
    # None when not read, which is red.
    rerun: RerunVerdict | None = None


@dataclass(frozen=True)
class Admitted:
    """An operator entry whose `approved-fr` the driver recorded on the queue's events
    (spec 2026-12-09-gates-and-queue R29: the one non-batch entry). *pr* is the PR at the head
    the approval was settled at, which is the head the queue builds; *at* is when it was
    approved, which orders it."""

    repo: str
    pr: LivePr
    at: datetime | None = None

    @property
    def key(self) -> str:
        return f"operator#{self.pr.number}"


@dataclass(frozen=True)
class Action:
    kind: ActionKind
    batch: str
    detail: str
    pr: int | None = None
    head: str = ""
    archived: int | None = None  # adopt: the close-out event's `archived`
    # close: the item ids whose sessions to close
    items: tuple[str, ...] = ()
    # a wave key
    wave: str | None = None
    # claim, refresh, release, settle: the issue key; a close-out's: the feature or hold item
    key: str = ""
    red: bool = False  # warn: a failing batch PR, which the driver tries to recover (§C)
    checks: tuple[str, ...] = ()  # warn (red): the failing check names
    gate: str = ""  # gate-pass: the post-merge gate instance whose rows all read walked
    envs: tuple[str, ...] | None = None  # gate-pass: the run's environment order (R6a)
    run: str | None = None  # gate-pass: the run, named in a refusal's walker command
    # awaiting-live, gate-pass of a merged PR outside every batch (`batch` is ""): its repo
    repo: str = ""
    branch: str = ""  # archive-conflict: the archive PR's head branch (merge-truth R12)
    runs: tuple[int, ...] = ()  # ci-rerun: the Actions runs whose failed jobs are re-run


def _wrong_base(live: LivePr, default: str) -> str:
    """Why *live* is not based on the default branch, or "" (p4-r15). An unknown base
    is never the default."""
    if default and live.base == default:
        return ""
    return f"is based on {live.base or 'an unknown branch'}, not {default or 'the default branch'}"


SAYS_NOTHING_TWICE = frozenset({
    "close", "claim", "refresh", "release", "settle", "conflict-probe",
    "gate-held", "gate-pass", "awaiting-live", "eject-handback",
})  # fmt: skip
"""The actions whose empty outcome is "nothing new to say", an earlier pass having said it: no
line then, where any other kind's empty outcome prints the action's detail."""


@dataclass(frozen=True)
class GatedRow:
    """A matrix row a post-merge gate gates, as the default branch reads it (exit-gates
    R13, R14): whether it reads `walked` there, and the issues (`owner/repo#n`) it cites."""

    id: str
    gate: str
    walked: bool
    issues: tuple[str, ...] = ()
    left_out: bool = False
    """It reads walked as it stands, but not once the walks its PR's landing already held are
    left out (spec 2026-12-batch-landing-evidence R7): one of those walks is among its own, and
    the walks recorded after the landing do not walk it alone. Set only by a read with a
    landing baseline."""


@dataclass(frozen=True)
class GateLedger:
    """A landed batch's merged PR as the gate ledger (R14): its number and labels, and the
    rows its post-merge gates gate. `rows` is None when they were not read (the board,
    which reads no clone; an unreadable default branch): no label and no pass is planned
    from an unknown."""

    pr: int
    labels: frozenset[str]
    rows: tuple[GatedRow, ...] | None = None
    # The run-level gate, and whether any row inherits it (p4-r3): a run gate no row
    # inherits is never passed by walked rows, only by `fr gate pass`.
    run_gate: str = "none"
    run_gate_inherited: bool = False
    # fr-ops R13: `ops-post` holds because the run's plan has ops, so walked rows never pass it.
    ops_promoted: bool = False
    # The ops-post instances the ops promote (tester-gate-walker R2a): never passed by rows.
    promoted: frozenset[str] = frozenset()
    # The plan's ops could not be read (l-errors-r4): no ops-post instance passes by rows.
    promotion_unknown: bool = False
    run: str | None = None  # the run id, for a refused pass's walker command
    # The run's spec's environment order (tester-gate-walker R6a); None: no run read.
    envs: tuple[str, ...] | None = None
    # What holds each post-merge instance, by `gate_blockers` (gate-blockers-shared R1): the
    # lines per instance (empty: nothing holds it) and, per instance it could not be computed
    # for, why. A pass is planned only from a known, empty entry.
    blockers: Mapping[str, tuple[str, ...]] = field(default_factory=dict)
    blockers_unknown: Mapping[str, str] = field(default_factory=dict)
    # Why the commit the PR landed with cannot be told (spec 2026-12-batch-landing-evidence
    # R6): its gates then stay with their walkers, and `rows` is None.
    unknown: str | None = None
    unknown_runs: tuple[str, ...] = ()  # the runs that could be the PR's, when more than one
    unknown_cause: str = ""  # what a once-only report of `unknown` keys on
    by_hand: bool = True  # whether `fr gate pass` passes it here (not under stealth)
    planless: bool = False  # a debug run with no plan, whose ops the driver never reads


@dataclass(frozen=True)
class LooseLedger:
    """A merged gated PR no open batch delivered, as the gate ledger (spec
    2026-11-28-tester-gate-auto-pass R1, R8): its repo, number and head branch (the
    branch the run cursor that delivered it names) and its `GateLedger`."""

    repo: str
    number: int
    head_ref: str
    ledger: GateLedger

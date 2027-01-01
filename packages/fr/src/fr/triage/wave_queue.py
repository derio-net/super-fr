"""The merge queue's planner, as a pure function (spec 2026-11-19-wave-merge-queue §A, §C,
§M), as spec 2026-12-09-gates-and-queue R28 leaves it: one continuous queue per repo, with no
waves, no open or drained phase and no hold.

`plan_queue(snapshot)` returns what one driver pass does with one repo's queue: build ready
entries, whatever their batch's wave, into its slots, land the longest green prefix, rebuild
on a foreign move of `main`, eject a red or conflicting entry, and the Needs the operator
owns. The command layer builds the `QueueSnapshot` from the judgements,
the forge and the clone, and executes the actions; this module only decides.

Like `fr.triage.batch_drive`, it runs no git, reaches no forge and reads no clock: the time
is `QueueSnapshot.now`. `tests/unit/test_wave_queue_planner.py` pins that.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Literal

from fr.gates import FinalEnvs, env_of, holds_final
from fr.labels import APPROVED_FR, held_gates
from fr.queue_enforcement import Enforcement
from fr.triage.approval import ApprovalVerdict, Unlabelled, undecided, undecided_why
from fr.triage.batch import BatchStage, same_file
from fr.triage.batch_drive_types import LivePr
from fr.triage.handback_rules import conflict_decision, red_decision
from fr.triage.label_trust import Unread
from fr.triage.model import (
    ApprovalEvent,
    Batch,
    ConflictEvent,
    CursorPosition,
    CursorRead,
    QueueBuiltEvent,
    QueueDrainEvent,
    QueueEjectEvent,
    QueueEntryKind,
    QueueEntryRef,
    QueueHaltEvent,
    QueueLandEvent,
    QueueRecord,
    QueueReleaseBlockedEvent,
    QueueReleaseRefusedEvent,
    QueueReleaseRetryEvent,
    QueueReleaseTrainEvent,
    QueueRetryEvent,
    QueueSlotLostEvent,
    QueueSlotRelease,
    QueueTimeoutEvent,
    QueueTrainEndEvent,
    QueueTrainOpenEvent,
)
from fr.triage.path_match import Expected, shared_paths
from fr.triage.queue_handback import (
    aimed,
    brief_mode,
    hold_lineage,
    lineage_actions,
    merge_clause,
    reissue_actions,
    trial_actions,
    trial_ejects,
    unread_files_warns,
)
from fr.triage.queue_timeout import (
    HOLD_STATE,
    TimeoutFold,
    Timeouts,
    action_state,
    hold_action,
    hold_needs,
    hold_state,
    release_hold_line,
    release_on_hold,
    retry_action,
    step,
    timed_out,
    timeout_asks,
    unread_need,
)
from fr.triage.regen import is_generated

if TYPE_CHECKING:
    from fr.triage.ci_timeout import Timeout
    from fr.triage.readiness import Readiness

QueueActionKind = Literal[
    "queue-build",
    "queue-land",
    "queue-eject",
    "queue-rebuild",
    "queue-post-merge",
    "queue-held",
    "queue-need",
    "queue-warn",
    "queue-reissue",  # wave-queue-gaps R2: a hand-back re-issued on the new stack target
    "queue-carry",  # R4: a head carrying a dead combination, held and briefed
    "queue-trial",  # queue-overlap-authority R5: merge a waiting head onto the stack target
    "queue-train",  # gates-and-queue R35b: a train of `entries` closes on `base`
    "queue-train-end",  # R35b: the open train ends (recorded only if nothing failed to land)
    "queue-release-train",  # R52: a train of the release commit alone, on `base`
    "queue-release-block",  # R53: the release at `version` is blocked until `--retry`
    "queue-rerun",  # super-fr#1816: start the failed jobs of `runs` again at `sha`, once
    # ci-reliability R11, R12: re-run a confirmed timeout's failed jobs at `sha`, recorded
    # first (`reason` retry) or asked again for a recorded one (`reason` ask)
    "queue-timeout-retry",
    "queue-timeout-hold",  # R13, R19: set the entry (or the release) aside, recorded
]
REPORT_KINDS: frozenset[str] = frozenset({"queue-held", "queue-need", "queue-warn"})
"""The actions that only say something: the driver runs them before the executor exists
(phase 2 of the plan wires the planner in report-only mode)."""

TERMINAL_STAGES: frozenset[str] = frozenset(
    {"merged", "partial", "cancelled", "abandoned", "obsolete", "left-scope"}
)
"""A batch at one of these is done with the queue (R2;
`obsolete`, a never-dispatched batch whose members all closed: 2026-11-22-triage-hardening R8;
`left-scope`, whose repo left the scope: 2026-11-27-closeout-state R5)."""


@dataclass(frozen=True)
class QueueConfig:
    """`.fr/triage.yaml`'s `queue:` block, with the spec's defaults (§ Config)."""

    ci: Literal["push", "none"] | None = "push"
    depth: int = 2
    land: Literal["push", "merge"] = "push"
    check_wait_minutes: int = 60
    release: Literal["workflow", "none", "train"] = "none"
    # gates-and-queue R56: the repo's release program, an argument list run from the copy at
    # the tip of `main` once per slot of a train (`release: train` only)
    release_program: tuple[str, ...] = ()
    release_owed_hours: int = 24
    release_stated: bool = True  # False: `queue.release` was left out (R5), read as `none`
    stall_hours: int = 4
    # R8e: the merge-ref witness runs only when the repo says its PR CI tests the merge commit.
    trust_merge_ref: bool = False
    # queue-overlap-authority R3: the repo's `generated:` globs and `version.files`, which no
    # two entries "share" when the planner orders by the files their PRs change
    generated: tuple[str, ...] = ()
    versioned: tuple[str, ...] = ()
    # triage-board-fixes R3: why the driver would hold this repo's queue (its git settings
    # ask, or cannot be read), set by the board only; the driver replaces a held repo's plan
    # itself (`held_plan`). A hold admits nothing and plans one `queue-held`.
    hold: str = ""


_OLD_HOLD_HALT = "hold write refused"
"""How an older fr's `queue_halt` for a refused hold write began: read, and stopping nothing,
since no hold exists (gates-and-queue R28)."""

_VIOLATIONS = re.compile(
    r"rule violations found for \S+(.*?)(?:!\s*\[remote rejected\]|$)", re.I | re.S
)
_ONE_PENDING = re.compile(r"required status checks? .+ (?:is|are) expected\.?", re.I | re.S)


def is_check_pending(detail: str) -> bool:
    """Whether *detail* is a GH013 refusal whose every violation is a check the branch requires
    that has not reported on the pushed commit yet (gh#1905): a cause that clears by itself
    once that check is green, so it is a wait the driver retries, never a halt. A refusal that
    also names any other rule (a pull request required, say) is not: that rule never clears
    by itself (review d-r1)."""
    found = _VIOLATIONS.search(detail)
    if found is None:
        return False
    body = re.sub(r"\bremote:", " ", found.group(1))
    body = re.sub(r"Review all repository rules at \S+", " ", body)
    body = re.sub(r"\bTo \S+\s*$", "", body.strip())
    bullets = [b.strip() for b in re.split(r"(?:^|\s)-\s+", body) if b.strip(" .")]
    return bool(bullets) and all(_ONE_PENDING.fullmatch(b) for b in bullets)


@dataclass(frozen=True)
class SlotCheck:
    """A combination's checks, read on its own sha under the required-checks rule (R7)."""

    verdict: Literal["green", "pending", "failing"]
    failing: tuple[str, ...] = ()
    # super-fr#1816: pending because its gate failed only on cancelled jobs: the runs whose
    # failed jobs are to be started again, once
    rerun: tuple[int, ...] = ()
    # ci-reliability R10, R17: failing on a confirmed timeout (`timed-out`), or pending while
    # whether it is one could not be read (`unread`); None when not asked or not one
    timeout: Timeout | None = None


@dataclass(frozen=True)
class BuildConflict:
    """A conflict the executor met building an entry at *head* (R6): the paths it could not
    resolve, and why when it is not a merge conflict (*reason*: a `rebase` that would drop
    what the branch's merge commits carry, p3-r9). The planner ejects the entry through
    `conflict_decision`."""

    head: str
    paths: tuple[str, ...]
    reason: str = ""
    onto: str = ""  # the commit it was being built on (wave-queue-gaps §A)


@dataclass(frozen=True)
class OtherEntry:
    """The one queue entry that is no batch (spec 2026-12-09-gates-and-queue R29): a PR the
    operator added with `fr triage queue add`, whose `approved-fr` the driver recorded on the
    queue's events. Its PR is in `QueueSnapshot.live` under *key* (`entry_key`:
    `operator#<pr>`), at the head the approval was settled at; *at* is when it was approved,
    which orders it among the entries (R3). No close-out, archive, export or housekeeping PR
    is an entry: an older record's are read as `legacy` and never planned."""

    key: str
    pr: int
    at: datetime | None = None

    @property
    def kind(self) -> QueueEntryKind:
        return "operator"


@dataclass(frozen=True)
class GatedMerged:
    """A merged PR of the repo whose labels still hold a post-merge gate (gates-and-queue
    R36a): its number, the wave of the batch it delivered (None: no batch's, or a batch with
    no wave) and the instances it holds unpassed."""

    pr: int
    wave: int | None
    gates: tuple[str, ...]


BUILD_KINDS: frozenset[str] = frozenset({"queue-build", "queue-rebuild", "queue-release-train"})
"""The actions that build a slot."""


@dataclass(frozen=True)
class RefusedBuild:
    """What a repo's last build was refused for (*why*), and when the first was since the last
    build that went through (*since*). In the driver's memory: a restarted driver counts again,
    and so does one whose queue was held, or tried no build, for a pass."""

    why: str
    since: datetime


@dataclass(frozen=True)
class QueueSnapshot:
    """Everything one repo's queue decides from. Built fresh each pass, never stored."""

    repo: str
    scope: str  # this driver's scope id
    config: QueueConfig
    now: datetime
    batches: tuple[Batch, ...]  # every batch of this repo
    stages: Mapping[str, BatchStage]
    live: Mapping[str, LivePr]  # batch id -> its PR as read now
    approvals: Mapping[str, ApprovalVerdict] = field(default_factory=dict)
    records: tuple[QueueRecord, ...] = ()  # this repo's queue records, oldest first
    base: str = ""  # the default branch's sha now; "" when unread
    slots: Mapping[str, SlotCheck] = field(default_factory=dict)  # combination sha -> checks
    conflicts: Mapping[str, BuildConflict] = field(default_factory=dict)  # entry key ->
    # queue-overlap-authority R5, R6: (batch, head, target sha) -> the paths a trial merge of
    # that head onto that target left conflicted (() clean), from earlier passes
    trials: Mapping[tuple[str, str, str], tuple[str, ...]] = field(default_factory=dict)
    # The batches that may be entries (the drive's selection, minus those another scope's
    # claim holds); None: every batch.
    eligible: frozenset[str] | None = None
    sessions: Mapping[str, str] = field(default_factory=dict)  # batch id -> session status
    head_changed: Mapping[str, datetime] = field(default_factory=dict)  # batch id -> when
    others: tuple[OtherEntry, ...] = ()  # the operator entries approved this pass (R29)
    warned: frozenset[str] = frozenset()  # report keys said already
    # R29c: the entries whose `gate:ops-pre-passed` (or old `fr-queue:release`) label is
    # settled to a `queue_release` at the patch-id they have now. A `gate:ops-pre` entry is
    # ready only then.
    released: frozenset[str] = frozenset()
    scope_args: tuple[str, ...] = ()  # the drive's own scope arguments, for pasted commands
    default: str = ""  # the repo's default branch; "": unread, no entry is base-checked
    # batch id -> (the head the run cursor was read at, its folded position, the read status),
    # from facts (2026-11-24-batch-merge-readiness R1): a batch absent here is not delivered.
    cursors: Mapping[str, tuple[str, CursorPosition | None, CursorRead | None]] = field(
        default_factory=dict
    )
    # batch id -> why its `unread` cursor read failed (l-errors-r2), from facts
    cursor_details: Mapping[str, str] = field(default_factory=dict)
    # wave-queue-gaps §A: the merge method ("": unread, R1's mode is then `main`); per entry
    # whether its hand-back's `onto` still leads to `main`, and the dead combinations its
    # head carries (None for each: git could not read it, R5)
    method: str = ""
    leads: Mapping[str, bool | None] = field(default_factory=dict)
    carries: Mapping[str, tuple[str, ...] | None] = field(default_factory=dict)
    # wave-queue-gaps R12, R15: each operator entry added, open and not removed, with its add
    # time, and the operator entries removed since (ejected)
    pending_operator: Mapping[str, datetime] = field(default_factory=dict)
    removed: frozenset[str] = frozenset()
    # l-errors-r2: the pending operator entries their trust rule refuses, with why
    refused_operator: Mapping[str, str] = field(default_factory=dict)
    # gates-and-queue R36a: the merged PRs still holding a post-merge gate, and why that read
    # is unavailable ("": it was read whole); R36b: the repo's environments (None: no list)
    gated_merged: tuple[GatedMerged, ...] = ()
    gated_unread: str = ""
    final_envs: FinalEnvs = None
    # p8-r4: why the environments were not read here (every instance then holds a final, and
    # a waiting line that an environment's instance decides says so); "" when read
    envs_unread: str = ""
    refused_build: RefusedBuild | None = None  # when the driver's last build was refused
    # queue-delivery-evidence R7: whether this pass proved the forge enforces the queue's
    # proof; a batch whose evidence relies on it is admitted only when `proven`
    enforcement: Enforcement = field(default_factory=Enforcement)
    enforcement_since: datetime | None = None  # when the driver first saw it `unread`


@dataclass(frozen=True)
class QueueAction:
    """One thing the queue does. *entries* are entry keys (`entry_key`) in queue order."""

    kind: QueueActionKind
    repo: str
    detail: str
    wave: int | None = None
    entries: tuple[str, ...] = ()
    slots: tuple[int, ...] = ()
    # build: the commit the first entry is built on; rebuild: the new `main`
    base: str = ""
    sha: str = ""  # land: the tested tip `main` moves to; eject (red): the combination
    # build: the one entry rebuilt as a fresh commit with the same tree as its red
    # combination (R13); the entries behind it are ordinary builds. "": none
    fresh_entry: str = ""
    head: str = ""  # eject: the head the entry leaves at, recorded on `queue_eject` (R6, R13)
    reason: str = ""  # eject: conflict | red; land: `release` for a release-only train (R52)
    checks: tuple[str, ...] = ()  # eject (red): the failing check names
    paths: tuple[str, ...] = ()  # eject (conflict): the paths
    decision: str = ""  # eject: `red_decision`'s or `conflict_decision`'s kind
    batch: str = ""  # need, eject: the batch it is about
    key: str = ""  # warn: the report key, said once
    carried: tuple[str, ...] = ()  # carry: the dead combinations the head reaches (R4)
    # gates-and-queue R53: build: no slot of it carries a release commit (the second test of a
    # red slot, or a release blocked); `retest_of` the release the red slot carried (its
    # failing checks in `checks`)
    no_release: bool = False
    retest_of: QueueSlotRelease | None = None
    # train-end: the version of the release found at fault (its checks in `checks`); release
    # train and block: the version ("" for the program's own)
    release_fault: str = ""
    version: str = ""
    runs: tuple[int, ...] = ()  # rerun: the CI runs to start again, at `sha`
    # timeout retry and hold (ci-reliability R11-R13): what was read, the runs of CI a held
    # candidate had, why it is held (`spent` or `unstarted`) and the forge's refusal
    timeout: Timeout | None = None
    attempts: int = 0
    cause: str = ""
    refused: str = ""


@dataclass(frozen=True)
class QueuePlan:
    repo: str
    actions: tuple[QueueAction, ...]
    entries: tuple[str, ...] = ()  # the queue's entries in order, after this plan
    # the gated PRs on the waiting list (gates-and-queue R36a): no entry, nothing built for
    # them, no outstanding slot held (`drive_limits.outstanding`), no conflict handed back
    waiting: tuple[str, ...] = ()
    view: QueueView | None = None  # the queue as R25 reads it, set by `plan_queue`
    # batch id -> its readiness verdict (2026-11-24-batch-merge-readiness R4, R5), for every
    # batch of the repo with an open PR, placed in this plan's entry order; set by `plan_queue`
    readiness: Mapping[str, Readiness] = field(default_factory=dict)
    # gates-and-queue R52: a release-only train is open: the driver's work, like an entry
    releasing: bool = False
    # #2181: the pass itself (`held_plan`, `pause_landings`) stopped this plan's release-only
    # train, or its asking whether one is owed
    release_held: bool = False
    # the PRs, operator entries included, whose label or record could not be judged
    # (`approval.undecided_why`): the pass says nothing new of them on the PR
    # (`queue_comment.CommentBook`)
    unread: frozenset[str] = frozenset()
    train_waits: bool = False  # the open train stays as it is on such a read (`_unread_train`)


# ------------------------------------------------------------------ reading


def is_terminal(stage: str | None) -> bool:
    """Landed, cancelled, abandoned, obsolete or left-scope: done with the queue (R2). An old
    `deferred` event no longer counts: there is no wave to leave (gates-and-queue R28)."""
    return stage in TERMINAL_STAGES


def halted_queue(record: QueueRecord | None) -> QueueHaltEvent | None:
    """The `queue_halt` *record*'s queue was last stopped by and the operator has not retried
    (`queue_retry`, R28): what `fr triage queue retry` lifts."""
    return None if record is None else _last_halt(record)


def _ready_at(batch: Batch, pr: LivePr) -> datetime | None:
    """When *batch*'s PR became ready, as the records tell it: its latest approval."""
    for event in reversed(batch.events):
        if isinstance(event, ApprovalEvent) and event.pr == pr.number:
            return event.at
    return None


def base_refusal(pr: LivePr, qs: QueueSnapshot) -> str:
    """Why *pr* is no entry of this queue for its base branch, "" when it is one. The queue
    lands only onto the default branch; an unread default, or a PR whose base was not read,
    is not judged here (the executor reads it)."""
    if not qs.default or not pr.base or pr.base == qs.default:
        return ""
    return f"is based on {pr.base}, not {qs.default}"


def _ready(batch: Batch, qs: QueueSnapshot) -> bool:
    """R3 and batch-merge-readiness R2: open, a valid approval, its own head's checks green,
    no pre-merge gate, and its run delivered. Decided by `fr.triage.readiness` alone."""
    from fr.triage.readiness import batch_readiness

    return batch_readiness(batch, qs).admits


def queue_held_reason(qs: QueueSnapshot) -> str:
    """Why *qs*'s queue lands nothing now, "" when it may (batch-merge-readiness R5): this
    scope's queue is halted (R11, R28), the repo's `.fr/triage.yaml` names no `queue.ci`,
    so the driver plans no queue for it (R7, R22), or the board read that the driver holds
    the repo (`QueueConfig.hold`, triage-board-fixes R3)."""
    from fr.triage.model import queue_release_refusal

    if why := queue_release_refusal(qs.config.release):
        return why
    if qs.config.ci is None:
        return "queue not configured: no `queue.ci` in .fr/triage.yaml, so nothing merges"
    if qs.config.hold:
        return qs.config.hold
    record = current_record(qs)
    halt = live_halt(record, qs) if record is not None else None
    return f"{halt.state}: {halt.detail}" if halt is not None else ""


@dataclass(frozen=True)
class _Cand:
    """A ready entry as the queue orders it: a batch or an `OtherEntry`, by key."""

    key: str
    at: datetime | None
    order: int | None = None


def _operator_ready(o: OtherEntry, qs: QueueSnapshot) -> bool:
    """R29's one rule for an operator entry. Decided by `fr.triage.readiness.operator_readiness`
    alone."""
    from fr.triage.readiness import operator_readiness

    return operator_readiness(o.key, qs).admits


def _cands(qs: QueueSnapshot) -> list[_Cand]:
    """Every ready entry, batch or operator, whatever its batch's wave (gates-and-queue R28),
    less the gated PRs on the waiting list (R36a)."""
    off = waiting(qs)
    out = [_Cand(b.id, _ready_at(b, qs.live[b.id]), b.order) for b in qs.batches
           if b.id not in off and _ready(b, qs)]  # fmt: skip
    out += [_Cand(o.key, o.at) for o in qs.others if o.key not in off and _operator_ready(o, qs)]
    return out


def _final_gates(labels: Sequence[str], qs: QueueSnapshot) -> tuple[str, ...]:
    """The held post-merge gate instances among *labels* that hold a final (R36b)."""
    return tuple(sorted(g for g in held_gates(labels) if holds_final(g, qs.final_envs)))


def _merged_final(gates: Sequence[str], qs: QueueSnapshot) -> tuple[str, ...]:
    """The gates of a merged PR (`fr.labels.release_holds`) that hold a final: an unpassed
    `ops-pre` and a malformed hold always do (R29a, #1833); a held instance by its environment
    (R36b)."""
    return tuple(g for g in gates if not held_gates([f"gate:{g}"]) or holds_final(g, qs.final_envs))


def _gated_cands(qs: QueueSnapshot) -> list[tuple[str, int | None, LivePr]]:
    """The PRs R36a judges: each entry the one admission rule admits but for a post-merge gate,
    or refuses only for a conflict with `main` (shown, never handed back while it waits), with
    its batch's wave (None: an operator's PR, or a batch with no wave)."""
    from fr.triage.readiness import batch_readiness, operator_readiness

    out: list[tuple[str, int | None, LivePr]] = []
    for b in qs.batches:
        pr = qs.live.get(b.id)
        if pr is not None and pr.state == "OPEN":
            r = batch_readiness(b, qs)
            if r.admits or r.kind == "conflicting":
                out.append((b.id, b.wave, pr))
    for o in qs.others:
        pr, r = qs.live.get(o.key), operator_readiness(o.key, qs)
        if pr is not None and (r.admits or r.kind == "conflicting"):
            out.append((o.key, None, pr))
    return out


def waiting(qs: QueueSnapshot) -> dict[str, str]:
    """The waiting list (spec 2026-12-09-gates-and-queue R36a), entry key -> its state: a PR
    with a post-merge gate instance that holds a final (R36b) is admitted only while every
    merged PR still waiting on such a gate belongs to its own wave; with none waiting, the
    lowest wave with a gated PR ready goes first. A PR with no such gate, and an operator's
    PR (it belongs to the wave whose gates are open), is admitted from any wave. Fail closed:
    a PR whose labels were not read waits, and with the merged PRs' read unavailable no gated
    PR is admitted. Where the environments were not read (`envs_unread`), every instance
    holds a final and a line an environment's instance decides says so (p8-r4). A waiting PR
    is no entry: nothing is built for it."""
    out: dict[str, str] = {}
    gated: dict[str, int | None] = {}
    scoped: set[str] = set()
    for key, wave, pr in _gated_cands(qs):
        if pr.labels is None:
            out[key] = ("waiting: its labels were not read, so whether a post-merge gate holds "
                        "it is unknown")  # fmt: skip
        elif finals := _final_gates(pr.labels, qs):
            gated[key] = wave
            scoped.update(g for g in finals if env_of(g))
    if not gated:
        return out
    if qs.gated_unread:
        why = f"waiting: the merged PRs that wait on a gate could not be read ({qs.gated_unread})"
        return {**out, **dict.fromkeys(gated, why)}
    held = [m for m in qs.gated_merged if _merged_final(m.gates, qs)]
    scoped.update(g for m in held for g in m.gates if env_of(g))
    note = ""
    if qs.envs_unread and scoped:
        note = (f"; whether {', '.join(sorted(scoped))} hold a final was not read here "
                f"({qs.envs_unread}), so each holds")  # fmt: skip
    waves = sorted({m.wave for m in held if m.wave is not None})
    if len(waves) > 1:  # merged PRs of two waves wait: no gated PR joins until one clears
        prs = ", ".join(f"#{m.pr}" for m in held)
        line = f"waiting: gates of waves {', '.join(map(str, waves))} ({prs}){note}"
        return {**out, **dict.fromkeys(gated, line)}
    if waves:
        open_wave = waves[0]
        names = [f"#{m.pr}" for m in held]
    else:
        ready = [w for w in gated.values() if w is not None]
        if not ready:
            return out
        open_wave = min(ready)
        names = [f"#{qs.live[k].number}" for k, w in gated.items() if w == open_wave]
    for key, wave in gated.items():
        if wave is not None and wave != open_wave:
            out[key] = f"waiting: gates of wave {open_wave} ({', '.join(names)}){note}"
    return out


def _by_readiness(
    cands: Sequence[_Cand],
    since: Mapping[str, datetime] | None = None,
    behind: frozenset[str] = frozenset(),
) -> list[_Cand]:
    """*cands* in the order they became ready (R3): the latest approval, or a later
    ejection (*since*) it re-entered after; unknown last, then by batch order. Those
    *behind* (queue-overlap-authority R3: sharing a file with an entry ahead) come after the
    rest."""

    def key(c: _Cand) -> tuple[bool, bool, datetime | str, int, int, str]:
        at = c.at
        floor = (since or {}).get(c.key)
        if floor is not None and (at is None or floor > at):
            at = floor
        return (c.key in behind, at is None, at or "", c.order is None, c.order or 0,
                c.key)  # fmt: skip

    return sorted(cands, key=key)


# ------------------------------------------------------------------ planning


def latest_record(
    records: Sequence[QueueRecord], scope: str, repo: str | None = None
) -> QueueRecord | None:
    """The one rule for *scope*'s current queue record (of *repo*, when named): its latest,
    unless an older fr drained that one (a `queue_drain`), which ends it; None then, and with
    none (gates-and-queue R28). The planner, the writer and `fr triage queue retry` read it."""
    mine = [r for r in records if r.scope == scope and (repo is None or r.repo == repo)]
    if not mine or any(isinstance(e, QueueDrainEvent) for e in mine[-1].events):
        return None
    return mine[-1]


def current_record(qs: QueueSnapshot) -> QueueRecord | None:
    """This scope's queue record for the repo (`latest_record`)."""
    return latest_record(qs.records, qs.scope)


def entry_key(ref: QueueEntryRef) -> str:
    """The planner's name for an entry: its batch id, or `<kind>#<pr>` for any other PR."""
    return ref.batch if ref.batch is not None else f"{ref.kind}#{ref.pr}"


@dataclass(frozen=True)
class Combo:
    """One slot's combination as the records rebuild it: built on *parent* (the queue's
    base, or the combination ahead), holding *chain* (entry keys, front first) at *heads*
    over *base*."""

    slot: int
    sha: str
    parent: str
    chain: tuple[str, ...]
    heads: tuple[str, ...]
    base: str
    # gates-and-queue R35a: the release commit on top of *sha* ("" for none); the next slot is
    # built on *sha*, never on it
    release: str = ""
    released: QueueSlotRelease | None = None  # what *release* is (kind, version)
    # R53: built as the second test of a red slot without the release it carried
    retest_of: QueueSlotRelease | None = None
    retest_checks: tuple[str, ...] = ()

    @property
    def tip(self) -> str:
        """What the slot branch holds, CI tests and a landing pushes: the release commit, else
        the combination itself."""
        return self.release or self.sha


@dataclass(frozen=True)
class Train:
    """The open train (gates-and-queue R35b): its *members*, front first, and the `main` it was
    closed on."""

    members: tuple[str, ...]
    base: str


@dataclass(frozen=True)
class Replay:
    """A queue record read in order: its base now, each slot's combination, the entries in
    the order they joined, what landed, what was ejected (at which head: "" for a conflict
    whose event names none, which `_ejected_head` reads from the batch) and how often each
    (parent, entry, head) was built (R13's one rebuild)."""

    base: str
    combos: Mapping[int, Combo]
    order: tuple[str, ...]
    landed: frozenset[str]
    ejected: Mapping[str, str]
    ejected_at: Mapping[str, datetime]
    builds: Mapping[tuple[str, str, str], int]
    train: Train | None = None  # the open train (R35b); None: no train is being run
    trains: bool = False  # the record names a train: one written before trains has none
    # gates-and-queue R52: the open release-only train's slot (chain empty), else None
    release_train: Combo | None = None
    faults: int = 0  # R53: trains in a row that ended with their release at fault
    blocked: QueueReleaseBlockedEvent | None = None  # R53: until a `release_retry`
    asked: str | None = None  # R52: the version `fr triage queue release --version` asked for
    refused: QueueReleaseRefusedEvent | None = None  # p10-r1: until asked again or cancelled
    # a plain `release --retry` that no train, build, block, refusal or cancel came after
    retried: bool = False
    # ci-reliability R11-R15, R19: confirmed timeouts' retries and holds, until `queue_retry`
    timeouts: Timeouts = field(default_factory=Timeouts)


_ANSWERS_RETRY = (
    QueueTrainOpenEvent, QueueReleaseTrainEvent, QueueBuiltEvent, QueueReleaseBlockedEvent,
    QueueReleaseRefusedEvent,
)  # fmt: skip
"""The events that show the release program was asked again since a `release --retry`."""


def replay(record: QueueRecord) -> Replay:
    """*record*'s events folded into the queue's state, from the events alone (R24)."""
    base = record.base
    combos: dict[int, Combo] = {}
    order: list[str] = []
    landed: set[str] = set()
    ejected: dict[str, str] = {}
    ejected_at: dict[str, datetime] = {}
    heads: dict[str, str] = {}
    builds: dict[tuple[str, str, str], int] = {}
    train: Train | None = None
    trains = False
    release_train: Combo | None = None
    faults, blocked, asked = 0, None, None
    refused: QueueReleaseRefusedEvent | None = None
    retried = False
    timeouts, hold_ends = TimeoutFold(), False
    for event in record.events:
        if isinstance(event, QueueReleaseRetryEvent):
            retried = not event.cancel and event.version is None
        elif isinstance(event, _ANSWERS_RETRY):
            retried = False
        if isinstance(event, QueueTrainOpenEvent):
            train, trains = Train(tuple(entry_key(m) for m in event.members), event.base), True
            base = event.base
            builds, hold_ends = {}, False  # R53: a red slot is tested once more in each train
        elif isinstance(event, QueueTrainEndEvent):
            # R35b: slots after a red one are not kept standing; nothing stands between trains
            train, trains, combos, release_train = None, True, {}, None
            if not hold_ends:  # ci-reliability R19: a release's hold neither adds a fault nor
                faults = faults + 1 if event.release_fault else 0  # clears one
            hold_ends = False
        elif isinstance(event, QueueTimeoutEvent):  # ci-reliability R11-R13, R19
            held = entry_key(event.entry) if event.entry is not None else None
            timeouts.timeout(event, held)
            if event.held and held is not None:  # out of the queue at its head, not ejected
                order = [k for k in order if k != held]
            # R19 exempts only the release-only train its held release ends (p3-r4)
            hold_ends = hold_ends or (event.held and held is None)
        elif isinstance(event, QueueRetryEvent):  # R15: the operator lifts holds and counts,
            timeouts.retry()  # and with its held release that release's exemption (p3-r10)
            hold_ends = False
        elif isinstance(event, QueueReleaseTrainEvent):  # R52: the release commit alone
            train, trains, combos, base = Train((), event.base), True, {}, event.base
            hold_ends = False
            release_train = Combo(event.slot, event.base, event.base, (), (), event.base,
                                  event.release.sha, event.release)  # fmt: skip
        elif isinstance(event, QueueReleaseBlockedEvent):
            blocked = event
        elif isinstance(event, QueueReleaseRetryEvent):
            if event.cancel:  # p10-r1: the ask is dropped; a block stays until --retry
                asked, refused = None, None
            else:
                blocked, faults = None, 0
                asked = event.version or asked
                refused = None if event.version else refused
        elif isinstance(event, QueueReleaseRefusedEvent):
            asked, refused = None, event  # p10-r1: PR trains go on; a Need names it
        elif isinstance(event, QueueBuiltEvent):
            key = entry_key(event.entry)
            parent = event.parent or event.base
            ahead = next((c for c in combos.values() if c.sha == parent), None)
            chain, at = ((*ahead.chain, key), (*ahead.heads, event.head)) if ahead else (
                (key,), (event.head,))  # fmt: skip
            combos[event.slot] = Combo(event.slot, event.sha, parent, chain, at,
                                       ahead.base if ahead else event.base,
                                       event.release.sha if event.release else "",
                                       event.release, event.retest_of,
                                       tuple(event.retest_checks))  # fmt: skip
            base = event.base
            heads[key] = event.head
            builds[(parent, key, event.head)] = builds.get((parent, key, event.head), 0) + 1
            timeouts.built(key, event.head)
            ejected.pop(key, None)
            if key not in order:
                order.append(key)
        elif isinstance(event, QueueLandEvent):
            done = tuple(entry_key(e) for e in event.entries)
            # Review t8-b2 (R34b): under a train release the landing pushes the landed slot's
            # release commit, not its combination; a slot built on that combination was
            # tested on what landed but for the release, so its recorded result stands and
            # its parent (and its builds, R13) moves to the new `main` with its base.
            released_as = {x.sha: x.tip for x in combos.values() if x.release}
            shifted: dict[int, Combo] = {}
            for slot, c in combos.items():
                if c.chain[: len(done)] == done and len(c.chain) > len(done):
                    n = len(done)
                    # Its parent stays: equal to the new `main` only when the landing pushed
                    # the tested commit itself (R9), else it is rebuilt on what landed.
                    parent = c.parent
                    if released_as.get(c.parent) == event.main:
                        parent = event.main
                        for (was, key, head), count in list(builds.items()):
                            if was == c.parent:
                                moved = (parent, key, head)
                                builds[moved] = max(builds.get(moved, 0), count)
                    shifted[slot] = replace(
                        c, chain=c.chain[n:], heads=c.heads[n:], base=event.main, parent=parent
                    )
            combos = shifted
            base = event.main
            if not done and release_train is not None:  # R52: the release-only train landed
                asked, release_train = None, None
            landed.update(done)
            order = [k for k in order if k not in done]
        elif isinstance(event, QueueEjectEvent):
            key = entry_key(event.entry)
            if event.reason == "operator":  # taken out, not judged: it may join again at once
                order = [k for k in order if k != key]
                continue
            # A conflict met at build has no `queue_built` at its head: the last build's head
            # is an older one, so only the event's own head is trusted for it.
            last = "" if event.reason == "conflict" else heads.get(key, "")
            ejected[key] = event.head or last
            ejected_at[key] = event.at
            order = [k for k in order if k != key]
        elif isinstance(event, QueueSlotLostEvent):
            # The combination never reached its slot (R4): no CI runs on it, so it is
            # built again, never tested or landed as if it stood.
            lost = combos.get(event.slot)
            if lost is not None and event.sha in (lost.sha, lost.tip):
                del combos[event.slot]
            if release_train is not None and event.sha == release_train.tip:
                release_train = None  # R52: the release train never reached its slot
    return Replay(base, combos, tuple(order), frozenset(landed), ejected, ejected_at, builds,
                  train, trains, release_train, faults, blocked, asked, refused,
                  retried, timeouts.done())  # fmt: skip


def slot_leases(records: Sequence[QueueRecord]) -> dict[int, str | None]:
    """The sha each slot branch holds as the queue last recorded it, across *records*
    (this scope's for the repo, oldest first): its last `queue_built`, or what a lost lease
    found there (`queue_slot_lost`). A slot push is leased on it (R4), never on what the
    remote reads at build time, so another writer's push fails the lease."""
    out: dict[int, str | None] = {}
    for record in records:
        for event in record.events:
            if isinstance(event, QueueBuiltEvent):  # R35a: the slot holds its release commit
                out[event.slot] = event.release.sha if event.release else event.sha
            elif isinstance(event, QueueReleaseTrainEvent):  # R52: the release commit alone
                out[event.slot] = event.release.sha
            elif isinstance(event, QueueSlotLostEvent):
                out[event.slot] = event.found
    return out


def queue_landed(records: Sequence[QueueRecord]) -> frozenset[str]:
    """Every batch a queue of *records* landed (R12): its PR is merged, so its approval is
    never read again, even while the forge still reads it open (R35)."""
    return frozenset(
        ref.batch
        for record in records
        for event in record.events
        if isinstance(event, QueueLandEvent)
        for ref in event.entries
        if ref.batch is not None
    )


def queue_landed_by_repo(records: Sequence[QueueRecord]) -> dict[str, frozenset[str]]:
    """Per repo, the batches a `queue_land` record of that repo names (`queue_landed`): due for
    close-out at once (R5, R7 of spec 2026-11-27-queue-followups)."""
    return {
        repo: queue_landed([r for r in records if r.repo == repo])
        for repo in {r.repo for r in records}
    }


def landed_keys(records: Sequence[QueueRecord]) -> frozenset[str]:
    """Every entry key (`entry_key`: a batch id, or `<kind>#<pr>`) a queue of *records*
    landed: a non-batch PR it landed is merged, whatever the forge still reads (R32, R35)."""
    return frozenset(
        entry_key(ref)
        for record in records
        for event in record.events
        if isinstance(event, QueueLandEvent)
        for ref in event.entries
    )


def _last_halt(record: QueueRecord) -> QueueHaltEvent | None:
    """The last `queue_halt` of *record*, unless the operator's `queue_retry` came after it
    (R28): a retry lifts every halt before it. A halt an older fr wrote for a required check
    still expected (`is_check_pending`) stops nothing: its cause clears by itself, so the
    landing is tried again (gh#1905). One it wrote for a refused hold write stops nothing
    either: there is no hold (gates-and-queue R28)."""
    for event in reversed(record.events):
        if isinstance(event, QueueRetryEvent):
            return None
        if isinstance(event, QueueHaltEvent):
            if event.detail.startswith(_OLD_HOLD_HALT) or is_check_pending(event.detail):
                continue
            return event
    return None


def retry_command(qs: QueueSnapshot) -> str:
    """What the operator pastes to make a halted queue try again (R28)."""
    return f"fr triage queue retry {qs.repo}" + "".join(f" {a}" for a in qs.scope_args)


def live_halt(record: QueueRecord, qs: QueueSnapshot) -> QueueHaltEvent | None:
    """The halt that still stops *record*'s queue (R11, R22, R34): its last `queue_halt`,
    while `queue.land` is the one it was written under and the default branch has not
    moved from where it stood (an unread base keeps it). A push the remote refused for a
    reason other than a stale tip holds when `main` moves too, until the operator's
    `fr triage queue retry` (gates-and-queue R35d). None when there is none, or the
    operator has acted on it."""
    halt = _last_halt(record)
    moved = bool(halt and halt.main and qs.base and qs.base != halt.main and not halt.refused)
    if halt is not None and halt.land == qs.config.land and not moved:
        return halt
    return None


def _halted(record: QueueRecord, qs: QueueSnapshot, halt: QueueHaltEvent) -> QueuePlan:
    """A halted queue builds and lands nothing; the operator owns it (R28)."""
    moving = "" if halt.refused else " or move the default branch (a fix by hand)"
    detail = (
        f"{qs.repo}'s merge queue is {halt.state} and lands nothing: {halt.detail}. It "
        f"goes on once you change `queue.land` in .fr/triage.yaml{moving}, or once you fix "
        f"the cause and run `{retry_command(qs)} --yes`; every combination is then rebuilt"
    )
    need = QueueAction("queue-need", qs.repo, detail)
    return QueuePlan(qs.repo, (need,), replay(record).order)


def _verdict(combo: Combo, qs: QueueSnapshot) -> SlotCheck:
    if qs.config.ci == "none":
        return SlotCheck("green")  # R20: built without a conflict is green
    return qs.slots.get(combo.sha, SlotCheck("pending"))


def _valid(
    entries: Sequence[str], base: str, combos: Mapping[int, Combo], qs: QueueSnapshot
) -> list[Combo]:
    """The combinations that still stand, front first: the one holding *entries*[:i+1] on
    *base*, at each entry's live head, built on the one before it. The first gap ends it."""
    out: list[Combo] = []
    for i in range(min(len(entries), qs.config.depth)):
        want = tuple(entries[: i + 1])
        parent = out[-1].sha if out else base
        found = next(
            (c for c in combos.values()
             if c.chain == want and c.base == base and c.parent == parent
             and c.heads[-1] == _head(want[-1], qs)),
            None,
        )  # fmt: skip
        if found is None:
            break
        out.append(found)
    return out


def _head(key: str, qs: QueueSnapshot) -> str:
    pr = qs.live.get(key)
    return pr.head if pr is not None else ""


def _ejected_head(key: str, rep: Replay, by_id: Mapping[str, Batch]) -> str | None:
    """The head *key* was ejected at (None: not ejected): the replay's, else its batch's
    latest `conflict` event for a conflict ejection that named none ("" when unknown)."""
    if key not in rep.ejected:
        return None
    if rep.ejected[key] or (batch := by_id.get(key)) is None:
        return rep.ejected[key]
    met = next((e for e in reversed(batch.events) if isinstance(e, ConflictEvent)), None)
    return met.head if met is not None else ""


def _entries(rep: Replay, qs: QueueSnapshot) -> list[str]:
    """The queue's entries in order (R3: the order they became ready): every ready entry,
    whatever its batch's wave (gates-and-queue R28). An ejected entry re-enters once its head
    moves; until then it is ejected, not an entry (R25)."""
    by_id = {b.id: b for b in qs.batches}
    ready = _cands(qs)
    queued = [k for k in rep.order if k in {c.key for c in ready}]
    held = {k: h.event.head for k, h in rep.timeouts.held.items()}  # ci-reliability R13
    out = {c.key for c in ready if _head(c.key, qs) in (_ejected_head(c.key, rep, by_id),
                                                         held.get(c.key))}  # fmt: skip
    unbuilt = [c for c in ready if c.key not in queued]
    behind = _behind(queued, [c.key for c in _by_readiness(unbuilt, rep.ejected_at)
                              if c.key not in rep.landed and c.key not in out], qs)  # fmt: skip
    fresh = [
        c.key for c in _by_readiness(unbuilt, rep.ejected_at, behind)
        if c.key not in rep.landed and c.key not in out
    ]  # fmt: skip
    return [*queued, *fresh]


def entry_files(key: str, qs: QueueSnapshot) -> Expected | None:
    """The files *key*'s PR changes, without the repo's generated and version files
    (queue-overlap-authority R3); None when unread (no PR read, or a PR listing none)."""
    pr = qs.live.get(key)
    if pr is None or not pr.files:
        return None
    gen, versioned = qs.config.generated, qs.config.versioned
    return Expected(frozenset(p for p in pr.files if not is_generated(p, gen)
                              and not any(same_file(p, v) for v in versioned)), "pr")  # fmt: skip


def _behind(queued: Sequence[str], fresh: Sequence[str], qs: QueueSnapshot) -> frozenset[str]:
    """R3: the *fresh* entries (in readiness order) sharing a file with one ahead: a
    *queued* (built) entry, or an earlier fresh one not itself behind. Unread overlaps
    nothing."""
    ahead = [e for k in queued if (e := entry_files(k, qs)) is not None]
    out: set[str] = set()
    for key in fresh:
        mine = entry_files(key, qs)
        if mine is None:
            continue
        if any(shared_paths(mine, other) for other in ahead):
            out.add(key)
        else:
            ahead.append(mine)
    return frozenset(out)


def queue_unproven(qs: QueueSnapshot, key: str, pr: LivePr | None) -> str:
    """Why batch *key*'s evidence, which relies on the merge queue, is not proven this pass
    (spec 2026-12-batch-queue-delivery-evidence R7), "" when it is or relies on nothing. Its
    run cursor read at the PR's live head says whether it relies (`queue_evidence`); one not
    read there has delivered nothing, so nothing is admitted on it either way."""
    head, position, read = qs.cursors.get(key, ("", None, None))
    if pr is None or position is None or read != "read" or head != pr.head:
        return ""
    if not position.queue_evidence or qs.enforcement.state == "proven":
        return ""
    if qs.enforcement.state == "lapsed":
        return qs.enforcement.why
    return f"whether the forge enforces it is unknown ({qs.enforcement.why})"


def old_pre(qs: QueueSnapshot, key: str, pr: LivePr) -> bool:
    """Whether an old `gate:devops` on *pr* holds its merge (spec 2026-12-09-gates-and-queue
    R29b, p1-r4): the verdict of the cursor read at *pr*'s live head (`pre_ops`), True when
    none was read there, fail closed."""
    head, position, read = qs.cursors.get(key, ("", None, None))
    return position is None or read != "read" or head != pr.head or position.pre_ops


def _free(combos: Sequence[Combo], depth: int, n: int) -> tuple[int, ...]:
    """*n* slots no standing combination holds, lowest first (R4: reused, never more)."""
    taken = {c.slot for c in combos}
    return tuple(s for s in range(1, depth + 1) if s not in taken)[:n]


def _train_of(rep: Replay, entries: Sequence[str], qs: QueueSnapshot) -> tuple[str, ...] | None:
    """The members of the train being run (gates-and-queue R35b), front first: the record's
    open train, or, in a record an fr without trains wrote, its standing combinations; None
    when no train is being run."""
    if rep.trains:
        return rep.train.members if rep.train is not None else None
    standing = _valid(entries, rep.base, rep.combos, qs)
    return tuple(entries[: len(standing)]) or None


def _unread_train(rep: Replay, qs: QueueSnapshot) -> tuple[str, ...]:
    """The members of the train being run while a read one of them waits on failed, front
    first; () when every one was judged: whether one is approved could not be told
    (`approval.undecided_why`), or whether the forge enforces the queue's proof one's evidence
    relies on (`_enforcement_unread`, queue-delivery-evidence R7). A member the queue ejected
    is no longer one."""
    built = dict.fromkeys(k for c in rep.combos.values() for k in c.chain)
    train = rep.train.members if rep.train is not None else tuple(built)
    members = tuple(k for k in train if k not in rep.ejected)
    waits = any(undecided_why(qs.approvals.get(k)) for k in members)
    return members if waits or _enforcement_unread(qs, members) else ()


def _enforcement_unread(qs: QueueSnapshot, members: Sequence[str]) -> tuple[str, ...]:
    """The *members* whose evidence relies on the merge queue while whether the forge enforces
    it could not be read this pass."""
    if qs.enforcement.state != "unread":
        return ()
    return tuple(k for k in members if queue_unproven(qs, k, qs.live.get(k)))


def _unread_warns(
    qs: QueueSnapshot, record: QueueRecord, members: Sequence[str]
) -> list[QueueAction]:
    """Why the train of *members* waits (`_unread_train`) and what lets it go on: said once per
    member (or, for the enforcement read, per repo) and cause, and a Need on every pass after
    `stall_hours`. For a cause no later read can change they count from the later of the train's
    last build and the member's last push (as `queue_handback._unread`); for any other, from
    when the driver first saw it (`Unread.since`, in memory: a restarted driver counts again),
    so one failed read asks for nobody."""
    built = [e.at for e in record.events if isinstance(e, QueueTrainOpenEvent | QueueBuiltEvent)]
    batches = {b.id for b in qs.batches}
    waits: list[tuple[tuple[str, ...], str, Unread, str, str]] = []
    if relying := _enforcement_unread(qs, members):
        named = ", ".join(relying)
        waits.append((
            relying, "queue-enforcement", Unread(qs.enforcement.why, since=qs.enforcement_since),
            f"the evidence of {named} relies on the merge queue, and whether the forge enforces "
            f"it is unknown ({qs.enforcement.why}). ",
            "Clear that cause, or take the "
            f"{APPROVED_FR.name} label off {named} to let the train go on without it"))  # fmt: skip
    for key in members:
        cause = undecided(qs.approvals.get(key))
        if cause is None:
            continue
        waits.append((
            (key,), f"queue-unread\0{key}", cause,
            f"whether {key} is still approved cannot be told: {cause.why}. "
            + ("No later pass can tell it. " if cause.lasting else ""),
            f"To let the train go on without it, take the {APPROVED_FR.name} label off {key}",
        ))  # fmt: skip
    train = f"the train {', '.join(members)}"
    out: list[QueueAction] = []
    for entries, what, cause, told, remedy in waits:
        only = entries[0] if len(entries) == 1 and entries[0] in batches else ""
        times = (max(built, default=None), *(qs.head_changed.get(k) for k in entries))
        start = max((t for t in times if t), default=None) if cause.lasting else cause.since
        if start is not None and qs.now - start >= timedelta(hours=qs.config.stall_hours):
            out.append(QueueAction(
                "queue-need", qs.repo, f"{train} has not moved for {qs.config.stall_hours} h: "
                f"{told}{remedy}", entries=entries, batch=only))  # fmt: skip
        elif (warned := f"{what}\0{qs.repo}\0{cause.key}") not in qs.warned:
            again = "" if cause.lasting else "The next pass reads it again. "
            out.append(QueueAction("queue-warn", qs.repo, f"{train} waits as it is: {told}{again}"
                                   f"{remedy}", key=warned))  # fmt: skip
    return out


def _refused_build_need(qs: QueueSnapshot, plan: QueuePlan) -> tuple[QueueAction, ...]:
    """The Need of a queue of which no build has gone through for `stall_hours`, while *plan*
    builds."""
    refused = qs.refused_build
    builds = [a for a in plan.actions if a.kind in BUILD_KINDS]
    if refused is None or not builds:
        return ()
    if qs.now - refused.since < timedelta(hours=qs.config.stall_hours):
        return ()
    asked = next((a.version for a in builds if a.version), "")
    drop = (f", or drop the asked release {asked} with `{release_command(qs, '--cancel')} --yes`"
            if asked else "")  # fmt: skip
    return (QueueAction(
        "queue-need", qs.repo, f"no build of {qs.repo}'s merge queue has gone through for "
        f"{qs.config.stall_hours} h: {refused.why}. Clear that cause; "
        f"where it is one PR's, take the {APPROVED_FR.name} label off that PR to let the others "
        f"go on{drop}",
        entries=tuple(dict.fromkeys(k for a in builds for k in a.entries))),)  # fmt: skip


def _train_action(qs: QueueSnapshot, members: Sequence[str], base: str, why: str) -> QueueAction:
    return QueueAction("queue-train", qs.repo, f"train {', '.join(members)} on {base[:12]}{why}",
                       entries=tuple(members), base=base)  # fmt: skip


def _train_end(qs: QueueSnapshot, why: str, fault: Combo | None = None,
               checks: Sequence[str] = ()) -> QueueAction:  # fmt: skip
    version = fault.released.version if fault is not None and fault.released else ""
    return QueueAction("queue-train-end", qs.repo, f"the train ends: {why}",
                       release_fault=version, checks=tuple(checks))  # fmt: skip


def release_command(qs: QueueSnapshot, flag: str) -> str:
    """What the operator runs to act on *qs*'s release (gates-and-queue R52, R53)."""
    return f"fr triage queue release {qs.repo} {flag}" + "".join(f" {a}" for a in qs.scope_args)


def _releases(qs: QueueSnapshot) -> bool:
    return qs.config.release == "train"


def _release_fault(qs: QueueSnapshot, rep: Replay, version: str,
                   checks: Sequence[str]) -> list[QueueAction]:  # fmt: skip
    """R53: a release at fault in a second train in a row is blocked, with a Need."""
    if rep.faults < 1:
        return []
    failing = ", ".join(checks) or "checks"
    return [
        QueueAction(
            "queue-release-block",
            qs.repo,
            f"block release {version}: {failing} failed with it and "
            "passed without it in two trains in a row",
            version=version,
            checks=tuple(checks),
        )
    ]


def _blocked_need(qs: QueueSnapshot, rep: Replay) -> list[QueueAction]:
    """R53: while a release is blocked, one Need says so; trains carry no release meanwhile."""
    b = rep.blocked
    if b is None or not _releases(qs):
        return []
    return [QueueAction(
        "queue-need", qs.repo, f"{qs.repo}'s release {b.version} is blocked: "
        f"{', '.join(b.checks) or 'its checks'} failed with it and passed without it in two "
        "trains in a row. PRs keep landing without a release; land the fix, then run "
        f"`{release_command(qs, '--retry')} --yes`")]  # fmt: skip


def _refused_need(qs: QueueSnapshot, rep: Replay) -> list[QueueAction]:
    """p10-r1: an asked release the program refused, said once per pass until asked again or
    cancelled; PR trains go on meanwhile."""
    r = rep.refused
    if r is None or not _releases(qs):
        return []
    return [QueueAction(
        "queue-need", qs.repo, f"{qs.repo}'s asked release {r.version} was refused: {r.reason}. "
        f"Ask for another number with `{release_command(qs, '--version <X>')} --yes`, or drop "
        f"it with `{release_command(qs, '--cancel')} --yes`")]  # fmt: skip


def _plan_release_train(rep: Replay, qs: QueueSnapshot) -> list[QueueAction]:
    """R52: the open release-only train: nothing while it is tested; green, it lands its
    release commit alone; red, its release is at fault (R53); `main` moved under it, it ends
    and the next pass forms another if a release is still owed."""
    c = rep.release_train
    assert c is not None
    if qs.base and qs.base != rep.base:
        return [_train_end(qs, f"main moved to {qs.base[:12]} under the release train")]
    check = SlotCheck("green") if qs.config.ci == "none" else qs.slots.get(
        c.tip, SlotCheck("pending"))  # fmt: skip
    version = c.released.version if c.released else ""
    if (t := timed_out(check)) is not None:  # ci-reliability R19: retried, then held
        if (version, c.base) in rep.timeouts.held_releases:  # p3-r3: held once, then ended
            return [_train_end(qs, f"release {version} is set aside: its CI timed out")]
        if step(rep, c, t, qs) != "hold":
            return [retry_action(qs, rep, c, t)]
        return [hold_action(qs, rep, c, t),
                _train_end(qs, f"release {version} is set aside: its CI timed out")]  # fmt: skip
    if check.verdict == "pending":
        return [*unread_need(qs, c.tip, check), *_reruns(qs, [(c.tip, (), check)])]
    if check.verdict == "green":
        return [QueueAction("queue-land", qs.repo, f"land release {version} at {c.tip[:12]}",
                            sha=c.tip, base=rep.base, reason="release", version=version),
                _train_end(qs, f"landed release {version}")]  # fmt: skip
    return [_train_end(qs, f"release {version} is red on its own", c, check.failing),
            *_release_fault(qs, rep, version, check.failing)]  # fmt: skip


def _reruns(
    qs: QueueSnapshot, slots: Sequence[tuple[str, tuple[str, ...], SlotCheck]]
) -> list[QueueAction]:
    """super-fr#1816: one `queue-rerun` per slot (the commit CI tests, its entry, its checks)
    whose gate failed only on cancelled jobs, front first up to the first failing slot: those
    behind it are built again."""
    out: list[QueueAction] = []
    for sha, entries, check in slots:
        if check.verdict == "failing":
            break
        if check.rerun:
            runs = ", ".join(str(r) for r in check.rerun)
            out.append(QueueAction(
                "queue-rerun", qs.repo, f"re-run the failed jobs of run {runs} at {sha[:12]}: "
                "its gate failed only on cancelled jobs", entries=entries, sha=sha,
                runs=check.rerun))  # fmt: skip
    return out


def _form_release_train(rep: Replay, qs: QueueSnapshot, ready: bool) -> list[QueueAction]:
    """R52: with no train being run and no release blocked, a release-only train when the
    operator asked for a number, or when no PR is ready (the executor asks the release program
    whether one is owed for `main` as it stands, and closes nothing when none is)."""
    if not _releases(qs) or rep.blocked is not None or not rep.base or release_on_hold(rep):
        return []
    if rep.asked:
        return [
            QueueAction(
                "queue-release-train",
                qs.repo,
                f"release {rep.asked} on {rep.base[:12]} (asked)",
                base=rep.base,
                version=rep.asked,
            )
        ]
    if ready:
        return []
    return [QueueAction("queue-release-train", qs.repo,
                        f"release what is owed on {rep.base[:12]}", base=rep.base)]  # fmt: skip


def _plan_open(record: QueueRecord, qs: QueueSnapshot) -> QueuePlan:
    """One pass of a queue that works in trains (gates-and-queue R35b): with no train being
    run it closes one of the entries that are ready, at most `queue.depth`, and builds it; a
    train being built or tested builds only its own members, so an entry that becomes ready
    meanwhile joins the next train; once its slots are decided it lands the green prefix in
    one push, hands back the first red slot's PR and ends. The next pass closes the next."""
    rep = replay(record)
    entries = _entries(rep, qs)
    depth = qs.config.depth
    actions: list[QueueAction] = [*_blocked_need(qs, rep), *_refused_need(qs, rep),
                                  *hold_needs(qs, rep, retry_command(qs))]  # fmt: skip
    wave: int | None = None  # one continuous queue names no wave (gates-and-queue R28)
    if rep.release_train is not None:  # R52: nothing else is built while it runs
        actions += _plan_release_train(rep, qs)
        # its landing or its end is a plan until it ran: the next pass sees what came of it
        return replace(_tail(record, rep, qs, actions, entries), releasing=True)
    if still := _unread_train(rep, qs):  # neither landed, rebuilt nor ended on a failed read
        actions += _unread_warns(qs, record, still)
        plan = _tail(record, rep, qs, actions, [*still, *(k for k in entries if k not in still)])
        return replace(plan, train_waits=True)
    bare = rep.blocked is not None  # R53: a blocked release rides on no train
    held = hold_lineage(qs, entries)  # wave-queue-gaps R4, R5: never built, nor rebuilt
    actions += unread_files_warns(qs, entries, wave)  # review l-errors-r3: said once
    train = _train_of(rep, entries, qs)
    if train is not None:  # the train's members go first, in its own order
        entries[:] = [*(k for k in train if k in entries), *(k for k in entries if k not in train)]
    if qs.base and qs.base != rep.base:  # R14: a move of `main` the queue did not make
        key = f"queue-base\0{qs.repo}\0{qs.base}"
        if key not in qs.warned:
            actions.append(QueueAction(
                "queue-warn", qs.repo, f"{qs.repo}'s default branch moved to {qs.base[:12]} "
                f"outside the queue (from {rep.base[:12]}): every combination is rebuilt on "
                "it; no PR branch moves", wave=wave, key=key))  # fmt: skip
        window = tuple(k for k in train or () if k in entries)
        if window:  # R35d: the same members, built again as a new train on the new tip
            actions.append(_train_action(qs, window, qs.base, " (main moved under it)"))
            actions.append(QueueAction(
                "queue-rebuild", qs.repo, f"rebuild {', '.join(window)} on {qs.base[:12]}",
                wave=wave, entries=window, slots=tuple(range(1, len(window) + 1)),
                base=qs.base, no_release=bare))  # fmt: skip
            moved = replace(rep, base=qs.base, combos={})  # nothing stands on the moved base
            actions += lineage_actions(qs, moved, held, aimed(qs, moved, ()), wave)
            return _tail(record, rep, qs, actions, entries)
        # Nothing to rebuild: the queue goes on from the moved `main`.
        rep = replace(rep, base=qs.base, combos={})
    actions += _removed_ejects(rep, qs, wave)
    by_id = {b.id: b for b in qs.batches}
    earlier: list[tuple[str, Sequence[str]]] = []
    ejects = len(actions)
    for key in list(entries):  # R6: a conflict met at build, at the head it still has
        met = qs.conflicts.get(key)
        if met is None or met.head != _head(key, qs):
            continue
        batch = by_id.get(key)
        decided = (conflict_decision(batch.events, met.head, met.paths, earlier,
                                     qs.leads.get(key)).kind
                   if batch is not None else "")  # fmt: skip
        earlier.append((key, met.paths))
        entries.remove(key)
        said = met.reason or f"it conflicts in {', '.join(met.paths)}"
        actions.append(QueueAction(
            "queue-eject", qs.repo, f"eject {key}: {said}",
            wave=wave, entries=(key,), reason="conflict", paths=met.paths, decision=decided,
            batch=key if batch is not None else "", head=met.head))  # fmt: skip
    members = [k for k in train or () if k in entries]
    if train is not None and not members:
        actions.append(_train_end(qs, "no member is left in it"))
    valid = _valid(members, rep.base, rep.combos, qs) if members else []
    target = aimed(qs, rep, valid)  # R1: computed after this pass's ejections
    # queue-overlap-authority R6, R7: behind the train, so `valid` and `target` stand
    actions += trial_ejects(qs, entries, target, wave, earlier, len(members))
    actions[ejects:] = [replace(a, base=target[0], slots=target[1]) for a in actions[ejects:]]
    actions += [*lineage_actions(qs, rep, held, target, wave),
                *reissue_actions(qs, rep, target, wave)]  # fmt: skip
    actions += _reruns(qs, [(c.tip, c.chain[-1:], _verdict(c, qs)) for c in valid])
    actions += timeout_asks(qs, rep, [(c, _verdict(c, qs)) for c in valid])  # ci-reliability
    if not members:  # no train is being run: close one of what is ready now
        todo = tuple(entries[:depth])
        release = _form_release_train(rep, qs, bool(todo))
        if release:  # R52: a release-only train goes first
            actions += release
        elif todo:
            actions.append(_train_action(qs, todo, rep.base, ""))
            actions.append(QueueAction(
                "queue-build", qs.repo, f"build {', '.join(todo)} on {rep.base[:12]}", wave=wave,
                entries=todo, slots=_free((), depth, len(todo)), base=rep.base,
                no_release=bare))  # fmt: skip
    elif len(valid) < len(members):  # building: a member has no standing combination
        todo = tuple(members[len(valid) :])
        on = valid[-1].sha if valid else rep.base
        actions.append(QueueAction(
            "queue-build", qs.repo, f"build {', '.join(todo)} on {on[:12]}", wave=wave,
            entries=todo, slots=_free(valid, depth, len(todo)), base=on,
            no_release=bare or any(c.retest_of is not None for c in valid)))  # fmt: skip
    else:
        entries = _decided(qs, rep, members, valid, entries, actions, by_id)
    actions += trial_actions(qs, entries, target, wave, actions)
    return _tail(record, rep, qs, actions, entries)


def _decided(
    qs: QueueSnapshot,
    rep: Replay,
    members: Sequence[str],
    valid: Sequence[Combo],
    entries: list[str],
    actions: list[QueueAction],
    by_id: Mapping[str, Batch],
) -> list[str]:
    """A train whose every member stands (R35b): nothing while a slot ahead of the first red
    is still testing; a first red rebuilt once fresh inside the train (R13); else the green
    prefix landed in one push, the first red slot's PR handed back and the train ended.
    Returns the entries left after the pass."""
    green = 0
    while (green < len(valid) and _verdict(valid[green], qs).verdict == "green"
           and valid[green].retest_of is None):  # fmt: skip
        green += 1
    if green < len(valid) and _verdict(valid[green], qs).verdict == "pending":
        actions += unread_need(qs, valid[green].tip, _verdict(valid[green], qs))  # R17
        return entries  # testing: a train lands only once its slots are decided
    held: QueueAction | None = None  # ci-reliability R13: its retries are spent
    if green < len(valid) and (t := timed_out(_verdict(valid[green], qs))) is not None:
        if step(rep, valid[green], t, qs) != "hold":
            return entries  # re-run on the same commit (`timeout_asks`)
        held = hold_action(qs, rep, valid[green], t)
    fault = valid[green] if green < len(valid) and valid[green].retest_of is not None and \
        _verdict(valid[green], qs).verdict == "green" else None  # fmt: skip
    if green < len(valid) and fault is None and held is None:  # R13: all ahead green, it red
        red = valid[green]
        key, check = red.chain[-1], _verdict(red, qs)
        if rep.builds.get((red.parent, key, red.heads[-1]), 0) < 2:
            todo = tuple(members[green:])  # once more, as a fresh commit with the same tree
            slots = (red.slot, *(s for s in _free(valid[:green], qs.config.depth, len(todo))
                                 if s != red.slot))[: len(todo)]  # fmt: skip
            on = valid[green - 1].sha if green else rep.base
            # R53: a slot that carried a release is tested once more without it
            without = f", without release {red.released.version}" if red.released else ""
            actions.append(QueueAction(
                "queue-build", qs.repo, f"build {', '.join(todo)} on {on[:12]} ({key} rebuilt "
                f"fresh, same tree{without})", entries=todo, slots=slots, base=on,
                fresh_entry=key, no_release=bool(red.released) or rep.blocked is not None,
                retest_of=red.released, checks=check.failing if red.released else ()))  # fmt: skip
            return entries
    done = tuple(members[:green])
    if done:
        tip = valid[green - 1]
        actions.append(QueueAction("queue-land", qs.repo, f"land {', '.join(done)} at "
                                   f"{tip.sha[:12]}", entries=done, sha=tip.sha))  # fmt: skip
        entries = [k for k in entries if k not in done]
    if fault is not None and fault.retest_of is not None:  # R53: green without its release
        version, checks = fault.retest_of.version, fault.retest_checks
        landed = f"landed {', '.join(done)}" if done else "landed nothing"
        actions.append(QueueAction(
            "queue-train-end", qs.repo, f"the train ends: {landed}; release {version} is at "
            f"fault ({', '.join(checks) or 'checks failing'} failed with it, {fault.chain[-1]} "
            "is green without it)", release_fault=version, checks=checks))  # fmt: skip
        actions += _release_fault(qs, rep, version, checks)
        return entries
    if held is not None:  # no hand-back, no release at fault: the others go on (R13)
        entries.remove(held.entries[0])
        landed = f"landed {', '.join(done)}" if done else "landed nothing"
        actions += [held, _train_end(qs, f"{landed}; {held.entries[0]} is set aside: its CI "
                                     "timed out")]  # fmt: skip
        return entries
    if green < len(valid):
        red = valid[green]
        key, check = red.chain[-1], _verdict(red, qs)
        batch, pr = by_id.get(key), qs.live.get(key)
        told: str = (
            red_decision(batch.events, pr.number, pr.head, check.failing,
                         qs.sessions.get(key, "unknown"))
            if batch is not None and pr is not None else ""
        )  # fmt: skip
        entries.remove(key)
        actions.append(QueueAction(
            "queue-eject", qs.repo, f"eject {key}: combination {red.sha[:12]} failed "
            f"twice ({', '.join(check.failing) or 'checks failing'})",
            entries=(key,), reason="red", sha=red.sha, checks=check.failing,
            decision=told, batch=key if batch is not None else "",
            head=red.heads[-1]))  # fmt: skip
    landed = f"landed {', '.join(done)}" if done else "landed nothing"
    actions.append(_train_end(qs, landed + (f", handed back {red.chain[-1]}"
                                            if green < len(valid) else "")))  # fmt: skip
    return entries


def _removed_ejects(rep: Replay, qs: QueueSnapshot, wave: int | None) -> list[QueueAction]:
    """wave-queue-gaps R12: an operator entry taken out with `fr triage queue remove` while it
    is in the queue leaves it, with reason `operator` (no verdict on its head: re-added, it
    joins again at the same head)."""
    out = []
    for key in rep.order:
        if key not in qs.removed:
            continue
        head = next((c.heads[c.chain.index(key)] for c in rep.combos.values() if key in c.chain),
                    "")  # fmt: skip
        out.append(QueueAction("queue-eject", qs.repo, f"eject {key}: the operator removed it "
                               "(`fr triage queue remove`)", wave=wave, entries=(key,),
                               reason="operator", head=head))  # fmt: skip
    return out


def _operator_pending(qs: QueueSnapshot) -> dict[str, datetime]:
    """wave-queue-gaps R15: the pending operator entries (added, not removed, open), less any a
    queue record of the repo landed, with their add time."""
    landed = landed_keys(qs.records)
    return {k: at for k, at in qs.pending_operator.items() if k not in landed}


def operator_needs(qs: QueueSnapshot) -> tuple[QueueAction, ...]:
    """wave-queue-gaps R15, as amended by l-errors-r2: every pending operator entry is a Need
    naming `queue remove`, whatever the queue's state: at once when its trust rule refuses it,
    else once it has been pending for `stall_hours` since the later of its add and the queue's
    last landing. A Need is blocked, so a drive whose only work is such an entry can end."""
    last = current_record(qs)
    lands = [e.at for e in last.events if isinstance(e, QueueLandEvent)] if last else []
    args = "".join(f" {a}" for a in qs.scope_args)
    out = []
    for key, added_at in sorted(_operator_pending(qs).items()):
        n = key.rpartition("#")[2]
        remove = f"`fr triage queue remove --pr {n}{args}`"
        if (why := qs.refused_operator.get(key)) is not None:
            out.append(QueueAction(
                "queue-need", qs.repo, f"{key} was added to {qs.repo}'s merge queue but is "
                f"not admitted ({why}): take it out with {remove}",
                entries=(key,)))  # fmt: skip
            continue
        if qs.now - max([added_at, *lands]) < timedelta(hours=qs.config.stall_hours):
            continue
        out.append(QueueAction(
            "queue-need", qs.repo, f"{key} was added to {qs.repo}'s merge queue and has not "
            f"landed for {qs.config.stall_hours} h: land it (a valid approved-fr, green "
            f"checks), or take it out with {remove}", entries=(key,)))  # fmt: skip
    return tuple(out)


def operator_work(pending: Mapping[str, Mapping[str, datetime]], plans: Sequence[QueuePlan]) -> int:
    """How many operator entries are the driver's work this pass (review p2-r2, R14, R15):
    every pending one (added, not removed, open, not landed) but those whose stall Need
    *plans* report, which count as the operator's (a `queue-need` is blocked). So a drive
    whose batches have all finished keeps running while an added PR has yet to land."""
    stalled = {(q.repo, k) for q in plans for a in q.actions if a.kind == "queue-need"
               for k in a.entries}  # fmt: skip
    releasing = sum(q.releasing for q in plans)  # gates-and-queue R52: a release train in CI
    return releasing + sum((repo, k) not in stalled for repo, keys in pending.items()
                           for k in keys)  # fmt: skip


def _tail(
    record: QueueRecord,
    rep: Replay,
    qs: QueueSnapshot,
    actions: list[QueueAction],
    entries: Sequence[str],
) -> QueuePlan:
    """Every pass that builds ends here, a foreign move's included."""
    actions.extend(_ejected_other_needs(record, rep, qs))
    return QueuePlan(qs.repo, tuple(actions), tuple(entries))


def _ejected_other_needs(record: QueueRecord, rep: Replay, qs: QueueSnapshot) -> list[QueueAction]:
    """R32: an operator entry ejected at the head it still has has no session to hand it
    back to, so it is a Need until its head moves or it is closed."""
    out: list[QueueAction] = []
    target = aimed(qs, rep, tuple(rep.combos.values()))
    for o in qs.others:
        head = rep.ejected.get(o.key)
        pr = qs.live.get(o.key)
        if head is None or pr is None or pr.state != "OPEN" or head != pr.head:
            continue
        merge = (f"; to fix a conflict, {merge_clause(qs, target)}"
                 if brief_mode(qs.config, qs.method) == "slot" else "")  # R6  # fmt: skip
        out.append(QueueAction(
            "queue-need", qs.repo, f"{o.kind} PR #{o.pr} was ejected from {qs.repo}'s merge "
            f"queue at {head[:12]} (it conflicts or its combination failed): the queue holds "
            f"it out until its head moves; fix it on its branch, or close it{merge}",
            entries=(o.key,)))  # fmt: skip
    return out


def _base_needs(qs: QueueSnapshot) -> tuple[QueueAction, ...]:
    """A Need for each open entry PR the queue refuses for its base: it is never merged
    and nothing else would say so."""
    out = []
    for key, pr in sorted(qs.live.items()):
        why = base_refusal(pr, qs) if pr.state == "OPEN" else ""
        if why:
            out.append(QueueAction("queue-need", qs.repo,
                                   f"PR #{pr.number} ({key}) {why}; the queue never merges it",
                                   batch=key))  # fmt: skip
    return tuple(out)


def _operator_head_needs(qs: QueueSnapshot, known: Mapping[str, str]) -> tuple[QueueAction, ...]:
    """gates-and-queue R32: an operator entry whose own head is red or conflicting has no
    session to hand it back to, so it is a Need at once, naming the checks or the paths. It
    leaves the Needs when its head moves to a green, clean one. *known* is `states(qs)`."""
    out = []
    args = "".join(f" {a}" for a in qs.scope_args)
    for o in qs.others:
        state = known.get(o.key, "")
        if not state or state_kind(state) not in ("red", "conflicts"):
            continue
        out.append(QueueAction(
            "queue-need", qs.repo, f"{o.key} is {state}: the queue holds it out until its head "
            f"moves; fix it on its branch, or take it out with `fr triage queue remove --pr "
            f"{o.pr}{args}`", entries=(o.key,)))  # fmt: skip
    return tuple(out)


def plan_queue(qs: QueueSnapshot) -> QueuePlan:
    """One pass of one repo's queue (§A). Every known PR's state (R31) is read once and
    serves both the operator entries' head Needs (R32) and the view."""
    if qs.config.hold:
        return _held_queue(qs)
    plan = _plan_queue(qs)
    known = states(qs, _leaving(plan.actions, retry_command(qs)))
    needs = () if any(a.kind == "queue-held" for a in plan.actions) else _base_needs(qs)
    named = {k for a in plan.actions if a.kind == "queue-need" for k in a.entries}
    heads = tuple(a for a in _operator_head_needs(qs, known) if not set(a.entries) & named)
    said = {k for a in heads for k in a.entries}
    needs = (*needs, *heads, *(a for a in operator_needs(qs) if not set(a.entries) & said),
             *_refused_build_need(qs, plan))  # fmt: skip
    plan = replace(plan, actions=(*plan.actions, *needs)) if needs else plan
    view = queue_view(plan, qs=qs, known=known)
    unread = frozenset(k for k, v in qs.approvals.items() if undecided_why(v))
    return replace(plan, view=view, readiness=_readiness(plan, qs), waiting=tuple(waiting(qs)),
                   unread=unread)  # fmt: skip


def unheld(qs: QueueSnapshot) -> QueueSnapshot:
    """*qs* as if the driver did not hold the repo (`QueueConfig.hold`)."""
    return replace(qs, config=replace(qs.config, hold=""))


def _held_queue(qs: QueueSnapshot) -> QueuePlan:
    """The plan of a repo the board read as held (triage-board-fixes R3): one `queue-held` and
    no entry, as the driver's `held_plan` leaves it, with every PR's state and verdict."""
    from fr.triage.readiness import held_readiness

    why = f"{qs.repo}'s merge queue is held: {qs.config.hold}"
    plan = QueuePlan(qs.repo, (QueueAction("queue-held", qs.repo, why),))
    known = states(qs)
    judged = [o.key for o in qs.others]
    judged += [b.id for b in qs.batches
               if (pr := qs.live.get(b.id)) is not None and pr.state == "OPEN"]  # fmt: skip
    return replace(
        plan,
        view=replace(queue_view(plan, qs=qs, known=known), hold=qs.config.hold),
        readiness={k: held_readiness(k, qs, known.get(k, "")) for k in judged},
    )


def _readiness(plan: QueuePlan, qs: QueueSnapshot) -> dict[str, Readiness]:
    """batch-merge-readiness R4, R5: every open batch PR's verdict, an approved one placed in
    the plan's own entry order."""
    from fr.triage.readiness import batch_readiness, in_queue_order, operator_readiness

    order = (*plan.entries, *(k for k in plan.waiting if k not in plan.entries))
    out: dict[str, Readiness] = {
        o.key: in_queue_order(operator_readiness(o.key, qs), o.key, order, qs) for o in qs.others
    }
    for b in qs.batches:
        pr = qs.live.get(b.id)
        if pr is not None and pr.state == "OPEN":
            out[b.id] = in_queue_order(batch_readiness(b, qs), b.id, order, qs)
    return out


def _plan_queue(qs: QueueSnapshot) -> QueuePlan:
    """gates-and-queue R28: the scope's current record, or a new one on the default branch as
    read now. With neither (no record, and `main` unread or no scope to own a record) nothing
    is built: the ready entries are listed only."""
    record = current_record(qs)
    if record is None:
        if not qs.base or not qs.scope:
            return QueuePlan(qs.repo, (), tuple(_entries(replay(_EMPTY), qs)))
        record = QueueRecord(repo=qs.repo, scope=qs.scope, base=qs.base)
    halt = live_halt(record, qs)
    return _halted(record, qs, halt) if halt is not None else _plan_open(record, qs)


_EMPTY = QueueRecord(repo="-", scope="-", base="-")
"""A record of no queue: what an unread `main` replays, so nothing stands and nothing landed."""


# ------------------------------------------------------------------ lines


STATE_KINDS: tuple[str, ...] = (
    "unapproved",
    "ready",
    "red",
    "conflicts",
    "gated",
    "waiting",
    "in train",
    "landed",
    "legacy",
    HOLD_STATE,
)
"""The closed set of entry states (spec 2026-12-09-gates-and-queue R31), each a word or the
head of a line: `unapproved` (or `unapproved: <why>`, a label that does not count), `ready`,
`red at <sha>: <checks>`, `conflicts: <paths>`,
`gated: <gate>`, `waiting: <why>` (what the admission rule refuses for a reason the set has no
other word for: another base, CI running, not delivered, a held queue, outside the selection,
a label nobody read;
R36a adds `waiting: gates of wave <N>`), `in train <id> slot <k>`, `landed <sha>` and `legacy`
(an entry of a kind R29 removed, read from an older record); spec 2026-12-batch-ci-reliability
R14 adds `infrastructure hold: <runs> timed out (<jobs>) in <n> attempts; next: <action>`."""


def state_kind(state: str) -> str:
    """The kind of the closed set *state* is (`STATE_KINDS`); ValueError for any other."""
    for kind in STATE_KINDS:
        if state == kind or state.startswith((f"{kind} ", f"{kind}:")):
            return kind
    raise ValueError(f"{state!r} is no queue entry state")


@dataclass(frozen=True)
class _Index:
    """One read of a queue record (p5-r10): the order its events name entries in, the `main`
    each landed entry landed at, and each entry's last build or eject."""

    refs: tuple[str, ...]
    lands: Mapping[str, str]
    last: Mapping[str, QueueBuiltEvent | QueueEjectEvent]


def _index(record: QueueRecord | None) -> _Index:
    refs: list[str] = []
    lands: dict[str, str] = {}
    last: dict[str, QueueBuiltEvent | QueueEjectEvent] = {}
    for event in record.events if record is not None else ():
        if isinstance(event, QueueLandEvent):
            lands.update({entry_key(e): event.main for e in event.entries})
        elif isinstance(event, QueueBuiltEvent | QueueEjectEvent):
            last[entry_key(event.entry)] = event
        refs.extend(entry_key(ref) for ref in _refs(event))
    return _Index(tuple(dict.fromkeys(refs)), lands, last)


def _eject_at(key: str, head: str, index: _Index) -> QueueEjectEvent | None:
    """*key*'s eject (not by the operator) at *head*, if it is the record's last word on it:
    a later build means it re-entered."""
    event = index.last.get(key)
    if not isinstance(event, QueueEjectEvent) or event.reason == "operator":
        return None
    return event if event.head is None or event.head == head else None


def _leaving(actions: Sequence[QueueAction], retry: str) -> dict[str, str]:
    """The state of each entry *actions* eject or set aside (*retry* lifts the hold) this
    pass, from the action itself: its record is not written yet, and an ejected PR re-enters
    only once its head moves (R6)."""
    out: dict[str, str] = {}
    for a in actions:
        if a.kind == "queue-timeout-hold" and a.entries:  # ci-reliability R14
            out[a.entries[0]] = action_state(a, retry)
            continue
        if a.kind != "queue-eject" or a.reason == "operator":
            continue
        for key in a.entries:
            out[key] = _ejected_state(a.reason, a.head, a.checks, a.paths)
    return out


def _ejected_state(reason: str, head: str, checks: Sequence[str], paths: Sequence[str]) -> str:
    if reason == "conflict":
        return f"conflicts: {', '.join(paths) or 'paths unknown'}"
    return f"red at {head[:12]}: {', '.join(checks) or 'its combination failed'}"


_PARENS = re.compile(r"\(([^()]*)\)\s*$")
"""An eject written before p5-r11 names its failing checks only in its detail's last
parentheses; a newer one carries them in `checks`."""


def _eject_state(event: QueueEjectEvent, head: str) -> str:
    checks: tuple[str, ...] = tuple(event.checks)
    if not checks and event.reason == "red" and (said := _PARENS.search(event.detail)):
        checks = tuple(said.group(1).split(", "))
    return _ejected_state(event.reason, head, checks, ())


_HELD_FIRST = ("ci-red", "conflicting", "gate-held")
"""The verdicts that name the PR's own head: they win over an eject at that head."""


def _verdict_state(r: Readiness, pr: LivePr) -> str:
    """The R31 state of a readiness verdict (`fr.triage.readiness`: the one admission rule).
    What the rule refuses for a reason the closed set has no word for is `waiting: <why>`."""
    kind = r.kind
    if kind == "ci-red":
        return f"red at {pr.head[:12]}: {r.reason}"
    if kind == "conflicting":
        return f"conflicts: {r.reason}"
    if kind == "gate-held":
        return "gated: ops-pre"
    if kind in ("approval-voided", "ready-for-approval"):
        return "unapproved"
    if kind in ("approved-not-delivered", "not-delivered"):
        return f"waiting: not delivered: {r.reason}"
    if kind == "ci-running":
        return "waiting: CI running"
    if kind == "queue-unproven":
        return f"waiting: its evidence relies on the merge queue, and {r.reason}"
    if kind in ("queue-held", "other-base", "approval-unread"):
        return f"waiting: {r.reason}"
    return "ready" if r.admits else "waiting: not admitted"


def _state_of(
    key: str,
    qs: QueueSnapshot,
    rep: Replay,
    index: _Index,
    leaving: Mapping[str, str] | None,
    batches: Mapping[str, Batch],
    others: frozenset[str],
    wait: Mapping[str, str] | None = None,
    in_train: bool = True,
) -> str | None:
    """*key*'s one state (R31), first match wins; None for a PR the queue no longer knows
    (closed or merged unlanded, p5-r1). Without *in_train* a train member reads as its own
    readiness does: a held repo's train does not move (triage-board-fixes R3)."""
    from fr.triage.readiness import batch_readiness, operator_readiness

    if key.startswith("legacy#"):
        return "legacy"
    if key in index.lands:
        return f"landed {index.lands[key][:12]}"
    if leaving and key in leaving:
        return leaving[key]
    pr = qs.live.get(key)
    head = pr.head if pr is not None else ""
    eject = _eject_at(key, head, index)
    judged = qs.approvals.get(key)
    unread = undecided_why(judged)  # its train stays as it is (`_unread_train`)
    uncounted = isinstance(judged, Unlabelled) and judged.kept and judged.why != ""
    if in_train and eject is None and (unread or (pr is not None and not uncounted)):
        for combo in rep.combos.values():
            if key in combo.chain and (
                unread or combo.heads[combo.chain.index(key)] == head
            ):  # fmt: skip
                return f"in train {combo.base[:12]} slot {combo.slot}"
    if key in qs.pending_operator and key not in others:
        # added; its approval at its head is not recorded, or it was read why it does not count
        if unread:
            return f"waiting: {unread}"
        why = operator_readiness(key, qs).uncounted
        return f"unapproved: {why}" if why else "unapproved"
    if pr is None or pr.state != "OPEN":
        return None
    batch = batches.get(key)
    if batch is not None:
        r = batch_readiness(batch, qs)
    elif key in others:
        r = operator_readiness(key, qs)
    else:
        return None
    if wait and key in wait:  # R36a: the waiting list; a conflict is shown, not handed back
        return wait[key] + (f"; conflicts: {r.reason}" if r.kind == "conflicting" else "")
    if r.kind in _HELD_FIRST:
        return _verdict_state(r, pr)
    met = qs.conflicts.get(key)
    if met is not None and met.head == head:  # the executor met it at this head
        return f"conflicts: {', '.join(met.paths) or 'paths unknown'}"
    if eject is not None:  # R6: back once its head moves
        return _eject_state(eject, head)
    hold = rep.timeouts.held.get(key)  # ci-reliability R13, R14: back on a retry or a new head
    if hold is not None and hold.event.head == head:
        return hold_state(hold, retry_command(qs))
    if r.kind == "merges-next" and batch is not None and not r.admits:
        if qs.stages.get(key) != "pr-open":
            return f"waiting: stage {qs.stages.get(key) or 'unknown'}"
        if qs.eligible is not None and key not in qs.eligible:
            return "waiting: outside this pass's selection"
    return _verdict_state(r, pr)


def states(qs: QueueSnapshot, leaving: Mapping[str, str] | None = None) -> dict[str, str]:
    """Every PR *qs*'s queue knows, in queue order, with exactly one state from `STATE_KINDS`
    (spec 2026-12-09-gates-and-queue R31): its batches with an open PR, the operator's PRs
    added and not removed, and every entry the current record built, landed or holds as
    `legacy`, less a PR that closed unlanded. A state is the readiness verdict's
    (`fr.triage.readiness`, the one admission rule), so what the rule refuses never reads
    `ready`. The queue line, the board, `fr triage queue list` and the PR comments read it.
    *leaving* are the states of the entries the pass ejects now (`_leaving`). In a repo the
    board read as held, a PR that only the hold stops waits for it, and any other keeps the
    state it has without the hold (triage-board-fixes R3). Pure: no clock, no forge, no git;
    the record is read once (`_index`)."""
    hold = qs.config.hold
    qs = unheld(qs) if hold else qs
    record = current_record(qs)
    rep = replay(record) if record is not None else replay(_EMPTY)
    index = _index(record)
    batches = {b.id: b for b in qs.batches}
    others = frozenset(o.key for o in qs.others)
    open_batches = [b.id for b in qs.batches
                    if (p := qs.live.get(b.id)) is not None and p.state == "OPEN"]  # fmt: skip
    operators = [*(o.key for o in qs.others), *sorted(qs.pending_operator)]
    train = [k for c in sorted(rep.combos.values(), key=lambda c: c.slot) for k in c.chain]
    order = [*train, *_entries(rep, qs), *open_batches, *operators,
             *(k for k in index.refs if k not in index.lands), *index.lands]  # fmt: skip
    out: dict[str, str] = {}
    wait = waiting(qs)
    for key in dict.fromkeys(order):
        if key in qs.removed:
            continue
        state = _state_of(key, qs, rep, index, leaving, batches, others, wait, not hold)
        if state is not None:
            out[key] = f"waiting: {hold}" if hold and state == "ready" else state
    return out


def _refs(event: object) -> tuple[QueueEntryRef, ...]:
    """The entries a queue *event* names."""
    entry = getattr(event, "entry", None)
    entries = getattr(event, "entries", None)
    if isinstance(entry, QueueEntryRef):
        return (entry,)
    return tuple(entries) if isinstance(entries, list) else ()


@dataclass(frozen=True)
class QueueView:
    """One repo's queue as the operator reads it (R25, gates-and-queue R31): the base, every
    known PR with its one state (`states`) and what landed. Built by `queue_view`, rendered by
    `queue_line`; the Batches page, the pass and the PR comment read the same one."""

    repo: str
    base: str
    entries: tuple[tuple[str, str], ...] = ()
    landed: tuple[str, ...] = ()
    halted: str = ""  # "": the queue is not halted; else `held` or `stopped`
    hold: str = ""  # why the driver would hold the repo (`QueueConfig.hold`), "" when not
    # ci-reliability R19: the release set aside on this base, as its state says it; "" none
    release_hold: str = ""


def queue_view(
    plan: QueuePlan,
    record: QueueRecord | None = None,
    qs: QueueSnapshot | None = None,
    leaving: Mapping[str, str] | None = None,
    known: Mapping[str, str] | None = None,
) -> QueueView:
    """*plan*'s queue read as R31 says. With *qs* (the driver's pass, the board) every known
    PR's state is `states(qs)` (or *known*, already read); without it (a reader with the
    record alone) *plan*'s entries read `in train` or `ready` and the record's ejected
    entries the state of their eject."""
    if record is None and qs is not None:
        record = current_record(qs)
    rep = replay(record) if record is not None else None
    index = _index(record)
    if qs is not None:
        got = known if known is not None else states(qs, leaving)
        entries = tuple((k, v) for k, v in got.items() if state_kind(v) != "landed")
    else:
        found: list[tuple[str, str]] = []
        for key in plan.entries:
            combo = next((c for c in rep.combos.values() if key in c.chain), None) if rep else None
            found.append((key, f"in train {combo.base[:12]} slot {combo.slot}" if combo
                          else "ready"))  # fmt: skip
        for k, head in rep.ejected.items() if rep is not None else ():
            eject = _eject_at(k, head, index)
            if k in plan.entries or k in index.lands or eject is None:
                continue
            found.append((k, _eject_state(eject, head)))
        for k, hold in rep.timeouts.held.items() if rep is not None else ():  # ci-reliability
            if k not in plan.entries and k not in index.lands:
                found.append((k, hold_state(hold, f"fr triage queue retry {plan.repo}")))
        entries = tuple(found)
    halt = live_halt(record, qs) if record is not None and qs is not None else None
    base = (rep.base if rep else "") or (qs.base if qs else "")
    halted = halt.state if halt is not None else ""
    retry = retry_command(qs) if qs is not None else f"fr triage queue retry {plan.repo}"
    on = (qs.base if qs is not None else "") or base  # R19: held on the `main` it stands on
    held = release_hold_line(rep, on, retry) if rep is not None else ""
    return QueueView(plan.repo, base, entries, tuple(index.lands), halted, release_hold=held)


def queue_line(
    plan: QueuePlan, record: QueueRecord | None = None, qs: QueueSnapshot | None = None
) -> str:
    """One repo's queue in one line (R25, gates-and-queue R31): `queue <repo>: on abc123 ·
    a in train abc123 slot 1, b ready, c red at def456: lint · landed x`."""
    view = (
        plan.view if plan.view and record is None and qs is None else queue_view(plan, record, qs)
    )
    parts = [f"on {view.base[:12]}" if view.base else "on an unread base"]
    if view.halted:
        parts.append(f"halted ({view.halted})")
    if view.hold:
        parts.append(f"held ({view.hold})")
    if view.release_hold:
        parts.append(view.release_hold)
    if view.entries:
        parts.append(", ".join(f"{k} {state}" for k, state in view.entries))
    if view.landed:
        parts.append("landed " + ", ".join(view.landed))
    return f"queue {view.repo}: " + " · ".join(parts)


def queue_action_line(action: QueueAction) -> str:
    """The line a queue action prints."""
    return f"{action.kind} {action.repo}: {action.detail}"

"""`fr triage batch` — groups of judged issues delivered as one run
(spec 2026-09-25-triage-batches §3.A, §3.B, §3.E).

- `list` prints the batches in `judgements.yaml`; it needs no facts.json.
- `create` / `edit` write only the `batches:` section, through the loader's
  own model (`fr.triage.batch.save_batches`), then hold the open-batch rule.
  They load facts.json too, because that rule needs derived stages.
- `cancel` removes `fr:in-progress`, posts a withdrawal marker comment on each
  member and appends a `cancel` event — only with `--yes` (decision d1);
  without it, it prints what it would do and writes nothing.
- `suggest` prints candidate groupings and writes nothing.
- `adopt` puts a session already running (started by hand) under the wave
  driver as an existing batch: it renames the session's branch to the batch
  branch, supersedes an open PR, labels the runner tab, records a dispatch and
  marks the members (spec 2026-10-06-triage-batch-adopt).
- `dispatch` hands a batch to a run-capable runner as one `unit="run"` item
  (§3.C), reserving its version (§3.D) and making it visible on the forge
  (§3.E); `--repair` redoes only the forge writes.

This module is `fr`'s second sanctioned soft point into `fr_dispatch`
(`tests/unit/test_import_direction.py` `_SOFT_POINTS`): every such import sits
inside a function, behind `importlib.util.find_spec("fr_dispatch")`, with the
same install message as `apply_cmd.py`.

Every forge operation goes through the `GhClient` adapter (§3.J), built by
`make_client`; this module never runs `gh`/`glab`/`tea` and never touches
triage's `Forge`, which serves `collect` alone.

Exit codes: 0 success; 1 a forge write failed (the event is not appended, so a
re-run completes it); 2 a refusal (unknown or duplicate batch, a load or
open-batch rule, a stage that forbids the change, a forge operation the
backend declares unsupported).
"""

from __future__ import annotations

import importlib
import importlib.metadata
import json
import os
import re
import shlex
import sys
import tempfile
import time
import uuid
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from contextlib import contextmanager, nullcontext, suppress
from datetime import UTC, date, datetime
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, Any, Literal, TypeIs, cast, overload

import typer
from pydantic import ValidationError

from fr.acceptance.ci import CI_CONFIG_PATHS
from fr.commands import triage_cmd, triage_kanban_cmd
from fr.commands.triage_cmd import (
    DirOpt,
    OrgOpt,
    QuotaFloorOpt,
    RepoOpt,
    WorkspaceOpt,
    _load_state,
    _previous_facts,
    _scope,
    _sync_with_ref,
    batch_app,
    collect_into,
    drive_lock_dir,
    rate_limit_reason,
    resolve_state_dir,
)
from fr.commands.triage_cmd import console as console  # read by triage_drive_loop
from fr.commands.triage_cmd import err_console as err_console  # a port, read at call time
from fr.commands.triage_cmd import fail as _fail

# Read by the driver through `command_ports()`, at call time (spec 2026-11-28-arch-triage-ports
# R2): the aliases keep them this module's attributes, which the tests patch.
from fr.commands.triage_cmd import fetch_now as fetch_now
from fr.commands.triage_cmd import plan_paced_pass as plan_paced_pass
from fr.commands.triage_cmd import push_now as push_now

# The looping driver's boundary and supervision; the aliased names are re-exported, because
# the drive command and the tests patch and call them here.
from fr.commands.triage_drive_loop import LoopEnd as LoopEnd
from fr.commands.triage_drive_loop import _driver_started as _driver_started
from fr.commands.triage_drive_loop import _emit as _emit
from fr.commands.triage_drive_loop import (
    _host_lease,
    _run_driver,
    _say,
    _supervise_drive,
)
from fr.commands.triage_drive_loop import _host_loop as _host_loop
from fr.commands.triage_drive_loop import _log as _log
from fr.commands.triage_drive_loop import _supervise as _supervise
from fr.commands.triage_drive_loop import _wait as _wait
from fr.commands.triage_drive_loop import drive_log_attached as drive_log_attached
from fr.commands.triage_drive_loop import wait_out as wait_out
from fr.commands.triage_drive_loose import act_loose as act_loose
from fr.commands.triage_drive_loose import loose_ledgers as loose_ledgers
from fr.commands.triage_kanban_cmd import load_runner as kanban_load_runner
from fr.commands.triage_kanban_cmd import probe_item as probe_item
from fr.commands.triage_kanban_cmd import try_load as try_load
from fr.config.space import LEGACY_PROFILES, PROFILES
from fr.config.space import rel as space_rel
from fr.ghclient import MERGE_METHODS, GhClient, UnsupportedForgeOperation
from fr.hostclient import FORGE_ERRORS, client_for_url
from fr.isolation.adopt import (
    bind_session,
    enter_workspace,
    reusable_workspace,
    session_worktree,
    workspace_containing,
    workspace_path,
)
from fr.isolation.rename import IsolationError, rename_branch
from fr.labels import (
    FR_IN_PROGRESS,
    passed_gates,
)
from fr.services import ServicesError
from fr.services.resolve import resolve_services
from fr.triage import batch_closeout as collected
from fr.triage.admit_recheck import recheck_admitted
from fr.triage.approval import (
    EventWriter,
    PatchIdOf,
    ensure_approval_label,
)
from fr.triage.batch import (
    CLOSED_OUT,
    QueueEntry,
    allowed_authors,
    batch_branch,
    batch_item_id,
    batch_pr,
    batch_repo,
    batch_workflow,
    check_dependencies,
    check_open_membership,
    closeout_state,
    dependency_state,
    derive_batch_stage,
    distrust,
    effective_handle,
    last_dispatch,
    left_scope,
    left_scope_note,
    lifecycle_events,
    mixed_themes,
    parse_refs,
    pr_open_queue,
    recorded_branch,
    resolve_launch,
    resolve_ref,
    save_batches,
    save_closeouts,
    save_queues,
    session_state,
    suggest,
    withdrawal_body,
    withdrawn_already,
)
from fr.triage.batch_dispatch import (
    CLOUD_PREFLIGHT_RUNNERS,
    DISPATCHABLE,
    LIVE_STAGES,
    NO_APPROVAL_LINE,
    dispatch_comment,
    dispatched_already,
    live_reservations,
    obsolete_refusal,
    render_brief,
    worker_remedy,
)
from fr.triage.batch_drive import (
    DEFAULT_MAX_INFLIGHT,
    DEFAULT_WORKSPACE_PREFIX,
    Pass,
    Summary,
    collected_item_id,
    collected_used,
    marker_of,
)
from fr.triage.batch_drive import drive_pass as drive_pass
from fr.triage.batch_drive_types import Action, LivePr
from fr.triage.batch_version import read_source, reserve
from fr.triage.checkouts import checkout_map
from fr.triage.claim_sync import (
    ClaimEnv,
    ClaimOp,
    SyncResult,
    execute,
)
from fr.triage.claims import Claim, expired, held_line, held_map, held_members, taken_keys
from fr.triage.claims import stale as claim_stale
from fr.triage.drive_errors import (
    DriverRefusal,
    TransientPassFailure,
)
from fr.triage.drive_lock import DRIVE_LOCK, lock_holder
from fr.triage.drive_lock import lock_text as _lock_text
from fr.triage.driver import HOST, Driver, driver_of_holder
from fr.triage.errors import TriageError
from fr.triage.gitseam import Checkout, GitError
from fr.triage.intake import (
    NOT_COLLECTED,
    rejected_members,
    rejection_line,
)
from fr.triage.lease import load_lease as load_lease  # read by triage_drive_loop
from fr.triage.ledger import closeout_read
from fr.triage.model import (
    Batch,
    BatchEvent,
    CancelEvent,
    ClaimsReleasedEvent,
    CloseoutEvent,
    CloseoutHoldEvent,
    CollectedCloseout,
    CursorReader,
    DeferredEvent,
    DispatchEvent,
    Facts,
    Judgements,
    Launch,
    QueueApprovalEvent,
    QueueOpenEvent,
    QueueRecord,
    QueueReleaseEvent,
    QueueRetryEvent,
    ReplacementEvent,
    RequeuedEvent,
    Scope,
    load_judgements,
    load_scope_facts,
    normalize_key,
)
from fr.triage.operation_lock import replacement_scope_lock
from fr.triage.orphan import ORPHANED_HELP, orphan_refusal, retire
from fr.triage.pacing import Pacer
from fr.triage.privacy import VisibilityUnreadable, guard_write
from fr.triage.queue_exec import (
    QueueWriter,
)
from fr.triage.readiness import merge_refusal
from fr.triage.render import plural
from fr.triage.scope_config import load_durable, load_scope_config, scope_id
from fr.triage.timestamps import parse_aware
from fr.triage.wave_driver import WaveDriver
from fr.triage.wave_driver_ports import (
    CloserLike,
    DriverPorts,
    InspectorLike,
    MessengerLike,
    RestarterLike,
    SessionKind,
    SessionSupports,
)
from fr.triage.wave_driver_reach import (
    ForgeReadError,
    LeaseTerms,
    RunnerDispatchError,
    SinglePass,
    _host_of,
)
from fr.triage.wave_driver_reach import _fresh_config as _fresh_config_of
from fr.triage.wave_driver_reads import _orchestrator, _with_runner
from fr.triage.wave_driver_snapshot import _chosen, _replace
from fr.triage.wave_driver_snapshot import _find as _find_batch
from fr.triage.wave_overlap import overlap_lines
from fr.triage.wave_queue import (
    effective_wave,
    entry_key,
    halted_queue,
    is_deferred,
    next_queue_wave,
    queue_landed,
    wave_queue_opened,
)
from fr.triage.wave_report import render_markdown as render_wave_report
from fr.triage.wave_report import wave_report
from fr.verification.labels import GATE_PASS_MARKER

if TYPE_CHECKING:
    from fr_dispatch.protocols import Runner
    from fr_dispatch.work_item import WorkItem


DISPATCH_INSTALL_HINT = (
    "dispatching to a runner requires fr-dispatch — install it "
    "(e.g. `uv tool install --with fr-dispatch fr`) and re-run."
)


def make_client(url: str) -> GhClient:
    """The forge adapter for the repo *url* lives on, on its own instance (§3.J;
    spec 2026-10-06-forge-remainder §4.D). Tests replace this."""
    return client_for_url(url)


def claim_env(target: Path, facts: Facts) -> ClaimEnv:
    """This scope's claim identity, config and forge clients (triage-claims §3.E): the one
    resolver the batch verbs, the driver and the `claim` group share. The scope is the
    one the facts were collected for (every loader checks they match). A broken host id
    or scope config exits 2 naming its file."""
    try:
        me, config = scope_id(facts.scope), load_scope_config(target)
    except TriageError as exc:
        _fail(str(exc))
    return ClaimEnv(
        me=me,
        config=config,
        facts=facts,
        client_for=lambda owner_repo: make_client(
            f"https://{_host_of(facts, owner_repo)}/{owner_repo}"
        ),
    )


def _refuse_held(env: ClaimEnv, keys: Iterable[str], what: str) -> None:
    """Exit 2, nothing written, when another scope holds any of *keys* (R5, R6)."""
    found = held_members(keys, held_map(env.facts, env.me))
    if found:
        now = _now()
        _fail(
            f"{what}: another triage scope holds "
            + "; ".join(held_line(k, h, now) for k, h in found)
        )


def _skip_held(env: ClaimEnv, queue: Sequence[QueueEntry]) -> list[QueueEntry]:
    """R7 for `batch merge` with no ids: print `skipped <batch>: held by <scope>` for each
    batch another scope holds a member of, and return the rest."""
    held = held_map(env.facts, env.me)
    kept: list[QueueEntry] = []
    for e in queue:
        found = held_members(e.batch.ids, held)
        if not found:
            kept.append(e)
            continue
        scopes = ", ".join(dict.fromkeys(h.signer for _, h in found))
        console.print(f"skipped {e.batch.id}: held by {scopes}", markup=False, soft_wrap=True)
    return kept


def _refuse_rejected(
    batch: Batch, facts: Facts, what: str, judgements: Judgements | None = None
) -> None:
    """Exit 2, before anything is written or claimed, when *batch* holds a member intake
    rejects (triage-intake R5, R6): an outside author's issue no operator has admitted, or one
    collect did not read. One rule for `create`, `edit` and `dispatch`. With *judgements*
    (create, edit), an uncollected member that is not judged either is left to the save's own
    "not judged" refusal, which names the real cause."""
    rejected = rejected_members(batch, facts)
    if judgements is not None:
        judged = {normalize_key(k) for k in judgements.issues}
        rejected = [(k, why) for k, why in rejected if why != NOT_COLLECTED or k in judged]
    if rejected:
        _fail(f"{what}: {rejection_line(rejected)}")


def _admit_held(env: ClaimEnv, keys: Iterable[str], what: str) -> list[tuple[str, Claim]]:
    """R5 for `batch create` / `batch edit`: exit 2, nothing written, when another scope
    holds any of *keys* with a FRESH claim. A member whose foreign claim is stale (R8;
    expired included) is admitted (gh#1120, gh#1123): `claim take` needs it in one of this
    scope's batches, and the take stays the operator's explicit step. Admitting writes no
    claim, and R6 still keeps every action off the batch until the take. Returns the
    admitted held members."""
    found = held_members(keys, held_map(env.facts, env.me))
    now = _now()
    fresh = [(k, h) for k, h in found if not claim_stale(h, now)]
    if fresh:
        _fail(
            f"{what}: another triage scope holds "
            + "; ".join(held_line(k, h, now) for k, h in fresh)
        )
    return found


def _say_takes(batch_id: str, held: Iterable[tuple[str, Claim]]) -> None:
    """The take each admitted held member is waiting for (gh#1120, gh#1123)."""
    now = _now()
    for k, h in held:
        state, flag = ("an expired", "") if expired(h, now) else ("a stale", " --stale")
        console.print(
            f"  {k} is held by {state} claim of {h.signer}; take it over with "
            f"`fr triage claim take {k} --batch {batch_id}{flag} --yes`",
            markup=False,
            soft_wrap=True,
        )


def _own_claim_batch(facts: Facts, key: str, me: str) -> str | None:
    issue = next((i for i in facts.issues if i.key == key), None)
    own = next((c for c in issue.claims if c.signer == me), None) if issue else None
    return own.batch if own else None


def _settle_claims(env: ClaimEnv, ops: list[ClaimOp], *, yes: bool) -> SyncResult | None:
    """The claim writes a create/edit made owed (R3, R10). Under --yes, written after the
    judgements change; without it, printed with the command that writes them. A failed
    write exits 1 naming the issue; the judgements change stands."""
    if not ops:
        return None
    for op in ops:
        if op.kind == "claim":
            console.print(f"  claim {op.key} for {op.batch}", markup=False)
        else:
            console.print(f"  {op.kind} {op.label}", markup=False)
    if not yes:
        console.print(
            "claims not written; `fr triage claim sync --yes` writes them (or re-run with --yes)",
            markup=False,
        )
        return None
    try:
        result = execute(env, ops, _now())
    except UnsupportedForgeOperation as exc:
        _fail(str(exc))
    problems = [f"{op.kind} {op.key}: {why}" for op, why in result.failed] + [
        f"{h.key}: held by {h.holder.signer} (batch {h.holder.batch})" for h in result.held
    ]
    if problems:
        _fail(
            "the judgements change stands, but these claim writes did not complete; "
            "`fr triage claim sync --yes` finishes them: " + "; ".join(problems),
            code=1,
        )
    return result


def _claim_ops(batch: Batch, keys: Iterable[str], facts: Facts, me: str) -> list[ClaimOp]:
    """Claim ops for *keys* of *batch*, skipping members facts show already claimed for it."""
    return [
        ClaimOp("claim", k, batch.id) for k in keys if _own_claim_batch(facts, k, me) != batch.id
    ]


def _withdraw_unowed(env: ClaimEnv, batch: Batch, posted: list[str]) -> None:
    """A wave-less batch owes no claim until it is dispatched (R3): when its dispatch did
    not happen, withdraw the markers this call posted. Best effort: a failure here leaves
    them to `claim sync`, which releases own claims no batch owes."""
    if batch.wave is not None or not posted:
        return
    try:
        execute(env, [ClaimOp("release", k, batch.id) for k in posted], _now())
    except UnsupportedForgeOperation:
        pass


def _claim_for_dispatch(env: ClaimEnv, batch: Batch) -> list[str]:
    """Claim every member for *batch* before its launch (R3, R4); the keys whose marker
    this call posted. A member held elsewhere refuses the batch (exit 2) and a failed
    write exits 1, both with nothing launched.

    Every member goes through the forge, including those facts show already claimed for
    *batch* (p1-r4): facts are as old as the last collect, and a claim taken over since
    must stop the launch. `claim` re-reads, reports Held, or rewrites the own marker in
    place (a fresh heartbeat)."""
    ops = [ClaimOp("claim", k, batch.id) for k in batch.ids]
    if not ops:
        return []
    try:
        result = execute(env, ops, _now())
    except UnsupportedForgeOperation as exc:
        _fail(str(exc))
    posted = [op.key for op, done in result.done if done.action == "posted"]
    if result.held or result.failed:
        _withdraw_unowed(env, batch, posted)
    if result.held:
        now = _now()
        _fail(
            f"batch {batch.id!r} cannot be dispatched: another triage scope holds "
            + "; ".join(held_line(h.key, h.holder, now) for h in result.held)
            + ". Nothing was launched."
        )
    if result.failed:
        _fail(
            f"batch {batch.id!r}: these claims were not written, so nothing was launched; "
            "re-run to complete: " + "; ".join(f"{op.key}: {why}" for op, why in result.failed),
            code=1,
        )
    return posted


def make_checkout(path: Path | None) -> Checkout:
    """The local clone the batch verbs work in (§3.I). Tests replace this."""
    return Checkout.at(path)


def pr_branches(facts: Facts, repo: str) -> dict[int, str]:
    """Each of *repo*'s PRs in *facts*, by number, with its head branch: the batch PRs, the
    unlinked ones and every PR an issue links (where collect files a batch's own PR)."""
    linked = (p for i in facts.issues for p in i.prs)
    return {p.number: p.head_ref for p in (*facts.batch_prs, *facts.prs, *linked) if p.repo == repo}


def patch_id_reader(checkout: Checkout, branches: Mapping[int, str]) -> PatchIdOf:
    """The `patch_id_of` the approval gate reads (spec 2026-11-19-wave-merge-queue R12,
    §E): PR *pr*'s patch-id at *head* against `origin/<default>` in *checkout*, as last
    fetched, fetching the PR's branch (*branches*) once when the clone lacks *head*. None
    when git cannot say (no such commit, no default branch), which holds the approval this
    pass. Its `clean_since` attribute is the succession check (l-security-r1).
    *fresh* fetches the default branch first, once per reader, and reads again
    (p1-r3: a PR that merged a newer default branch reads a merge base the stale copy does
    not know). Memoised per reader: build one per pass."""
    seen: dict[tuple[int, str], str | None] = {}
    refreshed: list[bool] = []

    def of(pr: int, head: str, *, fresh: bool = False) -> str | None:
        if fresh and not refreshed:
            refreshed.append(True)
            seen.clear()  # every id read so far was against the stale copy
            try:
                checkout.refresh_remote_branch(checkout.default_branch())
            except GitError:
                return None  # cannot refetch: the verdict holds the approval, never voids
        if (pr, head) not in seen:
            seen[pr, head] = _read_patch_id(checkout, branches.get(pr, ""), head)
        return seen[pr, head]

    def clean_since(pr: int, approved: str, head: str) -> bool | None:
        """Whether *head* follows *approved* by diff-neutral moves only
        (`Checkout.clean_succession`); None when git cannot say."""
        try:
            if not checkout.reach_commit(head, branches.get(pr, "")):
                return None
            return checkout.clean_succession(approved, head)
        except GitError:
            return None

    of.clean_since = clean_since  # type: ignore[attr-defined]
    return of


def _read_patch_id(checkout: Checkout, branch: str, head: str) -> str | None:
    try:
        if not branch or not checkout.reach_commit(head, branch):
            return None
        return checkout.patch_id(head, f"origin/{checkout.default_branch()}")
    except GitError:
        return None


def load_runner(name: str) -> Runner:
    """Build runner *name* through the soft point in `triage_kanban_cmd` (§3.C step 1),
    with this module's install hint. Tests replace this."""
    return kanban_load_runner(name, DISPATCH_INSTALL_HINT)


def event_writer(target: Path, facts: Facts, *, read_errors: bool = False) -> EventWriter:
    """Append one event to a batch through the one judgements writer (`_write`),
    re-reading the file each time, so a write never races an earlier one of the same
    command (merge-train-safety §A, §B). An event older than the batch's last is
    stamped at that time: a skewed clock never breaks the time-order rule. The driver
    passes *read_errors*, so an unreadable visibility skips its pass (gh#1145)."""

    def write(batch_id: str, event: BatchEvent) -> None:
        judgements = load_judgements(target / "judgements.yaml")
        batch = _find(judgements.batches, batch_id)
        if batch.events and event.at < batch.events[-1].at:
            event = event.model_copy(update={"at": batch.events[-1].at})
        new = batch.model_copy(update={"events": [*batch.events, event]})
        _write(
            target, _replace(judgements.batches, new), facts, read=judgements.batches,
            read_errors=read_errors,
        )  # fmt: skip

    return write


def queue_writer(target: Path, repo: str, scope: str) -> QueueWriter:
    """Append one queue event to *repo*'s current queue record of *scope* through the one
    judgements writer (`save_queues`), re-reading the file each time (spec
    2026-11-19-wave-merge-queue R24). A `queue_open` starts a new record for its wave at
    *base*. An event older than the record's last is stamped at that time."""

    def write(event: Any, *, wave: int | None = None, base: str = "") -> None:
        judgements = load_judgements(target / "judgements.yaml")
        queues = list(judgements.queues)
        mine = [i for i, q in enumerate(queues) if q.repo == repo and q.scope == scope]
        # a non-batch entry's approval (R32), or a DevOps release (R26), may come before any
        # queue ever opened: it then starts a record of its own, which no `queue_open` follows
        if isinstance(event, QueueOpenEvent) or (
            not mine and isinstance(event, QueueApprovalEvent | QueueReleaseEvent) and base
        ):
            queues.append(QueueRecord(repo=repo, wave=wave, scope=scope, base=base,
                                      events=[event]))  # fmt: skip
        else:
            if not mine:
                raise TriageError(f"no queue record of {repo} in scope {scope} to append to")
            q = queues[mine[-1]]
            if q.events and event.at < q.events[-1].at:
                event = event.model_copy(update={"at": q.events[-1].at})
            queues[mine[-1]] = q.model_copy(update={"events": [*q.events, event]})
        try:
            save_queues(target / "judgements.yaml", queues, read=judgements.queues)
        except TriageError as exc:  # a lost race with another writer: the pass is skipped
            raise ForgeReadError(str(exc), code=2) from exc

    return write


def _now_after(batch: Batch) -> datetime:
    """Now, or the batch's last event time if the clock is behind it: a skewed
    clock never breaks the time-order load rule."""
    now = datetime.now(UTC)
    return max(now, batch.events[-1].at) if batch.events else now


def _find(batches: list[Batch], batch_id: str) -> Batch:
    """The driver's `_find` (`fr.triage.wave_driver_snapshot`), refusing through this module."""
    return _find_batch(command_ports(), batches, batch_id)


def _with_event(judgements: Judgements, batch: Batch, event: DispatchEvent) -> list[Batch]:
    """The batches *judgements* will hold once *event* is appended to *batch*: what
    `dispatch`, `dispatch --repair` (recording a missing event) and `adopt` write."""
    return _replace(judgements.batches, batch.model_copy(update={"events": [*batch.events, event]}))


IssueOpt = Annotated[
    list[str] | None, typer.Option("--issue", help="A member key, <repo-name>#<n>; repeat.")
]
TitleOpt = Annotated[str | None, typer.Option("--title", help="One-line batch title.")]
RationaleOpt = Annotated[str | None, typer.Option("--rationale", help="Why these belong together.")]
OrderOpt = Annotated[
    int | None,
    typer.Option(
        "--order",
        help="Merge order among entries ready together (lower first); readiness comes first.",
    ),
]
WaveOpt = Annotated[
    int | None, typer.Option("--wave", help="Wave number; the driver dispatches lower waves first.")
]
AfterOpt = Annotated[
    list[str] | None,
    typer.Option(
        "--after", help="A batch id that must be merged first; repeat (on edit: replaces the set)."
    ),
]
BumpOpt = Annotated[str | None, typer.Option("--bump", help="patch | minor | major.")]
SkillOpt = Annotated[
    str | None,
    typer.Option("--skill", help="goal | debug; goal dispatches /fr-goal, debug /fr-debugging."),
]
RunnerOpt = Annotated[str | None, typer.Option("--runner", help="Runner to launch with.")]
HarnessOpt = Annotated[str | None, typer.Option("--harness", help="Harness to launch.")]
ModelOpt = Annotated[
    str | None,
    typer.Option(
        "--model",
        help="Session model (the run's orchestrator); subagents use their `fr models` tiers.",
    ),
]


ClaimYesOpt = Annotated[
    bool,
    typer.Option(
        "--yes",
        help="Also write the claims this change makes owed (the judgements write happens "
        "either way).",
    ),
]


LIVE_WAVE_EDIT = frozenset({"proposed", "dispatched", "pr-open"})
"""The stages where `--wave` and `--after` may still change: the driver reads them live."""


def _launch(runner: str | None, harness: str | None, model: str | None) -> dict[str, str]:
    """Only the launch values given explicitly (§3.B): dispatch resolves the rest."""
    given = {"runner": runner, "harness": harness, "model": model}
    return {k: v for k, v in given.items() if v is not None}


def _save(
    target: Path, batches: list[Batch], facts: Facts, *, read: list[Batch], dry_run: bool = False
) -> None:
    """Hold the open-batch rule, then write through the loader's model; raise
    `TriageError` on a refusal. *dry_run* checks everything and writes nothing.

    *read* is the batches the verb loaded: the write is refused if the file's
    batches changed since (review r2p-f7).
    """
    check_open_membership(batches, facts)
    check_dependencies(batches)
    guard_write(
        added_keys(batches, read),
        scope=facts_scope(facts),
        facts=facts,
        state_repo=load_durable(target).state_repo,
        client_for=lambda r: make_client(f"https://{_host_of(facts, r)}/{r}"),
    )
    save_batches(target / "judgements.yaml", batches, read=read, dry_run=dry_run)


def added_keys(batches: Sequence[Batch], read: Sequence[Batch]) -> list[str]:
    """The keys a write adds to a batch or a wave (cloud-triage R8): every member of a new
    batch, each new member of an existing one, and every member of a batch whose wave was
    set or moved."""
    before = {b.id: b for b in read}
    added: list[str] = []
    for batch in batches:
        old = before.get(batch.id)
        if old is None:
            added += batch.ids
            continue
        added += [k for k in batch.ids if k not in old.ids]
        if batch.wave is not None and batch.wave != old.wave:
            added += [k for k in batch.ids if k in old.ids]
    return list(dict.fromkeys(added))


def facts_scope(facts: Facts) -> Scope:
    """The scope *facts* were collected for (every loader checked it matches)."""
    if facts.kind == "repo":
        return Scope(kind="repo", target=facts.repos[0])
    if facts.kind == "group":
        return Scope.group(facts.repos)
    return Scope(kind="org", target=facts.scope)


def _write(
    target: Path,
    batches: list[Batch],
    facts: Facts,
    *,
    read: list[Batch],
    dry_run: bool = False,
    read_errors: bool = False,
) -> None:
    """`_save`, with a refusal as exit 2. With *read_errors* (the driver's writes), an
    unreadable visibility is a `ForgeReadError`, so a looping drive skips the pass and
    retries as it does for the lease and the save (gh#1145); a leak still exits 2."""
    try:
        _save(target, batches, facts, read=read, dry_run=dry_run)
    except VisibilityUnreadable as exc:
        if read_errors:
            raise ForgeReadError(str(exc), code=2) from exc
        _fail(str(exc))
    except TriageError as exc:
        _fail(str(exc))


def _wave_columns(batch: Batch, batches: list[Batch], facts: Facts | None) -> str:
    """The `batch list` wave, dependency and close-out columns (wave-driver §A)."""
    deps = ",".join(
        f"{d}({dependency_state(d, batches, facts)})" if facts is not None else d
        for d in batch.after
    )
    closeout = closeout_state(batch)
    wave = "-" if batch.wave is None else str(batch.wave)
    after = f"  after {deps}" if deps else ""
    return f"  wave {wave}{after}  close-out {closeout}{left_scope_note(batch, facts)}"


def _warn_mixed_themes(batch: Batch, judgements: Judgements) -> None:
    """Print the §C d3 warning after a create/edit write; never a refusal."""
    if themes := mixed_themes(batch, judgements):
        console.print(
            f"warning: debug batch {batch.id} mixes themes ({', '.join(themes)}): a debug "
            "batch should be one root cause",
            markup=False,
        )


@batch_app.command("list")
def batch_list_command(
    repo: RepoOpt = None,
    org: OrgOpt = None,
    dir_override: DirOpt = None,
    workspace: WorkspaceOpt = None,
) -> None:
    """Print one line per batch in judgements.yaml, or "no batches"."""
    scope = _scope(repo, org)
    path = resolve_state_dir(scope, dir_override, workspace) / "judgements.yaml"
    try:
        batches = load_judgements(path).batches if path.exists() else []
    except TriageError as exc:
        _fail(str(exc))
    if not batches:
        console.print("no batches")
        return
    facts_path = path.with_name("facts.json")
    try:
        facts = load_scope_facts(facts_path, scope) if facts_path.exists() else None
    except TriageError as exc:
        _fail(str(exc))
    for b in batches:
        console.print(
            f"{b.id}  {plural(len(b.ids), 'issue')}  {b.title}{_wave_columns(b, batches, facts)}",
            markup=False,
            soft_wrap=True,
        )


def _print_overlaps(lines: Sequence[str]) -> None:
    for line in lines:
        console.print(line, markup=False, soft_wrap=True)


@batch_app.command("create")
def batch_create_command(
    batch_id: Annotated[str, typer.Argument(help="Batch id, a slug: \\[a-z]\\[a-z0-9-]{0,39}.")],
    title: TitleOpt = None,
    issue: IssueOpt = None,
    rationale: RationaleOpt = None,
    order: OrderOpt = None,
    wave: WaveOpt = None,
    after: AfterOpt = None,
    bump: BumpOpt = None,
    skill: SkillOpt = None,
    runner: RunnerOpt = None,
    harness: HarnessOpt = None,
    model: ModelOpt = None,
    yes: ClaimYesOpt = False,
    repo: RepoOpt = None,
    org: OrgOpt = None,
    dir_override: DirOpt = None,
    workspace: WorkspaceOpt = None,
) -> None:
    """Add a proposed batch of judged issues. With --wave, its claims are owed (R3)."""
    target, facts, judgements = _load_state(_scope(repo, org), dir_override, workspace)
    if not title or not issue:
        _fail("create needs --title and at least one --issue")
    doc: dict[str, object] = {"id": batch_id, "title": title, "ids": list(issue)}
    doc |= {"rationale": rationale} if rationale is not None else {}
    doc |= {"order": order} if order is not None else {}
    doc |= {"wave": wave} if wave is not None else {}
    doc |= {"after": list(after)} if after else {}
    doc |= {"bump": bump} if bump is not None else {}
    doc |= {"skill": skill} if skill is not None else {}
    doc |= {"launch": _launch(runner, harness, model)}
    try:
        new = Batch.model_validate(doc)
    except ValidationError as exc:
        _fail(f"invalid batch: {exc}")
    if any(b.id == new.id for b in judgements.batches):
        _fail(f"batch {new.id!r} already exists; use `fr triage batch edit`")
    _refuse_rejected(new, facts, f"batch {new.id!r} cannot be created", judgements)
    env = claim_env(target, facts)
    admitted = _admit_held(env, new.ids, f"batch {new.id!r} cannot be created")
    _write(target, [*judgements.batches, new], facts, read=judgements.batches)
    console.print(f"created batch {new.id} ({plural(len(new.ids), 'issue')})", markup=False)
    _say_takes(new.id, admitted)
    _warn_mixed_themes(new, judgements)
    _print_overlaps(overlap_lines([*judgements.batches, new], judgements, facts, only=new.id))
    if new.wave is not None:  # a wave makes claims owed from now (R3)
        free = [k for k in new.ids if k not in dict(admitted)]
        _settle_claims(env, _claim_ops(new, free, facts, env.me), yes=yes)


@batch_app.command("edit")
def batch_edit_command(
    batch_id: Annotated[str, typer.Argument(help="The batch to change.")],
    title: TitleOpt = None,
    add_issue: Annotated[
        list[str] | None, typer.Option("--add-issue", help="Add a member; repeat.")
    ] = None,
    remove_issue: Annotated[
        list[str] | None, typer.Option("--remove-issue", help="Remove a member; repeat.")
    ] = None,
    rationale: RationaleOpt = None,
    order: OrderOpt = None,
    wave: WaveOpt = None,
    after: AfterOpt = None,
    no_wave: Annotated[bool, typer.Option("--no-wave", help="Clear the wave.")] = False,
    no_after: Annotated[
        bool, typer.Option("--no-after", help="Clear every dependency (`after`).")
    ] = False,
    bump: BumpOpt = None,
    skill: SkillOpt = None,
    runner: RunnerOpt = None,
    harness: HarnessOpt = None,
    model: ModelOpt = None,
    yes: ClaimYesOpt = False,
    repo: RepoOpt = None,
    org: OrgOpt = None,
    dir_override: DirOpt = None,
    workspace: WorkspaceOpt = None,
) -> None:
    """Change a proposed batch; past `proposed`, only --order (and, until it merges,
    --wave and --after) may change. Claims follow the change (R3, R5, R10)."""
    if no_wave and wave is not None:
        _fail("--no-wave and --wave contradict each other")
    if no_after and after is not None:
        _fail("--no-after and --after contradict each other")
    target, facts, judgements = _load_state(_scope(repo, org), dir_override, workspace)
    batch = _find(judgements.batches, batch_id)
    changes: dict[str, object] = {}
    for name, value in (
        ("title", title),
        ("rationale", rationale),
        ("bump", bump),
        ("skill", skill),
    ):
        if value is not None:
            changes[name] = value
    if launch := _launch(runner, harness, model):
        changes["launch"] = batch.launch.model_dump(exclude_defaults=True) | launch
    if add_issue or remove_issue:
        drop = {k.lower() for k in remove_issue or []}
        ids = [k for k in batch.ids if k not in drop]
        ids += list(add_issue or [])  # a key already present is refused by the model
        changes["ids"] = ids
    set_wave = wave is not None or no_wave
    set_after = after is not None or no_after
    if not changes and order is None and not set_wave and not set_after:
        _fail("nothing to change: give at least one option")
    stage = derive_batch_stage(batch, facts)
    if changes and stage != "proposed":
        _fail(
            f"batch {batch.id!r} is {stage}; past proposed only --order, --wave and --after "
            "may change"
        )
    if (set_wave or set_after) and stage not in LIVE_WAVE_EDIT:
        _fail(f"batch {batch.id!r} is {stage}; --wave and --after change only until it merges")
    if order is not None:
        changes["order"] = order
    if set_wave:
        changes["wave"] = wave  # None under --no-wave
    if set_after:
        changes["after"] = list(after or [])
    try:
        doc = batch.model_dump(by_alias=True, exclude_defaults=True) | changes
        new = Batch.model_validate(doc)
    except ValidationError as exc:
        _fail(f"invalid batch: {exc}")
    _refuse_rejected(new, facts, f"batch {new.id!r} cannot be edited", judgements)
    env = claim_env(target, facts)
    added = [k for k in new.ids if k not in batch.ids]
    checked = new.ids if wave is not None else added
    admitted = dict(_admit_held(env, checked, f"batch {new.id!r} cannot take these members"))
    _write(target, _replace(judgements.batches, new), facts, read=judgements.batches)
    console.print(f"edited batch {new.id}", markup=False)
    _say_takes(new.id, [(k, h) for k, h in admitted.items() if k in added])
    _warn_mixed_themes(new, judgements)
    _print_overlaps(
        overlap_lines(_replace(judgements.batches, new), judgements, facts, only=new.id)
    )
    owed_before = batch.wave is not None or stage != "proposed"
    owed_after = new.wave is not None or stage != "proposed"
    dropped = [k for k in batch.ids if k not in new.ids]
    ops = [ClaimOp("release", k, batch.id) for k in dropped] if owed_before else []
    if owed_before and not owed_after:  # --no-wave on a proposed batch
        kept = set(taken_keys(new))  # a member the operator took stays owed (gh#1120)
        ops += [ClaimOp("release", k, batch.id) for k in new.ids if k not in kept]
    elif owed_after:
        ops += _claim_ops(new, [k for k in new.ids if k not in admitted], facts, env.me)
    if set_wave or add_issue or remove_issue:
        _settle_claims(env, ops, yes=yes)


@batch_app.command("cancel")
def batch_cancel_command(
    batch_id: Annotated[str, typer.Argument(help="The batch to withdraw.")],
    reason: Annotated[str, typer.Option("--reason", help="Why; posted on each member.")] = "",
    yes: Annotated[bool, typer.Option("--yes", help="Act; without it, print the plan.")] = False,
    orphaned: Annotated[bool, typer.Option("--orphaned", help=ORPHANED_HELP)] = False,
    checkout_path: CheckoutOpt = None,
    repo: RepoOpt = None,
    org: OrgOpt = None,
    dir_override: DirOpt = None,
    workspace: WorkspaceOpt = None,
) -> None:
    """Withdraw a batch: unlabel and comment on each member, append a cancel event."""
    target, facts, judgements = _load_state(_scope(repo, org), dir_override, workspace)
    batch = _find(judgements.batches, batch_id)
    stage = derive_batch_stage(batch, facts)
    if (why := orphan_refusal(batch, facts, orphaned=orphaned)) is not None:
        _fail(why)
    if orphaned:  # 2026-11-27-closeout-state R8: only the cancel event, nothing on the forge
        say = partial(console.print, markup=False)
        retire(
            batch,
            yes=yes,
            reason=reason,
            at=_now_after(batch),
            say=say,
            save=lambda b: _write(
                target, _replace(judgements.batches, b), facts, read=judgements.batches
            ),
        )
        return
    # An obsolete batch (never dispatched, every member closed) is cancelled to retire it:
    # it withdraws nothing, so only the cancel event is appended (2026-11-22-triage-hardening R9).
    if stage in CLOSED_OUT and stage != "obsolete":
        _fail(f"batch {batch.id!r} is {stage}; there is nothing to cancel")
    owner_repo = batch_repo(batch, facts)
    if owner_repo is None:
        _fail(f"batch {batch.id!r}: its repo {batch.repo_name!r} is not in this scope's facts")
    item = batch_item_id(owner_repo, batch.id)
    env = claim_env(target, facts)
    # R6: a member another scope holds keeps its fr:in-progress label and comments;
    # they are its holder's. This scope's own claims are released (R10).
    held = {k for k, _ in held_members(batch.ids, held_map(facts, env.me))}
    owes = batch.wave is not None or any(e.kind == "dispatch" for e in batch.events)
    claimed = any(_own_claim_batch(facts, k, env.me) for k in batch.ids)
    releases = owes or claimed
    # R21: only a dispatch labels and comments on members; a batch that never dispatched
    # withdraws nothing, so it takes no tracking gate and needs no clone
    dispatched = any(e.kind == "dispatch" for e in batch.events)
    withdraws = [k for k in batch.ids if k not in held] if dispatched else []
    # a proposed batch reached the forge only when its claims were written; a wave owes
    # claims from the moment it is set, so ones written since the last collect may
    # exist whatever facts say (p1-r8)
    touches_forge = stage not in {"proposed", "obsolete"} or claimed or batch.wave is not None
    if dispatched:
        # gh#803: withdrawing writes labels and comments to the tracker, so it
        # is gated as dispatch is; a never-dispatched batch withdraws nothing.
        _tracking_gate(checkout_path, owner_repo, yes=yes)
    console.print(f"cancel batch {batch.id} ({stage})", markup=False)
    for key in withdraws:
        console.print(
            f"  {key}: remove {FR_IN_PROGRESS.name}, post the withdrawal comment",
            markup=False,
        )
    for key in sorted(held) if dispatched else ():  # undispatched: no label or comment
        console.print(
            f"  {key}: held by another triage scope; its label and comments are left to it",
            markup=False,
        )
    if releases and touches_forge:
        for key in batch.ids:
            console.print(f"  {key}: release this scope's claim", markup=False)
    console.print("  append a cancel event to judgements.yaml", markup=False)
    if not yes:
        console.print("nothing written; re-run with --yes to act", markup=False)
        return
    if touches_forge:
        client = make_client(f"https://{_host_of(facts, owner_repo)}/{owner_repo}")
        failed: list[str] = []
        # Read every member's comments BEFORE any write (review r2p-f8): the read
        # is the one operation a backend may not support, so an unsupported
        # backend is refused (exit 2) with no member half-withdrawn.
        posted: dict[str, bool] = {}
        for key in withdraws:
            number = int(key.rpartition("#")[2])
            try:
                posted[key] = withdrawn_already(
                    client.list_issue_comments(owner_repo, number), item
                )
            except UnsupportedForgeOperation as exc:
                _fail(str(exc))
            except FORGE_ERRORS as exc:  # a forge failure: report the member, keep going
                failed.append(f"{key}: {exc}")
        for key in withdraws:
            if key not in posted:
                continue  # its read failed: nothing written for it, reported above
            number = int(key.rpartition("#")[2])
            try:
                client.edit_issue_labels(
                    owner_repo, number, add=frozenset(), remove=frozenset({FR_IN_PROGRESS.name})
                )
                if not posted[key]:
                    client.comment_issue(owner_repo, number, withdrawal_body(batch, item, reason))
            except UnsupportedForgeOperation as exc:
                _fail(str(exc))
            except FORGE_ERRORS as exc:  # a forge failure: report the member, keep going
                failed.append(f"{key}: {exc}")
        released: list[str] = []
        if releases and not failed:
            try:
                result = execute(
                    env,
                    [ClaimOp("release", k, batch.id, unlabel=dispatched) for k in batch.ids],
                    _now(),
                )
            except UnsupportedForgeOperation as exc:
                _fail(str(exc))
            failed += [f"{op.key}: {why}" for op, why in result.failed]
            # only real releases: a member with no claim of this scope's is left to the
            # next `claim sync`, which records it, so a claim-free cancel reads as before
            released = [op.key for op, done in result.done if done.action == "released"]
        if failed:
            _fail(
                "these members were not fully withdrawn, so no cancel event was written; "
                "re-run to complete: " + "; ".join(failed),
                code=1,
            )
    else:
        released = []
    event = CancelEvent(kind="cancel", at=_now_after(batch), reason=reason)
    events: list[Any] = [*batch.events, event]
    if released:
        events.append(ClaimsReleasedEvent(kind="claims_released", at=event.at, keys=released))
    cancelled = batch.model_copy(update={"events": events})
    _write(target, _replace(judgements.batches, cancelled), facts, read=judgements.batches)
    console.print(f"cancelled batch {batch.id}", markup=False)


def _leavable(batch: Batch, facts: Facts, verb: str) -> str:
    """The stage of *batch*, refused (exit 2) once it is closed out: a landed, cancelled or
    abandoned batch is in no queue to leave or join (R29)."""
    stage = derive_batch_stage(batch, facts)
    if stage in CLOSED_OUT:
        _fail(f"batch {batch.id!r} is {stage}; there is nothing to {verb}")
    return stage


def _wave_name(wave: int | None) -> str:
    return "the between-waves queue" if wave is None else f"wave {wave}'s queue"


@batch_app.command("defer")
def batch_defer_command(
    batch_id: Annotated[str, typer.Argument(help="The batch to take out of its wave.")],
    repo: RepoOpt = None,
    org: OrgOpt = None,
    dir_override: DirOpt = None,
    workspace: WorkspaceOpt = None,
) -> None:
    """Take a batch out of its wave's queue and drain; its PR stays open (R29).

    Writes a `deferred` event naming the wave. The wave then drains without it and its
    close-out leaves it out; the batch's own close-out is owed after it lands. Join a later
    queue again with `requeue`. The driver proposes this; it never does it by itself."""
    target, facts, judgements = _load_state(_scope(repo, org), dir_override, workspace)
    batch = _find(judgements.batches, batch_id)
    stage = _leavable(batch, facts, "defer")
    if is_deferred(batch):
        _fail(f"batch {batch.id!r} is already deferred; `requeue` asks for a later queue")
    wave = effective_wave(batch)
    event = DeferredEvent(kind="deferred", at=_now_after(batch), wave=wave)
    new = batch.model_copy(update={"events": [*batch.events, event]})
    _write(target, _replace(judgements.batches, new), facts, read=judgements.batches)
    where = "no wave" if wave is None else f"wave {wave}"
    console.print(
        f"deferred batch {batch.id} ({stage}) out of {where}: it no longer holds the wave's "
        "queue or drain, and its PR stays open",
        markup=False,
    )


@batch_app.command("requeue")
def batch_requeue_command(
    batch_id: Annotated[str, typer.Argument(help="The batch to put in a later queue.")],
    wave: Annotated[
        int | None,
        typer.Option(
            "--wave",
            help="Wave N's queue (above the batch's, never opened); default: the next to open.",
        ),
    ] = None,
    repo: RepoOpt = None,
    org: OrgOpt = None,
    dir_override: DirOpt = None,
    workspace: WorkspaceOpt = None,
) -> None:
    """Put a batch in a later queue: wave N's, or the next one to open.

    N must be above the batch's wave, and its queue must never have opened. Without --wave
    the batch goes to the lowest wave whose queue has not opened yet, else to the
    between-waves queue (R2, R29). Writes a `requeued` event."""
    target, facts, judgements = _load_state(_scope(repo, org), dir_override, workspace)
    batch = _find(judgements.batches, batch_id)
    stage = _leavable(batch, facts, "requeue")
    owner_repo = batch_repo(batch, facts)
    plain = wave is None
    here = effective_wave(batch)
    if owner_repo is not None and plain:
        waves = [
            w
            for b in judgements.batches
            if batch_repo(b, facts) == owner_repo and (w := effective_wave(b)) is not None
        ]
        wave = next_queue_wave(judgements.queues, owner_repo, waves)
    elif wave is not None:
        if here is not None and wave <= here:
            _fail(
                f"wave {wave} is not above its wave {here}; a batch is requeued only into a "
                "later wave's queue"
            )
        if owner_repo is not None and wave_queue_opened(judgements.queues, owner_repo, wave):
            _fail(
                f"{owner_repo}'s queue for wave {wave} has opened; a batch joins a wave's queue "
                "only before it opens (`requeue` without --wave joins the next one to open)"
            )
    if effective_wave(batch) == wave and not is_deferred(batch):
        _fail(f"batch {batch.id!r} is already in {_wave_name(wave)}")
    event = RequeuedEvent(kind="requeued", at=_now_after(batch), wave=wave)
    new = batch.model_copy(update={"events": [*batch.events, event]})
    _write(target, _replace(judgements.batches, new), facts, read=judgements.batches)
    console.print(
        f"requeued batch {batch.id} ({stage}) into {_wave_name(wave)}"
        + (" (the next queue to open)" if plain else "")
        + (" (it was deferred)" if is_deferred(batch) else ""),
        markup=False,
    )


@batch_app.command("queue-retry")
def batch_queue_retry_command(
    queue_repo: Annotated[
        str | None,
        typer.Argument(help="OWNER/REPO whose halted merge queue to retry (default: every one)."),
    ] = None,
    yes: Annotated[bool, typer.Option("--yes", help="Act; without it, print the plan.")] = False,
    repo: RepoOpt = None,
    org: OrgOpt = None,
    dir_override: DirOpt = None,
    workspace: WorkspaceOpt = None,
) -> None:
    """Let a halted merge queue try again.

    Writes a `queue_retry` event (R28), so the next pass rebuilds every combination and lands
    again. A refusal that persists halts the queue anew."""
    scope = _scope(repo, org)
    target, _, judgements = _load_state(scope, dir_override, workspace)
    sid = scope_id(scope)
    latest: dict[str, QueueRecord] = {}
    for record in judgements.queues:
        if record.scope == sid and (queue_repo is None or record.repo == queue_repo):
            latest[record.repo] = record
    halted = {r: halt for r, q in sorted(latest.items()) if (halt := halted_queue(q)) is not None}
    if not halted:
        _fail(
            f"no halted merge queue in scope {sid}"
            + (f" for {queue_repo}" if queue_repo else "")
            + "; nothing to retry",
            code=1,
        )
    for name, halt in halted.items():
        console.print(
            f"retry {name}'s merge queue ({halt.state}: {halt.detail}): append a queue_retry "
            "event; the next pass rebuilds and lands again",
            markup=False,
        )
    if not yes:
        console.print("nothing written; re-run with --yes to act", markup=False)
        return
    for name in halted:
        queue_writer(target, name, sid)(
            QueueRetryEvent(kind="queue_retry", at=_now(), detail="operator")
        )
    console.print(f"retried {len(halted)} halted queue(s)", markup=False)


@batch_app.command("suggest")
def batch_suggest_command(
    repo: RepoOpt = None,
    org: OrgOpt = None,
    dir_override: DirOpt = None,
    workspace: WorkspaceOpt = None,
) -> None:
    """Print candidate groupings and the overlaps within one wave. Writes nothing."""
    _, facts, judgements = _load_state(_scope(repo, org), dir_override, workspace)
    found = suggest(judgements, facts)
    overlaps = overlap_lines(judgements.batches, judgements, facts)
    if not found and not overlaps:
        console.print("no suggestions")
        return
    for s in found:
        console.print(f"{s.signal} {s.label}: {', '.join(s.keys)}", markup=False, soft_wrap=True)
    _print_overlaps(overlaps)


# ---------------------------------------------------------------- dispatch

CheckoutOpt = Annotated[
    Path | None,
    typer.Option(
        "--checkout",
        help="A local clone of the batch's repo; default: this directory's git toplevel.",
    ),
]


def _checkout_refusal(checkout_path: Path | None, owner_repo: str) -> str | None:
    """Why `--yes` would refuse this clone (it must open and be the batch's repo), else None."""
    try:
        checkout = make_checkout(checkout_path)
        origin = checkout.origin_repo()
    except TriageError as exc:
        return str(exc)
    if origin is None or origin.lower() != owner_repo.lower():
        return (
            f"--checkout {checkout.path}: its origin is {origin or 'not a forge repo'}, "
            f"not the batch's repo {owner_repo}"
        )
    return None


def _open_checkout(path: Path | None, owner_repo: str) -> Checkout:
    """The clone (§3.I), refused unless its origin is the batch's repo."""
    reason = _checkout_refusal(path, owner_repo)
    if reason is not None:
        _fail(reason)
    return make_checkout(path)


def _tracking_gate(checkout_path: Path | None, owner_repo: str, *, yes: bool) -> None:
    """R6: dispatch marks issues taken and cancel withdraws them (gh#803), so a
    repo with `tracking: {type: none}` refuses `--yes` (exit 2) before the first
    forge call; a dry run only warns. `merge` is not gated: it writes no issue.
    Strict: a malformed tracking block refuses too. With `--yes` the clone must
    open AND be the batch's repo (`_open_checkout`), on `--repair` as well, so
    the declaration read is the target repo's and never another clone's. A dry
    run warns when `--yes` would be refused for the clone (R11)."""
    if yes:
        checkout = _open_checkout(checkout_path, owner_repo)
    else:
        reason = _checkout_refusal(checkout_path, owner_repo)
        if reason is not None:
            console.print(
                f"warning: --yes would be refused — {reason}; pass --checkout "
                f"<path to a clone of {owner_repo}>",
                markup=False,
                soft_wrap=True,
            )
            return
        checkout = make_checkout(checkout_path)
    from fr.settings import require_forge

    try:
        # A dispatch marks its issues taken with a label and a marker comment.
        require_forge(checkout.path, "labels")
        require_forge(checkout.path, "comments")
    except ServicesError as exc:
        if yes:
            _fail(str(exc))
        console.print(f"warning: --yes would be refused — {exc}", markup=False, soft_wrap=True)


def _reservation(
    checkout: Checkout,
    facts: Facts,
    judgements: Judgements,
    batch: Batch,
    owner_repo: str,
    *,
    read_errors: bool = False,
) -> str | None:
    """Fetch, hold the config-freshness rule, and reserve a version (§3.D, §3.I).

    *read_errors*: the driver's boundary (gh#1025). A failed fetch, or main's config
    moving under the pass, raises `ForgeReadError` as the merge path's does, so the
    loop skips the pass; `batch dispatch` keeps its exit code."""
    config = facts.config_for(owner_repo)
    try:
        default = _fresh_config(checkout, facts, owner_repo)
    except TriageError as exc:
        if read_errors:
            raise ForgeReadError(str(exc), code=2) from exc
        _fail(str(exc))
    try:
        if config.version is None:
            return None
        text = checkout.show(default, config.version.source.file)
        if text is None:
            _fail(f"{config.version.source.file} does not exist on {default}")
        source = read_source(text, config.version.source)
        live = live_reservations(judgements.batches, facts, owner_repo, skip=batch.id)
        return reserve(source, live, batch.bump)
    except TriageError as exc:
        _fail(str(exc))


def _fresh_config(
    checkout: Checkout, facts: Facts, owner_repo: str, *, hold_unknown: bool = False
) -> str:
    """`fr.triage.wave_driver_reach._fresh_config`, through this module's ports."""
    return _fresh_config_of(command_ports(), checkout, facts, owner_repo, hold_unknown=hold_unknown)


def _work_item(
    owner_repo: str,
    batch: Batch,
    launch: Launch,
    brief: str,
    reserved: str | None,
    cwd: Path,
    group: str | None = None,
) -> WorkItem:
    """The run item (§3.C step 4); `tracking` stays None — a batch is many issues."""
    from fr_dispatch.work_item import WorkItem, run_item_id

    payload: dict[str, Any] = {
        "brief": brief,
        "harness": launch.harness,
        "model": launch.model,
        "branch": batch_branch(batch),
        "reserved_version": reserved,
        "issues": list(batch.ids),
        "checkout": str(cwd),  # herdr's --cwd (decision p2-dispatch-handle)
    }
    if group:
        payload["group"] = group  # the runner group (herdr workspace); the driver's alone
    return WorkItem(
        id=run_item_id(owner_repo, f"batch-{batch.id}"),
        unit="run",
        workflow=batch_workflow(batch),
        repo=owner_repo,
        parent=None,
        inputs=(),
        payload=payload,
        tracking=None,
    )


def _forge_writes(client: GhClient, owner_repo: str, batch: Batch, item_id: str) -> list[str]:
    """Make the dispatch visible on each member (§3.E); the members NOT written.

    Idempotent, which is what makes `--repair` safe: the label add is a no-op
    when present, and the comment is skipped when a dispatch marker newer than
    the latest withdrawal exists. Every member's comments are read BEFORE any
    write, so a backend that cannot read them is refused (exit 2) with no
    member half-written (the r2p-f8 pattern of `cancel`).
    """
    failed: list[str] = []
    posted: dict[str, bool] = {}
    for key in batch.ids:
        number = int(key.rpartition("#")[2])
        try:
            posted[key] = dispatched_already(
                client.list_issue_comments(owner_repo, number), item_id
            )
        except UnsupportedForgeOperation as exc:
            _fail(str(exc))
        except FORGE_ERRORS as exc:
            failed.append(f"{key}: {exc}")
    if not posted:
        return failed
    try:
        client.ensure_labels(owner_repo, [FR_IN_PROGRESS])
    except UnsupportedForgeOperation as exc:
        _fail(str(exc))
    except FORGE_ERRORS as exc:
        return [*failed, *(f"{k}: {exc}" for k in posted)]
    for key, already in posted.items():
        number = int(key.rpartition("#")[2])
        try:
            client.edit_issue_labels(
                owner_repo, number, add=frozenset({FR_IN_PROGRESS.name}), remove=frozenset()
            )
            if not already:
                client.comment_issue(owner_repo, number, dispatch_comment(batch, item_id, key))
        except UnsupportedForgeOperation as exc:
            _fail(str(exc))
        except FORGE_ERRORS as exc:
            failed.append(f"{key}: {exc}")
    return failed


def _report_forge_writes(failed: list[str], batch: Batch) -> None:
    if failed:
        _fail(
            "the dispatch is recorded, but these members were not fully marked on the "
            f"forge: {'; '.join(failed)}. Complete them with "
            f"`fr triage batch dispatch {batch.id} --repair --yes`",
            code=1,
        )


def _repair(
    batch: Batch,
    owner_repo: str,
    client: GhClient,
    facts: Facts,
    *,
    yes: bool,
) -> None:
    """`dispatch --repair` (§3.C): redo only the forge writes of the last dispatch.

    Never calls the runner and never re-reserves: the event's branch and
    reserved version stand as recorded. Only a batch still in flight
    (`dispatched`, `pr-open`) is repaired: a merged, partial or abandoned
    batch's members are closed or released, and re-labelling them would mark
    them taken again (review r3-f9).
    """
    event = last_dispatch(batch)
    assert event is not None
    stage = derive_batch_stage(batch, facts)
    if stage not in LIVE_STAGES:
        _fail(
            f"batch {batch.id!r} is {stage}; --repair only completes the forge writes of a "
            "dispatched or pr-open batch"
        )
    item_id = batch_item_id(owner_repo, batch.id)
    console.print(f"repair the forge writes of batch {batch.id} ({item_id})", markup=False)
    console.print(f"  branch: {event.branch}", markup=False)
    console.print(f"  reserved version: {event.reserved_version or '(none)'}", markup=False)
    for key in batch.ids:
        console.print(
            f"  {key}: add {FR_IN_PROGRESS.name}, post the marker comment if missing",
            markup=False,
        )
    if not yes:
        console.print("nothing written; re-run with --yes to act", markup=False)
        return
    _report_forge_writes(_forge_writes(client, owner_repo, batch, item_id), batch)
    console.print(f"repaired batch {batch.id}", markup=False)


def _probe(owner_repo: str, batch: Batch, launch: Launch) -> WorkItem:
    """The run item's identity alone, for `preflight` / `existing_dispatches`."""
    from fr_dispatch.work_item import WorkItem, run_item_id

    return WorkItem(
        id=run_item_id(owner_repo, f"batch-{batch.id}"),
        unit="run",
        workflow=batch_workflow(batch),
        repo=owner_repo,
        parent=None,
        inputs=(),
        payload={"harness": launch.harness, "model": launch.model},
        tracking=None,
    )


def _record_missing(
    target: Path,
    judgements: Judgements,
    facts: Facts,
    batch: Batch,
    owner_repo: str,
    client: GhClient,
    *,
    to: str | None,
    handle: str | None,
    reserved: str | None,
    yes: bool,
    checkout_path: Path | None,
) -> None:
    """`dispatch --repair` for a launch whose event was never written (r3-f1).

    The runner must report the run live: that, not the operator's word, is the
    evidence a dispatch happened. The event records the handle and reserved
    version the failed dispatch printed; nothing is launched or re-reserved.
    """
    try:
        resolved = resolve_launch(
            _with_runner(batch, to),
            facts.config_for(owner_repo),
            orchestrator=_orchestrator(checkout_path),
        )
    except TriageError as exc:
        _fail(str(exc))
    launch = resolved.launch
    runner_name = str(launch.runner)
    runner = load_runner(runner_name)
    probe = _probe(owner_repo, batch, launch)
    refusal = runner.preflight([probe])
    if refusal:
        _fail(f"runner `{runner_name}` refused: {refusal}")
    if probe.id not in runner.existing_dispatches([probe]):
        _fail(
            f"batch {batch.id!r} has no dispatch as its last event, and runner "
            f"`{runner_name}` holds no live {probe.id}. --repair records a dispatch only for "
            f"a run the runner reports live; to start one, `fr triage batch dispatch "
            f"{batch.id} --yes`"
        )
    if reserved is None and facts.config_for(owner_repo).version is not None:
        _fail(
            "this repo reserves versions: give --reserved-version, the version the failed "
            "dispatch printed (the run was briefed with it)"
        )
    branch = batch_branch(batch)
    console.print(f"record the missing dispatch of batch {batch.id} ({probe.id})", markup=False)
    console.print(f"  runner: {runner_name} (reports it live)", markup=False)
    console.print(f"  handle: {handle or probe.id}", markup=False)
    console.print(f"  branch: {branch}", markup=False)
    console.print(f"  reserved version: {reserved or '(none)'}", markup=False)
    console.print("  then add the label and marker comment on every member", markup=False)
    if not yes:
        console.print("nothing written; re-run with --yes to act", markup=False)
        return
    event = DispatchEvent(
        kind="dispatch",
        at=_now_after(batch),
        runner=runner_name,
        handle=handle or probe.id,
        branch=branch,
        reserved_version=reserved,
    )
    after = _with_event(judgements, batch, event)
    _write(target, after, facts, read=judgements.batches)
    _report_forge_writes(_forge_writes(client, owner_repo, _find(after, batch.id), probe.id), batch)
    console.print(f"recorded and repaired batch {batch.id}", markup=False)


def _recovery(
    batch: Batch, runner_name: str, handle: str, reserved: str | None, to: str | None
) -> str:
    """The exact command that records a launched run's missing event."""
    parts = [f"fr triage batch dispatch {batch.id} --repair --yes --handle {handle}"]
    if reserved is not None:
        parts.append(f"--reserved-version {reserved}")
    if to:
        parts.append(f"--to {runner_name}")
    return " ".join(parts)


def _replacement_live_gate(batch: Batch, facts: Facts, repo: str, client: GhClient) -> None:
    """Fresh forge reads are mandatory even with no cached PR; unknown is refusal."""
    event = last_dispatch(batch)
    assert event is not None
    try:
        records = client.list_prs_by_head(repo, event.branch)
        if not isinstance(records, list) or any(
            not isinstance(r, dict) or not isinstance(r.get("number"), int) for r in records
        ):
            raise ValueError("unreadable branch PR lookup")
        cached = batch_pr(batch, facts)
        numbers = {r["number"] for r in records}
        if cached:
            numbers.add(cached.number)
        if len(numbers) > 1:
            raise ValueError("ambiguous branch PR identity")
        for number in numbers:
            live = client.pr_view(repo, number)
            if live.get("state") != "OPEN" or live.get("head_ref") != event.branch:
                raise ValueError("live PR is merged/closed/unknown or its branch changed")
        if any(r.get("isCrossRepository") is not False for r in records):
            raise ValueError("PR origin is foreign or unreadable")
    except Exception as exc:  # noqa: BLE001 - unknown forge state is never permission to stop
        _fail(f"replacement live forge gate refused: {exc}")


def _replacement_transaction(
    target: Path,
    facts: Facts,
    batch_id: str,
    *,
    checkout_path: Path | None,
    harness: str | None,
    model: str | None,
    reason: str,
    yes: bool,
    repair: bool,
    recover: bool = False,
    driver_lock_target: Path | None = None,
) -> None:
    if importlib.util.find_spec("fr_dispatch") is None:
        _fail(DISPATCH_INSTALL_HINT)
    from fr_dispatch.launch import validate_model
    from fr_dispatch.protocols import ReplacementRequest, ReplacementResult, SessionReplacer

    path = target / "judgements.yaml"
    j = load_judgements(path)
    batch = _find(j.batches, batch_id)
    original = last_dispatch(batch)
    if original is None or derive_batch_stage(batch, facts) not in LIVE_STAGES:
        _fail("replacement requires a dispatched or pr-open unmerged batch")
    repo = batch_repo(batch, facts)
    if repo is None:
        _fail("batch repo is absent from scope facts")
    checkout = _open_checkout(checkout_path, repo)
    dispatch_index = batch.events.index(original)
    audits = [e for e in batch.events[dispatch_index + 1 :] if isinstance(e, ReplacementEvent)]
    latest = audits[-1] if audits else None
    source_pane = effective_handle(batch) or original.handle
    if original.runner != "herdr":
        _fail("replacement requires the original herdr runner")
    runner = load_runner(original.runner)
    if not isinstance(runner, SessionReplacer):
        _fail("runner does not implement SessionReplacer")
    pending = None
    if repair:
        if harness is not None or model is not None:
            _fail("--repair uses the persisted target; do not supply --harness/--model")
        pending = runner.replacement_pending(batch_item_id(repo, batch.id), source_pane)
        if pending and (latest is None or pending.attempt != latest.attempt):
            if pending.branch != original.branch or pending.checkout != str(
                checkout.main_worktree()
            ):
                _fail("pending descriptor does not match original branch/checkout")
            old = Launch(runner="herdr", harness=pending.old_harness, model=pending.old_model)
            new = Launch(runner="herdr", harness=pending.harness, model=pending.model)
            attempt = pending.attempt
            latest = None  # prepared before the attempt write; still no input replay
        elif latest:
            old, new, attempt = latest.old, latest.new, latest.attempt
        else:
            _fail("no replacement attempt or pending descriptor to repair")
        recover = pending.recover if pending else bool(latest and latest.recover)
    else:
        if runner.replacement_pending(batch_item_id(repo, batch.id), source_pane):
            _fail("pending replacement; use --repair --reason <inspection> --yes")
        if latest and latest.result != "success" and not latest.reconciled:
            _fail("unreconciled replacement; use --repair --reason <inspection> --yes")
        old = resolve_launch(
            batch, facts.config_for(repo), orchestrator=_orchestrator(checkout.path)
        ).launch
        if harness is not None and harness != old.harness and model is None:
            _fail("harness change requires an explicit --model")
        new = old.model_copy(
            update={
                "harness": harness if harness is not None else old.harness,
                "model": model if model is not None else old.model,
            }
        )
        if new == old and not recover:
            _fail("replacement is a no-op")
        attempt = uuid.uuid4().hex
    if original.runner != "herdr" or old.runner != "herdr" or new.runner != "herdr":
        _fail("replacement requires the original herdr runner; runner changes are unsupported")
    if new.harness not in {"claude", "opencode"} or not new.model or not new.model.strip():
        _fail("unsupported harness or empty model")
    validate_model(str(new.harness), new.model)
    source_pane = pending.pane if pending else latest.pane if repair and latest else source_pane
    op = runner.replacement_session(
        ReplacementRequest(
            batch_item_id(repo, batch.id),
            source_pane,
            latest.name if repair and latest else pending.name if pending else "",
            original.branch,
            str(checkout.main_worktree()),
            str(old.harness),
            str(old.model),
            str(new.harness),
            str(new.model),
            attempt,
            recover=recover,
            target_pane=pending.target_pane
            if pending
            else latest.target_pane
            if repair and latest
            else None,
        )
    )
    repair_line = (
        f"fr triage batch replace {batch.id} --repair --reason <inspection> --yes "
        f"--dir {shlex.quote(str(target))} "
        f"--checkout {shlex.quote(str(checkout.path))} --repo {repo}"
    )
    # Serialise recovery against a newly starting local driver as well as scope/panes.
    with (
        drive_lock(driver_lock_target or target) if recover and yes else nullcontext(),
        op.ownership() if yes else nullcontext(),
    ):
        if recover:
            lease = load_lease(target)
            if lease and not lease.expired(datetime.now(UTC)):
                _fail(f"recovery refused: live scope driver lease ({lease.holder})")
        _replacement_live_gate(
            batch, facts, repo, make_client(f"https://{_host_of(facts, repo)}/{repo}")
        )
        if repair:
            result = op.reconcile()
            if latest and latest.result == "success" and not result.ok:
                _fail("committed batch success no longer matches live target; inspect both stores")
            if latest and latest.result == "failure" and latest.reconciled and result.ok:
                _fail("committed batch failure disagrees with live target; inspect both stores")
        else:
            op.inspect()
        console.print(
            f"{'repair' if repair else 'recover' if recover else 'replace'} batch {batch.id}: "
            f"{old.harness}/{old.model} → {new.harness}/{new.model}; "
            f"pane {source_pane}; branch {original.branch}",
            markup=False,
        )
        if recover:
            console.print(
                "fresh pane; HOLD: acknowledge/report only; separate operator release required",
                markup=False,
            )
            console.print(
                f"item {batch_item_id(repo, batch.id)}; name {op.name}; "
                f"existing workspace {getattr(op, 'workspace', 'inspect branch workspace')}; "
                f"dirty work preserved: {getattr(op, 'dirty', 'inspect')}; repair: {repair_line}",
                markup=False,
            )
        if not yes:
            console.print("nothing written or sent; re-run with --yes", markup=False)
            return

        def write(event: ReplacementEvent, success: bool = False) -> None:
            nonlocal j, batch
            changed = batch.model_copy(
                update={
                    "events": [*batch.events, event],
                    "launch": new if success else batch.launch,
                }
            )
            j = save_batches(path, _replace(j.batches, changed), read=j.batches)
            batch = _find(j.batches, batch.id)

        outcome: ReplacementResult | None = None

        def audit(status: str, detail: str = "", reconciled: bool = False) -> ReplacementEvent:
            return ReplacementEvent.model_validate(
                {
                    "kind": "replacement",
                    "at": _now_after(batch),
                    "attempt": attempt,
                    "result": status,
                    "reason": reason,
                    "old": old,
                    "new": new,
                    "handle": source_pane,
                    "pane": source_pane,
                    "name": op.name,
                    "branch": original.branch,
                    "detail": detail,
                    "reconciled": reconciled,
                    "recover": recover,
                    "target_pane": outcome.pane if outcome else getattr(op, "target_pane", None),
                    "session": outcome.session if outcome else None,
                }
            )

        try:
            if not repair:
                # Validate compare-write BEFORE descriptor preparation; prepared alone can
                # be reconciled manually but no pane input has occurred at that boundary.
                save_batches(path, j.batches, read=j.batches, dry_run=True)
                op.prepare()
                write(audit("attempt"))
                result = op.execute()
            outcome = result
            if not (
                repair
                and latest
                and (
                    latest.result == "success" or (latest.result == "failure" and latest.reconciled)
                )
            ):
                write(
                    audit("success" if result.ok else "failure", result.detail, reconciled=repair),
                    success=result.ok,
                )
            if result.ok or repair:
                op.activate(success=result.ok)
        except Exception as exc:  # noqa: BLE001 - pending stores remain the reconciliation point
            _fail(
                f"replacement metadata/operation failure: {exc}; inspect source/target/shell; "
                f"{getattr(op, 'failure_context', 'inspect persisted checkpoints')}; "
                f"repair: {repair_line}",
                code=1,
            )
        if not result.ok and not repair:
            _fail(
                f"replacement failed at {result.phase}; survivor {result.survivor}: "
                f"{result.detail}; repair: {repair_line}",
                code=1,
            )
        console.print(f"replacement {'reconciled' if repair else 'completed'}", markup=False)


@batch_app.command("replace")
def batch_replace_command(
    batch_id: Annotated[str, typer.Argument()],
    reason: Annotated[str, typer.Option("--reason", help="Required audit reason.")],
    harness: Annotated[str | None, typer.Option("--harness")] = None,
    model: Annotated[str | None, typer.Option("--model")] = None,
    repair: Annotated[bool, typer.Option("--repair")] = False,
    recover: Annotated[bool, typer.Option("--recover")] = False,
    yes: Annotated[bool, typer.Option("--yes")] = False,
    checkout_path: CheckoutOpt = None,
    repo: RepoOpt = None,
    org: OrgOpt = None,
    dir_override: DirOpt = None,
    workspace: WorkspaceOpt = None,
) -> None:
    """Replace a managed batch harness/model in place, or reconcile without replay."""
    if recover and (repair or harness != "opencode" or not model):
        _fail(
            "--recover requires explicit --harness opencode --model provider/model "
            "and cannot use --repair"
        )
    if (
        not reason.strip()
        or (harness is not None and not harness.strip())
        or (model is not None and not model.strip())
    ):
        _fail("--reason, --harness and --model cannot be empty")
    scope = _scope(repo, org)
    target = resolve_state_dir(scope, dir_override, workspace, sync=False, prepare=False)
    if recover:
        from fr.triage.drive_lock import live_driver

        held = live_driver(drive_lock_dir(scope, dir_override))
        if held:
            _fail(f"recovery refused: running scope driver ({held})")
        lease = load_lease(target)
        if lease and not lease.expired(datetime.now(UTC)):
            _fail(f"recovery refused: live scope driver lease ({lease.holder})")
    try:
        with replacement_scope_lock(target) if yes else nullcontext():
            finish = None
            if yes:
                resolve_state_dir(scope, dir_override, workspace, sync=False)
                finish = _sync_with_ref(scope, target, defer_push=False)
            try:
                _, facts, _ = _load_state(scope, target, None, read_only=True)
                _replacement_transaction(
                    target,
                    facts,
                    batch_id,
                    checkout_path=checkout_path,
                    harness=harness,
                    model=model,
                    reason=reason,
                    yes=yes,
                    repair=repair,
                    recover=recover,
                    driver_lock_target=drive_lock_dir(scope, dir_override),
                )
            finally:
                if finish is not None:
                    finish()
    except typer.Exit:
        raise
    except Exception as exc:  # noqa: BLE001 - read/lock/identity refusals send no input
        _fail(f"replacement refused: {exc}")


@batch_app.command("dispatch")
def batch_dispatch_command(
    batch_id: Annotated[str, typer.Argument(help="The batch to dispatch.")],
    to: Annotated[
        str | None, typer.Option("--to", help="Runner; default: the batch's launch.runner.")
    ] = None,
    checkout_path: CheckoutOpt = None,
    repair: Annotated[
        bool,
        typer.Option(
            "--repair",
            help="Redo only the forge writes of the last dispatch; or record the dispatch "
            "of a run the runner reports live whose event was never written.",
        ),
    ] = False,
    handle: Annotated[
        str | None,
        typer.Option("--handle", help="With --repair: the handle a failed dispatch printed."),
    ] = None,
    reserved_version: Annotated[
        str | None,
        typer.Option(
            "--reserved-version",
            help="With --repair: the reserved version a failed dispatch printed.",
        ),
    ] = None,
    yes: Annotated[bool, typer.Option("--yes", help="Act; without it, print the plan.")] = False,
    repo: RepoOpt = None,
    org: OrgOpt = None,
    dir_override: DirOpt = None,
    workspace: WorkspaceOpt = None,
) -> None:
    """Hand a batch to a runner as one fr-goal run, and mark its issues taken."""
    target, facts, judgements = _load_state(_scope(repo, org), dir_override, workspace)
    batch = _find(judgements.batches, batch_id)
    try:
        dispatch_batch(
            target,
            facts,
            judgements,
            batch,
            to=to,
            checkout_path=checkout_path,
            repair=repair,
            handle=handle,
            reserved_version=reserved_version,
            yes=yes,
        )
    except RunnerDispatchError as exc:
        _fail(str(exc), code=1)


def dispatch_batch(
    target: Path,
    facts: Facts,
    judgements: Judgements,
    batch: Batch,
    *,
    to: str | None = None,
    checkout_path: Path | None = None,
    repair: bool = False,
    handle: str | None = None,
    reserved_version: str | None = None,
    yes: bool = False,
    group: str | None = None,
    read_errors: bool = False,
    driver: Driver = HOST,
    load: Callable[[str], Runner] | None = None,
    label_seen: set[str] | None = None,
) -> None:
    """The body of `batch dispatch`, callable: one batch, one runner, one dispatch.
    *label_seen* is the caller's set of repos whose approval label was checked already
    (a driver pass's, so R4's at-most-once-per-pass holds); None is this call alone.

    `batch dispatch` and the wave driver share it, so a driver dispatch runs the same
    preflight, version reservation, brief, event write and forge labels. A refusal is
    `typer.Exit` with the verb's own exit code, exactly as at the command line; a
    runner that fails to dispatch raises `RunnerDispatchError`, which each caller
    handles its own way (gh#931).
    *read_errors* is the driver's failed-fetch boundary, a `ForgeReadError` (gh#1025).
    *driver* names the runner (cloud-triage R10): the host keeps `--to`, else the batch's.
    *load* is the driver's own runner cache, so a mailbox runner it opened takes the
    dispatch (cloud-triage §F); `load_runner` otherwise.
    """
    try:
        to = driver.runner_for(batch, to)
    except TriageError as exc:
        _fail(str(exc))
    owner_repo = batch_repo(batch, facts)
    if owner_repo is None:
        _fail(f"batch {batch.id!r}: its repo {batch.repo_name!r} is not in this scope's facts")
    _refuse_rejected(batch, facts, f"batch {batch.id!r} cannot be dispatched")  # intake R6
    _tracking_gate(checkout_path, owner_repo, yes=yes)  # before any forge call
    env = claim_env(target, facts)
    _refuse_held(env, batch.ids, f"batch {batch.id!r} cannot be dispatched")  # R6
    client = make_client(f"https://{_host_of(facts, owner_repo)}/{owner_repo}")
    if (handle or reserved_version) and not repair:
        _fail("--handle and --reserved-version go with --repair only")
    if repair:
        if last_dispatch(batch) is not None:
            _repair(batch, owner_repo, client, facts, yes=yes)
        else:
            _record_missing(
                target,
                judgements,
                facts,
                batch,
                owner_repo,
                client,
                to=to,
                handle=handle,
                reserved=reserved_version,
                yes=yes,
                checkout_path=checkout_path,
            )
        return
    checkout = _open_checkout(checkout_path, owner_repo)
    try:
        resolved = resolve_launch(
            _with_runner(batch, to),
            facts.config_for(owner_repo),
            orchestrator=_orchestrator(checkout.path),
        )
    except TriageError as exc:
        _fail(str(exc))
    launch = resolved.launch
    runner_name, model = str(launch.runner), str(launch.model)
    runner = (load or load_runner)(runner_name)  # step 1
    reserved = _reservation(  # step 2
        checkout,
        facts,
        judgements,
        batch,
        owner_repo,
        read_errors=read_errors,
    )
    try:
        refs = [client.closing_ref(owner_repo, int(k.rpartition("#")[2])) for k in batch.ids]
    except UnsupportedForgeOperation as exc:
        _fail(str(exc))
    brief = render_brief(  # step 3
        batch,
        judgements,
        facts,
        repo=owner_repo,
        closing_refs=refs,
        reserved_version=reserved,
        runner=runner_name,
        remedy=worker_remedy() if runner_name in CLOUD_PREFLIGHT_RUNNERS else None,
    )
    item = _work_item(owner_repo, batch, launch, brief, reserved, checkout.main_worktree(), group)
    branch = batch_branch(batch)
    console.print(f"dispatch batch {batch.id} as {item.id}", markup=False)
    console.print(f"  runner: {runner_name}", markup=False)
    console.print(f"  harness: {launch.harness}", markup=False)
    console.print(f"  model: {model} ({resolved.model_source})", markup=False)
    console.print(f"  branch: {branch}", markup=False)
    console.print(f"  reserved version: {reserved or '(none: no version block)'}", markup=False)
    console.print("  brief:", markup=False)
    console.print(brief, markup=False, soft_wrap=True, highlight=False)
    if not yes:  # step 5
        console.print("nothing written; re-run with --yes to act", markup=False)
        return
    # Step 6, in the spec's order: every gate before the first backend call.
    stage = derive_batch_stage(batch, facts)
    if stage == "obsolete":  # never dispatched, every member closed: cancel retires it
        _fail(obsolete_refusal(batch.id, "dispatch"))
    if stage not in DISPATCHABLE:
        last = last_dispatch(batch)
        _fail(
            f"batch {batch.id!r} is {stage}; a batch is never started twice "
            f"(last dispatched to {last.runner if last else '?'}, handle "
            f"{last.handle if last else '?'}). To complete its forge writes, run "
            f"`fr triage batch dispatch {batch.id} --repair --yes`"
        )
    try:  # §B: an admit-pinned member is read live again; an edit since collect refuses
        recheck_admitted(batch, facts, client)
    except TriageError as exc:
        _fail(f"batch {batch.id!r} cannot be dispatched: {exc}")
    try:
        taken = stage == "proposed" and checkout.remote_branch_exists(branch)
    except TriageError as exc:  # a forge read: the driver's boundary (gh#1025, review)
        if read_errors:
            raise ForgeReadError(str(exc), code=2) from exc
        _fail(str(exc))
    if taken:
        _fail(
            f"branch {branch} is already on origin for proposed batch {batch.id!r}: it was "
            "already dispatched from another scope"
        )
    # The event the launch will record, and the judgements it will leave. The
    # open-batch rule and compare-before-write run on them HERE, before any
    # runner call, and again just before the launch: a launch cannot be undone,
    # so the write after it must not be able to refuse on either (review r3-f1).
    event = DispatchEvent(
        kind="dispatch",
        at=_now_after(batch),
        runner=runner_name,
        handle=item.id,
        branch=branch,
        reserved_version=reserved,
    )

    def _after(ev: DispatchEvent) -> list[Batch]:
        return _with_event(judgements, batch, ev)

    _write(
        target, _after(event), facts, read=judgements.batches, dry_run=True,
        read_errors=read_errors,
    )  # fmt: skip
    if not runner.can_dispatch(item):
        _fail(f"runner `{runner_name}` does not take run-unit work")
    refusal = runner.preflight([item])
    if refusal:
        _fail(f"runner `{runner_name}` refused: {refusal}")
    if item.id in runner.existing_dispatches([item]):
        _fail(f"runner `{runner_name}` already holds {item.id} live; nothing written")
    _write(
        target, _after(event), facts, read=judgements.batches, dry_run=True,
        read_errors=read_errors,
    )  # fmt: skip
    # The label the operator approves the batch's PR with (merge-train-safety R4).
    ensure_approval_label(
        client, owner_repo, _say, seen=label_seen if label_seen is not None else set()
    )
    # R3: the claims, R4's re-read included, before the launch, which cannot be undone,
    # and before any other forge write. A member another scope holds refuses the batch.
    posted = _claim_for_dispatch(env, batch)
    try:
        launched = runner.dispatch(item)
    except Exception as exc:  # the runner's own failure: nothing else is written
        _withdraw_unowed(env, batch, posted)
        raise RunnerDispatchError(
            f"runner `{runner_name}` failed to dispatch {item.id}: {exc}"
        ) from exc
    # Review r2p-handle: a runner with no handle of its own returns None; the
    # item id is its identity for the dispatch (`existing_dispatches` matches it).
    event = event.model_copy(update={"handle": launched if launched else item.id})
    try:
        _save(target, _after(event), facts, read=judgements.batches)
    except TriageError as exc:
        _fail(
            f"runner `{runner_name}` launched {item.id} (handle {event.handle}), but its "
            f"dispatch event was not recorded: {exc}. The run is live on branch {branch}"
            + (f", briefed with reserved version {reserved}" if reserved else "")
            + ". Nothing was written to the forge. Once the refusal is resolved, record it "
            f"and complete the forge writes with "
            f"`{_recovery(batch, runner_name, event.handle, reserved, to)}`",
            code=1,
        )
    dispatched = _after(event)
    _report_forge_writes(  # 6.7
        _forge_writes(client, owner_repo, _find(dispatched, batch.id), item.id), batch
    )
    console.print(f"dispatched batch {batch.id}", markup=False)


# --------------------------------------------------------------- adopt (2026-10-06)

ADOPT_LIST_RUNNER = "herdr"
"""The runner `adopt --list` reads on the host when `--to` names none; a driver with a
runner of its own (`Driver.adopt_runner`) reads that one instead (cloud-triage §F)."""

_ADOPTER_METHODS = ("describe", "list_sessions", "adopt")


def _adopter(runner: object) -> bool:
    """Whether *runner* is a `SessionAdopter` (spec 2026-10-06-triage-batch-adopt §E),
    read off its methods: this module imports `fr_dispatch` only inside functions."""
    return all(callable(getattr(runner, m, None)) for m in _ADOPTER_METHODS)


def supersede_comment(new_pr: int, batch: Batch) -> str:
    """The comment on a superseded PR (§C step 2)."""
    return f"Superseded by #{new_pr} — this branch was adopted as batch {batch.id}"


HOLD_LINES = (
    "HOLD: acknowledge this message only. Make no commits, merges, rebases, artifact",
    "migrations, pushes or PR edits, and start no skill or pipeline run. Wait for the",
    "operator's go-ahead.",
)
"""The block that holds an adopted agent until the operator releases it (2026-10-11 R1)."""


def adopt_message(
    batch: Batch,
    item_id: str,
    old: str,
    new: str,
    pr: str | None,
    reserved: str | None,
    *,
    hold: bool = True,
    workspace: Path | None = None,
) -> str:
    """The one message an adopted session's agent gets (R6; 2026-10-11 §A). Held by
    default: the agent acknowledges it and waits. *workspace* names the fr workspace
    of a session adopted from the default branch."""
    lines = [
        f"fr triage batch adopt: this session is now tracked as batch {batch.id} ({item_id}).",
        f"Your branch {old} was renamed to {new}; push to it from now on with "
        f"`git push origin {new}` (its upstream is set). Your push target changed: "
        f"never push {old} again.",
    ]
    if workspace is not None:
        lines[1] = (
            f"Your batch branch is {new}, in the fr workspace {workspace}. Do all further "
            f"work on this batch there, never in the base clone. Publish it only with "
            f"`git push -u origin {new}`; never push {old}."
        )
    elif old == new:
        lines[1] = f"Your branch is {new}; keep pushing to it."
    if pr:
        lines.append(f"The PR is now {pr}; the earlier one was closed as superseded.")
    if reserved:
        lines.append(f"Reserved version for this batch: {reserved}.")
    lines.append(NO_APPROVAL_LINE)
    if hold:
        lines.extend(HOLD_LINES)
    return "\n".join(lines)


def _open_prs(client: GhClient, owner_repo: str, head: str) -> list[dict[str, Any]]:
    return [p for p in client.list_prs_by_head(owner_repo, head) if p.get("state") == "OPEN"]


def _untrusted(record: Mapping[str, Any], allowed: frozenset[str]) -> str | None:
    """`distrust` over a `list_prs_by_head` record: why the PR is not the repo's own
    by an allowed author, or None when it is (gh#936)."""
    author = record.get("author")
    login = author.get("login") if isinstance(author, dict) else None
    cross = record.get("isCrossRepository")
    return distrust(
        str(login) if login else None, cross if isinstance(cross, bool) else None, allowed
    )


def _pr_time(record: Mapping[str, Any] | None) -> datetime | None:
    stamp = record.get("createdAt") if record else None
    return parse_aware(str(stamp) if stamp else None)


def adopt_batch(
    target: Path,
    facts: Facts,
    judgements: Judgements,
    batch: Batch,
    *,
    tab: str,
    branch: str,
    to: str | None = None,
    checkout_path: Path | None = None,
    yes: bool = False,
    driver: Driver = HOST,
    hold: bool = True,
) -> None:
    """The body of `batch adopt` (spec 2026-10-06-triage-batch-adopt §A): every read
    and refusal first, then the plan, then — with *yes* — each step not yet done.
    *driver* names the runner, as for `dispatch_batch` (cloud-triage R10)."""
    try:
        to = driver.runner_for(batch, to)
    except TriageError as exc:
        _fail(str(exc))
    # 1. The batch, its stage, and whether this is a re-run of an adoption (R2, R10).
    owner_repo = batch_repo(batch, facts)
    if owner_repo is None:
        _fail(f"batch {batch.id!r}: its repo {batch.repo_name!r} is not in this scope's facts")
    new = batch_branch(batch)
    old = branch
    lifecycle = lifecycle_events(batch)
    last = lifecycle[-1] if lifecycle else None
    recorded = isinstance(last, DispatchEvent) and last.handle == tab and last.branch == new
    if not recorded:
        stage = derive_batch_stage(batch, facts)
        if stage == "obsolete":
            _fail(obsolete_refusal(batch.id, "adopt"))
        if stage not in DISPATCHABLE:
            _fail(
                f"batch {batch.id!r} is {stage}; adopt takes a batch `batch dispatch` would "
                f"start ({', '.join(sorted(DISPATCHABLE))})"
            )
    _tracking_gate(checkout_path, owner_repo, yes=yes)  # before any forge call
    client = make_client(f"https://{_host_of(facts, owner_repo)}/{owner_repo}")

    # 2. The runner: it must adopt sessions.
    try:
        resolved = resolve_launch(
            _with_runner(batch, to),
            facts.config_for(owner_repo),
            orchestrator=_orchestrator(checkout_path),
        )
    except TriageError as exc:
        _fail(str(exc))
    runner_name = str(resolved.launch.runner)
    runner: Any = load_runner(runner_name)
    if not _adopter(runner):
        _fail(f"runner `{runner_name}` cannot adopt sessions (it is no SessionAdopter)")
    probe = _probe(owner_repo, batch, resolved.launch)
    refusal = runner.preflight([probe])
    if refusal:
        _fail(f"runner `{runner_name}` refused: {refusal}")

    # 3. The session (R9's tab and agent refusals).
    session = runner.describe(tab)
    if session is None:
        _fail(f"runner `{runner_name}` has no tab {tab}; `fr triage batch adopt --list` lists them")
    if session.label != probe.id and "/run/batch-" in session.label:
        _fail(f"tab {tab} is labelled {session.label}: it is another batch's session")
    if session.agent is None:
        _fail(f"tab {tab} does not hold exactly one agent (it holds none, or several)")
    if session.status == "working":
        _fail(
            f"the agent in tab {tab} is working: renaming its branch under it races its next "
            "push. Wait until it is idle, then adopt"
        )

    # 4. The git side and the PRs (R9's branch and worktree refusals).
    checkout = _open_checkout(checkout_path, owner_repo)
    try:
        default = checkout.default_branch()
    except TriageError as exc:
        _fail(str(exc))
    if new == default:
        _fail(f"batch branch {new} is {owner_repo}'s default branch: refusing")
    if old == default:  # 2026-10-11 §B: a session in a base clone moves to a workspace
        _adopt_from_default(
            target, facts, judgements, batch, checkout=checkout, default=default,
            tab=tab, session=session, runner=runner, runner_name=runner_name, probe=probe,
            client=client, owner_repo=owner_repo, recorded=recorded, last=last,
            checkout_path=checkout_path, yes=yes, hold=hold,
        )  # fmt: skip
        return
    try:
        worktree = (checkout.worktree_of(old) if old != new else None) or checkout.worktree_of(new)
        if worktree is None:
            _fail(f"no worktree of {checkout.path} has {old} (or {new}) checked out")
        if Path(worktree).resolve() == Path(checkout.main_worktree()).resolve():
            _fail(
                f"{old} is checked out in the main worktree {worktree}: adopt renames only a "
                "linked worktree's branch"
            )
        # Planned even when *old* is *new*: R9's worktree refusals hold either way.
        renames = rename_branch(checkout.path, worktree, old, new, dry_run=True)
        pending_local = old != new and checkout.has_branch(old)
        remote_old = old != new and checkout.remote_branch_exists(old)
        remote_new = checkout.remote_branch_exists(new)
    except IsolationError as exc:
        _fail(str(exc))
    except TriageError as exc:
        _fail(str(exc))
    if remote_new and pending_local:
        _fail(f"branch {new} is already on origin and is not this adoption's: refusing")
    allowed = allowed_authors(owner_repo, facts)
    try:
        old_open = _open_prs(client, owner_repo, old) if old != new else []
        new_open = _open_prs(client, owner_repo, new)
    except UnsupportedForgeOperation as exc:
        _fail(str(exc))
    except FORGE_ERRORS as exc:
        _fail(f"cannot read {owner_repo}'s PRs: {exc}")
    # A head NAME is chosen by whoever opens the PR, a fork included (gh#936): an
    # untrusted PR is never copied, commented on or closed, nor taken as ours.
    for head, open_prs, what in ((old, old_open, "adopt never supersedes it"),
                                 (new, new_open, "it is not this adoption's")):  # fmt: skip
        for p in open_prs:
            if (why := _untrusted(p, allowed)) is not None:
                _fail(f"open PR #{p['number']} on {head} is not trusted ({why}): {what}; refusing")
    old_pr = max(old_open, key=lambda p: int(p["number"]), default=None)
    new_pr = max(new_open, key=lambda p: int(p["number"]), default=None)
    try:
        old_view = client.pr_view(owner_repo, int(old_pr["number"])) if old_pr else None
        commented = bool(
            old_pr
            and new_pr
            and any(
                str(c.get("author") or "").lower() in allowed
                and str(c.get("body", "")).startswith(f"Superseded by #{new_pr['number']}")
                for c in client.list_issue_comments(owner_repo, int(old_pr["number"]))
            )
        )
    except UnsupportedForgeOperation as exc:
        _fail(str(exc))
    except FORGE_ERRORS as exc:
        _fail(f"cannot read {owner_repo}'s PRs: {exc}")
    publish = not remote_new and (remote_old or old_pr is not None)

    # 5. The version (R11), the event time (§D) and a dry run of the write.
    reserved, floor, event, after = _adopt_event(
        target, facts, judgements, batch, checkout, owner_repo, recorded=recorded,
        last=last, runner_name=runner_name, tab=tab, new=new, opened=_pr_time(new_pr),
    )  # fmt: skip

    # 6. The plan (R8).
    state: dict[str, Any] = {"pr": new_pr, "event": event, "after": after}

    def _pr_ref() -> str | None:
        pr = state["pr"]
        return f"#{pr['number']} ({pr['url']})" if pr else None

    _say_session(tab, batch, probe, session, runner_name)
    _say(f"  branch: {old} -> {new} in {worktree}")
    for step in renames:
        _say(f"    {step}")
    if old != new and not renames:
        _say("    already renamed")
    if publish:
        _say(f"  remote: publish {new} (git push -u origin {new})")
    elif not remote_new:
        _say(f"  remote: {old} was never pushed; nothing to publish")
    if old_pr is not None and old_view is not None:
        kind = "draft PR" if old_view.get("draft") else "PR"
        if new_pr is None:
            _say(f"  forge: supersede PR #{old_pr['number']} with a new {kind} from {new} into "
                 f"{old_view.get('base_ref')} ({old_view.get('title')!r}), then comment and "
                 f"close #{old_pr['number']}")  # fmt: skip
        else:
            _say(f"  forge: supersede PR #{old_pr['number']} by the open #{new_pr['number']}")
    if remote_old:
        _say(f"  forge: delete remote branch {old}")
    shown_pr = _pr_ref()
    if shown_pr is None and old_pr is not None and new_pr is None:
        shown_pr = "#<new PR>"
    _say_tail(tab, probe, runner, runner_name, recorded=recorded, new=new, reserved=reserved,
              hold=hold, message=adopt_message(batch, probe.id, old, new, shown_pr, reserved,
                                               hold=hold))  # fmt: skip
    if not yes:
        _say("nothing written; re-run with --yes to act")
        return

    # 7. Each step not done yet, in §A.7's order (R10).
    def _not_default(*names: str) -> None:  # refused above; held again at each write
        for name in names:
            if name == default:
                raise RuntimeError(f"{name} is the default branch: refusing to touch it")

    def _create() -> None:
        assert old_view is not None
        made = client.create_pr(
            owner_repo, head=new, base=str(old_view.get("base_ref") or ""),
            title=str(old_view.get("title") or ""), body=str(old_view.get("body") or ""),
            draft=bool(old_view.get("draft")),
        )  # fmt: skip
        state["pr"] = made
        # The forge's clock decides `of_dispatch`: an event later than the PR it
        # opened would disown it, so the event moves down to its createdAt (p1-r2).
        created = next((p for p in _open_prs(client, owner_repo, new)
                        if int(p["number"]) == int(made["number"])), None)  # fmt: skip
        opened = _pr_time(created)
        if opened is not None and opened < state["event"].at:
            moved = state["event"].model_copy(
                update={"at": max(opened, floor) if floor is not None else opened}
            )
            state["event"], state["after"] = moved, _with_event(judgements, batch, moved)

    def _rename() -> None:
        _not_default(old, new)
        rename_branch(checkout.path, worktree, old, new)

    def _delete_old() -> None:
        _not_default(old)
        client.delete_branch(owner_repo, old)

    steps: list[tuple[str, Callable[[], object]]] = []
    if renames:
        steps.append((f"rename {old} to {new}", _rename))
    if publish:
        steps.append((f"publish {new}", lambda: checkout.publish_branch(new)))
    if old_pr is not None:
        number = int(old_pr["number"])
        if new_pr is None:
            steps.append((f"open the PR superseding #{number}", _create))

        def _comment() -> None:
            body = supersede_comment(int(state["pr"]["number"]), batch)
            client.comment_issue(owner_repo, number, body)

        if not commented:
            steps.append((f"comment on #{number}", _comment))
        steps.append((f"close #{number}", lambda: client.close_pr(owner_repo, number)))
    if remote_old:
        steps.append((f"delete remote branch {old}", _delete_old))
    steps += _adopt_tail_steps(
        target, facts, judgements, batch, state, tab=tab, runner=runner, probe=probe,
        client=client, owner_repo=owner_repo, recorded=recorded,
        message=lambda: adopt_message(batch, probe.id, old, new, _pr_ref(), reserved,
                                      hold=hold),
    )  # fmt: skip
    _run_adopt_steps(steps, batch=batch, tab=tab, old=old, checkout_path=checkout_path, hold=hold)
    _say(f"adopted tab {tab} as batch {batch.id} on {new}")


def _adopt_event(
    target: Path,
    facts: Facts,
    judgements: Judgements,
    batch: Batch,
    checkout: Checkout,
    owner_repo: str,
    *,
    recorded: bool,
    last: object,
    runner_name: str,
    tab: str,
    new: str,
    opened: datetime | None,
) -> tuple[str | None, datetime | None, DispatchEvent, list[Batch]]:
    """Adopt's step 5, on both paths: the reserved version (R11; a re-run keeps the
    recorded one), the event, its time (§D), and a dry run of its write. Returns
    (reserved, floor, event, the batches once it is appended)."""
    if recorded and isinstance(last, DispatchEvent):
        reserved = last.reserved_version
    else:
        reserved = _reservation(checkout, facts, judgements, batch, owner_repo)
    # Whole seconds, as the forge's createdAt is: a PR opened in the same second as
    # the event is still of it (`of_dispatch`, created >= at). Never before the last event.
    floor = batch.events[-1].at if batch.events else None
    at = _now_after(batch).replace(microsecond=0)
    at = max(at, floor) if floor is not None else at
    if opened is not None and opened < at:  # a re-run: that PR was opened by this adoption
        at = max(opened, floor) if floor is not None else opened
    event = DispatchEvent(
        kind="dispatch", at=at, runner=runner_name, handle=tab, branch=new,
        reserved_version=reserved,
    )  # fmt: skip
    after = _with_event(judgements, batch, event)
    if not recorded:
        _write(target, after, facts, read=judgements.batches, dry_run=True)
    return reserved, floor, event, after


def _say_session(tab: str, batch: Batch, probe: WorkItem, session: Any, runner_name: str) -> None:
    _say(f"adopt tab {tab} as batch {batch.id} ({probe.id})")
    _say(f"  session: {session.label!r} in {session.group or '-'}, agent {session.agent} "
         f"({session.status}); runner {runner_name}")  # fmt: skip


def _say_tail(
    tab: str,
    probe: WorkItem,
    runner: Any,
    runner_name: str,
    *,
    recorded: bool,
    new: str,
    reserved: str | None,
    hold: bool,
    message: str,
) -> None:
    """The plan's last lines on both paths: the tab, the record, the marks, and the
    exact message the agent will get (R4)."""
    _say(f"  runner: rename tab {tab} to {probe.id}, and its agent")
    if recorded:
        _say("  record: the dispatch event is recorded already")
    else:
        _say(f"  record: dispatch event (runner {runner_name}, handle {tab}, branch {new}, "
             f"reserved version {reserved or '(none)'})")  # fmt: skip
    _say(f"  forge: add {FR_IN_PROGRESS.name} and the marker comment on every member")
    if callable(getattr(runner, "message", None)):
        _say(f"  runner: message the agent ({'held' if hold else 'not held'})")
        for line in message.splitlines():
            _say(f"    | {line}")


def _adopt_tail_steps(
    target: Path,
    facts: Facts,
    judgements: Judgements,
    batch: Batch,
    state: dict[str, Any],
    *,
    tab: str,
    runner: Any,
    probe: WorkItem,
    client: GhClient,
    owner_repo: str,
    recorded: bool,
    message: Callable[[], str],
) -> list[tuple[str, Callable[[], object]]]:
    """The steps both adopt paths end with: adopt the tab, record the event (unless a
    re-run recorded it), mark every member, message the agent. *state*["after"] is
    the batches once the event is appended; *message* builds the text when sent."""
    steps: list[tuple[str, Callable[[], object]]] = [
        (f"adopt tab {tab}", lambda: runner.adopt(probe, tab))
    ]
    if not recorded:
        steps.append(("record the dispatch event",
                      lambda: _save(target, state["after"], facts,
                                    read=judgements.batches)))  # fmt: skip

    def _marks() -> None:
        failed = _forge_writes(client, owner_repo, _find(state["after"], batch.id), probe.id)
        if failed:
            raise RuntimeError("; ".join(failed))

    steps.append(("mark every member on the forge", _marks))
    if callable(getattr(runner, "message", None)):
        steps.append(("message the agent", lambda: runner.message(probe, message())))
    return steps


def _run_adopt_steps(
    steps: list[tuple[str, Callable[[], object]]],
    *,
    batch: Batch,
    tab: str,
    old: str,
    checkout_path: Path | None,
    hold: bool,
) -> None:
    """Run each step in order; the first failure ends in the stop report, which names
    what was done, what remains and the command that finishes it (R10; 2026-10-11 R9)."""
    done: list[str] = []
    for i, (what, act) in enumerate(steps):
        try:
            act()
        except Exception as exc:  # each step's own failure: report it, the rest remain
            if isinstance(exc, typer.Exit) and exc.exit_code == 0:
                raise
            # A refusal inside a step (`_fail`) printed its words already; exit 2 is
            # for refusals before any write, so it too ends in this report (p1-r8).
            detail = "refused, as printed above" if isinstance(exc, typer.Exit) else exc
            remaining = [w for w, _ in steps[i:]]
            _fail(
                f"adopt stopped at: {what}: {detail}. Done: {'; '.join(done) or 'nothing'}. "
                f"Still remain: {'; '.join(remaining)}. Re-run the same command to finish: "
                f"`fr triage batch adopt {shlex.quote(batch.id)} --tab {shlex.quote(tab)} "
                f"--branch {shlex.quote(old)}"
                f"{f' --checkout {shlex.quote(str(checkout_path))}' if checkout_path else ''}"
                f"{'' if hold else ' --no-hold'} --yes`",
                code=1,
            )
        done.append(what)


def _refuse_agent_elsewhere(cwd: Path, root: Path, new: str) -> None:
    """Refuse a default-branch adopt unless the agent works inside *root* (the main
    worktree) or inside *new*'s own recorded workspace, which a re-run needs (R7). An
    agent in any other worktree, a linked one on its own branch included, was adopted
    with a mistaken `--branch <default>`: name its branch and the rename path."""
    where = cwd.resolve()
    if where == root or root in where.parents:
        return
    mine = workspace_containing(root, where)
    if mine is not None and mine.resolve() == workspace_path(root, new).resolve():
        return
    try:
        theirs = Checkout.at(where)
        if theirs.main_worktree() != root:
            raise TriageError("another repository")
        branch = theirs.head_branch()
    except TriageError:
        _fail(
            f"the agent works in {cwd}, not in this checkout {root}; pass --checkout with "
            "the clone it works in"
        )
    on = f" on {branch}" if branch else " on a detached HEAD"
    hint = (
        f"adopt it with --branch {branch} to rename its branch instead"
        if branch
        else "check out a branch there, or adopt from the default branch in the main worktree"
    )
    _fail(
        f"the agent works in {cwd}{on}, not in this checkout {root} nor in {new}'s fr "
        f"workspace: {hint}"
    )


def _adopt_from_default(
    target: Path,
    facts: Facts,
    judgements: Judgements,
    batch: Batch,
    *,
    checkout: Checkout,
    default: str,
    tab: str,
    session: Any,
    runner: Any,
    runner_name: str,
    probe: WorkItem,
    client: GhClient,
    owner_repo: str,
    recorded: bool,
    last: object,
    checkout_path: Path | None,
    yes: bool,
    hold: bool,
) -> None:
    """`adopt --branch <default>` (spec 2026-10-11-batch-adopt-safety-2 §B, R5–R9): the
    default branch stays where it is, and the session moves to the batch branch's fr
    workspace. Every git read runs in the main worktree; every refusal comes before the
    first write; nothing here writes the default branch, the main worktree's files,
    index or HEAD (R8)."""
    new = batch_branch(batch)
    root = checkout.main_worktree()
    # 1. Refusals (R7), in the spec's order.
    try:
        on = checkout.current_branch()
        if on != default:
            _fail(
                f"the base clone is on {on or 'a detached HEAD'}, not {default} ({root}): "
                f"adopting from the default branch needs {default} checked out there"
            )
        dirty = checkout.dirty_paths()
        if dirty:
            _fail(
                f"the base clone {root} has uncommitted changes: {', '.join(dirty)}. Commit "
                "or stash them first: the workspace is cut from origin, so they would be lost "
                "to the batch"
            )
        checkout.fetch()
        unpushed = checkout.unpushed(default)
        if unpushed:
            _fail(
                f"local {default} has commits origin/{default} lacks: {'; '.join(unpushed)}. "
                "Push or move them first: the workspace is cut from origin, without them"
            )
        if session.cwd:
            _refuse_agent_elsewhere(Path(session.cwd), root, new)
        local = checkout.has_branch(new)
        remote = checkout.remote_branch_exists(new)
        reuse: Path | None = None
        if local or remote:
            ahead = max(
                checkout.ahead(f"refs/heads/{new}", f"origin/{default}") if local else 0,
                checkout.ahead(f"refs/remotes/origin/{new}", f"origin/{default}")
                if remote else 0,
            )  # fmt: skip
            reuse = reusable_workspace(root, new, session.session, ahead=ahead)
            if reuse is None:
                place = "on origin" if remote and not local else "here"
                _fail(
                    f"branch {new} already exists {place}, and is neither an fr workspace of "
                    f"this checkout with no commits beyond origin/{default} nor one this "
                    "session is bound to: refusing"
                )
    except TriageError as exc:
        _fail(str(exc))
    where = reuse or workspace_path(root, new)

    # 2. The version and the event (step 5), then the plan.
    reserved, _floor, event, after = _adopt_event(
        target, facts, judgements, batch, checkout, owner_repo, recorded=recorded,
        last=last, runner_name=runner_name, tab=tab, new=new, opened=None,
    )  # fmt: skip
    state: dict[str, Any] = {"event": event, "after": after, "workspace": where}
    _say_session(tab, batch, probe, session, runner_name)
    if reuse is not None:
        _say(f"  branch: {default} stays; resume workspace {where} on {new}")
    else:
        _say(f"  branch: {default} stays; workspace {where} on {new} from origin/{default}")
    if session.session:
        _say(f"  isolation: bind session {session.session} to the workspace")
    _say_tail(tab, probe, runner, runner_name, recorded=recorded, new=new, reserved=reserved,
              hold=hold, message=adopt_message(batch, probe.id, default, new, None, reserved,
                                               hold=hold, workspace=where))  # fmt: skip
    if not yes:
        _say("nothing written; re-run with --yes to act")
        return

    # 3. The steps (R9: entering is always run, so a re-run resumes the workspace).
    def _enter() -> None:
        if new == default:  # refused above; held again at the one git write
            raise RuntimeError(f"{new} is the default branch: refusing to touch it")
        state["workspace"] = enter_workspace(root, new)

    def _bind() -> None:
        warning = bind_session(root, new, session.session, session.harness or "unknown")
        if warning:
            _say(warning)

    steps: list[tuple[str, Callable[[], object]]] = [(f"enter workspace {where}", _enter)]
    if session.session:
        steps.append((f"bind session {session.session}", _bind))
    steps += _adopt_tail_steps(
        target, facts, judgements, batch, state, tab=tab, runner=runner, probe=probe,
        client=client, owner_repo=owner_repo, recorded=recorded,
        message=lambda: adopt_message(batch, probe.id, default, new, None, reserved,
                                      hold=hold, workspace=state["workspace"]),
    )  # fmt: skip
    _run_adopt_steps(
        steps, batch=batch, tab=tab, old=default, checkout_path=checkout_path, hold=hold
    )
    _say(f"adopted tab {tab} as batch {batch.id} in workspace {state['workspace']} on {new}")


def _scope_driver(
    repo: str | None, org: str | None, dir_override: Path | None, workspace: Path | None
) -> Driver:
    """The driver of the scope `adopt --list` names: the cloud one when a cloud driver
    holds its lease (p5-r7), else the host's; no scope named is the host's, as before."""
    if repo is None and org is None:
        return HOST
    target = resolve_state_dir(_scope(repo, org), dir_override, workspace)
    try:
        current = load_lease(target)
    except TriageError:
        return HOST
    return driver_of_holder(current.holder if current else None)


def _list_sessions(to: str | None, driver: Driver = HOST) -> None:
    """`adopt --list` (R12): every session, with the issue refs in its label. Without
    `--to` it reads the driver's runner (cloud-triage §F), herdr on the host; a default
    runner that adopts nothing skips the listing with a message."""
    name = to or driver.adopt_runner or ADOPT_LIST_RUNNER
    runner: Any = load_runner(name)
    if not _adopter(runner):
        if to is None:
            console.print(
                f"runner {name} cannot adopt sessions (it is no SessionAdopter); "
                "adopt --list skipped",
                markup=False,
                soft_wrap=True,
            )
            return
        _fail(f"runner `{name}` cannot adopt sessions (it is no SessionAdopter)")
    try:
        sessions = runner.list_sessions()
    except Exception as exc:  # the runner's own failure
        _fail(f"runner `{name}` could not list its sessions: {exc}", code=1)
    typer.echo(LIST_HEADER)  # not `console`: rich expands the tabs the columns are split on
    reads = _ListReads()
    for s in sessions:
        typer.echo("\t".join(_session_row(s, reads)))


LIST_HEADER = "\t".join(
    ("TAB", "WORKSPACE", "STATUS", "STATE", "REPO", "BRANCH", "FR WORKSPACE", "PR", "REFS", "LABEL")
)


def _url_host(url: str) -> str:
    m = re.match(r"^(?:[a-z+]+://(?:[^@/]+@)?|[^@/:]+@)([^/:]+)", url.strip())
    return m[1] if m else url


class _ListReads:
    """What one `adopt --list` has read already: a client per host, a PR cell per
    repo+branch and a kind per resolved ref, each failure kept as the answer too, so a
    read that failed is not retried by the next row (R15, R16)."""

    def __init__(self) -> None:
        self._clients: dict[str, Any] = {}
        self._prs: dict[tuple[str, str], str] = {}
        self._kinds: dict[tuple[str, int], str] = {}

    def client(self, url: str) -> Any:
        host = _url_host(url)
        if host not in self._clients:
            try:
                self._clients[host] = make_client(url)
            except Exception as exc:  # one host's client, degrading its rows only
                self._clients[host] = exc
        got = self._clients[host]
        if isinstance(got, Exception):
            raise got
        return got

    def pr_cell(self, url: str, repo: str, branch: str) -> str:
        if (repo, branch) not in self._prs:
            try:
                self._prs[(repo, branch)] = _pr_cell(
                    self.client(url).list_prs_by_head(repo, branch)
                )
            except Exception:  # forge, client or shape: this pair's cell only
                self._prs[(repo, branch)] = "-"
        return self._prs[(repo, branch)]

    def kind(self, url: str, repo: str, number: int) -> str:
        if (repo, number) not in self._kinds:
            try:
                self._kinds[(repo, number)] = self.client(url).ref_kind(repo, number) or "?"
            except Exception:  # incl. UnsupportedForgeOperation: `(?)`
                self._kinds[(repo, number)] = "?"
        return self._kinds[(repo, number)]


def _pr_cell(records: list[dict[str, Any]]) -> str:
    """`#<n> closes a#1,b#2` for the newest OPEN PR of the same repo, else `-`."""
    own = [r for r in records if r.get("state") == "OPEN" and not r.get("isCrossRepository")]
    if not own:
        return "-"
    newest = max(own, key=lambda r: str(r.get("createdAt") or ""))
    closes = ",".join(
        f"{c['repository']['name']}#{c['number']}"
        for c in newest.get("closingIssuesReferences", [])
    )
    return f"#{newest['number']}" + (f" closes {closes}" if closes else "")


def _tilde(path: Path) -> str:
    text, home = str(path), str(Path.home())
    return "~" + text[len(home) :] if text == home or text.startswith(home + os.sep) else text


def _session_row(s: Any, reads: _ListReads) -> list[str]:
    """One listing row (R11–R17); each read that fails leaves its own cells `-`/`(?)`."""
    facts = None
    if s.cwd:
        try:
            facts = Checkout.facts(Path(s.cwd))
        except Exception:  # this row's git read
            facts = None
    state = session_state(
        has_agent=s.agent is not None,
        label=s.label,
        toplevel=facts.toplevel if facts else None,
        branch=facts.branch if facts else None,
        default=facts.default if facts else None,
    )
    repo = facts.repo if facts else None
    branch = facts.branch if facts else None
    workspace = None
    try:
        workspace = session_worktree(s.session) if s.session else None
        if workspace is None and facts is not None:
            workspace = workspace_containing(facts.main_worktree, Path(s.cwd))
    except Exception:  # this row's workspace lookup
        workspace = None
    pr = "-"
    if state == "adoptable" and facts and facts.origin_url and repo and branch:
        pr = reads.pr_cell(facts.origin_url, repo, branch)
    refs = []
    for ref in parse_refs(s.label):
        target = resolve_ref(ref, repo)
        kind = "?"
        if target is not None and facts and facts.origin_url:
            kind = reads.kind(facts.origin_url, target, ref.number)
        refs.append(f"{ref.text()} ({kind})")
    return [
        s.tab,
        s.group or "-",
        s.status,
        state,
        repo or "-",
        branch or "-",
        _tilde(workspace) if workspace else "-",
        pr,
        ", ".join(refs) or "-",
        s.label,
    ]


@batch_app.command("adopt")
def batch_adopt_command(
    batch_id: Annotated[
        str | None, typer.Argument(help="The batch to adopt the session as.")
    ] = None,
    tab: Annotated[
        str | None, typer.Option("--tab", help="The runner tab holding the session.")
    ] = None,
    branch: Annotated[
        str | None, typer.Option("--branch", help="The branch the session works on now.")
    ] = None,
    to: Annotated[
        str | None, typer.Option("--to", help="Runner; default: the batch's launch.runner.")
    ] = None,
    checkout_path: CheckoutOpt = None,
    list_sessions: Annotated[
        bool, typer.Option("--list", help="List every session and its issue refs; write nothing.")
    ] = False,
    no_hold: Annotated[
        bool,
        typer.Option(
            "--no-hold", help="Do not tell the agent to wait for the operator's go-ahead."
        ),
    ] = False,
    yes: Annotated[bool, typer.Option("--yes", help="Act; without it, print the plan.")] = False,
    repo: RepoOpt = None,
    org: OrgOpt = None,
    dir_override: DirOpt = None,
    workspace: WorkspaceOpt = None,
) -> None:
    """Put a running session under the wave driver as an existing batch; launches nothing.

    Renames the session's branch to the batch branch (supersede an open PR with one
    from it), labels its tab and agent as the batch's, and records a dispatch. Not the
    driver's `adopt` action, which records a close-out started by hand.
    """
    if list_sessions:
        _list_sessions(to, _scope_driver(repo, org, dir_override, workspace))
        return
    if batch_id is None or tab is None or branch is None:
        _fail("give a batch, --tab and --branch (or --list)")
    target, facts, judgements = _load_state(_scope(repo, org), dir_override, workspace)
    batch = _find(judgements.batches, batch_id)
    adopt_batch(
        target, facts, judgements, batch, tab=tab, branch=branch, to=to,
        checkout_path=checkout_path, yes=yes, hold=not no_hold,
    )  # fmt: skip


# ------------------------------------------------------------------- merge


MERGE_POLL_SECONDS = 30
"""How long `batch merge` waits between passes while a combination's checks run."""
MERGE_WAIT_SECONDS = 3600
"""How long `batch merge` waits with nothing changing before it stops and says so."""


def _merge_progress(
    driver: WaveDriver, names: Sequence[str], pass_plan: Pass | None
) -> tuple[bool, str]:
    """Whether `batch merge` is finished with *names* after a pass, and what to tell the
    operator: every one of them landed, or left the foreground's reach (not approved, red,
    held by a gate, ejected, or waiting on a later wave's queue), or a queue the pass found
    held or stopped (R23). `(False, "")` while a combination's checks are still running."""
    judgements = load_judgements(driver.target / "judgements.yaml")
    landed = queue_landed(judgements.queues)
    stages = {b.id: derive_batch_stage(b, _load_state(driver.scope, driver.target, None)[1])
              for b in judgements.batches}  # fmt: skip
    left = [n for n in names if n not in landed and stages.get(n) in ("pr-open", "dispatched")]
    if not left:
        return True, f"merged {plural(len(names), 'batch')}"
    plans = driver.last_queues
    for q in plans:
        for a in q.actions:
            if a.kind in ("queue-held", "queue-need"):
                return True, f"stopped: {a.detail}"
    out = set(pass_plan.awaiting) if pass_plan is not None else set()
    out |= {a.batch for a in (pass_plan.actions if pass_plan else ()) if a.red}
    in_play = [n for n in left if n not in out]
    if not in_play:
        return True, "nothing left to merge: " + ", ".join(f"{n} (not ready)" for n in left)
    waiting = {k for q in plans for k in q.waiting}
    working = {k for q in plans for k in q.entries}
    if all(n in waiting and n not in working for n in in_play) and not any(
        a.kind in ("queue-open", "queue-build", "queue-land") for q in plans for a in q.actions
    ):
        return True, (
            f"{', '.join(in_play)} wait on a later queue: a wave's queue opens only once the "
            "wave before it is done (R2); `fr triage batch drive` opens it when it is"
        )
    return False, ""


@batch_app.command("merge")
def batch_merge_command(
    batch_ids: Annotated[
        list[str] | None, typer.Argument(help="Batches to merge; default: every pr-open batch.")
    ] = None,
    checkout_path: CheckoutOpt = None,
    method: Annotated[
        str | None,
        typer.Option(
            "--method",
            help="merge | squash | rebase; default: the repo's own (it must allow it).",
        ),
    ] = None,
    yes: Annotated[bool, typer.Option("--yes", help="Act; without it, print the plan.")] = False,
    repo: RepoOpt = None,
    org: OrgOpt = None,
    dir_override: DirOpt = None,
    workspace: WorkspaceOpt = None,
) -> None:
    """Merge pr-open batch PRs through the wave merge queue, in the foreground (R23).

    Opens a queue for these batches' repo and drives it like the driver does (build, test
    the combinations, land by one atomic push) until the named or approved batches landed,
    or the queue stops (held, ejected, a Need). There is no second merge path: a batch no
    queue can take yet (its wave is not open, no approval) waits as it does under the
    driver. Ctrl-C and re-run resumes from the queue's recorded state.
    """
    if method is not None and method not in MERGE_METHODS:
        _fail(f"--method must be one of {', '.join(sorted(MERGE_METHODS))}, got {method!r}")
    scope = _scope(repo, org)
    target, facts, judgements = _load_state(scope, dir_override, workspace)
    queue = pr_open_queue(judgements.batches, facts, judgements.issues)
    if batch_ids:
        wanted = {b.lower() for b in batch_ids}
        known = {e.batch.id for e in queue}
        if missing := sorted(wanted - known):
            _fail(f"not a pr-open batch here: {', '.join(missing)}")
        queue = [e for e in queue if e.batch.id in wanted]
    if not queue:
        console.print("no pr-open batches to merge", markup=False)
        return
    env = claim_env(target, facts)
    if batch_ids:
        for e in queue:  # R6: a batch another scope holds a member of is never merged here
            _refuse_held(env, e.batch.ids, f"batch {e.batch.id!r} cannot be merged")
    else:  # R7: with no ids, a held batch is skipped, named, and the rest merge
        queue = _skip_held(env, queue)
        if not queue:
            console.print("nothing to merge", markup=False)
            return
    repos = {batch_repo(e.batch, facts) for e in queue}
    if len(repos) != 1 or None in repos:
        _fail(
            "merge one repo's batches at a time: name the batches of one repo, "
            f"with --checkout a clone of it (these span {', '.join(sorted(map(str, repos)))})"
        )
    owner_repo = str(next(iter(repos)))
    names = [e.batch.id for e in queue]
    driver = build_driver(
        scope, target, batch_ids=names,
        checkout=[f"{owner_repo}={checkout_path}"] if checkout_path is not None else None,
        max_inflight=DEFAULT_MAX_INFLIGHT, yes=yes, keep_sessions=True,
        scope_args=triage_kanban_cmd.scope_args(repo, org, dir_override, workspace),
    )  # fmt: skip
    driver.queue_only, driver.method_override = True, method
    with drive_lock(drive_lock_dir(scope, dir_override)) if yes else nullcontext():
        waited = 0.0
        while True:
            try:
                acted, _, _ = driver.run_pass()
            except ForgeReadError as exc:
                _fail(str(exc), code=exc.code)
            except (DriverRefusal, TransientPassFailure) as exc:  # the pass's own boundary
                _fail(exc.message, code=exc.code)
            plan = driver.last_pass
            if batch_ids and plan is not None and (refused := merge_refusal(names, plan)):
                _fail(refused)
            if not yes:
                return
            done, said = _merge_progress(driver, names, plan)
            if done:
                console.print(said, markup=False, soft_wrap=True)
                if said.startswith("stopped") or driver.failed_write:
                    raise typer.Exit(code=1)
                return
            waited = 0.0 if acted else waited + MERGE_POLL_SECONDS
            if waited >= MERGE_WAIT_SECONDS:
                _fail("merge stopped: nothing changed for an hour; re-run to resume", code=1)
            _sleep(MERGE_POLL_SECONDS)


# ------------------------------------------------- collected close-out (exit-gates R15)


def gate_pass_url(client: GhClient, host: str, repo: str, pr: int, gates: Iterable[str]) -> str:
    """The URL of PR *pr*'s first gate-pass comment for one of *gates* (R15 step 2's
    evidence), else the PR's own URL: a pass recorded with no comment still has a label."""
    wanted = tuple(f"{GATE_PASS_MARKER}{g} -->" for g in sorted(gates))
    for c in client.list_issue_comments(repo, pr):
        if str(c.get("body") or "").lstrip().startswith(wanted) and c.get("id"):
            return f"https://{host}/{repo}/pull/{pr}#issuecomment-{c['id']}"
    return f"https://{host}/{repo}/pull/{pr}"


def _collected_member(
    batch: Batch, facts: Facts, client: GhClient, checkout: Checkout, ref: str, repo: str
) -> collected.Member:
    """One batch as R15 needs it: its run, missing Test Plan steps and passed gates' rows
    from the default branch (`closeout_read`), its passed gates from the merged PR's
    labels, and the gate-pass comment as evidence."""
    branch = recorded_branch(batch)
    read = closeout_read(checkout, ref, branch, repo)
    pr = batch_pr(batch, facts)
    passed = passed_gates(pr.labels or ()) if pr is not None else frozenset()
    evidence = (
        gate_pass_url(client, _host_of(facts, repo), repo, pr.number, passed)
        if passed and pr is not None
        else None
    )
    cited = [i for r in read.rows if r.gate in passed for i in r.issues]
    return collected.Member(
        batch=batch.id, branch=branch, run=read.run, passed=tuple(sorted(passed)),
        evidence=evidence, missing=read.missing,
        closes=collected.issues_to_close(cited, narrowed=read.narrowed),
    )  # fmt: skip


def _wave_report_text(
    judgements: Judgements, repo: str, members: Sequence[Any], *, scope: str
) -> str:
    """The merge queue's report of the waves *members* were in (R28), as the close-out PR's
    body section; "" when none of their queues recorded anything. It reads the scope's own
    records of the wave each member queues in now (a requeued one, its new wave); a member
    between waves selects only the between-waves records that name it. The body is written
    before the drain and never again, so the close-out itself is listed, as queued."""
    by_id = {b.id: b for b in judgements.batches}
    mine = [q for q in judgements.queues if q.repo == repo and q.scope == scope]
    chosen: list[QueueRecord] = []
    for m in members:
        batch = by_id.get(m.batch)
        if batch is None:
            continue
        wave = effective_wave(batch)
        for q in mine:
            if q in chosen or q.wave != wave:
                continue
            if wave is None and not _names(q, batch.id):
                continue
            chosen.append(q)
    chosen = [q for q in mine if q in chosen]  # oldest first
    return render_wave_report(wave_report(chosen, judgements.batches, closeout="closeout"))


def _names(record: QueueRecord, key: str) -> bool:
    """*record* has an event about the entry *key*."""
    return any(
        entry_key(ref) == key
        for e in record.events
        for ref in ([e.entry] if hasattr(e, "entry") else list(getattr(e, "entries", ())))
    )


def _closeout_branch(
    repo: str, judgements: Judgements, checkout: Checkout, day: date, given: str | None
) -> str:
    """The branch of this collected close-out: *given* (`--branch`, the driver's brief),
    else the next free one of *day* (no marker, no event and no remote branch names it)."""
    if given:
        return given
    used = collected_used(repo, judgements.batches, judgements.closeouts)
    n = collected.next_collected(used, day)
    while checkout.remote_branch_exists(collected.collected_branch(day, n)):
        n += 1
    return collected.collected_branch(day, n)


def _save_marker(target: Path, branch: str, **fields: Any) -> None:
    """Update the start marker of the close-out on *branch* (R15); `create` fields make one."""
    path = target / "judgements.yaml"
    read = list(load_judgements(path).closeouts)
    create = fields.pop("create", None)
    found = marker_of(branch, read)
    if found is None:
        if create is None:
            return
        out = [*read, create]
    else:
        out = [c.model_copy(update=fields) if c is found else c for c in read]
    try:
        save_closeouts(path, out, read=read)
    except TriageError as exc:
        _fail(str(exc))


def _record_collected(target: Path, facts: Facts, batch_id: str, branch: str, run: str | None,
                      ) -> None:  # fmt: skip
    """R15: the batch's one close-out event, `archive` the shared branch, written once the
    PR carrying it is open; runner and handle are the marker's. Idempotent (a resume)."""
    judgements = load_judgements(target / "judgements.yaml")
    batch = _find(judgements.batches, batch_id)
    if any(isinstance(e, CloseoutEvent) and e.archive == branch for e in batch.events):
        return
    marker = marker_of(branch, judgements.closeouts)
    event_writer(target, facts)(
        batch_id,
        CloseoutEvent(
            kind="closeout", at=_now_after(batch),
            runner=marker.runner if marker else "hand",
            handle=(marker.handle or marker.item) if marker else branch,
            run=run, archive=branch,
        ),
    )  # fmt: skip


def _record_hold(target: Path, facts: Facts, batch_id: str, item: str, reason: str) -> None:
    """R15: a held batch's durable `closeout_hold` event: the driver never collects it
    again; `fr triage batch closeout <id>` retries it."""
    batch = _find(load_judgements(target / "judgements.yaml").batches, batch_id)
    event_writer(target, facts)(
        batch_id,
        CloseoutHoldEvent(kind="closeout_hold", at=_now_after(batch), item=item, reason=reason),
    )


def _resume_or_refuse(
    client: GhClient, checkout: Checkout, repo: str, branch: str, allowed: frozenset[str]
) -> tuple[int, str] | None:
    """p6-r9, p6b-r3: `(PR, head)` to resume when *branch* already carries an open PR that
    is the repo's own by an allowed author (never a fork's); None when the branch is new.
    Any other pushed head is refused by name, with the way out."""
    prs = [p for p in client.list_prs_by_head(repo, branch) if p.get("state") == "OPEN"]
    if prs:
        number = int(prs[0]["number"])
        why = _untrusted(prs[0], allowed)
        if why is not None:
            _fail(f"{branch} already has PR #{number}, which is not the repo's own by an "
                  f"allowed author ({why}): close it, or pass another --branch")  # fmt: skip
        return number, str(prs[0].get("headRefOid") or "")
    if checkout.remote_branch_exists(branch):
        _fail(f"{branch} is already pushed and has no open PR: delete it (`git push origin "
              f"--delete {branch}`) or open its PR, then re-run")  # fmt: skip
    return None


def _record_anchor(
    target: Path, checkout: Checkout, ref: str, branch: str, head: str, pr: int,
    members: Sequence[collected.Member], repo: str,
) -> None:  # fmt: skip
    """R15's trust anchor, written by the verb on the operator's host after the push: the
    pushed head, the members, the exact diff (through gitseam, renames split) and the
    recorded closes. The driver merges without approval only at exactly these."""
    files = sorted(checkout.changed_status(ref, head))
    _save_marker(target, branch, pr=pr, head=head, members=[m.batch for m in members],
                 files=files, closes=list(collected.recorded_closes(members, repo)))  # fmt: skip


_TRANSIENT_READ_ERRORS: tuple[type[Exception], ...] = (GitError, *FORGE_ERRORS)
"""p6b-r9: a git or forge failure reading a batch leaves it owed; never a durable hold."""


def _under_way_line(marker: CollectedCloseout) -> str:
    pushed = f"PR #{marker.pr}" if marker.pr else "not yet pushed"
    return f"collected close-out {marker.item} is under way ({marker.branch}, {pushed})"


@batch_app.command("closeout")
def batch_closeout_command(
    batch_ids: Annotated[
        list[str] | None,
        typer.Argument(help="Batches to close out; default: every landed, ungated, unheld one."),
    ] = None,
    checkout_path: CheckoutOpt = None,
    branch_opt: Annotated[
        str | None,
        typer.Option("--branch", help="The housekeeping branch (the driver's brief names it)."),
    ] = None,
    yes: Annotated[bool, typer.Option("--yes", help="Act; without it, print the plan.")] = False,
    repo: RepoOpt = None,
    org: OrgOpt = None,
    dir_override: DirOpt = None,
    workspace: WorkspaceOpt = None,
) -> None:
    """Close out every landed, ungated batch in ONE housekeeping PR (exit-gates R15).

    Per batch: verify-merge, a passed gate's Test Plan outcomes (`--ran`, the gate-pass
    comment as evidence) and `fr archive --branch <b> --no-issues`; the PR body closes the
    issues a passed gate's rows cite when it merges (never a narrowed one). A batch that
    fails deterministically moves nothing, gets a `closeout_hold` event and is named; the
    verb then exits 1. Naming a held batch retries it. After the push the verb records
    the head, members, diff and closes the driver may merge without approval.
    """
    if branch_opt is not None and collected.collected_name(branch_opt) is None:
        _fail(f"--branch {branch_opt!r} is not a collected close-out branch "
              "(chore/closeout-<YYYY-MM-DD>-<n>)")  # fmt: skip
    target, facts, judgements = _load_state(_scope(repo, org), dir_override, workspace)
    wanted = {b.lower() for b in batch_ids or ()}
    open_markers = [c for c in judgements.closeouts if not (c.merged or c.closed)]
    if (
        branch_opt is not None
        and (ended := marker_of(branch_opt, judgements.closeouts))
        and (ended.merged or ended.closed)
    ):  # gh#1569: a new PR on an ended marker reads as closed-and-reopened
        retry = shlex.join(["fr", "triage", "batch", "closeout", *(batch_ids or ()), "--yes"])
        _fail(f"{branch_opt} is a close-out that already ended; retry with `{retry}` "
              "(no --branch: it takes the next branch)")  # fmt: skip
    mine = next((c for c in open_markers if c.branch == branch_opt), None)
    reserved = {b for c in open_markers if c is not mine for b in c.planned}
    owed = collected.closeout_owed(judgements.batches, facts, judgements.closeouts,
                                   named=wanted, reserved=reserved,
                                   resuming=mine.branch if mine else None)  # fmt: skip
    if mine is not None:  # the marker's own session: its planned batches still owed
        owed = [b for b in owed if b.id in mine.planned]
    if wanted:
        if missing := sorted(wanted - {b.id for b in owed}):
            under = [c for c in open_markers if c is not mine and wanted & set(c.planned)]
            if under:
                _fail(_under_way_line(under[0]))
            _fail(f"not owed a close-out here (not landed, gated, or closed out): "
                  f"{', '.join(missing)}")  # fmt: skip
        owed = [b for b in owed if b.id in wanted]
    if not owed:
        _say("nothing to close out")
        return
    repos = {batch_repo(b, facts) for b in owed}
    if len(repos) != 1 or None in repos:
        _fail(f"close out one repo's batches at a time (these span "
              f"{', '.join(sorted(map(str, repos)))}): name them, or use --repo")  # fmt: skip
    owner_repo = str(next(iter(repos)))
    if mine is None and (busy := [c for c in open_markers if c.repo == owner_repo]):
        _fail(_under_way_line(busy[0]))  # p6b-r7: one collected close-out per repo
    checkout = _open_checkout(checkout_path, owner_repo)
    client = make_client(f"https://{_host_of(facts, owner_repo)}/{owner_repo}")
    members: list[collected.Member] = []
    unreadable: list[tuple[str, str]] = []
    transient: list[tuple[str, str]] = []
    try:
        checkout.fetch()
        default = checkout.default_branch()
        ref = f"origin/{default}"
        branch = _closeout_branch(owner_repo, judgements, checkout, _now().date(), branch_opt)
        for b in owed:  # p6-r4, p6b-r9: one batch's failure never fails the rest
            try:
                members.append(_collected_member(b, facts, client, checkout, ref, owner_repo))
            except _TRANSIENT_READ_ERRORS as exc:
                transient.append((b.id, f"could not be read now: {exc}"))
            except TriageError as exc:
                unreadable.append((b.id, f"cannot be read for its close-out: {exc}"))
    except UnsupportedForgeOperation as exc:
        _fail(str(exc))
    except TriageError as exc:
        _fail(str(exc))
    except FORGE_ERRORS as exc:
        _fail(f"a forge read failed: {exc}", code=1)
    name = str(collected.collected_name(branch))
    item = collected_item_id(owner_repo, name)
    for line in collected.plan_lines(members, branch, default):
        _say(line)
    for bid, why in [*unreadable, *transient]:
        _say(f"  {bid}: not closed out: {why}")
    if not yes:
        _say("nothing done; re-run with --yes to act")
        return
    runs = {m.batch: m.run for m in members}
    allowed = allowed_authors(owner_repo, facts)
    try:
        resumed = _resume_or_refuse(client, checkout, owner_repo, branch, allowed)
    except FORGE_ERRORS as exc:
        _fail(f"a forge read failed: {exc}", code=1)
    marker = CollectedCloseout(repo=owner_repo, item=item, branch=branch, at=_now(),
                               planned=[b.id for b in owed])  # fmt: skip
    _save_marker(target, branch, create=marker)
    done = False
    try:
        if resumed is not None:  # p6b-r3: membership recomputed, never read from the body
            number, head = resumed
            if not head or not checkout.reach_commit(head, branch):
                _fail(f"PR #{number}'s head on {branch} cannot be read; re-run")
            _record_anchor(target, checkout, ref, branch, head, number, members, owner_repo)
            for m in members:
                _record_collected(target, facts, m.batch, branch, runs.get(m.batch))
            done = True
            _say(f"resumed PR #{number} on {branch}: recorded {', '.join(runs)} at {head[:12]}")
            return
        where = target / "closeout" / branch.removeprefix("chore/")
        try:
            tree = checkout.add_worktree(where, ref)
            tree.start_branch(branch)
            result = collected.execute(
                members, tree=tree, forge=client, repo=owner_repo, default=default,
                branch=branch, record=lambda bid, br: None,
                hold=lambda bid, why: _record_hold(target, facts, bid, item, why),
                say=_say, unreadable=unreadable, transient=transient,
                report=_wave_report_text(
                    judgements, owner_repo, members, scope=scope_id(_scope(repo, org))
                ),
            )  # fmt: skip
            if result.pr is not None and result.head:
                carried = [m for m in members if m.batch in result.done]
                _record_anchor(target, checkout, ref, branch, result.head, result.pr, carried,
                               owner_repo)  # fmt: skip
                for m in carried:
                    _record_collected(target, facts, m.batch, branch, runs.get(m.batch))
        except UnsupportedForgeOperation as exc:
            _fail(str(exc))
        except TriageError as exc:
            _fail(str(exc))
        except FORGE_ERRORS as exc:
            _fail(f"the forge refused: {exc}", code=1)
        done = result.pr is not None
        if result.pr is not None:
            _say(f"opened PR #{result.pr} on {branch}: {', '.join(result.done)}")
        else:
            _save_marker(target, branch, closed=True)  # ended with no archive
        with suppress(TriageError):
            checkout.remove_worktree(where)
        if result.held or result.skipped:
            names = ", ".join(b for b, _ in (*result.held, *result.skipped))
            _say(f"not closed out: {names}; a held one retries with "
                 f"`fr triage batch closeout <id> --yes` once fixed")  # fmt: skip
            raise typer.Exit(1)
    finally:
        if not done:  # p6b-r6: a verb that failed after its marker never wedges the repo
            current = marker_of(branch, load_judgements(target / "judgements.yaml").closeouts)
            if current is not None and not current.head and not current.closed:
                _save_marker(target, branch, closed=True)


# ------------------------------------------------------------------- drive

DEFAULT_INTERVAL = 120
SERVICE_PATHS: tuple[str, ...] = (
    LEGACY_PROFILES,
    space_rel(PROFILES),
    *sorted({p for paths in CI_CONFIG_PATHS.values() for p in paths}),
)
"""What `ci none` is resolved from: the services declaration and the CI configs."""

DriveCheckoutOpt = Annotated[
    list[str] | None,
    typer.Option(
        "--checkout",
        help="REPO=PATH: the local clone of a repo's batches; repeat. A single-repo scope "
        "defaults to this directory's git toplevel.",
    ),
]


def loop_command(
    *,
    batch_ids: list[str] | None,
    scope: Scope,
    scope_args: list[str],
    max_inflight: int,
    interval: int,
    workspace_prefix: str,
    keep_sessions: bool,
    checkout: list[str] | None,
    toplevel: Path | None,
) -> list[str]:
    """The looping `fr triage batch drive` argv a caller should have run instead of one
    pass: the same batches, scope and non-default options, every `--checkout` with an
    absolute path (a single-repo scope's defaulted checkout is *toplevel*, named
    explicitly), `--yes`, and neither `--once` nor `--single-pass`."""
    argv = ["fr", "triage", "batch", "drive", *(batch_ids or []), *scope_args]
    if max_inflight != DEFAULT_MAX_INFLIGHT:
        argv += ["--max-inflight", str(max_inflight)]
    if interval != DEFAULT_INTERVAL:
        argv += ["--interval", str(interval)]
    if workspace_prefix != DEFAULT_WORKSPACE_PREFIX:
        argv += ["--workspace-prefix", workspace_prefix]
    if keep_sessions:
        argv.append("--keep-sessions")
    named = {v.partition("=")[0].lower() for v in checkout or [] if "=" in v}
    for value in checkout or []:
        name, sep, where = value.partition("=")
        argv += ["--checkout", f"{name}={Path(where).expanduser().resolve()}" if sep else value]
    if scope.kind == "repo" and scope.target.lower() not in named and toplevel is not None:
        argv += ["--checkout", f"{scope.target}={toplevel.resolve()}"]
    return [*argv, "--yes"]


def _names_repo(checkout: list[str] | None, repo: str) -> bool:
    return repo.lower() in {v.partition("=")[0].lower() for v in checkout or []}


def _default_toplevel() -> Path | None:
    """The clone a single-repo scope's defaulted `--checkout` names: the working
    directory's git toplevel, None when it is in none."""
    try:
        return make_checkout(None).path
    except TriageError:
        return None


def single_pass_notice(command: list[str]) -> str:
    """What `--once --yes` leaves undone, then the looping *command* (R3)."""
    return (
        "this pass would dispatch, and a single pass leaves no driver behind: ready PRs "
        "stay unmerged, merged batches are not closed out, held dispatches wait for their "
        "wave or --after to clear, and the board is not refreshed. If one pass is "
        "deliberate, add --single-pass; to start the waves, run the looping driver: "
        f"{shlex.join(command)}"
    )


def _read_comments(client: Any, repo: str, number: int) -> list[dict[str, Any]]:
    """PR *number*'s comments, or `ForgeReadError` naming the failed read: a marker the
    queue acts on is never judged absent for want of a read (l-errors-r6)."""
    try:
        comments: list[dict[str, Any]] = client.list_issue_comments(repo, number)
    except Exception as exc:  # noqa: BLE001 — any forge failure skips this settle
        raise ForgeReadError(f"cannot read the comments of {repo}#{number}: {exc}", code=2) from exc
    return comments


def recollect(
    scope: Scope,
    target: Path,
    *,
    only: frozenset[str] | None = None,
    after_write: Callable[[Facts, frozenset[str]], None] | None = None,
    cursor_at: CursorReader | None = None,
) -> Mapping[str, tuple[str, ...]]:
    """Re-collect facts.json through the `Forge` seam, as `fr triage collect` does:
    every stage is derived from facts, so each pass starts here (wave-driver §B).
    Unlike `fr triage collect` it carries known-closed facts over from the
    previous pass instead of viewing every settled judged issue again (gh#911),
    and says what the pass cost. Config is read leniently (gh#998): returns the
    top-level `.fr/triage.yaml` keys dropped, per repo. A forge that fails to answer,
    or any other refusal (a config broken on the default branch, a judgements file
    mid-edit), raises `ForgeReadError`: the loop waits for it to be fixed.

    A paced pass (spec 2026-10-12-quota-pacing R10, R11) reads *only* those repos,
    carrying the rest, and stores its probes' ETags in *after_write*, once facts.json is
    written. Without either, the collect is exactly the unpaced one. *cursor_at* reads
    the run cursor's position at each open batch PR's head (exit-gates R18)."""
    paced: dict[str, Any] = (
        {"only": only, "after_write": after_write}
        if only is not None or after_write is not None
        else {}
    )
    if cursor_at is not None:  # the drive's own `gitseam` reader (exit-gates R18)
        paced["cursor_at"] = cursor_at
    try:
        facts, _, stats = collect_into(scope, target, carry=True, **paced)
    except TriageError as exc:  # ForgeError included
        raise ForgeReadError(str(exc), code=2) from exc
    # A rate limit that did not raise: a repo skipped, a judged key unviewed. The pass ends
    # here, before it plans on facts the exhausted budget left half-read (R2).
    if (reason := rate_limit_reason(facts)) is not None:
        raise ForgeReadError(reason, code=2)
    _say(f"collect: {plural(stats.viewed, 'issue')} viewed, {stats.carried} carried over")
    return stats.ignored


def ci_none_at(checkout: Checkout) -> bool:
    """Whether the clone's `origin/<default>`, as last fetched, declares `ci none` (R4)."""
    ref = f"origin/{checkout.default_branch()}"
    with tempfile.TemporaryDirectory(prefix="fr-ci-") as tmp:
        checkout.snapshot_paths(ref, SERVICE_PATHS, Path(tmp))
        return ci_is_none(Path(tmp))


def ci_is_none(path: Path) -> bool:
    """Whether the repo at *path* declares `ci none` (R4: merge on non-draft alone).
    An unreadable declaration is not `none`: the checks still gate the merge."""
    try:
        return resolve_services(path, lenient=True).ci.type == "none"
    except Exception:  # noqa: BLE001 — a services read never stops a pass
        return False


def _now() -> datetime:
    """The pass's clock; tests replace it."""
    return datetime.now(UTC)


def _sleep(seconds: float) -> None:
    """The loop's wait between passes; tests replace it."""
    time.sleep(seconds)


def _probe_forge() -> Any:
    """The forge the pass's probes go through (spec 2026-10-12-quota-pacing R8): the
    collect's own. Tests replace it."""
    from fr.commands import triage_cmd

    return triage_cmd.make_forge()


def _pace_forge() -> Any:
    """The forge `/rate_limit` is read through (free, REST under either API); tests replace it."""
    from fr.commands import triage_cmd

    return triage_cmd.make_forge()


def make_pacer(
    target: Path,
    *,
    quota_floor: float | None,
    interval_s: float,
    now: Callable[[], datetime] | None = None,
) -> Pacer:
    """The pacing both adapters share (spec 2026-10-12-quota-pacing): the floor from
    `--quota-floor` or the host file, the adapter `forge.api` names, `pacing.json` in *target*.
    A floor or `forge.api` fr cannot use is refused here, naming where it came from (R6)."""
    return triage_cmd.make_pacer(
        target,
        quota_floor=quota_floor,
        interval_s=interval_s,
        forge=_pace_forge,
        now=now or (lambda: _now()),
    )


_SUPERVISOR: int | None = None
"""The pid of the supervisor this driver runs under (`--supervised-by`), else None (R12)."""


def _installed_version() -> str | None:
    """The `fr` version installed now, read afresh from its metadata; None when it
    cannot be read. A `post_merge` that reinstalls `fr` changes it under the running
    driver, whose own code stays what it imported (gh#998)."""
    importlib.invalidate_caches()
    try:
        return importlib.metadata.version("fr")
    except importlib.metadata.PackageNotFoundError:
        return None


def _exec(argv: list[str]) -> None:
    """Replace this process with *argv* (gh#998: the driver restarts on the `fr`
    `post_merge` installed); tests replace it."""
    sys.stdout.flush()
    sys.stderr.flush()
    from fr.safe_spawn import safe_fr_env

    os.execve(argv[0], argv, safe_fr_env())


@contextmanager
def drive_lock(target: Path) -> Iterator[None]:
    """`<target>/drive.lock` (pid, start time) for as long as a driver runs (R6). *target*
    is `triage_cmd.drive_lock_dir`: the `--dir`, else `~/.cache/fr/triage/<scope>/` for
    every workspace, so it serialises the drivers of one host across clones (p3-r3).

    It serialises drivers only. A second driver on the same state directory refuses
    (exit 2). The lock is written to a private file first and linked into place, so
    it is never visible half-written; one that cannot be read anyway is held for
    `LOCK_GRACE` seconds before it counts as stale. A stale lock (its pid is gone)
    is moved aside atomically and checked to be the one judged stale, so two
    starters never both take it; and a driver removes the lock on exit only while
    it is still its own (review rg-7).
    """
    path = target / DRIVE_LOCK
    target.mkdir(parents=True, exist_ok=True)
    mine = json.dumps({"pid": os.getpid(), "started": _now().isoformat()})
    for _ in range(5):
        private = target / f".{DRIVE_LOCK}.{os.getpid()}.{uuid.uuid4().hex}"
        private.write_text(mine, encoding="utf-8")
        try:
            os.link(private, path)
            break
        except FileExistsError:
            pass
        finally:
            private.unlink(missing_ok=True)
        held = _lock_text(path)
        if held is None:
            continue  # released meanwhile: try again
        holder = lock_holder(path, held)  # the one rule `--watch` reads too
        if holder is not None:
            _fail(
                f"another driver holds {path} ({holder}); stop it first, or wait for it to finish"
            )
        aside = target / f".{DRIVE_LOCK}.stale.{uuid.uuid4().hex}"
        try:
            os.rename(path, aside)
        except FileNotFoundError:
            continue
        if _lock_text(aside) != held:  # another starter took it over meanwhile
            try:
                os.link(aside, path)  # put theirs back
            except FileExistsError:
                pass
        aside.unlink(missing_ok=True)
    else:
        _fail(f"cannot take {path}: another driver keeps re-creating it")
    try:
        yield
    finally:
        if _lock_text(path) == mine:
            path.unlink(missing_ok=True)


def _batch_slug(scope: Scope, repo_name: str) -> str:
    """The OWNER/REPO a batch of *repo_name* lives in, among *scope*'s repos."""
    if scope.kind == "org":
        return f"{scope.target}/{repo_name}"
    if scope.kind == "group":
        return next((r for r in scope.repos if r.split("/", 1)[1].lower() == repo_name), repo_name)
    return scope.target


def _left(batch: Batch, facts: Facts | None) -> bool:
    return facts is not None and left_scope(batch, facts)


def _live_head_prs(client: GhClient, repo: str, head: str, allowed: frozenset[str]) -> list[LivePr]:
    """The PRs with head *head*, as the archive step reads them (merged ones too),
    each `trusted` only from *repo* itself by an *allowed* author (gh#936)."""
    out: list[LivePr] = []
    for rec in client.list_prs_by_head(repo, head):
        trusted = _untrusted(rec, allowed) is None
        out.append(
            LivePr(
                number=int(rec.get("number", 0)),
                state=str(rec.get("state", "")).upper(),
                draft=bool(rec.get("isDraft")),
                head=str(rec.get("headRefOid") or ""),
                checks="pending",  # the archive step reads an open one's (merge-truth R7)
                head_ref=str(rec.get("headRefName") or head),
                files=tuple(
                    str(f.get("path") if isinstance(f, dict) else f) for f in rec.get("files") or ()
                ),
                trusted=trusted,
            )
        )
    return out


def read_repo(action: Action, repos: Mapping[str, str], env: ClaimEnv | None) -> str | None:
    """The repo a live-read *action* reads, to hold it back when that repo was carried: its
    batch's, or for a settle (which may name no batch) its key's."""
    if action.kind == "settle":
        return env.owner_repo(action.key) if env is not None else None
    return repos.get(action.batch)


def _mod() -> Any:
    """This module, as it is now: a test's `monkeypatch.setattr` lands here."""
    return sys.modules[__name__]


def _late(*path: str) -> Callable[..., Any]:
    """A call of `<this module>.<path>`, each attribute looked up at call time (R2)."""

    def call(*args: Any, **kwargs: Any) -> Any:
        target = _mod()
        for name in path:
            target = getattr(target, name)
        return target(*args, **kwargs)

    return call


def _page(module: str, name: str) -> Callable[..., Any]:
    """A page writer of another command module, imported at call time as the pages
    always were (a module-level import is a cycle)."""
    return lambda *args, **kwargs: getattr(importlib.import_module(f"fr.commands.{module}"), name)(
        *args, **kwargs
    )


def work_item(**fields: Any) -> WorkItem:
    """A `fr_dispatch` work item, for the driver (R1): `fr/triage` imports no `fr_dispatch`."""
    from fr_dispatch.work_item import WorkItem

    return WorkItem(**fields)


@overload
def session_supports(session: object, kind: Literal["closer"], /) -> TypeIs[CloserLike]: ...
@overload
def session_supports(session: object, kind: Literal["inspector"], /) -> TypeIs[InspectorLike]: ...
@overload
def session_supports(session: object, kind: Literal["messenger"], /) -> TypeIs[MessengerLike]: ...
@overload
def session_supports(session: object, kind: Literal["restarter"], /) -> TypeIs[RestarterLike]: ...
def session_supports(session: object, kind: SessionKind, /) -> bool:
    """Whether *session* implements the named `fr_dispatch` session protocol (R1)."""
    from fr_dispatch import protocols

    wanted = {
        "closer": protocols.SessionCloser,
        "inspector": protocols.SessionInspector,
        "messenger": protocols.SessionMessenger,
        "restarter": protocols.SessionRestarter,
    }[kind]
    return isinstance(session, wanted)


def command_ports() -> DriverPorts:
    """The driver's ports, wired to this module's names (the composition root, R2). Every
    field looks its name up here when it is called, so a test that patches
    `triage_batch_cmd.<name>` reaches the driver before or after it is built."""
    return DriverPorts(
        make_client=_late("make_client"),
        make_checkout=_late("make_checkout"),
        open_checkout=_late("_open_checkout"),
        checkout_refusal=_late("_checkout_refusal"),
        load_runner=_late("load_runner"),
        work_item=_late("work_item"),
        session_supports=cast("SessionSupports", _late("session_supports")),  # overloaded TypeIs
        probe=_late("_probe"),
        probe_forge=_late("_probe_forge"),
        read_comments=_late("_read_comments"),
        live_head_prs=_late("_live_head_prs"),
        pr_branches=_late("pr_branches"),
        patch_id_reader=_late("patch_id_reader"),
        read_repo=_late("read_repo"),
        now=_late("_now"),
        now_after=_late("_now_after"),
        save=_late("_save"),
        write=_late("_write"),
        load_state=_late("_load_state"),
        fetch_now=_late("fetch_now"),
        push_now=_late("push_now"),
        queue_writer=_late("queue_writer"),
        event_writer=_late("event_writer"),
        save_marker=_late("_save_marker"),
        recollect=_late("recollect"),
        installed_version=_late("_installed_version"),
        claim_env=_late("claim_env"),
        ci_none_at=_late("ci_none_at"),
        dispatch_batch=_late("dispatch_batch"),
        drive_pass=_late("drive_pass"),
        plan_paced_pass=_late("plan_paced_pass"),
        act_loose=_late("act_loose"),
        loose_ledgers=_late("loose_ledgers"),
        probe_item=_late("probe_item"),
        try_load=_late("try_load"),
        write_board=_late("triage_kanban_cmd", "write_board"),
        publish=_late("triage_kanban_cmd", "publish"),
        one_line=_late("triage_kanban_cmd", "one_line"),
        write_backlog=_late("triage_cmd", "write_backlog"),
        write_origins=_page("triage_origins_cmd", "write_origins"),
        write_architecture=_page("triage_architecture_cmd", "write_architecture"),
        write_history=_page("triage_history_cmd", "write_history"),
        say=_late("_say"),
        emit=_late("_emit"),
        log=_late("_log"),
        err_console=_late("err_console", "print"),
        fail=_late("_fail"),
        capture_console=_late("console", "capture"),
    )


def build_driver(
    scope: Scope,
    target: Path,
    *,
    batch_ids: list[str] | None,
    checkout: list[str] | None,
    max_inflight: int,
    yes: bool,
    workspace_prefix: str = DEFAULT_WORKSPACE_PREFIX,
    keep_sessions: bool = False,
    scope_args: list[str] | None = None,
    adapter: Driver = HOST,
    statuses: Any = None,
    lease: LeaseTerms | None = None,
    single_pass: SinglePass | None = None,
) -> WaveDriver:
    """The one `WaveDriver` both adapters run (cloud-triage R10, R13): the batches to drive,
    their clones, and the adapter, lease and statuses of where it runs."""
    path = target / "judgements.yaml"
    try:
        known = load_judgements(path).batches if path.exists() else []
    except TriageError as exc:
        _fail(str(exc))
    chosen = _chosen(command_ports(), known, batch_ids) if known else []
    facts_path = target / "facts.json"
    try:
        facts = _previous_facts(facts_path, scope)  # unusable facts count as absent
        # a batch whose repo left the scope is driven no more: no clone is asked for it
        names = {_batch_slug(scope, b.repo_name) for b in chosen if not _left(b, facts)}
        checkouts = checkout_map(checkout, scope, names)
    except TriageError as exc:
        _fail(str(exc))
    return WaveDriver(
        scope,
        target,
        named=batch_ids,
        checkouts=checkouts,
        max_inflight=max_inflight,
        yes=yes,
        workspace_prefix=workspace_prefix,
        keep_sessions=keep_sessions,
        scope_args=scope_args,
        driver=adapter,
        statuses=statuses,
        lease=lease,
        single_pass=single_pass,
        ports=command_ports(),
    )


def one_pass(driver: WaveDriver, *, lease_taken: bool = False) -> tuple[bool, Summary, list[str]]:
    """THE pass, the host loop's body and the cloud driver's every wake alike (cloud-triage
    R12, R13): with --yes, fetch the state ref and renew the lease (pushed), run the pass
    (`WaveDriver.run_pass`: collect, plan with `batch_drive.drive_pass`, act), then record the
    pass on the lease and push the state. Whether it acted, the summary, the blocked ids."""
    if driver.yes and not lease_taken:  # the cloud pass took it before its self-update
        driver.take_lease()
    result = driver.run_pass()
    if driver.yes:
        driver.save_pass()
    return result


def pass_exit(driver: WaveDriver, acted: bool, summary: Summary) -> int:
    """The exit code of one acting pass (`--once`, `drive pass`): 1 a forge write failed,
    0 it acted or everything is done, 3 nothing to do but wait."""
    if driver.failed_write:
        return 1
    return 0 if acted or summary.done else 3


@batch_app.command("drive")
def batch_drive_command(
    batch_ids: Annotated[
        list[str] | None,
        typer.Argument(help="Batches to drive; default: every batch with a wave (else all)."),
    ] = None,
    once: Annotated[bool, typer.Option("--once", help="One pass, then exit (0, 3 or 2).")] = False,
    max_inflight: Annotated[
        int,
        typer.Option("--max-inflight", min=1, help="Batches dispatched and unmerged at once."),
    ] = DEFAULT_MAX_INFLIGHT,
    interval: Annotated[
        int, typer.Option("--interval", min=1, help="Seconds between passes in loop mode.")
    ] = DEFAULT_INTERVAL,
    checkout: DriveCheckoutOpt = None,
    workspace_prefix: Annotated[
        str,
        typer.Option(
            "--workspace-prefix",
            help="Prefix of the runner workspace each wave's sessions open in "
            "(`<prefix>-wave-<n>`).",
        ),
    ] = DEFAULT_WORKSPACE_PREFIX,
    keep_sessions: Annotated[
        bool,
        typer.Option(
            "--keep-sessions",
            help="Leave a finished batch's batch and close-out sessions open.",
        ),
    ] = False,
    yes: Annotated[
        bool, typer.Option("--yes", help="Act; without it, print one pass's plan and exit.")
    ] = False,
    quota_floor: QuotaFloorOpt = None,
    single_pass: Annotated[
        bool,
        typer.Option(
            "--single-pass",
            help="With --once --yes: one pass that dispatches is deliberate (it leaves no "
            "driver behind).",
        ),
    ] = False,
    supervise: Annotated[
        bool,
        typer.Option(
            "--supervise",
            help="With --yes, loop mode: run the driver as a child this process restarts "
            "when it crashes, and stops with its caller (it never detaches).",
        ),
    ] = False,
    supervised_by: Annotated[int | None, typer.Option("--supervised-by", hidden=True)] = None,
    repo: RepoOpt = None,
    org: OrgOpt = None,
    dir_override: DirOpt = None,
    workspace: WorkspaceOpt = None,
) -> None:
    """Drive batches to completion: merge what is ready, close out what merged,
    dispatch what may start (wave order, then merge order, then id).

    Exit codes: 0 acted or everything is done; 3 nothing to do while work remains;
    2 a refusal (a runner's preflight included); 1 a forge write failed.
    """
    if not workspace_prefix.strip():
        _fail("--workspace-prefix must not be blank")
    if single_pass and not once:
        _fail("--single-pass only applies to --once: a looping driver is not a single pass")
    if supervise and once:
        _fail("--supervise runs a looping driver: it cannot be combined with --once")
    if supervise and not yes:
        _fail("--supervise acts: add --yes (without it the driver only prints one pass's plan)")
    if supervise and supervised_by is not None:
        _fail("--supervise and --supervised-by are exclusive: the second is the child's")
    scope = _scope(repo, org)
    target = resolve_state_dir(scope, dir_override, workspace)
    if supervise:
        _supervise_drive(scope, target, repo=repo, org=org, dir_override=dir_override,
                         workspace=workspace, batch_ids=batch_ids, max_inflight=max_inflight,
                         interval=interval, workspace_prefix=workspace_prefix,
                         keep_sessions=keep_sessions, checkout=checkout,
                         quota_floor=quota_floor)  # fmt: skip
    pacer = make_pacer(target, quota_floor=quota_floor, interval_s=interval)  # refuses a bad floor
    guard: SinglePass | None = None
    if once and yes:
        command = loop_command(
            batch_ids=batch_ids,
            scope=scope,
            scope_args=triage_kanban_cmd.scope_args(repo, org, dir_override, workspace),
            max_inflight=max_inflight,
            interval=interval,
            workspace_prefix=workspace_prefix,
            keep_sessions=keep_sessions,
            checkout=checkout,
            toplevel=_default_toplevel()
            if scope.kind == "repo" and not _names_repo(checkout, scope.target)
            else None,
        )
        guard = SinglePass(single_pass_notice(command), allowed=single_pass)
    driver = build_driver(
        scope,
        target,
        batch_ids=batch_ids,
        checkout=checkout,
        max_inflight=max_inflight,
        yes=yes,
        workspace_prefix=workspace_prefix,
        keep_sessions=keep_sessions,
        scope_args=triage_kanban_cmd.scope_args(repo, org, dir_override, workspace),
        lease=_host_lease(scope, target, interval) if yes else None,
        single_pass=guard,
    )
    _run_driver(driver, scope=scope, target=target, dir_override=dir_override, once=once,
                yes=yes, interval=interval, pacer=pacer,
                supervised_by=supervised_by)  # fmt: skip

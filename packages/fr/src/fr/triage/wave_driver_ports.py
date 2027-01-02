"""The wave driver's ports: every effect it takes from the command layer (spec
2026-11-28-arch-triage-ports R1).

`DriverPorts` is one frozen record of callables. The command module builds it
(`fr.commands.triage_batch_cmd.command_ports`, the composition root, R2); a test may
build one of fakes. The driver reads every command-layer name, console and
`fr_dispatch` object through it, so this module, like the driver code that moves into
`fr/triage`, imports no command module, no `fr_dispatch` and no `typer` (R8).

A field whose function takes keyword arguments is typed `Callable[..., <return>]`: a
`Callable` cannot spell keywords. A work item is typed `Any`: its type is `fr_dispatch`'s
`WorkItem`, which this module may not import. A page writer returns the command layer's
`PageWritten`, read here as `Any`. The session protocols are structural copies of the
methods the driver calls (`CloserLike` and the rest), and `session_supports` narrows a
runner to the one it asked about with `TypeIs`, so a session method called after a yes is
type-checked, and two checks in one condition narrow to both.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping, Sequence
from contextlib import AbstractContextManager
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from types import MappingProxyType
from typing import TYPE_CHECKING, Any, Literal, NoReturn, Protocol, TypeIs, overload

if TYPE_CHECKING:
    from fr.artifacts.view import ArtifactView
    from fr.ghclient import BaseRules, GhClient
    from fr.git_policy.writer import RemoteWriteGate
    from fr.placement.pushlog import PushLog
    from fr.settings.remote import RepoPolicy
    from fr.triage.activity import Item, Seen
    from fr.triage.approval import ApprovalVerdict, DriverVerdicts, EventWriter, PatchIdOf
    from fr.triage.architecture import Measurement
    from fr.triage.baseline import Baseline, Unknown
    from fr.triage.batch import BatchStage, Obligations
    from fr.triage.batch_drive import IdleSession, Pass, Snapshot, Summary
    from fr.triage.batch_drive_types import Action, Admitted, LivePr, LooseLedger
    from fr.triage.batch_merge import MergeConflictError, MergeContext, MergeStopError
    from fr.triage.ci_rerun import RerunMemo
    from fr.triage.claim_sync import ClaimEnv, SyncResult
    from fr.triage.code_identity import CodeIdentity, IdentityUnread
    from fr.triage.driver import Driver
    from fr.triage.gated_merged import Typed
    from fr.triage.gitseam import Checkout, GitError
    from fr.triage.label_trust import TrustReader
    from fr.triage.ledger import LedgerRead
    from fr.triage.model import (
        BaselineRecord,
        Batch,
        CloseoutEvent,
        CursorAnswer,
        Facts,
        Judgements,
        Launch,
        PullRequest,
        QueueRecord,
        Scope,
    )
    from fr.triage.pacing import Pacer
    from fr.triage.prerequisites import StartProof
    from fr.triage.probe import PassPlan
    from fr.triage.queue_authority import QueueAuthority
    from fr.triage.queue_comment import CommentBook
    from fr.triage.queue_exec import QueueExecutor, QueueWriter
    from fr.triage.quota import Pace
    from fr.triage.recovery_tests import PolicyUnreadError
    from fr.triage.session_watch import SessionWatch
    from fr.triage.wave_driver_reach import DefaultBranchUnknown, LeaseTerms, SinglePass
    from fr.triage.wave_queue import QueueAction, QueuePlan
    from fr.verification.lifecycle import Lifecycle

SessionKind = Literal["closer", "inspector", "messenger", "restarter", "presenter"]


class RunnerLike(Protocol):
    """The runner methods the driver calls on every runner; a work item is `Any` here,
    because the runner's own type for it lives in `fr_dispatch`. The session methods
    are called only after `DriverPorts.session_supports` answered yes, which narrows the
    runner to `CloserLike`, `InspectorLike`, `MessengerLike`, `RestarterLike` or
    `PresenterLike`."""

    name: str

    def preflight(self, items: Sequence[Any]) -> str | None: ...

    def existing_dispatches(self, items: Sequence[Any]) -> set[str]: ...

    def can_dispatch(self, item: Any) -> bool: ...

    def dispatch(self, item: Any) -> str | None: ...


class CloserLike(Protocol):
    """`fr_dispatch.protocols.SessionCloser`, as the driver calls it."""

    def close(self, item: Any) -> object: ...


class InspectorLike(Protocol):
    """`fr_dispatch.protocols.SessionInspector`, as the driver calls it."""

    def session_statuses(self, items: Sequence[Any]) -> Mapping[str, str]: ...


class MessengerLike(Protocol):
    """`fr_dispatch.protocols.SessionMessenger`, as the driver calls it."""

    def message(self, item: Any, text: str) -> None: ...


class RestarterLike(Protocol):
    """`fr_dispatch.protocols.SessionRestarter`, as the driver calls it."""

    def restart_idle(self, *, exclude: Sequence[str] = ()) -> Any: ...


class PresenterLike(Protocol):
    """`fr_dispatch.protocols.SessionPresenter`, as the driver calls it: each item's
    `SessionView` (visible, handle, tab, space, reason, warnings) by item id."""

    def show_sessions(self, items: Sequence[Any]) -> Mapping[str, Any]: ...


class WrittenPage(Protocol):
    """What the Operations writer returns (`triage_kanban_cmd.Written`): the page, and the
    function that renders the copy `publish` hands out (spec 2027-01-batch-wave-operations
    R20)."""

    @property
    def path(self) -> Path: ...
    @property
    def copy(self) -> Callable[[], str]: ...


class SessionSupports(Protocol):
    """Whether a session object implements the named `fr_dispatch` protocol; a yes
    narrows it to that protocol's structural copy above."""

    @overload
    def __call__(self, session: object, kind: Literal["closer"], /) -> TypeIs[CloserLike]: ...
    @overload
    def __call__(self, session: object, kind: Literal["inspector"], /) -> TypeIs[InspectorLike]: ...
    @overload
    def __call__(self, session: object, kind: Literal["messenger"], /) -> TypeIs[MessengerLike]: ...
    @overload
    def __call__(self, session: object, kind: Literal["restarter"], /) -> TypeIs[RestarterLike]: ...
    @overload
    def __call__(self, session: object, kind: Literal["presenter"], /) -> TypeIs[PresenterLike]: ...
    def __call__(self, session: object, kind: SessionKind, /) -> bool: ...


class DriverState(Protocol):
    """What the driver's section mixins share (R4): the fields and methods one mixin reads
    from `self` and defines elsewhere, so mypy checks each mixin on its own. A mixin
    subclasses it; the driver class defines every member."""

    ports: DriverPorts
    scope: Scope
    target: Path
    scope_args: list[str]
    adapter: Driver
    failed_write: bool
    reported: set[str]
    _cap_refused: Literal["", "warn", "held"] = ""  # what a start the executor refused reads as
    named: list[str] | None
    yes: bool
    max_inflight: int
    max_workers: int | None
    _label_seen: set[str]
    _substituted: set[str]
    _pass_workers: Mapping[str, str] | None = None
    _rehomed: dict[str, datetime]  # item id -> when this driver re-homed it
    _rehomed_now: frozenset[str] = frozenset()  # per pass: the batches `_drift` re-homed
    _failed_before: Mapping[str, datetime] = MappingProxyType({})  # per pass: failed starts
    workspace_prefix: str
    keep_sessions: bool
    checkout_paths: dict[str, Path]
    single_pass: SinglePass | None
    planned_dispatch: bool
    statuses: Any
    lease: LeaseTerms | None
    method_override: str | None
    warned: set[str]
    _first_seen: dict[str, datetime]
    _placement_memo: dict[str, str]
    _release_tries: dict[str, int]
    _queue_again: set[str]
    _policy_refused: set[str]
    _hold_again: dict[str, str]
    _gates_unread: set[str]
    _ci: dict[str, bool]
    _ci_unread: dict[str, str]
    _rules: dict[str, BaseRules]
    _unknown_said: set[str]
    _clients: dict[str, GhClient]
    _rerun_memo: RerunMemo
    _policies: dict[str, RepoPolicy]
    _checkouts: dict[str, Checkout]
    _runners: dict[str, RunnerLike]
    _unloadable: set[str]
    _probes: dict[str, tuple[RunnerLike, Any]]
    _merge: dict[str, MergeContext]
    _allowed: dict[str, dict[str, Any]]
    _method_source: dict[str, str]
    _ctx_checked: set[str]
    _ctx_held: dict[str, DefaultBranchUnknown]
    _under_ask: dict[str, str | None]  # per pass: repo -> why it is held under ask (R8)
    _unfinished: frozenset[str] | None = None
    _clone_unread: dict[str, str]
    _cursors: dict[tuple[str, str], CursorAnswer]
    _views: dict[str, ArtifactView]
    _ledger_rows: dict[tuple[str, str, str], LedgerRead]
    _push_logs: dict[tuple[str, str], PushLog]  # per pass: (repo, branch) -> its push log
    _found_baselines: dict[tuple[str, int], BaselineRecord]  # per pass: (repo, PR) -> found
    _merged_prs: dict[tuple[str, int], tuple[str, str, str, str]]  # -> head, merge, branch, repo
    _landings: dict[tuple[str, int], Mapping[str, Any]]  # (repo, PR) -> its merged answer
    _patch_ids: dict[str, PatchIdOf]
    _told: DriverVerdicts
    _approved_now: set[tuple[str, str]]
    _fetched: set[str]
    _fetch_failed: dict[str, Any]

    # A field a mixin assigns carries a default here: with an explicit protocol base, mypy
    # would otherwise infer its type from the mixin's first assignment (#1520 step 4). The
    # driver's __init__ sets every one, so the defaults are never read. A default is
    # immutable (a tuple, a read-only mapping), so a driver built without __init__ shares no
    # mutable state between instances.
    _single_pass_warned: bool
    leased: bool
    board_failures: set[str]
    page_failures: dict[str, set[str]]
    _measured: Measurement | None = None
    _clone_probed: bool = False
    _pages_clone: Checkout | None = None
    _memory_read: bool = False
    _baselined: bool
    _owed: bool
    _paged_unfinished: frozenset[str] | None = None
    read_failures: set[str]
    _unstarted: set[str]
    _conflicts: dict[str, list[tuple[str, tuple[str, ...]]]]
    _restart: dict[str, Any]
    _pass_started: datetime
    _queue_warned: dict[str, set[tuple[str, str]]]
    _tabs_said: dict[str, set[str]]
    queue_only: bool
    _queue_admitted: dict[str, Admitted]
    last_queues: list[QueuePlan]
    last_pass: Pass | None = None
    _queue_live: Mapping[str, LivePr] = MappingProxyType({})
    _comment_books: dict[str, CommentBook]
    _queue_needs: dict[str, list[str]]
    _observed_last: bool = False
    _waiting_said: set[tuple[str, int, str]]
    _trust: dict[str, TrustReader]  # per pass: who added a label (release-app-hardening-2 R1)
    _after_lines: Sequence[str] = ()
    _unread: dict[str, str]
    _left_out: dict[str, str]
    restart_to: RestartCause | None = None
    start_code: CodeIdentity | None = None
    _claims: ClaimEnv | None
    _held_now: dict[str, str]
    publish_failures: set[str]
    held_by: tuple[tuple[str, tuple[str, ...]], ...]
    _claim_done: SyncResult
    fr_release: str | None
    pacer: Pacer | None
    pace: Pace | None
    watch: SessionWatch | None
    _probed: dict[tuple[str, int, str, str, tuple[str, ...], bool], list[str]]

    def _append(self, judgements: Judgements, facts: Facts, batch: Batch, event: Any) -> Batch: ...

    def _queue_hand_back(self, action: QueueAction, facts: Facts, repo: str) -> str: ...

    def _queue_hand_back_did(
        self, action: QueueAction, facts: Facts, repo: str
    ) -> tuple[str, bool]: ...

    def _launch(self, facts: Facts, batch: Batch, repo: str) -> Launch: ...

    def _ctx_or_hold(self, facts: Facts, repo: str) -> MergeContext | None: ...

    def group_of(self, batch: Batch) -> str: ...

    def _offer(
        self, name: str, target: Any, brief: str, batch: Batch
    ) -> tuple[str | None, str]: ...

    def runner(self, name: str) -> RunnerLike: ...

    def _start_fresh(self, name: str, item: Any) -> tuple[str, bool]: ...

    def checkout(self, repo: str) -> Checkout: ...

    def unattended_hold(self, repo: str) -> str | None: ...

    def client(self, facts: Facts, repo: str) -> GhClient: ...

    def trust(self, facts: Facts, repo: str) -> TrustReader: ...

    def pr_lifecycle(self, facts: Facts, repo: str, number: int) -> Lifecycle: ...

    def _landing(
        self, facts: Facts, judgements: Judgements, checkout: Checkout, pr: PullRequest
    ) -> Baseline | Unknown: ...

    def _keep_baselines(self, facts: Facts, judgements: Judgements) -> None: ...

    def _push_log(self, facts: Facts, repo: str, view: ArtifactView) -> PushLog: ...

    def _marker_ignored(self, repo: str, number: int) -> Callable[[str], None]: ...

    def path_of(self, repo: str) -> Path | None: ...

    def view_of_repo(self, repo: str) -> ArtifactView | None: ...

    def _try_runner(
        self, name: str, consequence: str = "its sessions are not closed"
    ) -> RunnerLike | None: ...

    def _default_branch(self, repo: str) -> str: ...

    def _hand_closeout(self, facts: Facts, repo: str, batch: Batch) -> LivePr | None: ...

    def _fetched_reader(self, repo: str) -> Checkout: ...

    def _landing_view(self, facts: Facts) -> Callable[[str, int], Mapping[str, Any]]: ...

    def _proof_clone(self, repo: str) -> Checkout: ...

    def _continuing(self, repo: str, branch: str) -> str | None: ...

    def _kept_sessions(self, snap: Snapshot) -> list[str]: ...

    def _proofs(
        self, facts: Facts, batches: Sequence[Batch], chosen: Sequence[Batch],
        stages: Mapping[str, str], labels: Mapping[str, tuple[str, ...] | None],
        lifecycle: Mapping[str, Obligations],
    ) -> dict[str, StartProof]: ...  # fmt: skip

    def _cancelled_only(self, client: GhClient, repo: str, pr: LivePr, handed: bool) -> LivePr: ...

    def _fetch_once(self, repo: str, checkout: Checkout) -> None: ...

    def _tell(
        self, judged: Mapping[tuple[str, str], ApprovalVerdict],
        prs: Mapping[tuple[str, str], PullRequest], unread: set[str], now: datetime,
    ) -> dict[tuple[str, str], ApprovalVerdict]: ...  # fmt: skip
    def _live_patch_ids(
        self, facts: Facts, repo: str, view: dict[str, Any]
    ) -> PatchIdOf | None: ...

    def _reader(self, repo: str) -> Checkout: ...

    def _ci_none(self, repo: str) -> bool: ...

    def _archived(self, repo: str, merge_commit: str, branch: str | None = None) -> bool | None: ...

    def _placement_of(self, repo: str) -> str: ...

    def _final_envs(
        self, repos: set[str], skip: Mapping[str, str] | None = None
    ) -> tuple[dict[str, Mapping[str, bool] | None], dict[str, str]]: ...

    def _final_since(
        self, repos: set[str], skip: Mapping[str, str] | None = None
    ) -> tuple[dict[str, str | None], dict[str, str]]: ...

    def _gate_typed(self, facts: Facts) -> Typed: ...

    def _quiet(self, repo: str) -> bool: ...

    def _quiet_inputs_moved(self, repo: str, batch: Batch) -> bool: ...

    def _released(self, repo: str, merge_commit: str) -> bool | None: ...

    def _archive_prs(
        self, facts: Facts, repo: str, batch: Batch, event: CloseoutEvent
    ) -> list[LivePr]: ...

    def _existing(
        self, facts: Facts, closing: list[Batch], repos: dict[str, str], *, soft: bool = False
    ) -> tuple[frozenset[str], frozenset[str]]: ...

    def _sessions(
        self, facts: Facts, finished: list[Batch], repos: dict[str, str]
    ) -> frozenset[str]: ...

    def _idle(
        self,
        facts: Facts,
        chosen: list[Batch],
        repos: dict[str, str],
        stages: dict[str, BatchStage],
        archives: dict[str, tuple[LivePr, ...]],
        now: datetime,
    ) -> tuple[IdleSession, ...]: ...

    def _batch_sessions(
        self, facts: Facts, chosen: list[Batch], repos: dict[str, str], live: Mapping[str, LivePr]
    ) -> dict[str, str]: ...

    def _session_target(self, facts: Facts, batch: Batch, repo: str) -> tuple[str | None, Any]: ...

    def _report_once(self, key: str, message: str) -> bool: ...

    def _wave_queue_reads(
        self, facts: Facts, judgements: Judgements, repos: Mapping[str, str], skip: Iterable[str]
    ) -> dict[str, Any]: ...

    def _enforcement_reads(
        self, facts: Facts, queue: Iterable[Any], repos: Mapping[str, str], skip: Iterable[str]
    ) -> dict[str, Any]: ...

    def _placements(self, repos: Mapping[str, str], skip: Iterable[str]) -> dict[str, str]: ...

    def _ops_pre_reads(
        self,
        facts: Facts,
        judgements: Judgements,
        repos: Mapping[str, str],
        queue: Iterable[Any],
        live: Mapping[str, LivePr],
        skip: Iterable[str],
    ) -> frozenset[str]: ...

    def _stopped_line(
        self, batch: Batch, action: Action, exc: MergeStopError | GitError, *, failed: bool = True
    ) -> str: ...

    def _once(self, key: str, line: str, *, again: str = "") -> str: ...

    def _drift(self, facts: Facts, snap: Snapshot) -> frozenset[str]: ...

    def _read_workers(self, facts: Facts, judgements: Judgements) -> dict[str, str]: ...

    def _wake_repos(self) -> frozenset[str]: ...

    def _rehome_pending(self, name: str, item_id: str) -> bool: ...

    def _failed_starts(self, facts: Facts, judgements: Judgements) -> Mapping[str, datetime]: ...

    def _slots_begin(self, plan: Pass, rehomed: Iterable[str]) -> None: ...

    def _not_started(self, batch_id: str) -> None: ...

    def _substitute(self, action: Action, facts: Facts) -> Action: ...

    def _start(
        self, action: Action, facts: Facts, judgements: Judgements, batch: Batch, repo: str
    ) -> tuple[str, bool]: ...

    def _slot_counts(self, plan: Pass) -> str: ...

    def _record_limits(self) -> None: ...

    def _archive_conflict(
        self, action: Action, facts: Facts, judgements: Judgements, batch: Batch, repo: str
    ) -> tuple[str, bool]: ...

    def _close_out_fr(
        self, action: Action, facts: Facts, judgements: Judgements, batch: Batch, repo: str
    ) -> tuple[str, bool]: ...

    def _queue_executor(self, facts: Facts, repo: str) -> QueueExecutor | None: ...

    def _unread_repos(self, facts: Facts, carried: Iterable[str]) -> set[str]: ...

    def _settled(
        self, plan: Pass, judgements: Judgements, left: Mapping[str, str], unread: set[str]
    ) -> tuple[Summary, set[str], list[str]]: ...

    def _record_pass(
        self, paced: PassPlan | None, summary: Summary, releasing: set[str], unread: set[str]
    ) -> None: ...

    def _queue_comments(self, facts: Facts, qplan: QueuePlan) -> list[str]: ...

    def _queue_records(self, judgements: Judgements, repo: str) -> list[QueueRecord]: ...

    def _queue_record(self, judgements: Judgements, repo: str) -> QueueRecord | None: ...

    def _queue_resume(self, facts: Facts, judgements: Judgements, skip: Iterable[str]) -> bool: ...

    def _queue_gate(self, qplan: QueuePlan, facts: Facts) -> QueuePlan: ...

    def _dispatch_failed(self, batch: Batch, message: str, cause: BaseException | None) -> str: ...

    def cursor_at(self, pr: PullRequest) -> CursorAnswer: ...

    def policy(self, facts: Facts, repo: str) -> RepoPolicy | str: ...

    def forge_off(self, facts: Facts, repo: str, *kinds: str) -> str | None: ...

    def ledger_off(self, facts: Facts, repo: str, kind: str) -> str | None: ...

    def release_lease(self) -> None: ...

    def releasing_lease(self) -> AbstractContextManager[None]: ...

    def lease_check(self) -> None: ...

    def _base_rules(self, facts: Facts, repo: str) -> BaseRules: ...

    def _forget_fetches(self) -> None: ...

    def _patch_id_of(self, facts: Facts, repo: str) -> PatchIdOf: ...

    def _close_sessions(self, action: Action) -> str: ...

    def _conflict(
        self,
        exc: MergeConflictError,
        action: Action,
        facts: Facts,
        judgements: Judgements,
        batch: Batch,
        repo: str,
    ) -> tuple[str, bool]: ...

    def _probe_conflict(
        self, action: Action, facts: Facts, judgements: Judgements, batch: Batch, repo: str
    ) -> tuple[str, bool]: ...

    def _recover(self, action: Action, facts: Facts) -> tuple[str, bool]: ...

    def _policy_held(
        self, kind: str, batch_id: str, head: str, exc: PolicyUnreadError, *,
        detail: str = "", again: str = "",
    ) -> str: ...  # fmt: skip

    def _post_merge(
        self,
        facts: Facts,
        judgements: Judgements,
        batch: Batch,
        repo: str,
        also: Sequence[str] = (),
    ) -> tuple[str, bool]: ...

    def snapshot(
        self,
        facts: Facts,
        judgements: Judgements,
        now: datetime,
        carried: frozenset[str] = frozenset(),
        *,
        in_pass: bool = False,
    ) -> Snapshot: ...


@dataclass(frozen=True)
class RestartCause:
    """Why a host driver ends its loop to restart (spec 2026-11-30-batch-driver-resilience
    R3): *what* is the changed code, as `code_identity.changed` names it."""

    kind: Literal["post_merge", "newer-state"]
    what: str


@dataclass(frozen=True)
class DriverPorts:
    """The command-layer effects one wave driver run reads, in R1's five groups."""

    # -- forge, git and runner
    make_client: Callable[[str], GhClient]
    make_checkout: Callable[[Path | None], Checkout]
    open_checkout: Callable[[Path | None, str], Checkout]
    checkout_refusal: Callable[[Path | None, str], str | None]
    fresh_config: Callable[..., str]  # the §3.I freshness rule, as the command layer wires it
    load_runner: Callable[[str], RunnerLike]  # a `fr_dispatch` Runner
    work_item: Callable[..., Any]  # builds a `fr_dispatch` WorkItem from its fields
    session_supports: SessionSupports
    probe: Callable[[str, Batch, Launch], Any]  # the work item a dispatch's probe reads
    probe_forge: Callable[[], Any]
    read_comments: Callable[[Any, str, int], list[dict[str, Any]]]
    live_head_prs: Callable[[GhClient, str, str, frozenset[str]], list[LivePr]]
    pr_branches: Callable[[Facts, str], dict[int, str]]
    patch_id_reader: Callable[[Checkout, Mapping[int, str]], PatchIdOf]
    read_repo: Callable[[Action, Mapping[str, str], ClaimEnv | None], str | None]
    remote_gate: Callable[[Path], RemoteWriteGate]  # a checkout's git.push/git.pr gate (R5)

    # -- the clock
    now: Callable[[], datetime]
    now_after: Callable[[Batch], datetime]

    # -- state and sync
    save: Callable[..., None]
    write: Callable[..., None]
    load_state: Callable[..., tuple[Path, Facts, Judgements]]
    fetch_now: Callable[..., str | None]
    push_now: Callable[..., str | None]
    release_now: Callable[..., tuple[str, str]]
    queue_writer: Callable[[Path, str, str], QueueWriter]
    save_baselines: Callable[..., Any]  # `fr.triage.batch.save_baselines`
    event_writer: Callable[..., EventWriter]
    recollect: Callable[..., Mapping[str, tuple[str, ...]]]
    installed_code: Callable[[], CodeIdentity | IdentityUnread | None]
    claim_env: Callable[[Path, Facts], ClaimEnv]
    ci_none_at: Callable[[Checkout], bool]
    visibility_client: Callable[[], Any]  # the forge client that reads a repo's visibility (R6)
    authority: QueueAuthority  # who a queue request is from, and whether that is an operator

    # -- work the driver starts
    drive_pass: Callable[[Snapshot], Pass]
    plan_paced_pass: Callable[..., PassPlan]
    act_loose: Callable[[Any, Action, Facts], tuple[str, bool]]
    loose_ledgers: Callable[[Any, Facts, Judgements, Any], tuple[LooseLedger, ...]]
    probe_item: Callable[..., Any]
    try_load: Callable[..., tuple[RunnerLike | None, str]]
    # what a runner says of its sessions, as the watch and the pages read it (`activity.Reader`
    # over the runner): per item a `Seen`, or why it could not be read; raising fails them all
    observe: Callable[[Any, Sequence[Item]], Mapping[str, Seen | str]]
    write_board: Callable[..., WrittenPage]
    publish: Callable[[Scope, Path, Callable[[], str], set[str]], bool]
    one_line: Callable[[BaseException], str]
    write_overview: Callable[..., Any]
    write_origins: Callable[..., Any]
    write_architecture: Callable[..., Any]
    write_history: Callable[..., Any]
    # R8, R9 under quiet and stealth: the in-process close-out (`fr.closeout.close_out_here`,
    # a `CloseOut`, read as Any) and when its inputs on the placement ref last changed (a
    # read, no write; `fr.closeout.close_out_inputs_changed`, a datetime or None)
    close_out_here: Callable[..., Any]
    close_out_inputs_changed: Callable[..., Any]

    # -- output
    say: Callable[[str], None]
    emit: Callable[[str, str], None]
    log: Callable[[str, str], None]
    err_console: Callable[..., None]  # `err_console.print`
    console: Callable[..., None]  # `console.print`: the verbs' own output (#1520 step 5)
    fail: Callable[..., NoReturn]  # `triage_cmd.fail`: print the error and exit (R5)
    is_refusal: Callable[[BaseException], bool]  # a `typer.Exit`: the command layer's refusal (R5)
    capture_console: Callable[[], AbstractContextManager[Any]]  # `console.capture()`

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
from typing import TYPE_CHECKING, Any, Literal, NoReturn, Protocol, TypeIs, overload

if TYPE_CHECKING:
    from fr.ghclient import BaseRules, GhClient
    from fr.settings.remote import RepoPolicy
    from fr.triage.approval import ApprovalVerdict, EventWriter, PatchIdOf
    from fr.triage.batch import BatchStage
    from fr.triage.batch_drive import IdleSession, Pass, Snapshot
    from fr.triage.batch_drive_types import Action, LivePr, LooseLedger
    from fr.triage.batch_merge import MergeContext
    from fr.triage.claim_sync import ClaimEnv
    from fr.triage.driver import Driver
    from fr.triage.gitseam import Checkout
    from fr.triage.ledger import LedgerRead
    from fr.triage.model import Batch, CloseoutEvent, CursorAnswer, Facts, Judgements, Launch, Scope
    from fr.triage.probe import PassPlan
    from fr.triage.queue_exec import QueueWriter
    from fr.triage.wave_driver_reach import DefaultBranchUnknown, LeaseTerms, SinglePass

SessionKind = Literal["closer", "inspector", "messenger", "restarter"]


class RunnerLike(Protocol):
    """The runner methods the driver calls on every runner; a work item is `Any` here,
    because the runner's own type for it lives in `fr_dispatch`. The session methods
    are called only after `DriverPorts.session_supports` answered yes, which narrows the
    runner to `CloserLike`, `InspectorLike`, `MessengerLike` or `RestarterLike`."""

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
    _export_failures: int
    _export_refusals: int
    named: list[str] | None
    yes: bool
    max_inflight: int
    workspace_prefix: str
    keep_sessions: bool
    checkout_paths: dict[str, Path | None]
    single_pass: SinglePass | None
    planned_dispatch: bool
    statuses: Any
    lease: LeaseTerms | None
    method_override: str | None
    warned: set[str]
    _first_seen: dict[str, datetime]
    _ci: dict[str, bool]
    _rules: dict[str, BaseRules]
    _unknown_said: set[str]
    _clients: dict[str, GhClient]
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
    _unfinished: frozenset[str] | None
    _clone_unread: dict[str, str]
    _cursors: dict[tuple[str, str], CursorAnswer]
    _ledger_rows: dict[tuple[str, str, str], LedgerRead]
    _patch_ids: dict[str, PatchIdOf]
    _fetched: set[str]
    _fetch_failed: dict[str, Any]

    def _append(self, judgements: Judgements, facts: Facts, batch: Batch, event: Any) -> Batch: ...

    def _launch(self, facts: Facts, batch: Batch, repo: str) -> Launch: ...

    def _ctx_or_hold(self, facts: Facts, repo: str) -> MergeContext | None: ...

    def group_of(self, batch: Batch) -> str: ...

    def _offer(self, name: str, target: Any, brief: str) -> tuple[str | None, str]: ...

    def runner(self, name: str) -> RunnerLike: ...

    def _start_fresh(self, name: str, item: Any) -> tuple[str, bool]: ...

    def checkout(self, repo: str) -> Checkout: ...

    def client(self, facts: Facts, repo: str) -> GhClient: ...

    def path_of(self, repo: str) -> Path | None: ...

    def _try_runner(
        self, name: str, consequence: str = "its sessions are not closed"
    ) -> RunnerLike | None: ...

    def _default_branch(self, repo: str) -> str: ...

    def _export_config(self, facts: Facts) -> tuple[dict[str, str], frozenset[str]]: ...

    def _export_reads(
        self,
        facts: Facts,
        judgements: Judgements,
        repos: dict[str, str],
        finished: frozenset[str],
        export_path: dict[str, str],
    ) -> tuple[dict[tuple[str, str], LivePr], dict[str, tuple[LivePr, ...]]]: ...

    def _hand_closeout(self, facts: Facts, repo: str, batch: Batch) -> LivePr | None: ...

    def _fetched_reader(self, repo: str) -> Checkout: ...

    def _fetch_once(self, repo: str, checkout: Checkout) -> None: ...

    def _live_patch_ids(
        self, facts: Facts, repo: str, view: dict[str, Any]
    ) -> PatchIdOf | None: ...

    def _reader(self, repo: str) -> Checkout: ...

    def _ci_none(self, repo: str) -> bool: ...

    def _archived(self, repo: str, merge_commit: str) -> bool | None: ...

    def _released(self, repo: str, merge_commit: str) -> bool | None: ...

    def _archive_prs(
        self, facts: Facts, repo: str, batch: Batch, event: CloseoutEvent
    ) -> list[LivePr]: ...

    def _existing(
        self, facts: Facts, closing: list[Batch], repos: dict[str, str], *, soft: bool = False
    ) -> tuple[frozenset[str], frozenset[str]]: ...

    def _closeout_approval(
        self, facts: Facts, judgements: Judgements, repo: str, number: int, view: dict[str, Any]
    ) -> ApprovalVerdict: ...

    def _closeout_waits(self, due: Sequence[Batch], repos: Mapping[str, str]) -> dict[str, str]: ...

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

    def _report_once(self, key: str, message: str) -> bool: ...

    def _wave_queue_reads(
        self, facts: Facts, judgements: Judgements, repos: Mapping[str, str], skip: Iterable[str]
    ) -> dict[str, Any]: ...

    def _placements(self, repos: Mapping[str, str], skip: Iterable[str]) -> dict[str, str]: ...

    def _barrier_reads(
        self,
        facts: Facts,
        judgements: Judgements,
        repos: Mapping[str, str],
        queue: Iterable[Any],
        live: Mapping[str, LivePr],
        skip: Iterable[str],
    ) -> tuple[frozenset[str], dict[str, str]]: ...

    def _housekeeping_reads(
        self, facts: Facts, judgements: Judgements, repos: Mapping[str, str], skip: Iterable[str]
    ) -> dict[str, tuple[tuple[LivePr, datetime | None], ...]]: ...


@dataclass(frozen=True)
class DriverPorts:
    """The command-layer effects one wave driver run reads, in R1's five groups."""

    # -- forge, git and runner
    make_client: Callable[[str], GhClient]
    make_checkout: Callable[[Path | None], Checkout]
    open_checkout: Callable[[Path | None, str], Checkout]
    checkout_refusal: Callable[[Path | None, str], str | None]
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

    # -- the clock
    now: Callable[[], datetime]
    now_after: Callable[[Batch], datetime]

    # -- state and sync
    save: Callable[..., None]
    write: Callable[..., None]
    load_state: Callable[..., tuple[Path, Facts, Judgements]]
    fetch_now: Callable[..., str | None]
    push_now: Callable[..., str | None]
    queue_writer: Callable[[Path, str, str], QueueWriter]
    event_writer: Callable[..., EventWriter]
    save_marker: Callable[..., None]
    recollect: Callable[..., Mapping[str, tuple[str, ...]]]
    installed_version: Callable[[], str | None]
    claim_env: Callable[[Path, Facts], ClaimEnv]
    ci_none_at: Callable[[Checkout], bool]

    # -- work the driver starts
    dispatch_batch: Callable[..., None]
    drive_pass: Callable[[Snapshot], Pass]
    plan_paced_pass: Callable[..., PassPlan]
    act_loose: Callable[[Any, Action, Facts, int], tuple[str, bool, int]]
    loose_ledgers: Callable[[Any, Facts, Judgements, Any], tuple[LooseLedger, ...]]
    probe_item: Callable[..., Any]
    try_load: Callable[..., tuple[RunnerLike | None, str]]
    write_board: Callable[..., tuple[Path, int]]
    publish: Callable[[Scope, Path, Path, set[str]], None]
    one_line: Callable[[BaseException], str]
    write_backlog: Callable[..., Any]
    write_origins: Callable[..., Any]
    write_architecture: Callable[..., Any]
    write_history: Callable[..., Any]

    # -- output
    say: Callable[[str], None]
    emit: Callable[[str, str], None]
    log: Callable[[str, str], None]
    err_console: Callable[..., None]  # `err_console.print`
    fail: Callable[..., NoReturn]  # `triage_cmd.fail`: print the error and exit (R5)
    capture_console: Callable[[], AbstractContextManager[Any]]  # `console.capture()`

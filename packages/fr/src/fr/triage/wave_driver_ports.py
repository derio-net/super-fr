"""The wave driver's ports: every effect it takes from the command layer (spec
2026-11-28-arch-triage-ports R1).

`DriverPorts` is one frozen record of callables. The command module builds it
(`fr.commands.triage_batch_cmd.command_ports`, the composition root, R2); a test may
build one of fakes. The driver reads every command-layer name, console and
`fr_dispatch` object through it, so this module, like the driver code that moves into
`fr/triage`, imports no command module, no `fr_dispatch` and no `typer` (R8).

A field whose function takes keyword arguments is typed `Callable[..., <return>]`: a
`Callable` cannot spell keywords. A work item is the `object` `work_item` returns, and a
page writer returns the command layer's `PageWritten`, read here as `Any`.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from contextlib import AbstractContextManager
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal, Protocol, TypeGuard

if TYPE_CHECKING:
    from fr.ghclient import GhClient
    from fr.triage.approval import EventWriter, PatchIdOf
    from fr.triage.batch_drive import Pass, Snapshot
    from fr.triage.batch_drive_types import Action, LivePr, LooseLedger
    from fr.triage.claim_sync import ClaimEnv
    from fr.triage.gitseam import Checkout
    from fr.triage.model import Batch, Facts, Judgements, Launch, Scope
    from fr.triage.probe import PassPlan
    from fr.triage.queue_exec import QueueWriter

SessionKind = Literal["closer", "inspector", "messenger", "restarter"]


class RunnerLike(Protocol):
    """The runner methods the driver calls on every runner; a work item is `Any` here,
    because the runner's own type for it lives in `fr_dispatch`. The session methods
    (`close`, `session_statuses`, `message`, `restart_idle`) are called only after
    `DriverPorts.session_supports` answered yes."""

    name: str

    def preflight(self, items: Sequence[Any]) -> str | None: ...

    def existing_dispatches(self, items: Sequence[Any]) -> set[str]: ...

    def can_dispatch(self, item: Any) -> bool: ...

    def dispatch(self, item: Any) -> str | None: ...


class DriverState(Protocol):
    """What the driver's section mixins share (R4). A placeholder until the mixins exist
    (the plan's phase 2): it declares the ports alone."""

    ports: DriverPorts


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
    # whether a session object implements the named protocol; a yes makes its methods callable
    session_supports: Callable[[object, SessionKind], TypeGuard[Any]]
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
    capture_console: Callable[[], AbstractContextManager[Any]]  # `console.capture()`

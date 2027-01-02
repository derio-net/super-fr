"""`fr triage operations` and `fr triage batch focus` — the board's only contact with
`fr_dispatch` (spec 2026-10-05-triage-batch-board §E; R1, R7, R8).

This module is `fr`'s third sanctioned soft point into `fr_dispatch`
(`tests/unit/test_import_direction.py` `_SOFT_POINTS`): every such import sits
inside a function, behind `importlib.util.find_spec("fr_dispatch")`. It imports
from `triage_cmd` and `fr.triage.*` only, never from `triage_batch_cmd`, so the
import between the two stays one-way.

Exit codes: 0 focused or written; 2 a refusal, always one line. Reading session
statuses never refuses: whatever goes wrong is `unknown` plus one page note (R7).
"""

from __future__ import annotations

import functools
import importlib.util
import tempfile
import time
import webbrowser
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, Any, NamedTuple, cast, get_args

import typer
from rich.markup import escape
from rich.text import Text

from fr.artifacts.atomic import write_text_atomic
from fr.commands.triage_cmd import (
    DirOpt,
    OrgOpt,
    QuotaFloorOpt,
    RepoOpt,
    WorkspaceOpt,
    _load_state,
    _scope,
    batch_app,
    collect_into,
    console,
    drive_lock_dir,
    err_console,
    make_forge,
    make_pacer,
    plan_paced_pass,
    rate_limit_reason,
    resolve_state_dir,
    triage_app,
    warn_nav,
)
from fr.commands.triage_cmd import fail as _fail
from fr.triage import activity, drive_limits, dwell, gitseam, pacing_state, page_notes
from fr.triage.batch import (
    batch_item_id,
    batch_repo,
    batch_workflow,
    derive_batch_stage,
    last_dispatch,
)
from fr.triage.batch_drive import (
    DEFAULT_WORKSPACE_PREFIX,
    closeout_event,
    closeout_item_id,
    event_item_id,
    wave_group,
)
from fr.triage.board_reads import BoardReads, read_board
from fr.triage.check import clearing_rule
from fr.triage.ci_none import ci_none_at
from fr.triage.ci_rerun import RerunMemo
from fr.triage.components import (
    forward_legacy,
    page,
    pages_present,
    published_name,
    refresh_navs,
    remove_legacy,
    skew_banner,
)
from fr.triage.drive_lock import live_driver
from fr.triage.driver import Mailbox
from fr.triage.driver_record import stopped, stopped_note, view_inputs
from fr.triage.errors import TriageError
from fr.triage.gated_merged import GatedInputs
from fr.triage.gitseam import Checkout, NotAClone
from fr.triage.kanban import BoardStatus
from fr.triage.lease import load_lease
from fr.triage.merge_stops import load_stops
from fr.triage.model import Facts, IgnoredLane, Judgements, Scope
from fr.triage.operations_copy import Shared, once
from fr.triage.operations_render import render_operations
from fr.triage.orphan import focus_refusal
from fr.triage.page_notes import Note, Unread
from fr.triage.plan_overlap import card_lines, plan_overlap_report, source_for_clones
from fr.triage.quota import budget_from_json
from fr.triage.records import forge_records
from fr.triage.render import plural
from fr.triage.scope_config import load_scope_config, publish_board, scope_id
from fr.triage.session_watch import RunnerAccess, page_record, session_items
from fr.triage.views import gated_unread_needs
from fr.triage.waits import Role

if TYPE_CHECKING:
    from fr_dispatch.protocols import Runner
    from fr_dispatch.work_item import WorkItem

    from fr.triage.approval import DriverVerdicts
    from fr.triage.model import Batch

DEFAULT_REFRESH = 30
DEFAULT_WATCH_INTERVAL = 60
_STATUSES = frozenset(get_args(BoardStatus))

DISPATCH_INSTALL_HINT = (
    "this requires fr-dispatch — install it "
    "(e.g. `uv tool install --with fr-dispatch fr`) and re-run."
)


def one_line(exc: BaseException) -> str:
    """*exc*'s message on one line, or its type name when it has none."""
    return " ".join(str(exc).split()) or type(exc).__name__


def load_runner(name: str, install_hint: str = DISPATCH_INSTALL_HINT) -> Runner:
    """Build runner *name* through `fr_dispatch.registry.load_runner`.

    The soft point: `fr_dispatch` is imported here, behind find_spec, never at
    module level. Tests replace this. `triage_batch_cmd.load_runner` delegates
    here with its own install hint.
    """
    if importlib.util.find_spec("fr_dispatch") is None:
        _fail(install_hint)
    from fr_dispatch.registry import RunnerLoadError
    from fr_dispatch.registry import load_runner as _load

    try:
        return _load(name)
    except RunnerLoadError as exc:
        _fail(str(exc))


def try_load(name: str, loader: Callable[[str], Any] | None = None) -> tuple[Runner | None, str]:
    """Runner *name* and no reason, or None and why it could not be loaded.

    `load_runner` reports a refusal through `_fail` (a red `error:` and an exit);
    an adapter's own import or `from_env()` failure is any exception. Either is
    one line of reason here, never a traceback and never printed. *loader* defaults
    to this module's `load_runner`; the drive passes its own cached one.
    """
    load = loader or load_runner
    try:
        with err_console.capture() as said:
            return load(name), ""
    except typer.Exit:
        text = Text.from_ansi(said.get()).plain.strip().removeprefix("error:").strip()
        reason = " ".join(text.split())
    except Exception as exc:  # noqa: BLE001 - a broken adapter is a refusal, not a crash
        reason = f"{type(exc).__name__}: {one_line(exc)}"
    return None, reason or "no reason given"


def work_item(item: activity.Item) -> WorkItem:
    """The run item a runner finds a session by: the one builder, for the driver's, the
    board's and the watch's reads."""
    from fr_dispatch.work_item import WorkItem

    return WorkItem(
        id=item.id,
        unit="run",
        workflow=item.workflow,
        repo=item.repo,
        parent=None,
        inputs=(),
        payload={"group": item.group},
        tracking=None,
    )


def probe_item(
    scope_repo: str, batch: Batch, *, closeout: bool, prefix: str = DEFAULT_WORKSPACE_PREFIX
) -> WorkItem:
    """The batch's (or its close-out's) run item identity: what a runner matches a session by."""
    event = closeout_event(batch) if closeout else None
    item_id = (
        event_item_id(scope_repo, batch.id, event)  # a collected close-out's own item (R15)
        if event is not None
        else (closeout_item_id if closeout else batch_item_id)(scope_repo, batch.id)
    )
    group = wave_group(prefix, batch.wave)
    workflow = batch_workflow(batch)
    return work_item(activity.Item(id=item_id, repo=scope_repo, workflow=workflow, group=group))


def _runner_name(batch: Batch, *, closeout: bool) -> str:
    """The runner the batch's latest dispatch (or its close-out) event names, or a refusal."""
    if closeout:
        event = closeout_event(batch)
        if event is None:
            _fail(f"batch {batch.id!r} has no close-out event")
        if event.runner == "hand":
            _fail(f"batch {batch.id!r}: an adopted close-out has no session")
        return str(event.runner)
    dispatch = last_dispatch(batch)
    if dispatch is None:
        _fail(f"batch {batch.id!r} has no dispatch event")
    return str(dispatch.runner)


@batch_app.command("focus")
def batch_focus_command(
    batch_id: Annotated[str, typer.Argument(help="The batch whose session to focus.")],
    closeout: Annotated[
        bool, typer.Option("--closeout", help="Focus the close-out's session instead.")
    ] = False,
    repo: RepoOpt = None,
    org: OrgOpt = None,
    dir_override: DirOpt = None,
    workspace: WorkspaceOpt = None,
) -> None:
    """Switch the terminal to a batch's live session, through the runner that dispatched it."""
    _, facts, judgements = _load_state(_scope(repo, org), dir_override, workspace)
    wanted = batch_id.lower()
    batch = next((b for b in judgements.batches if b.id == wanted), None)
    if batch is None:
        _fail(f"no batch {batch_id!r} in judgements.yaml")
    if (why := focus_refusal(batch, facts)) is not None:
        _fail(why)
    owner_repo = batch_repo(batch, facts)
    if owner_repo is None:
        _fail(f"batch {batch.id!r}: its repo {batch.repo_name!r} is not in this scope's facts")
    name = _runner_name(batch, closeout=closeout)
    runner, reason = try_load(name)
    if runner is None:
        _fail(f"runner `{name}` could not be loaded ({reason})")
    from fr_dispatch.protocols import SessionFocuser

    if not isinstance(runner, SessionFocuser):
        _fail(f"runner `{name}` cannot focus a session")
    probe = probe_item(owner_repo, batch, closeout=closeout)
    try:
        refusal = runner.preflight([probe])
        if refusal:
            _fail(f"runner `{name}` cannot focus: {refusal}")
        focused = runner.focus(probe)
    except typer.Exit:
        raise
    except Exception as exc:  # noqa: BLE001 - a failed focus is a refusal
        _fail(f"runner `{name}` failed to focus: {one_line(exc)}")
    if not focused:
        _fail(f"no live session for {probe.id}")
    console.print(f"focused {probe.id}", markup=False)


# ---------------------------------------------------------------- the board


def scope_args(
    repo: str | None, org: str | None, dir_override: Path | None, workspace: Path | None = None
) -> list[str]:
    """The options a copied command carries so it reads the same state: `--repo` or `--org`
    as the operator gave it, and `--dir` only when they did (R5), made absolute: the
    command is pasted in another pane, whose working directory is not this one's. With no
    `--dir`, the state's workspace (cloud-triage R4) is named as `--workspace`, for the
    same reason: the default workspace is the working directory's clone."""
    args = ["--repo", repo] if repo is not None else ["--org", str(org)]
    if dir_override is not None:
        args += ["--dir", str(dir_override.resolve())]
    elif (root := gitseam.toplevel(workspace if workspace is not None else Path.cwd())) is not None:
        args += ["--workspace", str(root)]
    return args


def _probes(
    judgements: Judgements, facts: Facts, prefix: str
) -> dict[str, dict[str, tuple[WorkItem, list[str]]]]:
    """Every session of every batch (`session_watch.session_items`: its own, its fresh
    conflict and archive-conflict sessions and a runner-started close-out's), as probe items
    by runner name and item id, each with the batches it belongs to: one collected close-out's
    item belongs to several. A `hand` close-out has no session and is never probed."""
    by_runner: dict[str, dict[str, tuple[WorkItem, list[str]]]] = {}
    for batch in judgements.batches:
        repo = batch_repo(batch, facts)
        if repo is None:
            continue
        for item in session_items(repo, batch, prefix):
            probes = by_runner.setdefault(str(item.runner), {})
            probes.setdefault(item.id, (work_item(item), []))[1].append(batch.id)
    return by_runner


def seen_of(observation: Any) -> activity.Seen:
    """A runner's `SessionObservation` as the record keeps it."""
    return activity.Seen(
        status=observation.status,
        reason=observation.reason,
        changed_at=observation.changed_at,
        handle=observation.handle,
        where=observation.where,
        reach=observation.reach,
        background=observation.background,
    )


def _observe(runner: Any, probes: Sequence[WorkItem]) -> dict[str, activity.Seen | str]:
    """What *runner* says of *probes*, as an `activity.Reader` answers: each observation from
    a `SessionObserver` (background work included), or why it could not read the session,
    else each status with no reason and no time. Raising is a failed read."""
    from fr_dispatch.protocols import SessionObserver

    if isinstance(runner, SessionObserver):
        got = runner.observe_sessions(probes)
        return {k: v if isinstance(v, str) else seen_of(v) for k, v in got.items()}
    return {
        k: activity.Seen(status=v if v in _STATUSES else "unknown")
        for k, v in runner.session_statuses(probes).items()
    }


def runner_access(name: str, loader: Callable[[str], Any] | None = None) -> RunnerAccess:
    """Runner *name* as the session watch asks it (spec 2026-12-batch-operator-wait-alerts):
    its sessions, and the notice to the orchestrator (R11), or why it has none. Loaded here,
    in the caller's thread; reading prints nothing and asks no preflight, as the driver's own
    status reads do."""
    if importlib.util.find_spec("fr_dispatch") is None:
        why = "fr-dispatch is not installed"
        return RunnerAccess(why, why, failed=True)
    from fr_dispatch.protocols import OrchestratorAlerter, SessionInspector, SessionObserver

    runner, reason = try_load(name, loader)
    if runner is None:
        why = f"runner `{name}` could not be loaded ({reason})"
        return RunnerAccess(why, why, failed=True)

    def read(items: Iterable[activity.Item]) -> dict[str, activity.Seen | str]:
        return _observe(runner, [work_item(i) for i in items])

    def alert(scope_id: str, text: str) -> activity.Delivery:
        got = cast(OrchestratorAlerter, runner).alert_orchestrator(scope_id, text)
        return activity.Delivery(got.outcome, got.reason, got.terminal, got.note)

    reads = isinstance(runner, SessionObserver | SessionInspector)
    alerts = isinstance(runner, OrchestratorAlerter)
    return RunnerAccess(
        read if reads else f"runner `{name}` cannot report session status",
        alert if alerts else f"runner `{name}` cannot reach an orchestrator",
    )


@dataclass(frozen=True)
class SessionReads:
    """What the runners said about the scope's sessions: each status by item id, the blocked
    sessions' own notes from a runner that gives them (`SessionNotes`, cloud-triage R15), and
    the sessions no runner read here (`unread`, which the pages' notes are made from)."""

    statuses: dict[str, BoardStatus]
    session_notes: dict[str, str]
    # Item ids whose session is idle with background work (a `SessionObserver`'s
    # `background`, spec 2026-11-27-board-session-state R3); empty from a runner that cannot say
    background: frozenset[str] = frozenset()
    # Each read session as the activity record keeps it (wait-alerts R8): the pages observe
    # the record with these, in memory
    observed: dict[str, activity.Seen] = field(default_factory=dict)
    # The sessions not read here, by runner and cause, with their batches: the runner could
    # not be loaded, cannot report a status, refused, raised or gave a cause instead
    unread: tuple[Unread, ...] = ()
    # A failed read of a runner's own notes of its blocked sessions: a plain page warning
    notes: tuple[str, ...] = ()


def read_sessions(
    judgements: Judgements,
    facts: Facts,
    *,
    prefix: str = DEFAULT_WORKSPACE_PREFIX,
    target: Path | None = None,
    loader: Callable[[str], Runner] | None = None,
) -> SessionReads:
    """Each runner's session statuses and, from one that implements `SessionNotes`, its
    blocked sessions' notes, and each observation from a `SessionObserver` (`observed`). Every
    runner is asked, for Operations and for Overview alike.

    Never refuses and prints nothing: a runner that cannot be loaded, fails its preflight,
    lacks `SessionInspector` or raises leaves its items out of the result (the board shows
    them `unknown`), as does a session it could not read: each is an `Unread` with the
    batches it is about, which `page_notes.session_notes` words. A failed read of the notes
    is a note; neither takes a status read here away.
    *loader* is a driver's own runner cache (cloud-triage p4-o2: it loads only what that
    driver carries); without one, a mailbox runner is opened on *target*, the scope's state,
    where its sessions are recorded (§F), read-only: reading the board never writes the
    mailbox (p5-r8).
    """
    by_runner = _probes(judgements, facts, prefix) if judgements.batches else {}
    if not by_runner:
        return SessionReads({}, {})

    def owners(probes: Iterable[tuple[WorkItem, list[str]]]) -> tuple[str, ...]:
        return tuple(dict.fromkeys(b for _, batches in probes for b in batches))

    if importlib.util.find_spec("fr_dispatch") is None:
        missing = tuple(
            Unread(name, "could not be loaded", owners(items.values()), "fr-dispatch is not "
                   "installed")
            for name, items in sorted(by_runner.items())
        )  # fmt: skip
        return SessionReads({}, {}, unread=missing)
    from fr_dispatch.protocols import SessionInspector, SessionNotes

    statuses: dict[str, BoardStatus] = {}
    notes: list[str] = []
    said: dict[str, str] = {}
    background: set[str] = set()
    observed: dict[str, activity.Seen] = {}
    unread: list[Unread] = []

    for name, items in sorted(by_runner.items()):
        probes = [p for p, _ in items.values()]
        everyone = owners(items.values())
        runner, reason = try_load(name, loader)
        if runner is None:
            unread.append(Unread(name, "could not be loaded", everyone, reason))
            continue
        if not isinstance(runner, SessionInspector):
            unread.append(Unread(name, "cannot report session status", everyone))
            continue
        try:
            if loader is None and target is not None and isinstance(runner, Mailbox):
                runner.open_mailbox(target, None, read_only=True)
            refusal = runner.preflight(probes)
            if refusal:
                unread.append(Unread(name, "refused to report sessions", everyone,
                                     " ".join(refusal.split())))  # fmt: skip
                continue
            got = _observe(runner, probes)
        except Exception as exc:  # noqa: BLE001 - a failed read is `unknown`, never a failed render
            unread.append(Unread(name, "failed to report sessions", everyone, one_line(exc)))
            continue
        seen = {k: v for k, v in got.items() if isinstance(v, activity.Seen)}
        observed.update(seen)
        statuses.update({k: v.status for k, v in seen.items()})
        background |= {k for k, v in seen.items() if v.background}
        missed = {k: v for k, v in got.items() if isinstance(v, str)}
        for cause in sorted(set(missed.values())):
            hit = [items[k] for k, v in missed.items() if v == cause and k in items]
            unread.append(Unread(name, "could not read the session", owners(hit),
                                 " ".join(cause.split())))  # fmt: skip
        if isinstance(runner, SessionNotes):
            asked = [p for p in probes if p.id not in missed]
            try:
                noted = runner.session_notes(asked)
                said.update({k: " ".join(str(v).split()) for k, v in noted.items()})
            except Exception as exc:  # noqa: BLE001 - a lost note, never a failed render
                notes.append(page_notes.lost_notes(name, one_line(exc)))
    return SessionReads(statuses, said, frozenset(background), observed, tuple(unread),
                        tuple(notes))  # fmt: skip


def session_page_notes(
    judgements: Judgements,
    facts: Facts,
    reads: SessionReads,
    limits: drive_limits.Record | None,
    now: datetime,
) -> tuple[list[Note], bool]:
    """The notes Operations and Overview give of the sessions they could not read (spec
    2026-12-batch-archived-worker-slots R8-R10), by the rule the driver reads its workers by
    (`drive_limits.looked_at` with this page's facts and clock and the record's `previous()`);
    and whether a session the driver still looks at was not read here, so that the page shows
    the driver's record of it (R11)."""
    batches = judgements.batches
    stages = {b.id: derive_batch_stage(b, facts) for b in batches}
    previous = limits.previous() if limits is not None else frozenset[str]()
    looks = drive_limits.looked_at(batches, stages, drive_limits.landings(batches, facts),
                                   previous, now)  # fmt: skip
    archived = frozenset(b.id for b in batches if drive_limits.landing_archived(b))
    shown = frozenset(
        b.id
        for b in batches
        if (repo := batch_repo(b, facts)) is not None
        and reads.statuses.get(batch_item_id(repo, b.id), "unknown") != "unknown"
    )
    waves = {b.id: b.wave for b in batches}
    notes = page_notes.session_notes(reads.unread, looks, waves, limits, archived, shown)
    missed = any(page_notes.warns(b, looks, archived) for u in reads.unread for b in u.batches)
    return notes, missed


def local_ci_none(facts: Facts) -> tuple[frozenset[str], list[str]]:
    """The scope's repos known to declare `ci none` (R4), from the clone this command
    runs in when its origin is one of them: what the driver judges checks by, so the
    board asks for the approval label where the driver holds a PR (merge-train-safety
    p1-r2), and a note when that answer, or whose clone this is, could not be read
    (super-fr#2254). With no clone, no `origin`, or another repo's clone nothing is owed."""
    try:
        checkout = Checkout.at(None)
        origin = (checkout.origin_repo() or "").lower()
    except NotAClone:
        return frozenset(), []
    except Exception as exc:  # noqa: BLE001 — the board is a view; it never fails on this
        if "no such remote" in str(exc).lower():
            return frozenset(), []
        return frozenset(), [f"whether this clone's repo declares `ci none`: {one_line(exc)}"]
    repo = next((r for r in facts.repos if r.lower() == origin), None)
    if repo is None:
        return frozenset(), []
    try:
        return frozenset({repo} if ci_none_at(checkout) else ()), []
    except Exception as exc:  # noqa: BLE001 — the board is a view; it never fails on this
        return frozenset(), [f"{repo}: judged as a repo with CI: {one_line(exc)}"]


def board_final_envs(facts: Facts) -> dict[str, Mapping[str, bool] | None]:
    """The environments of the scope repo the clone this command runs in belongs to, read
    with the driver's own reader (`fr.triage.final_envs`, gates-and-queue R36b, p8-r4), so
    the board judges a gated PR as the driver does. A repo with no answer here (no clone,
    another repo, unreadable settings) is unread on the board, which says so."""
    from fr.triage.final_envs import read_final_envs

    try:
        checkout = Checkout.at(None)
        origin = (checkout.origin_repo() or "").lower()
        repo = next((r for r in facts.repos if r.lower() == origin), None)
        if repo is None:
            return {}
        envs, why = read_final_envs(checkout.path)
    except Exception:  # noqa: BLE001 — the board is a view; it never fails on this
        return {}
    return {} if why is not None else {repo: envs}


def make_client(url: str) -> Any:
    """The forge adapter for the repo *url* names (the board's vouch reads). Tests replace it."""
    from fr.hostclient import client_for_url

    return client_for_url(url)


def board_gated(facts: Facts) -> GatedInputs:
    """The waiting list's window and typed-obligations reader for the scope repo the clone this
    command runs in belongs to, read as the driver reads them (review t8 leftovers B1): the
    commit time of its last final tag (`fr.triage.release_facts.final_since`, fetched now), or
    why it could not be read. Which pass labels count is collect's stored answer. A repo with
    no answer here holds every gated PR on the board, which
    says so."""
    from fr.reason_text import exc_reason
    from fr.triage import ops_pre_pass, release_facts

    try:
        checkout = Checkout.at(None)
        origin = (checkout.origin_repo() or "").lower()
        repo = next((r for r in facts.repos if r.lower() == origin), None)
    except Exception:  # noqa: BLE001 — the board is a view; it never fails on this
        return GatedInputs()
    if repo is None:
        return GatedInputs()
    host = _host_of(facts, repo)
    clients: dict[str, Any] = {}

    def typed(at: str, number: int) -> Sequence[str]:  # spec 2026-12-batch-workflow-solo §D
        client = clients.setdefault(at, make_client(f"https://{host}/{at}"))
        return ops_pre_pass.typed_waits(client, at, number)

    try:
        since = {repo: release_facts.final_since(checkout)}
        return GatedInputs(since=since, typed=typed)
    except Exception as exc:  # noqa: BLE001 — unread, with its reason (gated_reads cleans it)
        return GatedInputs(since_unread={repo: exc_reason(exc)}, typed=typed)


def _host_of(facts: Facts, repo: str) -> str:
    """The forge host *repo*'s issues live on, github.com when the facts show none."""
    return next((i.url.split("/")[2] for i in facts.issues if i.repo == repo), "github.com")


def board_reads(
    facts: Facts,
    judgements: Judgements,
    ci_none: Collection[str] = (),
    checkouts: Mapping[str, Path | None] | None = None,
    rerun_memo: RerunMemo | None = None,
    told: DriverVerdicts | None = None,
    proofs: bool = True,
    scope_args: Sequence[str] | None = None,
) -> BoardReads:
    """The driver's live answers for a page this command renders (spec
    2026-12-batch-triage-board-fixes R4): each repo's forge client, and the clone this
    command runs in for the repo its origin is, or the clone *checkouts* names for it
    (`board_reads.read_board`). *rerun_memo* and *told* are a driver's own, on the
    pages it writes. Never raises."""
    checkout: Checkout | None = None
    origin, broken = "", None
    try:
        checkout = Checkout.at(None)
        origin = ((checkout.origin_repo() if checkout else None) or "").lower()
    except NotAClone:
        pass  # no clone here: each repo's settings are a note
    except Exception as exc:  # noqa: BLE001 — a clone git refuses: the note says why
        checkout, broken = None, exc

    def clone_for(repo: str) -> Path | None:
        given = (checkouts or {}).get(repo.lower()) or (checkouts or {}).get(repo)
        if given is not None:  # the driver's clone, when it gave its checkouts
            return given
        if broken is not None:
            raise broken
        return checkout.path if checkout is not None and repo.lower() == origin else None

    def client_for(repo: str) -> Any:
        return make_client(f"https://{_host_of(facts, repo)}/{repo}")

    return read_board(facts, judgements, client_for, clone_for, ci_none=ci_none,
                      rerun_memo=rerun_memo, told=told, proofs=proofs,
                      scope_args=scope_args)  # fmt: skip


def in_progress_note(facts: Facts, scope_args: Sequence[str]) -> str | None:
    """The board's note on closed issues still labelled `fr:in-progress` or `fr:claimed`
    (board-truth R2, post-merge truth R15): the count of `stale` and `release-pending`
    ones and how they clear (`clearing_rule`), None when there are none."""
    n = sum(1 for e in facts.stale_in_progress if e.state in ("stale", "release-pending"))
    if not n:
        return None
    noun = f"closed issue{'s' if n != 1 else ''}"
    rule = clearing_rule(" ".join(scope_args))
    return f"{n} {noun} still labelled fr:in-progress or fr:claimed: {rule}"


def gated_notes(facts: Facts) -> list[str]:
    """What the Tester/DevOps columns cannot say by being empty (gate-backfill R13): the
    repos whose gate-labelled PRs were never read, and the gate-labelled lists that may be
    cut short. Both print on the Operations page, so neither passes for "nothing is held"."""
    notes = [n.text for n in gated_unread_needs(facts)]
    for w in facts.warnings:
        if w.source == "gated-prs":
            said = w.describe(w.target)
            notes.append(said[:1].upper() + said[1:])
    return notes


_LANES_SAID = "lanes are " + ", ".join(get_args(Role))


def _ignored_note(item: IgnoredLane) -> str:
    """One ignored item, worded for its own cause (l-errors-r4)."""
    match item.cause:
        case "unknown-key":
            return f"`{item.key}` is not a lane ({_LANES_SAID})"
        case "not-a-list":
            return f"`{item.key}` is not a list of logins"
        case "not-a-login":
            return f"`{item.key}` is not a login"
        case _:
            return f"`{item.key}` is not a mapping"


def lane_owner_notes(facts: Facts) -> list[str]:
    """One page note per repo whose `lane_owners:` held something the board ignores (spec
    2026-11-27-board-session-state R4): never a refusal, and each ignored item is worded
    for its own cause."""
    return [
        f"{repo}: lane_owners ignores "
        + "; ".join(_ignored_note(i) for i in cfg.lane_owners.ignored_causes)
        for repo, cfg in sorted(facts.config.items())
        if cfg.lane_owners.ignored_causes
    ]


def _activity_entries(target: Path) -> list[str]:
    """The newest `drive.log` entries, oldest first (batch-train-truth R23), as many as the
    page folds (`drive_log.SHOWN`); a log that cannot be read is no log: the page is a view."""
    from fr.triage.drive_log import SHOWN, DriveLog

    try:
        return DriveLog(target).tail(SHOWN)
    except OSError:
        return []


class Written(NamedTuple):
    """What `write_board` wrote: the page, its card count, and the function that renders the
    copy `--publish` hands out, from the sources no session fills (spec
    2027-01-batch-wave-operations R20). Nothing renders it but a `publish` command."""

    path: Path
    cards: int
    copy: Callable[[], str]


def write_board(
    scope: Scope,
    target: Path,
    *,
    scope_args: Sequence[str],
    refresh: int = DEFAULT_REFRESH,
    prefix: str = DEFAULT_WORKSPACE_PREFIX,
    loader: Callable[[str], Runner] | None = None,
    ci_none: Collection[str] | None = None,
    now: datetime | None = None,
    checkouts: Mapping[str, Path | None] | None = None,
    rerun_memo: RerunMemo | None = None,
    told: DriverVerdicts | None = None,
    writer: bool | None = None,
) -> Written:
    """Render the Operations page into the state directory *target* from the facts and
    judgements on disk now, with live session statuses, remove the page's old-named file
    (triage-pages-ux R3) and write its forwarding page (spec 2027-01-batch-wave-operations R2).
    *now* is the render time and the idle clock (the wall clock when
    None). Returns the path written, its card count and the published copy's function
    (`operations_copy.Shared`, R20).

    The dwell ledger (spec 2026-11-27-board-session-state R5) is observed at *now* on every
    render and stored only by its one writer: *writer* True (the driver holding
    `drive.lock`, or its supervisor), or None while no driver runs anywhere
    (`_no_driver_anywhere`). False, or None beside a driver here or on another host,
    observes in memory and leaves `dwell.json` alone, so nothing new reaches the ref push.

    The driver's live answers (triage-board-fixes R1-R4) are read on the facts it draws, through
    the clones in *checkouts* or the one it runs in (`board_reads`); what could not be read
    is a page note."""
    _, facts, judgements = _load_state(scope, target, None)
    sessions = read_sessions(judgements, facts, prefix=prefix, target=target, loader=loader)
    # `notes` are the ones made from the forge, git and the driver's stop alone: the published
    # copy gets them and nothing a session fills (R20)
    notes: list[Note | str] = []
    rendered_at = now or datetime.now(UTC)
    # The wall clock by default: session status is read live above, so idle minutes are real.
    try:
        me: str | None = scope_id(facts.scope)
    except TriageError as exc:  # the board is a view: say what it cannot show, never refuse
        me = None
        notes.append(f"claims are not shown: {one_line(exc)}")
    if (labels_note := in_progress_note(facts, scope_args)) is not None:
        notes.append(labels_note)
    notes.extend(gated_notes(facts))
    notes.extend(lane_owner_notes(facts))
    refusal = stopped(*view_inputs(target))  # batch-train-truth R8
    try:  # plan file overlap (spec 2026-11-25): the board is a view, never a refusal
        overlap = plan_overlap_report(judgements, facts, source_for_clones(Path.cwd(), checkouts))
        notes.extend(f"plan overlap not checked for {b}: {why}" for b, why in overlap.unread)
        card_overlaps = card_lines(overlap)
    except Exception as exc:  # noqa: BLE001
        notes.append(f"plan overlap not checked: {one_line(exc)}")
        card_overlaps = {}
    if ci_none is None:
        ci_none, unread = local_ci_none(facts)
        notes.extend(unread)
    reads = board_reads(facts, judgements, ci_none, checkouts, rerun_memo, told,
                        scope_args=scope_args)  # fmt: skip
    notes.extend(reads.notes)
    # what each batch in flight does (wait-alerts R8): the record, observed here in memory
    # with this page's own facts and session reads
    final_envs, gated = board_final_envs(facts), once(board_gated(facts))  # git: once a page
    limits, unusable = drive_limits.load_record(target)  # the last driver's here (R11)
    unread_notes, missed = session_page_notes(judgements, facts, sessions, limits, rendered_at)
    record, record_notes = page_record(
        target, facts, judgements, sessions.observed, prefix=prefix, now=rendered_at,
        missed=missed, ci_none=ci_none, final_envs=final_envs, gated=gated, reads=reads,
    )  # fmt: skip
    told_copy = [stopped_note(refusal, page=False)] if refusal is not None else []
    stop = [stopped_note(refusal, page=True)] if refusal is not None else []
    shared = Shared(
        facts=facts, judgements=judgements, scope_args=scope_args, rendered_at=rendered_at,
        refresh=refresh, notes=[*told_copy, *notes], me=me, stops=load_stops(target),
        ci_none=ci_none, final_envs=final_envs, gated=gated, overlaps=card_overlaps,
        reads=reads, budget=budget_from_json(pacing_state.load(target)[0].budget),
        banner=skew_banner(facts),
    )  # fmt: skip
    # a session to act on comes before the routine notes, after a driver that stopped
    notes = [*stop, *unread_notes, *sessions.notes, *notes, *record_notes]
    notes += page_notes.limits_notes(limits, unusable, unread_notes, sessions.unread)
    board = shared.board(
        sessions.statuses, notes=sessions.session_notes, background=sessions.background,
        limits=limits,
    )  # fmt: skip
    ledger, dwell_note = dwell.load(target)
    if dwell_note is not None:
        notes.append(dwell_note)
    ledger = dwell.observe(ledger, board, rendered_at)
    if writer or (writer is None and _no_driver_anywhere(target, rendered_at, notes)):
        try:  # the board is a view: a ledger that cannot be kept never stops the page (r2)
            if dwell_note is not None and (kept := dwell.set_aside(target)) is not None:
                notes.append(f"the unusable {dwell.DWELL_FILE} was moved to {kept}")
            dwell.store(target, ledger)
        except OSError as exc:
            notes.append(
                f"dwell times are not stored: {target / dwell.DWELL_FILE}: {one_line(exc)}"
            )
    present = pages_present(target, "operations")
    linker, records = forge_records(
        facts, judgements, issues_link="issues" in present, inspect_batches=True
    )
    html = render_operations(
        board,
        scope_args=scope_args,
        rendered_at=rendered_at,
        refresh=refresh,
        notes=notes,
        budget=shared.budget,
        banner=shared.banner,
        present=present,
        activity=_activity_entries(target),
        dwell=ledger,
        doing=activity.card_lines(record, rendered_at),
        linker=linker,
        records=records,
        record=record,
    )
    out = target / page("operations").file
    write_text_atomic(out, html)
    try:
        remove_legacy(target, "operations")
        forward_legacy(target, "operations")
    except OSError as exc:
        warn_nav(f"the Operations page's old file was not removed or forwarded: {exc}")
    refresh_navs(target, "operations", warn=warn_nav)
    return Written(out, len(judgements.batches), shared.copy)


def _no_driver_anywhere(target: Path, now: datetime, notes: list[Note | str]) -> bool:
    """True when no live driver holds the local `drive.lock` and `lease.yaml` (which the
    state ref carries from other hosts and cloud sessions) holds no lease unexpired at
    *now* (R5, p2-r1). An unreadable lease is not proof of no driver: the render does
    not store, and says why on the page."""
    if live_driver(target) is not None:
        return False
    try:
        held = load_lease(target)
    except TriageError as exc:
        notes.append(f"dwell times are not stored: {one_line(exc)}")
        return False
    return held is None or held.expired(now)


def publish(scope: Scope, target: Path, copy: Callable[[], str], failures: set[str]) -> bool:
    """Run the scope's configured `publish` command for the copy *copy* renders (`Written`,
    R14); whether it worked, or there is none, which renders nothing. A failure is one warning
    per distinct cause (*failures* remembers them; a success forgets) and never changes an exit
    code, and a broken scope.yaml is the same kind of warning. Rendering the copy is a second
    board and render: whatever it raises is that warning too, so it never ends a pass, the
    watch or the command (spec 2027-01-batch-wave-operations R20)."""
    try:
        config = load_scope_config(target)
        # The copy holds nothing observed from a session, no nav, since the siblings are not
        # published (R10), and no inspector content: its issue keys are links to the forge
        # (interactions R22). It keeps the name it was published under (spec
        # 2027-01-batch-wave-operations R20), and is rendered only for a command.
        with tempfile.TemporaryDirectory(prefix="fr-board-") as tmp:
            page_copy = Path(tmp) / published_name("operations")
            if config.publish:
                page_copy.write_text(copy(), encoding="utf-8")
            cause = publish_board(scope, config, page_copy, cwd=target)
    except Exception as exc:  # noqa: BLE001 - the copy is a view; it never fails its caller
        cause = one_line(exc)
    if cause is None:
        failures.clear()
    elif cause not in failures:
        failures.add(cause)
        err_console.print(
            f"[yellow]warning:[/yellow] could not publish the board: {escape(cause)}",
            soft_wrap=True,
        )
    return cause is None


def recollect(
    scope: Scope,
    target: Path,
    *,
    only: frozenset[str] | None = None,
    after_write: Callable[[Facts, frozenset[str]], None] | None = None,
    before_write: Callable[[], None] | None = None,
) -> None:
    """Collect facts.json as `fr triage collect` does (a full read carries nothing over; with
    *only*, the repos it names are re-read and the unchanged ones carried); tests replace this.
    *only* and *after_write* are a paced pass's (spec 2026-10-12-quota-pacing R10, R11, R17);
    *before_write* runs before the first write (`collect_into`). A rate limit that did not
    raise (a repo skipped, a key unviewed) raises here, so the watch backs off instead of
    rendering a half-read board."""
    facts, _, _ = collect_into(
        scope, target, only=only, after_write=after_write, before_write=before_write
    )
    if (reason := rate_limit_reason(facts)) is not None:
        raise RuntimeError(reason)


class _DriverStartedError(Exception):
    """A driver took the lock while a watch iteration ran: the iteration is dropped."""


def _sleep(seconds: float) -> None:
    """The watch loop's wait between iterations; tests replace it."""
    time.sleep(seconds)


def _now() -> datetime:
    """The watch's clock for pacing; tests replace it."""
    return datetime.now(UTC)


def _pace_forge() -> Any:
    """The forge `/rate_limit` is read through (free); tests replace it."""
    return make_forge()


def _probe_forge() -> Any:
    """The forge the watch's probes go through; tests replace it."""
    return make_forge()


def _until(until: datetime | None, floor: float) -> float:
    """Seconds from now to *until*, at least *floor* (a wait never spins)."""
    return floor if until is None else max(floor, (until - _now()).total_seconds())


def _watch(
    scope: Scope,
    target: Path,
    args: Sequence[str],
    refresh: int,
    interval: int,
    open_: bool,
    publish_: bool = False,
    lock_dir: Path | None = None,
    quota_floor: float | None = None,
) -> None:
    """Re-collect and re-render every *interval* seconds until interrupted (R12). A live
    drive keeps the board fresh itself, so an iteration that finds its lock held skips.
    The lock is read from *lock_dir* (`triage_cmd.drive_lock_dir`, p3-r3), else *target*.
    It is looked for again after the probes, once the collect has read the forge (before
    its first write), before the render and before the publish (triage-board-fixes R10): a
    driver found there stops the iteration, which writes nothing more and publishes nothing
    (found before the collect's first write, it leaves no facts, page or pacing state), and
    the watch says once that a driver holds the lock. The watch
    takes no lock itself, so a driver that starts between the last look and a write is not
    excluded, only made very unlikely.

    The drive's pacing, shared through `pacing.json` (spec 2026-10-12-quota-pacing R17): an
    exhausted budget waits for its reset, below the floor the loop waits four intervals,
    probes decide whether anything is collected at all, and the board is rendered only
    after a collect. The watch holds no lease and dispatches nothing, so nothing is held."""
    lock_at = lock_dir if lock_dir is not None else target
    if (holder := live_driver(lock_at)) is not None:
        _fail(f"a drive ({holder}) holds {lock_at / 'drive.lock'}; it keeps the board fresh")
    skipping, failures, opened = False, set[str](), False
    publish_failures: set[str] = set()
    pacer = make_pacer(
        target, quota_floor=quota_floor, interval_s=interval, forge=lambda: _pace_forge(),
        now=lambda: _now(),
    )  # fmt: skip

    def recovered(what: str) -> None:
        failures.difference_update({f for f in failures if f.startswith(f"{what}\0")})

    def warn_once(what: str, exc: BaseException) -> None:
        reason = one_line(exc)
        if f"{what}\0{reason}" not in failures:
            failures.add(f"{what}\0{reason}")
            err_console.print(
                f"[yellow]warning:[/yellow] {what} failed: {escape(reason)}; "
                f"retrying every {interval}s",
                soft_wrap=True,
            )

    def driver_holds() -> bool:
        """Whether a live driver holds the lock now; said once until it is gone."""
        nonlocal skipping
        if (holder := live_driver(lock_at)) is None:
            return False
        if not skipping:
            skipping = True
            console.print(
                f"a drive ({holder}) now holds the lock: skipping collect and render "
                "until it is gone",
                markup=False,
                soft_wrap=True,
            )
        return True

    def yield_to_driver() -> None:
        if driver_holds():
            raise _DriverStartedError

    try:
        while True:
            if driver_holds():
                _sleep(interval)
                continue
            skipping = False
            pace = pacer.before_pass()
            if pace.kind == "wait":
                console.print(pacer.line(pace), markup=False, soft_wrap=True)
                _sleep(_until(pace.until, interval))
                continue
            if pace.essential:  # below the floor: only what changed, four intervals apart
                console.print(pacer.line(pace), markup=False, soft_wrap=True)
                pacer.stretch(pace.until)
            quiet = False
            # Nothing but an interrupt ends the watch (R12): a degraded forge, a missing
            # facts.json or a failed write is one warning per cause, then the next interval.
            try:
                plan = plan_paced_pass(
                    pacer, scope, target, _probe_forge(), essential=pace.essential, board=True
                )
                yield_to_driver()
                quiet = not plan.collects
                if plan.collects:

                    def stored(facts: Facts, carried: frozenset[str], plan: Any = plan) -> None:
                        pacer.after_collect(plan, facts, carried)

                    recollect(
                        scope, target, only=plan.only, after_write=stored,
                        before_write=yield_to_driver,
                    )  # fmt: skip
                    pacer.record_digest(plan.digest)
            except _DriverStartedError:
                _sleep(interval)
                continue
            except Exception as exc:  # noqa: BLE001
                if driver_holds():  # a driver started: its pacing state, not ours (R10)
                    _sleep(interval)
                    continue
                if pacer.limited(str(exc)):  # a limit waits for its reset, never retries
                    pace = pacer.rate_limited()
                    console.print(pacer.line(pace), markup=False, soft_wrap=True)
                    _sleep(_until(pace.until, interval))
                    continue
                warn_once("collect", exc)
            else:
                recovered("collect")
                pacer.clean()
            if quiet and (target / page("operations").file).exists():
                _sleep(_until(pace.until, interval) if pace.essential else interval)
                continue  # nothing was read: the board on disk is still the facts' (R17)
            if driver_holds():
                _sleep(interval)
                continue
            try:
                with err_console.capture() as said:
                    out, cards, copy = write_board(scope, target, scope_args=args, refresh=refresh)
            except typer.Exit:
                text = Text.from_ansi(said.get()).plain.strip().removeprefix("error:").strip()
                warn_once("render", RuntimeError(text or "refused"))
            except Exception as exc:  # noqa: BLE001
                warn_once("render", exc)
            else:
                recovered("render")
                console.print(
                    f"wrote {out} ({plural(cards, 'batch')})", markup=False, soft_wrap=True
                )
                if driver_holds():
                    _sleep(interval)
                    continue
                if publish_:
                    publish(scope, target, copy, publish_failures)
                if open_ and not opened:
                    webbrowser.open(out.resolve().as_uri())
                    opened = True
            _sleep(_until(pace.until, interval) if pace.essential else interval)
    except KeyboardInterrupt:
        console.print("stopped", markup=False)


@triage_app.command("operations")
def operations_command(
    repo: RepoOpt = None,
    org: OrgOpt = None,
    dir_override: DirOpt = None,
    workspace: WorkspaceOpt = None,
    refresh: Annotated[
        int,
        typer.Option("--refresh", min=0, help="Reload the page every N seconds (0: never)."),
    ] = DEFAULT_REFRESH,
    open_: Annotated[bool, typer.Option("--open", help="Open the page in a browser.")] = False,
    watch: Annotated[
        bool,
        typer.Option(
            "--watch",
            help="Every --interval seconds, re-collect and re-render when something changed or 15 "
            "minutes have passed, until interrupted.",
        ),
    ] = False,
    interval: Annotated[
        int, typer.Option("--interval", min=1, help="Seconds between --watch iterations.")
    ] = DEFAULT_WATCH_INTERVAL,
    publish_: Annotated[
        bool,
        typer.Option(
            "--publish",
            help="After each render, run the scope's `publish` command from scope.yaml on a "
            f"copy still called {published_name('operations')} that holds nothing observed "
            "from a session.",
        ),
    ] = False,
    quota_floor: QuotaFloorOpt = None,
) -> None:
    """Write the Operations page: Flow, each wave that still owes something with its batches'
    stage, what happens now and whom they wait for, and the Kanban, one card per batch in its
    lifecycle column (`fr.triage.kanban.COLUMN_TITLES`) with live session status and a jump
    command. A batch opens in the inspector with its Summary, Session, CI and Timeline.
    Reads facts.json and judgements.yaml; collects nothing."""
    scope = _scope(repo, org)
    target = resolve_state_dir(scope, dir_override, workspace)
    args = scope_args(repo, org, dir_override, workspace)
    if watch:
        _watch(
            scope,
            target,
            args,
            refresh,
            interval,
            open_,
            publish_,
            lock_dir=drive_lock_dir(scope, dir_override),
            quota_floor=quota_floor,
        )
        return
    out, cards, copy = write_board(scope, target, scope_args=args, refresh=refresh)
    console.print(f"wrote {out} ({plural(cards, 'batch')})", markup=False, soft_wrap=True)
    if publish_:
        publish(scope, target, copy, set())
    if open_:
        webbrowser.open(out.resolve().as_uri())


def _old_name(old: str) -> Callable[..., None]:
    """`fr triage <old>`, an old name of `fr triage operations` (triage-pages-ux R2, spec
    2027-01-batch-wave-operations R1): it takes the same options, says the new name, then
    runs it."""

    @functools.wraps(operations_command)
    def command(**options: Any) -> None:
        err_console.print(
            f"fr triage {old} is now fr triage operations", markup=False, soft_wrap=True
        )
        operations_command(**options)

    command.__doc__ = "The old name of `fr triage operations`: says so, then runs it."
    return command


for _old in ("batches", "board"):
    triage_app.command(_old, hidden=True)(_old_name(_old))

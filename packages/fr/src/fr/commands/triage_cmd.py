"""`fr triage` CLI — backlog triage (spec 2026-09-21-fr-triage-design).

`collect` reads the forge and writes `facts.json` under the scope's state
directory (`~/.cache/fr/triage/<scope>/`, a git repository of its own, spec 2026-11-19 R17;
`--dir` names one outright). `check` reports the
four sets (unranked, settled, orphaned, unreachable) and exits 0 whatever they hold.
`overview` writes the Overview, Roadmap and Issues pages (`backlog` and `render` are its old names),
and `--open` hands Overview to `webbrowser`.
The `batch` sub-app's verbs live in `fr.commands.triage_batch_cmd` (spec
2026-09-25-triage-batches). The engine lives in `fr.triage`; this module only
parses flags and does I/O.

Gate-exempt: `triage` is in `fr.artifacts.trigger.READ_ONLY_COMMANDS` because
it never reads or writes a registered artifact (spec §3.F′).

Exit codes: 0 success (skipped repos and truncation warnings are reported,
not failed); 2 usage (not exactly one of --repo/--org), an unreadable
judgements.yaml, a forge failure in repo scope, or an org scope in which
no repo could be read (review r-p2-empty); for check/overview, a missing
facts.json (the message names the collect command) or an unreadable state file.
"""

from __future__ import annotations

import json
import webbrowser
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from contextlib import AbstractContextManager, nullcontext
from contextvars import ContextVar
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, Any, NamedTuple, NoReturn
from urllib.parse import urlparse

import typer
from rich.console import Console
from rich.markup import escape

from fr import forgeapi
from fr.artifacts.atomic import write_text_atomic
from fr.artifacts.trigger import is_interactive
from fr.debt.render import redact
from fr.ghclient import GhClient
from fr.hostclient import client_for_backend
from fr.labels import APPROVED_FR
from fr.triage import placement_notice
from fr.triage.approval import DriverVerdicts
from fr.triage.approval_labels import approval_label_missing
from fr.triage.batch import (
    batch_item_id,
    batch_repo,
    dispatch_start,
    last_dispatch,
    lifecycle_events,
)
from fr.triage.batch_dispatch import visible
from fr.triage.batch_drive import DEFAULT_WORKSPACE_PREFIX
from fr.triage.check import CLEARING_RULE, ClaimSets, classify, clean_label_targets
from fr.triage.ci_rerun import RerunMemo
from fr.triage.collect import (
    PR_LIMIT,
    ClientForge,
    CollectStats,
    Forge,
    StateRepoUnread,
    collect_facts_counted,
    read_declared_state_repo,
)
from fr.triage.components import (
    fragment_dir,
    page,
    pages_present,
    plural,
    refresh_navs,
    remove_legacy,
)
from fr.triage.drive_errors import fail_exit
from fr.triage.driver_record import view_inputs
from fr.triage.epics import EpicRelationships, ranked_epics
from fr.triage.errors import TriageError
from fr.triage.fragments import appended_notes, moved_notes, renamed_notes, resolve_manifest
from fr.triage.intake import issue_reason
from fr.triage.merge_stops import load_stops
from fr.triage.model import (
    FACTS_SCHEMA,
    Batch,
    CloseoutEvent,
    CursorReader,
    Facts,
    Feature,
    Issue,
    Judgements,
    PullRequest,
    Scope,
    issue_key,
    legacy_state_dir,
    load_facts,
    load_judgements,
    load_scope_facts,
    state_dir,
)
from fr.triage.pacing import Pacer
from fr.triage.plan_overlap import checked_report, fix_text, report_json, source_for_clones
from fr.triage.probe import (
    PassPlan,
    Prober,
    judgements_digest,
    queue_marks,
    releasing_repos,
    train_tips,
)
from fr.triage.quota import is_rate_limited
from fr.triage.render import (
    ISSUES_GENERATED,
    ISSUES_MOVED,
    ISSUES_RENAMED,
    ISSUES_RENAMED_AS,
    OVERVIEW_GENERATED,
    OVERVIEW_MOVED,
    render_issues,
    render_overview,
)
from fr.triage.runview import ViewLookup
from fr.triage.scope_config import load_durable, mirror_state_repo, scope_id, write_durable
from fr.triage.snapshot import (
    Snapshot,
    acceptance_rows,
    diff_snapshots,
    latest_snapshot,
    matrix_for_scope,
    previous_snapshot,
    store_snapshot,
    take_snapshot,
)
from fr.triage.state_ref import NEW_REPO, Ask, decide_state_repo

if TYPE_CHECKING:
    from fr.triage.architecture import Measurement

console = Console()
err_console = Console(stderr=True)


def fail(message: str, code: int = 2) -> NoReturn:
    """Print *message* as an error and exit *code*: every triage command's refusal. The `Exit`
    carries the message (`fr.triage.drive_errors.fail_exit`), because `str()` of an `Exit` is
    its code: the wave driver's boundary records the text, and does not print it again."""
    err_console.print(f"[red]error:[/red] {escape(message)}", soft_wrap=True)
    raise fail_exit(message, code)


def fail_forge(message: str, exc: BaseException, code: int = 2) -> NoReturn:
    """`fail` for an error that carries a forge's text (triage-board-fixes R7): *message*,
    then *exc*'s text with its secrets masked. Only the exception's text is masked, because
    `redact` also shortens home paths and would change a URL the operator typed; the whole
    line is then made `visible`, so no control, bidi or zero-width character reaches the
    terminal. Line breaks and tabs stay."""
    fail(visible(f"{message}: {redact(str(exc))}"), code)


_NAV_WARNED: set[str] = set()


def warn_nav(message: str) -> None:
    """The warning `refresh_navs` gives for a page it could not bring up to date. Said
    once per message in a process, so a driver loop or `board --watch` does not repeat it
    every pass (the message names the page's path and the cause)."""
    if message in _NAV_WARNED:
        return
    _NAV_WARNED.add(message)
    err_console.print(f"[yellow]warning:[/yellow] {escape(message)}", soft_wrap=True)


triage_app = typer.Typer(
    name="triage",
    help="Backlog triage: collect forge facts, check judgements, render a board.",
    no_args_is_help=True,
)


batch_app = typer.Typer(
    name="batch",
    help="Batches: groups of judged issues delivered as one run.",
    no_args_is_help=True,
)
triage_app.add_typer(batch_app)


_COMMAND: ContextVar[tuple[typer.Context, set[Path]] | None] = ContextVar(
    "fr_triage_command", default=None
)
"""The running triage command's context and the state directories it already synced with
the ref (`_sync_with_ref`). Taken from the group callback because `click` is typer's
dependency, not fr's (typer ≥0.26 vendors it), so `click.get_current_context` is not
importable everywhere fr is installed."""


@triage_app.callback()
def _triage_command(ctx: typer.Context) -> None:
    token = _COMMAND.set((ctx, set()))
    # Registered first, so it runs last (the close callbacks unwind LIFO): every push
    # the wrapper registers still sees the command, and nothing outlives it.
    ctx.call_on_close(lambda: _COMMAND.reset(token))


# One option set for --repo/--org/--dir, shared by collect, check, render and batch.
RepoOpt = Annotated[
    str | None, typer.Option("--repo", help="Triage one repo OWNER/REPO, or a group: A/B,C/D.")
]
OrgOpt = Annotated[str | None, typer.Option("--org", help="Triage every repo of OWNER.")]
DirOpt = Annotated[
    Path | None,
    typer.Option(
        "--dir",
        help="State directory, outright (default: ~/.cache/fr/triage/<scope>/).",
    ),
]
MaxInflightOpt = Annotated[
    int,
    typer.Option(
        "--max-inflight",
        min=1,
        help="The outstanding limit: batches this drive dispatched that have not landed.",
    ),
]
MaxWorkersOpt = Annotated[
    int | None,
    typer.Option(
        "--max-workers",
        min=1,
        help="The worker limit: workers active at once, in this drive or not "
        "(default: the --max-inflight number).",
    ),
]
QuotaFloorOpt = Annotated[
    float | None,
    typer.Option(
        "--quota-floor",
        help="Budget fraction (0-1) below which the drive paces itself; default: "
        "`quota_floor:` in ~/.config/fr/forge.yaml, else 0.20.",
    ),
]
WorkspaceOpt = Annotated[
    Path | None,
    typer.Option(
        "--workspace",
        help="The clone whose old .fr/triage-state/ copy is moved to the cache, and whose "
        "stealth marker names the state repo (default: the working directory's clone); "
        "--dir wins over it.",
    ),
]


def resolve_state_dir(
    scope: Scope,
    dir_override: Path | None,
    workspace: Path | None,
    *,
    sync: bool = True,
    prepare: bool = True,
    locked: bool = False,
    acts: bool = False,
) -> Path:
    """`fr.triage.model.state_dir`, with its refusal (a `--workspace` that is no clone) as
    exit 2, and THE state-ref wrapper (cloud-triage R5, §B, p3-r1): every triage command
    reaches its state directory here. With *sync*, the scope's ref is fetched first and
    pushed after a change (`_sync_with_ref`), only from the scope's confirmed state directory
    (`fr.triage.state_writer`, gh#2417). Replacement previews disable both *sync* and
    *prepare*; acts prepare/sync only inside exclusive scope ownership. *locked*: the fetch
    and the push each hold the state-write lock (a driver command under --yes,
    queue-followups-2 R12). *acts*: the command writes the forge, a runner session, the
    queue, a claim or the drive lease, so a directory that is not the confirmed writer is
    exit 2 before anything, state repo or not."""
    try:
        target = (
            state_dir(scope, dir_override, workspace=workspace)
            if prepare
            else state_dir(scope, dir_override, workspace=workspace, prepare=False)
        )
    except TriageError as exc:
        fail(str(exc))
    if acts:
        refuse_unconfirmed(scope, target)
    if sync:
        _sync_with_ref(scope, target, locked=locked)
    return target


def refuse_unconfirmed(scope: Scope, target: Path) -> None:
    """Exit 2, naming `fr triage state writer`, unless *target* is the scope's confirmed
    state directory (the default one confirms itself here, gh#2417 R2, R6)."""
    from fr.triage.state_writer import unconfirmed, writer_refusal

    try:
        reason = writer_refusal(scope, target)
    except TriageError as exc:
        fail(str(exc))
    if reason is not None:
        fail(str(unconfirmed(scope, target, reason)))


def drive_lock_dir(scope: Scope, dir_override: Path | None) -> Path:
    """Where the scope's `drive.lock` lives (cloud-triage R4, §B, p3-r3): `--dir` when it
    names the state directory outright, else `~/.cache/fr/triage/<scope>/` for EVERY
    workspace, so it stays the same-host check across clones. Created on use."""
    return dir_override if dir_override is not None else legacy_state_dir(scope)


def state_remote(state_repo: str) -> str:
    """The git remote the state ref of *state_repo* is fetched from and pushed to (R5).
    Tests replace this factory with a local bare repo."""
    return f"https://github.com/{state_repo}.git"


def _state_hold(target: Path, locked: bool, what: str) -> AbstractContextManager[Any]:
    """A driver command's short hold of the state-write lock around one fetch or push (R12):
    a no-op unless *locked*, or nested in a driver hold of this thread."""
    from fr.triage.operation_lock import driver_state_lock

    if not locked:
        return nullcontext()
    return driver_state_lock(
        target, say=lambda line: err_console.print(line, markup=False, soft_wrap=True), what=what
    )


def _sync_with_ref(
    scope: Scope, target: Path, *, defer_push: bool = True, locked: bool = False
) -> Callable[[], None] | None:
    """Fetch the scope's state ref into *target* now, and push it when the command that
    asked for *target* has changed it (cloud-triage R5, §B "One state across workspaces").

    Acts once per command and state directory, only inside a CLI command (the push runs
    when the command's context closes). The fetch runs only when the scope has a
    `state_repo`; it adopts the ref when the local copy is not ahead and refuses (exit 2)
    when it would overwrite changes not yet pushed. The push runs only if the command
    changed a ref file and the scope then has a `state_repo` (a first collect that decided
    it included), as a compare-and-swap on the ref fetched here; a conflict refuses (exit
    2) with the fetch-and-retry line, while a push the remote refuses (a permission, a
    proxy's HTTP 403) is a warning: the command's own work is done, and the state stays
    local until a push succeeds. The default state directory is its own git repository (the
    cache, spec 2026-11-19 R17), so it always syncs; a `--dir` outside any clone has nowhere
    to hold the ref: it is used as before, unsynced, and the command says so. *locked*: the
    fetch and the push each hold the state-write lock (`_state_hold`); a lock that cannot
    be taken refuses (exit 2) like a conflict. A directory that is not the scope's confirmed
    writer (a copy, gh#2417 R4) fetches and pushes nothing: the command works on its local
    files, and one notice on stderr says so."""
    from fr.triage.state_ref import fetch_state, local_tree
    from fr.triage.state_writer import notice, writer_refusal

    command = _COMMAND.get()
    if command is None:
        return None
    ctx, synced = command
    if target in synced:
        return None
    synced.add(target)
    try:
        state_repo = load_durable(target).state_repo
        clone = state_clone(target)
        if clone is None:
            if state_repo is not None:
                err_console.print(
                    f"warning: {target} is in no git clone, so it is not synced with the state "
                    f"ref in {state_repo}; run from a clone, or pass --workspace",
                    markup=False,
                    soft_wrap=True,
                )
            return None
        before = None  # no state repo yet: one decided by this command is a change
        if state_repo is not None:
            if (reason := writer_refusal(scope, target)) is not None:
                _say_err(notice(scope, target, reason))
                return None
            with _state_hold(target, locked, "state fetch"):
                fetch_state(
                    target, state_remote(state_repo), scope_id(scope), repo=clone, warn=say_warning
                )
            before = local_tree(target, repo=clone)
    except TriageError as exc:
        fail(str(exc))

    def finish() -> None:
        _push_if_changed(scope, target, clone, before, locked=locked)

    if defer_push:
        ctx.call_on_close(finish)
        return None
    return finish  # replacement executes this while it still owns the scope lock


def _push_if_changed(
    scope: Scope, target: Path, clone: Path, before: object, *, locked: bool = False
) -> None:
    """The wrapper's second half: push *target* to the scope's ref when its ref files are
    not what they were when the command started. Exit 2 on a conflict (the
    fetch-and-retry line included) or the privacy guard; a push the remote refuses or a
    failed connection (`StateRefPushFailed`) is a warning naming the ref, and the command
    still exits 0
    (debug 2026-10-08-cloud-state-ref-proxy). A state-write lock that cannot be taken is
    exit 2 that says the command's own work is done and the state stays local until
    `fr triage state push` sends it. A directory that is not the scope's confirmed writer
    pushes nothing and says so once: a first collect may choose the state repo in a copy."""
    from fr.triage.operation_lock import (
        StateLockTimeout,
        StateLockUnconfirmed,
        StateLockUnenforced,
    )
    from fr.triage.state_ref import (
        StateRefPushFailed,
        StateRefPushRefused,
        local_tree,
        read_base,
        ref_name,
        ref_tree,
    )
    from fr.triage.state_writer import notice, writer_refusal

    try:
        state_repo = load_durable(target).state_repo
        if state_repo is None:
            return
        if (reason := writer_refusal(scope, target)) is not None:
            _say_err(notice(scope, target, reason))
            return
        now = local_tree(target, repo=clone)
        if before is not None and now == before:
            return
        remote, sid = state_remote(state_repo), scope_id(scope)
        base = read_base(target, remote=remote, ref=ref_name(sid))
        if base is not None and ref_tree(clone, base) == now:
            return  # pushed already, mid-command (`push_now`: the drive's every pass)
        with _state_hold(target, locked, "state push"):
            sha = push_now(scope, target, clone=clone)
    except StateRefPushFailed as exc:
        what = "was not pushed" if isinstance(exc, StateRefPushRefused) else "may not be pushed"
        err_console.print(
            f"[yellow]warning:[/yellow] {escape(ref_name(scope_id(scope)))} {what}; "
            f"the state stays local until a push succeeds (the next command that changes "
            f"it, or `fr triage state push`). {escape(str(exc))}",
            soft_wrap=True,
        )
        return
    except (StateLockTimeout, StateLockUnconfirmed, StateLockUnenforced) as exc:
        err_console.print(
            f"[red]error:[/red] {escape(str(exc))}; the command's own work is done, but "
            f"{escape(ref_name(scope_id(scope)))} was not pushed: the state stays local "
            f"until `fr triage state push` sends it",
            soft_wrap=True,
        )
        raise typer.Exit(code=2) from exc
    except TriageError as exc:
        err_console.print(f"[red]error:[/red] {escape(str(exc))}", soft_wrap=True)
        raise typer.Exit(code=2) from exc
    if sha is not None:
        err_console.print(f"pushed {ref_name(sid)} {sha}", markup=False, soft_wrap=True)


def state_clone(target: Path) -> Path | None:
    from fr.triage import gitseam

    probe = target
    while not probe.exists() and probe != probe.parent:
        probe = probe.parent
    return gitseam.toplevel(probe)


def push_now(scope: Scope, target: Path, *, clone: Path | None = None) -> str | None:
    """Push *target* to the scope's state ref NOW, as the compare-and-swap on the ref it was
    last fetched from or pushed to (R5): the drive renews its lease and saves each pass
    through this, not only when the command ends (cloud-triage §B, §D). The new sha; None
    when the scope has no state repo or *target* is in no clone (nowhere to push). Raises
    `TriageError` (`StateRefConflict`, `StateRefPushFailed`, `PrivacyError` included); the
    caller decides."""
    from fr.triage.state_ref import push_state, read_base, ref_name

    state_repo = load_durable(target).state_repo
    clone = clone or state_clone(target)
    if state_repo is None or clone is None:
        return None
    remote, sid = state_remote(state_repo), scope_id(scope)
    return push_state(
        target,
        remote,
        sid,
        expected_old=read_base(target, remote=remote, ref=ref_name(sid)),
        scope=scope,
        state_repo=state_repo,
        client=make_visibility_client(),
        repo=clone,
    )


def release_now(scope: Scope, target: Path, identity: str) -> tuple[str, str]:
    """Remove *identity*'s lease from the scope's state ref NOW, pushing nothing else (spec
    2026-11-30-batch-driver-resilience R7, R8): `(outcome, reason)`, the outcome one of
    `state_ref.release_lease_ref`'s, or `local` for a scope with no state repo or clone,
    which has no remote lease to release. It reads `scope-durable.yaml` (to find the state
    repo) and no other state file; a config it cannot read is `nothing` with the reason, the
    caller having removed the local lease already. A directory that is not the scope's
    confirmed writer is `nothing`, with the command that confirms it (gh#2417 R5)."""
    from fr.triage.state_ref import read_base, ref_name, release_lease_ref
    from fr.triage.state_writer import unconfirmed, writer_refusal

    try:
        state_repo = load_durable(target).state_repo
        clone = state_clone(target)
        if state_repo is None or clone is None:
            return "local", "the scope has no state repo"  # no remote lease to release (p2-r1)
        if (reason := writer_refusal(scope, target)) is not None:
            return "nothing", str(unconfirmed(scope, target, reason))
        remote, sid = state_remote(state_repo), scope_id(scope)
        return release_lease_ref(
            target,
            remote,
            sid,
            identity,
            expected_old=read_base(target, remote=remote, ref=ref_name(sid)),
            repo=clone,
        )
    except (TriageError, OSError) as exc:  # soft: the stop warns (p2-r3)
        return "nothing", str(exc)


def fetch_now(scope: Scope, target: Path, *, state_repo: str | None = None) -> str | None:
    """Fetch the scope's state ref into *target* NOW (R5, R12): adopted when the local copy
    is not ahead, refused (`StateRefConflict`) when it would overwrite changes not yet
    pushed. *state_repo* names the ref's repo for a fresh workspace that has no state yet
    (the cloud driver's brief carries it, R11); it is recorded when the ref brought none.
    The ref's sha; None when there is no state repo, no clone or no ref yet. Only drivers
    call it, so a directory that is not the scope's confirmed writer raises
    `StateWriterUnconfirmed` before any fetch (gh#2417 R5)."""
    from fr.triage.state_ref import fetch_state
    from fr.triage.state_writer import unconfirmed, writer_refusal

    known = load_durable(target).state_repo
    repo_name = known or state_repo
    clone = state_clone(target)
    if repo_name is None or clone is None:
        return None
    if (reason := writer_refusal(scope, target)) is not None:
        raise unconfirmed(scope, target, reason)
    sha = fetch_state(
        target, state_remote(repo_name), scope_id(scope), repo=clone, warn=say_warning
    )
    if load_durable(target).state_repo is None:
        write_durable(target, load_durable(target).model_copy(update={"state_repo": repo_name}))
        mirror_state_repo(target, repo_name)
    return sha


def make_forge() -> Forge:
    """The forge `collect` reads. Tests replace this factory, never subprocess.

    GitHub's adapter: triage is GitHub-only by its own scope, and with no
    checkout to resolve a backend from, that is the honest default."""
    return ClientForge(client_for_backend("github"))


def make_visibility_client() -> GhClient:
    """The forge client the privacy guard reads a state repo's visibility with (cloud-triage
    R8): GitHub's, as `make_forge`'s. Tests replace this factory."""
    return client_for_backend("github")


def _group_scope(parts: list[str]) -> Scope:
    """A group scope over *parts*; two repos sharing a NAME are refused (exit 2) because
    a judgement key is `<repo-name>#<n>` (wave-driver §H). Nothing is written yet."""
    scope = Scope.group(parts)
    names: dict[str, str] = {}
    for r in scope.repos:
        name = r.split("/", 1)[1].lower()
        if name in names:
            err_console.print(
                f"[red]error:[/red] {escape(names[name])} and {escape(r)} share the repo name "
                f"{escape(name)}; judgement keys are <repo-name>#<n>, so a group may not hold both",
                soft_wrap=True,
            )
            raise typer.Exit(code=2)
        names[name] = r
    if len(scope.repos) == 1:
        return Scope(kind="repo", target=scope.repos[0])
    return scope


def _scope(repo: str | None, org: str | None) -> Scope:
    scope = _scope_of(repo, org)
    command = _COMMAND.get()
    if command is not None and command[0].invoked_subcommand in placement_notice.GROUPS:
        placement_notice.notice(scope)  # R30, on the repo the command acts on (p4-r7)
    return scope


def _scope_of(repo: str | None, org: str | None) -> Scope:
    if (repo is None) == (org is None):
        err_console.print("[red]error:[/red] give exactly one of --repo OWNER/REPO or --org OWNER")
        raise typer.Exit(code=2)
    if repo is not None:
        parts = [p.strip() for p in repo.split(",")] if "," in repo else [repo]
        for part in parts:
            if part.count("/") != 1 or not all(part.split("/")):
                err_console.print(
                    f"[red]error:[/red] --repo must be OWNER/REPO or a comma-separated list "
                    f"of them, got {escape(repr(repo))}",
                    soft_wrap=True,
                )
                raise typer.Exit(code=2)
        if len(parts) == 1:
            return Scope(kind="repo", target=parts[0])
        return _group_scope(parts)
    assert org is not None
    if not org or "/" in org:
        err_console.print(
            f"[red]error:[/red] --org must be an OWNER, got {escape(repr(org))}", soft_wrap=True
        )
        raise typer.Exit(code=2)
    return Scope(kind="org", target=org)


def _say_err(line: str) -> None:
    err_console.print(line, markup=False, soft_wrap=True)


def _report(facts: Facts) -> None:
    """Print what the forge could not give; every forge-sourced string escaped (r7)."""
    for s in facts.skipped:
        err_console.print(
            f"[yellow]skipped[/yellow] {escape(s.repo)}: {escape(s.reason)}", soft_wrap=True
        )
    for repo, keys in sorted(facts.config_ignored.items()):
        err_console.print(
            f"[yellow]ignored[/yellow] {escape(repo)}: .fr/triage.yaml keys "
            f"{escape(', '.join(keys))} "
            "(written for a newer fr, or a typo)",
            soft_wrap=True,
        )
    for u in facts.unviewed:
        err_console.print(
            f"[yellow]unviewed[/yellow] {escape(u.key)}: {escape(u.reason)} "
            "(judged or named by `duplicate_of`, but the forge would not show it; "
            "not treated as orphaned)",
            soft_wrap=True,
        )
    for w in facts.warnings:
        err_console.print(
            f"[yellow]warning:[/yellow] {w.describe(escape(w.target))}",
            soft_wrap=True,
        )


@triage_app.command("collect")
def collect_command(
    repo: RepoOpt = None,
    org: OrgOpt = None,
    dir_override: DirOpt = None,
    workspace: WorkspaceOpt = None,
    pr_limit: int = typer.Option(
        PR_LIMIT, "--pr-limit", min=1, help="PRs listed per repo (the PR -> issue window)."
    ),
) -> None:
    """Read the forge and write facts.json for the scope."""
    scope = _scope(repo, org)
    try:
        facts, out, _ = collect_into(
            scope,
            resolve_state_dir(scope, dir_override, workspace),
            pr_limit=pr_limit,
            settle=True,
            workspace=workspace,
        )
    except TriageError as exc:
        err_console.print(f"[red]error:[/red] {escape(str(exc))}", soft_wrap=True)
        raise typer.Exit(code=2) from exc
    _report(facts)
    forge = make_forge()
    if isinstance(forge, ClientForge):  # collect is a read: report the label, never create it
        lacking = [n for n in facts.collected if approval_label_missing(forge.client, n)]
        if lacking:
            each = "it" if len(lacking) == 1 else "each"
            _say_err(
                f"{plural(len(lacking), 'repo')} {'lacks' if len(lacking) == 1 else 'lack'} "
                f"{APPROVED_FR.name}; the first batch dispatch to {each} creates it"
            )
    n_open = sum(1 for i in facts.issues if i.state == "open")
    console.print(f"wrote {out} ({plural(n_open, 'open issue')})", markup=False, soft_wrap=True)


def _pr_title(pr: PullRequest) -> str:
    """A PR's title for a terminal line, or the note collect withheld it (privacy R7)."""
    return escape(pr.title) if pr.title else "[dim]title withheld[/dim]"


def _pr_line(pr: PullRequest) -> str:
    """A PR's key, its URL and its title (or the withheld note)."""
    return f"{escape(issue_key(pr.repo, pr.number))}  {escape(pr.url)}  {_pr_title(pr)}"


def collect_into(
    scope: Scope,
    target_dir: Path,
    *,
    pr_limit: int = PR_LIMIT,
    carry: bool = False,
    settle: bool = False,
    only: Iterable[str] | None = None,
    after_write: Callable[[Facts, frozenset[str]], None] | None = None,
    cursor_at: CursorReader | None = None,
    anchor_views: ViewLookup | None = None,
    workspace: Path | None = None,
    before_write: Callable[[], None] | None = None,
    checkouts: Mapping[str, Path | None] | None = None,
) -> tuple[Facts, Path, CollectStats]:
    """Collect *scope* through `make_forge()` and write `<target_dir>/facts.json`.

    `collect` and the wave driver's every pass share it (wave-driver §B), so a
    driver pass reads the forge exactly as `fr triage collect` does. With
    *carry* (the driver's passes) a judged issue the previous facts.json for
    this scope holds closed is carried over instead of viewed again (gh#911);
    `fr triage collect` never carries. Every config read drops an unknown
    top-level `.fr/triage.yaml` key instead of refusing it (R4). *settle* (an explicit
    `fr triage collect` only, never
    the drive or watch loop, p3-r7) decides an undecided state repo; without it an
    undecided scope warns once and keeps its state local. Returns the stats of
    single-issue reads. Raises `TriageError` on a refusal; writes nothing then.

    *only* (a paced drive pass, spec 2026-10-12-quota-pacing R10) reads just those repos
    and carries the rest from the previous facts.json. *after_write* runs once facts.json
    is written, never before, with the repos this collect actually carried: the drive
    stores the probes' ETags there, so they always describe facts already on disk (R11),
    and takes that one carried set for its snapshot too (p2-r5). *before_write* runs once
    the forge is read, before the first write to *target_dir* (the debug cutover's
    included): the watch raises there when a driver has started meanwhile, so it writes
    nothing over the driver's state (triage-board-fixes R10).

    Every batch not yet finished (no close-out recorded archived) is a gate-ledger branch
    (exit-gates §D Facts): its merged PR's labels are read, and its open PR's run cursor
    position is read through *cursor_at* (the drive's `gitseam` reader; None reads none).

    A one-repo scope's `triage.state_repo` (spec 2026-11-19 R20) is read by a *settle*
    collect only, and carried from the previous facts by the loops, so a paced pass spends no
    read on it; *workspace* (else the working directory) is where the stealth rule (R19)
    looks for a stealth marker.

    A ranked entry's `chart` is resolved through the previous facts' indexes, else through the
    landed charts of the clones in *checkouts* or the one it runs in (roadmap-priority R20),
    with no fetch; one that resolves to no issue is a warning.
    """
    from fr.config.protection import forget
    from fr.triage.charts import read_charts

    forget()  # R7: each pass (each collect) reads every branch's protection afresh
    judgements = target_dir / "judgements.yaml"
    loaded = load_judgements(judgements) if judgements.exists() else None
    # Every judged key, and every `duplicate_of` target (R6: a closed original must
    # read `closed`, not `missing`); one view each, whichever way it was named.
    judged = (
        list(dict.fromkeys([*loaded.issues, *sorted(loaded.duplicate_targets())])) if loaded else []
    )
    # The branch and time of each batch's last dispatch, unless it was cancelled
    # since (spec 2026-09-25-triage-batches §3.A): collect looks each one up by
    # head, unless the previous facts already show it terminal (review r2p-f3).
    # Close-out and post_merge events may follow the dispatch (wave-driver §B).
    branches = [
        (b.repo_name, event.branch, (dispatch_start(b) or event).at)  # a move keeps its PRs
        for b in (loaded.batches if loaded else [])
        if (events := lifecycle_events(b))
        and events[-1].kind != "cancel"
        and (event := last_dispatch(b)) is not None
    ]
    ledger = ledger_branches(loaded.batches if loaded else [])
    previous = _previous_facts(target_dir / "facts.json", scope)
    features = loaded.features if loaded else []
    ranked, unresolved = ranked_epics(
        features, _known_repos(scope, previous, features), lambda f: read_charts(f, checkouts)
    )
    facts, stats = collect_facts_counted(
        make_forge(),
        scope,
        now=datetime.now(UTC),
        judged=judged,
        ranked_epics=ranked,
        batch_branches=branches,
        known_batch_prs=previous.batch_prs if previous else [],
        pr_limit=pr_limit,
        carried=[i for i in previous.issues if i.state == "closed"] if previous and carry else (),
        only=only,  # None: the full collect, *previous* unused
        previous=previous,
        ledger_branches=ledger,
        cursor_at=cursor_at,
        anchor_views=anchor_views,
        known_labels=known_settled_labels(previous),
    )
    now_known = EpicRelationships(facts)  # an open epic's index can have come with this collect
    for feature, why in unresolved:
        found = now_known.resolve(feature)
        if found.issue is not None:
            continue
        advice = "Correct or drop that entry."
        if found.chart is not None:  # its repo is one of the scope
            repo = next(r for r in facts.repos if r.lower() == found.chart[0])
            advice = (
                "Collect cannot read it once it is closed. Run `fr triage collect` in a clone of "
                f"{repo} that has fetched its charts, or rank the entry by "
                f'`epic: "{repo.partition("/")[2]}#<issue>"`'
            )
        _say_err(
            f"warning: no epic issue is known for chart {feature.chart}, ranked as "
            f'"{feature.title}": {"; ".join(found.problems) or why}. {advice}'
        )
    if scope.kind == "repo":
        try:
            declared = (
                _declared_state_repo(scope.target, workspace)
                if settle
                else (previous.state_repo_declared.get(scope.target) if previous else None)
            )
        except StateRepoUnread as exc:  # lens review l-errors-r5: unknown, never "absent"
            err_console.print(
                f"warning: {exc}; the state repo is not decided this collect (the next "
                "collect reads it again)",
                markup=False,
                soft_wrap=True,
            )
            declared, settle = None, False
        if declared is not None:
            facts = facts.model_copy(update={"state_repo_declared": {scope.target: declared}})
    if before_write is not None:
        before_write()
    from fr.triage import debug_cutover

    target_dir.mkdir(parents=True, exist_ok=True)
    sid = scope_id(scope)
    unobserved = debug_cutover.remember(
        target_dir,
        sid,
        (repo for repo in facts.collected if repo not in stats.carried_repos),
        debug_cutover.placement(anchor_views, workspace),
    )
    if unobserved:
        err_console.print(f"warning: legacy debug cutover not observed: {unobserved}", markup=False)
    out = target_dir / "facts.json"
    out.write_text(
        json.dumps(facts.to_json(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    if after_write is not None:
        after_write(facts, stats.carried_repos)
    if settle:
        _settle_state_repo(target_dir, facts, workspace=workspace)
        try:
            if not _unconfirmed_with_state_repo(scope, target_dir):
                debug_cutover.settle(
                    target_dir,
                    sid,
                    lambda: push_now(scope, target_dir),
                    lambda identity: release_now(scope, target_dir, identity),
                )
        except TriageError as exc:
            err_console.print(f"warning: no legacy debug credit: {exc}", markup=False)
    elif load_durable(target_dir).state_repo is None:
        err_console.print(f"warning: {NO_STATE_REPO}", markup=False, soft_wrap=True)
    return facts, out, stats


def _unconfirmed_with_state_repo(scope: Scope, target: Path) -> bool:
    """Whether *target* records a state repo and is not the scope's confirmed writer: its
    debug cutover then waits for the writer, with no local lease taken (gh#2417 R4)."""
    from fr.triage.state_writer import writer_refusal

    return load_durable(target).state_repo is not None and writer_refusal(scope, target) is not None


def ledger_branches(batches: Iterable[Batch]) -> list[tuple[str, str, datetime]]:
    """The gate-ledger branches (exit-gates §D Facts, p4-r7): `(repo name, branch,
    dispatched at)` of each dispatched, uncancelled batch with no close-out event, and of each
    closed-out one that such a batch waits for (`after`): the pass-label lists are cut, so they
    may not hold an old batch's PR."""
    batches = list(batches)
    done = {b.id for b in batches if any(isinstance(e, CloseoutEvent) for e in b.events)}
    awaited = {dep for b in batches if b.id not in done for dep in b.after}
    return [
        entry
        for b in batches
        if b.id not in done or b.id in awaited
        for entry in _dispatched_branch(b)
    ]


def known_settled_labels(previous: Facts | None) -> dict[tuple[str, int], list[str]]:
    """Merged PRs whose labels the previous facts read with no gate held (none, or every
    one passed by a pass that counts, `PullRequest.gate_labels`), by (repo, number) (p4-r7):
    a pass label is never taken back, so they are carried rather than read again. A pass
    label that did not count, or whose count was not read, is read again."""
    from fr.labels import gate_held
    from fr.triage.collect import linked_prs_all

    if previous is None:
        return {}
    every = [*linked_prs_all(previous.issues), *previous.prs, *previous.batch_prs,
             *previous.judged_prs]  # fmt: skip
    return {
        (p.repo, p.number): list(p.labels)
        for p in every
        if p.state == "MERGED"
        and p.labels is not None
        and (counted := p.gate_labels()) is not None
        and not gate_held(counted)
    }


def _dispatched_branch(batch: Batch) -> list[tuple[str, str, datetime]]:
    """`(repo name, branch, dispatched at)` of *batch*'s last dispatch, unless it was
    cancelled since; empty otherwise."""
    events = lifecycle_events(batch)
    event = last_dispatch(batch)
    if not events or events[-1].kind == "cancel" or event is None:
        return []
    return [(batch.repo_name, event.branch, (dispatch_start(batch) or event).at)]


NO_STATE_REPO = (
    "no state repo for this scope: its state stays in this workspace and is never pushed. "
    "Run `fr triage collect` at a terminal to choose one (cloud-triage R7)."
)


def state_repo_prompt() -> Ask | None:
    """The operator's prompt for the state-repo choice; None when no operator is at a
    terminal (`fr.artifacts.trigger.is_interactive`). Tests replace this factory."""
    if not is_interactive():
        return None

    def ask(question: str, choices: list[str], warning: str | None) -> str | None:
        if warning:
            err_console.print(f"warning: {warning}", markup=False, soft_wrap=True)
        for n, choice in enumerate(choices, 1):
            console.print(f"  {n}. {choice}", markup=False, soft_wrap=True)
        picked: str = typer.prompt(f"{question} [1-{len(choices)}]", default="", show_default=False)
        if not picked.strip():
            return None
        if not picked.strip().isdigit() or not 1 <= int(picked) <= len(choices):
            return picked.strip()  # refused by the decision, naming the choices
        choice = choices[int(picked) - 1]
        if choice == NEW_REPO:
            name: str = typer.prompt("OWNER/REPO of the new repo (create it yourself, private)")
            return name.strip() or None
        return choice

    return ask


def _declared_state_repo(repo: str, workspace: Path | None) -> str | None:
    """The `triage.state_repo` a settle collect takes for one-repo scope *repo* (R20): the
    product repo's settings, read through the forge, outside stealth. Under stealth none is
    read at all (R20 amended, decision p6-stealth-ignores-declared, lens review
    l-errors-r6): the product repo may not decide where stealth's state goes, and the
    tracking repo is the state repo, or, when it is no forge repo, the state stays local."""
    from fr.triage import state_home

    start = workspace if workspace is not None else Path.cwd()
    stealthy, _ = state_home.stealth_tracking(start)
    if stealthy:
        return None
    return read_declared_state_repo(make_forge(), repo)


def _settle_state_repo(target_dir: Path, facts: Facts, *, workspace: Path | None = None) -> None:
    """Decide where the scope's state ref lives on its first collect (R6, R7, §B; spec
    2026-11-19 R19, R20), from the scope's repos, the visibility collect just recorded, a
    one-repo scope's declared `triage.state_repo` and the stealth workspace it is collected
    from, and write it to `scope-durable.yaml` and the `scope.yaml` mirror. Decided once: an
    existing `state_repo` is never asked again (a different declared one is `fr triage
    check`'s mismatch). Undecided (non-interactive, or a stealth tracking repo that is no
    forge repo), it warns, once per collect, and the state stays local."""
    from fr.triage.state_home import stealth_tracking

    durable = load_durable(target_dir)
    if durable.state_repo:
        return
    declared = next(iter(facts.state_repo_declared.values()), None)
    stealthy, tracking = stealth_tracking(workspace if workspace is not None else Path.cwd())
    if stealthy and tracking is None:
        err_console.print(
            f"warning: this stealth workspace's tracking repo is no forge repo, so it cannot "
            f"keep the state ref, and the product repo may not. {NO_STATE_REPO}",
            markup=False,
            soft_wrap=True,
        )
        return
    chosen = decide_state_repo(
        facts.repos, facts.visibility, state_repo_prompt(), declared=declared, stealth=tracking
    )
    if chosen is None:
        err_console.print(f"warning: {NO_STATE_REPO}", markup=False, soft_wrap=True)
        return
    write_durable(target_dir, durable.model_copy(update={"state_repo": chosen}))
    mirror_state_repo(target_dir, chosen)


def make_pacer(
    target: Path,
    *,
    quota_floor: float | None,
    interval_s: float,
    forge: Callable[[], Any],
    now: Callable[[], datetime],
) -> Pacer:
    """The pacing every loop shares (spec 2026-10-12-quota-pacing): the floor from
    `--quota-floor` or the host file, the adapter `forge.api` names, `pacing.json` in *target*.
    A floor or `forge.api` fr cannot use is refused (exit 2), naming where it came from (R6)."""
    try:
        floor, api = forgeapi.quota_floor(quota_floor), forgeapi.resolve()
    except forgeapi.ForgeApiError as exc:
        err_console.print(f"[red]error:[/red] {escape(str(exc))}", soft_wrap=True)
        raise typer.Exit(code=2) from exc

    def warn(message: str) -> None:
        err_console.print(f"[yellow]warning:[/yellow] {escape(message)}", soft_wrap=True)

    return Pacer(
        target, floor=floor, interval_s=interval_s, api=api, forge=forge, now=now, warn=warn
    )


def plan_paced_pass(
    pacer: Pacer,
    scope: Scope,
    target: Path,
    forge: Prober,
    *,
    essential: bool,
    board: bool = False,
    wake: Iterable[str] = (),
) -> PassPlan:
    """Probe, then decide the pass (spec 2026-10-12-quota-pacing R7-R11): the drive's pass
    and the board's watch plan through this one function, over the facts and judgements
    on disk. *wake*: the repos a freed slot wakes (`Pacer.plan`)."""
    previous = _previous_facts(target / "facts.json", scope)
    path = target / "judgements.yaml"
    try:
        judgements = load_judgements(path) if path.exists() else None
    except TriageError:
        judgements = None  # the collect refuses it, naming the file
    if previous is not None:
        repos = list(previous.repos)
    elif scope.kind == "repo":
        repos = [scope.target]
    else:
        repos = list(scope.repos)
    sid = scope_id(scope)
    return pacer.plan(
        forge,
        repos=repos,
        facts=previous,
        judgements=judgements,
        digest=judgements_digest(path),
        essential=essential,
        board=board,
        releasing=releasing_repos(judgements, sid),
        marks=None if board else queue_marks(judgements, sid),  # the board runs no queue
        tips={} if board else train_tips(judgements, sid),
        wake=wake,
    )


def rate_limit_reason(facts: Facts) -> str | None:
    """A rate limit that did not raise: a repo skipped, a judged key unviewed (R2)."""
    for reason in [s.reason for s in facts.skipped] + [u.reason for u in facts.unviewed]:
        if is_rate_limited(reason):
            return reason
    return None


def _known_repos(scope: Scope, previous: Facts | None, features: Iterable[Feature]) -> Facts:
    """*previous*, or facts of nothing, over every repo *scope* is known to hold before the
    forge is read: those of *previous* and the scope's own, and in an org the repos ranked
    charts name."""
    own: Sequence[str] = [scope.target] if scope.kind == "repo" else scope.repos
    if scope.kind == "org":
        named = [f.chart.partition(":")[0] for f in features if f.chart is not None]
        own = [f"{scope.owner}/{name}" for name in named]
    known = {r.lower(): r for r in [*own, *(previous.repos if previous else ())]}
    repos = list(known.values())
    if previous is not None:
        return previous.model_copy(update={"repos": repos})
    return Facts(
        schema=FACTS_SCHEMA, scope=scope.target, kind=scope.kind, collected_at="", repos=repos,
        issues=[],
    )  # fmt: skip


def _previous_facts(path: Path, scope: Scope) -> Facts | None:
    """The previous collect's facts for *scope*; None when there is no usable file.

    Only an optimisation (review r2p-f3, gh#911): a missing, unreadable,
    older-schema or other-scope facts.json just means every dispatched batch is
    looked up and every judged closed issue viewed again.
    """
    if not path.exists():
        return None
    try:
        facts = load_facts(path)
    except TriageError:
        return None
    return facts if facts.matches(scope) else None


def _load_state(
    scope: Scope,
    dir_override: Path | None,
    workspace: Path | None,
    *,
    read_only: bool = False,
    locked: bool = False,
    acts: bool = False,
) -> tuple[Path, Facts, Judgements]:
    """The scope's facts and judgements, through the `fr.triage.model` loaders.

    No facts.json is an error naming `collect`, and so are facts collected for
    another scope (a `--dir` can point anywhere, gh#886); no judgements.yaml is
    allowed — everything is then unranked.
    `read_only` disables ref synchronization, exclusion writes and legacy import; all
    other callers keep their original preparation and sync behavior by default.
    `locked` makes the ref fetch and push hold the state-write lock, and `acts` refuses a
    directory that is not the scope's confirmed writer (`resolve_state_dir`).
    """
    target_dir = (
        resolve_state_dir(scope, dir_override, workspace, sync=False, prepare=False, acts=acts)
        if read_only
        else resolve_state_dir(scope, dir_override, workspace, locked=locked, acts=acts)
    )
    facts_path = target_dir / "facts.json"
    if not facts_path.exists():
        flag = "org" if scope.kind == "org" else "repo"
        fail(f"no facts at {facts_path}; run `fr triage collect --{flag} {scope.target}` first")
    judgements_path = target_dir / "judgements.yaml"
    try:
        facts = load_scope_facts(facts_path, scope)
        judgements = (
            load_judgements(judgements_path)
            if judgements_path.exists()
            else Judgements.model_validate({"schema": 1})
        )
    except TriageError as exc:
        fail(str(exc))
    return target_dir, facts, judgements


def _withheld_line(issue: Issue, why: str) -> str:
    """An ineligible issue as check prints it: key, URL, author and reason, never its title
    (2026-11-22-triage-hardening R1)."""
    author = issue.author or "author not read"
    return f"{escape(issue.key)}  {escape(issue.url)}  ({escape(author)}: {escape(why)})"


@triage_app.command("check")
def check_command(
    repo: RepoOpt = None,
    org: OrgOpt = None,
    dir_override: DirOpt = None,
    workspace: WorkspaceOpt = None,
    as_json: bool = typer.Option(False, "--json", help="Emit check sets as JSON."),
) -> None:
    """Report unranked issues and PRs, settled, orphaned, unreachable, stale, unplaced,
    duplicate candidates, duplicates, awaiting live and more.

    Exits 0 whatever the sets hold; 2 when facts.json is missing or a state file is
    unreadable.
    """
    scope = _scope(repo, org)
    _, facts, judgements = _load_state(scope, dir_override, workspace)
    try:
        me: str | None = scope_id(scope)
    except TriageError as exc:  # a broken host id: the claim sets are left out, never fatal
        err_console.print(f"[yellow]warning:[/yellow] {escape(str(exc))}", soft_wrap=True)
        me = None
    target = resolve_state_dir(scope, dir_override, workspace, sync=False, prepare=False)
    try:
        recorded = load_durable(target).state_repo
    except TriageError as exc:  # a broken scope-durable.yaml: the mismatch set is left out
        err_console.print(f"[yellow]warning:[/yellow] {escape(str(exc))}", soft_wrap=True)
        recorded = None
    result = classify(facts, judgements, me=me, now=datetime.now(UTC), recorded_state_repo=recorded)
    overlap = checked_report(judgements, facts, source_for_clones(Path.cwd(), None))
    if as_json:
        document = {**result.to_json(), "plan_overlap": report_json(overlap)}
        print(json.dumps(document, indent=2, ensure_ascii=False))
        return
    console.print(f"[bold]skipped repos[/bold] ({len(result.skipped)}) — not collected")
    for repo, why in result.skipped:
        console.print(f"  {escape(repo)}  {escape(why)}", soft_wrap=True)
    console.print(
        f"[bold]config ignored[/bold] ({len(result.config_ignored)}) — written for a newer fr: "
        "upgrade fr to read these keys"
    )
    for repo, keys in result.config_ignored:
        console.print(f"  {escape(repo)}  {escape(', '.join(keys))}", soft_wrap=True)
    console.print(
        f"[bold]state repo mismatch[/bold] ({len(result.state_repo_mismatch)}) — the repo's "
        "settings name another state repo; the recorded one is kept"
    )
    for repo_name, declared, kept in result.state_repo_mismatch:
        console.print(
            f"  {escape(repo_name)}  declares {escape(declared)}, records {escape(kept)}",
            soft_wrap=True,
        )
    console.print(
        f"[bold]queue release unstated[/bold] ({len(result.release_unstated)}) — the repo's "
        "`queue:` block leaves `release:` out and defaults to none; set `release: train` to "
        "release with the queue or `release: none` to make the default explicit"
    )
    for repo_name in result.release_unstated:
        console.print(f"  {escape(repo_name)}  add `release:` under `queue:`", soft_wrap=True)
    if result.release_refused:
        console.print(f"[bold]queue release refused[/bold] ({len(result.release_refused)})")
        for repo_name, why in result.release_refused.items():
            console.print(f"  {escape(repo_name)}  {escape(why)}", soft_wrap=True)
    console.print(
        f"[bold]closed in progress[/bold] ({len(result.closed_in_progress)}) — closed, still "
        f"labelled fr:in-progress or fr:claimed; {CLEARING_RULE}"
    )
    for state in ("stale", "release-pending", "held"):
        for e in (e for e in result.closed_in_progress if e.state == state):
            title = escape(e.title) if e.title else "[dim]title withheld[/dim]"
            console.print(f"  {escape(e.key)}  {state}  {title}", soft_wrap=True)
    console.print(f"[bold]unranked[/bold] ({len(result.unranked)}) — open, no judgement")
    for i in result.unranked:
        console.print(f"  {escape(i.key)}  {escape(i.title)}", soft_wrap=True)
    console.print(f"[bold]unranked PRs[/bold] ({len(result.unranked_prs)}) — open, no judgement")
    for pr in result.unranked_prs:
        console.print(
            f"  {_pr_line(pr)}",
            soft_wrap=True,
        )
    console.print(
        "[bold]closed parents with open children[/bold] "
        f"({len(result.closed_parents_with_open_children)})"
    )
    for parent, children in result.closed_parents_with_open_children.items():
        console.print(f"  {parent}: {', '.join(children)}", markup=False)
    console.print(
        "[bold]parents with all children closed[/bold] "
        f"({len(result.parents_with_all_children_closed)})"
    )
    for parent in result.parents_with_all_children_closed:
        console.print(f"  {parent}", markup=False)
    console.print(
        f"[bold]open epics without a feature[/bold] ({len(result.open_epics_without_feature)})"
    )
    for parent in result.open_epics_without_feature:
        console.print(f"  {parent}", markup=False)
    console.print(f"[bold]settled[/bold] ({len(result.settled)}) — judged, now closed or merged")
    for i in result.settled:
        console.print(f"  {escape(i.key)}  {i.stage}  {escape(i.title)}", soft_wrap=True)
    console.print(
        f"[bold]settled PRs[/bold] ({len(result.settled_prs)}) — judged, now closed or merged"
    )
    for pr in result.settled_prs:
        console.print(
            f"  {escape(issue_key(pr.repo, pr.number))}  {pr.state.lower()}  "
            f"{escape(pr.url)}  {_pr_title(pr)}",
            soft_wrap=True,
        )
    console.print(f"[bold]orphaned[/bold] ({len(result.orphaned)}) — judged, found nowhere")
    for key in result.orphaned:
        console.print(f"  {escape(key)}", soft_wrap=True)
    console.print(
        f"[bold]unreachable[/bold] ({len(result.unreachable)}) — judged, the forge would "
        "not show it; not orphaned"
    )
    for u in result.unreachable:
        console.print(f"  {escape(u.key)}  {escape(u.reason)}", soft_wrap=True)
    console.print(
        f"[bold]stale dispatch[/bold] ({len(result.stale)}) — fr:in-progress, batch marker "
        "older than the repo's threshold, no linked PR"
    )
    for st in result.stale:
        console.print(
            f"  {escape(st.key)}  {st.days}d since {escape(st.marker_at)}  {escape(st.title)}",
            soft_wrap=True,
        )
    console.print(
        f"[bold]unplaced[/bold] ({len(result.unplaced)}) — open, in no open batch, "
        "feature group or parked"
    )
    for i in result.unplaced:
        console.print(f"  {escape(i.key)}  {escape(i.title)}", soft_wrap=True)
    console.print(
        f"[bold]awaiting live[/bold] ({len(result.awaiting_live)}) — open, fr:awaiting-live: "
        "merged, a post-merge row still awaits its walk; not ranked or proposed"
    )
    for i in result.awaiting_live:
        console.print(f"  {escape(i.key)}  {escape(i.title)}", soft_wrap=True)
    console.print(
        f"[bold]debt digests[/bold] ({len(result.debt_digests)}) — open, carrying the debt "
        "marker; not ranked or proposed"
    )
    for i in result.debt_digests:
        console.print(f"  {escape(i.key)}  {escape(i.title)}", soft_wrap=True)
    console.print(
        f"[bold]untrusted digests[/bold] ({len(result.untrusted_digests)}) — open, carrying the "
        "debt marker, by no trusted author: ignored, never read for figures"
    )
    for i in result.untrusted_digests:
        why = issue_reason(i, facts) or "carries the debt marker, not by the debt workflow"
        console.print(f"  {_withheld_line(i, why)}", soft_wrap=True)
    console.print(
        f"[bold]owed[/bold] ({len(result.owed)}) — open, fr:owed: an operator action is owed; "
        "not ranked or proposed"
    )
    for i in result.owed:
        console.print(f"  {escape(i.key)}  {escape(i.title)}", soft_wrap=True)
    console.print(
        f"[bold]obsolete batches[/bold] ({len(result.obsolete_batches)}) — never dispatched, "
        "every member closed or awaiting live: nothing left to do; retire each"
    )
    for bid in result.obsolete_batches:
        console.print(
            f"  {escape(bid)}  fr triage batch cancel {escape(bid)} --yes", soft_wrap=True
        )
    console.print(
        f"[bold]stale members[/bold] ({len(result.stale_members)}) — proposed batches with a "
        "member already closed: edit them before they dispatch"
    )
    for bid, keys in result.stale_members.items():
        console.print(f"  {escape(bid)}  closed: {escape(', '.join(keys))}", soft_wrap=True)
    console.print(
        f"[bold]untrusted[/bold] ({len(result.untrusted)}) — open, by an author intake does not "
        "admit: never judged, ranked or batched; an operator admits one with "
        "`fr triage admit <key>`"
    )
    for i, why in result.untrusted:
        console.print(f"  {_withheld_line(i, why)}", soft_wrap=True)
    console.print(
        f"[bold]ignored claims[/bold] ({len(result.ignored_claims)}) — claim markers by an "
        "account that is not trusted: other hosts ignore its claims"
    )
    for c in result.ignored_claims:
        for login in c.authors:
            # Anyone can post a claim-shaped marker, and pr_authors also grants intake
            # trust: the advice is conditional and names its cost (p1-sec-claim-advice).
            console.print(
                f"  {escape(c.key)}  {escape(login)}: claim marker ignored (not a trusted "
                f"login or member). If {escape(login)} is one of your driving accounts, add "
                f"it to pr_authors in {escape(c.repo)}'s .fr/triage.yaml (this also admits "
                "its issues to batches); otherwise ignore it.",
                soft_wrap=True,
            )
    console.print(
        f"[bold]no severity[/bold] ({len(result.no_severity)}) — open, judged, no severity"
    )
    for i in result.no_severity:
        console.print(f"  {escape(i.key)}  {escape(i.title)}", soft_wrap=True)
    console.print(
        f"[bold]duplicate unknown[/bold] ({len(result.duplicate_unknown)}) — `duplicate_of` "
        "names an issue the facts do not hold"
    )
    for key in result.duplicate_unknown:
        console.print(f"  {escape(key)}", soft_wrap=True)
    console.print(
        f"[bold]duplicate chained[/bold] ({len(result.duplicate_chained)}) — `duplicate_of` "
        "names an issue that is itself a duplicate (a chain or a cycle)"
    )
    for key in result.duplicate_chained:
        console.print(f"  {escape(key)}", soft_wrap=True)
    console.print(
        f"[bold]duplicate candidates[/bold] ({len(result.candidates)}) — open issues that "
        "may duplicate each other; judge each group"
    )
    for g in result.candidates:
        console.print(f"  {escape(', '.join(g.keys))}", soft_wrap=True)
        for p in g.pairs:
            console.print(
                f"    {escape(p.a)} ~ {escape(p.b)}: {escape('; '.join(p.reasons))}", soft_wrap=True
            )
    console.print(
        f"[bold]duplicates[/bold] ({len(result.duplicates)}) — judged duplicate_of an "
        "original; the printed command is never run by fr"
    )
    for d in result.duplicates:
        console.print(f"  {escape(d.key)} → {escape(d.original)} ({d.state})", soft_wrap=True)
        console.print(f"    {escape(d.command or d.reason)}", soft_wrap=True)
    print_claim_sets(result.claims)
    console.print(
        f"[bold]plan overlap[/bold] ({len(overlap.overlaps)}) — unmerged batches whose plans "
        "name the same files"
    )
    for o in overlap.overlaps:
        waves = f"waves {o.wave_a if o.wave_a is not None else '-'}/"
        waves += str(o.wave_b if o.wave_b is not None else "-")
        console.print(
            f"  {escape(o.a)}  {escape(o.b)}  {waves}  {escape(', '.join(o.paths))}",
            soft_wrap=True,
        )
        console.print(f"    {escape(fix_text(o.a, o.b))}", soft_wrap=True)
    for batch_id, why in overlap.unread:
        console.print(f"  not compared  {escape(batch_id)}  {escape(why)}", soft_wrap=True)


@triage_app.command("clean-labels")
def clean_labels_command(
    yes: bool = typer.Option(
        False, "--yes", help="Write; without it, print what would be removed."
    ),
    repo: RepoOpt = None,
    org: OrgOpt = None,
    dir_override: DirOpt = None,
    workspace: WorkspaceOpt = None,
) -> None:
    """Remove `fr:in-progress` and `fr:claimed` from closed issues that still carry them
    (board-truth R3; post-merge truth R2).

    Targets are the facts' `stale` closed-but-in-progress entries (`check` lists them);
    release-pending and held ones are never touched here (the next `claim sync --yes` or
    drive pass settles the former). With --yes each target is re-read first and left alone
    if it is open again or another scope's claim now stands; otherwise both labels come
    off in one edit. Dry-run without --yes. A per-issue failure is reported and the rest
    continue; the exit is then 1."""
    from datetime import UTC, datetime

    from fr.commands import triage_batch_cmd
    from fr.ghclient import UnsupportedBatchOps, UnsupportedForgeOperation
    from fr.hostclient import FORGE_ERRORS
    from fr.labels import FR_CLAIMED, FR_IN_PROGRESS
    from fr.triage import claim_writes as cw

    scope = _scope(repo, org)
    target, facts, _ = _load_state(scope, dir_override, workspace, acts=yes)
    targets = clean_label_targets(facts)
    if not targets:
        console.print("nothing to clean", markup=False)
        return
    both = f"{FR_CLAIMED.name} and {FR_IN_PROGRESS.name}"
    if not yes:
        for t in targets:
            console.print(
                f"would remove {both} from {t.key}  {t.title or '(title withheld)'}",
                markup=False,
                soft_wrap=True,
            )
        console.print("nothing written; re-run with --yes to write", markup=False)
        return
    env = triage_batch_cmd.claim_env(target, facts)
    failed = 0
    for t in targets:
        parts = urlparse(t.url)
        owner_repo = "/".join(parts.path.strip("/").split("/")[:2])
        number = int(t.key.rpartition("#")[2])
        try:
            client = triage_batch_cmd.make_client(f"https://{parts.hostname}/{owner_repo}")
            if isinstance(client, UnsupportedBatchOps):  # glab/tea: GitHub-only (§3.J)
                raise UnsupportedForgeOperation("clean-labels", client.backend)
            out = cw.settle_closed(
                client,
                owner_repo,
                number,
                me=env.me,
                now=datetime.now(UTC),
                trusted=env.trusted(owner_repo),
            )
            if out == cw.Done("none"):
                console.print(
                    f"skipped {t.key}: open again, or another scope's claim now stands",
                    markup=False,
                )
            else:
                console.print(f"removed {both} from {t.key}", markup=False)
        except UnsupportedForgeOperation as exc:
            fail(str(exc))
        except FORGE_ERRORS as exc:
            failed += 1
            console.print(f"failed {t.key}: {exc}", markup=False, soft_wrap=True)
    if failed:
        raise typer.Exit(1)


def print_claim_sets(sets: ClaimSets) -> None:
    """R7's three sets, shared by `check` and `claim list`."""
    console.print(
        f"[bold]held elsewhere[/bold] ({len(sets.held_elsewhere)}) — open, another scope's "
        "un-released claim holds it; this scope keeps hands off"
    )
    for h in sets.held_elsewhere:
        console.print(
            f"  {escape(h.key)}  {escape(h.claim.signer)}  batch {escape(h.claim.batch)}  "
            f"expires {escape(h.claim.expires)}  {escape(h.title)}",
            soft_wrap=True,
        )
    console.print(
        f"[bold]expired claims[/bold] ({len(sets.expired_claims)}) — un-released, past its "
        "expiry; still holds until `fr triage claim take` or `release`"
    )
    for e in sets.expired_claims:
        console.print(
            f"  {escape(e.key)}  {escape(e.claim.signer)}  batch {escape(e.claim.batch)}  "
            f"expired {escape(e.claim.expires)}",
            soft_wrap=True,
        )
    console.print(
        f"[bold]claims owed[/bold] ({len(sets.claims_owed)}) — this scope owes a claim the "
        "facts show unwritten; `fr triage claim sync --yes` writes it"
    )
    for o in sets.claims_owed:
        console.print(f"  {escape(o.key)}  batch {escape(o.batch)}", soft_wrap=True)


MatrixOpt = Annotated[
    Path | None,
    typer.Option(
        "--matrix",
        help="Checkout whose acceptance fragments to track (default: this checkout).",
    ),
]
OpenOverviewOpt = Annotated[bool, typer.Option("--open", help="Open Overview in a browser.")]


def say_warning(text: str) -> None:
    err_console.print(f"[yellow]warning:[/yellow] {escape(text)}", soft_wrap=True)


class PageWritten(NamedTuple):
    """What a page writer wrote: the page's path, the parenthetical its command prints,
    and what only some writers have (Overview's snapshot, the architecture's
    measurement the driver reuses)."""

    path: Path
    detail: str
    snapshot: Snapshot | None = None
    measured: Measurement | None = None


def _page_manifest(
    target_dir: Path,
    key: str,
    generated: tuple[str, ...],
    moved: dict[str, str],
    warn: Callable[[str], None],
    renamed: Mapping[str, str] | None = None,
    renamed_as: Mapping[str, str] | None = None,
) -> tuple[Any, list[str]]:
    """Page *key*'s resolved manifest and its page notes (R3, R4): the fragment-directory
    fallback and the generated sections the manifest does not name, which come after its
    entries, each also said to *warn* with each section another page owns and each entry that
    named a section of *renamed* (old name to new; *renamed_as* words a new one), plus a
    warning per manifest entry with no file. The page says the moved and renamed ones itself.
    A broken manifest raises `TriageError`."""
    folder, fallback = fragment_dir(target_dir, key)
    resolved = resolve_manifest(folder, generated, moved, renamed)
    for name in resolved.missing:
        warn(f"manifest entry {name} has no file in {folder.name}/")
    notes = [fallback] if fallback else []
    notes += [f"{page(key).title}: {a}" for a in appended_notes(resolved)]
    said = [*moved_notes(resolved), *renamed_notes(resolved, renamed_as)]
    for note in [*notes, *(f"{page(key).title}: {m}" for m in said)]:
        warn(note)
    return resolved, notes


def refuse(exc: TriageError) -> typer.Exit:
    """A page writer's refusal as the command's exit 2."""
    err_console.print(f"[red]error:[/red] {escape(str(exc))}", soft_wrap=True)
    return typer.Exit(code=2)


def write_overview(
    scope: Scope,
    target: Path,
    *,
    now: datetime,
    warn: Callable[[str], None] = say_warning,
    loader: Callable[[str], Any] | None = None,
    prefix: str = DEFAULT_WORKSPACE_PREFIX,
    ci_none: Collection[str] | None = None,
    matrix: Path | None = None,
    checkouts: Mapping[str, Path | None] | None = None,
    rerun_memo: RerunMemo | None = None,
    told: DriverVerdicts | None = None,
    scope_args: Sequence[str] | None = None,
) -> PageWritten:
    """Render the Overview, Roadmap and Issues pages into the state directory *target* from
    the facts and judgements on disk (spec 2026-11-18-triage-pages-ux §C), with *now* as the
    render time. The scope's charts are read once, from the clones in *checkouts* or the one
    it runs in, and the initiatives built once, for Roadmap and Next up (roadmap-priority
    R1, R18); a clone that cannot be read is a Roadmap note. Needs you now reads sessions
    through *loader* and *prefix*, and the repos judged `ci none` from *ci_none* (the local
    clone's when None). *matrix* is the checkout
    whose acceptance rows the snapshot counts. Needs you now judges by the driver's live answers
    (triage-board-fixes R4), read through the clones in *checkouts* or the one it runs in
    and with what a driver knows (*rerun_memo*, *told*); what could not be read is a page
    note. Its printed commands carry *scope_args* (the facts' scope when None). Raises
    `TriageError` for a broken manifest. Takes no snapshot into the store: the caller stores
    the one it returns, or not."""
    from fr.commands.triage_kanban_cmd import (  # it imports this
        board_final_envs,
        board_gated,
        board_reads,
        local_ci_none,
        read_sessions,
        session_page_notes,
    )
    from fr.triage import charts, drive_limits, page_notes
    from fr.triage.activity import wait_rows
    from fr.triage.roadmap import initiatives
    from fr.triage.roadmap_render import render_roadmap
    from fr.triage.session_watch import page_record

    _, facts, judgements = _load_state(scope, target, None, read_only=True)
    snap = take_snapshot(facts, judgements, acceptance=acceptance_rows(matrix))
    since = diff_snapshots(previous_snapshot(target, snap), snap)
    overview_resolved, overview_notes = _page_manifest(
        target, "overview", OVERVIEW_GENERATED, OVERVIEW_MOVED, warn
    )
    issues_resolved, issues_notes = _page_manifest(
        target, "issues", ISSUES_GENERATED, ISSUES_MOVED, warn, ISSUES_RENAMED, ISSUES_RENAMED_AS
    )
    # A blocked session's own note, from a runner that gives one (cloud-triage R15); a
    # runner that cannot say leaves Needs you now as it was. Every runner is asked, as for
    # Batches, so both pages give the same notes (super-fr#2383).
    session_reads = read_sessions(judgements, facts, prefix=prefix, target=target, loader=loader)
    noted = session_reads.session_notes
    # the batch sessions' statuses those runners gave, by batch id (an owed hand-back's Need)
    sessions = {
        b.id: status for b in judgements.batches
        if (repo := batch_repo(b, facts)) is not None
        and (status := session_reads.statuses.get(batch_item_id(repo, b.id))) is not None
    }  # fmt: skip
    present = pages_present(target, "overview", "roadmap", "issues")
    read = charts.read_charts(facts, checkouts)
    found = initiatives(facts, judgements, read)
    out = target / page("overview").file
    if ci_none is None:
        ci_none, unread = local_ci_none(facts)
        overview_notes = [*overview_notes, *unread]
    reads = board_reads(facts, judgements, ci_none, checkouts, rerun_memo, told,
                        scope_args=scope_args)  # fmt: skip
    # the open waits for an answer (wait-alerts R8): the record, observed here in memory
    final_envs, gated = board_final_envs(facts), board_gated(facts)  # git reads: once a page
    limits, unusable = drive_limits.load_record(target)  # Next up plans with them (R11)
    unread_notes, missed = session_page_notes(judgements, facts, session_reads, limits, now)
    record, record_notes = page_record(
        target, facts, judgements, session_reads.observed, prefix=prefix, now=now,
        missed=missed, ci_none=ci_none, final_envs=final_envs, gated=gated, reads=reads,
    )  # fmt: skip
    overview = render_overview(
        facts, judgements, since, overview_resolved,
        board=(target / page("batches").file).is_file(), session_notes=noted,
        ci_none=ci_none, stops=load_stops(target), present=present,
        notes=[*unread_notes, *overview_notes, *reads.notes, *session_reads.notes,
               *record_notes,
               *page_notes.limits_notes(limits, unusable, unread_notes, session_reads.unread)],
        rendered_at=now,
        driver=view_inputs(target), sessions=sessions, final_envs=final_envs,
        gated=gated, reads=reads, waits=wait_rows(record, now), limits=limits, roadmap=found,
    )  # fmt: skip
    roadmap = render_roadmap(facts, judgements, found, read, present=present, rendered_at=now)
    issues = render_issues(
        facts, judgements, since, issues_resolved, present=present, notes=issues_notes,
        rendered_at=now,
    )  # fmt: skip
    write_text_atomic(out, overview)
    write_text_atomic(target / page("roadmap").file, roadmap)
    write_text_atomic(target / page("issues").file, issues)
    for key in ("overview", "issues"):
        try:
            remove_legacy(target, key)
        except OSError as exc:
            warn(f"the {page(key).title} page's old file was not removed: {exc}")
    refresh_navs(target, "overview", warn=warn_nav)
    detail = (
        f"{out}, {page('roadmap').file} and {page('issues').file} "
        f"({plural(len(facts.issues), 'issue')}, {plural(len(found), 'initiative')})"
    )
    return PageWritten(out, detail, snap)


@triage_app.command("overview")
def overview_command(
    repo: RepoOpt = None,
    org: OrgOpt = None,
    dir_override: DirOpt = None,
    workspace: WorkspaceOpt = None,
    open_: OpenOverviewOpt = False,
    matrix: MatrixOpt = None,
) -> None:
    """Write the Overview, Roadmap and Issues pages from facts.json, judgements.yaml and the charts.

    Roadmap reads the scope's charts from the clone this command runs in, at the last fetched
    commit of the branch that holds them; it fetches nothing.

    Also stores a snapshot of what the board shows under `snapshots/` in the state
    directory (the latest 30 are kept; one identical to the latest is not stored);
    Overview's "Since last report" is the diff against the last DIFFERENT readable one.
    The effective acceptance matrix is read only for a single repo whose checkout you
    are in, or from the checkout --matrix names.
    """
    scope = _scope(repo, org)
    target_dir, facts, judgements = _load_state(scope, dir_override, workspace)
    if matrix is not None:
        from fr.acceptance.fold import has_fragments

        if not matrix.is_dir() or not has_fragments(matrix):
            err_console.print(
                f"[red]error:[/red] no acceptance fragments in {escape(str(matrix))}",
                soft_wrap=True,
            )
            raise typer.Exit(code=2)
        matrix_path: Path | None = matrix
    else:
        matrix_path = matrix_for_scope(scope.target if scope.kind == "repo" else None, Path.cwd())
    from fr.commands.triage_kanban_cmd import scope_args  # it imports this

    args = scope_args(repo, org, dir_override, workspace)  # its commands' own (p2-r15)
    try:
        written = write_overview(
            scope, target_dir, now=datetime.now(UTC), matrix=matrix_path, scope_args=args
        )
    except TriageError as exc:
        raise refuse(exc) from exc
    out = written.path
    # Stored only once the page exists, and only when the board differs from the latest
    # snapshot: a re-render with nothing new must not erase "Since last report".
    snap = written.snapshot
    if snap is not None and snap != latest_snapshot(target_dir):
        store_snapshot(
            target_dir,
            snap,
            datetime.now(UTC),
            warn=lambda m: err_console.print(f"warning: {escape(m)}", soft_wrap=True),
        )
    console.print(f"wrote {written.detail}", markup=False, soft_wrap=True)
    if open_:
        webbrowser.open(out.resolve().as_uri())


@triage_app.command("backlog", hidden=True)
@triage_app.command("render", hidden=True)
def old_overview_command(
    ctx: typer.Context,
    repo: RepoOpt = None,
    org: OrgOpt = None,
    dir_override: DirOpt = None,
    workspace: WorkspaceOpt = None,
    open_: OpenOverviewOpt = False,
    matrix: MatrixOpt = None,
) -> None:
    """An old name of `fr triage overview` (spec 2026-12-batch-triage-shell R10): says the new
    one, then runs it."""
    err_console.print(
        f"fr triage {ctx.info_name} is now fr triage overview", markup=False, soft_wrap=True
    )
    overview_command(
        repo=repo, org=org, dir_override=dir_override, workspace=workspace, open_=open_,
        matrix=matrix,
    )  # fmt: skip

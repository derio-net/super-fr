"""`fr triage state export|import|push|fetch|writer` (spec 2026-10-05-triage-pages-goal, R12,
§H; `writer`: derio-net/super-fr#2417, whether the directory may write the state branch).

The same scope options as every `fr triage` verb. `<dir>/<scope>/` is the repo-side
root: `export --to <dir>` writes it, `import --from <dir>` reads it. Both print every
file they copied and every file they skipped. Neither reads or writes a registered
artifact, so `triage` stays in `READ_ONLY_COMMANDS`. Exit codes: 0 success; 2 usage, a
repo-side root that is a symlink or leaves the given directory, an export over a file changed
in the repo since the last export or over a bad record (spec 2026-11-27-export-drift R3), or
an `--only` path that is not plain or names no durable file (R5), or an import whose state-write
lock stayed held for `--wait` seconds or is not enforced (spec 2026-11-30-queue-followups-2 R13):
nothing is read or written.
"""

from __future__ import annotations

import os
import subprocess
from contextlib import ExitStack
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, NoReturn

import typer
import yaml
from rich.markup import escape

import fr.commands.triage_cmd as triage_cmd
from fr._hosts import redact_url
from fr.artifacts.atomic import write_text_atomic
from fr.commands.triage_cmd import (
    DirOpt,
    OrgOpt,
    RepoOpt,
    WorkspaceOpt,
    console,
    err_console,
    resolve_state_dir,
    triage_app,
)
from fr.hostclient import FORGE_ERRORS, client_for_backend
from fr.triage import gitseam, state_home
from fr.triage.batch import save_closeouts
from fr.triage.drive_lock import live_driver
from fr.triage.errors import TriageError
from fr.triage.export_remotes import remote_slug
from fr.triage.lease import load_lease
from fr.triage.model import Scope, legacy_state_dir, load_scope_facts, parse_judgements
from fr.triage.operation_lock import state_write_lock
from fr.triage.privacy import (
    EXPORT_DESTINATION,
    VisibilityUnreadable,
    durable_files,
    guard_state,
)
from fr.triage.reconcile_closeout import prove, select
from fr.triage.scope_config import HOST_ID_ENV, host_id_path, load_durable, scope_id
from fr.triage.state_ref import (
    BASE_FILE,
    StateRefLandedError,
    fetch_state,
    local_tree,
    push_state,
    read_base,
    ref_name,
    ref_tree,
)
from fr.triage.state_sync import (
    ExportBlocked,
    SyncReport,
    check_scope_name,
    drift_stop_text,
    export_state,
    import_state,
)
from fr.yamlio import StrictLoader

state_app = typer.Typer(
    name="state",
    help="Copy a scope's durable state (judgements, origins, manifests, fragments, "
    "snapshots, definition record) to a repo directory and back, or push and fetch its "
    "state ref.",
    no_args_is_help=True,
)
triage_app.add_typer(state_app)


def _refuse(exc: TriageError) -> NoReturn:
    err_console.print(f"[red]error:[/red] {escape(str(exc))}", soft_wrap=True)
    raise typer.Exit(code=2) from exc


def _print(report: SyncReport) -> None:
    for rel in report.copied:
        console.print(f"copied {rel}", markup=False, soft_wrap=True)
    for rel in report.removed:
        console.print(f"removed {rel}", markup=False, soft_wrap=True)
    for skip in report.skipped:
        console.print(f"skipped {skip.path} ({skip.reason})", markup=False, soft_wrap=True)
    gone = f", {len(report.removed)} removed" if report.removed else ""
    console.print(
        f"{len(report.copied)} copied, {len(report.skipped)} skipped{gone}",
        markup=False,
        soft_wrap=True,
    )


def _git(cwd: Path, *args: str) -> subprocess.CompletedProcess[str]:
    # The C locale keeps git's "not a git repository" in English, the one message that lets
    # an export go ahead unchecked; a translated git would refuse a plain directory (p3-r2).
    env = {**os.environ, "LC_ALL": "C", "LANGUAGE": "C"}
    return subprocess.run(
        ["git", "-C", str(cwd), *args], capture_output=True, text=True, check=False, env=env
    )


def _destination_toplevel(write_root: Path) -> Path | None:
    """The git toplevel of *write_root*, or of its nearest existing ancestor. None only when
    git ran and said the directory is in no repository; any other git failure is a refusal,
    so a broken git never reads as "no checkout"."""
    start = write_root.resolve()
    while not start.exists() and start != start.parent:
        start = start.parent
    try:
        done = _git(start, "rev-parse", "--show-toplevel")
    except OSError as exc:
        raise VisibilityUnreadable(
            f"cannot run git to find the checkout of the {EXPORT_DESTINATION} {write_root}: "
            f"{exc}; refusing to export (cloud-triage R8)"
        ) from exc
    if done.returncode == 0 and done.stdout.strip():
        return Path(done.stdout.strip())
    if "not a git repository" in done.stderr.lower():
        return None
    raise VisibilityUnreadable(
        f"git could not read the checkout of the {EXPORT_DESTINATION} {write_root} "
        f"({done.stderr.strip() or 'no output'}); refusing to export (cloud-triage R8)"
    )


def _git_lines(top: Path, what: str, *args: str) -> list[str]:
    done = _git(top, *args)
    if done.returncode != 0:
        raise VisibilityUnreadable(
            f"git could not read the {what} of the {EXPORT_DESTINATION} checkout {top} "
            f"({done.stderr.strip() or 'no output'}); refusing to export (cloud-triage R8)"
        )
    return [line.strip() for line in done.stdout.splitlines() if line.strip()]


def _remote_slugs(top: Path, remotes: list[str]) -> list[str]:
    """The `owner/repo` each URL a write could reach names: for every remote, its fetch URLs
    and every push URL. Each must be on github.com and name a repo, else the visibility
    cannot be read and the export is refused."""
    slugs: list[str] = []
    for remote in remotes:
        urls = [
            *_git_lines(top, "fetch URL", "remote", "get-url", "--all", remote),
            *_git_lines(top, "push URL", "remote", "get-url", "--push", "--all", remote),
        ]
        for url in urls:
            slug = remote_slug(remote, url)
            if slug not in slugs:
                slugs.append(slug)
    return slugs


def _guard_destination(target: Path, to: Path, scope: Scope) -> None:
    """Refuse an export into a destination the guard cannot show is not public while the
    state names a private repo (spec 2026-11-30-forge-text-redaction R6).

    The checkout judged is the one holding the real write root, `<to>/<scope name>` (or its
    nearest existing ancestor). Every remote of it is checked, its fetch URL and every push
    URL, each against the visibility read live. Only a destination in no checkout, or in
    a checkout with no remote at all, is allowed unchecked, and says so; any other failure to
    read git or a remote refuses."""
    write_root = to / check_scope_name(scope.name)
    top = _destination_toplevel(write_root)
    remotes = _git_lines(top, "remotes", "remote") if top is not None else []
    if top is None or not remotes:
        console.print(
            f"{to} has no origin remote: its visibility was not checked",
            markup=False,
            soft_wrap=True,
        )
        return
    client = triage_cmd.make_visibility_client()
    for slug in _remote_slugs(top, remotes):
        guard_state(
            target,
            scope=scope,
            state_repo=slug,
            client_for=lambda _r: client,
            carried=durable_files(target),
            target_kind=EXPORT_DESTINATION,
        )


@state_app.command("export")
def export_command(
    to: Annotated[
        Path, typer.Option("--to", help="Repo directory; the state lands in <dir>/<scope>/.")
    ],
    take_over: Annotated[
        bool,
        typer.Option(
            "--take-over",
            help="Export even though another scope id (another host's scope of this repo) "
            "exported <dir>/<scope>/, and stamp it as this scope's from now on.",
        ),
    ] = False,
    force: Annotated[
        bool,
        typer.Option(
            "--force",
            help="Overwrite files changed in the repo since the last export, and a bad record.",
        ),
    ] = False,
    repo: RepoOpt = None,
    org: OrgOpt = None,
    dir_override: DirOpt = None,
    workspace: WorkspaceOpt = None,
) -> None:
    """Copy the scope's durable state to <dir>/<scope>/. Facts and pages never travel.
    The privacy guard runs first, on the repo the destination checkout's origin names
    (cloud-triage R8, forge-text-redaction R6). Refused when
    another scope id exported that directory, unless --take-over (gh#1101), and when a
    file there changed in the repo since the last export (its record, exported-files),
    unless --force: import that file first to keep the repo's edit."""
    scope = triage_cmd._scope(repo, org)
    target = resolve_state_dir(scope, dir_override, workspace)
    try:
        _guard_destination(target, to, scope)
        report = export_state(
            target,
            to,
            check_scope_name(scope.name),
            owner=scope_id(scope),
            take_over=take_over,
            force=force,
        )
    except ExportBlocked as exc:  # the remedy names this command's scope (p1-r3)
        from fr.commands.triage_kanban_cmd import scope_args

        args = scope_args(repo, org, dir_override, workspace)
        _refuse(TriageError(drift_stop_text(exc, scope_args=args, path=str(to), at=None)))
    except TriageError as exc:
        _refuse(exc)
    _print(report)


RemoteOpt = Annotated[
    str | None,
    typer.Option(
        "--remote",
        help="Where the state ref is pushed and fetched: a git URL or path (default: the "
        "state repo on GitHub).",
    ),
]


def _ref_target(scope: Scope, target: Path, remote: str | None) -> tuple[str, str, str]:
    """(state repo, remote, scope id) for a push or fetch; exit 2 without a state repo."""
    state_repo = load_durable(target).state_repo
    if state_repo is None:
        raise TriageError(
            "this scope has no state repo (scope-durable.yaml): run `fr triage collect` at a "
            "terminal to choose one (cloud-triage R7)"
        )
    return state_repo, remote or triage_cmd.state_remote(state_repo), scope_id(scope)


def _synced(scope: Scope, target: Path) -> tuple[str, str, str, str] | None:
    """A local-only scope, or the exact durable snapshot we may replace. Never fetch
    over the operator's preview or publish unrelated local changes."""
    if load_durable(target).state_repo is None:
        if (target / BASE_FILE).exists():
            raise TriageError("state ref recorded without a state repo; cannot reconcile")
        return None
    if not os.environ.get(HOST_ID_ENV) and not host_id_path().is_file():
        raise TriageError("use the host that owns this scope's state ref")
    repo, remote, sid = _ref_target(scope, target, None)
    ref = ref_name(sid)
    base = read_base(target, remote=remote, ref=ref)
    if (
        not base
        or gitseam.remote_ref(target, remote, ref) != base
        or local_tree(target) != ref_tree(target, base)
    ):
        raise TriageError(f"scope differs from {ref}; use fr triage state fetch and preview again")
    return repo, remote, sid, base


@triage_app.command("reconcile-closeout")
def reconcile_closeout(
    item: Annotated[
        str, typer.Option("--item", help="Exact OWNER/REPO/run/closeout-YYYY-MM-DD-N.")
    ],
    repo: RepoOpt = None,
    org: OrgOpt = None,
    dir_override: DirOpt = None,
    inactive: bool = typer.Option(
        False, "--inactive", help="Confirm the no-PR session has stopped."
    ),
    yes: bool = typer.Option(
        False, "--yes", help="Record the verified outcome and sync the scope."
    ),
) -> None:
    """Preview or record the outcome of one legacy collected close-out holding a move."""
    from fr.commands.triage_batch_cmd import drive_lock

    scope = triage_cmd._scope_of(repo, org)
    try:
        check_scope_name(scope.name)
        target = resolve_state_dir(scope, dir_override, None, sync=False, prepare=False)
        path = target / "judgements.yaml"
        if not path.is_file() or path.is_symlink():
            raise TriageError("no regular judgements.yaml in this scope; use fr triage state fetch")
        if dir_override is None:
            state_home.refuse_older(target)
        with ExitStack() as locks:
            if live_driver(target):
                raise TriageError("a driver holds the scope; stop it first")
            if yes:
                state_home.hold_shared(target)
                locks.enter_context(drive_lock(target))
                locks.enter_context(
                    state_write_lock(target, wait=0, say=typer.echo, what="reconcile close-out")
                )
            lease = load_lease(target)
            if lease and not lease.expired(datetime.now(UTC)):
                raise TriageError("a driver holds the scope lease; stop it first")
            if (target / "facts.json").exists():
                load_scope_facts(target / "facts.json", scope)
            original = path.read_bytes()
            data = yaml.load(original, Loader=StrictLoader)  # noqa: S506 - safe loader
            state = parse_judgements(data, path)
            marker = select(state, scope, item)
            sync = _synced(scope, target)
            if marker.merged or marker.closed:
                typer.echo(f"{item}: already ended")
                return
            client = client_for_backend("github")
            outcome, proof = prove(
                state,
                marker,
                client,
                inactive=inactive,
                branch_absent=lambda slug, branch: (
                    gitseam.remote_ref(
                        target, triage_cmd.state_remote(slug), f"refs/heads/{branch}"
                    )
                    is None
                ),
            )
            if yes and (path.read_bytes() != original or _synced(scope, target) != sync):
                raise TriageError("scope changed during verification; preview again")
            updated = [outcome if m is marker else m for m in state.closeouts]
            written = save_closeouts(path, updated, read=state, original=original, dry_run=not yes)
            if yes and sync:
                state_repo, remote, sid, base = sync
                try:
                    push_state(
                        target,
                        remote,
                        sid,
                        expected_old=base,
                        scope=scope,
                        state_repo=state_repo,
                        client=client,
                        judgements_only=written,
                    )
                except StateRefLandedError:
                    raise
                except TriageError, OSError:
                    # Restore only our own write; never clobber a concurrent local edit.
                    if path.read_bytes() == written:
                        write_text_atomic(path, original.decode())
                    raise
            action = "recorded" if yes else "preview (repeat with --yes to record)"
            typer.echo(f"{item}: {action}: {proof}")
    except FORGE_ERRORS as exc:
        triage_cmd.fail(f"cannot verify close-out PRs: {exc}")
    except (TriageError, OSError, ValueError, TypeError, KeyError, yaml.YAMLError) as exc:
        triage_cmd.fail(str(exc))


@state_app.command("push")
def push_command(
    remote: RemoteOpt = None,
    repo: RepoOpt = None,
    org: OrgOpt = None,
    dir_override: DirOpt = None,
    workspace: WorkspaceOpt = None,
) -> None:
    """Push the scope's state to its ref, refs/heads/fr-triage/<scope-id>.

    The push is a compare-and-swap on the ref this state was last fetched from or pushed
    to (R5). The privacy guard runs first (R8). Exit 2 on a refusal (the privacy guard's,
    or the remote refusing the push: pushing is this verb's whole job) or a ref someone
    else moved."""
    scope = triage_cmd._scope(repo, org)
    target = resolve_state_dir(scope, dir_override, workspace, sync=False)
    try:
        state_repo, url, sid = _ref_target(scope, target, remote)
        sha = push_state(
            target,
            url,
            sid,
            expected_old=read_base(target, remote=url, ref=ref_name(sid)),
            scope=scope,
            state_repo=state_repo,
            client=triage_cmd.make_visibility_client(),
        )
    except TriageError as exc:
        _refuse(exc)
    console.print(f"pushed {ref_name(sid)} {sha}", markup=False, soft_wrap=True)


@state_app.command("fetch")
def fetch_command(
    remote: RemoteOpt = None,
    repo: RepoOpt = None,
    org: OrgOpt = None,
    dir_override: DirOpt = None,
    workspace: WorkspaceOpt = None,
    state_repo_opt: Annotated[
        str | None,
        typer.Option(
            "--state-repo",
            help="OWNER/REPO holding the ref, for a fresh workspace with no state yet.",
        ),
    ] = None,
    discard_local: Annotated[
        bool,
        typer.Option(
            "--discard-local",
            help="Overwrite state changes that were never pushed (they are lost).",
        ),
    ] = False,
) -> None:
    """Restore the scope's state from its ref, refs/heads/fr-triage/<scope-id>.

    The legacy refs/fr/triage/<scope-id> is read when that branch does not exist yet
    (R5). The state directory's ref files become exactly the ref's. A file the ref no
    longer carries is removed. Changes not yet pushed are never overwritten unless
    --discard-local. Exit 2 on a refusal."""
    scope = triage_cmd._scope(repo, org)
    target = resolve_state_dir(scope, dir_override, workspace, sync=False)
    try:
        if state_repo_opt is not None and load_durable(target).state_repo is None:
            url, sid = remote or triage_cmd.state_remote(state_repo_opt), scope_id(scope)
        else:
            _, url, sid = _ref_target(scope, target, remote)
        sha = fetch_state(
            target, url, sid, discard_local=discard_local, warn=triage_cmd.say_warning
        )
    except TriageError as exc:
        _refuse(exc)
    if sha is None:
        console.print(f"no {ref_name(sid)} on {redact_url(url)}; nothing restored", markup=False)
        return
    console.print(f"restored {ref_name(sid)} {sha}", markup=False, soft_wrap=True)


@state_app.command("import")
def import_command(
    from_: Annotated[Path, typer.Option("--from", help="Repo directory holding <dir>/<scope>/.")],
    force: Annotated[
        bool,
        typer.Option(
            "--force", help="Overwrite state files whose mtime is newer than the repo copy's."
        ),
    ] = False,
    only: Annotated[
        list[str] | None,
        typer.Option(
            "--only",
            help="Import only this file or directory, relative to <dir>/<scope>/ "
            "(repeatable): copied even over a newer state file, removed from the state "
            "when the repo lacks it.",
        ),
    ] = None,
    wait: Annotated[
        float,
        typer.Option(
            "--wait", min=0, help="Seconds to wait for a driver pass that holds the state."
        ),
    ] = 600,
    repo: RepoOpt = None,
    org: OrgOpt = None,
    dir_override: DirOpt = None,
    workspace: WorkspaceOpt = None,
) -> None:
    """Copy <dir>/<scope>/ back into the state directory. An identical file is skipped;
    a state file whose mtime is newer than its repo copy's is skipped unless --force.
    Git keeps no mtime: after a fresh checkout or pull the repo copy looks newer, so a
    state file edited before it is overwritten. Export first if you edited one.
    With --only, only the named paths move: this is how a direct edit in the repo reaches
    the state before the next export, which would otherwise refuse it.
    It holds the scope's state-write lock throughout: the state-ref fetch, the import
    and the push. A driver pass holding it is named, then waited for up to --wait
    seconds; a timeout changes nothing (exit 2)."""
    scope = triage_cmd._scope(repo, org)
    target = resolve_state_dir(scope, dir_override, workspace, sync=False)
    try:
        with state_write_lock(target, wait=wait, say=_say, what="state import"):
            push = triage_cmd._sync_with_ref(scope, target, defer_push=False)
            report = import_state(
                from_, check_scope_name(scope.name), target, force=force, only=only or None
            )
            _print(report)
            if push is not None:
                push()
    except TriageError as exc:
        _refuse(exc)


@state_app.command("writer")
def writer_verb(
    yes: Annotated[
        bool, typer.Option("--yes", help="Confirm this directory as the scope's writer.")
    ] = False,
    repo: RepoOpt = None,
    org: OrgOpt = None,
    dir_override: DirOpt = None,
    workspace: WorkspaceOpt = None,
) -> None:
    """Whether the state directory is the scope's confirmed writer: the directory that
    syncs with the state branch, acts on the forge, and runs the publish and alert commands.
    A copy of a state directory is not one. With --yes, confirm this directory. Confirm only
    the scope's live state, never a preview copy. Reads and writes no remote.

    Exit codes: 0 a confirmed writer, one confirmed now, or the default directory that will
    confirm itself; 1 not a confirmed writer; 2 a directory that does not exist."""
    from fr.triage import state_writer

    scope = triage_cmd._scope(repo, org)
    target = resolve_state_dir(scope, dir_override, workspace, sync=False, prepare=False)
    if not target.is_dir():
        if Path(os.path.abspath(target)) == legacy_state_dir(scope):
            _refuse(TriageError(f"{target} does not exist yet: the first triage command for "
                                "this scope makes it, and it confirms itself then"))  # fmt: skip
        _refuse(TriageError(f"{target} is not a directory, so there is nothing to confirm"))
    sid = scope_id(scope)
    reason = state_writer.refusal(target, sid)
    if yes:
        try:
            state_writer.confirm(target, sid)
        except (TriageError, OSError) as exc:
            _refuse(TriageError(str(exc)))
        if reason is not None:
            console.print(f"was: {reason}", markup=False, soft_wrap=True)
        console.print(
            f"confirmed {target} as the state directory of scope {sid}",
            markup=False,
            soft_wrap=True,
        )
        return
    if reason is None:
        console.print(
            f"{target} is the confirmed state directory of scope {sid}",
            markup=False,
            soft_wrap=True,
        )
        return
    console.print(reason, markup=False, soft_wrap=True)
    if state_writer.self_confirms(scope, target):
        console.print(
            "it is the scope's default directory: it confirms itself the first time it syncs, "
            "publishes or acts",
            markup=False,
            soft_wrap=True,
        )
        return
    command = state_writer.writer_command(scope, target)
    console.print(
        f"if it is the scope's live state directory, run `{command}`", markup=False, soft_wrap=True
    )
    raise typer.Exit(code=1)


def _say(line: str) -> None:
    err_console.print(line, markup=False, soft_wrap=True)

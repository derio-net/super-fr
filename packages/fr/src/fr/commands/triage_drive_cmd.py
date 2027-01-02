"""`fr triage lease show|take` and `fr triage drive pass|record` (spec
2026-10-07-cloud-triage R9, R12, R13, §D, §E).

The lease (`fr.triage.lease`) is the cross-host check that one driver runs per scope;
`lease take --yes` is the operator's explicit take-over of a lease another driver left.

`drive pass` is the `claude-cloud` driver's one pass per wake: restore the state from the
ref, renew the lease (a push, so the privacy guard runs), and run the SAME pass the host
loop runs (`triage_batch_cmd.one_pass`, policy single-sourced, R13), then write the
session requests the runner left to the outbox for the agent to execute. `drive record`
hands the agent's results back to the runner and pushes the ref. `fr triage batch drive`
stays the host adapter's entry.

Exit codes: 0 success (`pass`: acted, or everything is done); 3 (`pass`) nothing to do
but wait, or a wake within half an interval of the last pass, which only renews the
lease; 2 a refusal (a lease held by another driver, a push conflict, a cloud runner that
cannot be loaded or keeps no mailbox); 1 a forge write failed.
"""

from __future__ import annotations

import json
import os
import sys
import time
from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Annotated, Any, Literal, NoReturn

import typer
from rich.markup import escape

import fr.commands.triage_cmd as triage_cmd
from fr._hosts import without_url_creds
from fr.commands.triage_cmd import (
    DirOpt,
    MaxInflightOpt,
    MaxWorkersOpt,
    OrgOpt,
    QuotaFloorOpt,
    RepoOpt,
    WorkspaceOpt,
    console,
    err_console,
    resolve_state_dir,
    triage_app,
)
from fr.commands.triage_cmd import fail as _fail
from fr.triage.drive_errors import (
    DriverRefusal,
    TransientPassFailure,
    classify,
    unexpected,
)
from fr.triage.errors import TriageError
from fr.triage.lease import (
    DEFAULT_INTERVAL_MIN,
    DEFAULT_ROUTINE_MIN,
    DriverKind,
    acquire,
    driver_identity,
    holder_of,
    lease_duration,
    load_lease,
)
from fr.triage.model import Scope
from fr.triage.operation_lock import driver_state_lock, pass_state_lock
from fr.triage.quota import is_rate_limited
from fr.triage.scope_config import host_id, scope_id
from fr.triage.state_ref import local_tree, ref_name
from fr.triage.wave_driver_reach import ForgeReadError, LeaseTerms

CLOUD_MAX_INFLIGHT = 3  # the cloud driver's outstanding limit (batch-worker-capacity R1)

lease_app = typer.Typer(
    name="lease",
    help="The drive lease: which driver runs this scope (one per scope).",
    no_args_is_help=True,
)
triage_app.add_typer(lease_app)

drive_app = typer.Typer(
    name="drive",
    help="The cloud driver's one pass per wake, and the record of its session results.",
    no_args_is_help=True,
)
triage_app.add_typer(drive_app)


def _now() -> datetime:
    """The clock; tests replace it."""
    return datetime.now(UTC)


IntervalOpt = Annotated[
    float,
    typer.Option("--interval", min=0, help="Minutes between the driver's wakes (lease sizing)."),
]
RoutineOpt = Annotated[
    float,
    typer.Option("--routine", min=0, help="Minutes between the safety-net Routine's wakes."),
]
AsOpt = Annotated[
    str,
    typer.Option("--as", help="The driver this lease is taken for: host or cloud."),
]


def identity_for(kind: str) -> str:
    """This machine's driver identity of *kind* (`host:<host id>`, `cloud:<host id>`)."""
    if kind not in ("host", "cloud"):
        _fail(f"--as must be host or cloud, got {kind!r}")
    kind_: DriverKind = "host" if kind == "host" else "cloud"
    try:
        return driver_identity(kind_, host_id())
    except TriageError as exc:
        _fail(str(exc))


@lease_app.command("show")
def lease_show_command(
    repo: RepoOpt = None,
    org: OrgOpt = None,
    dir_override: DirOpt = None,
    workspace: WorkspaceOpt = None,
) -> None:
    """Who holds the scope's drive lease, since when and until when; or `free`."""
    scope = triage_cmd._scope(repo, org)
    target = resolve_state_dir(scope, dir_override, workspace)
    try:
        current = load_lease(target)
    except TriageError as exc:
        _fail(str(exc))
    if current is None:
        console.print("lease: free", markup=False)
        return
    state = "expired" if current.expired(_now()) else "live"
    console.print(f"lease: {current.holder} ({state})", markup=False, soft_wrap=True)
    console.print(f"  started {current.started.isoformat()}", markup=False)
    console.print(f"  expires {current.expires.isoformat()}", markup=False)
    if current.last_pass is not None:
        console.print(f"  last pass {current.last_pass.isoformat()}", markup=False)


@lease_app.command("take")
def lease_take_command(
    as_: AsOpt = "host",
    interval: IntervalOpt = DEFAULT_INTERVAL_MIN,
    routine: RoutineOpt = DEFAULT_ROUTINE_MIN,
    yes: Annotated[bool, typer.Option("--yes", help="Take it; without it, nothing changes.")] = (
        False
    ),
    repo: RepoOpt = None,
    org: OrgOpt = None,
    dir_override: DirOpt = None,
    workspace: WorkspaceOpt = None,
) -> None:
    """Take the scope's drive lease for this machine's driver, from whoever holds it (R9):
    the operator's take-over of a lease another driver left. Refuses without --yes."""
    scope = triage_cmd._scope(repo, org)
    target = resolve_state_dir(scope, dir_override, workspace, acts=yes)
    identity = identity_for(as_)
    sid = scope_id(scope)
    try:
        current = load_lease(target)
    except TriageError as exc:
        _fail(str(exc))
    held = f"held by {current.holder}, expires {current.expires.isoformat()}" if current else "free"
    if not yes:
        _fail(
            f"the drive lease is {held}; `fr triage lease take --yes` takes it for "
            f"{holder_of(sid, identity)} (a driver still running under the old holder is "
            "then refused at its next pass)"
        )
    try:
        got = acquire(
            target,
            identity,
            _now(),
            scope_id=sid,
            duration=lease_duration(interval, routine),
            force=True,
            push=lambda: triage_cmd.push_now(scope, target),
        )
    except TriageError as exc:
        _fail(str(exc))
    console.print(
        f"took the drive lease for {got.holder} until {got.expires.isoformat()} (was {held})",
        markup=False,
        soft_wrap=True,
    )


def latest_fr_release() -> str | None:
    """The latest fr release's tag, through the forge client's releases route (R17, R18);
    None, with a warning, when it cannot be read: drift is then not checked this pass."""
    from fr.commands import triage_batch_cmd as batch
    from fr.triage.drift import FR_RELEASE_REPO

    try:
        client = batch.make_client(f"https://github.com/{FR_RELEASE_REPO}")
        return client.latest_release(FR_RELEASE_REPO)
    except Exception as exc:  # noqa: BLE001 - drift is upkeep; the pass goes on without it
        err_console.print(
            f"[yellow]warning:[/yellow] the latest fr release could not be read "
            f"({escape(str(exc) or type(exc).__name__)}); version drift is not checked "
            "this pass",
            soft_wrap=True,
        )
        return None


def _installed_version() -> str:
    """The fr running this pass; tests replace it."""
    from fr import __version__

    return __version__


def _install_release(release: str, *, remote: str | None = None) -> None:
    """Install exactly fr *release* the way the cloud setup does (spec §H): origin/main's
    `scripts/bootstrap.sh --version <release>`, which checks the release tag out in the
    super-fr source clone and runs that tag's `scripts/install.sh`. The clone lives
    under `~/.cache/fr/src/super-fr`, never in the marketplace directory, which
    install.sh replaces (dropping its `.git`), so a second reinstall finds the clone it
    left (p6-r1). It used to install origin/main once main contained the tag, and main
    is a release candidate while a gate is pending, so a reinstall of the latest
    release installed that RC. *remote* defaults to the release repo. Raises
    `RuntimeError` naming the failed step and its stderr; tests replace it."""
    import os
    import subprocess
    from pathlib import Path as _Path

    from fr.triage.drift import FR_RELEASE_REPO

    url = remote or f"https://github.com/{FR_RELEASE_REPO}.git"
    clone = _Path.home() / ".cache" / "fr" / "src" / "super-fr"

    def run(*argv: str, env: dict[str, str] | None = None, label: str = "") -> str:
        try:
            done = subprocess.run(
                argv, check=True, capture_output=True, text=True,
                env=None if env is None else {**os.environ, **env},
            )  # fmt: skip
            return done.stdout
        except subprocess.CalledProcessError as exc:
            said = without_url_creds(" ".join((exc.stderr or exc.stdout or "").split()))
            raise RuntimeError(
                f"`{label or ' '.join(argv[:3])}` exited {exc.returncode}: {said or 'no output'}"
            ) from exc
        except OSError as exc:
            raise RuntimeError(f"`{argv[0]}` could not run: {exc}") from exc

    if not (clone / ".git").is_dir():
        if clone.exists():
            import shutil

            shutil.rmtree(clone)  # a half-made clone from an interrupted install
        clone.parent.mkdir(parents=True, exist_ok=True)
        run("git", "clone", "--quiet", url, str(clone))
    git = ("git", "-C", str(clone))
    run(*git, "remote", "set-url", "origin", url)
    run(*git, "fetch", "--quiet", "--force", "--tags", "origin", "main")
    # bootstrap.sh checks the tag out in this clone, so it runs from memory (as it does
    # piped from curl), never from a file the checkout changes under it. It refuses a
    # tag that is unknown or predates install channels, naming the installable ones.
    bootstrap = run(*git, "show", "origin/main:scripts/bootstrap.sh")
    run(
        "bash", "-c", bootstrap, "bootstrap.sh", "--version", release,
        env={"FR_SRC_DIR": str(clone), "FR_SRC_REMOTE": url},
        label=f"bootstrap.sh --version {release}",
    )  # fmt: skip


def _reexec(release: str) -> None:
    """Run this same pass again on the fr just installed (first `fr` on PATH), marked so
    it never reinstalls the same release twice. Never returns; tests replace it."""
    import os
    import sys

    from fr.triage.drift import REEXEC_ENV

    os.environ[REEXEC_ENV] = release
    sys.stdout.flush()
    os.execvp("fr", ["fr", *sys.argv[1:]])


def _self_update(
    scope: Any,
    target: Path,
    release: str | None,
    *,
    scope_args: list[str],
    state_repo: str | None,
    generation: int,
    limits: tuple[int, int | None],
) -> tuple[dict[str, Any] | None, bool]:
    """§E step 2 (R18): `(the self-re-home request, None to go on; re-execute?)`. The
    driver session's start version is recorded on its first pass that knows the release.
    A re-home moves the lease to the next generation and records the request in the
    ledger, both pushed in one compare-and-swap before the request is emitted (p6-r4); a
    pending request is re-emitted as it is, never made twice, and a session of its
    generation or later takes it as done (its record was lost, but it exists)."""
    import os

    from fr.triage import drift
    from fr.triage.lease import LEASE_FILE, bump_generation
    from fr.triage.scope_config import load_durable

    if release is None:
        return None, False
    installed = _installed_version()
    try:
        ledger = drift.load_ledger(target)
    except TriageError as exc:
        _fail(str(exc))
    adopted = drift.adopt_pending(ledger, generation)
    if adopted is not None:
        drift.save_ledger(target, adopted)
        console.print(
            f"this driver session (generation {generation}) is the re-home onto fr "
            f"{ledger.driver['pending'].get('release')}: recorded as done",
            markup=False,
            soft_wrap=True,
        )
        ledger = adopted
    plan = drift.plan_self_update(installed, release, ledger)
    if plan.action == "rehome":
        pending = ledger.driver.get("pending")
        if isinstance(pending, dict):  # re-emitted as it is: one session per re-home
            return {"request_tag": pending.get("id"), **pending}, False
        saved = {
            name: (target / name).read_bytes() if (target / name).exists() else None
            for name in (LEASE_FILE, drift.REHOMES_FILE)
        }
        try:
            new_generation = bump_generation(target).generation
            repo_of_state = state_repo or load_durable(target).state_repo
            brief = drift.driver_brief(
                scope_args=scope_args, state_repo=repo_of_state, host_id=host_id(),
                release=release, generation=new_generation, limits=limits,
            )  # fmt: skip
            pending = drift.driver_request(release, brief, generation=new_generation)
            drift.save_ledger(target, ledger.with_driver(start=plan.start, pending=pending))
            triage_cmd.push_now(scope, target)
        except TriageError as exc:  # nothing emitted: put the lease and ledger back
            for name, body in saved.items():
                if body is None:
                    (target / name).unlink(missing_ok=True)
                else:
                    (target / name).write_bytes(body)
            _fail(str(exc))
        return pending, False
    if "start" not in ledger.driver:
        drift.save_ledger(target, ledger.with_driver(start=plan.start))
    if plan.action != "reinstall":
        return None, False
    if os.environ.get(drift.REEXEC_ENV) == release:
        err_console.print(
            f"[yellow]warning:[/yellow] reinstalled fr {escape(release)}, but this pass still "
            f"runs on {escape(installed)}; running it on {escape(installed)}",
            soft_wrap=True,
        )
        return None, False
    try:
        _install_release(release)
    except Exception as exc:  # noqa: BLE001 - the pass still runs, on the installed fr
        err_console.print(
            f"[yellow]warning:[/yellow] installing fr {escape(release)} failed "
            f"({escape(str(exc) or type(exc).__name__)}); this pass runs on {escape(installed)}",
            soft_wrap=True,
        )
        return None, False
    console.print(f"installed fr {release}; running the pass on it", markup=False)
    return None, True


def _state_tree(target: Path) -> object:
    """*target*'s state as the ref carries it, to tell a restore from a warm pass; None
    when it cannot be read (no clone yet), which a restore then differs from."""
    try:
        return local_tree(target)
    except TriageError, OSError:
        return None


def _read_json(path: Path | None, what: str) -> Any:
    if path is None or not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        _fail(f"{path}: not a {what} JSON file ({exc})")


def _write_outbox(path: Path, requests: list[dict[str, Any]]) -> None:
    """`{"requests": [...]}`: the session requests the agent executes (§E step 6, §F)."""
    from fr.artifacts.atomic import write_text_atomic

    path.parent.mkdir(parents=True, exist_ok=True)
    write_text_atomic(path, json.dumps({"requests": requests}, indent=2, sort_keys=True) + "\n")


OutboxOpt = Annotated[
    Path, typer.Option("--outbox", help="Where the session requests are written (JSON).")
]
GenerationOpt = Annotated[
    int,
    typer.Option(
        "--generation",
        min=0,
        help="This driver session's lease generation, from its brief (a self-re-homed "
        "session's; 0 otherwise). A session older than the lease's stops (§D).",
    ),
]


def _superseded_by(target: Path, holder: str, generation: int) -> int | None:
    """The lease's generation when this driver session (*holder*, *generation*) is
    superseded by a newer one (p6-r4), else None."""
    from fr.triage import drift

    try:
        current = load_lease(target)
        if current is None or current.holder != holder:
            return None
        ledger = drift.load_ledger(target)
    except TriageError as exc:
        _fail(str(exc))
    return current.generation if drift.superseded(current.generation, generation, ledger) else None


def _stop_superseded(outbox: Path | None, newer: int, generation: int, what: str) -> NoReturn:
    """A superseded session stops: exit 0, nothing driven or recorded, no further wake."""
    if outbox is not None:
        _write_outbox(outbox, [])
    console.print(
        f"superseded by generation {newer}: this driver session (generation {generation}) "
        f"stops; {what}. Schedule no further wake.",
        markup=False,
        soft_wrap=True,
    )
    raise typer.Exit(code=0)


StateRepoOpt = Annotated[
    str | None,
    typer.Option(
        "--state-repo",
        help="OWNER/REPO holding the state ref, for a fresh workspace with no state yet "
        "(the driver's brief carries it).",
    ),
]


@drive_app.command("pass")
def drive_pass_command(
    outbox: OutboxOpt,
    statuses: Annotated[
        Path | None,
        typer.Option("--statuses", help="The session statuses the agent read (JSON)."),
    ] = None,
    state_repo: StateRepoOpt = None,
    generation: GenerationOpt = 0,
    interval: IntervalOpt = DEFAULT_INTERVAL_MIN,
    routine: RoutineOpt = DEFAULT_ROUTINE_MIN,
    max_inflight: MaxInflightOpt = CLOUD_MAX_INFLIGHT,
    max_workers: MaxWorkersOpt = None,
    quota_floor: QuotaFloorOpt = None,
    repo: RepoOpt = None,
    org: OrgOpt = None,
    dir_override: DirOpt = None,
    workspace: WorkspaceOpt = None,
) -> None:
    """One pass of the cloud driver (R12).

    It restores the state from its ref when it is missing or older, renews the drive
    lease (pushed), then collects, plans and acts with the host driver's own policy
    (R13). It runs every forge action itself and writes the session requests to
    --outbox for the agent to execute. A wake within half of --interval of the
    last pass only renews the lease (p4-r2: `send_later` truncates to the minute).

    A session whose --generation is older than the lease's (another session replaced it
    by a self-re-home) drives nothing and exits 0 (p6-r4).

    A wake that finds the paced rate budget exhausted, or a recorded wait still ahead, makes no
    forge call but `/rate_limit`: it renews the lease if that would lapse before the next wake
    and exits 3 with the quota line (quota-pacing R16).

    Exit codes: 0 acted, everything is done, or superseded; 3 nothing to do but wait, a wake
    that only renewed the lease, or a rate limit; 2 a refusal (another driver's lease included); 1 a
    forge write failed, or a runner refused or failed to start a batch."""
    from fr.commands import triage_batch_cmd as batch
    from fr.commands.triage_drive_loop import LEASE_MARGIN
    from fr.commands.triage_kanban_cmd import scope_args, try_load
    from fr.triage.driver import CLOUD, CLOUD_RUNNER, Mailbox

    scope = triage_cmd._scope(repo, org)
    target = resolve_state_dir(scope, dir_override, workspace, sync=False)
    held = _state_tree(target)
    try:  # 1. restore: the brief's state repo finds the ref before any local state exists
        _confirm_if_empty(scope, target)  # fr fills an empty directory itself (gh#2417 R9)
        with driver_state_lock(target, say=_say_lock, what="state fetch"):  # R12
            sha = triage_cmd.fetch_now(scope, target, state_repo=state_repo)
    except (TriageError, OSError) as exc:
        _fail(str(exc))
    if sha is not None and _state_tree(target) != held:  # a restore reads as one (gh#1100)
        console.print(
            f"restored the scope's state from {ref_name(scope_id(scope))} at {sha[:12]}",
            markup=False,
            soft_wrap=True,
        )
    # and push when it ends; the fetch and that push each hold the state-write lock (R12)
    target = resolve_state_dir(scope, dir_override, workspace, locked=True, acts=True)
    identity = identity_for("cloud")
    duration = lease_duration(interval, routine)
    now, sid = _now(), scope_id(scope)
    newer = _superseded_by(target, holder_of(sid, identity), generation)
    if newer is not None:
        _stop_superseded(outbox, newer, generation, "it drove nothing")
    try:
        current = load_lease(target)
    except TriageError as exc:
        _fail(str(exc))
    pacer = batch.make_pacer(target, quota_floor=quota_floor, interval_s=interval * 60, now=_now)
    pace = pacer.before_pass()
    if pace.kind == "wait":  # R16: no pass, no forge call but /rate_limit; keep the lease alive
        if current is not None and current.holder == holder_of(sid, identity):
            if current.expires - LEASE_MARGIN < now + timedelta(minutes=interval):
                try:
                    with driver_state_lock(target, say=_say_lock, what="lease renewal"):
                        acquire(target, identity, now, scope_id=sid, duration=duration,
                                generation=generation,
                                push=lambda: triage_cmd.push_now(scope, target))  # fmt: skip
                except TriageError as exc:  # the same limit may block the renewal's read (p1-r3)
                    err_console.print(
                        f"[yellow]warning:[/yellow] cannot renew the lease while waiting: "
                        f"{escape(str(exc))}",
                        soft_wrap=True,
                    )
        _write_outbox(outbox, [])
        console.print(pacer.line(pace), markup=False, soft_wrap=True)
        raise typer.Exit(code=3)
    recent = (
        current is not None
        and current.holder == holder_of(sid, identity)
        and current.last_pass is not None
        and now - current.last_pass < timedelta(minutes=interval) / 2
    )
    if recent:  # a wake within half an interval of the last pass: renew, nothing else (p4-r2)
        assert current is not None and current.last_pass is not None
        try:
            with driver_state_lock(target, say=_say_lock, what="lease renewal"):  # R12
                acquire(target, identity, now, scope_id=sid, duration=duration,
                        generation=generation,
                        push=lambda: triage_cmd.push_now(scope, target))  # fmt: skip
        except TriageError as exc:
            _fail(str(exc))
        _write_outbox(outbox, [])
        console.print(
            f"renewed the drive lease; the last pass ran at {current.last_pass.isoformat()}, "
            f"within half the {interval:g}-minute interval",
            markup=False,
            soft_wrap=True,
        )
        raise typer.Exit(code=3)
    driver = batch.build_driver(
        scope,
        target,
        batch_ids=None,
        checkout=None,
        max_inflight=max_inflight,
        max_workers=max_workers,
        yes=True,
        scope_args=scope_args(repo, org, dir_override, workspace),  # p4-r9
        adapter=CLOUD,
        statuses=_read_json(statuses, "statuses"),
        lease=LeaseTerms(identity, duration, generation),
    )
    # The same paced pass as the host loop (spec 2026-10-12-quota-pacing §E): probes,
    # quiet and partial passes, and below the floor the essential-only one.
    driver.pacer, driver.pace = pacer, pace
    if pace.essential:
        console.print(pacer.line(pace), markup=False, soft_wrap=True)
        pacer.stretch(pace.until)
    # The cloud runner is opened before the pass, so a request still pending from an
    # earlier pass is re-emitted even when this pass asks nothing new of it (§F).
    # A pass that could write no session request refuses before it acts (p4-r6).
    runner, reason = try_load(CLOUD_RUNNER, driver.runner)
    if runner is None:
        _fail(f"runner `{CLOUD_RUNNER}` could not be loaded ({reason}); nothing done")
    if not isinstance(runner, Mailbox):
        _fail(f"runner `{CLOUD_RUNNER}` keeps no mailbox, so no session request could be "
              "written; nothing done")  # fmt: skip
    driver.fr_release = latest_fr_release()  # R17: what each run's major is held to
    stop: dict[str, Any] | None = None  # the self-re-home request that ends this pass
    reexec = False
    newer = None
    try:  # drive.lock: the fast same-host check, before the lease (§D)
        with (
            batch.drive_lock(triage_cmd.drive_lock_dir(scope, dir_override)),
            pass_state_lock(target, yes=True, say=driver.ports.say),  # R12: lease to save
        ):
            driver.take_lease()  # §E step 1, before the self-update (step 2)
            # the lease just fetched may name a session that replaced this one meanwhile
            newer = _superseded_by(target, holder_of(sid, identity), generation)
            if newer is None:
                stop, reexec = _self_update(
                    scope, target, driver.fr_release,
                    scope_args=scope_args(repo, org, dir_override, workspace),
                    state_repo=state_repo, generation=generation,
                    limits=(max_inflight, max_workers),
                )  # fmt: skip
            if newer is None and stop is None and not reexec:
                acted, summary, _ = batch.one_pass(driver, lease_taken=True)
    except ForgeReadError as exc:
        if not is_rate_limited(str(exc)):  # the R3 transient `forge-read` (p1a-r5)
            read = TransientPassFailure("forge-read", str(exc), code=exc.code, original=exc)
            _pass_failed(outbox, driver, target, read)
            raise typer.Exit(code=read.code) from exc
        # a rate limit ends the pass, not the session: record the wait, exit 3 (R2, R16)
        _write_outbox(outbox, driver.outbox())
        console.print(pacer.line(pacer.rate_limited()), markup=False, soft_wrap=True)
        raise typer.Exit(code=3) from exc
    except Exception as exc:  # noqa: BLE001 - the pass's one boundary (batch-train-truth R6)
        failure = classify(exc)
        _pass_failed(outbox, driver, target, failure)
        if unexpected(failure) is not None:
            raise  # an fr bug: its traceback and exit 1, as before the boundary (R6)
        raise typer.Exit(code=failure.code) from exc
    pacer.clean()
    if newer is not None:
        _stop_superseded(outbox, newer, generation, "it drove nothing")
    if reexec:  # outside drive.lock: the new process takes it again under this pid
        assert driver.fr_release is not None
        _reexec(driver.fr_release)
    if stop is not None:  # the pending worker requests too, as every pass (p6-r5); stop last
        _write_outbox(outbox, [*driver.outbox(), stop])
        console.print(
            f"re-homing this driver onto fr {stop['release']}: its session started on another "
            "major; execute the outbox (the re-home last), record it, and stop this session",
            markup=False,
            soft_wrap=True,
        )
        return
    _write_outbox(outbox, driver.outbox())
    code = batch.pass_exit(driver, acted, summary)
    if code:
        raise typer.Exit(code=code)


def _confirm_if_empty(scope: Scope, target: Path) -> None:
    """Confirm *target* as the scope's state directory when it holds no carried file and no
    recorded base (gh#2417 R9): the pass fills it from the branch itself, so it is no copy.
    A directory that does not exist yet is made first."""
    from fr.triage.state_ref import BASE_FILE, ref_entries
    from fr.triage.state_writer import WRITER_FILE, confirm

    if os.path.lexists(target / WRITER_FILE) or os.path.lexists(target / BASE_FILE):
        return
    if target.exists() and ref_entries(target):
        return
    target.mkdir(parents=True, exist_ok=True)
    confirm(target, scope_id(scope))


def _pass_failed(
    outbox: Path, driver: Any, target: Path, failure: DriverRefusal | TransientPassFailure
) -> None:
    """A cloud pass that failed (R6): the outbox it has is written (what it asked so far is
    still owed), the failure counted in the ledger (R9) and said; a refusal's line names
    how to resume and how to track it (R10). An unexpected failure is only kept, with its
    traceback: the caller re-raises it."""
    from fr.commands.triage_drive_loop import keep_traceback
    from fr.triage.driver_record import FAILURES_COMMAND

    _write_outbox(outbox, driver.outbox())
    _record_failure(target, failure)
    keep_traceback(target, failure)
    if unexpected(failure) is not None:
        return  # re-raised by the caller, with its traceback
    if failure.message and not failure.said:
        err_console.print(f"[red]error:[/red] {escape(failure.message)}", soft_wrap=True)
    if isinstance(failure, DriverRefusal):
        err_console.print(
            f"[red]driver stopped[/red] ({failure.cause}); resume: {escape(failure.resume)}; "
            f"track it: {FAILURES_COMMAND}",
            soft_wrap=True,
        )


def _record_failure(target: Path, failure: DriverRefusal | TransientPassFailure) -> None:
    """Count the pass's failure in the scope's ledger (R9); a ledger that cannot be written
    is a warning, never the pass's exit."""
    from fr import __version__
    from fr.triage.driver_record import record_failure

    kind: Literal["refusal", "transient"] = (
        "refusal" if isinstance(failure, DriverRefusal) else "transient"
    )
    original = failure.original if isinstance(failure, TransientPassFailure) else None
    exc = type(original if original is not None else failure).__name__
    try:
        record_failure(target, kind, failure.cause, failure.message, _now(), __version__,
                       exception=exc)  # fmt: skip
    except (OSError, TriageError) as err:
        warning = f"the driver failure ledger: {escape(str(err))}"
        err_console.print(f"[yellow]warning:[/yellow] {warning}", soft_wrap=True)


@drive_app.command("record")
def drive_record_command(
    outbox: OutboxOpt,
    result: Annotated[
        Path, typer.Option("--result", help="The agent's results, one per request (JSON).")
    ],
    generation: GenerationOpt = 0,
    repo: RepoOpt = None,
    org: OrgOpt = None,
    dir_override: DirOpt = None,
    workspace: WorkspaceOpt = None,
) -> None:
    """Apply the agent's recorded results to the scope's state, then push the state ref.

    The results answer the outbox's requests and go through the cloud runner's mailbox.
    The outbox is emptied. Only the current, unexpired holder of the scope's lease records,
    under the same-host `drive.lock` (p4-r5). A session whose --generation is older than the lease's
    records nothing and exits 0 (p6-r4), except the one whose own self-re-home moved it, which
    records that pass's results. Exit 2 on a refusal: no live lease of this driver's, a
    driver holding the lock, a result no pending request names, or a runner that keeps no
    mailbox."""
    from fr.commands import triage_batch_cmd as batch

    scope = triage_cmd._scope(repo, org)
    target = resolve_state_dir(scope, dir_override, workspace, sync=False, acts=True)
    holder = holder_of(scope_id(scope), identity_for("cloud"))
    # §D, p4-r5: the same-host drive.lock, then the state-write lock (R12) over the ref's
    # fetch, the lease checks, the record and the push, as an import holds it.
    with (
        batch.drive_lock(triage_cmd.drive_lock_dir(scope, dir_override)),
        _state_lock(target, "drive record"),
    ):
        push = triage_cmd._sync_with_ref(scope, target, defer_push=False)
        try:
            _check_record_lease(target, holder)
            newer = _superseded_by(target, holder, generation)
            if newer is not None:
                _stop_superseded(None, newer, generation, "nothing recorded")
            _record(target, outbox, result)
        finally:
            if push is not None:  # what was recorded is pushed, even past a refusal
                push()


@contextmanager
def _state_lock(target: Path, what: str) -> Iterator[None]:
    """A cloud command's short hold of the state-write lock (R12); exit 2 when it cannot be
    taken (held past the wait, unenforced, or unconfirmed), naming why."""
    with ExitStack() as stack:
        try:
            stack.enter_context(driver_state_lock(target, say=_say_lock, what=what))
        except TriageError as exc:
            _fail(str(exc))
        yield


def _say_lock(line: str) -> None:
    err_console.print(line, markup=False, soft_wrap=True)


def _check_record_lease(target: Path, holder: str) -> None:
    """`drive record`'s refusals: only the current, unexpired holder of the lease records."""
    try:
        current = load_lease(target)
    except TriageError as exc:
        _fail(str(exc))
    if current is None:
        _fail(f"no drive lease is held for this scope, so this driver ({holder}) does not "
              "hold it: nothing recorded; run `fr triage drive pass` first")  # fmt: skip
    if current.holder != holder:
        _fail(
            f"the drive lease is held by {current.holder} (expires "
            f"{current.expires.isoformat()}), not this driver ({holder}): nothing recorded"
        )
    if current.expired(_now()):
        _fail(f"this driver's drive lease expired at {current.expires.isoformat()}: nothing "
              "recorded; run `fr triage drive pass` to renew it first")  # fmt: skip


def _record(target: Path, outbox: Path, result: Path) -> None:
    from fr.commands import triage_batch_cmd as batch
    from fr.triage.driver import CLOUD_RUNNER, Mailbox

    results = _read_json(result, "results")
    if isinstance(results, dict):
        results = results.get("results")
    if not isinstance(results, list) or not all(isinstance(r, dict) for r in results):
        _fail(f"{result}: a list of results, one object per request")
    from fr.triage import drift

    mine = [r for r in results if str(r.get("id", "")).startswith(drift.DRIVER_REQUEST_PREFIX)]
    if mine:  # the driver's own re-home (R18): the ledger's, not the runner's mailbox
        try:
            ledger = drift.load_ledger(target)
            for r in mine:
                ledger = drift.record_driver_result(ledger, r)
        except TriageError as exc:
            _fail(str(exc))
        drift.save_ledger(target, ledger)
        results = [r for r in results if r not in mine]
    if results:
        runner = batch.load_runner(CLOUD_RUNNER)
        if not isinstance(runner, Mailbox):
            _fail(f"runner `{CLOUD_RUNNER}` keeps no mailbox: nothing to record into")
        runner.open_mailbox(target, None)
        try:
            applied = set(runner.record_results(results))
        except (TriageError, ValueError) as exc:  # the runner's own refusal of a result
            _fail(str(exc))
        unknown = [str(r.get("id")) for r in results if r.get("id") not in applied]
        if unknown:
            _fail(f"no pending request is named {', '.join(unknown)}; the rest were recorded")
    _write_outbox(outbox, [])
    console.print(f"recorded {len(results) + len(mine)} result(s)", markup=False)


def make_failures_client(repo: str, host: str = "github.com") -> Any:
    """The forge adapter `drive failures --file` writes through (§3.J); tests replace it."""
    from fr.hostclient import client_for_url

    return client_for_url(f"https://{host}/{repo}")


def failure_policy(client: Any, repo: str, checkout: Path | None) -> Any:
    """*repo*'s forge policy (R9 of repo-feature-settings): its clone's when given (the
    settings and `tracking: none`), else its `.fr/settings.yaml` read through the forge."""
    from fr.settings.remote import local_policy, remote_policy

    return local_policy(checkout) if checkout is not None else remote_policy(client, repo)


def _failures_host(target: Path, repo: str) -> str:
    """The forge host of *repo*, from the scope's collected facts when they name it."""
    from urllib.parse import urlparse

    from fr.triage.model import load_facts

    try:
        facts = load_facts(target / "facts.json")
    except OSError, TriageError, ValueError:
        return "github.com"
    for issue in facts.issues:
        if issue.repo.lower() == repo.lower() and (host := urlparse(issue.url).hostname):
            return host
    return "github.com"


@drive_app.command("failures")
def drive_failures_command(
    file: Annotated[
        bool, typer.Option("--file", help="File one issue per cause that has none.")
    ] = False,
    yes: Annotated[bool, typer.Option("--yes", help="With --file: write; else the plan.")] = False,
    checkout: Annotated[
        Path | None,
        typer.Option("--checkout", help="The target repo's clone: its policy, tracking included."),
    ] = None,
    repo: RepoOpt = None,
    org: OrgOpt = None,
    dir_override: DirOpt = None,
    workspace: WorkspaceOpt = None,
) -> None:
    """The wave driver's failure ledger, most frequent cause first (batch-train-truth R10).

    With --file --yes, one issue per cause in the scope's state repo (else the scope's own
    repo): filed once, commented when its count grew, filed anew when it recurred after its
    issue closed. Its labels, marker and counts are written; the message never is."""
    from fr.settings import SettingsError
    from fr.triage.driver_failures import file_failures
    from fr.triage.driver_record import filed, load_ledger, save_filed
    from fr.triage.scope_config import load_durable

    if yes and not file:
        _fail("--yes only applies with --file")
    scope = triage_cmd._scope(repo, org)
    target = resolve_state_dir(scope, dir_override, workspace, acts=file and yes)
    try:
        ledger = load_ledger(target)
    except TriageError as exc:
        _fail(str(exc))
    if not ledger.causes:
        console.print("no driver failures recorded", markup=False)
    for cause, entry in ledger.by_count():
        console.print(
            f"{entry.count:>5}  {cause}  ({entry.kind}, last {entry.last.isoformat()}, "
            f"fr {entry.fr_version}, issue {entry.issue or '-'})",
            markup=False,
            soft_wrap=True,
        )
        console.print(f"       {entry.message}", markup=False, soft_wrap=True)
    if not file or not ledger.causes:
        return
    try:
        state_repo = load_durable(target).state_repo
    except TriageError as exc:
        _fail(str(exc))
    if state_repo is not None:
        where = state_repo
    elif scope.kind == "repo":
        where = scope.target
    else:
        _fail(
            f"the {scope.kind} scope {scope.name} has no state repo, so there is no one repo "
            "to file its driver failures in: choose one at `fr triage collect`, or file them by "
            "hand from the list above"
        )
    if checkout is not None:  # its policy is the target's only if it is the target (p1a-r9)
        from fr.commands.triage_batch_cmd import _checkout_refusal

        reason = _checkout_refusal(checkout, where)
        if reason is not None:
            _fail(reason)
    client = make_failures_client(where, _failures_host(target, where))
    try:
        policy = failure_policy(client, where, checkout)
    except SettingsError as exc:
        _fail(str(exc))
    if checkout is None:
        console.print(
            f"note: tracking was not checked (no --checkout): only {where}'s forge settings "
            "gate the filing; pass --checkout <a clone of it> to honour `tracking: none` too",
            markup=False,
            soft_wrap=True,
        )
    before = filed(ledger)
    filing = file_failures(ledger, client, where, policy, write=yes)
    for line in filing.lines:
        console.print(line, markup=False, soft_wrap=True)
    if not yes:
        console.print("nothing written: add --yes to file", markup=False)
    if filing.changed:  # only what the filing changed, into the ledger as it stands now
        after = filed(ledger)
        save_filed(target, {c: v for c, v in after.items() if before.get(c) != v}, ledger)
    if filing.error is not None:
        _fail(f"filing stopped at a forge error; what was filed before it is recorded: "
              f"{filing.error}")  # fmt: skip


def _alive(pid: int) -> bool:
    """Whether process *pid* of THIS host exists (`kill 0`: nothing is sent)."""
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:  # it exists, under another user
        return True
    return True


def _is_process(pid: int, started: str | None, *, trusted: bool) -> bool:
    """Whether *pid* is the process that was recorded: alive, and with the recorded OS
    start time (a recycled pid has another). A record with no start time is trusted only
    when *trusted* (a live lease of this host vouches for it)."""
    from fr.safe_spawn import process_start

    if not _alive(pid):
        return False
    if started is None:
        return trusted
    return process_start(pid) == started


@drive_app.command("status")
def drive_status_command(
    repo: RepoOpt = None,
    org: OrgOpt = None,
    dir_override: DirOpt = None,
    workspace: WorkspaceOpt = None,
) -> None:
    """Whether a driver holds the scope (batch-train-truth R14), read-only.

    Exit 0 when a live driver holds it, 3 when none does. A lease another host holds is
    reported as held elsewhere and never probed: its pid means nothing here. Then both limits
    as the last driver here ran with them, with both counts and who is in each
    (batch-worker-capacity R11), and what each batch in flight does, from this host's activity
    record with its age; when another host drives, where both records are (wait-alerts R8,
    R19)."""
    from fr.triage.driver_record import load_record

    scope = triage_cmd._scope(repo, org)
    target = resolve_state_dir(scope, dir_override, workspace)
    try:
        lease = load_lease(target)
        record = load_record(target)
    except TriageError as exc:
        _fail(str(exc))
    now = _now()
    mine = driver_identity("host", host_id())
    live_lease = lease is not None and not lease.expired(now)
    elsewhere = lease is not None and not lease.holder.endswith(f" {mine}")
    try:
        _driver_lines(record, lease, live_lease=live_lease, elsewhere=elsewhere)
    finally:
        holder = lease.holder if elsewhere and live_lease and lease else None
        _limits_lines(target, holder)
        _sessions_lines(target, holder, scope_id(scope))


def _limits_lines(target: Path, drives_elsewhere: str | None) -> None:
    """Both limits, both counts and who is in each, from this host's `drive-limits.json`; or
    that the reading is on the host that drives."""
    from fr.triage import drive_limits

    if drives_elsewhere is not None:
        console.print(
            f"limits: read on the host that drives ({drives_elsewhere})",
            markup=False, soft_wrap=True,
        )  # fmt: skip
        return
    record, note = drive_limits.load_record(target)
    for line in drive_limits.record_lines(record, note):
        console.print(line, markup=False, soft_wrap=True)


def _sessions_lines(target: Path, drives_elsewhere: str | None, sid: str) -> None:
    """What each batch in flight does, under every answer of `drive status`: the label that
    makes a terminal the orchestrator a notice goes to (wait-alerts R11), then this host's
    record with its age, or where the record is when another host drives."""
    from fr.triage import activity

    console.print(
        f"notices: to the terminal labelled fr_orchestrator={sid} "
        f"(`hc label <terminal> fr_orchestrator={sid}`); a notice waits while the orchestrator's "
        "box shows a prediction: turn it off (omp `composer.predictions: false`, Claude Code "
        "`promptSuggestionEnabled: false`), and set `alert` in scope.yaml",
        markup=False, soft_wrap=True,
    )  # fmt: skip
    if drives_elsewhere is not None:
        console.print(
            f"sessions: recorded on the host that drives ({drives_elsewhere})",
            markup=False, soft_wrap=True,
        )  # fmt: skip
        return
    record, note = activity.load(target)
    if note is not None:
        console.print(f"sessions: {note}", markup=False, soft_wrap=True)
    for line in activity.status_lines(record, _now()):
        console.print(line, markup=False, soft_wrap=True)


def _driver_lines(record: Any, lease: Any, *, live_lease: bool, elsewhere: bool) -> None:
    """Who holds the scope: the lines of `drive status` before the sessions', and its exit."""
    if elsewhere and lease is not None:
        if not live_lease:
            console.print(
                f"no driver holds the scope: the lease {lease.holder} expired "
                f"{lease.expires.isoformat()}",
                markup=False, soft_wrap=True,
            )  # fmt: skip
            raise typer.Exit(code=3)
        console.print(f"held elsewhere (not probed): {lease.holder}", markup=False, soft_wrap=True)
        console.print(f"  lease expires {lease.expires.isoformat()}", markup=False)
        if lease.last_pass is not None:
            console.print(f"  last pass: {lease.last_pass.isoformat()}", markup=False)
        return
    running = (
        record is not None
        and (lease is None or live_lease)
        and _is_process(record.pid, record.pid_start, trusted=lease is not None)
    )
    if (
        not running
        and record is not None
        and record.supervised is not None
        and _is_process(record.supervised, record.supervised_start, trusted=False)
    ):  # the driver is between a crash and its restart: its supervisor is what runs
        console.print(
            f"supervisor alive, driver restarting: supervisor pid {record.supervised}",
            markup=False,
        )
        _status_tail(record, lease)
        return
    if not running or record is None:
        console.print("no driver holds the scope: not running on this host", markup=False)
        if record is not None:
            console.print(f"  last driver pid {record.pid}: not running", markup=False)
            _status_tail(record, lease)
        raise typer.Exit(code=3)
    console.print(f"driver: running, pid {record.pid} (alive on this host)", markup=False)
    if record.started is not None:
        console.print(f"  started: {record.started.isoformat()}", markup=False)
    _status_tail(record, lease)


def _status_tail(record: Any, lease: Any) -> None:
    """The supervision, restart, last pass and last refusal lines of `drive status`."""
    if record.supervised is not None:
        console.print(f"  supervised by pid {record.supervised}", markup=False)
    else:
        console.print("  not supervised", markup=False)
    crash = f", last crash {record.last_crash}" if record.last_crash else ""
    console.print(f"  restarts: {record.restarts}{crash}", markup=False)
    passes = [t for t in (record.last_pass, lease.last_pass if lease else None) if t is not None]
    console.print(f"  last pass: {max(passes).isoformat() if passes else 'none'}", markup=False)
    refusal = record.last_refusal
    if refusal is None:
        console.print("  last refusal: none", markup=False)
    else:
        console.print(
            f"  last refusal: {refusal.at.isoformat()} ({refusal.cause}): {refusal.message}; "
            f"resume: {refusal.resume}",
            markup=False, soft_wrap=True,
        )  # fmt: skip


def _quiet_stdout() -> None:
    """After a broken pipe, point stdout at /dev/null so the exit flush says nothing."""
    try:
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
    except OSError, ValueError:
        pass


def _follow_sleep(seconds: float) -> None:
    """`drive log -f`'s poll wait; tests replace it."""
    time.sleep(seconds)


@drive_app.command("log")
def drive_log_command(
    lines: Annotated[int, typer.Option("-n", min=1, help="How many of the newest lines.")] = 50,
    follow: Annotated[
        bool, typer.Option("-f", "--follow", help="Keep printing what is appended, until Ctrl-C.")
    ] = False,
    repo: RepoOpt = None,
    org: OrgOpt = None,
    dir_override: DirOpt = None,
    workspace: WorkspaceOpt = None,
) -> None:
    """Show the last N lines of the scope's `drive.log`, newest last. Read-only.

    The log holds what the looping driver and its supervisor did (batch-train-truth R22);
    with -f, each new line follows."""
    from fr.triage.drive_log import DriveLog

    scope = triage_cmd._scope(repo, org)
    log = DriveLog(resolve_state_dir(scope, dir_override, workspace))
    if follow:
        # one read fixes both the tail and where following starts: no line falls between
        try:
            for line in log.follow(tail=lines, sleep=_follow_sleep):
                console.print(line, markup=False, soft_wrap=True, highlight=False)
                console.file.flush()
        except KeyboardInterrupt:  # how a follow ends
            return
        except BrokenPipeError:  # the reader (`| head`) went away: quietly done
            _quiet_stdout()
        return
    tail = log.tail(lines)
    if not tail:
        console.print("no driver has run: there is no drive.log yet", markup=False)
        return
    for line in tail:
        console.print(line, markup=False, soft_wrap=True, highlight=False)

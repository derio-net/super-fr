"""`fr triage queue add|remove --pr N` (spec 2026-11-24-wave-queue-gaps R11, §C) and
`fr triage queue list` (spec 2026-12-09-gates-and-queue R31).

An operator puts any open same-repo PR by an allowed author into the scope's wave merge
queue (`add`), or takes it out again (`remove`). Each verb appends one `queue_add` /
`queue_remove` event to the judgements' `queue_requests:`, naming the PR and the forge
login the command authenticates as, through the one judgements writer, and pushes the
scope's state ref at once. `add --preapproved` asks the driver to approve the PR itself
at each green head (R13); on a batch PR of the scope, which is already an entry, that
preapproval is all `add` records. Every refusal comes before any write, and a write the
state refuses (changed since read, or a refused push) leaves the file as it was and exits
2. The `triage` group stays read-only for the migration gate: its state is no artifact.
`add` on a PR whose own head is red or conflicting adds it and says so (R32). `list` reads
the collected facts alone and prints each PR the queue knows with its one state.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime
from functools import partial
from pathlib import Path
from typing import Annotated, NoReturn

import typer

from fr.commands.triage_cmd import (
    DirOpt,
    OrgOpt,
    RepoOpt,
    WorkspaceOpt,
    _load_state,
    _scope,
    console,
    err_console,
    fail,
    push_now,
    triage_app,
)
from fr.commands.triage_kanban_cmd import board_reads, local_ci_none
from fr.ghclient import GhClient, UnsupportedForgeOperation
from fr.hostclient import FORGE_ERRORS, client_for_url
from fr.labels import PREAPPROVED_FR
from fr.triage import placement_gate
from fr.triage.batch import (
    allowed_authors,
    batch_pr,
    batch_repo,
    distrust,
    save_queue_requests,
)
from fr.triage.errors import TriageError
from fr.triage.model import (
    Facts,
    Judgements,
    QueueAddEvent,
    QueueEntryRef,
    QueueRemoveEvent,
    Scope,
)
from fr.triage.operator_entries import reserved_entry
from fr.triage.queue_authority import ForgeLoginAuthority
from fr.triage.queue_requests import added
from fr.triage.scope_config import scope_id

queue_app = typer.Typer(
    name="queue",
    help="Put a PR in the wave merge queue, take it out, or list each PR's state.",
    no_args_is_help=True,
)
triage_app.add_typer(queue_app)

PrOpt = Annotated[
    str,
    typer.Option(
        "--pr", help="The PR: N in a one-repo scope, else OWNER/REPO#N.", show_default=False
    ),
]
AGAIN = "; nothing changed, run the command again"


def make_client(url: str) -> GhClient:
    """The forge adapter for the repo *url* names. Tests replace this."""
    return client_for_url(url)


def _target(pr: str, facts: Facts) -> tuple[str, int]:
    """The repo and number *pr* names: `N` in a one-repo scope, `OWNER/REPO#N` in any."""
    repo, _, number = pr.rpartition("#")
    if not repo:
        if len(facts.repos) != 1:
            fail(f"--pr {pr}: this scope holds {len(facts.repos)} repos; give OWNER/REPO#N")
        repo = facts.repos[0]
    if repo not in facts.repos:
        fail(f"--pr {pr}: {repo} is not a repo of this scope ({', '.join(facts.repos)})")
    if not number.isdigit() or int(number) < 1:
        fail(f"--pr {pr}: not a PR number")
    return repo, int(number)


def _unsupported(repo: str, exc: UnsupportedForgeOperation) -> NoReturn:
    """l-errors-r6: a glab or tea repo has no wave merge queue (the queue is held there)."""
    fail(f"the merge queue needs a GitHub repo ({repo} is {exc.backend}); nothing written")


def _client(facts: Facts, repo: str) -> GhClient:
    host = next((i.url.split("/")[2] for i in facts.issues if i.repo == repo), "github.com")
    return make_client(f"https://{host}/{repo}")


def _batch_of(repo: str, number: int, facts: Facts, judgements: Judgements) -> str | None:
    """The id of the scope's batch whose PR *number* is, or None."""
    for batch in judgements.batches:
        if batch_repo(batch, facts) == repo and (p := batch_pr(batch, facts)) is not None:
            if p.number == number:
                return batch.id
    return None


def _entry_head(
    facts: Facts, judgements: Judgements, repo: str, ref: QueueEntryRef
) -> tuple[str, str] | None:
    """Queue entry *ref*'s PR as the collected facts give it, its state and head ("" when its
    head is unread), None when they do not give it (spec 2026-12-batch-ci-reliability, p3-r6):
    a batch's PR, else the PR by number."""
    if ref.batch is not None:
        batch = next((b for b in judgements.batches if b.id == ref.batch), None)
        pr = batch_pr(batch, facts) if batch is not None else None
    else:
        pr = next((p for p in facts.collected_prs(repo) if p.number == ref.pr), None)
    return (str(pr.state), pr.head_oid) if pr is not None else None


def _refuse(repo: str, number: int, why: str) -> NoReturn:
    fail(f"{repo}#{number}: {why}; nothing written")


def _write(
    target: Path, judgements: Judgements, event: QueueAddEvent | QueueRemoveEvent, scope: Scope
) -> None:
    """Append *event* through the one writer and push the state ref now. A refusal of either
    restores the file byte for byte and exits 2 (R11); so does a failed connection, which may
    have left the event on the ref (gh#1959)."""
    from fr.triage.state_ref import StateRefPushFailed, StateRefPushRefused

    path = target / "judgements.yaml"
    before = path.read_bytes()
    read = list(judgements.queue_requests)
    try:
        save_queue_requests(path, [*read, event], read=read)
    except TriageError as exc:
        fail(f"{exc}{AGAIN}")
    try:
        push_now(scope, target)
    except TriageError as exc:
        path.write_bytes(before)
        if isinstance(exc, StateRefPushFailed) and not isinstance(exc, StateRefPushRefused):
            fail(
                f"{exc}; the local file is as it was. Run `fr triage state fetch`, then look at "
                "`fr triage queue list` before you run the command again"
            )
        fail(f"the state ref refused the write: {exc}{AGAIN}")


def _now(judgements: Judgements) -> datetime:
    """Now, or the last request's time if the clock is behind it (the time-order rule)."""
    now = datetime.now(UTC)
    last = judgements.queue_requests[-1].at if judgements.queue_requests else now
    return max(now, last)


@queue_app.command("add")
def queue_add_command(
    pr: PrOpt,
    preapproved: Annotated[
        bool,
        typer.Option(
            "--preapproved",
            help="The operator's leave for the driver to add approved-fr itself at each green, "
            "conflict-free head "
            "while the PR stays added (R13). In a repo with an approvers: list the PR also needs a "
            "preapproved-fr label that a login on it added.",
        ),
    ] = False,
    checkout: Annotated[
        list[str] | None,
        typer.Option(
            "--checkout",
            help="REPO=PATH: the clone of the PR's repo whose placement is read, as `batch "
            "drive` takes it; default: this directory's clone when its origin is that repo.",
        ),
    ] = None,
    repo: RepoOpt = None,
    org: OrgOpt = None,
    dir_override: DirOpt = None,
    workspace: WorkspaceOpt = None,
) -> None:
    """Put an open PR of this repo into the wave merge queue as an operator entry (R11).

    It lands like any entry once `approved-fr` is valid on its head and its own checks are
    green, and the open wave waits for it. A batch PR is already an entry: only
    --preapproved is recorded for it.

    Queue requests are not operator-only: any holder of a forge credential can add and remove,
    and in a repo with no `approvers:` list in .fr/triage.yaml also preapprove. In a repo with the
    list, --preapproved only records the request: the driver approves the PR while it carries a
    `preapproved-fr` label that a login on the list added last. fr never adds that label to a PR."""
    scope = _scope(repo, org)
    target, facts, judgements = _load_state(scope, dir_override, workspace, acts=True)
    owner_repo, number = _target(pr, facts)
    if why := facts.release_refusal(owner_repo):
        fail(f"{owner_repo}: {why}; nothing written")
    # gates-and-queue R30: the queue serves only a repo off the `repo` placement
    try:  # p4-r9: at the clone the driver reads, not whatever the working directory is
        clone = placement_gate.clone_option(owner_repo, checkout)
    except TriageError as exc:
        fail(f"{exc}; nothing written")
    where = placement_gate.placement_here(owner_repo, clone=clone)
    if why := placement_gate.refusal(owner_repo, where):
        fail(f"{why}; nothing written")
    client = _client(facts, owner_repo)
    authority = ForgeLoginAuthority(client_for=lambda r: _client(facts, r))
    try:
        view = client.pr_view(owner_repo, number)
        default = client.repo_default_branch(owner_repo)
        login = authority.requester(owner_repo)
    except FORGE_ERRORS as exc:
        fail(f"{owner_repo}#{number}: a forge read failed: {exc}; nothing written")
    except UnsupportedForgeOperation as exc:
        _unsupported(owner_repo, exc)
    if view.get("state") != "OPEN":
        _refuse(owner_repo, number, f"the PR is not open ({view.get('state')})")
    if (base := str(view.get("base_ref") or "")) != default:
        _refuse(owner_repo, number, f"its base {base!r} is not the default branch {default!r}")
    batch = _batch_of(owner_repo, number, facts, judgements)
    known = facts.find_pr(owner_repo, number)
    # A batch's PR was trusted by `batch_pr` itself; any other PR on the same read (gh#1741).
    if batch is None and (
        why := distrust(
            known.author if known else None,
            known.cross_repo if known else None,
            allowed_authors(owner_repo, facts),
        )
    ):
        _refuse(owner_repo, number, why)
    sid = scope_id(scope)
    if number in added(judgements.queue_requests, owner_repo, sid):
        _refuse(owner_repo, number, "already added (`fr triage queue remove` takes it out)")
    head_ref = str(view.get("head_ref") or (known.head_ref if known else ""))
    if (kind := reserved_entry(owner_repo, number, head_ref, judgements)) is not None:
        _refuse(owner_repo, number, f"it is fr's own {kind} entry")
    if batch is not None and not preapproved:
        _refuse(owner_repo, number, f"it is batch {batch}'s PR, already an entry; add "
                "--preapproved to let the driver approve it")  # fmt: skip
    event = QueueAddEvent(kind="queue_add", at=_now(judgements), repo=owner_repo, scope=sid,
                          pr=number, by=login, preapproved=preapproved)  # fmt: skip
    _write(target, judgements, event, scope)
    what = f"batch {batch}'s PR preapproved" if batch else "added to the merge queue"
    console.print(
        f"added {owner_repo}#{number} as {login}: {what}"
        + (" (preapproved)" if preapproved and not batch else ""),
        markup=False,
    )
    if note := _head_note(client, owner_repo, number, view, facts, judgements):
        console.print(f"note: {owner_repo}#{number} {note}", markup=False)
    if preapproved and facts.config_for(owner_repo).approvers is not None:
        console.print(
            f"note: {owner_repo} lists who approves a merge, so the driver approves "
            f"{owner_repo}#{number} only while it carries a {PREAPPROVED_FR.name} label that a "
            "login on that list added last",
            markup=False,
        )
    if preapproved and not authority.is_operator(login, owner_repo, facts):
        console.print(
            f"warning: {login} is not an allowed author of {owner_repo}, so the driver will "
            "not approve it",
            markup=False,
        )


def _head_note(
    client: GhClient,
    repo: str,
    number: int,
    view: dict[str, object],
    facts: Facts,
    judgements: Judgements,
) -> str:
    """R32's advisory note after an add, "" when there is nothing to say: the PR's own head is
    red or conflicting (`_own_head`), its checks could not be read, or its head moved while
    they were read (they are read by PR number, so they may be another head's). Its reads
    never abort the add, which is already written."""
    try:
        state = _own_head(client, repo, number, view, facts, judgements)
    except FORGE_ERRORS as exc:
        return f"was added, but fr could not read its checks ({exc}): it says nothing of its state"
    except UnsupportedForgeOperation as exc:
        return f"was added, but fr could not read its checks ({exc}): it says nothing of its state"
    if state is None:
        return ("was added, but its head moved while fr read its checks: it says nothing of "
                "its state")  # fmt: skip
    if not state:
        return ""
    return f"is {state}; the queue holds it out until its head moves (gates-and-queue R32)"


def _own_head(
    client: GhClient,
    repo: str,
    number: int,
    view: dict[str, object],
    facts: Facts,
    judgements: Judgements,
) -> str | None:
    """R32: `red at <sha>: <checks>` or `conflicts: <paths>` when the PR's own head is red or
    conflicting, else "". None when the head moved between the PR read and the checks read
    (re-read after them). The paths are known when a conflict was met at that head; else they
    are `paths unknown` until the driver trial-merges it."""
    from fr.checkstate import bucket_verdict
    from fr.triage.batch_drive import checks_verdict
    from fr.triage.mergeability import conflicting
    from fr.triage.model import ConflictEvent
    from fr.triage.operator_entries import live_counts

    head = str(view.get("head_oid") or "")
    required, every = client.pr_required_checks(repo, number), client.pr_checks(repo, number)
    if str(client.pr_view(repo, number).get("head_oid") or "") != head:
        return None
    ci_none, unread = local_ci_none(facts)
    for note in unread:
        err_console.print(f"note: {note}", markup=False, soft_wrap=True)
    checks, failing = checks_verdict(required, live_counts(every), ci_none=repo in ci_none)
    if checks == "failing":
        named = [str(c.get("name") or "") for c in (required or every)
                 if bucket_verdict(c.get("bucket")) == "fail"]  # fmt: skip
        return f"red at {head[:12]}: {', '.join(n for n in named if n) or ', '.join(failing)}"
    if not conflicting(str(view.get("mergeable") or ""), str(view.get("merge_state") or "")):
        return ""
    batch = _batch_of(repo, number, facts, judgements)
    found = next((b for b in judgements.batches if b.id == batch), None)
    met = [e for e in (found.events if found else ()) if isinstance(e, ConflictEvent)
           and e.head == head]  # fmt: skip
    return f"conflicts: {', '.join(met[-1].paths) if met else 'paths unknown'}"


@queue_app.command("list")
def queue_list_command(
    repo: RepoOpt = None,
    org: OrgOpt = None,
    dir_override: DirOpt = None,
    workspace: WorkspaceOpt = None,
) -> None:
    """Print each PR the merge queue knows, in queue order, with its one state (R31).

    From the collected facts and the driver's live answers the board reads too (a label's
    adder, a cancelled-only red PR, a repo whose git settings ask; triage-board-fixes R4):
    the states the board and the driver's queue line print, except that the last final release
    and the pass labels of merged gated PRs are not read here (the board fetches tags for
    them), so a gated PR may read as waiting. What could not be read is one
    line per cause on stderr. Writes nothing. Run `fr triage collect` first for a fresh read."""
    from fr.triage.gated_merged import GatedInputs
    from fr.triage.kanban import _default_plan
    from fr.triage.views import facts_scope_args

    scope = _scope(repo, org)
    _, facts, judgements = _load_state(scope, dir_override, workspace, read_only=True)
    ci_none, unread_ci = local_ci_none(facts)
    reads = board_reads(facts, judgements, ci_none, proofs=False)  # it shows no proof
    for note in (*unread_ci, *reads.notes):
        err_console.print(f"note: {note}", markup=False, soft_wrap=True)
    unread = "fr triage queue list does not read it; the Batches page does, in this repo's clone"
    _, plan = _default_plan(
        facts, judgements, ci_none, facts_scope_args(facts), reads=reads,
        gated=GatedInputs(since_unread=dict.fromkeys(facts.repos, unread)),
    )  # fmt: skip
    if not plan.queues:
        console.print("no merge queue in this scope", markup=False)
        return
    for queue in plan.queues:
        view = queue.view
        if view is None:
            continue
        base = f"on {view.base[:12]}" if view.base else "on an unread base"
        halted = f" · halted ({view.halted})" if view.halted else ""
        halted += f" · held ({view.hold})" if view.hold else ""
        halted += f" · {view.release_hold}" if view.release_hold else ""
        console.print(f"queue {view.repo}: {base}{halted}", markup=False)
        for key, state in view.entries:
            console.print(f"  {key}  {state}", markup=False)
        for key in view.landed:
            console.print(f"  {key}  landed", markup=False)
        if not view.entries and not view.landed:
            console.print("  (empty)", markup=False)


@queue_app.command("remove")
def queue_remove_command(
    pr: PrOpt,
    repo: RepoOpt = None,
    org: OrgOpt = None,
    dir_override: DirOpt = None,
    workspace: WorkspaceOpt = None,
) -> None:
    """Take a PR `queue add` put in out again (R11): the driver ejects it from a combination
    with reason `operator`, and a batch PR's preapproval ends."""
    scope = _scope(repo, org)
    target, facts, judgements = _load_state(scope, dir_override, workspace, acts=True)
    owner_repo, number = _target(pr, facts)
    sid = scope_id(scope)
    if number not in added(judgements.queue_requests, owner_repo, sid):
        _refuse(owner_repo, number, "not added (`fr triage queue add` puts it in)")
    try:
        login = ForgeLoginAuthority(client_for=lambda r: _client(facts, r)).requester(owner_repo)
    except FORGE_ERRORS as exc:
        fail(f"{owner_repo}#{number}: a forge read failed: {exc}; nothing written")
    except UnsupportedForgeOperation as exc:
        _unsupported(owner_repo, exc)
    event = QueueRemoveEvent(kind="queue_remove", at=_now(judgements), repo=owner_repo,
                             scope=sid, pr=number, by=login)  # fmt: skip
    _write(target, judgements, event, scope)
    batch = _batch_of(owner_repo, number, facts, judgements)
    what = f"batch {batch}'s preapproval withdrawn" if batch else "out of the merge queue"
    console.print(f"removed {owner_repo}#{number} as {login}: {what}", markup=False)


@queue_app.command("retry")
def queue_retry_command(
    queue_repo: Annotated[
        str | None,
        typer.Argument(
            help="OWNER/REPO whose halted merge queue or infrastructure holds to retry "
            "(default: every one)."
        ),
    ] = None,
    yes: Annotated[bool, typer.Option("--yes", help="Act; without it, print the plan.")] = False,
    repo: RepoOpt = None,
    org: OrgOpt = None,
    dir_override: DirOpt = None,
    workspace: WorkspaceOpt = None,
) -> None:
    """Let a halted merge queue try again, and lift its infrastructure holds.

    Writes a `queue_retry` event (wave-merge-queue R28), so the next pass rebuilds every
    combination and lands again. A refusal that persists halts the queue anew. The same event
    lifts every infrastructure hold of the queue, a release's too, and gives each held PR a
    fresh set of timeout retries: it joins a new candidate, which needs its own green CI (spec
    2026-12-batch-ci-reliability R15)."""
    from fr.triage.model import QueueRetryEvent
    from fr.triage.queue_record import halted, queue_writer, timeout_holds

    scope = _scope(repo, org)
    target, facts, judgements = _load_state(scope, dir_override, workspace, acts=yes)
    sid = scope_id(scope)
    halts = halted(list(judgements.queues), sid, queue_repo)
    holds = timeout_holds(list(judgements.queues), sid, partial(_entry_head, facts, judgements),
                          queue_repo)  # fmt: skip
    stopped = sorted(halts.keys() | holds.keys())
    if not stopped:
        where = f" for {queue_repo}" if queue_repo else ""
        fail(f"no halted merge queue and no infrastructure hold in scope {sid}{where}; "
             "nothing to retry", code=1)  # fmt: skip
    for name, why in facts.release_refusals().items():
        if name in stopped:
            console.print(f"{name}: {why}; not retried", markup=False)
            stopped.remove(name)
    if not stopped:
        fail("no eligible merge queue; nothing written", code=2)
    for name in stopped:
        if (halt := halts.get(name)) is not None:
            console.print(
                f"retry {name}'s merge queue ({halt.state}: {halt.detail}): append a "
                "queue_retry event; the next pass rebuilds and lands again",
                markup=False,
            )
        for line in holds.get(name, ()):
            console.print(f"lift {name}'s infrastructure hold {line}", markup=False)
        if name not in halts:
            console.print(
                f"retry {name}'s merge queue: append a queue_retry event; each held PR joins "
                "a new candidate with fresh retries",
                markup=False,
            )
        console.print(  # p3-r6: the event lifts more than what is listed
            f"every timeout count of {name}'s queue starts again, not only the held ones'",
            markup=False,
        )
    if not yes:
        console.print("nothing written; re-run with --yes to act", markup=False)
        return
    for name in stopped:
        try:  # p4-r7: a record another writer ended or moved meanwhile is a named refusal
            queue_writer(target, name, sid)(
                QueueRetryEvent(kind="queue_retry", at=datetime.now(UTC), detail="operator")
            )
        except TriageError as exc:
            fail(f"cannot retry {name}'s merge queue: {exc}", code=2)
    console.print(f"retried {len(stopped)} queue(s)", markup=False)


_VERSION = re.compile(r"^\d+\.\d+\.\d+(-rc\.[1-9]\d*)?$")


@queue_app.command("release")
def queue_release_command(
    queue_repo: Annotated[
        str | None,
        typer.Argument(help="OWNER/REPO whose release to act on (default: the scope's one queue)."),
    ] = None,
    retry: Annotated[bool, typer.Option("--retry", help="Lift a blocked release (R53).")] = False,
    version: Annotated[
        str | None,
        typer.Option("--version", help="Form a release-only train with this X.Y.Z[-rc.N] (R52)."),
    ] = None,
    cancel: Annotated[
        bool, typer.Option("--cancel", help="Drop an asked release, pending or refused.")
    ] = False,
    yes: Annotated[bool, typer.Option("--yes", help="Act; without it, print the plan.")] = False,
    repo: RepoOpt = None,
    org: OrgOpt = None,
    dir_override: DirOpt = None,
    workspace: WorkspaceOpt = None,
) -> None:
    """Lift a blocked release, or ask the queue for a release with a number you name.

    Under `queue.release: train` the queue makes every release (spec 2026-12-09-gates-and-queue
    R52, R53). `--retry` lifts a release that two trains in a row found at fault, so the next
    train carries a release commit again. `--version X` makes the next pass form a train that
    holds only the release commit of X: it replaces the release workflow's `version` input. A
    final still needs no holding gate to wait; the release program refuses it otherwise, and the
    queue then records the refusal and goes on landing PRs. `--cancel` drops an asked release,
    pending or refused. Writes one `release_retry` event to the repo's queue record."""
    from fr.triage.model import QueueReleaseRetryEvent
    from fr.triage.queue_record import blocked_releases, queue_repos, queue_writer
    from fr.triage.wave_queue import latest_record, replay

    if sum((retry, version is not None, cancel)) != 1:
        fail("name exactly one of --retry, --version X and --cancel", code=2)
    if version is not None and not _VERSION.match(version):
        fail(f"--version {version!r} is not X.Y.Z or X.Y.Z-rc.N", code=2)
    scope = _scope(repo, org)
    target, facts, judgements = _load_state(scope, dir_override, workspace, acts=yes)
    sid = scope_id(scope)
    records = list(judgements.queues)
    names = queue_repos(records, sid, queue_repo)
    if not names:
        where = f" of {queue_repo}" if queue_repo else ""
        fail(f"no merge queue record{where} in scope {sid}: the driver starts one on its first "
             "pass", code=1)  # fmt: skip
    if len(names) > 1:
        fail(f"scope {sid} has queues of {', '.join(names)}: name one", code=2)
    (name,) = names
    if not cancel and (why := facts.release_refusal(name)):
        fail(f"{name}: {why}; nothing written", code=2)
    if retry:
        block = blocked_releases(records, sid, name).get(name)
        if block is None:
            fail(f"{name}'s release is not blocked; nothing to retry", code=1)
        said = (f"lift {name}'s blocked release {block.version}: the next train carries a "
                "release commit again")  # fmt: skip
    elif cancel:  # p10-r1: drop an asked release, pending or refused
        current = latest_record(records, sid, name)
        rep = replay(current) if current is not None else None
        what = (rep.asked or (rep.refused.version if rep.refused else None)) if rep else None
        if what is None:
            fail(f"{name}'s queue has no asked release to cancel", code=1)
        said = f"drop the release {what} asked of {name}'s queue"
    else:
        said = f"ask {name}'s queue for release {version}: the next pass forms a train of it"
    console.print(f"{said} (a release_retry event)", markup=False)
    if not yes:
        console.print("nothing written; re-run with --yes to act", markup=False)
        return
    try:
        queue_writer(target, name, sid)(
            QueueReleaseRetryEvent(
                kind="release_retry",
                at=datetime.now(UTC),
                version=version,
                by="operator",
                cancel=cancel,
            )
        )
    except TriageError as exc:
        fail(f"cannot write {name}'s queue record: {exc}", code=2)
    console.print("written", markup=False)

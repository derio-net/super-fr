"""`batch adopt`: a session already running goes under the wave driver (spec
2026-10-06-triage-batch-adopt; spec 2026-11-28-arch-triage-ports R7, #1520 step 6).

`adopt_batch` and the helpers only it reaches: every read and refusal first, then the plan,
then each step not yet done. It reaches the runner, the adapter, the checkout, the console
and every refusal through a `DriverPorts` (`ports=`, which the command module builds in
`command_ports()`); the preflight it shares with `batch dispatch` is `batch_preflight`'s.
Nothing here imports `fr.commands`, `fr_dispatch` or `typer`, or runs a process
(`tests/unit/test_triage_driver_layering.py`).
"""

from __future__ import annotations

import shlex
from collections.abc import Callable, Iterable, Mapping
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

from fr.ghclient import GhClient, UnsupportedForgeOperation
from fr.git_policy.writer import RemoteWrite, RemoteWriteRefused
from fr.hostclient import FORGE_ERRORS
from fr.isolation.adopt import (
    bind_session,
    enter_workspace,
    reusable_workspace,
    workspace_containing,
    workspace_path,
)
from fr.isolation.rename import IsolationError, rename_branch
from fr.labels import FR_IN_PROGRESS
from fr.triage.batch import (
    allowed_authors,
    batch_branch,
    batch_repo,
    derive_batch_stage,
    distrust,
    lifecycle_events,
    resolve_launch,
)
from fr.triage.batch_dispatch import (
    DISPATCHABLE,
    NO_APPROVAL_LINE,
    _forge_writes,
    _reservation,
    obsolete_refusal,
)
from fr.triage.batch_preflight import (
    _find,
    _host_of,
    _orchestrator,
    _placement_gate,
    _probe,
    _tracking_gate,
    _with_event,
    _with_runner,
    refuse_workflow_release,
)
from fr.triage.driver import HOST, Driver
from fr.triage.errors import TriageError
from fr.triage.gitseam import Checkout
from fr.triage.logins import matches, record_is_bot
from fr.triage.model import Batch, DispatchEvent, Facts, Judgements
from fr.triage.prerequisites import (
    COMMAND_AGAIN,
    StartProof,
    adopt_proof,
    ensure_start,
    record_landings,
    scope_args,
)
from fr.triage.session_tabs import show_batch
from fr.triage.timestamps import parse_aware

if TYPE_CHECKING:
    from fr.triage.wave_driver_ports import DriverPorts

_ADOPTER_METHODS = ("describe", "list_sessions", "adopt")


def _adopter(runner: object) -> bool:
    """Whether *runner* is a `SessionAdopter` (spec 2026-10-06-triage-batch-adopt §E),
    read off its methods: this module imports no `fr_dispatch`."""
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


def _supersede_noted(
    comments: Iterable[Mapping[str, Any]], new_number: int, allowed: frozenset[str]
) -> bool:
    """Whether an allowed author already commented that the old PR is superseded by
    PR *new_number* (spec 2026-11-30-forge-text-redaction R3)."""
    return any(
        matches(str(c.get("author") or ""), record_is_bot(c), allowed)
        and str(c.get("body", "")).startswith(f"Superseded by #{new_number}")
        for c in comments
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
    ports: DriverPorts,
) -> None:
    """The body of `batch adopt` (spec 2026-10-06-triage-batch-adopt §A): every read
    and refusal first, then the plan, then — with *yes* — each step not yet done.
    *driver* names the runner, as for `dispatch_batch` (cloud-triage R10)."""
    try:
        to = driver.runner_for(batch, to)
    except TriageError as exc:
        ports.fail(str(exc))
    # 1. The batch, its stage, and whether this is a re-run of an adoption (R2, R10).
    owner_repo = batch_repo(batch, facts)
    if owner_repo is None:
        ports.fail(f"batch {batch.id!r}: its repo {batch.repo_name!r} is not in this scope's facts")
    refuse_workflow_release(ports, facts, owner_repo)
    new = batch_branch(batch)
    old = branch
    lifecycle = lifecycle_events(batch)
    last = lifecycle[-1] if lifecycle else None
    recorded = isinstance(last, DispatchEvent) and last.handle == tab and last.branch == new
    if not recorded:
        stage = derive_batch_stage(batch, facts)
        if stage == "obsolete":
            ports.fail(obsolete_refusal(batch.id, "adopt"))
        if stage not in DISPATCHABLE:
            ports.fail(
                f"batch {batch.id!r} is {stage}; adopt takes a batch `batch dispatch` would "
                f"start ({', '.join(sorted(DISPATCHABLE))})"
            )
    _tracking_gate(ports, checkout_path, owner_repo, yes=yes)  # before any forge call
    _placement_gate(ports, checkout_path, owner_repo, yes=yes)  # gates-and-queue R30
    _rename_gate(ports, checkout_path, old, new)  # p4-r5: the rename R30 leaves unbuilt
    client = ports.make_client(f"https://{_host_of(facts, owner_repo)}/{owner_repo}")

    # 2. The runner: it must adopt sessions.
    try:
        resolved = resolve_launch(
            _with_runner(batch, to),
            facts.config_for(owner_repo),
            orchestrator=_orchestrator(checkout_path),
        )
    except TriageError as exc:
        ports.fail(str(exc))
    runner_name = str(resolved.launch.runner)
    runner: Any = ports.load_runner(runner_name)
    if not _adopter(runner):
        ports.fail(f"runner `{runner_name}` cannot adopt sessions (it is no SessionAdopter)")
    probe = _probe(ports, owner_repo, batch, resolved.launch)
    refusal = runner.preflight([probe])
    if refusal:
        ports.fail(f"runner `{runner_name}` refused: {refusal}")

    # 3. The session (R9's tab and agent refusals).
    session = runner.describe(tab)
    if session is None:
        ports.fail(
            f"runner `{runner_name}` has no tab {tab}; `fr triage batch adopt --list` lists them"
        )
    if session.label != probe.id and "/run/batch-" in session.label:
        ports.fail(f"tab {tab} is labelled {session.label}: it is another batch's session")
    if session.agent is None:
        ports.fail(f"tab {tab} does not hold exactly one agent (it holds none, or several)")
    if session.status == "working":
        ports.fail(
            f"the agent in tab {tab} is working: renaming its branch under it races its next "
            "push. Wait until it is idle, then adopt"
        )

    # 4. The git side and the PRs (R9's branch and worktree refusals).
    checkout = ports.open_checkout(checkout_path, owner_repo)
    try:
        default = checkout.default_branch()
    except TriageError as exc:
        ports.fail(str(exc))
    if new == default:
        ports.fail(f"batch branch {new} is {owner_repo}'s default branch: refusing")
    if old == default:  # 2026-10-11 §B: a session in a base clone moves to a workspace
        _adopt_from_default(
            ports, target, facts, judgements, batch, checkout=checkout, default=default,
            tab=tab, session=session, runner=runner, runner_name=runner_name, probe=probe,
            client=client, owner_repo=owner_repo, recorded=recorded, last=last,
            checkout_path=checkout_path, yes=yes, hold=hold,
        )  # fmt: skip
        return
    try:
        worktree = (checkout.worktree_of(old) if old != new else None) or checkout.worktree_of(new)
        if worktree is None:
            ports.fail(f"no worktree of {checkout.path} has {old} (or {new}) checked out")
        if Path(worktree).resolve() == Path(checkout.main_worktree()).resolve():
            ports.fail(
                f"{old} is checked out in the main worktree {worktree}: adopt renames only a "
                "linked worktree's branch"
            )
        # Planned even when *old* is *new*: R9's worktree refusals hold either way.
        renames = rename_branch(checkout.path, worktree, old, new, dry_run=True)
        pending_local = old != new and checkout.has_branch(old)
        remote_old = old != new and checkout.remote_branch_exists(old)
        remote_new = checkout.remote_branch_exists(new)
    except IsolationError as exc:
        ports.fail(str(exc))
    except TriageError as exc:
        ports.fail(str(exc))
    if remote_new and pending_local:
        ports.fail(f"branch {new} is already on origin and is not this adoption's: refusing")
    proof = _proven(
        ports, target, batch, judgements, facts, checkout, owner_repo, client, at=worktree
    )
    allowed = allowed_authors(owner_repo, facts)
    try:
        old_open = _open_prs(client, owner_repo, old) if old != new else []
        new_open = _open_prs(client, owner_repo, new)
    except UnsupportedForgeOperation as exc:
        ports.fail(str(exc))
    except FORGE_ERRORS as exc:
        ports.fail(f"cannot read {owner_repo}'s PRs: {exc}")
    # A head NAME is chosen by whoever opens the PR, a fork included (gh#936): an
    # untrusted PR is never copied, commented on or closed, nor taken as ours.
    for head, open_prs, what in ((old, old_open, "adopt never supersedes it"),
                                 (new, new_open, "it is not this adoption's")):  # fmt: skip
        for p in open_prs:
            if (why := _untrusted(p, allowed)) is not None:
                ports.fail(
                    f"open PR #{p['number']} on {head} is not trusted ({why}): {what}; refusing"
                )
    old_pr = max(old_open, key=lambda p: int(p["number"]), default=None)
    new_pr = max(new_open, key=lambda p: int(p["number"]), default=None)
    try:
        old_view = client.pr_view(owner_repo, int(old_pr["number"])) if old_pr else None
        commented = bool(
            old_pr
            and new_pr
            and _supersede_noted(
                client.list_issue_comments(owner_repo, int(old_pr["number"])),
                int(new_pr["number"]),
                allowed,
            )
        )
    except UnsupportedForgeOperation as exc:
        ports.fail(str(exc))
    except FORGE_ERRORS as exc:
        ports.fail(f"cannot read {owner_repo}'s PRs: {exc}")
    publish = not remote_new and (remote_old or old_pr is not None)

    # 5. The version (R11), the event time (§D) and a dry run of the write.
    reserved, floor, event, after = _adopt_event(
        ports, target, facts, judgements, batch, checkout, owner_repo, recorded=recorded,
        last=last, runner_name=runner_name, tab=tab, new=new, opened=_pr_time(new_pr),
    )  # fmt: skip

    # 6. The plan (R8).
    state: dict[str, Any] = {"pr": new_pr, "event": event, "after": after}

    def _pr_ref() -> str | None:
        pr = state["pr"]
        return f"#{pr['number']} ({pr['url']})" if pr else None

    _say_session(ports, tab, batch, probe, session, runner_name)
    ports.say(f"  branch: {old} -> {new} in {worktree}")
    for step in renames:
        ports.say(f"    {step}")
    if old != new and not renames:
        ports.say("    already renamed")
    if publish:
        ports.say(f"  remote: publish {new} (git push -u origin {new})")
    elif not remote_new:
        ports.say(f"  remote: {old} was never pushed; nothing to publish")
    if old_pr is not None and old_view is not None:
        kind = "draft PR" if old_view.get("draft") else "PR"
        if new_pr is None:
            ports.say(
                f"  forge: supersede PR #{old_pr['number']} with a new {kind} from {new} into "
                f"{old_view.get('base_ref')} ({old_view.get('title')!r}), then comment and "
                f"close #{old_pr['number']}"
            )
        else:
            ports.say(f"  forge: supersede PR #{old_pr['number']} by the open #{new_pr['number']}")
    if remote_old:
        ports.say(f"  forge: delete remote branch {old}")
    writes = [RemoteWrite("push", new)] if publish else []
    if old_pr is not None and new_pr is None:
        writes.append(RemoteWrite("pr", new))
    if old_pr is not None:  # forge-writes R5: closing the old PR is a PR write
        writes.append(RemoteWrite("close", f"#{old_pr['number']}"))
    if remote_old:  # and deleting the old branch a push
        writes.append(RemoteWrite("delete", old))
    gate = ports.remote_gate(checkout.path)  # an unreadable settings file refuses there
    for write in (w for w in writes if gate.asks(w)):  # R5: the plan names what asks
        ports.say(f"  asks first: {write.setting}: ask ({write.describe()})")
    shown_pr = _pr_ref()
    if shown_pr is None and old_pr is not None and new_pr is None:
        shown_pr = "#<new PR>"
    _say_tail(ports, tab, probe, runner, runner_name, recorded=recorded, new=new, reserved=reserved,
              hold=hold, message=adopt_message(batch, probe.id, old, new, shown_pr, reserved,
                                               hold=hold))  # fmt: skip
    if not yes:
        ports.say("nothing written; re-run with --yes to act")
        return

    try:  # push-settings-gate R5: one question, before any write, naming both
        gate.approve(writes)
    except RemoteWriteRefused as exc:
        ports.fail(f"adopt wrote nothing: {exc}")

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
    if proof is not None and (proof.landings or proof.dropped):  # R14: after the rename
        record = (f"record {new}'s landings", lambda: ensure_start(proof, checkout, COMMAND_AGAIN))
        steps.append(record)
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
        ports, target, facts, judgements, batch, state, tab=tab, runner=runner, probe=probe,
        client=client, owner_repo=owner_repo, recorded=recorded,
        message=lambda: adopt_message(batch, probe.id, old, new, _pr_ref(), reserved,
                                      hold=hold),
    )  # fmt: skip
    _run_adopt_steps(
        ports, steps, batch=batch, tab=tab, old=old, checkout_path=checkout_path, hold=hold
    )
    ports.say(f"adopted tab {tab} as batch {batch.id} on {new}")


def _proven(
    ports: DriverPorts,
    target: Path,
    batch: Batch,
    judgements: Judgements,
    facts: Facts,
    checkout: Checkout,
    owner_repo: str,
    client: GhClient,
    *,
    at: Path | None,
) -> StartProof | None:
    """A batch with prerequisites is adopted only with the proof of a dispatch (2026-12-batch-
    prerequisite-ancestry R14), read before the first write; a hold refuses, nothing written."""
    proof = adopt_proof(
        batch, judgements.batches, facts, checkout, owner_repo, client, at=at,
        scope=scope_args(facts, target),
    )  # fmt: skip
    if proof is not None and proof.reason is not None:
        ports.fail(f"batch {batch.id!r} cannot be adopted: {proof.reason}")
    return proof


def _adopt_event(
    ports: DriverPorts,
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
        reserved = _reservation(ports, checkout, facts, judgements, batch, owner_repo)
    # Whole seconds, as the forge's createdAt is: a PR opened in the same second as
    # the event is still of it (`of_dispatch`, created >= at). Never before the last event.
    floor = batch.events[-1].at if batch.events else None
    at = ports.now_after(batch).replace(microsecond=0)
    at = max(at, floor) if floor is not None else at
    if opened is not None and opened < at:  # a re-run: that PR was opened by this adoption
        at = max(opened, floor) if floor is not None else opened
    event = DispatchEvent(
        kind="dispatch", at=at, runner=runner_name, handle=tab, branch=new,
        reserved_version=reserved,
    )  # fmt: skip
    after = _with_event(judgements, batch, event)
    if not recorded:
        ports.write(target, after, facts, read=judgements.batches, dry_run=True)
    return reserved, floor, event, after


def _say_session(
    ports: DriverPorts, tab: str, batch: Batch, probe: Any, session: Any, runner_name: str
) -> None:
    ports.say(f"adopt tab {tab} as batch {batch.id} ({probe.id})")
    ports.say(f"  session: {session.label!r} in {session.group or '-'}, agent {session.agent} "
         f"({session.status}); runner {runner_name}")  # fmt: skip


def _say_tail(
    ports: DriverPorts,
    tab: str,
    probe: Any,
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
    ports.say(f"  runner: rename tab {tab} to {probe.id}, and its agent")
    if recorded:
        ports.say("  record: the dispatch event is recorded already")
    else:
        ports.say(f"  record: dispatch event (runner {runner_name}, handle {tab}, branch {new}, "
             f"reserved version {reserved or '(none)'})")  # fmt: skip
    ports.say(f"  forge: add {FR_IN_PROGRESS.name} and the marker comment on every member")
    if callable(getattr(runner, "message", None)):
        ports.say(f"  runner: message the agent ({'held' if hold else 'not held'})")
        for line in message.splitlines():
            ports.say(f"    | {line}")


def _adopt_tail_steps(
    ports: DriverPorts,
    target: Path,
    facts: Facts,
    judgements: Judgements,
    batch: Batch,
    state: dict[str, Any],
    *,
    tab: str,
    runner: Any,
    probe: Any,
    client: GhClient,
    owner_repo: str,
    recorded: bool,
    message: Callable[[], str],
) -> list[tuple[str, Callable[[], object]]]:
    """The steps both adopt paths end with: adopt the tab, record the event (unless a
    re-run recorded it), mark every member, message the agent. *state*["after"] is
    the batches once the event is appended; *message* builds the text when sent."""

    def _adopt() -> None:
        runner.adopt(probe, tab)
        if recorded:  # a re-run: the event is saved already, so the worker is shown now
            show_batch(ports, runner, facts, batch)

    def _record() -> None:
        ports.save(target, state["after"], facts, read=judgements.batches)
        # R9: shown once the event is saved, before the forge marks, which may stop adopt;
        # showing is soft and never fails a step.
        show_batch(ports, runner, facts, _find(ports, state["after"], batch.id))

    steps: list[tuple[str, Callable[[], object]]] = [(f"adopt tab {tab}", _adopt)]
    if not recorded:
        steps.append(("record the dispatch event", _record))

    def _marks() -> None:
        failed = _forge_writes(
            ports, client, owner_repo, _find(ports, state["after"], batch.id), probe.id
        )
        if failed:
            raise RuntimeError("; ".join(failed))

    steps.append(("mark every member on the forge", _marks))
    if callable(getattr(runner, "message", None)):
        steps.append(("message the agent", lambda: runner.message(probe, message())))
    return steps


def _run_adopt_steps(
    ports: DriverPorts,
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
            if ports.is_refusal(exc) and getattr(exc, "exit_code", None) == 0:
                raise
            # A refusal inside a step (`_fail`) printed its words already; exit 2 is
            # for refusals before any write, so it too ends in this report (p1-r8).
            detail = "refused, as printed above" if ports.is_refusal(exc) else exc
            remaining = [w for w, _ in steps[i:]]
            ports.fail(
                f"adopt stopped at: {what}: {detail}. Done: {'; '.join(done) or 'nothing'}. "
                f"Still remain: {'; '.join(remaining)}. Re-run the same command to finish: "
                f"`fr triage batch adopt {shlex.quote(batch.id)} --tab {shlex.quote(tab)} "
                f"--branch {shlex.quote(old)}"
                f"{f' --checkout {shlex.quote(str(checkout_path))}' if checkout_path else ''}"
                f"{'' if hold else ' --no-hold'} --yes`",
                code=1,
            )
        done.append(what)


def _refuse_agent_elsewhere(ports: DriverPorts, cwd: Path, root: Path, new: str) -> None:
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
        ports.fail(
            f"the agent works in {cwd}, not in this checkout {root}; pass --checkout with "
            "the clone it works in"
        )
    on = f" on {branch}" if branch else " on a detached HEAD"
    hint = (
        f"adopt takes a session on {new}, or one in the main worktree on the default branch; "
        "renaming another branch is not built yet"
    )
    ports.fail(
        f"the agent works in {cwd}{on}, not in this checkout {root} nor in {new}'s fr "
        f"workspace: {hint}"
    )


def _rename_gate(ports: DriverPorts, checkout_path: Path | None, old: str, new: str) -> None:
    """p4-r5: refuse a real rename (*old* is not *new* nor the default branch, whose session
    moves without one) before the first forge call. The batch engine serves only quiet and
    stealth (gates-and-queue R30), where the branch name is the feature's path below the
    placement's root, and that rename is not built (`fr.isolation.rename.plan_rename`
    refuses it too, later). A clone or placement this cannot read is left to the gates after
    it, which refuse it by name."""
    from fr.triage import placement_gate

    if old == new:
        return
    checkout = ports.make_checkout(checkout_path)  # local reads only
    try:
        if old == checkout.default_branch():
            return
    except TriageError:
        return
    placement = placement_gate.read_placement(checkout.path)
    if placement in placement_gate.SERVED:
        ports.fail(
            f"adopt cannot rename {old} to {new} under placement {placement}: the branch name "
            "is the feature's path below the placement's root, and that rename is not built "
            f"yet; adopt a session already on {new} (`--branch {new}`); nothing written"
        )


def _adopt_from_default(
    ports: DriverPorts,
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
    probe: Any,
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
            ports.fail(
                f"the base clone is on {on or 'a detached HEAD'}, not {default} ({root}): "
                f"adopting from the default branch needs {default} checked out there"
            )
        dirty = checkout.dirty_paths()
        if dirty:
            ports.fail(
                f"the base clone {root} has uncommitted changes: {', '.join(dirty)}. Commit "
                "or stash them first: the workspace is cut from origin, so they would be lost "
                "to the batch"
            )
        checkout.fetch()
        unpushed = checkout.unpushed(default)
        if unpushed:
            ports.fail(
                f"local {default} has commits origin/{default} lacks: {'; '.join(unpushed)}. "
                "Push or move them first: the workspace is cut from origin, without them"
            )
        if session.cwd:
            _refuse_agent_elsewhere(ports, Path(session.cwd), root, new)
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
                ports.fail(
                    f"branch {new} already exists {place}, and is neither an fr workspace of "
                    f"this checkout with no commits beyond origin/{default} nor one this "
                    "session is bound to: refusing"
                )
    except TriageError as exc:
        ports.fail(str(exc))
    where = reuse or workspace_path(root, new)
    proof = _proven(ports, target, batch, judgements, facts, checkout, owner_repo, client, at=None)

    # 2. The version and the event (step 5), then the plan.
    reserved, _floor, event, after = _adopt_event(
        ports, target, facts, judgements, batch, checkout, owner_repo, recorded=recorded,
        last=last, runner_name=runner_name, tab=tab, new=new, opened=None,
    )  # fmt: skip
    state: dict[str, Any] = {"event": event, "after": after, "workspace": where}
    _say_session(ports, tab, batch, probe, session, runner_name)
    if reuse is not None:
        ports.say(f"  branch: {default} stays; resume workspace {where} on {new}")
    else:
        ports.say(f"  branch: {default} stays; workspace {where} on {new} from origin/{default}")
    if session.session:
        ports.say(f"  isolation: bind session {session.session} to the workspace")
    _say_tail(ports, tab, probe, runner, runner_name, recorded=recorded, new=new, reserved=reserved,
              hold=hold, message=adopt_message(batch, probe.id, default, new, None, reserved,
                                               hold=hold, workspace=where))  # fmt: skip
    if not yes:
        ports.say("nothing written; re-run with --yes to act")
        return

    # 3. The steps (R9: entering is always run, so a re-run resumes the workspace).
    def _enter() -> None:
        if new == default:  # refused above; held again at the one git write
            raise RuntimeError(f"{new} is the default branch: refusing to touch it")
        state["workspace"] = enter_workspace(root, new)

    def _bind() -> None:
        warning = bind_session(root, new, session.session, session.harness or "unknown")
        if warning:
            ports.say(warning)

    steps: list[tuple[str, Callable[[], object]]] = [(f"enter workspace {where}", _enter)]
    if proof is not None and (proof.landings or proof.dropped):  # R14: before `up` enters it
        steps.insert(0, (f"record {new}'s landings", lambda: record_landings(proof, checkout)))
    if session.session:
        steps.append((f"bind session {session.session}", _bind))
    steps += _adopt_tail_steps(
        ports, target, facts, judgements, batch, state, tab=tab, runner=runner, probe=probe,
        client=client, owner_repo=owner_repo, recorded=recorded,
        message=lambda: adopt_message(batch, probe.id, default, new, None, reserved,
                                      hold=hold, workspace=state["workspace"]),
    )  # fmt: skip
    _run_adopt_steps(
        ports, steps, batch=batch, tab=tab, old=default, checkout_path=checkout_path, hold=hold
    )
    ports.say(f"adopted tab {tab} as batch {batch.id} in workspace {state['workspace']} on {new}")

"""`fr push` — every push of a run's feature branch (spec 2026-11-04-repo-feature-settings
R11-R14, §3.C).

In order: resolve the run from the branch; under `git.push: ask`, require a verified
operator decision journalled after the request; check the unpushed subjects against
the templates (R14); squash under `git.history: squash-unpushed` (R13); request CI on the
PR once the run is at `deliver` (run-state-ci-cost R8); push, as a fast-forward, never
forced. The subjects are checked BEFORE the squash so a bad one
refuses before anything is rewritten; the squash then only composes subjects fr
renders itself.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Annotated

import typer
from rich.console import Console
from rich.markup import escape

from fr.commands.common import resolve_repo_root
from fr.commands.run_lock import serialized

if TYPE_CHECKING:
    from fr.git_policy.ask import ApprovalJournal
    from fr.run.model import RunState, Ticket

err_console = Console(stderr=True)
console = Console()


def _fail(message: str) -> typer.Exit:
    err_console.print(escape(message), soft_wrap=True)
    return typer.Exit(2)


def branch_context(repo_root: Path) -> tuple[str, str, Path]:
    """(branch, head sha, git dir) of the checkout, or a refusal."""
    from fr.git_policy.push import PushRefusedError, _git

    branch = _git(repo_root, "symbolic-ref", "--quiet", "--short", "HEAD").strip()
    head = _git(repo_root, "rev-parse", "HEAD").strip()
    git_dir = Path(_git(repo_root, "rev-parse", "--absolute-git-dir").strip())
    if not branch:
        raise PushRefusedError("HEAD is detached: fr pushes a run's feature branch")
    return branch, head, git_dir


def remote_of(repo_root: Path) -> str:
    from fr.git import GitRefusal, remote_name
    from fr.git_policy.push import PushRefusedError

    remote = remote_name(repo_root)
    if isinstance(remote, GitRefusal):
        raise PushRefusedError(remote.reason)
    if remote is None:
        raise PushRefusedError("this repository has no remote to push to")
    return remote


def approval_journal(repo_root: Path) -> ApprovalJournal | str:
    """Where `ask` records and reads the operator's approval: the run's own journal
    (review p4-r5). The spec journal of the branch's spec-driven run; else, for an
    fr-debugging session (no run, no spec), the one debug journal the branch added
    since it left the default branch. A string says why there is none."""
    from fr.archive import spec_slug_of
    from fr.git_policy.ask import ApprovalJournal
    from fr.requirements import run_spec

    for state in branch_runs(repo_root):
        spec = run_spec(state)
        if spec:
            return ApprovalJournal("spec", spec_slug_of(Path(spec)))
    found = branch_debug_journals(repo_root)
    return found if isinstance(found, str) else _one_debug_journal(found)


def branch_debug_journals(repo_root: Path) -> list[str] | str:
    """The slugs of the debug journals this branch added since it left the default
    branch (every one at the feature root under quiet or stealth), or why fr cannot
    read them."""
    from fr.artifacts.layout import held_here, layout_for
    from fr.artifacts.paths import outside_repo
    from fr.git import GitRefusal, remote_default_ref
    from fr.git_policy.push import run_git

    if outside_repo(repo_root) is not None:
        # Review pr1431-r9: under quiet or stealth the journal lives at this feature's
        # root, never on the product branch, and every journal there is this branch's.
        return list(held_here(layout_for(repo_root, read_only=True), "journal-debug"))
    default = remote_default_ref(repo_root)
    if default is None or isinstance(default, GitRefusal):
        why = default.reason if isinstance(default, GitRefusal) else "no default ref"
        return f"this branch has no spec-driven run, and fr cannot find its base ({why})"
    base = run_git(repo_root, ["merge-base", "HEAD", default])
    debug_dir = layout_for(repo_root).rel("journal-debug")
    added = run_git(
        repo_root,
        ["diff", "--name-only", "--no-renames", "--diff-filter=A", base.stdout.strip(), "HEAD",
         "--", f"{debug_dir}/"],
    )  # fmt: skip
    if base.returncode != 0 or added.returncode != 0:
        return "this branch has no spec-driven run, and fr cannot read its debug journals"
    return sorted(Path(p).stem for p in added.stdout.splitlines() if p.endswith(".md"))


def _one_debug_journal(slugs: list[str]) -> ApprovalJournal | str:
    from fr.git_policy.ask import ApprovalJournal

    if len(slugs) == 1:
        return ApprovalJournal("debug", slugs[0])
    if not slugs:
        return (
            "this branch has no spec-driven run and added no debug journal; record the "
            "investigation with `fr journal add --scope debug` first"
        )
    return (
        f"this branch has no spec-driven run and added {len(slugs)} debug journals "
        f"({', '.join(slugs)}); fr does not guess which one is this session's"
    )


def branch_runs(repo_root: Path) -> list[RunState]:
    """Every readable run whose `branch` is the one checked out at *repo_root*."""
    from fr.commands.run_cmd import _runs_on_this_branch

    return _runs_on_this_branch(repo_root)


def push_still_current(repo_root: Path, git_dir: Path, branch: str, head: str) -> bool:
    """Does the stored push request still cover HEAD? Only journal commits may follow it."""
    from fr.git_policy.ask import JOURNALS_PREFIX, stored
    from fr.git_policy.push import run_git

    request = stored(git_dir, "push", branch)
    if request is None:
        return False
    if request.head == head:
        return True
    if run_git(repo_root, ["merge-base", "--is-ancestor", request.head, head]).returncode != 0:
        return False
    # `--no-renames`: a rename-following diff names only a moved file's destination,
    # so code moved into the journals tree would keep a stale approval (p4-r6).
    diff = run_git(repo_root, ["diff", "--name-only", "--no-renames", request.head, head])
    if diff.returncode != 0:  # a diff fr cannot read keeps nothing approved
        return False
    return all(p.startswith(JOURNALS_PREFIX) for p in diff.stdout.splitlines())


def refuse_closed_pr(repo_root: Path) -> None:
    """The merged-PR push guard, inside `fr push` (#320): a push to a branch whose PR
    (the one `fr pr create` recorded) is MERGED or CLOSED orphans the commit from the
    default branch. The shell hook matches `git push` only, so `fr push` asks itself.
    Fails open, like the hook, when the PR cannot be read, and says so on stderr."""
    from fr.forge_body import NO_STATE, read_failure
    from fr.git_policy.push import PushRefusedError
    from fr.hostclient import FORGE_ERRORS, client_for

    for state in branch_runs(repo_root):
        if state.pr is None:
            continue
        try:
            status = client_for(repo_root).pr_status_by_url(state.pr)
        except FORGE_ERRORS as exc:
            typer.echo(read_failure(state.pr, exc), err=True)
            continue
        if not status:
            typer.echo(read_failure(state.pr, NO_STATE), err=True)
            continue
        pr_state = status.get("state")
        if pr_state in ("MERGED", "CLOSED"):
            raise PushRefusedError(
                f"this branch's PR {state.pr} is {pr_state}: pushing here orphans the commit "
                "from the default branch (#320). Cherry-pick it onto a fresh branch and PR"
            )


def request_ci_before_push(repo_root: Path, branch: str, *, moves_head: bool) -> None:
    """Request CI on the branch's open PR when its run is at `deliver` or later (spec
    2026-11-29-run-state-ci-cost R8). A failed request warns; the push goes on. When the
    push *moves_head*, only the label is added: the push's own run would cancel a re-run of
    the old head (review p3-r3)."""
    from fr.ci_request import request_at_call_site, wants_ci

    if wants_ci(repo_root, branch_runs(repo_root), no_run=False):
        request_at_call_site(repo_root, _say, branch=branch, rerun=not moves_head)


def _say(line: str) -> None:
    err_console.print(escape(f"fr push: {line}"), soft_wrap=True)


def _code_pending(rng: object) -> bool:
    """The feature branch has something to push: unpushed commits, or no remote branch."""
    return bool(getattr(rng, "commits", ())) or getattr(rng, "remote_sha", None) is None


def _delivery_ticket(root: Path, state: RunState) -> Ticket:
    """A running step survives abandonment. Only its live delivery agent can publish."""
    from fr.git_policy.push import PushRefusedError
    from fr.run import steps, tickets, units
    from fr.run.publication import waiting
    from fr.run.ticket_source import checkout

    if reason := waiting(root, state):
        raise PushRefusedError(reason)
    decision = tickets.decide(checkout(root), state, steps.resolve_manifest_for_state(root, state))
    attempt = units.open_attempt(state.steps[state.cursor], decision.key)
    ticket = attempt.ticket if attempt else None
    if (
        not ticket
        or ticket.effect != "agent"
        or decision.terms["ticket"] != ticket.id
        or decision.terms["wake"] != tickets.WAKE_RETURN
    ):
        raise PushRefusedError(
            "under stealth, a product push needs a current delivery ticket; "
            "inspect fr run status before retrying"
        )
    return ticket


@serialized
def push_cmd(
    set_aside: Annotated[
        str | None,
        typer.Option(
            "--set-aside",
            metavar="SHA",
            help="Under quiet: park a commit fr will not publish (refs/fr/quarantine/SHA) and "
            "rebuild the local fr branch without it; nothing is pushed.",
        ),
    ] = None,
) -> None:
    """Push this run's feature branch, under the repo's git policy (`git.*`)."""
    if set_aside is not None:
        _set_aside(set_aside)
        return
    from fr.artifacts.commit import on_default_branch
    from fr.artifacts.paths import QUIET, STEALTH, outside_repo, space_for
    from fr.git_policy.ask import ApprovalJournal, AskRefusedError, consume, require_approval
    from fr.git_policy.boundaries import outgoing
    from fr.git_policy.product import push_product_branch, refuse_stealth_content
    from fr.git_policy.push import (
        PushRefusedError,
        check_subjects,
        push_moves_remote,
        squash,
        unpushed,
        workflow_permission_hint,
    )
    from fr.git_policy.templates import run_issue
    from fr.placement.drift import refuse
    from fr.run.model import workflow_schema
    from fr.run.ticket_inputs import digest
    from fr.settings import SettingsError, load_settings

    repo_root = resolve_repo_root()
    try:
        refuse(repo_root, "fr push")  # R28: detection only; migrate-branch migrates
        settings = load_settings(repo_root).settings
        branch, head, git_dir = branch_context(repo_root)
        if on_default_branch(repo_root) is not None:
            raise PushRefusedError(f"{branch!r} is the default branch: fr pushes a feature branch")
        remote = remote_of(repo_root)
        refuse_closed_pr(repo_root)
        issue = run_issue(repo_root)
        rng = unpushed(repo_root, remote, branch)
        placement = outside_repo(repo_root)
        if placement != STEALTH:
            target = "fr" if placement == QUIET else branch
            pending = outgoing(space_for(repo_root).root, f"refs/remotes/{remote}/{target}")
            if pending:
                raise PushRefusedError(
                    f"pending boundary {pending[-1][1].key}: use fr run advance in its workspace"
                )
        if placement == STEALTH and not push_moves_remote(repo_root, remote, branch):
            # alacarte R9: stealth asks only for a push that changes the target, decided
            # from the remote itself (l-security-r1, l-errors-r5).
            console.print(f"nothing to push to {remote}", soft_wrap=True)
            return
        # Before the ask, so the operator is never asked to approve a push fr then refuses;
        # before the squash, which rewrites; the one pusher scans again (pr1431-r1).
        refuse_stealth_content(repo_root, remote, branch)
        # R14 and R13 are the product branch's: `fr` is never subject-checked or squashed.
        check_subjects(settings, rng.commits, issue)
        solo = (
            [s for s in branch_runs(repo_root) if workflow_schema(s) == 2]
            if placement == STEALTH
            else []
        )
        if solo and (
            len(solo) != 1
            or solo[0].cursor != "deliver"
            or solo[0].steps["deliver"].state != "running"
        ):
            raise PushRefusedError("under stealth, authorize a product push only during delivery")
        ticket = _delivery_ticket(repo_root, solo[0]) if solo else None
        if settings.git.push == "ask" and not solo:
            require_approval(
                repo_root,
                kind="push",
                branch=branch,
                head=head,
                journal=approval_journal(repo_root),
                git_dir=git_dir,
                still_current=push_still_current(repo_root, git_dir, branch, head),
            )
        if settings.git.history == "squash-unpushed":
            new = squash(
                repo_root, settings, branch, rng.commits, issue,
                plain=outside_repo(repo_root) == STEALTH,
            )  # fmt: skip
            if new is not None:
                console.print(
                    f"squashed {len(rng.commits)} unpushed commit(s) into {new[:12]} "
                    "(git.history: squash-unpushed)",
                    soft_wrap=True,
                )
        # R8 (run-state-ci-cost): after the refusals and the approval, before the push, so
        # the push's own run sees the request label and is not deferred.
        code = _code_pending(rng)
        if ticket:
            from fr.git_policy.push import _git, _same_destination

            state = solo[0]
            _same_destination(repo_root, remote)
            branch, head, git_dir = branch_context(repo_root)
            url = _git(repo_root, "remote", "get-url", "--push", remote)
            require_approval(
                repo_root,
                kind="push",
                branch=branch,
                head=head,
                journal=ApprovalJournal("run", state.run),
                git_dir=git_dir,
                still_current=True,
                binding=digest(
                    (state.run, ticket.id, ticket.revision, branch, head, url, rng.remote_sha)
                ),
                targets=(branch,),
            )
        if placement != STEALTH and (placement != QUIET or code):
            request_ci_before_push(repo_root, branch, moves_head=code)
        pushed = push_product_branch(
            repo_root, remote, branch, code=code, rev=head if solo else None
        )
        if settings.git.push == "ask":
            consume(git_dir, "push", branch)
    except (SettingsError, PushRefusedError, AskRefusedError) as e:
        hint = workflow_permission_hint(str(e)) if isinstance(e, PushRefusedError) else None
        raise _fail(f"fr push: {e}" + (f"\n{hint}" if hint else "")) from e
    console.print(f"pushed {' and '.join(pushed) or 'nothing'} to {remote}", soft_wrap=True)


def _set_aside(sha: str) -> None:
    """`fr push --set-aside <sha>` (gh#2057, t8-6): the way out of a push that a commit fr did
    not make refuses for every session on the host. The operator runs it; it pushes nothing."""
    from fr.artifacts.paths import QUIET, outside_repo
    from fr.git_policy.push import PushRefusedError
    from fr.git_policy.vouch import QUARANTINE, set_aside
    from fr.placement.quiet import ensure_worktree
    from fr.settings import SettingsError

    repo_root = resolve_repo_root()
    try:
        if outside_repo(repo_root) != QUIET:
            raise PushRefusedError("--set-aside is for the quiet placement's shared `fr` branch")
        fr_root = ensure_worktree(repo_root)
        tip = set_aside(fr_root, "origin", sha)
    except (PushRefusedError, SettingsError) as e:
        _say(f"refused: {e}")
        raise typer.Exit(2) from e
    console.print(
        escape(
            f"set {sha} aside at {QUARANTINE}{sha}; the local `fr` is now {tip[:12]}. Nothing was "
            "pushed: `fr push` publishes the rest"
        ),
        soft_wrap=True,
    )

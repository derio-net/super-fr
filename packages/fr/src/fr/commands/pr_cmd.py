"""`fr pr create` — every PR creation fr's skills make (spec 2026-11-04-repo-feature-settings
R11, R12, §3.C).

Always a draft: marking a PR ready and merging it are the operator's, and there is
no flag for anything else. Under `git.pr: ask` it waits for a verified operator
approval exactly like `fr push`. The PR's url is recorded on the run cursor
(`RunState.pr`), which is what `deliver` accepts under `pr: ask`.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

import typer
from rich.console import Console
from rich.markup import escape

from fr._hosts import origin_slug
from fr.commands.common import resolve_repo_root
from fr.commands.run_lock import serialized
from fr.hostclient import FORGE_ERRORS, client_for
from fr.settle import poll as _settle_poll

if TYPE_CHECKING:
    from fr.settle.model import Modes, Verdict

_SETTLE_DEFAULT_WAIT = _settle_poll.DEFAULT_WAIT
_SETTLE_CEILING = _settle_poll.WAIT_CEILING

pr_app = typer.Typer(help="Pull requests fr opens (always drafts).", no_args_is_help=True)
err_console = Console(stderr=True)
console = Console()


def _default_branch(repo_root: Path) -> str:
    """The product repo's default branch, read from its remote (review pr1431-r5). Never
    the settings source ref: under quiet that is `origin/fr`, under stealth the tracking
    repo's branch, and neither is a branch a PR merges into."""
    from fr.git import GitRefusal, remote_default_ref, remote_name
    from fr.git_policy.push import PushRefusedError

    ref = remote_default_ref(repo_root)
    remote = remote_name(repo_root)
    if ref is None or isinstance(ref, GitRefusal) or not isinstance(remote, str):
        why = f" ({ref.reason})" if isinstance(ref, GitRefusal) else ""
        raise PushRefusedError(
            f"cannot tell the default branch to open the PR against{why}; pass --base"
        )
    return ref.removeprefix(f"{remote}/")


def _refuse_fr_naming_under_stealth(repo_root: Path, title: str, body: str) -> None:
    """R24 "what reaches the target" (review pr1431-n5): under stealth the PR's title
    and body name nothing of fr. fr's markers are refused under `pr_body: minimal`; this
    adds the title and the prose (fr's commit scopes, its commands, the placement)."""
    from fr.artifacts.paths import STEALTH, outside_repo
    from fr.git_policy.push import PushRefusedError
    from fr.placement.stealth import fr_naming

    if outside_repo(repo_root) != STEALTH:
        return
    for what, text in (("title", title), ("body", body)):
        found = fr_naming(text)
        if found:
            raise PushRefusedError(
                f"under placement stealth the PR reaching the target names nothing of fr "
                f"(R24), and its {what} does: {'; '.join(found[:3])}. Write it as a plain "
                "summary of the code change"
            )


def _refuse_recorded_pr(repo_root: Path, url: str | None) -> None:
    """A run records one PR (review p4-r4): `fr pr create` never replaces it. OPEN
    means it exists already; MERGED or CLOSED means this branch is spent."""
    from fr.git_policy.push import PushRefusedError

    if url is None:
        return
    try:
        status = client_for(repo_root).pr_status_by_url(url)
    except FORGE_ERRORS as e:
        raise PushRefusedError(
            f"this run already records the PR {url}, and fr cannot read its state ({e}); "
            "fr pr create never replaces a recorded PR"
        ) from e
    pr_state = (status or {}).get("state")
    if pr_state == "OPEN":
        raise PushRefusedError(f"this run's PR already exists and is open: {url}")
    if pr_state in ("MERGED", "CLOSED"):
        raise PushRefusedError(
            f"this run's PR {url} is {pr_state}: start a fresh branch (and run) for new work"
        )
    raise PushRefusedError(
        f"this run already records the PR {url} (state {pr_state or 'unknown'}); "
        "fr pr create never replaces a recorded PR"
    )


def _request_ci_after_create(repo_root: Path, runs: list[Any], made: dict[str, Any]) -> None:
    """R8 (spec 2026-11-29-run-state-ci-cost): a PR opened for a run at `deliver` or later,
    or outside any run, is labelled at creation. A failed request warns; the PR is open."""
    from fr.ci_request import request_at_call_site, wants_ci

    number = made.get("number")
    if not isinstance(number, int) or not wants_ci(repo_root, runs, no_run=True):
        return
    request_at_call_site(
        repo_root,
        lambda line: err_console.print(escape(f"fr pr create: {line}"), soft_wrap=True),
        pr=number,
        client=client_for(repo_root),
        witness=bool(runs),  # outside a run no CI witness asks again (review p3-r6)
    )


@pr_app.command("create")
@serialized
def create_cmd(
    ticket: str | None = typer.Option(None, "--ticket"),
    revision: str | None = typer.Option(None, "--revision"),
    title: str = typer.Option(..., "--title", help="The PR title."),
    body_file: Path = typer.Option(..., "--body-file", help="A file holding the PR body."),
    base: str | None = typer.Option(
        None, "--base", help="The branch to merge into (default: the repo's default branch)."
    ),
) -> None:
    """Open this run's PR as a draft and record it on the run cursor."""
    from fr.commands.push_cmd import approval_journal, branch_context, branch_runs
    from fr.git_policy.ask import AskRefusedError, consume, require_approval
    from fr.git_policy.push import PushRefusedError
    from fr.records_commit import commit_records
    from fr.run.model import RunStateConflictError, run_path, save_run_state, workflow_schema
    from fr.run.returns import before_pr, with_pr
    from fr.settings import SettingsError, load_settings

    repo_root = resolve_repo_root()
    try:
        settings = load_settings(repo_root).settings
        branch, head, git_dir = branch_context(repo_root)
        runs = branch_runs(repo_root)
        if len(runs) > 1:
            raise PushRefusedError(
                f"branch {branch!r} has {len(runs)} runs; fr pr create records the PR on the "
                "branch's one run"
            )
        # No run is an fr-debugging session (p4-r5): nothing to record the PR on.
        state = runs[0] if runs else None
        _refuse_recorded_pr(repo_root, state.pr if state is not None else None)
        if state is not None:
            before_pr(repo_root, state, ticket, revision)
        elif ticket or revision:
            raise PushRefusedError("no run owns that ticket")
        try:
            body = body_file.read_text()
        except (OSError, UnicodeDecodeError) as e:
            raise PushRefusedError(f"cannot read --body-file {body_file}: {e}") from e
        if settings.forge.pr_body == "minimal":
            from fr.record.pr_body import fr_markers

            # R10, and R24 "what reaches the target": under a minimal body (which
            # stealth always sets) the PR carries a plain summary, no fr marker.
            markers = fr_markers(body)
            if markers:
                raise PushRefusedError(
                    "under forge.pr_body: minimal (stealth sets it) the PR body is a plain "
                    f"summary, and {body_file} carries fr markers ({'; '.join(markers)}); "
                    "pass a plain summary instead"
                )
        _refuse_fr_naming_under_stealth(repo_root, title, body)
        solo = state if state and workflow_schema(state) == 2 else None
        if settings.git.pr == "ask" and not solo:
            require_approval(
                repo_root,
                kind="pr",
                branch=branch,
                head=head,
                journal=approval_journal(repo_root),
                git_dir=git_dir,
                still_current=True,
            )
        repo = origin_slug(repo_root)
        if repo is None:
            raise PushRefusedError("cannot read the forge repository from the origin remote")
        recorded_target = state.base_branch if state is not None else None
        if state is not None and recorded_target is None and base is not None:
            if base != _default_branch(repo_root):
                raise PushRefusedError(
                    "record a non-default merge target with `fr run target <run> --base <branch>` "
                    "before lens review; --base at PR creation cannot change the reviewed diff"
                )
        if recorded_target is not None and base is not None and base != recorded_target:
            raise PushRefusedError(
                f"--base {base!r} differs from the recorded merge target {recorded_target!r}; "
                "the PR must use the target reviewed by this run"
            )
        target = base or recorded_target or _default_branch(repo_root)
        if solo:
            from fr.git_policy.draft import open_draft
            from fr.git_policy.push import _git
            from fr.run.publication import waiting

            if solo.cursor != "deliver":
                raise PushRefusedError(
                    f"open the draft during delivery after publication (run {solo.run} is at "
                    f"{solo.cursor})"
                )
            if why := waiting(repo_root, solo):
                raise PushRefusedError(f"open the draft during delivery after publication: {why}")
            pushed = _git(
                repo_root, "ls-remote", "--heads", "origin", f"refs/heads/{branch}"
            ).split()
            if not pushed or pushed[0] != head:
                raise PushRefusedError(
                    "publish the current product head with fr push before opening a draft"
                )
            assert ticket and revision  # before_pr verified both against the live attempt
            made, intent = open_draft(
                repo_root,
                git_dir,
                client_for(repo_root),
                repo=repo,
                run=solo.run,
                ticket=ticket,
                revision=revision,
                branch=branch,
                head=head,
                target=target,
                title=title,
                body=body,
                approval=settings.git.pr == "ask",
            )
        else:
            try:
                made = client_for(repo_root).create_pr(
                    repo, head=branch, base=target, title=title, body=body, draft=True
                )
            except FORGE_ERRORS as e:
                raise PushRefusedError(f"the forge refused to open the PR: {e}") from e
            if settings.git.pr == "ask":
                consume(git_dir, "pr", branch)
    except (SettingsError, PushRefusedError, AskRefusedError) as e:
        err_console.print(escape(f"fr pr create: {e}"), soft_wrap=True)
        raise typer.Exit(2) from e
    url = str(made["url"])
    from fr.artifacts.paths import STEALTH, outside_repo

    if outside_repo(repo_root) != STEALTH:
        _request_ci_after_create(repo_root, [state] if state is not None else [], made)
    if state is None:
        console.print(f"opened draft PR {url} (this branch has no run to record it on)")
        return
    if solo:
        from fr.run.writes import ResolveGuard, RunWrites

        writes = RunWrites(verb="pr create", strict=True, guard=ResolveGuard())
        try:
            writes.remember(run_path(repo_root, state.run))
            writes.last = with_pr(repo_root, state, url)
            writes.note(repo_root, save_run_state(repo_root, writes.last))
            writes.commit()
        except BaseException:
            typer.echo(
                f"Draft {url} exists; retry the identical fr pr create to reconcile its recording.",
                err=True,
            )
            raise
        intent.unlink()
        console.print(f"draft PR {url} recorded on run {state.run}")
        return
    try:
        save_run_state(repo_root, with_pr(repo_root, state, url))
    except RunStateConflictError as e:
        # super-fr#1511: the PR is open; only recording it on the cursor refused.
        err_console.print(
            escape(f"fr pr create: opened draft PR {url}, but did not record it: {e}"),
            soft_wrap=True,
        )
        raise typer.Exit(2) from e
    commit_records(
        repo_root, [run_path(repo_root, state.run)], f"chore(fr): run {state.run} — pr create"
    )
    console.print(f"opened draft PR {url} (recorded on run {state.run})", soft_wrap=True)


def _branch_modes(repo_root: Path, runs: list[Any]) -> tuple[Modes, list[str]]:
    """The settle modes of this branch's PR and the warnings to print first: the setting,
    then the run's spec line, else the branch's one debug journal's decision (R6). Why no
    journal was read is said when fr cannot tell (the lookup failed, or more than one); a
    branch with none, the normal case, says nothing (l-errors-r2b)."""
    from fr.commands.push_cmd import branch_debug_journals
    from fr.journal.model import journal_path
    from fr.requirements import run_spec
    from fr.settle.modes import effective_modes, journal_settle_ids

    spec = next((s for s in map(run_spec, runs) if s), None)
    found = branch_debug_journals(repo_root)
    slugs = found if isinstance(found, list) else []
    warnings: list[str] = []
    journal = None
    if spec is not None:
        for slug in slugs:
            for eid in journal_settle_ids(journal_path(repo_root, "debug", slug)):
                warnings.append(
                    f"settle: debug journal {slug}'s decision {eid} is not applied: the run's "
                    "spec decides; put the override in its `## Verification`"
                )
    elif isinstance(found, str):
        warnings.append(f"settle: {found}; the repo setting applies")
    elif len(slugs) > 1:
        # l-errors-r2b: fr cannot tell which journal holds this PR's override.
        warnings.append(
            f"settle: this branch added {len(slugs)} debug journals ({', '.join(slugs)}); fr "
            "does not guess which one holds this PR's settle override, so the repo setting "
            "applies: keep one"
        )
    elif slugs:
        journal = journal_path(repo_root, "debug", slugs[0])
    return effective_modes(repo_root, spec=spec, debug_journal=journal), warnings


@pr_app.command("settle")
def settle_cmd(
    wait: float = typer.Option(
        _SETTLE_DEFAULT_WAIT,
        "--wait",
        help=f"Seconds to poll while a concern is unknown or pending (max {_SETTLE_CEILING}).",
    ),
    as_json: bool = typer.Option(False, "--json", help="Print the verdict as JSON."),
) -> None:
    """Wait until this branch's PR merges cleanly and its CI has finished."""
    import time

    from fr.commands.push_cmd import branch_context, branch_runs
    from fr.git_policy.push import PushRefusedError
    from fr.settings import SettingsError
    from fr.settle import poll
    from fr.settle.evaluate import evaluate, managed_verdict
    from fr.settle.managed import driver_managed
    from fr.settle.model import EXIT_PENDING, EXIT_REFUSED, SettlePending, SettleRefused
    from fr.settle.read import forge_repo, no_forge_verdict, read_verdict

    def _out(verdict: Verdict) -> None:
        if as_json:
            typer.echo(verdict.model_dump_json())
        else:
            for line in verdict.lines:
                console.print(escape(line), soft_wrap=True, highlight=False)
        raise typer.Exit(verdict.exit_code)

    def _refuse(message: str, code: int = EXIT_REFUSED) -> typer.Exit:
        if as_json:  # l-errors-r6: a --json caller reads every outcome from stdout
            typer.echo(json.dumps({"exit_code": code, "error": message}))
        err_console.print(escape(f"fr pr settle: {message}"), soft_wrap=True)
        return typer.Exit(code)

    repo_root = resolve_repo_root()
    try:
        poll.check_wait(wait)
        branch, _head, _git_dir = branch_context(repo_root)
        if driver_managed(branch):
            _out(managed_verdict(branch))
        runs = branch_runs(repo_root)
        modes, warnings = _branch_modes(repo_root, runs)
        for line in warnings:
            err_console.print(escape(line), soft_wrap=True, highlight=False)
        if modes.both_off:
            _out(evaluate({}, [], None, modes, ci_none=False, head_committed_at=0, now=0))
        recorded = runs[0].pr if len(runs) == 1 else None
        local = no_forge_verdict(repo_root, modes)
        if local is not None:
            _out(local)
        client = client_for(repo_root)
        repo = forge_repo(origin_slug(repo_root), client)
        try:
            verdict = read_verdict(
                repo_root, client, repo, branch, recorded, modes,
                wait=wait, clock=time.time, sleep=time.sleep,
            )  # fmt: skip
        except SettlePending as e:
            raise _refuse(str(e), EXIT_PENDING) from e
    except (SettleRefused, SettingsError, PushRefusedError) as e:
        raise _refuse(str(e)) from e
    capped = _pending_cap(repo, branch, verdict)
    if capped is not None:
        raise _refuse(capped)
    _out(verdict)


def _settle_now() -> datetime:
    """The clock the exit-75 cap reads (a seam for tests)."""
    return datetime.now(UTC)


def _pending_cap(repo: str, branch: str, verdict: Verdict) -> str | None:
    """Record or clear this branch's first-pending time and, past the cap, the message
    `fr pr settle` exits 2 with instead of 75 (spec 2026-11-29-batch-ci-evidence-truth
    R11, R12). The cap's own exit 2 keeps the record, so every later call refuses too."""
    from fr.settle.model import EXIT_FAILING, EXIT_OK, EXIT_PENDING, UNSETTLED
    from fr.settle.pending import PENDING_CAP_SECONDS, clear, note

    if verdict.exit_code in (EXIT_OK, EXIT_FAILING):
        clear(repo, branch)
        return None
    if verdict.exit_code != EXIT_PENDING:
        return None
    waited = note(repo, branch, verdict.head, now=_settle_now())
    if waited <= PENDING_CAP_SECONDS:
        return None
    states = (("conflicts", verdict.conflict_state), ("ci", verdict.ci_state))
    concerns = ", ".join(f"{k} {v}" for k, v in states if v in UNSETTLED) or "a concern"
    return (
        f"pending for {int(waited // 60)} minutes on {verdict.head}: {concerns} still "
        "pending — stop and report the PR blocked"
    )


@pr_app.command("request-ci")
def request_ci_cmd(
    pr: int | None = typer.Option(
        None, "--pr", help="The PR to request CI on (default: this branch's open PR)."
    ),
) -> None:
    """Request CI on this branch's PR: add the request label, re-run a cancelled run."""
    from fr.ci_request import CiRequestError, request_ci
    from fr.commands.push_cmd import branch_context
    from fr.ghclient import HostRefusedError, UnsupportedForgeOperation
    from fr.git_policy.push import PushRefusedError
    from fr.settings import SettingsError

    repo_root = resolve_repo_root()
    try:
        client = client_for(repo_root)
        if pr is None:
            branch, _head, _git_dir = branch_context(repo_root)
            repo = origin_slug(repo_root)
            try:
                # Only a PR whose head is in this repo, never a fork's (l-security-r2).
                found = client.open_pr_in_repo(repo, branch) if repo else None
            except UnsupportedForgeOperation as e:
                raise _manual_exit(repo_root, f"the forge cannot: {e}") from e
            except HostRefusedError as e:
                raise _manual_exit(repo_root, f"the forge refused the host: {e}") from e
            if not found:
                raise PushRefusedError(
                    f"no open PR for branch {branch!r} in this repository; name one with "
                    "--pr <number>"
                )
            pr = int(found["number"])
        report = request_ci(repo_root, pr, client)
    except FORGE_ERRORS as e:
        err_console.print(
            escape(f"fr pr request-ci: the forge refused the read: {e}"), soft_wrap=True
        )
        raise typer.Exit(2) from e
    except (CiRequestError, SettingsError, PushRefusedError) as e:
        err_console.print(escape(f"fr pr request-ci: {e}"), soft_wrap=True)
        raise typer.Exit(2) from e
    for line in report.lines():
        console.print(escape(line), soft_wrap=True, highlight=False)


def _manual_exit(repo_root: Path, why: str) -> typer.Exit:
    """l-errors-r6: fr could not look the branch's PR up; print why and the lines a person
    runs instead, and exit 2 (never a traceback)."""
    from fr.ci_request import CiRequestError, manual_lines, request_label_for
    from fr.settings import SettingsError, load_settings

    err_console.print(escape(f"fr pr request-ci: {why}"), soft_wrap=True)
    try:
        label = request_label_for(repo_root, load_settings(repo_root).settings)
    except CiRequestError, SettingsError:
        label = None
    if label is not None:
        for line in manual_lines(label, None, why, []):
            console.print(escape(line), soft_wrap=True, highlight=False)
    return typer.Exit(2)

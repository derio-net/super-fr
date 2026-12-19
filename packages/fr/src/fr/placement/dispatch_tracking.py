"""Publish newly created tracking URLs to quiet's fr branch before a bridge can use them."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import yaml

from fr import plan_ops
from fr._urls import parse_issue_url
from fr.apply import ApplyResult, apply
from fr.artifacts.atomic import write_text_atomic
from fr.artifacts.commit import commit_paths, index_lock_held
from fr.diff import Diff, IssueCreate, diff
from fr.gh import GhError
from fr.ghclient import GhClient
from fr.git_policy import push, vouch
from fr.observe import observe
from fr.parser import Plan, PlanSchemaError, parse_folder
from fr.placement import quiet, stealth
from fr.placement.dispatch import QuietPlans, _compare, require_current
from fr.render import dispatch_marker, render
from fr.settings import SettingsError
from fr.types import PhaseDoc

_SCAN_LIMIT = 10000


def _published(pushed: QuietPlans, plan: Plan, number: int, url: str) -> bool:
    """A closed issue whose URL this phase published and cleared is not an interrupted create."""
    assert plan.snapshot is not None
    home = pushed.layout.home_of(plan.snapshot.directory)
    assert home is not None
    versions = pushed.layout.versions([home.feature], "plan")
    path = f"{plan.snapshot.directory}/{number:02d}.yaml"
    for text in versions[home.feature][path]:
        try:
            phase = PhaseDoc.model_validate(yaml.safe_load(text)).phase
        except yaml.YAMLError as exc:
            raise SettingsError(f"unreadable tracking history of {path}") from exc
        if phase.number == number and phase.tracking_issue == url:
            return True
    return False


def _recover(pushed: QuietPlans, plan: Plan, changes: Diff, gh: GhClient) -> dict[int, str]:
    """An issue may have landed even if its response or the subsequent push was lost.

    Never bind an ambiguous, foreign or closed issue. A partial read is not a miss.
    """
    repo = plan.meta.target_repo
    rows = gh.scan_issue_bodies(repo, limit=_SCAN_LIMIT)
    if len(rows) >= _SCAN_LIMIT:
        raise SettingsError(f"{repo}: incomplete tracking scan; check and backfill tracking URLs")
    recovered: dict[int, str] = {}
    for change in changes.mutations:
        if not isinstance(change, IssueCreate):
            continue
        marker = dispatch_marker(plan, change.phase_number)
        hits = [row for row in rows if marker in row["body"].splitlines()]
        for hit in hits:
            number = hit["number"]
            record = gh.view_issue_record(repo, number)
            url = record["url"]
            state = record["state"].upper()
            if state == "CLOSED" and _published(pushed, plan, change.phase_number, url):
                continue
            body = record["body"]
            # After an interrupted retry the normal projection may already have
            # replaced the assignment prompt with this very issue's canonical URL.
            prefix, _, _ = change.body.partition(marker)
            header = prefix + marker + "\n"
            assigned = prefix.removesuffix("(assigned on create)\n") + url + "\n" + marker + "\n"
            if (
                state != "OPEN"
                or parse_issue_url(url) != (repo, number)
                or record["author"]["login"] != gh.authenticated_login()
                or record["title"] != change.title
                or not body.startswith((header, assigned))
                or body.count("<!-- fr-dispatch ") != 1
                or change.phase_number in recovered
                or url in recovered.values()
                or any(p.phase.tracking_issue == url for p in plan.phases)
            ):
                raise SettingsError(
                    f"{repo}: cannot safely reuse issue #{number}; check tracking manually"
                )
            recovered[change.phase_number] = url
    return recovered


def _with_tracking(plan: Plan, urls: dict[int, str]) -> Plan:
    def updated(doc: PhaseDoc) -> PhaseDoc:
        if url := urls.get(doc.phase.number):
            header = doc.phase.model_copy(update={"tracking_issue": url})
            return doc.model_copy(update={"phase": header})
        return doc

    return replace(plan, phases=tuple(updated(doc) for doc in plan.phases))


def publish(plan: Plan, changes: Diff, gh: GhClient, *, runner: str, force: bool) -> ApplyResult:
    """Preflight the placement writer, apply and commit under its lock, then push once."""
    repo, source = plan.repo_root, plan.snapshot
    assert repo is not None and source is not None
    result: ApplyResult | None = None
    urls: dict[int, str] = {}

    def record() -> str | None:
        nonlocal result
        vouch.fetch(repo, "origin")
        quiet.fast_forward(repo)
        problem = quiet.fr_worktree_problem(writer)
        if problem or index_lock_held(writer):
            raise SettingsError(problem or f"index locked at {writer}")
        pushed = QuietPlans(repo)
        if vouch.fr_head(writer) != pushed.view.tip():
            raise SettingsError(
                "local fr is not at origin/fr; reconcile and push pending work first"
            )
        (current,) = pushed.live(gh, Path(source.directory), repo=source.product)
        if (
            not current.snapshot
            or current.snapshot.files != source.files
            or current.snapshot.spec_text != source.spec_text
        ):
            raise SettingsError("inputs changed on origin/fr; retry apply")
        _compare(writer, source)
        urls.update(_recover(pushed, plan, changes, gh))
        pending = changes
        if urls:
            # Feed the actual issue numbers, labels and state back through the
            # normal projection before creating dependants or publishing links.
            current = _with_tracking(current, urls)
            observed = observe(current, gh)
            rendered = render(current, observed, queue_runner=runner)
            pending = diff(rendered, observed, plan=current, force_create=force)
        require_current(repo)
        result = apply(pending, gh, plan=current)
        urls.update(result.created_issues)
        if not urls:
            return None
        directory = writer / source.directory
        written = [directory / f"{n:02d}.yaml" for n in urls]
        message = f"chore(fr): publish tracking for {plan.meta.plan}"
        try:
            # The product owns the checks above, not the placement worktree.
            # Validate only the folder here; commit_paths stages these paths itself.
            for path, url in zip(written, urls.values()):
                write_text_atomic(path, plan_ops.tracking_text(source.files[path.name], url))
            parse_folder(directory)
            outcome = commit_paths(writer, written, message)
            if not outcome.committed:
                raise SettingsError(outcome.reason)
        except BaseException:
            stealth.restore_files(writer, written)
            raise
        return message

    try:
        writer = quiet.ensure_worktree(repo)
        push.atomic_push(repo, writer, "origin", quiet.QUIET_BRANCH, code=False, record=record)
    except (
        SettingsError,
        push.PushRefusedError,
        PlanSchemaError,
        GhError,
        RuntimeError,
        OSError,
        ValueError,
        TypeError,
        KeyError,
    ) as exc:
        raise SettingsError(
            f"{source.directory}: {exc}; tracking not confirmed ({urls}). Fix the writer and retry "
            "`fr apply --yes --to` with the same plan and runner; existing issues are checked."
        ) from exc
    assert result is not None
    return replace(result, created_issues=urls)

"""Publish newly created tracking URLs to quiet's fr branch before a bridge can use them."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from fr import plan_ops
from fr.apply import ApplyResult, apply
from fr.artifacts.commit import commit_paths, index_lock_held
from fr.diff import Diff, IssueCreate
from fr.gh import GhError
from fr.ghclient import GhClient
from fr.git_policy import push, vouch
from fr.parser import Plan, PlanSchemaError
from fr.placement import quiet, stealth
from fr.placement.dispatch import QuietPlans, _compare
from fr.render import dispatch_marker
from fr.settings import SettingsError

_SCAN_LIMIT = 10000


def _recover(plan: Plan, changes: Diff, gh: GhClient) -> dict[int, str]:
    """An issue may have landed even if its response or the subsequent push was lost.

    Never bind an ambiguous, foreign or closed issue. A partial read is not a miss.
    """
    repo = plan.meta.target_repo
    rows = gh.scan_issue_bodies(repo, limit=_SCAN_LIMIT)
    if len(rows) >= _SCAN_LIMIT:
        raise SettingsError(f"{repo}: incomplete tracking scan; check and backfill tracking URLs")
    recovered = {}
    for change in changes.mutations:
        if not isinstance(change, IssueCreate):
            continue
        marker = dispatch_marker(plan, change.phase_number)
        hits = [row for row in rows if marker in row["body"].splitlines()]
        if not hits:
            continue
        if len(hits) != 1:
            raise SettingsError(
                f"{repo}: multiple issues for {marker}; reconcile tracking manually"
            )
        record = gh.view_issue_record(repo, hits[0]["number"])
        if (
            record["state"].upper() != "OPEN"
            or record["author"]["login"] != gh.authenticated_login()
            or marker not in record["body"].splitlines()
        ):
            raise SettingsError(
                f"{repo}: cannot safely reuse issue #{hits[0]['number']}; check tracking manually"
            )
        recovered[change.phase_number] = record["url"]
    return recovered


def publish(plan: Plan, changes: Diff, gh: GhClient) -> ApplyResult:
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
        (current,) = pushed.live(gh, Path(source.directory))
        if (
            not current.snapshot
            or current.snapshot.files != source.files
            or current.snapshot.spec_text != source.spec_text
        ):
            raise SettingsError("inputs changed on origin/fr; retry apply")
        _compare(writer, source)
        urls.update(_recover(plan, changes, gh))
        pending = tuple(
            m
            for m in changes.mutations
            if not isinstance(m, IssueCreate) or m.phase_number not in urls
        )
        result = apply(replace(changes, mutations=pending), gh, plan=plan)
        urls.update(result.created_issues)
        if not urls:
            return None
        directory = writer / source.directory
        written = [directory / f"{n:02d}.yaml" for n in urls]
        message = f"chore(fr): publish tracking for {plan.meta.plan}"
        try:
            for n, url in urls.items():
                plan_ops.set_tracking_issue(directory, n, url)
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
        plan_ops.PlanEditError,
        PlanSchemaError,
        GhError,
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

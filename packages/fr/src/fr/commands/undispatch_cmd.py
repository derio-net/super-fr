"""`fr undispatch` CLI — the inverse of dispatch (2026-06-05 spec, Phase 6).

For "these Issues were created in error": close each phase's tracking
Issue with a comment + reason `not planned`, then null the
`tracking_issue` field via `plan_ops.clear_tracking_issue`. Makes new
state, never history surgery (the dispatch commit stays). A runner's own
records (cards, workspaces, sessions) are deliberately untouched: reaping
them is the runner's job.

Idempotent: re-running skips already-closed Issues and already-null
fields. Per-phase failures accumulate (apply's doctrine) — the field is
NOT nulled when the gh side failed, so a retry can find the Issue again.

Exit codes: 0 done (or clean no-op); 2 usage / legacy layout /
`tracking: {type: none}` with --yes;
4 gh failures (partial work reported); 5 parse error.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

import typer
from rich.console import Console
from rich.markup import escape

from fr import plan_ops
from fr._urls import parse_issue_url
from fr.commands.common import plan_folder, require_migrated_layout, resolve_repo_root
from fr.parser import PlanSchemaError, parse
from fr.plan_errors import PlanEditError
from fr.services import ServicesError
from fr.settings import forge_allows, require_forge

if TYPE_CHECKING:
    from fr.ghclient import GhClient

console = Console()
err_console = Console(stderr=True)


def _make_gh_client() -> GhClient:
    """Factory hook — tests monkeypatch this (same seam as apply_cmd)."""
    from fr.hostclient import client_for

    return client_for(Path.cwd())


def undispatch_command(
    plan_dir: Path = typer.Argument(..., callback=plan_folder, help="Path to plan folder."),
    yes: bool = typer.Option(
        False,
        "--yes",
        help="Close Issues and null tracking_issue fields. Default is a preview.",
    ),
) -> None:
    """Close a plan's tracking Issues (reason: not planned) and null the
    tracking_issue fields — one command instead of N manual gh calls."""
    require_migrated_layout()
    # gh#803: closing and commenting are tracker writes, gated as `fr apply
    # --yes` is — on the plan's own repo, which governs a cross-repo plan too
    # (gh#804). Strict: a malformed declaration refuses as well.
    try:
        root = resolve_repo_root(plan_dir.resolve())
        from fr.artifacts.paths import outside_repo

        if outside_repo(resolve_repo_root()) is not None:
            root = resolve_repo_root()  # the plan dir is on `fr` / the tracking clone (p4-r5)
        require_forge(root, "issues")
        comment = forge_allows(root, "comments")
    except ServicesError as e:
        if yes:
            err_console.print(str(e), markup=False, soft_wrap=True)
            raise typer.Exit(2) from e
        typer.echo(f"warning: --yes would be refused — {e}")
        return
    gh = _make_gh_client()

    try:
        plan = parse(plan_dir)
    except PlanSchemaError as e:
        err_console.print(f"parse error: {escape(str(e))}")
        raise typer.Exit(5) from e

    tracked = [(p, p.phase.tracking_issue) for p in plan.phases if p.phase.tracking_issue]
    if not tracked:
        typer.echo("nothing to undispatch — no phase has a tracking_issue.")
        return

    failures: list[str] = []
    for phase, url in tracked:
        n = phase.phase.number
        assert url is not None
        try:
            repo, issue_n = parse_issue_url(url)
        except ValueError as e:
            failures.append(f"phase {n}: malformed tracking_issue {url!r}: {e}")
            continue

        # Preview and apply must agree on both the close and the field clear.
        try:
            state = str(gh.view_issue(repo, issue_n).get("state", ""))
        except Exception as e:  # noqa: BLE001 — accumulate, keep going
            # A DELETED issue is terminal, not transient: retrying can
            # never succeed, so treat it as already-gone and fall through
            # to clearing the field (review finding, 2026-06-06).
            # Transient failures (network, auth) accumulate and RETAIN
            # the field so a retry can find the Issue again.
            msg = str(e).lower()
            gone = isinstance(e, KeyError) or "404" in msg or "could not resolve" in msg
            if not gone:
                failures.append(f"phase {n}: view {repo}#{issue_n} failed: {e}")
                continue
            typer.echo(f"  phase {n}: {url} no longer exists")
            state = "CLOSED"
        if state != "CLOSED":
            try:
                from fr.ghclient import require_closable

                if state != "OPEN":
                    raise ValueError("unreadable issue state")
                require_closable(gh, repo, issue_n)
                if not yes:
                    typer.echo(
                        f"  phase {n}: would close {url} (not planned) and null tracking_issue"
                    )
                    continue
                if comment:  # R9: under forge.comments off the close carries no comment
                    gh.comment_issue(
                        repo,
                        issue_n,
                        f"fr undispatch: dispatched in error from {plan.meta.plan}",
                    )
                gh.edit_issue_state(repo, issue_n, state="CLOSED", reason="not planned")
            except Exception as e:  # noqa: BLE001 — keep field for retry
                failures.append(f"phase {n}: close {repo}#{issue_n} failed: {e}")
                continue
            typer.echo(f"  phase {n}: closed {url} (not planned)")
        elif not yes:
            typer.echo(f"  phase {n}: would only null tracking_issue for {url}")
            continue
        else:
            typer.echo(f"  phase {n}: {url} already closed — skipping close")

        # Null the field only after the gh side is settled.
        try:
            cleared = plan_ops.clear_tracking_issue(plan_dir, n)
        except (PlanEditError, OSError, PlanSchemaError) as e:
            failures.append(f"phase {n}: tracking_issue writeback failed: {e}")
            continue
        if cleared:
            typer.echo(f"  phase {n}: tracking_issue cleared")

    if failures:
        typer.echo(f"\n{len(failures)} failure(s):")
        for f in failures:
            typer.echo(f"  {f}")
        raise typer.Exit(4)
    if not yes:
        typer.echo("\n(dry-run; pass --yes to undispatch)")

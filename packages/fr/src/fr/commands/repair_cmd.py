"""`fr repair` CLI — idempotent stale-ref normalization (2026-06-06 spec).

Dry-run by default; `--yes` writes. Exit codes: 0 success / clean
dry-run (warnings don't fail it — a report, not a gate); 2 usage,
legacy layout, dirty tree; 4 write failures; 5 parse error.
"""

from __future__ import annotations

import json as _json

import typer
from rich.console import Console

from fr.archive import GitStatusError, paths_dirty
from fr.artifacts.layout import layout_for
from fr.artifacts.paths import KIND_DIRS
from fr.commands.common import require_migrated_layout, resolve_repo_root
from fr.config.movers import mover
from fr.repair import RepairResult, repair_repo, repairable_plan_config

console = Console()
err_console = Console(stderr=True)


def _emit_text(result: RepairResult, *, applied: bool) -> None:
    verb = "repaired" if applied else "would repair"
    for r in result.rewrites:
        console.print(f"{verb}: {r.file.name} · {r.field}: {r.old} → {r.new}")
    for w in result.warnings:
        err_console.print(f"[yellow]warning:[/yellow] {w}")
    for f in result.failures:
        err_console.print(f"[red]failed:[/red] {f}")
    if not result.rewrites and not result.warnings and not result.failures:
        console.print("nothing to repair — all refs canonical and resolvable.")
    elif not applied and result.rewrites:
        console.print(
            f"\n{len(result.rewrites)} rewrite(s) planned — run `fr repair --yes` to apply."
        )


def _emit_json(result: RepairResult, *, applied: bool) -> None:
    payload = {
        "applied": applied,
        "rewrites": [
            {"file": str(r.file), "field": r.field, "old": r.old, "new": r.new}
            for r in result.rewrites
        ],
        "warnings": list(result.warnings),
        "failures": list(result.failures),
    }
    console.print_json(_json.dumps(payload))


@mover  # a mover of the old plan-config at every version (spec 2026-11-28-s1-followups R3)
def repair_command(
    yes: bool = typer.Option(False, "--yes", help="Apply rewrites. Default is a dry-run preview."),
    format_: str = typer.Option("text", "--format", help="Output format: text | json."),
) -> None:
    """Normalize stale plan/spec refs to the lifecycle-independent form."""
    require_migrated_layout()
    repo_root = resolve_repo_root()
    layout = layout_for(repo_root, read_only=not yes)

    # The guard covers every file repair may write, each asked of its own checkout: under
    # quiet and stealth the plans and specs sit in the `fr` worktree or the tracking
    # clone, while `plan-config.yaml` (repo configuration) stays in this checkout.
    if yes:
        try:
            cfg = repairable_plan_config(repo_root)
            sp = layout.path("superpowers") if layout.archives else None
            dirty = paths_dirty(repo_root, *(p for p in (sp, cfg) if p is not None))
        except GitStatusError as e:
            err_console.print(f"refusing to repair: {e}", soft_wrap=True, markup=False)
            raise typer.Exit(2) from e
        if dirty:
            err_console.print(
                f"refusing to repair: uncommitted changes under {KIND_DIRS['superpowers']}/ "
                f"({sp}) — commit or stash first (dirty tree).",
                soft_wrap=True,
                markup=False,
            )
            raise typer.Exit(2)

    result = repair_repo(repo_root, write=yes)

    if format_ == "json":
        _emit_json(result, applied=yes)
    else:
        _emit_text(result, applied=yes)

    if result.failures:
        raise typer.Exit(4)

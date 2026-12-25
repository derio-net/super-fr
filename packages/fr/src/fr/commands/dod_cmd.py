"""`fr run dod <run-id> [--json]` (spec 2026-11-27-ops-gate-truth R18).

Defined here, never in `commands/run_cmd.py` (its line budget): importing this module
registers the command on `run_app`, and `fr.cli` imports it after `run_app`.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING

import typer
from rich.markup import escape

from fr.commands.common import resolve_repo_root
from fr.commands.run_cmd import _load_or_exit, err_console, run_app

if TYPE_CHECKING:
    from fr.run.model import RunState


def _landing(repo_root: Path, state: RunState) -> str | None:
    """The head a planless run's PR merged at, read from the forge as `fr gate pass` reads
    it: its post-merge tester outcomes must name it. None for a planned run, a run with no
    PR, no origin, or a PR not merged: those steps then read owed, never discharged (spec
    2026-12-batch-workflow-solo R13). Raises `DodError` when the forge cannot be read: an
    unreadable input, never "owed"."""
    from fr import _hosts
    from fr.commands.gate_cmd import resolve_target
    from fr.ghclient import UnsupportedForgeOperation
    from fr.hostclient import FORGE_ERRORS, client_for_repo
    from fr.ops.gate import pr_number
    from fr.run.dod import DodError
    from fr.run.followup import is_planless
    from fr.tester.post import merged_head

    if not is_planless(state):
        return None
    emitted = {k: v for r in state.steps.values() for k, v in (r.emitted or {}).items()}
    pr = pr_number(emitted.get("pr"))
    if pr is None or _hosts.origin_slug(repo_root) is None:
        return None
    repo, host = resolve_target(None, None, repo_root)
    unread: tuple[type[Exception], ...] = (
        *FORGE_ERRORS, UnsupportedForgeOperation, OSError, ValueError,
    )  # fmt: skip
    try:
        return merged_head(client_for_repo(repo_root).pr_view(repo, pr))
    except unread as exc:
        raise DodError(f"PR #{pr} of {repo} on {host} cannot be read: {exc}") from exc


@run_app.command("dod")
def dod_cmd(
    run_id: str = typer.Argument(..., help="Run id."),
    as_json: bool = typer.Option(False, "--json", help="Emit the groups as JSON."),
) -> None:
    """Print a run's Definition of Done, derived from its gates, plan and journals.

    It writes no artifact itself; like every `fr run` verb, the CLI-entry gate may migrate
    stale artifacts first, and it runs host-side (refused in a devcontainer-mode workspace).
    Exit 0 when every item is discharged, 1 when one is owed, 2 when the run or its inputs
    cannot be read (a plan the run recorded but that is neither live nor archived included).
    A planless run's post-merge tester steps count only outcomes bound to the head its PR
    merged at, read from the forge.
    """
    from fr.run.dod import DodError, definition_of_done, dod_lines

    repo_root = resolve_repo_root()
    state = _load_or_exit(repo_root, run_id)
    try:
        landing = _landing(repo_root, state)
        dod = definition_of_done(repo_root, state, landing=landing)
    except DodError as exc:
        err_console.print(
            f"[red]run {escape(run_id)}: the Definition of Done cannot be read: "
            f"{escape(str(exc))}[/red]",
            soft_wrap=True,
        )
        raise typer.Exit(2) from exc
    if as_json:
        typer.echo(json.dumps({"run": state.run, **dod.as_json()}, indent=2))
    else:
        typer.echo(f"run {state.run}")
        typer.echo("\n".join(dod_lines(dod)))
    raise typer.Exit(0 if dod.discharged else 1)

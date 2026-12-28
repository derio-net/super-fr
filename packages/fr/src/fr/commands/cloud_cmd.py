"""fr cloud — a Claude Code cloud session's environment (spec 2026-10-07-cloud-triage R23, §H).

`doctor` lists every prerequisite and exits 1 when one fails; `setup-script` prints the
environment setup script to paste into the cloud environment. Both write nothing, so the
group is in `fr.artifacts.trigger.READ_ONLY_COMMANDS`: it is what an operator runs when
the environment is not yet fit for fr, stale artifacts included.
"""

from __future__ import annotations

from pathlib import Path

import typer

from fr import cloud

cloud_app = typer.Typer(
    name="cloud",
    help="Claude Code cloud sessions: check the environment, print its setup script.",
    no_args_is_help=True,
)


@cloud_app.command("doctor")
def doctor(
    repo: Path | None = typer.Option(
        None,
        "--repo",
        help="Check this checkout's repo (default: the working directory's). A Cloud "
        "worker runs `cd /tmp && fr cloud doctor --repo <checkout>`, which its shell guard "
        "allows before isolation is entered.",
    ),
) -> None:
    """Print every cloud prerequisite and its state; exits 1 when any fails, 2 when --repo
    names no git repository.

    The prerequisites are forge.api, the plugin, the repo's agents artifact, a current
    fr, rsync, and a merge method the driver may use."""
    root = cloud.repo_root_of(repo)
    if repo is not None and root is None:
        typer.echo(f"error: --repo {repo} is not a git repository", err=True)
        raise typer.Exit(2)
    checks = cloud.check(repo_root=root)
    for c in checks:
        mark = "ok  " if c.ok else "FAIL"
        typer.echo(f"{mark} {c.name}: {c.detail}")
        if not c.ok:
            typer.echo(f"     fix: {c.fix}")
    failed = [c for c in checks if not c.ok]
    if not failed:
        typer.echo("every cloud prerequisite holds")
        return
    # The setup script fixes the environment; a merge method is the repo's own config,
    # whose fix the check already printed.
    environment = [c.item for c in failed if c.name != "merge_method"]
    if cloud.detect() and environment:
        typer.echo("")
        typer.echo(cloud.remedy_block(environment))
    raise typer.Exit(1)


@cloud_app.command("setup-script")
def setup_script() -> None:
    """Print the cloud environment setup script (paste it into the environment's
    Setup script; new sessions run it). fr never runs it."""
    root = cloud.repo_root_of()
    typer.echo(cloud.setup_script(root.name if root is not None else None), nl=False)

"""`fr change` — change fragments, the release note of a feature (spec
2026-12-09-quiet-cutover R54). Not read-only for the artifact gate: `add` writes."""

from __future__ import annotations

from typing import Annotated

import typer

from fr.commands.common import resolve_repo_root
from fr.settings import SettingsError

change_app = typer.Typer(
    help="Change fragments: the bump and release note of a feature.", no_args_is_help=True
)


@change_app.command("add")
def add_cmd(
    bump: Annotated[str, typer.Option("--bump", help="patch, minor or major.")],
    summary: Annotated[str, typer.Option("--summary", help="One line, as the release note.")],
    branch: Annotated[
        str | None,
        typer.Option(
            "--branch",
            help="Write the fragment of another head branch (a fork's PR); default: this one.",
        ),
    ] = None,
) -> None:
    """Add or replace this feature's change fragment where the placement keeps it."""
    from fr.change import model, write

    try:
        fragment = model.check_fields(bump, summary, "fr change add")
        done = write.add(resolve_repo_root(), fragment, branch)
    except (model.ChangeError, SettingsError) as e:
        typer.echo(str(e), err=True)
        raise typer.Exit(2) from e
    verb = "replaced" if done.replaced and done.changed else "wrote"
    if not done.changed:
        verb = "unchanged"
    tail = (
        " (committed and pushed on `fr`)"
        if done.pushed
        else " (committed)"
        if done.committed
        else ""
    )
    typer.echo(f"{verb} {done.where}{tail}")

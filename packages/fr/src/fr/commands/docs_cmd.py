"""`fr docs` — a docs-currency gate (spec 2026-11-11-docs-currency, R1-R8).

Read-only: `docs` is in `fr.artifacts.trigger.READ_ONLY_COMMANDS`. Exit 0 clean,
1 findings, 2 usage or environment error (bad config, no git, no base).
"""

from __future__ import annotations

from typing import Annotated

import typer

from fr.commands.common import resolve_repo_root
from fr.docs import render
from fr.docs.gate import evaluate
from fr.docs.load import (
    DocsEnvError,
    checkout_stamps,
    load_config,
    load_pages,
    on_default_branch,
    resolve_base,
    tracked_files,
)
from fr.docs.model import PageError
from fr.docs.stamps import StampError, review

docs_app = typer.Typer(
    help="Docs currency: pages must keep up with the code they cover (read-only).",
    no_args_is_help=True,
)


def _die(message: str) -> typer.Exit:
    typer.echo(f"fr docs: {message}", err=True)
    return typer.Exit(2)


@docs_app.command("check")
def check_cmd(
    base: Annotated[
        str | None,
        typer.Option("--base", help="Ref to diff from (default: the remote's default branch)."),
    ] = None,
) -> None:
    """Fail when a covered path changed and its page was neither edited nor stamped (exit 1).

    A stamp is a new `.docs-reviews/<name>.yaml` that says the page is still true. With
    `--base` the run judges one pull request: deleting old stamp files while adding one fails
    too. Under quiet and stealth it also fails a page that gives the `repo` layout without
    saying which placement it means (the `placement` finding)."""
    root = resolve_repo_root()
    try:
        loaded = load_config(root)
        if loaded is None:
            if base is not None:
                resolve_base(root, base)  # a base that is not there is no clean answer
            tracked_files(root)  # nor is a directory git cannot answer for
            typer.echo("fr docs: no .fr/docs.yaml, nothing to check")
            return
        default = resolve_base(root, base)
        structure_only = base is None and on_default_branch(root, default)
        outcome = evaluate(
            root,
            loaded.config,
            None if structure_only else default,
            loaded.placement,
            one_change=base is not None,
        )
    except DocsEnvError as e:
        raise _die(str(e)) from e
    if outcome.findings:
        typer.echo(render.findings_text(outcome.findings))
        raise typer.Exit(1)
    changed = outcome.changed
    scope = "structure only" if changed is None else f"{len(changed)} changed path(s)"
    typer.echo(f"fr docs: {len(outcome.pages)} page(s) current ({scope})")


@docs_app.command("status")
def status_cmd(
    as_json: Annotated[bool, typer.Option("--json", help="Machine-readable output.")] = False,
) -> None:
    """List every page with its covered globs and its latest review stamp."""
    root = resolve_repo_root()
    try:
        loaded = load_config(root)
        if loaded is None:
            typer.echo('{"pages": [], "errors": []}' if as_json else "fr docs: no .fr/docs.yaml")
            return
        tracked = tracked_files(root)
        pages, page_errors = load_pages(root, loaded.config, tracked)
        stamps = review(checkout_stamps(root, tracked))
    except DocsEnvError as e:
        raise _die(str(e)) from e
    errors: list[PageError | StampError] = [*page_errors, *stamps.errors]
    show = render.status_json if as_json else render.status_text
    typer.echo(show(pages, errors, stamps.stamps))

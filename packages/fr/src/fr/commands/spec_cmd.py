"""`fr spec status` and `fr spec show` CLI."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

import typer
from rich.console import Console

from fr.artifacts.layout import layout_for
from fr.commands.common import require_migrated_layout
from fr.spec import compute_status, parse_spec, render_status_md

if TYPE_CHECKING:
    from fr.ghclient import GhClient

console = Console()
err_console = Console(stderr=True)

spec_app = typer.Typer(
    help="Spec status: which specs are planned, in progress or shipped.", no_args_is_help=True
)


def _make_gh_client() -> GhClient:
    """Factory hook — tests monkeypatch this (same seam as archive_cmd)."""
    from fr.hostclient import client_for

    return client_for(Path.cwd())


@spec_app.command("status")
def status_cmd(
    spec_path: Path | None = typer.Argument(None, help="Path to spec markdown file."),
    all_specs: bool = typer.Option(False, "--all", help="Walk all specs in current repo."),
    no_gh: bool = typer.Option(
        False,
        "--no-gh",
        help="Resolve locally only; cross-repo rows stay Unreachable (no network).",
    ),
) -> None:
    """Compute and print spec status (markdown).

    Same code path as the GHA workflow uses — output is markdown
    suitable for posting as a PR comment. Cross-repo plan rows are resolved
    via the gh contents API by default; pass --no-gh for pure-local output.
    """
    require_migrated_layout()
    if all_specs and spec_path is not None:
        err_console.print("--all and spec_path are mutually exclusive")
        raise typer.Exit(2)
    if not all_specs and spec_path is None:
        err_console.print("Either provide a spec_path or use --all")
        raise typer.Exit(2)

    repo_root = Path.cwd()

    layout = layout_for(repo_root, read_only=True)
    if all_specs:
        if layout.archives and not layout.path("spec").is_dir():
            err_console.print(f"specs dir not found: {layout.path('spec')}")
            raise typer.Exit(2)
        of = [None] if layout.archives else [f.id for f in layout.features()]
        targets = [sp for fid in of for sp in layout.held("spec", feature=fid).values()]
    else:
        assert spec_path is not None
        targets = [spec_path]

    gh = None if no_gh else _make_gh_client()

    blocks: list[str] = []
    for sp in targets:
        meta = parse_spec(sp)
        st = compute_status(meta, repo_root, gh=gh)
        # outside `repo` each is a `spec.md`: its id says which
        found = None if layout.archives else layout.id_of(sp.absolute())
        blocks.append(render_status_md(st, found[1] if found is not None else None))
    typer.echo("\n\n---\n\n".join(blocks))


@spec_app.command("show")
def show_cmd(
    slug: str = typer.Argument(
        ...,
        help="The spec's slug: under repo, its file name without `-design.md`; under quiet and "
        "stealth, its feature's id (`2026-12-name` or `2026-12/name`), or its slug from before "
        "the move.",
    ),
    path_only: bool = typer.Option(False, "--path", help="Print the absolute path alone."),
) -> None:
    """Print where a spec is: its absolute path and its forge link.

    Finds a live or an archived spec by slug under any placement; under quiet and stealth the
    slug is the feature's id, or the spec's slug from before the move. Under quiet and stealth it
    reads this workspace's checkout of the artifact branch, then the fetched branch, and
    makes no worktree. An unknown slug, or one two features hold, exits 2.
    """
    from fr.settings import SettingsError
    from fr.spec_locate import SpecLookupError, locate_spec

    try:
        found = locate_spec(Path.cwd(), slug)
    except (SpecLookupError, SettingsError) as exc:
        err_console.print(str(exc), markup=False, soft_wrap=True)
        raise typer.Exit(2) from exc
    typer.echo(str(found.path))
    if found.unread is not None:  # said, never silent (l-errors-r13)
        err_console.print(
            f"warning: found in this checkout only; the artifact branch was not read "
            f"({found.unread}), so no link is given and no other feature holding {slug} "
            "was ruled out",
            markup=False,
            soft_wrap=True,
        )
    if not path_only:
        none = (
            "none (the artifact branch was not read)"
            if found.unread is not None
            else "none (not on a forge branch fr can name)"
        )
        typer.echo(f"url: {found.url or none}")

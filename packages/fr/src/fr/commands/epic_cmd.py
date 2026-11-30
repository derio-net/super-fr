"""`fr epic` — epics as a first-class artifact (spec 2026-11-29-epics-architect R1, R26).

Verbs in this module: `create`, `check`, `status` and `close`. `render` and `publish` are not
registered here: they arrive with the forge plan (the issue index, sub-issues), which adds
them to this group.

The group writes a registered artifact kind, so it is NOT in
`fr.artifacts.trigger.READ_ONLY_COMMANDS`: the migration gate runs before it. It serves the
`repo` placement only; every verb calls `_repo_placement_only` first. The engine is `fr.epic`,
which imports no `typer` and no `fr.commands`; the forge enters through its `IssueStates`
port, adapted here from the forge client.
"""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, NoReturn

import typer

from fr._hosts import origin_slug
from fr.artifacts.paths import space_for
from fr.commands.common import resolve_repo_root
from fr.epic.check import check_epic
from fr.epic.close import apply_close, close_plan
from fr.epic.create import create_epic
from fr.epic.model import EpicError
from fr.epic.ready import IssueStates, OfflineIssues, State
from fr.epic.status import NO_STATE, status
from fr.git import head_on_default_branch

if TYPE_CHECKING:
    from fr.ghclient import GhClient

epic_app = typer.Typer(
    help="Epics: a charted design with decisions and sub-features (create, check, status, close).",
    no_args_is_help=True,
)

OFFLINE = Annotated[
    bool, typer.Option("--offline", help="Do not read the forge; an issue is then unreadable.")
]


def _make_gh_client() -> GhClient:
    """Factory hook — tests monkeypatch this (same seam as archive_cmd)."""
    from fr.hostclient import client_for

    return client_for(Path.cwd())


def _die(message: str) -> NoReturn:
    typer.echo(f"fr epic: {message}", err=True)
    raise typer.Exit(2)


def _repo_placement_only(root: Path) -> None:
    """R1: an epic is edited by many branches over its life, so it has no feature root to
    live in under quiet or stealth. Every verb refuses there, naming the placement."""
    placement = space_for(root, create=False).placement
    if placement != "repo":
        _die(
            f"this feature serves the repo placement only, and this workspace is {placement}: "
            "epics are not available here yet"
        )


class _ForgeIssues:
    """`IssueStates` over the forge client's `view_issue`. An issue it cannot read, for any
    reason, is `None`: the caller says so and refuses, never guesses."""

    def __init__(self, root: Path) -> None:
        self._own = origin_slug(root)
        self._client: GhClient | None = None
        self._failed = False

    def _gh(self) -> GhClient | None:
        if self._client is None and not self._failed:
            try:
                self._client = _make_gh_client()
            except Exception:
                self._failed = True
        return self._client

    def state(self, ref: str) -> State | None:
        repo, _, number = ref.rpartition("#")
        repo = repo or (self._own or "")
        client = self._gh()
        if not repo or not number.isdigit() or client is None:
            return None
        try:
            raw = str(client.view_issue(repo, int(number)).get("state", "")).lower()
        except Exception:
            return None
        return "closed" if raw == "closed" else "open" if raw == "open" else None


def _issues(root: Path, offline: bool) -> IssueStates:
    return OfflineIssues() if offline else _ForgeIssues(root)


@epic_app.command("create")
def create_cmd(
    slug: Annotated[str, typer.Argument(help="The epic's slug: words joined by `-`, no date.")],
    title: Annotated[str | None, typer.Option("--title", help="The epic's title.")] = None,
) -> None:
    """Write an empty epic file and its journal."""
    root = resolve_repo_root()
    _repo_placement_only(root)
    try:
        epic, journal = create_epic(root, slug, title)
    except EpicError as e:
        _die(str(e))
    typer.echo(f"fr epic: wrote {epic.relative_to(root)} and {journal.relative_to(root)}")


@epic_app.command("check")
def check_cmd(
    slug: Annotated[
        str | None, typer.Argument(help="An epic's slug; none checks every live epic.")
    ] = None,
    ready: Annotated[
        str | None,
        typer.Option("--ready", help="Also refuse unless this sub-feature (S<n>) is ready."),
    ] = None,
    offline: OFFLINE = False,
) -> None:
    """Fail (exit 1) when an epic has a problem."""
    root = resolve_repo_root()
    _repo_placement_only(root)
    if ready is not None and slug is None:
        _die("--ready names a sub-feature of one epic: give the epic's slug")
    try:
        slugs = [slug] if slug is not None else _live_slugs(root)
        found: list[str] = []
        for name in slugs:
            for problem in check_epic(
                root,
                name,
                ready_for=ready,
                issues=_issues(root, offline) if ready is not None else None,
            ):
                found.append(f"{name}: {problem.code}: {problem.message}")
    except EpicError as e:
        _die(str(e))
    if found:
        typer.echo("\n".join(found))
        raise typer.Exit(1)
    typer.echo(f"fr epic check: {', '.join(slugs) if slugs else 'no live epics'} ok")


def _live_slugs(root: Path) -> list[str]:
    from fr.acceptance.logical import epic_dirs, feature_roots_of

    live = epic_dirs()[0]
    return sorted(
        {
            p.stem
            for feature_root in feature_roots_of(root)
            for p in (feature_root / live).glob("*.md")
        }
    )


@epic_app.command("status")
def status_cmd(
    slug: Annotated[str, typer.Argument(help="An epic's slug.")], offline: OFFLINE = False
) -> None:
    """Print each sub-feature's issue, spec, plan and run."""
    root = resolve_repo_root()
    _repo_placement_only(root)
    try:
        rows = status(root, slug, _issues(root, offline))
    except EpicError as e:
        _die(str(e))
    table = [("ID", "Slug", "Issue", "Spec", "Plan", "Run")] + [
        (
            r.id,
            r.slug,
            r.issue,
            (f"{r.spec} (archived)" if r.archived else r.spec) or NO_STATE,
            r.plan or NO_STATE,
            r.run or NO_STATE,
        )
        for r in rows
    ]
    widths = [max(len(row[i]) for row in table) for i in range(6)]
    for row in table:
        typer.echo("  ".join(cell.ljust(w) for cell, w in zip(row, widths, strict=True)).rstrip())


def _git(root: Path, *args: str) -> None:
    try:
        subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True, text=True)
    except subprocess.CalledProcessError as e:
        _die(f"git {args[0]} failed: {(e.stderr or '').strip()}")


@epic_app.command("close")
def close_cmd(
    slug: Annotated[str, typer.Argument(help="An epic's slug.")],
    yes: Annotated[bool, typer.Option("--yes", help="Move the files and commit.")] = False,
    offline: OFFLINE = False,
) -> None:
    """Move a delivered epic and its journal to the archive."""
    root = resolve_repo_root()
    _repo_placement_only(root)
    try:
        plan = close_plan(root, slug, _issues(root, offline))
    except EpicError as e:
        _die(str(e))
    if plan.refusals:
        _die(f"cannot close {slug}:\n  " + "\n  ".join(plan.refusals))
    for move in plan.moves:
        typer.echo(f"would move {move.src.relative_to(root)} -> {move.dst.relative_to(root)}")
    if not yes:
        typer.echo("fr epic close: a preview; run again with --yes to move and commit")
        return
    if head_on_default_branch(root):
        _die("this is the default branch: close the epic on a branch, then open a pull request")

    def mover(src: Path, dst: Path) -> None:
        dst.parent.mkdir(parents=True, exist_ok=True)
        _git(root, "mv", str(src.relative_to(root)), str(dst.relative_to(root)))

    try:
        apply_close(plan, mover)
    except EpicError as e:
        _die(str(e))
    touched = [str(p.relative_to(root)) for m in plan.moves for p in (m.src, m.dst)]
    _git(root, "commit", "-q", "-m", f"chore(epic): close {slug}", "--", *touched)
    typer.echo(f"fr epic close: archived {slug} in one commit")

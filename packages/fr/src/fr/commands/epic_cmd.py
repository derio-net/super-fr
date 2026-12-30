"""`fr epic` — epics as a first-class artifact (spec 2026-11-29-epics-architect R1, R26).

`render`, `publish` and online `check` share the epic index and forge adapter.

The group writes a registered artifact kind, so it is NOT in
`fr.artifacts.trigger.READ_ONLY_COMMANDS`: the migration gate runs before it. Under the
quiet and stealth placements every epic lives in the shared epic root on the placement
branch, written through `fr.epic.root` (spec 2026-12-09-epics-off-repo); under `repo` it is a
file on the branch. The engine is `fr.epic`, which imports no `typer` and no
`fr.commands`; the forge enters through its `IssueStates` port, adapted here from the
forge client.
"""

from __future__ import annotations

import subprocess
from contextlib import nullcontext
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, NoReturn

import typer

from fr._hosts import origin_slug
from fr.artifacts.layout import layout_for
from fr.artifacts.paths import STEALTH, outside_repo
from fr.commands.common import resolve_repo_root
from fr.epic import publish
from fr.epic.check import check_epic, check_spec_links, checkout_charts, load_epic
from fr.epic.close import apply_close, close_plan
from fr.epic.create import create_epic
from fr.epic.intake import (
    ForgeIssues,
    child_of,
    judged_offline,
    landed,
    landed_view,
    run_intake,
    work_on,
)
from fr.epic.model import EpicError
from fr.epic.ready import IssueStates, OfflineIssues
from fr.epic.status import NO_STATE, SubStatus, status
from fr.git import default_branch_answer
from fr.settings import SettingsError

if TYPE_CHECKING:
    from fr.ghclient import GhClient

epic_app = typer.Typer(
    help="Epics: a charted design with decisions and sub-features (create, check, child, "
    "links, status, render, publish, close, edit, save).",
    no_args_is_help=True,
)

OFFLINE = Annotated[
    bool, typer.Option("--offline", help="Do not read the forge; an issue is then unreadable.")
]


def _make_gh_client() -> GhClient:
    """Factory hook — tests monkeypatch this (same seam as archive_cmd)."""
    from fr.hostclient import client_for

    return client_for(resolve_repo_root())


def _die(message: str) -> NoReturn:
    typer.echo(f"fr epic: {message}", err=True)
    raise typer.Exit(2)


def _issues(root: Path, offline: bool) -> IssueStates:
    return OfflineIssues() if offline else ForgeIssues(origin_slug(root), _make_gh_client)


@epic_app.command("create")
def create_cmd(
    slug: Annotated[str, typer.Argument(help="The epic's slug: words joined by `-`, no date.")],
    title: Annotated[str | None, typer.Option("--title", help="The epic's title.")] = None,
) -> None:
    """Write an empty epic file and its journal."""
    root = resolve_repo_root()
    try:
        epic, journal = create_epic(root, slug, title)
    except (EpicError, SettingsError) as e:
        _die(str(e))
    shown = [p.relative_to(root) if p.is_relative_to(root) else p for p in (epic, journal)]
    typer.echo(f"fr epic: wrote {shown[0]} and {shown[1]}")


@epic_app.command("render")
def render_cmd(slug: Annotated[str, typer.Argument(help="An epic's slug.")]) -> None:
    """Print the epic's issue index without writing it."""
    try:
        typer.echo(publish.render(resolve_repo_root(), slug, _make_gh_client))
    except publish.ERRORS as e:
        _die(str(e))


@epic_app.command("publish")
def publish_cmd(
    slug: Annotated[str, typer.Argument(help="An epic's slug.")],
    yes: Annotated[
        bool,
        typer.Option("--yes", help="Create issues, commit their IDs, link and update the index."),
    ] = False,
    parent_only: Annotated[
        bool,
        typer.Option(
            "--parent-only",
            help="Publish only the tracking parent; refuse a chart that has a sub-feature.",
        ),
    ] = False,
) -> None:
    """Preview issue creation, links and index updates; publish only with --yes."""
    try:
        publish.publish(
            resolve_repo_root(),
            slug,
            _make_gh_client,
            yes=yes,
            report=typer.echo,
            parent_only=parent_only,
        )
    except publish.ERRORS as e:
        _die(str(e))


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
    if ready is not None and slug is None:
        _die("--ready names a sub-feature of one epic: give the epic's slug")
    try:
        slugs = [slug] if slug is not None else _live_slugs(root)
        found: list[str] = []
        reads = publish.ChartReads(root)
        charts = reads.at(None)
        for name in slugs:
            problems = check_epic(
                root,
                name,
                ready_for=ready,
                issues=_issues(root, offline) if ready is not None else None,
                charts=charts,
            )
            if not offline and not any(p.code == "structure" for p in problems):
                try:
                    if load_epic(root, name).epic.issue:
                        live, notes = publish.online_check(root, name, _make_gh_client, reads)
                        problems.extend(live)
                        for note in notes:
                            typer.echo(f"{name}: {note}")
                except publish.ERRORS as e:
                    found.append(f"{name}: publication: {e}")
            found.extend(f"{name}: {p.code}: {p.message}" for p in problems)
        found += [f"specs: {p.code}: {p.message}" for p in check_spec_links(root)]
    except (EpicError, SettingsError) as e:
        _die(str(e))
    if found:
        typer.echo("\n".join(found))
        raise typer.Exit(1)
    typer.echo(f"fr epic check: {', '.join(slugs) if slugs else 'no live epics'} ok")


def _live_slugs(root: Path) -> list[str]:
    from fr.epic.check import live_slugs

    return live_slugs(root)


@epic_app.command("child")
def child_cmd(
    issue: Annotated[str, typer.Argument(help="An issue: 12, '#12' or owner/repo#12.")],
    no_fetch: Annotated[
        bool, typer.Option("--no-fetch", help="Read the charts as last fetched.")
    ] = False,
) -> None:
    """Print the epic child an issue is, from the charts that landed."""
    from fr import _hosts

    root = resolve_repo_root()
    try:
        view = landed_view(root, fetch=not no_fetch)
        charts = landed(root, view)
        child = child_of(root, issue, _hosts.origin_slug(root), charts)
        work = work_on(root, child, view) if child is not None else None
    except (EpicError, SettingsError) as e:
        _die(str(e))
    if child is None or work is None:
        typer.echo(f"fr epic child: {issue} is not an epic child")
        return
    typer.echo(f"epic: {child.key}")
    for spec in work.live:
        on = f" on branch {work.elsewhere[spec]}" if spec in work.elsewhere else ""
        typer.echo(f"already started: resume {spec}{on}")
    offline = " --offline" if judged_offline(root, child) else ""
    typer.echo(f"before starting: fr epic check {child.slug} --ready {child.sub.id}{offline}")
    named = any(
        k.origin == "relationship" and k.target.epic == child.slug != k.source.epic
        for k in charts.charts([]).links
    )
    if child.epic.relationships or named:
        typer.echo(f"relationships: fr epic links {child.slug}")


@epic_app.command("links")
def links_cmd(
    slug: Annotated[
        str | None, typer.Argument(help="An epic's slug; none lists every live epic.")
    ] = None,
    as_json: Annotated[
        bool, typer.Option("--json", help="Print the data contract (schema 1) instead.")
    ] = False,
    offline: OFFLINE = False,
) -> None:
    """Show an epic's relationships with other epics, in both directions. Writes nothing."""
    from fr.epic import links

    root = resolve_repo_root()
    try:
        charts = checkout_charts(root)
        if slug is not None and slug not in charts.charts:
            why = charts.unread.get(slug)
            _die(f"cannot read epic {slug}: {why}" if why else f"no epic {slug!r}")
        if slug is not None and slug in charts.closed:
            _die(f"epic {slug} is closed: ask a live epic that names it")
        issues = links.ReadOnce(_issues(root, offline))
        live = sorted(set(charts.charts) - charts.closed)
        asked = [slug] if slug is not None else [None] if as_json else live
        shown = [links.view(charts, name, issues) for name in asked]
    except (EpicError, SettingsError) as e:
        _die(str(e))
    for name, why in sorted(charts.unread.items()):
        typer.echo(
            f"fr epic links: cannot read epic {name} ({why}): a relationship from it may be "
            "missing",
            err=True,
        )
    if as_json:
        import json

        typer.echo(json.dumps(links.document(charts, shown[0]), indent=2))
        return
    if not shown:
        typer.echo("fr epic links: no live epics")
        return
    typer.echo("\n\n".join("\n".join(links.lines(charts, one)) for one in shown))


def admit_run_issue(root: Path, number: int) -> None:
    """Refuse (exit 2) a run on an issue the forge or its index says is a parent."""
    from fr.epic.guards import run_issue_refusal

    if why := run_issue_refusal(root, number):
        _die_plain(why)


def admit_run_child(
    root: Path,
    number: int,
    branch: str,
    *,
    fetch: bool,
    base: Path | None = None,
    to: object = None,
) -> None:
    """Refuse (exit 2) a run of *branch* on an epic child that is not ready or is under way on
    another branch; name the epic of one that may start. *base*: *root* is the workspace just
    made for the run from there, judged only when its epics are not where *base*'s are. *to*: the
    stealth ref asked for; the epics are then in a tracking clone, which only the workspace has."""
    if to is not None and outside_repo(root) != STEALTH:
        return
    if base is not None and outside_repo(root) == outside_repo(base):
        return
    why, notice = run_intake(root, number, branch, fetch=fetch)
    if why:
        kept = f"; the workspace {root} is kept, and no run was started in it" if base else ""
        _die_plain(why + kept)
    if notice:
        typer.echo(f"fr: {notice}", err=True)


def _die_plain(message: str) -> NoReturn:
    typer.echo(message, err=True)
    raise typer.Exit(2)


@epic_app.command("status")
def status_cmd(
    slug: Annotated[str, typer.Argument(help="An epic's slug.")], offline: OFFLINE = False
) -> None:
    """Print each sub-feature's issue, spec, plan and run."""
    root = resolve_repo_root()
    try:
        found = status(root, slug, _issues(root, offline))
        shut = _closed(root).get(slug)
    except (EpicError, SettingsError) as e:
        _die(str(e))
    if shut is not None:
        typer.echo(f"fr epic status: {slug} is closed ({shut})")
    if found.rows:
        _status_table(
            found.rows, "(closed out)" if outside_repo(root) is not None else "(archived)"
        )
    else:
        typer.echo("no sub-features yet: awaiting design")
    for run in found.unreadable:
        typer.echo(
            f"fr epic status: cannot read run {run}; a sub-feature shown without a run may have "
            "this one",
            err=True,
        )
    for spec in found.unreadable_specs:
        typer.echo(
            f"fr epic status: cannot read spec {spec}; a sub-feature shown without a spec may "
            "have this one",
            err=True,
        )


def _status_table(rows: list[SubStatus], done: str) -> None:
    table = [("ID", "Slug", "Issue", "Spec", "Plan", "Run")] + [
        (
            r.id,
            r.slug,
            r.issue,
            (f"{r.spec} {done}" if r.archived else r.spec) or NO_STATE,
            r.plan or NO_STATE,
            r.run or NO_STATE,
        )
        for r in rows
    ]
    widths = [max(len(row[i]) for row in table) for i in range(6)]
    for row in table:
        typer.echo("  ".join(cell.ljust(w) for cell, w in zip(row, widths, strict=True)).rstrip())


@epic_app.command("edit")
def edit_cmd(slug: Annotated[str, typer.Argument(help="An epic's slug.")]) -> None:
    """Copy an epic outside every checkout to edit it (quiet and stealth)."""
    from fr.epic.root import edit

    root = resolve_repo_root()
    try:
        copy = edit(root, slug)
    except (EpicError, SettingsError) as e:
        _die(str(e))
    typer.echo(f"fr epic edit: edit, then run `fr epic save {slug}`: {copy}")


@epic_app.command("save")
def save_cmd(slug: Annotated[str, typer.Argument(help="An epic's slug.")]) -> None:
    """Check an edited copy and land it in one pushed commit (quiet and stealth)."""
    from fr.epic.root import save

    root = resolve_repo_root()
    try:
        sha = save(root, slug)
    except (EpicError, SettingsError) as e:
        _die(str(e))
    landed = f"in {sha[:12]}" if sha else "(it changed nothing)"
    typer.echo(f"fr epic save: saved {slug} {landed}")


def _closed(root: Path) -> dict[str, str]:
    from fr.epic.root import closed

    return closed(root)


def _git(root: Path, *args: str) -> str | None:
    """Run git in *root*; `None` when it succeeded, else what it said."""
    done = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True)
    if done.returncode == 0:
        return None
    return (done.stderr or done.stdout or "").strip() or f"exit {done.returncode}"


def _unclean(root: Path, rel: str) -> str | None:
    """Why the file at *rel* cannot be closed as it stands, `None` when it is committed and
    unchanged. `close` judges and commits the file on disk, so a change git has not
    committed would be judged unreviewed and folded into the close commit."""
    if _git(root, "ls-files", "--error-unmatch", "--", rel) is not None:
        return f"{rel} is not committed: commit it first"
    if _git(root, "diff", "--quiet", "HEAD", "--", rel) is not None:
        return f"{rel} has uncommitted changes: commit or stash them first"
    return None


@epic_app.command("close")
def close_cmd(
    slug: Annotated[str, typer.Argument(help="An epic's slug.")],
    yes: Annotated[
        bool,
        typer.Option(
            "--yes", help="Close it: under repo move the files and commit, else record it and push."
        ),
    ] = False,
    offline: OFFLINE = False,
) -> None:
    """Close a delivered epic: archive it under repo, record it closed under quiet and stealth."""
    root = resolve_repo_root()
    off_repo = outside_repo(root) is not None
    if off_repo and yes:  # the write itself judges the tip, each attempt
        _close_off_repo(root, slug, yes, offline)
        return
    from fr.epic.root import at_tip

    try:
        # Judged on the fetched tip (R3, R8), never on the placement worktree as it stands:
        # another host may have delivered the last sub-feature since it last fetched.
        with at_tip(root) if off_repo else nullcontext():
            plan = close_plan(root, slug, _issues(root, offline))
    except (EpicError, SettingsError) as e:
        _die(str(e))
    if plan.refusals:
        _die(f"cannot close {slug}:\n  " + "\n  ".join(plan.refusals))
    if off_repo:
        _close_off_repo(root, slug, yes, offline)
        return
    for move in plan.moves:
        typer.echo(f"would move {move.src.relative_to(root)} -> {move.dst.relative_to(root)}")
    if not yes:
        typer.echo("fr epic close: a preview; run again with --yes to move and commit")
        return
    # "Cannot tell" counts as the default branch: this verb commits (fr.git, super-fr#1486).
    on_default = default_branch_answer(root)
    if on_default is None:
        _die(
            "cannot tell whether this is the default branch (no remote default ref): nothing moved"
        )
    if on_default:
        _die("this is the default branch: close the epic on a branch, then open a pull request")
    unclean = [why for m in plan.moves if (why := _unclean(root, str(m.src.relative_to(root))))]
    if unclean:
        _die(f"cannot close {slug}:\n  " + "\n  ".join(unclean))

    moved: list[tuple[str, str]] = []

    def undo(why: str) -> NoReturn:
        for src, dst in reversed(moved):
            _git(root, "mv", dst, src)
        _die(f"{why}; nothing moved")

    def mover(src: Path, dst: Path) -> None:
        dst.parent.mkdir(parents=True, exist_ok=True)
        pair = (str(src.relative_to(root)), str(dst.relative_to(root)))
        failed = _git(root, "mv", *pair)
        if failed is not None:
            undo(f"git mv failed: {failed}")
        moved.append(pair)

    try:
        apply_close(plan, mover)
    except (EpicError, SettingsError) as e:
        _die(str(e))
    touched = [path for pair in moved for path in pair]
    failed = _git(root, "commit", "-q", "-m", f"chore(epic): close {slug}", "--", *touched)
    if failed is not None:
        undo(f"git commit failed: {failed}")
    typer.echo(f"fr epic close: archived {slug} in one commit")


def _close_off_repo(root: Path, slug: str, yes: bool, offline: bool) -> None:
    """Under quiet and stealth closing records `{epic: <slug>, closed: <ISO>}` in the epic
    root's `<slug>/closed.yaml` through R3 and moves no file (spec 2026-12-09-epics-off-repo R8). It
    asks nothing of the product's default branch: the record lives on the placement branch."""
    from fr.epic.root import close as close_record

    layout = layout_for(root, read_only=True)
    where = layout.name_of(layout.path("epic-closed", slug))
    if not yes:
        typer.echo(f"would record {slug} closed in {where}")
        typer.echo("fr epic close: a preview; run again with --yes to record and push it")
        return
    try:
        when = close_record(root, slug, _issues(root, offline))
    except (EpicError, SettingsError) as e:
        _die(str(e))
    typer.echo(f"fr epic close: recorded {slug} closed ({when}) in {where}")

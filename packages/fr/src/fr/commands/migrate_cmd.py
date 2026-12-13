"""`fr migrate v1-to-v2 / dirs / artifacts` CLI."""

from __future__ import annotations

import os
import shlex
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

import typer
from rich.console import Console
from rich.markup import escape

from fr.artifacts.root_rename import summary_line
from fr.commands.common import require_migrated_layout
from fr.config.movers import mover
from fr.git_policy.templates import FR_COMMIT_TRAILER
from fr.migrate import MigrationError, migrate_repo

console = Console()
err_console = Console(stderr=True)

migrate_app = typer.Typer(
    help="Migrations: bring plans, layouts and artifacts up to this fr (preview by default).",
    no_args_is_help=True,
)


@migrate_app.command("v1-to-v2")
def v1_to_v2_cmd(
    yes: bool = typer.Option(
        False,
        "--yes",
        help="Apply the migration. Without this flag, runs as a preview (dry-run is the default).",
    ),
    include_in_progress: bool = typer.Option(
        False,
        "--include-in-progress",
        help="Migrate plans even if Status != Complete.",
    ),
    force: bool = typer.Option(
        False,
        "--force",
        help=(
            "Re-migrate plans whose v2 folder already exists by restoring the "
            "paired `.md.v1-archive`. Use to repair migrations done by older "
            "versions (pre-2.0.4) that silently dropped non-canonical step formats."
        ),
    ),
    target_repo: str | None = typer.Option(
        None,
        "--target-repo",
        help=(
            "owner/repo Issues should be filed against. Required for plans that "
            "declare no '**Target repo:**' line (never defaults to the plugin's "
            "own repo). Also resolves plans whose phases declare conflicting repos."
        ),
    ),
) -> None:
    """Convert every v1 .md plan in this repo to a v2 folder + rewrite spec tables.

    Defaults to a preview. Pass --yes to actually write changes.
    """
    repo_root = Path.cwd()
    require_migrated_layout(repo_root)
    try:
        outcomes = migrate_repo(
            repo_root,
            dry_run=not yes,
            include_in_progress=include_in_progress,
            force=force,
            target_repo=target_repo,
        )
    except MigrationError as e:
        err_console.print(f"[red]migration error:[/red] {escape(str(e))}")
        raise typer.Exit(2) from e

    for o in outcomes:
        console.print(f"  {o.plan_path.name}: {o.reason}")
        for w in o.warnings:
            err_console.print(f"    [yellow]warning:[/yellow] {w}")
    n_migrated = sum(1 for o in outcomes if "migrated" in o.reason)
    n_skipped = sum(1 for o in outcomes if o.reason.startswith("skipped"))
    suffix = "" if yes else " (dry-run; pass --yes to apply)"
    console.print(f"\n{n_migrated} migrated, {n_skipped} skipped.{suffix}")


@migrate_app.command("dirs")
def dirs_cmd(
    yes: bool = typer.Option(
        False,
        "--yes",
        help="Perform the moves. Without this flag, runs as a preview (dry-run is the default).",
    ),
) -> None:
    """Migrate the legacy archived-plans/ layout to implemented/{plans,specs}/.

    Renames archived-plans -> implemented/plans (v1 flat
    archives ride along untouched) and moves every spec whose plans are all
    implemented into implemented/specs/. Moves are `git mv`; committing is
    the operator's job. This is the ONLY verb exempt from the legacy-layout
    hard-stop.
    """
    from fr.migrate import MigrationError, migrate_dirs

    repo_root = Path.cwd()
    try:
        moves, notes = migrate_dirs(repo_root, dry_run=not yes)
    except MigrationError as e:
        err_console.print(f"[red]migration error:[/red] {escape(str(e))}")
        raise typer.Exit(2) from e

    if not moves:
        typer.echo("nothing to migrate — layout is already current.")
        for n in notes:
            typer.echo(f"  note: {n}")
        return
    verb = "moved" if yes else "would move"
    for m in moves:
        typer.echo(f"  {verb}: {m.src} -> {m.dst}")
    for n in notes:
        typer.echo(f"  note: {n}")
    if yes:
        # Repair in passing (2026-06-06 spec-path-repair): refs to the
        # relocated tree normalize in the same operator commit.
        from fr.repair import repair_repo

        repair = repair_repo(repo_root, write=True)
        for r in repair.rewrites:
            typer.echo(f"  repaired: {r.file.name} · {r.field}: {r.old} → {r.new}")
        for w in repair.warnings:
            err_console.print(f"[yellow]warning:[/yellow] {w}")
        typer.echo("\nmoves staged via git mv — review and commit them.")
    else:
        typer.echo("\n(dry-run; pass --yes to apply)")


@migrate_app.command("artifacts")
@mover  # reads the old forms at every version (spec 2026-11-28-s1-followups R3)
def artifacts_cmd(
    yes: bool = typer.Option(
        False,
        "--yes",
        help="Apply the migrations. Without this flag, runs as a preview (dry-run is the default).",
    ),
    adopt: bool = typer.Option(
        False,
        "--adopt",
        help=(
            "Also give every in-flight plan with no run a cursor (`fr run adopt`), "
            "each named after its plan folder."
        ),
    ),
    path: list[Path] | None = typer.Option(
        None,
        "--path",
        help=(
            "Migrate only this file (repeatable); refuses a retiring migration, which is "
            "not per file."
        ),
    ),
    repropose: bool = typer.Option(
        False,
        "--repropose",
        help=(
            "Propose a configuration change again even though its pull request was closed "
            "unmerged (quiet and stealth)."
        ),
    ),
) -> None:
    """Bring every live artifact up to the version this fr writes.

    Walks the artifact registry (plans, journals, runs, the acceptance matrix,
    specs), applies each registered migration whose guard says it is needed,
    and reports what it did. Archived artifacts under `implemented/` are never
    touched — they record what shipped — except by the one repair that removes
    the retired vk key from archived plans (`drop-vk-version`; an archived file
    it cannot rewrite is reported and left as it is).

    Dry-run by default, like every other fr mutation. **This verb never
    commits** (spec §3.D; review r5-e9): committing is the CLI-entry gate's
    job, where fr can see that it is interactive, on a branch, and not racing
    another writer. Here the operator typed the command, so it applies
    everywhere the gate would refuse — the default branch, a detached HEAD, a
    pod, CI — and prints exactly what to commit instead of committing it.

    It does take the same advisory lock the gate does (review r5-e7): an
    operator running this while an agent's `fr` is mid-migration would
    otherwise both rewrite the same files.

    `--path <file>` (repeatable) migrates only the named files, as the wave close-out does
    for the artifacts it archives. A named file that is no live artifact, or whose
    migration retires its kind (a retiring step rewrites the whole repository), is refused
    before anything is written; `--adopt` is not offered.
    """
    if repropose:
        from fr.config.change import REPROPOSE_ENV

        os.environ[REPROPOSE_ENV] = "1"
    from fr.artifacts.atomic import migration_lock
    from fr.artifacts.commit import lock_path
    from fr.artifacts.runner import MigrationChainError, run_migrations
    from fr.commands.common import resolve_repo_root

    repo_root = resolve_repo_root()
    require_migrated_layout(repo_root)
    if path and adopt:
        err_console.print("[red]--path and --adopt do not combine:[/red] adoption is per plan.")
        raise typer.Exit(2)
    try:
        with migration_lock(lock_path(repo_root)) as acquired:
            if not acquired:
                err_console.print(
                    "[red]another fr process is migrating this repository right now.[/red]\n"
                    "Re-run once it finishes; nothing was written."
                )
                raise typer.Exit(2)
            report = run_migrations(
                repo_root, dry_run=not yes, only=[_resolve(p) for p in path] if path else None
            )
    except MigrationChainError as e:
        err_console.print(f"[red]migration error:[/red] {escape(str(e))}")
        raise typer.Exit(2) from e

    verb = "migrated" if yes else "would migrate"
    renamed = _root_renames(report)
    for old, new, count in renamed:
        typer.echo(summary_line(old, new, count, verb, lambda p: _rel(p, repo_root)))
    for action in report.applied:
        if action.kind == ROOT_RENAME_KIND:
            continue
        # Plain echo, not rich: rich soft-wraps and splits long paths.
        typer.echo(f"  {verb}: {_rel(action.path, repo_root)} · {action.summary}")
    for skip in report.skipped:
        typer.echo(f"  skipped (already done by another writer): {_rel(skip.path, repo_root)}")
    epic_root = _epic_root(repo_root)
    for other in report.elsewhere:
        if epic_root is not None and other.resolve().is_relative_to(epic_root):
            continue  # the epic root's own run, below
        typer.echo(
            f"  stale, another feature's, not migrated here (its own workspace migrates it "
            f"when it next runs fr): {other}"
        )
    for failure in report.failed:
        typer.echo(f"  FAILED: {_rel(failure.path, repo_root)} · {failure.error}", err=True)
        for companion in failure.also_wrote:
            typer.echo(
                f"    it had already written {_rel(companion, repo_root)} (uncommitted)", err=True
            )

    for left in report.unrepairable:
        # An archived file the repair cannot read or rewrite: reported, left
        # byte-identical, and never a failure (spec 2026-11-12-remove-vk-compat R12).
        typer.echo(
            f"  not repaired (archived, left as it is): {_rel(left.path, repo_root)}"
            f" · {left.error}",
            err=True,
        )

    epic_applied = 0 if path or epic_root is None else _migrate_epic_root(repo_root, yes=yes)
    if path:  # a per-file run offers nothing else
        if not report.applied and not report.failed:
            typer.echo("the named files are already current.")
            return
    if not report.applied and not report.failed:
        if epic_applied:
            _offer_adoption(repo_root, adopt=adopt, yes=yes)
            return
        if report.unrepairable:
            n = len(report.unrepairable)
            typer.echo(f"nothing to migrate; {n} archived file(s) left as they are.")
        else:
            typer.echo("every artifact is already current.")
        _offer_adoption(repo_root, adopt=adopt, yes=yes)
        return
    if not yes:
        typer.echo(f"\n{len(report.applied)} to migrate (dry-run; pass --yes to apply)")
    else:
        typer.echo(f"\n{len(report.applied)} migrated, not committed.")
        if report.changed_paths:
            # Says exactly what to commit (review r5-e9). This verb applies in
            # contexts the automatic gate refuses — on `main`, on a detached
            # HEAD, in a pod — precisely because the operator asked; the
            # corollary is that they, not fr, decide when it lands in history.
            inside, outside = _commit_paths(report.changed_paths, repo_root)
            if outside:
                # Under quiet and stealth a moved file's destination is the configuration
                # checkout, which fr already committed and pushed (S1 R10).
                typer.echo(
                    "Already committed and pushed to the configuration branch: " + " ".join(outside)
                )
            typer.echo("Commit them yourself when you are ready:")
            typer.echo(f"  {_add_command(inside, repo_root, many=bool(renamed))}")
            typer.echo(
                f"  git commit -m {shlex.quote(_migrate_subject(repo_root))}"
                f" -m {shlex.quote(f'{FR_COMMIT_TRAILER}: migrate')}"
            )
    if not path:
        _offer_adoption(repo_root, adopt=adopt, yes=yes)

    if report.failed:
        typer.echo(
            f"{len(report.failed)} artifact(s) could not be migrated and were left unmodified.",
            err=True,
        )
        raise typer.Exit(2)


def _epic_root(repo_root: Path) -> Path | None:
    """The reader's epic root under quiet and stealth (resolved), None under `repo`."""
    from fr.artifacts.paths import epic_read_root, outside_repo

    if outside_repo(repo_root) is None:
        return None
    return epic_read_root(repo_root).resolve()


def _migrate_epic_root(repo_root: Path, *, yes: bool) -> int:
    """Migrate the shared epic root, which the CLI-entry gate never touches (spec
    2026-12-09-epics-off-repo R14): a preview lists it; `--yes` migrates it on the placement
    branch's tip and lands it in one pushed commit through `fr.epic.root.commit_epic`.
    How many artifacts it migrated (or would)."""
    from fr.artifacts.runner import MigrationReport, run_migrations
    from fr.epic.root import commit_epic
    from fr.settings import SettingsError

    def owned_below(top: Path) -> Callable[[Path], bool]:
        return lambda p: p.resolve().is_relative_to(top)

    from fr.artifacts import root_rename

    verb = "migrated" if yes else "would migrate"

    def say_renamed(rename: root_rename.RootRename) -> None:
        # The epic root written before the artifact root moved (review p2-r7): its own
        # `<old root>/` renamed as path moves, here and nowhere else (R14).
        for old, new, count in root_rename.summary_of(rename):
            typer.echo(root_rename.summary_line(old, new, count, f"{verb} (epic root)", str))

    if not yes:
        top = _epic_root(repo_root)
        assert top is not None
        rename = root_rename.plan_at([top])
        say_renamed(rename)
        report = run_migrations(repo_root, dry_run=True, owned=owned_below(top))
        for action in report.applied:
            typer.echo(f"  {verb} (epic root): {action.path} · {action.summary}")
        return len(rename.moves) + len(report.applied)
    from fr.artifacts.paths import is_snapshot, read_space

    if is_snapshot(read_space(repo_root)):
        # A detached checkout reads a temporary copy of the placement branch; the epic
        # root is written only from a checkout on a branch, where the reader and the writer
        # see the same worktree (review p1-r4).
        err_console.print(
            "[red]epic root not migrated:[/red] this checkout has no placement worktree (a "
            "detached HEAD reads a snapshot); run `fr migrate artifacts --yes` from a checkout "
            "on a branch",
            soft_wrap=True,
        )
        raise typer.Exit(2)
    done: list[MigrationReport] = []
    renamed: list[root_rename.RootRename] = []

    def build(epic_root: Path) -> list[Path]:
        rename = root_rename.plan_at([epic_root])
        if rename.refusals:
            where, why = rename.refusals[0]
            raise SettingsError(f"{where} could not be renamed: {why}")
        root_rename.apply(rename)
        renamed[:] = [rename]
        moved = [p for m in rename.moves for p in (m.source, m.dest)]
        report = run_migrations(repo_root, dry_run=False, owned=owned_below(epic_root.resolve()))
        done[:] = [report]
        if report.failed:
            failure = report.failed[0]
            raise SettingsError(f"{failure.path} could not be migrated: {failure.error}")
        return [*moved, *report.changed_paths]

    try:
        sha = commit_epic(repo_root, build, _migrate_subject(repo_root), retry=False)
    except SettingsError as e:
        err_console.print(f"[red]epic root not migrated:[/red] {escape(str(e))}", soft_wrap=True)
        raise typer.Exit(2) from e
    applied = done[0].applied if done else ()
    moves = len(renamed[0].moves) if renamed and sha is not None else 0
    if moves:
        say_renamed(renamed[0])
    for action in applied:
        typer.echo(f"  {verb} (epic root): {action.path} · {action.summary}")
    if sha is not None:
        typer.echo(f"epic root: {moves + len(applied)} migrated, committed and pushed ({sha[:12]})")
    return moves + len(applied)


def _offer_adoption(repo_root: Path, *, adopt: bool, yes: bool) -> None:
    """Report the in-flight plans with no run cursor — and adopt them only when
    the operator asked (spec §3.E: "offered, not forced").

    Without `--adopt` this prints the offer and the exact command; `--adopt`
    without `--yes` says what it would do, like every other fr mutation. An
    adoption that fails is reported and the others still happen: a
    half-adoptable tree must not make the migration look broken.
    """
    from fr.artifacts.layout import layout_for
    from fr.run.adopt import AdoptError, adopt_run, adoptable_plans

    plans = adoptable_plans(repo_root)
    if not plans:
        return
    layout = layout_for(repo_root)

    if not adopt:
        typer.echo(
            f"\n{len(plans)} in-flight plan(s) have no run cursor. Adoption is offered, "
            "not forced — run `fr migrate artifacts --yes --adopt`, or adopt one at a time:"
        )
        for plan_dir in plans:
            typer.echo(f"  fr run adopt {layout.rel('plan', plan_dir.name)}")
        return

    if not yes:
        typer.echo(f"\nwould adopt {len(plans)} in-flight plan(s) (dry-run; pass --yes to apply)")
        for plan_dir in plans:
            typer.echo(f"  {layout.rel('plan', plan_dir.name)}")
        return

    typer.echo("")
    for plan_dir in plans:
        notes: list[str] = []
        try:
            state = adopt_run(
                repo_root, plan_dir, notes=notes, warn=lambda line: typer.echo(line, err=True)
            )
        except AdoptError as e:
            typer.echo(f"  could not adopt {plan_dir.name}: {e}", err=True)
            continue
        typer.echo(f"  adopted {state.run} — cursor: {state.cursor} ({plan_dir.name})")
        for note in notes:
            typer.echo(f"    {note}")


def _resolve(path: Path) -> Path:
    """A `--path` argument as an absolute path: relative ones are the caller's cwd's."""
    return path if path.is_absolute() else Path.cwd() / path


ROOT_RENAME_KIND = "artifact-root"
"""`fr.artifacts.root_rename.ACTION_KIND`, the kind of every move of the root rename."""


def _root_renames(report: Any) -> list[tuple[Path, Path, int]]:
    """`(old root, new root, files moved)` per base the root rename moved (spec
    2026-12-09-quiet-cutover R48): thousands of moves are reported as one line each."""
    from fr.artifacts.root_rename import summary

    return summary(report.applied)


def _add_command(inside: list[str], repo_root: Path, *, many: bool) -> str:
    """The `git add` that stages exactly *inside* (repo-relative), and nothing else. A root
    rename moves thousands of files, so their list goes to a pathspec file in the git
    directory and the command reads it (review p2-r6): naming a whole root instead would
    sweep an operator's unrelated file below it into the commit."""
    if many:
        import subprocess

        done = subprocess.run(
            ["git", "-C", str(repo_root), "rev-parse", "--git-path", "fr-migrate.pathspec"],
            capture_output=True,
            text=True,
            check=False,
        )
        if done.returncode == 0 and done.stdout.strip():
            spec = (Path(repo_root) / done.stdout.strip()).resolve()
            spec.write_bytes(b"".join(r.encode() + b"\0" for r in inside))
            return (
                "git --literal-pathspecs add --pathspec-file-nul "
                f"--pathspec-from-file={shlex.quote(str(spec))}"
            )
    return f"git add -- {' '.join(shlex.quote(r) for r in inside)}"


def _commit_paths(paths: Iterable[Path], repo_root: Path) -> tuple[list[str], list[str]]:
    """*paths* split into the product's own (relative to *repo_root*, for the printed
    `git add`) and the rest, spelled whole: a `git add` naming a path outside the
    checkout fails, so only the first may be printed in it."""
    top = Path(repo_root).resolve()
    inside: list[str] = []
    outside: list[str] = []
    for path in paths:
        resolved = Path(path).resolve()
        if resolved.is_relative_to(top):
            inside.append(resolved.relative_to(top).as_posix())
        else:
            outside.append(str(path))
    return inside, outside


def _rel(path: Path, repo_root: Path) -> str:
    try:
        return str(path.relative_to(repo_root))
    except ValueError:  # pragma: no cover — every artifact is under the root
        return str(path)


def _migrate_subject(repo_root: Path) -> str:
    """The subject to suggest, through the repo's commit templates (R14); today's
    `chore(fr): migrate artifacts` when the policy cannot be read (a hint, not a write)."""
    from fr.git_policy.templates import fr_message
    from fr.settings import SettingsError

    try:
        # The subject line only: the hint adds the `Fr-Commit` trailer itself.
        return fr_message(repo_root, "chore(fr): migrate artifacts").splitlines()[0]
    except SettingsError:
        return "chore(fr): migrate artifacts"

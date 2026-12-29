"""`fr migrate v1-to-v2 / dirs / artifacts` CLI."""

from __future__ import annotations

import os
import shlex
from collections.abc import Callable
from contextlib import nullcontext
from pathlib import Path
from typing import TYPE_CHECKING

import typer
from rich.console import Console
from rich.markup import escape

from fr.artifacts.root_rename import summary_line
from fr.commands.common import require_migrated_layout
from fr.config.movers import mover
from fr.git_policy.templates import FR_COMMIT_TRAILER
from fr.migrate import MigrationError, migrate_repo

if TYPE_CHECKING:
    from fr.artifacts.runner import MigrationReport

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

    Dry-run by default. With --yes, product and feature edits are left for
    you to commit. The report gives separate commands for each checkout.
    Configuration moves and shared epic migrations report their own publication.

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
    from fr.artifacts.paths import epic_read_root
    from fr.artifacts.runner import MigrationChainError, run_migrations
    from fr.commands.common import resolve_repo_root

    repo_root = resolve_repo_root()
    require_migrated_layout(repo_root)
    if path and adopt:
        err_console.print("[red]--path and --adopt do not combine:[/red] adoption is per plan.")
        raise typer.Exit(2)
    stale = _ensure_placement_checkout(repo_root)
    if stale is not None:
        # Migrating it as it stands would leave changes that the next sync cannot pass. The
        # epic root is written on the published tip, whatever this clone holds.
        err_console.print(
            f"[red]this feature's artifacts are not migrated:[/red] {escape(stale)}",
            soft_wrap=True,
        )
        if not path:
            _migrate_epic_root(repo_root, yes=yes)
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
    elsewhere = False
    # What a linked epic root leads to is no epic: a feature there is another feature's.
    shared = epic_root if epic_root and not epic_read_root(repo_root).is_symlink() else None
    for other in report.elsewhere:
        if shared is not None and other.resolve().is_relative_to(shared):
            if path:
                elsewhere = True
                typer.echo(
                    f"  stale, shared epic root, not migrated with --path: {other}; "
                    "run `fr migrate artifacts --yes` without --path"
                )
            continue  # an unscoped run handles the epic root separately below
        elsewhere = True
        typer.echo(f"  stale, another feature's, not migrated here (frozen if merged): {other}")
    for failure in report.failed:
        typer.echo(f"  FAILED: {_rel(failure.path, repo_root)} · {failure.error}", err=True)
        for companion in failure.also_wrote:
            typer.echo(
                f"    it had already written {_rel(companion, repo_root)}; check its state",
                err=True,
            )

    for left in report.unrepairable:
        # An archived file the repair cannot read or rewrite: reported, left
        # byte-identical, and never a failure (spec 2026-11-12-remove-vk-compat R12).
        typer.echo(
            f"  not repaired (archived, left as it is): {_rel(left.path, repo_root)}"
            f" · {left.error}",
            err=True,
        )

    # Report local writes even if the separate epic publication subsequently refuses.
    if yes and report.applied:
        _report_writes(repo_root, report, many=bool(renamed))
    epic_applied = 0 if path or epic_root is None else _migrate_epic_root(repo_root, yes=yes)
    if path:  # a per-file run offers nothing else
        if not report.applied and not report.failed:
            if not elsewhere:
                typer.echo("the named files are already current.")
            return
    if not report.applied and not report.failed:
        if epic_applied or elsewhere:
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
    if not path:
        _offer_adoption(repo_root, adopt=adopt, yes=yes)

    if report.failed:
        typer.echo(
            f"{len(report.failed)} artifact(s) could not be migrated and were left unmodified.",
            err=True,
        )
        raise typer.Exit(2)


def _ensure_placement_checkout(repo_root: Path) -> str | None:
    """Make the placement branch's checkout when there is none yet: the old settings copy is
    read there (`fr.config.migrate.settings_roots`), and without it a repository whose only
    switch is the old one would read as current. A detached HEAD makes none (R24).

    A stealth clone that is there is brought to the tracking branch's tip, where another host may
    have migrated the same files: why it cannot be, or None. Somebody's unfinished rebase in it
    is left alone, which a sync would abort."""
    from fr.artifacts.paths import STEALTH, outside_repo, placement_home, space_for
    from fr.placement.quiet import branch_of, fr_worktree_problem
    from fr.settings import SettingsError

    placement = outside_repo(repo_root)
    if placement is None or branch_of(repo_root) is None:
        return None
    there = placement_home(repo_root, placement)
    if there is None:
        space_for(repo_root)
    elif placement == STEALTH:
        try:
            if (problem := fr_worktree_problem(there, dirty=False)) is not None:
                return problem
            space_for(repo_root)
        except SettingsError as e:
            return str(e)
    return None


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
    from fr.artifacts.layout import layout_for
    from fr.artifacts.registry import placement_links
    from fr.artifacts.runner import run_migrations
    from fr.epic.root import at_tip, branch_name, commit_epic
    from fr.placement.quiet import branch_of
    from fr.settings import SettingsError

    def owned_below(top: Path) -> Callable[[Path], bool]:
        return lambda p: p.resolve().is_relative_to(top)

    def refused(e: SettingsError) -> typer.Exit:
        err_console.print(f"[red]epic root not migrated:[/red] {escape(str(e))}", soft_wrap=True)
        return typer.Exit(2)

    verb = "migrated" if yes else "would migrate"
    if yes and branch_of(repo_root) is None:
        # A detached checkout reads a temporary copy of the placement branch; the epic
        # root is written only from a checkout on a branch, where the reader and the writer
        # see the same worktree (review p1-r4), made by the write where there is none yet.
        err_console.print(
            "[red]epic root not migrated:[/red] this checkout has no placement worktree (a "
            "detached HEAD reads a snapshot); run `fr migrate artifacts --yes` from a checkout "
            "on a branch",
            soft_wrap=True,
        )
        raise typer.Exit(2)
    try:  # with --yes a link is judged as the remote has it, where it may be gone
        with at_tip(repo_root) if yes else nullcontext():
            layout = layout_for(repo_root, read_only=True)
            top = layout.epic_root
            links = [p for p in placement_links(repo_root) if p.is_relative_to(top)]
            named = [layout.name_of(link) for link in links]
    except SettingsError as e:
        raise refused(e) from e
    for name in named:  # anyone can push one: named, and nobody's failure
        typer.echo(f"  not migrated (epic root): {name} is a link; remove it")
    if top in links:
        return 0  # what is behind it is no epic
    if not yes:
        shared = _epic_root(repo_root)
        assert shared is not None
        report = run_migrations(repo_root, dry_run=True, owned=owned_below(shared))
        for action in report.applied:
            typer.echo(f"  {verb} (epic root): {action.path} · {action.summary}")
        return len(report.applied)
    done: list[str] = []

    def build(epic_root: Path) -> list[Path]:
        report = run_migrations(repo_root, dry_run=False, owned=owned_below(epic_root.resolve()))
        done[:] = [f"{branch_name(epic_root, a.path)} · {a.summary}" for a in report.applied]
        if report.failed:
            failure = report.failed[0]
            raise SettingsError(f"{failure.path} could not be migrated: {failure.error}")
        return list(report.changed_paths)

    try:
        sha = commit_epic(repo_root, build, _migrate_subject(repo_root), retry=False)
    except SettingsError as e:
        raise refused(e) from e
    for line in done:
        typer.echo(f"  {verb} (epic root): {line}")
    if sha is not None:
        typer.echo(f"epic root: {len(done)} migrated, committed and pushed ({sha[:12]})")
    return len(done)


def _offer_adoption(repo_root: Path, *, adopt: bool, yes: bool) -> None:
    """Report the in-flight plans with no run cursor — and adopt them only when
    the operator asked (spec §3.E: "offered, not forced").

    Without `--adopt` this prints the offer and the exact command; `--adopt`
    without `--yes` says what it would do, like every other fr mutation. An
    adoption that fails is reported and the others still happen: a
    half-adoptable tree must not make the migration look broken.
    """
    from fr.artifacts.layout import repo_rel
    from fr.artifacts.paths import plan_id
    from fr.run.adopt import AdoptError, adopt_run, adoptable_plans

    plans = adoptable_plans(repo_root)
    if not plans:
        return

    if not adopt:
        typer.echo(
            f"\n{len(plans)} in-flight plan(s) have no run cursor. Adoption is offered, "
            "not forced — run `fr migrate artifacts --yes --adopt`, or adopt one at a time:"
        )
        for plan_dir in plans:
            typer.echo(f"  fr run adopt {repo_rel('plan', plan_id(plan_dir))}")
        return

    if not yes:
        typer.echo(f"\nwould adopt {len(plans)} in-flight plan(s) (dry-run; pass --yes to apply)")
        for plan_dir in plans:
            typer.echo(f"  {repo_rel('plan', plan_id(plan_dir))}")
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


def _root_renames(report: MigrationReport) -> list[tuple[Path, Path, int]]:
    """`(old root, new root, files moved)` per base the root rename moved (spec
    2026-12-09-quiet-cutover R48): thousands of moves are reported as one line each."""
    from fr.artifacts.root_rename import summary

    return summary(report.applied)


def _pathspec(inside: list[str], repo_root: Path, *, many: bool) -> str:
    """One literal pathspec for both add and commit, even for thousands of root moves."""
    if many:
        import subprocess
        import tempfile

        from fr.git import git_argv, git_env

        done = subprocess.run(
            git_argv(repo_root, "rev-parse", "--absolute-git-dir"),
            cwd=repo_root,
            env=git_env(),
            capture_output=True,
            text=True,
            check=False,
        )
        if done.returncode == 0 and done.stdout.strip():
            # A later migration must not retarget an earlier printed command.
            with tempfile.NamedTemporaryFile(
                dir=done.stdout.strip(), prefix="fr-migrate-", suffix=".pathspec", delete=False
            ) as spec:
                spec.writelines(r.encode() + b"\0" for r in inside)
            return f"--pathspec-file-nul --pathspec-from-file={shlex.quote(spec.name)}"
    return f"-- {shlex.join(inside)}"


def _write_status(root: Path, paths: list[Path]) -> dict[Path, bytes] | None:
    """Read both columns for just these paths. Git filenames are bytes, not text lines."""
    import subprocess
    from itertools import batched

    from fr.git import GIT_TIMEOUT_SECONDS, git_argv, git_env

    env = git_env()

    def git(*args: str) -> bytes:
        return subprocess.check_output(
            git_argv(root, "--literal-pathspecs", *args),
            cwd=root,
            env=env,
            stderr=subprocess.PIPE,
            timeout=GIT_TIMEOUT_SECONDS,
        )

    try:
        if os.fsdecode(git("rev-parse", "--show-toplevel").removesuffix(b"\n")) != str(root):
            return None
        status = {}
        # Bound argv even when the entire artifact root moved. Without rename
        # detection each NUL field is exactly XY, a space and one literal path.
        for batch in batched((str(p.relative_to(root)) for p in paths), 128):
            entries = git(
                "status",
                "--porcelain=v1",
                "-z",
                "--no-renames",
                "--untracked-files=all",
                "--ignored",
                "--",
                *batch,
            )
            for entry in entries.split(b"\0"):
                if entry:
                    status[root / os.fsdecode(entry[3:])] = entry[:2]
        return status
    except OSError, subprocess.SubprocessError:
        return None


def _commit_candidates(root: Path, paths: list[Path], report: MigrationReport) -> list[str]:
    """Keep local moves together and never replace staged work with the working copy."""
    status = _write_status(root, paths)
    if status is None:
        typer.echo(f"Cannot verify Git state in {root}; check: {shlex.join(map(str, paths))}")
        return []
    # The migration doesn't stage. A staged change is somebody else's, even
    # when the destination was absent on disk at the time of the move.
    staged = {p for p, xy in status.items() if xy[:1] not in (b" ", b"?", b"!")}
    local = set(paths)
    held: set[Path] = set()
    for action in report.applied:
        if action.moved_to is None:
            continue
        source, dest = action.path.resolve(), action.moved_to.resolve()
        if source not in local or dest not in local:
            continue  # the configuration writer has already published the other end
        if source in staged or dest in staged:
            why = "preexisting staged changes; review both paths before committing"
        elif source not in status:
            why = "untracked source; keep this move local"
        elif status.get(dest) == b"!!":
            why = "ignored destination; review both paths before committing"
        elif action.destination_existed and dest in status:
            why = "preexisting destination changes; review both paths before committing"
        else:
            continue
        held.update((source, dest))
        typer.echo(f"Left uncommitted ({why}): {source} -> {dest}")

    changed = []
    for path in paths:
        if path in held:
            continue
        if path in staged:
            typer.echo(f"Left uncommitted (review staged changes): {path}")
        elif status.get(path) == b"!!":
            typer.echo(f"Left uncommitted (ignored by Git): {path}")
        elif path in status:
            changed.append(path.relative_to(root).as_posix())
    return changed


def _report_writes(repo_root: Path, report: MigrationReport, *, many: bool) -> None:
    """Only a successful cross-space move proves publication, not an outside path."""
    from fr.artifacts.paths import STEALTH, live_space
    from fr.config.migrate import SETTINGS
    from fr.config.space import config_space
    from fr.placement.stealth import tracking_root

    typer.echo(f"\n{len(report.applied)} migrated.")
    config = config_space(repo_root)
    published: set[Path] = set()
    if config.ref is not None:
        # move_across checked the fetched tip. A settings move leaves the old
        # switch untouched and verifies the new one instead of relocating it.
        directory = config.dir.resolve()
        for action in report.applied:
            dest = action.moved_to
            if action.kind == "settings-location" and action.untouched:
                dest = config.file(SETTINGS)
            if dest is not None and dest.resolve().is_relative_to(directory):
                published.add(dest.resolve())
        for path in sorted(published):
            typer.echo(f"Already on the configuration branch ({config.ref}): {path}")

    product = repo_root.resolve()
    owners = {product: "product"}
    space = live_space(repo_root)
    if space is not None:
        placement = tracking_root(space) if space.placement == STEALTH else space.root
        owners[placement.resolve()] = f"{space.placement} placement"
    if config.ref is not None:
        owners[config.checkout.resolve()] = "configuration"

    groups: dict[Path, list[Path]] = {}
    for path in report.changed_paths:
        real = path.resolve()
        if real in published:
            continue
        owner = next((root for root in owners if real.is_relative_to(root)), None)
        if owner is None:
            typer.echo(f"Cannot identify the checkout; check this path: {path}", err=True)
        else:
            groups.setdefault(owner, []).append(real)

    for root, paths in groups.items():
        changed = _commit_candidates(root, paths, report)
        if not changed:
            continue
        typer.echo(f"Left uncommitted in the {owners[root]} checkout ({root}):")
        git = f"git -C {shlex.quote(str(root))} --literal-pathspecs"
        spec = _pathspec(changed, root, many=many and root == product)
        typer.echo(f"  {git} add {spec}")
        typer.echo(
            f"  {git} commit --only -m {shlex.quote(_migrate_subject(repo_root))}"
            f" -m {shlex.quote(f'{FR_COMMIT_TRAILER}: migrate')} {spec}"
        )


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

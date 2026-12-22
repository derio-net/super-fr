"""`fr validate artifacts` CLI — the structural gate (spec §3.F)."""

from __future__ import annotations

import typer

from fr.commands.common import require_migrated_layout, resolve_repo_root

validate_app = typer.Typer(
    help="Structural validation of generated artifacts.", no_args_is_help=True
)


@validate_app.command("artifacts")
def artifacts_cmd(
    kind: str | None = typer.Option(
        None,
        "--kind",
        help="Validate only this artifact kind (plan, journal, run, matrix, spec).",
    ),
    allow_migratable: bool = typer.Option(
        False,
        "--allow-migratable",
        help="Pass a stale artifact that a registered migration moves (`stale, migratable`).",
    ),
) -> None:
    """Structurally validate every live artifact against the version this fr writes.

    Checks each artifact's stamp (unreadable, stale, or newer-than-this-fr all
    fail) and then its shape: required fields, cross-references that resolve,
    and — for specs — the duplicated section blocks and mid-sentence headings a
    bad splice produces. Archived artifacts under `implemented/` are never
    checked; they record what shipped.

    `--allow-migratable` accepts an artifact that is stale but that a registered migration
    moves, and lists it as `stale, migratable`. It still fails one whose migration refuses
    it, one that no migration reaches, and one newer than this fr. The migrations are tried
    on a scratch copy; the checkout is never written. The default is strict everywhere, CI
    included. A repo whose release migrates no artifact (this repo's, spec
    2026-12-09-quiet-cutover R27) passes it explicitly in its CI on every event, the default
    branch included: a pull request merged past a version bump leaves stale files there.

    A file stamped newer than this fr passes only when its feature is positively in flight
    under quiet or stealth (`fr.artifacts.inflight`: git says unmerged, the branch exists on the
    remote, no merge is recorded, and the forge, when it can be read, has no merged PR for
    it): its branch moves the kind and nothing has merged yet. It is listed as
    `newer, unmerged`. A merged feature's file, and any doubt, still fail.

    Exit 0 when everything is valid, 1 when any artifact is not, 2 for an
    unknown `--kind`. Read-only: nothing here writes.
    """
    from fr.artifacts.validate import UnknownArtifactKindError, validate_repo
    from fr.placement.drift import DriftError, refuse

    repo_root = resolve_repo_root()
    try:
        # R28: a branch whose artifacts do not match the placement refuses here too, which
        # is how CI's `validate-artifacts` job sees it (detection only, never a migration).
        refuse(repo_root, "fr validate artifacts")
    except DriftError as e:
        typer.echo(str(e), err=True)
        raise typer.Exit(2) from e
    require_migrated_layout(repo_root)
    from fr.placement.merged import forge_for

    # A squash or rebase merge leaves no head on the default ref: the forge's merged PR is
    # what keeps such a feature's newer file failing. Without one, git alone judges.
    forge, _ = forge_for(repo_root)
    try:
        report = validate_repo(
            repo_root, kind_name=kind, allow_migratable=allow_migratable, forge=forge
        )
    except UnknownArtifactKindError as e:
        typer.echo(f"validation error: {e}", err=True)
        raise typer.Exit(2) from e

    scope = f" of kind `{kind}`" if kind else ""
    for note in (*report.migratable, *report.in_flight):
        typer.echo(f"  {note.rendered(repo_root)}")
    if report.ok:
        # Plain echo, not rich: rich soft-wraps and splits long paths.
        if report.migratable or report.in_flight:
            parts = [
                f"{len(found)} {what}"
                for found, what in (
                    (report.migratable, "stale, migratable"),
                    (report.in_flight, "newer, in flight (not judged)"),
                )
                if found
            ]
            typer.echo(
                f"{report.checked} artifact(s){scope} checked — all structurally valid except "
                f"{' and '.join(parts)}."
            )
            return
        typer.echo(f"{report.checked} artifact(s){scope} checked — all structurally valid.")
        return

    for issue in report.issues:
        typer.echo(f"  {issue.rendered(repo_root)}", err=True)
    typer.echo(
        f"\n{len(report.issues)} problem(s) in {len({i.path for i in report.issues})} of "
        f"{report.checked} artifact(s){scope}.",
        err=True,
    )
    raise typer.Exit(1)


@validate_app.command(
    "plans",
    context_settings={"allow_extra_args": True, "ignore_unknown_options": True},
)
def plans_cmd(ctx: typer.Context) -> None:
    """Run the plan-file validator bundled with this fr: `[--profile <yaml>] [FILE]...`.

    The same script the super-fr plugin ships as `scripts/validate-plans.sh`,
    carried inside the fr package so a repo's committed wrapper can reach it on
    any harness — not only where the Claude Code marketplace put a copy (gh#826).
    No FILE validates the plans directories the placement names (docs/fr/ under
    `repo`). Exits with the validator's own code: 0 when no plan it read has a
    problem, 1 with the problems on stderr, 2 when it refuses. A line on stderr
    says when it read none because the placement is unknown.
    """
    import importlib.resources
    import subprocess

    script = importlib.resources.files("fr") / "data" / "validate-plans.sh"
    with importlib.resources.as_file(script) as path:
        done = subprocess.run(
            ["bash", str(path), *ctx.args], check=False, capture_output=True, text=True
        )
    if done.stdout:
        typer.echo(done.stdout, nl=False)
    if done.stderr:
        typer.echo(done.stderr, nl=False, err=True)
    raise typer.Exit(done.returncode)

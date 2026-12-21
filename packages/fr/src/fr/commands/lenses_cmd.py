"""`fr lenses` — the review lenses a repo has (spec 2026-11-12-review-lenses R1-R3, R5, R7).

`lenses` is in `fr.artifacts.trigger.READ_ONLY_COMMANDS`: it never writes a registered
artifact. `list`, `show`, `check` and `status` write nothing; `reset` (spec
2026-12-docs-placement-accuracy R11) writes configuration only, `.fr/lenses.yaml` in the
checkout under `repo` or a pull request to the configuration branch under quiet and stealth.
`check` exits 0 clean, 1 problems; a lens-config error that stops `list`, `show`, `status`
or `reset`, a shipped lookup that refuses (`check` too), or a refused reset is exit 2.
"""

from __future__ import annotations

import json
from typing import Annotated, Any

import typer

from fr.artifacts.paths import REPO
from fr.commands.common import resolve_repo_root
from fr.config.space import ConfigSpace, config_space, link_problem
from fr.lenses.accumulate import LensEntry, LensSet, lens_set
from fr.lenses.check import check_config
from fr.lenses.model import Lens, LensError, read_text
from fr.lenses.reset import reset_config
from fr.lenses.resolve import REPO_CONFIG_REL, effective_lenses, shipped_lenses
from fr.settings import SettingsError

lenses_app = typer.Typer(
    help=(
        "Review lenses: the angles a feature is reviewed from (read-only, but `reset` "
        "writes configuration)."
    ),
    no_args_is_help=True,
)


def _effective() -> dict[str, Lens]:
    try:
        return effective_lenses(resolve_repo_root())
    except LensError as e:
        typer.echo(f"fr lenses: {e}", err=True)
        raise typer.Exit(2) from e


@lenses_app.command("list")
def list_cmd(
    as_json: Annotated[bool, typer.Option("--json", help="Machine-readable output.")] = False,
) -> None:
    """Print the effective lenses and where each comes from."""
    lenses = _effective()
    if as_json:
        rows = [{"id": x.id, "title": x.title, "source": x.source} for x in lenses.values()]
        typer.echo(json.dumps(rows, indent=2))
        return
    width = max((len(i) for i in lenses), default=0)
    for lens in lenses.values():
        typer.echo(f"{lens.id:<{width}}  {lens.title}  [{lens.source}]")


@lenses_app.command("show")
def show_cmd(lens_id: Annotated[str, typer.Argument(help="A lens id.")]) -> None:
    """Print one lens's instruction text."""
    lenses = _effective()
    lens = lenses.get(lens_id)
    if lens is None:
        typer.echo(
            f"fr lenses: no effective lens {lens_id!r}; effective lenses: "
            + ", ".join(sorted(lenses)),
            err=True,
        )
        raise typer.Exit(2)
    typer.echo(lens.brief.rstrip())


@lenses_app.command("check")
def check_cmd() -> None:
    """Fail (exit 1) when .fr/lenses.yaml has a problem."""
    try:
        problems = check_config(resolve_repo_root())
    except LensError as e:  # the shipped lookup refused (R6), not a file problem
        typer.echo(f"fr lenses: {e}", err=True)
        raise typer.Exit(2) from e
    for problem in problems:
        typer.echo(problem)
    if problems:
        raise typer.Exit(1)
    typer.echo("fr lenses: .fr/lenses.yaml is fine")


def _branch_run(root: Any, run_id: str | None) -> Any:
    from fr.run.model import RunStateError, load_run_state

    if run_id is not None:
        try:
            return load_run_state(root, run_id)
        except RunStateError as e:
            typer.echo(f"fr lenses: {e}", err=True)
            raise typer.Exit(2) from e
    from fr.commands.run_cmd import _runs_on_this_branch

    runs = _runs_on_this_branch(root)
    if len(runs) != 1:
        found = ", ".join(r.run for r in runs) or "none"
        typer.echo(
            f"fr lenses: status needs one run on this branch (found: {found}); pass --run <id>",
            err=True,
        )
        raise typer.Exit(2)
    return runs[0]


def _line(entry: LensEntry) -> str:
    parts = [
        f'"{r.text}" ({f"step {r.step}" if r.step else "command line"}, {r.entry})'
        for r in entry.reasons
    ]
    if entry.rule is not None:
        match = f"matches {entry.file}" if entry.file else "applies (no remote to diff against)"
        parts.append(f"rule {', '.join(entry.rule)} {match}")
    return f"{entry.lens}: " + "; ".join(parts)


def _as_json(run: str, found: LensSet) -> str:
    return json.dumps(
        {
            "run": run,
            "lenses": [
                {
                    "lens": e.lens,
                    "reasons": [
                        {"reason": r.text, "step": r.step, "entry": r.entry, "scope": r.scope}
                        for r in e.reasons
                    ],
                    "rule": list(e.rule) if e.rule is not None else None,
                    "file": e.file,
                }
                for e in found.lenses
            ],
            "warnings": list(found.warnings),
        },
        indent=2,
    )


@lenses_app.command("status")
def status_cmd(
    run_id: Annotated[
        str | None, typer.Option("--run", help="A run id (default: this branch's run).")
    ] = None,
    as_json: Annotated[bool, typer.Option("--json", help="Machine-readable output.")] = False,
) -> None:
    """Print the feature's lens set.

    Each lens shows every reason and the step that added it, or the path rule that
    requires it and one matching file."""
    root = resolve_repo_root()
    run = _branch_run(root, run_id)
    try:
        found = lens_set(root, run)
    except LensError as e:
        typer.echo(f"fr lenses: {e}", err=True)
        raise typer.Exit(2) from e
    if as_json:
        typer.echo(_as_json(run.run, found))
        return
    for warning in found.warnings:
        typer.echo(f"warning: {warning}", err=True)
    if not found.lenses:
        typer.echo("no lens requested")
        return
    for entry in found.lenses:
        typer.echo(_line(entry))


_NOT_KEPT = "the file is re-rendered as YAML, so comments in it are not kept"


def _refuse(message: str) -> typer.Exit:
    typer.echo(f"fr lenses reset: {message}", err=True)
    return typer.Exit(2)


def _reset_text(text: str | None, lens_id: str) -> str:
    try:
        return reset_config(text, lens_id, shipped_lenses(), source=str(REPO_CONFIG_REL))
    except LensError as e:
        raise _refuse(str(e)) from e


def _preview(where: str, text: str) -> None:
    typer.echo(f"fr lenses reset: would {where} as:")
    typer.echo(text.rstrip("\n"))
    typer.echo(f"fr lenses reset: {_NOT_KEPT}. Run again with --yes to apply it.")


def _reset_in_checkout(root: Any, space: ConfigSpace, lens_id: str, *, yes: bool) -> None:
    path = space.file(REPO_CONFIG_REL.as_posix())
    why = link_problem(root, path)
    if why is not None:
        raise _refuse(f"{why}: replace the link first")
    try:
        text = read_text(path, str(REPO_CONFIG_REL)) if path.is_file() else None
    except LensError as e:
        raise _refuse(str(e)) from e
    new = _reset_text(text, lens_id)
    if not yes:
        _preview(f"write {REPO_CONFIG_REL}", new)
        return
    try:
        path.write_text(new, encoding="utf-8")
    except OSError as e:
        raise _refuse(f"{REPO_CONFIG_REL}: cannot write: {e}") from e
    typer.echo(
        f"fr lenses reset: wrote {REPO_CONFIG_REL} without {lens_id!r} ({_NOT_KEPT}); "
        "commit it on a branch and open a pull request"
    )


def _reset_on_branch(root: Any, space: ConfigSpace, lens_id: str, *, yes: bool) -> None:
    """Quiet and stealth: from the configuration branch's FETCHED tip, never the local
    worktree, proposed through fr's configuration-change pull request."""
    from fr.config import migrate
    from fr.git_policy.templates import fr_message

    tree_path = space.tree_path(REPO_CONFIG_REL.as_posix())
    try:
        writer = migrate.writer_for(root)
        writer.fetch()
        if not writer.exists():
            raise _refuse(
                f"{space.placement}: there is no configuration branch yet; create it with "
                "`fr migrate artifacts --yes` (or `fr settings init`), then run this again"
            )
        new = _reset_text(writer.tip(tree_path), lens_id)
        if not yes:
            _preview(f"propose {tree_path} on {space.ref}", new)
            return
        message = fr_message(
            root, f"chore(fr): reset the {lens_id} lens to the shipped text", of_run=False
        )
        opened = writer.propose(tree_path, new, message)
    except (SettingsError, LensError) as e:
        raise _refuse(str(e)) from e
    typer.echo(f"fr lenses reset: proposed {tree_path} on {space.ref} ({_NOT_KEPT}): {opened}")


@lenses_app.command("reset")
def reset_cmd(
    lens_id: Annotated[str, typer.Argument(help="A shipped lens the repo defines.")],
    yes: Annotated[
        bool,
        typer.Option(
            "--yes",
            help="Write the file (repo) or propose it (quiet, stealth). Default is a preview.",
        ),
    ] = False,
) -> None:
    """Drop the repo's own definition of a shipped lens, so the shipped text applies.

    Every other key of .fr/lenses.yaml stays, in order; comments do not. Under repo the
    checkout file is rewritten for you to commit; under quiet and stealth the new file is
    built from the fetched configuration branch and proposed as a pull request to it."""
    root = resolve_repo_root()
    try:
        space = config_space(root)
    except SettingsError as e:
        raise _refuse(f"cannot tell where {REPO_CONFIG_REL} lives: {e}") from e
    if space.placement == REPO:
        _reset_in_checkout(root, space, lens_id, yes=yes)
    else:
        _reset_on_branch(root, space, lens_id, yes=yes)

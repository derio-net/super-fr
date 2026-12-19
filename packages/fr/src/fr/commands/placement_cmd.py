"""`fr placement` — move a repo's fr artifacts between placements (spec
2026-11-04-repo-feature-settings R27, R28; §3.E), and convert a placement branch to the clean
layout (spec 2026-12-12-fr-branch-layout R14-R18).

Not read-only for the artifact-migration gate: all three commands write artifacts, so the
gate applies to them (`placement` is not in `READ_ONLY_COMMANDS`). The gate's placement
DRIFT check alone stays out of their way: `migrate-branch` is that check's remedy.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import typer

from fr.commands.common import resolve_repo_root
from fr.settings import SettingsError

placement_app = typer.Typer(
    help="Move fr's artifacts between placements, and convert the placement branch.",
    no_args_is_help=True,
)


@placement_app.command("move")
def move_cmd(
    to: str = typer.Option(..., "--to", help="The placement to move to: repo, quiet or stealth."),
    tracking: str | None = typer.Option(
        None, "--tracking", help="With --to stealth: the tracking ref, <repo>@<branch>."
    ),
    run: str | None = typer.Option(
        None, "--run", help="Move one stealth run (from its workspace) instead of the repo."
    ),
    removal: str | None = typer.Option(
        None,
        "--open-removal-pr",
        metavar="OWNER/REPO@SHA",
        help="With --to quiet: only open or reuse the verified removal draft at this pushed head.",
    ),
    keep_config_from_branch: str | None = typer.Option(
        None,
        "--keep-config-from-branch",
        metavar="SHA",
        help="With --to quiet: keep the files an existing fr-config holds beyond the "
        "product's, as reviewed at this fr-config tip. Protecting fr-config makes them trusted.",
    ),
) -> None:
    """Copy, verify, switch, then remove: every step idempotent and resumable.

    Refused while any workspace has uncommitted work. Out of `repo`, the removal is a
    pushed branch and a printed `fr pr create` command; nothing is pushed to the default
    branch, and git history still holds the files.
    """
    from fr.placement.move import move, open_removal_pr

    try:
        root = resolve_repo_root()
        if removal is not None:
            if to != "quiet" or any(
                v is not None for v in (tracking, run, keep_config_from_branch)
            ):
                raise SettingsError("use --open-removal-pr with --to quiet alone")
            typer.echo(open_removal_pr(root, removal))
            return
        move(
            root, to, tracking=tracking, run=run, emit=typer.echo,
            queue=_triage_busy, keep_config_from_branch=keep_config_from_branch,
        )  # fmt: skip
    except SettingsError as e:
        typer.echo(str(e), err=True)
        raise typer.Exit(2) from e


def _triage_busy(root: Path) -> list[str]:
    """The move's queue port (spec 2026-12-09-quiet-cutover R44): this host's triage cache
    and every durable state branch for the repo origin names (review p4-r3). The command
    fills it, so `fr.placement` imports no `fr.triage`."""
    from fr.commands.triage_cmd import state_remote
    from fr.placement.move import _origin_slug
    from fr.triage.move_blockers import busy

    slug = _origin_slug(root)
    return busy(slug, product=root, state_remote=state_remote) if slug is not None else []


@placement_app.command("convert")
def convert_cmd(
    yes: bool = typer.Option(
        False, "--yes", help="Push the conversion. Without it nothing is written."
    ),
) -> None:
    """Convert the placement branch from the old layout to the clean one.

    Without `--yes` it builds the conversion, compares it with the branch and says what it
    found; no ref moves. With `--yes` it then adds one merge commit to the branch, in a plain
    push. Refused while this clone has unpushed work on the branch, or a queue is landing or a
    close-out is under way, and on any difference. Stopped, it is run again the same way.
    """
    from fr.placement.convert_run import convert
    from fr.placement.forms import plain_lines

    try:
        convert(resolve_repo_root(), yes=yes, emit=typer.echo, queue=_landing)
    except SettingsError as e:
        typer.echo(plain_lines(str(e)), err=True)
        raise typer.Exit(2) from e


def _landing(root: Path) -> list[str]:
    """The conversion's queue port (spec 2026-12-12-fr-branch-layout R18): the move's. The
    merge queue keeps no hold any more (gates-and-queue R28, R35), so none is read."""
    return _triage_busy(root)


@placement_app.command("migrate-branch")
def migrate_branch_cmd() -> None:
    """Move this workspace branch's artifacts to the repo's current placement (R28).

    Run in a valid workspace: one commit on each side, then pushes both where they
    belong. The CLI-entry gate, `fr push`, `deliver` and `fr validate artifacts` refuse a
    mismatched branch, naming this command; none of them migrates. Under stealth it only
    copies the files into the tracking repo: it never commits on, or pushes, the product
    branch, and names the commits to rewrite instead.
    """
    from fr.placement.drift import migrate_branch

    try:
        migrate_branch(resolve_repo_root(), emit=typer.echo)
    except SettingsError as e:
        typer.echo(str(e), err=True)
        raise typer.Exit(2) from e


def _inventory(data: dict[str, Any]) -> dict[str, Any]:
    """Judge one remote snapshot without a checkout, using the move's own vocabulary."""
    from fnmatch import fnmatchcase

    import yaml

    from fr.artifacts.paths import (
        ARTIFACT_ROOT,
        OLD_ARTIFACT_ROOT,
        SWITCH_SETTINGS,
        placement_bound,
    )
    from fr.config.migrate import all_moved, quiet_carries
    from fr.config.protection import judge_rules
    from fr.config.space import SPACE_DIR
    from fr.placement.move import BOOKKEEPING_HEADS, _carried_switch, _is_fragment
    from fr.placement.quiet import parse_switch_text
    from fr.settings.model import Settings, parse_settings
    from fr.triage.errors import TriageError
    from fr.triage.model import JUDGEMENTS_READS, Judgements, _check_schema
    from fr.triage.move_blockers import busy, cache_dirs, cached_state_repos, judged
    from fr.yamlio import StrictLoader

    if "roots" in data:
        return {"roots": [ARTIFACT_ROOT, OLD_ARTIFACT_ROOT]}
    repo = data["repo"]
    if "state" in data:
        try:
            doc = yaml.load(data["state"], Loader=StrictLoader)  # noqa: S506 - safe loader
            state = _check_schema(Path("judgements.yaml"), doc, JUDGEMENTS_READS)
            return {"busy": judged(Judgements.model_validate(state), repo)}
        except TriageError, yaml.YAMLError, ValueError:
            return {"busy": ["state-unknown"]}

    def checked(text: str | None) -> Settings:
        try:
            raw = yaml.load(text, Loader=StrictLoader) if text is not None else None  # noqa: S506
            return parse_settings(raw, source=SWITCH_SETTINGS)
        except yaml.YAMLError as exc:
            raise SettingsError("invalid settings") from exc

    product = checked(data["product"])
    if product.placement != "repo":
        raise SettingsError("invalid product placement")
    switch = data["switch"]
    quiet = False
    settings = product
    if switch is not None:
        parsed = checked(switch)
        quiet = parse_switch_text(switch) is not None
        if quiet:
            settings = parsed
        elif parsed.placement != "repo":
            raise SettingsError("invalid switch")
    if settings.forge.report_comment == "on":
        raise SettingsError("report comments cannot move to quiet")
    legacy = tuple(m.old for m in all_moved() if m.across)
    top = f"{SPACE_DIR}/"
    declared = settings.triage.state_repo
    recorded, unread = cached_state_repos(cache_dirs(repo))
    return {
        "quiet": quiet,
        "expected_switch": _carried_switch(data["product"])
        if data["product"] is not None
        else None,
        "protected": judge_rules(data["rules"]) is None,
        "inputs": [
            path
            for path in data["files"]
            if placement_bound(path)
            or path == SWITCH_SETTINGS
            or (path.startswith(top) and quiet_carries(path.removeprefix(top)))
            or any(fnmatchcase(path, old) for old in legacy)
        ],
        "branches": [
            branch
            for branch, changed in data["branches"].items()
            if any(placement_bound(path) for path in changed)
        ],
        "bookkeeping": [head for head in data["heads"] if head.startswith(BOOKKEEPING_HEADS)],
        "fragments": [
            name for name, text in data["fragments"].items() if _is_fragment(name, text.encode())
        ],
        # Every state repo a scope covering the repo may keep its state in: the declared one
        # and each one this host's cached scopes recorded; an unreadable cache is busy.
        "state_repos": sorted({*([declared] if declared else []), *recorded}),
        "busy": [*busy(repo), *unread],
    }


def read_inventory() -> None:
    """Private pipe for fr-adopt-quiet. No CLI migration trigger, fetch or file write.

    The operator's python3 need not have fr or a YAML parser. Start the installed tool's
    interpreter once; only JSON crosses the pipe, never a command or a local path to open.
    """
    import json
    import sys

    for line in sys.stdin:
        try:
            answer = _inventory(json.loads(line))
        except Exception:  # noqa: BLE001 — isolate one untrusted request at the pipe boundary
            answer = {"unreadable": True}
        print(json.dumps(answer), flush=True)

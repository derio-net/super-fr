"""`fr settings` — the repo's feature settings (spec 2026-11-04-repo-feature-settings, R3).

Read-only for the artifact-migration gate (`fr.artifacts.trigger.READ_ONLY_COMMANDS`):
`init --repo` writes `.fr/settings.yaml` without committing it; quiet initialization writes
remote branches. Neither is a registered artifact.
"""

from __future__ import annotations

import json
import os
import shlex
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Any

import typer
from pydantic import BaseModel

from fr.commands.common import resolve_repo_root
from fr.settings import SettingsError, load_settings
from fr.settings.check import check_settings
from fr.settings.load import SETTINGS_PATH

if TYPE_CHECKING:
    from fr.artifacts.paths import ArtifactSpace

settings_app = typer.Typer(
    help="Per-repo feature settings: init, show, paths, check, trust.",
    no_args_is_help=True,
)


def _flatten(model: BaseModel, prefix: str = "") -> dict[str, Any]:
    out: dict[str, Any] = {}
    for name, field in type(model).model_fields.items():
        value = getattr(model, name)
        key = f"{prefix}{field.alias or name}"
        if isinstance(value, BaseModel):
            out.update(_flatten(value, f"{key}."))
        else:
            out[key] = value
    return out


def _at_terminal() -> bool:
    import sys

    return sys.stdin.isatty() and sys.stdout.isatty()


def _ask_environments() -> list[tuple[str, bool]] | None:
    """Spec 2026-12-09-gates-and-queue R36b: fr has no default list of environments, so
    `fr settings init` asks at a terminal (None off one, or when none is named). A name the
    settings model refuses is a `SettingsError` naming it."""
    if not _at_terminal():
        return None
    from fr.settings.model import _env_name

    answer = typer.prompt(
        "Environments a gate is walked in, comma-separated (empty: none yet)",
        default="",
        show_default=False,
    )
    names = [n.strip() for n in answer.split(",") if n.strip()]
    out: list[tuple[str, bool]] = []
    for name in names:
        if names.count(name) > 1:
            raise SettingsError(f"environment {name!r} is named twice: name each once")
        try:
            _env_name(name)
        except ValueError as e:
            raise SettingsError(f"environment {name!r}: {e}") from e
    for name in names:
        out.append((name, typer.confirm(f"Does a gate at {name} hold a final release?", True)))
    return out or None


def _checked_text(placement: str, environments: list[tuple[str, bool]] | None) -> str:
    """The file `fr settings init` writes, refused (`SettingsError`) unless the settings model
    reads it back (p8-r3): nothing is written or pushed that fr itself would refuse."""
    import yaml

    from fr.settings.check import env_names_too_long
    from fr.settings.model import parse_settings
    from fr.settings.render import render_init
    from fr.yamlio import StrictLoader

    text = render_init(placement, environments=environments)
    try:  # strict: YAML keeps the last of two equal keys without a word
        raw = yaml.load(text, Loader=StrictLoader)  # noqa: S506 - a safe loader
    except yaml.YAMLError as e:
        raise SettingsError(f"the answers make a settings file fr refuses: {e}") from e
    settings = parse_settings(raw, source="the answers")
    if too_long := env_names_too_long(settings):
        raise SettingsError(f"environment {too_long[0]!r} is over 29 characters")
    return text


def _refuse(error: Exception) -> typer.Exit:
    typer.echo(str(error), err=True)
    return typer.Exit(2)


@settings_app.command("init")
def init_cmd(
    force: bool = typer.Option(False, "--force", help="Overwrite an existing product file."),
    repo: bool = typer.Option(
        False, "--repo", help="Write `.fr/settings.yaml` in the product checkout instead."
    ),
    quiet: bool = typer.Option(
        False,
        "--quiet",
        help="Switch the repo to the quiet placement: create the orphan `fr-config` branch "
        "with `.fr/settings.yaml` (before fr 9.2 also the old `fr` copy) and push it to "
        "origin (plain push). Refused if origin already has either branch, unless `fr` "
        "alone holds the old switch (then `fr-config` is built from it), or if this clone "
        "has a local one.",
    ),
    stealth: str | None = typer.Option(
        None,
        "--stealth",
        help="Write this target's `<target-dir>/.fr/settings.yaml` on the tracking repo's "
        "`<branch>-config` branch, for <repo>@<branch>: pushed compare-and-swap, or a pull "
        "request when that branch already exists (refused if the file exists). It does not "
        "make the repo stealth: a run chooses stealth (`fr isolation up --stealth`).",
    ),
) -> None:
    """Set up quiet on a fresh origin, or write product settings with --repo.

    Without flags and without an origin, write `.fr/settings.yaml` in the product instead.
    Commit and land a product settings file yourself. To switch an existing repo with fr
    artifacts or configuration, use `fr placement move --to quiet`. Quiet creates
    `fr-config` and `fr` on origin; before fr 9.2, `fr` also holds the old settings copy.

    At a terminal, fr asks for the repo's environments and whether a gate at each holds
    a final release; off one it asks nothing.
    """
    from fr.config import transition
    from fr.placement.stealth import refuse_repo_config
    from fr.settings.initialize import has_origin

    try:
        if sum((repo, quiet, stealth is not None)) > 1:
            raise SettingsError("choose only one of --repo, --quiet, and --stealth")
        root = resolve_repo_root()
        if stealth is not None:
            if force:
                raise SettingsError("--stealth never overwrites a target's file; omit --force")
            typer.echo(init_stealth(root, stealth))
            return

        # Creating fr-config from an old switch is still supported by explicit --quiet.
        with transition.moving():
            refuse_repo_config(
                root,
                "fr settings init --quiet" if quiet else "fr settings init",
                "an `fr` branch on its origin" if quiet else SETTINGS_PATH,
            )
        automatic = not repo and not quiet
        if quiet or (automatic and has_origin(root)):
            if force:
                raise SettingsError("quiet initialization never overwrites a switch; omit --force")
            typer.echo(init_quiet(root, _ask_environments, fresh_only=automatic))
            return
        _init_repo(root, force, no_origin=automatic)
    except SettingsError as e:
        raise _refuse(e) from e


def _init_repo(root: Path, force: bool, *, no_origin: bool) -> None:
    from fr.artifacts.paths import QUIET, outside_repo
    from fr.config.space import repo_config_space, write_settings

    if outside_repo(root) == QUIET:
        raise SettingsError("this repository is already quiet; edit settings on `fr-config`")
    path = root / SETTINGS_PATH
    if os.path.lexists(path) and not force:
        raise SettingsError(f"{SETTINGS_PATH} already exists; pass --force to overwrite it")
    text = _checked_text("repo", _ask_environments())
    write_settings(repo_config_space(root), text, message="")
    if no_origin:
        typer.echo("This repository has no `origin`; initializing in repo placement.")
    typer.echo(f"wrote {path}")


def init_quiet(
    root: Path,
    ask: Callable[[], list[tuple[str, bool]] | None] = lambda: None,
    *,
    fresh_only: bool = False,
) -> str:
    """Create the quiet switch (`render_init("quiet")`): the orphan `fr-config` branch
    holding `.fr/settings.yaml`, then the orphan `fr` branch, before fr 9.2 holding the
    same bytes as its root `settings.yaml`, from 9.2 empty (spec
    2026-11-19-event-driven-a-la-carte R5, R6; 2026-11-28-s1-followups R4), each made with
    plumbing, so the checkout is never touched,
    and pushed with a plain push. With *fresh_only*, the origin's default branch must
    hold no existing fr inputs and neither branch may exist, even for an interrupted
    initialization. *ask* gives the environments, after preflight and before any write."""
    from fr.config import transition
    from fr.config.space import quiet_config_space, write_settings
    from fr.git import GitUnavailableError, git_answer
    from fr.git_policy.templates import fr_message
    from fr.placement.quiet import (
        CONFIG_BRANCH,
        CONFIG_REF,
        QUIET_BRANCH,
        QUIET_REF,
        unreachable,
    )
    from fr.settings.initialize import (
        check_unchanged,
        fresh_origin,
        has_origin,
        publish_fresh,
        setup_steps,
    )
    from fr.settings.render import QUIET_LIMITATION

    fresh = fresh_origin(root) if fresh_only else None
    try:
        if fresh is None and not has_origin(root):
            raise SettingsError(
                "fr settings init --quiet: this repository has no `origin`; quiet keeps the "
                "`fr` and `fr-config` branches on origin, so add one first"
            )
        probe = (
            None
            if fresh_only
            else git_answer(root, "ls-remote", "--exit-code", "origin", QUIET_REF, CONFIG_REF)
        )
        if probe is not None and probe.returncode == 0:
            if _origin_has_only_old_switch(root, probe.stdout):
                with transition.moving():  # a mover on both sides of S1's gate (R3)
                    return _create_from_old_switch(root)
            if _origin_has_only_new_switch(probe.stdout):
                from fr.placement.quiet import finish_refusal, half_written

                if not transition.keeps_old_copy():
                    return _finish_memory_branch(root)
                plan = half_written(root)
                if plan is not None:
                    raise finish_refusal("fr settings init --quiet", plan)
        for ref, name in ((QUIET_REF, QUIET_BRANCH), (CONFIG_REF, CONFIG_BRANCH)):
            local = git_answer(root, "rev-parse", "--verify", "--quiet", ref)
            if local.returncode == 0:
                # p3-r9: the root commit made here is unrelated to any existing local
                # branch, which a worktree would otherwise adopt and push as a second root.
                raise SettingsError(
                    f"fr settings init --quiet: this clone already has a local `{name}` "
                    "branch, which would not be an ancestor or a descendant of the one fr "
                    f"is about to create. Rename or delete it (`git branch -m {name} "
                    f"{name}-old`) and retry"
                )
            if local.returncode != 1 or local.stderr:
                raise SettingsError(f"fr settings init: cannot verify local `{name}`")
    except GitUnavailableError as e:
        raise SettingsError(f"fr settings init --quiet: {e}") from e
    if probe is not None and probe.returncode == 0:
        found = " and ".join(
            f"`{line.split(chr(9), 1)[1].removeprefix('refs/heads/')}`"
            for line in probe.stdout.splitlines()
            if chr(9) in line
        )
        raise SettingsError(
            f"fr settings init --quiet: origin already has {found}; fr never overwrites "
            f"the switch (edit `.fr/settings.yaml` on `{CONFIG_BRANCH}` instead)"
        )
    if probe is not None and probe.returncode != 2:
        raise unreachable(probe.stderr.strip() or "git ls-remote failed", None)
    # fr's own subject goes through the commit templates (R14), like every fr commit.
    message = fr_message(root, "chore(fr): switch this repo to the quiet placement")
    text = _checked_text("quiet", ask())
    if fresh is not None:
        check_unchanged(root, fresh)
    if fresh is not None and not transition.keeps_old_copy():
        published = publish_fresh(root, fresh, text, message)
    else:
        write_settings(quiet_config_space(root), text, message=message)
        commit = git_answer(root, "rev-parse", "--short=12", CONFIG_REF).stdout.strip()
        published = f"the `{CONFIG_BRANCH}` branch ({commit}) and the `{QUIET_BRANCH}` branch"
    result = f"pushed {published} to origin: this repo is now quiet.\n{QUIET_LIMITATION}"
    if fresh is None:
        return (
            f"{result}\nThe policy keys are read from `{CONFIG_BRANCH}`: protect it as you "
            "protect the default branch."
        )
    return "\n".join((result, *setup_steps(root, fresh)))


def _finish_memory_branch(root: Path) -> str:
    """Past S1's gate, origin has `fr-config` but no `fr` (its push was refused after the
    switch landed, review d-r3): push the `fr` branch, which every quiet command needs, and
    touch nothing else. Before the gate this state is a half-written switch, which
    `fr settings sync` finishes instead."""
    from fr.git_policy.templates import fr_message
    from fr.placement.quiet import CONFIG_BRANCH, QUIET_BRANCH, ensure_memory_branch

    message = fr_message(root, "chore(fr): add the fr branch of this quiet repo", of_run=False)
    ensure_memory_branch(root, message)
    return (
        f"origin already has `{CONFIG_BRANCH}`; pushed the missing `{QUIET_BRANCH}` branch: "
        "this repo's quiet switch is complete."
    )


def _origin_has_only_old_switch(root: Path, listing: str) -> bool:
    """*listing* (`ls-remote origin fr fr-config`) names `fr` alone, and that branch, once
    fetched, is a quiet switch: an existing quiet repo whose configuration space is not
    created yet (plan decision p2-create-at-init-and-migration)."""
    from fr.placement.quiet import FETCH_REFSPEC, QUIET_REF, _read_legacy

    heads = {line.split("\t", 1)[1].strip() for line in listing.splitlines() if "\t" in line}
    if heads != {QUIET_REF}:
        return False
    from fr.git import git_answer

    fetched = git_answer(root, "fetch", "--quiet", "--no-tags", "origin", FETCH_REFSPEC)
    if fetched.returncode != 0:
        raise SettingsError(
            f"fr settings init --quiet: cannot fetch origin/fr: {fetched.stderr.strip()}"
        )
    return _read_legacy(root) is not None


def _origin_has_only_new_switch(listing: str) -> bool:
    """*listing* (`ls-remote origin fr fr-config`) names `fr-config` alone: maybe a switch
    whose old copy was never pushed (lens review l-errors-r1; `quiet.half_written` reads
    it)."""
    from fr.placement.quiet import CONFIG_REF

    heads = {line.split("\t", 1)[1].strip() for line in listing.splitlines() if "\t" in line}
    return heads == {CONFIG_REF}


def _create_from_old_switch(root: Path) -> str:
    """Create `fr-config` holding the old switch's bytes (`quiet.ensure_config_branch`)."""
    from fr.config import transition
    from fr.placement.quiet import CONFIG_BRANCH, QUIET_BRANCH, ensure_config_branch

    if not ensure_config_branch(root):
        raise SettingsError(
            f"fr settings init --quiet: origin already has `{CONFIG_BRANCH}`; fr never "
            f"overwrites the switch (edit `.fr/settings.yaml` on `{CONFIG_BRANCH}` instead)"
        )
    return (
        f"created the `{CONFIG_BRANCH}` branch on origin holding the quiet switch from "
        f"origin/{QUIET_BRANCH}:settings.yaml (byte for byte): this repo's configuration "
        "space now exists. "
        + (
            "The old file stays, in step, for older fr (R6)."
            if transition.keeps_old_copy()
            else "The old file is left as it is; this fr no longer reads it."
        )
    )


def init_stealth(root: Path, text: str) -> str:
    """Write the target's settings (from `render_init("stealth")`): `<target-dir>/.fr/
    settings.yaml` on the tracking repo's `<branch>-config`, then, before fr 9.2 only, the
    same bytes as `<target-dir>/settings.yaml` on `<branch>` (R5, R6, R24; spec
    2026-11-28-s1-followups R4), each pushed compare-and-swap. Refuses an unreachable
    tracking repo or a missing branch before writing, and a file that is already at either
    path."""
    from fr.config.space import stealth_config_space, write_settings
    from fr.git_policy.templates import fr_message
    from fr.placement import stealth
    from fr.settings.render import render_init

    ref = stealth.parse_ref(text)
    stealth.check_reachable(ref, root)
    # R24 privacy, before the tracking worktree is cloned or anything is pushed (the
    # push seam holds the same guard again).
    target_remote = stealth.origin_url(root)
    stealth.check_privacy(ref, target_remote, target_root=root)
    target = stealth.target_dir(root)
    stealth.ensure_worktree(root, ref)
    cref = stealth.config_ref(ref)
    if stealth._remote_has(cref, root):
        stealth.ensure_worktree(root, cref)
    from fr.config import transition

    new, old = stealth.target_settings_texts(root, ref, target)
    if new is not None and old is None and transition.keeps_old_copy():
        # lens review l-errors-r1: an earlier init pushed the configuration branch and
        # stopped before the old file; `fr settings sync` (in a stealth workspace) lands it
        from fr.placement.quiet import SYNC_COMMAND

        raise SettingsError(
            f"fr settings init --stealth: {cref.shown} holds {target}/{stealth.TARGET_SETTINGS} "
            f"but {ref.shown} has no {target}/{stealth.LEGACY_TARGET_SETTINGS}: an earlier "
            "write stopped before the old file, which an older fr reads. Finish it from a "
            f"stealth workspace: `fr isolation up --stealth {stealth.command_ref(ref.text)} "
            "--branch <branch>`, "
            f"then `{SYNC_COMMAND}` to preview it and `{SYNC_COMMAND} --yes --expect <tip>`"
        )
    if new is not None:
        raise SettingsError(
            f"fr settings init --stealth: {cref.shown} already holds {target}/"
            f"{stealth.TARGET_SETTINGS}; fr never overwrites it (edit it there instead)"
        )
    message = fr_message(root, f"chore(fr): stealth settings for {target}")
    space = stealth_config_space(root, ref.text, target)
    if old is not None:
        # An existing target (plan decision p2-create-at-init-and-migration): its space
        # is created here, holding the old file's bytes; the old file stays in step (R6).
        url = write_settings(space, old, message=message)
        if url is not None:
            return f"opened {url}: it adds {target}/{stealth.TARGET_SETTINGS} to {cref.shown}"
        stays = (
            "the old file stays, in step, for older fr (R6)"
            if transition.keeps_old_copy()
            else "the old file is left as it is; this fr no longer reads it"
        )
        return (
            f"moved {target}/{stealth.LEGACY_TARGET_SETTINGS} on {ref.shown} to {target}/"
            f"{stealth.TARGET_SETTINGS} on {cref.shown} (byte for byte); {stays}"
        )
    url = write_settings(space, render_init("stealth"), message=message)
    if url is not None:
        return f"opened {url}: it adds {target}/{stealth.TARGET_SETTINGS} to {cref.shown}"
    also = (
        f" and {target}/{stealth.LEGACY_TARGET_SETTINGS} to {ref.shown}"
        if transition.keeps_old_copy()
        else ""
    )
    return (
        f"pushed {target}/{stealth.TARGET_SETTINGS} to {cref.shown}{also}: start a run with "
        f"`fr isolation up --stealth {stealth.command_ref(ref.text)}` (stealth is chosen per run)"
    )


@settings_app.command("trust")
def trust_cmd(
    grant: bool = typer.Option(False, "--grant", help="Authorize exactly the reviewed commit."),
    expect: str | None = typer.Option(None, "--expect", help="Full fr-config SHA, with --grant."),
    revoke: bool = typer.Option(False, "--revoke", help="Remove this user's grant offline."),
) -> None:
    """Inspect or manage the github.com owner's local grant for quiet configuration."""
    from fr.config.trust import manage

    try:
        if (grant and revoke) or grant != (expect is not None):
            raise SettingsError(
                "use `fr settings trust`, `--grant --expect <full SHA>` or `--revoke`"
            )
        typer.echo(manage(resolve_repo_root(), expect=expect, revoke=revoke))
    except SettingsError as exc:
        raise _refuse(exc) from exc


@settings_app.command("show")
def show_cmd(
    as_json: bool = typer.Option(False, "--json", help="Print {key: {value, source}}."),
) -> None:
    """Print the effective settings and each key's source."""
    try:
        eff = load_settings(resolve_repo_root())
    except SettingsError as e:
        raise _refuse(e) from e
    values = _flatten(eff.settings)
    if as_json:
        typer.echo(
            json.dumps({k: {"value": v, "source": eff.sources[k]} for k, v in values.items()})
        )
        return
    width = max(len(k) for k in values)
    typer.echo(f"{'key'.ljust(width)}  {'value'.ljust(8)}  source")
    for key, value in values.items():
        typer.echo(f"{key.ljust(width)}  {str(value).ljust(8)}  {eff.sources[key]}")
    typer.echo(f"policy source: {eff.source} ({eff.ref or 'none'})")
    typer.echo(f"({eff.ref_note})")
    if eff.pending_edit:
        typer.echo(f"note: {eff.pending_edit}")


def _toplevel() -> Path | None:
    """The repo the paths are asked for, or None outside a git repo (hooks call
    `paths` everywhere). `$FR_REPO_ROOT` wins, as in `resolve_repo_root`."""
    from fr.git import GitUnavailableError, git_answer

    override = os.environ.get("FR_REPO_ROOT")
    if override:
        return Path(override).resolve()
    try:
        done = git_answer(Path.cwd(), "rev-parse", "--show-toplevel")
    except GitUnavailableError:
        return None
    top = done.stdout.strip()
    return Path(top).resolve() if done.returncode == 0 and top else None


def paths_answers(
    toplevel: Path | None, *, refuse: bool = True, notes: list[str] | None = None
) -> dict[str, str]:
    """The resolver's answers as `FR_*` variables: the placement, its root, the feature,
    whether S1's transition has ended, then one per `fr.artifacts.paths.KIND_DIRS` entry.
    `FR_PLACEMENT=none` alone outside a git repo. Raises `SettingsError` for a placement
    this fr cannot serve.

    A read, so it writes nothing (gh#2056): the space is only computed (no fr worktree, branch
    or feature is created, nothing is moved, synced or pushed). A branch whose feature is not
    there yet gets its per-feature answers empty, and *notes* gets a line naming the command
    that creates it. *refuse*: raise when the placement refuses this checkout (`--no-create`, the
    hooks' form, answers the configuration alone instead)."""
    from fr.artifacts.layout import layout_of
    from fr.artifacts.paths import KIND_DIRS, REPO, shell_name, space_for
    from fr.config import transition

    if toplevel is None:
        return {"FR_PLACEMENT": "none"}
    space = space_for(toplevel, create=False)
    out = {
        "FR_PLACEMENT": space.placement,
        "FR_ARTIFACT_ROOT": str(space.root),
        "FR_FEATURE": space.feature or "",
        # Whether S1's transition has ended (spec 2026-11-28-s1-followups R7): the shell
        # readers (`validate-plans.sh`) take R1's answer from here.
        "FR_OLD_PATHS_ENDED": "1" if transition.refusing() else "0",
    }
    # The configuration kinds name the configuration space under every placement (S1 R9).
    if space.placement == REPO:
        layout = layout_of(space, toplevel)
        return out | {shell_name(kind): str(layout.path(kind)) for kind in KIND_DIRS}
    return out | _clean_answers(toplevel, space, refuse=refuse, notes=notes)


_CLEAN_DIRS = ("plan", "run", "journal-debug")
"""The kinds that have a directory of their own in a feature of the clean layout. The others
(`FR_SPECS_DIR`, the archive ones) name a directory that is not there, so they are omitted."""


def _clean_answers(
    toplevel: Path, space: ArtifactSpace, *, refuse: bool, notes: list[str] | None
) -> dict[str, str]:
    """What `paths_answers` adds under quiet and stealth (spec 2026-12-12-fr-branch-layout B).
    The feature's paths are named only once it is there (a valid `feature.yaml`): its directory
    is made by the command that starts work (`fr run start`), never here. The default
    branch and a detached checkout write no feature, and on a branch in the old layout there
    is none to name: nothing but the configuration is answered then."""
    from fr.artifacts.clean_layout import CleanLayout
    from fr.artifacts.layout import layout_of
    from fr.artifacts.paths import CONFIG_KINDS, config_kind_path, shell_name
    from fr.placement.own import writes_none

    out = {shell_name(kind): str(config_kind_path(toplevel, kind)) for kind in CONFIG_KINDS}
    if refuse and space.refused is not None:
        space.usable()
    if space.refused is not None:
        return out | {"FR_FEATURE": ""}
    layout = layout_of(space, toplevel)
    out[shell_name("epic")] = str(layout.epic_root)
    if space.feature is None or writes_none(toplevel):
        return out | {"FR_FEATURE": ""}
    fid = space.feature
    keys = ("FR_FEATURE", "FR_FEATURE_DIR", "FR_SPEC_FILE", *(shell_name(k) for k in _CLEAN_DIRS))
    entry = layout.index.entries.get(fid) if isinstance(layout, CleanLayout) else None
    if entry is None or entry.file is None:
        # t8-5: no path is named for a feature that is not there: a file written there by hand
        # would make a directory no feature owns, which wedges the next fr write on the host,
        # or would sit beside the feature `fr run start` then makes under another name.
        if notes is not None:
            notes.append(_not_started(toplevel))
        return out | dict.fromkeys(keys, "")
    out["FR_FEATURE"] = fid
    out["FR_FEATURE_DIR"] = str(layout.emitted("", feature=fid))
    out["FR_SPEC_FILE"] = str(layout.path("spec", fid))
    out |= {shell_name(k): str(layout.path(k, feature=fid)) for k in _CLEAN_DIRS}
    return out


def _not_started(toplevel: Path) -> str:
    """The note for a branch whose feature is not there yet (gh#2056, t8-5): its per-feature
    answers are empty, and the command that makes the feature. A shell comment, so a caller
    that evaluates stdout and stderr together runs nothing of it."""
    from fr.placement.quiet import branch_of

    branch = branch_of(toplevel) or "<branch>"
    return (
        f"# fr settings paths: {branch!r} has no feature on the placement branch yet, so its "
        "per-feature answers (FR_FEATURE, FR_FEATURE_DIR, FR_SPEC_FILE and the plan, run and "
        "debug directories) are empty, and nothing was created. "
        f"`fr run start <workflow> --branch {branch}` creates the feature (and the fr worktree "
        "where there is none): run it, then ask again before writing a file there"
    )


PATHS_REFUSAL_PREFIX = "fr settings paths: refused: "
"""The first bytes of `paths`' stderr when fr refuses the placement (exit 2). A caller that
goes on after any other failure (`validate-plans.sh`, review pr1431-r7: the `repo` literals,
or no product plans once a configuration branch was fetched, gh#2071) keys on it: exit 2
alone is also a usage error or a binary-identity refusal."""


@settings_app.command("paths")
def paths_cmd(
    shell: bool = typer.Option(False, "--shell", help="Print shell-quoted FR_*=… lines."),
    as_json: bool = typer.Option(False, "--json", help="Print the same keys as one object."),
    no_create: bool = typer.Option(
        False,
        "--no-create",
        help="What hooks and plugins call: answer the configuration alone, exit 0, where the "
        "placement refuses this checkout (no command here creates anything).",
    ),
) -> None:
    """Print the artifact path resolver's answers, for hooks and plugins (R1, R3)."""
    if shell == as_json:
        typer.echo("pass exactly one of --shell or --json", err=True)
        raise typer.Exit(2)
    notes: list[str] = []
    try:
        answers = paths_answers(
            _toplevel(), refuse=not no_create, notes=None if no_create else notes
        )
    except SettingsError as e:
        typer.echo(f"{PATHS_REFUSAL_PREFIX}{e}", err=True)
        raise typer.Exit(2) from e
    for note in notes:
        typer.echo(note, err=True)
    if as_json:
        typer.echo(json.dumps(answers))
        return
    for key, value in answers.items():
        typer.echo(f"{key}={shlex.quote(value)}")


def _sync_placement(root: Path) -> str | None:
    """The placement `sync` works under. The usual reader refuses while the two copies
    differ, which is exactly the state `sync` exists for: a stealth marker answers first,
    then quiet whenever origin has both switches (whatever they say)."""
    from fr.artifacts.paths import outside_repo
    from fr.placement import quiet, stealth

    if stealth.marker_tracking(root) is not None:
        return "stealth"
    new, old = quiet.switch_texts(root)
    if new is not None and old is not None:
        return "quiet"
    if new is not None and quiet.parse_switch_text(new[1]) is not None:
        return "quiet"  # the old copy is absent: `sync` offers to land it (l-errors-r1)
    return outside_repo(root)


def _protected_tip(root: Path, placement: str) -> str:
    """`--yes` without `--expect` (plan discovery p2-phase3-sync-needs-protection): the
    configuration branch's tip, when the forge's rules for it require a pull request with an
    approving review a later push cannot keep and block force-pushes and deletion (what fr
    checked; it cannot see
    bypass actors, `protection.BYPASS_LIMIT`); otherwise the refusal naming the preview (spec
    R6, R7)."""
    from fr.config.protection import BYPASS_LIMIT, ProtectionReadError, require_protected
    from fr.config.space import quiet_config_space, stealth_config_space
    from fr.placement import quiet, stealth

    if placement == "quiet":
        space = quiet_config_space(root)
    else:
        found = stealth.marker_tracking(root)
        assert found is not None
        ref, target = found
        space = stealth_config_space(root, ref.text, target)
    try:
        require_protected(space, None, "bring the old settings copy in step without `--expect`")
    except ProtectionReadError as e:  # lens review l-errors-r9: the remedy needs no rules read
        raise ProtectionReadError(
            f"{e}. Run `{quiet.SYNC_COMMAND}` to preview the change, then "
            f"`{quiet.SYNC_COMMAND} --yes --expect <tip>`"
        ) from e
    except SettingsError as e:
        raise SettingsError(
            f"{e}. Run `{quiet.SYNC_COMMAND}` to preview the change, then "
            f"`{quiet.SYNC_COMMAND} --yes --expect <tip>`"
        ) from e
    if placement == "quiet":
        tip = quiet.sync_plan(root).tip
    else:
        tip = stealth.sync_plan_target(root, ref, target).tip
    typer.echo(
        "the forge's rules for the configuration branch require an approved pull request and "
        f"block force-pushes and deletion ({BYPASS_LIMIT}): writing from its tip {tip}"
    )
    return str(tip)


@settings_app.command("sync")
def sync_cmd(
    yes: bool = typer.Option(
        False, "--yes", help="Write the old settings copy (otherwise only preview)."
    ),
    expect: str | None = typer.Option(
        None, "--expect", help="With --yes: the configuration branch tip the preview showed."
    ),
) -> None:
    """Bring the old settings copy in step after a reviewed change (retired in fr 9.2).

    Before fr 9.2 it previews, and with `--yes` writes, the old copy S1 keeps in step (spec
    2026-11-19 R6). Past the end of S1's transition fr keeps no old copy, so it refuses
    (exit 2); it stays listed, with this help line on both sides of the gate, so the
    generated CLI tree does not move with the version (spec 2026-11-28-s1-followups R5)."""
    from fr.config import transition

    if transition.refusing():
        typer.echo(
            "fr settings sync: this fr no longer keeps an old settings copy, so there is "
            "nothing to sync (retired in fr 9.2)",
            err=True,
        )
        raise typer.Exit(2)
    root = resolve_repo_root()
    try:
        placement = _sync_placement(root)
        if yes and expect is None and placement in ("quiet", "stealth"):
            expect = _protected_tip(root, placement)
        if placement == "quiet":
            from fr.placement import quiet

            plan = quiet.sync_legacy(root, expect=expect) if yes else quiet.sync_plan(root)
        elif placement == "stealth":
            from fr.placement import stealth

            found = stealth.marker_tracking(root)
            assert found is not None
            ref, target = found
            plan = (
                stealth.sync_legacy_target(root, ref, target, expect=expect)
                if yes
                else stealth.sync_plan_target(root, ref, target)
            )
        else:
            typer.echo("placement repo: there is no old settings copy to keep in step")
            return
    except SettingsError as e:
        raise _refuse(e) from e
    typer.echo(f"configuration branch: {plan.new_at}")
    typer.echo(f"old copy:             {plan.old_at}")
    if plan.tip:
        typer.echo(f"tip:                  {plan.tip} (settings blob {plan.blob or 'none'})")
    if plan.state == "in-step":
        typer.echo("in step: nothing to do")
        return
    if plan.state == "none":
        typer.echo("one of the two is absent: nothing to sync (fr reads the one there, R13)")
        return
    if plan.state == "mismatch":  # only the preview gets here; --yes refuses above
        typer.echo(
            "neither matches the other at any earlier version: edit them by hand to the same "
            "bytes (the configuration branch through a pull request)",
            err=True,
        )
        raise typer.Exit(2)
    if plan.state == "absent":
        typer.echo(
            "the old copy is absent (a write stopped before it); fr can write it from the "
            "configuration branch's tip. Its commits (first parent, newest first; the label "
            "is information, not a review: check the shas):"
        )
    else:
        typer.echo(
            "the configuration branch moved since the old copy's version (first parent, "
            "newest first; the label is information, not a review: check the shas):"
        )
    if plan.unlabelled:
        typer.echo(f"warning: {plan.unlabelled}", err=True)
    for sha, second, subject, merged in plan.commits:
        how = (
            "label unknown"
            if plan.unlabelled
            else "merge of fr-config-change/ (its tip is the second parent)"
            if merged
            else "NOT a merge of a fr-config-change/* branch"
            if second
            else "NOT a merge (a direct commit or a fast-forward)"
        )
        typer.echo(f"  {sha}  second parent {second or 'none'}  {how}  {subject}")
    if yes:
        typer.echo("wrote the old copy: the two are in step")
    else:
        typer.echo(
            "review the commits above, then run "
            f"`fr settings sync --yes --expect {plan.tip}` to write the old copy"
        )


@settings_app.command("check")
def check_cmd() -> None:
    """Validate the settings: schema, servable placement, coherence."""
    try:
        problems = check_settings(resolve_repo_root())
    except SettingsError as e:
        raise _refuse(e) from e
    if problems:
        for problem in problems:
            typer.echo(f"{problem.id}: {problem.message}", err=True)
        raise typer.Exit(2)
    from fr.config.protection import setup_notice

    notice = setup_notice(resolve_repo_root())
    if notice:
        typer.echo(notice, err=True)
    typer.echo("settings ok")

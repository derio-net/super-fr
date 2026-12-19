"""Preflight and setup guidance for automatic quiet initialization."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from fnmatch import fnmatchcase
from functools import cache
from pathlib import Path

from fr._hosts import forge_cause
from fr.git import GitUnavailableError, git_answer
from fr.settings import SettingsError
from fr.settings.load import SETTINGS_PATH

_MOVE = "use `fr placement move --to quiet` to carry existing fr inputs"


def has_origin(root: Path) -> bool:
    """Only a missing origin allows the no-origin fallback, not a failed Git read."""
    try:
        found = git_answer(root, "config", "--get", "remote.origin.url")
    except GitUnavailableError as e:
        raise SettingsError(f"fr settings init: cannot check for origin: {e}") from e
    if found.returncode == 1:
        return False
    if found.returncode != 0 or not found.stdout.strip():
        raise SettingsError("fr settings init: cannot read the configured origin URL")
    return True


@dataclass(frozen=True)
class _Default:
    ref: str
    tip: str


@dataclass(frozen=True)
class FreshOrigin:
    default: _Default
    app_workflow_present: bool
    url: str
    """The one URL origin fetches from and pushes to: every later read and write uses it."""


def _push_target(root: Path) -> str:
    """Origin's single URL. A split or multiple push destination is refused: fr would
    inspect one repository and write the switch to another."""

    def urls(*flags: str) -> list[str]:
        try:
            found = git_answer(root, "remote", "get-url", *flags, "--all", "origin")
        except (GitUnavailableError, UnicodeError) as e:
            raise SettingsError(f"fr settings init: cannot read origin's URL: {e}") from e
        if found.returncode != 0:
            raise SettingsError("fr settings init: cannot read origin's URL")
        return [u for u in found.stdout.splitlines() if u.strip()]

    fetch, push = urls(), urls("--push")
    if len(fetch) != 1 or push != fetch:
        # A `pushurl`, a second URL or a `pushInsteadOf` rewrite: fr would inspect one
        # repository and write the switch to another, which it cannot prove are the same.
        raise SettingsError(
            "fr settings init: origin pushes somewhere other than the one URL it fetches "
            "from (a pushurl, a second URL, or a pushInsteadOf rewrite); no switch was "
            "written. Give origin one URL for both, or choose explicitly: "
            "`fr settings init --quiet` (quiet) or `fr settings init --repo` (repo placement)"
        )
    return fetch[0]


def _refuse_local_branches(root: Path) -> None:
    from fr.placement.quiet import CONFIG_BRANCH, CONFIG_REF, QUIET_BRANCH, QUIET_REF

    for ref, name in ((QUIET_REF, QUIET_BRANCH), (CONFIG_REF, CONFIG_BRANCH)):
        try:
            local = git_answer(root, "rev-parse", "--verify", "--quiet", ref)
        except GitUnavailableError as e:
            raise SettingsError(f"fr settings init: cannot verify local `{name}`: {e}") from e
        if local.returncode == 0:
            raise SettingsError(
                f"fr settings init: this clone has a local `{name}` branch; rename or delete "
                f"it (`git branch -m {name} {name}-old`) and retry; no switch was written"
            )
        if local.returncode != 1 or local.stderr:
            raise SettingsError(f"fr settings init: cannot verify local `{name}`")


def _fresh_default(root: Path, url: str) -> _Default:
    from fr.placement.quiet import CONFIG_REF, QUIET_REF

    def unreadable() -> SettingsError:
        return SettingsError(
            "fr settings init: cannot read origin's default branch; no switch was written"
        )

    try:
        refs = git_answer(root, "ls-remote", "--symref", url, "HEAD", QUIET_REF, CONFIG_REF)
    except (GitUnavailableError, UnicodeError) as e:
        raise unreadable() from e
    if refs.returncode != 0:
        raise unreadable()
    branch = tip = ""
    existing: list[str] = []
    for line in refs.stdout.splitlines():
        value, _, name = line.partition("\t")
        if name in (CONFIG_REF, QUIET_REF):
            existing.append(name.removeprefix("refs/heads/"))
        elif name == "HEAD":
            if value.startswith("ref: refs/heads/"):
                branch = value.removeprefix("ref: ")
            elif re.fullmatch(r"(?:[0-9a-f]{40}|[0-9a-f]{64})", value):
                tip = value
    if existing:
        raise SettingsError(
            f"fr settings init: origin already has {', '.join(existing)}; no switch was written. "
            f"Inspect those branches or {_MOVE}"
        )
    if branch and not tip:
        raise SettingsError(
            "fr settings init: origin's default branch has no commits yet; no switch was "
            "written. Push the default branch first, or use `fr settings init --repo`"
        )
    if not branch or not tip:
        if not refs.stdout.strip():
            raise SettingsError(
                "fr settings init: origin has no commits yet; no switch was written. Push "
                "the default branch first, or use `fr settings init --repo`"
            )
        raise unreadable()
    return _Default(branch, tip)


def _refuse_product_settings(root: Path) -> None:
    if os.path.lexists(root / SETTINGS_PATH):
        raise SettingsError(
            f"fr settings init: {SETTINGS_PATH} already exists in this checkout; {_MOVE}"
        )


@cache
def _legacy_inputs() -> tuple[str, ...]:
    from fr.config.migrate import all_moved

    return tuple(m.old for m in all_moved() if m.across)


def default_input(path: str) -> bool:
    """A default-branch file requiring a move, rather than a fresh quiet switch."""
    from fr.artifacts.paths import placement_bound
    from fr.config.migrate import quiet_carries
    from fr.config.space import SPACE_DIR

    config = f"{SPACE_DIR}/"
    return (
        path == SETTINGS_PATH
        or placement_bound(path)
        or (path.startswith(config) and quiet_carries(path.removeprefix(config)))
        or any(fnmatchcase(path, old) for old in _legacy_inputs())
    )


def fresh_origin(root: Path) -> FreshOrigin:
    """Inspect the advertised commit, not the current or remote-tracking checkout."""
    from fr.artifacts.paths import OWNED_TREES
    from fr.config.app import WORKFLOW_PATH
    from fr.config.space import SPACE_DIR

    _refuse_product_settings(root)
    url = _push_target(root)
    default = _fresh_default(root, url)
    scope = [
        *OWNED_TREES,
        SPACE_DIR,
        WORKFLOW_PATH,
        *(p.split("/*", 1)[0] for p in _legacy_inputs()),
    ]
    try:
        # Replace refs are private to the checkout; they cannot describe origin's tree.
        found = git_answer(
            root, "--no-replace-objects", "cat-file", "-e", f"{default.tip}^{{commit}}"
        )
        if found.returncode != 0:
            # Fetch just the pinned object: do not update remote-tracking refs or FETCH_HEAD.
            fetched = git_answer(
                root,
                "fetch", "--quiet", "--no-tags", "--no-write-fetch-head", "--refmap=",
                url, default.tip,
            )  # fmt: skip
            if fetched.returncode != 0:
                raise SettingsError(f"fr settings init: cannot fetch origin's {default.ref}")
        tree = git_answer(
            root,
            "--no-replace-objects", "ls-tree", "-r", "--name-only", "-z", default.tip, "--", *scope,
        )  # fmt: skip
    except (GitUnavailableError, UnicodeError) as e:
        raise SettingsError(f"fr settings init: cannot read origin's {default.ref}: {e}") from e
    if tree.returncode != 0:
        raise SettingsError(f"fr settings init: cannot read the tree of origin's {default.ref}")
    has_workflow = False
    for path in tree.stdout.split("\0"):
        if default_input(path):
            raise SettingsError(f"fr settings init: origin's {default.ref} holds {path}; {_MOVE}")
        has_workflow |= path == WORKFLOW_PATH
    return FreshOrigin(default, has_workflow, url)


def check_unchanged(root: Path, fresh: FreshOrigin) -> None:
    """Do not switch on a stale preflight if the repo changed during the prompt."""
    _refuse_product_settings(root)
    if _push_target(root) != fresh.url:
        raise SettingsError("fr settings init: origin's URL changed; retry initialization")
    _refuse_local_branches(root)
    if _fresh_default(root, fresh.url) != fresh.default:
        raise SettingsError("fr settings init: origin's default branch moved; retry initialization")


def publish_fresh(root: Path, fresh: FreshOrigin, text: str, message: str) -> str:
    """Create `fr-config` (the settings) and `fr` (its README) as orphan commits and push
    both in ONE atomic push to the inspected URL: origin gets both or neither, so a
    refused push never strands a live switch. Verified on origin before the tracking refs
    move; nothing is ever forced. Returns both branches with their commits, for the report."""
    from fr.artifacts import paths
    from fr.placement.quiet import (
        _CACHE,
        CONFIG_BRANCH,
        CONFIG_REF,
        QUIET_BRANCH,
        QUIET_REF,
        _default_network,
        _orphan_commit,
    )
    from fr.placement.readme import README_TEXT

    commits = {
        CONFIG_REF: _orphan_commit(root, {paths.SWITCH_SETTINGS: text}, message),
        QUIET_REF: _orphan_commit(root, {paths.README_FILE: README_TEXT}, message),
    }
    made: list[str] = []

    def update(*args: str) -> bool:
        try:
            return git_answer(root, "update-ref", *args).returncode == 0
        except GitUnavailableError:
            return False

    def undo() -> str:
        left = [ref for ref in made if not update("-d", ref, commits[ref])]
        if not left:
            return ""
        return f"; could not remove local {', '.join(left)}; inspect before retrying"

    for ref, sha in commits.items():
        # an expected old value of zeros refuses a branch created since the check
        if not update(ref, sha, "0" * 40):
            warning = undo()
            if warning:
                raise SettingsError(f"fr settings init: cannot create local `{ref}`{warning}")
            _refuse_local_branches(root)
            raise SettingsError(f"fr settings init: cannot create local `{ref}`")
        made.append(ref)
    net = _default_network(root)
    # Push the constructed commits themselves, so no local writer can change what lands.
    refspecs = [f"{sha}:{ref}" for ref, sha in commits.items()]
    pushed = net(["git", "push", "--atomic", "--quiet", fresh.url, *refspecs])
    # A failed push may still have landed (a lost reply, a timeout): only origin's own
    # answer says which, and only an answer naming neither branch is a refusal.
    listed = net(["git", "ls-remote", fresh.url, *commits])
    found = {
        name: sha for sha, _, name in (line.partition("\t") for line in listed.stdout.splitlines())
    }
    why = (pushed.stderr or pushed.stdout or "git push failed").strip()
    if listed.returncode == 0 and found == commits:
        pass  # landed, whatever the push reported
    elif pushed.returncode != 0 and listed.returncode == 0 and not found:
        raise SettingsError(
            f"fr settings init: origin refused `{CONFIG_BRANCH}` and `{QUIET_BRANCH}` "
            f"together, so neither was created and nothing was forced: {why}{undo()}"
        )
    elif listed.returncode == 0 and found:
        raise SettingsError(
            f"fr settings init: origin now holds `{CONFIG_BRANCH}`/`{QUIET_BRANCH}` commits "
            f"other than the ones fr built; nothing was overwritten. Inspect them with "
            f"`git ls-remote origin {CONFIG_BRANCH} {QUIET_BRANCH}` before anything else{undo()}"
        )
    else:
        # Unknown: keep the local branches, which hold what fr tried to publish.
        raise SettingsError(
            f"fr settings init: cannot tell whether origin took `{CONFIG_BRANCH}` "
            f"({commits[CONFIG_REF][:12]}) and `{QUIET_BRANCH}` ({commits[QUIET_REF][:12]}) "
            f"({why}). Check `git ls-remote origin {CONFIG_BRANCH} {QUIET_BRANCH}`: if both "
            f"name these commits the switch is live, run `git fetch origin`; if neither "
            f"exists, delete the local branches and retry"
        )
    tracking = {paths.SWITCH_REF: commits[CONFIG_REF], paths.MEMORY_REF: commits[QUIET_REF]}
    stale = [ref for ref, sha in tracking.items() if not update(ref, sha)]
    _CACHE.clear()
    if stale:
        raise SettingsError(
            "fr settings init: both branches are live on origin; this repo is now quiet. "
            f"Could not update local tracking refs {', '.join(stale)}; run `git fetch origin`."
        )
    config, memory = commits[CONFIG_REF][:12], commits[QUIET_REF][:12]
    return f"`{CONFIG_BRANCH}` ({config}) and `{QUIET_BRANCH}` ({memory})"


def setup_steps(root: Path, fresh: FreshOrigin) -> list[str]:
    """What the published switch still needs. It runs after a push that cannot be undone,
    so a failure to discover the setup is reported as unknown, never raised."""
    try:
        return _setup_steps(root, fresh)
    except Exception as e:  # noqa: BLE001 - the switch is already published
        from fr.placement.quiet import CONFIG_BRANCH

        return [
            f"Could not verify the {CONFIG_BRANCH} rule or the optional configuration app "
            f"({forge_cause(e)}); check them with `scripts/setup-config-app.sh "
            "<owner>/<repo> --check` once `gh` can reach the forge."
        ]


def _setup_steps(root: Path, fresh: FreshOrigin) -> list[str]:
    from fr._hosts import origin_slug
    from fr.config.app import app_status
    from fr.config.protection import Enforced, ProtectionReadError, branch_protection
    from fr.forgeapi import ForgeApiError
    from fr.hostclient import client_for
    from fr.placement.quiet import CONFIG_BRANCH
    from fr.placement.stealth import is_local

    rule: bool | None = None
    why = ""
    app: bool | None = None
    repo = None if is_local(fresh.url) else origin_slug(root)
    if repo is None:
        # A local path or file URL names no forge repository: ask no forge, name no path.
        return [
            f"origin is not a forge repository fr can name: protect `{CONFIG_BRANCH}` where "
            "it is hosted."
        ]
    try:
        client = client_for(root)
    except (ForgeApiError, SettingsError) as e:
        why = forge_cause(e)
    else:
        try:
            answer = branch_protection(client, repo, CONFIG_BRANCH)
        except ProtectionReadError as e:
            why = forge_cause(e)
        else:
            if isinstance(answer, Enforced):
                rule = True
            else:
                rule, why = False if answer.verified else None, answer.reason
        app = app_status(client, repo, workflow_present=fresh.app_workflow_present)
    command = f"scripts/setup-config-app.sh {repo}"
    out: list[str] = []
    if rule is False:
        out.append(
            f"fr-config rule missing ({why}): review and protect the branch with "
            f"`{command} --rules-only`."
        )
    elif rule is None:
        out.append(
            f"Could not verify the fr-config rule ({why}); on GitHub use "
            f"`{command} --check --rules-only`."
        )
    if app is False:
        out.append(
            f"Optional configuration app missing: if wanted, set it up with "
            f"`{command} --key <app>.pem`."
        )
    elif app is None:
        out.append(
            f"Could not verify the optional configuration app; on GitHub use `{command} --check`."
        )
    return out

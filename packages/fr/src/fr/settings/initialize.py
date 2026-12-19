"""Preflight and setup guidance for automatic quiet initialization."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from fnmatch import fnmatchcase
from pathlib import Path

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


def _fresh_default(root: Path) -> _Default:
    from fr.placement.quiet import CONFIG_REF, QUIET_REF

    def unreadable() -> SettingsError:
        return SettingsError(
            "fr settings init: cannot read origin's default branch; no switch was written"
        )

    try:
        refs = git_answer(root, "ls-remote", "--symref", "origin", "HEAD", QUIET_REF, CONFIG_REF)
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
    if not branch or not tip:
        raise unreadable()
    return _Default(branch, tip)


def _refuse_product_settings(root: Path) -> None:
    if os.path.lexists(root / SETTINGS_PATH):
        raise SettingsError(
            f"fr settings init: {SETTINGS_PATH} already exists in this checkout; {_MOVE}"
        )


def fresh_origin(root: Path) -> FreshOrigin:
    """Inspect the advertised commit, not the current or remote-tracking checkout."""
    from fr.artifacts.paths import OWNED_TREES, placement_bound
    from fr.config.app import WORKFLOW_PATH
    from fr.config.migrate import all_moved, quiet_carries
    from fr.config.space import SPACE_DIR

    _refuse_product_settings(root)
    default = _fresh_default(root)
    legacy = tuple(m.old for m in all_moved() if m.across)
    scope = [*OWNED_TREES, SPACE_DIR, WORKFLOW_PATH, *(p.split("/*", 1)[0] for p in legacy)]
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
                "origin", default.tip,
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
    config = f"{SPACE_DIR}/"
    for path in tree.stdout.split("\0"):
        if (
            path == SETTINGS_PATH
            or placement_bound(path)
            or (path.startswith(config) and quiet_carries(path.removeprefix(config)))
            or any(fnmatchcase(path, old) for old in legacy)
        ):
            raise SettingsError(f"fr settings init: origin's {default.ref} holds {path}; {_MOVE}")
        has_workflow |= path == WORKFLOW_PATH
    return FreshOrigin(default, has_workflow)


def check_unchanged(root: Path, fresh: FreshOrigin) -> None:
    """Do not switch on a stale preflight if the repo changed during the prompt."""
    _refuse_product_settings(root)
    if _fresh_default(root) != fresh.default:
        raise SettingsError("fr settings init: origin's default branch moved; retry initialization")


def setup_steps(root: Path, fresh: FreshOrigin) -> list[str]:
    from fr._hosts import origin_slug
    from fr.config.app import app_status
    from fr.config.protection import Enforced, ProtectionReadError, branch_protection
    from fr.forgeapi import ForgeApiError
    from fr.hostclient import client_for
    from fr.placement.quiet import CONFIG_BRANCH

    rule: bool | None = None
    app: bool | None = None
    repo = origin_slug(root)
    if repo is not None:
        try:
            client = client_for(root)
        except ForgeApiError, SettingsError:
            pass
        else:
            try:
                answer = branch_protection(client, repo, CONFIG_BRANCH)
            except ProtectionReadError:
                pass
            else:
                if isinstance(answer, Enforced):
                    rule = True
                elif answer.verified:
                    rule = False
            app = app_status(client, repo, workflow_present=fresh.app_workflow_present)
    command = f"scripts/setup-config-app.sh {repo or '<owner>/<repo>'}"
    out: list[str] = []
    if rule is False:
        out.append(f"fr-config rule missing: review and protect the branch with `{command}`.")
    elif rule is None:
        out.append(f"Could not verify the fr-config rule; on GitHub use `{command} --check`.")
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

"""Reading the config, the pages and the changed paths (spec 2026-11-11-docs-currency R1, R6, R8).

Read-only git only: `ls-files`, `merge-base`, `rev-parse`, `diff`. Never
`remote set-head`, never a fetch (R8). Anything git cannot answer is a
`DocsEnvError` (exit 2), never a silent pass.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml
from pydantic import ValidationError

from fr import git as fr_git
from fr.config.space import config_space, rel
from fr.docs.globs import match
from fr.docs.model import DocsConfig, Page, PageError, parse_page
from fr.docs.pins import pins_only

CONFIG_PATH = rel("docs")


class DocsEnvError(Exception):
    """A usage or environment error: bad config, no git, no base (exit 2)."""


@dataclass(frozen=True)
class LoadedConfig:
    """The strict config and the placement of the configuration space it was read from,
    which the placement finding judges the pages by (spec 2026-12-docs-placement-accuracy
    R8): read once, inside the wrap that makes an unreadable placement a `DocsEnvError`."""

    config: DocsConfig
    placement: str


def load_config(root: Path) -> LoadedConfig | None:
    """The strict config with its placement, or None when the repo has no `.fr/docs.yaml`
    (R1). Under quiet and stealth a checkout without the configuration worktree (CI) reads
    the fetched branch: that worktree's absence is not "no config" (gh#1974)."""
    from fr.settings import SettingsError

    try:
        space = config_space(root)
        path = space.file(CONFIG_PATH)
        if space.checkout.is_dir():
            text = path.read_text(encoding="utf-8") if path.is_file() else None
        else:
            text = space.at_default(CONFIG_PATH)
    except SettingsError as e:  # review p1-r4: the placement is unreadable, said as ours
        raise DocsEnvError(f"cannot tell where {CONFIG_PATH} lives: {e}") from e
    except (OSError, UnicodeDecodeError) as e:
        raise DocsEnvError(f"{CONFIG_PATH} is unusable: {e}") from e
    if text is None:
        return None
    try:
        data = yaml.safe_load(text) or {}
        return LoadedConfig(DocsConfig.model_validate(data), space.placement)
    except (yaml.YAMLError, ValidationError) as e:
        first = str(e).strip().splitlines()[0] if str(e).strip() else type(e).__name__
        raise DocsEnvError(f"{CONFIG_PATH} is unusable: {first}") from e


def require_whole_clone(root: Path) -> None:
    """Refuse to read "no `.fr/docs.yaml`" from a shallow clone: it may hold one branch only,
    and a quiet repo without `origin/fr-config` looks like a `repo` one with no pages. With
    that branch the placement says quiet, and the file's absence is the answer."""
    if config_space(root).placement != "repo":
        return
    if _git(root, "rev-parse", "--is-shallow-repository").strip() == "true":
        raise DocsEnvError(
            f"no {CONFIG_PATH} in this shallow clone, which may lack the branch that holds it; "
            "fetch the full history (`fetch-depth: 0` in CI) and, in a quiet repo, that branch "
            "(`git fetch origin fr-config:refs/remotes/origin/fr-config`)"
        )


def _git(root: Path, *args: str) -> str:
    try:
        done = fr_git.git_answer(root, *args)
    except fr_git.GitUnavailableError as e:
        raise DocsEnvError(str(e)) from e
    if done.returncode != 0:
        raise DocsEnvError(f"`git {' '.join(args)}` failed: {done.stderr.strip()}")
    return done.stdout


def tracked_files(root: Path) -> list[str]:
    """Every tracked path, repo-relative."""
    return sorted(p for p in _git(root, "ls-files", "-z").split("\0") if p)


def load_pages(
    root: Path, config: DocsConfig, tracked: list[str]
) -> tuple[list[Page], list[PageError]]:
    """The tracked files matching `pages`, parsed; unusable ones become errors."""
    pages: list[Page] = []
    errors: list[PageError] = []
    for path in tracked:
        if not any(match(g, path) for g in config.pages):
            continue
        try:
            text = (root / path).read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as e:
            errors.append(PageError(path, f"unreadable: {e}"))
            continue
        parsed = parse_page(path, text)
        (pages if isinstance(parsed, Page) else errors).append(parsed)  # type: ignore[arg-type]
    return pages, errors


def resolve_base(root: Path, base: str | None) -> str:
    """`--base` as given, else the remote default branch ref (read-only, no network)."""
    if base:
        if not fr_git.ref_exists(root, base):
            raise DocsEnvError(f"--base {base!r} does not resolve to a ref")
        return base
    found = fr_git.remote_default_ref(root)
    if isinstance(found, fr_git.GitRefusal):
        raise DocsEnvError(found.reason)
    if found is None:
        raise DocsEnvError(
            "cannot tell the default branch (no remote, or no origin/HEAD or "
            "origin/main|master|trunk|develop); pass --base <ref>"
        )
    return found


def on_default_branch(root: Path, default_ref: str) -> bool:
    """`fr.git.on_default_branch`, with git being unavailable a `DocsEnvError`."""
    try:
        return fr_git.on_default_branch(root, default_ref)
    except fr_git.GitUnavailableError as e:
        raise DocsEnvError(str(e)) from e


def merge_base_of(root: Path, base: str) -> str:
    """The merge base of `base` and HEAD, or a `DocsEnvError`."""
    try:
        return _git(root, "merge-base", base, "HEAD").strip()
    except DocsEnvError as e:
        raise DocsEnvError(f"no merge base between {base} and HEAD: {e}") from e


def changed_paths(root: Path, base: str) -> list[str] | None:
    """Paths changed from the merge base of `base` and HEAD to HEAD, both sides of a rename,
    less the YAML files where only action pins moved (`fr.docs.pins`): no page describes those.

    None when HEAD *is* the merge base (HEAD is on the base branch): there is
    nothing to compare, so only the structural checks run (R6).
    """
    merge_base = merge_base_of(root, base)
    head = _git(root, "rev-parse", "HEAD").strip()
    if merge_base == head:
        return None
    raw = _git(root, "diff", "--name-status", "-M", "-z", f"{merge_base}...HEAD").split("\0")
    out: set[str] = set()
    i = 0
    while i < len(raw) and raw[i]:
        status = raw[i]
        width = 2 if status[0] in "RC" else 1
        if not (status == "M" and _only_pins_moved(root, merge_base, raw[i + 1])):
            out.update(p for p in raw[i + 1 : i + 1 + width] if p)
        i += 1 + width
    return sorted(out)


def _only_pins_moved(root: Path, merge_base: str, path: str) -> bool:
    if not path.endswith((".yml", ".yaml")):
        return False
    try:
        return pins_only(
            _git(root, "show", f"{merge_base}:{path}"), _git(root, "show", f"HEAD:{path}")
        )
    except DocsEnvError, UnicodeDecodeError:  # no text to compare (a submodule): a change
        return False

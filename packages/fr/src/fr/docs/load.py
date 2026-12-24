"""Reading the config, the pages, the stamp files and the changed paths (spec
2026-11-11-docs-currency R1, R6, R8; spec 2026-12-batch-reviewed-note-conflicts R1).

Read-only git only: `ls-files`, `merge-base`, `rev-parse`, `diff`, `ls-tree`, `cat-file`.
Never `remote set-head`, never a fetch (R8). Anything git cannot answer is a
`DocsEnvError` (exit 2), never a silent pass.
"""

from __future__ import annotations

import stat
from dataclasses import dataclass
from pathlib import Path

import yaml
from pydantic import ValidationError

from fr import git as fr_git
from fr.config.space import config_space, rel
from fr.docs.globs import match
from fr.docs.model import DocsConfig, Page, PageError, parse_page
from fr.docs.pins import pins_only
from fr.docs.stamps import (
    MAX_BYTES,
    STAMPS_DIR,
    StampError,
    is_stamp_file,
    no_file,
    too_large,
)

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
    (R1). `ConfigSpace.text` reads the fetched branch where there is no configuration
    worktree (CI, gh#1974), and refuses where the file's absence cannot be told."""
    from fr.settings import SettingsError

    try:
        space = config_space(root)
        text = space.text(CONFIG_PATH)
    except SettingsError as e:  # review p1-r4: the placement is unreadable, said as ours
        raise DocsEnvError(f"cannot read {CONFIG_PATH}: {e}") from e
    if text is None:
        return None
    try:
        data = yaml.safe_load(text) or {}
        return LoadedConfig(DocsConfig.model_validate(data), space.placement)
    except (yaml.YAMLError, ValidationError) as e:
        first = str(e).strip().splitlines()[0] if str(e).strip() else type(e).__name__
        raise DocsEnvError(f"{CONFIG_PATH} is unusable: {first}") from e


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


def checkout_stamps(root: Path, tracked: list[str]) -> dict[str, str | StampError]:
    """The tracked stamp files as the checkout holds them, path -> text, or why one is not
    read: it is no readable regular file (a link, a submodule, a file deleted but not
    staged), or it is too large."""
    out: dict[str, str | StampError] = {}
    for path in filter(is_stamp_file, tracked):
        file = root / path
        try:
            info = file.lstat()
            if not stat.S_ISREG(info.st_mode):
                out[path] = no_file(path)
            elif info.st_size > MAX_BYTES:
                out[path] = too_large(path)
            else:
                out[path] = file.read_bytes().decode("utf-8", "surrogateescape")
        except OSError:
            out[path] = no_file(path)
    return out


def stamps_at(root: Path, commits: list[str]) -> list[dict[str, str | StampError]]:
    """The stamp files at each of `commits`, path -> text, or why one is not read (a link, a
    submodule, too large): one `git ls-tree` per commit, one `git cat-file` for the sizes
    and one for the texts, however many files there are. Anyone may push a stamp file, so
    its size is asked first and a blob under many names is read once."""
    from fr.artifacts.view import ViewUnreachable, _objects, _sizes

    listed = [_stamp_entries(root, c) for c in commits]
    blobs = list(dict.fromkeys(b for entries in listed for b in entries.values() if b))
    try:
        sizes = _sizes(root, blobs) if blobs else {}
        fit = [b for b in blobs if b in sizes and sizes[b] <= MAX_BYTES]
        texts = {
            blob: got[2].decode("utf-8", "surrogateescape")
            for blob, got in zip(fit, _objects(root, fit), strict=True)
            if got is not None
        }
    except ViewUnreachable as e:
        raise DocsEnvError(f"cannot read the stamp files: {e}") from e

    def read(path: str, blob: str | None) -> str | StampError:
        if blob in texts:
            return texts[blob]
        return too_large(path) if blob in sizes else no_file(path)

    return [{p: read(p, blob) for p, blob in entries.items()} for entries in listed]


def _stamp_entries(root: Path, commit: str) -> dict[str, str | None]:
    """Each stamp file entry at `commit`, path -> its blob, None for a link or a submodule; a
    directory is no entry."""
    out: dict[str, str | None] = {}
    for entry in _git(root, "ls-tree", "-z", commit, "--", f"{STAMPS_DIR}/").split("\0"):
        head, _, path = entry.partition("\t")
        if is_stamp_file(path) and not head.startswith("040000"):
            mode, _, blob = head.split(" ")
            out[path] = blob if mode in ("100644", "100755") else None
    return out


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


@dataclass(frozen=True)
class Span:
    """The two commits a change is judged between: the merge base of the base and HEAD,
    and HEAD, each resolved once for every read of the change."""

    merge_base: str
    head: str


def span_of(root: Path, base: str) -> Span:
    return Span(merge_base_of(root, base), _git(root, "rev-parse", "HEAD").strip())


def changed_paths(root: Path, span: Span) -> list[str] | None:
    """Paths changed from the merge base to HEAD, both sides of a rename, less the YAML files
    where only action pins moved (`fr.docs.pins`): no page describes those.

    None when HEAD *is* the merge base (HEAD is on the base branch): there is
    nothing to compare, so only the structural checks run (R6).
    """
    if span.merge_base == span.head:
        return None
    diff = _git(root, "diff", "--name-status", "-M", "-z", f"{span.merge_base}...{span.head}")
    raw = diff.split("\0")
    out: set[str] = set()
    i = 0
    while i < len(raw) and raw[i]:
        status = raw[i]
        width = 2 if status[0] in "RC" else 1
        if not (status == "M" and _only_pins_moved(root, span, raw[i + 1])):
            out.update(p for p in raw[i + 1 : i + 1 + width] if p)
        i += 1 + width
    return sorted(out)


def _only_pins_moved(root: Path, span: Span, path: str) -> bool:
    if not path.endswith((".yml", ".yaml")):
        return False
    try:
        return pins_only(
            _git(root, "show", f"{span.merge_base}:{path}"),
            _git(root, "show", f"{span.head}:{path}"),
        )
    except DocsEnvError, UnicodeDecodeError:  # no text to compare (a submodule): a change
        return False

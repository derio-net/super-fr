"""Where gate backfill finds another feature's spec and plan (spec
2026-12-03-metadata-off-product-branch R5).

Under `repo` an artifact is in the checkout and its callers read the file. Outside it, a
feature's artifacts are on the placement's ref (`fr.artifacts.view`), and the callers still
read files: `materialised` writes what the view returned into one scratch directory per
process, laid out `<kind>/<feature id>/<name>`, and answers its path. A ref the view cannot
read raises `ViewUnreachable`; it never answers "not found".
"""

from __future__ import annotations

import atexit
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path

from fr.artifacts.paths import KIND_DIRS, outside_repo
from fr.artifacts.view import view_for

_scratch: list[Path] = []


def outside(root: Path) -> bool:
    """Whether *root*'s artifacts live off its product branches (quiet or stealth)."""
    return outside_repo(root) is not None


def _scratch_dir() -> Path:
    if not _scratch:
        path = Path(tempfile.mkdtemp(prefix="fr-features-"))
        atexit.register(shutil.rmtree, path, ignore_errors=True)
        _scratch.append(path)
    return _scratch[0]


@dataclass(frozen=True)
class Held:
    """One entry of a kind in a feature: the feature id, the entry's name below the kind's
    directory (a file, or the first path part of a folder's files) and its files."""

    feature: str
    name: str
    files: dict[str, str]


def held(root: Path, kinds: tuple[str, ...], *, folders: bool = False) -> list[Held]:
    """Every entry of *kinds* in every feature, kinds in the order given. With *folders* an
    entry is a folder below the kind's directory (a plan) and `files` its files, keyed
    below it; else an entry is a file directly in it."""
    view = view_for(root)
    out: list[Held] = []
    for kind in kinds:
        for fid, texts in view.every(kind).items():
            if folders:
                grouped: dict[str, dict[str, str]] = {}
                for rel, text in texts.items():
                    top, _, below = rel.partition("/")
                    if below:
                        grouped.setdefault(top, {})[below] = text
                out += [Held(fid, name, files) for name, files in sorted(grouped.items())]
            else:
                out += [Held(fid, n, {n: t}) for n, t in texts.items() if "/" not in n]
    return out


def materialised(kind: str, entry: Held, *, folder: bool = False) -> Path:
    """The path of *entry* of *kind* in the scratch directory: the file, or with *folder* the
    folder holding its files. Rewritten at each call, so it is never staler than the read."""
    base = _scratch_dir() / kind / entry.feature
    target = base / entry.name
    for rel, text in entry.files.items():
        path = target / rel if folder else base / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", errors="surrogateescape")
    if folder:
        target.mkdir(parents=True, exist_ok=True)
    return target


def find_plan(root: Path, name: str) -> tuple[str, bool, Held] | None:
    """`(feature id, archived?, the plan)` of plan *name* in the first feature holding it,
    live before archived; None when no feature does."""
    for kind in ("plan", "plan-archived"):
        for entry in held(root, (kind,), folders=True):
            if entry.name == name:
                return entry.feature, kind == "plan-archived", entry
    return None


def history_path(root: Path, feature: str, kind: str, name: str) -> tuple[Path, str, str]:
    """`(repository, ref, path)` to ask git for the history of *name* of *kind* in *feature*:
    the placement's repository and ref, with the feature's prefix on the path."""
    view = view_for(root)
    rel = f"{view.prefix}/{feature}/{KIND_DIRS[kind]}/{name}"
    return view.repo, view.ref or "", rel

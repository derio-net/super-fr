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

from fr.artifacts.paths import outside_repo
from fr.artifacts.view import unsafe_path, view_for
from fr.settings import SettingsError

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
        for fid, texts in view.readable(kind).items():  # a bad file: named, skipped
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
    top = _scratch_dir().resolve()
    base = top / kind / entry.feature
    target = base / entry.name
    for rel, text in entry.files.items():
        path = target / rel if folder else base / rel
        if not path.resolve().is_relative_to(top) or unsafe_path(
            f"{entry.feature}/{entry.name}/{rel}"
        ):
            raise SettingsError(f"{rel!r} of {entry.feature}/{entry.name} would land outside {top}")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", errors="surrogateescape")
    if folder:
        target.mkdir(parents=True, exist_ok=True)
    return target


def find_plan(root: Path, name: str) -> tuple[str, bool, Held] | None:
    """`(feature id, archived?, the plan)` of plan *name* (its id, or one from before), whichever
    feature holds it; None when none does. Nothing is archived there."""
    from fr.placement.view import placement_view

    found = placement_view(root).find("plan", name)
    entry = next((e for e in held(root, ("plan",), folders=True)
                  if found is not None and (e.feature, e.name) == found), None)  # fmt: skip
    return (entry.feature, False, entry) if entry is not None else None


def known_as(root: Path, kind: str, name: str) -> frozenset[str]:
    """Every name that the artifact *name* of *kind* has or had; its own when no feature holds
    it."""
    from fr.placement.view import placement_view

    view = placement_view(root)
    found = view.find(kind, name)
    return view.layout().known_as(kind, found[1]) | {name} if found else frozenset({name})


def history_paths(root: Path, feature: str, kind: str, name: str) -> tuple[Path, str, list[str]]:
    """`(repository, ref, paths)` to ask git for the history of *name* of *kind* in *feature*:
    the placement's repository and ref, and every path it had there."""
    from fr.placement.view import placement_view

    view = placement_view(root)
    return view.repo, view.ref or "", view.first_places(kind, name, feature=feature)


def scratch_feature(path: str | Path) -> str | None:
    """The feature id a `materialised` path belongs to, or None for any other path: such a
    path is a local temp file, deleted at exit, and is never printed (it would be posted
    into forge tracker bodies)."""
    if not _scratch:
        return None
    try:
        parts = Path(path).resolve().relative_to(_scratch[0].resolve()).parts
    except ValueError:
        return None
    return parts[1] if len(parts) > 2 else None


def owner_note(root: Path, feature: str) -> str:
    """A shell comment naming the feature that owns an artifact the printed command acts
    on, and the branch that feature names: the artifact is on the placement's ref, not in
    this checkout, so the command runs in that feature's workspace."""
    branch = next((f.branch for f in view_for(root).features() if f.id == feature), None)
    who = f"feature {feature}" + (f" (branch {branch})" if branch else "")
    return f"# the artifact belongs to {who}: run this in that feature's workspace"


def printable(root: Path, path: str, placeholder: str) -> tuple[str, str]:
    """`(what to print, note)` for *path*: a scratch path becomes *placeholder* with the
    owner's note; any other path is printed as is, with no note."""
    fid = scratch_feature(path)
    return (path, "") if fid is None else (placeholder, owner_note(root, fid))

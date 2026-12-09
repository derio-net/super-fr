"""The rename of the artifact root, `docs/superpowers/` to `docs/fr/` (spec
2026-12-09-quiet-cutover R48, R57; plan 2026-12-07-cutover phase 2, task 3).

A tree-level step of the migration runner, run before the per-kind chains. It is not a
`Repair`: a repair is per file and per kind, the locators never reach `implemented/`, and
no kind locates `audits/`, `brainstorms/`, `debugging/` or a run's `*.shape.md`. The rename
moves every file below the old root, whatever reads it, as a path move that changes no byte.

It applies where this checkout's own artifacts sit: the toplevel under `repo` (the archive
below `implemented/` included), and under quiet and stealth only the caller's own unmerged
feature root. Another feature's root is frozen once merged and is read through the view's
map of the old name (`fr.artifacts.view`), never rewritten.

All or nothing: every refusal is checked before the first move. A destination that
already holds different bytes, or a source with uncommitted changes, refuses the whole
rename, naming the path, and nothing moves. A destination that already holds the same bytes
(a branch that merged the renamed default branch) is no conflict: the source is removed.
"""

from __future__ import annotations

import os
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path

from fr.artifacts import paths

ACTION_KIND = "artifact-root"
"""The `PlannedAction.kind` of a move, which names no registered kind: the rename is a
step of the tree, not of one kind."""
REPAIR_NAME = "rename-artifact-root"


@dataclass(frozen=True)
class RootMove:
    source: Path
    dest: Path
    identical: bool
    """The destination already holds the source's bytes: the move only removes the source."""


@dataclass(frozen=True)
class RootRename:
    moves: tuple[RootMove, ...] = ()
    refusals: tuple[tuple[Path, str], ...] = ()
    old_roots: tuple[Path, ...] = ()

    @property
    def pending(self) -> bool:
        return bool(self.moves or self.refusals)


def bases(repo_root: Path) -> list[Path]:
    """The directories whose old root this checkout renames: the toplevel under `repo`,
    the caller's own feature root (when it is not closed out) under quiet and stealth."""
    space = paths.read_space(Path(repo_root))
    if space.placement == paths.REPO:
        return [space.root]
    if space.feature is None or paths.is_snapshot(space):
        return []
    froot = paths.feature_root(space)
    return [] if paths.closed_out(froot) else [froot]


def _files(top: Path) -> Iterator[Path]:
    """Every file (or symlink) below *top*, sorted; directory links are not followed."""
    found: list[Path] = []
    for here, dirs, files in os.walk(top, followlinks=False):
        found.extend(Path(here) / name for name in files)
        found.extend(Path(here) / d for d in dirs if (Path(here) / d).is_symlink())
    yield from sorted(found)


def _renamed(base: Path, old_root: Path) -> Iterator[Path]:
    """The files below *old_root* the rename moves: every one but the configuration kinds'
    old paths (`paths.LEGACY_CONFIG`), which their own movers carry to the configuration
    space (S1 R9), so a file never lands below the new root on its way to `.fr/`."""
    legacy = tuple(paths.LEGACY_CONFIG.values())
    for source in _files(old_root):
        rel = source.relative_to(base).as_posix()
        if not any(rel == own or rel.startswith(f"{own}/") for own in legacy):
            yield source


def _same(a: Path, b: Path) -> bool:
    if a.is_symlink() or b.is_symlink():
        return a.is_symlink() and b.is_symlink() and os.readlink(a) == os.readlink(b)
    return a.read_bytes() == b.read_bytes()


def _through_a_link(base: Path, source: Path, dest: Path) -> str | None:
    """Why moving *source* to *dest* could leave *base*: a symlinked source (as
    `fr.artifacts.runner.relocate_file` refuses one), a symlink among the existing
    components of the destination's path below *base* (`docs`, `docs/fr`, …), or a
    destination whose resolved parent is not inside *base*. None when the move stays in.
    `os.replace` and `mkdir` follow a symlinked parent, so a committed `docs/fr` link
    would otherwise carry fr's files out of the checkout."""
    if source.is_symlink():
        return f"{source} is a symlink; fr moves no file through a link"
    here = base
    for part in dest.relative_to(base).parts[:-1]:
        here = here / part
        if here.is_symlink():
            return (
                f"{here.relative_to(base).as_posix()} is a symlink; the rename moves no file "
                "through a link. Replace it with a directory, then run "
                "`fr migrate artifacts --yes`"
            )
        if not here.exists():
            break
    top = base.resolve()
    if not dest.parent.resolve().is_relative_to(top):
        return f"its destination {dest} resolves outside {base}"
    return None


def plan(repo_root: Path, veto: Callable[[Path], str | None] | None = None) -> RootRename:
    """What the rename would do in this checkout, and every reason it would not."""
    return plan_at(bases(repo_root), veto)


def plan_at(roots: Iterable[Path], veto: Callable[[Path], str | None] | None = None) -> RootRename:
    """`plan` over explicit *roots*: each a directory the layout hangs from. The shared epic
    root (spec 2026-12-09-epics-off-repo R2) is one, renamed only by its own writer in
    `fr migrate artifacts` (review p2-r7), never by the CLI-entry gate."""
    moves: list[RootMove] = []
    refusals: list[tuple[Path, str]] = []
    olds: list[Path] = []
    for base in roots:
        old_root = base / paths.OLD_ARTIFACT_ROOT
        if old_root.is_symlink():
            # Never walked through, and never a silent skip: `is_pending` would stay true
            # and the tree stale for good (review p2-r5).
            refusals.append(
                (
                    old_root,
                    f"{paths.OLD_ARTIFACT_ROOT} is a symlink; the rename moves no file through "
                    "a link. Replace it with a directory, then run `fr migrate artifacts --yes`",
                )
            )
            continue
        if not old_root.is_dir():
            continue
        olds.append(old_root)
        for source in _renamed(base, old_root):
            rel = paths.from_old_root(source.relative_to(base).as_posix())
            assert rel is not None  # every file below the old root maps
            dest = base / rel
            held = veto(source) if veto is not None else None
            if held is None:
                held = _through_a_link(base, source, dest)
            if held is not None:
                refusals.append((source, held))
                continue
            identical = dest.exists() or dest.is_symlink()
            if identical and not _same(source, dest):
                refusals.append(
                    (
                        source,
                        f"its destination {dest} already exists with different content; "
                        "resolve the two by hand, then run `fr migrate artifacts --yes`",
                    )
                )
                continue
            moves.append(RootMove(source, dest, identical))
    return RootRename(tuple(moves), tuple(refusals), tuple(olds))


def apply(rename: RootRename) -> None:
    """Make every move of a refusal-free *rename*, then remove the emptied old roots."""
    if rename.refusals:
        raise ValueError("a refused root rename moves nothing")
    for move in rename.moves:
        if move.identical:
            move.source.unlink()
            continue
        move.dest.parent.mkdir(parents=True, exist_ok=True)
        os.replace(move.source, move.dest)
    for old_root in rename.old_roots:
        for here, _dirs, _files_ in os.walk(old_root, topdown=False):  # deepest first
            try:
                Path(here).rmdir()
            except OSError:
                pass  # a directory that still holds something is left as it is


def is_pending(repo_root: Path) -> bool:
    """Whether some own base still holds a file below the old root: cheap, for the gate."""
    for base in bases(repo_root):
        old_root = base / paths.OLD_ARTIFACT_ROOT
        if old_root.is_dir() and next(_renamed(base, old_root), None) is not None:
            return True
    return False


def only_old_root(repo_root: Path) -> Path | None:
    """The old root of an own base that holds artifacts below it while the new root does not
    exist there, or None (spec 2026-12-09-quiet-cutover R48). The ONE test a reader the gate
    does not migrate for refuses on: reading only the new root there would report nothing."""
    for base in bases(repo_root):
        old_root = base / paths.OLD_ARTIFACT_ROOT
        if (base / paths.ARTIFACT_ROOT).exists() or not old_root.is_dir():
            continue
        if old_root.is_symlink() or next(_renamed(base, old_root), None) is not None:
            return old_root
    return None


def summary(applied: Iterable[object]) -> list[tuple[Path, Path, int]]:
    """`(old root, new root, files moved)` per base among *applied* (the report's
    `PlannedAction`s whose kind is `ACTION_KIND`): every reporter, `fr migrate artifacts`
    and the CLI-entry gate, says thousands of moves as one line per base (review p2-r4)."""
    n = len(Path(paths.OLD_ARTIFACT_ROOT).parts)
    found: dict[Path, int] = {}
    for action in applied:
        if getattr(action, "kind", None) != ACTION_KIND:
            continue
        parts = Path(action.path).parts  # type: ignore[attr-defined]
        for i in range(len(parts) - n + 1):
            if "/".join(parts[i : i + n]) == paths.OLD_ARTIFACT_ROOT:
                base = Path(*parts[:i])
                found[base] = found.get(base, 0) + 1
                break
    return [
        (base / paths.OLD_ARTIFACT_ROOT, base / paths.ARTIFACT_ROOT, count)
        for base, count in found.items()
    ]


def summary_of(rename: RootRename) -> list[tuple[Path, Path, int]]:
    """`summary` of a planned *rename*'s moves."""
    from types import SimpleNamespace

    return summary(SimpleNamespace(kind=ACTION_KIND, path=m.source) for m in rename.moves)


def summary_line(old: Path, new: Path, count: int, verb: str, rel: Callable[[Path], str]) -> str:
    """The one line a reporter prints for a base's rename."""
    return (
        f"  {verb}: {rel(old)} -> {rel(new)} · the artifact root renamed, {count} file(s) "
        "moved, no byte changed"
    )

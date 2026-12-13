"""Logical references to fr artifacts (spec 2026-11-04-repo-feature-settings R18).

A row cites fr's own artifacts logically — `spec:<slug>[#<anchor>]` (R18 names
`spec:<slug>#R<n>`), `plan:<slug>` and `epic:<slug>[#D<n>|#S<n>]` (spec
2026-11-29-epics-architect R8) — so a placement move or an archive never rewrites a
row. Only those kinds are logical (spec journal decision `logical-ref-forms`): journal
and code refs keep their `<repo>:<path>[#frag]` form. A spec's anchor is not checked;
an epic's is, because its ids are a closed set fr parses.

A logical ref's `<slug>` never contains `/`, which a code ref's path almost always
does; `is_logical` decides on the prefix alone.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Literal, get_args

from fr.acceptance.model import AcceptanceError, Matrix, same_repo, split_ref
from fr.artifacts import paths
from fr.artifacts.layout import Layout, layout_as_written, layout_over, repo_rel

# A type-level vocabulary, so no runtime literal re-enumerates artifact kinds
# (tests/unit/test_tripwire_artifact_kinds.py).
LogicalKind = Literal["spec", "plan", "epic"]
LOGICAL_KINDS: tuple[str, ...] = get_args(LogicalKind)


def spec_dirs() -> tuple[str, ...]:
    """The spec directories, live then archived, as the layout names them (`/`-terminated)."""
    return tuple(f"{repo_rel(kind)}/" for kind in ("spec", "spec-archived"))


def plan_dirs() -> tuple[str, ...]:
    """The plan directories, live then archived, as the layout names them (`/`-terminated)."""
    return tuple(f"{repo_rel(kind)}/" for kind in ("plan", "plan-archived"))


def epic_dirs() -> tuple[str, ...]:
    """The epic directories, live then archived, as the layout names them (`/`-terminated)."""
    return tuple(f"{repo_rel(kind)}/" for kind in ("epic", "epic-archived"))


SPEC_DIRS: tuple[str, ...] = spec_dirs()
PLAN_DIRS: tuple[str, ...] = plan_dirs()

_SLUG_RE = re.compile(r"^[^/:#\s]+$")


@dataclass(frozen=True)
class LogicalRef:
    kind: str
    slug: str
    anchor: str = ""

    def __str__(self) -> str:
        return f"{self.kind}:{self.slug}" + (f"#{self.anchor}" if self.anchor else "")


def is_logical(ref: str) -> bool:
    """Whether *ref* is written in a logical form (`spec:` or `plan:`)."""
    kind, sep, _ = ref.partition(":")
    return bool(sep) and kind in LOGICAL_KINDS


def parse_logical(ref: str) -> LogicalRef:
    """`spec:<slug>[#anchor]` / `plan:<slug>[#anchor]` → `LogicalRef`, or `AcceptanceError`."""
    kind, sep, rest = ref.partition(":")
    if not sep or kind not in LOGICAL_KINDS:
        raise AcceptanceError(f"not a logical ref ({'|'.join(LOGICAL_KINDS)}:<slug>): {ref!r}")
    slug, hashed, anchor = rest.partition("#")
    if not _SLUG_RE.match(slug) or (hashed and not anchor):
        raise AcceptanceError(f"logical ref must be '{kind}:<slug>[#<anchor>]': {ref!r}")
    return LogicalRef(kind, slug, anchor)


DESIGN_SUFFIX = "-design"


def spec_slug(slug: str) -> str:
    """A logical spec slug's one spelling: the spec file's stem minus `-design` (R18,
    `fragment_slug_for_spec`). `candidates` resolves `spec:<stem>-design` too (it tries
    `<slug>.md`), so a row an agent cited by the file's full stem resolves, and every
    reader that compares a spec's slug compares this, never the slug as written (debug
    journal 2026-11-14-placement-repair-and-design-slug: self-review saw no row citing
    a spec whose rows spelled the stem)."""
    return slug.removesuffix(DESIGN_SUFFIX)


def canonical(ref: str) -> str:
    """*ref* with a logical spec slug in its one spelling (`spec_slug`); every other ref,
    and a logical ref that does not parse, unchanged. What a writer stores."""
    if not is_logical(ref):
        return ref
    try:
        logical = parse_logical(ref)
    except AcceptanceError:
        return ref
    if logical.kind != "spec":
        return ref
    return str(LogicalRef("spec", spec_slug(logical.slug), logical.anchor))


def to_logical(ref: str, *, own_repo: str | None = None) -> str:
    """The logical form of a path ref to a spec or a plan folder; any other ref unchanged.

    `<repo>:docs/fr/[implemented/]specs/<stem>.md[#frag]` becomes
    `spec:<stem minus -design>[#frag]`; `<repo>:docs/fr/[implemented/]plans/<slug>[/]`
    becomes `plan:<slug>`. A ref to a file inside a plan folder, a journal, or code keeps
    its path. With *own_repo*, a ref naming another repo keeps its path too: a logical
    ref has no repo, so converting it would point it at this one."""
    if is_logical(ref):
        return ref
    try:
        repo, path, frag = split_ref(ref)
    except AcceptanceError:
        return ref
    if own_repo is not None and not same_repo(repo, own_repo):
        return ref
    from fr.acceptance.fragment import fragment_slug_for_spec
    from fr.artifacts.paths import from_old_root

    # A path below the old root names the same spec or plan (spec 2026-12-09-quiet-cutover R48).
    path = from_old_root(path) or path

    for base in spec_dirs():
        rest = path.removeprefix(base)
        if rest != path and "/" not in rest and rest.endswith(".md"):
            return str(LogicalRef("spec", fragment_slug_for_spec(rest), frag))
    for base in plan_dirs():
        rest = path.removeprefix(base).rstrip("/")
        if rest != path.rstrip("/") and rest and "/" not in rest and not frag:
            return str(LogicalRef("plan", rest))
    return ref


def _named(ref: LogicalRef) -> list[tuple[str, str]]:
    """(kind, name) of every artifact *ref* can mean, the live ones first."""
    names = (f"{ref.slug}-design", ref.slug) if ref.kind == "spec" else (ref.slug,)
    return [(kind, name) for kind in (ref.kind, f"{ref.kind}-archived") for name in names]


def candidates(ref: LogicalRef) -> tuple[str, ...]:
    return tuple(repo_rel(kind, name) for kind, name in _named(ref))


@dataclass(frozen=True)
class Resolved:
    """Where a logical ref resolved: the feature root it was found in, and its path
    relative to that root (the one layout, R1). `rel` is what a path ref spells;
    `path` is what a reader opens."""

    feature_root: Path
    rel: PurePosixPath

    @property
    def path(self) -> Path:
        return self.feature_root / self.rel


def feature_roots_of(repo_root: Path) -> tuple[Path, ...]:
    """Every feature root of *repo_root*'s layout. Finding them reads the filesystem (marker,
    commondir, packed-refs), so a caller resolving many refs computes this ONCE and passes
    it as `roots=` to the functions below."""
    return tuple(f.root for f in layout_as_written(repo_root).features())


def epic_roots(repo_root: Path, roots: Sequence[Path] | None = None) -> list[Path]:
    """Where an epic is looked for, in order (spec 2026-12-09-epics-off-repo R7): the epic
    root (`paths.epic_read_root`), then each feature root (*roots*, default
    `feature_roots_of`), which stay in the search for a repo whose epics have not moved yet.
    Under `repo` the epic root is the toplevel, the one feature root."""
    first = paths.epic_read_root(Path(repo_root))
    rest = feature_roots_of(repo_root) if roots is None else roots
    return [first, *(r for r in rest if r != first)]


_EPIC_ANCHOR_RE = re.compile(r"^[DS][1-9]\d*$")


def _epic_anchor_problem(ref: str, anchor: str, target: Path) -> str | None:
    """Why *anchor* is not an id the epic at *target* holds (a decision `D<n>` or a
    sub-feature `S<n>`), or None when it is."""
    from fr.epic.model import EpicError, parse_epic

    try:
        epic = parse_epic(target.read_text())
    except (EpicError, OSError) as e:
        return f"{ref}: {target.name} cannot be read as an epic ({e})"
    held = {d.id for d in epic.decisions} | {s.id for s in epic.sub_features}
    if _EPIC_ANCHOR_RE.match(anchor) and anchor in held:
        return None
    return f"{ref}: the epic holds no decision or sub-feature {anchor!r}"


def _resolve(
    ref: str, repo_root: Path, layout: Layout | None = None
) -> tuple[Resolved | None, str | None]:
    try:
        logical = parse_logical(ref)
    except AcceptanceError as e:
        return None, str(e)
    named = tuple(_named(logical))
    if logical.kind == "epic":
        for feature_root in epic_roots(repo_root):
            for kind, name in named:
                target = layout_over(feature_root, "repo").path(kind, name)
                if target.is_file():
                    if logical.anchor:
                        problem = _epic_anchor_problem(ref, logical.anchor, target)
                        if problem is not None:
                            return None, problem
                    return Resolved(feature_root, PurePosixPath(repo_rel(kind, name))), None
    else:
        where = layout if layout is not None else layout_as_written(Path(repo_root))
        try:
            found = next((f for kind, name in named if (f := where.find(kind, name))), None)
        except paths.AmbiguousArtifactError as e:
            return None, f"{ref}: {e}"
        if found is not None:
            top, target = found
            return Resolved(top, PurePosixPath(target.relative_to(top).as_posix())), None
    tried = ", ".join(candidates(logical))
    return None, f"{ref}: no {logical.kind} {logical.slug!r} in this repo (looked for {tried})"


def resolve_logical_at(ref: str, repo_root: Path, layout: Layout | None = None) -> Resolved | None:
    """Where *ref* resolves (`Resolved`: feature root and relative layout path), or None
    (`resolution_problem` says why). The search is `resolve_logical`'s. *layout*: where the
    specs and plans are, for a caller that resolves many (a reader's,
    `layout_for(read_only=True)`); default, where this checkout's writers put them."""
    return _resolve(ref, repo_root, layout)[0]


def resolve_logical(ref: str, repo_root: Path) -> Path | None:
    """The repo-relative path a logical ref names, or None (`resolution_problem` says why).

    Looks in every feature root of R1's resolver (`fr.artifacts.paths.feature_roots`;
    the repo toplevel alone under `repo`), in order: a live spec
    (`specs/<slug>-design.md`, else `specs/<slug>.md`), else its archived twin under
    `implemented/`; a plan folder, live or archived. Plan 3 swapped the resolver in
    behind this one function (R18), so no caller changed. The path is repo-relative
    when found under the repo, absolute when found in a feature root elsewhere (which
    `repo_root / found` still reads correctly); a path-shaped output wants
    `resolve_logical_at`'s `rel`, never this."""
    found = resolve_logical_at(ref, repo_root)
    if found is None:
        return None
    return Path(found.rel) if found.feature_root == Path(repo_root) else found.path


def resolution_problem(ref: str, repo_root: Path, layout: Layout | None = None) -> str | None:
    """Why *ref* does not resolve, or None when it does. *layout*: as `resolve_logical_at`."""
    return _resolve(ref, repo_root, layout)[1]


def as_path_ref(ref: str, repo_root: Path, own_repo: str, layout: Layout | None = None) -> str:
    """*ref* as a `<own_repo>:<path>[#anchor]` path ref when it is logical, else *ref*.

    For readers that link or open the file a ref names (reports, the link checks):
    the resolved path when the artifact exists, else the first place it was looked
    for, so an existence check reports it missing rather than skipping it."""
    if not is_logical(ref):
        return ref
    try:
        logical = parse_logical(ref)
    except AcceptanceError:
        return ref
    # The layout path relative to its feature root, never an absolute one: a feature
    # root outside the repo would otherwise spell `<repo>:/abs/path` (and a local path).
    found = resolve_logical_at(ref, repo_root, layout)
    rel = found.rel.as_posix() if found is not None else candidates(logical)[0]
    return f"{own_repo}:{rel}" + (f"#{logical.anchor}" if logical.anchor else "")


def path_view(matrix: Matrix, repo_root: Path, own_repo: str) -> Matrix:
    """*matrix* with every logical ref replaced by `as_path_ref`'s path ref — an
    in-memory view for path-shaped readers, never written back (R18: a placement
    move never rewrites a row)."""
    from fr.acceptance.model import LEVELS

    layout = layout_as_written(repo_root)  # once per matrix, not once per ref

    def conv(refs: tuple[str, ...]) -> tuple[str, ...]:
        return tuple(as_path_ref(r, repo_root, own_repo, layout) for r in refs)

    rows = tuple(
        row.model_copy(
            update={
                "origin": conv(row.origin),
                "levels": {lv: conv(tuple(row.levels.get(lv, ()))) for lv in LEVELS},
            }
        )
        for row in matrix.rows
    )
    return matrix.model_copy(update={"rows": rows})


def origin_spec_path(origin: str, repo_root: Path) -> str | None:
    """The repo-relative spec file *origin* names when it names one, or None: a
    logical `spec:<slug>` resolved in this repo (live, else archived; the layout path,
    relative to its feature root), or a path
    origin's own `.md` path (not checked for existence)."""
    if is_logical(origin):
        try:
            if parse_logical(origin).kind != "spec":
                return None
        except AcceptanceError:
            return None
        found = resolve_logical_at(origin, repo_root)
        return found.rel.as_posix() if found is not None else None
    try:
        _, path, _ = split_ref(origin)
    except AcceptanceError:
        return None
    return path if path.endswith(".md") else None

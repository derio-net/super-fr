"""Where every artifact is, and what a path names (spec 2026-12-12-fr-branch-layout R13).

Every reader and writer asks a `Layout`: which file an id is, which id a file is, which
features there are, who owns a row, and what a merged feature held. No other module builds an
artifact path or takes one apart.

Three ways to get one:

- `layout_for(root)`: the layout of the checkout at *root*, for a writer; `read_only=True`
  for a reader, which never makes a worktree;
- `layout_as_written(root)`: for a read that goes with a write, until phase 5 of spec
  2026-12-12-fr-branch-layout turns the writers over;
- `layout_of(space, product)`: of an `ArtifactSpace` a caller already holds;
- `layout_at(root)`: of a directory that already is an artifact root by construction (an
  exported tree, the product checkout's own history), with no placement read.

`TodayLayout` is the layout under `repo`, and what is still written under quiet and stealth:
the same relative paths in each, below a root that the placement names (`fr.artifacts.paths`).
`CleanLayout` (`fr.artifacts.clean_layout`, spec 2026-12-12-fr-branch-layout) is what a reader
gets under quiet and stealth, over a conversion made locally when the branch is in the old
layout (`fr.placement.unconverted`). What a layout reads, it reads for many features at once
(gh#2024): the questions about a merged feature take every feature a caller has, and git is
asked once.

A caller never takes a path or a feature's id apart: an id is opaque, a feature's directory
need not be named after its branch or sit one level deep, and what is recorded after a merge
may be inside that directory or beside it. `id_of` and `home_of` say what a path is.

A layout answers from what it read first (the features, the commits they are frozen at), so a
caller asks for one per question and takes a new one after a write.

Pure of the CLI: no `typer`, no console, no `fr.commands`.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from functools import cached_property
from pathlib import Path, PurePosixPath
from types import MappingProxyType
from typing import TYPE_CHECKING, Final, Literal, Protocol, overload

from fr.artifacts import paths
from fr.artifacts.bookkeeping import MERGE_RECORDS, Bookkeeping, Item, bookkeeping_in, shown_item

if TYPE_CHECKING:
    from fr.artifacts.view import FileProblem, ViewUnreachable
    from fr.placement.merged import MergedFeature, MergedView


class RowUnknownError(Exception):
    """Who owns a row, or which gate holds it, cannot be told: no change to it counts."""


Want = tuple[str, str, str]
"""What `Layout.files` reads: a feature id, a commit of the placement branch, a kind."""


@dataclass(frozen=True)
class Home:
    """Whose an artifact is: the feature, and whether it was recorded after its merge."""

    feature: str
    after_merge: bool = False


@dataclass(frozen=True)
class Version:
    """One commit that changed what is recorded for a feature: its committer time, and the
    text each file it changed had there, by the name `Layout.name_of` gives it."""

    when: int
    texts: Mapping[str, str]


@dataclass(frozen=True)
class Recorded:
    """What the pushed placement branch holds for a feature since its merge, of one kind."""

    texts: Mapping[str, str]
    """Name (`Layout.name_of`) -> text at the pushed tip."""
    versions: tuple[Version, ...]
    """Every commit that changed them, oldest first."""
    stray: tuple[str, ...] = ()
    """Files there that are not of the kind: a reader names each, and reads none."""


class Feature(Protocol):
    """One feature of the placement."""

    @property
    def id(self) -> str: ...
    @property
    def root(self) -> Path: ...
    @property
    def branch(self) -> str | None: ...
    @property
    def base(self) -> str | None:
        """The product commit its branch stood on when it started."""

    @property
    def heads(self) -> Sequence[str]:
        """The product heads fr recorded for it, oldest first."""

    @property
    def stamp(self) -> object:
        """A value that moves when the branch, base, heads or merge records do, cheap to take
        for every feature. Taken once, before any of those is read: an answer kept under it is
        then never an old one under a new value."""


class AsMerged(Protocol):
    """What the merged features said of their specs, for a judgement that the placement branch's
    later edits must not change. Each question raises `RowUnknownError` when the answer cannot
    be told: read nowhere, changed since the merge, or claimed by two features."""

    def roots(self) -> Mapping[str, Sequence[str]]:
        """Spec slug -> the features that hold the spec, by any name it has or had: where to
        look, never what it says. `ViewUnreachable` when they cannot be read."""

    def names(self, feature: str, spec: str) -> frozenset[str]:
        """Every name the spec *spec* that *feature* holds has, and had when it merged."""

    def deliverers(self, feature: str) -> tuple[str, ...]:
        """The other features that say they delivered the spec *feature* holds: whose pull
        request carries a gate of it cannot be told then (`owner_of_row`)."""

    def shapes_elsewhere(self, feature: str) -> list[str | None]:
        """The workflow shape of each run of another feature that delivered the spec *feature*
        holds, as that one merged; None for a run that names no shape."""


class Layout(Protocol):
    """The interface every reader and writer of fr's artifacts asks."""

    @property
    def placement(self) -> str:
        """`repo`, `quiet` or `stealth`."""

    @property
    def root(self) -> Path:
        """The directory the whole layout hangs from."""

    @property
    def own(self) -> str | None:
        """The feature this checkout writes; None under `repo` and for a checkout of none."""

    @property
    def own_parts(self) -> tuple[str, ...]:
        """The features that hold what this checkout's branch wrote: `own` first, then those a
        conversion made of other files of the same old directory. Empty without `own`."""

    @property
    def epic_root(self) -> Path:
        """The directory the epics and their journals hang from: shared by every feature
        outside `repo`, the root itself under it."""

    # --- a file and its id

    def path(self, kind: str, name: str = "", *, feature: str | None = None) -> Path:
        """The file or folder of the artifact *name* of *kind*, in *feature* (default: this
        checkout's own); with no name, where the kind is kept."""

    def shown(self, feature: str, name: str, *, recorded: bool = False) -> str:
        """How a message names the file *name* that the layout lists in *feature*'s directory
        (`FileProblem.key` and the keys of `files` and `every`); *recorded*: in what is
        recorded about the feature after its merge."""

    @property
    def features_dir(self) -> Path:
        """The directory every feature's own is in (the root under `repo`): to ask whether a
        path is inside the features, never to join onto."""

    def record_dir(self, feature: str) -> Path:
        """The directory of what is recorded about *feature* after its merge."""

    def bookkeeping(self, feature: str) -> Bookkeeping:
        """What fr keeps about *feature* itself: its branch, the product commit it started on,
        the product heads it has had and its merge records, to read or to record. Values, not
        files: how many files hold them is the layout's own."""

    def path_in(self, root: Path, kind: str, name: str = "") -> Path:
        """`path`, in the directory *root*, which the layout (or `features()`, `epic_root`,
        `emitted`) gave: a feature's directory, the epic root, or a checkout that is an
        artifact root by construction. For a caller that holds directories, not ids."""

    def rel(self, kind: str, name: str = "") -> str:
        """The same, as a command, a message or a cursor names it. `id_of` takes it back:
        `id_of(rel(kind, name)) == (kind, name)` for every artifact."""

    def emitted(self, rel: str, *, feature: str | None = None) -> Path:
        """The file a name that `rel` gives, or a run cursor recorded, stands for."""

    def id_of(self, path: Path | str) -> tuple[str, str] | None:
        """(kind, name) of the artifact *path* is or lies in; None when it is none. Takes a
        path, the form `name_of` gives and the one `rel` does."""

    def home_of(self, path: Path | str) -> Home | None:
        """Whose *path* is; None when no feature holds it."""

    def name_of(self, path: Path | str) -> str:
        """*path* below `root`, the form `id_of` and `home_of` also take."""

    def held(self, kind: str, *, feature: str | None = None) -> dict[str, Path]:
        """Name -> path of every artifact of *kind* on disk there, sorted by path."""

    def after_merge(self, feature: str, kind: str, name: str = "") -> Path:
        """Where what is recorded for *feature* after its merge goes."""

    # --- the features

    def features(self) -> Sequence[Feature]:
        """Every feature, sorted by id; under `repo` one, the checkout, with the id ``""``.
        One whose directory is a link out of the features directory is no feature here: see
        `linked_out`."""

    def linked_out(self) -> Mapping[str, Path]:
        """Id -> path of the entries of the features directory that resolve out of it (a link
        pushed to the placement branch). They are left out of `features`, so a reader of
        many features reads the others; whoever reports problems names them."""

    def feature_of_branch(self, branch: str) -> str | None:
        """The id of *branch*'s feature; None for text that can name no branch."""

    def feature_for_branch(self, branch: str) -> str:
        """`feature_of_branch`, refused (`SettingsError` naming the branch) when it is None:
        for a caller that is about to name a directory with it."""

    def slug_of_branch(self, branch: str) -> str:
        """*branch*'s isolation slug (`feat/a-b` -> `feat__a-b`), unchecked: what a message or
        an event names a feature by, never a directory."""

    def owner_of_row(self, feature: str, spec: str | None = None) -> str:
        """The feature whose PR carries the gate of a row of *spec* (a fragment's slug) that
        *feature* holds; with no *spec*, of *feature*'s own one. `RowUnknownError` when it
        cannot be told. Whether that feature merged is not judged here."""

    def carried_runs(self, feature: str) -> list[str] | None:
        """The run cursors to ask about *feature*'s specs when they are not its own files;
        None when they are. `RowUnknownError` when they cannot be read."""

    def as_merged(self, view: MergedView) -> AsMerged:
        """What the features of *view* said of their specs when they merged: for judging which
        gate holds a row, which no later edit of the placement branch may change."""

    def rows_merged(self, view: MergedView) -> MergedView:
        """*view* with the features whose acceptance ROWS are merged, each with the position the
        merge of its rows has, in that order, and what is wrong with a place they stand at among
        the notices. What belongs to no feature may be among them, under a name that
        `recorded`, `files` and `frozen_commits` take."""

    def find(self, kind: str, name: str) -> tuple[Path, Path] | None:
        """(the directory of the feature that holds it, the path) of the artifact *name* of
        *kind* that is there, in whichever feature; None when none holds it."""

    def known_as(self, kind: str, name: str) -> frozenset[str]:
        """Every name the artifact *name* of *kind* has or had: what a text written earlier
        (a row's origin, a run's record) may call it."""

    # --- what the placement branch holds, for many features at once

    def frozen_commits(
        self, features: Iterable[MergedFeature], kind: str
    ) -> dict[str, tuple[str | None, str | None]]:
        """Feature id -> (the placement commit its files of *kind* are frozen at, why there is
        none). `ViewUnreachable` when the history cannot be read."""

    def frozen_commit(self, feature: MergedFeature, kind: str) -> tuple[str | None, str | None]:
        """`frozen_commits` of one, its failure as the reason."""

    def files(self, wants: Iterable[Want]) -> dict[Want, dict[str, str] | ViewUnreachable]:
        """For each of *wants*, name (`name_of`, so `id_of` says which artifact) -> text of
        every file that belongs to an artifact of that kind there, or why they cannot be
        read."""

    def versions(self, features: Iterable[str], kind: str) -> dict[str, dict[str, list[str]]]:
        """Feature id -> its files of *kind* (`files`' names), each with every text it ever had
        on the pushed branch, the newest first, one that is gone since included. Asked only for
        the features of `rows_merged` whose rows nobody can place."""

    def recorded(self, features: Iterable[MergedFeature], kind: str) -> dict[str, Recorded]:
        """Feature id -> what was recorded for it after its merge, as pushed; a feature that
        never had any is left out. `ViewUnreachable` when one cannot be read."""

    def holders(self, kind: str) -> list[tuple[str, str]]:
        """(artifact name, feature) for every artifact of *kind*, live or archived, at the
        pushed tip, in the tree's order. `ViewUnreachable` when it cannot be read."""

    def every(
        self, kind: str, *, problems: list[FileProblem] | None = None
    ) -> dict[str, dict[str, str]]:
        """Feature id -> its files of *kind* at the ref, migrated in memory to this fr's
        shape; a feature with none is left out. A file is keyed by its artifact's name and
        the kind's suffix (`<name>.yaml`), one inside a folder by `<name>/<the rest>`. What
        cannot be read is added to *problems*, or raised when there is no such list
        (`ArtifactView.every`)."""


# --- today's paths -------------------------------------------------------------------

_ONE_FILE: Final = (
    (re.compile(r"(spec|epic)(-.+)?|journal-(archived-)?(specs|plans|debug|epics)"), ".md"),
    (re.compile(r"(run|usage)(-archived)?|change|acceptance-fragment|workflow|verification"),
     ".yaml"),
)  # fmt: skip
"""The kinds whose artifact is one file, and its suffix. Any other is the entry of that name."""
_BESIDE_A_RUN: Final = {
    "records": paths.RECORDS_SUFFIX,
    "shape": ".shape.md",
    "pr-body": ".pr-body.md",
    "heads": ".stealth.json",
}
"""What sits beside a run's cursor under its id, and the suffix of each."""


def _shapes() -> dict[str, tuple[str, str]]:
    """kind -> (the kind whose folder it is kept in, the suffix its name takes)."""
    out = {
        kind: (kind, next((s for rule, s in _ONE_FILE if rule.fullmatch(kind)), ""))
        for kind in paths.KIND_DIRS
    }
    for kind, s in _BESIDE_A_RUN.items():
        out[kind] = ("run", s)
        out[f"{kind}-archived"] = ("run-archived", s)
    return out


_SHAPES: Final[Mapping[str, tuple[str, str]]] = MappingProxyType(_shapes())
_PLANS: Final = frozenset(paths.PLAN_HOME_KINDS)
_JOURNAL_TREES: Final = ("journal", "journal-archived")
_FILES_OF_CONFIG: Final = frozenset({"plan-config", "models", "trackers"})
GATE_PASSES: Final = "gate-passes"
MERGED: Final = "merged"
_BOOKKEEPING: Final = {f"{GATE_PASSES}.yaml": GATE_PASSES, MERGE_RECORDS: MERGED}


def _by_folder() -> tuple[tuple[str, tuple[tuple[str, str], ...]], ...]:
    """Each folder, the deepest first, with the (suffix, kind)s kept there, longest first."""
    out: dict[str, list[tuple[str, str]]] = {}
    for kind, (home, suffix) in _SHAPES.items():
        out.setdefault(paths.KIND_DIRS[home], []).append((suffix, kind))
    deepest = sorted(out, key=lambda f: (-f.count("/"), f))
    return tuple((f, tuple(sorted(out[f], key=lambda t: -len(t[0])))) for f in deepest)


_FOLDERS: Final = _by_folder()


def repo_rel(kind: str, name: str = "") -> str:
    """The path of the artifact *name* of *kind* below an artifact root, which is the checkout
    under `repo`; with no name, the folder the kind is kept in. No placement is read: for the
    product branch's own tree and for what a cursor or a message names."""
    home, suffix = _SHAPES.get(kind, (kind, ""))
    folder = paths._known(home, paths.KIND_DIRS)
    return f"{folder}/{name}{suffix}" if name else folder


def _archived_folders() -> tuple[str, ...]:
    """The live folders that have an archived twin: plans, specs, journals, runs, usage."""
    top = f"{paths.ARTIFACT_ROOT}/"
    return tuple(
        sorted(
            rel
            for rel in paths.KIND_DIRS.values()
            if rel.startswith(top)
            and "/" not in (name := rel.removeprefix(top))
            and f"{paths.KIND_DIRS['archive']}/{name}" in paths.KIND_DIRS.values()
        )
    )


def archived_rel(rel: str) -> str | None:
    """Where `fr archive` moves the artifact at *rel* (below an artifact root) to, or None
    when it never moves it: a path in a folder with no archived twin, or one that already is
    archived. Nothing is read."""
    top = f"{paths.ARTIFACT_ROOT}/"
    for folder in _archived_folders():
        if rel.startswith(f"{folder}/"):
            return f"{paths.KIND_DIRS['archive']}/{rel[len(top) :]}"
    return None


def file_rel(kind: str, file: str) -> str:
    """The name below an artifact root of *file*, a name as `Layout.held`, `files` and the
    view list it in *kind*'s folder, suffix and any folder inside it kept. For a message or a
    cursor; nothing is read."""
    home, _ = _SHAPES.get(kind, (kind, ""))
    return f"{paths._known(home, paths.KIND_DIRS)}/{file}"


def repo_rels(kind: str) -> tuple[str, ...]:
    """The folder of *kind* below an artifact root, then the same folder below the old root
    (spec 2026-12-09-quiet-cutover R48): a merged feature's root is never rewritten, so one
    written before the rename is read under the old name. One for a kind below neither."""
    old = paths.to_old_root(repo_rel(kind))
    return (repo_rel(kind),) if old is None else (repo_rel(kind), old)


def id_of_rel(rel: str) -> tuple[str, str] | None:
    """(kind, name) of the artifact that *rel*, below an artifact root, is or lies in."""
    rel = paths.from_old_root(rel) or rel
    for folder, kinds in _FOLDERS:
        if rel == folder:
            kind = kinds[0][1]
            return (kind, "") if kind in _FILES_OF_CONFIG else None
        if not rel.startswith(f"{folder}/"):
            continue
        entry, _, inside = rel.removeprefix(f"{folder}/").partition("/")
        for suffix, kind in kinds:
            if not suffix or (
                entry.endswith(suffix) and len(entry) > len(suffix)
                and (not inside or suffix == paths.RECORDS_SUFFIX)
            ):  # fmt: skip
                return kind, entry.removesuffix(suffix)
        return None
    return None


def is_one_file(kind: str) -> bool:
    """Whether an artifact of *kind* is one file in its folder, not a folder of its own."""
    return _SHAPES.get(kind, (kind, ""))[1] not in ("", paths.RECORDS_SUFFIX)


@dataclass(frozen=True)
class TodayTree:
    """Names in the tree of a placement's ref, relative to its top: what a reader of git
    objects lists and shows. *base* is the directory the placement's root is at there."""

    placement: str
    base: str = ""

    def _at(self, rel: str) -> str:
        return f"{self.base}/{rel}" if self.base else rel

    @property
    def features(self) -> str:
        """The directory that holds every feature; empty under `repo`."""
        return "" if self.placement == paths.REPO else self._at(paths.FEATURES_DIR)

    @property
    def ledgers(self) -> str:
        """The directory of what is recorded after a merge; empty under `repo`."""
        return "" if self.placement == paths.REPO else self._at(paths.LEDGER_DIR)

    @property
    def epics(self) -> str:
        """The epic root; empty under `repo`, whose epics are below the tree itself."""
        return "" if self.placement == paths.REPO else self._at(paths.EPIC_ROOT_DIR)

    def feature(self, fid: str) -> str:
        return f"{self.features}/{fid}" if self.features else ""

    def ledger(self, fid: str) -> str:
        return f"{self.ledgers}/{fid}" if self.ledgers else ""

    def owner_file(self, fid: str) -> str:
        """The file that names the branch of the feature *fid*."""
        return f"{self.feature(fid)}/{shown_item('owner')}"

    def merge_records(self, entry: str) -> str:
        """The file of the merge records of *entry*, a feature's own name in the tree; at the
        tree's top under `repo`, where it is empty."""
        return f"{entry}/{MERGE_RECORDS}" if entry else self._at(MERGE_RECORDS)

    @property
    def places(self) -> tuple[str, ...]:
        """The directories that hold every artifact of every feature, what was recorded after
        a merge included: what to list for all of them."""
        return tuple(p for p in (self.features, self.ledgers) if p)

    def artifact_of(self, name: str) -> tuple[str, str] | None:
        """(kind, name) of the artifact the file *name* below one of `places` is or lies in."""
        for place in self.places:
            if name.startswith(f"{place}/"):
                return id_of_rel(name.removeprefix(f"{place}/").partition("/")[2])
        return None

    def recorded_after_merge(self, name: str) -> bool:
        """Whether *name* holds something recorded about a feature after its merge."""
        return bool(self.ledgers) and name.startswith(f"{self.ledgers}/")

    def tops(self, *, epics: bool = False) -> tuple[str, ...]:
        """The top-level entries of the placement's tree that hold artifacts: the features'
        directory and the records', and the epic root with *epics*."""
        out = (paths.FEATURES_DIR, paths.LEDGER_DIR)
        return (*out, paths.EPIC_ROOT_DIR) if epics else out

    def by_branch(self, branch: str) -> str:
        """The name of *branch*'s feature in the tree; `SettingsError` for a branch that is
        no safe feature id."""
        return self.feature(paths.checked_feature_id(branch))

    def in_entry(self, entry: str, kind: str) -> str:
        """The folder of *kind* inside *entry*, a feature's (or a record's) own name in the
        tree as `feature`, `ledger` and a listing give it."""
        return f"{entry}/{repo_rel(kind)}"

    def holds(self, name: str) -> bool:
        """Whether *name* is inside some feature's own directory."""
        features = self.features
        return bool(features) and name.startswith(f"{features}/") and name != f"{features}/"

    def split(self, name: str) -> tuple[str, str]:
        """(feature id, the rest) of a *name* below `features`."""
        fid, _, rest = name.removeprefix(f"{self.features}/").partition("/")
        return fid, rest


Tree = TodayTree
"""The type of what `tree_of` gives."""


def tree_of(placement: str, base: str = "") -> TodayTree:
    """The names in the tree of *placement*'s ref, *base* being the directory its root is at
    there: what a reader of git objects lists and shows. Nothing is read."""
    return TodayTree(placement, base)


def tree_around(placement: str, entry: str) -> TodayTree:
    """The tree whose feature *entry* is, a feature's own name in it: `tree_of` for a caller
    that holds one feature's directory and not the placement's root."""
    base = PurePosixPath(entry).parent.parent.as_posix()
    return TodayTree(placement, "" if base == "." else base)


def feature_for_branch(branch: str) -> str:
    """*branch*'s feature id, `SettingsError` unless it is one safe path segment."""
    return paths.checked_feature_id(branch)


def slug_of_branch(branch: str) -> str:
    """*branch*'s isolation slug, unchecked: what a name or a message uses."""
    return paths.feature_id(branch)


def record_glob(file: str) -> str:
    """The locator of *file* in every feature's record directory (`Registry` locators)."""
    return f"{paths.LEDGER_DIR}/*/{file}"


FEATURE_FILE: Final = "feature.yaml"
"""A feature's own record in the clean layout (`fr.artifacts.feature_kind`)."""


def feature_file_glob() -> str:
    """The locator of every `feature.yaml` below the placement root, in the clean layout: a
    feature is two directories deep, a month and a name."""
    return f"{paths.FEATURES_DIR}/*/*/{FEATURE_FILE}"


def readme_layout_text() -> str:
    """The README's account of the directories of the placement branch."""
    return (
        f"- `{paths.FEATURES_DIR}/<feature>/`: one directory for each feature, named from its "
        "branch. It\n"
        "  holds the feature's spec, plan, journals, run state and acceptance rows. When the\n"
        "  feature merges, its directory is frozen.\n"
        f"- `{paths.LEDGER_DIR}/<feature>/`: what fr records about a feature after it merged, "
        "such as an\n"
        "  acceptance amendment or a gate pass. The frozen directory never changes.\n"
        f"- `{paths.EPIC_ROOT_DIR}/`: the epics and their journals, shared by every feature. "
        "An epic\n"
        "  changes here until it closes."
    )


def readme_done_text(closed_file: str) -> str:
    """The README's account of when a feature and an epic are done."""
    return (
        f"- A feature is done when its `{paths.FEATURES_DIR}/<feature>/{MERGE_RECORDS}` holds a "
        "record\n"
        "  with `closeout: true`. fr writes that record when it closes the feature out. fr does\n"
        "  not validate or migrate a done feature's files again: they are history.\n"
        f"- An epic is done when `{paths.EPIC_ROOT_DIR}/{closed_file}` holds a record for it. "
        "Run\n"
        "  `fr epic close <slug>` to add that record."
    )


def feature_at(path: Path) -> str | None:
    """The feature whose root *path* is in, from the path alone; None when it is in none."""
    parts = Path(path).parts
    at = parts.index(paths.FEATURES_DIR) + 1 if paths.FEATURES_DIR in parts else len(parts)
    return parts[at] if at < len(parts) else None


def fragment_after_merge(path: Path) -> bool:
    """Whether *path*, an acceptance fragment, is one recorded after its feature's merge, from
    the path alone."""
    parents = Path(path).parents
    return len(parents) > 5 and parents[4].name == paths.LEDGER_DIR


def _checked(fid: str) -> str:
    """*fid*, refused when it is not one path segment: it may come from the placement branch,
    which others can push."""
    from fr.artifacts.view import unsafe_path
    from fr.settings import SettingsError

    if not fid or "/" in fid or "\0" in fid or unsafe_path(fid):
        raise SettingsError(f"{fid!r} is not a feature id")
    return fid


def _inside_features(features: Path, fid: str) -> Path:
    """`features/<fid>`, refused when it resolves out of the features directory: a symlink
    pushed to the placement branch must not take a read or a write elsewhere."""
    from fr.settings import SettingsError

    found = features / fid
    if not found.resolve().is_relative_to(features.resolve()):
        raise SettingsError(f"{fid!r} is a link outside the features directory")
    return found


@dataclass(frozen=True)
class TodayFeature:
    """A feature root as fr writes it today: `OWNER`, `BASE` and `HEADS` beside the files.
    Each is read when it is asked for, the first time, and after the stamp."""

    id: str
    root: Path
    top: Path
    """The placement's root."""

    @cached_property
    def branch(self) -> str | None:
        from fr.placement.quiet import owner_of

        _ = self.stamp
        return owner_of(self.top, self.id) if self.id else None

    @cached_property
    def base(self) -> str | None:
        _ = self.stamp
        return bookkeeping_in(self.root).base

    @cached_property
    def heads(self) -> tuple[str, ...]:
        from fr.placement.merged import owned_heads

        _ = self.stamp
        return tuple(owned_heads(self.root))

    @cached_property
    def stamp(self) -> object:
        """The size and change time of the bookkeeping, and of the runs' folder, where stealth
        keeps the heads it pushed (`stat` only)."""
        try:
            runs = (self.root / repo_rel("run")).stat()
        except OSError:
            return bookkeeping_in(self.root).stamp, None
        return bookkeeping_in(self.root).stamp, (runs.st_size, runs.st_mtime_ns)


@dataclass
class TodayLayout:
    """Today's paths, under all three placements."""

    product: Path
    """The product checkout that asks."""
    _space: Callable[[], paths.ArtifactSpace]
    _placement: Callable[[], str] | None = None
    """The placement, when it can be told without the space."""
    _born: dict[str, list[str]] | None = field(default=None, init=False)
    _frozen: dict[str, tuple[str | None, str | None]] = field(default_factory=dict, init=False)

    @cached_property
    def space(self) -> paths.ArtifactSpace:
        """The space, found at the first question that needs it: finding a writer's makes the
        worktree, and a refusal is raised where the answer is used."""
        return self._space()

    @property
    def placement(self) -> str:
        return self._placement() if self._placement is not None else self.space.placement

    @property
    def root(self) -> Path:
        return self.space.root

    @property
    def own(self) -> str | None:
        return self.space.feature

    @property
    def own_parts(self) -> tuple[str, ...]:
        return (self.own,) if self.own is not None else ()

    @property
    def epic_root(self) -> Path:
        return self.root if self.space.placement == paths.REPO else self.root / paths.EPIC_ROOT_DIR

    def _below(self, feature: str | None) -> Path:
        if feature is None or self.space.placement == paths.REPO:
            return paths.feature_root(self.space)
        return _inside_features(self.root / paths.FEATURES_DIR, _checked(feature))

    def path(self, kind: str, name: str = "", *, feature: str | None = None) -> Path:
        rel = repo_rel(kind, name)
        if kind in paths.CONFIG_KINDS:
            return paths.config_kind_path(self.product, kind) / Path(rel).relative_to(
                paths.KIND_DIRS[kind]
            )
        if kind in paths.EPIC_KINDS and self.space.placement != paths.REPO:
            return self.root / paths.EPIC_ROOT_DIR / rel
        return self._below(feature) / rel

    def path_in(self, root: Path, kind: str, name: str = "") -> Path:
        return layout_at(root).path(kind, name)

    def shown(self, feature: str, name: str, *, recorded: bool = False) -> str:
        return shown_name(feature, name, recorded=recorded)

    @property
    def features_dir(self) -> Path:
        return self.root if self.space.placement == paths.REPO else self.root / paths.FEATURES_DIR

    def record_dir(self, feature: str) -> Path:
        return paths.ledger_root(self.space, feature)

    def bookkeeping(self, feature: str) -> Bookkeeping:
        return bookkeeping_in(self._below(_checked(feature)))

    def rel(self, kind: str, name: str = "") -> str:
        return repo_rel(kind, name)

    def emitted(self, rel: str, *, feature: str | None = None) -> Path:
        return self._below(feature) / rel

    def name_of(self, path: Path | str) -> str:
        if isinstance(path, str):
            return path
        for there, root in ((path, self.root), (path.resolve(), self.root.resolve())):
            if there.is_relative_to(root):
                return there.relative_to(root).as_posix()
        return path.as_posix()

    def _placed(self, path: Path | str) -> tuple[str, str, str]:
        """(the directory below the root that holds every such root, the feature, the rest)."""
        name = self.name_of(path)
        if self.space.placement == paths.REPO:
            return "", "", name
        top, _, rest = name.partition("/")
        if top in (paths.FEATURES_DIR, paths.LEDGER_DIR):
            fid, _, below = rest.partition("/")
            return top, fid, below
        if top == paths.EPIC_ROOT_DIR:
            return top, "", rest
        return "", "", name

    def id_of(self, path: Path | str) -> tuple[str, str] | None:
        top, _, below = self._placed(path)
        if top and below in _BOOKKEEPING:
            return _BOOKKEEPING[below], ""
        return id_of_rel(below)

    def home_of(self, path: Path | str) -> Home | None:
        top, fid, below = self._placed(path)
        return Home(fid, top == paths.LEDGER_DIR) if fid and below else None

    def held(self, kind: str, *, feature: str | None = None) -> dict[str, Path]:
        folder = self.path(kind, feature=feature)
        if not folder.is_dir():
            return {}
        if kind in _JOURNAL_TREES:
            return {p.relative_to(folder).as_posix(): p for p in sorted(folder.glob("**/*.md"))}
        if kind in _PLANS:
            return {p.name: p for p in sorted(folder.iterdir()) if (p / "_meta.yaml").exists()}
        suffix = _SHAPES[kind][1]
        found = sorted(folder.glob(f"*{suffix}"))
        if suffix not in ("", paths.RECORDS_SUFFIX):  # an artifact that is one file
            found = [p for p in found if p.is_file()]
        return {p.name.removesuffix(suffix): p for p in found}

    def after_merge(self, feature: str, kind: str, name: str = "") -> Path:
        if kind == MERGED:
            return self.bookkeeping(feature).merge_records
        ledger = paths.ledger_root(self.space, feature)
        return ledger / (f"{GATE_PASSES}.yaml" if kind == GATE_PASSES else repo_rel(kind, name))

    # --- the features

    def features(self) -> Sequence[TodayFeature]:
        return self._features

    @cached_property
    def _features(self) -> tuple[TodayFeature, ...]:
        repo = self.space.placement == paths.REPO
        return tuple(
            TodayFeature("" if repo else root.name, root, self.root)
            for root in paths.feature_roots(self.space)
            if repo or root.name not in self.linked_out()
        )

    @cached_property
    def _linked_out(self) -> dict[str, Path]:
        if self.space.placement == paths.REPO:
            return {}
        features = (self.root / paths.FEATURES_DIR).resolve()
        return {
            root.name: root
            for root in paths.feature_roots(self.space)
            if not root.resolve().is_relative_to(features)
        }

    def linked_out(self) -> Mapping[str, Path]:
        return self._linked_out

    def feature_of_branch(self, branch: str) -> str | None:
        from fr.settings import SettingsError

        try:
            return paths.checked_feature_id(branch)
        except SettingsError:
            return None

    def feature_for_branch(self, branch: str) -> str:
        return paths.checked_feature_id(branch)

    def slug_of_branch(self, branch: str) -> str:
        return paths.feature_id(branch)

    def owner_of_row(self, feature: str, spec: str | None = None) -> str:
        """A row the move to quiet filed under `moved/<slug>`, a branch that never existed, is
        owned by the one feature whose run, as the move carried it, emitted the spec *spec*.
        Judged by what the move wrote, never by merge order (a spec often merged before the
        run that built it) and never by a record written since. With none, or several, whose
        label counts cannot be told. Any other row is its own feature's."""
        moved = self._moved(feature)
        if moved is None:
            return feature
        spec = spec or moved
        owners = sorted(
            fid
            for fid, texts in self._carried().items()
            if any(spec in emitted_specs(text)[1] for text in texts)
        )
        if len(owners) != 1:
            raise RowUnknownError(
                f"several runs emitted spec {spec} ({', '.join(owners)})"
                if owners
                else f"no run the move carried emitted spec {spec}"
            )
        if self._moved(owners[0]) is not None:
            raise RowUnknownError(f"{owners[0]}, whose run emitted spec {spec}, is not merged")
        return owners[0]

    def carried_runs(self, feature: str) -> list[str] | None:
        if self._moved(feature) is None:
            return None
        return [text for texts in self._carried().values() for text in texts]

    def as_merged(self, view: MergedView) -> AsMerged:
        return PlainAsMerged(self)

    def rows_merged(self, view: MergedView) -> MergedView:
        return view

    def versions(self, features: Iterable[str], kind: str) -> dict[str, dict[str, list[str]]]:
        return {}  # `rows_merged` places every row

    def find(self, kind: str, name: str) -> tuple[Path, Path] | None:
        there = Path.is_dir if kind in _PLANS else Path.is_file
        roots = (f.root for f in self._features)
        return next(((r, p) for r in roots if there(p := self.path_in(r, kind, name))), None)

    def known_as(self, kind: str, name: str) -> frozenset[str]:
        return frozenset({name})

    def _moved(self, feature: str) -> str | None:
        """The slug of a feature the move made for artifacts no run names (its branch,
        `moved/<slug>`, never existed); None for any other feature."""
        from fr.placement.move import MOVED

        found = next((f for f in self._features if f.id == feature), None)
        head, _, slug = ((found.branch if found is not None else None) or "").partition("/")
        return slug if head == MOVED else None

    def _carried(self) -> dict[str, list[str]]:
        """Feature id -> its run cursors, for every root the move made, as it made them."""
        from fr.artifacts.view import ViewUnreachable
        from fr.placement.merged import moved_cursors

        if self._born is None:
            try:
                found = moved_cursors(self._features[0].root, self.space.placement)
            except ViewUnreachable as e:
                raise RowUnknownError(f"the runs the move carried cannot be read ({e})") from e
            self._born = {fid: list(texts.values()) for fid, texts in found.items()}
        return self._born

    # --- what the placement branch holds

    def frozen_commits(
        self, features: Iterable[MergedFeature], kind: str
    ) -> dict[str, tuple[str | None, str | None]]:
        """Today a feature's files all froze together, at its merge: *kind* changes nothing,
        and what one call found the next one knows."""
        from fr.placement.merged import frozen_commits

        asked = list(features)
        new = [f for f in asked if f.feature not in self._frozen]
        if new:
            self._frozen |= frozen_commits(new, self.space.placement, self.product)
        return {f.feature: self._frozen[f.feature] for f in asked}

    def frozen_commit(self, feature: MergedFeature, kind: str) -> tuple[str | None, str | None]:
        from fr.placement.merged import frozen_commit

        if feature.feature not in self._frozen:
            return frozen_commit(feature, self.space.placement, self.product)
        return self._frozen[feature.feature]

    def files(self, wants: Iterable[Want]) -> dict[Want, dict[str, str] | ViewUnreachable]:
        from fr.placement.merged import files_at_each

        at = {
            (fid, commit, kind): [(self._below(fid), commit, rel) for rel in repo_rels(kind)]
            for fid, commit, kind in wants
        }
        got = files_at_each([a for each in at.values() for a in each], self.space.placement)
        out: dict[Want, dict[str, str] | ViewUnreachable] = {}
        for want, each in at.items():
            top, texts = self.name_of(self._below(want[0])), {}
            failed: ViewUnreachable | None = None
            for a in each:
                files = got[a]
                if not isinstance(files, dict):
                    failed = failed or files
                    continue
                for rel, text in files.items():
                    if (id_of_rel(rel) or ("",))[0] == want[2]:
                        texts[rel if top == "." else f"{top}/{rel}"] = text
            out[want] = failed if failed is not None else dict(sorted(texts.items()))
        return out

    def recorded(self, features: Iterable[MergedFeature], kind: str) -> dict[str, Recorded]:
        from fr.placement.ledger_read import read_recorded

        return read_recorded(self.space, features, repo_rel(kind), _SHAPES[kind][1])

    def holders(self, kind: str) -> list[tuple[str, str]]:
        from fr.artifacts.view import ViewUnreachable, _ls
        from fr.placement.merged import _rel, pushed_ref

        if not self._features:
            return []
        root = self._features[0].root
        pushed = pushed_ref(root, self.space.placement)
        if pushed is None:
            raise ViewUnreachable(f"git names no pushed ref of the placement branch for {root}")
        base = PurePosixPath(_rel(root, pushed[0])).parent.as_posix()
        out: list[tuple[str, str]] = []
        for name in _ls(*pushed, base):
            fid, _, rel = name.removeprefix(f"{base}/").partition("/")
            found = id_of_rel(rel)
            if found is not None and found[0] in (kind, f"{kind}-archived"):
                out.append((found[1], fid))
        return out

    def every(
        self, kind: str, *, problems: list[FileProblem] | None = None
    ) -> dict[str, dict[str, str]]:
        from fr.artifacts.view import view_for

        return view_for(self.product).every(kind, problems=problems)


def spec_slug_of(name: str) -> str:
    """The slug that a row's origin and a fragment's `feature:` name the spec *name* by."""
    from fr.acceptance.fragment import fragment_slug_for_spec

    return fragment_slug_for_spec(f"{name}.md")


@dataclass
class PlainAsMerged:
    """`AsMerged` where a spec has one name."""

    layout: Layout

    def roots(self) -> Mapping[str, Sequence[str]]:
        out: dict[str, list[str]] = {}
        for name, fid in self.layout.holders("spec"):
            out.setdefault(spec_slug_of(name), []).append(fid)
        return out

    def names(self, feature: str, spec: str) -> frozenset[str]:
        return frozenset({spec})

    def deliverers(self, feature: str) -> tuple[str, ...]:
        return ()

    def shapes_elsewhere(self, feature: str) -> list[str | None]:
        return []


def emitted_by(layout: Layout, text: str) -> tuple[str | None, set[str]]:
    """`emitted_specs`, with each spec's slug also as *layout* names the file it wrote."""
    shape, files = _emitted(text)
    held = [f[1] for p in files if (f := layout.id_of(p)) is not None and f[0] == "spec"]
    return shape, {*map(_slug_of_path, files), *map(spec_slug_of, held)}


def _slug_of_path(path: str) -> str:
    from fr.acceptance.fragment import fragment_slug_for_spec

    return fragment_slug_for_spec(path)


def emitted_specs(text: str) -> tuple[str | None, set[str]]:
    """(the workflow shape, the slugs of the specs its steps emitted) of a run cursor of any
    version. One that is no cursor raises `RowUnknownError`: a possible owner that went
    unread would leave the others looking like the only one."""
    shape, specs = _emitted(text)
    return shape, {_slug_of_path(s) for s in specs}


def _emitted(text: str) -> tuple[str | None, list[str]]:
    """(the workflow shape, the spec files its steps emitted) of `emitted_specs`' cursor."""
    import yaml

    try:
        data = yaml.safe_load(text)
        steps = data["steps"]
        emitted = [record.get("emitted") for record in steps.values()]
        specs = [e.get("spec") for e in emitted if e is not None]
        if odd := [s for s in specs if not isinstance(s, str | None)]:
            raise ValueError(f"a step emitted the spec {str(odd[0])[:80]!r}, which is no path")
    except (
        yaml.YAMLError, ValueError, LookupError, AttributeError, TypeError, RecursionError,
    ) as e:  # fmt: skip
        raise RowUnknownError(f"a run cursor cannot be read ({type(e).__name__}: {e})") from e
    shape = data.get("workflow")
    return (
        shape.partition("@")[0] if isinstance(shape, str) else None,
        [s for s in specs if isinstance(s, str)],
    )


# --- which layout ----------------------------------------------------------------------


@overload
def layout_for(repo_root: Path, *, read_only: Literal[True]) -> Layout: ...


@overload
def layout_for(repo_root: Path, *, create: bool = True) -> TodayLayout: ...


def layout_for(repo_root: Path, *, read_only: bool = False, create: bool = True) -> Layout:
    """The layout of the checkout at *repo_root*. *read_only*: a reader's, which makes no
    worktree and reads the pushed branch when none is there. Under quiet and stealth that is
    the clean layout, over a local conversion when the branch is not converted yet
    (`fr.placement.unconverted`). *create*: `paths.space_for`'s, for a writer's, which is
    today's form until the writers are turned over."""
    root = Path(repo_root)
    if read_only:
        placement = paths.outside_repo(root)
        if placement is not None:
            from fr.placement.unconverted import reader_layout

            return reader_layout(root, placement)
        return TodayLayout(root, lambda: paths.read_space(root))
    return TodayLayout(
        root,
        lambda: paths.space_for(root, create=create),
        lambda: paths.outside_repo(root) or paths.REPO,
    )


def layout_as_written(repo_root: Path) -> TodayLayout:
    """The files of the checkout at *repo_root* where its WRITERS put them, for a read that a
    write depends on (what it validates, what it names, what it closes out) and for what
    judges the files themselves. It makes no worktree (`paths.read_space`).

    The one place that keeps the old quiet layout reachable for a read: it goes when the
    writers are turned over, and its callers then ask `layout_for(read_only=True)`."""
    root = Path(repo_root)
    return TodayLayout(root, lambda: paths.read_space(root))


def first_name(layout: Layout, kind: str, name: str) -> str:
    """The name fr's records call the artifact *name* of *kind* by: the one it had before a
    conversion, when it had one, since what was written then (an issue's key, an owed entry, a
    cursor) keeps it."""
    return min(layout.known_as(kind, name) - {name}, default=name)


def feature_holding(
    repo_root: Path, kind: str, name: str
) -> tuple[TodayFeature, Path | None] | None:
    """Under quiet or stealth, the feature that holds the artifact *name* of *kind* when this
    checkout's own does not, and the product checkout that feature belongs to (None for the
    checkout: its workspace is gone). None under `repo`, when this checkout's own feature
    holds it, or when no feature does. What a base clone's close-out reads a merged feature's
    run with: its own feature is the default branch, which holds no run (R23). More than one
    holder raises `paths.AmbiguousArtifactError`: never whichever sorts first (review F8 of
    PR #1437)."""
    root = Path(repo_root)
    if paths.outside_repo(root) is None:
        return None
    layout = layout_for(root, create=False)
    if layout.path(kind, name).exists():
        return None
    holders = [f for f in layout.features() if layout.path(kind, name, feature=f.id).exists()]
    if len(holders) > 1:
        raise paths.AmbiguousArtifactError(
            f"{repo_rel(kind, name)} is held by more than one feature: "
            + ", ".join(f"{h.id} ({h.root})" for h in holders)
        )
    if holders:
        return holders[0], paths.product_checkout_for(holders[0].root, layout.root)
    return None


def layout_of(space: paths.ArtifactSpace, product: Path | None = None) -> TodayLayout:
    """The layout of *space*, asked by the product checkout *product* (default: its root)."""
    return TodayLayout(product or space.root, lambda: space)


def shown_name(feature: str, name: str = "", *, recorded: bool = False) -> str:
    """How a message names *name* in *feature*'s directory (or, *recorded*, in what is
    recorded about it after its merge), from a layout's root. Nothing is read."""
    return f"{paths.LEDGER_DIR if recorded else paths.FEATURES_DIR}/{feature}/{name}".rstrip("/")


def shown_bookkeeping(feature: str, item: Item) -> str:
    """How a message names the file that holds *item* of *feature*'s bookkeeping, from a
    layout's root. Nothing is read."""
    return shown_name(feature, shown_item(item))


def layout_over(root: Path, placement: str, feature: str | None = None) -> TodayLayout:
    """The layout of a root in hand that is not a product checkout: the placement's own (the
    `fr` worktree, a tracking clone), *feature* being the one it writes; under `repo` a
    directory laid out as a checkout is, such as one feature's own directory."""
    return layout_of(paths.ArtifactSpace(placement, Path(root), feature))


def layout_at(root: Path) -> TodayLayout:
    """The layout below *root*, which already is an artifact root, with no placement read."""
    return layout_of(paths.ArtifactSpace(paths.REPO, Path(root)))


def __getattr__(name: str) -> object:
    """`CleanLayout` and `clean_over` live in `fr.artifacts.clean_layout` (the clean layout of
    the placement branch is a module of its own); they are named here for a reader who looks
    for every layout in one place, and imported when asked for, since that module imports this
    one."""
    if name in ("CleanLayout", "clean_over"):
        from fr.artifacts import clean_layout

        return getattr(clean_layout, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


__all__ = [
    "Feature",
    "Home",
    "Layout",
    "Recorded",
    "RowUnknownError",
    "TodayLayout",
    "TodayTree",
    "Version",
    "Want",
    "emitted_specs",
    "feature_at",
    "fragment_after_merge",
    "id_of_rel",
    "is_one_file",
    "layout_as_written",
    "layout_at",
    "layout_for",
    "layout_of",
    "repo_rel",
    "repo_rels",
]

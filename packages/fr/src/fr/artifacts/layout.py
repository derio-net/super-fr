"""Where every artifact is, and what a path names (spec 2026-12-12-fr-branch-layout R13).

Every reader and writer asks a `Layout`: which file an id is, which id a file is, which
features there are, who owns a row, and what a merged feature held. No other module builds an
artifact path or takes one apart.

Three ways to get one:

- `layout_for(root)`: the layout of the checkout at *root*, for a writer; `read_only=True`
  for a reader, which never makes a worktree;
- `layout_of(space, product)`: of an `ArtifactSpace` a caller already holds;
- `layout_at(root)`: of a directory that already is an artifact root by construction (an
  exported tree, the product checkout's own history), with no placement read.

`TodayLayout` is the layout under `repo`. `CleanLayout` (`fr.artifacts.clean_layout`, spec
2026-12-12-fr-branch-layout) is the one under quiet and stealth: a writer's refuses a branch
that still has the old layout, and a reader's is over a conversion of it made locally
(`fr.placement.unconverted`). What a layout reads, it reads for many features at once (gh#2024):
the questions about a merged feature take every feature a caller has, and git is asked once.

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
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path
from types import MappingProxyType
from typing import TYPE_CHECKING, Final, Protocol

from fr.artifacts import paths
from fr.artifacts.bookkeeping import MERGE_RECORDS, Bookkeeping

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
    def records(self) -> str | None:
        """The text of its merge records; None when it has none."""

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

    def start(self) -> str:
        """`own`, whose directory is there when this returns: for a command that writes, before
        it makes an id. Empty under `repo`."""

    @property
    def archives(self) -> bool:
        """Whether a finished artifact is moved to an archive of its own: only under `repo`."""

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

    def new_name(self, kind: str, name: str, *, begin: bool = True) -> str:
        """The id of the artifact that a command makes in this checkout's own feature and that
        its operator calls *name*; the feature's directory is there when this returns, unless
        *begin* is false: then it is the id it would have now. Under `repo`, *name* itself."""

    def name_of(self, path: Path | str) -> str:
        """*path* below `root`, the form `id_of` and `home_of` also take."""

    def held(self, kind: str, *, feature: str | None = None) -> dict[str, Path]:
        """Name -> path of every artifact of *kind* on disk there, sorted by path."""

    def after_merge(self, feature: str, kind: str, name: str = "") -> Path:
        """Where what is recorded for *feature* after its merge goes."""

    def journal_parts(self, kind: str, name: str) -> list[Path]:
        """The files that hold the journal *name* of the live *kind*, in the order they are
        read, whether or not they are there: at least one."""

    def renamed_from(self, kind: str, name: str) -> list[Path]:
        """Where that journal was before its plan was renamed; `repo` keeps no such record."""

    # --- the features

    def features(self) -> Sequence[Feature]:
        """Every feature, sorted by id; under `repo` one, the checkout, with the id ``""``.
        One whose directory is a link out of the features directory is no feature here: see
        `linked_out`."""

    def linked_out(self) -> Mapping[str, Path]:
        """Id -> path of the entries of the features directory that resolve out of it (a link
        pushed to the placement branch). They are left out of `features`, so a reader of
        many features reads the others; whoever reports problems names them."""

    def feature_of_branch(self, branch: str, *, fork: str | None = None) -> str | None:
        """The id of *branch*'s feature (of the fork owner *fork*, when it is a fork's): the one
        that has not merged, else the newest. None when it has none."""

    def feature_for_branch(self, branch: str, *, fork: str | None = None) -> str:
        """The id of *branch*'s feature that has not merged, or the one a new directory for it
        would have; `SettingsError` naming a branch that can name none."""

    def slug_of_branch(self, branch: str) -> str:
        """*branch*'s isolation slug (`feat/a-b` -> `feat__a-b`), unchecked: what a message or
        an event names a feature by, never a directory."""

    def owner_of_row(self, feature: str, spec: str | None = None) -> str:
        """The feature whose PR carries the gate of a row of *spec* (a fragment's slug) that
        *feature* holds; with no *spec*, of *feature*'s own one. `RowUnknownError` when it
        cannot be told. Whether that feature merged is not judged here."""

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
    "followup": ".followup.yml",
    "tester-results": ".tester-results.yml",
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
    """Names in the tree of the product branch under `repo`, relative to its top: what a
    reader of git objects lists and shows. The tree itself is the one feature, so every
    directory of features is empty here."""

    placement: str = paths.REPO
    base: str = ""

    @property
    def features(self) -> str:
        return ""

    @property
    def epics(self) -> str:
        return ""

    @property
    def places(self) -> tuple[str, ...]:
        return ()

    def feature(self, fid: str) -> str:
        return ""

    def merge_records(self, entry: str) -> str:
        return MERGE_RECORDS

    def artifact_of(self, name: str) -> tuple[str, str] | None:
        return id_of_rel(name)

    def recorded_after_merge(self, name: str) -> bool:
        return False

    def holds(self, name: str) -> bool:
        return False

    def split(self, name: str) -> tuple[str, str]:
        return "", name

    def tops(self, *, epics: bool = False) -> tuple[str, ...]:
        return ()


class Tree(Protocol):
    """Names in the tree of the placement's ref, relative to its top: what a reader of git
    objects lists and shows. *base* is the directory the placement's root is at there."""

    @property
    def placement(self) -> str: ...
    @property
    def base(self) -> str: ...
    @property
    def features(self) -> str:
        """The directory that holds every feature; empty under `repo`."""

    @property
    def epics(self) -> str:
        """The epic root; empty under `repo`, whose epics are below the tree itself."""

    @property
    def places(self) -> tuple[str, ...]:
        """The directories that hold every artifact of every feature, what was recorded after
        a merge included: what to list for all of them."""

    def feature(self, fid: str) -> str:
        """The directory of the feature *fid*; empty under `repo`."""

    def merge_records(self, entry: str) -> str:
        """The file of the merge records of *entry*, a feature's own name in the tree."""

    def artifact_of(self, name: str) -> tuple[str, str] | None:
        """(kind, name) of the artifact the file *name* below one of `places` is or lies in."""

    def recorded_after_merge(self, name: str) -> bool:
        """Whether *name* holds something recorded about a feature after its merge."""

    def holds(self, name: str) -> bool:
        """Whether *name* is inside some feature's own directory."""

    def split(self, name: str) -> tuple[str, str]:
        """(feature id, the rest) of a *name* below `features`."""

    def tops(self, *, epics: bool = False) -> tuple[str, ...]:
        """The top-level entries of the placement's tree that hold artifacts, the epic root
        with *epics*."""


def tree_of(placement: str, base: str = "") -> Tree:
    """The names in the tree of *placement*'s ref, *base* being the directory its root is at
    there: what a reader of git objects lists and shows. Nothing is read."""
    if placement == paths.REPO:
        return TodayTree()
    from fr.artifacts.clean_layout import CleanTree

    return CleanTree(placement, base)


FEATURE_FILE: Final = "feature.yaml"
"""A feature's own record in the clean layout (`fr.artifacts.feature_kind`)."""


README_DIRECTORIES: Final = (
    "features/",
    "feature.yaml",
    "spec.md",
    "plans/",
    "runs/",
    "debug/",
    "evidence/",
    "after-merge/",
    "epics/",
    "repo/",
)
"""Each directory (and the file that names a feature's branch) the README explains;
`tests/unit/test_placement_readme.py` holds the tree to it."""


def readme_layout_text() -> str:
    """The README's account of the placement branch, for a reader who does not use fr."""
    return (
        f"- `{paths.FEATURES_DIR}/`: one directory for each piece of work, grouped by the month\n"
        "  in which fr first wrote for it: `features/<YYYY-MM>/<name>/`. The name comes from the\n"
        "  git branch of the work. Nobody makes these directories by hand.\n"
        f"  - `{FEATURE_FILE}`: which git branch the work is on, and the commits fr has seen\n"
        "    on it.\n"
        "  - `spec.md`: what the work is meant to do, with its test plan. Beside it are its\n"
        "    journal and its acceptance rows.\n"
        "  - `plans/`: how the work is split into phases. One folder for each plan.\n"
        "  - `runs/`: the state of each run of fr on this work, its step records and its usage.\n"
        "  - `debug/`: notes of a debugging session.\n"
        "  - `evidence/`: files that show a result, such as a log or a screenshot.\n"
        "  - `after-merge/`: what fr records after the branch has merged. Everything else in\n"
        "    the directory is then frozen, so this folder is the only place that still changes.\n"
        f"- `{paths.EPIC_ROOT_DIR}/`: epics, which are larger goals made of several pieces of\n"
        "  work, with their journals. They are shared by all features. An epic changes here\n"
        "  until it closes.\n"
        f"- `{paths.REPO}/`: what belongs to no single feature, such as audits, brainstorms and\n"
        "  the acceptance rows that have no feature of their own.\n"
        "\n"
        "You never need to browse this tree to learn the state of the work. Ask `fr`.\n"
        "`fr status` lists the open features first, ordered by month and name.\n"
        "`fr spec status <spec file>` shows the state of one feature: its spec and its plans.\n"
        "`fr debt` lists what the repository still owes.\n"
        "`fr spec show <feature>` prints where one feature's spec is."
    )


def readme_done_text(closed_file: str) -> str:
    """The README's account of when a feature and an epic are done."""
    return (
        f"- A feature is done when its "
        f"`{paths.FEATURES_DIR}/<feature>/after-merge/{MERGE_RECORDS}` holds a record\n"
        "  with `closeout: true`. fr writes that record when it closes the feature out. fr does\n"
        "  not validate or migrate a done feature's files again: they are history.\n"
        f"- An epic is done when `{paths.EPIC_ROOT_DIR}/{closed_file}` holds a record for it. "
        "Run\n"
        "  `fr epic close <slug>` to add that record."
    )


@dataclass(frozen=True)
class CheckoutFeature:
    """The one feature there is under `repo`: the checkout itself."""

    root: Path
    id: str = ""
    branch: str | None = None
    base: str | None = None
    heads: tuple[str, ...] = ()
    records: str | None = None
    stamp: object = None


@dataclass
class TodayLayout:
    """Today's paths, under `repo`: every artifact below the checkout's own root."""

    product: Path
    """The product checkout that asks."""
    _space: Callable[[], paths.ArtifactSpace]

    @cached_property
    def space(self) -> paths.ArtifactSpace:
        """The space, found at the first question that needs it: a refusal is raised where the
        answer is used."""
        return self._space()

    @property
    def placement(self) -> str:
        return paths.REPO

    @property
    def root(self) -> Path:
        return self.space.root

    @property
    def own(self) -> str | None:
        return None

    @property
    def own_parts(self) -> tuple[str, ...]:
        return ()

    def start(self) -> str:
        return ""

    @property
    def archives(self) -> bool:
        return True

    @property
    def epic_root(self) -> Path:
        return self.root

    def path(self, kind: str, name: str = "", *, feature: str | None = None) -> Path:
        rel = repo_rel(kind, name)
        if kind in paths.CONFIG_KINDS:
            return paths.config_kind_path(self.product, kind) / Path(rel).relative_to(
                paths.KIND_DIRS[kind]
            )
        return self.root / rel

    def path_in(self, root: Path, kind: str, name: str = "") -> Path:
        return Path(root) / repo_rel(kind, name)

    def shown(self, feature: str, name: str, *, recorded: bool = False) -> str:
        return name

    @property
    def features_dir(self) -> Path:
        return self.root

    def record_dir(self, feature: str) -> Path:
        from fr.settings import SettingsError

        raise SettingsError("placement repo records nothing about a feature after its merge")

    def bookkeeping(self, feature: str) -> Bookkeeping:
        from fr.settings import SettingsError

        raise SettingsError("placement repo keeps no bookkeeping about a feature")

    def rel(self, kind: str, name: str = "") -> str:
        return repo_rel(kind, name)

    def emitted(self, rel: str, *, feature: str | None = None) -> Path:
        return self.root / rel

    def name_of(self, path: Path | str) -> str:
        if isinstance(path, str):
            return path
        for there, root in ((path, self.root), (path.resolve(), self.root.resolve())):
            if there.is_relative_to(root):
                return there.relative_to(root).as_posix()
        return path.as_posix()

    def id_of(self, path: Path | str) -> tuple[str, str] | None:
        return id_of_rel(self.name_of(path))

    def home_of(self, path: Path | str) -> Home | None:
        return None

    def held(self, kind: str, *, feature: str | None = None) -> dict[str, Path]:
        return held_in(self.path(kind), kind)

    def after_merge(self, feature: str, kind: str, name: str = "") -> Path:
        return self.record_dir(feature)

    def new_name(self, kind: str, name: str, *, begin: bool = True) -> str:
        return name

    def journal_parts(self, kind: str, name: str) -> list[Path]:
        live = self.path(kind, name)
        kept = self.path(kind.replace("journal-", "journal-archived-", 1), name)
        return [kept if kept.exists() and not live.exists() else live]

    def renamed_from(self, kind: str, name: str) -> list[Path]:
        return []

    # --- the features

    def features(self) -> Sequence[CheckoutFeature]:
        return (CheckoutFeature(self.root),)

    def linked_out(self) -> Mapping[str, Path]:
        return {}

    def feature_of_branch(self, branch: str, *, fork: str | None = None) -> str | None:
        from fr.settings import SettingsError

        try:
            return paths.checked_feature_id(branch)
        except SettingsError:
            return None

    def feature_for_branch(self, branch: str, *, fork: str | None = None) -> str:
        return paths.checked_feature_id(branch)

    def slug_of_branch(self, branch: str) -> str:
        return paths.feature_id(branch)

    def owner_of_row(self, feature: str, spec: str | None = None) -> str:
        return feature

    def as_merged(self, view: MergedView) -> AsMerged:
        return PlainAsMerged(self)

    def rows_merged(self, view: MergedView) -> MergedView:
        return view

    def versions(self, features: Iterable[str], kind: str) -> dict[str, dict[str, list[str]]]:
        return {}  # `rows_merged` places every row

    def find(self, kind: str, name: str) -> tuple[Path, Path] | None:
        path = self.path(kind, name)
        there = path.is_dir() if kind in _PLANS else path.is_file()
        return (self.root, path) if there else None

    def known_as(self, kind: str, name: str) -> frozenset[str]:
        return frozenset({name})

    # --- what the placement branch holds: `repo` has none

    def frozen_commits(
        self, features: Iterable[MergedFeature], kind: str
    ) -> dict[str, tuple[str | None, str | None]]:
        return {}

    def frozen_commit(self, feature: MergedFeature, kind: str) -> tuple[str | None, str | None]:
        return None, None

    def files(self, wants: Iterable[Want]) -> dict[Want, dict[str, str] | ViewUnreachable]:
        return {}

    def recorded(self, features: Iterable[MergedFeature], kind: str) -> dict[str, Recorded]:
        return {}

    def holders(self, kind: str) -> list[tuple[str, str]]:
        return []

    def every(
        self, kind: str, *, problems: list[FileProblem] | None = None
    ) -> dict[str, dict[str, str]]:
        from fr.artifacts.view import view_for

        return view_for(self.product).every(kind, problems=problems)


def held_in(folder: Path, kind: str) -> dict[str, Path]:
    """Name -> path of every artifact of *kind* in *folder*, where today's layout keeps the
    kind, sorted by path."""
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


def held_here(layout: Layout, kind: str) -> dict[str, Path]:
    """Name -> path of every artifact of *kind* that this checkout's branch wrote: the whole
    checkout's under `repo`, none in a checkout of no feature."""
    if layout.archives:
        return layout.held(kind)
    return {n: p for fid in layout.own_parts for n, p in layout.held(kind, feature=fid).items()}


def plan_folders(layout: Layout, features: Iterable[str] = ("",)) -> dict[str, Path]:
    """Name -> folder of every plan of *features*; under `repo`, of the checkout, where a folder
    that holds no `_meta.yaml` yet is one too."""
    if layout.archives:
        top = layout.path("plan")
        return {p.name: p for p in sorted(top.iterdir()) if p.is_dir()} if top.is_dir() else {}
    return {n: p for fid in features for n, p in layout.held("plan", feature=fid).items()}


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

    from fr.artifacts.emitted import named
    from fr.run.model import current_run_schema_version

    try:
        data = yaml.safe_load(text)
        stamp = data.get("schema_version", 1)
        if type(stamp) is not int or not 1 <= stamp <= current_run_schema_version():
            raise ValueError(f"unsupported run schema_version: {stamp!r}")
        steps = data["steps"]
        emitted = [record.get("emitted") for record in steps.values()]
        specs = [e.get("spec") for e in emitted if e is not None]
        run = str(data.get("run"))
        if odd := [s for s in specs if not isinstance(s, str | None)]:
            raise ValueError(f"a step emitted the spec {str(odd[0])[:80]!r}, which is no path")
    except (
        yaml.YAMLError, ValueError, LookupError, AttributeError, TypeError, RecursionError,
    ) as e:  # fmt: skip
        raise RowUnknownError(f"a run cursor cannot be read ({type(e).__name__}: {e})") from e
    shape = data.get("workflow")
    return (
        shape if isinstance(shape, str) else None,
        [named("spec", s, run) for s in specs if isinstance(s, str)],
    )


# --- which layout ----------------------------------------------------------------------


def layout_for(repo_root: Path, *, read_only: bool = False, create: bool = True) -> Layout:
    """The layout of the checkout at *repo_root*. *read_only*: a reader's, which makes no
    worktree and reads the pushed branch when none is there; so is every one asked for by a
    command that only reads (`fr.placement.modes.reading`). Under quiet and stealth that is the
    clean layout, over a local conversion when the branch is not converted yet
    (`fr.placement.unconverted`), and a writer's refuses such a branch (R19). *create*:
    `paths.space_for`'s, for a writer's; without it nothing is made, the checkout's own feature
    included."""
    root = Path(repo_root)
    placement = paths.outside_repo(root)
    if placement is None:
        find = paths.read_space if read_only else lambda r: paths.space_for(r, create=create)
        return TodayLayout(root, lambda: find(root))
    from fr.placement.modes import is_reading

    if read_only or is_reading():
        from fr.placement.unconverted import reader_layout

        return reader_layout(root, placement)
    space = paths.space_for(root, create=create).usable()
    if not create:
        return layout_of(space, root)
    from fr.placement.own import writer_layout

    return writer_layout(space, root)


def first_name(layout: Layout, kind: str, name: str) -> str:
    """The name fr's records call the artifact *name* of *kind* by: the one it had before a
    conversion, when it had one, since what was written then (an issue's key, an owed entry, a
    cursor) keeps it."""
    return min(layout.known_as(kind, name) - {name}, default=name)


def names_run(layout: Layout, served: str, field: object, *, feature: str | None) -> bool:
    """Whether a run cursor that *layout* serves as *served* (in *feature*) may carry `run:
    <field>`. The layout, not the run, names the file, so the field is the run's id when the
    layout files that id at the same path: under `repo` only the file's own name; under the
    clean layout also the id the run had before its branch was converted (`formerly.runs`,
    #2000), which is not the `<month>-<folder>` it serves the file by. Any other field, an id
    another run or another feature has included, is no name of this file: the branch is
    unreviewed, so a cursor that names another run is read as no run (review p5-r5).

    `formerly.runs` is on that same unreviewed branch, so the id must name this file wherever
    it is looked up: in *feature*, and among every feature's ids, its own listed name too. An
    id that another feature also holds, as an old id or as the name its run is listed by, is
    ambiguous there, or names that feature's run, and is refused."""
    from fr.settings import SettingsError

    if not isinstance(field, str) or not field:
        return False
    try:
        there = layout.path("run", served, feature=feature)
        if field == served:  # its listed name, unless another feature answers to it too
            return layout.path("run", field) == there
        return (
            layout.path("run", field, feature=feature) == there
            and layout.path("run", field) == there
        )
    except SettingsError, paths.AmbiguousArtifactError:
        return False  # an id this feature never gave a run, or one several features hold


def feature_holding(repo_root: Path, kind: str, name: str) -> Holder | None:
    """Under quiet or stealth, the feature that holds the artifact *name* of *kind* when this
    checkout's own does not (R11). None under `repo`, when this checkout's own feature holds
    it, or when no feature does. What a base clone's close-out reads a merged feature's run
    with: its own feature is the default branch, which holds no run (R23). More than one holder
    raises `paths.AmbiguousArtifactError`: never whichever sorts first (review F8 of
    PR #1437)."""
    root = Path(repo_root)
    if paths.outside_repo(root) is None:
        return None
    layout = layout_for(root, read_only=True)
    found = layout.find(kind, name)
    home = layout.home_of(found[1]) if found is not None else None
    if found is None or home is None or home.feature == layout.own:
        return None
    feature = next((f for f in layout.features() if f.id == home.feature), None)
    return Holder(
        home.feature, found[0], feature.branch if feature is not None else None, layout.root
    )


@dataclass(frozen=True)
class Holder:
    """The feature another checkout writes, that holds what this one asked for."""

    id: str
    root: Path
    branch: str | None
    top: Path
    """The placement's root."""


def layout_of(space: paths.ArtifactSpace, product: Path | None = None) -> Layout:
    """The layout of *space*, asked by the product checkout *product* (default: its root)."""
    if space.placement == paths.REPO:
        return TodayLayout(Path(product or space.root), lambda: space)
    from fr.placement.own import layout_at_root

    root = space.usable().root
    return layout_at_root(space.placement, root, product, feature=space.feature)


def layout_over(root: Path, placement: str, feature: str | None = None) -> Layout:
    """The layout of a root in hand that is not a product checkout: the placement's own (the
    `fr` worktree, a tracking clone), *feature* being the one it writes; under `repo` a
    directory laid out as a checkout is."""
    return layout_of(paths.ArtifactSpace(placement, Path(root), feature))


def layout_at(root: Path) -> TodayLayout:
    """The layout below *root*, which already is an artifact root, with no placement read."""
    space = paths.ArtifactSpace(paths.REPO, Path(root))
    return TodayLayout(Path(root), lambda: space)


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
    "id_of_rel",
    "is_one_file",
    "layout_at",
    "layout_for",
    "layout_of",
    "names_run",
    "repo_rel",
    "repo_rels",
]


def feature_named(layout: Layout, name: str) -> str | None:
    """The id of the feature that *name* names itself, for one with no branch to name it by: its
    id, or the directory or the made-up branch (`moved/x`) it had before a conversion. None when
    none is named so; `AmbiguousArtifactError` when more than one is."""
    from fr.settings import SettingsError

    ids = {f.id for f in layout.features()}
    for text in (name, name.replace("/", "__")):
        try:
            home = layout.home_of(layout.after_merge(text, "merged"))
        except paths.AmbiguousArtifactError:
            raise
        except SettingsError:
            continue  # it names no feature
        if home is not None and home.feature in ids:
            return home.feature
    return None

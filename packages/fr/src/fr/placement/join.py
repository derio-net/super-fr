"""What belongs together: which files of the old quiet layout make one feature of the clean
one, and where each file goes (spec 2026-12-12-fr-branch-layout R14, R15, section D).

Pure: it is given what a commit of the placement branch holds (`OldTree`: each old directory
with the fr commit its files froze at, each file with the blobs it had, and the text of the few
files that name others) and answers with what the clean branch holds (`Joined`). It reads no
git, no disk and no clock, so the same tree gives the same answer anywhere; `fr.placement.
convert` reads the one and writes the other.

The old tree is input from whoever can push to the placement branch. An id, a branch or a path
in it is judged before it names anything, by the rules the clean layout itself reads by
(`feature_kind`'s models, `clean_layout.below`), and `read_old` is the one reader of its YAML.
A cursor or a plan that says nothing is placed by where it is; one that cannot be read, and a
file no rule covers, is an error that names it, all of them at once: nothing is dropped, and
nothing goes under a catch-all.

The old paths are spelled here because this module takes the old layout apart, once. It is one
of the homes `tests/unit/test_tripwire_artifact_paths.py` names.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Collection, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime
from typing import Any, Final, Literal

import yaml
from pydantic import ValidationError

from fr.artifacts import clean_names, paths
from fr.artifacts.bookkeeping import is_bookkeeping, is_full_sha
from fr.artifacts.clean_index import AFTER, LATE
from fr.artifacts.clean_layout import RUN_KINDS, below
from fr.artifacts.feature_kind import (
    FeatureFile,
    FeatureFileError,
    Formerly,
    MergeRecordPart,
    RepoFormerly,
    parse_repo_formerly,
    problems_of,
    render_feature,
    render_repo_formerly,
)
from fr.artifacts.layout import GATE_PASSES, id_of_rel, is_one_file, repo_rel
from fr.artifacts.view import unsafe_path
from fr.placement.pins import Mark, Pin, match
from fr.settings import SettingsError
from fr.yamlio import SafeLoader, safe_load

MOVED: Final = "moved"
"""`moved/<slug>`: the branch, which never existed, that the first move wrote for an artifact no
run named. No feature is on such a branch."""
DEFAULT_BRANCHES: Final = frozenset({"main", "master", "fr"})
"""A run on one of these, or on the repository's default branch, gives its feature no branch."""
MAX_OLD_TEXT: Final = 4 * 1024 * 1024
"""The longest file of the old tree whose YAML is read."""
KEPT: Final = ("README.md",)
"""Files at the placement's root that are no feature's and stay where they are."""
SWITCH: Final = "settings.yaml"
"""The switch fr read at the placement's root before 9.2: no reader asks for it there now, and
R1 leaves four names at the root, so it goes to `repo/`."""
_DROPPED: Final = ".gitkeep"
_V1: Final = ".v1-archive"
_DATED: Final = re.compile(r"(\d{4}-(?:0[1-9]|1[0-2]))-\d{2}(?:-|$)", re.ASCII)
_BEGUN: Final = re.compile(
    r"^<!-- fr:journal .*?\bcreated=(\d{4}-(?:0[1-9]|1[0-2]))-", re.M | re.ASCII
)
"""The date of a journal's first entry."""
_PHASE: Final = re.compile(r"\d+\.yaml", re.ASCII)
_UNREADABLE: Final = re.compile(r"[\x00-\x1f\x7f\\]")
"""What no path of the clean layout holds (`feature_kind`'s rule for an old one)."""
_ISO: Final = re.compile(r"\d{4}-\d{2}-\d{2}([T ][0-9:.]+(Z|[+-][0-9:]+)?)?", re.ASCII)
_NOTES: Final = f"{paths.ARTIFACT_ROOT}/debugging/"
_AUDITS: Final = f"{paths.ARTIFACT_ROOT}/audits/"
_BRAINSTORMS: Final = f"{paths.ARTIFACT_ROOT}/brainstorms/"
_EVIDENCE: Final = f"{paths.KIND_DIRS['acceptance']}/evidence/"
_LEGACY: Final = "legacy"
_LATE: Final = f"{AFTER}/{LATE}/"
_CLOSED: Final = "closed.yaml"


class JoinError(SettingsError):  # noqa: N818 - a refusal, named like the others
    """The old tree cannot be joined: each reason names its file."""

    def __init__(self, reasons: Sequence[str]) -> None:
        self.reasons = tuple(reasons)
        super().__init__(
            f"the placement branch cannot be read in the clean layout: {'; '.join(self.reasons)}"
        )


@dataclass(frozen=True)
class Version:
    """What a file held from one commit of the placement branch on."""

    when: int
    """The commit's date (seconds)."""
    blob: str


@dataclass(frozen=True)
class OldFile:
    """One file of the old tree."""

    path: str
    """Below the placement's root."""
    versions: tuple[Version, ...]
    """Oldest first; the last is what the tree holds."""
    text: str | None = None
    """Given for what names other files (`names_others`)."""
    gone: int | None = None
    """When it was taken away, for a file of which the tip holds none, that a reader still has
    to know of (`fr.placement.convert` says which)."""
    archive_path: str | None = None
    """A move's original plan file when the live path would lose historical numbering."""


@dataclass(frozen=True)
class State:
    """What an old directory said of its branch at one time, unjudged."""

    when: int
    branch: str | None
    base: str | None
    heads: tuple[str, ...]


@dataclass(frozen=True)
class OldDirectory:
    """One feature's directory in the old tree, and the fr commit its files froze at."""

    id: str
    branch: str | None
    """Its `OWNER`, unjudged."""
    base: str | None = None
    heads: tuple[str, ...] = ()
    records: tuple[tuple[int, str], ...] = ()
    """Each version of its merge records, oldest first: (the commit's date, the text)."""
    merged: str | None = None
    """The product commit its last record names, when the product's history holds it."""
    frozen_at: int | None = None
    """The date of the last commit of it at or before that merge; None when it has not merged,
    or when no commit of it is that old."""
    frozen: Mapping[str, str] = field(default_factory=dict)
    """What it held there: path below it -> blob, files that are gone since included."""
    born: int = 0
    """The date of its first commit."""
    absent: str | None = None
    """The commit its last record names, when this history does not hold it."""
    earlier: tuple[State, ...] = ()
    """What it said before what the tip says, oldest first."""


@dataclass(frozen=True)
class OldTree:
    directories: tuple[OldDirectory, ...]
    files: tuple[OldFile, ...]
    default_branch: str | None = None


How = Literal["journal", "replace", "rows", "legacy"]


@dataclass(frozen=True)
class Late:
    """What a file became after its feature merged: each version goes to `path`.

    `journal`: only the entries `frozen` does not hold (a version that is not `frozen` with
    entries after it goes to `otherwise` whole). `rows`: amendments, one list with those of the
    others at `path`. `legacy`: added to the rows at `path`."""

    path: str
    how: How
    old: str
    versions: tuple[Version, ...]
    frozen: str | None = None
    otherwise: str | None = None
    gone: int | None = None
    """When the file was taken away, if it was (`OldFile.gone`)."""


@dataclass(frozen=True)
class Placed:
    """One old file at its clean path, with the versions committed there, oldest first."""

    path: str
    old: str
    versions: tuple[Version, ...]
    gone: int | None = None


@dataclass(frozen=True)
class JoinedFeature:
    id: str
    rel: str
    """Its directory, below the placement's root."""
    file: FeatureFile
    born: int
    """The date of its first commit: where its part froze, or when it was first written."""
    files: tuple[Placed, ...]
    late: tuple[Late, ...]
    records: tuple[tuple[int, str], ...]
    """Each version of its merge records, as `OldDirectory.records`."""
    earlier: tuple[tuple[int, FeatureFile], ...] = ()
    """What its `feature.yaml` would have said before, with the date: whoever asks what a branch
    ever said of a merge asks it of the converted one too (`fr.placement.rows_stand`)."""


@dataclass(frozen=True)
class Joined:
    features: tuple[JoinedFeature, ...]
    shared: tuple[Placed, ...]
    """`epics/`, `repo/` and what stays at the root: none of it ever freezes."""
    shared_late: tuple[Late, ...]
    closed: tuple[tuple[int, str, str], ...]
    """`epics/<name>/closed.yaml`: (date, path, text)."""
    formerly: RepoFormerly
    never_started: tuple[str, ...] = ()
    """The features nobody ever worked on: only the move had said that they merged, so they
    come out as a spec that nobody has started (`_Started`)."""
    unjudged: tuple[tuple[str, str], ...] = ()
    """(feature, why) for each spec of which nothing says whether work on it began: its record
    is kept as it was."""

    def late(self) -> list[str]:
        """The old paths whose later version is under `after-merge/late/`, for the command."""
        return sorted(x.old for f in self.features for x in f.late if x.path.startswith(_LATE))


def names_others(rel: str) -> bool:
    """Whether the old file *rel* (below the placement's root) is one `join` reads the text of."""
    parts = rel.split("/", 2)
    if parts[0] == paths.EPIC_ROOT_DIR:
        return len(parts) == 2  # noqa: PLR2004 - `closed.yaml`
    if len(parts) < 3 or parts[0] not in (paths.FEATURES_DIR, paths.LEDGER_DIR):  # noqa: PLR2004
        return False
    kind, name, inside = classify(parts[2]) or ("", "", "")
    if kind.startswith("journal-"):  # one whose name has no date says when it was begun
        return not _DATED.match(name)
    return kind in ("run", "acceptance-fragment") or (kind == "plan" and inside == "_meta.yaml")


def only_moved(records: str) -> bool:
    """Whether the merge records *records* are the move's alone: it gave every directory it made
    a record, whether or not its work had begun, and nothing was closed or archived since."""
    try:
        rows = _merge_list(records)
    except ValueError:
        return False
    return bool(rows) and all(
        isinstance(r, dict) and r.get("moved") is True and not r.get("closeout")
        and not r.get("archived") for r in rows
    )  # fmt: skip


def says_progress(rel: str) -> bool:
    """Whether the old file *rel* (below the placement's root) is a phase of a plan: what says
    whether work began."""
    parts = rel.split("/", 2)
    found = classify(parts[2]) if parts[0] == paths.FEATURES_DIR and len(parts) > 2 else None  # noqa: PLR2004
    return found is not None and found[0] == "plan" and _PHASE.fullmatch(found[2]) is not None


def classify(rel: str) -> tuple[str, str, str] | None:
    """(kind, name, the path inside it) of the file *rel* below an old artifact root, an
    archived one as the live one and one below the root's older name as below the new; None
    when no kind covers it."""
    rel = paths.from_old_root(rel) or rel
    for folder, kind in ((_AUDITS, "audit"), (_BRAINSTORMS, "brainstorm"), (_EVIDENCE, "evidence")):
        if rel.startswith(folder):
            return kind, rel.removeprefix(folder), ""
    if rel.startswith(_NOTES):
        stem = rel.removeprefix(_NOTES).removesuffix(".md")
        return ("note", stem, "") if rel.endswith(".md") and "/" not in stem else None
    found = id_of_rel(rel)
    if found is None:
        return None
    kind, name = found
    if kind == "audit-archived":
        return "audit", rel.removeprefix(f"{paths.KIND_DIRS[kind]}/"), ""
    if kind == "plan-legacy-archived":
        return "old-plan", rel.removeprefix(f"{paths.KIND_DIRS[kind]}/"), ""
    kind = kind.replace("-legacy-archived", "").replace("-archived", "")
    folder = next(
        f"{paths.KIND_DIRS[k]}/" for k in (found[0], "run-archived" if "-archived" in found[0] else
        "run") if k in paths.KIND_DIRS
    )  # fmt: skip
    entry, _, inside = rel.removeprefix(folder).partition("/")
    if kind == "plan":
        if entry.endswith(_V1) and not inside:
            return "old-plan", entry, ""
        return ("plan", entry, inside) if inside else None
    if kind == "records":
        return (kind, name, inside) if inside else None
    return (kind, name, "") if is_one_file(kind) and not inside and name else None


_SHARED: Final = {"audit": "audits", "brainstorm": "brainstorms", "old-plan": "old-plans"}


def shared_place(rel: str) -> str | None:
    """Where the old file *rel* is when its kind is no feature's (rule 7); None for another."""
    kind, name, _ = classify(rel) or ("", "", "")
    return f"{_REPO}/{_SHARED[kind]}/{name}" if kind in _SHARED else None


def _epic_file(rest: str) -> str | None:
    """The clean path of the epic's file that is at *rest* below the old `epics/`."""
    found = classify(rest)
    kinds = {"epic": "epic.md", "journal-epics": "journal.md"}
    if found is None or found[0] not in kinds or not clean_names.is_segment(found[1]):
        return None
    return f"{paths.EPIC_ROOT_DIR}/{found[1]}/{kinds[found[0]]}"


def _artifact(rel: str) -> tuple[str, str, str] | None:
    """`classify`, for a file of a feature's directory: an epic has none."""
    found = classify(rel)
    return None if found is None or found[0] in ("epic", "journal-epics") else found


def covered(path: str) -> bool:
    """Whether a rule says where the file *path* (below the old placement's root) belongs, as
    far as its name tells."""
    if unsafe_path(path) or _UNREADABLE.search(path):
        return False
    head, _, rest = path.partition("/")
    if path.rpartition("/")[2] == _DROPPED:
        return True
    if not rest:
        return head in (*KEPT, SWITCH)
    if head == paths.EPIC_ROOT_DIR:
        return rest == _CLOSED or _epic_file(rest) is not None
    rel = rest.partition("/")[2]
    if not rel or head not in (paths.FEATURES_DIR, paths.LEDGER_DIR):
        return False
    own = is_bookkeeping(rel) if head == paths.FEATURES_DIR else rel == f"{GATE_PASSES}.yaml"
    return own or _artifact(rel) is not None


_STAYS_GONE: Final = ("usage", "epic")
"""Of the kinds with a directory of their own, those whose files are not what a merge is judged
by."""


def lost(directories: Iterable[OldDirectory], held: Collection[str]) -> list[tuple[str, str]]:
    """(directory, path below it) of each file that a merged directory froze, of which *held*,
    the files of the tip, has no copy anywhere: its rows, its spec, its cursor, its plan and its
    journals are what merged, whoever took them away. Of several copies, the one that merged
    last. A step's record is not among them: fr takes it away itself."""
    there: set[tuple[str, str, str]] = set()
    for path in held:
        head, _, rest = path.partition("/")
        if head == paths.FEATURES_DIR and (found := classify(rest.partition("/")[2])) is not None:
            there.add(found)
    out = []
    for d in sorted(directories, key=lambda d: (-(d.frozen_at or 0), d.id)):
        for rel in sorted(d.frozen) if d.frozen_at is not None else ():
            found = classify(rel)
            if found is None or found in there or f"{paths.FEATURES_DIR}/{d.id}/{rel}" in held:
                continue
            if found[0] in paths.KIND_DIRS and found[0] not in _STAYS_GONE:
                there.add(found)
                out.append((d.id, rel))
    return sorted(out)


def _is_date(text: str) -> bool:
    if not _ISO.fullmatch(text):
        return False
    try:
        datetime.fromisoformat(text)
    except ValueError:
        return False
    return True


_NAMED_AS_SPEC: Final = ("spec", "acceptance-fragment", "journal-specs")
"""The kinds a feature has one of, named for its spec: the first there gives `formerly.spec`, and
one of another name keeps its old path beside it."""


def _spec_slug(name: str) -> str:
    return name.removesuffix("-design")


def _named_for(kind: str, spec: str | None) -> str:
    """The path that fr itself gives the artifact of *kind* of the spec *spec*: one that had
    another, a spec whose file is not called `<spec>-design.md`, keeps its own beside it, so the
    way back (`fr.placement.move_back`) finds it."""
    return repo_rel(kind, f"{spec}{'-design' if kind == 'spec' else ''}")


def _named(value: object, kind: str) -> str | None:
    """The name of the artifact of *kind* that *value*, a path a cursor or a plan records (or a
    bare name), names; None for anything else."""
    if not isinstance(value, str) or not value.strip() or "\0" in value:
        return None
    text = value.strip().rpartition(":")[2].rstrip("/")
    if "/" not in text:
        return text.removesuffix(".md")
    found = id_of_rel(text)
    if found is None:
        return None
    return found[1] if found[0].replace("-legacy-archived", "").replace(
        "-archived", "") == kind else None  # fmt: skip


def read_old(text: str) -> Any:
    """What a YAML file of the old tree holds; `ValueError` saying in a line why it cannot be
    read. fr writes no alias, and one is refused: a few nested ones stand for more than any
    machine holds, and whatever compares, prints or writes the answer would spell it out."""
    if len(text) > MAX_OLD_TEXT:
        raise ValueError(f"it is longer than {MAX_OLD_TEXT} characters")
    try:
        if "*" in text and any(
            isinstance(e, yaml.AliasEvent) for e in yaml.parse(text, SafeLoader)
        ):
            raise ValueError("it has a YAML alias, which fr never writes")
        return safe_load(text)
    except Exception as e:  # somebody else's text: YAML's constructors raise whatever they meet
        raise ValueError(" ".join(str(e).split())[:200] or type(e).__name__) from e


def _strings(node: object) -> Iterator[str]:
    """Every text in *node*, keys too."""
    waiting = [node]
    while waiting:
        found = waiting.pop()
        if isinstance(found, str):
            yield found
        elif isinstance(found, dict):
            waiting += [*found.values(), *found.keys()]
        elif isinstance(found, list | tuple | set):
            waiting += found


# --- the pieces while they are being joined ------------------------------------------------


@dataclass
class _Item:
    """One file, and what it is in the old layout."""

    file: OldFile
    directory: str
    rel: str
    kind: str
    name: str
    inside: str

    @property
    def key(self) -> tuple[str, str]:
        return self.directory, self.name


@dataclass
class _Run:
    directory: str
    name: str
    branch: str | None
    spec: str | None
    plan: str | None
    debug: frozenset[str]
    started: str

    @property
    def order(self) -> tuple[str, str, str, str]:
        return self.name[:10] if _DATED.match(self.name) else "9", self.started, self.name, (
            self.directory
        )  # fmt: skip


@dataclass
class _Feature:
    number: int
    anchor: str
    """The old directory its branch, base, heads and place in the merge order come from."""
    branch: str | None = None
    spec: str | None = None
    """The spec its runs built."""
    runs: list[_Run] = field(default_factory=list)
    titles: list[tuple[int, str]] = field(default_factory=list)
    """(rank, old name): what it is named and dated by when it has no branch."""
    items: list[_Item] = field(default_factory=list)
    delivers: _Feature | None = None
    apart: bool = False
    """Its directory's branch has another feature, so this one is named for its title."""
    month: str = ""
    name: str = ""

    def has(self, kind: str) -> bool:
        return any(i.kind == kind for i in self.items)

    @property
    def id(self) -> str:
        return f"{self.month}-{self.name}"


def _rank(kind: str) -> int | None:
    """How much the name of an artifact of *kind* says what its feature is called, 0 the most;
    None for what says nothing of it."""
    if kind in ("run", "spec"):
        return int(kind == "spec")
    if kind == "plan":
        return 2
    if kind.startswith("journal-") and not kind.endswith("debug"):
        return 3
    if kind == "acceptance-fragment":
        return 3
    return 4 if kind in ("journal-debug", "note") else None


class _Join:
    """The rules of section D, first match first."""

    def __init__(self, tree: OldTree, pins: Sequence[Pin] = ()) -> None:
        self.tree = tree
        self.pins = pins
        self.pinned: dict[int, Pin] = {}
        """A feature's number -> the one it was in the tree converted before."""
        self.dirs = {d.id: d for d in tree.directories}
        self.problems: list[str] = []
        self.features: list[_Feature] = []
        self.items: list[_Item] = []
        self.ledger: list[_Item] = []
        self.shared: list[tuple[OldFile, str, str]] = []
        """(file, the directory it came from, its clean path)."""
        self.copies: list[tuple[OldFile, str, str]] = []
        """The files whose place another, equal one has already."""
        self.closed: list[tuple[int, str, str]] = []
        self.homes: dict[str, dict[tuple[str, str], _Feature]] = {}
        """kind -> (old directory, old name) -> the feature that has it."""
        self.loaded: dict[str, Mapping[str, Any]] = {}
        self.claims: dict[str, _Feature] = {}
        """A branch's own old directory -> its feature, when it is one feature's."""

    # --- reading the old tree

    def read(self) -> None:
        for file in sorted(self.tree.files, key=lambda f: f.path):
            head, _, rest = file.path.partition("/")
            if unsafe_path(file.path) or _UNREADABLE.search(file.path):
                self.uncovered(file, "its path cannot be trusted")
            elif file.path.rpartition("/")[2] == _DROPPED:
                continue
            elif not rest:
                if head in KEPT:
                    self.shared.append((file, "", head))
                elif head == SWITCH:
                    self._share(file, "", f"{_REPO}/{SWITCH}")
                else:
                    self.uncovered(file)
            elif head == paths.EPIC_ROOT_DIR:
                self._epic(file, rest)
            elif head in (paths.FEATURES_DIR, paths.LEDGER_DIR):
                self._of_a_feature(file, head == paths.LEDGER_DIR, *rest.partition("/")[::2])
            else:
                self.uncovered(file)

    def load(self, file: OldFile) -> Mapping[str, Any]:
        """*file*'s YAML as a mapping; an empty one when it holds nothing. One that cannot be
        read is a problem: what it would have joined is not known."""
        if file.path not in self.loaded:
            data: Any = None
            try:
                data = read_old(file.text or "")
                if data is not None and not isinstance(data, dict):
                    raise ValueError("it is not a mapping")
            except ValueError as e:
                data = None
                self.uncovered(file, f"it cannot be read: {e}")
            self.loaded[file.path] = data or {}
        return self.loaded[file.path]

    def uncovered(self, file: OldFile, why: str = "no rule says where it belongs") -> None:
        self.problems.append(f"{file.path!r}: {why}")

    def _of_a_feature(self, file: OldFile, recorded: bool, fid: str, rel: str) -> None:
        if not rel or fid not in self.dirs:
            self.uncovered(file)
            return
        if is_bookkeeping(rel) and not recorded:
            return  # carried by `OldDirectory`
        if recorded and rel == f"{GATE_PASSES}.yaml":
            self.ledger.append(_Item(file, fid, rel, GATE_PASSES, "", ""))
            return
        found = _artifact(rel)
        if found is None:
            self.uncovered(file)
            return
        item = _Item(file, fid, rel, *found)
        (self.ledger if recorded else self.items).append(item)

    def _epic(self, file: OldFile, rest: str) -> None:
        if rest == _CLOSED:
            self._closed(file)
        elif (path := _epic_file(rest)) is not None:
            self._share(file, "", path)
        else:
            self.uncovered(file)

    def _closed(self, file: OldFile) -> None:
        """One list of every closed epic becomes a file beside each epic (R8)."""
        from fr.epic.model import EpicError
        from fr.epic.root import closed_record, parse_closed

        try:
            read_old(file.text or "")
            records = parse_closed(file.text or "", file.path)
        except (ValueError, EpicError) as e:
            self.uncovered(file, f"it cannot be read: {e}")
            return
        for slug, when in sorted(records.items()):
            if not clean_names.is_segment(slug):
                self.uncovered(file, f"{slug[:100]!r} is not an epic's name")
                continue
            if not _is_date(when):
                self.uncovered(file, f"{when[:100]!r} is not when {slug!r} closed")
                continue
            where = f"{paths.EPIC_ROOT_DIR}/{slug}/{_CLOSED}"
            self.closed.append((file.versions[-1].when, where, closed_record(slug, when)))

    def _share(self, file: OldFile, directory: str, path: str) -> None:
        for other, _, taken in self.shared:
            if taken.casefold() == path.casefold():
                if other.versions[-1].blob != file.versions[-1].blob:
                    self.uncovered(file, f"{other.path!r} has the same place, {path}")
                else:  # its old path is kept all the same
                    self.copies.append((file, directory, taken))
                return
        self.shared.append((file, directory, path))

    # --- the rules

    def start(self, anchor: str, branch: str | None = None, spec: str | None = None) -> _Feature:
        made = _Feature(len(self.features), anchor, branch, spec)
        self.features.append(made)
        return made

    def apart(self, directory: str) -> _Feature:
        """A feature of its own, made of what nothing in *directory* joined: of the same branch,
        when the directory has one, as its base and heads are (section D)."""
        made = self.start(directory, self.branch_of(directory))
        made.apart = True
        return made

    def take(self, feature: _Feature, item: _Item) -> None:
        feature.items.append(item)
        home = _spec_slug(item.name) if item.kind == "spec" else item.name
        self.homes.setdefault(item.kind, {}).setdefault((item.directory, home), feature)
        rank = _rank(item.kind)
        if rank is not None:
            feature.titles.append((rank, _spec_slug(item.name)))

    def find(self, kind: str, directory: str, name: str) -> _Feature | None:
        """The feature that has the artifact *name* of *kind*: the copy in *directory* first,
        then the earliest feature's."""
        homes = self.homes.get(kind, {})
        if (directory, name) in homes:
            return homes[directory, name]
        others = [f for (_, n), f in homes.items() if n == name]
        return min(others, key=lambda f: f.number) if others else None

    def branch_of(self, directory: str) -> str | None:
        """The branch that owns an old directory; None for a name the first move made up, for
        one that cannot be a branch's, and for the default branch."""
        return self._judged(self.dirs[directory].branch)

    def _judged(self, text: object) -> str | None:
        branch = text.strip() if isinstance(text, str) else ""
        if paths.unsafe_branch(branch) is not None or branch.startswith(f"{MOVED}/"):
            return None
        if branch in DEFAULT_BRANCHES or branch == self.tree.default_branch:
            return None
        try:
            clean_names.name_of_branch(branch)
        except clean_names.NamingError:
            return None
        return branch

    def join(self) -> None:
        self._runs()
        self._branches()
        self._specs()
        self._plans()
        self._fragments()
        self._spec_journals()
        self._followers()
        self._name()
        self._debug()
        self._evidence()
        self._shared_kinds()
        self._gone()
        self.began = _Started(self)

    def of(self, *kinds: str) -> list[_Item]:
        return [i for i in self.items if i.kind in kinds and i.file.gone is None]

    def _as_before(self, features: list[_Feature], item: tuple[str, str, str]) -> list[_Feature]:
        """Those of *features* that may have the artifact *item* (directory, kind, old name): all
        of them, unless the tree converted before gave it to a feature; then those that share a
        run with that one. One more run in a checkout takes nothing from a merged feature."""
        directory, kind, name = item
        held = [p for p in self.pins if (kind, name) in p.marks]
        held = [p for p in held if directory in p.directories] or held
        if not held:
            return features
        runs = {run for pin in held for run in pin.runs}
        return [f for f in features if any(r.name in runs for r in f.runs)]

    def _runs(self) -> None:
        """Rule 1. Runs of one branch share a feature only when they built the same spec."""
        metas = {i.key: i for i in self.of("plan") if i.inside == "_meta.yaml"}
        self.plan_spec = {k: _named(self.load(i.file).get("spec"), "spec")
                          for k, i in metas.items()}  # fmt: skip
        runs = []
        for item in self.of("run"):
            cursor = self.load(item.file)
            steps = cursor.get("steps")
            emitted: dict[str, object] = {}
            debug: set[str] = set()
            for step in steps.values() if isinstance(steps, dict) else ():
                gave = step.get("emitted") if isinstance(step, dict) else None
                if isinstance(gave, dict):
                    emitted.update({k: v for k, v in gave.items() if k in ("spec", "plan")})
                    debug |= {n for v in (gave.get("debug"),) if (n := _named(v, "journal-debug"))}
            plan = _named(emitted.get("plan"), "plan")
            spec = _named(emitted.get("spec"), "spec")
            if spec is None and plan is not None:
                spec = self._spec_of_plan(item.directory, plan)
            branch, started = cursor.get("branch"), cursor.get("started")
            began = str(started) if isinstance(started, str | date) else ""
            runs.append(
                (_Run(item.directory, item.name, self._judged(branch) if isinstance(branch, str)
                      else self.branch_of(item.directory), _spec_slug(spec) if spec else None, plan,
                      frozenset(debug), began), item)
            )  # fmt: skip
        groups: dict[tuple[str | None, ...], _Feature] = {}
        for run, item in sorted(runs, key=lambda r: r[0].order):
            key: tuple[str | None, ...] = (run.branch, run.spec)
            if run.branch is None:  # the default branch is many pieces of work, not one
                key = (None, run.spec or run.plan or f"{run.directory}/{run.name}")
            if key not in groups:
                groups[key] = self.start(run.directory, run.branch, run.spec)
            groups[key].runs.append(run)
            self.take(groups[key], item)

    def _spec_of_plan(self, directory: str, plan: str) -> str | None:
        if (directory, plan) in self.plan_spec:
            return self.plan_spec[directory, plan]
        return next((s for (_, p), s in sorted(self.plan_spec.items()) if p == plan), None)

    def _branches(self) -> None:
        """One old directory was one branch. One that holds no run is still its branch's."""
        held: dict[str, list[_Feature]] = {}
        for feature in self.features:
            for run in feature.runs:
                if feature not in held.setdefault(run.directory, []):
                    held[run.directory].append(feature)
        for fid in sorted(self.dirs):
            branch = self.branch_of(fid)
            if fid not in held and branch is not None:
                held[fid] = [self.start(fid, branch)]
            if len(held.get(fid, ())) == 1 and branch is not None:
                self.claims[fid] = held[fid][0]

    def _specs(self) -> None:
        """Rule 3, then rule 6."""
        specs = self.of("spec")
        worked = {(i.directory, i.name) for i in self.of("acceptance-fragment")}
        worked |= {(d, _spec_slug(s)) for (d, _), s in self.plan_spec.items() if s}
        # of several in the directory of a branch with no run yet, the one its work is for
        first: dict[str, str] = {}
        for at in sorted(((i.directory, _spec_slug(i.name)) for i in specs),
                         key=lambda a: a not in worked):  # fmt: skip
            first.setdefault(*at)
        for item in specs:
            slug = _spec_slug(item.name)
            built = [f for f in self.features if f.spec == slug]
            own = {s.directory for s in specs if _spec_slug(s.name) == slug}
            here = [f for f in built if any(r.directory == item.directory for r in f.runs)]
            free = [f for f in built if not any(r.directory in own for r in f.runs)]
            free = self._as_before(free, (item.directory, "spec", slug))
            claim = self.claims.get(item.directory) if first[item.directory] == slug else None
            open_ = [f for f in (here or free or ([claim] if claim else [])) if not f.has("spec")]
            feature = open_[0] if open_ else self.apart(item.directory)
            self.take(feature, item)
        for feature in self.features:
            if feature.spec is not None and not feature.has("spec"):
                found = self.find("spec", feature.anchor, feature.spec)
                feature.delivers = found if found is not feature else None

    def _plans(self) -> None:
        """Rule 2, then rule 6."""
        homes: dict[tuple[str, str], _Feature] = {}
        for item in self.of("plan"):
            if item.key not in homes:
                homes[item.key] = self._home_of_plan(*item.key)
            self.take(homes[item.key], item)

    def _home_of_plan(self, directory: str, plan: str) -> _Feature:
        recorded = [(f, r) for f in self.features for r in f.runs if r.plan == plan]
        here = [f for f, r in recorded if r.directory == directory]
        others = self._as_before([f for f, _ in recorded], (directory, "plan", plan))
        if here or others:
            return (here or others)[0]
        spec = self._spec_of_plan(directory, plan)
        found = self.find("spec", directory, _spec_slug(spec)) if spec else None
        return found or self.claims.get(directory) or self.apart(directory)

    def _fragments(self) -> None:
        """Rule 4: an acceptance fragment follows its spec; else rule 6: its branch's feature has
        it, or, when that one has rows already, it is a feature of its own."""
        for item in self.of("acceptance-fragment"):
            if item.name == _LEGACY:
                self._share(item.file, item.directory, _REPO_LEGACY)
                continue
            found = self.find("spec", item.directory, item.name)
            options = [found, self.claims.get(item.directory)]
            free = [f for f in options if f is not None and not f.has(item.kind)]
            if not free and found is not None:
                self.uncovered(item.file, "its feature has acceptance rows of its own")
                continue
            self.take(free[0] if free else self.apart(item.directory), item)

    def _spec_journals(self) -> None:
        """Rule 4: a spec journal follows its spec; else rule 6, a feature of its name and month
        first."""
        left: list[_Item] = []
        for item in self.of("journal-specs"):
            found = self.find("spec", item.directory, item.name) or self.find(
                "acceptance-fragment", item.directory, item.name
            )
            claim = self.claims.get(item.directory)
            free = [f for f in (found, claim) if f is not None and not f.has(item.kind)]
            if free:
                self.take(free[0], item)
            elif found is not None or claim is not None:
                self.uncovered(item.file, "its feature has a spec journal of its own")
            else:
                left.append(item)
        self.unjoined = left

    def _followers(self) -> None:
        """Rule 4: what names a run, a plan or a branch follows it; what is in a branch's own
        directory, and names nothing that is there, is that branch's."""
        for item in self.of("journal-plans", *sorted(RUN_KINDS - {"run"}), "change"):
            if item.kind == "journal-plans":
                found = self.find("plan", item.directory, item.name)
            elif item.kind == "change":
                found = self._of_branch_slug(item)
            else:
                found = self.find("run", item.directory, item.name)
            feature = found or self.claims.get(item.directory)
            if feature is None:
                self.uncovered(item.file, f"no {_FOLLOWED[item.kind]} {item.name!r} is there")
            elif item.kind == "change" and feature.has("change"):
                self.uncovered(item.file, "its feature has a change fragment of its own")
            else:
                self.take(feature, item)

    def _of_branch_slug(self, item: _Item) -> _Feature | None:
        named = [f for f in self.features
                 if f.branch is not None and not f.apart
                 and paths.feature_id(f.branch) == item.name]  # fmt: skip
        here = [f for f in named if f.anchor == item.directory]
        return next(reversed(here or named), None)

    def _debug(self) -> None:
        """Rule 5, and the spec journals nothing joined: both may join a feature by its name and
        month, so they come after the names are given."""
        for item in [*self.unjoined, *self.of("journal-debug", "note")]:
            feature: _Feature | None = None
            if item.kind == "journal-debug":
                for same in (True, False):
                    feature = feature or next(
                        (f for f in self.features for r in f.runs
                         if item.name in r.debug and (r.directory == item.directory) is same),
                        None,
                    )  # fmt: skip
            feature = feature or self._of_name(item) or self.claims.get(item.directory)
            if feature is None:
                feature = self.apart(item.directory)
                self.take(feature, item)
                used = {p.id for p in self.pinned.values()}
                self.pinned |= match([(feature.number, feature.anchor, self._marks(feature))],
                                     [p for p in self.pins if p.id not in used])  # fmt: skip
                self._give_name(feature)
            else:
                self.take(feature, item)

    def _of_name(self, item: _Item) -> _Feature | None:
        month, name = self._month(item.name, [item]), _bare(item.name)
        return next(
            (f for f in self.features if f.month == month and self.asked[f.number] == name
             and not (item.kind == "journal-specs" and f.has("journal-specs"))), None
        )  # fmt: skip

    def _evidence(self) -> None:
        """Rule 4: a piece of evidence goes with the feature that owns the row citing it."""
        pieces = self.of("evidence")
        if not pieces:
            return
        owners = self._citations()
        for item in pieces:
            folders = item.name.split("/")
            cited = [
                f for n in range(len(folders), 0, -1) for f in owners.get("/".join(folders[:n]), ())
            ]
            if not cited:
                self._share(item.file, item.directory, f"{_REPO}/evidence/{item.name}")
            else:
                self.take(min(cited, key=lambda f: (f.id, f.number)), item)

    def _citations(self) -> dict[str, list[_Feature]]:
        """A path below the evidence folder -> the features that own a row citing it."""
        fragments = [(f, i) for f in self.features for i in f.items
                     if i.kind == "acceptance-fragment"]  # fmt: skip
        every = [(None, f) for f, _, path in self.shared if path == _REPO_LEGACY]
        texts: list[tuple[_Feature | None, OldFile]] = [(f, i.file) for f, i in fragments]
        texts += every
        texts += [(None, i.file) for i in self.ledger if i.kind == "acceptance-fragment"]
        citing = [(f, self.load(file)) for f, file in texts
                  if file.text is not None and "evidence/" in file.text]  # fmt: skip
        rows: dict[str, _Feature] = {}
        for feature, item in fragments if citing else ():
            for row in _listed(self.load(item.file).get("rows")):
                if isinstance(row.get("id"), str):
                    rows.setdefault(row["id"], feature)
        out: dict[str, list[_Feature]] = {}
        for owner, data in citing:
            for row in _listed(data.get("rows")):
                _cite(out, owner, row)
            for change in _listed(data.get("amendments")):
                named = change.get("row")
                _cite(out, rows.get(named) if isinstance(named, str) else None, change)
        return out

    def _gone(self) -> None:
        """Rows that were taken away in a directory whose merge is on no record: their history
        is the feature's, so that a reader who finds that it did merge finds what merged."""
        for item in (i for i in self.items if i.file.gone is not None):
            options = [self.find("spec", item.directory, item.name),
                       self.claims.get(item.directory)]  # fmt: skip
            free = [f for f in options if f is not None and not f.has(item.kind)]
            if free:
                free[0].items.append(item)

    def _shared_kinds(self) -> None:
        """Rule 7."""
        for item in self.of(*_SHARED):
            self._share(item.file, item.directory, f"{_REPO}/{_SHARED[item.kind]}/{item.name}")

    # --- names

    def _name(self) -> None:
        """Each feature's month and name, in an order that does not depend on how they came: the
        month, those with a run before the rest, the earliest first."""
        self.asked: dict[int, str] = {}
        old = {*self.dirs}
        for item in self.items:
            old |= {item.name, _spec_slug(item.name)}
        self.old_ids = frozenset(n for n in old if n)
        self.taken: list[str] = [p.id for p in self.pins]
        for feature in self.features:
            feature.month = self._month_of(feature)
        self.pinned = match(
            [(f.number, f.anchor, self._marks(f)) for f in self.features], self.pins
        )
        order = sorted(
            self.features,
            key=lambda f: (f.month, not f.runs, f.runs[0].order if f.runs else ("", "", "", ""),
                           f.anchor, f.number),
        )  # fmt: skip
        for feature in order:
            self._give_name(feature)

    def _give_name(self, feature: _Feature) -> None:
        feature.month = feature.month or self._month_of(feature)
        named = feature.branch if not feature.apart else None
        branch = named or self._title(feature)
        self.asked[feature.number] = clean_names.name_of_branch(branch)
        if (pin := self.pinned.get(feature.number)) is not None:
            feature.month, feature.name = clean_names.split_id(pin.id) or ("", "")
            return
        feature.name = clean_names.choose_name(
            branch, feature.month, taken=self.taken, formerly=self.old_ids
        )
        self.taken.append(feature.id)

    @staticmethod
    def _marks(feature: _Feature) -> frozenset[Mark]:
        """What *feature* is made of, as `pins.pins_of` reads it of a converted one."""
        out: set[Mark] = set()
        if feature.branch is not None and not feature.apart:
            out.add(("branch", feature.branch))
        for item in feature.items:
            if item.kind in ("spec", "acceptance-fragment", "journal-specs"):
                out.add(("spec", _spec_slug(item.name)))
            elif item.kind in ("plan", "journal-plans"):
                out.add(("plan", item.name))
            elif item.kind in RUN_KINDS:
                out.add(("run", item.name))
            elif item.kind == "journal-debug":
                out.add(("debug", item.name))
            elif item.kind in ("evidence", "note"):
                out.add(("path", item.rel))
        return frozenset(out)

    def _title(self, feature: _Feature) -> str:
        """The old name a feature without a branch is named for: its plan's, when a run started
        it; else its spec's, its plan's, its journal's."""
        ranked = sorted(set(feature.titles))
        if feature.runs:
            ranked = [t for t in ranked if t[0] == _rank("plan")] + ranked
        for _, title in ranked:
            if name := _bare(title):
                return name
        return _bare(feature.anchor) or "unnamed"

    def _month_of(self, feature: _Feature) -> str:
        titles = [r.name for r in sorted(feature.runs, key=lambda r: r.order)]
        titles += [t for _, t in sorted(set(feature.titles))]
        return self._month("", feature.items, titles, self.dirs[feature.anchor].born)

    @staticmethod
    def _month(name: str, items: Iterable[_Item], names: Sequence[str] = (), born: int = 0) -> str:
        for title in (name, *names):
            if found := _DATED.match(title):
                return found[1]
        for item in items:
            begun = _BEGUN.search(item.file.text or "") if "journal" in item.kind else None
            if begun:
                return begun[1]
        first = min((i.file.versions[0].when for i in items), default=born)
        return datetime.fromtimestamp(first, UTC).strftime("%Y-%m")


class _Started:
    """Which features nobody ever worked on (spec 2026-12-12-fr-branch-layout R7).

    The first move gave every directory it made a merge record, so a spec that waits for its
    work counts as merged in the old tree, and no branch could ever start it. A feature never
    started when the move alone says it merged, no run is in it, every step of its plans is
    unticked, and none of its rows is past `not-implemented`. Each is asked of what the tip
    holds. What shows that work began settles it the other way. For a spec of which neither can
    be told, the record stays and the command names it: it is not guessed."""

    def __init__(self, joined: _Join) -> None:
        self.joined = joined
        self.never: set[int] = set()
        self.unjudged: dict[int, str] = {}
        for feature in joined.features:
            if feature.runs or any(i.kind in RUN_KINDS for i in feature.items):
                continue
            parts = {i.directory for i in feature.items if i.kind != "evidence"} | {feature.anchor}
            said = [d.records[-1][1] for p in parts if (d := joined.dirs[p]).records]
            if not said or not all(map(only_moved, said)):
                continue
            try:
                answer = self._began(feature)
            except ValueError as e:
                answer = str(e)
            if answer is False:
                self.never.add(feature.number)
            elif isinstance(answer, str) and feature.has("spec"):
                self.unjudged[feature.number] = answer

    def _began(self, feature: _Feature) -> bool | str:
        """Whether work on *feature* began, or why that cannot be told (`ValueError` too)."""
        plans = [i for i in feature.items if i.kind == "plan" and _PHASE.fullmatch(i.inside)]
        fragments = [i for i in feature.items if i.kind == "acceptance-fragment"]
        if any("implemented/" in i.rel for i in (*plans, *fragments)):
            return True  # it was archived, which comes after the work
        steps: list[bool] = []
        for item in plans:
            steps += self._ticks(item)
        rows = [r for i in fragments for r in _listed(self._read(i.file).get("rows"))]
        if any(steps) or any(r.get("status") != _UNBUILT for r in rows) or self._amended(rows):
            return True
        if not steps:
            return f"it has no plan whose steps could say, and {len(rows)} acceptance rows"
        changed = [i.file.path for i in (*plans, *fragments) if self._changed(i)]
        if changed:
            return f"{changed[0]} changed after the move"
        return False

    @staticmethod
    def _read(file: OldFile) -> Mapping[str, Any]:
        try:
            data = read_old(file.text or "")
        except ValueError as e:
            raise ValueError(f"{file.path} cannot be read: {e}") from e
        if not isinstance(data, dict):
            raise ValueError(f"{file.path} cannot be read: it is not a mapping")
        return data

    def _ticks(self, item: _Item) -> list[bool]:
        """For each step of the phase *item*, whether anything was done; a phase that was
        completed counts as one that was."""
        data = self._read(item.file)
        state = data.get("state")
        state = state if isinstance(state, dict) else {}
        steps, done = state.get("steps"), state.get("completion")
        ticks = [
            not isinstance(s, dict) or s.get("state") != " " or s.get("ticked_at") is not None
            for s in (steps.values() if isinstance(steps, dict) else ())
        ]
        ended = isinstance(done, dict) and any(done.get(k) for k in ("at", "observed_prs"))
        return [*ticks, True] if ended else ticks

    def _changed(self, item: _Item) -> bool:
        was = self.joined.dirs[item.directory].frozen.get(item.rel)
        return was is not None and was != item.file.versions[-1].blob

    def _amended(self, rows: Sequence[Mapping[str, Any]]) -> bool:
        """Whether an amendment, whoever's, says more of one of *rows* than a wording."""
        ids = {r["id"] for r in rows if isinstance(r.get("id"), str)}
        every = [i.file for i in (*self.joined.items, *self.joined.ledger)
                 if i.kind == "acceptance-fragment" and i.file.gone is None]  # fmt: skip
        for file in every if ids else ():
            if not any(r in (file.text or "") for r in ids):
                continue
            for change in _listed(self._read(file).get("amendments")):
                if change.get("row") not in ids or change.get("op") == "reword":
                    continue
                if change.get("op") != "set-status" or change.get("status") != _UNBUILT:
                    return True
        return False


_UNBUILT: Final = "not-implemented"
_REPO: Final = "repo"
_REPO_LEGACY: Final = f"{_REPO}/legacy-acceptance.yaml"
_FOLLOWED: Final = {
    "journal-plans": "plan", "change": "branch", **{k: "run" for k in RUN_KINDS}
}  # fmt: skip


def _listed(value: object) -> list[Mapping[str, Any]]:
    return [v for v in value if isinstance(v, dict)] if isinstance(value, list) else []


_CITED: Final = re.compile(r"acceptance/evidence/([A-Za-z0-9._/-]+)")


def _cite(
    out: dict[str, list[_Feature]], feature: _Feature | None, node: Mapping[str, Any]
) -> None:
    if feature is None:
        return
    for text in _strings(node):
        for found in _CITED.findall(text):
            piece = found.rstrip("./")
            if feature not in out.setdefault(piece, []):
                out[piece].append(feature)


def _bare(slug: str) -> str:
    """An old slug as a name: without its date and without `-design`; empty when nothing is
    left."""
    text = _DATED.sub("", _spec_slug(slug), count=1) or slug
    try:
        return clean_names.name_of_branch(re.sub(r"[^A-Za-z0-9._-]+|\.{2,}", "-", text).strip("-."))
    except clean_names.NamingError:
        return ""


# --- where each file goes --------------------------------------------------------------------


def _free(wanted: str, taken: set[str]) -> str:
    """*wanted*, or the first free `<wanted>-<n>`; taken names are compared without case."""
    name, n = wanted, 1
    while name.casefold() in taken:
        n += 1
        name = f"{wanted}-{n}"
    taken.add(name.casefold())
    return name


def _run_folders(
    features: Sequence[_Feature], pinned: Mapping[int, Pin]
) -> dict[int, dict[str, str]]:
    """Feature -> old run id -> folder: the old id without its date and without the type segment
    the branch gave it. The id of a run a conversion named is `<month>-<folder>` and says no
    feature's name, so no two in a month are one, nor is one another feature's id."""
    out: dict[int, dict[str, str]] = {}
    taken = {f.id.casefold() for f in features}
    for pin in pinned.values():
        taken |= {f"{pin.id[:8]}{folder}".casefold() for folder in pin.runs.values()}
    for f in sorted(features, key=lambda f: f.id):
        kept = pinned[f.number].runs if f.number in pinned else {}
        out[f.number] = {run.name: kept[run.name] for run in f.runs if run.name in kept}
        for run in f.runs:
            if run.name in kept:
                continue
            folder = _bare(run.name)
            kind = (f.branch or "").partition("/")[0]
            if "/" in (f.branch or "") and kind in clean_names.TYPE_SEGMENTS:
                folder = folder.removeprefix(f"{kind}-")
            folder = folder or f.name
            own = out[f.number]
            month = f"{f.month}-"
            like = folder.casefold() == f.name.casefold() or f"{month}{folder}".casefold() in taken
            if like and f.name not in own.values():
                own[run.name] = f.name
                continue
            own[run.name] = _free(f"{month}{folder}", taken).removeprefix(month)
    return out


def _folders(
    feature: _Feature, kinds: tuple[str, ...], before: Mapping[str, str]
) -> dict[str, str]:
    """Old name -> folder, for the plans or the debug journals of *feature*; *before* are the
    folders that the tree converted before gave."""
    taken = {folder.casefold() for folder in before.values()}
    names = sorted({i.name for i in feature.items if i.kind in kinds})
    out = {name: before[name] for name in names if name in before}
    for name in names:
        if name in out:
            continue
        folder = _bare(name) or "unnamed"
        try:
            clean_names.check_plan_name(folder)
        except clean_names.NamingError:
            folder = f"plan-{folder}"
        out[name] = _free(folder, taken)
    return out


@dataclass
class _Laid:
    """One feature's paths: what `below` needs to say where each old artifact is."""

    feature: _Feature
    formerly: Formerly
    plans: dict[str, str]
    runs: dict[str, str]
    debug: dict[str, str]

    def where(self, kind: str, name: str, inside: str = "", *, after: bool = False) -> str:
        f = self.feature
        asked = name
        if kind in ("journal-specs", "spec", "acceptance-fragment", "change", GATE_PASSES):
            asked = "" if kind == GATE_PASSES else f.id
        if kind == "note":
            return f"debug/{self.debug[name]}.md"
        if kind in ("plan", "journal-plans") and name not in self.formerly.plans.values():
            asked = f"{f.id}{clean_names.RUN_SEPARATOR}{_bare(name) or 'unnamed'}"
        if kind in RUN_KINDS and name not in self.formerly.runs.values():
            asked = f"{f.month}-{_bare(name)}"
        found = below(kind, asked, f.id, f.month, self.formerly, after=after)
        return f"{found}/{inside}" if inside else found


def _lay(joined: _Join, feature: _Feature, runs: dict[str, str]) -> _Laid:
    """What *feature* keeps of its old ids (R9)."""
    pin = joined.pinned.get(feature.number) or Pin("", (), frozenset())
    plans = _folders(feature, ("plan", "journal-plans"), pin.plans)
    debug = _folders(feature, ("journal-debug", "note"), pin.debug)
    slugs = [_spec_slug(i.name) for kind in _NAMED_AS_SPEC
             for i in feature.items if i.kind == kind]  # fmt: skip
    asked = {r for i in feature.items if i.kind in RUN_KINDS for r in (i.name,)}
    known = dict(runs)
    taken = {f.casefold() for f in (*known.values(), *pin.runs.values())}
    for name in sorted(asked - set(known)):  # a record, a usage file, of a run that is gone
        known[name] = pin.runs.get(name) or _free(_bare(name) or "unnamed", taken)
    others = {i.directory for i in feature.items if i.kind != "evidence"} - {feature.anchor}
    parts = [feature.anchor, *sorted(others)]
    anchor = joined.dirs[feature.anchor]
    rows = next((i for i in feature.items if i.kind == "acceptance-fragment"), None)
    elsewhere = joined.dirs[rows.directory] if rows is not None else anchor
    kept = []
    for part in (joined.dirs[p] for p in parts[1:]):
        if part.base or part.heads or part.branch:
            kept.append(_part(part))
    formerly = Formerly(
        features=parts,
        spec=slugs[0] if slugs else None,
        plans={folder: old for old, folder in plans.items()},
        runs={folder: old for old, folder in known.items()},
        debug={debug[i.name]: i.name for i in feature.items if i.kind == "journal-debug"},
        acceptance_merged=(elsewhere.merged or elsewhere.absent)
        if elsewhere is not anchor or feature.number in joined.began.never
        else None,
        merge_records=kept,
    )
    return _Laid(feature, formerly, plans, known, debug)


def _part(directory: OldDirectory) -> MergeRecordPart:
    """What *directory* said of its merge, kept in a file that is not judged by it."""
    return MergeRecordPart(base=_sha(directory.base), heads=_shas(directory.heads),
                           branch=_recorded(directory.branch),
                           merged=_sha(directory.merged or directory.absent))  # fmt: skip


def _sha(value: str | None) -> str | None:
    return value if value is not None and is_full_sha(value) else None


def _shas(values: Iterable[str]) -> list[str]:
    return list(dict.fromkeys(v for v in values if is_full_sha(v)))


def _recorded(branch: str | None) -> str | None:
    text = (branch or "").strip()
    return text if paths.unsafe_branch(text) is None else None


class _Placer:
    """Which version of each file is at its place, and where the later ones go."""

    def __init__(self, joined: _Join) -> None:
        self.joined = joined
        at_tip = {(i.directory, i.rel) for i in joined.items}
        self.came: dict[str, list[tuple[int, str, str]]] = {}
        """A path below a directory -> where it froze once and is gone now: (date, blob, id)."""
        for d in joined.dirs.values():
            for rel, blob in d.frozen.items():
                if (d.id, rel) not in at_tip and d.frozen_at is not None:
                    self.came.setdefault(rel, []).append((d.frozen_at, blob, d.id))

    def frozen(self, item: _Item) -> str:
        """The blob that has *item*'s place in a merged feature (section D)."""
        own = self.joined.dirs[item.directory]
        if item.rel in own.frozen:
            return own.frozen[item.rel]
        came = [c for c in self.came.get(item.rel, ()) if c[2] != item.directory]
        return max(came)[1] if came else item.file.versions[0].blob

    def feature(self, laid: _Laid) -> JoinedFeature:
        f = laid.feature
        anchor = self.joined.dirs[f.anchor]
        never = f.number in self.joined.began.never
        merged = anchor.frozen_at if not never else None
        files: list[Placed] = []
        late: list[Late] = []
        taken: dict[str, str] = {}
        old_paths: dict[str, str] = {}
        first = [anchor.born]
        for item in f.items:
            path = (
                f"evidence/{item.name}"
                if item.kind == "evidence"
                else laid.where(item.kind, item.name, item.inside)
            )
            own_name = item.kind not in _NAMED_AS_SPEC or (
                (paths.from_old_root(item.rel) or item.rel)
                == _named_for(item.kind, laid.formerly.spec)
            )
            # A plan's former id alone cannot distinguish implemented/plans
            # from plans. Preserve the archive paths alongside the renamed files.
            if item.file.archive_path:
                old_paths[item.file.archive_path] = path
            elif (
                item.kind in ("evidence", "note")
                or not own_name
                or (item.kind == "plan" and id_of_rel(item.rel) == ("plan-archived", item.name))
            ):
                old_paths[item.rel] = path
            if path.casefold() in taken:
                if item.file.gone is not None:
                    continue
                self.joined.uncovered(item.file, f"{taken[path.casefold()]!r} has the same place")
                continue
            taken[path.casefold()] = item.file.path
            at = merged
            own = self.joined.dirs[item.directory]
            if item.kind == "acceptance-fragment":  # its own commit, with its own date (§E)
                at = own.frozen_at if item.rel in own.frozen else None
                if at is None and anchor.frozen_at is not None:
                    at = item.file.versions[0].when
            versions = item.file.versions
            if at is not None and item.file.gone is None:
                blob = self.frozen(item)
                later = _after(versions, blob, own.frozen_at if item.rel in own.frozen else None)
                versions = (Version(at, blob),)
                if later:
                    late.append(self._late(laid, item, path, blob, later))
            files.append(Placed(path, item.file.path, versions, item.file.gone))
            first.append(versions[0].when)
        born = merged if merged is not None else min(first)
        formerly = {**laid.formerly.model_dump(), "paths": dict(sorted(old_paths.items()))}

        def said(branch: str | None, base: str | None, heads: Iterable[str]) -> FeatureFile:
            # over plain data, so that every value is judged: an `update` of a model is not
            data = FeatureFile.model_validate({
                "fr_schema": 1, "branch": branch, "base": _sha(base), "heads": _shas(heads),
                "spec": f.delivers.id if f.delivers is not None else None, "formerly": formerly,
            })  # fmt: skip
            if wrong := problems_of(render_feature(data))[1]:  # no reader would take it
                raise SettingsError(f"the feature.yaml of {anchor.id!r} {'; '.join(wrong)[:400]}")
            return data

        # of a spec nobody started, only where its rows stand is kept (`acceptance_merged`)
        file = said(f.branch, anchor.base, anchor.heads) if not never else said(None, None, ())
        earlier: list[tuple[int, FeatureFile]] = []
        for was in anchor.earlier if not never else ():
            # a run names its branch itself; any other feature has its directory's
            branch = f.branch if f.runs else self.joined._judged(was.branch)
            then = said(branch, was.base, was.heads)
            if not earlier or then != earlier[-1][1]:
                earlier.append((was.when, then))
        if earlier and earlier[-1][1] == file:
            earlier.pop()
        return JoinedFeature(
            f.id, f"{paths.FEATURES_DIR}/{f.month}/{f.name}", file, born, tuple(files),
            tuple(late), self._records(laid, anchor) if not never else (), tuple(earlier),
        )  # fmt: skip

    @staticmethod
    def _late(laid: _Laid, item: _Item, path: str, blob: str, later: tuple[Version, ...]) -> Late:
        aside = f"{_LATE}{path}"
        if item.kind in ("journal-specs", "journal-plans"):
            part = laid.where(item.kind, item.name, after=True)
            return Late(part, "journal", item.file.path, later, blob, aside)
        if item.kind == "usage":
            return Late(
                laid.where("usage", item.name, after=True), "replace", item.file.path, later
            )
        return Late(aside, "replace", item.file.path, later)

    def _records(self, laid: _Laid, anchor: OldDirectory) -> tuple[tuple[int, str], ...]:
        """Every part's merge records as one list, the anchor's last: the last is the current
        one (section D)."""
        others = [d for p in laid.formerly.features
                  if p != anchor.id and (d := self.joined.dirs[p]).records]  # fmt: skip
        if anchor.records:
            self._list(anchor, anchor.records[-1][1])
        if not others:
            return anchor.records
        before = [self._list(d, d.records[-1][1]) for d in others]
        if not anchor.records:
            return ((max(d.records[-1][0] for d in others), _one_list(before, others)),)
        out = []
        for when, text in anchor.records:
            try:
                rows = _merge_list(text)
            except ValueError:
                continue  # a version no reader took, and a later one put right
            out.append((when, _one_list([*before, (text, rows)], [*others, anchor])))
        return tuple(out)

    def _list(self, directory: OldDirectory, text: str) -> tuple[str, list[Any]]:
        try:
            return text, _merge_list(text)
        except ValueError as e:
            raise SettingsError(f"{directory.id}/merged.yaml cannot be read: {e}") from e


def _merge_list(text: str) -> list[Any]:
    data = read_old(text)
    if data is not None and not isinstance(data, list):
        raise ValueError("it is not a list")
    return data or []


def _one_list(parts: Sequence[tuple[str, list[Any]]], of: Sequence[OldDirectory]) -> str:
    """The text of several lists as one, which holds what each held and nothing else."""
    made = "".join(t if not t or t.endswith("\n") else f"{t}\n" for t, _ in parts)
    try:
        if _merge_list(made) == [row for _, rows in parts for row in rows]:
            return made
    except ValueError:
        pass
    named = ", ".join(f"{d.id}/merged.yaml" for d in of)
    raise SettingsError(f"{named} cannot be put together as one list")


def _after(versions: tuple[Version, ...], blob: str, at: int | None) -> tuple[Version, ...]:
    """The versions that follow the one that held *blob*: those after the last that did, or,
    when none did, all that are newer than *at*."""
    held = [n for n, v in enumerate(versions) if v.blob == blob]
    if held and versions[-1].blob == blob:
        return ()
    if held:
        return versions[held[-1] + 1 :]
    return tuple(v for v in versions if at is None or v.when > at) or versions[-1:]


def join(tree: OldTree, pins: Sequence[Pin] = ()) -> Joined:
    """What the clean branch holds for *tree*, its features named as *pins* says where one is
    the same. `JoinError` names every file that has no place."""
    work = _Join(tree, pins)
    work.read()
    work.join()
    folders = _run_folders(work.features, work.pinned)
    out: list[JoinedFeature] = []
    laid: dict[int, _Laid] = {}
    placer = _Placer(work)
    for feature in work.features:
        try:
            laid[feature.number] = _lay(work, feature, folders.get(feature.number, {}))
        except (ValidationError, SettingsError) as e:
            where = ", ".join(repr(i.file.path) for i in feature.items[:3])
            where = where or f"features/{feature.anchor}"
            work.problems.append(f"{where}: an old id of it cannot be kept: {_first(e)}")
    by_old = _Recorded(work, laid)
    for n, its in laid.items():
        try:
            made = placer.feature(its)
            out.append(by_old.add(n, made))
        except (ValidationError, SettingsError) as e:
            shown = ", ".join(repr(i.file.path) for i in its.feature.items[:3])
            shown = shown or f"features/{its.feature.anchor}"
            work.problems.append(f"{shown}: it has no place: {_first(e)}")
    shared_late = by_old.legacy()
    shared = tuple(
        Placed(path, f.path, f.versions) for f, _, path in sorted(work.shared, key=lambda s: s[2])
    )
    try:
        formerly = _repo_formerly(work, out)
    except (ValidationError, FeatureFileError) as e:
        work.problems.append(f"repo/formerly.yaml cannot be written: {_first(e)}")
        formerly = RepoFormerly()
    if work.problems:
        raise JoinError(sorted(set(work.problems)))
    ids = {f.number: f.id for f in work.features}
    return Joined(tuple(sorted(out, key=lambda f: f.id)), shared, shared_late,
                  tuple(work.closed), formerly,
                  tuple(sorted(ids[n] for n in work.began.never)),
                  tuple(sorted((ids[n], why) for n, why in work.began.unjudged.items())),
                  )  # fmt: skip


def _first(e: Exception) -> str:
    return str(e.errors()[0]["msg"]) if isinstance(e, ValidationError) else str(e)


def _repo_formerly(work: _Join, features: Collection[JoinedFeature]) -> RepoFormerly:
    """The old paths of what belongs to no feature, and the old directories that held nothing
    else (a ledger that went to the feature of what it names is that one's)."""
    moved: dict[str, str] = {}
    merged: str | None = None
    for file, directory, path in (*work.shared, *work.copies):
        if not path.startswith(f"{_REPO}/"):
            continue
        if path == _REPO_LEGACY:
            merged = merged or work.dirs[directory].merged or work.dirs[directory].absent
            continue
        rel = file.path.split("/", 2)[2] if directory else file.path
        moved[rel] = path.removeprefix(f"{_REPO}/")
    of_one = {old for f in features if f.file.formerly for old in f.file.formerly.features}
    none = [d for fid, d in sorted(work.dirs.items()) if fid not in of_one]
    made = RepoFormerly(
        features=[d.id for d in none],
        paths=dict(sorted(moved.items())),
        acceptance_merged=merged,
        merge_records=[_part(d) for d in none if d.base or d.heads or d.branch],
    )
    return parse_repo_formerly(render_repo_formerly(made), f"{_REPO}/formerly.yaml")


class _Recorded:
    """Rule 4 for what was recorded after a merge, in the old `ledger/`: each file goes to the
    `after-merge/` of the feature that has what it names."""

    def __init__(self, work: _Join, laid: Mapping[int, _Laid]) -> None:
        self.work = work
        self.laid = laid
        self.of: dict[int, list[Late]] = {}
        self.rows: list[Late] = []
        for item in work.ledger:
            self._place(item)

    def _place(self, item: _Item) -> None:
        work = self.work
        if item.kind == "acceptance-fragment" and item.name == _LEGACY:
            self.rows.append(
                Late(_REPO_LEGACY, "legacy", item.file.path, item.file.versions,
                     gone=item.file.gone)
            )  # fmt: skip
            return
        if item.kind == "evidence":
            if item.file.gone is None:  # no fr writes one there
                work.uncovered(
                    item.file,
                    "evidence recorded after a merge has no place of its own: move it to "
                    f"features/{item.file.path.partition('/')[2]}, commit, and convert again",
                )
            return
        there = [f for f in work.features if f.anchor == item.directory
                 or any(r.directory == item.directory for r in f.runs)]  # fmt: skip
        if item.kind == GATE_PASSES:  # a pull request's label: every feature it carried
            # a directory that is one part of a feature (a moved spec joined to its run) carried
            # that feature too
            homes = there or [f for f in work.features
                              if any(i.directory == item.directory for i in f.items)]  # fmt: skip
        else:
            found = self._named(item)
            homes = [found] if found is not None else there if len(there) == 1 else []
        if not homes and item.file.gone is None:
            work.uncovered(item.file, "no feature has what it was recorded for")
        for home in homes:
            laid = self.laid.get(home.number)
            if laid is None:
                continue
            try:
                path = laid.where(item.kind, item.name, after=True)
            except SettingsError as e:
                work.uncovered(item.file, str(e))
                continue
            how: How = (
                "rows" if item.kind == "acceptance-fragment"
                else "journal" if item.kind.startswith("journal-") else "replace"
            )  # fmt: skip
            self.of.setdefault(home.number, []).append(
                Late(path, how, item.file.path, item.file.versions, gone=item.file.gone)
            )

    def _named(self, item: _Item) -> _Feature | None:
        kinds: dict[str, tuple[str, ...]] = {
            "acceptance-fragment": ("acceptance-fragment", "spec"),
            "journal-specs": ("spec", "journal-specs", "acceptance-fragment"),
            "journal-plans": ("plan", "journal-plans"),
            "usage": ("run", "usage"),
        }
        finders: list[Callable[[], _Feature | None]] = [
            lambda k=k: self.work.find(k, item.directory, item.name)  # type: ignore[misc]
            for k in kinds.get(item.kind, ())
        ]
        return next((f for find in finders if (f := find()) is not None), None)

    def add(self, number: int, made: JoinedFeature) -> JoinedFeature:
        """*made* with what was recorded for it. Where several old ledgers hold a part for one
        place, the parts of a journal follow each other and the amendments are one list (the
        writer of the branch puts them together); of any other file there is one, for its copies
        are equal or are refused. Where the feature's own directory also has a later part for
        the place, a journal's follows too, and any other goes to `after-merge/late/`."""
        recorded: list[Late] = []
        for x in sorted(self.of.get(number, []), key=lambda x: (x.versions[0].when, x.old)):
            same = [y for y in recorded if y.path == x.path and x.how == "replace"]
            if not same:
                recorded.append(x)
            elif same[0].versions[-1].blob != x.versions[-1].blob:
                self.work.problems.append(f"{x.old!r}: {same[0].old!r} has the same place")
        late = list(made.late)
        taken = {x.path for x in recorded}
        for n, x in enumerate(late):
            if x.path in taken and x.how != "journal":
                where = next(p.path for p in made.files if p.old == x.old)
                late[n] = Late(f"{_LATE}{where}", "replace", x.old, x.versions)
        return replace(made, late=(*late, *recorded))

    def legacy(self) -> tuple[Late, ...]:
        for row in self.rows:
            if row.gone is None and not any(
                path == _REPO_LEGACY for _, _, path in self.work.shared
            ):
                self.work.problems.append(f"{row.old!r}: there are no legacy rows it could amend")
        return tuple(self.rows)


__all__ = [
    "DEFAULT_BRANCHES",
    "Joined",
    "JoinedFeature",
    "JoinError",
    "Late",
    "OldDirectory",
    "OldFile",
    "OldTree",
    "Placed",
    "State",
    "Version",
    "classify",
    "covered",
    "join",
    "lost",
    "names_others",
    "only_moved",
    "read_old",
    "says_progress",
]

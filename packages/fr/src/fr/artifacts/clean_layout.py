"""The clean layout of the placement branch, under quiet and stealth (spec
2026-12-12-fr-branch-layout R1-R5, R8-R10, section A).

The root holds `README.md`, `epics/`, `features/` and `repo/`. A feature is
`features/<YYYY-MM>/<name>/`, two directories deep: its id is `<YYYY-MM>-<name>`, NOT its
branch's slug, and a file inside it is named by its role (`spec.md`, `plans/<name>/`,
`runs/<name>/run.yaml`, `after-merge/`...). `CleanLayout` implements `fr.artifacts.layout.Layout`
over it. Nothing selects it yet: only tests build one (phase 3); `TodayLayout` serves every
caller.

An id of any kind resolves from the text alone when it is a new one (`<feature id>` for the
spec, the first run and the rest of the feature's files, `<feature id>--<plan>` for a plan,
`<feature id>--run-<n>` for a later run), and through what `feature.yaml` keeps under `formerly`
when it is an old one (R9). An id two features hold is refused, naming both. Where an id
carries no feature of its own (a run a conversion named by its folder), a caller names the
`feature=`, or the index (`clean_index`) answers.

A layout answers from what it read first (`layout-is-a-snapshot`): the features are listed at
the first question that needs them, and a caller takes a new layout after a write. A name taken
by a directory that appeared since still counts: nothing writes over one.

This module is one of the few that decides where an artifact is
(`tests/unit/test_tripwire_artifact_paths.py`). Pure of the CLI.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from functools import cached_property
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final, NoReturn

from pydantic import ValidationError

from fr.artifacts import clean_names, paths
from fr.artifacts.atomic import write_text_atomic
from fr.artifacts.bookkeeping import Bookkeeping, Item, is_full_sha
from fr.artifacts.clean_index import (
    AFTER,
    MERGED_FILE,
    REPO_DIR,
    Entry,
    Index,
    read_disk,
    read_git,
    read_text_checked,
)
from fr.artifacts.clean_names import RUN_SEPARATOR, split_id
from fr.artifacts.feature_kind import (
    FeatureFile,
    Formerly,
    claimed_by,
    problems_of,
    render_feature,
)
from fr.artifacts.layout import (
    FEATURE_FILE,
    GATE_PASSES,
    MERGED,
    Home,
    RowUnknownError,
    Want,
    id_of_rel,
    repo_rel,
)
from fr.artifacts.view import unsafe_path
from fr.settings import SettingsError

if TYPE_CHECKING:
    from fr.artifacts.layout import Recorded
    from fr.artifacts.view import FileProblem, ViewUnreachable
    from fr.placement.merged import MergedFeature

MONTH_DIGITS: Final = 7
"""`YYYY-MM`."""
_MONTH_AND_DASH: Final = MONTH_DIGITS + 1
MONTH_PLACEHOLDER: Final = "0000-00"
"""The month of a directory that is no feature's, which `path_in` lays out by names alone."""
FEATURES: Final = paths.FEATURES_DIR
EPICS: Final = paths.EPIC_ROOT_DIR
README: Final = paths.README_FILE

_SPEC_FILES: Final = {
    "spec": "spec.md",
    "journal-specs": "spec-journal.md",
    "acceptance-fragment": "acceptance.yaml",
}
"""The files of a feature's spec: named for the feature, and the spec's own id is the feature's."""
_SINGLE: Final = {**_SPEC_FILES, "change": "change.yaml", "feature": FEATURE_FILE}
"""Kinds with one file in a feature, named for the feature. (Two literals, not one: a literal
that names several artifact kinds reads as a second registry to
`tests/unit/test_tripwire_artifact_kinds.py`, and these are paths' kinds.)"""
_SPECS: Final = frozenset(_SPEC_FILES)
_PER_PLAN: Final = {"plan": "", "journal-plans": "journal.md"}
"""Kinds kept under `plans/<name>/`, and the file in it ("" is the folder itself)."""
_PER_RUN: Final = {
    "run": "run.yaml",
    "usage": "usage.yaml",
    "records": "records",
    "shape": "shape.md",
    "pr-body": "pr-body.md",
    "heads": "heads.json",
}
"""Kinds kept under `runs/<name>/`, and the file in it."""
RUN_KINDS: Final = frozenset(_PER_RUN)
_FOLDERS: Final = {
    "plan": "plans",
    "journal-plans": "plans",
    "journal-debug": "debug",
    "evidence": "evidence",
    **{kind: "runs" for kind in _PER_RUN},
}
"""Where a kind is kept, for a question with no name."""
_OWN_NAMES: Final = frozenset({*_SINGLE.values(), *_FOLDERS.values(), AFTER})
"""What a feature's directory holds, by name: a path given from it starts with one of these."""
_EPICS: Final = {"epic": "epic.md", "journal-epics": "journal.md", "epic-closed": "closed.yaml"}
_REPO: Final = {
    "audit-archived": "audits",
    "brainstorm": "brainstorms",
    "plan-legacy-archived": "old-plans",
}
_LEGACY: Final = "legacy"
"""The name of the acceptance rows that belong to no feature (`repo/legacy-acceptance.yaml`)."""
_LEGACY_FILE: Final = "legacy-acceptance.yaml"
_FORMERLY_FILE: Final = "formerly.yaml"
FEATURE_KINDS: Final = frozenset({*_SINGLE, *_PER_PLAN, *_PER_RUN, "journal-debug", "evidence"})
"""Every kind a feature's directory holds."""


class AmbiguousIdError(paths.AmbiguousArtifactError):
    """An id that more than one feature holds: never guessed (R9)."""


def _refuse(why: str) -> NoReturn:
    raise SettingsError(why)


def unlinked(top: Path, path: Path) -> Path:
    """*path*, when it is below *top* by its text and no component below *top* is a link.

    One rule for every path the layout makes or reads: fr writes no link on the placement
    branch, so a link below the root is something somebody else put there, whether it leads out
    of the checkout, into another feature, or into `.git`. *top* itself, and what lies above
    it, may be reached through links (a temporary directory is): they are never judged. A
    link that points nowhere is a link."""
    try:
        rel = Path(path).relative_to(top)
    except ValueError:
        _refuse(f"{path} is not below {top}")
    if rel.parts and unsafe_path(rel.as_posix()):
        _refuse(f"{path} is not a path below {top} (a component is empty, `.`, `..` or `.git`)")
    here = Path(top)
    for part in rel.parts:
        here = here / part
        if here.is_symlink():
            _refuse(f"{here} is a link: no file below {top} is read or written through one")
        if not here.exists():
            break
    return Path(path)


def month_of_today() -> str:
    """The current month, `YYYY-MM`, in UTC."""
    from datetime import UTC, datetime

    return datetime.now(UTC).strftime("%Y-%m")


def location_problems(path: Path) -> list[str]:
    """What is wrong with where the file *path* is: a `feature.yaml` sits in a feature's own
    directory, `<features>/<YYYY-MM>/<name>/`."""
    parts = Path(path).parts
    if (
        len(parts) >= 4  # noqa: PLR2004
        and parts[-1] == FEATURE_FILE
        and parts[-4] == FEATURES
        and split_id(f"{parts[-3]}-{parts[-2]}") is not None
    ):
        return []
    return [f"{FEATURE_FILE} belongs in a feature's own directory, {FEATURES}/<YYYY-MM>/<name>/"]


# --- a path, and the id it names ---------------------------------------------------------


def role_of(fid: str, month: str, parts: Sequence[str]) -> tuple[str, str, str] | None:
    """(kind, id, the path inside the artifact) of the file *parts*, below the directory of
    feature *fid* (which started in *month*); None for what is no artifact's. `inner` is empty
    for the artifact's own file."""
    if not parts:
        return None
    head, rest = parts[0], list(parts[1:])
    if not rest:
        return next(((k, fid, "") for k, f in _SINGLE.items() if f == head), None)
    if head == "plans":
        plan = f"{fid}{RUN_SEPARATOR}{rest[0]}"
        if len(rest) == 1:
            return "plan", plan, ""
        if rest[1:] == [_PER_PLAN["journal-plans"]]:
            return "journal-plans", plan, ""
        return "plan", plan, "/".join(rest[1:])
    if head == "runs":
        run = f"{month}-{rest[0]}"
        if len(rest) == 1:
            return "run", run, ""
        if rest[1] == _PER_RUN["records"]:
            return "records", run, "/".join(rest[2:])
        if len(rest) == 2:  # noqa: PLR2004
            found = next((k for k, f in _PER_RUN.items() if f == rest[1]), None)
            if found is not None:
                return found, run, ""
        return "run", run, "/".join(rest[1:])
    if head == "debug" and len(rest) == 1 and rest[0].endswith(".md"):
        return "journal-debug", f"{fid}{RUN_SEPARATOR}{rest[0][:-3]}", ""
    if head == "evidence":
        return "evidence", "/".join(rest), ""
    if head == AFTER:
        return _after_role(fid, month, rest)
    return None


def _after_role(fid: str, month: str, rest: list[str]) -> tuple[str, str, str] | None:
    if len(rest) == 1:
        file = rest[0]
        fixed = {
            MERGED_FILE: (MERGED, ""),
            f"{GATE_PASSES}.yaml": (GATE_PASSES, ""),
            "acceptance.yaml": ("acceptance-fragment", fid),
            "spec-journal.md": ("journal-specs", fid),
        }
        if file in fixed:
            return (*fixed[file], "")
        if file.startswith("plan-journal-") and file.endswith(".md"):
            plan = file[len("plan-journal-") : -len(".md")]
            return "journal-plans", f"{fid}{RUN_SEPARATOR}{plan}", ""
    if len(rest) == 2 and rest[0] == "usage" and rest[1].endswith(".yaml"):  # noqa: PLR2004
        return "usage", f"{month}-{rest[1][: -len('.yaml')]}", ""
    return None


def _below_after(kind: str, folder: str) -> str:
    """The file below a feature's directory that holds what is recorded for *kind* after its
    merge; *folder* is the plan's or run's folder where the kind has one."""
    if kind == MERGED:
        return f"{AFTER}/{MERGED_FILE}"
    if kind == GATE_PASSES:
        return f"{AFTER}/{GATE_PASSES}.yaml"
    if kind == "acceptance-fragment":
        return f"{AFTER}/acceptance.yaml"
    if kind == "journal-specs":
        return f"{AFTER}/spec-journal.md"
    if kind == "journal-plans":
        return f"{AFTER}/plan-journal-{folder}.md"
    if kind == "usage":
        return f"{AFTER}/usage/{folder}.yaml"
    _refuse(f"nothing of kind {kind!r} is recorded after a feature's merge")


def _one(name: str, what: str) -> str:
    """*name* as one directory's or file's name: what an id takes back (`id_of`)."""
    if not clean_names.is_segment(name):
        _refuse(f"{name!r} is not {what} (one segment of letters, digits, `.`, `_`, `-`)")
    return name


def _segment(name: str, what: str) -> str:
    """*name* as a path below a folder: a file of the evidence may have folders of its own."""
    if not name or "\0" in name or "\\" in name or name.startswith("/") or unsafe_path(name):
        _refuse(f"{name!r} is not {what}")
    return name


def _plan_folder(name: str, fid: str, formerly: Formerly | None) -> str:
    prefix = f"{fid}{RUN_SEPARATOR}"
    if name.startswith(prefix):
        folder = name[len(prefix) :]
        if formerly is not None and folder in formerly.plans:
            return folder
        try:
            return clean_names.check_plan_name(folder)
        except clean_names.NamingError as e:
            _refuse(str(e))
    for folder, old in (formerly.plans if formerly is not None else {}).items():
        if old == name:
            return folder
    _refuse(f"{name!r} is not a plan of {fid} (its plans are `{fid}{RUN_SEPARATOR}<name>`)")


def _run_folder(name: str, fid: str, month: str, formerly: Formerly | None) -> str:
    own = fid[_MONTH_AND_DASH:]
    if name == fid:
        return own
    later = name.removeprefix(f"{fid}{RUN_SEPARATOR}run-")
    number = clean_names.later_run(later) if later != name else None
    if number is not None:
        return f"{own}{RUN_SEPARATOR}run-{number}"
    for folder, old in (formerly.runs if formerly is not None else {}).items():
        if old == name:  # an old id first: it may look like a new one
            return folder
    folder = name[_MONTH_AND_DASH:]
    known = formerly is not None and folder in formerly.runs
    if name.startswith(f"{month}-") and (known or RUN_SEPARATOR not in folder):
        return _one(folder, "a run's name")
    _refuse(f"{name!r} is not a run of {fid} (its runs are `{fid}` and `{fid}--run-<n>`)")


def _debug_folder(name: str, fid: str, formerly: Formerly | None) -> str:
    prefix = f"{fid}{RUN_SEPARATOR}"
    if name.startswith(prefix):
        return _one(name[len(prefix) :], "a debug journal's name")
    for folder, old in (formerly.debug if formerly is not None else {}).items():
        if old == name:
            return folder
    _refuse(f"{name!r} is not a debug journal of {fid}")


def _own_name(kind: str, name: str, fid: str, formerly: Formerly | None) -> None:
    """A feature's own file is named for the feature, or by an id it had before."""
    ok = {fid}
    if formerly is not None:
        ok |= set(formerly.features)
        if formerly.spec is not None and kind in _SPECS:
            ok.add(formerly.spec)
    bare = name.removesuffix("-design") if kind in _SPECS else name
    if name not in ok and bare not in ok:
        _refuse(f"{name!r} is not {fid}'s {kind} (the id of its {kind} is {fid})")


def below(
    kind: str, name: str, fid: str, month: str, formerly: Formerly | None, *, after: bool = False
) -> str:
    """The path below a feature's directory of the artifact *name* of *kind*; with no name,
    where the kind is kept. With *after*, what is recorded for it after the merge."""
    if after:
        folder = ""
        if kind == "journal-plans":
            folder = _plan_folder(name, fid, formerly)
        elif kind == "usage":
            folder = _run_folder(name, fid, month, formerly)
        elif name:
            _own_name(kind, name, fid, formerly)
        return _below_after(kind, folder)
    if not name:
        return _FOLDERS.get(kind, "")
    if kind in _SINGLE:
        _own_name(kind, name, fid, formerly)
        return _SINGLE[kind]
    if kind in _PER_PLAN:
        tail = _PER_PLAN[kind]
        folder = _plan_folder(name, fid, formerly)
        return f"plans/{folder}" + (f"/{tail}" if tail else "")
    if kind in _PER_RUN:
        return f"runs/{_run_folder(name, fid, month, formerly)}/{_PER_RUN[kind]}"
    if kind == "journal-debug":
        return f"debug/{_debug_folder(name, fid, formerly)}.md"
    return f"evidence/{_segment(name, 'a file of the evidence')}"


# --- a feature and what fr keeps about it --------------------------------------------------


def _stat(path: Path) -> tuple[int, int] | None:
    try:
        st = path.stat()
    except OSError:
        return None
    return (st.st_size, st.st_mtime_ns)


@dataclass(frozen=True)
class CleanBookkeeping:
    """A feature's branch, base, heads and merge records, in its `feature.yaml` and
    `after-merge/merged.yaml`. `feature.yaml` is judged whenever it is read; one that is not
    valid answers nothing and is never written over."""

    directory: Path
    shown: str
    """How a message names the directory."""
    top: Path
    """The layout's root: nothing below it may be a link."""
    changed: Callable[[], None] | None = None
    """Called after a write, so the layout that made this reads what it wrote."""

    def where(self, item: Item) -> Path:
        if item == "merged":
            file = self.directory / AFTER / MERGED_FILE
            if file.is_symlink():
                _refuse(f"{file} is a link: merge records are never read or written through one")
        else:
            file = self.directory / FEATURE_FILE
        return unlinked(self.top, file)

    def _read(self) -> tuple[FeatureFile | None, list[str], str | None]:
        """(the file, what is wrong with it, its text); (None, [], None) when there is none."""
        named = f"{self.shown}/{FEATURE_FILE}"
        try:
            unlinked(self.top, self.directory / FEATURE_FILE)
        except SettingsError as e:
            return None, [f"{named}: {e}"], None
        text, why = read_text_checked(self.directory, self.directory / FEATURE_FILE)
        if why is not None:
            return None, [f"{named}: {why}"], None
        if text is None:
            return None, [], None
        parsed, problems = problems_of(text)
        return parsed, [f"{named}: {p}" for p in problems], text

    def _for_writing(self) -> FeatureFile | None:
        parsed, problems, _ = self._read()
        if problems:
            _refuse("will not write over an invalid file: " + "; ".join(problems))
        return parsed

    @property
    def claimed(self) -> bool:
        return self.branch_text is not None

    @property
    def branch_text(self) -> str | None:
        parsed, problems, text = self._read()
        if parsed is not None:
            return parsed.branch
        return claimed_by(text)[0] if problems and text is not None else None

    @property
    def base(self) -> str | None:
        parsed = self._read()[0]
        return parsed.base if parsed is not None else None

    @property
    def heads(self) -> list[str]:
        parsed = self._read()[0]
        return list(parsed.heads) if parsed is not None else []

    @property
    def merge_records(self) -> Path:
        return self.where("merged")

    @property
    def stamp(self) -> object:
        return _stat(self.directory / FEATURE_FILE), _stat(self.directory / AFTER / MERGED_FILE)

    def _write(self, data: FeatureFile) -> Path:
        file = self.where("owner")
        if file.is_symlink():
            _refuse(f"{file} is a link: it is never written through")
        file.parent.mkdir(parents=True, exist_ok=True)
        write_text_atomic(file, render_feature(data))
        if self.changed is not None:
            self.changed()
        return file

    def claim(self, branch: str, base: str | None, *, fork: str | None = None) -> tuple[Path, ...]:
        existing = self._for_writing()
        if existing is not None and existing.branch not in (None, branch):
            _refuse(
                f"{self.shown} belongs to branch {existing.branch!r}, not {branch!r}: "
                "one directory is one branch"
            )
        if existing is not None and existing.branch == branch and existing.fork != fork:
            _refuse(
                f"{self.shown} belongs to {branch!r} of {existing.fork or 'this repository'}, "
                f"not of {fork or 'this repository'}: a fork's branch has its own directory"
            )
        data: dict[str, Any] = existing.model_dump() if existing is not None else {"fr_schema": 1}
        data["branch"] = branch
        if fork is not None:
            data["fork"] = fork
        if base is not None and data.get("base") is None:
            data["base"] = base
        try:
            valid = FeatureFile.model_validate(data)
        except ValidationError as e:
            _refuse(f"{self.shown}/{FEATURE_FILE} would not be valid: {e.errors()[0]['msg']}")
        return (self._write(valid),)

    def add_head(self, sha: str) -> Path | None:
        if not is_full_sha(sha):
            _refuse(f"{sha!r} is not a full commit id")
        existing = self._for_writing()
        heads = list(existing.heads) if existing is not None else []
        if sha in heads:
            return None
        data: dict[str, Any] = existing.model_dump() if existing is not None else {"fr_schema": 1}
        data["heads"] = [*heads, sha]
        return self._write(FeatureFile.model_validate(data))

    def snapshot(self) -> dict[Path, bytes | None]:
        files = [self.where("owner"), self.where("merged")]
        return {f: f.read_bytes() if f.is_file() else None for f in files}

    def restore(self, before: Mapping[Path, bytes | None]) -> None:
        for path, data in before.items():
            if data is None:
                path.unlink(missing_ok=True)
            elif not path.is_file() or path.read_bytes() != data:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)


@dataclass(frozen=True)
class CleanFeature:
    """A feature, as the index read it."""

    entry: Entry
    root: Path

    @property
    def id(self) -> str:
        return self.entry.id

    @property
    def branch(self) -> str | None:
        return self.entry.file.branch if self.entry.file is not None else None

    @property
    def fork(self) -> str | None:
        return self.entry.file.fork if self.entry.file is not None else None

    @property
    def base(self) -> str | None:
        return self.entry.file.base if self.entry.file is not None else None

    @property
    def heads(self) -> tuple[str, ...]:
        return tuple(self.entry.file.heads) if self.entry.file is not None else ()

    @property
    def spec(self) -> str | None:
        """The feature whose spec this one delivered, when `feature.yaml` says so."""
        return self.entry.file.spec if self.entry.file is not None else None

    @property
    def merged(self) -> bool:
        return self.entry.merged

    @cached_property
    def stamp(self) -> object:
        return CleanBookkeeping(self.root, self.entry.rel, self.root.parents[2]).stamp


def _age(entry: Entry) -> tuple[str, int, str]:
    """Older first, among the features of one branch: the month, then the number a clash added
    to the name the branch gives (`x-2` is after `x`)."""
    branch, fork = entry.claims
    number = clean_names.clash_number(entry.name, branch or "", fork=fork)
    return entry.month, number, entry.name


def _may_hold(entry: Entry, branch: str, fork: str | None) -> bool:
    """Whether *entry*, whose file is not valid, may be the feature of *branch*: it names the
    branch, or it names none that can be read and its name is one the branch gives."""
    if entry.file is not None or not entry.problems:
        return False
    if entry.claims[0] is not None:
        return entry.claims == (branch, fork)
    return clean_names.clash_number(entry.name, branch, fork=fork) > 0


def _names_in(directory: Path) -> list[str]:
    """What *directory* holds, sorted; nothing when there is no such directory."""
    try:
        return sorted(p.name for p in directory.iterdir())
    except OSError:
        return []


@dataclass
class CleanLayout:
    """Where everything is in the clean layout. Constructed by `clean_over`."""

    top: Path
    placement_name: str
    own_id: str | None
    product: Path | None
    month: Callable[[], str]
    pushed: tuple[Path, str] | None = None
    """(the placement repository, the ref of its branch): when given, the features are read
    from that commit (`read_git`: three git processes however many there are), never from the
    checkout. The checkout is still where a path is, and what a write changes."""
    _frozen: dict[str, tuple[str | None, str | None]] = field(
        default_factory=dict, init=False, repr=False
    )
    _given: set[str] = field(default_factory=set, init=False, repr=False)
    """The ids `feature_for_branch` gave: theirs may have no directory yet."""

    # --- the layout's own places

    @property
    def placement(self) -> str:
        return self.placement_name

    @property
    def root(self) -> Path:
        return self.top

    @property
    def own(self) -> str | None:
        return self.own_id

    @property
    def epic_root(self) -> Path:
        return self.top / EPICS

    @property
    def features_dir(self) -> Path:
        return self.top / FEATURES

    @cached_property
    def index(self) -> Index:
        """Every feature below the root, read at the first question that needs them."""
        if self.pushed is not None:
            return read_git(*self.pushed)
        return read_disk(self.top)

    def _forget(self) -> None:
        """What was read is stale after one of this layout's own writes: read again."""
        for cached in ("index", "_features"):
            self.__dict__.pop(cached, None)

    def _u(self, path: Path) -> Path:
        return unlinked(self.top, path)

    def _own(self) -> str:
        if self.own_id is None:
            _refuse("this checkout writes no feature: name one (`feature=`)")
        return self.own_id

    def _dir_of(self, fid: str) -> Path:
        found = split_id(fid)
        if found is None:
            _refuse(f"{fid!r} is not a feature id")
        here = self.features_dir / found[0] / found[1]
        return self._u(here)

    def _holders_of(self, kind: str, name: str) -> list[tuple[str, str]]:
        n = clean_names.normalise_id(name)
        if kind in _SPECS:
            return self.index.old("spec", n.removesuffix("-design"))
        group = "plans" if kind in _PER_PLAN else "runs" if kind in _PER_RUN else "debug"
        return self.index.old(group, n)

    def _new(self, text: str) -> str:
        """*text* as a new feature's id. One that starts with a whole date reads like an old
        id, and an old id is never guessed: some feature must have it (or be about to)."""
        known = text in self.index.entries or text in self._given or text == self.own_id
        if clean_names.looks_old(text) and not known:
            _refuse(f"no feature holds {text!r}, as an old id or as its own")
        return text

    def _ambiguous(self, text: str, holders: Iterable[str]) -> NoReturn:
        raise AmbiguousIdError(
            f"{text!r} names more than one feature: {', '.join(sorted(holders))}"
        )

    def _live_clash(self, text: str, live: str, holders: Iterable[str]) -> None:
        """An id a live feature has as its own, that another feature held before: refused,
        naming both (R9); the feature that holds both is no clash."""
        others = set(holders) - {live}
        if live in self.index.entries and others:
            self._ambiguous(text, {live, *others})

    def _resolve(self, feature: str, kind: str = "", name: str = "") -> str:
        """The new id of *feature*, which may be a slash id, an old feature id, or new."""
        n = clean_names.normalise_id(feature)
        holders = [fid for fid, _ in self.index.old("features", n)]
        self._live_clash(n, n, holders)
        if n in self.index.entries or (not holders and split_id(n) is not None):
            return self._new(n)
        if len(holders) > 1 and kind in FEATURE_KINDS and name:
            asked = {fid for fid, _ in self._holders_of(kind, name)}
            holders = [h for h in holders if h in asked] or holders
        if len(holders) > 1:
            self._ambiguous(n, holders)
        if holders:
            return holders[0]
        _refuse(f"{feature!r} is not a feature id")

    def _owner(self, kind: str, name: str) -> str:
        """The feature that holds the artifact *name* of *kind*: the old ids first, then the
        text of a new id."""
        n = clean_names.normalise_id(name)
        found = self._holders_of(kind, n) if kind not in _SINGLE or kind in _SPECS else []
        if not found and kind in _SINGLE:
            found = self.index.old("features", n)
        if not found and kind in _PER_RUN:
            found = [(fid, "") for fid in self.index.run_feature(n)]
        holders = sorted({fid for fid, _ in found})
        text = n.partition(RUN_SEPARATOR)[0]
        self._live_clash(n, text.removesuffix("-design" if kind in _SPECS else ""), holders)
        if len(holders) > 1:
            self._ambiguous(n, holders)
        if holders:
            return holders[0]
        if split_id(text) is None:
            _refuse(f"no feature holds the {kind} {name!r}")
        bare = text.removesuffix("-design") if kind in _SPECS else text
        return self._new(
            bare if text not in self.index.entries and bare in self.index.entries else text
        )

    def _formerly(self, fid: str) -> Formerly | None:
        entry = self.index.entries.get(fid)
        return entry.file.formerly if entry is not None and entry.file is not None else None

    def _where(self, kind: str, name: str, feature: str | None) -> tuple[str, Path]:
        """(the feature's id, its directory) for the artifact asked for."""
        if feature is not None:
            fid = self._resolve(feature, kind, name)
        elif name and kind != "evidence":
            fid = self._owner(kind, name)
        else:
            fid = self._own()
        return fid, self._dir_of(fid)

    # --- a file and its id

    def path(self, kind: str, name: str = "", *, feature: str | None = None) -> Path:
        if kind in paths.CONFIG_KINDS:
            if self.product is None:
                _refuse(f"the {kind!r} configuration is below the product checkout")
            kept = Path(repo_rel(kind, name)).relative_to(paths.KIND_DIRS[kind])
            return paths.config_kind_path(self.product, kind) / kept
        if kind in _EPICS:
            return self._u(
                self.epic_root / _one(name, "an epic's name") / _EPICS[kind]
                if name
                else self.epic_root
            )
        if kind in _REPO:
            folder = self.top / REPO_DIR / _REPO[kind]
            return self._u(folder / _segment(name, "a name") if name else folder)
        if kind == "formerly":
            return self._u(self.top / REPO_DIR / _FORMERLY_FILE)
        if kind == "acceptance-fragment" and name == _LEGACY:
            return self._u(self.top / REPO_DIR / _LEGACY_FILE)
        if kind not in FEATURE_KINDS:
            _refuse(
                f"the clean layout keeps no {kind!r}"
                + (
                    " (a feature merges in place; nothing is archived)"
                    if "archived" in kind
                    else ""
                )
            )
        name = clean_names.normalise_id(name) if kind != "evidence" else name
        fid, directory = self._where(kind, name, feature)
        month = fid[:MONTH_DIGITS]
        return self._u(directory / below(kind, name, fid, month, self._formerly(fid)))

    def path_in(self, root: Path, kind: str, name: str = "") -> Path:
        here = f"{Path(root).parent.name}-{Path(root).name}"
        asked = clean_names.normalise_id(name)
        fid = here if split_id(here) is not None else asked.partition(RUN_SEPARATOR)[0]
        month = fid[:MONTH_DIGITS] if split_id(fid) is not None else MONTH_PLACEHOLDER
        made = Path(root) / below(kind, asked, fid, month, self._formerly_at(Path(root)))
        top = self.top if Path(root).is_relative_to(self.top) else Path(root)
        return unlinked(top, made)

    @staticmethod
    def _formerly_at(directory: Path) -> Formerly | None:
        text, _ = read_text_checked(directory, directory / FEATURE_FILE)
        parsed = problems_of(text)[0] if text is not None else None
        return parsed.formerly if parsed is not None else None

    def shown(self, feature: str, name: str, *, recorded: bool = False) -> str:
        shown = self.name_of(self._dir_of(self._resolve(feature)))
        return f"{shown}/{AFTER + '/' if recorded else ''}{name}".rstrip("/")

    def record_dir(self, feature: str) -> Path:
        directory = self._dir_of(self._resolve(feature))
        return self._u(directory / AFTER)

    def bookkeeping(self, feature: str) -> Bookkeeping:
        directory = self._dir_of(self._resolve(feature))
        return CleanBookkeeping(directory, self.name_of(directory), self.top, self._forget)

    def rel(self, kind: str, name: str = "") -> str:
        return self.name_of(self.path(kind, name))

    def emitted(self, rel: str, *, feature: str | None = None) -> Path:
        asked = self._resolve(feature) if feature is not None else None
        if rel == "":
            return self._dir_of(asked or self._own())
        text = rel.replace("\\", "/")
        if text.startswith("/") or "\0" in text or unsafe_path(text):
            _refuse(f"{rel!r} is not a path inside a feature or the placement")
        parts = text.split("/")
        if parts[0] in (FEATURES, EPICS, REPO_DIR, README):
            if parts[0] == FEATURES and len(parts) >= 3:  # noqa: PLR2004
                here = f"{parts[1]}-{parts[2]}"
                if asked is not None and here != asked:
                    _refuse(f"{rel!r} is in another feature than {asked}")
                if split_id(here) is not None:
                    self._dir_of(here)
            elif parts[0] == FEATURES and asked is not None:
                _refuse(f"{rel!r} is in another feature than {asked}")
            return self._u(self.top / text)
        hits = [h for h in self.index.old_path(text) if asked in (None, h[0])]
        kept = self.index.repo_formerly
        moved = kept.paths.get(text) if kept is not None else None
        if len(hits) + (moved is not None) > 1:
            raise AmbiguousIdError(
                f"the old path {text!r} was held by more than one: "
                + ", ".join([h[0] for h in hits] + ([REPO_DIR] if moved is not None else []))
            )
        if moved is not None:
            return self._u(self.top / REPO_DIR / moved)
        if hits:
            directory = self._dir_of(hits[0][0])
            return self._u(directory / hits[0][1])
        found = id_of_rel(text)
        if found is not None and self._keeps(found[0]):
            kind, name = found
            inside = text.removeprefix(repo_rel(kind, name)).strip("/")
            where = self.path(kind, name, feature=asked)
            return self._u(where / inside) if inside else where
        if parts[0] not in _OWN_NAMES:
            why = "; ".join(self.index.repo_problems)
            _refuse(
                f"{rel!r} is no file of a feature, and no old path that is kept"
                + (f" ({why})" if why else "")
            )
        directory = self._dir_of(asked or self._own())
        return self._u(directory / text)

    @staticmethod
    def _keeps(kind: str) -> bool:
        """Whether the clean layout holds an artifact of *kind* (not a folder an old root had)."""
        return (
            kind in FEATURE_KINDS or kind in _EPICS or kind in _REPO or kind in paths.CONFIG_KINDS
        )

    def name_of(self, path: Path | str) -> str:
        if isinstance(path, str):
            return path
        for there, root in ((path, self.top), (path.resolve(), self.top.resolve())):
            if there.is_relative_to(root):
                return there.relative_to(root).as_posix()
        return path.as_posix()

    def _placed(self, path: Path | str) -> tuple[str, str, str, list[str]]:
        """(the top directory, the feature's id, its month, the rest) of a path below the
        root; no feature and no month where it is in none."""
        parts = self.name_of(path).split("/")
        if parts[0] == FEATURES and len(parts) >= 3:  # noqa: PLR2004
            fid = f"{parts[1]}-{parts[2]}"
            if split_id(fid) is not None:
                return FEATURES, fid, parts[1], parts[3:]
        return parts[0], "", "", parts[1:]

    def id_of(self, path: Path | str) -> tuple[str, str] | None:
        top, fid, month, rest = self._placed(path)
        if top == FEATURES and fid:
            found = role_of(fid, month, rest)
            return (found[0], found[1]) if found is not None else None
        if top == EPICS and len(rest) == 2:  # noqa: PLR2004
            kind = next((k for k, f in _EPICS.items() if f == rest[1]), None)
            return (kind, rest[0]) if kind is not None else None
        if top == REPO_DIR and rest:
            return self._repo_id(rest)
        if isinstance(path, str):
            return id_of_rel(path)
        return None

    @staticmethod
    def _repo_id(rest: list[str]) -> tuple[str, str] | None:
        if rest == [_LEGACY_FILE]:
            return "acceptance-fragment", _LEGACY
        if rest == [_FORMERLY_FILE]:
            return "formerly", ""
        kind = next((k for k, f in _REPO.items() if f == rest[0]), None)
        return (kind, "/".join(rest[1:])) if kind is not None and len(rest) > 1 else None

    def home_of(self, path: Path | str) -> Home | None:
        top, fid, _, rest = self._placed(path)
        return Home(fid, rest[0] == AFTER) if top == FEATURES and fid and rest else None

    def held(self, kind: str, *, feature: str | None = None) -> dict[str, Path]:
        if kind in _EPICS:
            return {
                d.name: d / _EPICS[kind]
                for d in self._children(self.epic_root)
                if self._u(d / _EPICS[kind]).is_file()
            }
        if kind not in FEATURE_KINDS:
            return {}
        fid = self._resolve(feature, kind) if feature is not None else self._own()
        directory, month = self._dir_of(fid), fid[:MONTH_DIGITS]
        if kind in _SINGLE:
            file = self._u(directory / _SINGLE[kind])
            return {fid: file} if file.is_file() else {}
        if kind in _PER_PLAN:
            tail = _PER_PLAN[kind]
            return {
                f"{fid}{RUN_SEPARATOR}{d.name}": (d / tail if tail else d)
                for d in self._children(directory / "plans")
                if self._u(d / (tail or "_meta.yaml")).is_file()
            }
        if kind in _PER_RUN:
            file_name = _PER_RUN[kind]
            return {
                f"{month}-{d.name}": d / file_name
                for d in self._children(directory / "runs")
                if self._u(d / file_name).exists()
                and (d / file_name).is_dir() == (kind == "records")
            }
        if kind == "journal-debug":
            return {
                f"{fid}{RUN_SEPARATOR}{p.stem}": p
                for p in self._listed(directory / "debug")
                if p.suffix == ".md" and p.is_file()
            }
        evidence = directory / "evidence"
        return {p.relative_to(evidence).as_posix(): p for p in self._files_below(evidence)}

    def _listed(self, directory: Path) -> list[Path]:
        """What *directory* holds, sorted, each judged as `path` judges it: a link is refused by
        name. Left out, the file behind it would read as "there is none" (a journal with no
        findings, a run that never was)."""
        return [self._u(directory / name) for name in _names_in(self._u(directory))]

    def _children(self, directory: Path) -> list[Path]:
        return [p for p in self._listed(directory) if p.is_dir()]

    def _files_below(self, directory: Path) -> Iterable[Path]:
        for p in self._listed(directory):
            if p.is_dir():
                yield from self._files_below(p)
            elif p.is_file():
                yield p

    def after_merge(self, feature: str, kind: str, name: str = "") -> Path:
        fid = self._resolve(feature, kind, name)
        month = fid[:MONTH_DIGITS]
        asked = clean_names.normalise_id(name)
        directory = self._dir_of(fid)
        return self._u(directory / below(kind, asked, fid, month, self._formerly(fid), after=True))

    def journal_parts(self, kind: str, name: str) -> list[Path]:
        """The files that hold the journal *name*, in the order they are read: the one before
        the feature's merge, then the one after it (R9)."""
        if kind not in ("journal-specs", "journal-plans"):
            _refuse(f"a {kind!r} is not recorded in two parts")
        fid, _ = self._where(kind, clean_names.normalise_id(name), None)
        return [self.path(kind, name, feature=fid), self.after_merge(fid, kind, name)]

    # --- the features

    def features(self) -> Sequence[CleanFeature]:
        return self._features

    @cached_property
    def _features(self) -> tuple[CleanFeature, ...]:
        return tuple(
            CleanFeature(entry, self.top / entry.rel) for entry in self.index.entries.values()
        )

    def linked_out(self) -> Mapping[str, Path]:
        return {fid: self.top / rel for fid, rel in self.index.linked_out.items()}

    def problems(self) -> dict[str, list[str]]:
        """What is wrong with the features, by id (or by the name that is none), each message
        naming the file and the field."""
        return self.index.problems()

    def _lookup(self, branch: str, fork: str | None, *, unmerged: bool) -> Entry | None:
        """The feature of *branch*. One whose file is not valid may be it: that is refused,
        naming the file, never answered as "none", which would start a second directory."""
        if paths.unsafe_branch(branch) is not None:
            return None
        every = [
            e for e in self.index.entries.values()
            if e.file is not None and e.claims == (branch, fork)
        ]  # fmt: skip
        pool = [e for e in every if not e.merged]
        if not pool:
            doubtful = [
                e for e in self.index.entries.values()
                if not (unmerged and e.merged) and _may_hold(e, branch, fork)
            ]  # fmt: skip
            if doubtful:
                _refuse(
                    f"which feature {branch!r} has cannot be told: "
                    + "; ".join(p for e in doubtful for p in e.problems)
                )
            pool = [] if unmerged else every
        return max(pool, key=_age) if pool else None

    def feature_of_branch(self, branch: str, *, fork: str | None = None) -> str | None:
        found = self._lookup(branch, fork, unmerged=False)
        return found.id if found is not None else None

    def feature_for_branch(self, branch: str, *, fork: str | None = None) -> str:
        found = self._lookup(branch, fork, unmerged=True)
        if found is not None:
            return found.id
        month = self.month()
        there = [f"{month}-{name}" for name in _names_in(self.features_dir / month)]
        try:
            name = clean_names.choose_name(
                branch, month, taken=there, formerly=self.index.unavailable(), fork=fork
            )
            fid = clean_names.new_feature_id(month, name)
        except clean_names.NamingError as e:
            _refuse(str(e))
        self._given.add(fid)
        return fid

    def slug_of_branch(self, branch: str) -> str:
        return paths.feature_id(branch)

    def owner_of_row(self, feature: str, spec: str | None = None) -> str:
        """The feature itself: a row is carried by the pull request of its feature's branch.
        Not told when the feature has no branch (a spec nobody started) or when another
        feature's `spec` key names it (its spec was delivered through that one): R24."""
        fid = self._resolve(feature)
        entry = self.index.entries.get(fid)
        if entry is None:
            raise RowUnknownError(f"{feature!r} is not a feature")
        if entry.file is None or entry.file.branch is None:
            raise RowUnknownError(
                f"{fid} has no branch, so the pull request that carries its gate cannot be told"
            )
        for other in self.index.entries.values():
            if other.id != fid and other.file is None:
                why = "; ".join(other.problems) or f"{other.rel}/{FEATURE_FILE}: there is none"
                raise RowUnknownError(
                    f"{other.id} cannot be read ({why}), so whether it delivered the spec of "
                    f"{fid} is not known"
                )
        deliverers = sorted(
            e.id for e in self.index.entries.values() if e.file is not None and e.file.spec == fid
        )
        if deliverers:
            raise RowUnknownError(
                f"{', '.join(deliverers)} delivered the spec of {fid}, so the pull request "
                "that carries its gate cannot be told"
            )
        return fid

    def carried_runs(self, feature: str) -> list[str] | None:
        return None

    # --- what the placement branch holds

    def _product(self) -> Path:
        if self.product is None:
            _refuse(
                "the history of the placement branch is read from the product checkout: none given"
            )
        return self.product

    def frozen_commits(
        self, features: Iterable[MergedFeature], kind: str
    ) -> dict[str, tuple[str | None, str | None]]:
        """Each feature's files froze together, at its merge: *kind* changes nothing, and what
        one call found the next one knows. One read of the branch's history for all of them,
        by `fr.placement.merged` and `RefHistory`, whose `features/<month>` and `<name>` are
        the `top` and `entry` they take from a root (git's own `--before` answer)."""
        from fr.placement.merged import frozen_commits

        asked = list(features)
        new = [f for f in asked if f.feature not in self._frozen]
        if new:
            self._frozen |= frozen_commits(new, self.placement_name, self._product())
        return {f.feature: self._frozen[f.feature] for f in asked}

    def frozen_commit(self, feature: MergedFeature, kind: str) -> tuple[str | None, str | None]:
        from fr.artifacts.view import ViewUnreachable

        try:
            return self.frozen_commits([feature], kind)[feature.feature]
        except ViewUnreachable as e:
            return None, (
                f"{feature.feature}: cannot read the fr history its merge is frozen at ({e}); "
                "none of its fragments count as merged"
            )

    # The readers of a commit's files (`files`, `recorded`, `holders`, `every`) are turned over
    # to this layout with the writers, in phase 4 (spec 2026-12-12-fr-branch-layout): they
    # read the tree and the old ids this index keeps.

    def files(self, wants: Iterable[Want]) -> dict[Want, dict[str, str] | ViewUnreachable]:
        raise NotImplementedError(_PHASE_4)

    def recorded(self, features: Iterable[MergedFeature], kind: str) -> dict[str, Recorded]:
        raise NotImplementedError(_PHASE_4)

    def holders(self, kind: str) -> list[tuple[str, str]]:
        raise NotImplementedError(_PHASE_4)

    def every(
        self, kind: str, *, problems: list[FileProblem] | None = None
    ) -> dict[str, dict[str, str]]:
        raise NotImplementedError(_PHASE_4)


_PHASE_4 = "the clean layout reads a commit's files with the placement readers (phase 4)"


def clean_over(
    root: Path,
    placement: str,
    feature: str | None = None,
    *,
    product: Path | None = None,
    month: Callable[[], str] = month_of_today,
    pushed: tuple[Path, str] | None = None,
) -> CleanLayout:
    """The clean layout of the placement root *root* (quiet or stealth), *feature* being the
    one this checkout writes, *month* the month a new feature starts in."""
    if placement not in (paths.QUIET, paths.STEALTH):
        _refuse(f"the clean layout is for quiet or stealth, not {placement!r}")
    return CleanLayout(Path(root), placement, feature, product, month, pushed)


__all__ = [
    "FEATURE_KINDS",
    "RUN_KINDS",
    "AmbiguousIdError",
    "CleanBookkeeping",
    "CleanFeature",
    "CleanLayout",
    "below",
    "clean_over",
    "location_problems",
    "role_of",
    "unlinked",
]

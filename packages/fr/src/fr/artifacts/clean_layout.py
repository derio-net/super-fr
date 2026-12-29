"""The clean layout of the placement branch, under quiet and stealth (spec
2026-12-12-fr-branch-layout R1-R5, R8-R10, section A).

The root holds `README.md`, `epics/`, `features/` and `repo/`. A feature is
`features/<YYYY-MM>/<name>/`, two directories deep: its id is `<YYYY-MM>-<name>`, NOT its
branch's slug, and a file inside it is named by its role (`spec.md`, `plans/<name>/`,
`runs/<name>/run.yaml`, `after-merge/`...). `CleanLayout` implements `fr.artifacts.layout.Layout`
over it, for writers and readers alike. While the branch is in the old layout a reader's is over
a conversion made locally (`fr.placement.unconverted`), and a writer is refused (R19).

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

import os
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from functools import cached_property
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING, Any, Final, NoReturn

from pydantic import ValidationError

from fr.artifacts import clean_names, paths
from fr.artifacts.atomic import write_text_atomic
from fr.artifacts.bookkeeping import Bookkeeping, Item, append, is_full_sha
from fr.artifacts.clean_index import (
    AFTER,
    LATE,
    LEGACY_FILE,
    MERGED_FILE,
    REPO_DIR,
    Entry,
    Index,
    forget,
    index_of,
    read_git,
    read_text_checked,
    unreadable,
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
    repo_rels,
)
from fr.artifacts.view import unsafe_path
from fr.settings import SettingsError

if TYPE_CHECKING:
    from fr.artifacts.layout import AsMerged, Recorded
    from fr.artifacts.view import FileProblem, ViewUnreachable
    from fr.placement.clean_read import At
    from fr.placement.merged import MergedFeature, MergedView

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
    **{kind: f"{kind}.yaml" for kind in ("followup", "tester-results")},
    "records": "records",
    "shape": "shape.md",
    "pr-body": "pr-body.md",
    "heads": "heads.json",
}
"""Kinds kept under `runs/<name>/`, and the file in it."""
RUN_KINDS: Final = frozenset(_PER_RUN)
_JOURNALS: Final = frozenset({"journal-specs", "journal-plans"})
"""The journals that go on after a merge, in a second file (R9)."""
_GOES_ON: Final = _JOURNALS | {"usage", "journal-debug"}
"""What has a later part after a merge: a journal's entries, and a usage file priced again. A
debug journal's later part holds only the `op` records of its run's planless operations."""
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
LEGACY_SINCE: Final = f"{LEGACY_FILE} (amended since)"
"""How a reader names what was added to the legacy rows after they stood: they and it are one
file, for nothing in `repo/` freezes (R8), and no file has this name."""
_FORMERLY_FILE: Final = "formerly.yaml"
FEATURE_KINDS: Final = frozenset({*_SINGLE, *_PER_PLAN, *_PER_RUN, "journal-debug", "evidence"})
"""Every kind a feature's directory holds."""


def globs_of(*kinds: str) -> tuple[str, ...]:
    """Where every file of the artifacts of *kinds* is below the placement's root, as globs, what
    was recorded after a merge among them: for whoever walks all of them (`fr.artifacts.registry`).
    A kind that is a folder is globbed as the folder."""
    feature = f"{FEATURES}/*/*"
    out: list[str] = []
    for kind in kinds:
        if kind in _EPICS:
            out.append(f"{EPICS}/*/{_EPICS[kind]}")
        elif kind in _SINGLE:
            out.append(f"{feature}/{_SINGLE[kind]}")
        elif kind in _PER_PLAN:
            out.append(f"{feature}/plans/*/{_PER_PLAN[kind]}".rstrip("/"))
        elif kind in _PER_RUN:
            out.append(f"{feature}/runs/*/{_PER_RUN[kind]}")
        elif kind == "journal-debug":
            out.append(f"{feature}/debug/*.md")
        if kind in {*_GOES_ON, "acceptance-fragment", GATE_PASSES}:
            out.append(f"{feature}/{_below_after(kind, '*')}")
        if kind == "acceptance-fragment":
            out.append(f"{REPO_DIR}/{LEGACY_FILE}")
    return tuple(out)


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


def feature_at(directory: Path) -> tuple[Path, str] | None:
    """(the placement's root, the feature's id) of a feature's own *directory*, by its path
    alone; None for a directory that is no feature's."""
    month, features = directory.parent, directory.parent.parent
    fid = f"{month.name}-{directory.name}"
    if features.name != FEATURES or split_id(fid) is None:
        return None
    return features.parent, fid


def archived_plan(directory: Path) -> bool:
    """Is this an archive folder, or the same plan after a move or conversion?

    A mixed feature keeps the old ids of just the archived plans. Neither a merge
    alone nor a former name makes a live plan historical.
    """
    from fr.placement.merged import merged_features, parse_cache
    from fr.placement.unconverted import product_of

    parent = directory.parent
    for kind in ("plan-archived", "plan-legacy-archived"):
        if any(parent.match(rel) for rel in repo_rels(kind)):
            return True

    # Conversion keeps legacy archived-plans in the placement's own archive.
    if parent.match(f"{REPO_DIR}/{_REPO['plan-legacy-archived']}"):
        return True
    root = parent.parent
    feature = feature_at(root)
    if parent.name != paths.PLANS_FOLDER or feature is None:
        return False
    formerly = CleanLayout._formerly_at(root)
    if formerly is None or directory.name not in formerly.plans:
        return False
    old = formerly.plans[directory.name]
    # A move or conversion keeps each archived plan's path independently
    # of the other directories that went into its feature.
    now = directory.relative_to(root) / "_meta.yaml"
    if any(
        formerly.paths.get(f"{rel}/{old}/_meta.yaml") == now.as_posix()
        for kind in ("plan-archived", "plan-legacy-archived")
        for rel in repo_rels(kind)
    ):
        return True
    text, _ = read_text_checked(root, root / AFTER / MERGED_FILE)
    if not text:
        return False
    records, _ = parse_cache(text)
    if not records:
        return False
    last = records[-1]
    if not (last.closeout or (last.moved and old in last.archived)):
        return False

    # An older move kept only a merge record. It is a cache, so ask the
    # ordinary merge judge whether it describes this feature's actual merge.
    top, fid = feature
    copied = product_of(root)
    source = paths.snapshot_source(root)
    product = copied[1] if copied else source.repo if source else top
    layout = clean_over(top, paths.QUIET, product=product)
    merged = merged_features(layout, product).get(fid)
    return merged is not None and merged.sha == last.merged


def role_of(fid: str, month: str, parts: Sequence[str]) -> tuple[str, str, str] | None:
    """(kind, id, the path inside the artifact) of the path *parts*, below the directory of
    feature *fid* (which started in *month*); None for what is no artifact's. The path inside is
    empty for the artifact's own file, and for the folder of a plan or a run. A run's folder
    holds the files of `_PER_RUN` and nothing else: any other file in it is no artifact's."""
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
        return None
    if head == "debug" and len(rest) == 1 and rest[0].endswith(".md"):
        return "journal-debug", f"{fid}{RUN_SEPARATOR}{rest[0][:-3]}", ""
    if head == "evidence":
        return "evidence", "/".join(rest), ""
    if head == AFTER:
        return _after_role(fid, month, rest)
    return None


def file_role(fid: str, month: str, parts: Sequence[str]) -> tuple[str, str, str] | None:
    """`role_of` for a path that is known to be a file, which is what whoever lists a commit
    has: a file where the folder of a plan, a run or its records belongs is no artifact's."""
    role = role_of(fid, month, parts)
    folder = role is not None and role[0] in ("plan", "run", "records") and not role[2]
    if folder and tuple(parts[2:]) != (_PER_RUN["run"],):
        return None
    return role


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
        if file.startswith("debug-journal-") and file.endswith(".md"):
            debug = file[len("debug-journal-") : -len(".md")]
            return "journal-debug", f"{fid}{RUN_SEPARATOR}{debug}", ""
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
    if kind == "journal-debug":
        return f"{AFTER}/debug-journal-{folder}.md"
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
    for folder, old in (formerly.plans if formerly is not None else {}).items():
        if old == name:  # an old id first: that of a renamed plan looks like a new one
            return folder
    if name.startswith(prefix):
        folder = name[len(prefix) :]
        if formerly is not None and folder in formerly.plans:
            return folder
        try:
            return clean_names.check_plan_name(folder)
        except clean_names.NamingError as e:
            _refuse(str(e))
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


def _names_before(kind: str, formerly: Formerly | None) -> set[str]:
    """The names a feature's spec, rows or spec journal had: its spec's, and that of one whose
    old path is kept because it had another."""
    if formerly is None:
        return set()
    held = [i for old in formerly.paths if (i := id_of_rel(old)) is not None]
    return {n for k, n in held if k.replace("-archived", "") == kind} | (
        {formerly.spec} if formerly.spec is not None else set()
    )


def _own_name(kind: str, name: str, fid: str, formerly: Formerly | None) -> None:
    """A feature's own file is named for the feature, or by an id it had before."""
    ok = {fid}
    if formerly is not None:
        ok |= set(formerly.features)
        if kind in _SPECS:
            ok |= _names_before(kind, formerly)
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
        elif kind == "journal-debug":
            folder = _debug_folder(name, fid, formerly) if name else "*"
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
        own = parsed.heads if parsed is not None else []
        return list(dict.fromkeys([*own, *late_heads(self._records() or "")]))

    def _records(self) -> str | None:
        """The text of the merge records; None when there are none."""
        file = self.where("merged")
        text, why = read_text_checked(self.directory, file)
        if why is not None:
            _refuse(f"{file}: {why}")
        return text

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

    def take_over(self, branch: str, base: str | None) -> tuple[Path, ...]:
        """Give the directory to *branch*, in place of one that was given up (R7): its base and
        its heads are the new branch's, for the old one's would corroborate a merge that is not
        this feature's. Nothing else writes over a branch, a fork or a base."""
        existing = self._for_writing()
        if existing is None:
            _refuse(f"{self.shown} has no {FEATURE_FILE}: there is nothing to take over")
        if self._records() is not None:
            _refuse(f"{self.shown} has merged: it is never taken over")
        data: dict[str, Any] = existing.model_dump() | {"branch": branch, "base": base, "heads": []}
        data.pop("fork", None)
        return (self._write(FeatureFile.model_validate(data)),)

    def add_head(self, sha: str, *, merged: bool = False) -> Path | None:
        if not is_full_sha(sha):
            _refuse(f"{sha!r} is not a full commit id")
        if merged or self._records() is not None:  # it has merged: nothing but the records changes
            if sha in self.heads:
                return None
            file = append(self.where("merged"), f"- head: {sha}\n")
            if self.changed is not None:
                self.changed()
            return file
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
        """Those in `feature.yaml`, then the ones recorded after its merge."""
        own = self.entry.file.heads if self.entry.file is not None else ()
        return tuple(dict.fromkeys([*own, *late_heads(self.entry.records or "")]))

    @property
    def records(self) -> str | None:
        """The text of its merge records; None when it has none."""
        if self.entry.merged and self.entry.records is None:
            return UNREADABLE
        return self.entry.records

    @property
    def spec(self) -> str | None:
        """The feature whose spec this one delivered, when `feature.yaml` says so."""
        return self.entry.file.spec if self.entry.file is not None else None

    @property
    def merged(self) -> bool:
        return self.entry.merged

    @property
    def stamp(self) -> object:
        """What was read: an answer kept by it is this feature's as long as it says the same."""
        entry = self.entry
        return entry.claims, self.base, self.heads, self.records, self.spec, entry.problems


UNREADABLE: Final = "\0"
"""What `CleanFeature.records` gives for a file that cannot be read: no YAML, so a reader says
so, and never takes it for a feature with no record."""


def late_heads(text: str) -> list[str]:
    """The product heads that the merge records *text* name beside the merges (R5): one `head`
    of its own for each push after the merge, for nothing else of the feature changes then."""
    import yaml

    from fr.yamlio import load_foreign

    try:
        data = load_foreign(text)
    except yaml.YAMLError:
        return []
    return [
        head
        for entry in (data if isinstance(data, list) else ())
        if isinstance(entry, dict) and "merged" not in entry
        and isinstance(head := entry.get("head"), str) and is_full_sha(head)
    ]  # fmt: skip


def _age(entry: Entry) -> tuple[bool, str, int, str]:
    """Older first, among the features of one branch: the month, then the number a clash added
    to the name the branch gives (`x-2` is after `x`). One not named for the branch (what a
    conversion found beside its work in the same old directory) is before them all."""
    branch, fork = entry.claims
    number = clean_names.clash_number(entry.name, branch or "", fork=fork)
    return number > 0, entry.month, number, entry.name


def _may_hold(entry: Entry, branch: str, fork: str | None) -> bool:
    """Whether *entry*, whose file is not valid, may be the feature of *branch*: it names the
    branch, or it names none that can be read and its name is one the branch gives."""
    if entry.file is not None or not entry.problems:
        return False
    if entry.claims[0] is not None:
        return entry.claims == (branch, fork)
    return clean_names.clash_number(entry.name, branch, fork=fork) > 0


def _names_in(directory: Path) -> list[str]:
    """What *directory* holds, sorted; nothing when there is no such directory. One that cannot
    be listed is refused (`clean_index.unreadable`)."""
    try:
        return sorted(p.name for p in directory.iterdir())
    except FileNotFoundError, NotADirectoryError:
        return []
    except OSError as e:
        raise unreadable(directory, e) from e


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
    from that commit, whose root is the directory `pushed_base` there (`read_git`: three git
    processes however many there are), never from the checkout. The checkout is still where a path
    is, and what a write changes."""
    pushed_base: str = ""
    _frozen: dict[tuple[str, str, bool], tuple[str | None, str | None]] = field(
        default_factory=dict, init=False, repr=False
    )
    starter: Callable[[], str] | None = field(default=None, repr=False)
    """What makes this checkout's own directory, on a writer's layout alone (`start`)."""
    candidates: tuple[tuple[str, ...], ...] = ()
    """On a CI snapshot, the parts of each contributing feature, in landing order."""
    pins: Mapping[str, str] = field(default_factory=dict)
    """Feature id -> the placement commit (clean layout) its files are read at as it merged,
    whatever the commit dates say: the commit its pull request landed with, which the triage
    driver tells from the forge's push log (spec 2026-12-batch-landing-evidence R1, R3). For an
    adopted feature's acceptance rows it stands for the adoption, and the first freeze stays
    (`fr.acceptance.fold`)."""
    _given: set[str] = field(default_factory=set, init=False, repr=False)
    """The ids `feature_for_branch` gave: theirs may have no directory yet."""
    epics_top: Path | None = None
    """Another directory that holds `epics/` alone, on a reader's layout whose own is behind the
    published one (`fr.placement.published_epics`): every question about an epic is answered
    there. It starts at `epics/` too, so a file has the same name in both."""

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

    def start(self) -> str:
        """The feature this checkout writes, whose directory is there when this returns: the
        first write of a branch makes it (`fr.placement.own.begin`). Called before an id is
        made of it, for the name may be another's by then."""
        if self.starter is not None:
            make, self.starter = self.starter, None
            self.own_id = make()
            self._forget()
        return self._own()

    @property
    def archives(self) -> bool:
        return False

    @property
    def own_parts(self) -> tuple[str, ...]:
        if self.candidates:
            return tuple(part for group in self.candidates for part in group)
        return self.parts_of(self.own_id) if self.own_id is not None else ()

    def parts_of(self, fid: str) -> tuple[str, ...]:
        """The feature *fid* and every other one a conversion made of the same old directory."""
        entries = self.index.entries
        own = entries.get(fid)
        if own is None or own.file is None or own.file.branch is None:
            return (fid,)
        # what one old directory held shares its branch, its base and its merge
        return (fid, *sorted(
            e.id for e in entries.values()
            if e.id != own.id and e.file is not None and e.claims == own.claims
            and e.file.base == own.file.base and e.merged == own.merged
        ))  # fmt: skip

    @property
    def epic_root(self) -> Path:
        return (self.epics_top or self.top) / EPICS

    @property
    def features_dir(self) -> Path:
        return self.top / FEATURES

    @cached_property
    def index(self) -> Index:
        """Every feature below the root, read at the first question that needs them."""
        if self.pushed is not None:
            return read_git(*self.pushed, self.pushed_base)
        return index_of(self.top)

    def _forget(self) -> None:
        """What was read is stale after one of this layout's own writes: read again."""
        for cached in ("index", "_features", "records_alone"):
            self.__dict__.pop(cached, None)
        forget(self.top)

    def _top_of(self, path: Path) -> Path:
        """The directory that *path* is named from: the one of the epics, or the root."""
        epics = self.epics_top
        return epics if epics is not None and path.is_relative_to(epics) else self.top

    def _u(self, path: Path) -> Path:
        return unlinked(self._top_of(path), path)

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
            # one whose name was not its spec's has its old path kept instead
            return self.index.old("spec", n.removesuffix("-design")) or [
                (fid, "") for fid in self.index.apart(kind, n)
            ]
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
        if n in self.index.of_none:
            _refuse(
                f"{feature!r} belongs to no feature: that old directory held only what is in "
                f"{REPO_DIR}/ now"
            )
        _refuse(f"{feature!r} is not a feature id")

    def _owner(self, kind: str, name: str) -> str:
        """The feature that holds the artifact *name* of *kind*: the old ids first, then the
        text of a new id."""
        n = clean_names.normalise_id(name)
        found = self._holders_of(kind, n) if kind not in _SINGLE or kind in _SPECS else []
        if not found and kind in _SINGLE:
            found = self.index.old("features", n)
        if kind in _PER_RUN:
            # the name a feature's run is listed by, as well as an old id: one name that two
            # features answer to, one way or the other, is ambiguous, never guessed (t8-1)
            found = [*found, *((fid, "") for fid in self.index.run_feature(n))]
        holders = sorted({fid for fid, _ in found})
        text = n.partition(RUN_SEPARATOR)[0]
        self._live_clash(n, text.removesuffix("-design" if kind in _SPECS else ""), holders)
        if len(holders) > 1:
            self._ambiguous(n, holders)
        if holders:
            return holders[0]
        if split_id(text) is None:
            if self._own_by_name(kind, n):
                return self._own()
            _refuse(f"no feature holds the {kind} {name!r}")
        bare = text.removesuffix("-design") if kind in _SPECS else text
        return self._new(
            bare if text not in self.index.entries and bare in self.index.entries else text
        )

    def _own_by_name(self, kind: str, name: str) -> bool:
        """Whether *name* is the bare name of one of this checkout's own artifacts: its
        folder's, or the feature's own one for what a feature has one of."""
        if self.own_id is None:
            return False
        if kind in _SINGLE:
            return name.removesuffix("-design") == self.own_id[MONTH_DIGITS + 1 :]
        where = {"journal-debug": f"debug/{name}.md"}.get(
            kind, f"{'plans' if kind in _PER_PLAN else 'runs'}/{name}"
        )
        if not clean_names.is_segment(name):
            return False
        return self._u(self._dir_of(self.own_id) / where).exists()

    def new_name(self, kind: str, name: str, *, begin: bool = True) -> str:
        n = clean_names.normalise_id(name)
        if kind in _SINGLE and n:
            bare = n.removesuffix("-design") if kind in _SPECS else n
            holders = {fid for fid, _ in self._holders_of(kind, n)} if kind in _SPECS else set()
            holders |= {fid for fid, _ in self.index.old("features", n)}
            holders |= {bare} & set(self.index.entries)
            if len(holders) > 1:
                self._ambiguous(name, holders)
            if holders:
                return holders.pop()
        own = self.start() if begin else self._own()
        if kind in _SINGLE or (kind in _PER_RUN and not name):
            return own
        if RUN_SEPARATOR in n or self._holders_of(kind, n):
            return n
        bare = clean_names.undated(n)
        if kind in _PER_PLAN:
            try:
                clean_names.check_plan_name(bare)
            except clean_names.NamingError as e:
                _refuse(str(e))
        return f"{own}{RUN_SEPARATOR}{bare}"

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
            return self._u(self.top / REPO_DIR / LEGACY_FILE)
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
        if name and fid == self.own_id and fid not in self.index.entries:
            fid = self.start()  # a writer's, and the branch has no directory yet
            directory = self._dir_of(fid)
        month = fid[:MONTH_DIGITS]
        if kind in _PER_PLAN and name:
            self._reused(fid, directory, name)
        return self._u(directory / below(kind, name, fid, month, self._formerly(fid)))

    def _reused(self, fid: str, directory: Path, name: str) -> None:
        """Refuse the id of a plan that was renamed, where another plan has its folder now: the
        id says neither which one is meant."""
        was = name.removeprefix(f"{fid}{RUN_SEPARATOR}")
        formerly = self._formerly(fid)
        now = next((f for f, o in (formerly.plans if formerly else {}).items() if o == name), was)
        if was != name and now != was and (directory / "plans" / was).exists():
            raise AmbiguousIdError(
                f"{name!r} names more than one plan of {fid}: plans/{was}, and plans/{now}, which "
                f"had that name before ({FEATURE_FILE})"
            )

    def path_in(self, root: Path, kind: str, name: str = "") -> Path:
        here = f"{Path(root).parent.name}-{Path(root).name}"
        asked = clean_names.normalise_id(name)
        fid = here if split_id(here) is not None else asked.partition(RUN_SEPARATOR)[0]
        month = fid[:MONTH_DIGITS] if split_id(fid) is not None else MONTH_PLACEHOLDER
        made = Path(root) / below(kind, asked, fid, month, self._formerly_at(Path(root)))
        top = self._top_of(Path(root))
        return unlinked(top if Path(root).is_relative_to(top) else Path(root), made)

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
            return self._u((self.epic_root.parent if parts[0] == EPICS else self.top) / text)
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
            here = paths.from_old_root(text) or text  # as `id_of_rel` read it
            inside = here.removeprefix(repo_rel(kind, name)).strip("/")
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
        for there, root in ((path, self._top_of(path)), (path.resolve(), self.top.resolve())):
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
        if rest in ([LEGACY_FILE], [LEGACY_SINCE]):
            return "acceptance-fragment", _LEGACY
        if rest == [_FORMERLY_FILE]:
            return "formerly", ""
        kind = next((k for k, f in _REPO.items() if f == rest[0]), None)
        return (kind, "/".join(rest[1:])) if kind is not None and len(rest) > 1 else None

    def home_of(self, path: Path | str) -> Home | None:
        top, fid, _, rest = self._placed(path)
        if top == REPO_DIR and rest in ([LEGACY_FILE], [LEGACY_SINCE]):
            return Home(REPO_DIR, rest == [LEGACY_SINCE])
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
        the feature's merge, then the one after it (R9). An epic's journal has one; a debug
        journal's later part holds only its run's `op` records."""
        if kind == "journal-epics":
            return [self.path(kind, name)]
        if kind == "journal-debug":
            fid, _ = self._where(kind, clean_names.normalise_id(name), None)
            return [self.path(kind, name, feature=fid), self.after_merge(fid, kind, name)]
        if kind not in _JOURNALS:
            _refuse(f"{kind!r} is no journal")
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

    def links(self, feature: str | None = None) -> list[Path]:
        """Every link below the root's own directories, or in *feature*'s alone, sorted, none
        followed: no artifact is read or written through one, and whoever reports problems
        names them."""
        found: list[Path] = []
        tops = [self.top / FEATURES, self.epic_root, self.top / REPO_DIR]
        for top in tops if feature is None else [self.place(feature)]:
            if top.is_symlink():
                found.append(top)
                continue
            for here, dirs, files in os.walk(top):
                found += [p for n in (*dirs, *files) if (p := Path(here) / n).is_symlink()]
        return sorted(found)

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
            self.refuse_doubtful(branch, fork, unmerged=unmerged)
            pool = [] if unmerged else every
        return max(pool, key=_age) if pool else None

    def refuse_doubtful(self, branch: str, fork: str | None, *, unmerged: bool = False) -> None:
        """Refuse, naming the file, when a feature whose `feature.yaml` is not valid may be
        *branch*'s; of those that have not merged alone, with *unmerged*."""
        doubtful = [
            e for e in self.index.entries.values()
            if not (unmerged and e.merged) and _may_hold(e, branch, fork)
        ]  # fmt: skip
        if doubtful:
            _refuse(
                f"which feature {branch!r} has cannot be told: "
                + "; ".join(p for e in doubtful for p in e.problems)
            )

    def feature_of_branch(self, branch: str, *, fork: str | None = None) -> str | None:
        found = self._lookup(branch, fork, unmerged=False)
        return found.id if found is not None else None

    def feature_for_branch(self, branch: str, *, fork: str | None = None) -> str:
        found = self._lookup(branch, fork, unmerged=True)
        return found.id if found is not None else self.new_feature(branch, fork=fork)

    def new_feature(
        self, branch: str, *, fork: str | None = None, also: Index | None = None
    ) -> str:
        """The id a directory made for *branch* now would have: the first free name, which
        *also* (the pushed branch's index, where it is not what is here) has free too. No
        directory is made."""
        month = self.month()
        there = [f"{month}-{name}" for name in _names_in(self.features_dir / month)]
        there += also.unavailable() if also is not None else ()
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
        if feature == REPO_DIR:
            raise RowUnknownError("the legacy rows belong to no feature, so to no pull request")
        fid = self._resolve(feature)
        entry = self.index.entries.get(fid)
        if entry is None:
            raise RowUnknownError(f"{feature!r} is not a feature")
        if entry.file is None or entry.file.branch is None:
            raise RowUnknownError(
                f"{fid} has no branch, so the pull request that carries its gate cannot be told"
            )
        deliverers = self.deliverers(fid)
        if deliverers:
            raise RowUnknownError(
                f"{', '.join(deliverers)} delivered the spec of {fid}, so the pull request "
                "that carries its gate cannot be told"
            )
        return fid

    @cached_property
    def records_alone(self) -> frozenset[str]:
        """The directories that hold nothing but what was recorded after a merge, and never held
        anything else on the pushed branch: a record filed under no feature (gh#2214). Such a
        one never had a `feature.yaml`, a spec or a run, so it delivered nothing. One that lost
        them is not among them, nor is any while the history cannot be read."""
        from fr.artifacts.view import ViewUnreachable
        from fr.placement import refhistory

        alone = [
            e
            for e in self.index.entries.values()
            if e.file is None and not e.problems and not e.merged
            and all(name.startswith(f"{AFTER}/") for name in self.index.files_of(e))
        ]  # fmt: skip
        if not alone:
            return frozenset()
        try:
            repo, tip, base = self._commit()
            past = refhistory.history(repo, tip)
        except ViewUnreachable:
            return frozenset()
        prefix = f"{base}/" if base else ""
        out = set()
        for e in alone:
            rel = f"{prefix}{e.rel}"
            top, _, entry = rel.rpartition("/")
            if all(name.startswith(f"{rel}/{AFTER}/") for name in past.named(top, entry)):
                out.add(e.id)
        return frozenset(out)

    def deliverers(self, fid: str) -> list[str]:
        """The other features whose `spec` names *fid*. A `feature.yaml` that is not valid may
        be one's: `RowUnknownError` then, never "none". A directory of records alone never had
        one (`records_alone`)."""
        for other in self.index.entries.values():
            if other.id != fid and other.file is None and other.id not in self.records_alone:
                why = "; ".join(other.problems) or f"{other.rel}/{FEATURE_FILE}: there is none"
                raise RowUnknownError(
                    f"{other.id} cannot be read ({why}), so whether it delivered the spec of "
                    f"{fid} is not known"
                )
        return sorted(
            e.id for e in self.index.entries.values()
            if e.id != fid and e.file is not None and e.file.spec == fid
        )  # fmt: skip

    def as_merged(self, view: MergedView) -> AsMerged:
        from fr.placement.as_merged import CleanAsMerged

        return CleanAsMerged(self, view)

    def rows_merged(self, view: MergedView) -> MergedView:
        """The rows of a feature stand at its merge, or at the one `formerly` names for them
        (`fr.placement.rows_stand`): then also when the feature has not merged, since its spec
        had. The legacy rows stand at the one `repo/formerly.yaml` names. Where that cannot be
        told, they are here as `rows_untold`, whether or not a merge is known."""
        from fr.placement.merged import MergedFeature
        from fr.placement.rows_stand import stand

        stood = stand(self, view)
        by_id = {f.feature: f for f in view.features}
        places = {fid: (at, "") for fid, at in stood.merges.items()} | stood.untold
        for fid, (at, why) in places.items():
            if fid == REPO_DIR and not self._had_legacy():
                continue  # the repo never had a legacy row
            found = by_id.get(fid)
            if found is None:
                entry = self.index.entries.get(fid)
                branch = entry.file.branch if entry is not None and entry.file else None
                found = MergedFeature(fid, self.place(fid), branch, at, (), 0, False)
            by_id[fid] = replace(
                found,
                position=view.index.get(at, 0),
                rows_at=at,
                rows_untold=why,
                adoption_commit=stood.adoptions.get(fid),
            )
        return replace(
            view,
            features=tuple(sorted(by_id.values(), key=lambda f: (f.position, f.feature))),
            notices=(*view.notices, *stood.notices),
        )

    def _had_legacy(self) -> bool:
        """Whether the pushed branch holds, or ever held, rows that belong to no feature: a
        file that is gone took no merged row with it."""
        from fr.placement import refhistory

        if (self.place(REPO_DIR) / LEGACY_FILE).is_file():
            return True
        repo, tip, base = self._commit()
        top = f"{base}/{REPO_DIR}".strip("/")
        return bool(refhistory.history(repo, tip).named(top, LEGACY_FILE))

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
        """Each feature's files froze together, at its merge, but its acceptance rows where
        `rows_merged` says they stand. What one call found the next one knows. One read of the
        branch's history for all of them, by `fr.placement.merged` and `RefHistory`, whose
        `features/<month>` and `<name>` are the `top` and `entry` they take from a root (git's
        own `--before` answer). A pinned feature (`pins`) froze at its pin, but for the first
        freeze of an adopted feature's rows."""
        from fr.placement.merged import frozen_commits

        rows = kind == "acceptance-fragment"
        features = list(features)
        pinned = {
            f.feature: self.pins[f.feature]
            for f in features
            if f.feature in self.pins and not (rows and f.adoption_commit)
        }  # fmt: skip
        features = [f for f in features if f.feature not in pinned]
        asked: dict[str, tuple[str, str, bool]] = {}  # id -> (itself, the merge, untold)
        new: dict[tuple[str, str, bool], MergedFeature] = {}
        for f in features:
            at = f.rows_at if rows and f.rows_at is not None else f.sha
            asked[f.feature] = key = f.feature, at, rows and bool(f.rows_untold)
            if key not in self._frozen:
                new[key] = replace(f, sha=at)
        own = [f for (fid, at, _), f in new.items() if at and fid != REPO_DIR]
        found = frozen_commits(own, self.placement_name, self._product()) if own else {}
        for key in new:
            fid, at, untold = key
            answer = found.get(fid) or (
                self._legacy_stood(at)
                if fid == REPO_DIR and at
                else (None, f"{fid}: no merge of it is known, so none of its files count as merged")
            )
            # rows whose merge nobody can tell are shown as they are now, never as none
            self._frozen[key] = (self._commit()[1], None) if untold and not answer[0] else answer
        return {**{fid: self._frozen[key] for fid, key in asked.items()},
                **{fid: (commit, None) for fid, commit in pinned.items()}}  # fmt: skip

    def _legacy_stood(self, merge: str) -> tuple[str | None, str | None]:
        """`frozen_commits` for the legacy rows, whose file is no feature's."""
        from fr.placement import refhistory

        repo, tip, base = self._commit()
        when = refhistory.commit_times(self._product(), [merge]).get(merge)
        top = f"{base}/{REPO_DIR}".strip("/")
        sha = (
            refhistory.history(repo, tip).last(top, LEGACY_FILE, when) if when is not None else None
        )
        why = f"no pushed fr commit of {top}/{LEGACY_FILE} at or before its merge at {merge[:12]}"
        return sha, None if sha else f"{why}; none of the legacy rows count as merged"

    def frozen_commit(self, feature: MergedFeature, kind: str) -> tuple[str | None, str | None]:
        from fr.artifacts.view import ViewUnreachable

        try:
            return self.frozen_commits([feature], kind)[feature.feature]
        except ViewUnreachable as e:
            return None, (
                f"{feature.feature}: cannot read the fr history its merge is frozen at ({e}); "
                "none of its fragments count as merged"
            )

    def _commit(self) -> tuple[Path, str, str]:
        """(the placement's repository, its pushed commit, where the root is in that tree)."""
        from fr.artifacts.clean_index import tip_of
        from fr.artifacts.view import ViewUnreachable
        from fr.placement.merged import _rel, pushed_ref

        found = self.pushed or pushed_ref(self.top, self.placement_name)
        if found is None:
            raise ViewUnreachable(f"git names no pushed ref of the placement branch for {self.top}")
        tip = tip_of(*found)
        base = self.pushed_base if self.pushed is not None else _rel(self.top, found[0])
        return found[0], tip, "" if base == "." else base

    def files(self, wants: Iterable[Want]) -> dict[Want, dict[str, str] | ViewUnreachable]:
        from fr.placement.merged import files_at_each

        at = {w: (self.place(w[0]), w[1], w[2]) for w in wants}
        fids = {self.place(w[0]): self._fid(w[0]) for w in at}
        out: dict[Want, dict[str, str] | ViewUnreachable] = {}
        for kind in dict.fromkeys(w[2] for w in at):
            mine = {w: (a[0], a[1], "") for w, a in at.items() if w[2] == kind}

            def of_kind(want: tuple[Path, str, str], name: str, kind: str = kind) -> bool:
                return self._role(fids[want[0]], name) == kind

            got = files_at_each(mine.values(), self.placement_name, keep=of_kind)
            for want, place in mine.items():
                files, top = got[place], self.name_of(place[0])
                out[want] = (
                    {f"{top}/{rel}": text for rel, text in sorted(files.items())}
                    if isinstance(files, dict)
                    else files
                )
        return out

    def _fid(self, feature: str) -> str:
        return feature if feature == REPO_DIR else self._resolve(feature)

    def place(self, feature: str) -> Path:
        """The directory of *feature*, or of what belongs to none (`REPO_DIR`)."""
        fid = self._fid(feature)
        return self._u(self.top / REPO_DIR) if fid == REPO_DIR else self._dir_of(fid)

    def _role(self, fid: str, name: str) -> str | None:
        """The kind of the file *name* below *fid*'s directory (or `REPO_DIR`), unless it was
        recorded after a merge."""
        parts = name.split("/")
        if fid == REPO_DIR:
            found = self._repo_id(parts)
            return found[0] if found is not None else None
        role = file_role(fid, fid[:MONTH_DIGITS], parts) if parts[0] != AFTER else None
        return role[0] if role is not None else None

    def versions(self, features: Iterable[str], kind: str) -> dict[str, dict[str, list[str]]]:
        from fr.placement.clean_read import versions

        def is_kind(fid: str, name: str) -> bool:
            return self._role(fid, name) == kind

        return versions(self, *self._commit(), [self._fid(f) for f in features], is_kind)

    def recorded(self, features: Iterable[MergedFeature], kind: str) -> dict[str, Recorded]:
        from fr.placement.clean_read import recorded

        return recorded(self, *self._commit(), list(features), kind)

    def holders(self, kind: str) -> list[tuple[str, str]]:
        listed = self._listed_at(*self._commit(), kind)
        return list(dict.fromkeys((found.artifact, found.feature) for found in listed))

    def _listed_at(self, repo: Path, tip: str, base: str, kind: str) -> list[At]:
        """Every file of *kind* at the commit *tip*. One recorded after a merge is among them,
        and last, only where it is a later part of the artifact (`_GOES_ON`)."""
        from fr.artifacts.view import _ls
        from fr.placement.clean_read import At

        out = []
        prefix = f"{base}/" if base else ""
        for name in _ls(repo, tip, f"{prefix}{FEATURES}"):
            _, fid, month, rest = self._placed(name.removeprefix(prefix))
            role = file_role(fid, month, rest) if fid else None
            after = bool(rest) and rest[0] == AFTER
            if role is not None and role[0] == kind and (not after or kind in _GOES_ON):
                out.append(At(fid, role[1], role[2], name, after))
        return sorted(out, key=lambda a: a.after)

    def stray_files(self) -> list[str]:
        """The files of the pushed branch, below its root, that are in a feature's directory and
        are no file of a feature: no reader takes one. What a conversion kept of a late push
        (`after-merge/late/`) is there for people, and is not among them."""
        from fr.artifacts.view import _ls

        repo, tip, base = self._commit()
        prefix = f"{base}/" if base else ""
        out = []
        for name in _ls(repo, tip, f"{prefix}{FEATURES}"):
            rel = name.removeprefix(prefix)
            _, fid, month, rest = self._placed(rel)
            kept = rest[:2] == [AFTER, LATE]
            if fid and rest and not kept and file_role(fid, month, rest) is None:
                out.append(rel)
        return out

    def every(
        self, kind: str, *, problems: list[FileProblem] | None = None
    ) -> dict[str, dict[str, str]]:
        from fr.placement.clean_read import every

        repo, tip, base = self._commit()
        return every(repo, tip, self._listed_at(repo, tip, base, kind), kind, problems)

    def find(self, kind: str, name: str) -> tuple[Path, Path] | None:
        if not self._keeps(kind):
            return None  # nothing is archived: a feature merges where it is
        try:
            path = self.path(kind, name)
        except AmbiguousIdError:
            raise
        except SettingsError:
            return None  # no feature has it, under that name or another
        home = self.home_of(path)
        if home is None or not path.exists():
            return None
        return self.place(home.feature), path

    def renamed_from(self, kind: str, name: str) -> list[Path]:
        """Where the journal *name* of a plan was, its own and what was recorded after the merge,
        while the plan had another folder: what a commit from before the rename holds."""
        if kind not in _PER_PLAN:
            return []
        fid = self._owner(kind, name)
        prefix, month = f"{fid}{RUN_SEPARATOR}", fid[:MONTH_DIGITS]
        now = _folder_in(below(kind, clean_names.normalise_id(name), fid, month,
                               self._formerly(fid)))  # fmt: skip
        olds = [n for n in self.known_as(kind, name) if n.startswith(prefix)]
        return [
            self._u(self._dir_of(fid) / below(kind, old, fid, month, None, after=after))
            for old in sorted(olds)
            if old != f"{prefix}{now}"
            for after in (False, True)
        ]

    def known_as(self, kind: str, name: str) -> frozenset[str]:
        """Every name the artifact *name* of *kind* has or had (R9): what a text written before
        the conversion may call it."""
        fid = self._owner(kind, name)
        formerly = self._formerly(fid)
        there = self.id_of(self.path(kind, name, feature=fid))
        name = there[1] if there is not None else name
        if formerly is None:
            return frozenset({name})
        own = below(kind, clean_names.normalise_id(name), fid, fid[:MONTH_DIGITS], formerly)
        if kind in _SPECS:
            return frozenset({name, fid, *_names_before(kind, formerly)})
        if kind in _SINGLE:
            return frozenset({name, fid, *formerly.features})
        table = formerly.plans if kind in _PER_PLAN else (
            formerly.runs if kind in _PER_RUN else formerly.debug)  # fmt: skip
        return frozenset({name, *([table[f]] if (f := _folder_in(own)) in table else [])})


def _folder_in(below: str) -> str:
    """The folder that names a plan, a run or a debug journal in *below*, its path."""
    return PurePosixPath(below).parts[1].removesuffix(".md")


def is_clean_name(name: str) -> bool:
    """Whether *name*, below the placement's root, is an artifact's name in this layout."""
    return CleanTree(paths.QUIET).artifact_of(name) is not None


@dataclass(frozen=True)
class CleanTree:
    """The clean layout's names in the tree of the placement's ref, relative to
    its top. *base* is the directory the placement's root is at there."""

    placement: str
    base: str = ""

    def _at(self, rel: str) -> str:
        return f"{self.base}/{rel}" if self.base else rel

    @property
    def features(self) -> str:
        return self._at(FEATURES)

    @property
    def epics(self) -> str:
        return self._at(EPICS)

    @property
    def places(self) -> tuple[str, ...]:
        """What to list for every artifact: the features, and what belongs to none."""
        return self.features, self._at(REPO_DIR)

    def feature(self, fid: str) -> str:
        found = split_id(fid)
        if found is None:
            _refuse(f"{fid!r} is not a feature id")
        return f"{self.features}/{found[0]}/{found[1]}"

    def merge_records(self, entry: str) -> str:
        return f"{entry}/{AFTER}/{MERGED_FILE}"

    def _names(self) -> CleanLayout:
        return CleanLayout(Path("/"), self.placement, None, None, month_of_today)

    def _below(self, name: str) -> str:
        return name.removeprefix(f"{self.base}/") if self.base else name

    def artifact_of(self, name: str) -> tuple[str, str] | None:
        """(kind, name) of the artifact the file *name* below one of `places` is or lies in."""
        if not any(name.startswith(f"{place}/") for place in self.places):
            return None
        return self._names().id_of(self._below(name))

    def recorded_after_merge(self, name: str) -> bool:
        home = self._names().home_of(self._below(name))
        return home is not None and home.after_merge

    def holds(self, name: str) -> bool:
        """Whether *name* is inside some feature's own directory."""
        return self._names().home_of(self._below(name)) is not None

    def split(self, name: str) -> tuple[str, str]:
        """(feature id, the rest) of a *name* below `features`."""
        month, _, rest = name.removeprefix(f"{self.features}/").partition("/")
        own, _, inside = rest.partition("/")
        return f"{month}-{own}", inside

    def tops(self, *, epics: bool = False) -> tuple[str, ...]:
        out = (FEATURES, REPO_DIR)
        return (*out, EPICS) if epics else out


def clean_over(
    root: Path,
    placement: str,
    feature: str | None = None,
    *,
    product: Path | None = None,
    month: Callable[[], str] = month_of_today,
    pushed: tuple[Path, str] | None = None,
    pushed_base: str = "",
) -> CleanLayout:
    """The clean layout of the placement root *root* (quiet or stealth), *feature* being the
    one this checkout writes, *month* the month a new feature starts in."""
    if placement not in (paths.QUIET, paths.STEALTH):
        _refuse(f"the clean layout is for quiet or stealth, not {placement!r}")
    return CleanLayout(Path(root), placement, feature, product, month, pushed, pushed_base)


__all__ = [
    "FEATURE_KINDS",
    "RUN_KINDS",
    "AmbiguousIdError",
    "CleanBookkeeping",
    "CleanFeature",
    "CleanLayout",
    "CleanTree",
    "below",
    "feature_at",
    "clean_over",
    "globs_of",
    "is_clean_name",
    "location_problems",
    "file_role",
    "role_of",
    "unlinked",
]

"""Whether a conversion says what the old branch said (spec 2026-12-12-fr-branch-layout R15,
R17, section E): asked before anything is pushed, and answered by other code than made it.

`check` reads two commits: the old tip, through the frozen reader of the old layout
(`fr.placement.old_layout`), and the conversion of it, through the layout every reader asks
(`fr.artifacts.clean_layout`). It takes nothing from the engine but the commit it made and the
names of the specs it found nobody had started, which it judges again for itself. It compares

1. the files: each old one is at the place its old path resolves to, with the same content; a
   journal that grew after its merge is in two parts that hold its entries in order, what was
   recorded after a merge is below `after-merge/`, and nothing is there that nothing explains;
2. what each merged feature froze at its merge;
3. the acceptance rows: what each says, its revision, which are contested, retired, or wait for a
   label, and what they will say then;
4. the debt report, line by line;
5. what holds each post-merge gate of each merged run;
6. what `fr validate artifacts` fails.

Any difference is one line of `Checked.problems`, and one is enough to push nothing. What the
conversion changes on purpose is in `Checked.expected`, with the reason.

No question is asked of the forge, so both sides answer from what the branches say alone: a walk
that waits for a label is compared as one that waits, for the same label of the same branch.

Pure of the CLI: no `typer`, no console, no `fr.commands`.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from fnmatch import fnmatchcase
from functools import cached_property
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final

import yaml

from fr import git_cache
from fr.acceptance.fragment import fragment_slug_for_spec
from fr.artifacts.clean_index import (
    AFTER,
    FORMERLY_FILE,
    LATE,
    LEGACY_FILE,
    MERGED_FILE,
    REPO_DIR,
    one_reading,
)
from fr.artifacts.clean_layout import AmbiguousIdError, CleanLayout, clean_over
from fr.artifacts.layout import FEATURE_FILE, Layout, RowUnknownError, emitted_specs
from fr.artifacts.view import FileProblem, ViewUnreachable, _git
from fr.gates import POST_MERGE_GATES
from fr.placement import unconverted
from fr.placement.forms import plain
from fr.placement.old_layout import (
    EPICS,
    FEATURES,
    LEDGER_DIR,
    MERGE_RECORDS,
    MOVED,
    OldLayout,
    _OldAsMerged,
    old_id_of,
)
from fr.settings import SettingsError
from fr.settings.load import read_once
from fr.yamlio import load_foreign, safe_load

if TYPE_CHECKING:
    from fr.acceptance.fold import Effective
    from fr.closeout import PlanSweep
    from fr.debt.model import DebtReport
    from fr.placement.convert import Built
    from fr.placement.merged import MergedView

_ENTRY: Final = "<!-- fr:journal "
_KEPT: Final = "README.md"


@dataclass(frozen=True)
class Checked:
    problems: tuple[str, ...]
    """What the conversion does not say as the old branch did; empty: it may be pushed."""
    expected: tuple[str, ...]
    """What it says otherwise on purpose, each with the reason."""
    counts: Mapping[str, int]
    """How many of each thing were compared, for the command's report."""
    unread: tuple[str, ...] = ()
    """What neither side can tell, for the same reason: no difference, and not compared."""


@dataclass
class _Side:
    """One of the two commits, as its own layout reads it."""

    layout: Layout
    root: Path
    tree: Mapping[str, tuple[str, str]]
    """Path below the placement's root -> (mode, blob)."""
    product: Path

    @cached_property
    def view(self) -> MergedView:
        from fr.placement.merged import merged_features

        return merged_features(self.layout, self.product)

    @cached_property
    def fold(self) -> Effective:
        from fr.acceptance.fold import effective

        return effective(self.product, layout=self.layout)

    def debt(self, now: datetime) -> DebtReport:
        from fr.debt.engine import DEFAULT_STALE_DAYS, compute

        # the same days on both sides, so the repo's own number changes no comparison
        return compute(
            self.product,
            forge=None,
            now=now,
            stale_days=DEFAULT_STALE_DAYS,
            layout=self.layout,
        )

    @cached_property
    def sweep(self) -> PlanSweep:
        from fr.archive import merge_evidence
        from fr.closeout import plan_sweep

        evidence = merge_evidence(self.product, fetch=False)
        return plan_sweep(self.product, evidence, layout=self.layout)

    def open_branches(self) -> dict[str, str]:
        """The run branch of each open plan, as the debt report dates its activity."""
        from fr.debt.engine import open_plan_branches

        return open_plan_branches(self.product, self.sweep, layout=self.layout)[0]

    def text(self, path: str) -> str:
        return (self.root / path).read_bytes().decode("utf-8", "surrogateescape")


def _tree(repo: Path, commit: str, base: str) -> dict[str, tuple[str, str]]:
    prefix = f"{base}/" if base else ""
    where = [prefix] if base else []
    out: dict[str, tuple[str, str]] = {}
    for raw in _git(repo, ["ls-tree", "-r", "-z", commit, "--", *where]).split(b"\0"):
        if raw:
            meta, _, name = raw.partition(b"\t")
            mode, _, blob = meta.decode().split()
            out[name.decode("utf-8", "surrogateescape").removeprefix(prefix)] = mode, blob
    return out


class _CarriedWorkflows(_OldAsMerged):
    """Keep the original cursor's version at the comparison boundary.

    The frozen reader returns names for carried runs. A name alone would now
    select today's verification strategy rather than the one the move carried.
    """

    def shapes_elsewhere(self, feature: str) -> list[str | None]:
        if self.layout._moved(feature) is None:
            return []
        names = {
            name.removesuffix("-design")
            for kind in ("spec", "spec-archived")
            for name in self.layout.held(kind, feature=feature)
        }
        runs = (emitted_specs(text) for group in self.layout._carried().values() for text in group)
        return [shape for shape, specs in runs if names & specs]


class _ComparisonLayout(OldLayout):
    def as_merged(self, view: MergedView) -> _CarriedWorkflows:
        return _CarriedWorkflows(self)


def check(
    repo: Path,
    tip: str,
    made: Built,
    *,
    base: str = "",
    product: Path,
    placement: str,
    now: datetime,
) -> Checked:
    """The conversion *made* of the commit *tip* of *repo*, whose placement root is *base*,
    against that commit. *product* is the checkout whose default branch says what merged."""
    was = unconverted._copy(repo, tip, base, tip)
    top = unconverted._copy(repo, made.sha, base, made.sha)
    old = _ComparisonLayout(was, None, product, placement)
    work = _Check(
        repo,
        tip,
        made.sha,
        base,
        _Side(old, was, _tree(repo, tip, base), product),
        _Side(
            clean_over(top, placement, product=product), top, _tree(repo, made.sha, base), product
        ),
        tuple(made.joined.never_started),
        now,
    )
    # thousands of questions, of what nothing changes: the settings included
    with git_cache.scope(), one_reading(), read_once():
        return work.run()


@dataclass
class _Check:
    repo: Path
    tip: str
    made: str
    """The commit of the conversion."""
    base: str
    old: _Side
    new: _Side
    never: tuple[str, ...]
    """The features the engine says nobody started."""
    now: datetime
    problems: list[str] = field(default_factory=list)
    expected: list[str] = field(default_factory=list)
    counts: dict[str, int] = field(default_factory=dict)
    home: dict[str, str] = field(default_factory=dict)
    """Old path -> the new path that has its place."""
    by: dict[str, str] = field(default_factory=dict)
    """New path -> the old one it is explained by."""
    parts: dict[str, list[tuple[str, list[str]]]] = field(default_factory=dict)
    """New path of what was recorded after a merge -> (old path, the entries it added)."""
    went: list[tuple[str, str]] = field(default_factory=list)
    """(an old path, a place that has what it held): of one old path there may be several."""
    unread: list[str] = field(default_factory=list)
    _unnamed: dict[str, str] = field(default_factory=dict)
    """The text of a cursor nobody can read -> what it is called."""
    _not_read: dict[bool, list[tuple[str, FileProblem]]] = field(default_factory=dict)
    """Is it the old side -> the cursors (kind, problem) its reader could not read."""
    _gone: dict[str, set[str]] | None = None

    @property
    def was(self) -> OldLayout:
        assert isinstance(self.old.layout, OldLayout)  # noqa: S101
        return self.old.layout

    @property
    def clean(self) -> CleanLayout:
        assert isinstance(self.new.layout, CleanLayout)  # noqa: S101
        return self.new.layout

    def run(self) -> Checked:
        self.problems += [str(p) for each in self.clean.problems().values() for p in each]
        for what, asked in (
            ("the files", self._files),
            ("the old names", self._claims),
            ("what merged", self._merged),
            ("what froze", self._frozen),
            ("the acceptance rows", self._rows),
            ("the debt", self._debts),
            ("the gates", self._gates),
            ("what is valid", self._valid),
        ):
            try:
                asked()
            except Exception as e:  # what cannot be compared is never the same
                self.wrong(f"{what} cannot be compared: {type(e).__name__}: {str(e)[:400]}")
        # what is told may quote a file of the branch: each is one line, which does nothing
        problems, expected, unread = (
            tuple(plain(line) for line in each)
            for each in (self.problems, self.expected, self.unread)
        )
        return Checked(problems, expected, self.counts, unread)

    def wrong(self, what: str) -> None:
        self.problems.append(what)

    def count(self, what: str, n: int) -> None:
        self.counts[what] = self.counts.get(what, 0) + n

    # --- 1. the files ---------------------------------------------------------------------------

    def _files(self) -> None:
        """Every old file at its place. What differs there from the tip is settled after, all
        together, for its versions are read from the history once."""
        moved: list[tuple[str, str]] = []
        added: dict[str, list[str]] = {}
        for path in sorted(self.old.tree):
            head, _, rest = path.partition("/")
            fid, _, rel = rest.partition("/")
            if path.rpartition("/")[2] == ".gitkeep" or (head == FEATURES and _kept_by_fr(rel)):
                continue
            if head == LEDGER_DIR:
                where = self._recorded_place(path, fid, rel)
                for one in where:
                    added.setdefault(one, []).append(path)
                    self.went.append((path, one))
                continue
            if path == f"{EPICS}/closed.yaml":
                self._closed(path)
                continue
            place = self._place(path, head, fid, rel)
            if place is None:
                continue
            self.home[path] = place
            self.went.append((path, place))
            if place == f"{REPO_DIR}/{LEGACY_FILE}":  # what was recorded later is added to it
                added.setdefault(place, []).insert(0, path)
                continue
            if self.old.tree[path][1] != self.new.tree[place][1]:
                moved.append((path, place))
            elif self.old.tree[path] != self.new.tree[place]:
                self.wrong(f"{path}: its mode is another at {place}")
            self.by.setdefault(place, path)
        self.count("files", len(self.home))
        self._changed_since(moved)
        self._added(added)
        self._bookkeeping()
        self._unexplained()

    def _place(self, path: str, head: str, fid: str, rel: str) -> str | None:
        """Where the old path resolves to, as a command or a text that names it finds it."""
        if path == _KEPT:
            return self._there(path, path)
        if head == EPICS:
            found = old_id_of(f"{fid}/{rel}")
            asked = (found[0].replace("-archived", ""), found[1]) if found else ("", "")
            return self._resolved(path, lambda _: self.clean.path(*asked))
        if head != FEATURES:
            return self._resolved(path, lambda _: self.clean.top / REPO_DIR / path)
        return self._resolved(path, lambda feature: self.clean.emitted(rel, feature=feature), fid)

    def _resolved(self, path: str, ask: Any, fid: str | None = None) -> str | None:
        """The file *ask* finds, asked with the old path alone, and, when that is of several
        features, with the old feature beside it."""
        said = ""
        for feature in dict.fromkeys((None, fid)):
            try:
                found = self.clean.name_of(ask(feature))
            except AmbiguousIdError as e:
                if not said:
                    self._of_several_directories(path)
                said = said or str(e)
                continue
            except SettingsError as e:
                self.wrong(f"{path}: its old path finds nothing: {e}")
                return None
            return self._there(path, found)
        held = self._of_several(path, fid or "")
        if held is None:
            self.wrong(f"{path}: its old path finds nothing: {said}")
        return held

    def _of_several_directories(self, path: str) -> None:
        """An old name may stand for several features only where several old directories had it.
        (That each of those features may have it is judged in `_claims`.)"""
        self.count("old names that several features had", 1)
        had = self._had[_old_name(path)]
        if len(had) < 2:  # noqa: PLR2004
            self.wrong(f"{path}: its old name names several features now, and only "
                       f"{', '.join(sorted(had))} ever had it")  # fmt: skip

    @cached_property
    def _had(self) -> dict[tuple[str, str], set[str]]:
        """What an old path names -> the old directories that had it, at the tip or before."""
        out: dict[tuple[str, str], set[str]] = {}
        for path in (*self.old.tree, *(p for ps in self._taken_away().values() for p in ps)):
            if path.startswith((f"{FEATURES}/", f"{LEDGER_DIR}/")):
                out.setdefault(_old_name(path), set()).add(path.split("/")[1])
        return out

    def _claims(self) -> None:
        """Each old name a feature is found by was one of it: an old directory it names gave it
        something, and the spec, the plan, the run, the debug journal or the file that had an
        old id or an old path is the one that has its place. A false one would send a reader to
        another feature, or make a name that was plain ambiguous."""
        gave: dict[str, set[str]] = {}  # an old directory -> the features that got something
        at: dict[tuple[str, str], list[str]] = {}  # what an old path names -> its places
        rels: set[tuple[str, str]] = set()  # (an old path below its directory, its place)
        back = [(old, place) for place, (_, blob) in self.new.tree.items() if place not in self.by
                for old in self._taken_away().get(blob, ())]  # fmt: skip
        for old, place in [*self.went, *((o, p) for p, o in self.by.items()), *back]:
            head, _, rest = old.partition("/")
            rels.add((old, place))
            if head not in (FEATURES, LEDGER_DIR):
                continue
            home = self.clean.home_of(place)
            fid, _, rel = rest.partition("/")
            gave.setdefault(fid, set()).add(home.feature if home is not None else REPO_DIR)
            at.setdefault(_old_name(old), []).append(place)
            rels.add((rel, place))
        there = {f.id for f in self.was.features()} | {
            p.split("/")[1] for p in self.old.tree if p.startswith(f"{LEDGER_DIR}/")
        }
        files = [(e, e.file.formerly) for e in self.clean.index.entries.values()
                 if e.file is not None and e.file.formerly is not None]  # fmt: skip
        claimed = Counter(old for _, f in files for old in f.features)
        n = 0
        for e, kept in files:
            for old in kept.features:
                n += 1
                if old not in there:
                    self.wrong(f"{e.id}: it was never made of {FEATURES}/{old}: there is none")
                elif e.id not in gave.get(old, ()) and (gave.get(old) or claimed[old] > 1):
                    # (one that held nothing but what fr kept of it went to one feature)
                    self.wrong(f"{e.id}: it was never made of {FEATURES}/{old}, which gave it "
                               "nothing")  # fmt: skip
            names = [("spec", "", kept.spec)] if kept.spec is not None else []
            names += [(group, folder, old) for group in ("plans", "runs", "debug")
                      for folder, old in getattr(kept, group).items()]  # fmt: skip
            for group, folder, old in names:
                n += 1
                places = [p.removeprefix(f"{e.rel}/").split("/") for p in at.get((group, old), ())
                          if p.startswith(f"{e.rel}/")]  # fmt: skip
                if not any(not folder or any(_is_of(part, folder) for part in p) for p in places):
                    what = f"{group}/{folder}" if folder else group
                    self.wrong(f"{e.id}: its {what} never had the old id {old!r}")
            for old, new in kept.paths.items():
                n += 1
                if (old, f"{e.rel}/{new}") not in rels:
                    self.wrong(f"{e.id}: {new} never had the old path {old!r}")
        repo = self.clean.index.repo_formerly
        for old in repo.features if repo is not None else ():
            n += 1
            if old not in there or gave.get(old, {REPO_DIR}) != {REPO_DIR} or claimed[old]:
                self.wrong(f"{REPO_DIR}: {FEATURES}/{old} never was a directory of no feature's")
        for old, new in repo.paths.items() if repo is not None else ():
            n += 1
            if (old, f"{REPO_DIR}/{new}") not in rels:
                self.wrong(f"{REPO_DIR}: {new} never had the old path {old!r}")
        self.count("old names", n)

    def _of_several(self, path: str, fid: str) -> str | None:
        """The place of a file of an old directory that came apart, where the directory's name
        and the file's own both stand for more than one feature: the one that holds it."""
        blob = self.old.tree[path][1]
        kind = old_id_of(path.split("/", 2)[2])
        for entry in self.clean.index.entries.values():
            kept = entry.file.formerly if entry.file is not None else None
            if kept is None or fid not in kept.features or kind is None:
                continue
            for name, (_, held) in self.new.tree.items():
                if held == blob and name.startswith(f"{entry.rel}/") and name not in self.by:
                    ident = self.clean.id_of(name)
                    if ident is not None and ident[0] == kind[0].replace("-archived", ""):
                        return name
        return None

    def _there(self, path: str, place: str) -> str | None:
        if place in self.new.tree:
            return place
        self.wrong(f"{path}: the conversion lost it: there is no {place}")
        return None

    def _recorded_place(self, path: str, fid: str, rel: str) -> list[str]:
        """Where what was recorded after a merge goes: below `after-merge/` of each feature
        that has what it names."""
        kind, name = old_id_of(rel) or (rel.removesuffix(".yaml"), "")
        if (kind, name) == ("acceptance-fragment", "legacy"):
            return [f"{REPO_DIR}/{LEGACY_FILE}"]
        homes: list[str] = []
        why: list[str] = []
        if name:
            try:
                homes = [self.clean._owner(kind, name)]
            except SettingsError as e:
                why.append(str(e))
        if not homes:
            homes = [e.id for e in self.clean.index.entries.values()
                     if e.file is not None and e.file.formerly is not None
                     and fid in e.file.formerly.features]  # fmt: skip
            if name:
                homes = homes[:1] if len(homes) == 1 else []
        out = []
        for home in homes:
            try:
                at = self.clean.name_of(self.clean.after_merge(home, kind, name))
            except SettingsError as e:
                why.append(str(e))
                continue
            if at in self.new.tree:
                out.append(at)
        if not out:
            self.wrong(f"{path}: the conversion lost it: no feature has it below {AFTER}/"
                       + "".join(f" ({w})" for w in why))  # fmt: skip
        return out

    def _changed_since(self, moved: Sequence[tuple[str, str]]) -> None:
        """The files whose place holds another version than the tip: it must be one the branch
        had, and what came later must be below `after-merge/` of the same feature."""
        had = self._versions([path for path, _ in moved])
        for path, place in moved:
            kind = (old_id_of(path.split("/", 2)[2]) or ("", ""))[0].replace("-archived", "")
            rel = path.split("/", 2)[2]
            if self.new.tree[place][1] not in had.get(rel, set()):
                self.wrong(f"{path}: {place} holds what the old branch never did")
                continue
            entry = next(e for e in self.clean.index.entries.values()
                         if place.startswith(f"{e.rel}/"))  # fmt: skip
            tip = self.old.tree[path][1]
            inside = place.removeprefix(f"{entry.rel}/")
            late = [f"{entry.rel}/{AFTER}/{LATE}/{inside}"]
            if kind == "usage":
                late.append(f"{entry.rel}/{AFTER}/{inside.replace('runs/', 'usage/', 1)}")
            late += [n for n in self.new.tree if n.startswith(f"{entry.rel}/{AFTER}/usage/")]
            at = next((p for p in late if self.new.tree.get(p, ("", ""))[1] == tip), None)
            if at is not None:
                self.by.setdefault(at, path)
                continue
            if kind.startswith("journal-"):
                then, now = _entries(self.new.text(place)), _entries(self.old.text(path))
                if now[: len(then)] == then:
                    name = (old_id_of(rel) or ("", ""))[1]
                    after = self.clean.name_of(self.clean.after_merge(entry.id, kind, name))
                    self.parts.setdefault(after, []).append((path, now[len(then) :]))
                    self.by.setdefault(after, path)
                    continue
            self.wrong(f"{path}: {place} holds an earlier version, and the later one is nowhere")

    def _versions(self, asked: Sequence[str]) -> dict[str, set[str]]:
        """For each of *asked*, every blob that the files of its name, in whatever old
        directory, ever were."""
        if not asked:
            return {}
        rels = sorted({path.split("/", 2)[2] for path in asked})
        prefix = f"{self.base}/" if self.base else ""
        said = _git(
            self.repo,
            [
                "-c",
                "core.quotePath=false",
                "log",
                "-m",
                "--raw",
                "--no-abbrev",
                "--no-renames",
                "-z",
                "--format=",
                self.tip,
                "--",
                *(f":(glob){prefix}{FEATURES}/*/{_literal(rel)}" for rel in rels),
            ],
        )
        out: dict[str, set[str]] = {}
        words = said.decode("utf-8", "surrogateescape").replace("\n", "").split("\0")
        for meta, name in zip(words[::2], words[1::2]):
            out.setdefault(name.removeprefix(prefix).split("/", 2)[2], set()).add(meta.split()[3])
        return out

    def _added(self, added: Mapping[str, Sequence[str]]) -> None:
        """What was recorded after a merge: each old file's entries, in their order, are in the
        one file that holds them all, and nothing else is."""
        for place, sources in sorted(added.items()):
            self.by.setdefault(place, sources[0])
            if all(self.old.tree[s][1] == self.new.tree[place][1] for s in sources):
                if not self.parts.get(place):
                    continue
            elif not (place.endswith(".md") or place.rpartition("/")[2] in _ROWS):
                self.wrong(f"{sources[0]}: {place} holds something else")
                continue
            rows = place.rpartition("/")[2] in _ROWS
            for source in sources:
                text = self.old.text(source)
                held = _amendments(text) if rows else _entries(text)
                self.parts.setdefault(place, []).append((source, held))
            held = [repr(r) for s in sources if rows for r in _rows(self.old.text(s))]
            if rows and held != [repr(r) for r in _rows(self.new.text(place))]:
                self.wrong(f"{sources[0]}: the rows at {place} are others")
        for place, parts in sorted(self.parts.items()):
            if place not in self.new.tree:
                self.wrong(
                    f"{parts[0][0]}: the conversion lost what was added: there is no {place}"
                )
                continue
            text = self.new.text(place)
            found = _amendments(text) if place.rpartition("/")[2] in _ROWS else _entries(text)
            for source, held in parts:
                if not _in_order(held, found):
                    self.wrong(f"{source}: {place} does not hold its entries in their order")
            if len(found) != sum(len(held) for _, held in parts):
                self.wrong(
                    f"{place} holds {len(found)} entries, and {', '.join(s for s, _ in parts)} "
                    f"held {sum(len(held) for _, held in parts)}"
                )
        self.count("added", sum(len(held) for parts in self.parts.values() for _, held in parts))

    def _closed(self, path: str) -> None:
        """The one list of the closed epics is a file beside each."""
        from fr.epic.root import parse_closed

        for slug, when in parse_closed(self.old.text(path), path).items():
            at = f"{EPICS}/{slug}/closed.yaml"
            self.by[at] = path
            if at not in self.new.tree:
                self.wrong(f"{path}: the conversion lost when {slug!r} closed: there is no {at}")
            elif parse_closed(self.new.text(at), at) != {slug: when}:
                self.wrong(f"{path}: {at} does not say that {slug!r} closed at {when}")

    def _bookkeeping(self) -> None:
        """What each old directory said of its branch is in the `feature.yaml` of the feature it
        went to: as its own, or kept apart; and its merge records are in that feature's list."""
        kept: dict[str, list[tuple[Any, Any, str | None]]] = {}
        repo = self.clean.index.repo_formerly
        for old in repo.features if repo is not None else ():
            kept.setdefault(old, []).append((None, repo, None))
        for e in self.clean.index.entries.values():
            formerly = e.file.formerly if e.file is not None else None
            for old in formerly.features if formerly is not None else ():
                kept.setdefault(old, []).append((e.file, formerly, e.records))
        for feature in self.was.features():
            at = f"{FEATURES}/{feature.id}"
            if feature.id not in kept:
                self.wrong(f"{at}: nothing says what became of it")
                continue
            said = [
                p
                for file, formerly, _ in kept[feature.id]
                for p in (*([file] if file is not None else []), *formerly.merge_records)
            ]
            if any(self._is_never(e) for e, _, _ in kept[feature.id]):
                continue  # judged in `_merged`
            branch = feature.branch
            fake = branch is None or branch.startswith(f"{MOVED}/")
            if not any(p.base == feature.base and [*p.heads] == [*feature.heads] for p in said):
                self.wrong(f"{at}: its base and heads are in no `{FEATURE_FILE}`")
            if not fake and not any(branch == p.branch for p in said):
                self.expected.append(f"{at}: its branch {branch!r} is the product's default one or "
                                     "fr's own, which no feature has")  # fmt: skip
            for row in _listed(feature.records):
                held = [r for _, _, text in kept[feature.id] for r in _listed(text)]
                if row not in held and not any(p.merged == row.get("merged") for p in said
                                               if hasattr(p, "merged")):  # fmt: skip
                    self.wrong(f"{at}/{MERGE_RECORDS}: its record of {row} is nowhere")

    def _is_never(self, file: Any) -> bool:
        return any(e.file is file and e.id in self.never for e in self.clean.index.entries.values())

    def _unexplained(self) -> None:
        """Every file of the conversion comes from one of the old branch."""
        back = [p for p in self.new.tree if p not in self.by and not _made(p)]
        for place in back:
            blob = self.new.tree[place][1]
            ident = self.clean.id_of(place)
            if ident is not None and blob in self._taken_away():
                self.expected.append(
                    f"{place}: a merged feature held it, and it was taken away since: the "
                    "version that merged is there again"
                )
            else:
                self.wrong(f"{place}: no file of the old branch explains it")

    def _taken_away(self) -> dict[str, set[str]]:
        """Every blob of a file that was there and was taken away -> the paths it had."""
        if self._gone is None:
            prefix = f"{self.base}/" if self.base else ""
            said = _git(self.repo, ["log", "-m", "--raw", "--no-abbrev", "--no-renames", "-z",
                                    "--diff-filter=D", "--format=", self.tip, "--",
                                    f"{prefix}{FEATURES}"])  # fmt: skip
            words = said.decode("utf-8", "surrogateescape").replace("\n", "").split("\0")
            self._gone = {}
            for meta, name in zip(words[::2], words[1::2]):
                self._gone.setdefault(meta.split()[2], set()).add(name.removeprefix(prefix))
        return self._gone

    # --- 2. what merged, and what it froze ------------------------------------------------------

    def _homes(self) -> dict[str, list[str]]:
        """Old feature id -> the features made of it; first those it gave their branch, their
        base and their place in the merge order."""
        out: dict[str, list[str]] = {}
        entries = self.clean.index.entries.values()
        for lead in (True, False):
            for e in entries:
                kept = e.file.formerly if e.file is not None else None
                for n, old in enumerate(kept.features if kept is not None else ()):
                    if (n == 0) is lead:
                        out.setdefault(old, []).append(e.id)
        return out

    def _merged(self) -> None:
        was = {f.feature: f.sha for f in self.old.view.features}
        now = {f.feature: f.sha for f in self.new.view.features}
        for e in self.clean.index.entries.values():
            kept = e.file.formerly if e.file is not None else None
            if kept is None or not kept.features:
                self.wrong(f"{e.rel}/{FEATURE_FILE}: it names no old directory it was made of")
                continue
            first = kept.features[0]
            if was.get(first) == now.get(e.id):
                continue
            if e.id in self.never and e.id not in now and self._nobody_started(first, e.id):
                self.expected.append(
                    f"{e.id}: nobody ever worked on it, so it has merged no more and the first "
                    "branch that takes it starts it; its acceptance rows stay merged"
                )
                continue
            self.wrong(f"{e.id}: it merged at {_short(now.get(e.id))}, and {FEATURES}/{first} at "
                       f"{_short(was.get(first))}")  # fmt: skip
        self.count("features", len(self.clean.index.entries))
        self.count("merged", len(now))

    def _nobody_started(self, old: str, new: str) -> bool:
        """The engine's claim, judged by the old branch alone: the move's record is the only
        thing that says it merged, no run names its spec or its plan, no step of a plan was
        done, and none of its rows, as the old branch folds them, is past `not-implemented`."""
        from fr.placement.merged import parse_cache

        there = [f for f in self.was.features() if new in self._homes().get(f.id, ())]
        records = [r for f in there for r in parse_cache(f.records or "")[0]]
        if not records or any(not r.moved or r.closeout or r.archived for r in records):
            return False
        names = {n for f in there for kind in ("spec", "plan")
                 for n in self.was.held(kind, feature=f.id)}  # fmt: skip
        slugs = {n.removesuffix("-design") for n in names}
        for kind in ("run", "run-archived"):
            problems: list[FileProblem] = []
            texts = [t for files in self.was.every(kind, problems=problems).values()
                     for t in files.values()]  # fmt: skip
            for p in problems:  # one this fr cannot read (a newer fr's) is searched as it is
                raw = self._raw(kind, p)
                if raw is None:
                    return False  # cannot tell
                texts.append(raw)
            if any(f"/{n}" in text for text in texts for n in names):
                return False
        steps = [s for f in there for p in self.was.held("plan", feature=f.id).values()
                 for phase in p.glob("[0-9]*.yaml")
                 for s in (_mapping(phase.read_text()).get("state") or {})
                 .get("steps", {}).values()]  # fmt: skip
        if not steps or any(s.get("state") != " " for s in steps):
            return False
        fold = self.old.fold
        rows = [r for r in (*fold.matrix.rows, *fold.retired) if fold.owners.get(r.id) in slugs]
        return all(r.status == "not-implemented" for r in rows)

    def _raw(self, kind: str, p: FileProblem) -> str | None:
        """The bytes of the old branch's file *p* of *kind*, as text; None when it is not one
        file there."""
        found = self._old_path(kind, p)
        if found is None:
            return None
        try:
            return (self.old.root / found).read_text(encoding="utf-8", errors="replace")
        except OSError:
            return None

    def _old_path(self, kind: str, p: FileProblem) -> str | None:
        """The path of the old branch's file *p* of *kind*, as its reader reads it (the folder
        of today first), or None when no file is there."""
        from fr.placement.old_layout import _folders

        for folder in _folders(kind):
            path = f"{FEATURES}/{p.feature}/{folder}/{p.key}"
            if path in self.old.tree:
                return path
        return None

    def _frozen(self) -> None:
        """A file that froze with its old directory froze with the same content in the feature
        it is in now."""
        merged = {f.feature for f in self.new.view.features}
        before = self._as_frozen(self.old, self.old.view)
        after = self._as_frozen(self.new, self.clean.rows_merged(self.new.view))
        n = 0
        for path, text in sorted(before.items()):
            place = self.home.get(path)
            home = self.clean.home_of(place) if place is not None else None
            if place is None or home is None:
                continue  # it was taken away since, or is no feature's: `_files` looked at it
            rows = place.endswith("/acceptance.yaml")
            if home.feature not in merged and not (rows and place in after):
                continue
            n += 1
            if place not in after:
                self.wrong(f"{path}: it was part of what merged, and {place} is not")
            elif after[place] != text:
                self.wrong(f"{path}: {place} is frozen at another version")
        self.count("frozen files", n)

    def _as_frozen(self, side: _Side, view: MergedView) -> dict[str, str]:
        """Name -> text of every file that froze, each at the commit of its own kind."""
        wants: list[tuple[str, str, str]] = []
        features = [f for f in view.features if f.feature != REPO_DIR]
        named = {i[0] for path in side.tree if (i := side.layout.id_of(path)) is not None}
        for kind in sorted(named - _NEVER_FROZEN):
            at = side.layout.frozen_commits(features, kind)
            wants += [(fid, commit, kind) for fid, (commit, _) in at.items() if commit is not None]
        out: dict[str, str] = {}
        for (fid, _, kind), found in side.layout.files(wants).items():
            if isinstance(found, ViewUnreachable):
                self.wrong(f"{fid}: what it froze of {kind} cannot be read: {found}")
                continue
            out |= found
        return out

    # --- 3. the rows ----------------------------------------------------------------------------

    def _rows(self) -> None:
        old, new = self.old.fold, self.new.fold
        was, now = ({r.id: r for r in f.matrix.rows} for f in (old, new))
        self.count("rows", len(was))
        self._same("row", was, now, _row_says)
        self._same("retired row", {r.id: r for r in old.retired}, {r.id: r for r in new.retired},
                   _row_says)  # fmt: skip
        self._same("revision of row", old.revisions, new.revisions)
        self._same("owner of row", old.owners, new.owners)
        for rid in sorted(old.contested ^ new.contested):
            self.wrong(f"row {rid}: it {'is' if rid in new.contested else 'is no more'} contested")
        waits = [{rid: sorted((a.needs, _row_says(a.row)) for a in each)
                  for rid, each in f.awaiting.items()} for f in (old, new)]  # fmt: skip
        self.count("rows that wait for a label", len(waits[0]))
        self._same("what would change row", *waits)

    def _same(self, what: str, old: Mapping[str, Any], new: Mapping[str, Any],
              says: Any = lambda v: v) -> None:  # fmt: skip
        for key in sorted(old.keys() | new.keys()):
            if key not in new:
                self.wrong(f"{what} {key}: the conversion lost it")
            elif key not in old:
                self.wrong(f"{what} {key}: the old branch has none")
            elif old[key] != new[key]:
                self.wrong(f"{what} {key}: {_difference(says(old[key]), says(new[key]))}")

    # --- 4. the debt ----------------------------------------------------------------------------

    def _debts(self) -> None:
        old, new = self.old.debt(self.now), self.new.debt(self.now)
        self.count("debt lines", len(old.owed) + len(old.plans.archivable) + len(old.plans.stale))
        never = self._old_plans_of(self.never)
        if old.acceptance != new.acceptance:
            self.wrong("debt: the acceptance part is not what it was")
        if old.sources != new.sources:
            self.wrong(f"debt: what could be read: {_difference(old.sources, new.sources)}")
        self._same(
            "debt", *({o.key: (o.source, o.title, o.ref) for o in d.owed} for d in (old, new))
        )
        for part in ("archivable", "manual_open", "stale"):
            was, now = ({p.name: p for p in getattr(d.plans, part)} for d in (old, new))
            for name in sorted(was.keys() ^ now.keys()):
                if name in never and part == "archivable" and name in was:
                    self.expected.append(f"debt: the plan {name} is no longer one to archive, "
                                         "for nobody started it")  # fmt: skip
                else:
                    self.wrong(f"debt: the plan {name} {'is' if name in now else 'is no more'} "
                               f"under {part}")  # fmt: skip
        branch_was, branch_now = self.old.open_branches(), self.new.open_branches()
        for name in sorted(n for n in branch_was.keys() | branch_now.keys()
                           if branch_was.get(n) != branch_now.get(n)):  # fmt: skip
            before, after = branch_was.get(name), branch_now.get(name)
            if before is not None and before.startswith(f"{MOVED}/"):
                # the move's name for what no run named: no branch, which the conversion
                # replaces by the branch of the feature whose run names the plan's spec
                if after is None:
                    continue
                said = (f"debt: the plan {name} is of the branch {after} after the conversion: "
                        f"{before}, its branch before it, never existed")  # fmt: skip
                built = self._built_on(name, after)
                if built is True:
                    self.expected.append(f"{said}, and a run on {after} names the plan's spec")
                    continue
                if built:
                    self.unread.append(f"{said}, and whether a run on {after} names the plan's "
                                       f"spec cannot be told: {built}")  # fmt: skip
                    continue
            self.wrong(f"debt: the plan {name} is of the branch {after or '(none)'} after the "
                       f"conversion, and was of {before or '(none)'} before it")  # fmt: skip
        was, now = ({p.name: p.last_activity for p in d.plans.stale} for d in (old, new))
        for name in sorted(n for n in was.keys() & now.keys() if was[n] != now[n]):
            before, after = was[name], now[name]
            if before is None or after is None:
                said = (
                    "has no activity git can date after the conversion, and had before it"
                    if after is None
                    else "has activity git can date after the conversion, and had none before it"
                )
                self.wrong(f"debt: the plan {name} {said}")
                continue
            line = (f"debt: the plan {name} was last active at {after} after the conversion, "
                    f"and at {before} before it")  # fmt: skip
            same = branch_was.get(name) == branch_now.get(name)
            newest = self._files_last_changed(name)
            if same and newest is not None and newest == self._directory_last_changed(name):
                why = "the conversion dates each file the plan still has by its own last commit"
                self.expected.append(f"{line}: {why}, the newest at {newest.isoformat()}")
            else:
                self.wrong(line)

    def _built_on(self, name: str, branch: str) -> bool | str:
        """Whether a run of the old side on *branch* names the spec of plan *name*, or why that
        cannot be told: the plan's `_meta.yaml` cannot be read, or only a cursor nobody can
        read could be that run's, for it holds the branch's name."""
        plan_dir = self.old.sweep.plan_dirs.get(name)
        if plan_dir is None:
            return False
        try:
            meta = load_foreign((plan_dir / "_meta.yaml").read_text(encoding="utf-8"))
        except (yaml.YAMLError, OSError, UnicodeDecodeError) as e:
            return f"its _meta.yaml cannot be read: {' '.join(str(e).split())[:200]}"
        if not isinstance(meta, dict):
            return "its _meta.yaml is no mapping"
        spec = meta.get("spec")
        if not isinstance(spec, str):
            return False
        slug = fragment_slug_for_spec(spec)
        problems: list[tuple[str, FileProblem]] = []
        unread: list[str | None] = []
        for _, text in _cursors(self.old, problems):
            try:
                if slug in emitted_specs(text)[1] and _mapping(text).get("branch") == branch:
                    return True
            except RowUnknownError:
                unread.append(text)
        unread += [self._raw(kind, p) for kind, p in problems]
        # The whole name: `feat/oth` is not in `feat/other`. Every character but a blank, a quote
        # and what closes a YAML value may be part of a branch's name.
        held = re.compile(rf"(?<![^\s\"'\[{{,]){re.escape(branch)}(?!,?[^\s\"',\]}}])")
        if any(text is None or held.search(text) for text in unread):
            return "a cursor cannot be read"
        return False

    def _directory_last_changed(self, name: str) -> datetime | None:
        """The date of the converted directory of plan *name* alone: its last activity also
        counts the commits of the product's branch, which are the same on both sides."""
        from fr.debt.engine import _fr_plan_times

        plan_dir = self.new.sweep.plan_dirs.get(name)
        if plan_dir is None:
            return None
        dates = _fr_plan_times(self.new.layout.placement, plan_dir)
        return max((d for d in dates if d is not None), default=None)

    def _files_last_changed(self, name: str) -> datetime | None:
        """The newest of the last commits, on the old branch, of the files the converted
        directory of plan *name* was made of: those its old directory still holds, and its
        journal, which the old layout kept beside it. It is the date the conversion gives the
        directory, since it writes each file with the dates of its own versions. A commit that
        only took a file away from the plan, a journal entry after the plan's last commit, or
        commits dated out of order make the old directory's own date another one.
        Read from the old branch alone: no commit of the conversion can explain itself."""
        from fr.debt.engine import _last_commit

        plan_dir = self.old.sweep.plan_dirs.get(name)
        if plan_dir is None:
            return None
        below = plan_dir.relative_to(self.old.root).as_posix() + "/"
        new_dir = self.new.sweep.plan_dirs.get(name)
        into = f"{new_dir.relative_to(self.new.root).as_posix()}/" if new_dir is not None else None
        prefix = f"{self.base}/" if self.base else ""
        dates = [_last_commit(self.repo, self.tip, prefix + path) for path in self.old.tree
                 if path.startswith(below)
                 or (into is not None and self.home.get(path, "").startswith(into))]  # fmt: skip
        known = [d for d in dates if d is not None]
        return max(known) if known else None

    def _old_plans_of(self, features: Iterable[str]) -> set[str]:
        entries = self.clean.index.entries
        return {old for fid in features if (file := entries[fid].file) is not None
                and file.formerly is not None for old in file.formerly.plans.values()}  # fmt: skip

    # --- 5. the gates ---------------------------------------------------------------------------

    def _gates(self) -> None:
        branches = {f.branch for f in self.old.view.features}
        was, now = (self._held(side, branches) for side in (self.old, self.new))
        self._same("gates of run", was, now)
        failed = {
            run: why[0]
            for run in was
            if (why := [f for f in (*was[run], *now.get(run, ())) if isinstance(f, _Failed)])
        }
        self.count("runs whose gates were compared", len(was) - len(failed))
        for run, reason in failed.items():
            if was[run] == now.get(run):
                self.unread.append(f"the gates of run {run}: {reason}")
        self._newer_cursors()

    def _newer_cursors(self) -> None:
        """A cursor either side cannot read is no comparison only when the other side cannot
        read the same file, at its place, for the same reason; else it is a difference."""
        was, now = ({self._place_of(side, kind, p): self._alike(side, p.why)
                     for kind, p in self._not_read.get(side is self.old, [])}
                    for side in (self.old, self.new))  # fmt: skip
        for place in sorted(was.keys() | now.keys()):
            if place in was and was[place] == now.get(place):
                self.unread.append(f"the cursor {place}: not read: {was[place]}")
            else:
                side = "the old branch" if place in was else "the conversion"
                self.wrong(f"the cursor {place}: only {side} cannot read it: "
                           f"{was.get(place) or now.get(place)}")  # fmt: skip

    def _place_of(self, side: _Side, kind: str, p: FileProblem) -> str:
        """Where the file *p* of *side* is in the conversion: its place below the branch."""
        if side is self.old:
            path = self._old_path(kind, p)
            return self.home.get(path, f"{p.feature}: {p.key}") if path else f"{p.feature}: {p.key}"
        try:
            return self.clean.name_of(
                self.clean.path(kind, p.key.removesuffix(".yaml"), feature=p.feature)
            )
        except Exception:  # noqa: BLE001 — unplaced: named as it is, never the same as a place
            return f"{p.feature}: {p.key}"

    def _held(self, side: _Side, branches: set[str | None]) -> dict[str, Any]:
        """Run -> gate -> each thing it holds, for every run of a merged branch; `_Failed` for
        what cannot be told."""
        from fr.ops.holds import gate_items
        from fr.run.model import parse_run_state
        from fr.verification.exit import run_exit

        out: dict[str, list[Any]] = {}
        unread: list[tuple[str, FileProblem]] = []
        self._not_read[side is self.old] = unread
        for path, text in _cursors(side, unread):
            try:
                state = parse_run_state(text)
            except Exception as e:  # noqa: BLE001 — nobody can read it, and that is told
                name = self._unnamed.setdefault(text, f"in {path}")  # the old side's, for both
                out.setdefault(name, []).append(self._failed(side, e))
                continue
            if state.branch not in branches:
                continue
            at = side.layout.of_run(state.branch) if isinstance(side.layout, OldLayout) else (
                side.layout)  # fmt: skip
            said: Any
            try:
                exit_ = run_exit(self.new.product, state, rows=side.fold, layout=at)
                said = {
                    gate: sorted(
                        (i.what, i.discharged, i.why, i.step or 0)
                        for i in gate_items(self.new.product, state, gate, exit_=exit_, layout=at)
                    )
                    for gate in sorted(exit_.gates)
                    if gate.partition("@")[0] in _POST_MERGE
                }
            except Exception as e:  # noqa: BLE001 — it may be so on both sides; it is told
                said = self._failed(side, e)
            # one branch may have had two runs with one name, for two specs
            out.setdefault(f"{state.run} ({state.branch})", []).append(said)
        return {run: sorted(each, key=repr) for run, each in out.items()}

    def _failed(self, side: _Side, e: Exception) -> _Failed:
        return _Failed(f"{type(e).__name__}: {self._alike(side, str(e))}")

    def _alike(self, side: _Side, text: str) -> str:
        """*text*, which *side* said, with what is never the same on both sides made so: where
        the copies of the two commits are, the path of a file, by its place below its feature,
        the name of a feature, and a commit of the branch's own history. Nothing else: what is
        left differs because the two sides say otherwise."""
        text = text.replace(f"{side.root.resolve()}/", "").replace(f"{side.root}/", "")
        text = _COPY.sub("", text)
        if side is self.old:
            for old, new in self._renamed:
                text = text.replace(old, new)
        else:
            text = _FEATURE_DIR.sub("", text)

        def commit(found: re.Match[str]) -> str:
            own = unconverted.commit_of(self.repo, found[0]) in self._history
            return "<commit>" if own else found[0]

        return _HEX.sub(commit, text)

    @cached_property
    def _history(self) -> frozenset[str]:
        """The commits of the conversion, the old branch's among them."""
        return frozenset(_git(self.repo, ["rev-list", self.made, "--"]).decode().split())

    @cached_property
    def _renamed(self) -> list[tuple[str, str]]:
        """Each old path, and each directory of one, with its place below its feature, the
        longest first; then the features."""
        out: dict[str, str] = {}
        for old, place in self.home.items():
            new = _FEATURE_DIR.sub("", place)
            while new and "/" in old:
                out.setdefault(old, new)
                if old.startswith(f"{FEATURES}/") and old.count("/") > 1:
                    out.setdefault(old.split("/", 2)[2], new)
                if old.rpartition("/")[2] != new.rpartition("/")[2]:
                    break
                old, new = old.rpartition("/")[0], new.rpartition("/")[0]
        paths = sorted(out.items(), key=lambda o: (-len(o[0]), o[0]))
        ids = {(old, homes[0]) for old, homes in self._homes().items()}
        return [*paths, *sorted(ids, key=lambda o: (-len(o[0]), o[0]))]

    # --- 6. what is valid -----------------------------------------------------------------------

    def _valid(self) -> None:
        """What fails in the conversion must have failed in the file it was: no content changed,
        so nothing but its place can be what is wrong with it."""
        from fr.artifacts.validate import STALE_MIGRATABLE, Migratable
        from fr.placement.frozen import changed

        tries = Migratable(self.new.product, alone=True)
        stale: list[str] = []
        n = 0
        for place in sorted(self.new.tree):
            found = _judged(self.clean, self.new.root, place, tries)
            n += found is not None
            for message in found or ():
                if message.startswith(STALE_MIGRATABLE):
                    stale.append(place)
                    continue
                source = self.by.get(place)
                before = _judged(self.was, self.old.root, source, tries) if source else None
                if self._alike(self.new, message) not in (
                    self._alike(self.old, m) for m in before or ()
                ):
                    self.wrong(f"{place}: {message}")
        for rel in self.clean.stray_files():
            self.wrong(f"{rel}: it is no file of a feature")
        for fid, (files, _) in changed(self.clean, self.new.product).items():
            self.wrong(f"{fid}: {', '.join(files)}: not as at its merge")
        self.count("artifacts checked", n)
        self.count("stale artifacts a migration moves", len(stale))


_ROWS: Final = ("acceptance.yaml", LEGACY_FILE)
_NEVER_FROZEN: Final = frozenset({"feature", "merged", "gate-passes"})
"""The kinds no old directory froze a file of: what fr keeps of a feature itself, and what is
only ever recorded after a merge."""
_POST_MERGE: Final = POST_MERGE_GATES


def _kept_by_fr(rel: str) -> bool:
    """Whether *rel* is one of the four files fr keeps of a feature itself."""
    return rel in ("OWNER", "BASE", "HEADS", MERGE_RECORDS)


def _made(place: str) -> bool:
    """Whether the conversion writes *place* itself, from what fr kept."""
    name = place.rpartition("/")[2]
    return (name == FEATURE_FILE and place.startswith(f"{FEATURES}/")) or (
        place.endswith(f"/{AFTER}/{MERGED_FILE}") or place == f"{REPO_DIR}/{FORMERLY_FILE}"
    )


def _literal(rel: str) -> str:
    """*rel* for a `:(glob)` pathspec, where it stands for itself."""
    return "".join(f"\\{c}" if c in "*?[]\\" else c for c in rel)


def _entries(journal: str) -> list[str]:
    """The entries of a journal, each from its heading line to the next one's."""
    out: list[list[str]] = []
    for line in journal.splitlines():
        if line.startswith(_ENTRY):
            out.append([])
        if out:
            out[-1].append(line.rstrip())
    return ["\n".join(lines).rstrip() for lines in out]


def _mapping(text: str) -> dict[str, Any]:
    data = safe_load(text)
    return data if isinstance(data, dict) else {}


def _listed(text: str | None) -> list[Any]:
    data = safe_load(text) if text else None
    return data if isinstance(data, list) else []


def _amendments(fragment: str) -> list[str]:
    data = _mapping(fragment)
    return [repr(a) for a in data.get("amendments") or ()]


def _rows(fragment: str) -> list[Any]:
    return list(_mapping(fragment).get("rows") or ())


def _in_order(some: Sequence[str], every: Sequence[str]) -> bool:
    """Whether *every* holds each of *some*, in the order *some* has them."""
    left = iter(every)
    return all(one in left for one in some)


def _short(sha: str | None) -> str:
    return sha[:12] if sha else "no commit"


def _row_says(row: Any) -> str:
    return repr(row)


def _difference(old: Any, new: Any) -> str:
    """The first thing that differs, short enough to read in a line."""
    if isinstance(old, dict) and isinstance(new, dict):
        key = next(k for k in (*old, *new) if old.get(k) != new.get(k))
        return f"{key}: {_difference(old.get(key), new.get(key))}"
    if isinstance(old, list) and isinstance(new, list):
        only = [[v for v in a if v not in b] for a, b in ((old, new), (new, old))]
        if len(only[0]) == len(only[1]) == 1:
            return _difference(only[0][0], only[1][0])
        old, new = (o or "nothing" for o in only) if any(only) else (old, new)
    old, new = str(old), str(new)
    at = next((n for n, (a, b) in enumerate(zip(old, new)) if a != b), 0)
    begin = max(0, at - 100)
    return f"it was {old[begin:][:_SHOWN]!r} and is {new[begin:][:_SHOWN]!r}"


_SHOWN: Final = 200


def _cursors(side: _Side, unread: list[tuple[str, FileProblem]]) -> Iterator[tuple[str, str]]:
    """The name and the text of every run's cursor, once for each that says the same. Each
    file is read on its own, as every reader of the branch reads: one this fr cannot read (a
    newer fr wrote it) is added to *unread*, with its kind, and the rest is read."""
    seen: set[str] = set()
    for kind in ("run", "run-archived") if isinstance(side.layout, OldLayout) else ("run",):
        problems: list[FileProblem] = []
        read = side.layout.every(kind, problems=problems)
        unread.extend((kind, p) for p in problems)
        for feature, files in read.items():
            for name, text in sorted(files.items()):
                if name.endswith(".yaml") and ".records/" not in name and text not in seen:
                    seen.add(text)
                    yield f"{name} of {feature}", text


@dataclass(frozen=True)
class _Failed:
    """What stopped the answer about a run, in words that are the same on both sides when the
    reason is."""

    why: str

    def __str__(self) -> str:
        return self.why


_COPY: Final = re.compile(r"(?:/[^\s/:]+)*/fr-(?:artifacts|text)-[^\s/:]+/?")
"""The directory of a copy of one commit, or of one file that a migration is tried on."""
_FEATURE_DIR: Final = re.compile(r"features/[0-9]{4}-[0-9]{2}/[^\s/:]+/")
_HEX: Final = re.compile(r"\b[0-9a-f]{7,64}\b")


def _old_name(path: str) -> tuple[str, str]:
    """What the old *path* is found by: (the kind of id, the id), or its path below its
    directory, when it has none."""
    rel = path.split("/", 2)[2] if path.startswith((f"{FEATURES}/", f"{LEDGER_DIR}/")) else path
    kind, name = old_id_of(rel) or ("", "")
    kind = kind.replace("-legacy-archived", "").replace("-archived", "")
    if kind in ("spec", "journal-specs", "acceptance-fragment"):
        return "spec", name.removesuffix("-design")
    group = _GROUPS.get(kind)
    return (group, name) if group is not None else ("path", rel)


_GROUPS: Final = {
    "plan": "plans", "journal-plans": "plans", "journal-debug": "debug",
    **dict.fromkeys(("run", "records", "shape", "pr-body", "heads", "usage"), "runs"),
}  # fmt: skip


def _is_of(part: str, folder: str) -> bool:
    return part == folder or part.startswith(f"{folder}.")


def _judged(layout: Layout, root: Path, path: str, tries: Any) -> list[str] | None:
    """What `fr validate artifacts` says of the file *path*; None when it looks at no such."""
    from fr.artifacts.registry import ARTIFACT_KINDS
    from fr.artifacts.validate import validate_artifact

    ident = layout.id_of(path)
    if ident is None:
        return None
    kind = ident[0].replace("-legacy-archived", "").replace("-archived", "")
    for artifact in ARTIFACT_KINDS.values():
        for named in artifact.clean:
            view_kind, _, inside = named.partition(":")
            if view_kind == kind and (not inside or fnmatchcase(path.rpartition("/")[2], inside)):
                found = validate_artifact(artifact, root / path, migratable=tries)
                return [i.message.replace(f"{root}/", "") for i in found]
    return None


__all__ = ["Checked", "check"]

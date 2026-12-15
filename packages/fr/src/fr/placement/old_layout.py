"""The old layout of a quiet or stealth branch, as fr 9.2 wrote and read it: FROZEN (spec
2026-12-12-fr-branch-layout R13, R17, R19, section E).

`features/<branch slug>/docs/fr/...` with `OWNER`, `BASE`, `HEADS` and `merged.yaml` beside it,
`epics/docs/fr/...`, and what was recorded after a merge in `ledger/<branch slug>/`. No reader
asks for it: a branch that still has it is read through its conversion
(`fr.placement.unconverted`), and a writer refuses it. It is here for

- the check of a conversion (`fr.placement.convert_check`), which folds the rows, the debt and
  the gates of the OLD tree through this module and compares them with those of the new one. So
  nothing here comes from the conversion (`fr.placement.join`, `fr.placement.convert`);
- the plan journal that `fr ops` goes on with on a branch nobody converted yet, R19's one
  exception (`fr.ops.placement_writes`);
- `fr placement move`, `migrate-branch` and `--run`, which still make this form, until they
  write the clean layout themselves.

`OldLayout` answers what the layout of fr 9.2.8 answered, through the interface
`fr.artifacts.layout.Layout`, with the owner rules of gh#1996: the fold, the debt report and
the gate checks run on it as they are. Its vocabulary is INLINED, never imported: a directory or
a suffix that moves in the live layout does not move in a tree that is already written. So are the
rules by which a branch names a directory, a name is refused, what fr kept of a feature is read,
and a cursor names its specs.

What it shares with the fr of today, and this file's pin does not hold
(`test_no_rule_of_today_decides_what_it_says` lists it):

- how git is asked (`fr.placement.merged`, `fr.placement.refhistory`, the readers of
  `fr.artifacts.view`), which knows no layout but for the directories it is given, and judges
  which feature has merged by what this file reads of it;
- **reading an old file through today's migrations** (`view._as_current`). It is live on purpose:
  the fold, the debt report and the gates are today's, and take only an artifact of today's shape;
  and both sides of a check read the same bytes through the same migrations, so one that is wrong
  shows on both. What a migration makes of a file is held by that kind's own tests;
- the object that still WRITES the four files of a feature (`bookkeeping`), for the commands above
  that make the old form. Nothing here answers from it.

**It must not be edited**: `tests/unit/test_old_layout.py` pins this file by SHA-256, and holds
its answers against those captured from the released fr.

Pure of the CLI: no `typer`, no console, no `fr.commands`.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from functools import cached_property
from pathlib import Path, PurePosixPath
from types import MappingProxyType
from typing import TYPE_CHECKING, Final

import yaml

from fr.artifacts.bookkeeping import Bookkeeping, bookkeeping_in
from fr.artifacts.layout import (
    Home,
    Recorded,
    RowUnknownError,
    Version,
)

if TYPE_CHECKING:
    from fr.artifacts.layout import AsMerged
    from fr.artifacts.view import FileProblem, ViewUnreachable
    from fr.placement.merged import MergedFeature, MergedView

# --- the names ------------------------------------------------------------------------------

FEATURES: Final = "features"
LEDGER_DIR: Final = "ledger"
EPICS: Final = "epics"
OWNER: Final = "OWNER"
BASE: Final = "BASE"
HEADS: Final = "HEADS"
MERGE_RECORDS: Final = "merged.yaml"
GATE_PASSES_FILE: Final = "gate-passes.yaml"
MOVED: Final = "moved"
"""The first part of the branch, which never existed, of a feature the move made for artifacts
that no run names."""

_ROOT: Final = "docs/fr"
_ROOT_BEFORE: Final = "docs/superpowers"
_DONE: Final = f"{_ROOT}/implemented"
_ACC: Final = "docs/acceptance"

_FOLDER_OF: Final[Mapping[str, tuple[str, str]]] = MappingProxyType({
    "spec": (f"{_ROOT}/specs", ".md"),
    "spec-archived": (f"{_DONE}/specs", ".md"),
    "spec-legacy-archived": (f"{_ROOT}/archived-specs", ".md"),
    "epic": (f"{_ROOT}/epics", ".md"),
    "epic-archived": (f"{_DONE}/epics", ".md"),
    "plan": (f"{_ROOT}/plans", ""),
    "plan-archived": (f"{_DONE}/plans", ""),
    "plan-legacy-archived": (f"{_ROOT}/archived-plans", ""),
    "journal": (f"{_ROOT}/journals", ""),
    "journal-specs": (f"{_ROOT}/journals/specs", ".md"),
    "journal-plans": (f"{_ROOT}/journals/plans", ".md"),
    "journal-debug": (f"{_ROOT}/journals/debug", ".md"),
    "journal-epics": (f"{_ROOT}/journals/epics", ".md"),
    "journal-archived": (f"{_DONE}/journals", ""),
    "journal-archived-specs": (f"{_DONE}/journals/specs", ".md"),
    "journal-archived-plans": (f"{_DONE}/journals/plans", ".md"),
    "journal-archived-debug": (f"{_DONE}/journals/debug", ".md"),
    "journal-archived-epics": (f"{_DONE}/journals/epics", ".md"),
    "run": (f"{_ROOT}/runs", ".yaml"),
    "run-archived": (f"{_DONE}/runs", ".yaml"),
    "records": (f"{_ROOT}/runs", ".records"),
    "records-archived": (f"{_DONE}/runs", ".records"),
    "shape": (f"{_ROOT}/runs", ".shape.md"),
    "shape-archived": (f"{_DONE}/runs", ".shape.md"),
    "pr-body": (f"{_ROOT}/runs", ".pr-body.md"),
    "pr-body-archived": (f"{_DONE}/runs", ".pr-body.md"),
    "heads": (f"{_ROOT}/runs", ".stealth.json"),
    "heads-archived": (f"{_DONE}/runs", ".stealth.json"),
    "usage": (f"{_ROOT}/usage", ".yaml"),
    "usage-archived": (f"{_DONE}/usage", ".yaml"),
    "change": (f"{_ROOT}/changes", ".yaml"),
    "audit-archived": (f"{_DONE}/audits", ""),
    "acceptance-fragment": (f"{_ACC}/features", ".yaml"),
    "acceptance": (_ACC, ""),
    "superpowers": (_ROOT, ""),
    "archive": (_DONE, ""),
})  # fmt: skip
"""kind -> (the folder it is kept in below a feature's directory, the suffix of its name there)."""
_PLANS: Final = frozenset({"plan", "plan-archived", "plan-legacy-archived"})
_TREES: Final = frozenset({"journal", "journal-archived"})
_EPIC_KINDS: Final = frozenset({"epic", "epic-archived", "journal-epics", "journal-archived-epics"})
_BOOKKEEPING: Final = {GATE_PASSES_FILE: "gate-passes", MERGE_RECORDS: "merged"}


def _by_folder() -> tuple[tuple[str, tuple[tuple[str, str], ...]], ...]:
    """Each folder, the deepest first, with the (suffix, kind)s kept there, longest first."""
    out: dict[str, list[tuple[str, str]]] = {}
    for kind, (folder, suffix) in _FOLDER_OF.items():
        out.setdefault(folder, []).append((suffix, kind))
    deepest = sorted(out, key=lambda f: (-f.count("/"), f))
    return tuple((f, tuple(sorted(out[f], key=lambda t: -len(t[0])))) for f in deepest)


_FOLDERS: Final = _by_folder()


def old_rel(kind: str, name: str = "") -> str:
    """The path of the artifact *name* of *kind* below a feature's directory, or its folder."""
    folder, suffix = _FOLDER_OF[kind]
    return f"{folder}/{name}{suffix}" if name else folder


def _folders(kind: str) -> tuple[str, ...]:
    """The folder of *kind*, then the one it had before the artifacts' root was renamed: the
    directory of a merged feature was never rewritten."""
    folder = old_rel(kind)
    if not folder.startswith(f"{_ROOT}/"):
        return (folder,)
    return folder, f"{_ROOT_BEFORE}{folder.removeprefix(_ROOT)}"


def old_id_of(rel: str) -> tuple[str, str] | None:
    """(kind, name) of the artifact that *rel*, below a feature's directory, is or lies in."""
    if rel.startswith(f"{_ROOT_BEFORE}/"):
        rel = f"{_ROOT}{rel.removeprefix(_ROOT_BEFORE)}"
    for folder, kinds in _FOLDERS:
        if rel == folder:
            return None
        if not rel.startswith(f"{folder}/"):
            continue
        entry, _, inside = rel.removeprefix(f"{folder}/").partition("/")
        for suffix, kind in kinds:
            if not suffix or (
                entry.endswith(suffix) and len(entry) > len(suffix)
                and (not inside or suffix == ".records")
            ):  # fmt: skip
                return kind, entry.removesuffix(suffix)
        return None
    return None


def _checked(fid: str) -> str:
    """*fid*, refused when it is not one path segment: it may come from the placement branch,
    which others can push."""
    from fr.settings import SettingsError

    if fid in ("", ".", "..") or "/" in fid or "\0" in fid or fid.casefold() == ".git":
        raise SettingsError(f"{fid!r} is not a feature id")
    return fid


def _unsafe_branch(branch: str) -> str | None:
    """Why *branch* cannot name a directory, or None."""
    if not branch or branch == "@" or branch.startswith(("-", "/")) or branch.endswith(("/", ".")):
        return "empty, `@`, or a leading `-`/`/`, or a trailing `/`/`.`"
    if ".." in branch or "@{" in branch or re.search(r"[\x00-\x20\x7f~^:?*\[\\]", branch):
        return "it holds `..`, `@{`, a space, a control character or one of ~^:?*[\\"
    for part in branch.split("/"):
        if not part or part.startswith(".") or part.endswith(".lock"):
            return "a path component is empty, starts with `.` or ends with `.lock`"
    return None


def branch_slug(branch: str) -> str:
    """The name of *branch*'s directory."""
    return branch.replace("/", "__")


def checked_id(branch: str) -> str:
    """`branch_slug`, refused (`SettingsError`) when it is no one safe path segment: a branch is
    what a cursor or an `OWNER` says, and others can push those."""
    from fr.settings import SettingsError

    why = _unsafe_branch(branch)
    fid = branch_slug(branch)
    if why is None and (not re.fullmatch(r"[A-Za-z0-9._-]+", fid) or not fid.strip(".")):
        why = f"its feature id {fid!r} is not one safe path segment"
    if why is not None:
        raise SettingsError(f"branch {branch!r} cannot name a feature root: {why}")
    return fid


def _is_sha(text: str) -> bool:
    return re.fullmatch(r"[0-9a-f]{40}(?:[0-9a-f]{24})?", text) is not None


def _shas(path: Path) -> list[str]:
    """The commits *path* names, one a line; what is none is left out."""
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError, UnicodeDecodeError:
        return []
    return [line.strip() for line in lines if _is_sha(line.strip())]


def _slug(name: str) -> str:
    """What a row and a fragment name the spec in the file *name* (or the path) by."""
    return PurePosixPath(name).stem.removesuffix("-design")


def _emitted_specs(text: str) -> tuple[str | None, set[str]]:
    """(the workflow shape, the slugs of the specs its steps emitted) of a cursor of any version.
    One that is no cursor raises `RowUnknownError`: a possible owner that went unread would leave
    the others looking like the only one."""
    try:
        data = yaml.safe_load(text)
        emitted = [record.get("emitted") for record in data["steps"].values()]
        specs = [e.get("spec") for e in emitted if e is not None]
        shape = data.get("workflow")
        if odd := [s for s in specs if not isinstance(s, str | None)]:
            raise ValueError(f"a step emitted the spec {str(odd[0])[:80]!r}, which is no path")
    except (
        yaml.YAMLError, ValueError, LookupError, AttributeError, TypeError, RecursionError,
    ) as e:  # fmt: skip
        raise RowUnknownError(f"a run cursor cannot be read ({type(e).__name__}: {e})") from e
    slugs = {_slug(s) for s in specs if isinstance(s, str)}
    return (shape.partition("@")[0] if isinstance(shape, str) else None), slugs


def shown_name(feature: str, name: str = "", *, recorded: bool = False) -> str:
    """How a message names a file of *feature*, or what was recorded about it."""
    return f"{LEDGER_DIR if recorded else FEATURES}/{feature}/{name}".rstrip("/")


# --- one feature ------------------------------------------------------------------------------


@dataclass(frozen=True)
class OldFeature:
    """One feature: `OWNER`, `BASE` and `HEADS` beside its files. Each is read when it is asked
    for, the first time, and after the stamp."""

    id: str
    root: Path

    @cached_property
    def branch(self) -> str | None:
        """The branch `OWNER` names; None when that is no safe branch name."""
        _ = self.stamp
        try:
            owner = (self.root / OWNER).read_text().strip()
        except OSError, UnicodeDecodeError:
            return None
        return owner if _unsafe_branch(owner) is None else None

    @cached_property
    def base(self) -> str | None:
        _ = self.stamp
        return next(iter(_shas(self.root / BASE)), None)

    @cached_property
    def heads(self) -> tuple[str, ...]:
        """Every head fr recorded for the feature: `HEADS`, then stealth's."""
        _ = self.stamp
        runs, out = self.root / old_rel("run"), _shas(self.root / HEADS)
        for p in sorted(runs.glob("*.stealth.json")) if runs.is_dir() else ():
            try:
                head = json.loads(p.read_text()).get("product_head")
            except OSError, ValueError, AttributeError:
                continue
            if isinstance(head, str) and _is_sha(head):
                out.append(head)
        return tuple(dict.fromkeys(out))

    @property
    def records(self) -> str | None:
        file = self.root / MERGE_RECORDS
        return file.read_text(encoding="utf-8") if file.is_file() else None

    @cached_property
    def stamp(self) -> object:
        out: list[tuple[int, int] | None] = []
        for name in (OWNER, BASE, HEADS, MERGE_RECORDS, old_rel("run")):
            try:
                found = (self.root / name).stat()
            except OSError:
                out.append(None)
                continue
            out.append((found.st_size, found.st_mtime_ns))
        return tuple(out)


# --- the layout -------------------------------------------------------------------------------


@dataclass
class OldLayout:
    """The places below *root*, the placement's root, in the old layout. One object is one
    reading: the features it found stay the ones it answers for."""

    root: Path
    own: str | None = None
    product: Path | None = None
    """The product checkout whose default branch says what merged: for a check alone."""
    placement: str = "quiet"
    _born: dict[str, list[str]] | None = field(default=None, init=False, repr=False)
    _frozen: dict[str, tuple[str | None, str | None]] = field(
        default_factory=dict, init=False, repr=False
    )

    @classmethod
    def of_branch(cls, root: Path, branch: str) -> OldLayout:
        return cls(root, checked_id(branch))

    @property
    def archives(self) -> bool:
        return False

    @property
    def own_parts(self) -> tuple[str, ...]:
        return (self.own,) if self.own is not None else ()

    def start(self) -> str:
        return self.own or ""

    @property
    def epic_root(self) -> Path:
        return self.root / EPICS

    @property
    def features_dir(self) -> Path:
        return self.root / FEATURES

    # --- a file and its id

    def feature(self, fid: str) -> Path:
        """`features/<fid>`, refused when it resolves out of the features directory: a symlink
        pushed to the placement branch must not take a read or a write elsewhere."""
        from fr.settings import SettingsError

        found = self.features_dir / _checked(fid)
        if not found.resolve().is_relative_to(self.features_dir.resolve()):
            raise SettingsError(f"{fid!r} is a link outside the features directory")
        return found

    def emitted(self, rel: str, *, feature: str | None = None) -> Path:
        fid = feature if feature is not None else self.own
        return (self.feature(fid) if fid is not None else self.root) / rel

    def path(self, kind: str, name: str = "", *, feature: str | None = None) -> Path:
        rel = old_rel(kind, name)
        return self.epic_root / rel if kind in _EPIC_KINDS else self.emitted(rel, feature=feature)

    def path_in(self, root: Path, kind: str, name: str = "") -> Path:
        return root / old_rel(kind, name)

    def rel(self, kind: str, name: str = "") -> str:
        return old_rel(kind, name)

    def shown(self, feature: str, name: str, *, recorded: bool = False) -> str:
        return shown_name(feature, name, recorded=recorded)

    def record_dir(self, feature: str) -> Path:
        return self.root / LEDGER_DIR / _checked(feature)

    def bookkeeping(self, feature: str) -> Bookkeeping:
        return bookkeeping_in(self.feature(feature))

    def name_of(self, path: Path | str) -> str:
        if isinstance(path, str):
            return path
        for there, root in ((path, self.root), (path.resolve(), self.root.resolve())):
            if there.is_relative_to(root):
                return there.relative_to(root).as_posix()
        return path.as_posix()

    def _placed(self, path: Path | str) -> tuple[str, str, str]:
        """(the directory below the root that holds every such directory, the feature, the
        rest)."""
        name = self.name_of(path)
        top, _, rest = name.partition("/")
        if top in (FEATURES, LEDGER_DIR):
            fid, _, below = rest.partition("/")
            return top, fid, below
        return (top, "", rest) if top == EPICS else ("", "", name)

    def id_of(self, path: Path | str) -> tuple[str, str] | None:
        top, _, below = self._placed(path)
        if top and below in _BOOKKEEPING:
            return _BOOKKEEPING[below], ""
        return old_id_of(below)

    def home_of(self, path: Path | str) -> Home | None:
        top, fid, below = self._placed(path)
        return Home(fid, top == LEDGER_DIR) if fid and below else None

    def new_name(self, kind: str, name: str, *, begin: bool = True) -> str:
        return name

    def held(self, kind: str, *, feature: str | None = None) -> dict[str, Path]:
        folder = self.path(kind, feature=feature)
        if not folder.is_dir():
            return {}
        if kind in _TREES:
            return {p.relative_to(folder).as_posix(): p for p in sorted(folder.glob("**/*.md"))}
        if kind in _PLANS:
            return {p.name: p for p in sorted(folder.iterdir()) if (p / "_meta.yaml").exists()}
        suffix = _FOLDER_OF[kind][1]
        found = sorted(folder.glob(f"*{suffix}"))
        if suffix not in ("", ".records"):  # an artifact that is one file
            found = [p for p in found if p.is_file()]
        return {p.name.removesuffix(suffix): p for p in found}

    def after_merge(self, feature: str, kind: str, name: str = "") -> Path:
        if kind == "merged":
            return self.feature(feature) / MERGE_RECORDS
        ledger = self.record_dir(feature)
        return ledger / (GATE_PASSES_FILE if kind == "gate-passes" else old_rel(kind, name))

    def journal_parts(self, kind: str, name: str) -> list[Path]:
        return [self.path(kind, name)]

    def renamed_from(self, kind: str, name: str) -> list[Path]:
        return []

    # --- the features

    def features(self) -> Sequence[OldFeature]:
        return self._features

    @cached_property
    def _features(self) -> tuple[OldFeature, ...]:
        """Every feature there, by name; a link out of the features directory is refused: what
        it would have said cannot be told."""
        top = self.features_dir
        names = sorted(p.name for p in top.iterdir() if p.is_dir()) if top.is_dir() else []
        return tuple(OldFeature(n, self.feature(n)) for n in names)

    def linked_out(self) -> Mapping[str, Path]:
        return {}

    def feature_of_branch(self, branch: str, *, fork: str | None = None) -> str | None:
        from fr.settings import SettingsError

        try:
            return checked_id(branch)
        except SettingsError:
            return None

    def feature_for_branch(self, branch: str, *, fork: str | None = None) -> str:
        return checked_id(branch)

    def slug_of_branch(self, branch: str) -> str:
        return branch_slug(branch)

    def find(self, kind: str, name: str) -> tuple[Path, Path] | None:
        there = Path.is_dir if kind in _PLANS else Path.is_file
        roots = (f.root for f in self._features)
        return next(((r, p) for r in roots if there(p := self.path_in(r, kind, name))), None)

    def known_as(self, kind: str, name: str) -> frozenset[str]:
        return frozenset({name})

    # --- whose PR carries the gate of a row (gh#1996)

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
            if any(spec in _emitted_specs(text)[1] for text in texts)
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

    def _moved(self, feature: str) -> str | None:
        """The slug of a feature the move made for artifacts no run names; None for any other."""
        found = next((f for f in self._features if f.id == feature), None)
        head, _, slug = ((found.branch if found is not None else None) or "").partition("/")
        return slug if head == MOVED else None

    def _carried(self) -> dict[str, list[str]]:
        """Feature id -> its run cursors, for every directory the move made, as it made them."""
        from fr.artifacts.view import ViewUnreachable

        if self._born is None:
            try:
                found = moved_cursors(self._features[0].root, self.placement)
            except ViewUnreachable as e:
                raise RowUnknownError(f"the runs the move carried cannot be read ({e})") from e
            self._born = {fid: list(texts.values()) for fid, texts in found.items()}
        return self._born

    def as_merged(self, view: MergedView) -> AsMerged:
        return _OldAsMerged(self)

    def rows_merged(self, view: MergedView) -> MergedView:
        return view

    def versions(self, features: Iterable[str], kind: str) -> dict[str, dict[str, list[str]]]:
        return {}  # `rows_merged` places every row

    # --- what the placement branch holds

    def frozen_commits(
        self, features: Iterable[MergedFeature], kind: str
    ) -> dict[str, tuple[str | None, str | None]]:
        """A feature's files all froze together, at its merge: *kind* changes nothing."""
        from fr.placement.merged import frozen_commits

        asked = list(features)
        new = [f for f in asked if f.feature not in self._frozen]
        if new:
            self._frozen |= frozen_commits(new, self.placement, self._product())
        return {f.feature: self._frozen[f.feature] for f in asked}

    def frozen_commit(self, feature: MergedFeature, kind: str) -> tuple[str | None, str | None]:
        from fr.placement.merged import frozen_commit

        if feature.feature not in self._frozen:
            return frozen_commit(feature, self.placement, self._product())
        return self._frozen[feature.feature]

    def _product(self) -> Path:
        if self.product is None:
            raise ValueError("this layout was not told which product its features merged into")
        return self.product

    def files(
        self, wants: Iterable[tuple[str, str, str]]
    ) -> dict[tuple[str, str, str], dict[str, str] | ViewUnreachable]:
        from fr.placement.merged import files_at_each

        at = {
            (fid, commit, kind): [(self.feature(fid), commit, rel) for rel in _folders(kind)]
            for fid, commit, kind in wants
        }
        got = files_at_each([a for each in at.values() for a in each], self.placement)
        out: dict[tuple[str, str, str], dict[str, str] | ViewUnreachable] = {}
        for want, each in at.items():
            texts: dict[str, str] = {}
            failed: ViewUnreachable | None = None
            for a in each:
                files = got[a]
                if not isinstance(files, dict):
                    failed = failed or files
                    continue
                for rel, text in files.items():
                    if (old_id_of(rel) or ("",))[0] == want[2]:
                        texts[f"{FEATURES}/{want[0]}/{rel}"] = text
            out[want] = failed if failed is not None else dict(sorted(texts.items()))
        return out

    def recorded(self, features: Iterable[MergedFeature], kind: str) -> dict[str, Recorded]:
        return _read_recorded(self, features, kind)

    def holders(self, kind: str) -> list[tuple[str, str]]:
        from fr.artifacts.view import ViewUnreachable, _ls
        from fr.placement.merged import _rel, pushed_ref

        if not self._features:
            return []
        root = self._features[0].root
        pushed = pushed_ref(root, self.placement)
        if pushed is None:
            raise ViewUnreachable(f"git names no pushed ref of the placement branch for {root}")
        base = PurePosixPath(_rel(root, pushed[0])).parent.as_posix()
        out: list[tuple[str, str]] = []
        for name in _ls(*pushed, base):
            fid, _, rel = name.removeprefix(f"{base}/").partition("/")
            found = old_id_of(rel)
            if found is not None and found[0] in (kind, f"{kind}-archived"):
                out.append((found[1], fid))
        return out

    def every(
        self, kind: str, *, problems: list[FileProblem] | None = None
    ) -> dict[str, dict[str, str]]:
        """Read from the files below the root, which are the branch's: only a copy of the branch
        at one commit is asked this."""
        from fr.artifacts.view import FileProblem, NewerStamp, ViewFileError, _as_current

        out: dict[str, dict[str, str]] = {}
        for feature in self._features:
            good: dict[str, str] = {}
            for folder in _folders(kind):
                top = feature.root / folder
                for path in sorted(p for p in top.rglob("*") if p.is_file()):
                    key = path.relative_to(top).as_posix()
                    if key in good:  # the directory of today is read first
                        continue
                    try:
                        good[key] = _as_current(kind, key, path.read_text(encoding="utf-8"))
                    except Exception as e:  # a migration or a parser of any kind refused it
                        shown = str(e) if isinstance(e, NewerStamp) else f"{type(e).__name__}: {e}"
                        why = " ".join(shown.split())[:300]
                        if problems is None:
                            raise ViewFileError(
                                f"cannot read {key} of feature {feature.id}: {why}"
                            ) from e
                        problems.append(FileProblem(feature.id, key, why))
            if good:
                out[feature.id] = dict(sorted(good.items()))
        return out

    def of_run(self, branch: str) -> OldLayout:
        """This layout as the run of *branch* is judged in it (`_OfRun`)."""
        own = self.feature_of_branch(branch)
        made = _OfRun(self.root, own, self.product, self.placement)
        made._born, made._frozen = self._born, self._frozen
        made.__dict__["_features"] = self._features
        return made


@dataclass
class _OfRun(OldLayout):
    """Where the artifacts of ONE run are: the run's own directory first, then every other one,
    for the move filed most specs and many plans apart from the run that wrote them."""

    def emitted(self, rel: str, *, feature: str | None = None) -> Path:
        if feature is not None:
            return super().emitted(rel, feature=feature)
        return self._held(rel) or self.root / rel

    def _held(self, rel: str) -> Path | None:
        """The file *rel* of the run, live or archived, or None when no directory holds one;
        refused when its own holds none and several others hold different ones."""
        from fr.acceptance.model import AcceptanceError

        top = f"{_ROOT}/"
        rels = [rel, f"{_DONE}/{rel.removeprefix(top)}"] if rel.startswith(top) else [rel]

        def held(root: Path) -> Path | None:
            return next((p for r in rels if (p := root / r).exists()), None)

        roots = {f.id: f.root for f in self._features}
        if self.own in roots and (found := held(roots[self.own])) is not None:
            return found
        others = [(fid, f) for fid, root in roots.items() if (f := held(root)) is not None]
        if others and any(_content(f) != _content(others[0][1]) for _, f in others[1:]):
            raise AcceptanceError(
                f"{rel} is held by more than one feature, with different contents: "
                + ", ".join(name for name, _ in others)
            )
        return others[0][1] if others else None

    def journal_parts(self, kind: str, name: str) -> list[Path]:
        """What records what happened to the run's spec or plan *name*: the journal in the
        directory that holds the artifact, in the run's own, and, for a spec, what was recorded
        after the merge (an op's evidence was never kept there)."""
        of = {"journal-specs": "spec", "journal-plans": "plan"}.get(kind)
        if of is None:
            return super().journal_parts(kind, name)
        slug = name.removesuffix("-design") if of == "spec" else name
        beside = self._held(old_rel(of, name))
        home = [r for f in self._features if beside is not None
                and beside.is_relative_to(r := f.root)]  # fmt: skip
        own = [f.root for f in self._features if f.id == self.own]
        kept = kind.replace("journal-", "journal-archived-", 1)
        out = [
            next((p for k in (kind, kept) if (p := root / old_rel(k, slug)).is_file()), None)
            for root in dict.fromkeys([*home, *own])
        ]
        if of == "spec" and self.own is not None:
            out.append(self.after_merge(self.own, kind, slug))
        return [p for p in dict.fromkeys(out) if p is not None]


def _content(path: Path) -> object:
    if path.is_file():
        return path.read_bytes()
    files = (f for f in path.rglob("*") if f.is_file())
    return {f.relative_to(path).as_posix(): f.read_bytes() for f in files}


@dataclass
class _OldAsMerged:
    """A spec had one name. A row of a spec the move filed apart is judged by the shapes of the
    runs the move carried, wherever it filed them."""

    layout: OldLayout

    def roots(self) -> Mapping[str, Sequence[str]]:
        out: dict[str, list[str]] = {}
        for name, fid in self.layout.holders("spec"):
            out.setdefault(_slug(f"{name}.md"), []).append(fid)
        return out

    def names(self, feature: str, spec: str) -> frozenset[str]:
        return frozenset({spec})

    def deliverers(self, feature: str) -> tuple[str, ...]:
        return ()

    def shapes_elsewhere(self, feature: str) -> list[str | None]:
        if self.layout._moved(feature) is None:
            return []
        slugs = {
            name.removesuffix("-design")
            for kind in ("spec", "spec-archived")
            for name in self.layout.held(kind, feature=feature)
        }
        read = [_emitted_specs(t) for texts in self.layout._carried().values() for t in texts]
        return [shape for shape, specs in read if specs & slugs]


# --- what the move carried --------------------------------------------------------------------


def moved_cursors(feature_root: Path, placement: str) -> dict[str, dict[str, str]]:
    """Feature id -> {path: text} of the run cursors it held when `fr placement move` made
    its directory, for every one the move made, beside *feature_root*.

    The move is one unbroken run of commits, each making one directory that already holds
    `merged.yaml` (any other gains that record after its merge). The first commit that does not,
    or whose parent is not the one before it, ends the move. Read from the commit that made each,
    so nothing written on the (unreviewed) placement branch afterwards adds, hides or changes
    one, or keeps the rest from being read. A move that was cut short and run again later counts
    only as far as its first run. Raises `ViewUnreachable` when the history cannot be read
    whole: never a shorter list."""
    from fr.artifacts.view import ViewUnreachable, _cat_each
    from fr.placement.merged import _Git, _rel, pushed_ref

    found = pushed_ref(feature_root, placement)
    if found is None:
        raise ViewUnreachable(f"{feature_root} is in no git repository")
    top, ref = found
    git = _Git(top)
    base = Path(_rel(feature_root, top)).parent.as_posix()
    log = git.out(
        "-c", "core.quotePath=false", "log", "--reverse", "--first-parent", "-m",
        "--no-renames", "--diff-filter=A", "--format=commit %H %P", "--name-only", ref, "--",
        base,
    )  # fmt: skip
    if log is None or git.out("rev-parse", "--is-shallow-repository") != "false":
        raise ViewUnreachable(f"the whole history of {ref} in {top} cannot be read")
    commits: list[tuple[str, str, list[str]]] = []  # (commit, its parents, what it adds)
    for line in log.splitlines():
        if line.startswith("commit "):
            sha, _, parents = line.removeprefix("commit ").partition(" ")
            commits.append((sha, parents, []))
        elif line:
            commits[-1][2].append(line)
    born: dict[str, str] = {}  # each directory the move made -> the commit that made it
    files: dict[str, list[str]] = {}
    known: set[str] = set()
    last = ""
    for sha, parents, added in commits:
        split = [p.removeprefix(f"{base}/").split("/", 1) for p in added if p[0] != '"']
        new = {p[0] for p in split if len(p) == 2} - known  # noqa: PLR2004
        known |= new
        fid = next(iter(new), "")
        if (
            len(new) != 1
            or f"{base}/{fid}/{MERGE_RECORDS}" not in added
            or (last and parents != last)
        ):
            if last:
                break  # the move is over
            continue
        if len(split) != len(added):
            raise ViewUnreachable(f"{sha[:12]} of {ref} adds a name git can only print quoted")
        last, born[fid] = sha, sha
        files[fid] = [p[1] for p in split if p[0] == fid]
    dirs = tuple(f"{d}/" for kind in ("run", "run-archived") for d in _folders(kind))
    out: dict[str, dict[str, str]] = {}
    wants: list[tuple[str, str]] = []
    for fid, rels in files.items():
        out[fid] = {}
        wants += [
            (born[fid], f"{base}/{fid}/{r}")
            for r in rels
            if r.startswith(dirs) and r.endswith(".yaml") and ".records/" not in r
        ]
    for (_, path), text in _cat_each(top, wants).items():
        fid, _, rel = path.removeprefix(f"{base}/").partition("/")
        out[fid][rel] = text
    return out


# --- what was recorded after a merge ----------------------------------------------------------


def _read_recorded(
    layout: OldLayout, features: Iterable[MergedFeature], kind: str
) -> dict[str, Recorded]:
    """Feature id -> what its ledger holds of *kind*, read at the PUSHED branch, for each that
    has any. One that cannot be read raises `ViewUnreachable` naming the feature: a failed read
    is never an empty ledger."""
    from fr.artifacts.view import ViewUnreachable, _cat_each, _ls_each
    from fr.placement.merged import _Git, _rel, pushed_refs
    from fr.placement.refhistory import history

    folder, suffix = _FOLDER_OF[kind]
    asked = list(features)
    pushed = pushed_refs([f.root for f in asked], layout.placement)
    out: dict[str, Recorded] = {}
    wanted: list[tuple[str, Path, str, str]] = []  # feature, repository, tip, its ledger
    for feature in asked:
        found = pushed[feature.root]
        tip = _Git(found[0]).commit(found[1]) if found is not None else None
        if found is None or tip is None:
            raise ViewUnreachable(
                f"the ledger of {feature.feature} cannot be read: the pushed placement branch is "
                "not here (fetch it: `git fetch origin`)"
            )
        rel = _rel(layout.record_dir(feature.feature), found[0])
        wanted.append((feature.feature, found[0], tip, rel))
    for top in {at for _, at, _, _ in wanted}:
        here = [(fid, tip, rel) for fid, at, tip, rel in wanted if at == top]
        listed = _ls_each(top, [(tip, rel, folder) for _, tip, rel in here])
        texts: list[tuple[str, str]] = []
        held: list[tuple[str, str, str, list[str], list[tuple[str, int, list[str]]]]] = []
        for fid, tip, rel in here:
            names = listed[tip, rel, folder]
            if isinstance(names, ViewUnreachable):
                raise ViewUnreachable(f"the ledger of {fid} cannot be read: {names}") from names
            base = f"{rel}/{folder}/"
            mine = [n for n in names if n.endswith(suffix) and "/" not in n.removeprefix(base)]
            if not names:
                continue
            parent, _, entry = rel.rpartition("/")
            each = [
                (c.sha, c.when, [n for n in changed if n in mine and _PLAIN.fullmatch(n)])
                for c, changed in reversed(list(history(top, tip).shown(parent, entry, folder)))
            ]
            held.append((fid, tip, rel, mine, each))
            texts += [(tip, n) for n in mine]
            texts += [(sha, n) for sha, _, changed in each for n in changed]
        got = _cat_each(top, texts)
        for fid, tip, rel, mine, each in held:
            as_shown = {n: f"{LEDGER_DIR}/{fid}/{n.removeprefix(f'{rel}/')}" for n in mine}
            out[fid] = Recorded(
                {as_shown[n]: got[tip, n] for n in sorted(mine) if (tip, n) in got},
                tuple(
                    Version(when, {as_shown[n]: got[sha, n] for n in changed if (sha, n) in got})
                    for sha, when, changed in each
                ),
            )
    return out


_PLAIN: Final = re.compile(r"[ !#-\[\]-~]+")
"""A name that `git log` prints as it is. Of any other, the entries count from the last commit."""


# --- names in a tree --------------------------------------------------------------------------


@dataclass(frozen=True)
class OldNames:
    """Names in the tree of a placement's ref, relative to its top. *base* is the directory
    the placement's root is at there."""

    base: str = ""

    def _at(self, rel: str) -> str:
        return f"{self.base}/{rel}" if self.base else rel

    @property
    def features(self) -> str:
        return self._at(FEATURES)

    @property
    def ledgers(self) -> str:
        return self._at(LEDGER_DIR)

    @property
    def epics(self) -> str:
        return self._at(EPICS)

    def feature(self, fid: str) -> str:
        return f"{self.features}/{fid}"

    def ledger(self, fid: str) -> str:
        return f"{self.ledgers}/{fid}"

    def owner_file(self, fid: str) -> str:
        """The file that names the branch of the feature *fid*."""
        return f"{self.feature(fid)}/{OWNER}"

    def merge_records(self, entry: str) -> str:
        """The file of the merge records of *entry*, a feature's own name in the tree."""
        return f"{entry}/{MERGE_RECORDS}"

    def by_branch(self, branch: str) -> str:
        return self.feature(checked_id(branch))


__all__ = ["OldLayout", "OldNames", "moved_cursors", "old_id_of", "old_rel", "shown_name"]

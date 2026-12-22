"""The artifacts that a product branch carries in its own tree, on the placement branch: what
`fr placement migrate-branch` copies there (spec 2026-11-04-repo-feature-settings R28, spec
2026-12-12-fr-branch-layout R22).

A branch that has no feature there gets one from the rules that a whole repository's move asks
(`fr.placement.join`): its files are one old directory, claimed by the branch, and its
`feature.yaml` keeps the names they had. One that has a feature already keeps it: each file goes
where its path finds it, and one that it has no name for is refused, never put beside. Its
`branch` is the workspace's, whatever its cursors name (#1994).

A name belongs to the feature that has it. What the branch changed in a file of another feature
is no artifact of the branch's: it is kept in the branch's own feature as evidence, below
`CHANGED`, with no old name written for it, and the person is told. So is a file of no feature
(an audit, the legacy rows) that the placement branch has otherwise and somebody changed there
too. One that nobody changed there goes to its place: nothing in `repo/` freezes (R8).

`into` makes one commit on what the placement branch has, and moves nothing. Before it gives the
commit away it reads it back: the branch has the feature that was written, every name that found
something finds the same, and no row is another.

Pure of the CLI: no `typer`, no console.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace
from typing import Final

import yaml

from fr.artifacts import paths
from fr.artifacts.clean_index import LEGACY_FILE, REPO_DIR, one_reading
from fr.artifacts.clean_layout import AmbiguousIdError, CleanLayout, clean_over
from fr.artifacts.clean_names import name_of_branch
from fr.artifacts.feature_kind import RepoFormerly, render_repo_formerly
from fr.artifacts.layout import id_of_rel, repo_rel
from fr.placement import forms, move_paths, pre_split, unconverted
from fr.placement.convert import Chain, Step, Store, commit_steps
from fr.placement.join import (
    JoinError,
    OldDirectory,
    OldFile,
    OldTree,
    Version,
    classify,
    join,
    read_old,
    shared_place,
)
from fr.placement.move_git import File, MoveError, _blobs, _files, _git, _ok, _tree
from fr.placement.move_write import Place, _held, _pins, refuse_old_form
from fr.placement.pins import Pin
from fr.settings import SettingsError

_FILE: Final = "100644"


CHANGED: Final = "changed-elsewhere"
"""The folder of a feature's evidence with what its branch changed in files of others."""
_REPO: Final = REPO_DIR
_FORMERLY: Final = f"{_REPO}/formerly.yaml"
_REFUSED: Final = "fr placement migrate-branch: refused:"
type _Puts = dict[str, tuple[str, str]]


@dataclass
class _Sorted:
    """The files of a branch by whose they are."""

    mine: dict[str, File] = field(default_factory=dict)
    formerly: dict[str, str] = field(default_factory=dict)
    """The old paths of new files of no feature -> where each is, below `repo/`."""
    shared: _Puts = field(default_factory=dict)
    """What goes over, or beside, the files of no feature: path on the branch -> entry."""
    aside: dict[str, tuple[str, str]] = field(default_factory=dict)
    """Path in the product -> (whose it is, its path on the branch), of what is kept as it is."""


def into(
    place: Place,
    product: Path,
    branch: str,
    base: str | None,
    files: Mapping[str, File],
    change: bytes | None,
    message: str,
    emit: Callable[[str], None] = print,
) -> str | None:
    """The commit that has *files*, keyed by their path in the product, as the feature of
    *branch*, whose work goes on from the product's commit *base*; *change* is its change
    fragment. None when the branch has all of it. *emit* is told what was kept aside."""
    refuse_old_form(place)
    store = Store(place.repo, place.tip)
    layout = _reading(place, place.tip, product) if place.tip else None
    fid = layout.feature_of_branch(branch) if layout is not None else None
    if layout is not None and fid is not None and layout.index.entries[fid].merged:
        fid = None
    _, held = _held(place)
    rows: _Puts = {}
    if any(rel == pre_split.MATRIX or pre_split.is_report(rel) for rel in files) or (
        fid is not None and any(pre_split.is_fragment(_root(rel)) for rel in files)
    ):
        files, rows = _settled(place, layout, fid, branch, base, files, product, held, store, emit)
    found = _sort(layout, fid, files, base, product, held, store)
    when = int(time.time())

    def made(puts: _Puts) -> str | None:
        new = {path: entry for path, entry in puts.items() if held.get(path) != entry[1]}
        if not new:
            return None
        root, _ = _held(place)
        sha = commit_steps(store, [Step(when, message, dict(new))], root, place.at,
                           place.tip or None)  # fmt: skip
        store.write()
        return sha

    puts: _Puts = {}
    if layout is not None and fid is not None:
        puts = _own(layout, fid, found.mine, change, store)
        if found.formerly:
            puts |= _more_formerly(layout, RepoFormerly(paths=found.formerly), store)
    elif found.mine or found.aside or change is not None:
        puts = _new(place, branch, base, found.mine, change, store, layout)
        _refuse_taken(place, sorted(p for p in puts.keys() & held.keys() if p != _FORMERLY))
    puts |= found.shared | rows
    sha = made(puts)
    if fid is None and sha is not None and (found.mine or found.aside or change is not None):
        fid = _reading(place, sha, product).feature_of_branch(branch)
        if fid is None:
            raise MoveError(
                f"{_REFUSED} fr cannot make a feature that {forms.plain(branch)} has: fr gives "
                "none to a branch of that name. Do the work on a branch of another name (`git "
                "switch -c feat/<name>`); nothing was written"
            )
    kept: dict[str, str] = {}
    if found.aside:
        assert fid is not None  # noqa: S101 — either it had one, or one was made
        top = "/".join((paths.FEATURES_DIR, fid[:7], fid[8:]))
        for rel in found.aside:
            mode, data = files[rel]
            kept[rel] = f"{top}/evidence/{CHANGED}/{_root(rel).removeprefix('docs/')}"
            puts[kept[rel]] = mode, store.add("blob", data)
        sha = made(puts)
    if sha is None:
        return None
    _as_before(layout, _reading(place, sha, product), branch, fid, product)
    _git(place.repo, "cat-file", "-e", sha)
    for rel, where in kept.items():
        whose, there = found.aside[rel]
        emit(_told(rel, whose, there, where))
    return sha


def _reading(place: Place, commit: str, product: Path) -> CleanLayout:
    copy = unconverted._copy(place.repo, commit, place.base, commit)
    return clean_over(copy, place.placement, product=product)


def _settled(
    place: Place, layout: CleanLayout | None, fid: str | None, branch: str, base: str | None,
    files: Mapping[str, File], product: Path, held: Mapping[str, str], store: Store,
    emit: Callable[[str], None],
) -> tuple[dict[str, File], _Puts]:  # fmt: skip
    """*files* with no form from before the acceptance split (`fr.placement.pre_split`), and what
    goes straight to the feature *fid* when the branch has one there already."""
    from fr.acceptance.model import AcceptanceError
    from fr.placement import move_check

    where: str | None = None
    if layout is not None and fid is not None:
        where = layout.name_of(layout.path(pre_split.KIND, fid, feature=fid))

    def mine(rel: str) -> bool:
        if layout is None:
            return True
        if where is None:
            return _holder(layout, rel)[0] == ""
        try:
            return layout.name_of(layout.emitted(_live(rel), feature=fid)) == where
        except SettingsError:
            return False  # `_own` refuses it, by name

    def newer(rel: str) -> bool:
        """Whether the branch wrote its text on top of the very text that is there: every commit
        that brought the one goes on from a commit that brought the other. An older text that a
        merge brings back does not."""
        there, now = held.get(where or ""), store.add("blob", files[rel][1])
        if base is None or there is None:
            return False
        said = _git(product, "log", "--format=%x01%H", "--raw", "--no-abbrev", "--no-renames",
                    "-m", f"{base}..HEAD", "--", f":(literal){rel}")  # fmt: skip
        brought: dict[str, set[str]] = {}
        for block in said.decode("utf-8", "replace").split("\x01")[1:]:
            sha, *lines = block.split("\n")
            for line in lines:
                if line.startswith(":"):
                    brought.setdefault(line.split()[3], set()).add(sha.strip())
        return now in brought and all(
            any(old != new and _ok(product, "merge-base", "--is-ancestor", old, new)
                for old in brought.get(there, ()))
            for new in brought[now]
        )  # fmt: skip

    own = sorted(rel for rel in files if pre_split.is_fragment(_root(rel)) and mine(rel))
    at = {
        path: blob
        for path, blob in held.items()
        if (path.startswith(f"{paths.FEATURES_DIR}/") and path.count("/") == 3  # noqa: PLR2004
            and path.endswith("/acceptance.yaml")) or path == f"{_REPO}/{LEGACY_FILE}"
    }  # fmt: skip
    data = _blobs(place.repo, list(at.values()))
    old = _files(product, base, keep={pre_split.MATRIX}.__contains__) if base else {}
    asked = pre_split.MATRIX in files  # for a fragment alone, neither the fold nor a name is
    try:
        known = move_check._rows(product, layout) if layout is not None and asked else None
    except AcceptanceError as e:
        raise MoveError(
            f"{_REFUSED} the merged acceptance rows cannot be read: {e}; nothing was written"
        ) from e
    done = pre_split.settle(
        files,
        product=product,
        before=old[pre_split.MATRIX][1] if pre_split.MATRIX in old else None,
        known=known,
        own=own,
        newer=newer,
        feature=fid[8:]
        if fid is not None
        else _fragment_name(files, branch, mine)
        if asked and not own
        else "",
        where=where,
        held={path: data[blob].decode("utf-8", "replace") for path, blob in at.items()},
    )
    for line in done.told:
        emit(line)
    if done.fragment is None or where is None:
        return done.files, {}
    return done.files, {where: (_FILE, store.add("blob", done.fragment.encode()))}


def _fragment_name(files: Mapping[str, File], branch: str, mine: Callable[[str], bool]) -> str:
    """What the branch's new fragment is called: for the spec the branch brings, else for the
    branch. Never for a spec that only a row names, which may be another feature's."""
    specs = sorted(
        found[1].removesuffix("-design")
        for rel in files
        if (found := id_of_rel(_live(rel))) is not None and found[0] == "spec"
    )
    for name in (*specs, name_of_branch(branch)):
        if mine(repo_rel(pre_split.KIND, name)):
            return name
    raise MoveError(
        f"{_REFUSED} every name fr could give this branch's acceptance rows is another "
        "feature's. Do the work on a branch of another name; nothing was written"
    )


def _root(rel: str) -> str:
    return paths.from_old_root(rel) or rel


def _live(rel: str) -> str:
    """The path that names *rel* to the layout: below today's root, and of a file that went to
    the archive the one that it had before."""
    return move_paths.live_path(_root(rel))


# --- whose a file is ----------------------------------------------------------------------------


def _holder(layout: CleanLayout, rel: str) -> tuple[str, str]:
    """(whose the product's file *rel* is on the placement branch, where it is there): a feature's
    id, `repo` or `epics` for what belongs to no feature, "?" when more than one has the name,
    and nothing when nobody has."""
    try:
        where = layout.name_of(layout.emitted(_live(rel)))
    except AmbiguousIdError:
        return "?", ""
    except SettingsError:
        where = shared_place(rel) or ""
    top = where.partition("/")[0]
    if top in (_REPO, paths.EPIC_ROOT_DIR):
        return top, where
    home = layout.home_of(where)
    known = home is not None and home.feature in layout.index.entries
    return (home.feature, where) if home is not None and known else ("", "")


def _sort(
    layout: CleanLayout | None, fid: str | None, files: Mapping[str, File], base: str | None,
    product: Path, held: Mapping[str, str], store: Store,
) -> _Sorted:  # fmt: skip
    """Whose each of *files* is. The legacy rows are read as they stood when they came, and from
    then on their amendments alone: a row that a branch put there would count for nobody, so
    what it made of them is kept aside."""
    out = _Sorted()
    parted = {_live(p): blob for p, (_, blob) in (_tree(product, base) if base else {}).items()}
    for rel, (mode, data) in files.items():
        whose, where = _holder(layout, rel) if layout is not None else ("", "")
        there, blob = held.get(where), store.add("blob", data)
        if whose in ("", fid):
            out.mine[rel] = mode, data
        elif whose == paths.EPIC_ROOT_DIR and there is None:
            out.shared[where] = mode, blob
        elif whose == _REPO and there is None and fid is None:
            out.mine[rel] = mode, data  # the join gives it its place, and keeps its old path
        elif whose == _REPO and there is None:
            out.shared[where] = mode, blob
            if not where.endswith(f"/{LEGACY_FILE}"):
                out.formerly[_root(rel)] = where.removeprefix(f"{_REPO}/")
        elif there == blob:
            continue
        elif whose not in (_REPO, paths.EPIC_ROOT_DIR):
            out.aside[rel] = whose, where
        elif there == parted.get(_live(rel)) and not where.endswith(f"/{LEGACY_FILE}"):
            out.shared[where] = mode, blob
        else:
            out.aside[rel] = whose, where
    return out


def _told(rel: str, whose: str, there: str, where: str) -> str:
    rel, there, where = (forms.plain(t) for t in (rel, there, where))
    if whose in (_REPO, paths.EPIC_ROOT_DIR):
        return (
            f"{rel}: the placement branch has other content, at {there}, which stays as it is. "
            f"This branch's is kept at {where}: put what is missing into {there}"
            + (
                " with `fr acceptance amend`, and a new row into this branch's feature with "
                "`fr acceptance add`"
                if there.endswith(f"/{LEGACY_FILE}")
                else ""
            )
        )
    owner = "another feature" if whose == "?" else f"the feature {forms.plain(whose)}"
    return (
        f"{rel}: it is a file of {owner}, which stays as it is. What this branch made of it is "
        f"kept at {where}, and nothing reads it there: record what must count with fr's own "
        "commands (`fr journal add`, `fr acceptance amend`)"
    )


# --- what is true of the commit -----------------------------------------------------------------


def _as_before(
    was: CleanLayout | None, now: CleanLayout, branch: str, fid: str | None, product: Path
) -> None:
    """Refuse the layout *now* when the branch has another feature than *fid*, when a name that
    found something in *was* finds another thing, or when a row of *was* is another."""
    wrong: list[str] = []
    if fid is not None and (has := now.feature_of_branch(branch)) != fid:
        wrong.append(f"the branch would have the feature {has}, not {fid}")
    if was is not None:
        names, after = was.index.names(), now.index.names()
        wrong += [f"the {kind} name {name} would no longer mean what it means"
                  for (kind, name), who in names.items()
                  if after.get((kind, name)) != who]  # fmt: skip
        known = {p for each in was.problems().values() for p in each}
        wrong += [p for each in now.problems().values() for p in each if p not in known]
        if not wrong:
            wrong += _other_rows(was, now, product)
    if wrong:
        more = f"; and {len(wrong) - 3} more" if len(wrong) > 3 else ""  # noqa: PLR2004
        raise MoveError(
            f"{_REFUSED} what it would write changes what is there: "
            f"{'; '.join(forms.plain(w) for w in wrong[:3])}{more}. This is a defect of fr: "
            "report it with this text; nothing was written"
        )


def _other_rows(was: CleanLayout, now: CleanLayout, product: Path) -> list[str]:
    from fr.placement import move_check

    out = move_check.Report()
    with one_reading():
        move_check._same_rows(
            move_check._rows(product, was), move_check._rows(product, now), out, whole=False
        )
    return out.problems


def _refuse_taken(place: Place, taken: list[str]) -> None:
    """A new feature changes no file that is there: what merged is written once."""
    if taken:
        raise MoveError(
            f"{_REFUSED} {forms.few(taken)} is on {place.name} already, with other content, and "
            "no old path of this repository names it. Give this branch's file another name, then "
            "run this command again; nothing was written"
        )


def _own(
    layout: CleanLayout, fid: str, files: Mapping[str, File], change: bytes | None, store: Store
) -> _Puts:
    out: _Puts = {}
    nowhere: list[str] = []
    for rel, (mode, data) in files.items():
        try:
            out[layout.name_of(layout.emitted(_live(rel), feature=fid))] = (
                mode,
                store.add("blob", data),
            )
        except SettingsError as e:
            kind, name, _ = classify(_live(rel)) or ("", "", "")
            if kind != "evidence":
                nowhere.append(f"{rel} ({e})")
                continue
            where = layout.name_of(layout.path(kind, name, feature=fid))
            out[where] = mode, store.add("blob", data)
    if nowhere:
        raise MoveError(
            f"{_REFUSED} this branch has the feature "
            f"{forms.plain(fid)} on the placement branch already, and "
            f"{'; '.join(forms.plain(n) for n in nowhere[:3])} has no name there. Write it with "
            "fr's own commands, which give it one, and take it out of this branch; nothing was "
            "written"
        )
    if change is not None:
        where = layout.name_of(layout.path("change", fid))
        out[where] = _FILE, store.add("blob", change)
    return out


def _new(
    place: Place,
    branch: str,
    base: str | None,
    files: Mapping[str, File],
    change: bytes | None,
    store: Store,
    layout: CleanLayout | None,
) -> _Puts:
    old = paths.checked_feature_id(branch)
    now = int(time.time())
    asked = dict(files)
    if change is not None:
        asked[repo_rel("change", old)] = _FILE, change
    at = f"{paths.FEATURES_DIR}/{old}"
    directory = OldDirectory(
        id=old, branch=branch, base=base, heads=(), records=(), merged=None, frozen_at=None,
        frozen={}, born=now,
    )  # fmt: skip
    held = [
        OldFile(f"{at}/{rel}", (Version(now, store.add("blob", data)),),
                _of_branch(rel, data.decode("utf-8", "surrogateescape"), branch))
        for rel, (_, data) in sorted(asked.items())
    ]  # fmt: skip
    try:
        # the names that are there are taken, and nothing more
        names = [Pin(pin.id, (), frozenset()) for pin in _pins(place)]
        joined = join(OldTree((directory,), tuple(held), None), names)
    except JoinError as e:
        said = "; ".join(forms.plain(r.replace(f"{at}/", "")) for r in e.reasons)
        raise MoveError(
            f"{_REFUSED} a file has no place on the placement branch: {said}; nothing was written"
        ) from e
    modes = {f"{at}/{rel}": mode for rel, (mode, _) in asked.items()}
    out: _Puts = {}
    for step in Chain(SimpleNamespace(repo=place.repo, modes=modes), store, joined).steps():
        for path, entry in step.puts.items():
            if entry is None:
                out.pop(path, None)
            else:
                out[path] = entry
    if _FORMERLY in out and layout is not None:
        out |= _more_formerly(layout, joined.formerly, store)
    return out


def _more_formerly(layout: CleanLayout, new: RepoFormerly, store: Store) -> _Puts:
    """`repo/formerly.yaml` with what *new* adds: what it says already stays as it is."""
    if layout.index.repo_problems:
        raise MoveError(
            f"{_REFUSED} {forms.plain('; '.join(layout.index.repo_problems))}. Put that file right "
            "on the placement branch, then run this command again; nothing was written"
        )
    had = layout.index.repo_formerly or RepoFormerly()
    made = RepoFormerly(
        features=list(dict.fromkeys((*had.features, *new.features))),
        paths=dict(sorted({**new.paths, **had.paths}.items())),
        acceptance_merged=had.acceptance_merged or new.acceptance_merged,
        merge_records=had.merge_records,
    )
    return {_FORMERLY: (_FILE, store.add("blob", render_repo_formerly(made).encode()))}


def _of_branch(rel: str, text: str, branch: str) -> str:
    """The text of *rel* as the join is to read it: a cursor names the workspace's branch, for
    its own may say `main` or `fr` (#1994). The file keeps what it says."""
    if (found := id_of_rel(rel)) is None or found[0] != "run":
        return text
    try:
        cursor = read_old(text)
    except ValueError:
        return text  # the join says so
    return yaml.safe_dump({**cursor, "branch": branch}) if isinstance(cursor, dict) else text


__all__ = ["into"]

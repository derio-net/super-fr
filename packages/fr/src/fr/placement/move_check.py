"""Whether the copy a move made says what its source says (spec 2026-12-12-fr-branch-layout
R22): asked before anything is published or switched, through the layouts every reader asks, and
by other code than made the copy.

- `of_repo`: a copy of the product's artifacts. Every file of the copied commit, as git lists it,
  is at the place where its old path is found, with its content; nothing else is there but what
  fr keeps itself; each feature merged at a commit of the default branch that touched its files,
  and froze there, and has the branch its runs name; the acceptance rows, what they wait for and
  what `fr validate artifacts` says are the same.
- `of_features`: features carried from one placement branch to another. Each directory, what
  merged, what froze at each merge and the rows are the same.
- `to_product`: the way back. Every file that the product gets is the one its path finds on the
  placement branch, and the rows and the validation are the same.

A difference is a line that names it. What differs on purpose is told (`Report.told`).

Pure of the CLI: no `typer`, no console. It writes nothing but temporary directories.
"""

from __future__ import annotations

import re
import tempfile
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final

from fr.artifacts import paths
from fr.artifacts.clean_index import AFTER, FORMERLY_FILE, MERGED_FILE, REPO_DIR, one_reading
from fr.artifacts.clean_layout import CleanLayout, clean_over
from fr.artifacts.layout import FEATURE_FILE, repo_rel
from fr.placement import forms, move_paths, unconverted
from fr.placement.convert_check import _difference, _judged
from fr.placement.join import read_old
from fr.placement.move_git import MoveError, _blobs, _git, _tree, foreign, inside
from fr.settings import SettingsError

if TYPE_CHECKING:
    from fr.acceptance.fold import Effective
    from fr.placement.move_write import Place

_KEPT_BY_FR: Final = re.compile(
    rf"{paths.FEATURES_DIR}/[^/]+/[^/]+/(?:{re.escape(FEATURE_FILE)}|{AFTER}/{re.escape(MERGED_FILE)})"
    rf"|{REPO_DIR}/{re.escape(FORMERLY_FILE.rpartition('/')[2])}"
    rf"|{paths.EPIC_ROOT_DIR}/[^/]+/closed\.yaml|{re.escape(paths.README_FILE)}"
)
_TOLD: Final = 5


@dataclass
class Report:
    files: int = 0
    told: list[str] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)

    def settle(self) -> Report:
        if self.problems:
            first = "; ".join(forms.plain(p) for p in self.problems[:_TOLD])
            more = len(self.problems) - _TOLD
            raise MoveError(
                f"fr placement move: verify refused: the copy does not say what the source says, "
                f"in {len(self.problems)} thing(s): {first}{f'; and {more} more' * (more > 0)}. "
                "Nothing was switched"
            )
        return self


def _side(place: Place, commit: str, product: Path) -> CleanLayout:
    copy = unconverted._copy(place.repo, commit, place.base, commit)
    return clean_over(copy, place.placement, product=product)


def _below(place: Place, commit: str) -> dict[str, tuple[str, str]]:
    prefix = place.at("")
    tree = _tree(place.repo, commit, prefix) if commit else {}
    return {p.removeprefix(prefix): v for p, v in tree.items() if p.startswith(prefix)}


def of_repo(
    product: Path, commit: str, migrated: Mapping[str, bytes], place: Place, sha: str, parent: str
) -> Report:
    """The copy *sha* of the product's artifacts at *commit*, on the place's branch as it was at
    *parent*. *migrated* is the content a file was given where it was of an older version."""
    out = Report()
    layout = _side(place, sha, product)
    now, before = _below(place, sha), _below(place, parent)
    new = {p for p in now if p not in before}
    out.problems += [str(p) for each in layout.problems().values() for p in each]
    with one_reading():
        live = _live(product, commit)
        _kept_empty(product, commit, out)
        came = _files_of(product, live, migrated, place, layout, now, out)
        for path in sorted(new - came.keys()):
            if not _KEPT_BY_FR.fullmatch(path):
                out.problems.append(f"{path}: no file of the source explains it")
        _archived_epics(product, commit, new, out)
        mine = {fid for fid in layout.index.entries
                if f"{layout.name_of(layout.place(fid))}/{FEATURE_FILE}" in new}  # fmt: skip
        _merged(product, commit, layout, mine, came, live, out)
        _branches(product, layout, mine, came, migrated, out)
        _same_rows(_product_rows(product, commit), _rows(product, layout), out, whole=not before)
        laid = {rel: migrated[rel] for rel in live if rel in migrated}
        _valid(layout, {p: r for p, r in came.items() if p in new}, _issues(laid), out, product)
    return out.settle()


def _live(product: Path, commit: str) -> dict[str, tuple[str, str, str]]:
    """Live path -> (the product's path, mode, blob) of every artifact at *commit*."""
    out: dict[str, tuple[str, str, str]] = {}
    for path, (mode, blob) in _tree(product, commit).items():
        if not foreign(path) and path.rpartition("/")[2] != ".gitkeep":
            out[move_paths.live_path(paths.from_old_root(path) or path)] = path, mode, blob
    return out


def _kept_empty(product: Path, commit: str, out: Report) -> None:
    rels = sorted(p for p in _tree(product, commit)
                  if not foreign(p) and p.rpartition("/")[2] == ".gitkeep")  # fmt: skip
    if rels:
        out.told.append(
            f"not carried: {forms.few(rels)}, which only keeps a directory in git; a move back to "
            "the repo placement does not bring it back"
        )


def _files_of(
    product: Path,
    live: Mapping[str, tuple[str, str, str]],
    migrated: Mapping[str, bytes],
    place: Place,
    layout: CleanLayout,
    now: Mapping[str, tuple[str, str]],
    out: Report,
) -> dict[str, str]:
    """Each place of the copy -> the live path whose file it has."""
    came: dict[str, str] = {}
    other: dict[str, str] = {}
    for rel in sorted({*live, *migrated}):
        source = live[rel][0] if rel in live else rel
        if rel not in migrated:
            if not rel.endswith(".gitkeep"):
                out.told.append(f"{source}: a migration of this fr takes it away")
            continue
        if rel.endswith(".gitkeep"):
            continue
        try:
            there = layout.name_of(layout.emitted(rel))
        except SettingsError as e:
            out.problems.append(f"{source}: its path finds nothing: {e}")
            continue
        if there not in now:
            out.problems.append(f"{source}: its path finds {there}, and no file is there")
            continue
        if there in came:
            out.problems.append(f"{source}: {there} is the place of {came[there]} too")
        came[there] = rel
        if rel in live and live[rel][1] != now[there][0]:  # a migration changes no mode
            out.problems.append(f"{source}: its mode is another at {there}")
        if rel not in live or live[rel][2] != now[there][1]:
            other[there] = rel
    held = _blobs(place.repo, [now[p][1] for p in other])
    for there, rel in other.items():
        if held[now[there][1]] != migrated[rel]:
            out.problems.append(f"{live[rel][0] if rel in live else rel}: its content is another "
                                f"at {there}")  # fmt: skip
    out.files = len(came)
    return came


def _archived_epics(product: Path, commit: str, new: Iterable[str], out: Report) -> None:
    folder = f"{repo_rel('epic-archived')}/"
    was = {
        (paths.from_old_root(p) or p).removeprefix(folder).removesuffix(".md")
        for p in _tree(product, commit)
        if (paths.from_old_root(p) or p).startswith(folder) and p.endswith(".md")
    }
    top = f"{paths.EPIC_ROOT_DIR}/"
    now = {p.removeprefix(top).split("/")[0] for p in new
           if p.startswith(top) and p.endswith("/closed.yaml")}  # fmt: skip
    for name in sorted(was ^ now):
        what = "no closed record" if name in was else "it was not closed"
        out.problems.append(f"the epic {name}: {what}")


def _merged(
    product: Path,
    commit: str,
    layout: CleanLayout,
    mine: set[str],
    came: Mapping[str, str],
    live: Mapping[str, tuple[str, str, str]],
    out: Report,
) -> None:
    """Each feature merged at a commit that brought one of its files, with the files it has."""
    from fr.placement.frozen import changed
    from fr.placement.merged import merged_features

    touched: dict[str, set[str]] = {}
    said = _git(product, "log", "--first-parent", "-m", "--format=%x01%H", "--name-only", "-z",
                "--no-renames", commit).decode("utf-8", "surrogateescape")  # fmt: skip
    for block in said.split("\x01")[1:]:
        sha, _, names = block.partition("\0")
        for name in names.replace("\n", "").split("\0"):
            # by its name of today: what merged before the root was renamed had the old one
            touched.setdefault(paths.from_old_root(name) or name, set()).add(sha.strip())
    files: dict[str, list[str]] = {}
    for there, rel in came.items():
        home = layout.home_of(there)
        if home is not None and home.feature and rel in live:
            files.setdefault(home.feature, []).append(live[rel][0])
    view = merged_features(layout, product)
    for fid in sorted(mine):
        found = view.get(fid)
        if found is None:
            _open(layout, fid, out)
            continue
        closed = move_paths.closed_out(paths.from_old_root(p) or p for p in files.get(fid, ()))
        if f"{AFTER}/{MERGED_FILE}" not in layout.index.files_of(layout.index.entries[fid]):
            out.problems.append(f"{fid}: it has no merge record")
        elif found.cached != closed:
            owed = "owes no close-out any more" if found.cached else "owes a close-out again"
            out.problems.append(f"{fid}: it {owed}")
        if not any(found.sha in touched.get(p, ()) for p in files.get(fid, ())):
            out.problems.append(f"{fid}: it merged at {found.sha[:12]}, which changed none of its "
                                "files")  # fmt: skip
    for fid, (other, _) in changed(layout, product).items():
        if fid in mine:
            out.problems.append(f"{fid}: {', '.join(other)}: not as at its merge")


def _branches(
    product: Path,
    layout: CleanLayout,
    mine: set[str],
    came: Mapping[str, str],
    files: Mapping[str, bytes],
    out: Report,
) -> None:
    """Each feature's `branch` is the one that the cursors of its runs name in the source: whose
    pull request carries its rows, and which checkout has it, is told by that alone. A cursor
    that names the default branch or `fr` names none (#1994), nor does one whose name gives no
    feature a name. A feature with no run of its own may have a branch that a run of another
    names: what that branch built for another spec is a feature apart (a name used again)."""
    from fr.artifacts import clean_names
    from fr.placement.join import DEFAULT_BRANCHES
    from fr.placement.merged import default_ref

    ref, _ = default_ref(product)
    nobody = DEFAULT_BRANCHES | {(ref or "").removeprefix("refs/remotes/origin/")}
    named: dict[str, set[str]] = {}
    for there, rel in came.items():
        home, kind = layout.home_of(there), layout.id_of(there)
        if home is None or kind is None or kind[0] != "run" or not there.endswith("/run.yaml"):
            continue
        cursor = read_old(files[rel].decode("utf-8", "replace"))
        branch = cursor.get("branch") if isinstance(cursor, dict) else None
        branch = branch.strip() if isinstance(branch, str) else ""
        if not branch or branch in nobody or paths.unsafe_branch(branch) is not None:
            continue
        try:
            clean_names.name_of_branch(branch)
        except clean_names.NamingError:
            continue
        named.setdefault(home.feature, set()).add(branch)
    every = {branch for each in named.values() for branch in each}
    for fid in sorted(mine):
        file = layout.index.entries[fid].file
        if file is None:
            continue  # a problem of its own
        runs = named.get(fid, set())
        if runs and runs != {file.branch}:
            has = f"its branch is {file.branch}" if file.branch else "it has no branch"
            out.problems.append(f"{fid}: {has}, and its run names {', '.join(sorted(runs))}")
        elif not runs and file.branch and file.branch not in every:
            out.problems.append(
                f"{fid}: its branch is {file.branch}, and no run of the source names it"
            )


_WORKED: Final = re.compile(r"state: *['\"]?[xX~/-]|^state: *['\"]?(?:done|complete)", re.M)


def _open(layout: CleanLayout, fid: str, out: Report) -> None:
    """A feature that is not merged now: a spec nobody started, judged by its files alone."""
    entry = layout.index.entries[fid]
    files = layout.index.files_of(entry)
    why = ""
    if entry.file is None or entry.file.branch or entry.file.base or entry.file.heads:
        why = "it names a branch or a commit"
    elif f"{AFTER}/{MERGED_FILE}" in files:
        why = "it has a merge record"
    elif worked := [f for f in files if f.startswith(("runs/", "debug/"))]:
        why = f"somebody worked on it ({worked[0]})"
    else:
        folder = layout.place(fid)
        done = [f for f in files if f.startswith("plans/") and f.endswith(".yaml")
                and _WORKED.search((folder / f).read_text("utf-8", "replace"))]  # fmt: skip
        why = f"somebody worked on it ({done[0]})" if done else ""
    if why:
        out.problems.append(f"{fid}: it is not merged, and {why}")
    else:
        out.told.append(
            f"nobody started it, so it gets no branch and has not merged: {fid} (the first "
            "branch that takes it starts it; its acceptance rows stay merged)"
        )


# --- the rows and the validation ----------------------------------------------------------------


def _product_rows(product: Path, commit: str) -> Effective:
    from fr.acceptance.fold import clear_fold_cache, fold

    clear_fold_cache()
    return fold(product, ref=commit, include_pending=False)


def _rows(product: Path, layout: CleanLayout) -> Effective:
    from fr.acceptance.fold import clear_fold_cache, fold_of_space

    clear_fold_cache()
    return fold_of_space(product, layout)


def _same_rows(old: Effective, new: Effective, out: Report, *, whole: bool) -> None:
    """The rows of *old* are in *new* as they were; with *whole*, and no other is. Compared of
    each row, live or retired: all that it says, its revision, the feature that owns it,
    whether it is contested, and what one more gate would make of it (`Effective.awaiting`).

    Not compared here, for nothing else feeds them: the notices; the branch's own pending
    amendments, for neither side has any; and what `fr debt` and a gate say. Those are read out
    of these rows, of the owed entries of the journals, of the specs, the plans and the cursors,
    all of which `_files_of` finds by their old names with the bytes they had, and of where each
    feature merged and whose branch it is, which `_merged` and `_branches` judge. One line of the
    debt differs by design: a plan to archive, for a feature on a placement branch is closed out
    and archives nothing."""

    def said(eff: Effective) -> dict[str, dict[str, Any]]:
        return {
            "row": {r.id: r.model_dump() for r in eff.matrix.rows},
            "retired row": {r.id: r.model_dump() for r in eff.retired},
            "revision of row": dict(eff.revisions),
            "owner of row": dict(eff.owners),
            "contested row": dict.fromkeys(eff.contested, True),
            "what would change row": {
                rid: sorted(((a.needs, a.row.model_dump()) for a in each), key=str)
                for rid, each in eff.awaiting.items()
            },
        }

    was, now = said(old), said(new)
    asked = {rid for each in was.values() for rid in each}
    for what, rows in was.items():
        there = now[what]
        for rid in sorted(rows.keys() | there.keys()):
            if rid not in asked and not whole:
                continue  # another feature's, that the branch had before
            if rid not in there:
                out.problems.append(f"{what} {rid}: the copy has none")
            elif rid not in rows:
                out.problems.append(f"{what} {rid}: the source has none")
            elif rows[rid] != there[rid]:
                out.problems.append(f"{what} {rid}: {_difference(rows[rid], there[rid])}")


def _issues(files: Mapping[str, bytes]) -> dict[str, set[str]]:
    """What `fr validate artifacts` says of each of *files*, laid out at its path in a product."""
    from fr.artifacts.validate import validate_repo

    out: dict[str, set[str]] = {}
    with tempfile.TemporaryDirectory(prefix="fr-move-check-") as tmp:
        top = Path(tmp).resolve()
        for rel, data in files.items():
            to = inside(top, rel)
            to.parent.mkdir(parents=True, exist_ok=True)
            to.write_bytes(data)
        for issue in validate_repo(top).issues:
            path = Path(issue.path)
            rel = path.relative_to(top).as_posix() if path.is_relative_to(top) else str(path)
            out.setdefault(rel, set()).add(_bare(issue.message, top, rel))
    return out


def _bare(message: str, top: Path, rel: str) -> str:
    """*message* without where the file it speaks of is."""
    for said in (f"{top / rel}", f"{top}/", rel):
        message = message.replace(said, "")
    return message


def _valid(
    layout: CleanLayout,
    came: Mapping[str, str],
    was: Mapping[str, set[str]],
    out: Report,
    product: Path,
) -> None:
    """No content changed, so a file fails nothing now that it did not at its old place. One
    that nothing looked at there (a note of `debugging/`) may have an older stamp that a
    migration moves: a reader does that in memory, as it does for every merged feature."""
    from fr.artifacts.validate import STALE_MIGRATABLE, Migratable
    from fr.placement.join import classify

    top = layout.root.resolve()
    for there, rel in sorted(came.items()):
        unseen = (classify(rel) or ("",))[0] == "note"
        tries = Migratable(product, alone=True) if unseen else None
        for message in _judged(layout, layout.root, there, tries) or ():
            if unseen and message.startswith(STALE_MIGRATABLE):
                continue
            if _bare(message, top, there) not in was.get(rel, ()):
                out.problems.append(f"{there}: {message}")
    for stray in layout.stray_files():
        out.problems.append(f"{stray}: it is no file of a feature")


# --- from one placement branch to another --------------------------------------------------------


def of_features(
    product: Path, source: Place, tip: str, place: Place, sha: str, tops: Iterable[str],
    parent: str, *, once: bool = False,
) -> Report:  # fmt: skip
    """The directories *tops* of the branch *source* at *tip*, in the copy *sha*, which was built
    on *parent*. *once*: the copy says what they are now and nothing of what they were, so no
    commit of it holds a file that *tip* does not."""
    from fr.placement.merged import merged_features

    out = Report()
    old, new = _below(source, tip), _below(place, sha)
    tops = list(tops)
    for top in tops:
        was, now = ({p: v for p, v in side.items() if p.startswith(f"{top}/")}
                    for side in (old, new))  # fmt: skip
        out.files += len(was)
        for path in sorted(was.keys() | now.keys()):
            if was.get(path) != now.get(path):
                out.problems.append(f"{path}: it is not the same in both")
    if once:
        _only_now(source, tip, place, sha, parent, out)
    left, right = _side(source, tip, product), _side(place, sha, product)
    with one_reading():
        views = [merged_features(side, product) for side in (left, right)]
        mine = [fid for fid in left.index.entries if left.name_of(left.place(fid)) in tops]
        spec = [side.frozen_commits([f for f in view.features if f.feature in mine], "spec")
                for side, view in zip((left, right), views, strict=True)]  # fmt: skip
        for fid in mine:
            was_at, now_at = (view.get(fid) for view in views)
            if (was_at and was_at.sha) != (now_at and now_at.sha):
                out.problems.append(f"{fid}: it did not merge at the same commit")
            elif was_at is not None:
                top = left.name_of(left.place(fid))
                held = []
                for where, found in zip((source, place), spec, strict=True):
                    at = found[fid][0]
                    held.append({p: v for p, v in _below(where, at).items()
                                 if p.startswith(f"{top}/") and not (
                                     once and p.startswith(f"{top}/{AFTER}/"))
                                 } if at else None)  # fmt: skip
                if held[0] != held[1]:
                    out.problems.append(f"{fid}: it did not freeze with the same files")
        if views[0].features:
            others = len(right.index.entries) > len(mine)
            _same_rows(_rows(product, left), _rows(product, right), out, whole=not others)
    return out.settle()


def _only_now(source: Place, tip: str, place: Place, sha: str, parent: str, out: Report) -> None:
    """Every commit that would be pushed holds only what the destination had, and the files of
    *tip* at their places."""
    now = _below(source, tip)
    had = _tree(place.repo, parent) if parent else {}
    prefix = place.at("")
    made = _git(place.repo, "rev-list", sha, *([f"^{parent}"] if parent else [])).decode().split()
    for commit in made:
        for path, entry in _tree(place.repo, commit).items():
            rel = path.removeprefix(prefix)
            if entry not in (had.get(path), now.get(rel)) and rel != paths.README_FILE:
                out.problems.append(
                    f"{rel}: the commit {commit[:12]} holds it as it is not now, an earlier "
                    "version that would be published"
                )


# --- back into the product ------------------------------------------------------------------------


def to_product(
    product: Path, commit: str, carried: Iterable[str], layout: CleanLayout, repo: Path, onto: str
) -> Report:
    """The files *carried* that the commit *commit* of the product has from the placement branch
    that *layout* reads, each as it was when its feature merged; and nothing else that the
    product's branch *onto* does not have."""
    from fr.placement.merged import merged_features

    out = Report()
    tree = _tree(product, commit)
    carried = set(carried)
    parted = _git(product, "merge-base", commit, onto, check=False).decode().strip()
    had, now = (_tree(product, at) if at else {} for at in (parted, onto))
    out.problems += [
        f"{path}: no feature has it, and the copy changes it"
        for path in sorted((tree.keys() | had.keys()) - carried)
        if tree.get(path) not in (had.get(path), now.get(path))
    ]
    with one_reading():
        view = merged_features(layout, product)
        at: dict[str, str] = {}
        for kind in ("spec", "acceptance-fragment"):
            asked = layout.rows_merged(view).features if kind != "spec" else view.features
            for fid, (sha, _) in layout.frozen_commits(asked, kind).items():
                if sha is not None:
                    at[f"{fid}\0{kind == 'spec'}"] = sha
        _, tip, _ = layout._commit()
        places: dict[str, str] = {}
        for rel in sorted(carried):
            if rel not in tree:
                out.problems.append(f"{rel}: the copy does not have it")
                continue
            try:
                places[rel] = layout.name_of(layout.emitted(rel))
            except SettingsError as e:
                out.problems.append(f"{rel}: its path finds nothing on the branch: {e}")
        seen: set[str] = set()
        trees: dict[str, dict[str, tuple[str, str]]] = {}
        for rel, there in places.items():
            home = layout.home_of(there)
            fid = home.feature if home is not None else ""
            rows = there.endswith("/acceptance.yaml")
            when = at.get(f"{fid}\0{not rows}") or at.get(f"{fid}\0True") or tip
            held = trees.setdefault(when, _tree(repo, when)).get(there)
            seen.add(there)
            if held != tree[rel]:
                out.problems.append(f"{rel}: it is not as {there} was at {when[:12]}")
        out.files = len(places)
        homes = [layout.home_of(there) for there in seen]
        kept = {home.feature for home in homes if home is not None and home.feature}
        for fid in kept:
            top = f"{layout.name_of(layout.place(fid))}/"
            when = at.get(f"{fid}\0True") or tip
            for path in trees.setdefault(when, _tree(repo, when)):
                if path.startswith(top) and path not in seen and not _KEPT_BY_FR.fullmatch(path):
                    out.problems.append(f"{path}: the product does not get it")
        _same_rows(_rows(product, layout), _product_rows(product, commit), out, whole=False)
        data = _blobs(product, [tree[r][1] for r in places])
        issues = _issues({r: data[tree[r][1]] for r in places})
        top_dir = layout.root.resolve()
        for rel, said in issues.items():
            there = places.get(rel, "")
            was = {_bare(m, top_dir, there) for m in _judged(layout, layout.root, there, None) or ()
                   } if there else set()  # fmt: skip
            out.problems += [f"{rel}: {m}" for m in sorted(said - was)]
    return out.settle()


def run_to_product(product: Path, layout: CleanLayout, fid: str) -> Report:
    """This branch's own feature *fid* of *layout*, whose files HEAD of *product* has now."""
    out = Report()
    tree = _tree(product, "HEAD")
    folder = layout.place(fid)
    with one_reading():
        kept = (FEATURE_FILE, f"{AFTER}/{MERGED_FILE}")
        wanted = {r for r in layout.index.files_of(layout.index.entries[fid]) if r not in kept}
        for rel in (p for p in tree if paths.placement_bound(p)):
            try:
                there = layout.emitted(rel, feature=fid)
            except SettingsError:
                continue  # another artifact, which the branch had
            name = there.relative_to(folder).as_posix() if there.is_relative_to(folder) else ""
            if name in wanted:
                wanted.discard(name)
                out.files += 1
                if _blobs(product, [tree[rel][1]])[tree[rel][1]] != there.read_bytes():
                    out.problems.append(f"{rel}: its content is another than {name} had")
    out.problems += [f"{name}: the product does not get it" for name in sorted(wanted)]
    return out.settle()


__all__ = ["Report", "of_features", "of_repo", "run_to_product", "to_product"]

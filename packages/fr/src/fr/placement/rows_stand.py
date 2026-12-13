"""The merge that the acceptance rows of a feature stand at, when it is not the feature's own:
`formerly.acceptance_merged` of its `feature.yaml`, and `acceptance_merged` of
`repo/formerly.yaml` for the rows that belong to no feature (spec 2026-12-12-fr-branch-layout
§E, "Rows that merged elsewhere").

Only a conversion or a move writes the value, in the commit that makes the file. So it is read
from the FIRST version of the file in the history of the branch, wherever that version is: what
anybody wrote there later is reported and not followed, for it would move the point up to which
an edited row counts as merged. The value may be later than the merge of the feature's run, and
the run may not have merged: both are what §E asks for, and neither is a fault.

Where the merge cannot be told, the rows are not gone: the feature is `untold`, with the
earliest merge that is known for it, and the fold shows its rows as owed.

What this does not do: the branch has no review, so who pushes a NEW feature with such a value,
or rewrites the history of the branch, is believed, as one who adds a gate's label by hand is.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from fr.artifacts.clean_index import FORMERLY_FILE, REPO_DIR, Entry, read_text_checked
from fr.artifacts.feature_kind import (
    FeatureFile,
    FeatureFileError,
    MergeRecordPart,
    RepoFormerly,
    parse_feature,
    parse_repo_formerly,
)
from fr.artifacts.layout import FEATURE_FILE, MERGED

if TYPE_CHECKING:
    from fr.artifacts.clean_layout import CleanLayout
    from fr.placement.merged import MergedView

KEY = "acceptance_merged"


@dataclass(frozen=True)
class _Said:
    """What one version of the file says."""

    merge: str | None = None
    records: tuple[MergeRecordPart, ...] = ()
    """The records of every old directory that was joined into the feature; empty when one of
    them left none, for then nothing says which of them the rows came from."""


def _said(file: FeatureFile | RepoFormerly | None) -> _Said:
    if isinstance(file, RepoFormerly):
        return _Said(file.acceptance_merged)
    kept = file.formerly if file is not None else None
    if kept is None:
        return _Said()
    whole = len(kept.merge_records) == len(kept.features) - 1
    return _Said(kept.acceptance_merged, tuple(kept.merge_records) if whole else ())


@dataclass
class Stand:
    """Where the rows of each feature stand."""

    merges: dict[str, str] = field(default_factory=dict)
    """Feature id (`REPO_DIR` for the legacy rows) -> the merge of the default branch. One that
    is neither here nor in `untold` has its own."""
    untold: dict[str, tuple[str, str]] = field(default_factory=dict)
    """Feature id -> (the earliest merge known for its rows, "" for none; why it cannot be told
    which they stand at)."""
    notices: list[str] = field(default_factory=list)


def stand(layout: CleanLayout, view: MergedView) -> Stand:
    """Where the rows of every feature of *layout* stand, by the branch's whole history, which
    is read once (gh#2024). `ViewUnreachable` when it cannot be read whole."""
    entries = layout.index.entries
    now = {fid: (f"{e.rel}/{FEATURE_FILE}", _said(e.file)) for fid, e in entries.items()}
    now[REPO_DIR] = (f"{REPO_DIR}/{FORMERLY_FILE}", _said(layout.index.repo_formerly))
    out = Stand()
    first = _first_versions(layout, {fid: path for fid, (path, _) in now.items()})
    for fid, (path, said) in now.items():
        key = f"{path}: `{'' if fid == REPO_DIR else 'formerly.'}{KEY}`"
        versions = first.get(fid, [said])  # what is not pushed has no history, and no frozen row
        own = view.get(fid)
        told = {v.merge for v in versions if isinstance(v, _Said)}
        merges = {*told, own.sha if own is not None else None}
        known = sorted((m for m in merges if m in view.index), key=lambda m: view.index[m or ""])
        earliest = (known[0] or "") if known else ""
        wrong = next((v for v in versions if isinstance(v, str)), None)
        if wrong is not None or len(told) > 1:
            why = wrong or "the history of the branch holds two first versions that differ"
            out.untold[fid] = earliest, f"{key} cannot be told: {why}"
            continue
        was = next(v for v in versions if isinstance(v, _Said))
        entry = entries.get(fid)
        broken = entry.problems if entry is not None and entry.file is None else ()
        if was.merge != said.merge and not broken:
            out.notices.append(
                f"{key} was changed from {_name(was.merge)} to {_name(said.merge)} after the file "
                "was first written; only a conversion or a move writes it, so the rows stand "
                "where the first version says"
            )
        if was.merge is None:
            if fid == REPO_DIR:
                out.untold[fid] = "", f"{key} names no merge, so where they stand cannot be told"
            elif own is None and entry is not None and entry.file is None:
                what = "; ".join(broken) or f"{path}: there is none"
                out.untold[fid] = "", f"whether {fid} merged cannot be told ({what})"
            elif entry is not None and (beside := _unrecorded(layout, view, entry)):
                first_of = min([*beside, *([view.index[own.sha]] if own is not None else [])])
                out.untold[fid] = (
                    list(view.index)[first_of],
                    (
                        f"{path}: a directory it was joined from merged apart from it, and neither "
                        f"`{KEY}` nor a merge record says "
                        "where; so where its rows stand cannot be told"
                    ),
                )
        elif was.merge not in view.index:
            out.untold[fid] = (
                earliest,
                (
                    f"{key} is {_name(was.merge)}, which {view.ref or 'the default branch'} "
                    "does not hold here (fetch it), so where they stand cannot be told"
                ),
            )
        elif not _agrees(was, view):
            out.untold[fid] = (
                earliest,
                (
                    f"{key} is {_name(was.merge)}, which holds no head of "
                    "`formerly.merge_records`, so where they stand cannot be told"
                ),
            )
        else:
            out.merges[fid] = was.merge
    return out


def _name(merge: str | None) -> str:
    return merge[:12] if merge else "none"


def _agrees(said: _Said, view: MergedView) -> bool:
    """Whether the merge can be the one of an old directory the feature was joined from: it is
    no older than where the directory's base and first head came to the default branch. A head
    that never did (a squash merge) says nothing."""
    at = view.index.get(said.merge or "")
    if at is None or not said.records:
        return True
    for record in said.records:
        base = view.entered.get(record.base or "", 0)
        heads = [view.entered[h] for h in record.heads if h in view.entered]
        if max(base, min(heads, default=0)) <= at:
            return True
    return False


def _unrecorded(layout: CleanLayout, view: MergedView, entry: Entry) -> list[int]:
    """Where on the default branch each directory *entry* was joined from merged, when its heads
    say that it did and none of the feature's merge records does: with such a record the
    conversion knew, and named the merge when the rows were that directory's."""
    kept = entry.file.formerly.merge_records if entry.file and entry.file.formerly else []
    came = [(r, [view.entered[h] for h in r.heads if h in view.entered]) for r in kept]
    if not any(at for _, at in came):
        return []
    records, _ = read_text_checked(layout.place(entry.id), layout.after_merge(entry.id, MERGED))
    return [min(at) for r, at in came if at and not any(h in (records or "") for h in r.heads)]


def _first_versions(
    layout: CleanLayout, files: Mapping[str, str]
) -> dict[str, Sequence[_Said | str]]:
    """For each of *files* (id -> path) the branch ever held: what its first version says, or
    why that cannot be read. There is more than one only where the history has two beginnings."""
    from fr.artifacts.view import _cat_each
    from fr.placement.refhistory import history

    repo, tip, base = layout._commit()
    past = history(repo, tip)
    prefix = f"{base}/" if base else ""
    asked: dict[str, list[tuple[str, str]]] = {}
    out: dict[str, Sequence[_Said | str]] = {}
    for fid, path in files.items():
        # a feature's file is below its directory, below its month's; the other is in `repo/`
        top, entry = (prefix + path).rsplit("/", 1 if fid == REPO_DIR else 2)[:2]
        commits = past.written(top, entry, prefix + path)
        if not commits:
            continue
        if len(commits) == 1 and layout.pushed is not None:
            index = layout.index  # the one version there is, read already
            out[fid] = [_said(index.repo_formerly if fid == REPO_DIR else index.entries[fid].file)]
            continue
        asked[fid] = [(c.sha, prefix + path) for c in past.earliest(commits)]
    texts = _cat_each(repo, [w for wants in asked.values() for w in wants])
    for fid, wants in asked.items():
        out[fid] = [
            _parsed(fid, files[fid], texts[w]) if w in texts
            else f"its first version, at {w[0][:12]}, is not there" for w in wants
        ]  # fmt: skip
    return out


def _parsed(fid: str, path: str, text: str) -> _Said | str:
    if KEY not in text and "\\" not in text:  # an escape can spell any key
        return _Said()
    try:
        return _said(parse_repo_formerly(text, path) if fid == REPO_DIR else parse_feature(text))
    except FeatureFileError as e:
        return f"its first version is not valid ({e})"


__all__ = ["Stand", "stand"]

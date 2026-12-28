"""The merge that the acceptance rows of a feature stand at, when it is not the feature's own:
`formerly.acceptance_merged` of its `feature.yaml`, and `acceptance_merged` of
`repo/formerly.yaml` for the rows that belong to no feature (spec 2026-12-12-fr-branch-layout
§E, "Rows that merged elsewhere").

Only a conversion or a move writes the value, in the commit that makes the file. So it is read
from the FIRST version of the file in the history of the branch, wherever that version is: what
anybody wrote there later is reported and not followed, for it would move the point up to which
an edited row counts as merged. The value may be later than the merge of the feature's run, and
the run may not have merged: both are what §E asks for, and neither is a fault.

The rest of what says that a feature merged is at the tip: `branch`, `fork` and `base`, which fr
writes once for a branch, and `heads` and the merge records, which it only adds to. So no
version with another of the first three may have merged, and the rest must put the merge at one
place; where one did, where two places are named, or where the tip no longer shows a merge an
earlier one did, it cannot be told (`_moved`).

Where the merge cannot be told, the rows are not gone: the feature is `untold`, with the
earliest merge that is known for it, and the fold shows its rows as owed.

What this does not do: the branch has no review, so who pushes a NEW feature with such a value,
or rewrites the history of the branch, is believed, as one who adds a gate's label by hand is.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from fr.artifacts.clean_index import FORMERLY_FILE, REPO_DIR
from fr.artifacts.feature_kind import (
    FeatureFile,
    FeatureFileError,
    MergeRecordPart,
    RepoFormerly,
    parse_feature,
    parse_repo_formerly,
    problems_of,
)
from fr.artifacts.layout import FEATURE_FILE, MERGED

if TYPE_CHECKING:
    from fr.artifacts.clean_layout import CleanLayout
    from fr.placement.merged import MergedFeature, MergedView

KEY = "acceptance_merged"


@dataclass(frozen=True)
class _Said:
    """What one version of the file says."""

    merge: str | None = None
    records: tuple[MergeRecordPart, ...] = ()
    """The records of every old directory that was joined into the feature; empty when one of
    them left none, for then nothing says which of them the rows came from."""
    parts: tuple[MergeRecordPart, ...] = ()
    """Those there are, whether or not each left one."""
    waiting: bool = False
    """A spec with no branch yet (R7), not a conversion that joined a run to its rows."""
    owner: _Claim | None = None
    """A converted branch that may later be given up for another one (R7)."""


def _said(file: FeatureFile | RepoFormerly | None) -> _Said:
    if isinstance(file, RepoFormerly):
        return _Said(file.acceptance_merged)
    if file is None or file.formerly is None:
        return _Said()
    kept = file.formerly
    whole = len(kept.merge_records) == len(kept.features) - 1
    parts = tuple(kept.merge_records)
    # A converted run on the default branch has no branch name either, but keeps
    # its base, heads and run names. Only a spec nobody started has none of them.
    waiting = file.branch is None and file.base is None and not file.heads and not kept.runs
    owner = _claim(file) if file.branch else None
    return _Said(kept.acceptance_merged, parts if whole else (), parts, waiting, owner)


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
    adoptions: dict[str, str] = field(default_factory=dict)
    """Feature id -> the placement commit at which the adopting branch's additions froze."""


def stand(layout: CleanLayout, view: MergedView) -> Stand:
    """Where the rows of every feature of *layout* stand, by the branch's whole history, which
    is read once (gh#2024). `ViewUnreachable` when it cannot be read whole."""
    entries = layout.index.entries
    now = {fid: (f"{e.rel}/{FEATURE_FILE}", _said(e.file)) for fid, e in entries.items()}
    now[REPO_DIR] = (f"{REPO_DIR}/{FORMERLY_FILE}", _said(layout.index.repo_formerly))
    out = Stand()
    adopted: list[MergedFeature] = []
    originals: dict[str, str] = {}
    past = _past(layout, view, {fid: path for fid, (path, _) in now.items()})
    line = list(view.index)
    for fid, (path, said) in now.items():
        key = f"{path}: `{'' if fid == REPO_DIR else 'formerly.'}{KEY}`"
        # what is not pushed has no history, and no frozen row
        versions = past[fid].first if fid in past else [said]
        own = view.get(fid)
        told = {v.merge for v in versions if isinstance(v, _Said)}
        merges = {*told, own.sha if own is not None else None}
        known = sorted((m for m in merges if m in view.index), key=lambda m: view.index[m or ""])
        earliest = (known[0] or "") if known else ""
        wrong = next((v for v in versions if isinstance(v, str)), None)
        if (
            wrong is not None
            or len(told) > 1
            or len({(v.waiting, v.owner) for v in versions if isinstance(v, _Said) and v.merge}) > 1
        ):
            why = wrong or "the history of the branch holds two first versions that differ"
            out.untold[fid] = earliest, f"{key} cannot be told: {why}"
            continue
        was = next(v for v in versions if isinstance(v, _Said))
        entry = entries.get(fid)
        file = entry.file if entry is not None else None
        adoption = was.merge is not None and fid in past and _adoptable(view, was, past[fid])
        if adoption and was.merge is not None and was.merge in view.index:
            originals[fid] = was.merge
        moved = (
            _moved(view, own, file, past[fid], adoption=adoption)
            if fid in past and fid != REPO_DIR
            else None
        )
        broken = entry.problems if entry is not None and entry.file is None else ()
        if was.merge != said.merge and not broken:
            out.notices.append(
                f"{key} was changed from {_name(was.merge)} to {_name(said.merge)} after the file "
                "was first written; only a conversion or a move writes it, so the rows stand "
                "where the first version says"
            )
        if moved is not None:
            at, why = moved
            places = [n for n in (at, view.index.get(was.merge or "")) if n is not None]
            out.untold[fid] = (
                originals.get(fid, line[min(places)] if places else ""),
                f"{path}: where {fid} merged cannot be told: {why}",
            )
        elif was.merge is None:
            if fid == REPO_DIR:
                out.untold[fid] = "", f"{key} names no merge, so where they stand cannot be told"
            elif own is None and entry is not None and entry.file is None:
                what = "; ".join(broken) or f"{path}: there is none"
                out.untold[fid] = "", f"whether {fid} merged cannot be told ({what})"
            elif entry is not None and (beside := _unrecorded(view, was)):
                first_of = min([*beside, *([view.index[own.sha]] if own is not None else [])])
                out.untold[fid] = (
                    line[first_of],
                    (
                        f"{path}: a directory it was joined from merged apart from it, and neither "
                        f"`{KEY}` nor the record kept of it says "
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
            if adoption and own is not None:
                if own.position > view.index[was.merge]:
                    adopted.append(own)
                else:
                    out.untold[fid] = (
                        out.merges.pop(fid),
                        f"whether {fid} was adopted cannot be told: the claimed merge is "
                        "no later than the original rows",
                    )
    if originals:
        _adoptions(layout, view, originals, adopted, out)
    return out


def _adoptable(view: MergedView, was: _Said, past: _Past) -> bool:
    """A later claim anywhere in history counts, even if the first owner is restored.
    But a converted run that already landed cannot be given up under R7."""
    if was.waiting:
        return True
    first = was.owner
    if first is None or not any(
        c.branch and (c.branch, c.fork) != (first.branch, first.fork) for c in past.claims
    ):
        return False
    return view.landed(first.base, first.heads, ()) is None


def _adoptions(
    layout: CleanLayout,
    view: MergedView,
    originals: Mapping[str, str],
    adopted: list[MergedFeature],
    out: Stand,
) -> None:
    """Prove the adoption from the pushed snapshot itself, not just today's claim."""
    from fr.artifacts.view import ViewUnreachable
    from fr.placement.refhistory import commit_times, history

    repo, tip, base = layout._commit()
    past = history(repo, tip)
    prefix = f"{base}/" if base else ""
    times = commit_times(layout._product(), [*originals.values(), *(f.sha for f in adopted)])

    def intact(fid: str, merge: str, snapshot: str | None = None) -> bool:
        top, _, name = (prefix + layout.index.entries[fid].rel).rpartition("/")
        when = times.get(merge)
        if when is None:
            return False
        sha = snapshot or past.last(top, name, when)
        if not sha:
            return False
        rows = layout.name_of(layout.path("acceptance-fragment", fid, feature=fid))
        records = layout.name_of(layout.after_merge(fid, MERGED))
        return past.intact_freeze(
            top,
            name,
            sha,
            when,
            prefix + rows,
            prefix + records,
            f"{top}/{name}/{FEATURE_FILE}",
        )

    # Contested rows still replay their original amendments. Never feed that replay
    # a backdated descendant of the adoption, even if the adoption itself is disputed.
    for fid, merge in originals.items():
        if not intact(fid, merge):
            raise ViewUnreachable(
                f"{layout.index.entries[fid].rel} ({fid}): placement history cannot establish "
                f"the original freeze at {merge[:12]}"
            )
    if not adopted:
        return
    frozen = layout.frozen_commits(adopted, "feature")
    wants = {fid: (fid, sha, "feature") for fid, (sha, _) in frozen.items() if sha}
    got = layout.files(wants.values())
    for feature in adopted:
        fid = feature.feature
        files = got[wants[fid]] if fid in wants else None
        entry = layout.index.entries[fid]
        now = entry.file
        why = "the claim at the merge does not establish that head"
        if isinstance(files, dict) and files and now is not None and now.branch:
            then, _ = problems_of(next(iter(files.values())))
            if then and _confirmed(view, feature, then, now, entry.records or ""):
                sha = wants[fid][1]
                # a pin is told by the forge's push log, which no commit date can contradict
                if fid in layout.pins or intact(fid, feature.sha, sha):
                    out.adoptions[fid] = sha
                    continue
                why = "the placement history contradicts the snapshot at the merge"
        out.untold[fid] = (
            out.merges.pop(fid),
            f"whether {fid} was claimed by {feature.branch} at its merge cannot be told: {why}",
        )


def _confirmed(
    view: MergedView, feature: MergedFeature, then: FeatureFile, now: FeatureFile, records: str
) -> bool:
    """Only frozen heads, the branch itself or a late head in its merge record can
    establish the adopting merge. A fork has no live branch in this repository."""
    from fr.artifacts.clean_layout import late_heads
    from fr.placement.merged import parse_cache

    if (then.branch, then.fork, then.base) != (now.branch, now.fork, now.base):
        return False
    live = () if then.fork else view.live(then.branch)
    read = parse_cache(records)[0]
    confirmed = {h for r in read if r.merged == feature.sha for h in r.known}
    late = [h for h in late_heads(records) if h in confirmed]
    return view.landed(then.base, (*then.heads, *live, *late), read) == feature.position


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


def _unrecorded(view: MergedView, was: _Said) -> list[int]:
    """Where on the default branch each directory the feature was joined from merged, when its
    heads say that it did and no record of it named a merge that is there: with one the
    conversion knew, and named the merge when the rows were that directory's."""
    return [
        min(at)
        for part in was.parts
        if (at := [view.entered[h] for h in part.heads if h in view.entered])
        and part.merged not in view.index
    ]


# --- what every version of a feature's bookkeeping says -----------------------------------------


@dataclass(frozen=True)
class _Claim:
    """What one version of a `feature.yaml` says its merge, and its pull request, are told by."""

    branch: str | None
    fork: str | None
    base: str | None
    heads: tuple[str, ...]

    def goes_on_as(self, later: _Claim) -> bool:
        """Whether *later* says the same branch and base, or one that was not said yet."""
        branch = self.branch is None or (self.branch, self.fork) == (later.branch, later.fork)
        return branch and self.base in (None, later.base)


def _claim(file: FeatureFile | None) -> _Claim | None:
    if file is None:
        return None
    return _Claim(file.branch, file.fork, file.base, tuple(file.heads))


def _moved(
    view: MergedView,
    own: MergedFeature | None,
    now: FeatureFile | None,
    past: _Past,
    *,
    adoption: bool,
) -> tuple[int | None, str] | None:
    """(the earliest merge known, None for none; why) when the versions of a feature's file and
    of its merge records do not agree with what the tip is judged by. None when they do.

    `branch`, `fork` and `base` are written once, then fr only adds heads and records. The one
    time that fr writes them again is when a branch that never merged is given up and another
    takes its feature over (R7). So where a version says another of them than the tip does,
    each such version is judged alone: by its base, its heads and the records, and by where its
    branch is now. When one of them merged, the change hides that merge, or asks another
    branch's pull request for the labels; when none did, the tip is what counts.

    And every version must put the merge at one place, with the feature's own (*own*) no later:
    a live head may show that it merged earlier than what was recorded, while a later one is of
    a branch name used again. (A merge that the forge alone knows is in no version, and no fold
    asks the forge for one: its rows count as merged only once a record says it.)"""
    from fr.artifacts.clean_layout import late_heads
    from fr.placement.merged import parse_cache

    claims = past.claims
    read = [
        (parse_cache(text)[0], late_heads(text) if adoption else [], owner)
        for text, owner in dict.fromkeys(past.records)
    ]

    def places(claim: _Claim, *live: str) -> set[int]:
        heads = (*claim.heads, *live)
        each = [view.landed(claim.base, heads, ())]
        for records, late, owner in read:
            # R5 appends a late head for the branch holding the feature then, not
            # every branch that ever held it before an R7 takeover.
            added = late if owner == claim else ()
            each.append(view.landed(claim.base, (*heads, *added), records))
        return {place for place in each if place is not None}

    tip = _claim(now)
    others = [c for c in claims if (not c.goes_on_as(tip) if tip is not None else adoption)]
    mine = own.position if own is not None else None
    before = {p for c in others for p in places(c, *(view.live(c.branch) if not c.fork else ()))}
    if before:
        return min([*before, *([mine] if mine is not None else [])]), (
            "`branch`, `fork` or `base` was changed after it was written, and what was there "
            "before had merged"
        )
    at = {p for c in claims if c not in others for p in places(c)}
    earliest = min([*at, *([mine] if mine is not None else [])], default=None)
    if len(at) > 1 or (
        at and (mine is None or mine > min(at) or (own and own.how != "git" and mine not in at))
    ):
        return earliest, (
            "its versions, its merge records and the product's branches put its merge at "
            "different places"
        )
    return None


@dataclass
class _Past:
    """What the history of the branch says of one file that names a merge."""

    first: list[_Said | str] = field(default_factory=list)
    """Its first version, or why that cannot be read. There is more than one only where the
    history has two beginnings."""
    claims: set[_Claim] = field(default_factory=set)
    """What its versions say, where they can differ from what the tip is judged by."""
    records: list[tuple[str, _Claim | None]] = field(default_factory=list)
    """Every text its merge records had, and the claim when a late head was written."""


def _past(layout: CleanLayout, view: MergedView, files: Mapping[str, str]) -> dict[str, _Past]:
    """For each of *files* (id -> path) the branch ever held. One version there is of a file
    was read already, so a branch nobody changed costs no more."""
    from fr.artifacts.clean_layout import late_heads
    from fr.artifacts.view import _cat_each
    from fr.placement.refhistory import history

    repo, tip, base = layout._commit()
    past = history(repo, tip)
    prefix = f"{base}/" if base else ""
    out: dict[str, _Past] = {}
    firsts: dict[str, list[tuple[str, str]]] = {}
    each: dict[str, list[tuple[str, str]]] = {}
    noted: dict[str, list[tuple[str, str]]] = {}
    for fid, path in files.items():
        # a feature's file is below its directory, below its month's; the other is in `repo/`
        top, entry = (prefix + path).rsplit("/", 1 if fid == REPO_DIR else 2)[:2]
        commits = past.written(top, entry, prefix + path)
        if not commits:
            continue
        out[fid] = _Past()
        file = layout.index.repo_formerly if fid == REPO_DIR else layout.index.entries[fid].file
        if len(commits) == 1 and layout.pushed is not None:
            out[fid].first = [_said(file)]
        else:
            firsts[fid] = [(c.sha, prefix + path) for c in past.earliest(commits)]
        if fid == REPO_DIR:
            continue
        records = prefix + layout.name_of(layout.after_merge(fid, MERGED))
        kept = past.written(top, entry, records)
        own = view.get(fid)
        # with one version, only its records can say another place than the tip's own heads do
        at = view.landed(file.base, file.heads, ()) if isinstance(file, FeatureFile) else None
        if len(commits) > 1 or (kept and (own is None or own.position != at)):
            each[fid] = [(c.sha, prefix + path) for c in commits]
            noted[fid] = [(c.sha, records) for c in kept]
    wants = [w for asked in (firsts, each, noted) for some in asked.values() for w in some]
    wants.extend((sha, prefix + files[fid]) for fid, writes in noted.items() for sha, _ in writes)
    texts = _cat_each(repo, wants)
    for fid, some in firsts.items():
        out[fid].first = [
            _parsed(fid, files[fid], texts[w]) if w in texts
            else f"its first version, at {w[0][:12]}, is not there" for w in some
        ]  # fmt: skip
    for fid, some in each.items():
        # parsed whole: 0.5 ms for each, and a quicker reader would see other lines than YAML
        read = {
            _claim(problems_of(text)[0])
            for text in dict.fromkeys(texts[w] for w in some if w in texts)
        }
        out[fid].claims = {c for c in read if c is not None}
        for w in noted[fid]:
            if w in texts:
                text = texts[w]
                owner = texts.get((w[0], prefix + files[fid]))
                claim = _claim(problems_of(owner)[0]) if owner and late_heads(text) else None
                out[fid].records.append((text, claim))
    return out


def _parsed(fid: str, path: str, text: str) -> _Said | str:
    if not any(key in text for key in (KEY, "merge_records", "\\")):  # an escape spells any key
        return _Said()
    try:
        return _said(parse_repo_formerly(text, path) if fid == REPO_DIR else parse_feature(text))
    except FeatureFileError as e:
        return f"its first version is not valid ({e})"


__all__ = ["Stand", "stand"]

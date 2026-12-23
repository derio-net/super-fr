"""What is published of each run, and which runs are live (`fr.placement.live`)."""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from fr._hosts import slug_from_url
from fr.artifacts import paths
from fr.artifacts.layout import held_here, repo_rels
from fr.artifacts.view import _cat, _headers, _objects, _sizes
from fr.git import git_answer
from fr.placement.live import MergedPrs, landed_on_default
from fr.run.model import RunState, RunStateError
from fr.run.ready.host import (
    OLD_ROOT,
    attach,
    cursor,
    in_fr_checkout,
    in_workspaces,
    named_in,
    run_of,
)
from fr.run.ready.model import LOCAL, ORIGIN, READ_ERRORS, Reader, Run, Space, Workspace
from fr.run.ticket_source import TicketSource
from fr.settings import SettingsError
from fr.yamlio import load_foreign

BRANCH_BYTES = 1_000_000
BRANCH_CURSORS = 200
"""How many cursors the default ref has not one branch may hold, and of what size together
(fr's longest was 65,000 bytes on 2026-12-23): a push of a few kilobytes names one blob a
thousand times, or nearly the same one."""
_TREE_BYTES = 1_000_000
"""The largest folder of cursors read, some thirteen thousand of them: past it there is no
need to look which ones the default ref has."""
UNCLAIMED = "its cursor is published, but no branch claims its feature"


class _NoForge:
    """The repo has no forge to ask: there is no squash merge to know of."""

    def merged_prs(self, branch: str, *, strict: bool = False) -> list[Any]:
        return []


@dataclass(frozen=True)
class _Unread:
    """The repo's forge cannot be asked: no branch can be told unmerged."""

    why: str

    def merged_prs(self, branch: str, *, strict: bool = False) -> list[Any]:
        raise RuntimeError(self.why)


def forge_of(main: Path) -> MergedPrs:
    """What the forge of the repository *main* says of merges."""
    from fr.placement.merged import NO_FORGE, ClientMergedPrs, forge_for

    forge, why = forge_for(main)
    if isinstance(forge, ClientMergedPrs):
        return forge
    if why != NO_FORGE:
        return _Unread(why)
    # `forge_for` asks a git that refuses a checkout another user owns, and says the same
    url = git_answer(main, "remote", "get-url", "origin").stdout
    if slug_from_url(url) is None:
        return _NoForge()
    return _Unread("not read (git named no origin; does another user own this checkout?)")


# --- outside `repo` -------------------------------------------------------------------------


def quiet(reader: Reader) -> None:
    """The runs of `origin/fr`, and those that sit in this host's `fr` checkout only."""
    view = reader.quiet.view
    if view.layout().pushed != (reader.main, view.tip()):
        raise SettingsError("origin/fr is still in the old layout; convert it before listing")
    _branch(reader, reader.quiet, _places(reader, paths.QUIET))


def stealth(reader: Reader) -> None:
    """The stealth runs that have a workspace on this host, whatever the repo's placement."""
    from fr.placement import stealth
    from fr.placement.view import PlacementView

    found: dict[tuple[Path, str], tuple[Space, list[Workspace]]] = {}
    for place in _places(reader, paths.STEALTH):
        root = place.source.root
        try:
            marked = stealth.marker_tracking(root)
            if marked is None:
                raise SettingsError("its marker names no tracking branch")
            tracking, target = marked
            clone, ref = stealth.worktree_path(root, tracking), f"{ORIGIN}{tracking.branch}"
        except READ_ERRORS as exc:
            reader.lose(place.name, exc)
            continue
        view = PlacementView(paths.STEALTH, clone, ref, target, reader.main)
        space = Space(view, clone)
        found.setdefault((clone, target), (space, []))[1].append(place)
    for space, places in found.values():
        try:
            _branch(reader, space, places)
        except READ_ERRORS as exc:
            reader.drop(space)
            for place in places:
                reader.lose(place.name, exc)


def _places(reader: Reader, placement: str) -> list[Workspace]:
    """The workspaces of *placement* whose published state the refresh could fetch."""
    return [
        w for w in reader.workspaces
        if w.source.layout.placement == placement
        and reader.got.unfetched.keys().isdisjoint(w.branches)
    ]  # fmt: skip


def _branch(reader: Reader, space: Space, places: list[Workspace]) -> None:
    """Every run of one placement branch: which features are live comes from its index and the
    merge graph first, and only their cursors are read."""
    live, layout = space.live, space.view.layout()
    index = layout.index.entries
    landed = index.keys() - set(live.graph.unmerged)
    published: dict[str, list[str]] = {}
    for run_id, feature in layout.holders("run"):
        published.setdefault(feature, []).append(run_id)
    unread = in_workspaces(reader, space, places, landed)
    if space is reader.quiet:
        in_fr_checkout(reader, landed | unread)
    else:
        ours = {run.feature for run in _runs(reader, space)}
        for place in places:
            try:
                ours |= {layout.feature_of_branch(b) for b in place.branches}
            except READ_ERRORS as exc:
                reader.lose(place.name, exc)
        published = {feature: ids for feature, ids in published.items() if feature in ours}
    asked = published.keys() | {run.feature or "" for run in _runs(reader, space)}
    asked = (asked & index.keys()) - landed
    live.read(asked)
    claimed = set()
    for feature in sorted(asked):
        why: str | Exception = ""
        try:
            state = live.state(feature, reader.forge)
        except READ_ERRORS as exc:
            why = exc
        else:
            if state == "landed":
                landed = landed | {feature}
            elif state == "live":
                claimed.add(feature)
            elif feature in published:
                why = UNCLAIMED
        if why:
            local = {run.id for run in _runs(reader, space) if run.feature == feature}
            for run_id in sorted(local.union(published.get(feature, ()))):
                run = run_of(reader, space, run_id, feature)
                run.problem = reader.refusal(run_id, why)
    reader.drop(space, landed)
    _cursors(reader, space, {feature: published.get(feature, []) for feature in claimed})
    attach(_runs(reader, space), places)


def _runs(reader: Reader, space: Space) -> list[Run]:
    return [run for run in reader.runs.values() if run.space is space]


def _cursors(reader: Reader, space: Space, published: Mapping[str, list[str]]) -> None:
    """Read the published cursors of the live features *published*, in one go."""
    view, layout, tip = space.view, space.view.layout(), space.view.tip()
    prefix = f"{view.prefix}/" if view.prefix else ""
    at: dict[str, tuple[str, str]] = {}
    for feature, ids in published.items():
        for run_id in ids:
            try:
                path = layout.path("run", run_id, feature=feature)
            except READ_ERRORS as exc:
                run_of(reader, space, run_id, feature).problem = reader.refusal(run_id, exc)
            else:
                at[prefix + layout.name_of(path)] = feature, run_id
    texts = _cat(view.repo, tip, list(at))
    for name, (feature, run_id) in at.items():
        run = run_of(reader, space, run_id, feature)
        run.commit = tip
        try:
            if name not in texts:
                raise SettingsError(f"{name} at {tip[:12]} cannot be read")
            run.there = cursor(run_id, texts[name], named_in(layout, run_id, feature))
        except READ_ERRORS as exc:
            run.problem = reader.refusal(run_id, exc)


# --- under `repo` ---------------------------------------------------------------------------


@dataclass(frozen=True)
class _Held:
    """A cursor as one branch, or a workspace of one, carries it."""

    run: str
    place: str
    text: str | Exception
    """Its text, or why this host cannot read the file."""
    source: TicketSource | None = None
    """The workspace whose file it is; None for one read from a branch."""
    local: bool = False
    """Whether it is from a branch of this host, not of the origin."""
    old: bool = False
    """Whether it is below the old artifact root."""

    def read(self) -> RunState | Exception:
        if isinstance(self.text, Exception):
            return self.text
        try:
            return cursor(self.run, self.text, lambda _: False)
        except READ_ERRORS as exc:
            return exc


def repo(reader: Reader) -> None:
    """Under `repo` a run belongs to the branch its cursor names. A cursor the default ref
    holds byte for byte, or whose run it holds, is no live run; one on another branch is a
    copy, named only when no branch of that name carries it."""
    from fr.placement.merged import default_ref

    default, why = default_ref(reader.main)
    if default is None and not git_answer(reader.main, "remote", "get-url", "origin").returncode:
        raise SettingsError(why or "no default ref")
    read: dict[tuple[str, str | Exception], RunState | Exception] = {}
    owned: list[tuple[_Held, str]] = []
    for h in _every_cursor(reader, default):
        if (h.run, h.text) not in read:
            read[h.run, h.text] = h.read()
        state = read[h.run, h.text]
        branch = _named_branch(h.text) if isinstance(state, Exception) else state.branch
        owned.append((h, branch or h.place))
    pairs = {(h.run, branch) for h, branch in owned}
    landed = landed_on_default(reader.main, pairs) if default and pairs else set()
    carried = {(h.run, h.place) for h, branch in owned if branch == h.place}
    renamed = {
        (h.run, h.place) for h, branch in owned
        if branch == h.place and (h.source is not None or h.local) and not h.old
        and isinstance(read[h.run, h.text], RunState)
    }  # fmt: skip
    """Those this host holds below the new root: one the origin has below the old root is only
    not published yet."""
    orphans: set[tuple[str, str]] = set()
    for h, branch in owned:
        pair = (h.run, branch)
        if pair in landed or (h.old and pair in renamed):
            continue
        if branch == h.place:
            _own(reader, h, branch, read[h.run, h.text])
        elif pair not in carried and pair not in orphans:
            orphans.add(pair)
            where = h.place or "a detached HEAD"
            reader.refuse(h.run, (
                f"its cursor on {where} names the branch {branch}, which does not exist or does "
                "not carry it"
            ))  # fmt: skip
    attach(reader.runs.values(), _places(reader, paths.REPO))


def _own(reader: Reader, h: _Held, branch: str, state: RunState | Exception) -> None:
    run = reader.runs.setdefault((paths.REPO, h.run, branch), Run(h.run, paths.REPO))
    if h.old:
        state = RunStateError(OLD_ROOT)
    if h.source is not None or h.local:
        run.source = h.source
        if isinstance(state, Exception):
            run.unread = state
        else:
            run.here = state
        return
    run.commit = reader.tip(branch)
    if isinstance(state, Exception):
        run.problem = reader.refusal(h.run, state)
    else:
        run.there = state


def _named_branch(text: str | Exception) -> str | None:
    """The branch a cursor this fr cannot parse still names."""
    try:
        data = load_foreign(text) if isinstance(text, str) else None
    except yaml.YAMLError:
        return None
    named = data.get("branch") if isinstance(data, dict) else None
    return named if isinstance(named, str) else None


def _every_cursor(reader: Reader, default: str | None) -> list[_Held]:
    """Each cursor of every remote-tracking branch and of the local branch of each workspace
    that is not at it, in one batched read, and of every workspace, but those whose bytes the
    default ref holds. A branch that holds too much of them is named and none of it is read."""
    tips = {
        ref: sha for ref, sha in reader.refs.items()
        if default and ref.startswith(ORIGIN) and ref not in (default, f"{ORIGIN}HEAD")
    }  # fmt: skip
    tips |= {ref: reader.refs[ref] for b in reader.lost if (ref := f"{LOCAL}{b}") in reader.refs}
    if default:
        tips[""] = default
    over: set[str] = set()
    new, old = (_cursor_blobs(reader.main, tips, folder, over) for folder in repo_rels("run"))
    merged = {**old.pop("", {}), **new.pop("", {})}
    found: dict[str, list[tuple[str, str, bool]]] = {}
    same: dict[tuple[int, int], list[tuple[str, str, bool]]] = {}
    none: dict[str, str] = {}
    for ref in [ref for ref in tips if (ref in old or ref in new) and ref not in over]:
        was, now = old.get(ref, none), new.get(ref, none)  # many branches may name one folder
        if (own := same.get((id(was), id(now)))) is None:
            own = [(r, sha, True) for r, sha in was.items() if r not in now]
            own += [(r, sha, False) for r, sha in now.items()]
            own = [row for row in own if merged.get(row[0]) != row[1]]
            same[id(was), id(now)] = own
        if len(own) > BRANCH_CURSORS:
            over.add(ref)
        else:
            found[ref] = own
    sizes = _sizes(reader.main, sorted({sha for own in found.values() for _, sha, _ in own}))
    for ref in tips:
        size = sum(sizes.get(sha, 0) for _, sha, _ in found.get(ref, ()))
        if ref in over or size > BRANCH_BYTES:
            found.pop(ref, None)
            reader.refuse(f"branch {ref.removeprefix(ORIGIN)}", (
                f"it holds more than {BRANCH_CURSORS} cursors, or {BRANCH_BYTES} bytes of them, "
                "that the default branch does not; none of them is read"
            ))  # fmt: skip
    blobs = sorted({*merged.values(), *(sha for own in found.values() for _, sha, _ in own)})
    texts = dict(zip(blobs, _texts(reader.main, blobs), strict=True))
    held = [
        _Held(run_id, ref.removeprefix(ORIGIN).removeprefix(LOCAL), texts[sha],
              local=ref.startswith(LOCAL), old=was)
        for ref, own in found.items() for run_id, sha, was in own
    ]  # fmt: skip
    for place in _places(reader, paths.REPO):
        branch = place.source.branch or next(iter(place.branches), "")
        try:
            found_here = held_here(place.source.layout, "run")
        except READ_ERRORS as exc:
            reader.lose(place.name, exc)
            continue
        for run_id, path in found_here.items():
            text: str | Exception
            try:
                text = path.read_text()
            except (OSError, UnicodeError) as exc:
                text = exc
            if run_id not in merged or text != texts[merged[run_id]]:
                held.append(_Held(run_id, branch, text, place.source))
    return held


def _cursor_blobs(
    root: Path, tips: Mapping[str, str], runs_dir: str, over: set[str]
) -> dict[str, dict[str, str]]:
    """Branch -> run id -> blob of each cursor directly in *runs_dir* at each tip, in two git
    processes for all of them; branches with one tree there share the answer. A branch (not the
    default ref) whose tree is past `_TREE_BYTES` is put in *over* and not read."""
    trees: dict[str, str] = {}
    for name, got in zip(tips, _headers(root, [f"{t}:{runs_dir}" for t in tips.values()]),
                         strict=True):  # fmt: skip
        if got is None or got[1] != "tree":
            continue
        if name and got[2] > _TREE_BYTES:
            over.add(name)
        else:
            trees[name] = got[0]
    shas = sorted(set(trees.values()))
    held = {
        sha: {
            entry.removesuffix(".yaml"): blob
            for entry, blob in _tree_entries(got[2])
            if entry.endswith(".yaml")
        }
        for sha, got in zip(shas, _objects(root, shas), strict=True) if got is not None
    }  # fmt: skip
    return {name: held[sha] for name, sha in trees.items() if sha in held}


def _tree_entries(raw: bytes) -> Iterator[tuple[str, str]]:
    """(name, blob id) of each file entry of a raw tree object."""
    pos = 0
    while pos < len(raw):
        space = raw.index(b" ", pos)
        nul = raw.index(b"\0", space)
        mode, name = raw[pos:space], raw[space + 1 : nul].decode("utf-8", "surrogateescape")
        sha = raw[nul + 1 : nul + 21].hex()
        pos = nul + 21
        if mode in (b"100644", b"100755"):
            yield name, sha


def _texts(root: Path, blobs: list[str]) -> list[str]:
    return [
        got[2].decode("utf-8", "surrogateescape") if got is not None else ""
        for got in _objects(root, blobs)
    ]

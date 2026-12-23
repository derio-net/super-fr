"""What is published of each run, and which runs are live (`fr.placement.live`)."""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from fr.artifacts import paths
from fr.artifacts.layout import held_here, repo_rel
from fr.artifacts.view import _cat, _objects
from fr.git import git_answer
from fr.placement.live import ForgeHistoryError, MergedPrs, landed_on_default
from fr.run.model import RunState
from fr.run.ready.host import cursor, in_fr_checkout, in_workspaces, named_in, run_of
from fr.run.ready.model import ORIGIN, READ_ERRORS, Reader, Run, Space, Workspace
from fr.run.ticket_source import TicketSource
from fr.settings import SettingsError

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
    return _NoForge() if why == NO_FORGE else _Unread(why)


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
        marked = stealth.marker_tracking(root)
        assert marked is not None  # its layout was read through the same marker
        tracking, target = marked
        clone, ref = stealth.worktree_path(root, tracking), f"{ORIGIN}{tracking.branch}"
        view = PlacementView(paths.STEALTH, clone, ref, target, reader.main)
        space = Space(view, clone)
        found.setdefault((clone, target), (space, []))[1].append(place)
    for space, places in found.values():
        try:
            _branch(reader, space, places)
        except READ_ERRORS as exc:
            reader.drop(space)
            for place in places:
                reader.refuse(f"workspace {next(iter(place.branches), '')}", exc)


def _places(reader: Reader, placement: str) -> list[Workspace]:
    return [
        w for w in reader.workspaces
        if w.source.layout.placement == placement and reader.unread_branches.isdisjoint(w.branches)
    ]  # fmt: skip


def _branch(reader: Reader, space: Space, places: list[Workspace]) -> None:
    """Every run of one placement branch: which features are live comes from its index and the
    merge graph first, and only their cursors are read."""
    live, layout = space.live, space.view.layout()
    index = layout.index.entries
    landed = index.keys() - set(live.graph.unmerged)
    published: dict[str, list[str]] = {}
    for run_id, feature in layout.holders("run"):
        if feature not in landed:
            published.setdefault(feature, []).append(run_id)
    in_workspaces(reader, space, places)
    if space is reader.quiet:
        in_fr_checkout(reader, landed)
    else:
        ours = {run.feature for run in _runs(reader, space)}
        ours |= {layout.feature_of_branch(b) for place in places for b in place.branches}
        published = {feature: ids for feature, ids in published.items() if feature in ours}
    asked = published.keys() | {run.feature or "" for run in _runs(reader, space)}
    asked = (asked & index.keys()) - landed
    live.read(asked)
    claimed = set()
    for feature in sorted(asked):
        why, transient = "", False
        try:
            state = live.state(feature, reader.forge)
        except SettingsError as exc:
            why, transient = str(exc), isinstance(exc, ForgeHistoryError)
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
                run.problem = reader.refusal(run_id, why, transient=transient)
    reader.drop(space, landed)
    _cursors(reader, space, {feature: published.get(feature, []) for feature in claimed})
    for run in _runs(reader, space):
        if run.source is None:
            run.source = next((p.source for p in places if run.branch in p.branches), None)


def _runs(reader: Reader, space: Space) -> list[Run]:
    return [run for run in reader.runs.values() if run.space is space]


def _cursors(reader: Reader, space: Space, published: Mapping[str, list[str]]) -> None:
    """Read the published cursors of the live features *published*, in one go."""
    view, layout, tip = space.view, space.view.layout(), space.view.tip()
    prefix = f"{view.prefix}/" if view.prefix else ""
    at = {
        prefix + layout.name_of(layout.path("run", run_id, feature=feature)): (feature, run_id)
        for feature, ids in published.items() for run_id in ids
    }  # fmt: skip
    texts = _cat(view.repo, tip, list(at))
    for name, (feature, run_id) in at.items():
        run = run_of(reader, space, run_id, feature)
        run.commit = tip
        try:
            if name not in texts:
                raise SettingsError(f"{name} at {tip[:12]} cannot be read")
            run.there = cursor(run_id, texts[name], named_in(layout, run_id, feature))
        except READ_ERRORS as exc:
            run.problem = run.problem or reader.refusal(run_id, exc)


# --- under `repo` ---------------------------------------------------------------------------


@dataclass(frozen=True)
class _Held:
    """A cursor as one branch, or a workspace of one, carries it."""

    run: str
    place: str
    text: str
    source: TicketSource | None = None

    def read(self) -> RunState | Exception:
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
    read: dict[tuple[str, str], RunState | Exception] = {}
    owned: list[tuple[_Held, str]] = []
    for h in _every_cursor(reader, default):
        if (h.run, h.text) not in read:
            read[h.run, h.text] = h.read()
        state = read[h.run, h.text]
        branch = _named_branch(h.text) if isinstance(state, Exception) else state.branch
        if h.source is not None and branch == h.source.branch:
            h = _Held(h.run, branch, h.text, h.source)
        owned.append((h, branch or h.place))
    pairs = {(h.run, branch) for h, branch in owned}
    landed = landed_on_default(reader.main, pairs) if default and pairs else set()
    carried = {(h.run, h.place) for h, branch in owned if branch == h.place}
    orphans: set[tuple[str, str]] = set()
    for h, branch in owned:
        pair = (h.run, branch)
        if pair in landed:
            continue
        if branch == h.place:
            _own(reader, h, branch, read[h.run, h.text])
        elif pair not in carried | orphans:
            orphans.add(pair)
            where = h.place or "a detached HEAD"
            reader.refuse(h.run, (
                f"its cursor on {where} names the branch {branch}, which does not exist or does "
                "not carry it"
            ))  # fmt: skip


def _own(reader: Reader, h: _Held, branch: str, state: RunState | Exception) -> None:
    run = reader.runs.setdefault((paths.REPO, h.run, branch), Run(h.run, paths.REPO))
    if h.source is not None:
        run.source = h.source
    else:
        run.commit = reader.tip(branch)
    if isinstance(state, Exception):
        run.problem = run.problem or reader.refusal(h.run, state)
    elif h.source is not None:
        run.here = state
    else:
        run.there = state


def _named_branch(text: str) -> str | None:
    """The branch a cursor this fr cannot parse still names."""
    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError:
        return None
    named = data.get("branch") if isinstance(data, dict) else None
    return named if isinstance(named, str) else None


def _every_cursor(reader: Reader, default: str | None) -> list[_Held]:
    """Each cursor of every remote-tracking branch, in one batched read, and of every
    workspace, but those whose bytes the default ref holds."""
    runs_dir = repo_rel("run", "x").rsplit("/", 1)[0]
    tips = {
        ref.removeprefix(ORIGIN): sha for ref, sha in reader.refs.items()
        if ref.startswith(ORIGIN) and ref not in (default, f"{ORIGIN}HEAD")
    }  # fmt: skip
    commits = {**tips, "": default} if default else {}
    trees = _cursor_blobs(reader.main, commits, runs_dir)
    merged = trees.pop("", {})
    blobs = sorted({sha for found in (merged, *trees.values()) for sha in found.values()})
    texts = dict(zip(blobs, _texts(reader.main, blobs), strict=True))
    held = [
        _Held(run_id, branch, texts[sha])
        for branch, found in trees.items() for run_id, sha in found.items()
        if merged.get(run_id) != sha
    ]  # fmt: skip
    for place in _places(reader, paths.REPO):
        branch = place.branches[0] if place.branches else ""
        for run_id, path in held_here(place.source.layout, "run").items():
            try:
                text = path.read_text()
            except (OSError, UnicodeError) as exc:
                reader.refuse(run_id, exc)
                continue
            if run_id not in merged or text != texts[merged[run_id]]:
                held.append(_Held(run_id, branch, text, place.source))
    return held


def _cursor_blobs(root: Path, tips: Mapping[str, str], runs_dir: str) -> dict[str, dict[str, str]]:
    """Branch -> run id -> blob of each cursor directly in *runs_dir* at each tip: one git
    process for all of them."""
    names = list(tips)
    found = _objects(root, [f"{tips[n]}:{runs_dir}" for n in names])
    out: dict[str, dict[str, str]] = {}
    for name, got in zip(names, found, strict=True):
        if got is None or got[1] != b"tree":
            continue
        out[name] = {
            entry.removesuffix(".yaml"): sha
            for entry, sha in _tree_entries(got[2])
            if entry.endswith(".yaml")
        }
    return out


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

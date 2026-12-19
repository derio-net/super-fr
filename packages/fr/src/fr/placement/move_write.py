"""What `fr placement move` writes on a placement branch: the clean layout, by the engine of the
conversion (spec 2026-12-12-fr-branch-layout R22).

`of_repo` gives `fr.placement.join` the repository's artifacts (`fr.placement.move_tree`) and
writes its answer with the conversion's own steps, one commit for each feature, dated at its
merge; `of_features` writes features that are in the clean layout already as they are, each
version with the date it had; `of_run` writes one run of a private tracking repository as it is
now, and nothing that it was before. All build on what the destination holds and make objects alone:
no ref of a branch moves and nothing is pushed until `publish`, so what is verified is what is
pushed, and a move that stops before it has left no branch changed.

A place that the destination has already is never written over: the same content is left as it
is, another refuses by name.

Pure of the CLI: no `typer`, no console.
"""

from __future__ import annotations

import shlex
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

from fr.artifacts import paths
from fr.placement import forms, refhistory, unconverted
from fr.placement.convert import Chain, Directory, Step, Store, commit_steps
from fr.placement.join import Joined, JoinError, join
from fr.placement.move_git import MoveError, _git, _ok, _sha, _tree, refuse_links
from fr.placement.move_tree import Source
from fr.placement.pins import Pin

KEEP_REF: Final = "refs/fr/placement-move/copy"
"""What keeps the copy's objects from git's own clean-up between two runs of a move."""
README_MESSAGE: Final = "chore(fr): what the placement branch holds"


@dataclass(frozen=True)
class Place:
    """The branch a move writes."""

    placement: str
    repo: Path
    """A checkout of the repository that holds it."""
    branch: str
    base: str
    """The directory of that branch the placement's root is at; empty for its top."""
    tip: str
    """The commit the remote has it at; empty for a branch that is not there yet."""
    name: str

    @property
    def ref(self) -> str:
        return f"refs/heads/{self.branch}"

    def at(self, rel: str) -> str:
        return f"{self.base}/{rel}" if self.base else rel


@dataclass(frozen=True)
class Written:
    sha: str
    """The commit to push: it goes on from the place's tip."""
    joined: Joined | None = None


@dataclass(frozen=True)
class _Tree:
    """What the engine's chain asks of where the files are: all are in its store."""

    repo: Path
    modes: Mapping[str, str]


class HeldError(MoveError):
    """The destination holds some of the files with other content."""


def refuse_old_form(place: Place) -> None:
    """Refuse a branch that holds anything of the old layout: what would be written beside it
    leaves the branch in both, and neither can be read alone."""
    if not place.tip:
        return
    found = unconverted.forms_at(place.repo, place.tip, place.base)
    if found.old:
        raise MoveError(
            f"fr placement move: refused: {place.name} holds features in the old layout "
            f"({forms.few(found.old)}). Where a branch of this repository is read from there, "
            "convert it first (`fr placement convert`); where nothing reads it, as when the move "
            f"of an older fr stopped before its switch, {_put_aside(place)}. Then "
            "run this command again; nothing was written"
        )


def _held(place: Place) -> tuple[Directory, dict[str, str]]:
    """The tree at the place's tip, and the blob of each file below its root."""
    root, held = Directory(), {}
    if place.tip:
        prefix = place.at("")
        tree = _tree(place.repo, place.tip)
        ours = {p: v for p, v in tree.items() if p.startswith(prefix)}
        refuse_links(ours, f"{place.name} at {place.tip[:12]}")
        for path, (mode, blob) in tree.items():
            root.put(path, (mode, blob))
            if path in ours:
                held[path.removeprefix(prefix)] = blob
    return root, held


def _pins(place: Place) -> tuple[Pin, ...]:
    """The features the destination has: one this move made before keeps its name, and no other
    name is free."""
    if not place.tip:
        return ()
    from fr.artifacts.clean_layout import clean_over
    from fr.artifacts.feature_kind import FeatureFileError

    try:
        made = unconverted._pins(place.repo, place.tip, place.base)
        copy = unconverted._copy(place.repo, place.tip, place.base, place.tip)
        index = clean_over(copy, place.placement).index
    except FeatureFileError as e:
        raise MoveError(
            f"fr placement move: refused: {place.name} at {place.tip[:12]} holds a feature that "
            f"cannot be read, and fr takes no name beside it: {forms.plain(str(e))}. Put that "
            "file right on the branch, then run this command again; nothing was written"
        ) from e
    known = {p.id for p in made}
    return (*made, *(Pin(i, (), frozenset()) for i in sorted(index.unavailable() - known)))


def _only_new(place: Place, held: Mapping[str, str], steps: Sequence[Step]) -> list[Step]:
    """*steps* without what the place already has; one it has otherwise is refused."""
    last: dict[str, Any] = {}
    for step in steps:
        last.update(step.puts)
    taken = sorted(p for p, put in last.items() if p in held and (put is None or held[p] != put[1]))
    if taken:
        raise HeldError(
            f"fr placement move: refused: {place.name} already holds {len(taken)} of these files "
            f"with other content ({forms.few(taken)}), and what a "
            "placement branch says of a feature is written once. The branch was written by an "
            "earlier move or an earlier use; nothing was written. Where nothing reads it yet, "
            f"{_put_aside(place)}" + ("" if place.base else ". Then run this command again")
        )
    new = (Step(s.when, s.message, {p: v for p, v in s.puts.items() if p not in held})
           for s in steps)  # fmt: skip
    return [s for s in new if s.puts]


def _put_aside(place: Place) -> str:
    """What takes the branch out of the way, as commands that can be run one after another. Never
    a commit on top that deletes the files: what its first version says of a feature is read from
    the whole history of the branch (`fr.placement.rows_stand`), so a second copy there would
    have two."""
    tip, branch = place.tip[:12], place.branch
    if place.base:
        line = _git(place.repo, "rev-list", "--first-parent", place.tip, "--", place.base)
        before = _sha(place.repo, f"{line.decode().split()[-1]}^")
        push = ["git", "-C", str(place.repo), "push", "origin",
                f"{before}:refs/heads/{branch}-again"]  # fmt: skip
        printable = all(word.isprintable() for word in push)
        what = f"`{shlex.join(push)}`" if before and printable else "push one"
        return (
            "start on a branch of the tracking repository that does not have them "
            f"({what}), and give `--tracking` with that branch in place of {forms.plain(branch)}"
        )
    steps = [
        ["git", "push", "origin", f"{tip}:refs/heads/{branch}-before"],
        ["git", "push", "origin", "--delete", branch],
    ]
    if _sha(place.repo, f"refs/heads/{branch}") is not None:
        at = ""
        for row in _git(place.repo, "worktree", "list", "--porcelain").decode().splitlines():
            if row.startswith("worktree "):
                at = row.removeprefix("worktree ")
            elif row == f"branch refs/heads/{branch}":
                steps.append(["git", "worktree", "remove", at])
        steps.append(["git", "branch", "-m", branch, f"{branch}-before"])
    said = ", ".join(
        f"`{shlex.join(step)}`" if "".join(step).isprintable() else "remove that branch's worktree"
        for step in steps
    )
    return f"rename that branch, on origin and here: {said}"


def _commit(
    place: Place, store: Store, steps: list[Step], root: Directory, when: int,
    say: Callable[[str], str],
) -> str:  # fmt: skip
    from fr.placement.readme import README_TEXT

    parent = commit_steps(store, steps, root, place.at, place.tip or None, say)
    readme = ("100644", store.add("blob", README_TEXT.encode()))
    before = root.sha(store)
    root.put(place.at(paths.README_FILE), readme)
    if root.sha(store) != before:
        last = Step(when, README_MESSAGE, {paths.README_FILE: readme})
        parent = commit_steps(store, [last], root, place.at, parent, say)
    if parent is None:
        raise MoveError("fr placement move: nothing to copy (no fr artifact found)")
    store.write()
    _git(place.repo, "update-ref", KEEP_REF, parent)
    return parent


def _carries_config(place: Place, commit: str) -> bool:
    """A quiet move may have only configuration to carry. Its memory starts with the README."""
    from fr.config.migrate import quiet_carries
    from fr.config.space import SPACE_DIR

    if place.placement != paths.QUIET:
        return False
    top = f"{SPACE_DIR}/"
    return any(
        p == paths.SWITCH_SETTINGS or quiet_carries(p.removeprefix(top))
        for p in _tree(place.repo, commit, top)
    )


def of_repo(place: Place, source: Source, commit: str, say: Callable[[str], str]) -> Written:
    """The artifacts of a repository, *source*, read at *commit*, on the branch *place*."""
    store = Store(place.repo, commit)
    tree, modes = source.tree(lambda data: store.add("blob", data))
    if not tree.files and not _carries_config(place, commit):
        raise MoveError("fr placement move: nothing to copy (no fr artifact found)")
    try:
        joined = join(tree, _pins(place))
        if source.regroup(joined):
            tree, modes = source.tree(lambda data: store.add("blob", data))
            joined = join(tree, _pins(place))
    except JoinError as e:
        reasons = "; ".join(forms.plain(source.said(r)) for r in e.reasons)
        raise MoveError(
            "fr placement move: refused: a file has no place on a placement branch, and fr "
            f"puts none where nobody would look for it: {reasons}. Move it out of fr's "
            "directories, or put it right, on the default branch; nothing was written"
        ) from e
    root, held = _held(place)
    steps = Chain(_Tree(place.repo, modes), store, joined).steps()
    steps = _only_new(place, held, steps)
    return Written(_commit(place, store, steps, root, source.when, say), joined)


# --- features that are in the clean layout ------------------------------------------------------


def of_features(
    place: Place, repo: Path, tip: str, base: str, tops: Sequence[str],
    say: Callable[[str], str],
) -> Written:  # fmt: skip
    """The directories *tops* (below the root *base* of the commit *tip* of *repo*), each as it is
    there: every version of every file with the date it had, so that what merged is still what
    each feature held at its merge."""
    store = Store(place.repo, tip)
    ordered = _by_date([(s.when, s) for s in _versions(store, repo, tip, base, top)]
                       for top in tops)  # fmt: skip
    root, held = _held(place)
    ordered = _only_new(place, held, ordered)
    when = max((s.when for s in ordered), default=0)
    return Written(_commit(place, store, ordered, root, when, say))


def of_run(
    place: Place, repo: Path, tip: str, base: str, top: str, when: int, say: Callable[[str], str]
) -> Written:
    """The directory *top* (below *base*) as the commit *tip* of a tracking repository has it, in
    one step dated *when*. More people may read *place* than that repository: a text that was
    taken out there, its dates and what its commits say stay where they are."""
    from fr.artifacts.view import _objects

    prefix = f"{base}/" if base else ""
    now = _tree(repo, tip, f"{prefix}{top}/")
    refuse_links(now, f"{prefix}{top} at {tip[:12]}")
    store = Store(place.repo, tip)
    puts: dict[str, tuple[str, str] | None] = {}
    for (name, (mode, blob)), got in zip(
        now.items(), _objects(repo, [b for _, b in now.values()]), strict=True
    ):
        if got is None:
            raise MoveError(f"fr placement move: {name} ({blob[:12]}) cannot be read in {repo}")
        puts[name.removeprefix(prefix)] = mode, store.add("blob", got[2])
    root, held = _held(place)
    steps = _only_new(place, held, [Step(when, f"chore(fr): {top}", puts)])
    return Written(_commit(place, store, steps, root, when, say))


def _by_date[T](each: Iterable[Sequence[tuple[int, T]]]) -> list[T]:
    """The entries of several lists by their dates, each list in its own order: the dates of one
    need not go on only forward, for another machine's clock made some."""
    dated: list[tuple[int, int, int, T]] = []
    for n, entries in enumerate(each):
        at = 0
        for m, (when, entry) in enumerate(entries):
            at = max(at, when)
            dated.append((at, n, m, entry))
    return [entry for *_, entry in sorted(dated, key=lambda d: d[:3])]


def _versions(store: Store, repo: Path, tip: str, base: str, top: str) -> list[Step]:
    """What the directory *top* held, one step for each commit that changed it, oldest first."""
    from fr.artifacts.view import _objects

    prefix = f"{base}/" if base else ""
    where = f"{prefix}{top}"
    now = _tree(repo, tip, f"{where}/")
    refuse_links(now, f"{where} at {tip[:12]}")
    history = refhistory.history(repo, tip)
    parent, _, entry = where.rpartition("/")
    below = [(parent, entry)] if parent else [(where, e) for e in sorted(history.entries(where))]
    shown = _by_date([(c.when, (c, names)) for c, names in [*history.shown(*at)][::-1]]
                     for at in below)  # fmt: skip
    asked = [(c, n) for c, names in shown for n in names]
    found = dict(zip(asked, _objects(repo, [f"{c.sha}:{n}" for c, n in asked]), strict=True))
    state: dict[str, str] = {}
    out: list[Step] = []
    for commit, names in shown:
        puts: dict[str, tuple[str, str] | None] = {}
        for name in names:
            got = found[commit, name]
            if got is None or got[1] != b"blob":
                if state.pop(name, None) is not None:
                    puts[name.removeprefix(prefix)] = None
                continue
            state[name] = store.add("blob", got[2])
            puts[name.removeprefix(prefix)] = now.get(name, ("100644", ""))[0], state[name]
        if puts:
            out.append(Step(commit.when, f"chore(fr): {top}", puts))
    late = {n: v for n, v in now.items() if state.get(n) != v[1]}  # what a merge made of it
    gone = [n for n in state if n not in now]
    if late or gone:
        texts = _objects(repo, [blob for _, blob in late.values()])
        last: dict[str, tuple[str, str] | None] = {n.removeprefix(prefix): None for n in gone}
        for (name, (mode, blob)), got in zip(late.items(), texts, strict=True):
            if got is None:
                raise MoveError(f"fr placement move: {name} ({blob[:12]}) cannot be read in {repo}")
            last[name.removeprefix(prefix)] = mode, store.add("blob", got[2])
        out.append(Step(history.commits[tip].when, f"chore(fr): {top}", last))
    return out


# --- the push --------------------------------------------------------------------------------


def published(place: Place, sha: str, now: str) -> bool:
    """Whether the remote's branch, at *now*, holds *sha*."""
    return bool(now) and (now == sha or (_sha(place.repo, now) is not None and _ok(
        place.repo, "merge-base", "--is-ancestor", sha, now)))  # fmt: skip


__all__ = [
    "KEEP_REF",
    "Place",
    "Written",
    "of_features",
    "of_repo",
    "of_run",
    "published",
    "refuse_old_form",
]

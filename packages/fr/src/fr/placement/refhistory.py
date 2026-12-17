"""Answers about MANY paths of one git history, from one read of it (gh#2024).

A question asked of git per merged feature costs a process per merged feature, and a repo
has hundreds. These two readers load a history once and answer the rest in memory:

- `RefHistory`: what `git log <commit> -- <path>` shows, for any feature or ledger root of a
  placement branch;
- `Ancestry`: which commits the product's default ref holds, and where each entered its
  first-parent line (`git merge-base --is-ancestor`, and the search over it).

Both answer what git answers, merges and unordered commit dates included
(`tests/unit/test_refhistory.py` holds them to git itself on random histories). A read git
cannot make raises `ViewUnreachable`, and so does a shallow clone: never a shorter history.
"""

from __future__ import annotations

import heapq
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final

from fr.artifacts.view import ViewUnreachable, _git


class ShallowHistory(ViewUnreachable):  # noqa: N818 - as its parent
    """The clone holds a part of the history only, so no answer from it is one."""


def whole(repo: Path, what: str) -> None:
    """Refuse a shallow clone: the commit its history is cut at looks like the first one, so
    neither the first version of a file nor the last commit before a merge can be told."""
    if _git(repo, ["rev-parse", "--is-shallow-repository"]).strip() != b"false":
        raise ShallowHistory(
            f"{repo} is a shallow clone, and {what} needs the whole history: fetch it "
            "(`git fetch --unshallow`), or check out with `fetch-depth: 0` in CI"
        )


@dataclass(frozen=True)
class Commit:
    sha: str
    tree: str
    when: int
    """The committer time, as `%ct`."""
    parents: tuple[str, ...]


Change = dict[int, list[str]]
"""Parent number -> the paths a commit holds differently from that parent. A commit with no
parent differs from the empty tree, as from its parent 0."""


@dataclass
class RefHistory:
    """Every commit *tip* reaches in *repo*."""

    repo: Path
    tip: str
    commits: dict[str, Commit]
    _line: dict[str, int]
    """Each commit from the tip down to the first merge (left out) or the root -> its place.
    Git's walk has one way to go there, so commits that leave a path alone are skipped."""
    _rest: str | None
    """That first merge, where the walk has to be replayed commit by commit."""
    _changes: dict[str, dict[str, dict[str, Change]]] = field(default_factory=dict)
    """Directory -> each entry of it -> commit -> what it changed there."""

    def shown(self, top: str, entry: str, below: str = "") -> Iterator[tuple[Commit, list[str]]]:
        """Each commit `git log --name-only --no-renames <tip> -- <top>/<entry>/<below>` shows,
        in its order, with the paths it names there (a merge names none). *top* is read
        whole, once, for all its entries."""
        if top not in self._changes:
            self._changes[top] = self._diffs(top)
        changes = self._changes[top].get(entry, {})
        if below:
            at = f"{top}/{entry}/{below.strip('/')}"  # a directory's files, or the one file
            base = f"{at}/"
            narrowed = {
                sha: {
                    n: kept
                    for n, ps in c.items()
                    if (kept := [p for p in ps if p.startswith(base) or p == at])
                }
                for sha, c in changes.items()
            }
            changes = {sha: c for sha, c in narrowed.items() if c}
        for sha in sorted((s for s in changes if s in self._line), key=self._line.__getitem__):
            yield self.commits[sha], changes[sha][0]
        if self._rest is None:
            return
        # git's own walk: the newest commit next, the first seen first among equals; a commit
        # that has the path as one of its parents has it is not shown, and only that parent
        # (the first such) is followed
        seen, count = {self._rest}, 0
        heap = [(-self.commits[self._rest].when, count, self._rest)]
        while heap:
            commit = self.commits[heapq.heappop(heap)[2]]
            change = changes.get(commit.sha, {})
            parents = commit.parents
            same = next((p for n, p in enumerate(parents) if n not in change), None)
            for parent in parents if same is None else (same,):
                if parent not in seen:
                    seen.add(parent)
                    count += 1
                    heapq.heappush(heap, (-self.commits[parent].when, count, parent))
            if same is None and (parents or change):
                yield commit, change[0] if len(parents) < 2 else []

    def last(self, top: str, entry: str, when: int) -> str | None:
        """`git log -1 --before=<when> <tip> -- <top>/<entry>`: the commit, or None."""
        return next((c.sha for c, _ in self.shown(top, entry) if c.when <= when), None)

    def written(self, top: str, entry: str, path: str) -> list[Commit]:
        """Every commit that gives *path* (*top*/*entry*, or a file below it) a content, or takes
        it away, as none of its parents has it. Unlike `shown`, no side of a merge is passed
        over: what a pushed merge would hide from `git log` is here."""
        if top not in self._changes:
            self._changes[top] = self._diffs(top)
        return [
            self.commits[sha]
            for sha, change in self._changes[top].get(entry, {}).items()
            if len(change) >= max(1, len(self.commits[sha].parents))
            and all(path in paths for paths in change.values())
        ]

    def named(self, top: str, entry: str) -> set[str]:
        """Every path below *top*/*entry* that any commit here changed: what the tip holds
        there, and what it no longer does."""
        if top not in self._changes:
            self._changes[top] = self._diffs(top)
        changes = self._changes[top].get(entry, {}).values()
        return {path for change in changes for paths in change.values() for path in paths}

    def entries(self, top: str) -> set[str]:
        """Every entry of the directory *top* that any commit here changed something in."""
        if top not in self._changes:
            self._changes[top] = self._diffs(top)
        return set(self._changes[top])

    def intact_freeze(
        self, top: str, entry: str, sha: str, when: int, path: str, record: str, owner: str
    ) -> bool:
        """A frozen file cannot omit a pre-cut write on a side history, or descend
        from a later write or a record of the merge, even under clock skew."""
        before: set[str] = set()
        after = {c.sha for c in self.written(top, entry, record)}
        # The whole feature freezes together. A descendant cannot predate a later
        # change anywhere in it, including a post-merge ledger or journal. A ledger
        # already present before this merge is not evidence against the snapshot.
        after.update(c for c in self._changes[top].get(entry, {}) if self.commits[c].when > when)
        for file in (path, owner):
            writes = self.written(top, entry, file)
            earlier = {c.sha for c in writes if c.when <= when}
            below = file.removeprefix(f"{top}/{entry}/")
            if not earlier.issubset(c.sha for c, _ in self.shown(top, entry, below)):
                return False
            before.update(earlier)
        return self._separates(sha, before, after)

    def _separates(self, sha: str, before: set[str], after: set[str]) -> bool:
        """Does *sha* reach all of *before* and none of *after*? A date alone cannot
        establish this across a merge or when a later commit has an earlier timestamp."""
        if sha in self._line:
            # Every commit off the leading line is reachable from its oldest member.
            position = self._line[sha]
            return all(self._line.get(c, position) >= position for c in before) and all(
                self._line.get(c, position) < position for c in after
            )
        seen: set[str] = set()
        todo = [sha]
        while todo:
            current = todo.pop()
            if current in after:
                return False
            if current not in seen:
                seen.add(current)
                todo.extend(self.commits[current].parents)
        return before <= seen

    def earliest(self, commits: Iterable[Commit]) -> list[Commit]:
        """Those of *commits* with none of the others among what they reach."""
        asked = {c.sha for c in commits}
        beyond = {sha for sha in asked if sha not in self._line}
        if not beyond:  # one line of commits: the last of it is the first that was made
            last = max(asked, key=self._line.__getitem__, default=None)
            return [self.commits[last]] if last is not None else []
        out = []
        for sha in sorted(beyond):  # each commit of the line reaches all of them
            seen, todo = {sha}, [sha]
            while todo:
                new = {p for p in self.commits[todo.pop()].parents if p not in seen}
                if new & beyond:
                    break
                seen |= new
                todo += new
            else:
                out.append(self.commits[sha])
        return out

    def _diffs(self, top: str) -> dict[str, dict[str, Change]]:
        """Every commit's changes below *top* against each of its parents, by the entry of
        *top* they sit in: one `git diff-tree` over pairs of trees."""
        empty = _git(self.repo, ["hash-object", "-t", "tree", "--stdin"], b"").decode().strip()
        pairs: dict[str, list[tuple[str, int]]] = {}  # "<old tree> <new tree>" -> who asks
        for c in self.commits.values():
            for n, old in enumerate([self.commits[p].tree for p in c.parents] or [empty]):
                if old != c.tree:
                    pairs.setdefault(f"{old} {c.tree}", []).append((c.sha, n))
        out: dict[str, dict[str, Change]] = {}
        if not pairs:
            return out
        listed = _git(
            self.repo,
            ["diff-tree", "--stdin", "-r", "-z", "--no-renames", "--name-only", "--", top],
            "".join(f"{pair}\n" for pair in pairs).encode(),
        )
        # each pair as it was asked, on a line of its own, then the paths it differs in, each
        # ended by a NUL; no path looks like a pair, for each starts with *top*, and is *top*
        # where one of the trees has a file there, which is no entry's change
        prefix, pos = f"{top}/", 0
        bare = f"{top}\0".encode()
        for pair, asking in pairs.items():
            head = pair.encode()
            if listed[pos : pos + len(head)] != head:
                raise ViewUnreachable(f"`git diff-tree` in {self.repo} lost the trees {pair}")
            pos += len(head) + 1
            while listed.startswith((prefix.encode(), bare), pos):
                end = listed.index(b"\0", pos)
                if end == pos + len(bare) - 1:
                    pos = end + 1
                    continue
                path = listed[pos:end].decode("utf-8", "surrogateescape")
                pos = end + 1
                entry = path.removeprefix(prefix).split("/", 1)[0]
                for sha, n in asking:
                    out.setdefault(entry, {}).setdefault(sha, {}).setdefault(n, []).append(path)
        if pos != len(listed):
            raise ViewUnreachable(f"`git diff-tree` in {self.repo} said more than it was asked")
        return out


_KEPT: dict[tuple[str, str], RefHistory] = {}
_KEPT_MAX: Final = 4


def clear() -> None:
    """Forget every history read (tests)."""
    _KEPT.clear()


def history(repo: Path, tip: str) -> RefHistory:
    """The history of the commit *tip* (a full sha) of *repo*, read once per process: what a
    commit reaches never changes, and a write in between moves the ref, so it is a miss."""
    key = (str(repo), tip)
    if key not in _KEPT:
        whole(repo, "what merged when on the placement branch")
        listed = _git(repo, ["rev-list", "--format=%T %ct %P", tip, "--"]).decode().splitlines()
        commits: dict[str, Commit] = {}
        for named, row in zip(listed[::2], listed[1::2], strict=True):
            tree, when, *parents = row.split()
            sha = named.removeprefix("commit ")
            commits[sha] = Commit(sha, tree, int(when), tuple(parents))
        line: dict[str, int] = {}
        at: str | None = tip
        while at is not None and len(commits[at].parents) < 2:
            line[at] = len(line)
            at = next(iter(commits[at].parents), None)
        while len(_KEPT) >= _KEPT_MAX:
            del _KEPT[next(iter(_KEPT))]
        _KEPT[key] = RefHistory(repo, tip, commits, line, at)
    return _KEPT[key]


def commit_times(repo: Path, shas: Iterable[str]) -> dict[str, int]:
    """Each commit of *shas* -> its committer time; one *repo* does not hold is left out."""
    asked = list(dict.fromkeys(shas))
    if not asked:
        return {}
    out = _git(
        repo,
        ["rev-list", "--no-walk=unsorted", "--timestamp", "--ignore-missing", "--stdin"],
        "".join(f"{s}\n" for s in asked).encode(),
    )
    return {sha: int(when) for when, sha in (row.split() for row in out.decode().splitlines())}


@dataclass(frozen=True)
class Ancestry:
    """The commits a tip holds, and the first-parent line they entered it by."""

    line: list[str]
    """The tip's first-parent history, oldest first."""
    entered: dict[str, int]
    """Each commit the tip holds -> the index in *line* of the first commit that holds it."""
    parents: dict[str, tuple[str, ...]]
    index: dict[str, int]
    """Each commit of *line* -> its index there."""
    beside: dict[str, tuple[str, ...]] = field(default_factory=dict)
    """Commits the tip does not hold (`beyond`) -> their parents."""

    @classmethod
    def read(cls, repo: Path, tip: str) -> Ancestry:
        rows = _git(repo, ["rev-list", "--parents", tip, "--"]).decode().splitlines()
        parents = {sha: tuple(rest) for sha, *rest in (row.split() for row in rows)}
        line = [tip]
        while parents[line[-1]]:
            line.append(parents[line[-1]][0])
        line.reverse()
        entered: dict[str, int] = {}
        for i, sha in enumerate(line):
            todo = [sha]
            while todo:
                at = todo.pop()
                if at not in entered:
                    entered[at] = i
                    todo += parents[at]
        return cls(line, entered, parents, {sha: i for i, sha in enumerate(line)})

    @staticmethod
    def beyond(repo: Path, tip: str, commits: Iterable[str]) -> dict[str, tuple[str, ...]]:
        """Every commit that *commits* reach and *tip* does not -> its parents."""
        asked = sorted(set(commits))
        if not asked:
            return {}
        stdin = "".join(f"{sha}\n" for sha in [*asked, f"^{tip}"]).encode()
        rows = _git(repo, ["rev-list", "--parents", "--stdin"], stdin).decode().splitlines()
        return {sha: tuple(rest) for sha, *rest in (row.split() for row in rows)}

    def contains(self, commit: str, of: str) -> bool | None:
        """Whether *commit* is *of* or an ancestor of it; None when neither the tip's history
        nor `beside` holds *of*."""
        if of not in self.entered:
            return self._contains_beside(commit, of)
        if commit not in self.entered:
            return False
        since, until = self.entered[commit], self.entered[of]
        if self.line[until] == of:
            return since <= until
        seen, todo = {of}, [of]
        while todo:
            at = todo.pop()
            if at == commit:
                return True
            for p in self.parents[at]:
                if p not in seen and self.entered[p] >= since:
                    seen.add(p)
                    todo.append(p)
        return False

    def _contains_beside(self, commit: str, of: str) -> bool | None:
        if of not in self.beside:
            return None
        seen, todo = {of}, [of]
        while todo:
            at = todo.pop()
            if at == commit:
                return True
            if at in self.entered:
                if self.contains(commit, at):
                    return True
            elif at not in self.beside:
                return None
            else:
                new = [p for p in self.beside[at] if p not in seen]
                seen.update(new)
                todo += new
        return False


__all__ = [
    "Ancestry",
    "Commit",
    "RefHistory",
    "ShallowHistory",
    "clear",
    "commit_times",
    "history",
    "whole",
]

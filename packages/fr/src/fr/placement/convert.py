"""The old quiet layout as the clean one, built as commits (spec 2026-12-12-fr-branch-layout
R14-R16, R20, section E).

`build(repo, tip)` reads the tree and the history of one commit of the placement branch, asks
`fr.placement.join` what belongs together, and writes a chain of commits of its own that starts
from nothing: one commit per feature, dated as the old commit its files froze at, then one for
each record made after a merge, with its own date. The last is a merge commit with the clean
tree, whose first parent is *tip* and whose second is the chain. So git's answer to "what did
this path hold at that time" is the old one, and the branch read along first parents holds no
half-converted tree.

It makes objects and nothing else: no ref moves, no worktree is touched, nothing is pushed.
They are written as one pack in one process, and only those the repository lacks.

The same tip gives the same commits, in any process and on any machine: the author, the
committer, the time zone and the messages are fixed here, every date is an old commit's, and
every order is sorted. What else it reads is the product's history: when each merge commit a
feature records was made, which no machine can answer differently, and the default branch's
name. `needs` says which merge commits this clone did not hold, so a cached answer is not
trusted once it does (`Built`).

Pure of the CLI: no `typer`, no console, no `fr.commands`. A refusal is a `SettingsError`
naming the file; there is never a partial answer.
"""

from __future__ import annotations

import hashlib
import json
import re
import struct
import zlib
from collections import Counter
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Final, Protocol

import yaml

from fr.artifacts import paths
from fr.artifacts.bookkeeping import FilesBookkeeping, Item, is_full_sha
from fr.artifacts.clean_index import AFTER, FORMERLY_FILE, MERGED_FILE, REPO_DIR
from fr.artifacts.feature_kind import RepoFormerly, render_feature, render_repo_formerly
from fr.artifacts.layout import FEATURE_FILE
from fr.artifacts.view import ViewUnreachable, _git, _objects, _Trees
from fr.placement import refhistory
from fr.placement.join import (
    KEPT,
    Joined,
    JoinError,
    Late,
    OldDirectory,
    OldFile,
    OldTree,
    Placed,
    State,
    Version,
    classify,
    join,
    lost,
    names_others,
    only_moved,
    read_old,
    says_progress,
)
from fr.placement.pins import Pin
from fr.settings import SettingsError

ENGINE: Final = 8
"""Moves whenever the same tip would give other commits: a cached answer names it."""
IDENTITY: Final = "fr <fr@fr.invalid>"
"""The author and committer of every commit: no person's, and no address there could be."""
_FILE: Final = "100644"
_PROGRAM: Final = "100755"
DIRECTORY: Final = "40000"
_ENTRY: Final = b"<!-- fr:journal "
"""How an entry of a journal starts, on a line of its own."""


@dataclass(frozen=True)
class Built:
    """One built conversion."""

    sha: str
    """The merge commit: first parent the old tip, second the chain, its tree the clean one."""
    chain: str
    joined: Joined
    needs: tuple[str, ...]
    """The merge commits features record that the product's clone does not hold."""
    default_branch: str | None


# --- reading the old tree ---------------------------------------------------------------------


@dataclass
class _Source:
    """One commit of the placement branch, with the directory the placement's root is at."""

    repo: Path
    tip: str
    base: str
    product: Path
    default_branch: str | None
    merges: Mapping[str, str] = field(default_factory=dict)
    """Old directory -> its merge, where git alone knows it and no record was written yet."""
    modes: dict[str, str] = field(default_factory=dict)
    """Path below the root -> its mode."""
    blobs: dict[str, str] = field(default_factory=dict)
    needs: list[str] = field(default_factory=list)

    def at(self, rel: str) -> str:
        return f"{self.base}/{rel}" if self.base else rel

    def read(self) -> OldTree:
        self._list()
        history = refhistory.history(self.repo, self.tip)
        changed = self._changes(history)
        ids = sorted({r.split("/")[1] for r in self.blobs
                      if r.startswith(f"{paths.FEATURES_DIR}/") and r.count("/") > 1}
                     | {r.split("/")[1] for r in self.blobs
                        if r.startswith(f"{paths.LEDGER_DIR}/") and r.count("/") > 1})  # fmt: skip
        versions = self._versions(changed, history.commits[self.tip].when)
        inside: dict[str, list[str]] = {}
        for rel in versions:
            top, fid, rest = (*rel.split("/", 2), "", "")[:3]
            if top == paths.FEATURES_DIR and rest:
                inside.setdefault(fid, []).append(rel)
        records = {f: FilesBookkeeping(Path(paths.FEATURES_DIR) / f) for f in ids}
        items: tuple[Item, ...] = ("owner", "base", "heads", "merged")
        kept = {(f, item): records[f].where(item).as_posix() for f in ids for item in items}
        was = self._was(history, {f: [kept[f, item] for item in items[:3]] for f in ids})
        recorded = self._recorded(history, {f: kept[f, "merged"] for f in ids})
        gone = self._gone(history)
        records_of = {vs[-1].blob for vs in recorded.values() if vs}
        waits = {blob for blob, t in self._texts(records_of).items() if only_moved(t)}
        waits = {fid for fid, vs in recorded.items() if vs and vs[-1].blob in waits}
        read = {
            rel
            for rel in self.blobs
            if names_others(rel)
            or (rel.split("/")[1:2] and rel.split("/")[1] in waits and says_progress(rel))
        }
        runs = {rel: rel.split("/")[1] for rel in sorted(self.blobs) if _STEALTH_HEAD.match(rel)}
        texts = self._texts(
            [v.blob for vs in recorded.values() for v in vs]
            + [self.blobs[rel] for rel in runs]
            + [b for states in was.values() for _, held in states for b in held.values()]
            + [self.blobs[rel] for rel in kept.values() if rel in self.blobs]
            + [self.blobs[rel] for rel in sorted(read)]
            + [f.versions[-1].blob for f in gone if names_others(f.path)]
        )

        def text(rel: str) -> str | None:
            return texts.get(self.blobs.get(rel, ""))

        pushed: dict[str, list[str]] = {}
        for rel, fid in runs.items():
            pushed.setdefault(fid, []).extend(_product_head(text(rel)))

        def state(fid: str, when: int, held: Mapping[str, str]) -> State:
            owner, base, heads = (
                texts.get(held.get(kept[fid, item], "")) for item in items[:3]
            )  # fmt: skip
            return State(when, owner, next(iter(_lines(base)), None), tuple(_lines(heads)))

        merged = {
            fid: _last_merged([texts[v.blob] for v in recorded[fid]]) or self.merges.get(fid)
            for fid in ids
        }
        named = [sha for sha in merged.values() if sha is not None]
        times = refhistory.commit_times(self.product, named) if named else {}
        self.needs = sorted({sha for sha in named if sha not in times})
        frozen = {
            fid: history.last(self.at(paths.FEATURES_DIR), fid, times[sha])
            for fid, sha in merged.items()
            if sha is not None and sha in times
        }
        trees = self._trees({fid: sha for fid, sha in frozen.items() if sha is not None})
        directories = []
        for fid in ids:
            sha, froze = merged[fid], frozen.get(fid)
            mine = [versions[rel][0] for rel in inside.get(fid, ())]
            directories.append(
                OldDirectory(
                    id=fid,
                    branch=text(kept[fid, "owner"]),
                    base=next(iter(_lines(text(kept[fid, "base"]))), None),
                    heads=tuple(
                        dict.fromkeys([*_lines(text(kept[fid, "heads"])), *pushed.get(fid, ())])
                    ),
                    records=tuple((v.when, texts[v.blob]) for v in recorded[fid]),
                    merged=sha if sha in times else None,
                    absent=sha if sha not in times else None,
                    frozen_at=history.commits[froze].when if froze is not None else None,
                    frozen=trees.get(fid, {}),
                    born=min((v.when for v in mine), default=history.commits[self.tip].when),
                    earlier=tuple(state(fid, when, held) for when, held in was[fid][:-1]),
                )
            )  # fmt: skip
        # what a file names is read from the version that takes its place: of one that changed
        # after its feature merged, the frozen one
        stood = {
            rel: blob
            for fid, tree in trees.items()
            for inside, blob in tree.items()
            if (rel := f"{paths.FEATURES_DIR}/{fid}/{inside}") in self.blobs
            and blob != self.blobs[rel] and names_others(rel)
        }  # fmt: skip
        texts |= self._texts(stood.values())
        files = [
            OldFile(rel, versions[rel], texts.get(stood.get(rel, self.blobs[rel]))
                    if rel in read else None)
            for rel in sorted(self.blobs)
        ]  # fmt: skip
        back: dict[str, Version] = {}
        dirs = {d.id: d for d in directories}
        for fid, rel in lost(directories, self.blobs):
            blob, when = dirs[fid].frozen[rel], dirs[fid].frozen_at
            back[f"{paths.FEATURES_DIR}/{fid}/{rel}"] = Version(when or 0, blob)
        texts |= self._texts(v.blob for rel, v in back.items() if names_others(rel))
        files += [OldFile(rel, (v,), texts.get(v.blob)) for rel, v in sorted(back.items())]
        files += [
            OldFile(f.path, f.versions, texts.get(f.versions[-1].blob), f.gone)
            for f in gone
            if f.path not in back and not self._has_frozen(f.path, dirs)
        ]
        return OldTree(tuple(directories), tuple(files), self.default_branch)

    @staticmethod
    def _has_frozen(rel: str, dirs: Mapping[str, OldDirectory]) -> bool:
        """Whether the gone file *rel* is of a directory that froze: `join.lost` answers for
        those, by what it froze."""
        top, fid, _ = rel.split("/", 2)
        return top == paths.FEATURES_DIR and dirs[fid].frozen_at is not None

    def _was(
        self, history: refhistory.RefHistory, files: Mapping[str, Sequence[str]]
    ) -> dict[str, list[tuple[int, dict[str, str]]]]:
        """Directory -> each state that *files*, a few of its files, were in: (the commit's
        date, {path: blob}), oldest first. The last is the tip's."""
        asked: dict[str, list[tuple[refhistory.Commit, list[str]]]] = {}
        for fid, named in files.items():
            wanted = {self.at(rel) for rel in named}
            asked[fid] = [(c, [n for n in names if n in wanted])
                          for c, names in history.shown(self.at(paths.FEATURES_DIR), fid)
                          if not wanted.isdisjoint(names)]  # fmt: skip
        every = [(c.sha, n) for fid in files if len(asked[fid]) > 1
                 for c, names in asked[fid] for n in names]  # fmt: skip
        found = dict(zip(every, self._kinds([f"{sha}:{n}" for sha, n in every]), strict=True))
        cut = len(self.at(""))
        out: dict[str, list[tuple[int, dict[str, str]]]] = {}
        for fid, named in files.items():
            states: list[tuple[int, dict[str, str]]] = []
            for commit, names in reversed(asked[fid]) if len(asked[fid]) > 1 else ():
                held = dict(states[-1][1]) if states else {}
                for n in names:
                    blob = found[commit.sha, n]
                    if blob is None:
                        held.pop(n[cut:], None)
                    else:
                        held[n[cut:]] = blob
                states.append((commit.when, held))
            now = {rel: self.blobs[rel] for rel in named if rel in self.blobs}
            if len(asked[fid]) == 1:  # nobody changed it
                states = [(asked[fid][0][0].when, now)]
            elif not states or states[-1][1] != now:  # what a merge made of it
                states.append((history.commits[self.tip].when, now))
            out[fid] = states
        return out

    def _recorded(
        self, history: refhistory.RefHistory, files: Mapping[str, str]
    ) -> dict[str, tuple[Version, ...]]:
        """Directory -> each version of its merge records, oldest first, whether or not the tip
        still holds the file: fr only adds to it."""
        states = self._was(history, {fid: [rel] for fid, rel in files.items()})
        out = {}
        for fid, rel in files.items():
            each = [Version(when, held[rel]) for when, held in states[fid] if rel in held]
            out[fid] = tuple(v for n, v in enumerate(each) if n == 0 or each[n - 1].blob != v.blob)
        return out

    def _gone(self, history: refhistory.RefHistory) -> list[OldFile]:
        """The acceptance fragments that were there and are not at the tip, with the date each
        was taken away: those of a directory, and those of a ledger, which may be gone whole
        with its only file."""
        held: list[tuple[str, list[refhistory.Commit]]] = []
        there = {classify(rel.split("/", 2)[2]) for rel in self.blobs
                 if rel.startswith(f"{paths.FEATURES_DIR}/") and rel.count("/") > 1}  # fmt: skip
        live = {rel.split("/")[1] for rel in self.blobs if rel.startswith(f"{paths.FEATURES_DIR}/")}
        for top in (paths.FEATURES_DIR, paths.LEDGER_DIR):
            for entry in sorted(history.entries(self.at(top))):
                if entry not in live:  # a directory that is gone whole, or a ledger of none
                    continue
                by: dict[str, list[refhistory.Commit]] = {}
                for commit, names in history.shown(self.at(top), entry):
                    for name in names:
                        by.setdefault(name[len(self.at("")) :], []).append(commit)
                for rel, commits in sorted(by.items()):
                    kind = classify(rel.split("/", 2)[2]) if rel.count("/") > 1 else None
                    if rel in self.blobs or kind is None or kind[0] != "acceptance-fragment":
                        continue
                    moved = top == paths.FEATURES_DIR and kind in there
                    if not moved and _unusable(rel, _FILE) is None:
                        held.append((rel, commits))
        found = iter(self._kinds([f"{c.sha}:{self.at(rel)}" for rel, cs in held for c in cs]))
        out = []
        for rel, commits in held:
            blobs = [(c.when, next(found)) for c in commits][::-1]
            versions = tuple(Version(when, blob) for when, blob in blobs if blob is not None)
            if versions:
                # the rows of no feature never freeze, and nobody takes them away
                legacy = rel.startswith(f"{paths.FEATURES_DIR}/") and rel.endswith("/legacy.yaml")
                out.append(OldFile(rel, versions, None, None if legacy else blobs[-1][0]))
        return out

    def _list(self) -> None:
        """The tree at the tip. Whoever can push it can put a link, or another repository's
        commit, where a file belongs: no clean path is ever made of one, so it is refused by
        name."""
        listed = _git(
            self.repo,
            [
                "ls-tree",
                "-r",
                "-z",
                "--end-of-options",
                self.tip,
                "--",
                f"{self.base}/" if self.base else ".",
            ],
        )
        problems: list[str] = []
        for raw in listed.split(b"\0"):
            if not raw:
                continue
            meta, _, name = raw.partition(b"\t")
            mode, _, blob = meta.decode().split()
            path = name.decode("utf-8", "surrogateescape")
            rel = path.removeprefix(f"{self.base}/") if self.base else path
            why = _unusable(rel, mode)
            if why is not None:
                problems.append(f"{path!r}: {why}")
                continue
            self.modes[rel], self.blobs[rel] = mode, blob
        if problems:
            raise JoinError(problems)

    def _changes(self, history: refhistory.RefHistory) -> dict[str, list[refhistory.Commit]]:
        """Path below the root -> the commits that changed it, newest first."""
        out: dict[str, list[refhistory.Commit]] = {}
        cut = len(self.base) + 1 if self.base else 0
        entries = sorted({tuple(r.split("/", 2)[:2]) for r in self.blobs if "/" in r})
        for top, entry in entries:
            for commit, names in history.shown(self.at(top), entry):
                for name in names:
                    out.setdefault(name[cut:], []).append(commit)
        return out

    def _versions(
        self, changed: Mapping[str, list[refhistory.Commit]], last: int
    ) -> dict[str, tuple[Version, ...]]:
        """What each file of the tip held, from one commit on to the next, oldest first."""
        asked = [(rel, c) for rel in self.blobs for c in changed.get(rel, ())
                 if len(changed[rel]) > 1]  # fmt: skip
        held = self._kinds([f"{c.sha}:{self.at(rel)}" for rel, c in asked])
        out: dict[str, list[Version]] = {}
        for (rel, commit), found in zip(asked, held, strict=True):
            if found is not None:  # a commit that deleted it gives no version
                out.setdefault(rel, []).insert(0, Version(commit.when, found))
        for rel, blob in self.blobs.items():
            if len(changed.get(rel, ())) == 1:
                out[rel] = [Version(changed[rel][0].when, blob)]
            elif not out.get(rel) or out[rel][-1].blob != blob:  # what a merge made of it
                out.setdefault(rel, []).append(Version(last, blob))
        return {
            rel: tuple(v for n, v in enumerate(vs) if n == 0 or vs[n - 1].blob != v.blob)
            for rel, vs in out.items()
        }

    def _kinds(self, names: Sequence[str]) -> list[str | None]:
        """The id of the blob each of *names* names, in one process; None for what is none."""
        if not names:
            return []
        query = "".join(f"{n}\n" for n in names).encode("utf-8", "surrogateescape")
        rows = _git(self.repo, ["cat-file", "--batch-check"], query).split(b"\n")[: len(names)]
        out: list[str | None] = []
        for row in rows:  # what is not there is echoed, and its name may look like an answer
            oid, _, rest = row.decode("utf-8", "surrogateescape").partition(" ")
            is_blob = (
                is_full_sha(oid) and rest.startswith("blob ") and not rest.endswith(" missing")
            )
            out.append(oid if is_blob else None)
        return out

    def _texts(self, blobs: Iterable[str]) -> dict[str, str]:
        asked = list(dict.fromkeys(blobs))
        out: dict[str, str] = {}
        for blob, found in zip(asked, _objects(self.repo, asked), strict=True):
            if found is None:  # a tree names it: it is missing, not empty
                raise ViewUnreachable(f"the file {blob} cannot be read in {self.repo}")
            out[blob] = found[2].decode("utf-8", "surrogateescape")
        return out

    def _trees(self, at: Mapping[str, str]) -> dict[str, dict[str, str]]:
        """Directory -> {path below it: blob} at the commit it froze at; read a level at a
        time, so the processes do not grow with the directories."""
        trees = _Trees(self.repo)
        roots = {fid: f"{sha}:{self.at(paths.FEATURES_DIR)}/{fid}" for fid, sha in at.items()}
        level = set(roots.values())
        while level:
            trees.load(level)
            level = {oid for name in level for _, oid, is_tree in trees.held.get(name, ())
                     if is_tree and oid not in trees.held}  # fmt: skip

        def below(name: str, prefix: str) -> Iterator[tuple[str, str]]:
            for step, oid, is_tree in trees.held.get(name, ()):
                if is_tree:
                    yield from below(oid, f"{prefix}{step}/")
                else:
                    yield f"{prefix}{step}", oid

        found = {fid: dict(below(root, "")) for fid, root in roots.items()}
        known = set(self.blobs.values())
        doubtful = sorted({b for tree in found.values() for b in tree.values()} - known)
        real = {b for b in self._kinds(doubtful) if b is not None} | known
        return {f: {p: b for p, b in tree.items() if b in real} for f, tree in found.items()}


def _unusable(rel: str, mode: str) -> str | None:
    if any(ord(c) < 32 or ord(c) == 127 or 0xD800 <= ord(c) <= 0xDFFF for c in rel):  # noqa: PLR2004
        return "its name is not plain text"
    if mode == "120000":
        return "it is a link, and no file of the clean layout is made from one"
    if mode not in (_FILE, _PROGRAM):
        return "it is no file (another repository's commit, or a mode git no longer writes)"
    return None


def _lines(text: str | None) -> list[str]:
    return [line.strip() for line in (text or "").splitlines() if line.strip()]


_STEALTH_HEAD: Final = re.compile(
    rf"{paths.FEATURES_DIR}/[^/]+/{re.escape(paths.KIND_DIRS['run'])}/[^/]+\.stealth\.json$"
)
"""Where stealth recorded the head it pushed: beside the run's cursor, in no `HEADS`."""


def _product_head(text: str | None) -> list[str]:
    """The pushed head a run's stealth file names, as the reader of the old layout takes it:
    one it cannot read names none, and the file itself is kept either way."""
    try:
        head = json.loads(text or "").get("product_head")
    except ValueError, AttributeError:
        return []
    return [head] if isinstance(head, str) and is_full_sha(head) else []


def _last_merged(texts: Sequence[str]) -> str | None:
    """The product commit the last merge record names, when it is a full commit id. *texts* are
    the versions of the records, oldest first: fr only adds to them, so one that does not go on
    from the last that could be read says nothing of where the directory froze."""
    from fr.placement.merged import parse_cache

    last: list[Any] = []
    said: str | None = None
    for text in texts:
        try:
            rows = read_old(text) or []
        except ValueError:
            continue
        if isinstance(rows, list) and rows[: len(last)] == last:
            last, said = rows, text
    records = parse_cache(said)[0] if said is not None else []
    return records[-1].merged if records and is_full_sha(records[-1].merged) else None


# --- objects ------------------------------------------------------------------------------------


class Store:
    """The objects of the conversion: each is named here, and written at the end, together."""

    def __init__(self, repo: Path, tip: str) -> None:
        self.repo = repo
        self._hash: Callable[..., hashlib._Hash] = (
            hashlib.sha256 if len(tip) == 64 else hashlib.sha1  # noqa: PLR2004
        )
        self.made: dict[str, tuple[str, bytes]] = {}

    def add(self, kind: str, data: bytes) -> str:
        sha = self._hash(f"{kind} {len(data)}\0".encode() + data).hexdigest()
        self.made[sha] = (kind, data)
        return sha

    def tree(self, entries: Mapping[str, tuple[str, str]]) -> str:
        """The tree of *entries*, name -> (mode, id), in git's order."""
        rows = sorted(
            (name.encode("utf-8", "surrogateescape"), mode, oid)
            for name, (mode, oid) in entries.items()
        )
        rows.sort(key=lambda r: r[0] + (b"/" if r[1] == DIRECTORY else b""))
        return self.add(
            "tree", b"".join(m.encode() + b" " + n + b"\0" + bytes.fromhex(o) for n, m, o in rows)
        )

    def commit(self, tree: str, parents: Sequence[str], when: int, message: str) -> str:
        who = f"{IDENTITY} {when} +0000"
        lines = [f"tree {tree}", *(f"parent {p}" for p in parents)]
        lines += [f"author {who}", f"committer {who}"]
        return self.add("commit", ("\n".join(lines) + f"\n\n{message}\n").encode())

    def write(self) -> None:
        """Every object the repository lacks, as one pack: one process to ask, one to write.
        git moves a checked pack into place whole, so a run that is stopped leaves nothing
        half-written, and two at once write the same thing."""
        names = sorted(self.made)
        asked = "".join(f"{n}\n" for n in names).encode()
        rows = _git(self.repo, ["cat-file", "--batch-check"], asked).splitlines()
        missing = [n for n, row in zip(names, rows, strict=True) if row.endswith(b" missing")]
        if not missing:
            return
        body = [b"PACK" + struct.pack(">II", 2, len(missing))]
        types = {"commit": 1, "tree": 2, "blob": 3}
        for name in missing:
            kind, data = self.made[name]
            size, first = len(data) >> 4, (types[kind] << 4) | (len(data) & 15)
            head = bytearray()
            while size:
                head.append(first | 0x80)
                first, size = size & 0x7F, size >> 7
            head.append(first)
            body.append(bytes(head) + zlib.compress(data, 6))
        pack = b"".join(body)
        _git(self.repo, ["index-pack", "--stdin", "--strict"], pack + self._hash(pack).digest())


# --- what each commit holds --------------------------------------------------------------------


@dataclass
class Step:
    """One commit of the chain: what it puts at each path."""

    when: int
    message: str
    puts: dict[str, Put] = field(default_factory=dict)
    """Path below the root -> (mode, blob), or None where the file was taken away."""


Put = tuple[str, str] | None
_Row = tuple[int, int, int, Mapping[str, Put]]
"""(the newest date so far, the place among those of that date, the commit's own date, what it
puts where)."""


def _in_order(dates: Iterable[int], after: tuple[int, int] = (-1, 0)) -> Iterator[tuple[int, int]]:
    """For each of *dates*, in the order things happened: (the newest so far, its place among
    those of that date). The clock of whoever commits may go back, and then the order of the
    commits is not the order of their dates."""
    newest, n = after
    for when in dates:
        newest, n = (when, 0) if when > newest else (newest, n + 1)
        yield newest, n


def _blocks(data: bytes) -> tuple[bytes, list[bytes]]:
    """(what stands before the first entry of a journal, each entry)."""
    starts = [n for n in _find(data, _ENTRY) if n == 0 or data[n - 1 : n] == b"\n"]
    if not starts:
        return data, []
    return data[: starts[0]], [data[a:b] for a, b in zip(starts, [*starts[1:], len(data)])]


def _find(data: bytes, what: bytes) -> Iterator[int]:
    at = data.find(what)
    while at >= 0:
        yield at
        at = data.find(what, at + 1)


def split_journal(frozen: bytes, later: bytes) -> bytes | None:
    """The journal that holds the entries *later* has after those of *frozen*, under the same
    heading; None when *later* is not *frozen* with entries added (an entry changed, or went),
    so nothing may be told apart."""
    _, old = _blocks(frozen)
    head, new = _blocks(later)
    if len(new) <= len(old) or [b.rstrip() for b in new[: len(old)]] != [b.rstrip() for b in old]:
        return None
    return head + b"".join(new[len(old) :])


def _joined_journal(parts: Sequence[bytes]) -> bytes:
    """One journal of *parts*, in order, under the first one's heading."""
    head, _ = _blocks(parts[0])
    entries = [b.rstrip() + b"\n" for part in parts for b in _blocks(part)[1]]
    return head + b"\n".join(entries)


def joined_journal(parts: Sequence[str]) -> str:
    """One journal of *parts*, in order, under the first one's heading."""
    raw = [p.encode("utf-8", "surrogateescape") for p in parts]
    return _joined_journal(raw).decode("utf-8", "surrogateescape")


class _Amendments:
    """The amendments of several files as one list, each where it first came."""

    def __init__(self) -> None:
        self.held: list[tuple[int, Any]] = []

    def put(self, source: int, now: Sequence[Any]) -> None:
        """File *source* holds the amendments *now*: those it had go on, the new ones follow."""
        left = list(now)
        kept = []
        for n, amendment in self.held:
            if n != source:
                kept.append((n, amendment))
            elif amendment in left:
                left.remove(amendment)
                kept.append((n, amendment))
        self.held = kept + [(source, a) for a in left]

    def all(self) -> list[Any]:
        return [a for _, a in self.held]


def _fragment(text: bytes) -> dict[str, Any]:
    """*text* as rows and amendments; `ValueError` when it is none."""
    data = read_old(text.decode()) or {}
    if not isinstance(data, dict) or not isinstance(data.get("amendments") or [], list):
        raise ValueError("it is no list of rows and amendments")
    return data


def _with_amendments(rows: bytes, added: bytes, names: str) -> bytes:
    """The legacy rows with the amendments recorded for them after their merge. The text of
    both is kept where that gives exactly what they held; else what they held is written."""
    try:
        base, more = _fragment(rows), _fragment(added)
    except ValueError as e:
        raise JoinError([f"{names}: its amendments cannot be added: {e}"]) from e
    if not more.get("amendments"):
        return rows
    wanted = {**base, "amendments": [*(base.get("amendments") or []), *more["amendments"]]}
    kept = rows.decode().rstrip("\n")
    tail = added.decode().partition("\namendments:")[2].partition("\n")[2]
    for empty in ("\namendments: []", "\namendments: null"):
        kept = kept.removesuffix(empty)
    if "\namendments:" not in kept:
        kept += "\namendments:"
    made = f"{kept}\n{tail}"
    try:
        if read_old(made) == wanted:
            return made.encode()
    except ValueError:
        pass
    return yaml.safe_dump(wanted, sort_keys=False, allow_unicode=True).encode()


class Held(Protocol):
    """Where the files of a joined tree are, whoever read it: the conversion of a branch, or
    `fr placement move`, whose tree is no commit."""

    @property
    def repo(self) -> Path:
        """The repository that has their content, but for what the chain's store holds."""

    @property
    def modes(self) -> Mapping[str, str]:
        """Path in that tree -> its mode."""


class Chain:
    """The steps of the chain, from what `join` answered."""

    def __init__(self, source: Held, store: Store, joined: Joined) -> None:
        self.source = source
        self.store = store
        self.joined = joined
        self.texts: dict[str, bytes] = {}
        self.places = Counter(f"{where}{late.path}" for where, late in self._late())
        """How many old files there are for each place of what was recorded later."""
        self._load()

    def _load(self) -> None:
        """The content of every blob that is not only moved, in one process."""
        wanted = [b for where, late in self._late()
                  if late.how != "replace" and (late.how != "rows" or self._many(where, late))
                  for b in (late.frozen, *(v.blob for v in late.versions)) if b]  # fmt: skip
        wanted += [v.blob for p in self.joined.shared for v in p.versions[-1:]
                   if self.joined.shared_late]  # fmt: skip
        asked = list(dict.fromkeys(wanted))
        for blob, found in zip(asked, _objects(self.source.repo, asked), strict=True):
            if found is not None:
                self.texts[blob] = found[2]

    def _many(self, where: str, late: Late) -> bool:
        return self.places[f"{where}{late.path}"] > 1

    def _late(self) -> Iterator[tuple[str, Late]]:
        for f in self.joined.features:
            yield from ((f"{f.rel}/", late) for late in f.late)
        yield from (("", late) for late in self.joined.shared_late)

    def _mode(self, old: str) -> str:
        return self.source.modes.get(old, _FILE)

    def _text(self, text: str | bytes) -> tuple[str, str]:
        data = text if isinstance(text, bytes) else text.encode("utf-8", "surrogateescape")
        return _FILE, self.store.add("blob", data)

    def _rows(self, path: str, old: str, versions: Sequence[Version], gone: int | None
              ) -> Iterator[_Row]:  # fmt: skip
        """One row for each version of a file, and for its end."""
        puts: list[Put] = [(self._mode(old), v.blob) for v in versions]
        dates = [v.when for v in versions]
        if gone is not None:
            puts, dates = [*puts, None], [*dates, gone]
        for (newest, n), when, put in zip(_in_order(dates), dates, puts, strict=True):
            yield newest, n, when, {path: put}

    def steps(self) -> list[Step]:
        out: list[tuple[int, int, str, int, Step]] = []  # the order, then the step
        for feature in self.joined.features:
            first = Step(feature.born, f"chore(fr): {feature.id}")
            rows: list[_Row] = []
            for placed in feature.files:
                each = list(self._rows(f"{feature.rel}/{placed.path}", placed.old,
                                       placed.versions, placed.gone))  # fmt: skip
                if placed.versions[0].when == feature.born:
                    first.puts.update(each.pop(0)[3])
                rows += each
            # what its `feature.yaml` said, one commit for each: what the branch ever said
            files = [*(file for _, file in feature.earlier), feature.file]
            first.puts[f"{feature.rel}/{FEATURE_FILE}"] = self._text(render_feature(files[0]))
            for n, file in enumerate(files[1:], 1):
                text = self._text(render_feature(file))
                rows.append(
                    (feature.born, n, feature.born, {f"{feature.rel}/{FEATURE_FILE}": text})
                )
            dates = [when for when, _ in feature.records]
            for (newest, n), (when, said) in zip(_in_order(dates), feature.records, strict=True):
                at = f"{feature.rel}/{AFTER}/{MERGED_FILE}"
                rows.append((newest, n, when, {at: self._text(said)}))
            rows += self._after(feature.rel, feature.late)
            out.append((feature.born, 0, feature.id, 0, first))
            out += self._grouped(rows, feature.id, f"chore(fr): {feature.id}, later")
        out += self._shared()
        return [step for *_, step in sorted(out, key=lambda r: r[:4])]

    @staticmethod
    def _grouped(
        rows: list[_Row], name: str, message: str
    ) -> list[tuple[int, int, str, int, Step]]:
        steps: dict[tuple[int, int, int], Step] = {}
        for newest, n, when, puts in sorted(rows, key=lambda r: r[:3]):
            steps.setdefault((newest, n, when), Step(when, message)).puts.update(puts)
        return [(newest, 1, name, k, step) for k, ((newest, *_), step) in enumerate(steps.items())]

    def _after(self, rel: str, late: Sequence[Late]) -> list[_Row]:
        """What each path below `after-merge/` held, and when. A place that several old files
        share holds all of them: a journal the entries of each, in the order each was begun (the
        one that grew in the feature's own directory, those recorded for it), and a fragment the
        amendments of each, in the order they came."""
        rows: list[_Row] = []
        by_path: dict[str, list[Late]] = {}
        for each in late:
            by_path.setdefault(each.path, []).append(each)
        for path, sources in sorted(by_path.items()):
            at = f"{rel}/{path}"
            if sources[0].how == "rows" and len(sources) > 1:
                rows += self._together(at, sources)
            elif sources[0].how == "journal":
                rows += self._journals(rel, at, sources)
            else:
                (one,) = sources
                rows += self._rows(at, one.old, one.versions, one.gone)
        return rows

    def _journals(self, rel: str, path: str, sources: Sequence[Late]) -> Iterator[_Row]:
        sources = sorted(sources, key=lambda s: (s.versions[0].when, s.old))
        state: list[bytes | None] = [None] * len(sources)
        events = _events(sources)
        for (newest, k), (when, n, v) in events:
            source, blob = sources[n], v.blob if v is not None else ""
            data = self.texts.get(blob)
            mode = self._mode(source.old)
            if source.frozen is not None and data is not None:
                data = split_journal(self.texts[source.frozen], data)
                if data is None:
                    yield newest, k, when, {f"{rel}/{source.otherwise}": (mode, blob)}
                    continue
            state[n] = data
            held = [s for s in state if s is not None]
            if len(sources) == 1 and source.frozen is None:
                yield newest, k, when, {path: (mode, blob)}
            elif held:
                text = held[0] if len(held) == 1 else _joined_journal(held)
                yield newest, k, when, {path: self._text(text)}

    def _together(self, path: str, sources: Sequence[Late]) -> Iterator[_Row]:
        """The amendments that several old ledgers hold for one feature's rows."""
        heads: list[dict[str, Any]] = []
        for source in sources:
            try:
                head = _fragment(self.texts[source.versions[-1].blob])
            except ValueError as e:
                raise JoinError([f"{source.old!r}: its amendments cannot be read: {e}"]) from e
            heads.append({k: v for k, v in head.items() if k != "amendments"})
            if heads[-1] != heads[0]:
                raise JoinError([f"{source.old!r}: {sources[0].old!r} has the same place, and they "
                                 "differ in more than their amendments"])  # fmt: skip
        held = _Amendments()
        for (newest, k), (when, n, v) in _events(sources):
            try:
                said = _fragment(self.texts[v.blob]) if v is not None else {}
            except ValueError:
                continue  # a version nobody could read
            held.put(n, said.get("amendments") or [])
            yield newest, k, when, {path: self._text(_dump({**heads[0], "amendments": held.all()}))}

    def _shared(self) -> list[tuple[int, int, str, int, Step]]:
        rows: list[_Row] = []
        last: dict[str, tuple[tuple[int, int], Placed]] = {}
        for placed in self.joined.shared:
            if placed.path in KEPT:
                continue  # it stays where it is, with the history it has
            each = list(self._rows(placed.path, placed.old, placed.versions, placed.gone))
            rows += each
            last[placed.path] = each[-1][:2], placed
        for when, path, text in self.joined.closed:
            rows.append((when, 0, when, {path: self._text(text)}))
        if self.joined.shared_late:
            rows += self._legacy(self.joined.shared_late, last)
        kept = self.joined.formerly
        if kept != RepoFormerly():
            data = render_repo_formerly(kept)
            first = min((r[2] for r in rows), default=0)
            rows.append((first, 0, first, {f"{REPO_DIR}/{FORMERLY_FILE}": self._text(data)}))
        return self._grouped(rows, "", "chore(fr): what belongs to no feature")

    def _legacy(
        self, sources: Sequence[Late], last: Mapping[str, tuple[tuple[int, int], Placed]]
    ) -> Iterator[_Row]:
        """The rows of no feature with what every old ledger recorded for them: nothing in
        `repo/` freezes, so they and it are one file."""
        path = sources[0].path
        since, placed = last[path]
        rows = self.texts[placed.versions[-1].blob]
        try:
            _fragment(rows)
        except ValueError as e:
            raise JoinError([f"{placed.old!r}: it cannot be read: {e}"]) from e
        names = ", ".join(repr(s.old) for s in sources)
        held = _Amendments()
        for (newest, k), (when, n, v) in _events(sources, since):
            text = self.texts[v.blob] if v is not None else b""
            try:
                held.put(n, _fragment(text).get("amendments") or [])
            except ValueError as e:
                if v is not sources[n].versions[-1]:
                    continue  # it was written again since
                why = f"its amendments cannot be added: {e}"
                raise JoinError([f"{sources[n].old!r} on {path!r}: {why}"]) from e
            if len(sources) > 1:
                text = b"x:\n" + _dump({"amendments": held.all()})
            yield newest, k, when, {path: self._text(_with_amendments(rows, text, names))}


def _dump(data: Mapping[str, Any]) -> bytes:
    return yaml.safe_dump(dict(data), sort_keys=False, allow_unicode=True).encode()


def _events(
    sources: Sequence[Late], after: tuple[int, int] = (-1, 0)
) -> list[tuple[tuple[int, int], tuple[int, int, Version | None]]]:
    """Each version of every one of *sources*, and each one's end (None), in the order they came
    (`_in_order`, from *after* on): its place, then (its date, which source, the version)."""
    each: list[tuple[tuple[int, int], int, int, Version | None]] = []
    for n, source in enumerate(sources):
        versions: list[Version | None] = list(source.versions)
        dates = [v.when for v in source.versions]
        if source.gone is not None:
            versions, dates = [*versions, None], [*dates, source.gone]
        each += [
            (place, n, when, v)
            for place, when, v in zip(_in_order(dates), dates, versions, strict=True)
        ]
    each.sort(key=lambda e: (e[0], e[1]))
    places = _in_order((newest for (newest, _), *_ in each), after)
    return [(place, (when, n, v)) for place, (_, n, when, v) in zip(places, each, strict=True)]


class Directory:
    """A directory of the tree being built: only what changed is named again."""

    def __init__(self) -> None:
        self.files: dict[str, tuple[str, str]] = {}
        self.dirs: dict[str, Directory] = {}
        self._sha: str | None = None

    def put(self, path: str, entry: Put) -> None:
        self._sha = None
        head, _, rest = path.partition("/")
        if entry is None:
            if not rest:
                self.files.pop(head, None)
            elif head in self.dirs:
                self.dirs[head].put(rest, None)
                if not (self.dirs[head].files or self.dirs[head].dirs):
                    del self.dirs[head]  # git keeps no empty directory
            return
        if head in (self.files if rest else self.dirs):
            raise SettingsError(f"{path!r} is both a file and a directory of the clean layout")
        if rest:
            self.dirs.setdefault(head, Directory()).put(rest, entry)
        else:
            self.files[head] = entry

    def sha(self, store: Store) -> str:
        if self._sha is None:
            found = {n: (DIRECTORY, d.sha(store)) for n, d in self.dirs.items()}
            self._sha = store.tree({**self.files, **found})
        return self._sha


def commit_steps(
    store: Store,
    steps: Iterable[Step],
    root: Directory,
    at: Callable[[str], str],
    parent: str | None = None,
    say: Callable[[str], str] = lambda message: message,
) -> str | None:
    """One commit for each of *steps*, each on the one before and the first on *parent*, whose
    tree *root* is, and holds then what the last leaves there. *at* says where in that tree a
    path of the placement is; *say* is the message as the repository writes one. The last
    commit; *parent* itself for no step."""
    for step in steps:
        for path, entry in sorted(step.puts.items()):
            root.put(at(path), entry)
        parents = [parent] if parent else []
        parent = store.commit(root.sha(store), parents, step.when, say(step.message))
    return parent


def _outside(source: _Source) -> dict[str, tuple[str, str]]:
    """What the branch holds above the placement's root and is not this placement's: the other
    directories of a tracking branch, `git ls-tree` rows as they are."""
    listed = _git(source.repo, ["ls-tree", "-z", "--end-of-options", source.tip])
    out: dict[str, tuple[str, str]] = {}
    for raw in listed.split(b"\0"):
        if raw:
            meta, _, name = raw.partition(b"\t")
            mode, _, oid = meta.decode().split()
            out[name.decode("utf-8", "surrogateescape")] = (mode.lstrip("0"), oid)
    return out


def build(
    repo: Path,
    tip: str,
    *,
    base: str = "",
    product: Path | None = None,
    default_branch: str | None = None,
    pins: Sequence[Pin] = (),
    merges: Mapping[str, str] | None = None,
) -> Built:
    """The conversion of the placement root at *base* in the commit *tip* (a full id) of
    *repo*, written as objects there. *product* is the repository whose commits the merge
    records name (default: *repo*), *default_branch* its default branch's name. *pins* are the
    names that the conversion of nearly the same tree gave (`fr.placement.pins`): a reader gives
    them for its checkout, and the conversion itself has none. *merges* says where an old
    directory merged that has no merge record yet: what it froze then keeps its place, and what
    came later goes below `after-merge/`. Only the conversion itself gives it, for it is what one
    clone's git knows; it records no merge, so the feature stays one to close out."""
    if not is_full_sha(tip):
        raise SettingsError(f"{tip!r} is not a full commit id")
    if "/" in base:
        raise SettingsError(f"{base!r} is not a directory at the top of the placement branch")
    source = _Source(Path(repo), tip, base, Path(product or repo), default_branch, merges or {})
    joined = join(source.read(), pins)
    store = Store(Path(repo), tip)
    root = Directory()
    newest = refhistory.history(Path(repo), tip).commits[tip].when
    steps = Chain(source, store, joined).steps()
    parent = commit_steps(store, steps, root, source.at)
    newest = max([newest, *(step.when for step in steps)])
    if parent is None:
        raise SettingsError(f"{tip[:12]} of {repo} holds nothing to convert")
    for name in KEPT:
        if name in source.blobs:
            root.put(source.at(name), (source.modes[name], source.blobs[name]))
    top = root.sha(store)
    if base:
        others = _outside(source)
        others[base] = (DIRECTORY, root.dirs[base].sha(store))
        top = store.tree(others)
    merge = store.commit(
        top, [tip, parent], newest + 1, "chore(fr): the placement branch in the clean layout"
    )
    store.write()
    return Built(merge, parent, joined, tuple(source.needs), default_branch)


__all__ = [
    "ENGINE",
    "IDENTITY",
    "Built",
    "Chain",
    "Directory",
    "Held",
    "Step",
    "Store",
    "build",
    "commit_steps",
    "joined_journal",
    "split_journal",
]

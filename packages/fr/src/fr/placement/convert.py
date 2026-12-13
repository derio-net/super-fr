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
import struct
import zlib
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final

import yaml

from fr.artifacts import paths
from fr.artifacts.bookkeeping import FilesBookkeeping, Item, is_full_sha
from fr.artifacts.clean_index import AFTER, FORMERLY_FILE, MERGED_FILE, REPO_DIR
from fr.artifacts.feature_kind import render_feature, render_repo_formerly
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
    Version,
    join,
    names_others,
    read_old,
)
from fr.settings import SettingsError

ENGINE: Final = 3
"""Moves whenever the same tip would give other commits: a cached answer names it."""
IDENTITY: Final = "fr <fr@fr.invalid>"
"""The author and committer of every commit: no person's, and no address there could be."""
_FILE: Final = "100644"
_PROGRAM: Final = "100755"
_DIRECTORY: Final = "40000"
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
        records = {f: FilesBookkeeping(Path(paths.FEATURES_DIR) / f) for f in ids}
        items: tuple[Item, ...] = ("owner", "base", "heads", "merged")
        kept = {(f, item): records[f].where(item).as_posix() for f in ids for item in items}
        texts = self._texts(
            [v.blob for (_, item), rel in kept.items() if item == "merged"
             for v in versions.get(rel, ())]
            + [self.blobs[rel] for rel in kept.values() if rel in self.blobs]
            + [b for rel, b in self.blobs.items() if names_others(rel)]
        )  # fmt: skip

        def text(rel: str) -> str | None:
            return texts.get(self.blobs.get(rel, ""))

        merged = {fid: _last_merged(text(kept[fid, "merged"])) for fid in ids}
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
            mine = [v for rel, vs in versions.items()
                    if rel.startswith(f"{paths.FEATURES_DIR}/{fid}/") for v in vs[:1]]  # fmt: skip
            directories.append(
                OldDirectory(
                    id=fid,
                    branch=text(kept[fid, "owner"]),
                    base=next(iter(_lines(text(kept[fid, "base"]))), None),
                    heads=tuple(_lines(text(kept[fid, "heads"]))),
                    records=tuple(
                        (v.when, texts[v.blob]) for v in versions.get(kept[fid, "merged"], ())
                        if v.blob in texts
                    ),
                    merged=sha if sha in times else None,
                    absent=sha if sha not in times else None,
                    frozen_at=history.commits[froze].when if froze is not None else None,
                    frozen=trees.get(fid, {}),
                    born=min((v.when for v in mine), default=history.commits[self.tip].when),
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
        files = tuple(
            OldFile(rel, versions[rel], texts.get(stood.get(rel, self.blobs[rel]))
                    if names_others(rel) else None)
            for rel in sorted(self.blobs)
        )  # fmt: skip
        return OldTree(tuple(directories), files, self.default_branch)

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
        return [row.split()[0].decode() if row.split()[1:2] == [b"blob"] and len(row.split()) == 3  # noqa: PLR2004
                else None for row in rows]  # fmt: skip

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


def _last_merged(text: str | None) -> str | None:
    """The product commit the current (last) merge record names, when it is a full commit id.
    A file that cannot be read has none here, and `join` refuses it by name."""
    from fr.placement.merged import parse_cache

    if text is None:
        return None
    try:
        read_old(text)
    except ValueError:
        return None
    records, _ = parse_cache(text)
    return records[-1].merged if records and is_full_sha(records[-1].merged) else None


# --- objects ------------------------------------------------------------------------------------


class _Store:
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
        rows.sort(key=lambda r: r[0] + (b"/" if r[1] == _DIRECTORY else b""))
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
class _Step:
    """One commit of the chain: what it puts at each path."""

    when: int
    message: str
    puts: dict[str, tuple[str, str]] = field(default_factory=dict)
    """Path below the root -> (mode, blob)."""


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


def _with_amendments(rows: bytes, added: bytes, names: str) -> bytes:
    """The legacy rows with the amendments recorded for them after their merge. The text of
    both is kept where that gives exactly what they held; else what they held is written."""
    data = []
    for text in (rows, added):
        try:
            data.append(read_old(text.decode()) or {})
            if not isinstance(data[-1], dict) or not isinstance(
                data[-1].get("amendments") or [], list
            ):
                raise ValueError("it is no list of rows and amendments")
        except ValueError as e:
            raise JoinError([f"{names}: its amendments cannot be added: {e}"]) from e
    base, more = data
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


class _Chain:
    """The steps of the chain, from what `join` answered."""

    def __init__(self, source: _Source, store: _Store, joined: Joined) -> None:
        self.source = source
        self.store = store
        self.joined = joined
        self.texts: dict[str, bytes] = {}
        self._load()

    def _load(self) -> None:
        """The content of every blob that is not only moved, in one process."""
        wanted = [b for _, late in self._late() if late.how != "replace" or late.path in self.twice
                  for b in (late.frozen, *(v.blob for v in late.versions)) if b]  # fmt: skip
        wanted += [v.blob for p in self.joined.shared for v in p.versions[-1:]
                   if self.joined.shared_late]  # fmt: skip
        asked = list(dict.fromkeys(wanted))
        for blob, found in zip(asked, _objects(self.source.repo, asked), strict=True):
            if found is not None:
                self.texts[blob] = found[2]

    @property
    def twice(self) -> set[str]:
        seen: set[str] = set()
        out: set[str] = set()
        for where, late in self._late():
            path = f"{where}{late.path}"
            (out if path in seen else seen).add(path)
        return {p.rpartition(f"{AFTER}/")[1] + p.rpartition(f"{AFTER}/")[2] for p in out}

    def _late(self) -> Iterator[tuple[str, Late]]:
        for f in self.joined.features:
            yield from ((f"{f.rel}/", late) for late in f.late)
        yield from (("", late) for late in self.joined.shared_late)

    def _mode(self, old: str) -> str:
        return self.source.modes.get(old, _FILE)

    def _text(self, text: str | bytes) -> tuple[str, str]:
        data = text if isinstance(text, bytes) else text.encode("utf-8", "surrogateescape")
        return _FILE, self.store.add("blob", data)

    def steps(self) -> list[_Step]:
        out: list[tuple[int, int, str, int, _Step]] = []  # the order, then the step
        for feature in self.joined.features:
            first = _Step(feature.born, f"chore(fr): {feature.id}")
            first.puts[f"{feature.rel}/{FEATURE_FILE}"] = self._text(render_feature(feature.file))
            rows: list[tuple[int, int, dict[str, tuple[str, str]]]] = []
            for placed in feature.files:
                newest = 0
                for v in placed.versions:
                    newest = max(newest, v.when)
                    at = {f"{feature.rel}/{placed.path}": (self._mode(placed.old), v.blob)}
                    if v.when == feature.born:
                        first.puts.update(at)
                    else:
                        rows.append((newest, v.when, at))
            for when, text in feature.records:
                rows.append((when, when, {f"{feature.rel}/{AFTER}/{MERGED_FILE}":
                                          self._text(text)}))  # fmt: skip
            rows += self._after(feature.rel, feature.late)
            out.append((feature.born, 0, feature.id, 0, first))
            out += self._grouped(rows, feature.id, f"chore(fr): {feature.id}, later")
        out += self._shared()
        return [step for *_, step in sorted(out, key=lambda r: r[:4])]

    @staticmethod
    def _grouped(
        rows: list[tuple[int, int, dict[str, tuple[str, str]]]], name: str, message: str
    ) -> list[tuple[int, int, str, int, _Step]]:
        steps: dict[tuple[int, int], _Step] = {}
        for newest, when, puts in sorted(rows, key=lambda r: r[:2]):
            steps.setdefault((newest, when), _Step(when, message)).puts.update(puts)
        return [(newest, 1, name, n, step) for n, ((newest, _), step) in enumerate(steps.items())]

    def _after(
        self, rel: str, late: Sequence[Late]
    ) -> list[tuple[int, int, dict[str, tuple[str, str]]]]:
        """What each path below `after-merge/` held, and when. A place two old files share (the
        journal that grew in the feature's own directory, and the one recorded for it) holds
        both, the feature's own entries first."""
        rows: list[tuple[int, int, dict[str, tuple[str, str]]]] = []
        by_path: dict[str, list[Late]] = {}
        for each in late:
            by_path.setdefault(each.path, []).append(each)
        for path, sources in sorted(by_path.items()):
            state: list[bytes | None] = [None] * len(sources)
            events = sorted(
                (v.when, n, k) for n, s in enumerate(sources) for k, v in enumerate(s.versions)
            )
            for when, n, k in events:
                source, blob = sources[n], sources[n].versions[k].blob
                if source.how != "journal" and len(sources) == 1:
                    put = (self._mode(source.old), blob)
                else:
                    data: bytes | None = self.texts[blob]
                    if source.how == "journal" and source.frozen is not None:
                        data = split_journal(self.texts[source.frozen], self.texts[blob])
                        if data is None:
                            aside = {f"{rel}/{source.otherwise}": (self._mode(source.old), blob)}
                            rows.append((when, when, aside))
                            continue
                    state[n] = data
                    held = [s for s in state if s is not None]
                    put = self._text(held[0] if len(held) == 1 else _joined_journal(held))
                rows.append((when, when, {f"{rel}/{path}": put}))
        return rows

    def _shared(self) -> list[tuple[int, int, str, int, _Step]]:
        rows: list[tuple[int, int, dict[str, tuple[str, str]]]] = []
        last: dict[str, tuple[int, str]] = {}
        for placed in self.joined.shared:
            if placed.path in KEPT:
                continue  # it stays where it is, with the history it has
            newest = 0
            for v in placed.versions:
                newest = max(newest, v.when)
                rows.append((newest, v.when, {placed.path: (self._mode(placed.old), v.blob)}))
            last[placed.path] = (newest, placed.versions[-1].blob)
        for when, path, text in self.joined.closed:
            rows.append((when, when, {path: self._text(text)}))
        for late in self.joined.shared_late:
            since, blob = last[late.path]
            for v in late.versions:
                both = _with_amendments(self.texts[blob], self.texts[v.blob],
                                         f"{late.old!r} on {late.path!r}")  # fmt: skip
                rows.append((max(since, v.when), v.when, {late.path: self._text(both)}))
        kept = self.joined.formerly
        if kept.paths or kept.acceptance_merged is not None:
            data = render_repo_formerly(kept)
            first = min((r[1] for r in rows), default=0)
            rows.append((first, first, {f"{REPO_DIR}/{FORMERLY_FILE}": self._text(data)}))
        return self._grouped(rows, "", "chore(fr): what belongs to no feature")


class _Dir:
    """A directory of the tree being built: only what changed is named again."""

    def __init__(self) -> None:
        self.files: dict[str, tuple[str, str]] = {}
        self.dirs: dict[str, _Dir] = {}
        self._sha: str | None = None

    def put(self, path: str, entry: tuple[str, str]) -> None:
        self._sha = None
        head, _, rest = path.partition("/")
        if head in (self.files if rest else self.dirs):
            raise SettingsError(f"{path!r} is both a file and a directory of the clean layout")
        if rest:
            self.dirs.setdefault(head, _Dir()).put(rest, entry)
        else:
            self.files[head] = entry

    def sha(self, store: _Store) -> str:
        if self._sha is None:
            found = {n: (_DIRECTORY, d.sha(store)) for n, d in self.dirs.items()}
            self._sha = store.tree({**self.files, **found})
        return self._sha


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
) -> Built:
    """The conversion of the placement root at *base* in the commit *tip* (a full id) of
    *repo*, written as objects there. *product* is the repository whose commits the merge
    records name (default: *repo*), *default_branch* its default branch's name."""
    if not is_full_sha(tip):
        raise SettingsError(f"{tip!r} is not a full commit id")
    if "/" in base:
        raise SettingsError(f"{base!r} is not a directory at the top of the placement branch")
    source = _Source(Path(repo), tip, base, Path(product or repo), default_branch)
    joined = join(source.read())
    store = _Store(Path(repo), tip)
    root = _Dir()
    parent: str | None = None
    newest = refhistory.history(Path(repo), tip).commits[tip].when
    for step in _Chain(source, store, joined).steps():
        for path, entry in sorted(step.puts.items()):
            root.put(source.at(path), entry)
        parent = store.commit(root.sha(store), [parent] if parent else [], step.when, step.message)
        newest = max(newest, step.when)
    if parent is None:
        raise SettingsError(f"{tip[:12]} of {repo} holds nothing to convert")
    for name in KEPT:
        if name in source.blobs:
            root.put(source.at(name), (source.modes[name], source.blobs[name]))
    top = root.sha(store)
    if base:
        others = _outside(source)
        others[base] = (_DIRECTORY, root.dirs[base].sha(store))
        top = store.tree(others)
    merge = store.commit(
        top, [tip, parent], newest + 1, "chore(fr): the placement branch in the clean layout"
    )
    store.write()
    return Built(merge, parent, joined, tuple(source.needs), default_branch)


__all__ = ["ENGINE", "IDENTITY", "Built", "build", "joined_journal", "split_journal"]

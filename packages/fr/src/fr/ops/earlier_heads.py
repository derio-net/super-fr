"""What the earlier heads of a PR carried, of the evidence in the ops workspace (spec
2026-12-batch-premerge-ops-coverage R14; lens l-security-r1, l-errors-r6).

A merge may leave in the workspace what a head carried that is not the PR's any more. The op
records and the walks of pre-merge rows are told by who wrote them (`fr.ops.own_records`). The
Test Plan outcomes, the other walks and the `[manual]` ticks have no such note, so every head the
host state knows is read for them. No commit can repair such a head, so one that cannot be read
never holds the gate; nor does it count as clean:

- a file that does not parse is searched as text. What the workspace holds and that text could
  have carried is left out, and only that: an entry by its id, a walk by its time, a tick by its
  whole state. A record made again has another id or time, so it counts.
- a head that git cannot give any more (pruned, or outside a shallow clone) tells nothing. What
  the workspace held when fr first missed it is left out (`GateState.set_gone`), and what is
  recorded later counts.

Each such file and head is said once in a run of the gate. The PR's CURRENT head is not read here:
it can be repaired, so one that cannot be read refuses (`fr.ops.gate`).
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

from fr.artifacts.layout import repo_rel

if TYPE_CHECKING:
    from fr.acceptance.model import Walk
    from fr.ops.gate import Gate, OpsTree

_ENTRY_ID = re.compile(r"(?<!\S)id=(\S+)")
_ESCAPE = re.compile(r"\\(?:x([0-9a-fA-F]{2})|u([0-9a-fA-F]{4})|U([0-9a-fA-F]{8})|.)", re.DOTALL)


def _bare(text: str) -> str:
    """The letters and digits of *text*: how a YAML scalar is quoted or folded does not matter."""
    return "".join(c for c in text if c.isalnum())


def _unescaped(text: str) -> str:
    """*text* with the escapes of a double-quoted YAML scalar read."""

    def char(m: re.Match[str]) -> str:
        code = int(next((g for g in m.groups() if g), "0"), 16)
        return chr(code) if code <= 0x10FFFF else ""

    return _ESCAPE.sub(char, text)


@dataclass(frozen=True)
class _Text:
    """A YAML file that does not parse, as text to look a value up in."""

    forms: tuple[str, str]

    @classmethod
    def of(cls, text: str) -> _Text:
        return cls((_bare(text), _bare(_unescaped(text))))

    def may_hold(self, values: Iterable[str]) -> bool:
        """Whether the file may carry every one of *values*."""
        return all(any(_bare(v) in form for form in self.forms) for v in values)


@dataclass(frozen=True, eq=False)
class _Tick:
    """A ticked `[manual]` phase of the workspace: its file, its `state` as it is read, and each
    key and value of it as it is written."""

    number: int
    file: str
    state: Any
    words: tuple[str, ...]


@dataclass
class _Kind[T]:
    """One kind of evidence: the *files* of a head it is in, what one that parses carries
    (*parsed*, raising when it does not), what one that does not may carry of the workspace's
    (*may_carry*), what the workspace holds (*here*), and the *name* the host state keeps an item
    by."""

    files: Callable[[str], list[str]]
    parsed: Callable[[str, str], set[T]]
    may_carry: Callable[[str, str], set[T]]
    here: Callable[[], set[T]]
    name: Callable[[T], str]


@dataclass
class EarlierHeads:
    gate: Gate
    tree: OpsTree
    heads: list[str]
    _gone: dict[str, str] | None = field(default=None, repr=False)

    # -- the three kinds ------------------------------------------------------

    def step_outcomes(self) -> set[str]:
        """The ids of the spec-journal entries: Test Plan outcomes among them."""
        return self._carried(self._entries())

    def walks(self) -> dict[str, set[Walk]]:
        """Row id -> the walks."""
        out: dict[str, set[Walk]] = {}
        for row, walk in self._carried(self._walks()):
            out.setdefault(row, set()).add(walk)
        return out

    def manual_ticks(self) -> set[int]:
        """The `[manual]` phases whose tick is there with the same state as here."""
        return {t.number for t in self._carried(self._ticks())}

    def _entries(self) -> _Kind[str]:
        from fr.journal.model import journal_read_rels, parse_journal
        from fr.ops.gate import _spec_slug
        from fr.ops.holds import _spec_file, run_journals

        run = self.gate.target.run
        slug = _spec_slug(run)
        rels = [p.as_posix() for p in journal_read_rels("spec", slug)] if slug else []

        def here() -> set[str]:
            spec = _spec_file(self.tree.path, run)
            files = run_journals(self.tree.path, "spec", spec) if spec is not None else []
            return {m for p in files for m in _ENTRY_ID.findall(p.read_text())}

        return _Kind(
            files=lambda head: self._listed(head, rels),
            parsed=lambda _, text: {e.id for e in parse_journal(text)},
            may_carry=lambda _, text: set(_ENTRY_ID.findall(text)),
            here=here,
            name=str,
        )

    def _walks(self) -> _Kind[tuple[str, Walk]]:
        from fr.acceptance.fold import effective
        from fr.acceptance.walks import fragment_walks
        from fr.ops.own_records import walk_digest

        def here() -> set[tuple[str, Walk]]:
            return {(r.id, w) for r in effective(self.tree.path).matrix.rows for w in r.walks}

        def may_carry(_: str, text: str) -> set[tuple[str, Walk]]:
            found = _Text.of(text)
            return {(row, w) for row, w in here() if found.may_hold([w.at])}

        folder = repo_rel("acceptance-fragment")
        return _Kind(
            files=lambda head: [
                p for p in self.tree.list_files(head, folder) if p.endswith(".yaml")
            ],
            parsed=lambda path, text: {
                (row, w) for row, walks in fragment_walks([(path, text)]).items() for w in walks
            },
            may_carry=may_carry,
            here=here,
            name=lambda pair: walk_digest(*pair),
        )

    def _ticks(self) -> _Kind[_Tick]:
        from fr.ops.gate import carried_tick

        t = self.gate.target
        ticked = _ticked_here(self.tree.path, t.run) if t.plan_rel is not None else []
        homes = [t.plan_rel, repo_rel("plan-archived", Path(t.plan_rel).name)] if t.plan_rel else []

        def mine(path: str) -> list[_Tick]:
            return [k for k in ticked if k.file == path.rpartition("/")[2]]

        def may_carry(path: str, text: str) -> set[_Tick]:
            found = _Text.of(text)
            return {k for k in mine(path) if found.may_hold(k.words)}

        return _Kind(
            files=lambda head: self._listed(head, [f"{h}/{k.file}" for h in homes for k in ticked]),
            parsed=lambda path, text: {
                k for k in mine(path) if carried_tick(text, k.state) is not None
            },
            may_carry=may_carry,
            here=lambda: set(ticked),
            name=lambda k: f"tick {k.number}: {' '.join(k.words)}",
        )

    # -- the reads ------------------------------------------------------------

    def _carried[T](self, kind: _Kind[T]) -> set[T]:
        from fr.triage.gitseam import GitError

        out: set[T] = set()
        gone = dict(self._missed())
        for head in self.heads:
            if head in gone:
                continue
            try:
                for path, text, whole in self._texts(head, kind.files(head)):
                    out |= self._of_file(kind, head, path, text, whole)
            except GitError as exc:
                gone[head] = str(exc)
        if gone:
            left_out = self._held_when_missed(gone)
            out |= {item for item in self._here(kind) if kind.name(item) in left_out}
        return out

    def _of_file[T](self, kind: _Kind[T], head: str, path: str, text: str, whole: bool) -> set[T]:
        """What the file *path* of *head* carries; *whole*: it is UTF-8."""
        why: object = "it is not UTF-8 text"
        if whole:
            try:
                return kind.parsed(path, text)
            except Exception as exc:  # noqa: BLE001 — a file of the PR; whatever it does to a parser
                why = exc
        self._say_once(
            f"{head}:{path}",
            f"warning: {path} at an earlier head of PR #{self.gate.target.pr}, {head[:12]}, "
            f"cannot be read ({why}). What the ops workspace holds and that file could have "
            "carried counts for nothing here; where the stage asks for it, record it again",
        )
        return kind.may_carry(path, text)

    def _texts(self, head: str, paths: list[str]) -> Iterator[tuple[str, str, bool]]:
        """Each of *paths* at *head* as text, and whether it is UTF-8. `GitError` when git
        cannot give one."""
        from fr.triage.gitseam import GitError

        for path in paths:
            data = self.tree.show_bytes(head, path)
            if data is None:  # it is listed, so its object is missing
                raise GitError(f"{path} is in its tree and not in this clone")
            try:
                yield path, data.decode(), True
            except UnicodeDecodeError:
                yield path, data.decode("utf-8", "replace").replace("\0", ""), False

    def _listed(self, head: str, paths: list[str]) -> list[str]:
        """Those of *paths* that are in the tree of *head*."""
        folders = {p.rpartition("/")[0] for p in paths}
        found = {p for folder in folders for p in self.tree.list_files(head, folder)}
        return [p for p in paths if p in found]

    # -- the heads git cannot give --------------------------------------------

    def _missed(self) -> dict[str, str]:
        if self._gone is None:
            why = "its commit is not in this clone"
            self._gone = {h: why for h in self.heads if not self.tree.here([h])}
        return self._gone

    def _held_when_missed(self, gone: dict[str, str]) -> set[str]:
        """The names of what the workspace held when each head of *gone* was first missed, of
        every kind, so evidence recorded between two reads is never mistaken for the PR's."""
        missed, held = self.gate.state.gone()
        if new := set(gone) - missed:
            kinds: list[_Kind[Any]] = [self._entries(), self._walks(), self._ticks()]
            held = held | {k.name(item) for k in kinds for item in self._here(k)}
            self.gate.state.set_gone(missed | new, held)
        for head, why in gone.items():
            self._say_once(
                head,
                f"warning: an earlier head of PR #{self.gate.target.pr}, {head[:12]}, cannot be "
                f"read ({why}), so what it carried cannot be told. The Test Plan outcomes, walks "
                "of post-merge rows and manual ticks that the ops workspace held when this was "
                "first seen count for nothing here; where the stage asks for one, record it again",
            )
        return set(held)

    def _here[T](self, kind: _Kind[T]) -> set[T]:
        """What the workspace holds of *kind*; its own files can be repaired, so one that
        cannot be read refuses."""
        from fr.acceptance.model import AcceptanceError
        from fr.ops.gate import StageFailed
        from fr.settings import SettingsError

        try:
            return kind.here()
        except (AcceptanceError, SettingsError, OSError, UnicodeDecodeError) as exc:
            raise StageFailed(
                f"the evidence in the ops workspace {self.tree.path} cannot be read: {exc}", code=2
            ) from exc

    def _say_once(self, what: str, line: str) -> None:
        if what not in self.gate.said_unread:
            self.gate.said_unread.add(what)
            self.gate.say(line)


def _ticked_here(root: Path, run: Any) -> list[_Tick]:
    """The ticked `[manual]` phases of the workspace at *root*."""
    import yaml

    from fr.ops.gate import _ticked, local_phases

    out: list[_Tick] = []
    for local, here in local_phases(root, run):
        phase = here.get("phase")
        if isinstance(phase, dict) and phase.get("tag") == "manual" and _ticked(here.get("state")):
            written = yaml.load(local.read_text(), Loader=yaml.BaseLoader)  # noqa: S506 — strings
            words = tuple(_words(written["state"]))
            out.append(_Tick(int(phase["number"]), local.name, here["state"], words))
    return out


def _words(node: Any) -> Iterator[str]:
    if isinstance(node, dict):
        for key, value in node.items():
            yield str(key)
            yield from _words(value)
    elif isinstance(node, list):
        for item in node:
            yield from _words(item)
    else:
        yield str(node)

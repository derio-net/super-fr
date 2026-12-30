"""The walk of an acceptance row that a Test Plan step or an op proves (spec
2026-12-batch-premerge-ops-coverage R10, R11, R13; spec 2026-11-27-ops-gate-truth R9).

`walk_item` builds one walk and its acceptance item, for `fr closeout outcome --ran` and for
`fr ops`. The status it writes is bookkeeping: `walked` once no harness the row names is left
over its walks. No gate trusts it (R14).

`OpRows` is what `fr ops prove`, `attest` and `apply` know of the rows their ops name. It is
resolved before an op runs or a note is recorded (`resolve`): an unknown row, an unreadable
fragment and a fragment with uncommitted changes refuse there, with nothing run. After an op's
entry is written, `after` builds the walks it settles, and the caller commits them with the
entry (`fr.ops.record_commit.Recording`). A row is walked once every op that names it is closed
by a record that counts, and the walk names each op's entry; a later `failed` or `open` record
over a walk an op wrote writes a failing walk and sets the row `walk-owed`. A row nobody walked
collects no failure.
"""

from __future__ import annotations

import contextlib
import datetime as _dt
import re
import shlex
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

from fr.acceptance.model import AcceptanceError, Walk
from fr.acceptance.walks import latest_walk, owed_harnesses, walk_verified

if TYPE_CHECKING:
    from fr.acceptance.model import Row
    from fr.journal.model import JournalEntry
    from fr.ops.coverage import OwedRow
    from fr.ops.engine import Journal
    from fr.ops.evidence import OpEvidence
    from fr.ops.load import LoadedOp
    from fr.ops.source import OpsSource
    from fr.record.model import AcceptanceItem
    from fr.run.model import RunState

OPS_EVIDENCE = "ops: "
"""How the evidence of a walk an op wrote begins: `ops: <op> (<entry>), …`."""
REOPENS = frozenset({"failed", "open"})
"""The results that take a walk an op wrote back (R10)."""


class RowWalkError(ValueError):
    """The rows an op names cannot be walked; nothing ran."""


def walk_item(
    row: Row, walk: Walk, *, notes: str, exclude: Collection[Walk] = ()
) -> tuple[AcceptanceItem, str]:
    """*walk* appended to *row*, as an acceptance item and one line. A passing walk moves the
    row to `walked` when no harness it names is left over its walks less *exclude* (those the
    PR head carries, R12), else keeps its status and says which harness still owes it; a
    failing one sets it `walk-owed`. *notes*: the row's note for a move."""
    from fr.record.model import AcceptanceItem

    after = row.model_copy(update={"walks": (*row.walks, walk)})
    if walk.outcome != "pass":
        item = AcceptanceItem(id=row.id, status="walk-owed", notes=notes, walk=walk)
        return item, f"{row.id}: walk failed; walk-owed"
    mine = [w for w in after.walks if w not in exclude]
    if walk_verified(after.model_copy(update={"walks": tuple(mine)})):
        return AcceptanceItem(
            id=row.id, status="walked", notes=notes, walk=walk
        ), f"{row.id}: walked"
    owed = owed_harnesses(after, mine)
    kept = "; ".join(x for x in (row.notes, f"walked on {walk.harness}") if x)
    item = AcceptanceItem(id=row.id, status=row.status, notes=kept, walk=walk)
    return item, f"{row.id}: walk recorded on {walk.harness}; still owed: {', '.join(owed)}"


def _now() -> str:
    return _dt.datetime.now(_dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def closed_as(lo: LoadedOp, ev: OpEvidence | None) -> str | None:
    """`DONE` or `N/A` when *ev* closes *lo* by a record that counts, else None."""
    from fr.ops.evidence import recorded_close

    label = recorded_close(lo, ev) if ev is not None else None
    return None if label is None else label.split(" ", 1)[0]


_CITED = re.compile(r"([^\s,()]+) \(([^\s,()]+)\)")


def cited(walk: Walk) -> list[tuple[str, str]]:
    """The `(op, entry id)` pairs a passing walk an op wrote names; `[]` for any other."""
    if walk.outcome != "pass" or not op_walk(walk):
        return []
    return _CITED.findall(walk.evidence[len(OPS_EVIDENCE) :])


def walker(lo: LoadedOp, ev: OpEvidence) -> tuple[str, str]:
    """Who walked the rows *ev* closed (R11): the harness and model a proof or an attestation
    names (`operator` and `human` by default), `fr-ops-probe` and `op:<id>` for a check."""
    from fr.ops.binding import OPERATOR, PROBE_HARNESS
    from fr.ops.evidence import BOUND_RESULTS

    if ev.result in BOUND_RESULTS:
        return ev.harness or OPERATOR[0], ev.model or OPERATOR[1]
    return PROBE_HARNESS, f"op:{lo.op.id}"


def op_walk(walk: Walk) -> bool:
    """Whether an op wrote *walk*."""
    return walk.evidence.startswith(OPS_EVIDENCE)


@dataclass
class OpRows:
    """The rows the ops of one source name, resolved before any of them runs."""

    root: Path
    run: RunState
    features: Mapping[str, str | None]
    """Per row, the feature whose fragment a merged row's amendment goes to: the run's spec;
    for a debug run the one fragment of its branch that amends the row (`_amending_fragment`),
    None when none does (a row still pending moves in place)."""
    owed: Mapping[str, OwedRow]
    """Every pre-merge, operator-driven row of the run, by id, with its effective strategy."""
    namers: Mapping[str, tuple[LoadedOp, ...]]
    """Each named row -> every pre-merge op of the source that names it."""
    evidence: Callable[[], Journal]
    """A fresh read of the source's evidence: each call sees what was recorded since."""
    lines: list[str] = field(default_factory=list)
    """What the walks written so far say, one line per row."""

    def _rows(self) -> dict[str, Row]:
        from fr.acceptance.fold import effective
        from fr.settings import SettingsError

        try:
            return {r.id: r for r in effective(self.root).matrix.rows if r.id in self.namers}
        except (AcceptanceError, SettingsError, OSError, UnicodeDecodeError) as exc:
            raise RowWalkError(f"the acceptance rows cannot be read: {exc}") from exc

    def _writes(self, items: Sequence[AcceptanceItem]) -> tuple[dict[Path, str], list[str]]:
        from fr.acceptance.amend import NO_FEATURE
        from fr.record.apply import RecordRefusedError, acceptance_writes

        writes: dict[Path, str] = {}
        lines: list[str] = []
        for feature in dict.fromkeys(self.features.get(i.id) for i in items):
            mine = [i for i in items if self.features.get(i.id) == feature]
            try:
                got, said = acceptance_writes(self.root, mine, feature=feature)
            except RecordRefusedError as exc:
                hint = ""
                if NO_FEATURE in str(exc):
                    hint = f"; {_amend_first(self.run, [i.id for i in mine])}"
                raise RowWalkError(f"the walk cannot be written: {exc}{hint}") from exc
            writes.update(got)
            lines += said
        return writes, lines

    def check(self) -> None:
        """R10 step 1: every named row is readable and its fragment holds no uncommitted
        change, judged on the walk it would get. Raises `RowWalkError`."""
        from fr.git import GitUnavailableError
        from fr.ops.record_commit import _dirty

        rows = self._rows()
        if missing := sorted(set(self.namers) - set(rows)):
            raise RowWalkError(f"no acceptance row {', '.join(missing)} to walk here")
        at = _now()
        items = [
            walk_item(rows[rid], Walk(strategy=self.owed[rid].strategy, harness="operator",
                                      model="human", outcome="pass", at=at,
                                      evidence=OPS_EVIDENCE), notes="a walk")[0]
            for rid in sorted(self.namers)
        ]  # fmt: skip
        writes, _ = self._writes(items)
        for path in writes:
            try:
                dirty = path.exists() and _dirty(path)
            except GitUnavailableError as exc:
                raise RowWalkError(f"whether {path} is committed cannot be told: {exc}") from exc
            if dirty:
                raise RowWalkError(
                    f"the acceptance fragment {path} has uncommitted changes: commit them "
                    "first, so the walk is committed with the op's record"
                )

    def due(self, row_ids: Iterable[str]) -> list[tuple[AcceptanceItem, str]]:
        """The walks *row_ids* are owed now, each with the line that says it once written: a
        passing one once every op naming the row is closed, naming each op's entry (none when
        the row already has it), and a failing one over a walk an op wrote once one of them is
        recorded `failed` or `open`."""
        journal = self.evidence()

        def latest(lo: LoadedOp) -> OpEvidence | None:
            return journal.latest(lo.op.id, runbook=lo.runbook)

        rows = self._rows()
        items: list[tuple[AcceptanceItem, str]] = []
        at = _now()
        for rid in sorted(set(row_ids) & set(self.namers)):
            row, strategy = rows[rid], self.owed[rid].strategy
            evs = [(lo, latest(lo)) for lo in self.namers[rid]]
            states = [closed_as(lo, ev) for lo, ev in evs]
            # every op naming it closed, and one at least DONE (R10): an op that does not
            # apply here is closed, and walks nothing by itself
            if all(states) and "DONE" in states:
                done = [(lo, ev) for (lo, ev), s in zip(evs, states, strict=True)
                        if s == "DONE" and ev is not None]  # fmt: skip
                named = ", ".join(f"{lo.op.id} ({ev.entry_id})" for lo, ev in done)
                evidence = OPS_EVIDENCE + named
                if any(w.outcome == "pass" and w.evidence == evidence for w in row.walks):
                    continue
                # the walker is the closer of a harness the row still owes (R11), the last
                # closer only when none names one
                owed = set(owed_harnesses(row)) if row.harnesses else set()
                pool = [(lo, ev) for lo, ev in done if walker(lo, ev)[0] in owed] or done
                lo, ev = max(pool, key=lambda pair: _stamp(pair[1]))
                harness, model = walker(lo, ev)
                walk = Walk(strategy=strategy, harness=harness, model=model, outcome="pass",
                            at=at, evidence=evidence)  # fmt: skip
                item, line = walk_item(row, walk, notes=f"walked by {named}")
            else:
                back = [(lo, ev) for lo, ev in evs if ev is not None and ev.result in REOPENS]
                if not back or not row.walks:
                    continue
                last = latest_walk(row.walks)
                if last.outcome != "pass" or not op_walk(last):
                    continue  # a row no op walked collects no failure
                lo, ev = max(back, key=lambda pair: _stamp(pair[1]))
                harness, model = last.harness, last.model
                said = f"{lo.op.id} ({ev.entry_id}) recorded {ev.result}"
                walk = Walk(strategy=strategy, harness=harness, model=model, outcome="fail",
                            at=at, evidence=OPS_EVIDENCE + said)  # fmt: skip
                item, line = walk_item(row, walk, notes=f"op {said}: its walk is owed again")
            items.append((item, line))
        return items

    def write(self, row_ids: Iterable[str]) -> list[Path]:
        """Write the walks *row_ids* are owed (`due`), say each (`lines`) and note them as made
        here (`fr.ops.own_records`); the fragments written. All of them or, with a
        `RowWalkError` naming what could not be read or written, none."""
        from fr.git import GitUnavailableError
        from fr.journal.model import JournalParseError
        from fr.ops.own_records import note, walk_digest
        from fr.settings import SettingsError

        try:
            due = self.due(row_ids)
            writes = self._writes([item for item, _ in due])[0] if due else {}
            _write_all(writes)
        except (AcceptanceError, GitUnavailableError, JournalParseError, SettingsError,
                OSError, UnicodeDecodeError) as exc:  # fmt: skip
            raise RowWalkError(f"the walk cannot be written: {exc}") from exc
        note(self.root, [walk_digest(i.id, i.walk) for i, _ in due if i.walk is not None])
        self.lines += [line for _, line in due]
        return list(writes)

    def after(self, entry: JournalEntry) -> list[Path]:
        """The walks the op entry *entry* settles, written; the fragments written (`settle`)."""
        from fr.journal.model import op_fields

        op = op_fields(entry).get("op") or ""
        rows = [rid for rid, namers in self.namers.items() if any(lo.op.id == op for lo in namers)]
        return self.settle(op, rows, f"{entry.id} is recorded")

    def settle(self, op: str, row_ids: Iterable[str], stands: str) -> list[Path]:
        """Write the walks *op* settles on *row_ids*; the fragments written. A walk that cannot
        be written is said, with what *stands* all the same: the next `fr ops apply` of the op
        writes it (R13)."""
        from fr.ops.record_commit import _say

        try:
            return self.write(row_ids)
        except RowWalkError as exc:
            _say(
                f"fr: {stands}, but its rows were not walked: {exc}. Clear that, then run "
                f"`fr ops apply {shlex.quote(op)} --yes` with the same --plan or --run: it writes "
                "the walk and does not run the op's `apply:` again"
            )
            return []


def _write_all(writes: Mapping[Path, str]) -> None:
    """Write each file; when one fails, the ones before it are put back and its `OSError`
    raised, so no fragment stays changed with nobody to commit it."""
    from fr.artifacts.atomic import write_text_atomic

    before: dict[Path, str | None] = {}
    try:
        for path, text in writes.items():
            was = path.read_text() if path.is_file() else None
            path.parent.mkdir(parents=True, exist_ok=True)
            write_text_atomic(path, text)
            before[path] = was
    except OSError:
        for path, was in before.items():
            with contextlib.suppress(OSError):
                path.unlink() if was is None else write_text_atomic(path, was)
        raise


def _stamp(ev: OpEvidence) -> Any:
    from fr.journal.model import journal_stamp_as_utc

    return journal_stamp_as_utc(ev.created)


def _feature(run: RunState) -> str | None:
    from fr.acceptance.fragment import fragment_slug_for_spec
    from fr.requirements import run_spec

    spec = run_spec(run)
    return fragment_slug_for_spec(spec) if spec else None


def resolve(
    source: OpsSource,
    ops: Sequence[LoadedOp],
    selected: Sequence[LoadedOp],
    evidence: Callable[[], Journal],
) -> OpRows | None:
    """The rows the *selected* ops name, before any of them runs (R10 step 1); None when they
    name none, or under `artifacts.acceptance: off`, where no row is walked. *ops*: every op of
    the source, which a row's walk waits for. Raises `RowWalkError` naming the run that cannot
    be told, a row that is no pre-merge row of the run, a row whose strategy does not resolve,
    an unreadable fragment or one with uncommitted changes."""
    from fr.ops.binding import BindingError, run_of
    from fr.ops.coverage import CoverageError, run_coverage
    from fr.run.followup import is_debug

    named = {rid for lo in selected for rid in lo.op.rows}
    if not named:
        return None
    try:
        run = run_of(source)
        found = run_coverage(source.root, run)
    except (BindingError, CoverageError) as exc:
        raise RowWalkError(str(exc)) from exc
    if found is None:
        return None
    owed = {r.id: r for r in found.rows}
    if unknown := sorted(named - set(owed)):
        if is_debug(run) and set(unknown) <= _merged_unamended(source.root):
            raise RowWalkError(_amend_first(run, unknown))
        raise RowWalkError(
            f"row(s) {', '.join(unknown)} named in `rows:` are no acceptance row of run "
            f"{run.run} that a person walks before the merge"
        )
    if unresolved := sorted(rid for rid in named if owed[rid].error):
        raise RowWalkError(
            f"the strategy of row(s) {', '.join(unresolved)} does not resolve, so no walk of "
            "them can be recorded"
        )
    namers = {
        rid: tuple(lo for lo in ops if lo.op.phase == "pre-merge" and rid in lo.op.rows)
        for rid in sorted(named)
    }
    feature = _feature(run)
    features = {
        rid: feature if feature is not None else _amending_fragment(source.root, rid)
        for rid in namers
    }
    rows = OpRows(source.root, run, features, owed, namers, evidence)
    rows.check()
    return rows


def _amend_first(run: RunState, rids: Sequence[str]) -> str:
    """The commands that let debug run *run* walk the merged rows *rids* under `repo` (R7, R10):
    an amendment of each in a fragment of its own, named after the run, which names no spec."""
    import shlex

    commands = "; ".join(
        "`fr " + shlex.join([
            "acceptance", "amend", "--id", rid, "--op", "set-status", "--status", "walk-owed",
            "--notes", f"owed a walk by run {run.run}",
            "--why", f"run {run.run} proves it before its merge", "--feature", run.run,
        ]) + "`"
        for rid in rids
    )  # fmt: skip
    return (
        f"row(s) {', '.join(rids)} merged on the default branch and no fragment of this branch "
        f"amends them, so their walk has no place here: amend each first ({commands}), then run "
        "this again"
    )


def _merged_unamended(root: Path) -> set[str]:
    """The rows a person walks before the merge that this checkout holds, whoever added them:
    under `repo`, one of them that is no row of the branch is a merged one it does not amend.
    None elsewhere, where a run's rows are its own feature's."""
    from fr.acceptance.fold import effective
    from fr.artifacts.paths import outside_repo
    from fr.ops.coverage import owed_rows
    from fr.settings import SettingsError
    from fr.verification.rows import SpecVerification

    if outside_repo(root) is not None:
        return set()
    try:
        rows = effective(root).matrix.rows
    except (AcceptanceError, SettingsError, OSError, UnicodeDecodeError) as exc:
        raise RowWalkError(f"the acceptance rows cannot be read: {exc}") from exc
    return {r.id for r in owed_rows(rows, SpecVerification(root)) if not r.error}


def _amending_fragment(root: Path, rid: str) -> str | None:
    """The feature of the one acceptance fragment this branch amended row *rid* in since its
    merge base with the default branch (`fr.acceptance.fold.amending_features`): where a debug
    run, which names no spec, amends a merged row (R7, R10). None under quiet and stealth (the
    branch's own feature takes it), when no such fragment exists, or when the checkout has no
    remote at all. Raises `RowWalkError` when several do, and when a remote exists but its default
    branch, or the merge base, cannot be read: unknown is never "unmerged"."""
    from fr.acceptance.fold import amending_features
    from fr.artifacts.layout import layout_for
    from fr.artifacts.paths import outside_repo
    from fr.git import (
        GitRefusal,
        GitUnavailableError,
        git_answer,
        remote_default_ref,
        remote_name,
    )

    if outside_repo(root) is not None:
        return None
    unread = f"the default branch cannot be read, so whether row {rid} merged cannot be told"
    try:
        remotes = git_answer(root, "remote")
        remote, default = remote_name(root), remote_default_ref(root)
    except GitUnavailableError as exc:
        raise RowWalkError(f"{unread}: {exc}") from exc
    if remotes.returncode != 0:
        raise RowWalkError(f"{unread}: git could not list remotes: {remotes.stderr.strip()}")
    if not remotes.stdout.split():
        return None  # no remote at all: nothing merged anywhere, each row moves in place
    for said in (remote, default):
        if isinstance(said, GitRefusal):
            raise RowWalkError(f"{unread}: {said.reason}")
    if default is None:
        name = shlex.quote(str(remote))
        raise RowWalkError(
            f"{unread}: `git fetch {name}` and `git remote set-head {name} -a`, then run this again"
        )
    try:
        found = amending_features(root, layout_for(root, read_only=True), rid)
    except (AcceptanceError, GitUnavailableError, OSError, ValueError) as exc:
        raise RowWalkError(f"the fragments that amend row {rid} cannot be read: {exc}") from exc
    if len(found) > 1:
        raise RowWalkError(
            f"row {rid} is amended in several fragments of this branch ({', '.join(found)}), "
            "so where its walk goes cannot be told: keep its amendments in one"
        )
    return found[0] if found else None

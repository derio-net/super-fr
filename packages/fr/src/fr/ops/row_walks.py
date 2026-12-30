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

import datetime as _dt
import sys
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

from fr.acceptance.model import Walk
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


def _walks(lo: LoadedOp, ev: OpEvidence | None) -> bool:
    """Whether *ev* closes *lo* as DONE by a record that counts: an N/A op walks no row."""
    from fr.ops.evidence import recorded_close

    return ev is not None and (recorded_close(lo, ev) or "").startswith("DONE")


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
    feature: str | None
    """The fragment a merged row's amendment goes to: the run's spec; None for a debug run,
    whose own feature's fragment the writer finds."""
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
        from fr.acceptance.model import AcceptanceError
        from fr.settings import SettingsError

        try:
            return {r.id: r for r in effective(self.root).matrix.rows if r.id in self.namers}
        except (AcceptanceError, SettingsError) as exc:
            raise RowWalkError(f"the acceptance rows cannot be read: {exc}") from exc

    def _writes(self, items: Sequence[AcceptanceItem]) -> tuple[dict[Path, str], list[str]]:
        from fr.record.apply import RecordRefusedError, acceptance_writes

        try:
            return acceptance_writes(self.root, items, feature=self.feature)
        except RecordRefusedError as exc:
            raise RowWalkError(f"the walk cannot be written: {exc}") from exc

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

    def due(self, row_ids: Iterable[str]) -> list[AcceptanceItem]:
        """The walks *row_ids* are owed now: a passing one once every op naming the row is
        closed, naming each op's entry (none when the row already has it), and a failing one
        over a walk an op wrote once one of them is recorded `failed` or `open`."""
        journal = self.evidence()

        def latest(lo: LoadedOp) -> OpEvidence | None:
            return journal.latest(lo.op.id, runbook=lo.runbook)

        rows = self._rows()
        items: list[AcceptanceItem] = []
        at = _now()
        for rid in sorted(set(row_ids) & set(self.namers)):
            row, strategy = rows[rid], self.owed[rid].strategy
            evs = [(lo, latest(lo)) for lo in self.namers[rid]]
            if all(_walks(lo, ev) for lo, ev in evs):
                closed = [(lo, ev) for lo, ev in evs if ev is not None]
                named = ", ".join(f"{lo.op.id} ({ev.entry_id})" for lo, ev in closed)
                evidence = OPS_EVIDENCE + named
                if any(w.outcome == "pass" and w.evidence == evidence for w in row.walks):
                    continue
                lo, ev = max(closed, key=lambda pair: _stamp(pair[1]))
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
            items.append(item)
            self.lines.append(line)
        return items

    def write(self, row_ids: Iterable[str]) -> list[Path]:
        """Write the walks *row_ids* are owed (`due`); the fragments written."""
        from fr.artifacts.atomic import write_text_atomic

        items = self.due(row_ids)
        if not items:
            return []
        writes, _ = self._writes(items)
        for path, text in writes.items():
            path.parent.mkdir(parents=True, exist_ok=True)
            write_text_atomic(path, text)
        return list(writes)

    def after(self, entry: JournalEntry) -> list[Path]:
        """The walks the op entry *entry* settles, written; the fragments written. A walk that
        cannot be written is said, and the op's own result stands: the next `fr ops apply`
        writes it (R13)."""
        from fr.journal.model import op_fields

        op = op_fields(entry).get("op")
        rows = [rid for rid, namers in self.namers.items() if any(lo.op.id == op for lo in namers)]
        try:
            return self.write(rows)
        except RowWalkError as exc:
            print(f"fr: {entry.id} recorded, but its rows were not walked: {exc}",
                  file=sys.stderr, flush=True)  # fmt: skip
            return []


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
    rows = OpRows(source.root, run, _feature(run), owed, namers, evidence)
    rows.check()
    return rows

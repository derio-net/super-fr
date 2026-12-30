"""The wave driver's slots section: its two limits within a pass (spec
2026-12-batch-worker-capacity R3-R12).

Before a pass plans it reads the workers (`_read_workers`): each candidate batch's sessions
(`session_watch.session_items`), each runner asked once through the port `observe`, the same
read the watch and the pages make; `drive_limits` counts them. Before each start the executor
counts from the plan's sets, this pass's own starts and re-homes, and the 5-minute case of
the judgements it has just loaded (`_slot_hold`), so a hand-back made earlier in the pass takes
its slot. A pass that is not quiet leaves `drive-limits.json`; a quiet one asks whether a
freed slot should wake the repos of a held batch (`_wake_repos`).

This module imports no command module, no `fr_dispatch` and no `typer`, and reads no clock
but `ports.now`.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import replace
from datetime import datetime

from fr.triage import drive_limits
from fr.triage.activity import Item, Seen
from fr.triage.batch import batch_item_id, batch_pr, batch_repo, derive_batch_stage, last_dispatch
from fr.triage.batch_dispatch import RunnerDispatchError, dispatch_batch
from fr.triage.batch_drive import Pass
from fr.triage.batch_drive_types import Action
from fr.triage.errors import TriageError
from fr.triage.model import Batch, Facts, Judgements, load_judgements, load_scope_facts
from fr.triage.session_watch import session_items
from fr.triage.timestamps import parse_aware
from fr.triage.wave_driver_ports import DriverState
from fr.triage.wave_driver_snapshot import _find

_UNREAD = "its workers are not read, so each keeps its slot"


def _landings(batches: Iterable[Batch], facts: Facts) -> dict[str, datetime]:
    """When each batch's PR merged, where the facts say."""
    out = {}
    for b in batches:
        pr = batch_pr(b, facts)
        if pr is not None and (at := parse_aware(pr.merged_at)) is not None:
            out[b.id] = at
    return out


class SlotsMixin(DriverState):
    """The two limits of `WaveDriver`'s pass: the reading, the executor's count, the record."""

    _planned: frozenset[str]
    _started: set[str]
    _substituted: set[str]
    _rehomed_now: frozenset[str]
    _limit_held: dict[str, tuple[drive_limits.LimitName, ...]]

    # ------------------------------------------------------------------ the reading

    def _read_workers(self, facts: Facts, judgements: Judgements) -> dict[str, str]:
        """Every active worker of the scope with why (R3-R5): read now, strictly, never from
        an older record. A runner this driver does not carry, cannot load, cannot ask or that
        raises leaves its sessions unread, so they keep their slots; the cause is said once."""
        now = self.ports.now()
        batches = judgements.batches
        stages = {b.id: derive_batch_stage(b, facts) for b in batches}
        landed = _landings(batches, facts)
        record, _ = drive_limits.load_record(self.target)
        previous = record.previous() if record is not None else frozenset[str]()
        sessions: dict[str, tuple[tuple[str, str], ...]] = {}
        by_runner: dict[str, list[Item]] = {}
        elsewhere: set[str] = set()
        for b in drive_limits.candidates(batches, stages, landed, previous, now):
            repo = batch_repo(b, facts)
            if repo is None:
                continue
            items = session_items(repo, b, self.workspace_prefix)
            sessions[b.id] = tuple((i.id, i.runner or "") for i in items)
            for i in items:
                runner = i.runner or ""
                if self.adapter.carries(runner):
                    by_runner.setdefault(runner, []).append(i)
                else:
                    elsewhere.add(runner)
        seen: dict[str, Seen | str] = {}
        for name, asked in sorted(by_runner.items()):
            seen.update(self._observe_runner(name, asked))
        for name in sorted(elsewhere):
            self._report_once(
                f"workers\0elsewhere\0{name}",
                f"runner `{name}` is not this driver's ({self.adapter.name}): its workers count "
                "against the worker limit while their batches are in flight",
            )
        reading = drive_limits.Reading(
            sessions=sessions,
            seen=seen,
            elsewhere=frozenset(elsewhere),
            rehomed=self._rehome_times(sessions),
            previous=previous,
        )
        return drive_limits.active_workers(batches, stages, landed, reading, now)

    def _observe_runner(self, name: str, items: Sequence[Item]) -> dict[str, Seen | str]:
        """What runner *name* says of *items*, or, for each, why it could not say."""
        runner = self._try_runner(name, _UNREAD)
        if runner is None:
            why = f"runner `{name}` could not be loaded"  # `_try_runner` said why, once
        elif not any(callable(getattr(runner, m, None))
                     for m in ("observe_sessions", "session_statuses")):  # fmt: skip
            why = f"runner `{name}` cannot report session status"
        else:
            try:
                got = self.ports.observe(runner, items)
            except Exception as exc:  # noqa: BLE001 - a failed read is unknown, never free
                why = f"runner `{name}` could not be read ({self.ports.one_line(exc)})"
                self._report_once(f"workers\0{name}\0{why}", f"{why}; {_UNREAD}")
            else:
                return {i.id: got.get(i.id, drive_limits.NOT_READ) for i in items}
        return dict.fromkeys((i.id for i in items), why)

    def _rehome_times(
        self, sessions: Mapping[str, Sequence[tuple[str, str]]]
    ) -> dict[str, datetime]:
        """Batch id -> its latest re-home, from the drift ledger (`rehomes.yaml`) and what this
        driver remembers itself (a ledger write that failed)."""
        from fr.triage import drift

        times = dict(self._rehomed)
        try:
            ledger = drift.load_ledger(self.target)
        except TriageError as exc:
            self._report_once(f"workers\0ledger\0{exc}", f"re-homes not read: {exc}")
            ledger = drift.Ledger()
        for entry in ledger.rehomes:
            at = parse_aware(str(entry.get("at") or ""))
            item = str(entry.get("item") or "")
            if at is not None and (item not in times or at > times[item]):
                times[item] = at
        out = {}
        for bid, items in sessions.items():
            found = [times[item] for item, _ in items if item in times]
            if found:
                out[bid] = max(found)
        return out

    # ------------------------------------------------------------------ the executor

    def _slots_begin(self, plan: Pass, rehomed: Iterable[str]) -> None:
        """A pass's executor starts from its plan's sets and the batches `_drift` re-homed."""
        self._planned = frozenset(a.batch for a in plan.actions if a.kind == "dispatch")
        self._started, self._substituted, self._limit_held = set(), set(), {}
        self._rehomed_now = frozenset(rehomed)

    def _not_started(self, batch_id: str) -> None:
        """A start that did not happen holds no slot; a planned one stays pending."""
        if batch_id in self._planned:
            self._unstarted.add(batch_id)

    def _slot_sets(self, judgements: Judgements) -> tuple[dict[str, str], dict[str, str]]:
        """The executor's count now (R7): the plan's sets, what this pass started and
        re-homed, and every batch in the 5-minute case of *judgements*."""
        assert self.last_pass is not None
        started = dict.fromkeys(self._started, drive_limits.JUST_STARTED)
        out = {**self.last_pass.outstanding, **started}
        workers = dict(self.last_pass.workers)
        now = self.ports.now()
        for b in judgements.batches:
            if b.id not in workers and (just := drive_limits.recent(b, now)) is not None:
                workers[b.id] = just
        workers.update({**dict.fromkeys(self._rehomed_now, drive_limits.JUST_STARTED), **started})
        return out, workers

    def _slot_hold(self, judgements: Judgements) -> str | None:
        out, workers = self._slot_sets(judgements)
        return drive_limits.hold(
            out, workers, max_inflight=self.max_inflight, max_workers=self._max_workers()
        )

    def _max_workers(self) -> int:
        return self.max_workers if self.max_workers is not None else self.max_inflight

    def _substitute(self, action: Action) -> Action:
        """A batch a limit held in the plan, asked again at its place in the order (R10):
        a dispatch when a planned start that did not happen left room for it."""
        named = drive_limits.limits_named(action.detail) if action.kind == "held" else ()
        if not named:
            return action
        detail = action.detail
        if len(self._unstarted) > len(self._substituted):  # only a start that did not happen
            judgements = load_judgements(self.target / "judgements.yaml")
            again = self._slot_hold(judgements)
            if again is None:
                wave = _find(self.ports, judgements.batches, action.batch).wave
                return replace(
                    action, kind="dispatch", detail=f"wave {'-' if wave is None else wave}"
                )
            detail = again
        self._limit_held[action.batch] = drive_limits.limits_named(detail)
        return replace(action, detail=detail)

    def _start(
        self, action: Action, facts: Facts, judgements: Judgements, batch: Batch, repo: str
    ) -> tuple[str, bool]:
        """Start *batch* when both limits have room, counted as `_slot_sets` counts (R7).
        A worker limit filled within the pass holds it with the plan's words; an outstanding
        count that disagrees with the plan is a warning. A runner that refuses or fails to
        start it is reported, holds no slot, and is tried again later (R10)."""
        limit = self._slot_hold(judgements)
        if limit is not None:
            self._not_started(batch.id)
            named = drive_limits.limits_named(limit)
            if "worker" in named:
                self._limit_held[batch.id] = named
                self._cap_refused = "held"
                return limit, False
            self._cap_refused = "warn"  # the plan ordered it: a disagreement, never a plain hold
            assert self.last_pass is not None
            out = self._slot_sets(judgements)[0]
            return (f"planned, but the executor counts {len(out)} outstanding against "
                    f"{drive_limits.OUTSTANDING_OPTION} {self.max_inflight} (plan: "
                    f"{', '.join(sorted(self.last_pass.outstanding))})", False)  # fmt: skip
        try:
            with self.ports.capture_console():  # dispatch_batch's own plan: one line here
                dispatch_batch(
                    self.target, facts, judgements, batch,
                    checkout_path=self.path_of(repo), yes=True, group=self.group_of(batch),
                    read_errors=True, driver=self.adapter, load=self.runner,
                    label_seen=self._label_seen, ports=self.ports,
                )  # fmt: skip
        except RunnerDispatchError as exc:
            self._not_started(batch.id)
            return self._dispatch_failed(batch, str(exc), exc.__cause__), False
        self._started.add(batch.id)
        if batch.id not in self._planned:
            self._substituted.add(batch.id)
        after = _find(
            self.ports, load_judgements(self.target / "judgements.yaml").batches, batch.id
        )
        event = last_dispatch(after)
        assert event is not None
        return f"dispatched to {event.runner} as {batch_item_id(repo, batch.id)}", True

    def _slot_counts(self, plan: Pass) -> str:
        """Both counts as a pass ends with them (R9): what the executor counted, or, in plan
        mode, the plan's sets with its starts."""
        if self.yes:
            out, workers = self._slot_sets(load_judgements(self.target / "judgements.yaml"))
        else:
            planned = {a.batch for a in plan.actions if a.kind == "dispatch"}
            out, workers = {**plan.outstanding}, {**plan.workers}
            for bid in planned:
                out[bid] = workers[bid] = drive_limits.JUST_STARTED
        return drive_limits.counts_line(
            len(out), self.max_inflight, len(workers), self._max_workers()
        )

    # ------------------------------------------------------------------ the record (R11)

    def _record_limits(self) -> None:
        """Leave `drive-limits.json`: both limits, both sets with their words, the named
        batches and what a limit held. A failed write is one warning per cause."""
        out, workers = self._slot_sets(load_judgements(self.target / "judgements.yaml"))
        record = drive_limits.Record(
            at=self.ports.now(), max_inflight=self.max_inflight, max_workers=self._max_workers(),
            named=tuple(self.named) if self.named else None, outstanding=out, workers=workers,
            held=self._limit_held,
        )  # fmt: skip
        try:
            drive_limits.save_record(self.target, record)
        except OSError as exc:
            cause = f"{type(exc).__name__}: {exc.strerror or exc}"
            self._report_once(
                f"limits\0{cause}", f"{drive_limits.RECORD_FILE} not written ({cause})"
            )

    def _wake_repos(self) -> frozenset[str]:
        """R12: the repos of the batches the last pass's limits held, when a slot freed since:
        the outstanding count as recorded (nothing moved on the forge) and the workers read
        now, both against this driver's limits. Never below the quota floor; empty when
        either limit is still full, so an outstanding hold leaves the pass quiet."""
        if self.pace is not None and self.pace.essential:
            return frozenset()
        record, _ = drive_limits.load_record(self.target)
        if record is None or not record.held or len(record.outstanding) >= self.max_inflight:
            return frozenset()
        try:
            facts = load_scope_facts(self.target / "facts.json", self.scope)
            judgements = load_judgements(self.target / "judgements.yaml")
        except TriageError:
            return frozenset()  # the full pass that follows reads them, and says why
        if len(self._read_workers(facts, judgements)) >= self._max_workers():
            return frozenset()
        repos: set[str] = set()
        for b in judgements.batches:
            if b.id in record.held and (repo := batch_repo(b, facts)) is not None:
                repos.add(repo)
        return frozenset(repos)

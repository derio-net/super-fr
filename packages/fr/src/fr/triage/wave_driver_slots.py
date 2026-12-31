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
from fr.triage.batch_dispatch import dispatch_batch
from fr.triage.batch_drive import IN_FLIGHT, Pass
from fr.triage.batch_drive_types import Action
from fr.triage.errors import TriageError
from fr.triage.model import Batch, Facts, Judgements, load_judgements, load_scope_facts
from fr.triage.prerequisites import PrerequisiteHoldError
from fr.triage.runner_ready import RunnerDispatchError
from fr.triage.session_watch import session_items
from fr.triage.timestamps import parse_aware
from fr.triage.wave_driver_ports import DriverState
from fr.triage.wave_driver_snapshot import _chosen, _find

_UNREAD = (
    "its workers are not read, so each keeps its slot; one whose batch landed or last moved "
    "over 24 hours ago holds none, and is read again on the next pass"
)
_LOST = (
    "until a pass writes it again, a worker it saw past 24 hours is not read, a failed start "
    "is tried in the usual order, and a held batch does not wake a quiet pass"
)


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
    _down: dict[str, int]  # per pass: runner -> its starts in a row that did not happen
    _down_said: set[str]  # per pass: the runners whose stop was said
    _judged: tuple[tuple[int, int], Judgements] | None  # per pass: the file's stat, parsed
    _kept_limits: drive_limits.Record | None  # the record this driver could not write
    _failed_before: dict[str, datetime]  # per pass: when each proposed batch's start failed
    _failed_now: dict[str, datetime]  # per pass: the starts that failed in this pass
    _watched: frozenset[str]  # past 24 hours: unread now, so read again (l-errors-r2)

    # ------------------------------------------------------------------ the reading

    def _read_workers(self, facts: Facts, judgements: Judgements) -> dict[str, str]:
        """Every active worker of the scope with why (R3-R5): read now, strictly, never from
        an older record. A runner this driver does not carry, cannot load, cannot ask or that
        raises leaves its sessions unread, so they keep their slots; the cause is said once."""
        now = self.ports.now()
        batches = judgements.batches
        stages = {b.id: derive_batch_stage(b, facts) for b in batches}
        landed = _landings(batches, facts)
        record = self._limits_record()
        previous = record.previous() if record is not None else frozenset[str]()
        sessions: dict[str, tuple[tuple[str, str], ...]] = {}
        by_runner: dict[str, list[Item]] = {}
        elsewhere: set[str] = set()
        missing: list[str] = []  # in flight, but the facts do not name its repo (p1-r3)
        for b in drive_limits.candidates(batches, stages, landed, previous, now):
            repo = batch_repo(b, facts)
            if repo is None:
                missing += [b.id] if stages.get(b.id) in IN_FLIGHT else []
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
        rehomed, ledger_read = self._rehome_times(sessions)
        reading = drive_limits.Reading(
            sessions=sessions,
            seen=seen,
            elsewhere=frozenset(elsewhere),
            rehomed=rehomed,
            previous=previous,
        )
        out = drive_limits.active_workers(batches, stages, landed, reading, now)
        self._watched = drive_limits.still_watched(batches, stages, reading)
        rehoming = [  # p1-r13: its runner still holds a re-home not yet recorded
            bid
            for bid, items in sessions.items()
            if any(self._rehome_pending(r, i) for i, r in items)
        ]
        unledgered = [] if ledger_read else [  # l-errors-r4: a re-home under 5 minutes?
            bid
            for bid, items in sessions.items()
            if stages.get(bid) in IN_FLIGHT and any(self._can_rehome(r) for _, r in items)
        ]  # fmt: skip
        return {
            **dict.fromkeys(missing, drive_limits.unknown_words(drive_limits.NO_REPO)),
            **dict.fromkeys(unledgered, drive_limits.unknown_words(drive_limits.NO_LEDGER)),
            **dict.fromkeys(rehoming, drive_limits.REHOMING),
            **out,
        }

    def _limits_record(self) -> drive_limits.Record | None:
        """The last record: the one this driver could not write first, else the file. An
        unusable file is said once per cause, with what is lost (l-errors-r3)."""
        if self._kept_limits is not None:
            return self._kept_limits
        record, unusable = drive_limits.load_record(self.target)
        if unusable is not None:
            self._report_once(f"limits\0read\0{unusable}", f"{unusable}; {_LOST}")
        return record

    def _can_rehome(self, name: str) -> bool:
        """Whether runner *name*, carried by this driver, can re-home a session."""
        if not self.adapter.carries(name):
            return False
        runner, _ = self.ports.try_load(name, self.runner)
        return callable(getattr(runner, "rehome", None))

    def _rehome_pending(self, name: str, item_id: str) -> bool:
        """Whether runner *name* still holds a re-home of *item_id* (p1-r13), through its
        optional `rehome_pending` (`fr_dispatch.protocols.RehomeTracker`). A runner without it,
        or one this driver does not carry, cannot load or read, holds none: its own reads say
        what failed."""
        if not self.adapter.carries(name):
            return False
        runner, _ = self.ports.try_load(name, self.runner)
        try:
            ask = getattr(runner, "rehome_pending", None)
            return callable(ask) and bool(ask(item_id))
        except Exception:  # noqa: BLE001 - the session read says what failed
            return False

    def _failed_starts(self, facts: Facts, judgements: Judgements) -> dict[str, datetime]:
        """p1-r12: when each batch's start last failed, from this driver's record (kept in
        memory when it could not be written), so a new process rotates too; a batch no
        longer proposed forgets it. The planner tries those batches last."""
        record = self._limits_record()
        failed = record.failed if record is not None else {}
        self._failed_before = {
            b.id: failed[b.id]
            for b in judgements.batches
            if b.id in failed and derive_batch_stage(b, facts) == "proposed"
        }
        return self._failed_before

    def _observe_runner(self, name: str, items: Sequence[Item]) -> dict[str, Seen | str]:
        """What runner *name* says of *items*, or, for each, why it could not say. A runner
        that could not be loaded is tried again on every pass (p1-r2); each cause is said
        once."""
        runner, failed = self.ports.try_load(name, self.runner)
        if runner is None:
            why = f"runner `{name}` could not be loaded ({failed})"
            self._report_once(f"workers\0load\0{name}\0{failed}", f"{why}; {_UNREAD}")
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
    ) -> tuple[dict[str, datetime], bool]:
        """Batch id -> its latest re-home, from the drift ledger (`rehomes.yaml`) and what this
        driver remembers itself (a ledger write that failed); and whether the ledger was read."""
        from fr.triage import drift

        times = dict(self._rehomed)
        read = True
        try:
            ledger = drift.load_ledger(self.target)
        except TriageError as exc:
            self._report_once(
                f"workers\0ledger\0{exc}",
                f"re-homes not read: {exc}; a batch in flight on a runner that can re-home "
                "keeps its worker slot as state unknown until the ledger can be read",
            )
            ledger, read = drift.Ledger(), False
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
        return out, read

    # ------------------------------------------------------------------ the executor

    def _slots_begin(self, plan: Pass, rehomed: Iterable[str]) -> None:
        """A pass's executor starts from its plan's sets and the batches `_drift` re-homed."""
        self._planned = frozenset(a.batch for a in plan.actions if a.kind == "dispatch")
        self._started, self._substituted, self._limit_held = set(), set(), {}
        self._rehomed_now = frozenset(rehomed)
        self._down, self._down_said, self._judged = {}, set(), None
        self._failed_now = {}

    def _judgements_now(self) -> Judgements:
        """`judgements.yaml`, parsed again only once a write changed it (p1-r9)."""
        path = self.target / "judgements.yaml"
        stat = path.stat()
        key = (stat.st_mtime_ns, stat.st_size)
        if self._judged is None or self._judged[0] != key:
            self._judged = (key, load_judgements(path))
        return self._judged[1]

    def _runner_of(self, facts: Facts, batch: Batch, repo: str) -> str:
        """The runner a start of *batch* goes to; "" when its launch does not resolve, which
        `dispatch_batch` then meets and says."""
        try:
            return str(self._launch(facts, batch, repo).runner)
        except Exception:  # noqa: BLE001 - the start itself reports it
            return ""

    def _runner_down(self, name: str) -> str | None:
        """p1-r4: once two starts in a row on runner *name* did not happen, it is asked no
        more this pass: the line that says so, in full once a pass; None while it is asked."""
        if not name or self._down.get(name, 0) < 2:
            return None
        if name in self._down_said:
            return f"not started: runner `{name}` is not asked again this pass (said above)"
        self._down_said.add(name)
        return (f"not started: runner `{name}` did not start two batches in a row: it is not "
                "asked again this pass")  # fmt: skip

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

    def _substitute(self, action: Action, facts: Facts) -> Action:
        """A batch a limit held in the plan, asked again at its place in the order (R10):
        a dispatch when a planned start that did not happen left room for it, unless its
        runner is asked no more this pass (p1-r4)."""
        named = drive_limits.limits_named(action.detail) if action.kind == "held" else ()
        if not named:
            return action
        detail = action.detail
        if len(self._unstarted) > len(self._substituted):  # only a start that did not happen
            judgements = self._judgements_now()
            again = self._slot_hold(judgements)
            if again is None:
                batch = _find(self.ports, judgements.batches, action.batch)
                repo = batch_repo(batch, facts)
                down = self._runner_down(self._runner_of(facts, batch, repo) if repo else "")
                if down is not None:
                    return replace(action, detail=down)
                wave = batch.wave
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
        name = self._runner_of(facts, batch, repo)
        if (down := self._runner_down(name)) is not None:
            self._not_started(batch.id)
            self._cap_refused = "held"
            return down, False
        try:
            with self.ports.capture_console():  # dispatch_batch's own plan: one line here
                dispatch_batch(
                    self.target, facts, judgements, batch,
                    checkout_path=self.path_of(repo), yes=True, group=self.group_of(batch),
                    read_errors=True, driver=self.adapter, load=self.runner,
                    label_seen=self._label_seen, ports=self.ports,
                    views=self._landing_view(facts), clones=self._proof_clone,
                    scope=tuple(self.scope_args),
                )  # fmt: skip
        except PrerequisiteHoldError as exc:  # R6: lost since the pass: no claim, launch or slot
            self._not_started(batch.id)
            self._hold_again[f"{batch.id}\0dispatch\0{exc.reason}"] = repo  # asked again
            return f"held: {exc.reason}", False
        except RunnerDispatchError as exc:
            self._not_started(batch.id)
            self._down[name] = self._down.get(name, 0) + 1
            self._failed_now[batch.id] = self.ports.now()  # tried after the others (p1-r12)
            return self._dispatch_failed(batch, str(exc), exc.__cause__), False
        self._down[name] = 0
        self._failed_now.pop(batch.id, None)
        self._started.add(batch.id)
        if batch.id not in self._planned:
            self._substituted.add(batch.id)
        after = _find(self.ports, self._judgements_now().batches, batch.id)
        event = last_dispatch(after)
        assert event is not None
        return f"dispatched to {event.runner} as {batch_item_id(repo, batch.id)}", True

    def _slot_counts(self, plan: Pass) -> str:
        """Both counts as a pass ends with them (R9): what the executor counted, or, in plan
        mode, the plan's sets with its starts."""
        if self.yes:
            out, workers = self._slot_sets(self._judgements_now())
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
        batches as resolved (p1-r7) and what a limit held. A failed write is one warning per
        cause, and the driver keeps the record itself for its own wake (p1-r5)."""
        judgements = self._judgements_now()
        out, workers = self._slot_sets(judgements)
        named = _chosen(self.ports, judgements.batches, self.named) if self.named else None
        record = drive_limits.Record(
            at=self.ports.now(), max_inflight=self.max_inflight, max_workers=self._max_workers(),
            named=tuple(b.id for b in named) if named is not None else None, outstanding=out,
            workers=workers, held=self._limit_held,
            failed={b: at for b, at in {**self._failed_before, **self._failed_now}.items()
                    if b not in self._started}, watched=tuple(sorted(self._watched)),
        )  # fmt: skip
        self._kept_limits = record
        try:
            drive_limits.save_record(self.target, record)
            self._kept_limits = None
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
        record = self._limits_record()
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
        for b in judgements.batches:  # one still proposed: a held batch may have started since
            if b.id not in record.held or derive_batch_stage(b, facts) != "proposed":
                continue
            if (repo := batch_repo(b, facts)) is not None:
                repos.add(repo)
        return frozenset(repos)

"""The wave driver's execute section: a pass, its actions and its pages (spec
2026-11-28-arch-triage-ports R4, R5).

The methods are `WaveDriver`'s own, unchanged; every command-layer effect they take is read
through `self.ports`. This module imports no command module, no `fr_dispatch` and no `typer`.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import replace
from typing import Any

from rich.markup import escape

from fr.artifacts.atomic import write_text_atomic
from fr.artifacts.paths import REPO
from fr.ghclient import UnsupportedForgeOperation
from fr.hostclient import FORGE_ERRORS
from fr.labels import APPROVED_FR, FR_AWAITING_LIVE
from fr.triage import ci_rerun
from fr.triage.approval import settle_approvals
from fr.triage.approval_labels import ensure_approval_label, facts_without_label
from fr.triage.batch import batch_item_id, batch_pr, batch_repo, last_dispatch, pr_open_queue
from fr.triage.batch_dispatch import LIVE_STAGES, TRIAGE_CONFIG_PATH, dispatch_batch
from fr.triage.batch_drive import (
    Snapshot,
    Summary,
    action_line,
    closeout_event,
    summary_line,
    unfinished_waves,
)
from fr.triage.batch_drive_types import Action
from fr.triage.batch_merge import MergeStopError
from fr.triage.claim_sync import ClaimOp, SyncResult, execute, record_releases
from fr.triage.claims import held_line
from fr.triage.components import page
from fr.triage.drive_errors import DriverRefusal
from fr.triage.errors import TriageError
from fr.triage.fresh_sessions import (
    age_unreadable_line,
    drafts_unknown_line,
    refused_handles,
    restart_exclude,
    restart_lines,
)
from fr.triage.gitseam import Checkout, GitError
from fr.triage.ledger import forget_folds
from fr.triage.merge_stops import MergeStop, record_stop
from fr.triage.model import (
    Batch,
    BatchEvent,
    CloseoutEvent,
    CursorReader,
    Facts,
    Judgements,
    load_judgements,
)
from fr.triage.ops_pre_pass import OpsPreUnreadError
from fr.triage.probe import PassPlan
from fr.triage.render import plural
from fr.triage.wave_driver_ports import DriverState
from fr.triage.wave_driver_reach import SINGLE_PASS_RESUME, ForgeReadError, RunnerDispatchError
from fr.triage.wave_driver_reads import _closeout_head
from fr.triage.wave_driver_snapshot import _chosen, _find
from fr.triage.wave_queue import REPORT_KINDS as QUEUE_REPORT_KINDS
from fr.triage.wave_queue import queue_action_line, queue_landed, queue_line
from fr.verification.labels import GateOrderRefused, close_gate_trackers, pass_gate

_REPORTED_AS = {"queue-held": "held", "queue-need": "blocked", "queue-warn": "warn"}
"""The pass action each queue report becomes (`fr.triage.queue_reports.queue_reports`)."""

_GATE_WRITE_FAILURES: tuple[type[Exception], ...] = (*FORGE_ERRORS, UnsupportedForgeOperation)
"""What a gate-ledger write (`awaiting-live`, `gate-pass`) may fail with: reported and
planned again later, never fatal to the pass."""

_SAYS_NOTHING_TWICE = frozenset({
    "close", "claim", "refresh", "release", "settle", "conflict-probe",
    "gate-held", "gate-pass", "eject-handback",
})  # fmt: skip
"""The actions whose empty outcome is "nothing new to say", an earlier pass having said it: no
line then, where any other kind's empty outcome prints the action's detail."""

_LIVE_READ_ACTIONS = frozenset({"closeout-fr", "archive-conflict", "adopt", "settle", "post-merge"})


class ExecuteMixin(DriverState):
    """The execute section of `WaveDriver`: a pass, its actions and its pages."""

    def observation_owed(self) -> bool:
        """Whether a finishing loop owes one more pass before it exits (review p1-r4).

        A pass that ends the drive may itself finish a wave (an archive merge, an adopted
        close-out); only the NEXT pass observes it, so the loop runs that pass once, with
        no nap, whenever some wave was unfinished when the last pass began (R10)."""
        if self._observed_last or not self._unfinished:
            return False
        self._observed_last = True
        return True

    def _settle_approvals(
        self, facts: Facts, judgements: Judgements, carried: frozenset[str] = frozenset()
    ) -> tuple[bool, set[tuple[str, int]]]:
        """Record or void each selected open batch PR's approval before the walk
        (merge-train-safety §A "Recording and voiding", R2); whether it wrote any, and
        the `(repo, PR)` whose label it removed.
        Read-only passes never settle: the walk then reads a first label as approved."""
        repos = {b.id: r for b in judgements.batches if (r := batch_repo(b, facts)) is not None}
        chosen = {b.id for b in _chosen(self.ports, judgements.batches, self.named)}
        # A carried repo (quota-pacing R10) was not read this pass: its labels are read
        # live when its probes next change or at the full pass, never on carried facts.
        unread = {s.repo for s in facts.skipped} | carried | facts.release_refusals().keys()
        by_repo: dict[str, list[tuple[Batch, int]]] = {}
        landed = queue_landed(judgements.queues)  # R12: never read again once landed
        for e in pr_open_queue(judgements.batches, facts, judgements.issues, landed=landed):
            repo = repos.get(e.batch.id)
            if e.batch.id in chosen and repo is not None and repo not in unread:
                by_repo.setdefault(repo, []).append((e.batch, e.pr.number))
        wrote = False
        voided: set[tuple[str, int]] = set()
        writer = self.ports.event_writer(self.target, facts, read_errors=True)

        def record(batch_id: str, event: BatchEvent) -> None:
            nonlocal wrote
            writer(batch_id, event)
            wrote = True

        try:
            for repo, open_prs in sorted(by_repo.items()):
                client = self.client(facts, repo)
                listed = facts.config_for(repo).approvers is not None
                ensure_approval_label(
                    client, repo, self.ports.say, seen=self._label_seen, listed=listed
                )
                removed: set[int] = set()  # queue-followups R1: an ended approval is not in it
                settle_approvals(
                    client, record, repo, open_prs, self.ports.say, now=self.ports.now(),
                    patch_id_of=self._patch_id_of(facts, repo), landed=landed, removed=removed,
                    said=self._waiting_said, trust=self.trust(facts, repo),
                )  # fmt: skip
                voided |= {(repo, n) for n in removed}
        except FORGE_ERRORS as exc:
            raise ForgeReadError(f"a forge read failed: {exc}", code=1) from exc
        return wrote, voided

    def run_pass(self) -> tuple[bool, Summary, list[str]]:
        """One pass: re-collect, decide, act (with --yes) or print the plan.
        Returns whether it acted, the settled summary, and the blocked batch ids.

        Paced (a pacer set, spec 2026-10-12-quota-pacing §B, §C), it probes first: a quiet
        pass ends there; a partial one collects only the changed repos and reads nothing
        live for the carried ones; an essential-only one dispatches nothing and leaves
        the board as it was."""
        self._pass_started = self.ports.now()  # the restart spares what this pass starts (R1)
        self._views.clear()  # a view resolves its ref once: one pass, one read of it
        paced = self._pass_plan()
        if paced is not None and not paced.collects:
            return self._quiet_pass(paced)
        if paced is None or paced.only is None:  # a label or a pass's count moves no tip
            self._ledger_rows.clear()
            forget_folds()
        # The repos the collect actually carried (p2-r5): one value for the ETags it
        # promotes and the snapshot's live reads, so the two cannot drift.
        collected_carried: list[frozenset[str]] = []
        reader: CursorReader = self.cursor_at
        if paced is None:
            ignored = (
                self.ports.recollect(
                    self.scope, self.target, cursor_at=reader, anchor_views=self.view_of_repo
                )
                or {}
            )
        else:
            pacer = self.pacer
            assert pacer is not None

            def after_write(facts: Facts, carried: frozenset[str]) -> None:
                collected_carried.append(carried)
                pacer.after_collect(paced, facts, carried)

            ignored = self.ports.recollect(
                self.scope, self.target, only=paced.only, after_write=after_write,
                cursor_at=reader, anchor_views=self.view_of_repo,
            ) or {}  # fmt: skip
        if self.leased:
            from fr.triage.debug_cutover import publish
            from fr.triage.scope_config import scope_id

            try:
                publish(
                    self.target,
                    scope_id(self.scope),
                    self.lease_check,
                    lambda: self.ports.push_now(self.scope, self.target),
                )
            except TriageError as exc:
                raise ForgeReadError(str(exc), code=2) from exc
        for repo, keys in sorted(ignored.items()):
            self._report_once(
                f"ignored\0{repo}\0{','.join(keys)}",
                f"{repo}: {TRIAGE_CONFIG_PATH} on the default branch has "
                f"{plural(len(keys), 'key')} this fr does not know ({', '.join(keys)}); "
                "ignored until an fr that knows them runs",
            )
        _, facts, judgements = self.ports.load_state(self.scope, self.target, None)
        carried = (
            collected_carried[-1]
            if collected_carried
            else paced.carried
            if paced is not None
            else frozenset[str]()
        )
        self._label_seen: set[str] = set()  # one approval-label check per repo per pass (R4)
        self._trust = {}  # one label-trust reader per repo per pass (release-app-hardening-2)
        # Per pass, and before the settle: its patch-id reads share the pass's one fetch.
        self._forget_fetches()
        self._patch_ids, self._queue_again = {}, set()
        if self.yes:
            wrote, voided = self._settle_approvals(facts, judgements, carried)
            if voided:  # what the forge says now: this pass's views never show them approved
                facts = facts_without_label(facts, voided, APPROVED_FR.name)
                write_text_atomic(
                    self.target / "facts.json",
                    json.dumps(facts.to_json(), indent=2, ensure_ascii=False) + "\n",
                )
            if wrote:
                _, facts, judgements = self.ports.load_state(self.scope, self.target, None)
        self._ci, self._ci_unread, self._held = {}, {}, 0
        self._ctx_checked, self._ctx_held, self._under_ask = set(), {}, {}
        self._rules = {}
        self._policies = {}
        self._unknown_said = set()
        self._clone_unread = {}
        self._restart = {}
        self._conflicts = {}
        self._cap_refused = False
        self._plan_occupants = frozenset()
        self._held_now, self._claim_done = {}, SyncResult()
        self.failed_write = False
        if self.yes and self._queue_resume(facts, judgements, carried):  # R24
            _, facts, judgements = self.ports.load_state(self.scope, self.target, None)
        snap = self.snapshot(facts, judgements, self.ports.now(), carried)
        if paced is not None and paced.dispatch_held is not None:
            snap = replace(snap, dispatch_held=paced.dispatch_held)
        for repo, why in sorted(self._unread.items()):
            mine = sorted(b for b, r in self._left_out.items() if r == repo)
            self._report_once(
                f"unread\0{repo}\0{why}",
                f"{repo} was not read this pass ({why}); "
                + (f"its batches {', '.join(mine)} are left out until it is"
                   if mine else "its batches are left out until it is"),
            )  # fmt: skip
        for repo, why in sorted(self._clone_unread.items()):
            mine = sorted(b for b in snap.unverified if snap.repos.get(b) == repo)
            self._report_once(
                f"clone\0{repo}\0{why}",
                f"cannot read {repo}'s clone ({why}); the checks that need it are skipped"
                + (f", so no close-out is planned for {', '.join(mine)}" if mine else ""),
            )  # fmt: skip
        plan = self.ports.drive_pass(snap)
        # R32: the entries' PRs, and the batch each archive PR is about (for `_queue_landed`)
        self._queue_live = {**self._queue_live, **{k: a.pr for k, a in plan.admitted.items()}}
        self._queue_admitted = dict(plan.admitted)
        if snap.wave_queues:
            # the queue runs its own post_merge, once per landing (R33): a batch it landed
            # is never run again here; one merged by hand keeps the drive's own action
            landed = queue_landed(judgements.queues)
            plan = replace(
                plan,
                queues=tuple(self._queue_gate(q, facts) for q in plan.queues),
                actions=tuple(a for a in plan.actions
                              if not (a.kind == "post-merge" and a.batch in landed)),
            )  # fmt: skip
        if self.queue_only:  # `batch merge`: the queue's own word, and what a session is owed
            plan = replace(plan, actions=tuple(
                a for a in plan.actions if a.kind in ("held", "blocked", "warn")))  # fmt: skip
        self.last_queues, self.last_pass = list(plan.queues), plan
        if carried:  # nothing was read live for them: no merge, close-out or archive (R10)
            plan = replace(plan, actions=tuple(
                a for a in plan.actions
                if not (a.kind in _LIVE_READ_ACTIONS
                        and self.ports.read_repo(a, snap.repos, self._claims) in carried)
            ))  # fmt: skip
        if self.single_pass is not None:
            self.planned_dispatch = any(a.kind == "dispatch" for a in plan.actions)
            if self.planned_dispatch and not self.single_pass.allowed:
                self.release_lease()
                raise DriverRefusal("single-pass", self.single_pass.notice, SINGLE_PASS_RESUME)
        self.held_by = plan.held_by
        self._unfinished = unfinished_waves(snap)
        acted = False
        # the plan's own count: the executor and the planner read one cap rule (R1, R2)
        self._plan_occupants = plan.occupants
        in_flight = len(plan.occupants)
        left: dict[str, str] = {}  # #2181: repo -> what its executor left of a release train
        try:  # a pass that aborts after a post_merge still restarts what it owes (p2-r1)
            for qplan in plan.queues:  # spec 2026-11-19-wave-merge-queue §A
                self.ports.say(queue_line(qplan))
                reported = {(a.kind, a.detail) for a in plan.actions}
                for qaction in qplan.actions:
                    if qaction.kind in QUEUE_REPORT_KINDS:
                        if (_REPORTED_AS[qaction.kind], qaction.detail) not in reported:
                            # the pass's own word (a refusal, a pause, a check never
                            # reported): `plan.actions` holds only the planner's
                            self._report_once(f"queue\0{qplan.repo}\0{qaction.detail}",
                                              queue_action_line(qaction))  # fmt: skip
                        continue  # the planner's are in `plan.actions`, run below
                    if not self.yes:
                        self.ports.say(queue_action_line(qaction))
                if self.yes and not any(a.kind == "queue-held" for a in qplan.actions):
                    executor = self._queue_executor(facts, qplan.repo)
                    if executor is not None:
                        current = load_judgements(self.target / "judgements.yaml")
                        record = self._queue_record(current, qplan.repo)
                        history = self._queue_records(current, qplan.repo)
                        try:
                            for line in executor.execute(qplan, record, history):
                                self.ports.say(line)
                                acted = acted or line not in executor.quiet  # p2-r3
                            if executor.release_left:
                                left[qplan.repo] = executor.release_left
                        except GitError as exc:  # l-errors-r3: a skipped pass, as gh#921
                            raise ForgeReadError(
                                f"{qplan.repo}'s merge queue stopped this pass on a failed "
                                f"git command: {exc}; the pass is skipped and read again",
                                code=2,
                            ) from exc
                        if not executor.cut_short:  # d-r8: a comment repeats the plan's ejects
                            for line in self._queue_comments(facts, qplan):
                                self.ports.say(line)
            for action in plan.actions:
                if not self.yes:
                    self.ports.say(action_line(action))
                    continue
                outcome, did, in_flight = self._act(action, facts, in_flight)
                acted = acted or did
                if self._cap_refused:  # refused before any write: a warning
                    action = replace(action, kind="warn")
                self._cap_refused = False
                if (
                    outcome
                    or action.kind not in _SAYS_NOTHING_TWICE
                    and not (action.kind == "warn" and action.red)
                ):
                    # and a red PR the recovery has nothing new to say about stays quiet too
                    self.ports.say(action_line(action, outcome))
                for extra in self._after_lines:
                    self.ports.say(extra)
                self._after_lines = []
            if self.yes:
                self._record_released(facts)
                self._drift(facts, snap)
            unread = self._unread_repos(facts, carried)
            summary, releasing, unmade = self._settled(plan, judgements, left, unread)
            if self._left_out:  # not done, only unread: the drive keeps waiting for them
                summary = replace(summary, pending=summary.pending + len(self._left_out))
            self.ports.emit("pass", summary_line(summary))
        finally:
            if self.yes:
                self._restart_sessions(facts, snap)  # soft: never raises out of here
        self._record_pass(paced, summary, releasing, unread)
        if self.yes:
            if paced is None or paced.kind != "essential":
                self._write_board()  # an essential-only pass keeps the last board (R14)
                self._write_pages(False)  # nor does it write the pages (R6)
        else:
            self.ports.say("nothing done; re-run with --yes to act")
        stuck = [a.batch for a in plan.actions if a.kind == "blocked"]
        return acted, summary, [*stuck, *unmade]

    def _pass_plan(self) -> PassPlan | None:
        """Probe, then decide the pass (spec 2026-10-12-quota-pacing R7-R11); None when
        unpaced (`--once`, plan mode) or when the pace is not a pass to run."""
        if self.pacer is None or self.pace is None or self.pace.kind == "wait":
            return None
        return self.ports.plan_paced_pass(
            self.pacer,
            self.scope,
            self.target,
            self.ports.probe_forge(),
            essential=self.pace.essential,
        )

    def _quiet_pass(self, paced: PassPlan) -> tuple[bool, Summary, list[str]]:
        """R9: nothing changed since the last planned pass, so nothing is collected,
        read, planned or rendered; that pass's summary stands for this one."""
        self.failed_write = False
        self.ports.emit("pass", f"quiet: {plural(paced.probes, 'probe')} unchanged")
        assert self.pacer is not None and self.pacer.state.summary is not None
        return False, Summary(**self.pacer.state.summary), []

    def _restart_sessions(self, facts: Facts, snap: Snapshot) -> None:
        """Restart idle sessions once per recorded runner, after every session this pass
        started (driver-sessions §B, sr-7). Soft like `_sessions`: a runner that cannot
        load, refuses, or cannot restart is reported once per process, a raise is reported,
        and none of it holds the drive or changes `--once`'s exit code. Every session the
        state records as freshly started is excluded (2026-12-01-restart-fresh-sessions R1)."""
        if not self._restart:
            return
        try:
            exclude = restart_exclude(self.target, self._pass_started, self.ports.now())
            # A different repo's post-merge restart sweeps the entire runner.
            if refused := facts.release_refusals():
                exclude.extend(refused_handles(snap, refused))
        except Exception as exc:  # noqa: BLE001 - an unread state restarts nothing
            self._report_once(f"restart-state\0{exc}", f"no session restarted this pass: {exc}")
            return
        for name, probe in self._restart.items():
            runner = self._try_runner(name)
            if runner is None:
                continue
            if not self.ports.session_supports(runner, "restarter"):
                self._report_once(f"restart\0{name}", f"runner `{name}` cannot restart sessions")
                continue
            try:
                refusal = runner.preflight([probe])
                if refusal:
                    self._report_once(
                        f"restart\0{name}\0{refusal}",
                        f"runner `{name}` cannot restart sessions: {refusal}",
                    )
                    continue
                result = runner.restart_idle(exclude=exclude)
            except Exception as exc:  # noqa: BLE001 - upkeep, never the drive's work
                self.ports.err_console(
                    f"[yellow]warning:[/yellow] restarting `{escape(name)}` sessions failed: "
                    f"{escape(str(exc) or type(exc).__name__)}",
                    soft_wrap=True,
                )
                continue
            for line in restart_lines(result.ok, result.skipped, result.failed, result.unnamed):
                self.ports.say(line)  # lost names named and counted (R5)
            if result.age_unreadable:
                self._report_once(
                    f"restart-age\0{name}", age_unreadable_line(result.age_unreadable)
                )
            if result.drafts_unknown:
                self._report_once(
                    f"restart-drafts\0{name}", drafts_unknown_line(result.drafts_unknown)
                )

    def _write_board(self) -> None:
        """Render the Batches page from what this pass left on disk (R11). A board that cannot
        be written is one warning per distinct cause and never changes the pass."""
        try:
            out, _ = self.ports.write_board(
                self.scope,
                self.target,
                scope_args=self.scope_args,
                prefix=self.workspace_prefix,
                loader=self.runner if self.adapter.kind == "cloud" else None,  # its own (p4-o2)
                ci_none=frozenset(r for r, none in self._ci.items() if none),  # as walked (p1-r2)
                checkouts=self.checkout_paths,
                rerun_memo=self._rerun_memo,
                driver_ids=self._page_ids(),
                writer=True,  # this driver holds drive.lock: the dwell ledger's writer
            )
        except Exception as exc:  # noqa: BLE001 - the board is a view; it never fails a pass
            cause = self.ports.one_line(exc)
            if cause not in self.board_failures:
                self.board_failures.add(cause)
                self.ports.err_console(
                    f"[yellow]warning:[/yellow] could not write the board: {escape(cause)}",
                    soft_wrap=True,
                )
        else:
            self.board_failures.clear()
            self.ports.publish(self.scope, self.target, out, self.publish_failures)

    def _page_failed(self, key: str, exc: BaseException) -> None:
        """A page that cannot be written is one warning per distinct cause, and never changes
        the pass (R6), as the board's write is today."""
        cause = self.ports.one_line(exc)
        failed = self.page_failures.setdefault(key, set())
        if cause not in failed:
            failed.add(cause)
            self.ports.err_console(
                f"[yellow]warning:[/yellow] could not write the "
                f"{escape(page(key).title)} page: {escape(cause)}",
                soft_wrap=True,
            )

    def _scope_clone(self) -> Checkout | None:
        """The clone of a single-repo scope's repo this driver holds; None for any other
        scope, or when it is not usable (the pages then render with no measurement). The
        probe runs once per driver and its miss is said once, in a warning, never an error."""
        if self.scope.kind != "repo":
            return None
        if not self._clone_probed:
            self._clone_probed = True
            repo = self.scope.target
            try:
                why = self.ports.checkout_refusal(self.path_of(repo), repo)
                if why is None:
                    self._pages_clone = self.checkout(repo)
            except Exception as exc:  # noqa: BLE001 - a view never fails the pass on its clone
                why = self.ports.one_line(exc)
            if why is not None:
                self._report_once(
                    f"clone\0pages\0{why}",
                    f"no usable clone of {repo} ({why}); Architecture renders with no measurement",
                )
        return self._pages_clone

    def _write_pages(self, wave_finished: bool) -> None:
        """Re-render, after the board, every page whose inputs are on disk, in registry order
        (R6): Backlog and Issues, Origins (when `origins-facts.json` exists), Architecture
        (when `subsystems.yaml` exists) and History. A page that cannot be written is one
        warning per distinct cause. Takes the drive's snapshot when R7 says so: on the first
        page-writing pass of a scope with no `drive-pages.json` when it differs from the latest
        stored one, then on a pass that finds a wave finished: *wave_finished*, a wave of the
        remembered unfinished set that is finished now, or one a failed write still owes.
        Architecture measures on the first pass and a wave-finish pass only. What the pass
        leaves is written to `drive-pages.json`, so another process carries on from it."""
        from fr.triage.architecture import SUBSYSTEMS_FILE
        from fr.triage.drive_pages import PagesMemory, load_memory, save_memory
        from fr.triage.origins import FACTS_FILE as ORIGINS_FACTS
        from fr.triage.snapshot import latest_snapshot, store_snapshot

        if not self._memory_read:
            self._memory_read = True
            if (memory := load_memory(self.target)) is not None:
                self._baselined, self._owed = True, memory.owed
                self._paged_unfinished = memory.unfinished
        gone = (
            self._paged_unfinished is not None
            and self._unfinished is not None
            and bool(self._paged_unfinished - self._unfinished)
        )
        finished = wave_finished or self._owed or gone
        now = self.ports.now()
        clone = self._scope_clone()
        wrote_backlog = False

        def said_once(key: str, message: str) -> None:
            self._report_once(key, message)

        def warn(key: str) -> Callable[[str], None]:
            return lambda message: said_once(f"page\0{key}\0{message}", message)

        def write_backlog() -> None:
            nonlocal wrote_backlog
            written = self.ports.write_backlog(
                self.scope,
                self.target,
                now=now,
                warn=warn("backlog"),
                loader=self.runner if self.adapter.kind == "cloud" else None,  # as `_write_board`
                prefix=self.workspace_prefix,
                ci_none=frozenset(r for r, none in self._ci.items() if none),
                checkouts=self.checkout_paths,  # its clones answer the board (R4)
                rerun_memo=self._rerun_memo,
                driver_ids=self._page_ids(),
                matrix=clone.path if clone is not None else None,
            )
            snap = written.snapshot
            store = finished
            if not self._baselined:
                store = snap is not None and snap != latest_snapshot(self.target)
            if snap is not None and store:
                store_snapshot(
                    self.target, snap, now,
                    warn=lambda m: said_once(f"snapshot\0{m}", m),
                )  # fmt: skip
            self._baselined = wrote_backlog = True

        def write_origins() -> None:
            self.ports.write_origins(self.scope, self.target, now=now, warn=warn("origins"))

        def write_architecture() -> None:
            remeasure = self._measured is None or finished
            written = self.ports.write_architecture(
                self.scope,
                self.target,
                now=now,
                warn=warn("architecture"),
                checkout=clone,
                measured={} if clone is None else (None if remeasure else self._measured),
            )
            if clone is not None:
                self._measured = written.measured

        def write_history() -> None:
            self.ports.write_history(self.scope, self.target, now=now, warn=warn("history"))

        due = [
            ("backlog", write_backlog, True),
            ("origins", write_origins, (self.target / ORIGINS_FACTS).is_file()),
            ("architecture", write_architecture, (self.target / SUBSYSTEMS_FILE).is_file()),
            ("history", write_history, True),
        ]
        for key, write, wanted in due:
            if not wanted:
                continue
            try:
                write()
            except Exception as exc:  # noqa: BLE001 - a page is a view; it never fails a pass
                self._page_failed(key, exc)
            else:
                self.page_failures.pop(key, None)
        # A failed Backlog write keeps the snapshot owed for the next pass (p4-r4).
        self._owed = self._owed or finished
        if wrote_backlog:
            self._owed = False
        if self._unfinished is not None:
            self._paged_unfinished = self._unfinished
            try:
                save_memory(self.target, PagesMemory(self._unfinished, self._owed))
            except OSError as exc:
                self._report_once(
                    f"pages-memory\0{exc}", f"could not remember the pages' state: {exc}"
                )

    def _eject_handback(
        self, action: Action, facts: Facts, batch: Batch, repo: str
    ) -> tuple[str, bool]:
        """Rebuild the queue's eject from the latest owed event and hand it back again; the
        hand-back's own event (or the head moving) discharges it (R9)."""
        from fr.triage.handback_rules import owed_handback
        from fr.triage.wave_queue import QueueAction

        owed = owed_handback(batch, action.head)
        if owed is None:
            return "", False
        queued = QueueAction(
            kind="queue-eject", repo=repo, detail=owed.detail, entries=(batch.id,),
            slots=tuple(owed.slots), base=owed.base, head=owed.head, reason=owed.reason,
            checks=tuple(owed.checks), paths=tuple(owed.paths), decision=owed.decision,
            batch=batch.id,
        )  # fmt: skip
        line, did = self._queue_hand_back_did(queued, facts, repo)
        if not line:
            return "", did  # nothing new this pass (the hand-back's line names the eject)
        # a retry that sent nothing says each cause once per owed head (l-errors-r2): the same
        # line is not repeated every pass, a new one (the session now blocked) is said
        return (line if did else self._once(f"owed\0{batch.id}\0{owed.head}\0{line}", line)), did

    def _act(self, action: Action, facts: Facts, in_flight: int) -> tuple[str, bool, int]:
        """Execute *action*; its outcome line, whether it acted, and the in-flight count."""
        if action.kind == "dedupe":  # names no batch: a report, never a forge write (sr-1)
            return action.detail, False, in_flight
        if action.kind == "warn" and action.red:  # a failing batch PR: recover it (§C)
            if action.batch in self._held_now:
                return "", False, in_flight  # another scope holds it (R6)
            line, did = self._recover(action, facts)
            return line, did, in_flight
        if action.kind in ("warn", "foreign"):
            if action.head:  # a warn with no head is said every pass
                self.warned.add(action.head)
            return action.detail, False, in_flight
        if action.kind in ("blocked", "held", "ledger-unread", "closeout-held"):
            return action.detail, False, in_flight
        if action.kind == "gate-held":  # gate-blockers-shared R3: a report, once per cause
            where = action.repo or action.batch
            key = f"gate-held\0{where}\0{action.pr}\0{action.gate}\0{action.detail}"
            if key in self.warned:
                return "", False, in_flight
            self.warned.add(key)
            return action.detail, False, in_flight
        if action.kind in ("claim", "refresh", "release", "settle"):
            if action.kind == "claim" and action.batch in self._held_now:
                return "", False, in_flight  # one claim was lost: the batch's rest wait (R6)
            line, did = self._claim_write(action)
            return line, did, in_flight
        if action.batch in self._held_now:  # a claim write found it held: leave it alone (R6)
            if action.kind == "dispatch":
                self._held += 1  # planned in flight, did not start: still pending
            return f"held: {self._held_now[action.batch]}", False, in_flight
        if not action.batch and action.kind in ("awaiting-live", "gate-pass"):
            return self.ports.act_loose(self, action, facts, in_flight)  # a PR outside every batch
        judgements = load_judgements(self.target / "judgements.yaml")
        batch = _find(self.ports, judgements.batches, action.batch)
        repo = batch_repo(batch, facts)
        if repo is None:
            return action.detail, False, in_flight
        if action.kind == "ci-rerun":  # batch-driver-resilience R12: the executor is ci_rerun's
            did = ci_rerun.execute(self.client(facts, repo), repo, action, self.ports.say,
                                   self._rerun_memo)  # fmt: skip
            return ("re-ran" if did else "not re-run; handed back later"), did, in_flight
        if action.kind == "eject-handback":  # batch-driver-truth R9: retry the owed hand-back
            line, did = self._eject_handback(action, facts, batch, repo)
            return line, did, in_flight
        if action.kind == "conflict-probe":
            line, did = self._probe_conflict(action, facts, judgements, batch, repo)
            return line, did, in_flight
        if action.kind == "close":
            return self._close_sessions(action), False, in_flight  # never `acted`
        if action.kind == "awaiting-live":
            line, did = self._label_awaiting(action, facts)
            return line, did, in_flight
        if action.kind == "gate-pass":
            line, did = self._pass_gate(action, facts, repo)
            return line, did, in_flight
        if action.kind == "post-merge":
            outcome, did = self._post_merge(facts, judgements, batch, repo)
            return outcome, did, in_flight
        if action.kind == "closeout-fr":  # R8, R9: in process, one write to the placement branch
            return (*self._close_out_fr(action, facts, judgements, batch, repo), in_flight)
        if action.kind == "archive-conflict":
            line, did = self._archive_conflict(action, facts, judgements, batch, repo)
            return line, did, in_flight
        if action.kind == "adopt":
            started = closeout_event(batch)
            self._append(
                judgements, facts, batch,
                # A close-out this driver started: the same event again, now archived,
                # as `_archive` records one it merged itself (gh#882).
                started.model_copy(
                    update={"at": self.ports.now_after(batch), "archived": action.archived}
                )
                if started is not None
                else CloseoutEvent(kind="closeout", at=self.ports.now_after(batch), runner="hand",
                                   handle=f"PR #{action.pr}" if action.pr else "archived",
                                   archive=_closeout_head(batch) if action.pr else None,
                                   archived=action.archived),
            )  # fmt: skip
            return action.detail, True, in_flight
        if in_flight >= self.max_inflight:  # the cap fills within a pass (the queue's merge
            self._held += 1  # lands on a later one, so a slot frees only then)
            self._cap_refused = True  # the plan ordered it: a disagreement, never a plain hold
            return (f"planned, but the executor counts {in_flight} in flight against the cap "
                    f"{self.max_inflight} (plan: {', '.join(sorted(self._plan_occupants))})",
                    False, in_flight)  # fmt: skip
        try:
            # dispatch_batch's own plan: one line per action here
            with self.ports.capture_console():
                dispatch_batch(
                    self.target,
                    facts,
                    judgements,
                    batch,
                    checkout_path=self.path_of(repo),
                    yes=True,
                    group=self.group_of(batch),
                    read_errors=True,
                    driver=self.adapter,
                    load=self.runner,
                    label_seen=self._label_seen,
                    ports=self.ports,
                )
        except RunnerDispatchError as exc:
            return self._dispatch_failed(batch, str(exc), exc.__cause__), False, in_flight
        after = _find(
            self.ports, load_judgements(self.target / "judgements.yaml").batches, batch.id
        )
        event = last_dispatch(after)
        assert event is not None
        return (
            f"dispatched to {event.runner} as {batch_item_id(repo, batch.id)}",
            True,
            in_flight + 1,
        )

    def _label_awaiting(self, action: Action, facts: Facts) -> tuple[str, bool]:
        """R13: label an issue a gated row cites `fr:awaiting-live`, through the adapter. A
        failed write is reported, makes `--once` exit 1, and is planned again later."""
        repo, _, number = action.key.rpartition("#")
        off = self.forge_off(facts, repo, "labels")
        if off is not None:
            return f"not labelled {action.key}: {off}", True
        try:
            client = self.client(facts, repo)
            client.ensure_labels(repo, [FR_AWAITING_LIVE])
            client.edit_issue_labels(
                repo, int(number), add=frozenset({FR_AWAITING_LIVE.name}), remove=frozenset()
            )
        except _GATE_WRITE_FAILURES as exc:
            self.failed_write = True
            return f"label failed, retried later: {exc}", False
        return f"labelled {action.key} {FR_AWAITING_LIVE.name}", True

    def _pass_gate(self, action: Action, facts: Facts, repo: str) -> tuple[str, bool]:
        """R14's rows-walked route: swap the merged PR's gate label and comment why."""
        assert action.pr is not None
        why = action.detail.partition(": ")[2] or action.detail
        off = self.ledger_off(facts, repo, "labels")  # the PR's gate ledger
        if off is not None:
            return f"PR #{action.pr}: gate:{action.gate} not passed: {off}", True
        comments_off = self.ledger_off(facts, repo, "comments")
        client = self.client(facts, repo)
        try:  # §D: a typed instance passes only through its walker, bound to its run
            life = self.pr_lifecycle(facts, repo, action.pr)
        except _GATE_WRITE_FAILURES + (ValueError,) as exc:  # unread or unknown obligations
            self.failed_write = True  # (`ObligationsUnknownError`, a ValueError): no pass
            return f"gate pass not tried, retried later: {exc}", False
        try:
            pass_gate(
                client, repo, action.pr, action.gate, why=why,
                comment=comments_off is None, envs=action.envs, run=action.run, life=life,
            )  # fmt: skip
        except OpsPreUnreadError as exc:  # whether a pass on the PR counts: nothing written
            self.failed_write = True
            return f"gate pass not tried, retried later: {exc}", False
        except GateOrderRefused as exc:  # R6: an earlier instance still holds; nothing written
            # Review p2-r2: a refusal did nothing, so it is no progress, and it is shown once
            # per PR, instance and reason, not on every pass.
            line = f"PR #{action.pr}: gate:{action.gate} not passed: {exc}"
            key = f"gate-order\0{repo}\0{action.pr}\0{action.gate}\0{exc}"
            if key in self.warned:
                return "", False
            self.warned.add(key)
            return line, False
        except ValueError as exc:  # l-errors-r2: no label fr may write; the operator's, once
            key = f"gate-spelling\0{repo}\0{action.pr}\0{action.gate}"
            if key in self.warned:
                return "", False
            self.warned.add(key)
            return f"PR #{action.pr}: gate:{action.gate} not passed: {exc}", False
        except _GATE_WRITE_FAILURES as exc:
            self.failed_write = True
            return f"gate pass failed, retried later: {exc}", False
        self._ledger_rows.clear()  # another run's row may have waited for this label
        forget_folds()
        line = f"PR #{action.pr}: gate:{action.gate} -> gate:{action.gate}-passed"
        # R12: the pass also closes the PR's backfill trackers; a failure there is reported
        # in the line and never reverses the pass. A tracker closes with a comment (R9).
        trackers_off = self.forge_off(facts, repo, "issues", "comments")
        if trackers_off is not None:
            return f"{line}; trackers not closed: {trackers_off}", True
        report = close_gate_trackers(
            self.client(facts, repo), repo, action.pr, action.gate, why, root=self.path_of(repo),
            authors=facts.config_for(repo).pr_authors,  # collected: no read of its own (R7)
        )  # fmt: skip
        # the adopt close commands and the discharge lines (R12) follow the gate-pass line
        self._after_lines = [x for x in report.lines() if not x.startswith(("closed", "tracker"))]
        closed = report.summary()
        return (f"{line}; {closed}" if closed else line), True

    def _claim_write(self, action: Action) -> tuple[str, bool]:
        """Execute one claim, refresh or release through `claim_sync.execute` (R3, R8,
        R10). A claim that turned out held (R4) stops the pass acting on its batch; a
        failed write is reported, makes `--once` exit 1, and is retried later."""
        assert self._claims is not None
        op = ClaimOp(action.kind, action.key, action.batch or None)  # type: ignore[arg-type]
        result = execute(self._claims, [op], self.ports.now())
        if result.held:
            line = held_line(op.key, result.held[0].holder, self.ports.now())
            self._held_now.setdefault(action.batch, line)
            return line, False
        if result.failed:
            self.failed_write = True
            return f"failed: {result.failed[0][1]}", False
        self._claim_done.done.extend(result.done)
        done = result.done[0][1].action
        # Never `acted`: a claim write moves no batch, so it must not make a pass that
        # does nothing else read as progress (exit 3, "nothing to do", still holds).
        return ("" if done == "none" else done), False

    def _drift(self, facts: Facts, snap: Snapshot) -> None:
        """R17, §G: read each live batch's run cursor from its PR head and ask its runner
        to re-home a run recorded under another fr major, once per (run, major) and once
        the session is idle or done; a run with no recorded version is reported once. Only runners
        this driver carries that can re-home are asked; anything that cannot be read is
        skipped this pass, never guessed."""
        from fr.triage import drift

        release = self.fr_release
        if release is None:
            return
        try:
            ledger = drift.load_ledger(self.target)
        except TriageError as exc:
            self._report_once(f"drift\0{exc}", f"version drift not checked: {exc}")
            return
        runs: list[drift.RunVersion] = []
        runners: dict[str, Any] = {}
        for batch in snap.batches:
            repo, last = snap.repos.get(batch.id), last_dispatch(batch)
            if not repo or last is None or snap.stages.get(batch.id) not in LIVE_STAGES:
                continue
            if facts.release_refusal(repo):
                continue
            runner = self._try_runner(last.runner, "its runs are not checked for version drift")
            if runner is None or not callable(getattr(runner, "rehome", None)):
                continue
            pr = batch_pr(batch, facts)
            if pr is None or pr.state != "OPEN":
                continue  # no PR to read the run of yet
            # The batch's own launch values only: a re-home keeps the recorded session's
            # repo and branch, and drift must not refuse a batch whose launch defaults
            # the repo no longer resolves (the dispatch already happened).
            item = self.ports.probe(repo, batch, batch.launch)
            try:
                view = self.view_of_repo(repo)
            except TriageError as exc:
                self._report_once(
                    f"drift\0{batch.id}\0view\0{exc}",
                    f"batch {batch.id}: its run cursor could not be read ({exc}); version "
                    "drift is checked again later",
                )
                continue
            if view is None:
                self._report_once(
                    f"drift\0{batch.id}\0clone",
                    f"batch {batch.id}: no clone of {repo} to read its run cursor from; "
                    "version drift is not checked for it",
                )
                continue
            try:  # the feature's own cursor, by the PR's head branch (R4)
                commit = (pr.head_oid or pr.head_ref) if view.placement == REPO else None
                files = view.files("run", branch=last.branch, commit=commit)  # one read
                found = len(drift.branch_cursors(view, last.branch, commit, files))
                got = drift.cursor_for(view, last.branch, commit, files)
                status = (
                    runner.session_statuses([item]).get(item.id, "unknown")
                    if got is not None and self.ports.session_supports(runner, "inspector")
                    else "unknown"
                )
            except Exception as exc:  # noqa: BLE001 - retried later, never the drive's end
                self._report_once(
                    f"drift\0{batch.id}\0{exc}",
                    f"batch {batch.id}: its run cursor could not be read ({exc}); version "
                    "drift is checked again later",
                )
                continue
            if got is None:
                total = len(files)
                if not total:
                    continue  # no cursor on the branch yet
                self._report_once(
                    f"drift\0{batch.id}\0cursor\0{found}",
                    f"batch {batch.id}: its PR carries "
                    + ("no run cursor" if not found else f"{found} run cursors")
                    + f" of branch {last.branch} among {total}; version drift is not "
                    "checked for it",
                )
                continue
            run, version = got
            runs.append(
                drift.RunVersion(
                    batch=batch.id, item=item.id, branch=last.branch,
                    run=run, fr_version=version, status=status,
                )
            )  # fmt: skip
            runners[item.id] = (runner, item)
        plan = drift.plan_drift(runs, release, ledger)
        asked: list[drift.Rehome] = []
        for rehome in plan.rehomes:
            runner, item = runners[rehome.item]
            try:
                handle = runner.rehome(item, rehome.brief)
            except Exception as exc:  # noqa: BLE001 - asked again later
                self._report_once(
                    f"rehome\0{rehome.item}\0{exc}",
                    f"re-homing run {rehome.run} failed ({exc}); asked again later",
                )
                continue
            asked.append(rehome)
            self.ports.say(
                f"rehome {rehome.batch}: run {rehome.run} started on fr {rehome.recorded}, the "
                f"latest release is {release}: asked to re-home its session ({handle})"
            )
        for unknown in plan.unknown:
            self.ports.say(
                f"drift {unknown.batch}: run {unknown.run} has no recorded fr version; "
                "reported, never re-homed"
            )
        if asked or plan.unknown:
            ledger = ledger.with_rehomes(asked, at=self.ports.now().isoformat()).with_reported(
                plan.unknown
            )
            try:
                drift.save_ledger(self.target, ledger)
            except OSError as exc:
                self._report_once(f"ledger\0{exc}", f"{drift.REHOMES_FILE} not written: {exc}")

    def _record_released(self, facts: Facts) -> None:
        """One `claims_released` event per batch released this pass, after its releases,
        through the one judgements writer, so the next pass owes nothing (R10)."""
        if not any(op.kind in ("release", "settle") for op, _ in self._claim_done.done):
            return
        batches = load_judgements(self.target / "judgements.yaml").batches
        recorded = record_releases(batches, self._claim_done, self.ports.now())
        if recorded == batches:
            return
        try:
            self.ports.save(self.target, recorded, facts, read=batches)
        except TriageError as exc:  # idempotent at the forge: the next pass records it
            self._report_once(
                f"claims_released\0{exc}",
                f"could not record the released claims ({exc}); recorded on a later pass",
            )

    def _stopped_line(
        self, batch: Batch, action: Action, exc: MergeStopError | GitError, *, failed: bool = True
    ) -> str:
        """A refusal ends neither the loop nor the pass (rg-4): it is reported in full
        once per batch, head and reason, and `--once` exits 1 on it — unless the pass
        handles it (a conflict, §G: `failed=False`). Every stop but a moved head
        (re-judged, not owed) is recorded in `merge-stops.json` at the head it stopped
        at, so the board shows it as needing you (#1008)."""
        if failed:
            self.failed_write = True
        stamp = self.ports.now().isoformat(timespec="seconds")
        record_stop(self.target, batch.id, MergeStop(action.head, str(exc), stamp))
        # a stop's cause is its reason: another reason at the same head is another stop
        return self._once(
            f"stop\0{batch.id}\0{action.head}\0{exc}",
            f"stopped: {exc}",
            again=f"stopped again at {action.head[:12]} (reported above)",
        )

    def _once(self, key: str, line: str, *, again: str = "") -> str:
        """*line* the first time *key* (a kind, the batch, the head and a stable cause, never
        a message that varies) is seen by this driver, else *again*: a pass that decides
        nothing new says nothing new (§C)."""
        if key in self.reported:
            return again
        self.reported.add(key)
        return line

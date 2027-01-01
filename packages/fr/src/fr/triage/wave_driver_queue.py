"""The wave driver's merge queue section and the close-outs it ends in (spec
2026-11-28-arch-triage-ports R4, R5).

The methods are `WaveDriver`'s own, unchanged; every command-layer effect they take is read
through `self.ports`. This module imports no command module, no `fr_dispatch` and no `typer`.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import asdict, replace
from functools import partial
from typing import Any

from fr.labels import PRE_PASS_LABELS
from fr.queue_enforcement import Enforcement, config_lapse
from fr.triage import ci_rerun, ci_timeout
from fr.triage.approval import (
    approved_fragment,
    entry_approvals,
    marker_writer,
    read_lifecycle_markers,
    read_release_marker,
    settle_release,
)
from fr.triage.batch import (
    QueueEntry,
    batch_pr,
    claim_authors,
)
from fr.triage.batch_drive import Pass, Summary, settle
from fr.triage.batch_drive_types import Action, LivePr, RerunVerdict
from fr.triage.batch_merge import MergeConflictError
from fr.triage.drive_errors import (
    DriverRefusal,
    TransientPassFailure,
)
from fr.triage.errors import TriageError
from fr.triage.gitseam import GitError
from fr.triage.model import (
    Batch,
    Facts,
    HandbackOwedEvent,
    Judgements,
    QueueApprovalEvent,
    QueueBlock,
    QueueDrainEvent,
    QueueEntryRef,
    QueueRecord,
    QueueReleaseEvent,
    load_judgements,
)
from fr.triage.operator_entries import carry_hand_back
from fr.triage.placement_gate import UNREAD
from fr.triage.probe import PassPlan, releasing_repos, retries_owed
from fr.triage.queue_comment import CommentBook
from fr.triage.queue_comment import sync as queue_comments_sync
from fr.triage.queue_exec import (
    REBASE_WARNING,
    EntryInput,
    QueueExecutor,
    QueuePorts,
    ReleaseRun,
    forge_refusal,
    held_plan,
    landing_refusal,
    merge_read_hold,
    merge_ref_trust_allowed,
    queue_config,
    queue_refusal,
    read_enforcement,
    read_proven_slots,
    record_trusted,
    required_names,
    safe_answer,
)
from fr.triage.queue_facts import durable_conflicts, durable_trials
from fr.triage.queue_handback import handback_onto
from fr.triage.queue_trial import trial_port
from fr.triage.recovery_tests import PolicyUnreadError, held_handback
from fr.triage.release_facts import release_run
from fr.triage.scope_config import scope_id
from fr.triage.wave_driver_execute import _GATE_WRITE_FAILURES
from fr.triage.wave_driver_ports import DriverState
from fr.triage.wave_driver_reach import DefaultBranchUnknown, ForgeReadError
from fr.triage.wave_queue import REPORT_KINDS, QueueAction, QueuePlan
from fr.verification.lifecycle import ObligationsUnknownError

RELEASE_TRIES = 10
"""Passes in a row an owed release may go unbuilt before it is the operator's, as many as the
loop lets fail in a row (`triage_drive_loop.MAX_FAILED_PASSES`)."""

_NOT_TRIED_AGAIN: frozenset[str] = REPORT_KINDS | {"queue-release-train", "queue-trial"}
"""The queue actions that are no work to try again: a report; the question whether a release is
owed, whose unfinished answer is `releasing`'s; and a trial, which holds nothing back when it
cannot run (the cloud driver runs none)."""


class QueueMixin(DriverState):
    """The wave merge queue section of `WaveDriver`, and the close-outs it ends in."""

    def _queue_executor(self, facts: Facts, repo: str) -> QueueExecutor | None:
        """*repo*'s queue executor, built afresh over this pass's ports; None while the repo
        is held (R13). It keeps nothing: every fact a later decision reads is an event of the
        queue record (gates-and-queue R34), so a driver that runs one process per pass, the
        trial included, decides as a long-lived one does."""
        block = self._queue_block(facts, repo)
        ctx = self._ctx_or_hold(facts, repo)
        if ctx is None:
            return None
        config = facts.config_for(repo)
        scope = scope_id(self.scope)
        runs_post_merge = bool(config.post_merge) and self.adapter.kind == "host"
        ports = QueuePorts(
            checkout=self.checkout(repo), client=ctx.client, repo=repo, scope=scope,
            default=self.checkout(repo).default_branch(), method=ctx.method,  # type: ignore[arg-type]
            version=ctx.version, config=queue_config(block), scratch=self.target / "queue",
            record=self.ports.queue_writer(self.target, repo, scope),
            entry_of=lambda key: self._queue_entry(facts, key, repo),
            pr_of=lambda key: self._queue_pr(facts, key, repo),
            post_merge=(lambda keys: self._queue_post_merge(facts, repo, keys))
            if runs_post_merge else None,
            hand_back=lambda action: self._queue_hand_back(action, facts, repo),
            owe=lambda action: self._owe(action, facts, repo), now=self.ports.now,
            mirrors=tuple(tuple(m) for m in config.mirrors), generated=tuple(config.generated),
            trial=trial_port(self.checkout(repo), ctx.version, generated=tuple(config.generated),
                             mirrors=bool(config.mirrors), warn=lambda w: self._report_once(w, w))
            if self.adapter.kind == "host" else None,  # R34: its result is durable (p2-r3)
            warned=self._queue_warned.setdefault(repo, set()), lease=self.lease_check,
            release=self._release_run(block, ctx.client, repo),
            rerun=lambda action: ci_rerun.rerun(
                ctx.client, repo, action.sha, action.runs, f"{repo}'s merge queue",
                self.ports.say, self._rerun_memo),
            refused=self._told.refused_builds,
        )  # fmt: skip
        return QueueExecutor(ports)

    def _unread_repos(self, facts: Facts, carried: Iterable[str]) -> set[str]:
        """The repos this pass did not read, so what their queues owe is owed still: those the
        collect *carried* or skipped, and those whose placement or clone could not be read.
        One whose queue is held, or that has no clone here, was read: it is not among them."""
        failed = {r for r, p in self._placement_memo.items() if p.startswith(UNREAD)}
        return {*carried, *(s.repo for s in facts.skipped), *failed}

    def _settled(
        self, plan: Pass, judgements: Judgements, left: Mapping[str, str], unread: set[str]
    ) -> tuple[Summary, set[str], list[str]]:
        """The pass's summary once its actions ran, the repos whose release-only train is
        unfinished (#2181), and those of them only the operator can move. Unfinished are the
        trains *plan* counted already, what the executor *left* after it was planned, and what
        this pass held or did not read (*unread*), a `release --retry` it has not seen too.
        Each is pending, but one not built, held, out of reach or missing a required check
        `RELEASE_TRIES` passes in a row is blocked: whatever stops it does not clear by itself
        (review d-r4, d-r6, d-r7)."""
        counted = {q.repo for q in plan.queues if q.releasing}
        scope = scope_id(self.scope)
        owed = releasing_repos(judgements, scope)
        if self.pacer is not None:
            owed |= set(self.pacer.state.releasing)
            owed |= retries_owed(judgements, scope, self.pacer.state.queue_marks)
        waiting = (owed & unread) | {r for r, how in left.items() if how == "unbuilt"}
        waiting |= {q.repo for q in plan.queues if q.release_held}
        waiting |= {r for r in counted if self._queue_needs.get(r)}  # a check never reported
        releasing = counted | left.keys() | waiting
        tries = self._release_tries  # changed in place: a repo no longer waiting starts again
        for repo in tries.keys() - waiting:
            del tries[repo]
        for repo in waiting:
            tries[repo] = tries.get(repo, 0) + 1
        stuck = sorted(r for r, n in tries.items() if n >= RELEASE_TRIES)
        # a start in a failed one's room runs in its place (batch-worker-capacity R10)
        summary = settle(plan.summary, held=len(self._unstarted) - len(self._substituted))
        return (
            replace(
                summary,
                pending=summary.pending + len(releasing) - len(counted) - len(stuck),
                blocked=summary.blocked + len(stuck),
            ),
            releasing,
            [f"the release of {r}" for r in stuck],
        )

    def _record_pass(
        self, paced: PassPlan | None, summary: Summary, releasing: set[str], unread: set[str]
    ) -> None:
        """What the next paced pass decides on: this one's *summary* and *releasing* repos, the
        queue marks it planned on, but for the *unread* repos, and the repos whose queue it left
        work to try again."""
        if self.pacer is not None and paced is not None:
            self.pacer.record_summary(
                asdict(summary),
                digest=paced.digest,
                held=paced.dispatch_held is not None,
                marks=paced.marks,
                unread=unread,
                again=self._queue_again,
                releasing=releasing,
                holds=self._hold_again,
            )

    def _release_run(self, block: QueueBlock, client: Any, repo: str) -> ReleaseRun | None:
        """gates-and-queue R35a, R56: under `queue.release: train`, how each slot of a train
        gets its release commit (the program at the tip of `main`, the facts read per train).
        Each of the program's notes is said once."""
        checkout = self.checkout(repo)

        def envs() -> tuple[Mapping[str, bool] | None, str | None]:
            found, why = self._final_envs({repo})
            return found.get(repo), why.get(repo)

        def said(note: str) -> None:
            self._report_once(f"release-note\0{repo}\0{note}",
                              f"{repo}: the release program says: {note}")  # fmt: skip

        return release_run(
            queue_config(block), checkout, client, repo, checkout.default_branch(),
            placement=lambda: self._placement_of(repo), envs=envs,
            say=said,
        )  # fmt: skip

    def _say_queue_comment(self, line: str) -> None:
        self._report_once(f"queue-comment\0{line}", line)

    def _queue_comments(self, facts: Facts, qplan: QueuePlan) -> list[str]:
        """R28: each queued PR's one marker comment, created once and edited in place as it
        moves; none under `forge.comments: off`. A failure is said once, never raised."""
        repo = qplan.repo
        if self.forge_off(facts, repo, "comments") is not None:
            return []  # `forge.comments: off`, or a policy that could not be read
        current = load_judgements(self.target / "judgements.yaml")
        book = self._comment_books.setdefault(repo, CommentBook(repo))
        comments = book.comments(
            qplan, self._queue_record(current, repo), self._queue_records(current, repo),
            {k: lv.number for k, lv in self._queue_live.items()}, {},
        )  # fmt: skip
        return queue_comments_sync(
            self.client(facts, repo), repo, comments, allowed=True, seen=book.seen,
            trusted=claim_authors(repo, facts), say=self._say_queue_comment,
        )  # fmt: skip

    def _queue_batch(self, key: str) -> Batch | None:
        judgements = load_judgements(self.target / "judgements.yaml")
        return next((b for b in judgements.batches if b.id == key), None)

    def _queue_entry(self, facts: Facts, key: str, repo: str = "") -> EntryInput | None:
        """Entry *key* as it is built now: its batch's PR, or an operator entry's (`operator#<pr>`,
        gates-and-queue R29), at the head this pass read."""
        live = self._queue_live.get(key)
        if live is None:
            return None
        batch = self._queue_batch(key)
        if batch is None:
            kind, _, _ = key.partition("#")
            if kind != "operator":
                return None
            try:
                client = self.client(facts, repo)
                view = client.pr_view(repo, live.number)
                base = str(view.get("base_ref") or "")
                default = self.checkout(repo).default_branch()
                if base != default:  # the queue lands onto the default branch only
                    self._report_once(
                        f"queue-base\0{repo}\0{key}\0{base}",
                        f"{repo}: PR #{live.number} ({key}) is based on "
                        f"{base or 'an unknown branch'}, not {default}; the queue never merges it",
                    )  # fmt: skip
                    return None
                if live.draft:  # a close-out's draft is readied once admitted (R15)
                    client.pr_ready(repo, live.number)
                title = str(view.get("title") or f"{kind} {key}")
            except _GATE_WRITE_FAILURES as exc:
                self._queue_entry_failed(repo, key, live.number, "read or ready", exc)
                return None
            ref = QueueEntryRef(pr=live.number, kind=kind)  # type: ignore[arg-type]
            return EntryInput(key=key, ref=ref, pr=live.number, title=title, head=live.head,
                              head_ref=live.head_ref,
                              fragment=self._entry_fragment(repo, ref))  # fmt: skip
        pr = batch_pr(batch, facts)
        if pr is None:
            return None
        if live.draft:  # an approved, green draft is readied when the queue builds it (R1)
            try:
                self.client(facts, repo).pr_ready(repo, live.number)
            except _GATE_WRITE_FAILURES as exc:
                self._queue_entry_failed(repo, key, live.number, "ready", exc)
                return None
        return EntryInput(key=key, ref=QueueEntryRef(batch=key), pr=pr.number,
                          title=pr.title or batch.title, head=live.head,
                          head_ref=live.head_ref or pr.head_ref, bump=batch.bump,
                          fragment=approved_fragment(batch.events, pr.number))  # fmt: skip

    def _entry_fragment(self, repo: str, ref: QueueEntryRef) -> str | None:
        """The fragment digest an operator entry's live approval holds (R11)."""
        from fr.triage.scope_config import scope_id

        judgements = load_judgements(self.target / "judgements.yaml")
        events = [e for q in judgements.queues if q.repo == repo and q.scope == scope_id(self.scope)
                  for e in q.events if isinstance(e, QueueApprovalEvent)]  # fmt: skip
        assert ref.pr is not None  # an operator entry names its PR
        return approved_fragment(entry_approvals(ref, events), ref.pr)

    def _queue_entry_failed(
        self, repo: str, key: str, number: int, what: str, exc: Exception
    ) -> None:
        """l-errors-r10: the entry whose PR the queue could not use, and the read or write that
        failed, said once per cause (the executor's own line only says "not readable"), and
        tried again on the next pass (R14a)."""
        self._report_once(
            f"queue-entry\0{repo}\0{key}\0{exc}",
            f"{repo}: queue entry {key} waits for a later pass: could not {what} PR #{number}: "
            f"{exc}",
        )
        self._queue_again.add(repo)

    def _queue_pr(self, facts: Facts, key: str, repo: str = "") -> tuple[int, str] | None:
        batch = self._queue_batch(key)
        if batch is None:  # another entry: the PR this pass admitted, else read it (a resume)
            live = self._queue_live.get(key)
            if live is not None:
                return live.number, live.head_ref
            _, _, number = key.partition("#")
            if not number.isdigit() or not repo:
                return None
            try:
                view = self.client(facts, repo).pr_view(repo, int(number))
            except _GATE_WRITE_FAILURES as exc:
                self._queue_entry_failed(repo, key, int(number), "read", exc)
                return None
            head_ref = str(view.get("head_ref") or "")
            return (int(number), head_ref) if head_ref else None
        pr = batch_pr(batch, facts)
        return (pr.number, pr.head_ref) if pr is not None else None

    def _queue_post_merge(self, facts: Facts, repo: str, keys: tuple[str, ...]) -> str | None:
        """R33: the repo's `post_merge` once for a landing of *keys*, recorded on each; the
        failure, or None when it ran (or is not this driver's to run)."""
        judgements = load_judgements(self.target / "judgements.yaml")
        batch = next((b for b in judgements.batches if b.id == keys[0]), None)
        if batch is None:
            return None
        line, ran = self._post_merge(facts, judgements, batch, repo, also=keys[1:])
        if ran or line.startswith(("left to", "no post_merge", "post_merge is not")):
            return None
        return line

    def _owe(self, action: QueueAction, facts: Facts, repo: str) -> None:
        """R8: record that the eject of *action*'s batch owes its session a hand-back, before
        `queue_eject` is written, so a message that fails is retried by the next pass (R9). A
        non-batch entry (a close-out, an archive PR) and a batch with no live PR owe none."""
        judgements = load_judgements(self.target / "judgements.yaml")
        batch = next((b for b in judgements.batches if b.id == action.batch), None)
        live = self._queue_live.get(action.batch)
        if batch is None or live is None or action.reason not in ("conflict", "red"):
            return
        event = HandbackOwedEvent(
            kind="handback_owed", at=self.ports.now_after(batch), pr=live.number,
            head=action.head, reason=action.reason, detail=action.detail,  # type: ignore[arg-type]
            checks=list(action.checks), paths=list(action.paths), base=action.base,
            slots=list(action.slots), decision=action.decision,
        )  # fmt: skip
        self._append(judgements, facts, batch, event)

    def _queue_hand_back(self, action: QueueAction, facts: Facts, repo: str) -> str:
        """An ejected entry goes back to its session through the train's own hand-back
        rules: `conflict_decision` (R6) or `red_decision` (R13), budgets included. An eject
        whose hand-back is held for an unread test policy says so with the reason, for
        `batch merge` retries no owed hand-back (l-errors-r1); a held reissue or carry raises
        `PolicyUnreadError`, for the executor to report as no act."""
        try:
            line, _ = self._queue_hand_back_did(action, facts, repo)
        except PolicyUnreadError as exc:
            if action.kind != "queue-eject":
                raise
            return self._policy_held(
                action.reason, action.batch, action.head, exc, again=held_handback()
            )
        return line or "handed to the red recovery"

    def _queue_hand_back_did(
        self, action: QueueAction, facts: Facts, repo: str
    ) -> tuple[str, bool]:
        """`_queue_hand_back` with whether it acted, and "" when it has nothing new to say:
        the owed retry (batch-driver-truth R10) reports only what it really did."""
        judgements = load_judgements(self.target / "judgements.yaml")
        batch = next((b for b in judgements.batches if b.id == action.batch), None)
        live = self._queue_live.get(action.batch)
        if batch is None and live is not None:
            return self._queue_hand_back_other(action, facts, judgements, repo, live), True
        if batch is None or live is None:
            return "no batch session to hand it back to", False
        if action.kind == "queue-carry":  # wave-queue-gaps R4
            return carry_hand_back(self, action, facts, judgements, batch, live, repo), True
        if action.reason == "conflict":
            why = action.detail.removeprefix(f"eject {batch.id}: ")
            said = why if why.startswith("PR #") else f"PR #{live.number} (batch {batch.id}): {why}"
            onto, ref = handback_onto(
                action, scope_id(self.scope), self.checkout(repo).default_branch()
            )
            exc = MergeConflictError(
                said,
                batch=batch.id,
                head=action.head,
                paths=action.paths,
                onto=onto,
                onto_ref=ref,
                reissue=action.decision == "reissue",
            )
            merge = Action("warn", batch.id, action.detail, pr=live.number, head=action.head)
            return self._conflict(exc, merge, facts, judgements, batch, repo)
        red = Action("warn", batch.id, action.detail, pr=live.number, head=action.head,
                     red=True, checks=action.checks)  # fmt: skip
        return self._recover(red, facts)

    def _queue_hand_back_other(
        self, action: QueueAction, facts: Facts, judgements: Judgements, repo: str, live: LivePr
    ) -> str:
        """R6, R13: an ejected operator entry has no session to take it: the operator's
        (gates-and-queue R29)."""
        return f"no session to hand {action.batch} back to: the operator's"

    def _queue_records(self, judgements: Judgements, repo: str) -> list[QueueRecord]:
        """This scope's queue records of *repo*, oldest first: the slot leases' history."""
        scope = scope_id(self.scope)
        return [q for q in judgements.queues if q.repo == repo and q.scope == scope]

    def _queue_record(self, judgements: Judgements, repo: str) -> QueueRecord | None:
        """This scope's current queue record of *repo*: its latest, unless an older fr drained
        it (gates-and-queue R28: the next event starts a new one)."""
        mine = self._queue_records(judgements, repo)
        if not mine or any(isinstance(e, QueueDrainEvent) for e in mine[-1].events):
            return None
        return mine[-1]

    @staticmethod
    def _queue_block(facts: Facts, repo: str) -> QueueBlock:
        """*repo*'s `queue:` block; a repo with none gets the defaults, whose `ci` is unset:
        the queue refuses it and says what to add (R7, R22: no repo merges any other way)."""
        return facts.config_for(repo).queue or QueueBlock()

    def _queue_refusal(self, facts: Facts, repo: str) -> str | None:
        """R7, R20, R22, R35: why *repo*'s queue cannot run at all, None when it can. A
        base branch that requires a forge merge queue is held: the queue lands by pushing
        the tested combination, which that rule refuses, and fr no longer enqueues."""
        if why := facts.release_refusal(repo):
            return why
        why = forge_refusal(self.client(facts, repo))
        if why is not None:
            return why
        from fr.config.protection import refusal_at

        # R7: the queue gates, versions and runs post_merge on configuration. A repo whose
        # collected config has no `queue:` (none declared, or collect dropped it from an
        # unprotected configuration branch) is refused below for the missing `ci`.
        if facts.config_for(repo).queue is not None:
            why = refusal_at(
                self.checkout(repo).path, self.client(facts, repo),
                "run the merge queue (gate_checks, version commands, post_merge)",
            )  # fmt: skip
            if why is not None:
                self._queue_again.add(repo)  # it may be a failed read of the rules
                return why
        try:
            rules = self._base_rules(facts, repo)
        except DefaultBranchUnknown as exc:
            self._queue_again.add(repo)  # a read that may pass, not a refusal of the repo
            return f"cannot tell {repo}'s default branch ({exc.__cause__ or exc}): held"
        if rules.merge_queue:  # first: no setting of fr's queue makes it work (R22)
            return (
                f"{repo}'s base branch requires a forge merge queue, and fr's queue lands by "
                "pushing the tested combination, which that rule refuses: turn the rule off "
                "for the branch, or give the driver's identity a bypass (fr never makes your "
                "own credential one)"
            )
        refusal = partial(queue_refusal, self._queue_block(facts, repo),
                          versioned=facts.config_for(repo).version is not None)  # fmt: skip
        none = self._ci_none(repo)
        unread = self._ci_unread.get(repo)
        why = refusal(ci_none=none or unread is not None)  # what does not hang on that read
        if why is None and unread is not None and refusal(ci_none=False) is not None:
            self._queue_again.add(repo)
            return f"cannot tell whether {repo} declares `ci none` ({unread}): held"
        return why or self.unattended_hold(repo)  # push-settings-gate R8

    def _landing_hold(self, facts: Facts, repo: str) -> str | None:
        """Why *repo*'s queue may not plan builds and landings (spec 2026-11-26-landing-method
        R2, R4): its chosen method cannot land by push, or no method can be chosen or read.
        Only `_queue_gate` asks: `_queue_refusal`, which the resume pass calls, builds no
        merge context. Says the rebase warning, once, when the landing is allowed."""
        try:
            ctx = self._ctx_or_hold(facts, repo)  # says a held default branch once (R13)
            if ctx is None:
                return f"cannot tell {repo}'s default branch ({self._ctx_held[repo]}): held"
        except DriverRefusal as exc:
            return exc.message
        except (ForgeReadError, TransientPassFailure) as exc:
            return merge_read_hold(exc, transient=getattr(exc, "code", 1) == 1)
        land = self._queue_block(facts, repo).land
        why = landing_refusal(land, ctx.method, source=self._method_source[repo],
                              allowed=self._allowed[repo]["allowed"])  # fmt: skip
        if why is None and land == "merge" and ctx.method == "rebase":
            self._report_once(f"rebase-first-parent\0{repo}", f"{repo}: {REBASE_WARNING}")
        return why

    def _queue_resume(self, facts: Facts, judgements: Judgements, skip: Iterable[str]) -> bool:
        """R24: before the pass reads anything, finish what a killed driver left in each
        queue repo's current record. Whether it wrote."""
        wrote = False
        owned = {q.repo for q in judgements.queues}  # only a repo the queue has a record of
        for repo in sorted((set(facts.repos) & owned) - set(skip)):
            if self._queue_refusal(facts, repo):
                continue
            executor = self._queue_executor(facts, repo)
            if executor is None:
                continue
            try:
                lines = executor.resume(
                    self._queue_record(judgements, repo), self._queue_records(judgements, repo)
                )
            except GitError as exc:
                self._report_once(f"queue-resume\0{repo}\0{exc}",
                                  f"{repo}: the queue could not resume: {exc}")  # fmt: skip
                self._queue_again.add(repo)
                continue
            if lines:  # not all of it may have gone through
                self._queue_again.add(repo)
            for line in lines:
                self.ports.say(line)
            wrote = wrote or bool(lines)  # a landing or a lost slot recorded, or a re-push
        return wrote

    def _wave_queue_reads(
        self, facts: Facts, judgements: Judgements, repos: Mapping[str, str], skip: Iterable[str]
    ) -> dict[str, Any]:
        """The Snapshot's wave-queue fields (spec 2026-11-19-wave-merge-queue §A): every repo
        with a `queue:` block, the records, `main` now, and each standing combination's
        checks (R7). A required check that never reported is a Need, said by the pass."""
        skipped = set(skip)
        queues: dict[str, Any] = {}
        bases: dict[str, str] = {}
        defaults: dict[str, str] = {}
        slots: dict[str, Any] = {}
        trusted: list[tuple[str, Any]] = []
        owed: list[tuple[str, Any]] = []  # ci-reliability R17: timeout-unread clocks
        for repo in sorted(set(repos.values())):
            if repo in skipped and facts.release_refusal(repo) is None:
                continue
            block = self._queue_block(facts, repo)
            queues[repo] = queue_config(block, facts.config_for(repo))
            if repo in skipped or self._queue_refusal(facts, repo) is not None:
                continue
            try:
                checkout = self._fetched_reader(repo)
                default = checkout.default_branch()
                bases[repo] = checkout.rev_parse(f"origin/{default}")
                defaults[repo] = default
            except (GitError, TriageError) as exc:  # l-errors-r12: said, not silently skipped
                self._report_once(
                    f"queue-unread\0{repo}\0{exc}",
                    f"{repo}: its merge queue was not read this pass: the default branch or "
                    f"its base could not be read: {exc}",
                )  # fmt: skip
                self._queue_again.add(repo)
                continue
            record = self._queue_record(judgements, repo)
            if record is None or queue_config(block).ci == "none":
                continue
            client = self.client(facts, repo)
            try:  # review p1-r3: an unreadable configuration space is said, not a crash
                required = required_names(client, checkout, repo, default)
            except TriageError as exc:
                self._report_once(f"checks-unread\0{repo}\0{exc}",
                                  f"{repo}: required checks unread: {exc}")  # fmt: skip
                self._queue_again.add(repo)
                continue
            waits: list[Any] = []
            read, needs, events = read_proven_slots(
                client, checkout, repo, record, required, default_now=bases[repo],
                default_branch=default, pr_of=partial(self._queue_pr, facts, repo=repo),
                now=self.ports.now(), wait_minutes=block.check_wait_minutes,
                trust_merge_ref=block.trust_merge_ref and merge_ref_trust_allowed(
                    client, repo, default, queues[repo].land, self._report_once,
                    partial(self._unread_witness, repo)),
                report=partial(self._unread_witness, repo),
                rerun=partial(self._slot_rerun, client, repo, required),
                timeout=partial(self._slot_timeout, client, repo, required),
                waits=waits)  # fmt: skip
            owed += [(repo, e) for e in waits]
            slots.update(read)
            self._queue_needs[repo] = needs
            trusted += [(repo, e) for e in events]
        sid, write = scope_id(self.scope), self.ports.queue_writer  # R10: after the read
        record_trusted(trusted, yes=self.yes, say=self.ports.say,
                       writer_of=lambda r: write(self.target, r, sid))  # fmt: skip
        for repo, event in owed if self.yes else ():  # R17: the clock outlives the process
            write(self.target, repo, sid)(event)
        conflicts: dict[str, Any] = {}  # R34: read from the records, never from a process
        trials: dict[tuple[str, str, str], tuple[str, ...]] = {}  # R6
        for repo in queues:
            history = self._queue_records(judgements, repo)
            conflicts.update(durable_conflicts(history))
            trials.update(durable_trials(history))
        return {
            "wave_queues": queues,
            "queue_records": tuple(judgements.queues),
            "queue_slots": slots,
            "queue_conflicts": conflicts,
            "queue_trials": trials,
            "bases": bases,
            "queue_defaults": defaults,
        }

    def _enforcement_reads(
        self, facts: Facts, queue: Iterable[QueueEntry], repos: Mapping[str, str],
        skip: Iterable[str],
    ) -> dict[str, Enforcement]:  # fmt: skip
        """Whether the forge enforces the merge queue's proof, asked once this pass for each
        repo with a pr-open batch whose evidence relies on it, and for no other (spec
        2026-12-batch-queue-delivery-evidence R7): a repo with no queue record yet too. A
        repo collect skipped, or whose read failed for now, is `unread` and read again; since
        when is kept in memory for `wave_queue._unread_warns`, also of a repo this pass did
        not read (*skip*): the pacer carries one between two of its reads."""
        skipped = set(skip)
        relying = {repos[e.batch.id] for e in queue if e.batch.id in repos
                   and e.pr.cursor is not None and e.pr.cursor.queue_evidence}  # fmt: skip
        out: dict[str, Enforcement] = {}
        for repo in sorted(relying):
            if repo in skipped:
                out[repo] = Enforcement("unread", "collect did not read it this pass")
                continue
            if (lapsed := config_lapse(facts.config_for(repo))) is not None:  # no fetch, no forge
                out[repo] = lapsed
                continue
            try:
                checkout = self._fetched_reader(repo)
            except (GitError, TriageError) as exc:
                out[repo] = Enforcement("unread", f"its clone could not be read: {exc}")
            else:
                client = self.client(facts, repo)
                out[repo] = read_enforcement(client, checkout, repo, facts.config_for(repo))
            if out[repo].state == "unread":
                self._queue_again.add(repo)
        was, now = self._told.enforcement_since, self.ports.now()
        self._told.enforcement_since = {
            **{r: since for r, since in was.items() if r in skipped},
            **{r: was.get(r, now) for r, answer in out.items() if answer.state == "unread"},
        }
        return {r: safe_answer(answer) for r, answer in out.items()}

    def _unread_witness(self, repo: str, key: str, line: str) -> None:
        """A read behind a slot's merge-ref proof failed: said once, and tried again (R14a). The
        probe that woke this pass is spent, so no other would."""
        self._report_once(key, line)
        self._queue_again.add(repo)

    def _slot_rerun(
        self, client: Any, repo: str, required: Sequence[str], sha: str
    ) -> RerunVerdict | None:
        """super-fr#1816: what the failing CI of combination *sha* asks, by the rule a batch
        PR's failing head is judged by, over the run its push to `fr-queue/**` started."""
        return ci_rerun.read_verdict(
            client, repo, sha, lambda: required, self._rerun_memo, self.ports.say, event="push"
        )

    def _slot_timeout(
        self, client: Any, repo: str, required: Sequence[str], sha: str,
        checks: Sequence[Mapping[str, Any]], retried: frozenset[int],
    ) -> ci_timeout.Timeout:  # fmt: skip
        """ci-reliability R10, R17: whether combination *sha*'s red CI is a confirmed timeout,
        over its push run's checks, its cancelled jobs' annotations and the runs its record
        holds a retry for (*retried*). An unread one is said once per repo, commit and cause,
        like the reads beside it (l-errors-r3), and read again next pass, since a read that
        recovers changes no probe; since when it is unread is the record's (`read_slots`'
        *waits*)."""
        judged = ci_timeout.judge(checks, required,
                                  lambda ident: client.check_annotations(repo, ident),
                                  retried=retried)  # fmt: skip
        if judged.kind == "unread":
            self._report_once(f"timeout-unread\0{repo}\0{sha}\0{judged.why}",
                              f"{repo}: whether combination {sha[:12]} timed out could not be "
                              f"read: {judged.why}; it waits, read again next pass")  # fmt: skip
            self._queue_again.add(repo)
        return judged

    def _placements(self, repos: Mapping[str, str], skip: Iterable[str]) -> dict[str, str]:
        """Where each repo keeps fr's artifacts (`_placement_of`, read afresh each pass: the
        one reader every placement decision of the pass shares, review p8-r4). A repo whose
        settings cannot be read is `unread: <why>`, never `repo`, and so is one collect
        skipped (*skip*): the batch engine refuses both as unread (gates-and-queue R30)."""
        from fr.triage.batch_closeout import UNREAD_PLACEMENT

        self._placement_memo = {}
        skipped = set(skip)
        return {repo: (UNREAD_PLACEMENT + "collect did not read it this pass" if repo in skipped
                       else self._placement_of(repo))
                for repo in sorted(set(repos.values()))}  # fmt: skip

    def _ops_pre_reads(
        self,
        facts: Facts,
        judgements: Judgements,
        repos: Mapping[str, str],
        queue: Iterable[Any],
        live: Mapping[str, LivePr],
        skip: Iterable[str],
    ) -> frozenset[str]:
        """R29c: the pre-merge unit's pass, settled on the queue's own events as `approved-fr`
        is. A batch PR carrying `gate:ops-pre-passed` (or an old `fr-queue:release`) is
        recorded as a `queue_release` at the patch-id the unit verified (its marker comment;
        voided, label off, when its diff moved after it); the entries whose pass stands now
        are returned. Nothing is written without --yes."""
        skipped = set(skip)
        scope = scope_id(self.scope)
        released: set[str] = set()

        def events_of(repo: str) -> list[Any]:
            return [e for q in judgements.queues if q.repo == repo and q.scope == scope
                    for e in q.events]  # fmt: skip

        def writer(repo: str, event: Any) -> None:
            checkout = self._fetched_reader(repo)
            base = checkout.rev_parse(f"origin/{checkout.default_branch()}")
            self.ports.queue_writer(self.target, repo, scope)(event, base=base)

        for e in queue:
            where = repos.get(e.batch.id)
            pr = live.get(e.batch.id)
            if where is None or where in skipped or pr is None or pr.state != "OPEN":
                continue
            if not set(PRE_PASS_LABELS) & set(pr.labels or ()):
                continue
            ref = QueueEntryRef(batch=e.batch.id)
            mine = [x for x in events_of(where)
                    if isinstance(x, QueueReleaseEvent) and x.entry == ref]  # fmt: skip
            view = {"labels": list(pr.labels or ()), "head_oid": pr.head}
            client = self.client(facts, where)
            # the unit's marker names what it verified (R29c); an unreadable comment list is a
            # failed forge read (l-errors-r6), never "no marker"
            trust = self.trust(facts, where)
            comments = self.ports.read_comments(client, where, pr.number)
            marker = read_release_marker(
                comments, marker_writer(trust), self._marker_ignored(where, pr.number),
            )  # fmt: skip
            # a schema-2 run's release names the run and its reviewed obligations (§D);
            # obligations that cannot be read are unknown, which releases nothing
            try:
                life = read_lifecycle_markers(comments, marker_writer(trust))
            except ObligationsUnknownError as exc:
                self.ports.say(f"{where}#{pr.number} is not released: {exc}")
                continue
            if settle_release(
                client, partial(writer, where), where, ref,
                pr.number, mine, view, self.ports.say, now=self.ports.now(), dry_run=not self.yes,
                patch_id_of=self._patch_id_of(facts, where), marker=marker, trust=trust,
                life=life,
            ):  # fmt: skip
                released.add(e.batch.id)
        return frozenset(released)

    def _queue_gate(self, qplan: QueuePlan, facts: Facts) -> QueuePlan:
        """The pass's own word on a queue plan: a repo that cannot run the queue is held
        (R7, R20, R35); a check that never reported is a Need (R7); with --yes, the last
        landing's `post_merge` and read-back gate the next one (R33, R35). A repo with planned
        work, which this word may hold and the executor may not get through, is read again; so
        is one with an entry that waits on gates nobody could read."""
        unread = qplan.waiting and qplan.repo in self._gates_unread
        if unread or any(a.kind not in _NOT_TRIED_AGAIN for a in qplan.actions):
            self._queue_again.add(qplan.repo)
        refusal = self._queue_refusal(facts, qplan.repo) or self._landing_hold(facts, qplan.repo)
        if refusal is not None:
            return held_plan(qplan, refusal)
        needs = tuple(QueueAction("queue-need", qplan.repo, n)
                      for n in self._queue_needs.get(qplan.repo, ()))  # fmt: skip
        qplan = replace(qplan, actions=(*qplan.actions, *needs))
        if not self.yes:
            return qplan
        executor = self._queue_executor(facts, qplan.repo)
        if executor is None:
            return qplan
        judgements = load_judgements(self.target / "judgements.yaml")
        record = self._queue_record(judgements, qplan.repo)
        gated = executor.gate(qplan, record, judgements.batches)
        if gated.actions != qplan.actions:  # a `post_merge` or a read-back left unfinished
            self._queue_again.add(qplan.repo)
        return gated

    def _dispatch_failed(self, batch: Batch, message: str, cause: BaseException | None) -> str:
        """A runner refused or failed to start *batch*'s session (gh#931, batch-worker-capacity
        R10): it holds no slot, the loop goes on, and it is tried again on a later pass;
        reported in full once per batch and cause, and `--once` exits 1. Nothing was written,
        so the retry is a fresh start.

        The cause is the runner error's `code` when it carries one: each retry opens a
        new tab, so herdr's words name a different pane every pass."""
        self.failed_write = True
        code = getattr(cause, "code", None)
        key = f"dispatch\0{batch.id}\0{code if isinstance(code, str) else message}"
        if key in self.reported:
            return "not started again: the runner refused or failed (reported above)"
        self.reported.add(key)
        return f"not started: {message}; it holds no slot and is tried again on a later pass"

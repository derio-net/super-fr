"""The wave driver's merge queue section and the close-outs it ends in (spec
2026-11-28-arch-triage-ports R4, R5).

The methods are `WaveDriver`'s own, unchanged; every command-layer effect they take is read
through `self.ports`. This module imports no command module, no `fr_dispatch` and no `typer`.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import replace
from datetime import datetime
from functools import partial
from typing import Any

from fr.hostclient import FORGE_ERRORS
from fr.labels import FR_AWAITING_LIVE, QUEUE_POSTMERGE_DONE, QUEUE_RELEASE
from fr.triage import batch_closeout as collected
from fr.triage.approval import (
    marker_writer,
    read_release_marker,
    settle_postmerge_done,
    settle_release,
)
from fr.triage.batch import (
    batch_branch,
    batch_pr,
    batch_workflow,
    claim_authors,
    last_dispatch,
    save_closeouts,
)
from fr.triage.batch_drive import (
    closeout_event,
    closeout_item_id,
    collected_used,
    housekeeping_branch,
)
from fr.triage.batch_drive_types import Action, LivePr
from fr.triage.batch_merge import MergeConflictError
from fr.triage.drive_errors import (
    COLLECTED_TAKEBACK,
    PER_BATCH_TAKEBACK,
    DriverRefusal,
    TransientPassFailure,
    takeback_failed,
)
from fr.triage.errors import TriageError
from fr.triage.gitseam import GitError
from fr.triage.handback_rules import closeout_handback_decision
from fr.triage.merge_stops import archive_stop_key, clear_stop
from fr.triage.model import (
    Batch,
    CloseoutEvent,
    CloseoutHandbackEvent,
    CollectedCloseout,
    Facts,
    HandbackOwedEvent,
    Judgements,
    QueueBlock,
    QueueEntryRef,
    QueueRecord,
    QueueReleaseEvent,
    RequeuedEvent,
    load_judgements,
)
from fr.triage.operator_entries import carry_hand_back, housekeeping_reads
from fr.triage.queue_comment import CommentBook
from fr.triage.queue_comment import sync as queue_comments_sync
from fr.triage.queue_exec import (
    REBASE_WARNING,
    EntryInput,
    Landing,
    QueueExecutor,
    QueuePorts,
    forge_refusal,
    held_plan,
    landing_refusal,
    merge_read_hold,
    merge_ref_trust_allowed,
    queue_config,
    queue_refusal,
    read_hold,
    read_proven_slots,
    record_trusted,
    required_names,
)
from fr.triage.queue_handback import handback_onto
from fr.triage.queue_trial import trial_port
from fr.triage.scope_config import scope_id
from fr.triage.wave_driver_execute import _GATE_WRITE_FAILURES
from fr.triage.wave_driver_items import _batch_run, _closeout_item, _collected_item, _run_found
from fr.triage.wave_driver_landed import LandedImportMixin
from fr.triage.wave_driver_reach import DefaultBranchUnknown, ForgeReadError, _fresh_config
from fr.triage.wave_driver_snapshot import _find, _replace
from fr.triage.wave_queue import (
    Hold,
    QueueAction,
    QueuePlan,
    barrier_open,
    effective_wave,
    is_deferred,
)


class QueueMixin(LandedImportMixin):
    """The wave merge queue section of `WaveDriver`, and the close-outs it ends in."""

    def _queue_executor(self, facts: Facts, repo: str) -> QueueExecutor | None:
        """*repo*'s queue executor, its ports refreshed for this pass; None while the repo
        is held (R13). The executor itself outlives a pass: it keeps the conflicts its
        builds met, which the next pass's planner ejects (R6)."""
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
            owe=lambda action: self._owe(action, facts, repo),
            landed=lambda landings: self._queue_landed(facts, repo, landings),
            mirrors=tuple(tuple(m) for m in config.mirrors), generated=tuple(config.generated),
            trial=trial_port(self.checkout(repo), ctx.version, generated=tuple(config.generated),
                             mirrors=bool(config.mirrors), warn=lambda w: self._report_once(w, w))
            if self.single_pass is None and self.adapter.kind == "host" else None,  # p2-r3
        )  # fmt: skip
        executor = self._queue_execs.get(repo)
        if executor is None:
            executor = self._queue_execs[repo] = QueueExecutor(ports)
        executor.ports = ports
        return executor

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
        departed = {
            b.id: why
            for b in current.batches
            if (why := self._queue_departure(b, qplan.wave)) is not None
        }
        comments = book.comments(
            qplan, self._queue_record(current, repo), self._queue_records(current, repo),
            {k: lv.number for k, lv in self._queue_live.items()}, departed,
        )  # fmt: skip
        return queue_comments_sync(
            self.client(facts, repo), repo, comments, allowed=True, seen=book.seen,
            trusted=claim_authors(repo, facts), say=self._say_queue_comment,
        )  # fmt: skip

    @staticmethod
    def _queue_departure(batch: Batch, wave: int | None) -> str | None:
        """Why *batch*'s PR is no entry of the queue for *wave* by the operator's word (R29):
        deferred out of it, or requeued into another queue."""
        if is_deferred(batch):
            return "deferred by the operator"
        if (
            any(isinstance(e, RequeuedEvent) for e in batch.events)
            and effective_wave(batch) != wave
        ):
            to = effective_wave(batch)
            return "requeued to " + ("a between-waves queue" if to is None else f"wave {to}")
        return None

    def _queue_batch(self, key: str) -> Batch | None:
        judgements = load_judgements(self.target / "judgements.yaml")
        return next((b for b in judgements.batches if b.id == key), None)

    def _queue_entry(self, facts: Facts, key: str, repo: str = "") -> EntryInput | None:
        """Entry *key* as it is built now: its batch's PR, or another entry's (R32: a
        close-out, archive, export or housekeeping PR, named `<kind>#<pr>`), at the head
        this pass read."""
        live = self._queue_live.get(key)
        if live is None:
            return None
        batch = self._queue_batch(key)
        if batch is None:
            kind, _, _ = key.partition("#")
            if kind not in ("closeout", "archive", "export", "housekeeping", "operator"):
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
            return EntryInput(key=key, ref=QueueEntryRef(pr=live.number, kind=kind),  # type: ignore[arg-type]
                              pr=live.number, title=title, head=live.head,
                              head_ref=live.head_ref)  # fmt: skip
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
                          head_ref=live.head_ref or pr.head_ref, bump=batch.bump)  # fmt: skip

    def _queue_entry_failed(
        self, repo: str, key: str, number: int, what: str, exc: Exception
    ) -> None:
        """l-errors-r10: the entry the queue could not build, and the read or write that
        failed, said once per cause (the executor's own line only says "not readable")."""
        self._report_once(
            f"queue-entry\0{repo}\0{key}\0{exc}",
            f"{repo}: queue entry {key} (PR #{number}) not built this pass: could not {what} "
            f"it: {exc}",
        )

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

    def _queue_landed(self, facts: Facts, repo: str, landings: Sequence[Landing]) -> None:
        """R32: what a landing of non-batch entries owes the judgements. An attributed archive
        PR is recorded on its batch's `closeout` event as `archived`, as the merge did: it is
        no open PR once landed, so nothing could attribute it again (rg-6)."""
        judgements = load_judgements(self.target / "judgements.yaml")
        written = list(judgements.batches)
        for landing in landings:
            admitted = self._queue_admitted.get(landing.key)
            if admitted is None or admitted.kind != "archive":
                continue
            member = _find(self.ports, written, admitted.batch)
            event = closeout_event(member)
            if event is not None and event.archived is None:
                done = event.model_copy(
                    update={"at": self.ports.now_after(member), "archived": landing.pr}
                )
                written = _replace(written, member.model_copy(
                    update={"events": [*member.events, done]}))  # fmt: skip
                clear_stop(self.target, archive_stop_key(member.id))  # its stop is over (R12)
        if written != judgements.batches:
            self.ports.write(self.target, written, facts, read=judgements.batches, read_errors=True)
        self._import_landed(facts, repo, landings)  # R8: the landing's state paths, R12: last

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
        rules: `conflict_decision` (R6) or `red_decision` (R13), budgets included."""
        line, _ = self._queue_hand_back_did(action, facts, repo)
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
        """R6, R13: an ejected `closeout#N` goes to the collected close-out's session (R27's
        one `closeout_handback`, budget included) and an `archive#N` to the close-out session
        of the archive's batch (merge-truth R12). Any other entry, or one with no session to
        take it, is the operator's: said so."""
        kind, _, _ = action.batch.partition("#")
        conflict = action.reason == "conflict"
        checks = ("merge conflict",) if conflict else action.checks
        if kind == "closeout":
            marker = next((c for c in judgements.closeouts if c.pr == live.number), None)
            known = {b.id for b in judgements.batches}
            members = tuple(m for m in (marker.members if marker else ()) if m in known)
            if marker is None or not members:
                return f"no close-out session to hand {action.batch} back to"
            events = [e for b in judgements.batches if b.id in members for e in b.events]
            decision = closeout_handback_decision(events, marker.item, action.head, marker.handed)
            if decision != "handback":
                return (f"{action.batch}'s one hand-back is spent or taken at "
                        f"{action.head[:12]}: the operator's")  # fmt: skip
            back = Action("closeout-handback", members[0], action.detail, pr=live.number,
                          head=action.head, items=members, key=marker.item,
                          checks=checks)  # fmt: skip
            line, _ = self._closeout_hand_back(back, facts, judgements, repo)
            return line
        admitted = self._queue_admitted.get(action.batch)
        if kind == "archive" and conflict and admitted is not None and admitted.batch:
            owner = next((b for b in judgements.batches if b.id == admitted.batch), None)
            if owner is not None:
                back = Action("archive-conflict", owner.id, action.detail, pr=live.number,
                              head=action.head, branch=live.head_ref)  # fmt: skip
                line, _ = self._archive_conflict(back, facts, judgements, owner, repo)
                return line
        return f"no session to hand {action.batch} back to: the operator's"

    def _queue_records(self, judgements: Judgements, repo: str) -> list[QueueRecord]:
        """This scope's queue records of *repo*, oldest first: the slot leases' history."""
        scope = scope_id(self.scope)
        return [q for q in judgements.queues if q.repo == repo and q.scope == scope]

    def _queue_record(self, judgements: Judgements, repo: str) -> QueueRecord | None:
        mine = self._queue_records(judgements, repo)
        return mine[-1] if mine else None

    @staticmethod
    def _queue_block(facts: Facts, repo: str) -> QueueBlock:
        """*repo*'s `queue:` block; a repo with none gets the defaults, whose `ci` is unset:
        the queue refuses it and says what to add (R7, R22: no repo merges any other way)."""
        return facts.config_for(repo).queue or QueueBlock()

    def _queue_refusal(self, facts: Facts, repo: str) -> str | None:
        """R7, R20, R22, R35: why *repo*'s queue cannot run at all, None when it can. A
        base branch that requires a forge merge queue is held: the queue lands by pushing
        the tested combination, which that rule refuses, and fr no longer enqueues."""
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
                return why
        try:
            rules = self._base_rules(facts, repo)
        except DefaultBranchUnknown as exc:
            return f"cannot tell {repo}'s default branch ({exc.__cause__ or exc}): held"
        if rules.merge_queue:  # first: no setting of fr's queue makes it work (R22)
            return (
                f"{repo}'s base branch requires a forge merge queue, and fr's queue lands by "
                "pushing the tested combination, which that rule refuses: turn the rule off "
                "for the branch, or give the driver's identity a bypass (fr never makes your "
                "own credential one)"
            )
        return queue_refusal(
            self._queue_block(facts, repo), ci_none=self._ci_none(repo),
            versioned=facts.config_for(repo).version is not None,
        ) or self.unattended_hold(repo)  # push-settings-gate R8  # fmt: skip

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
                continue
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
        holds: dict[str, Hold | None] = {}
        releases: dict[str, tuple[str, ...]] = {}
        trusted: list[tuple[str, Any]] = []
        for repo in sorted(set(repos.values()) - skipped):
            block = self._queue_block(facts, repo)
            queues[repo] = queue_config(block, facts.config_for(repo))
            if self._queue_refusal(facts, repo) is not None:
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
                continue
            record = self._queue_record(judgements, repo)
            try:  # §G: the repo's hold, and the releases cut since the open queue's base
                holds[repo] = read_hold(checkout)
                if record is not None:
                    cut = checkout.release_commits(record.base, f"origin/{default}")
                    releases[repo] = tuple(
                        f"{subject.removeprefix('release: ')} at {sha[:12]}" for sha, subject in cut
                    )
            except (GitError, TriageError) as exc:
                holds.pop(repo, None)
                self._report_once(f"hold-unread\0{repo}\0{exc}",
                                  f"{repo}: the queue's hold could not be read: {exc}")  # fmt: skip
            if record is None or queue_config(block).ci == "none":
                continue
            client = self.client(facts, repo)
            try:  # review p1-r3: an unreadable configuration space is said, not a crash
                required = required_names(client, checkout, repo, default)
            except TriageError as exc:
                self._report_once(f"checks-unread\0{repo}\0{exc}",
                                  f"{repo}: required checks unread: {exc}")  # fmt: skip
                continue
            read, needs, events = read_proven_slots(
                client, checkout, repo, record, required, default_now=bases[repo],
                default_branch=default, pr_of=partial(self._queue_pr, facts, repo=repo),
                now=self.ports.now(), wait_minutes=block.check_wait_minutes,
                trust_merge_ref=block.trust_merge_ref and merge_ref_trust_allowed(
                    client, repo, default, queues[repo].land, self._report_once),
                report=self._report_once)  # fmt: skip
            slots.update(read)
            self._queue_needs[repo] = needs
            trusted += [(repo, e) for e in events]
        sid, write = scope_id(self.scope), self.ports.queue_writer  # R10: after the read
        record_trusted(trusted, yes=self.yes, say=self.ports.say,
                       writer_of=lambda r: write(self.target, r, sid))  # fmt: skip
        conflicts = {k: v for ex in self._queue_execs.values() for k, v in ex.conflicts.items()}
        trials = {k: v for ex in self._queue_execs.values() for k, v in ex.trials.items()}  # R6
        return {
            "wave_queues": queues,
            "queue_records": tuple(judgements.queues),
            "queue_slots": slots,
            "queue_conflicts": conflicts,
            "queue_trials": trials,
            "queue_holds": holds,
            "queue_releases": releases,
            "bases": bases,
            "queue_defaults": defaults,
        }

    def _placements(self, repos: Mapping[str, str], skip: Iterable[str]) -> dict[str, str]:
        """Where each repo keeps fr's artifacts (`repo`, `quiet` or `stealth`: the repo's own
        settings, read from the clone). Under quiet or stealth the merge queue holds batch PRs
        only (R15). A repo whose settings cannot be read is `repo`, as before."""
        from fr.settings import SettingsError, load_settings

        out: dict[str, str] = {}
        for repo in sorted(set(repos.values()) - set(skip)):
            try:
                out[repo] = str(load_settings(self._fetched_reader(repo).path).settings.placement)
            except GitError, TriageError, SettingsError:
                continue
        return out

    def _barrier_reads(
        self,
        facts: Facts,
        judgements: Judgements,
        repos: Mapping[str, str],
        queue: Iterable[Any],
        live: Mapping[str, LivePr],
        skip: Iterable[str],
    ) -> tuple[frozenset[str], dict[str, str]]:
        """R26: the DevOps stage's two labels, settled on the queue's own events as
        `approved-fr` is. A batch PR carrying `fr-queue:release` is recorded as a
        `queue_release` at the patch-id its stage 2 verified (its marker comment; voided, label
        off, when its diff moved after it); the entries that are released now are returned. A
        landed barrier's merged PR carrying `fr-queue:postmerge-done` is recorded as a
        `queue_postmerge_done`, and each still open is mapped to its run id for the Need
        that names `fr ops gate`.
        Nothing is written without --yes."""
        skipped = set(skip)
        scope = scope_id(self.scope)
        released: set[str] = set()
        runs: dict[str, str] = {}
        by_id = {b.id: b for b in judgements.batches}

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
            if QUEUE_RELEASE.name not in (pr.labels or ()):
                continue
            ref = QueueEntryRef(batch=e.batch.id)
            mine = [x for x in events_of(where)
                    if isinstance(x, QueueReleaseEvent) and x.entry == ref]  # fmt: skip
            view = {"labels": list(pr.labels or ()), "head_oid": pr.head}
            client = self.client(facts, where)
            # the stage's marker names what it verified (R26); an unreadable comment list is a
            # failed forge read (l-errors-r6), never "no marker"
            trust = self.trust(facts, where)
            marker = read_release_marker(
                self.ports.read_comments(client, where, pr.number), marker_writer(trust),
                self._marker_ignored(where, pr.number),
            )  # fmt: skip
            if settle_release(
                client, partial(writer, where), where, ref,
                pr.number, mine, view, self.ports.say, now=self.ports.now(), dry_run=not self.yes,
                patch_id_of=self._patch_id_of(facts, where), marker=marker, trust=trust,
            ):  # fmt: skip
                released.add(e.batch.id)
        for repo in sorted(set(repos.values()) - skipped):
            records = [q for q in judgements.queues if q.repo == repo and q.scope == scope]
            for key in barrier_open(records):
                batch = by_id.get(key)
                pr_row = batch_pr(batch, facts) if batch is not None else None
                if batch is None or pr_row is None:
                    continue
                client = self.client(facts, repo)
                view = client.pr_view(repo, pr_row.number)
                comments: list[dict[str, Any]] | None = None
                if QUEUE_POSTMERGE_DONE.name in {str(n) for n in view.get("labels") or ()}:
                    comments = self.ports.read_comments(client, repo, pr_row.number)
                if settle_postmerge_done(
                    partial(writer, repo), QueueEntryRef(batch=key), view, self.ports.say,
                    trust=self.trust(facts, repo), number=pr_row.number, now=self.ports.now(),
                    dry_run=not self.yes, comments=comments,
                    ignored=self._marker_ignored(repo, pr_row.number),
                ):  # fmt: skip
                    continue
                clone_view = self.checkout(repo).view() if self.path_of(repo) else None
                found, why = _batch_run(clone_view, batch)
                if why:
                    self._report_once(f"cursors\0{repo}\0{why}", f"{repo}: {why}")
                    continue
                if found:
                    runs[key] = found[0]
        return frozenset(released), runs

    def _housekeeping_reads(
        self, facts: Facts, judgements: Judgements, repos: Mapping[str, str], skip: Iterable[str]
    ) -> dict[str, tuple[tuple[LivePr, datetime | None], ...]]:
        return housekeeping_reads(self, facts, judgements, repos, skip)

    def _queue_gate(self, qplan: QueuePlan, facts: Facts) -> QueuePlan:
        """The pass's own word on a queue plan: a repo that cannot run the queue is held
        (R7, R20, R35); a check that never reported is a Need (R7); with --yes, the last
        landing's `post_merge` and read-back gate the next one (R33, R35)."""
        refusal = self._queue_refusal(facts, qplan.repo) or self._landing_hold(facts, qplan.repo)
        if refusal is not None:
            return held_plan(qplan, refusal)
        needs = tuple(QueueAction("queue-need", qplan.repo, n, wave=qplan.wave)
                      for n in self._queue_needs.get(qplan.repo, ()))  # fmt: skip
        qplan = replace(qplan, actions=(*qplan.actions, *needs))
        if not self.yes:
            return qplan
        executor = self._queue_executor(facts, qplan.repo)
        if executor is None:
            return qplan
        judgements = load_judgements(self.target / "judgements.yaml")
        record = self._queue_record(judgements, qplan.repo)
        return executor.gate(qplan, record, judgements.batches)

    def _close_out(
        self, action: Action, facts: Facts, judgements: Judgements, batch: Batch, repo: str
    ) -> tuple[str, bool]:
        """§B step 2 and §C: fast-forward, then the close-out item, once the repo's
        `post_merge` (its own action since p4-r2) has succeeded."""
        foreign = self.adapter.refusal(batch)
        if foreign is not None:  # another driver's runner dispatched it: its close-out too
            return (
                f"left to the driver of runner {batch.launch.runner}, never started through "
                f"a runner this driver lacks ({foreign})"
            ), False  # cloud-triage §E, p4-r10
        if (
            not action.recorded  # a live tab started after its post_merge (the old order)
            and self.adapter.kind == "host"
            and facts.config_for(repo).post_merge
            and not any(e.kind == "post_merge" for e in batch.events)
        ):
            return "close-out held: the repo's post_merge has not succeeded yet", False
        checkout = self.checkout(repo)
        try:
            checkout.fast_forward(switch=self.adapter.owns_checkout)
            _fresh_config(self.ports, checkout, facts, repo)
            base = checkout.default_branch()
        except TriageError as exc:
            return f"close-out held: {exc}", False
        last = last_dispatch(batch)
        branch = last.branch if last else batch_branch(batch)
        found, why = _run_found(checkout.view(), branch)
        if why:
            return f"close-out held: {why}", False
        run, plan_slug = found if found else (None, None)
        archive = housekeeping_branch(branch, run, plan_slug)
        item_id = closeout_item_id(repo, batch.id)
        launch = self._launch(facts, batch, repo)
        if not action.recorded and (why := self.unattended_hold(repo)) is not None:  # R8
            return f"close-out held: {why}", False
        if action.recorded:
            self._append(
                judgements, facts, batch,
                CloseoutEvent(kind="closeout", at=self.ports.now_after(batch),
                              runner=str(launch.runner), handle=item_id, run=run,
                              archive=archive),
            )  # fmt: skip
            return f"recorded the live {item_id}", True
        item = _closeout_item(
            self.ports.work_item,
            repo,
            batch,
            launch,
            run=run,
            checkout=checkout.main_worktree(),
            group=self.group_of(batch),
            base=base,
        )
        runner = self.runner(str(launch.runner))
        if not runner.can_dispatch(item):
            raise DriverRefusal(
                f"runner-no-run-unit:{launch.runner}",
                f"runner `{launch.runner}` does not take run-unit work",
            )
        refusal = runner.preflight([item])
        if refusal:
            raise DriverRefusal(
                f"runner-refused:{launch.runner}", f"runner `{launch.runner}` refused: {refusal}"
            )
        # Recorded BEFORE the tab starts (gh#883). The runner only knows the tabs it
        # holds open: one that ran and ended before a restart is invisible to
        # `existing_dispatches`, so a close-out recorded only after `dispatch` returned
        # was started twice by a driver killed in between. The event is the dedupe key.
        started = CloseoutEvent(kind="closeout", at=self.ports.now_after(batch),
                                runner=str(launch.runner), handle=item.id, run=run,
                                archive=archive)  # fmt: skip
        recorded = self._append(judgements, facts, batch, started)
        after = _replace(judgements.batches, recorded)
        try:
            handle = runner.dispatch(item)
        except Exception as exc:  # the runner's own failure: nothing started, so
            # the record is taken back and a later pass starts it
            message, also = f"runner `{launch.runner}` failed to dispatch {item.id}: {exc}", ""
            try:  # its own guard: a failing take-back never hides the dispatch error
                self.ports.save(self.target, judgements.batches, facts, read=after)
            except Exception as back:  # noqa: BLE001
                also = takeback_failed(back, PER_BATCH_TAKEBACK)
            return self._dispatch_failed(batch, message, exc, also), False
        if handle and handle != item.id:  # the runner's own handle, once it is known
            known = started.model_copy(update={"handle": handle})
            final = recorded.model_copy(update={"events": [*recorded.events[:-1], known]})
            self.ports.write(
                self.target, _replace(after, final), facts, read=after, read_errors=True
            )
        pickup = f"--run {run}" if run else f"--branch {branch}"
        return f"started {item.id} (fr pickup {pickup})", True

    def _collected_close_out(
        self, action: Action, facts: Facts, judgements: Judgements, repo: str
    ) -> tuple[str, bool]:
        """R15: start ONE close-out session for *action*'s batches, briefed to run `fr
        triage batch closeout`. It starts only once EVERY landed member's `post_merge` has
        succeeded (where this driver runs it: the host's; the cloud driver never does): a
        member without one holds the whole close-out, never starts with the rest. Each member's
        close-out event (`archive` the shared branch) is recorded
        before the tab starts (gh#883) and taken back if it cannot start."""
        members: list[Batch] = []
        skipped: list[
            str
        ] = []  # post_merge not yet run: the whole close-out is held, retried next pass
        foreign: list[str] = []  # another driver's runner: its close-out is not this driver's
        for bid in action.items:
            b = _find(self.ports, judgements.batches, bid)
            if self.adapter.refusal(b) is not None:
                foreign.append(f"left to the driver of runner {b.launch.runner} ({bid})")
            elif (
                self.adapter.kind == "host"  # the cloud driver never runs post_merge (R20)
                and facts.config_for(repo).post_merge
                and not any(e.kind == "post_merge" for e in b.events)
            ):
                skipped.append(f"{bid} (its post_merge has not succeeded)")
            else:
                members.append(b)
        if skipped:  # R15: the wave's one close-out starts only after every landing's post_merge
            return "; ".join([f"close-out held: {'; '.join(skipped)}", *foreign]), False
        if not members:  # cloud-triage §E, p4-r10: a foreign batch is not a hold
            return "; ".join(foreign), False
        if (why := self.unattended_hold(repo)) is not None:  # push-settings-gate R8: owed
            return "; ".join([f"close-out held: {why}", *foreign]), False
        checkout = self.checkout(repo)
        try:
            checkout.fast_forward(switch=self.adapter.owns_checkout)
            _fresh_config(self.ports, checkout, facts, repo)
            base = checkout.default_branch()
            day = self.ports.now().date()
            used = collected_used(repo, judgements.batches, judgements.closeouts)
            n = collected.next_collected([*used, f"chore/{action.key}"], day) - 1
            while checkout.remote_branch_exists(collected.collected_branch(day, n)):
                n += 1  # a closeout run by hand, or a start that died: never reuse its head
        except TriageError as exc:
            return f"close-out held: {exc}", False
        branch = collected.collected_branch(day, n)
        name = str(collected.collected_name(branch))
        launch = self._launch(facts, members[0], repo)
        item = _collected_item(
            self.ports.work_item,
            repo, members, launch, name=name, branch=branch, checkout=checkout.main_worktree(),
            group=self.group_of(members[0]), base=base, scope_args=self.scope_args,
        )  # fmt: skip
        runner = self.runner(str(launch.runner))
        if not runner.can_dispatch(item):
            raise DriverRefusal(
                f"runner-no-run-unit:{launch.runner}",
                f"runner `{launch.runner}` does not take run-unit work",
            )
        refusal = runner.preflight([item])
        if refusal:
            raise DriverRefusal(
                f"runner-refused:{launch.runner}", f"runner `{launch.runner}` refused: {refusal}"
            )
        # The start marker, recorded BEFORE the tab starts (gh#883): it is the dedupe key,
        # never membership, which only the verb records (p6-r1).
        path = self.target / "judgements.yaml"
        read = list(judgements.closeouts)
        planned = [b.id for b in members]
        marker = CollectedCloseout(repo=repo, item=item.id, branch=branch, at=self.ports.now(),
                                   runner=str(launch.runner), planned=planned)  # fmt: skip
        try:
            save_closeouts(path, [*read, marker], read=read)
        except TriageError as exc:
            return f"close-out held: {exc}", False
        try:
            handle = runner.dispatch(item)
        except Exception as exc:  # the runner's own failure: nothing started, taken back
            message, also = f"runner `{launch.runner}` failed to dispatch {item.id}: {exc}", ""
            try:  # its own guard: a failing take-back never hides the dispatch error
                save_closeouts(path, read, read=[*read, marker])
            except Exception as back:  # noqa: BLE001
                also = takeback_failed(back, COLLECTED_TAKEBACK)
            return self._dispatch_failed(members[0], message, exc, also), False
        if handle and handle != item.id:  # the runner's own handle, once it is known
            save_closeouts(path, [*read, marker.model_copy(update={"handle": handle})],
                           read=[*read, marker])  # fmt: skip
        later = [*(f"{s}" for s in skipped), *foreign]
        left = f"; not now: {'; '.join(later)}" if later else ""
        return f"started {item.id} for {', '.join(b.id for b in members)}{left}", True

    def _collected_merged(self, action: Action, facts: Facts, repo: str) -> None:
        """Its PR merged: the marker records it, and each issue the body `Closes` (closed by
        the merge itself, p6-r8) loses `fr:awaiting-live` — only the RECORDED closes, only
        in the marker's repo (p6b-r5), never what the body says. A failed label write is
        said and never undoes the merge."""
        judgements = load_judgements(self.target / "judgements.yaml")
        marker = next((c for c in judgements.closeouts if c.item == action.key), None)
        if marker is not None:
            self.ports.save_marker(self.target, marker.branch, pr=action.pr, merged=True)
        client = self.client(facts, repo)
        if marker is None or not marker.closes:
            return
        off = self.forge_off(facts, marker.repo, "labels")
        if off is not None:  # R9: no label write of an off kind, the merge stands
            self._report_once(
                f"unlabel-off\0{action.key}",
                f"{FR_AWAITING_LIVE.name} left on PR #{action.pr}'s closes: {off}",
            )
            return
        try:
            for ref in marker.closes:
                where, _, n = ref.rpartition("#")
                if where.lower() != marker.repo.lower():
                    continue
                client.edit_issue_labels(where, int(n), add=frozenset(),
                                         remove=frozenset({FR_AWAITING_LIVE.name}))  # fmt: skip
        except FORGE_ERRORS as exc:
            self.failed_write = True
            why = f"cannot remove {FR_AWAITING_LIVE.name} after PR #{action.pr}: {exc}"
            self._report_once(f"unlabel\0{action.key}\0{exc}", why)

    def _collected_record(
        self, action: Action, facts: Facts, judgements: Judgements, repo: str
    ) -> str:
        """Bookkeeping a collected close-out's PR asks for (R15): `reconcile`, the batches
        its body lists get their close-out events (a verb killed between push and record);
        `merged`, every member archived and the marker merged; `pr-closed` / `abandoned`,
        the marker ends with no archive, so its batches are owed again (p6-r5)."""
        marker = next((c for c in judgements.closeouts if c.item == action.key), None)
        if marker is None:
            return action.detail
        if action.kind == "closeout-merged":
            written = list(judgements.batches)
            for bid in action.items:
                member = _find(self.ports, written, bid)
                event = closeout_event(member)
                if event is not None and event.archived is None:
                    done = event.model_copy(update={"at": self.ports.now_after(member),
                                                    "archived": action.pr})  # fmt: skip
                    written = _replace(written, member.model_copy(
                        update={"events": [*member.events, done]}))  # fmt: skip
            self.ports.write(self.target, written, facts, read=judgements.batches, read_errors=True)
            self._collected_merged(action, facts, repo)
        else:
            self.ports.save_marker(self.target, marker.branch, closed=True, pr=action.pr)
        return action.detail

    def _closeout_hand_back(
        self, action: Action, facts: Facts, judgements: Judgements, repo: str
    ) -> tuple[str, bool]:
        """R27: prompt the collected close-out's session with the conflict or the failing
        checks, and record a `closeout_handback` event on each member, keyed by the item
        and the head: the budget of one is spent whether a session took it or not."""

        members = [_find(self.ports, judgements.batches, b) for b in action.items]
        started = closeout_event(members[0])
        marker = next((c for c in judgements.closeouts if c.item == action.key), None)
        name = marker.runner if marker is not None else "hand"
        if name != "hand" and not self.adapter.carries(name):
            return f"{action.detail}; its session runs on {name}: left to that driver", False
        ctx = self._ctx_or_hold(facts, repo)
        if ctx is None:  # held for the pass (R9): the hand-back is owed again next pass
            return f"{action.detail}; held: {repo} default branch unknown", False
        default = ctx.main
        branch = (started.archive or "") if started is not None else ""
        brief = collected.handback_brief(
            pr=action.pr or 0, branch=branch, base=default, checks=action.checks
        )
        delivered = "none"
        if name != "hand":
            runner = self.runner(name)
            if self.ports.session_supports(runner, "messenger"):
                target = self.ports.work_item(
                    id=action.key, unit="run", workflow=batch_workflow(members[0]), repo=repo,
                    parent=None, inputs=(), payload={"group": self.group_of(members[0])},
                    tracking=None,
                )  # fmt: skip
                try:
                    runner.message(target, brief)
                except Exception as exc:  # noqa: BLE001 - retried next pass, never the drive's end
                    return f"hand-back to {action.key} failed, retried next pass: {exc}", False
                delivered = "session"
        written = list(judgements.batches)
        for member in members:
            event = CloseoutHandbackEvent(
                kind="closeout_handback", at=self.ports.now_after(member), item=action.key,
                pr=action.pr or 0, head=action.head, reason=", ".join(action.checks),
                delivered=delivered,  # type: ignore[arg-type]
            )  # fmt: skip
            written = _replace(written, member.model_copy(
                update={"events": [*member.events, event]}))  # fmt: skip
        self.ports.write(self.target, written, facts, read=judgements.batches, read_errors=True)
        if marker is not None:  # the item's own count, members or not (p6b-r10)
            self.ports.save_marker(self.target, marker.branch, handed=[*marker.handed, action.head])
        if delivered == "none":
            return f"{action.detail}; no session can take it: the operator's", True
        return f"{action.detail}; handed back to its session {action.key}", True

    def _dispatch_failed(
        self, batch: Batch, message: str, cause: BaseException | None, also: str = ""
    ) -> str:
        """A runner failed to start *batch*'s session (gh#931): as a refused merge
        (rg-4), reported in full once per batch and cause and tried again on a later
        pass; `--once` exits 1. Nothing was written, so the retry is a fresh start.

        The cause is the runner error's `code` when it carries one: each retry opens a
        new tab, so herdr's words name a different pane every pass. *also* (a failed
        take-back, gh#1601) is deduped on its own key: said once, even when it first fails
        on a repeat dispatch failure."""
        self.failed_write = True
        code = getattr(cause, "code", None)
        key = f"dispatch\0{batch.id}\0{code if isinstance(code, str) else message}"
        new_also = bool(also) and f"{key}\0takeback" not in self.reported
        if new_also:
            self.reported.add(f"{key}\0takeback")
        else:
            also = ""
        if key in self.reported:
            return f"stopped again: the runner failed to dispatch (reported above){also}"
        self.reported.add(key)
        return f"stopped: {message}{also}"

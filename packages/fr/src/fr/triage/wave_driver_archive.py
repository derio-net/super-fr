"""The wave driver's archive-conflict section (merge-truth R12, section E): a conflicting
archive PR is handed back to its close-out, then held for the operator.

Split out of the retired export section (spec 2026-12-03-metadata-off-product-branch R16
removed the state export beside it). The methods are `WaveDriver`'s own; every command-layer
effect they take is read through `self.ports`. This module imports no command module, no
`fr_dispatch` and no `typer`.
"""

from __future__ import annotations

from datetime import UTC, datetime

from fr.triage.batch import batch_workflow
from fr.triage.batch_dispatch import archive_conflict_brief
from fr.triage.batch_drive import closeout_event, closeout_item_id
from fr.triage.batch_drive_types import Action
from fr.triage.driver import Mailbox
from fr.triage.handback_rules import (
    archive_conflict_decision,
    archive_conflict_item_id,
    takes_message,
)
from fr.triage.merge_stops import MergeStop, archive_stop_key, record_stop
from fr.triage.model import ArchiveConflictEvent, Batch, ConflictDelivery, Facts, Judgements
from fr.triage.wave_driver_ports import DriverState


class ArchiveConflictMixin(DriverState):
    """Archive-conflict hand-back."""

    def _archive_conflict(
        self, action: Action, facts: Facts, judgements: Judgements, batch: Batch, repo: str
    ) -> tuple[str, bool]:
        """A conflicting archive PR is never merged: handed to the close-out once per
        head, at most twice per close-out, then held for the operator with a stop."""
        assert action.pr is not None
        decision = archive_conflict_decision(batch.events, action.head)
        if decision == "skip":
            return f"archive PR #{action.pr} at {action.head[:12]} was handed back already", False
        if decision == "held":
            self._append(
                judgements, facts, batch, self._archive_conflict_event(action, batch, "held")
            )
            stamp = datetime.now(UTC).isoformat(timespec="seconds")
            reason = f"archive PR #{action.pr} conflicts"
            stop = MergeStop(action.head, reason, stamp)
            record_stop(self.target, archive_stop_key(batch.id), stop)
            return f"{reason} and its hand-backs are spent: held for the operator", True
        return self._hand_back_archive(action, facts, judgements, batch, repo)

    def _archive_conflict_event(
        self, action: Action, batch: Batch, delivered: ConflictDelivery, handle: str | None = None
    ) -> ArchiveConflictEvent:
        assert action.pr is not None
        return ArchiveConflictEvent(
            kind="archive_conflict", at=self.ports.now_after(batch), head=action.head, pr=action.pr,
            delivered=delivered, handle=handle,
        )  # fmt: skip

    def _hand_back_archive(
        self, action: Action, facts: Facts, judgements: Judgements, batch: Batch, repo: str
    ) -> tuple[str, bool]:
        """Deliver the brief to the close-out: its session when it takes a
        message (idle or done, R3), else nothing while it is
        working or blocked, else a fresh archive-conflict session (R12)."""
        assert action.pr is not None
        event = closeout_event(batch)
        launch = self._launch(facts, batch, repo)
        name = str(event.runner if event is not None and event.runner != "hand" else launch.runner)
        if not self.adapter.carries(name):  # before the brief: it reads the merge context
            return (
                f"its close-out runs on {name}, which this driver lacks: left to that "
                "runner's driver",
                False,
            )
        ctx = self._ctx_or_hold(facts, repo)
        if ctx is None:  # R13
            return "held: default branch unknown", False
        brief = archive_conflict_brief(
            batch, pr=action.pr, head=action.head, branch=action.branch, base=ctx.main,
        )  # fmt: skip
        target = self.ports.work_item(
            id=closeout_item_id(repo, batch.id), unit="run", workflow=batch_workflow(batch),
            repo=repo, parent=None, inputs=(), payload={"group": self.group_of(batch)},
            tracking=None,
        )  # fmt: skip
        status, failure = self._offer(name, target, brief)
        if status == "failed":
            return f"hand-back to {target.id} failed, retried next pass: {failure}", False
        if takes_message(status):
            self._append(
                judgements, facts, batch,
                self._archive_conflict_event(action, batch, "session", target.id),
            )  # fmt: skip
            if isinstance(self.runner(name), Mailbox):  # sent once the agent records it (§F)
                return f"handed-back (pending) to its close-out session {target.id}", True
            return f"handed back to its close-out session {target.id}", True
        if status not in (None, "absent"):
            return f"its close-out session is {status}: nothing sent, retried next pass", False
        fresh = sum(
            1 for e in batch.events
            if isinstance(e, ArchiveConflictEvent) and e.delivered == "fresh"
        )  # fmt: skip
        item = self.ports.work_item(
            id=archive_conflict_item_id(repo, batch.id, fresh + 1),
            unit="run",
            workflow=batch_workflow(batch),
            repo=repo,
            parent=None,
            inputs=(),
            payload={
                "kind": "conflict",
                "brief": brief,
                "harness": launch.harness,
                "model": launch.model,
                "branch": action.branch,
                "issues": list(batch.ids),
                "checkout": str(self.checkout(repo).main_worktree()),
                "group": self.group_of(batch),
            },
            tracking=None,
        )
        handle, live = self._start_fresh(name, item)
        self._append(
            judgements, facts, batch,
            self._archive_conflict_event(action, batch, "fresh", handle),
        )  # fmt: skip
        if live:
            return f"recorded the live {item.id}", True
        return f"handed back to a fresh session {item.id}", True

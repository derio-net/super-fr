"""The wave driver's archive section: a conflicting archive PR is handed back to its
close-out, then held for the operator (merge-truth R12, section E); and under quiet and
stealth the close-out itself, one in-process write to the placement branch (spec
2026-12-03-metadata-off-product-branch R8, R9).

Split out of the retired export section (spec 2026-12-03-metadata-off-product-branch R16
removed the state export beside it). The methods are `WaveDriver`'s own; every command-layer
effect they take is read through `self.ports`. This module imports no command module, no
`fr_dispatch` and no `typer`.
"""

from __future__ import annotations

from datetime import UTC, datetime

from fr.triage.batch import batch_workflow
from fr.triage.batch_dispatch import archive_conflict_brief
from fr.triage.batch_drive import (
    ARCHIVED_BY_UNKNOWN_PR,
    closeout_event,
    closeout_item_id,
)
from fr.triage.batch_drive_types import Action
from fr.triage.driver import Mailbox
from fr.triage.handback_rules import (
    archive_conflict_decision,
    archive_conflict_item_id,
    takes_message,
)
from fr.triage.merge_stops import MergeStop, archive_stop_key, record_stop
from fr.triage.model import (
    ArchiveConflictEvent,
    Batch,
    CloseoutEvent,
    CloseoutHoldEvent,
    ConflictDelivery,
    Facts,
    Judgements,
)
from fr.triage.wave_driver_ports import DriverState


class ArchiveConflictMixin(DriverState):
    """Archive-conflict hand-back, and the quiet close-out."""

    def _close_out_fr(
        self, action: Action, facts: Facts, judgements: Judgements, batch: Batch, repo: str
    ) -> tuple[str, bool]:
        """R8: close the batch's feature out in process (`fr.closeout.close_out`): one
        commit and one push of the placement branch; no session, no branch, no PR. Closed
        (or already) is recorded as the batch's close-out, archived; a hold (R9) as a
        `closeout_hold` event with the reasons `close_out` returned, whatever they are (a
        filing that failed too: review p8-r5), so the next pass shows one Need and plans
        nothing until the feature's inputs change after it. An attempt runs only then, so
        each attempt records at most one event. Each hold carries the commands that record
        what it names (l-errors-r14), and the close-out's notices are printed (r7). A refusal
        writes nothing on the placement branch: it is recorded as a hold whose reason starts
        `refused: ` (once while that reason stands), so it is a Need, and is tried again
        each pass (l-errors-r7)."""
        from fr.closeout import CloseOutRefused
        from fr.settings import SettingsError
        from fr.triage.batch_closeout import REFUSED_HOLD, hold_text
        from fr.triage.batch_drive import closeout_hold

        if (path := self.path_of(repo)) is None:
            return f"no clone of {repo}: its close-out is planned again next pass", False
        try:
            result = self.ports.close_out_here(path, feature=action.key)
        except SettingsError as exc:  # CloseOutRefused, ViewUnreachable: nothing written
            filed = "".join(
                f"; filed {url}"
                for _, url in getattr(exc, "filed", ())
                if isinstance(exc, CloseOutRefused)
            )
            reason = f"{REFUSED_HOLD}{' '.join(str(exc).split())}{filed}"
            standing = closeout_hold(batch)
            if standing is None or standing.reason != reason:
                self._append(judgements, facts, batch, CloseoutHoldEvent(
                    kind="closeout_hold", at=self.ports.now_after(batch),
                    item=_slug(action.key), reason=reason))  # fmt: skip
            return f"close-out of {action.key} {reason}; tried again next pass", True
        filed = "".join(f"; filed {url}" for _, url in getattr(result, "filed", ()))
        notes = "".join(f"\n  note: {n}" for n in getattr(result, "notices", ()))
        if result.state == "held":
            reason = (
                "; ".join(sorted(hold_text(h) for h in result.holds)) or "held, no reason given"
            )
            held = CloseoutHoldEvent(kind="closeout_hold", at=self.ports.now_after(batch),
                                     item=result.feature, reason=reason)  # fmt: skip
            self._append(judgements, facts, batch, held)
            return f"close-out of {result.feature} held: {reason}{filed}{notes}", True
        self._append(
            judgements, facts, batch,
            CloseoutEvent(kind="closeout", at=self.ports.now_after(batch), runner="hand",
                          handle=f"fr closeout feature {result.feature}",
                          archived=ARCHIVED_BY_UNKNOWN_PR),
        )  # fmt: skip
        if result.state == "already":
            return f"already closed out: {result.feature}{notes}", True
        return (f"closed out {result.feature} on the placement branch in one commit; no "
                f"session, no branch, no PR{filed}{notes}", True)  # fmt: skip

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


def _slug(branch: str) -> str:
    """*branch*'s feature slug, asked of the layout."""
    from pathlib import Path

    from fr.artifacts.layout import layout_for

    return layout_for(Path("."), read_only=True).slug_of_branch(branch)

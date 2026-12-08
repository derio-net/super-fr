"""Trials ahead of the build (spec 2026-11-29-queue-overlap-authority R5, R8; Design §C 2).

The body of `QueuePorts.trial`: a waiting entry's head merged onto the commit a hand-back
would name this pass (the queue's stack target, `action.base`) in a scratch worktree of the
driver's clone, through `batch_merge.trial_conflicts`, whose conflicts are sorted as the
queue's build sorts them (the repo's `generated:` globs and `mirrors`). It writes nothing
the repo keeps: no push, no combination, no slot, no triage-state event. The executor runs
each (head, target) once per driver process and keeps the result.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING

from fr.triage.batch_merge import trial_conflicts
from fr.triage.errors import TriageError
from fr.triage.gitseam import GitError

if TYPE_CHECKING:
    from fr.triage.batch_merge import CheckoutSeam
    from fr.triage.model import VersionBlock
    from fr.triage.wave_queue import QueueAction


@dataclass(frozen=True)
class TrialFailed:
    """A trial git or the triage layer could not run (R8), and why: the entry waits as if
    clean, and the driver's one warning names *reason* (review l-errors-r1)."""

    reason: str


Trial = Callable[["QueueAction"], "tuple[str, ...] | TrialFailed"]


def trial_port(
    checkout: CheckoutSeam,
    version: VersionBlock | None,
    *,
    generated: Sequence[str] = (),
    mirrors: bool = False,
    warn: Callable[[str], object] | None = None,
) -> Trial:
    """The trial port over *checkout* (the driver's clone of the repo): the paths the
    merge of `action.head` onto `action.base` leaves conflicted, () for a clean merge, and
    a `TrialFailed` naming the cause when git or the triage layer failed (R8: the entry
    then waits as if clean). *warn*
    hears a scratch worktree the cleanup could not remove."""

    def said(why: str) -> None:
        if warn is not None:
            warn(why)

    def run(action: QueueAction) -> tuple[str, ...] | TrialFailed:
        try:
            return tuple(
                trial_conflicts(
                    checkout,
                    action.base,
                    version,
                    action.head,
                    warn=said,
                    generated=generated,
                    mirrors=mirrors,
                )  # fmt: skip
            )
        except (GitError, TriageError) as exc:
            return TrialFailed(" ".join(str(exc).split()) or type(exc).__name__)

    return run

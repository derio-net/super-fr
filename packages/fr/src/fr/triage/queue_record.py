"""The one writer of a scope's merge-queue records, and the halt the operator lifts.

`queue_writer` appends one queue event to the scope's current record of a repo through the
one judgements writer (`save_queues`). Since spec 2026-12-09-gates-and-queue R28 there is no
`queue_open`: with no current record, an event given a base starts one there. `halted` is what
`fr triage queue retry` lifts (wave-merge-queue R28); `blocked_releases` what `fr triage queue
release --retry` lifts (gates-and-queue R53).
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from fr.triage.batch import save_queues
from fr.triage.batch_dispatch import ForgeReadError
from fr.triage.errors import TriageError
from fr.triage.model import (
    QueueEntryRef,
    QueueHaltEvent,
    QueueRecord,
    QueueReleaseBlockedEvent,
    load_judgements,
)
from fr.triage.queue_exec import QueueWriter
from fr.triage.queue_timeout import Hold
from fr.triage.wave_queue import halted_queue, latest_record, replay


def queue_writer(target: Path, repo: str, scope: str) -> QueueWriter:
    """Append one queue event to *repo*'s current queue record of *scope* through the one
    judgements writer, re-reading the file each time (spec 2026-11-19-wave-merge-queue R24).
    With no current record (none, or the last one an older fr drained), an event given a
    *base* starts one there (gates-and-queue R28); one given none is refused. An event older
    than the record's last is stamped at that time."""

    def write(event: Any, *, base: str = "") -> None:
        judgements = load_judgements(target / "judgements.yaml")
        queues = list(judgements.queues)
        mine = [i for i, q in enumerate(queues) if q.repo == repo and q.scope == scope]
        if latest_record(queues, scope, repo) is None:  # none, or drained: the shared rule
            mine = []
        if not mine and base:
            queues.append(QueueRecord(repo=repo, scope=scope, base=base, events=[event]))
        else:
            if not mine:
                raise TriageError(f"no queue record of {repo} in scope {scope} to append to")
            q = queues[mine[-1]]
            if q.events and event.at < q.events[-1].at:
                event = event.model_copy(update={"at": q.events[-1].at})
            queues[mine[-1]] = q.model_copy(update={"events": [*q.events, event]})
        try:
            save_queues(target / "judgements.yaml", queues, read=judgements.queues)
        except TriageError as exc:  # a lost race with another writer: the pass is skipped
            raise ForgeReadError(str(exc), code=2) from exc

    return write


def halted(
    records: list[QueueRecord], scope: str, repo: str | None = None
) -> dict[str, QueueHaltEvent]:
    """Each repo (*repo* alone, when named) whose latest record of *scope* is halted and not
    retried since, with the halt."""
    names = sorted(
        {r.repo for r in records if r.scope == scope and (repo is None or r.repo == repo)}
    )
    current = {name: latest_record(records, scope, name) for name in names}  # the drain rule
    return {
        r: halt
        for r, q in current.items()
        if q is not None and (halt := halted_queue(q)) is not None
    }


def timeout_holds(
    records: list[QueueRecord],
    scope: str,
    head_of: Callable[[str, QueueEntryRef], tuple[str, str] | None],
    repo: str | None = None,
) -> dict[str, list[str]]:
    """Each repo whose current record of *scope* sets something aside on an infrastructure
    hold that stands (spec 2026-12-batch-ci-reliability R15, p3-r6), with a line per hold: what
    `fr triage queue retry` lifts beside a halt. An entry's hold stands while *head_of*
    (repo, entry) gives its PR as open, at the head the hold names or at one it cannot read
    (""), or does not give the PR at all (None); a closed or merged PR's stands no more. A
    release's stands on the `main` the queue stands on."""
    from fr.triage.queue_timeout import hold_state

    out: dict[str, list[str]] = {}
    for name in queue_repos(records, scope, repo):
        record = latest_record(records, scope, name)
        if record is None:
            continue
        rep, retry = replay(record), f"fr triage queue retry {name}"
        lines = [
            f"on {key}: {hold_state(h, retry)}" for key, h in sorted(rep.timeouts.held.items())
            if h.event.entry is not None and _stands(head_of(name, h.event.entry), h)
        ]  # fmt: skip
        lines += [f"on release {version} at {base[:12]}: {hold_state(h, retry)}"
                  for (version, base), h in sorted(rep.timeouts.held_releases.items())
                  if base == rep.base]  # fmt: skip
        if lines:
            out[name] = lines
    return out


def _stands(pr: tuple[str, str] | None, hold: Hold) -> bool:
    """Whether a PR hold stands, by its PR's (state, head) as the facts give it."""
    if pr is None:
        return True  # the facts do not include it: its head is unread
    state, head = pr
    return state == "OPEN" and head in ("", hold.event.head)


def queue_repos(records: list[QueueRecord], scope: str, repo: str | None = None) -> list[str]:
    """The repos with a current queue record of *scope* (*repo* alone, when named)."""
    names = {r.repo for r in records if r.scope == scope and (repo is None or r.repo == repo)}
    return sorted(n for n in names if latest_record(records, scope, n) is not None)


def blocked_releases(
    records: list[QueueRecord], scope: str, repo: str | None = None
) -> dict[str, QueueReleaseBlockedEvent]:
    """Each repo whose current record of *scope* has a release blocked (spec
    2026-12-09-gates-and-queue R53), with the block: what `fr triage queue release --retry`
    lifts."""
    out: dict[str, QueueReleaseBlockedEvent] = {}
    for name in queue_repos(records, scope, repo):
        record = latest_record(records, scope, name)
        blocked = replay(record).blocked if record is not None else None
        if blocked is not None:
            out[name] = blocked
    return out

"""Is a merge queue candidate's red CI a confirmed job timeout? (spec
2026-12-batch-ci-reliability R10, R16, R17, super-fr#2354)

GitHub ends a job at its `timeout-minutes` with the conclusion `cancelled` and two failure
annotations, "The job has exceeded the maximum execution time of 20m0s" and "The operation
was canceled.". `ci.yml`'s gate `ci-ok` then fails. A cancelled conclusion alone says nothing
of why: a manual cancel and a lost runner read the same.

`judge` is pure over `commit_checks` records (latest per workflow and name) and a reader of a
check run's annotations. It answers *timed-out*, naming each run with its attempt and the
jobs that ran out of time, when every failure is explained by the time limit: apart from the
gate checks the only failed checks are jobs concluded `timed_out`, the runs are finished
`ci.yml` runs of the queue's event, every job of them concluded `cancelled` carries GitHub's
own annotation that it exceeded its maximum execution time, and each failed gate is shown to
be an aggregator of those cut-off jobs: it belongs to their run and started at or after every
one of them had completed (l-security-r1; a time missing or unreadable shows nothing, so a
required ordinary job that really failed beside a timeout stays a real failure, R16). That is
all the checks can show: an ordinary required job that started only after the cut-off jobs
ended (queued for a runner, say) and failed reads as such a gate too, so a timeout names
every failed check it excused (*excused*), and the hold shows them (l-security-r2). Any
other read is *not* a timeout, and today's rules (`fr.triage.ci_rerun`) judge it; a forge
with no annotations is one. Annotations are read only for the cancelled jobs of runs that
otherwise qualify; a read that fails is *unread*, with its cause, and the candidate waits.

A run still going is *going* when the queue's record holds a timeout retry for it, or when a
job of it concluded `timed_out` and it is going again (l-errors-r1): the retry is running,
decided from the checks already read, so the candidate waits and today's rules are not asked.
Any other run still going is *not* (a first attempt keeps today's path).

A job can print a line that looks like the annotation, so a timeout earns at most a retry and
then a hold, never a pass. No subprocess and no command-layer import.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal

from fr.checkstate import is_superseded, verdict_of
from fr.ci_request import _FORGE_FAILURES, _attempt, _finished, _rerunnable
from fr.ghclient import UnsupportedForgeOperation
from fr.reason_text import safe_reason
from fr.run.ci_evidence import _run_going, _unreplaced

QUEUE_EVENT = "push"
"""The event of the runs a push to `fr-queue/**` starts: the only runs judged here."""

EXCEEDED = re.compile(
    r"The job has exceeded the maximum execution time of \S+"
    r"|The job running on runner .+ has exceeded the maximum execution time of \d+ \w+\."
)
"""GitHub's own failure annotation on a job it cancelled at its time limit, matched whole: the
form captured from this repo's runs (`… of 20m0s`), and the form GitHub documents that names
the runner (`The job running on runner <name> has exceeded … of 360 minutes.`)."""

_UNREAD: tuple[type[Exception], ...] = (*_FORGE_FAILURES, OSError)
"""What a read of annotations can fail with for now: the candidate waits."""

Annotations = Callable[[int], Sequence[Mapping[str, Any]]]
"""A check run's annotations by its id (`check_annotations`)."""


@dataclass(frozen=True)
class TimedOutRun:
    """One run of a confirmed timeout: its id, its attempt and the jobs that ran out of time."""

    run: int
    attempt: int
    jobs: tuple[str, ...]


@dataclass(frozen=True)
class Timeout:
    """What `judge` read: `timed-out` with its *runs* and the failed checks it *excused* as
    their gates (as the forge names them), `not`, `going` (a timeout's retry is running), or
    `unread` with *why*. *since*
    is when the queue's record says this unread spell began (`fr.triage.queue_facts.UNREAD`),
    set by `fr.triage.queue_exec.read_slots` for an `unread` one."""

    kind: Literal["timed-out", "not", "unread", "going"]
    runs: tuple[TimedOutRun, ...] = ()
    why: str = ""
    excused: tuple[str, ...] = ()
    since: datetime | None = None

    @property
    def jobs(self) -> tuple[str, ...]:
        """Every job that ran out of time, run by run."""
        return tuple(j for r in self.runs for j in r.jobs)

    @property
    def attempts(self) -> tuple[tuple[int, int], ...]:
        """Each run with its attempt: what one retry is counted by."""
        return tuple((r.run, r.attempt) for r in self.runs)


NOT = Timeout("not")
GOING = Timeout("going")


def _conclusion(check: Mapping[str, Any]) -> str:
    return str(check.get("conclusion") or "").lower()


def _cut_off(check: Mapping[str, Any]) -> bool:
    """A job that ended without a result of its own: cancelled, or out of time."""
    return is_superseded(_conclusion(check)) or _conclusion(check) == "timed_out"


def _run_of(check: Mapping[str, Any]) -> int:
    return int(check.get("run_id") or 0)


def _at(value: Any) -> datetime | None:
    """A check's `started_at` or `completed_at`, None when missing or unreadable (a time with
    no zone among them included: it cannot be ordered against GitHub's)."""
    try:
        at = datetime.fromisoformat(str(value or ""))
    except ValueError:
        return None
    return at if at.tzinfo is not None else None


def _aggregates(gate: Mapping[str, Any], cut_off: Sequence[Mapping[str, Any]]) -> bool:
    """Whether failed *gate* is shown to aggregate its run's *cut_off* jobs: it started at or
    after every one of them had completed (l-security-r1)."""
    started = _at(gate.get("started_at"))
    ends = [_at(c.get("completed_at")) for c in cut_off]
    return started is not None and all(end is not None and started >= end for end in ends)


def _exceeded(notes: Sequence[Mapping[str, Any]]) -> bool:
    return any(
        str(n.get("annotation_level") or "") == "failure"
        and EXCEEDED.fullmatch(str(n.get("message") or "").strip())
        for n in notes
    )


def judge(
    checks: Sequence[Mapping[str, Any]],
    gates: Sequence[str],
    annotations: Annotations,
    *,
    event: str = QUEUE_EVENT,
    retried: Collection[int] = (),
) -> Timeout:
    """R10 over *checks*, whose *gates* ran on *event*; *annotations* is asked only for the
    cancelled jobs of runs that otherwise qualify. *retried* are the runs the queue's record
    holds a timeout retry for."""
    every = _unreplaced([dict(c) for c in checks])
    failing = [c for c in every if _finished(c) and verdict_of(_conclusion(c)) == "fail"]
    if not failing or any(
        _conclusion(c) != "timed_out" and c.get("name") not in gates for c in failing
    ):
        return NOT  # nothing failed, or a real failure beside the gates (R16)
    runs = sorted({_run_of(c) for c in failing})
    cancelled: list[dict[str, Any]] = []
    going = False
    for run in runs:
        mine = [c for c in every if _run_of(c) == run]
        if run <= 0 or not all(_rerunnable(c, event) for c in mine):
            return NOT  # another workflow's or event's check
        if any(not _finished(c) or _run_going(c) for c in mine):
            if run in retried or any(_conclusion(c) == "timed_out" for c in mine):
                going = True  # a timeout's retry is running (l-errors-r1)
                continue
            return NOT  # the run is still going: its conclusion is to come
        out = [c for c in mine if _cut_off(c)]
        if not out:
            return NOT  # a gate failed with no job cut off
        if not all(_aggregates(c, out) for c in failing
                   if _run_of(c) == run and _conclusion(c) != "timed_out"):  # fmt: skip
            return NOT  # a failed check not shown to aggregate the cut-off jobs (R16)
        cancelled += [c for c in out if is_superseded(_conclusion(c))]
    if going:
        return GOING
    for check in cancelled:
        ident = int(check.get("check_run_id") or 0)
        if ident <= 0:
            return NOT  # no check run to read its annotations from
        try:
            notes = annotations(ident)
        except UnsupportedForgeOperation:
            return NOT  # the forge cannot say why it was cancelled
        except _UNREAD as exc:
            return Timeout("unread", why=safe_reason(
                f"the annotations of {check.get('name')} (check run {ident}) could not be "
                f"read: {exc}", 300))  # fmt: skip
        if not _exceeded(notes):
            return NOT  # cancelled for another reason: by hand, a lost runner
    excused = tuple(sorted({str(c.get("name")) for c in failing
                            if _conclusion(c) != "timed_out"}))  # fmt: skip
    return Timeout("timed-out", excused=excused, runs=tuple(
        TimedOutRun(run, max(_attempt(c) for c in every if _run_of(c) == run),
                    tuple(sorted(str(c.get("name")) for c in every if _run_of(c) == run
                                 and _cut_off(c))))
        for run in runs
    ))  # fmt: skip

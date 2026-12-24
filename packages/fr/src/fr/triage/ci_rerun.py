"""Re-run a cancelled-only gate once before a red hand-back (spec
2026-11-30-batch-driver-resilience R10-R14, super-fr#1837).

`ci.yml`'s aggregator `ci-ok` fails when a sibling job was cancelled (a job that ran out of
time, a runner lost), and the driver used to read that as a red PR and hand it back to its session.
A head is *cancelled-only* when every failing check on it is a gate check, each in a
finished `pull_request` run of `ci.yml` at attempt 1 that holds a cancelled check and no
other failure: the driver then re-runs those runs' failed jobs, once (the re-run is attempt
2, which this rule never admits again) instead of handing the PR back. A merge queue
combination is judged by the same rule over its `push` run (super-fr#1816).

`rerun_verdict` is pure over `commit_checks` records. `read_verdict` reads one head and
keeps what it learned in a `RerunMemo`; `execute` makes the re-run. A forge failure in the
read or the re-run, `UnsupportedForgeOperation` included, never raises out of here: it is
said once and falls back to today's red hand-back (R14).

No subprocess and no command-layer import: the git read of `.fr/ci.yaml` is `fr.ci_request`'s.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

from fr.checkstate import verdict_of
from fr.ci_request import (
    _FORGE_FAILURES,
    RERUN_EVENT,
    _attempt,
    _finished,
    _rerunnable,
    gate_names,
)
from fr.ghclient import UnsupportedForgeOperation
from fr.run.ci_evidence import CiEvidenceRefused, _run_going
from fr.triage.batch_drive_types import RerunVerdict
from fr.triage.model import RedHandbackEvent

if TYPE_CHECKING:
    from fr.triage.batch_drive_types import Action

REFUSED: tuple[type[Exception], ...] = (
    *_FORGE_FAILURES,
    UnsupportedForgeOperation,
    CiEvidenceRefused,
    OSError,
)
"""What a read or a re-run can fail with: the forge, a gate list git or `.fr/ci.yaml` refuses."""


RED = RerunVerdict("red")

RERUN_SHOWN_S = 30 * 60
"""How long a re-run fr started may stay unseen (the forge still showing attempt 1) before
the head is handed back red after all (p3-r2): never a wait without end."""

_ALREADY_RUNNING = "already running"
"""What the forge says to a re-run of a run that is re-running: read as a wait (p3-r2)."""


@dataclass
class RerunMemo:
    """What the driver keeps for the process: heads whose verdict is final (`red`), runs it
    already re-ran (a re-run the forge has not shown yet must not be re-run again), and what
    it said (once per head)."""

    red: set[tuple[str, str]] = field(default_factory=set)
    done: dict[tuple[str, str, int], float] = field(default_factory=dict)  # run -> when re-run
    said: set[str] = field(default_factory=set)

    def once(self, key: str, say: Callable[[str], None], line: str) -> None:
        if key not in self.said:
            self.said.add(key)
            say(line)


def _run_of(check: dict[str, Any]) -> int:
    return int(check.get("run_id") or 0)


def rerun_verdict(
    checks: Sequence[dict[str, Any]], gates: Sequence[str], *, event: str = RERUN_EVENT
) -> RerunVerdict:
    """R11, R13 over *checks* (`commit_checks` records: latest per workflow and name), whose
    gates ran on *event*."""
    every = list(checks)
    failing = [c for c in every if _finished(c) and verdict_of(str(c.get("conclusion"))) == "fail"]
    failing_gates = [c for c in failing if c.get("name") in gates]
    if not failing_gates or len(failing_gates) != len(failing):
        return RED  # a real failure beside the gate, or no gate to answer
    busy = {_run_of(c) for c in every if not _finished(c)}
    if any(_attempt(c) > 1 and _run_of(c) in busy for c in failing_gates):
        return RerunVerdict("wait")  # R13: the re-run is still going
    if any(_run_going(c) and _run_of(c) not in busy for c in failing_gates):
        # super-fr#1816 (review d-r10): every check reads finished and the run does not: a
        # re-run between its last job and its new gate, or a first attempt about to close. A
        # first attempt with a job still to finish is red at once (review d-r12).
        return RerunVerdict("wait")
    runs: set[int] = set()
    for gate in failing_gates:
        run = _run_of(gate)
        mine = [c for c in every if _run_of(c) == run]
        cancelled = any(
            _finished(c) and str(c.get("conclusion") or "").lower() == "cancelled" for c in mine
        )
        if not (run > 0 and _rerunnable(gate, event) and _attempt(gate) == 1 and run not in busy
                and cancelled):  # fmt: skip
            return RED
        runs.add(run)
    return RerunVerdict("rerun", tuple(sorted(runs)))


def settled(checks: Sequence[dict[str, Any]], gates: Sequence[str]) -> bool:
    """Whether a `red` over *checks* is final (R14, p3-r1): a gate failed, and each failing
    gate's run and every check of it have finished. A read with no failing gate (the collected
    facts and the live checks disagree) or a run still going may yet turn cancelled-only."""
    every = list(checks)
    failing = [
        c for c in every
        if c.get("name") in gates and _finished(c)
        and verdict_of(str(c.get("conclusion"))) == "fail"
    ]  # fmt: skip
    runs = {_run_of(c) for c in failing}
    return bool(failing) and all(
        _finished(c) and not _run_going(c) for c in every if _run_of(c) in runs
    )


def read_verdict(
    client: Any,
    repo: str,
    head: str,
    gates: Callable[[], Sequence[str]],
    memo: RerunMemo,
    say: Callable[[str], None],
    *,
    handed: bool = False,
    event: str = RERUN_EVENT,
    clock: Callable[[], float] = time.monotonic,
) -> RerunVerdict | None:
    """The verdict for failing *head* of *repo*, or None to hand it back as today (R14).
    Nothing is read for a head already *handed* back red, or one whose verdict is final;
    a forge failure is said once and reads as None."""
    if handed:
        return None
    if (repo, head) in memo.red:
        return RED
    try:
        checks, names = client.commit_checks(repo, head), list(gates())
        verdict = rerun_verdict(checks, names, event=event)
    except REFUSED as exc:
        memo.once(
            f"read\0{repo}\0{head}", say,
            f"re-run read refused at {head[:12]}, handing back as failing: {exc}",
        )  # fmt: skip
        return None
    if verdict.kind == "rerun" and all((repo, head, r) in memo.done for r in verdict.runs):
        oldest = min(memo.done[(repo, head, r)] for r in verdict.runs)
        if clock() - oldest < RERUN_SHOWN_S:
            return RerunVerdict("wait")  # already re-ran: the forge has not shown attempt 2 yet
        memo.red.add((repo, head))  # never shown: hand it back after all (p3-r2)
        memo.once(
            f"unseen\0{repo}\0{head}", say,
            f"the re-run at {head[:12]} never showed after {RERUN_SHOWN_S // 60} minutes, "
            "handing back as failing",
        )  # fmt: skip
        return RED
    if verdict.kind == "red" and settled(checks, names):
        memo.red.add((repo, head))  # final only on a settled read (p3-r1)
    return verdict


def execute(
    client: Any,
    repo: str,
    action: Action,
    say: Callable[[str], None],
    memo: RerunMemo,
    clock: Callable[[], float] = time.monotonic,
) -> bool:
    """Re-run the failed jobs of each of *action*'s runs (R12): True when any started."""
    return rerun(client, repo, action.head, action.runs, f"PR #{action.pr}", say, memo, clock)


def rerun(
    client: Any,
    repo: str,
    head: str,
    runs: Iterable[int],
    who: str,
    say: Callable[[str], None],
    memo: RerunMemo,
    clock: Callable[[], float] = time.monotonic,
) -> bool:
    """Re-run the failed jobs of each of *runs* at *head*, named *who* in what is said: True
    when any started. A refusal is said once and the head is final `red`, so the next pass
    reads it as failing."""
    did = False
    for run in runs:
        try:
            client.rerun_failed_jobs(repo, run)
        except REFUSED as exc:
            if _ALREADY_RUNNING in str(exc).lower():  # a restart lost the memo (p3-r2): wait
                memo.done.setdefault((repo, head, run), clock())
                memo.once(
                    f"running\0{repo}\0{head}", say,
                    f"{who}: run {run} at {head[:12]} is already re-running",
                )  # fmt: skip
                did = True  # a re-run is going, as if this one had started it
                continue
            memo.red.add((repo, head))
            memo.once(
                f"rerun\0{repo}\0{head}", say,
                f"{who}: could not re-run run {run} at {head[:12]}, handing "
                f"back as failing: {exc}",
            )  # fmt: skip
            return did
        memo.done[(repo, head, run)] = clock()
        did = True
        say(f"{who}: re-ran the failed jobs of run {run} at {head[:12]} "
            "(its gate failed only on cancelled jobs)")  # fmt: skip
    return did


def gates_for(root: Path | None, client: Any, repo: str, base: str) -> list[str]:
    """The gates a re-run may answer: `.fr/ci.yaml` at *base*'s tip in the driver's clone
    *root* (`ci_request.gate_names`), else the names *base* requires; with no clone, the
    required names alone."""
    if root is None:
        return list(client.required_check_names(repo, base)) if base else []
    return gate_names(root, client, repo, base)


def batch_handed_back(events: Iterable[object], pr: int, head: str) -> bool:
    """Whether a `red_handback` is recorded for PR *pr* at *head* (nothing is read then)."""
    return any(isinstance(e, RedHandbackEvent) and (e.pr, e.head) == (pr, head) for e in events)

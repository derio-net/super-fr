"""The drive's pacing, with its IO: `pacing.json` and `/rate_limit` (spec 2026-10-12-quota-pacing).

`quota` holds the pure decisions; this holds the one helper both adapters use — the
host loop and the cloud `drive pass` — so a rate limit is read, recorded and reported
the same way on both. Pacing is an optimisation: whatever fails here fails open.
"""

from __future__ import annotations

from collections.abc import Callable, Collection, Iterable, Mapping
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from types import MappingProxyType

from fr.triage import pacing_state, probe, quota
from fr.triage.model import Facts, Judgements
from fr.triage.pacing_state import PacingState
from fr.triage.quota import Budget, Pace, RateLimitSource

QUEUE_TRIES = 10
"""Passes in a row that try a queue's work again on the next pass. A try that failed moves no
check and may record no event, so nothing else would wake a pass; after this many with no change
of the queue the repo waits for the full pass, so work that can never succeed costs no more."""


class Pacer:
    def __init__(
        self,
        target: Path,
        *,
        floor: float,
        interval_s: float,
        api: str,
        forge: Callable[[], RateLimitSource],
        now: Callable[[], datetime],
        warn: Callable[[str], None],
    ) -> None:
        self.target, self.floor, self.interval_s, self.api = target, floor, interval_s, api
        self._forge, self._now, self._warn = forge, now, warn
        self._warned: set[str] = set()
        self.state, problem = pacing_state.load(target)
        if problem:
            self._once(problem)
        self.budget: Budget | None = None
        self._planning_at: datetime | None = None  # the last `plan`'s clock (R7)

    def _once(self, why: str) -> None:
        """R5: a cause is reported once, however many passes meet it."""
        if why not in self._warned:
            self._warned.add(why)
            self._warn(why)

    def _save(self, state: PacingState) -> None:
        self.state = state
        try:
            pacing_state.save(self.target, state)
        except OSError as exc:  # a pass is never lost to its bookkeeping
            self._once(f"pacing.json not written ({exc})")

    def read(self) -> Budget | None:
        """The paced budget now (`/rate_limit` is free); None, with the cause reported
        once, when it cannot be read: the pass then runs as it does without pacing (R5)."""
        budget, why = quota.budget_or_why(self._forge, self.api)
        if why is not None:
            self._once(f"quota: /rate_limit could not be read ({why}); not pacing this pass")
        self.budget = budget
        if budget is not None:
            self.state = replace(self.state, budget=budget.to_json())
        return budget

    def before_pass(self) -> Pace:
        """R3: read the budget and decide, before any collect."""
        pace = quota.decide(
            self.read(), self.floor, self._now(), self.state, interval=self.interval_s
        )
        if pace.kind == "run":
            self._save(self.state)  # the budget read is the footer's (R14)
        return pace

    def rate_limited(self) -> Pace:
        """R2/R4: a pass met a rate limit. Read `/rate_limit` once to learn the reset,
        and record the wait so any other loop on this state honours it."""
        pace, state = quota.after_rate_limit(self.read(), self._now(), self.state, self.interval_s)
        self._save(state)
        return pace

    def limited(self, text: str = "") -> bool:
        """Did a pass meet a rate limit? Its text may say so; when it does not (a visibility
        read or a write whose error names no limit), the free `/rate_limit` still can: a
        budget at zero before its reset is the limit, whatever the failure said."""
        if quota.is_rate_limited(text):
            return True
        budget = self.read()
        return (
            budget is not None
            and budget.remaining <= 0
            and budget.reset + quota.RESET_MARGIN > self._now()
        )

    def clean(self) -> None:
        """A pass that met no rate limit ends the backoff and the recorded wait."""
        clean = quota.clean_pass(self.state)
        if clean != self.state:
            self._save(clean)

    def line(self, pace: Pace) -> str:
        return quota.quota_line(self.budget, self.floor, pace, self._now())

    # ------------------------------------------------ probes and pass kinds (§B, §C)

    def plan(
        self,
        forge: probe.Prober,
        *,
        repos: list[str],
        facts: Facts | None,
        judgements: Judgements | None,
        digest: str,
        essential: bool,
        board: bool = False,
        releasing: Iterable[str] = (),
        marks: Mapping[str, str] | None = None,
        tips: Mapping[str, tuple[str, ...]] = MappingProxyType({}),
        wake: Iterable[str] = (),
    ) -> probe.PassPlan:
        """Probe every repo (before any collect, R8) and decide the pass (R7, R9-R11).
        No previous facts is always a full pass: there is nothing to carry.

        *board* (the kanban watch, R17) plans against the judgements digest alone: it has
        no drive summary to stand for a quiet pass, and records none, so a drive that
        follows still plans (`record_digest`). Read whatever the pass's kind: the closing repos
        (`probe.closing_repos`, merge-truth R8) and, for a drive only, those with a close-out
        deadline passed (`probe.deadline_repos`), *releasing* (`probe.releasing_repos`, #2181)
        those whose queue the last pass left work to try again (`PacingState.retrying`) and those
        whose queue *marks* (`probe.queue_marks`) changed. *tips*
        (`probe.train_tips`) are probed, and their repos are live ones below the floor. *wake*
        are the repos of batches a limit held whose slot has freed since: read too, so the
        pass plans (batch-worker-capacity R12)."""
        now = self._now()
        state = replace(self.state, summary=self.state.summary or {}) if board else self.state
        full = facts is None or probe.full_due(self.state, now, below_floor=essential)
        probes = probe.probe_set(repos, facts, judgements, tips)
        changed, pending = probe.run_probes(forge, probes, state, full=full)
        always = probe.closing_repos(facts, judgements)
        if not board:  # the board starts no close-out and runs no train (review p1-r1)
            always |= probe.deadline_repos(facts, judgements, self.state.planned_at, now)
            always |= {*releasing, *self.state.releasing}
            always |= {r for r, (_, n) in self.state.retrying.items() if n < QUEUE_TRIES}
            always |= {r for r, n in self.state.holds.values() if n < QUEUE_TRIES}
            always |= set(wake)
        plan = probe.plan_pass(
            state if facts is not None else replace(state, full_at=None, essential_at=None),
            now,
            repos=repos,
            changed=changed,
            digest=digest,
            below_floor=essential,
            live=probe.live_repos(facts, judgements) | tips.keys(),
            pending=pending,
            probes=sum(len(p) for p in probes.values()),
            full=full,
            always=always,
            marks=marks,
        )
        self._planning_at = now
        if facts is None:  # nothing to carry from: the collect reads every repo (p2-r5)
            plan = replace(plan, only=None, carried=frozenset())
        return plan

    def after_collect(self, plan: probe.PassPlan, facts: Facts, carried: frozenset[str]) -> None:
        """Once `facts.json` is written (R11): store the pending ETags of the repos read
        successfully, drop a failed repo's, and, when every repo was read, record the full
        pass. *carried* is the set the collect itself carried (p2-r5). A repo is failed
        when collect skipped it or left one of its keys unviewed on a rate limit (p2-r2).

        The last planned pass's summary and digest are dropped here (p2-r1): the facts
        moved on, and this pass may still fail before it plans, so nothing may be quiet on
        their strength; `record_summary` writes both once the pass has planned."""
        failed = {s.repo for s in facts.skipped} | _rate_limited_repos(facts)
        read = set(facts.repos) - set(carried) - failed
        state = probe.promote(self.state, plan.pending, read_ok=read, failed=failed)
        state = replace(state, summary=None, judgements_digest=None)
        if plan.only is None:
            state = replace(state, full_at=self._now())
        elif plan.kind == "essential" and plan.full:
            state = replace(state, essential_at=self._now())
        self._save(state)

    def record_summary(
        self,
        summary: dict[str, int],
        *,
        digest: str,
        held: bool,
        marks: Mapping[str, str],
        unread: Collection[str],
        releasing: Iterable[str] = (),
        again: Collection[str] = (),
        holds: Mapping[str, str] = MappingProxyType({}),
    ) -> None:
        """The planned pass's summary, which a quiet pass reports as its own (R9), the
        judgements it planned on, whether it held its dispatches for the quota (a pass back
        above the floor after a held one is never quiet, p2-r3), and the repos whose release
        it left unfinished (*releasing*) or whose queue it left work to try again (*again*),
        which the next pass reads. It stores the queue *marks*
        of the repos it read; an *unread* one keeps its old mark, so its change stays owed.
        *holds* are the prerequisite holds the pass found (hold -> its repo): each one's repo
        is read again by the next `QUEUE_TRIES` passes, counted per hold (p2-r19)."""
        old = self.state.retrying
        retrying = {}
        for repo in {*again, *(old.keys() & unread)}:  # an unread one's work is still to do
            mark = marks.get(repo)
            last, tries = old.get(repo, (mark, 0))
            retrying[repo] = (mark, min(tries + 1, QUEUE_TRIES) if last == mark else 1)
        old_holds = self.state.holds
        counted = {
            hold: (repo, min(old_holds[hold][1] + 1, QUEUE_TRIES) if hold in old_holds else 0)
            for hold, repo in holds.items()
        }  # a new hold, or one whose finding changed, starts at 0; a cleared one is gone
        kept = {r: m for r, m in self.state.queue_marks.items() if r in unread}
        kept |= {r: m for r, m in marks.items() if r not in unread}
        self._save(
            replace(
                self.state, summary=dict(summary), judgements_digest=digest, held_for_quota=held,
                planned_at=self._planning_at or self._now(), releasing=tuple(sorted(releasing)),
                retrying=retrying, queue_marks=kept, holds=counted,
            )
        )  # fmt: skip

    def record_digest(self, digest: str) -> None:
        """The board watch's collect (R17): the judgements it collected on, and no summary, so
        the next watch pass can be quiet and a drive's next pass cannot."""
        self._save(replace(self.state, judgements_digest=digest))

    def stretch(self, until: datetime | None) -> None:
        """R7: below the floor the next pass waits until *until* (four intervals)."""
        self._save(replace(self.state, next_pass_at=until))


def _rate_limited_repos(facts: Facts) -> set[str]:
    """The repos of the judged keys the collect left unviewed on a rate limit (p2-r2). A
    key is `<repo-name>#<n>`; a group never holds two repos of one name."""
    names = {
        u.key.split("#", 1)[0].lower() for u in facts.unviewed if quota.is_rate_limited(u.reason)
    }
    return {r for r in facts.repos if r.split("/", 1)[-1].lower() in names}

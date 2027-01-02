"""Flow, the Operations page's view by wave (spec 2027-01-batch-wave-operations R5-R13, R19).

Pure, as `kanban` is: no clock, no file, no forge. `build_flow(board, record, ledger, now)`
reads what the board decided (`Card`), the activity record and the dwell ledger, and decides
nothing the board decided. A batch's stage (`STAGES`) and the one party it waits for with since
when (`PARTIES`) are the spec's two tables, first match, here and nowhere else; a renderer only
says them. What fr does not know is said (`not known`, `unknown`, `step not read`).
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from fr.gates import gate_of
from fr.triage.activity import (
    QUEUE_STATES,
    Entry,
    Fact,
    Record,
    activities,
    open_waits,
    stamp,
    wait_fact,
)
from fr.triage.batch import closeout_state
from fr.triage.batch_drive import checks_verdict
from fr.triage.dwell import Entry as Kept
from fr.triage.dwell import Ledger, span
from fr.triage.kanban import (
    HINT_ARCHIVE_PENDING,
    HINT_CI_FAILING,
    HINT_CI_PENDING,
    HINT_CLOSEOUT_NOT_RECORDED,
    HINT_DRAFT,
    HINT_FINISHED,
    HINT_NOT_DRIVEN,
    HINT_QUEUED,
    HINT_REVIEW,
    NEEDS_YOU,
    NEEDS_YOU_MERGE_STOPPED,
    Board,
    Card,
    GatedCard,
    PrView,
    dependency_hint,
    lane_hint,
)
from fr.triage.readiness import Mover, Readiness, VerdictKind
from fr.triage.timestamps import parse_aware
from fr.triage.views import UNWAVED, WAVE_COUNTS
from fr.triage.wave_queue import state_kind

StageName = Literal[
    "not started", "not read", "Design", "Build", "PR CI", "Approval", "Queue", "After merge"
]  # fmt: skip
Mark = Literal["passed", "current", "failed", "not reached"]

STRIP: tuple[StageName, ...] = ("Design", "Build", "PR CI", "Approval", "Queue", "After merge")
"""The six stages of the progress strip, the same for every batch (R8)."""

ORDER: tuple[StageName, ...] = (
    "After merge", "Queue", "Approval", "PR CI", "Build", "Design", "not read", "not started",
)  # fmt: skip
"""R12's order of the rows that do not wait for you: the furthest stage first."""

DESIGN_STEPS = frozenset({"brainstorm", "spec-review", "plan", "plan-review", "spec-plan-review"})
"""The run's steps before its build: every other step is the build's, one fr does not know too."""

IN_FLIGHT = frozenset({"dispatched", "pr-open"})
LANDED = frozenset({"merged", "partial"})
OWED = frozenset({"proposed", "obsolete", *IN_FLIGHT})
"""The stages a batch owes something in whatever else holds (R7): waiting, in flight, or
waiting to be retired with `batch cancel`; a landed batch owes while a gate or its close-out
does."""


# ------------------------------------------------------------------- the stage


@dataclass(frozen=True)
class _Seen:
    """What the stage table reads of one batch."""

    dispatched: bool
    merged: bool
    delivered: bool
    step: str | None
    queue: str  # the kind of its queue state (`wave_queue.state_kind`); "" without one
    ci: bool  # checks run or fail at the PR's head, or were not read, and CI is owed
    approved: bool


STAGES: tuple[tuple[StageName, Callable[[_Seen], bool]], ...] = (
    ("not started", lambda s: not s.dispatched),
    ("After merge", lambda s: s.merged),
    ("not read", lambda s: not s.delivered and s.step is None),
    ("Design", lambda s: not s.delivered and s.step in DESIGN_STEPS),
    ("Build", lambda s: not s.delivered),
    ("Queue", lambda s: s.queue == "in train"),
    ("PR CI", lambda s: s.ci),
    ("Queue", lambda s: s.approved),
    ("Approval", lambda s: True),
)
"""The spec's stage table (R8), in its order: the first row that holds is the stage."""


@dataclass(frozen=True)
class Stage:
    """A batch's stage: its name, its words under the strip, and the strip's six marks."""

    name: StageName
    words: str
    marks: tuple[Mark, ...]

    @property
    def rank(self) -> int:
        return ORDER.index(self.name)


def delivered(card: Card, entry: Entry | None) -> bool:
    """The run delivered: the position collect stored for the open PR says so, or the record
    does."""
    return card.delivered or (entry is not None and entry.flight.forge.delivered)


def step_of(card: Card, entry: Entry | None) -> str | None:
    """The run's step: the record's, else the position collect stored for the open PR."""
    recorded = entry.flight.forge.step if entry is not None else None
    return recorded or card.step


def hint_of(card: Card) -> str:
    """*card*'s hint as Flow and the batch's record say it: a blocked session's hint without
    the words its runner gave, which only its Kanban card keeps (R19)."""
    return NEEDS_YOU if card.hint.startswith(NEEDS_YOU) else card.hint


def _open_pr(card: Card) -> PrView | None:
    return card.pr if card.pr is not None and card.pr.state == "OPEN" else None


def ci_of(card: Card) -> str:
    """Whether CI is still owed at the open PR's head, by the driver's own rule
    (`batch_drive.checks_verdict`): `green` in a repo with no CI whatever its counts;
    `pending` while checks run or none reported yet, never passed; `failing`; `not read` with
    no open PR or no counts. The stage, the party and the words all read it (R8)."""
    if card.no_ci:
        return "green"
    pr = _open_pr(card)
    if pr is None or pr.checks is None:
        return "not read"
    return checks_verdict((), pr.checks, ci_none=False)[0]


def failing(card: Card) -> bool:
    """Checks fail at the open PR's head: PR CI is marked failed, whatever the stage (R8)."""
    return ci_of(card) == "failing"


def _seen(card: Card, entry: Entry | None) -> _Seen:
    done = delivered(card, entry)
    queue = state_kind(card.queue.state) if card.queue is not None else ""
    return _Seen(
        dispatched=card.dispatched,
        merged=card.stage in LANDED or (card.pr is not None and card.pr.state == "MERGED"),
        delivered=done,
        step=step_of(card, entry),
        queue=queue,
        ci=ci_of(card) != "green",
        approved=card.readiness is not None and card.readiness.approved,
    )


def checks_words(checks: Mapping[str, int] | None) -> str:
    """A PR's check counts as the page says them, on a card and in Flow: `14 passed, 0
    failed, 12 running`; `checks not read` when collect read none (R19), `no checks` when the
    PR has none."""
    if checks is None:
        return "checks not read"
    if not checks:
        return "no checks"
    return (
        f"{checks.get('pass', 0)} passed, {checks.get('fail', 0)} failed, "
        f"{checks.get('pending', 0)} running"
    )


NO_QUEUE = "approved; this repo has no merge queue"


def _words(name: StageName, seen: _Seen, card: Card) -> str:
    if name == "not started":
        return "not started"
    if name == "not read":
        return "step not read"
    if name in ("Design", "Build"):
        return f"{name}: {seen.step}"
    if name == "PR CI":
        pr = _open_pr(card)
        return f"PR CI: {checks_words(pr.checks) if pr is not None else 'no PR yet'}"
    if name == "Queue":
        return f"Queue: {card.queue.state if card.queue is not None else NO_QUEUE}"
    return name


STEP_NOT_SHOWN = "step not shown"


def stage_of(card: Card, entry: Entry | None, *, published: bool = False) -> Stage:
    """*card*'s stage by `STAGES`, its words and its strip: the stages before it passed, it
    current, the rest not reached; failing checks mark PR CI failed and an ejected entry marks
    Queue failed, whatever the stage. A step not read marks neither Design nor Build passed;
    *published*: the copy, never given the activity record that holds the step, says it is
    not shown (R20)."""
    seen = _seen(card, entry)
    name = next(n for n, holds in STAGES if holds(seen))
    at = STRIP.index(name) if name in STRIP else len(STRIP)
    marks: list[Mark] = [
        "passed" if i < at else "current" if i == at else "not reached" for i in range(len(STRIP))
    ]
    if name in ("not started", "not read"):
        marks = ["not reached"] * len(STRIP)
    if failing(card):
        marks[STRIP.index("PR CI")] = "failed"
    if card.queue is not None and card.queue.ejected:
        marks[STRIP.index("Queue")] = "failed"
    words = STEP_NOT_SHOWN if published and name == "not read" else _words(name, seen, card)
    return Stage(name, words, tuple(marks))


# ------------------------------------------------------------- party and time

Party = Literal[
    "you", "ci-then-you", "batches", "agent", "background", "ci", "queue", "not-known", "driver",
    "not-shown", "no-one",
]  # fmt: skip


@dataclass(frozen=True)
class Since:
    """Since when a batch waits for its party: None when no source dates it (`unknown`);
    *at_least* when fr only saw it under way (`≥`); *last_seen* when the source's reads fail;
    *withheld* in the published copy, whose only age is a merge time (R20)."""

    at: datetime | None = None
    at_least: bool = False
    last_seen: datetime | None = None
    withheld: bool = False


def since_words(since: Since, now: datetime) -> str:
    """How long the batch has waited as a row says it: `9h 46m`, `≥6m` for a time fr only saw
    under way, `unknown` when no source dates it, with `last seen <time>` when its source's
    reads fail (R11), `not shown` in the published copy (R20). No verdict on whether it is
    too long."""
    if since.withheld:
        return "not shown"
    words = (
        "unknown" if since.at is None else span((now - since.at).total_seconds(), since.at_least)
    )
    if since.last_seen is not None:
        words += f", last seen {stamp(since.last_seen, now)}"
    return words


@dataclass(frozen=True)
class Owner:
    """The one party a batch waits for (R10), with the role or the batches it names, and since
    when (R11)."""

    party: Party
    role: str | None = None
    names: tuple[str, ...] = ()
    since: Since = Since()
    ledger: bool = False  # the dwell ledger dated it
    action: str = ""  # what to do next, by the same row of the table (R17, R19)

    @property
    def yours(self) -> bool:
        """It waits for you: never `CI, then you · reviewer`, which waits for CI first."""
        return self.party == "you"

    @property
    def words(self) -> str:
        if self.party == "you":
            return f"you · {self.role}" if self.role else "you"
        if self.party == "batches":
            return "other batches: " + ", ".join(self.names)
        return _PARTY_WORDS[self.party]


_PARTY_WORDS: Mapping[Party, str] = {
    "ci-then-you": "CI, then you · reviewer",
    "agent": "the agent",
    "background": "background work",
    "ci": "CI",
    "queue": "the merge queue",
    "not-known": "not known",
    "driver": "the driver",
    "not-shown": "not shown",
    "no-one": "no one",
}


@dataclass(frozen=True)
class _Ask:
    """What the party table reads of one batch."""

    card: Card
    entry: Entry | None
    facts: tuple[Fact, ...]
    kept: Kept | None
    now: datetime


def _role_of(lane: str) -> str:
    return lane.removeprefix("needs-")


def _board(party: str) -> Callable[[_Ask], bool]:
    return lambda a: a.card.wait is not None and a.card.wait.party == party


def _waits(a: _Ask) -> bool:
    return a.entry is not None and bool(open_waits(a.entry))


def _gated(a: _Ask) -> bool:
    return a.card.gates is not None


def _reviewer(a: _Ask) -> bool:
    return a.card.lane is not None and a.card.lane.lane == "needs-reviewer"


def _awaited(a: _Ask) -> bool:
    """The board's `awaiting`: green and held for the operator's approval, and nothing before
    it in the board's own wait (`waits.wait_of`, row 4), so a lane's person comes first."""
    return a.card.awaiting and not a.card.needs_you


def _ci_then_review(a: _Ask) -> bool:
    pending = _reviewer(a) and not a.card.merge_stop and ci_of(a.card) == "pending"
    return pending and not _moves("operator")(a)


def _verdict(a: _Ask) -> Readiness | None:
    """The open PR's verdict, which says whose move it is (`Readiness.mover`)."""
    r = a.card.readiness
    return r if r is not None and _open_pr(a.card) is not None else None


def _moves(mover: Mover) -> Callable[[_Ask], bool]:
    return lambda a: (r := _verdict(a)) is not None and r.mover == mover


def _reviews(a: _Ask) -> bool:
    """The reviewer's lane or the board's `awaiting`, while the verdict agrees: its move is
    the operator's and CI does not fail."""
    r = _verdict(a)
    agrees = r is None or (r.mover == "operator" and not failing(a.card))
    return (_reviewer(a) or _awaited(a)) and agrees


def _other_lane(a: _Ask) -> bool:
    return a.card.lane is not None and not _reviewer(a)


def _blocked(a: _Ask) -> bool:
    seen = [s.seen.status for s in a.entry.sessions.values() if s.seen] if a.entry else []
    return "blocked" in (a.card.status, a.card.closeout_status, *seen)


def _needs_you(a: _Ask) -> bool:
    """The board says you, unless the verdict says it is the session's move and no session
    is blocked on a question."""
    return _board("you")(a) and (_blocked(a) or not _moves("session")(a))


def _works(a: _Ask) -> bool:
    session = _moves("session")(a) and a.card.status in ("working", "idle")
    return _board("agent")(a) or _board("background")(a) or session


def _queued(a: _Ask) -> bool:
    """The merge queue holds it, the run delivered and the verdict leaves the move to the
    driver."""
    queue = a.card.queue
    held = queue is not None and state_kind(queue.state) in QUEUE_STATES
    r = _verdict(a)
    return held and delivered(a.card, a.entry) and (r is None or r.mover == "driver")


def _unread(a: _Ask) -> bool:
    return a.card.dispatched and a.card.status == "unknown"


def _owes_nothing(a: _Ask) -> bool:
    return not owes(a.card)


def _wait_start(a: _Ask) -> Since:
    if a.entry is None:
        return Since()
    facts = [wait_fact(a.entry, w, a.now) for w in open_waits(a.entry)]
    return _oldest(facts)


def _merged_at(a: _Ask) -> Since:
    merged = a.card.pr.merged_at if a.card.pr is not None else None
    return Since(parse_aware(merged) if merged else None)


def _oldest(facts: Sequence[Fact]) -> Since:
    """The oldest of *facts* that has a time, so a row waits as long as its longest wait
    (R11, R12); `unknown` when none has one."""
    dated = [f for f in facts if f.since is not None]
    if not dated:
        return Since(last_seen=facts[0].last_seen) if facts else Since()
    f = min(dated, key=lambda f: f.since or datetime.max)
    return Since(f.since, f.at_least, f.last_seen)


def _fact(*kinds: str) -> Callable[[_Ask], Since]:
    def since(a: _Ask) -> Since:
        return _oldest([f for f in a.facts if f.kind in kinds])

    return since


def _column_since(a: _Ask) -> Since:
    k = a.kept
    return Since() if k is None else Since(k.column_since, k.column_first_seen)


def _wait_since(a: _Ask) -> Since:
    k = a.kept
    return Since() if k is None else Since(k.wait_since, k.wait_first_seen)


def _no_time(a: _Ask) -> Since:
    return Since()


def _withheld(a: _Ask) -> Since:
    return Since(withheld=True)


def _delivered_ci(a: _Ask) -> bool:
    return delivered(a.card, None) and ci_of(a.card) == "pending"


def _who(party: Party, role: Callable[[_Ask], str | None] | None = None) -> Callable[[_Ask], Owner]:
    return lambda a: Owner(party, role(a) if role is not None else None)


def _lane_role(a: _Ask) -> str | None:
    return _role_of(a.card.lane.lane) if a.card.lane is not None else None


def _gate_role(a: _Ask) -> str | None:
    return _role_of(a.card.gates.lane.lane) if a.card.gates is not None else None


def _board_role(a: _Ask) -> str | None:
    return a.card.wait.role if a.card.wait is not None else None


def _batches(a: _Ask) -> Owner:
    return Owner("batches", names=tuple(d.batch_id for d in a.card.after if d.state != "satisfied"))


def _working(a: _Ask) -> Owner:
    return Owner("background" if _board("background")(a) else "agent")


def _says(words: str) -> Callable[[_Ask], str]:
    return lambda a: words


ANSWER = "answer it in its session"
NOT_KNOWN = "not known: its session could not be read"


def _or_verdict(mover: Mover, words: str) -> Callable[[_Ask], str]:
    """The verdict's next action when its move is *mover*'s, the row's party; else *words*."""
    return lambda a: r.facts.next_action if (r := _verdict(a)) and r.mover == mover else words


def _gate_action(a: _Ask) -> str:
    return a.card.gates.lane.reason if a.card.gates is not None else NOT_KNOWN


def _lane_action(a: _Ask) -> str:
    return a.card.lane.reason if a.card.lane is not None else NOT_KNOWN


def _review_action(a: _Ask) -> str:
    return r.facts.next_action if (r := _verdict(a)) is not None else _lane_action(a)


def _need_action(a: _Ask) -> str:
    """A blocked session's question is answered in its session; any other need is the
    card's own hint, which the board always words."""
    return ANSWER if _blocked(a) else hint_of(a.card)


def _after_action(a: _Ask) -> str:
    return "nothing for you to do: " + ", ".join(_batches(a).names) + " land first"


def _working_action(a: _Ask) -> str:
    who = "background work runs" if _board("background")(a) else "the agent works on it"
    return _or_verdict("session", f"nothing for you to do: {who}")(a)


def _done_action(a: _Ask) -> str:
    stage = a.card.stage
    if stage in ("cancelled", "abandoned"):
        return "none: it was cancelled"
    return "none: it left this scope" if stage == "left-scope" else "none: it is finished"


def _not_shown(a: _Ask) -> str:
    return "not shown"


_Table = tuple[
    tuple[
        Callable[[_Ask], bool], Callable[[_Ask], Owner], Callable[[_Ask], Since],
        Callable[[_Ask], str],
    ],
    ...,
]  # fmt: skip

PARTIES: _Table = (
    (_owes_nothing, _who("no-one"), _no_time, _done_action),
    (_waits, _who("you"), _wait_start, _says(ANSWER)),
    (_gated, _who("you", _gate_role), _merged_at, _gate_action),
    (_ci_then_review, _who("ci-then-you"), _fact("ci"),
     _says("nothing for you to do yet: CI runs, then you review it")),
    (_reviews, _who("you", lambda a: "reviewer"), _fact("approval"), _review_action),
    (_other_lane, _who("you", _lane_role), _column_since, _lane_action),
    (_needs_you, _who("you", _board_role), _fact("blocked", "stalled"), _need_action),
    (_moves("operator"), _who("you"), _no_time, _or_verdict("operator", NOT_KNOWN)),
    (_board("dependency"), _batches, _wait_since, _after_action),
    (_works, _working, _fact("working", "idle"), _working_action),
    (_board("ci"), _who("ci"), _fact("ci"), _says("nothing for you to do: CI runs")),
    (_queued, _who("queue"), _fact("queue"),
     _or_verdict("driver", "nothing for you to do: the merge queue merges it")),
    (_unread, _who("not-known"), _no_time, _says(NOT_KNOWN)),
    (lambda a: True, _who("driver"), _fact("gone"),
     _or_verdict("driver", "nothing for you to do: the driver acts next")),
)  # fmt: skip
"""The spec's party table (R10, R11), in its order, refined by the PR's verdict: the first
row that holds names the party, its third column is the only source of its time, and its last
says what to do next, so the record's next action never contradicts whom the batch waits for
(R17, R19). A batch that owes nothing waits for no one. The reviewer and the merge queue hold
only while the verdict agrees (`Readiness.mover`); a verdict that is the operator's move is
yours; one that is the session's goes on to the agent, `not known` or the driver."""

PUBLISHED: _Table = (
    (_owes_nothing, _who("no-one"), _no_time, _done_action),
    (_gated, _who("you", _gate_role), _merged_at, _not_shown),
    (_ci_then_review, _who("ci-then-you"), _withheld, _not_shown),
    (_reviews, _who("you", lambda a: "reviewer"), _withheld, _not_shown),
    (_other_lane, _who("you", _lane_role), _withheld, _not_shown),
    (_board("dependency"), _batches, _withheld, _not_shown),
    (_delivered_ci, _who("ci"), _withheld, _not_shown),
    (_queued, _who("queue"), _withheld, _not_shown),
    (lambda a: True, _who("not-shown"), _withheld, _not_shown),
)  # fmt: skip
"""The party table of the published copy (R20), made without a session: no one for a batch
that owes nothing, you for a gate or a lane, other batches, and, once the run delivered, CI
while checks run and then the merge queue while the verdict leaves the move to the driver; any
party a session could tell or overrule is `not shown`, and the merge time is the only age.
The copy holds no next action: a gate's and a lane's hand out commands."""


def _exact(*words: str) -> Callable[[Card], str]:
    return lambda c: c.hint if c.hint in words else ""


def _lane_hint(card: Card) -> str:
    lane = card.lane
    return "needs you" if lane is not None and card.hint == lane_hint(lane) else ""


def _stop_hint(card: Card) -> str:
    return NEEDS_YOU_MERGE_STOPPED if card.hint.startswith(f"{NEEDS_YOU_MERGE_STOPPED}:") else ""


def _after_hint(card: Card) -> str:
    """The dependencies a batch the board holds for them waits on, worded as the board's
    fallback words them (`dependency_hint`), from the card's own dependencies."""
    if card.wait is None or card.wait.party != "dependency":
        return ""
    return dependency_hint([d.batch_id for d in card.after if d.state != "satisfied"])


COPY_HINTS: tuple[tuple[str, Callable[[Card], str]], ...] = (
    ("the ranking", _exact(HINT_QUEUED, HINT_NOT_DRIVEN)),
    ("a dependency", _after_hint),
    ("the PR", _exact(HINT_DRAFT, HINT_CI_PENDING, HINT_REVIEW, HINT_CI_FAILING)),
    ("the close-out", _exact(HINT_ARCHIVE_PENDING, HINT_CLOSEOUT_NOT_RECORDED, HINT_FINISHED)),
    ("the stage", lambda c: c.hint if c.pill and c.hint == c.pill else ""),
    ("a lane", _lane_hint),
    ("a merge stop", _stop_hint),
)  # fmt: skip
"""The hints the published copy may print (R20), by the source that words them: the ranking,
a dependency, the PR's checks and state, the close-out in git, the stage, a lane (only that
it needs you: a lane's reason can hand out a command) and a merge stop (without its reason).
A hint of any other kind, a new one included, is not printed until it is listed here."""


def copy_hint(card: Card) -> str:
    """*card*'s hint as the published copy says it (`COPY_HINTS`); "" when no listed kind
    words it."""
    return next((said for _, say in COPY_HINTS if (said := say(card))), "")


COPY_VERDICTS: Mapping[VerdictKind, bool] = {
    "queue-held": True, "approved-not-delivered": True, "not-delivered": True, "ci-red": True,
    "ci-running": True, "gate-held": True, "other-base": True, "approval-voided": True,
    "conflicting": False, "approval-unread": True, "ready-for-approval": True,
    "queue-unproven": True, "merges-next": True, "queued-behind": True, "not-queued": True,
    "not-open": True,
}  # fmt: skip
"""The readiness verdicts the published copy may print (R20), each worded from the forge,
git and the queue records, and whether its next action may be printed too: never one worded
for a session (`ReadinessFacts.command` is the focus command exactly then). A verdict of a
kind not listed, a new one included, is not printed."""


def copy_action(r: Readiness) -> bool:
    """Whether the published copy prints *r*'s next action (`COPY_VERDICTS`)."""
    return COPY_VERDICTS.get(r.kind, False) and not r.facts.command


def owner_of(card: Card, entry: Entry | None, kept: Kept | None, now: datetime) -> Owner:
    """The one party *card* waits for and since when, by `PARTIES`. *entry* is its activity
    record's, *kept* its dwell ledger's; None for either is a source that is not there."""
    facts = activities(entry, now) if entry is not None else ()
    return _owner(_Ask(card, entry, facts, kept, now))


def _owner(ask: _Ask, table: _Table = PARTIES) -> Owner:
    _, who, since, act = next(row for row in table if row[0](ask))
    owner = who(ask)
    ledger = since in (_column_since, _wait_since) and ask.kept is not None
    return Owner(owner.party, owner.role, owner.names, since(ask), ledger, act(ask))


# ------------------------------------------------------------------------ flow


@dataclass(frozen=True)
class GateHold:
    """A gate that holds a batch, with who must pass it (R13); *counted* False when whether its
    pass label counts was not read, so it is never shown as passed; *malformed* when *gate* is
    a label that names a gate but does not parse, which holds until it is relabelled."""

    gate: str
    who: str
    counted: bool = True
    malformed: bool = False


def _gate_who(instance: str) -> str:
    return "you · tester" if gate_of(instance) == "tester" else "you · devops"


def gate_holds(card: Card) -> tuple[GateHold, ...]:
    """`gate:ops-pre` before the merge, whatever lane comes first (`lanes.ops_pre_holds`, or
    the queue's `gated`), `gate:tester` and `gate:ops-post` after it, each environment apart,
    whether or not the close-out started, and each malformed hold as the label to fix."""
    out: list[GateHold] = []
    queue_gated = card.queue is not None and state_kind(card.queue.state) == "gated"
    if card.stage == "pr-open" and (card.ops_pre or queue_gated):
        out.append(GateHold("ops-pre", "you · devops"))
    gates = card.gates
    held = _holds(gates.held if gates else (), gates.uncounted if gates else (), card.bad_holds)
    return (*out, *held)


def _holds(
    held: Sequence[str], uncounted: Sequence[str], bad: Sequence[tuple[str, str]]
) -> tuple[GateHold, ...]:
    return (
        *(GateHold(g, _gate_who(g)) for g in held),
        *(GateHold(g, _gate_who(g), counted=False) for g in uncounted),
        *(GateHold(label, _gate_who(gate), malformed=True) for label, gate in bad),
    )


def loose_holds(g: GatedCard) -> tuple[GateHold, ...]:
    """The gates that hold a merged PR of no batch, as `gate_holds` names a batch's (R13)."""
    return _holds(g.held, g.uncounted, g.bad_holds)


@dataclass(frozen=True)
class Row:
    """A batch that owes something (R7): its card, stage, party and time, the facts of its
    activity record and the gates that hold it."""

    card: Card
    stage: Stage
    owner: Owner
    facts: tuple[Fact, ...]
    gates: tuple[GateHold, ...]


@dataclass(frozen=True)
class WaveFlow:
    """One wave's block (R5, R6): its counts by Overview's groups (a zero left out), how many
    of its rows wait for you, its rows in R12's order, and the rest of its batches."""

    wave: int | None
    counts: tuple[tuple[str, int], ...]
    yours: int
    rows: tuple[Row, ...]
    others: tuple[Card, ...]
    open: bool  # a batch of it is in flight

    @property
    def key(self) -> str:
        return UNWAVED if self.wave is None else str(self.wave)


@dataclass(frozen=True)
class Flow:
    """Flow (R5, R13): the waves with a row, the number of waves with none, and the merged
    PRs a gate holds that are no batch's PR."""

    waves: tuple[WaveFlow, ...]
    rowless: int
    loose: tuple[GatedCard, ...]


def row_of(
    card: Card,
    record: Record | None,
    ledger: Ledger | None,
    now: datetime,
    *,
    published: bool = False,
) -> Row:
    """*card*'s stage, party and time, facts and gates, as Flow's row and the batch's record
    in the inspector say them (R7-R13, R17); *published*: by the copy's table (R20)."""
    entry = record.batches.get(card.batch.id) if record is not None else None
    facts = activities(entry, now) if entry is not None else ()
    kept = ledger.batches.get(card.batch.id) if ledger is not None else None
    owner = _owner(_Ask(card, entry, facts, kept, now), PUBLISHED if published else PARTIES)
    return Row(card, stage_of(card, entry, published=published), owner, facts, gate_holds(card))


def owes(card: Card) -> bool:
    """A batch is a row while something is owed (R7): waiting, in flight or waiting for
    `batch cancel`, a gate holds its merged PR (whatever its stage: R13), or it landed and its
    close-out is not archived."""
    if card.stage in OWED or card.gates is not None:
        return True
    return card.stage in LANDED and closeout_state(card.batch) != "archived"


def row_order(row: Row) -> tuple[int, int, bool, float, str]:
    """R12: yours first, the longest wait on top; then by stage, the furthest first; a known
    time before an unknown one; then by name. The same inputs give the same order."""
    at = row.owner.since.at
    when = at.timestamp() if at is not None else 0.0
    if row.owner.yours:
        return (0, 0, at is None, when, row.card.batch.id)
    return (1, row.stage.rank, at is None, 0.0, row.card.batch.id)


def _counts(cards: Sequence[Card]) -> tuple[tuple[str, int], ...]:
    return tuple(
        (label, n) for label, stages in WAVE_COUNTS if (n := sum(c.stage in stages for c in cards))
    )


def build_flow(
    board: Board,
    record: Record | None,
    ledger: Ledger | None,
    now: datetime,
    *,
    published: bool = False,
) -> Flow:
    """Flow from *board*, the activity *record* and the dwell *ledger* at *now*; None for
    either source dates nothing from it; *published*: the copy's parties (R20). Waves with a
    batch in flight first, the highest first, then the other waves with a row, then the
    batches with no wave (R5)."""
    cards = [c for col in board.columns for c in col.cards]
    grouped: dict[int | None, list[Card]] = {}
    for c in cards:
        grouped.setdefault(c.wave, []).append(c)
    waves: list[WaveFlow] = []
    for wave, members in grouped.items():
        owing = [c for c in members if owes(c)]
        if not owing:
            continue
        rows = [row_of(c, record, ledger, now, published=published) for c in owing]
        rows.sort(key=row_order)
        waves.append(
            WaveFlow(
                wave=wave,
                counts=_counts(members),
                yours=sum(r.owner.yours for r in rows),
                rows=tuple(rows),
                others=tuple(c for c in members if not owes(c)),
                open=any(c.stage in IN_FLIGHT for c in members),
            )
        )
    waves.sort(key=lambda w: (w.wave is None, not w.open, -(w.wave or 0)))
    rowless = sum(1 for w in grouped if w is not None) - sum(w.wave is not None for w in waves)
    loose = tuple(g for col in board.columns for g in col.gated if g.batch is None)
    return Flow(tuple(waves), rowless, loose)

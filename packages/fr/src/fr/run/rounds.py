"""What became of a fix check's round (spec 2026-12-batch-review-convergence R2 to R6).

`classify` reads every answer of every agent that could have checked the pending round, over
all sessions of the review, and gives it ONE state. `RULES` says once what each state does:
whether the round counts towards the limit, whether a round over newer code may take its
place, and what the refusal says. Every caller asks these two: opening the next round and
settling at the resolve (`fr.run.fix_check`), issuing a review over an abandoned one
(`fr.run.review_limit`), `fr run advance` and `fr run status` (`standing`).

Engine code: no `typer`, no `rich`, no `fr.commands` (`tests/unit/test_run_writes_layering.py`).
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Final, Literal

from fr.git import GitUnavailableError
from fr.run.check_block import FENCE, ONLY_ON_ITS_LINE, Answer, Changed, Round, amounts_to
from fr.run.checkers import Claim, read_returned, read_round, rounds_of, views_of
from fr.run.model import Attempt, RunState, RunStateError, Ticket, Transition

if TYPE_CHECKING:
    from fr.run.evidence.target import EvidenceTarget

State = Literal["unanswered", "malformed", "void", "unclear", "differing", "unreadable", "answered"]


@dataclass(frozen=True)
class Rule:
    counts: bool
    """The round counts towards the limit once it is closed. Taking the code back releases
    every round; one that counts still does, and its answers stand, while the checked commit
    is the earlier one again. One that does not count is dropped as if it was never opened."""
    replaced: bool
    """A round over newer code may take its place. Otherwise only taking the code back, or
    abandoning the review, leads on."""
    says: str
    """What fr read, after "fix check round N (a..b)"."""
    then: str
    """What to do about it over the same code. Both take `{agents}` and the commands
    `{check}`, `{abandon}` and `{advance}`."""


RULES: Final[Mapping[State, Rule]] = {
    "unanswered": Rule(
        False, True,
        f"has no answer yet: no checker returned a {FENCE} block naming it.",
        "Give a checker its brief (`{check}` prints it) and wait for its return.",
    ),
    "malformed": Rule(
        False, True,
        f"has no usable answer: the {FENCE} block returned does not answer it.",
        "Send {agents} back to the round for a corrected answer: fr takes its last one. Or "
        "give a fresh checker the brief (`{check}` prints it).",
    ),
    "void": Rule(
        False, False,
        "says that the change holds more than the named findings, which voids the review. "
        "{undo}bandon and reissue the review (`{abandon}`, then `{advance}`):",
        "Only when {agents} forgot to give a file to its finding: send it back to the round, "
        "and fr takes its last valid answer.",
    ),
    "unclear": Rule(
        False, False,
        "cannot be judged: {agents} calls something unrelated, and fr cannot tell which change "
        "that is.",
        "Send {agents} back to the round for a corrected answer (after `unrelated:` only changed "
        "files as the brief lists them, or `none`): fr takes its last valid one, and nobody "
        f"else's stands in for it. {ONLY_ON_ITS_LINE} "
        "{undo}bandon and reissue the review (`{abandon}`, then `{advance}`).",
    ),
    "differing": Rule(
        True, True,
        "was answered twice, and the two checkers differ ({agents}).",
        "fr takes each one's last answer: send the one that is wrong back to the round until "
        "both say the same, or abandon and reissue the review (`{abandon}`, then `{advance}`).",
    ),
    "unreadable": Rule(
        True, True,
        "cannot be read: {agents}.",
        "Have the same round checked again from a session fr can read (`{check}` prints its "
        "brief). Or abandon and reissue the review (`{abandon}`, then `{advance}`).",
    ),
    "answered": Rule(True, True, "is answered.", ""),
}  # fmt: skip


@dataclass(frozen=True)
class Commands:
    """The commands that lead on from a held review, whole, so that each runs as printed."""

    run: str
    key: str
    ticket: Ticket

    def _held(self, verb: str) -> str:
        unit = self.key.split("/")
        where = f" --item {'/'.join(unit[:2])}" if unit[0] == "phase" else ""
        return (
            f"fr run {verb} {self.run} --step {self.ticket.terms['step']}{where} "
            f"--ticket {self.ticket.id} --revision {self.ticket.revision}"
        )

    def check(self, fixes: tuple[str, ...] = ()) -> str:
        return f"{self._held('fix-check')} --fixes {','.join(fixes) or '<ids>'}"

    @property
    def abandon(self) -> str:
        return f"{self._held('claim')} --abandoned"

    @property
    def advance(self) -> str:
        return f"fr run advance {self.run}"


@dataclass(frozen=True)
class Standing:
    """The state of a pending round, and what fr read for it."""

    state: State
    round: Round
    why: tuple[str, ...] = ()
    agents: tuple[str, ...] = ()
    """Who answered it: the checker, those whose answer is at fault, or what fr cannot read."""
    answers: str = ""
    """`<finding>=fixed|open`, comma-separated, when it is answered."""
    raised: tuple[tuple[str, str], ...] = ()
    """The new findings its checkers returned with the answer, `(id, scope)`."""
    unnamed: tuple[str, ...] = ()
    """For a void one: the findings it did not name, whose fix the change may hold too. A
    round over the same code that names more of them, and none but them, may take its place.
    A finding a check of this very code raised is never one: it may be about the change that
    voids the round, which only a whole review reads."""
    blocks: tuple[str, ...] = ()
    """What to do about each findings block over its commits that fr cannot parse
    (`fr.run.evidence.review.send_back`): before another round over them opens."""
    gone: bool = False
    """The repository no longer holds its commits: nobody can check it again."""

    @property
    def rule(self) -> Rule:
        return RULES[self.state]

    def lines(self, commands: Commands, *, here: bool = True) -> list[str]:
        """What fr read, and what to do about it. `here`: the code is the round's."""
        if self.state == "answered":
            ids = ", ".join(fid for fid, _scope in self.raised)
            raised = f", and raised {ids}" if ids else ""
            return [
                f"{self.agents[0]} answered it: {self.answers.replace(',', ', ')}{raised}. "
                "Resolve the review; or fix what is open, commit, and check that "
                f"(`{commands.check()}`).",
                *self._first(),
            ]
        alone = "Or a" if self.state == "unclear" else "A"
        said = {
            "agents": ", ".join(self.agents),
            "check": commands.check(self.round.findings),
            "abandon": commands.abandon,
            "advance": commands.advance,
            # A round over code that was checked before has no change of its own to undo.
            "undo": alone
            if self.round.tree == commands.ticket.checked_tree
            else "Take the whole change back, or a",
        }
        then = self.rule.then
        if self.gone:
            then = "Abandon and reissue the review (`{abandon}`, then `{advance}`)."
        head = self.rule.says.format(**said)
        more = self._first()
        if here and self.unnamed:
            whole = commands.check((*self.round.findings, *self.unnamed))
            more += [
                f"{'Then' if more else 'Or'}, when the change also fixes "
                f"{' or '.join(self.unnamed)}, which the round did not name: name "
                f"that too, and a fresh checker judges every file anew (`{whole}`, "
                "less what it does not fix)."
            ]
        return [head, *(f"- {why}" for why in self.why), then.format(**said), *more]

    def _first(self) -> list[str]:
        return [f"But first: {block}." for block in self.blocks]

    def refusal(self, commands: Commands, *, here: bool = True) -> RunStateError:
        head, *more = self.lines(commands, here=here)
        named = f"{commands.key}: refused — fix check round {self.round.number}"
        return RunStateError("\n".join([f"{named} ({self.round.commits()}) {head}", *more]))


def review_of(key: str, ticket: Ticket) -> EvidenceTarget | None:
    """What the review `ticket` holds is a review of, or None when the fix check and the limit
    do not apply to it: they do to the phase review, the lens review and the debug review,
    never to a spec review or to a reviewer step fr checks no return of."""
    from fr.run.evidence.target import target_named

    terms = ticket.terms
    evidence = terms.get("evidence", [])
    if "reviewer" not in evidence:
        return None
    head, _, rest = key.partition("/")
    phase = int(rest.partition("/")[0]) if head == "phase" else None
    target = target_named(terms.get("emits", []), evidence, phase)
    return None if target is None or target.scope == "spec" else target


def classify(
    root: Path, state: RunState, key: str, attempt: Attempt, env: Mapping[str, str]
) -> Standing:
    """The one state of the pending round of `attempt`. In this order: a change that is no
    named finding's voids it, whoever else answered; then one a checker calls unrelated in
    words fr cannot match holds it, until that checker corrects them; then only whole answers
    are held against each other; and an answer that may have been given and cannot be read is
    said to be so before one that is there and wrong. A checker's warning stands until its own
    valid answer (spec 2026-12-batch-review-unrelated R3, `_decided`)."""
    from fr.run.code_tree import changed_between, has_commit, merges_between
    from fr.run.evidence.review import send_back
    from fr.run.telemetry import parse_timestamp

    ticket = attempt.ticket
    assert ticket is not None and ticket.pending_round is not None
    target = review_of(key, ticket)
    assert target is not None
    round_ = Round.of(ticket.pending_round)
    views = views_of(attempt, env)
    read = read_round(views, state, key, attempt, round_, target)
    if not read.claims:
        return _none(round_, read.refused, read.unread)
    try:
        code, own = changed_between(root, round_.start, round_.end)
        merges = merges_between(root, round_.start, round_.end)
    except GitUnavailableError as e:
        if has_commit(root, round_.start) and has_commit(root, round_.end):
            raise RunStateError(
                f"{key}: fix check round {round_.number} ({round_.commits()}) cannot be read: git "
                f"gave no answer ({e})"
            ) from e
        why = "this repository no longer holds its commits (the branch was rewritten, and git "
        return Standing("unreadable", round_, (), (f"{why}pruned them)",), gone=True)
    changed = Changed(tuple(code), tuple(own))
    returned = read_returned(
        views, state, key, parse_timestamp(attempt.dispatched), rounds_of(attempt), target
    )
    findings = returned.findings.values() if returned else ()
    broken = returned.broken if returned else ()
    blocks = tuple(send_back(state, b) for b in broken if b.about(round_.start, round_.end))
    judged = [d for c in read.claims if (d := _decided(c, round_, changed)) is not None]
    if not judged:
        return _none(round_, read.refused, read.unread)
    void = [(a, f"{a}: {why}") for a, _b, (v, _u, _m), newer in judged for why in (*v, *newer) if v]
    unclear = [
        (a, f"{a}: {why}")
        for a, _b, (_v, u, malformed), newer in judged
        if u
        for why in (*u, *malformed, *newer)
    ]
    if merges:
        named = ", ".join(m[:12] for m in merges)
        why = f"it holds merge commit(s) {named}: a merge brings in code no finding names"
        void += [(a, why) for a, *_ in judged]
    raised = tuple((f.id, f.scope) for f in findings if f.check and f.check.opened == round_.opened)
    if void:
        # What a checker calls unrelated is that one's to correct, not a wider round's.
        warned = bool(unclear) or any(_strays(b, changed, v) for _a, b, (v, _u, _m), _n in judged)
        unnamed = [
            f.id
            for f in findings
            if f.id not in round_.findings and (f.check is None or f.check.tree != round_.tree)
        ]
        return Standing(
            "void", round_, _once(w for _a, w in void), _once(a for a, _w in void),
            raised=raised, unnamed=() if merges or warned else tuple(sorted(unnamed)),
            blocks=blocks,
        )  # fmt: skip
    if unclear:
        return Standing(
            "unclear", round_, _once(w for _a, w in unclear), _once(a for a, _w in unclear),
            raised=raised, blocks=blocks,
        )  # fmt: skip
    whole = [(a, b.block) for a, b, (_v, _u, malformed), _n in judged if not malformed and b.block]
    if len({block.said(changed) for _a, block in whole}) > 1:
        agents = tuple(a for a, _b in whole)
        return Standing("differing", round_, agents=agents, raised=raised, blocks=blocks)
    if whole:
        agent, block = whole[0]
        said = block.answers()
        return Standing("answered", round_, (), (agent,), said, raised, blocks=blocks)
    wrong = [(a, f"{a}: {why}") for a, _b, (_v, _u, whys), _n in judged for why in whys]
    whys = _once(w for _a, w in wrong)
    if read.unread:
        return Standing("unreadable", round_, whys, read.unread, blocks=blocks)
    return Standing("malformed", round_, whys, _once(a for a, _w in wrong), blocks=blocks)


def _once(items: Iterable[str]) -> tuple[str, ...]:
    return tuple(dict.fromkeys(items))


def _none(round_: Round, refused: tuple[str, ...], unread: tuple[str, ...]) -> Standing:
    """No answer decides the round: none was given, or none that fr can read."""
    if unread:
        return Standing("unreadable", round_, refused, unread)
    return Standing("unanswered", round_, refused)


Said = tuple[list[str], list[str], list[str]]


def _strays(answer: Answer, changed: Changed, void: list[str]) -> bool:
    """Whether `answer` voids the round by calling a changed path unrelated, and not only by
    forgetting to give one to a finding."""
    return bool(void and answer.block and changed.stray(answer.block.unrelated))


def _decided(
    claim: Claim, round_: Round, changed: Changed
) -> tuple[str, Answer, Said, list[str]] | None:
    """`(agent, answer, (void, unclear, malformed), newer)`: the answer of `claim` that decides
    the round, what it amounts to, and what is wrong with each answer it gave after it. Its
    newest warning, unless a valid answer came after it (R3); else its newest answer about the
    round, as before any warning. None: no answer of its decides."""
    newer: list[str] = []
    for answer in claim.answers:
        said = void, unclear, malformed = amounts_to(answer, round_, changed)
        if unclear or _strays(answer, changed, void):
            return claim.agent, answer, said, newer
        if not void and not malformed:
            break
        newer += [f"its newer answer does not take that back: {w}" for w in (*void, *malformed)]
    if claim.newest is None:
        return None
    return claim.agent, claim.newest, amounts_to(claim.newest, round_, changed), []


def taken_back(root: Path, ticket: Ticket, tree: str, head: str) -> bool:
    """Whether the change the pending round of `ticket` covers was undone: the code is the
    checked commit's again, or was at a commit since the round and is not the round's now."""
    from fr.run.code_tree import code_tree, commits_after

    pending = ticket.pending_round
    if pending is None or pending.results["tree"] in (tree, ticket.checked_tree):
        return False  # none, over this very code, or over code that was checked before
    if tree == ticket.checked_tree:
        return True
    try:
        since = commits_after(root, pending.results["to"], head)
        return any(code_tree(root, commit) == ticket.checked_tree for commit in since)
    except GitUnavailableError:
        return False


def closed(ticket: Ticket, standing: Standing, *, back: bool) -> Ticket:
    """`ticket` (unsealed) with its pending round closed as the round's rule says; unchanged
    when the round does not count. `back`: its change was taken back, so its answers stand and
    the checked commit does not move."""
    if not standing.rule.counts:
        return ticket
    number = str(standing.round.number)
    if standing.state == "answered":
        event: Literal["fix-checked", "fix-unread"] = "fix-checked"
        results = {"round": number, "checker": standing.agents[0], "answers": standing.answers}
        if back:
            results["taken_back"] = "yes"
    else:
        event = "fix-unread"
        results = {"round": number, "tree": standing.round.tree, "why": standing.state}
    if standing.raised:
        results["raised"] = ",".join(f"{fid}:{scope}" for fid, scope in standing.raised)
    change = Transition(event=event, predecessor=ticket.revision, results=results)
    return ticket.model_copy(update={"transitions": (*ticket.transitions, change)})

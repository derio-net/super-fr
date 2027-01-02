"""How far each workstream of an initiative is, and what proves it (spec
2027-01-batch-roadmap-lifecycle R1-R3, R6-R8). Pure, and it imports nothing of
`fr.triage.roadmap` at run time.

`merged_work` is the one reading of what the merged pull requests of an issue prove: a post-merge
gate still owed, labels that cannot be told, a pass that counts, or that nothing was asked for.
Roadmap's completion (R8) and the stages read it, so they cannot disagree. Merged is never
Verified without a pass that counts, and what was not read is never read as none.

`workstreams` gives each initiative its `Lifecycle`: every workstream at its stage (`STAGES`, the
one table of them) with what the stage rests on, and the main stage (`main_stage`, R3).
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

from fr.epic.links import components, delivery
from fr.epic.ready import OfflineIssues
from fr.gates import POST_MERGE_GATES
from fr.issue_relations import QualifiedIssue
from fr.labels import (
    FR_AWAITING_LIVE,
    GATE_PREFIX,
    gate_held,
    held_gates,
    malformed_holds,
    passed_gates,
)
from fr.triage.batch import PrIndex, batch_repo, pr_gate_labels
from fr.triage.model import Batch, Facts, Issue, PullRequest, issue_key
from fr.triage.stage import derive_stage

if TYPE_CHECKING:
    from fr.triage.charts import RepoCharts
    from fr.triage.roadmap import Initiative, Member

PASSES_SCHEMA = 27
"""The facts schema from which the merged pull requests with a gate or a pass label are listed
in full: below it a pull request missing from those lists proves no absence of a gate."""

MergedKind = Literal["owed", "unrecorded", "passed", "unasked", "none"]


@dataclass(frozen=True)
class MergedWork:
    """What the merged pull requests of one issue prove (R2): a post-merge gate still `owed`,
    labels that cannot be told (`unrecorded`), a pass that counts and nothing held (`passed`),
    no post-merge check asked for (`unasked`), or no merged pull request on record (`none`)."""

    kind: MergedKind
    prs: tuple[PullRequest, ...] = ()
    """The merged pull requests of the issue, by repo and number."""
    held: tuple[tuple[PullRequest, tuple[str, ...]], ...] = ()
    """Each of them that holds a post-merge gate, with the gates' labels."""
    unread: tuple[PullRequest, ...] = ()
    """Each of them whose gate labels cannot be told."""
    passed: tuple[str, ...] = ()
    """The post-merge gates a counted pass settled."""
    linked: bool = True
    """Whether the issue's own linked pull requests were collected: False for an issue the
    facts do not hold, whose batch's pull request alone is known."""

    @property
    def gates(self) -> tuple[str, ...]:
        """The labels of the gates still owed, each once, sorted."""
        return tuple(sorted({g for _, held in self.held for g in held}))


def _owed(labels: list[str]) -> tuple[str, ...]:
    """The gates *labels* hold, by label: each unpassed instance, then each malformed hold of
    a post-merge gate, which only relabelling releases."""
    bad = sorted(n for n, gate in malformed_holds(labels).items() if gate in POST_MERGE_GATES)
    return (*sorted(GATE_PREFIX + g for g in held_gates(labels)), *bad)


def _labels(pr: PullRequest, facts: Facts, index: PrIndex) -> list[str] | None:
    """*pr*'s gate labels (`pr_gate_labels`); None also where its own labels were never read
    and its absence from the gate-labelled lists proves nothing: facts older than
    `PASSES_SCHEMA`, or a repo collect did not read (no such list was read for it)."""
    labels = pr_gate_labels(pr, facts, index.listed)
    if (
        labels == []
        and pr.labels is None
        and (
            facts.schema_ < PASSES_SCHEMA
            or pr.repo.lower() not in {repo.lower() for repo in facts.collected}
        )
    ):
        return None
    return labels


def merged_work(
    issue: Issue | QualifiedIssue,
    facts: Facts,
    batches: Iterable[Batch],
    index: PrIndex | None = None,
) -> MergedWork:
    """What the merged pull requests of *issue* prove: its linked ones and the one of each of
    *batches* that lists it (`batch_pr`), each once. Any held gate is owed; else any pull
    request whose labels cannot be told leaves it unrecorded; else a counted pass is a pass;
    else nothing was asked for. An issue the facts do not hold (a `QualifiedIssue`) has its
    linked pull requests unread: a hold is owed, anything else not recorded. *index*: one
    `PrIndex` over *facts*, for a reader that asks about many issues."""
    index = index or PrIndex(facts)
    found: dict[tuple[str, int], PullRequest] = {}
    linked = isinstance(issue, Issue)
    key = issue.key if isinstance(issue, Issue) else issue_key(issue.repo, issue.number)
    for pr in issue.prs if isinstance(issue, Issue) else ():
        if pr.state == "MERGED":
            found.setdefault((pr.repo.lower(), pr.number), pr)
    for batch in batches:
        if key in batch.ids and (batch_repo(batch, facts) or "").lower() == issue.repo.lower():
            got = index.batch_pr(batch)
            if got is not None and got.state == "MERGED":
                found.setdefault((got.repo.lower(), got.number), got)
    if not found:
        return MergedWork("none", linked=linked)
    prs = tuple(pr for _, pr in sorted(found.items()))
    held: list[tuple[PullRequest, tuple[str, ...]]] = []
    unread: list[PullRequest] = []
    passed: set[str] = set()
    for pr in prs:
        labels = _labels(pr, facts, index)
        if labels is None:
            unread.append(pr)
        elif gate_held(labels):
            held.append((pr, _owed(labels)))
        else:
            passed |= passed_gates(labels)
    kind: MergedKind = (
        "owed" if held
        else "unrecorded" if unread or not linked
        else "passed" if passed
        else "unasked"
    )  # fmt: skip
    return MergedWork(kind, prs, tuple(held), tuple(unread), tuple(sorted(passed)), linked)


# ------------------------------------------------------------------------------ stages

StageId = Literal[
    "exploring", "planned", "building", "in-review", "merged", "verified", "closed", "unknown"
]
Phase = Literal["not-started", "under-way", "finished", "unknown"]
MergedWhy = Literal["owed", "walk", "open", "unasked", "unrecorded"]


@dataclass(frozen=True)
class Stage:
    id: StageId
    name: str
    phase: Phase
    """Where it stands in R3's order: not started, under way, finished or unknown. Merged is
    under way while something is still owed (`MERGED`)."""
    settles: int = 0
    """Among the finished: the one that decides when every workstream is finished is the
    lowest (Merged, then Closed, then Verified)."""


STAGES: tuple[Stage, ...] = (
    Stage("exploring", "Exploring", "not-started"),
    Stage("planned", "Planned", "not-started"),
    Stage("building", "Building", "under-way"),
    Stage("in-review", "In review", "under-way"),
    Stage("merged", "Merged", "finished", 0),
    Stage("verified", "Verified", "finished", 2),
    Stage("closed", "Closed", "finished", 1),
    Stage("unknown", "Unknown", "unknown"),
)
"""The one table of stages, in the order a page shows them: the six stages, then Closed and
Unknown, which are no stage and say so (R1)."""

STAGE: dict[StageId, Stage] = {s.id: s for s in STAGES}
ORDER: dict[StageId, int] = {s.id: n for n, s in enumerate(STAGES)}

MERGED: dict[MergedWhy, tuple[bool, str]] = {
    "owed": (True, "a post-merge gate is still owed"),
    "walk": (True, "it awaits its live walk"),
    "open": (True, "its issue is still open"),
    "unasked": (False, "no post-merge check was asked for"),
    "unrecorded": (False, "whether a post-merge check was asked for is not recorded"),
}
"""What merged work waits for (R2), each with whether it is still under way (R3)."""


def stage_phase(stage: StageId, merged: MergedWhy | None = None) -> Phase:
    """Where *stage* stands in R3's order; Merged is under way while *merged* still owes."""
    if stage == "merged" and merged is not None and MERGED[merged][0]:
        return "under-way"
    return STAGE[stage].phase


@dataclass(frozen=True)
class Workstream:
    """One issue of an initiative, or one sub-feature of it with no issue (R1)."""

    key: str
    """Its issue's key, or the sub-feature's id."""
    issue: QualifiedIssue | None
    stage: StageId
    phase: Phase
    note: str = ""
    """What the stage rests on when it is not plain: what Merged waits for, why it is Closed
    or Unknown, that a draft's delivery was not read, which card it takes its stage from."""
    merged: MergedWhy | None = None
    parked: bool = False
    card: str | None = None
    """The anchor of its own card, for an epic that has one (R6)."""


def at(
    key: str,
    issue: QualifiedIssue | None,
    stage: StageId,
    note: str = "",
    merged: MergedWhy | None = None,
    parked: bool = False,
) -> Workstream:
    """A workstream at *stage*, its phase read from the table (`stage_phase`)."""
    return Workstream(key, issue, stage, stage_phase(stage, merged), note, merged, parked)


@dataclass(frozen=True)
class Lifecycle:
    """How far one initiative is: its workstreams, whether its list of them was read in full,
    and its main stage (R3) with the step of R3 that decided it."""

    stage: StageId
    phase: Phase
    workstreams: tuple[Workstream, ...]
    complete: bool

    @property
    def unknown(self) -> int:
        """How many workstreams are of unknown stage."""
        return sum(w.stage == "unknown" for w in self.workstreams)

    def breakdown(self) -> tuple[tuple[StageId, int], ...]:
        """How many workstreams are at each stage, in the order of the stages; none left out
        but a zero."""
        held = [w.stage for w in self.workstreams]
        return tuple((s.id, held.count(s.id)) for s in STAGES if s.id in held)


def main_stage(
    streams: Sequence[Workstream], *, complete: bool, chart_closed: bool
) -> tuple[StageId, Phase]:
    """R3, in order: the least advanced workstream under way; else the earlier of Exploring
    and Planned; else Unknown, when one is unknown or the list was not read in full; else,
    all finished, Merged before Closed before Verified. An empty list read in full is
    Exploring, or Closed when its chart is recorded closed."""
    for phase in ("under-way", "not-started"):
        held = [w.stage for w in streams if w.phase == phase]
        if held:
            return min(held, key=ORDER.__getitem__), phase
    if not complete or any(w.phase == "unknown" for w in streams):
        return "unknown", "unknown"
    if not streams:
        return ("closed", "finished") if chart_closed else ("exploring", "not-started")
    return min((w.stage for w in streams), key=lambda s: STAGE[s].settles), "finished"


def pr_ref(pr: PullRequest, repo: str) -> str:
    """*pr* as a page names it beside an issue of *repo*: `#<n>`, or `<owner/repo>#<n>` from
    another repo."""
    return f"#{pr.number}" if pr.repo.lower() == repo.lower() else f"{pr.repo}#{pr.number}"


def owed_note(work: MergedWork, repo: str) -> str:
    """The gates *work* still owes, by the pull request that holds each."""
    return "; ".join(
        f"{', '.join(gates)} {'is' if len(gates) == 1 else 'are'} still owed ({pr_ref(pr, repo)})"
        for pr, gates in work.held
    )


def reads_merged(issue: Issue) -> bool:
    """Whether the open *issue* reads Merged: awaiting its live walk, or a pull request of it
    merged (`Issue.stage`)."""
    return FR_AWAITING_LIVE.name in issue.labels or issue.stage == "merged"


def closed_stream(key: str, issue: QualifiedIssue, work: MergedWork, parked: bool) -> Workstream:
    """A closed issue at what its merged work proves (R2): the one rule, for a member and for
    an issue a link names that no card holds."""
    repo = issue.repo
    if work.kind == "none":
        note = (
            "closed, and no merged pull request of it is on record"
            if work.linked
            else "closed; its pull requests were not collected, so whether merged work of it "
            "exists is not known"
        )
        return at(key, issue, "closed", note, parked=parked)
    if work.kind == "passed":
        note = f"{', '.join(GATE_PREFIX + g for g in work.passed)} passed"
        return at(key, issue, "verified", note, parked=parked)
    if work.kind == "owed":
        note = owed_note(work, repo)
    elif work.kind == "unrecorded":
        said: list[str] = []
        if work.unread:
            said.append(f"the gate labels of {', '.join(pr_ref(p, repo) for p in work.unread)} "
                       "cannot be told")  # fmt: skip
        if not work.linked:
            said.append("its linked pull requests were not collected")
        note = f"{MERGED['unrecorded'][1]}: {'; '.join(said)}"
    else:
        note = MERGED["unasked"][1]
    why: MergedWhy = work.kind
    return at(key, issue, "merged", note, why, parked)


def _open(key: str, issue: Issue, parked: bool, work: MergedWork | None) -> Workstream:
    """An open issue at its derived stage (`Issue.stage`), the label `fr:awaiting-live` first;
    Merged names any gate its merged *work* still owes (R2)."""
    q = QualifiedIssue(issue.repo, issue.number)
    owed = f"; {owed_note(work, issue.repo)}" if work is not None and work.kind == "owed" else ""
    if FR_AWAITING_LIVE.name in issue.labels:
        return at(key, q, "merged", MERGED["walk"][1] + owed, "walk", parked)
    stage = derive_stage(issue.model_copy(update={"state": "open"}), issue.prs)
    if stage == "merged":
        return at(key, q, "merged", MERGED["open"][1] + owed, "open", parked)
    if stage == "pr-ready":
        return at(key, q, "in-review", parked=parked)
    if stage in ("blocked", "backlog"):
        return at(key, q, "planned", parked=parked)
    drafts = [p for p in issue.prs if p.state == "OPEN" and p.is_draft]
    if any(p.cursor is not None and p.cursor.kind == "deliver-done" for p in drafts):
        note = "its draft's run has delivered"
        return at(key, q, "in-review", note, parked=parked)
    note = ""
    if any(p.cursor_read in ("unread", "no-clone") for p in drafts):
        note = "its pull request is a draft, and whether its run delivered was not read"
    return at(key, q, "building", note, parked=parked)


def _unissued(sid: str, ini: Initiative, charts: Mapping[str, RepoCharts]) -> Workstream:
    """A sub-feature with no issue (R1): Closed when its chart is recorded closed or an
    archived spec delivered it (`fr.epic.ready.delivered`, the rule its links use), Unknown
    when its chart or the specs that could have delivered it cannot be read, else Exploring.
    *charts* are keyed by lower-case repo, as `ChartRef` names it."""
    if ini.chart_closed:
        return at(sid, None, "closed", "its chart is recorded closed")
    read = charts.get(ini.chart[0]) if ini.chart is not None else None
    chart = read.charts.charts.get(ini.chart[1]) if read and read.charts and ini.chart else None
    if read is None or read.charts is None or ini.chart is None or chart is None:
        note = "its chart was not read, so whether a spec delivered it is not known"
        return at(sid, None, "unknown", note)
    sub = chart.child(sid)
    if sub is None:
        note = f"chart {ini.chart[1]} has no {sid}"
        return at(sid, None, "unknown", note)
    specs = read.charts.specs_of(ini.chart[1])
    state, cause = delivery(sub, specs, OfflineIssues(), read.charts.unread_specs)
    if state == "satisfied":
        names = ", ".join(sorted(s.path.name for s in specs if s.sub_feature == sid and s.archived))
        return at(sid, None, "closed", f"delivered by archived spec {names}")
    if state == "unknown":
        return at(sid, None, "unknown", cause)
    return at(sid, None, "exploring")


def workstreams(
    found: Sequence[Initiative], facts: Facts, charts: Mapping[str, RepoCharts]
) -> dict[str, Lifecycle]:
    """The lifecycle of each initiative `roadmap.initiatives` built (*found*, over the same
    *facts* and *charts*), by anchor: its members, then its sub-features with no issue, each
    at its stage; a member that is another initiative's own issue at that one's main stage,
    and Unknown in a loop of them. A closed member, and an open one that reads Merged, is read
    through `Initiative.merged`, the merged work the card's completion read."""
    issues = {QualifiedIssue(i.repo, i.number): i for i in facts.issues}
    by_repo = {repo.lower(): read for repo, read in charts.items()}
    cards = {ini.issue: ini.anchor for ini in found if ini.issue is not None}
    by_anchor = {ini.anchor: ini for ini in found}
    nested = {
        ini.anchor: [(cards[m.issue], m.key) for m in ini.members if m.issue in cards]
        for ini in found
    }
    part_of: dict[str, set[str]] = {}
    done: dict[str, Lifecycle] = {}

    def stream(ini: Initiative, m: Member, merged: Mapping[str, MergedWork]) -> Workstream:
        if m.issue is not None and (card := cards.get(m.issue)) is not None:
            # R7: a nested card is parked as its own card is, whatever its issue is judged
            parked = by_anchor[card].parking is not None
            if card in part_of[ini.anchor]:
                note = "its card and this one are part of a loop of epics"
                return at(m.key, m.issue, "unknown", note, parked=parked)
            inner = done[card]
            return Workstream(
                m.key, m.issue, inner.stage, inner.phase, "the main stage of its own card",
                parked=parked, card=card,
            )  # fmt: skip
        if m.state == "unknown" or m.issue is None:
            note = m.why or "its state is not known"
            return at(m.key, m.issue, "unknown", note, parked=m.parked)
        if m.state == "closed":
            return closed_stream(m.key, m.issue, merged[m.key], m.parked)
        issue = issues.get(m.issue)
        if issue is None:
            note = "its pull requests and labels were not collected"
            return at(m.key, m.issue, "unknown", note, parked=m.parked)
        return _open(m.key, issue, m.parked, merged.get(m.key))

    # A nested card is built before the cards that nest it (`components` lists each component
    # after every one it reaches); the cards of one component nest each other in a loop.
    for part in components(nested):
        for anchor in part:
            part_of[anchor] = part
        for anchor in sorted(part):
            ini = by_anchor[anchor]
            merged = dict(ini.merged)
            streams = [stream(ini, m, merged) for m in ini.members]
            streams += [_unissued(sid, ini, by_repo) for sid in ini.unissued]
            stage, phase = main_stage(
                streams, complete=ini.listed_in_full, chart_closed=ini.chart_closed
            )
            done[anchor] = Lifecycle(stage, phase, tuple(streams), ini.listed_in_full)
    return {ini.anchor: done[ini.anchor] for ini in found}

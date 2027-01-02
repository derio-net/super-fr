"""Initiatives: one per epic, chart or group, whatever names it (spec
2027-01-batch-roadmap-priority R2, R4, R5, R10-R12, R14). Pure.

Ranked entries, published indexes and the charts that were read are joined by
`fr.triage.epics.EpicRelationships.resolve`, the one function that decides what an entry, a slug or
an issue belongs to. Each initiative carries what its card shows: its entries best first, its
members with their states, the sub-features with no issue, its progress, what is unknown and
why, its parking, the initiatives it shares issues with and the epic it is part of. Nothing is
completed without evidence, and nothing unread reads as none.
"""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Literal, cast

from fr.epic.links import components
from fr.issue_relations import QualifiedIssue
from fr.triage.batch import PrIndex
from fr.triage.charts import RepoCharts
from fr.triage.check import recorded_reason
from fr.triage.components import unique_id
from fr.triage.epics import ChartRef, EpicRelationships
from fr.triage.lifecycle import MergedWork, merged_work, reads_merged
from fr.triage.model import Batch, Facts, Feature, Issue, Judgements, RelatedState, issue_key

Progress = Literal["open", "awaiting-design", "unknown", "completed"]
Source = Literal["epic", "chart", "group"]

NOT_COLLECTED = "not collected"
NO_STATE = "the forge did not give its state"


@dataclass(frozen=True)
class Member:
    key: str
    """Its judgement key, or `owner/repo#n` when the key would name another repo's issue."""
    issue: QualifiedIssue | None
    state: RelatedState
    why: str = ""
    """Why its state is unknown."""
    parked: bool = False
    """Judged `kind: parked`."""


@dataclass(frozen=True)
class Parking:
    reasons: tuple[tuple[Feature, str], ...]
    """Each entry that carries `parked`, with its reason."""
    issues: tuple[Member, ...]
    """The open issues, every one judged parked, when that parks it; else empty."""

    @property
    def by(self) -> Literal["reason", "issues", "both"]:
        if self.reasons and self.issues:
            return "both"
        return "reason" if self.reasons else "issues"


@dataclass(frozen=True)
class Named:
    key: str
    """Its judgement key, or `owner/repo#n` when the key would name another repo's issue."""
    issue: QualifiedIssue


@dataclass(frozen=True)
class Shared:
    anchor: str
    """The other initiative's anchor."""
    issues: tuple[Named, ...]


@dataclass(frozen=True)
class Initiative:
    entries: tuple[Feature, ...]
    """Its ranked entries, best (lowest) rank first."""
    title: str
    """The best entry's, else the chart's, else the issue's ("" when withheld)."""
    anchor: str
    """Its card's stable address."""
    alias: str | None
    """`initiative-<repo>-<number>`, a second address of an epic whose anchor is a chart's
    slug: what other pages link to, since a chart file alone may give the slug (R4)."""
    sources: frozenset[Source]
    issue: QualifiedIssue | None
    """The epic's own issue."""
    key: str | None
    """That issue's `EpicRelationships.key`: what the card calls it and looks it up by."""
    epic_state: RelatedState | None
    chart: ChartRef | None
    chart_closed: bool
    chart_read_at: str | None
    """The commit date of the chart branch its chart was read at."""
    members: tuple[Member, ...]
    listed_in_full: bool
    """Whether `members` is the whole list (a group's ids, a chart's sub-features, a native
    child list read in full)."""
    unissued: tuple[str, ...]
    """The sub-features its index or chart lists with no issue."""
    progress: Progress
    unknown: tuple[str, ...]
    """What is unknown and why; empty unless `progress` is unknown."""
    parking: Parking | None
    shares: tuple[Shared, ...] = ()
    part_of: tuple[Named, ...] = ()
    """The epics the forge lists it as a child of."""
    problems: tuple[str, ...] = ()
    """Why a name that fits more than one thing, or a chart and an index that disagree, joined
    nothing."""
    notes: tuple[str, ...] = ()
    """What the card says that leaves its progress as it is: the chart branch of a published
    epic that was not read while an issue keeps it open, or a chart its index names that is
    not there."""
    merged: tuple[tuple[str, MergedWork], ...] = ()
    """What the merged work of each closed member, each open one that reads Merged
    (`lifecycle.reads_merged`) and the epic's own issue, closed or open, proves
    (`lifecycle.merged_work`), by its key (spec 2027-01-batch-roadmap-lifecycle R2, R8)."""
    waits_on: tuple[str, ...] = ()
    """The anchors of its nested cards (members that are another initiative's own issue)
    that are not completed: what keeps it open beside its own evidence (R8)."""

    @property
    def rank(self) -> int | None:
        return self.entries[0].rank if self.entries else None

    @property
    def owed(self) -> tuple[tuple[str, MergedWork], ...]:
        """The closed members whose merged work still holds a post-merge gate (R8)."""
        return tuple((key, work) for key, work in self.merged if work.kind == "owed")


@dataclass
class _Draft:
    issue: QualifiedIssue | None = None
    chart: ChartRef | None = None
    first: int = -1
    """The position in the ranking of its first entry; -1 with none."""
    entries: list[Feature] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)
    named: set[Source] = field(default_factory=set)
    """What the entries name it as."""

    def add(self, chart: ChartRef | None, problems: Iterable[str]) -> None:
        self.chart = self.chart or chart
        self.problems += [p for p in problems if p not in self.problems]


@dataclass(frozen=True)
class _Built:
    members: tuple[Member, ...]
    listed_in_full: bool
    epic_state: RelatedState | None
    unissued: tuple[str, ...]
    unknown: tuple[str, ...]
    notes: tuple[str, ...]


Key = tuple[str, object]


class _Builder:
    def __init__(
        self, facts: Facts, judgements: Judgements, charts: Mapping[str, RepoCharts]
    ) -> None:
        self.facts = facts
        self.judgements = judgements
        self.rel = EpicRelationships(facts, charts, judgements.features)
        self.issues: dict[QualifiedIssue, Issue] = {
            QualifiedIssue(i.repo, i.number): i for i in facts.issues
        }
        self.batches: dict[str, list[Batch]] = defaultdict(list)
        for batch in judgements.batches:
            for key in batch.ids:
                self.batches[key].append(batch)
        self._merged: dict[QualifiedIssue, MergedWork] = {}
        self.index = PrIndex(facts)

    def merged(self, issue: QualifiedIssue) -> MergedWork:
        """`merged_work` of *issue*, read once: an issue outside the issue list is
        known by its batches alone, its linked pull requests unread."""
        if issue not in self._merged:
            batches = self.batches.get(issue_key(issue.repo, issue.number), ())
            found = self.issues.get(issue) or issue
            self._merged[issue] = merged_work(found, self.facts, batches, self.index)
        return self._merged[issue]

    def drafts(self) -> dict[Key, _Draft]:
        rel = self.rel
        drafts: dict[Key, _Draft] = {}

        def at(key: Key, issue: QualifiedIssue | None = None) -> _Draft:
            return drafts.setdefault(key, _Draft(issue=issue))

        for ref in sorted(self.facts.epics):
            epic = QualifiedIssue.parse(ref)
            if epic.repo in rel.visible:
                at(("issue", epic), epic).add(*rel.issue_chart(epic))
        for repo, read in sorted(rel.charts.items()):
            slugs = {*read.charts.charts, *read.charts.unread} if read.charts else set()
            for slug in sorted(slugs):
                chart = (repo, slug)
                issue, problems = rel.chart_issue(chart)
                key: Key = ("issue", issue) if issue is not None else ("chart", chart)
                at(key, issue).add(chart, problems)
        for n, feature in enumerate(self.judgements.features):
            r = rel.resolve(feature)
            if r.issue is not None:
                key = ("issue", r.issue)
            elif r.chart is not None:
                key = ("chart", r.chart)
            else:
                key = ("entry", n)
            draft = at(key, r.issue)
            draft.add(r.chart, r.problems)
            draft.first = n if draft.first < 0 else draft.first
            draft.entries.append(feature)
            if feature.source != "ids":
                draft.named.add(feature.source)
        return drafts

    def member(self, issue: QualifiedIssue, native: RelatedState | None = None) -> Member:
        key = self.rel.key(issue)
        judged = self.judgements.issues.get(key)
        parked = judged is not None and judged.kind == "parked"
        if native is not None:
            why = self.because(NO_STATE, key) if native == "unknown" else ""
            return Member(key, issue, native, why, parked)
        found = self.issues.get(issue)
        if found is not None:
            return Member(key, issue, found.state, "", parked)
        why = NOT_COLLECTED if issue.repo in self.rel.visible else "its repo was not collected"
        return Member(key, issue, "unknown", self.because(why, key), parked)

    def because(self, said: str, key: str) -> str:
        """*said* of issue *key*, with the reason the facts record for not reading it."""
        reason = recorded_reason(key, self.facts)
        return said if reason is None else f"{said}: {reason}"

    def group(self, ids: list[str]) -> list[Member]:
        out = []
        for key in dict.fromkeys(ids):
            issue = self.rel.identity(key)
            if issue is None:
                why = self.rel.repo(key.partition("#")[0])[1] or f"{key} is no issue"
                out.append(Member(key, None, "unknown", why))
            else:
                out.append(self.member(issue))
        return out

    def listed(self, draft: _Draft) -> tuple[list[QualifiedIssue], list[str], list[str], list[str]]:
        """The issues and the unissued sub-features its index and chart list; what of them is
        unknown (a row that names no issue, a chart that cannot be parsed, a chart with no
        issue that is not there or whose branch was not read, a chart an entry names that is
        not there); and a note that leaves progress as it is (a chart that is not there, beside
        a published index). `build` weighs a branch not read beside an epic's issue."""
        issues, unissued, unknown = self.rel.listed(draft.issue, draft.chart)
        notes: list[str] = []
        if draft.chart is not None and (missing := self.rel.missing(draft.chart)) is not None:
            what, why = missing
            if what == "none" and draft.issue is not None and "chart" not in draft.named:
                notes.append(why)
            elif what != "branch" or draft.issue is None:
                unknown.append(why)
        return issues, unissued, unknown, notes

    def build(self, draft: _Draft) -> _Built:
        rel = self.rel
        unknown = list(draft.problems)
        members: list[Member] = []
        listed_in_full = False
        epic_state: RelatedState | None = None
        issues, unissued, listed_unknown, notes = self.listed(draft)
        unknown += listed_unknown
        if draft.issue is not None:
            issue = draft.issue
            native = rel.parents.get(str(issue))
            found = self.issues.get(issue)
            epic_state = native.state if native else found.state if found else "unknown"
            if epic_state == "unknown":
                key = rel.key(issue)
                unknown.append(self.because(f"the state of {key} was not collected", key))
            children = {
                QualifiedIssue.parse(c): s for c, s in (native.children if native else {}).items()
            }
            listed_in_full = (
                native is not None
                and native.complete
                and all(c.repo in rel.visible for c in children)
            )
            if not listed_in_full:
                read = "was not read" if native is None else "was not read in full"
                unknown.append(f"the child list of {rel.key(issue)} {read}")
            members = [self.member(c, children.get(c)) for c in sorted({*children, *issues})]
        elif draft.chart is not None:
            if not draft.problems and rel.chart(draft.chart) is not None:
                listed_in_full = True
                members = [self.member(i) for i in issues]
        elif draft.entries and not draft.named:
            listed_in_full = True
            members = self.group(draft.entries[0].ids)
        unknown += [f"{m.key}: {m.why}" for m in members if m.state == "unknown"]
        if draft.issue is not None and draft.chart is not None:
            missing = rel.missing(draft.chart)
            if missing is not None and missing[0] == "branch":
                # Only the chart could still say whether all of it is delivered, or whether
                # an open epic has anything in it yet.
                done = epic_state == "closed" and all(m.state == "closed" for m in members)
                bare = epic_state == "open" and not members and not unissued
                (unknown if done or bare else notes).append(missing[1])
        return _Built(
            tuple(members), listed_in_full, epic_state, tuple(unissued),
            tuple(dict.fromkeys(unknown)), tuple(notes),
        )  # fmt: skip


def _progress(
    draft: _Draft, built: _Built, closed: bool, owed: bool, unknown: Sequence[str]
) -> Progress:
    """R12: completed only on evidence, and never while merged work of it, or a nested card,
    is not done (*owed*, spec 2027-01-batch-roadmap-lifecycle R8); unknown with anything
    *unknown*; R11: awaiting design, an open epic or chart with nothing in it yet."""
    if unknown:
        return "unknown"
    members = built.members
    if (
        not owed
        and (draft.issue is not None or draft.chart is not None or members)
        and all(m.state == "closed" for m in members)
        and (not built.unissued or closed)
        and (draft.issue is None or built.epic_state == "closed")
        and (draft.issue is not None or draft.chart is None or closed)
    ):
        return "completed"
    if (
        not members
        and not built.unissued
        and (draft.issue is not None or draft.chart is not None)
        and (built.epic_state == "open" if draft.issue is not None else not closed)
    ):
        return "awaiting-design"
    return "open"


def _parking(entries: tuple[Feature, ...], built: _Built) -> Parking | None:
    """R10: an entry's reason, or every open issue judged parked with nothing unknown and no
    sub-feature without an issue. The epic's own issue is no member, so it never parks it."""
    reasons = tuple((e, e.parked) for e in entries if e.parked is not None)
    opened = tuple(m for m in built.members if m.state == "open")
    derived = bool(opened) and all(m.parked for m in opened)
    by_issues = opened if derived and not built.unknown and not built.unissued else ()
    return Parking(reasons, by_issues) if reasons or by_issues else None


def _completion(
    made: Sequence[tuple[object, object, _Draft, _Built, dict[str, object]]],
) -> None:
    """Each card's progress (R8, R12), its nested cards decided first: a member that is another
    initiative's own issue keeps it open while that card is not completed, and unknown while
    that card is of unknown progress; the cards of a loop of such epics, and whatever nests
    them, are of unknown progress. One pass in the order of the component walk."""
    pos_of = {d.issue: pos for pos, (_, _, d, _, _) in enumerate(made) if d.issue is not None}
    nests = {
        pos: [(pos_of[m.issue], m.key) for m in built.members if m.issue in pos_of]
        for pos, (_, _, _, built, _) in enumerate(made)
    }
    progress: dict[int, Progress] = {}
    for part in components(nests):
        loop = [str(made[p][4]["key"]) for p in sorted(part)
                if len(part) > 1 or any(o == p for o, _ in nests[p])]  # fmt: skip
        for pos in part:
            _, _, draft, built, card = made[pos]
            unknown = list(built.unknown)
            if loop:
                unknown.append(f"the epics {', '.join(loop)} nest each other in a loop")
            waits: list[str] = []
            for other, key in nests[pos]:
                if other in part:
                    continue
                if progress[other] == "unknown":
                    title = made[other][4]["title"]
                    unknown.append(f"{key}: its own card, {title}, is of unknown progress")
                elif progress[other] != "completed":
                    waits.append(str(made[other][4]["anchor"]))
            merged = cast("tuple[tuple[str, MergedWork], ...]", card["merged"])
            owed = any(work.kind == "owed" for _, work in merged) or bool(waits)
            closed = bool(card["chart_closed"])
            progress[pos] = _progress(draft, built, closed, owed, unknown)
            card["progress"] = progress[pos]
            card["unknown"] = tuple(dict.fromkeys(unknown))
            card["waits_on"] = tuple(dict.fromkeys(waits))


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def _anchor_bases(draft: _Draft, title: str, rel: EpicRelationships) -> tuple[str, str | None]:
    """The anchor, `initiative-<repo>-<slug>`, else `-<number>`, else the title's, and the
    alias, the `-<number>` beside a slug; `<repo>` is the repo's name, or `<owner>-<name>`
    when two scope repos share the name."""

    def repo_part(repo: str) -> str:
        owner, _, name = repo.partition("/")
        return _slug(name if len(rel.repos.get(name, ())) == 1 else f"{owner}-{name}")

    number = (
        f"initiative-{repo_part(draft.issue.repo)}-{draft.issue.number}"
        if draft.issue is not None
        else None
    )
    if draft.chart is not None and (not draft.problems or draft.issue is None):
        slug = _slug(draft.chart[1]) or "untitled"  # a chart file may have any name
        return f"initiative-{repo_part(draft.chart[0])}-{slug}", number
    return number or f"initiative-{_slug(title) or 'untitled'}", None


def _identity(draft: _Draft) -> str:
    """What ends the order of two initiatives that tie on rank and title: a chart, before it
    is published and after, then an issue, then the entry's place in the ranking."""
    if draft.chart is not None:
        return f"c {draft.chart[0]} {draft.chart[1]}"
    if draft.issue is not None:
        return f"i {draft.issue}"
    return f"e {draft.first:09d}"


def initiatives(
    facts: Facts, judgements: Judgements, charts: Mapping[str, RepoCharts]
) -> list[Initiative]:
    """Every initiative, ranked ones by rank then title, then unranked ones by title; each
    anchor made unique in that order. *charts* are `fr.triage.charts.read_charts`'."""
    builder = _Builder(facts, judgements, charts)
    rel = builder.rel
    made: list[
        tuple[tuple[int, int, str, str], tuple[str, str | None], _Draft, _Built, dict[str, object]]
    ] = []
    for draft in builder.drafts().values():
        entries = tuple(sorted(draft.entries, key=lambda e: (e.rank, e.title)))
        chart = rel.chart(draft.chart) if draft.chart is not None else None
        read = rel.charts.get(draft.chart[0]) if draft.chart is not None else None
        closed = bool(draft.chart and read and read.charts and draft.chart[1] in read.charts.closed)
        found = builder.issues.get(draft.issue) if draft.issue is not None else None
        title = (
            entries[0].title if entries
            else chart.epic.title if chart is not None and chart.epic.title
            else found.title if found is not None
            else str(draft.issue) if draft.issue is not None
            else f"{draft.chart[0]}:{draft.chart[1]}" if draft.chart is not None
            else ""
        )  # fmt: skip
        built = builder.build(draft)
        merged = tuple(
            (m.key, builder.merged(m.issue))
            for m in built.members
            if m.issue is not None
            and (
                m.state == "closed"
                or (m.state == "open"
                    and (found_m := builder.issues.get(m.issue)) is not None
                    and reads_merged(found_m))
            )
        )  # fmt: skip
        if draft.issue is not None and built.epic_state in ("closed", "open"):
            merged += ((rel.key(draft.issue), builder.merged(draft.issue)),)
        sources: set[Source] = set(draft.named)
        if draft.issue is not None:
            sources.add("epic")
        if draft.chart is not None:
            sources.add("chart")
        card: dict[str, object] = {
            "entries": entries,
            "title": title,
            "sources": frozenset(sources or {"group"}),
            "issue": draft.issue,
            "key": rel.key(draft.issue) if draft.issue is not None else None,
            "epic_state": built.epic_state,
            "chart": draft.chart,
            "chart_closed": closed,
            "chart_read_at": read.committed_at if read is not None and chart is not None else None,
            "members": built.members,
            "listed_in_full": built.listed_in_full,
            "unissued": built.unissued,
            "parking": _parking(entries, built),
            "problems": tuple(draft.problems),
            "notes": built.notes,
            "merged": merged,
        }
        order = (
            (0, entries[0].rank, title, _identity(draft))
            if entries
            else (1, 0, title, _identity(draft))
        )
        made.append((order, _anchor_bases(draft, title, rel), draft, built, card))
    made.sort(key=lambda m: m[0])
    used: set[str] = set()
    holders: dict[QualifiedIssue, list[int]] = defaultdict(list)
    for pos, (_, (base, _), draft, built, card) in enumerate(made):
        card["anchor"] = unique_id(base, used)
        own = {m.issue for m in built.members if m.issue is not None}
        for issue in own | ({draft.issue} if draft.issue else set()):
            holders[issue].append(pos)
    for _, (_, alias), _, _, card in made:
        card["alias"] = unique_id(alias, used) if alias is not None else None
    _completion(made)

    def named(issue: QualifiedIssue) -> Named:
        return Named(rel.key(issue), issue)

    shared: dict[int, dict[int, list[Named]]] = defaultdict(lambda: defaultdict(list))
    for issue in sorted(i for i, held in holders.items() if len(held) > 1):
        for pos in holders[issue]:
            for other in holders[issue]:
                if other != pos:
                    shared[pos][other].append(named(issue))
    parents_of: dict[str, list[str]] = defaultdict(list)
    for parent, native in rel.parents.items():
        for child in native.children:
            parents_of[child].append(parent)
    out = []
    for pos, (_, _, draft, _, card) in enumerate(made):
        card["shares"] = tuple(
            Shared(str(made[other][4]["anchor"]), tuple(issues))
            for other, issues in sorted(shared[pos].items())
        )
        card["part_of"] = tuple(
            map(named, sorted(map(QualifiedIssue.parse, parents_of[str(draft.issue)])))
            if draft.issue
            else ()
        )
        out.append(Initiative(**card))  # type: ignore[arg-type]
    return out

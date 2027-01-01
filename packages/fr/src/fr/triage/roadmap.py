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
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Literal

from fr.issue_relations import QualifiedIssue
from fr.triage.charts import RepoCharts
from fr.triage.epics import ChartRef, EpicRelationships
from fr.triage.model import Facts, Feature, Issue, Judgements, RelatedState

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
class Shared:
    anchor: str
    """The other initiative's anchor."""
    keys: tuple[str, ...]


@dataclass(frozen=True)
class Initiative:
    entries: tuple[Feature, ...]
    """Its ranked entries, best (lowest) rank first."""
    title: str
    """The best entry's, else the chart's, else the issue's ("" when withheld)."""
    anchor: str
    sources: frozenset[Source]
    issue: QualifiedIssue | None
    """The epic's own issue."""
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
    part_of: tuple[QualifiedIssue, ...] = ()
    """The epics the forge lists it as a child of."""
    problems: tuple[str, ...] = ()
    """Why a name that fits more than one thing, or a chart and an index that disagree, joined
    nothing."""

    @property
    def rank(self) -> int | None:
        return self.entries[0].rank if self.entries else None


@dataclass
class _Draft:
    issue: QualifiedIssue | None = None
    chart: ChartRef | None = None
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
            draft.entries.append(feature)
            if feature.source != "ids":
                draft.named.add(feature.source)
        return drafts

    def member(self, issue: QualifiedIssue, native: RelatedState | None = None) -> Member:
        key = self.rel.key(issue)
        judged = self.judgements.issues.get(key)
        parked = judged is not None and judged.kind == "parked"
        if native is not None:
            return Member(key, issue, native, NO_STATE if native == "unknown" else "", parked)
        found = self.issues.get(issue)
        if found is not None:
            return Member(key, issue, found.state, "", parked)
        why = NOT_COLLECTED if issue.repo in self.rel.visible else "its repo was not collected"
        return Member(key, issue, "unknown", why, parked)

    def group(self, ids: list[str]) -> list[Member]:
        out = []
        for key in ids:
            issue = self.rel.identity(key)
            if issue is None:
                why = self.rel.repo(key.partition("#")[0])[1] or f"{key} is no issue"
                out.append(Member(key, None, "unknown", why))
            else:
                out.append(self.member(issue))
        return out

    def listed(self, draft: _Draft) -> tuple[list[QualifiedIssue], list[str], list[str]]:
        """The issues and the unissued sub-features its index and chart list, and why a row
        names no issue or, for a chart with no issue, why its chart could not be read."""
        issues, unissued, unknown = self.rel.listed(draft.issue, draft.chart)
        if draft.issue is None and draft.chart is not None and self.rel.chart(draft.chart) is None:
            repo, slug = draft.chart
            read = self.rel.charts.get(repo)
            if read is None:
                unknown.append(f"the charts of {repo} were not read")
            elif read.charts is None:
                unknown.append(f"the charts of {repo} were not read: {read.unread}")
            elif slug in read.charts.unread:
                unknown.append(f"chart {slug} cannot be read: {read.charts.unread[slug]}")
            else:
                unknown.append(f"there is no chart {slug} in {repo}")
        return issues, unissued, unknown

    def build(self, draft: _Draft) -> _Built:
        rel = self.rel
        unknown = list(draft.problems)
        members: list[Member] = []
        listed_in_full = False
        epic_state: RelatedState | None = None
        issues, unissued, chart_unknown = self.listed(draft)
        if draft.issue is not None:
            issue = draft.issue
            native = rel.parents.get(str(issue))
            found = self.issues.get(issue)
            epic_state = native.state if native else found.state if found else "unknown"
            if epic_state == "unknown":
                unknown.append(f"the state of {rel.key(issue)} was not collected")
            children = list(native.children) if native else []
            if (
                native is not None
                and native.complete
                and all(QualifiedIssue.parse(c).repo in rel.visible for c in children)
            ):
                listed_in_full = True
                members = [
                    self.member(QualifiedIssue.parse(c), native.children[c])
                    for c in sorted(children, key=QualifiedIssue.parse)
                ]
            else:
                read = "was not read" if native is None else "was not read in full"
                unknown.append(f"the child list of {rel.key(issue)} {read}")
                members = [self.member(i) for i in issues]
        elif draft.chart is not None:
            if not draft.problems and not chart_unknown:
                listed_in_full = True
                members = [self.member(i) for i in issues]
            unknown += chart_unknown
        elif draft.entries and not draft.named:
            listed_in_full = True
            members = self.group(draft.entries[0].ids)
        unknown += [f"{m.key}: {m.why}" for m in members if m.state == "unknown"]
        return _Built(
            tuple(members), listed_in_full, epic_state, tuple(unissued),
            tuple(dict.fromkeys(unknown)),
        )  # fmt: skip


def _progress(draft: _Draft, built: _Built, closed: bool) -> Progress:
    """R12: completed only on evidence; R11: awaiting design, an open epic or chart with
    nothing in it yet."""
    if built.unknown:
        return "unknown"
    members = built.members
    if (
        (draft.issue is not None or draft.chart is not None or members)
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


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def _anchor_base(draft: _Draft, title: str) -> str:
    if draft.chart is not None and not draft.problems:
        repo, slug = draft.chart
        return f"initiative-{_slug(repo.split('/', 1)[1])}-{slug}"
    if draft.issue is not None:
        return f"initiative-{_slug(draft.issue.repo.split('/', 1)[1])}-{draft.issue.number}"
    if draft.chart is not None:
        repo, slug = draft.chart
        return f"initiative-{_slug(repo.split('/', 1)[1])}-{slug}"
    return f"initiative-{_slug(title) or 'untitled'}"


def initiatives(
    facts: Facts, judgements: Judgements, charts: Mapping[str, RepoCharts]
) -> list[Initiative]:
    """Every initiative, ranked ones by rank then title, then unranked ones by title; each
    anchor made unique in that order. *charts* are `fr.triage.charts.read_charts`'."""
    builder = _Builder(facts, judgements, charts)
    rel = builder.rel
    made: list[tuple[tuple[int, int, str, str], _Draft, _Built, dict[str, object]]] = []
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
            "epic_state": built.epic_state,
            "chart": draft.chart,
            "chart_closed": closed,
            "chart_read_at": read.committed_at if read is not None and chart is not None else None,
            "members": built.members,
            "listed_in_full": built.listed_in_full,
            "unissued": built.unissued,
            "progress": _progress(draft, built, closed),
            "unknown": built.unknown,
            "parking": _parking(entries, built),
            "problems": tuple(draft.problems),
        }
        order = (0, entries[0].rank, title) if entries else (1, 0, title)
        made.append(((*order, _anchor_base(draft, title)), draft, built, card))
    made.sort(key=lambda m: m[0])
    seen: dict[str, int] = defaultdict(int)
    holders: dict[QualifiedIssue, list[str]] = defaultdict(list)
    for (*_, base), draft, built, card in made:
        seen[base] += 1
        card["anchor"] = anchor = base if seen[base] == 1 else f"{base}-{seen[base]}"
        own = {m.issue for m in built.members if m.issue is not None}
        for issue in own | ({draft.issue} if draft.issue else set()):
            holders[issue].append(anchor)
    out = []
    for _, draft, _built, card in made:
        shared: dict[str, list[str]] = defaultdict(list)
        for issue, anchors in sorted(holders.items()):
            if card["anchor"] in anchors:
                for other in anchors:
                    if other != card["anchor"]:
                        shared[other].append(rel.key(issue))
        card["shares"] = tuple(Shared(a, tuple(keys)) for a, keys in sorted(shared.items()))
        card["part_of"] = tuple(
            sorted(
                QualifiedIssue.parse(p)
                for p, native in rel.parents.items()
                if draft.issue is not None and str(draft.issue) in native.children
            )
        )
        out.append(Initiative(**card))  # type: ignore[arg-type]
    return out

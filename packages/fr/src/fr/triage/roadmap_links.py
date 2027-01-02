"""What each initiative waits on and what waits on it (spec 2027-01-batch-roadmap-lifecycle
R9-R14, R17). Pure.

The links of the charts are `fr.epic.links`', the one rule for a link: every link of every chart
that was read, closed ones included, with the state and the cause `view` gives over one
`ReadOnce` of the facts' issue states per repo (`fr.triage.epics.FactStates`), in the group
`group` puts it. For an epic whose chart was not read, the rows of its published index stand
in: a target the index gives an issue for is judged by `fr.epic.links.delivery`, the rule a
chart's target is judged by, and any other prerequisite is unknown, saying which. A chart that
was read wins over its index, so no link is shown twice. Nothing here words a state or its
cause a second time.

An end is keyed as the workstream it is (`fr.triage.lifecycle`): its issue, else its chart and
sub-feature; a row from a whole chart is keyed by the chart, and a target the page cannot place
by its link. It belongs to the initiative of its chart, else of the epic whose index lists it,
else of a group that holds its issue; every card it is a workstream of lists the link too. Each
link row on a dependent's card has an id unique on the page; the first is the link's address.

Downstream impact (R12) is a walk over one graph built once for the page, from any set of
workstreams: over the confirmed links that are not satisfied, to dependents that are not
finished, each visited once, so a cycle ends it; what is reached only through a link of unknown
state is kept apart. It recurses nowhere, and a walk takes each link at most twice.
"""

from __future__ import annotations

import re
from collections import deque
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import TYPE_CHECKING, Literal

from fr.epic.links import SUGGESTION, ReadOnce, delivery, group, view
from fr.epic.model import SubFeature
from fr.issue_relations import QualifiedIssue
from fr.triage.components import unique_id
from fr.triage.epics import EpicRelationships, FactStates, issue_ref

if TYPE_CHECKING:
    from fr.epic.links import Charts
    from fr.epic.links import End as ChartEnd
    from fr.epic.ready import IssueStates
    from fr.triage.charts import RepoCharts
    from fr.triage.lifecycle import Lifecycle, Workstream
    from fr.triage.model import EpicIndex, EpicLink, Facts
    from fr.triage.roadmap import Initiative

Group = Literal["waits", "suggested", "overview", "related"]
Declared = Literal["row", "needs", "index", "index-needs"]

STATE_ORDER: Mapping[str | None, int] = MappingProxyType(
    {"blocking": 0, "unknown": 1, "satisfied": 2}
)
"""The order a card lists prerequisites in: blocking, then unknown, then satisfied (R9)."""

UNDISCLOSED = "the published index does not disclose its target, a chart with no issue"
NO_ISSUE = "has no issue in the published index, so whether it is delivered is not known"
INDEX_ONLY = "links from charts that are not published may be missing"
"""What a card whose links were read from its published index says (R13)."""

FILTER: tuple[tuple[str, str], ...] = (
    ("waiting", "waiting on a prerequisite"),
    ("unknown-prerequisite", "unknown prerequisite"),
    ("waited-on", "has others waiting"),
    ("suggested", "has a suggested link"),
)
"""The values of the dependency filter (R15), each an id and a name."""


@dataclass(frozen=True)
class End:
    """One end of a link, as the page places it."""

    key: str
    """The workstream it is (its issue, else `<repo>:<chart>#S<n>`), the chart for a row from
    a whole chart (`<repo>:<chart>`), or `?...` for a target the page cannot place."""
    label: str
    """What it is called where the link is declared: `<chart>#S<n>`, an issue, a chart."""
    issue: QualifiedIssue | None = None
    ref: str | None = None
    """Its issue's judgement key (`EpicRelationships.key`)."""
    owner: str | None = None
    """The anchor of the initiative it belongs to; `None`: it belongs to none."""
    stream: Workstream | None = None
    """Its workstream, when it is one on the page."""
    cards: tuple[str, ...] = ()
    """Every card that lists it: its owner's, then each it is a workstream of."""


@dataclass(frozen=True)
class Dep:
    """One link as Roadmap shows it (R9-R11, R14)."""

    id: str
    """Its address: the id of its row on its dependent's first card, unique on the page."""
    link: str
    """Its id where it is declared: `<chart>#L<n>`, `<chart>#S<n>><S<m>>`, or the index's."""
    group: Group
    state: str | None
    """`satisfied`, `blocking` or `unknown` for a prerequisite, `proposed` for a suggestion,
    `None` for an overview or related work."""
    cause: str
    """What the state rests on, in the words of the rule that judged it."""
    dependent: End
    """The end that needs the other (the row's From); for an overview or related work, the
    chart that declares it."""
    prerequisite: End
    declared: Declared
    """A chart's row, its Needs column, a published index's row or its Needs."""
    where: str
    """The chart or the published index it was read from."""
    at: str | None = None
    """The commit date of the chart branch it was read at; `None` for an index."""
    reason: str | None = None
    decision: tuple[str, str | None] | None = None
    """The decision that confirmed it and its text (`None` when the chart holds no such id)."""
    owes: str = ""
    """For a satisfied prerequisite whose work still owes a post-merge gate: which."""


@dataclass(frozen=True)
class Reached:
    end: End
    direct: bool


@dataclass(frozen=True)
class Impact:
    """What waits on an initiative's unfinished work (R12): each unfinished workstream once,
    directly or not, and apart what waits only through a link of unknown state."""

    waiting: tuple[Reached, ...] = ()
    unknown: tuple[Reached, ...] = ()
    initiatives: tuple[str, ...] = ()
    """The anchors of the initiatives the waiting workstreams belong to, in page order."""

    @property
    def direct(self) -> int:
        return sum(r.direct for r in self.waiting)


@dataclass(frozen=True)
class Card:
    """What one card shows of its links (R9-R14)."""

    waits_on: tuple[tuple[str, Dep], ...] = ()
    """Each prerequisite of its workstreams with its row's id, blocking, unknown, satisfied."""
    suggested: tuple[tuple[str, Dep], ...] = ()
    """Each suggestion either way; the row's id on the dependent's side, else empty."""
    waiting: tuple[Dep, ...] = ()
    """Each prerequisite another card's workstream has in its work, in the same order."""
    overview: tuple[Dep, ...] = ()
    related: tuple[Dep, ...] = ()
    impact: Impact = Impact()
    index: str | None = None
    """The published index its links were read from, its chart not read."""
    unread: tuple[str, ...] = ()
    """Why its links were not read, neither from its chart nor from an index."""

    def values(self) -> list[str]:
        """Its values of the dependency filter (`FILTER`)."""
        states = {dep.state for _, dep in self.waits_on}
        held = {
            "waiting": "blocking" in states,
            "unknown-prerequisite": "unknown" in states,
            "waited-on": bool(self.impact.waiting),
            "suggested": bool(self.suggested),
        }
        return [v for v, _ in FILTER if held[v]]


@dataclass(frozen=True)
class Walk:
    waiting: dict[str, bool]
    """Each key reached through confirmed links that are not satisfied: whether directly."""
    unknown: dict[str, bool]
    """Each key reached only through a link of unknown state."""


class Graph:
    """The confirmed links that are not satisfied, each from its prerequisite to its
    dependent, built once for a page; `steps` counts the links the walks took."""

    def __init__(self, edges: Iterable[tuple[str, str, bool]], finished: Collection[str]) -> None:
        """*edges*: (prerequisite, dependent, whether it is known to block) for each link that
        is blocking or unknown; *finished*: the keys no count holds or walks through."""
        self._out: dict[str, list[tuple[str, bool]]] = {}
        for prerequisite, dependent, known in edges:
            self._out.setdefault(prerequisite, []).append((dependent, known))
        self._finished = frozenset(finished)
        self.steps = 0

    def walk(self, starts: Iterable[str]) -> Walk:
        """What waits on *starts*: every unfinished key reached, each once, never a start."""
        first = set(starts)
        waiting = self._reach(first, sorted(first), known=True)
        unknown = self._reach(first, [*sorted(first), *waiting], known=False)
        return Walk(waiting, unknown)

    def _reach(self, starts: set[str], seeds: Sequence[str], *, known: bool) -> dict[str, bool]:
        seen = set(seeds)
        found: dict[str, bool] = {}
        queue = deque(seeds)
        while queue:
            node = queue.popleft()
            for to, blocks in self._out.get(node, ()):
                self.steps += 1
                if (known and not blocks) or to in seen or to in self._finished:
                    continue
                seen.add(to)
                found[to] = node in starts
                queue.append(to)
        return found


@dataclass(frozen=True)
class Links:
    """Every link of the page, each card's part of them, and the graph impact walks."""

    deps: tuple[Dep, ...]
    cards: Mapping[str, Card]
    graph: Graph
    ends: Mapping[str, End]
    """Each end by key: every workstream, and every end a link names."""
    own: Mapping[str, tuple[str, ...]]
    """Each card's unfinished work by key: what its impact walks from."""


@dataclass
class _Parts:
    waits_on: list[tuple[str, Dep]] = field(default_factory=list)
    suggested: list[tuple[str, Dep]] = field(default_factory=list)
    waiting: list[Dep] = field(default_factory=list)
    overview: list[Dep] = field(default_factory=list)
    related: list[Dep] = field(default_factory=list)


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def stream_key(ini: Initiative, w: Workstream) -> str:
    """The key of workstream *w* of *ini*: its issue, else its chart's sub-feature."""
    if w.issue is not None:
        return str(w.issue)
    if ini.chart is not None:
        return f"{ini.chart[0]}:{ini.chart[1]}#{w.key}"
    return f"{ini.anchor}#{w.key}"


class _Builder:
    def __init__(
        self,
        found: Sequence[Initiative],
        facts: Facts,
        charts: Mapping[str, RepoCharts],
        lifecycles: Mapping[str, Lifecycle],
    ) -> None:
        self.rel = EpicRelationships(facts, charts)
        self.found = found
        self.order = {ini.anchor: n for n, ini in enumerate(found)}
        self.by_chart: dict[tuple[str, str], str] = {}
        self.by_epic: dict[QualifiedIssue, str] = {}
        self.holders: dict[str, list[str]] = {}
        self.ends: dict[str, End] = {}
        self.own: dict[str, list[str]] = {}
        self.unfinished: dict[str, list[str]] = {}
        self.used: set[str] = set()
        self.deps: list[Dep] = []
        streams: dict[str, Workstream] = {}
        labels: dict[str, str] = {}
        for ini in found:
            if ini.chart is not None:
                self.by_chart.setdefault(ini.chart, ini.anchor)
            if ini.issue is not None:
                self.by_epic.setdefault(ini.issue, ini.anchor)
            lc = lifecycles[ini.anchor]
            keys = []
            for w in lc.workstreams:
                key = stream_key(ini, w)
                keys.append(key)
                streams.setdefault(key, w)
                held = self.holders.setdefault(key, [])
                if ini.anchor not in held:
                    held.append(ini.anchor)
                chart = f"{ini.chart[1]}#{w.key}" if ini.chart is not None else w.key
                labels.setdefault(key, w.key if w.issue is not None else chart)
            self.own[ini.anchor] = keys
            self.unfinished[ini.anchor] = [
                k for k, w in zip(keys, lc.workstreams, strict=True) if w.phase != "finished"
            ]
            if ini.chart is not None and lc.phase != "finished":
                self.unfinished[ini.anchor].append(f"{ini.chart[0]}:{ini.chart[1]}")
        self.streams = streams
        for key, label in labels.items():
            self.ends[key] = self.end(key, label, streams[key].issue)

    def end(
        self, key: str, label: str, issue: QualifiedIssue | None = None, owner: str | None = None
    ) -> End:
        held = self.holders.get(key, [])
        owner = owner or (held[0] if held else None)
        cards = tuple(dict.fromkeys([*([owner] if owner else []), *held]))
        ref = self.rel.key(issue) if issue is not None else None
        found = End(key, label, issue, ref, owner, self.streams.get(key), cards)
        self.ends.setdefault(key, found)
        return found

    def add(
        self,
        base: str,
        group_: Group,
        state_cause: tuple[str | None, str],
        dependent: End,
        prerequisite: End,
        *,
        declared: Declared,
        where: str,
        at: str | None = None,
        reason: str | None = None,
        decision: tuple[str, str | None] | None = None,
    ) -> None:
        state, cause = state_cause
        stream = prerequisite.stream
        owes = (
            stream.note
            if state == "satisfied" and stream is not None and stream.merged == "owed"
            else ""
        )
        self.deps.append(
            Dep(
                unique_id(f"link-{_slug(base)}", self.used),
                base,
                group_,
                state,
                cause,
                dependent,
                prerequisite,
                declared,
                where,
                at,
                reason,
                decision,
                owes,
            )  # fmt: skip
        )

    # --- from the charts ------------------------------------------------------------------

    def chart_end(self, repo: str, charts: Charts, end: ChartEnd, place: str) -> End:
        if end.raw is not None:
            return self.end(f"?{place}", end.raw)
        if end.epic is None:  # a related issue
            issue = issue_ref(end.issue or "", repo)
            if issue is None:
                return self.end(f"?{place}", end.issue or "")
            return self.end(str(issue), self.rel.key(issue), issue)
        slug, sid = end.epic, end.child
        owner = self.by_chart.get((repo, slug))
        if sid is None:
            return self.end(f"{repo}:{slug}", f"chart {slug}", owner=owner)
        chart = charts.charts.get(slug)
        sub = chart.child(sid) if chart is not None else None
        issue = issue_ref(sub.issue, repo) if sub is not None and sub.issue else None
        key = str(issue) if issue is not None else f"{repo}:{slug}#{sid}"
        return self.end(key, f"{slug}#{sid}", issue, owner)

    def from_charts(self, charts: Mapping[str, RepoCharts]) -> None:
        for name, read in sorted(charts.items()):
            if read.charts is None:
                continue
            repo, parsed = name.lower(), read.charts
            shown = view(parsed, None, FactStates(self.rel, repo), closed=True)
            for n, s in enumerate(shown.links):
                link, row = s.link, s.link.row
                slug = link.source.epic or ""
                placed = group(link, slug)
                if placed in ("prerequisites", "within"):
                    kind: Group = "suggested" if s.state == SUGGESTION[0] else "waits"
                elif placed in ("overview", "related"):
                    kind = placed  # type: ignore[assignment]
                else:
                    continue
                place = f"{repo}:{link.id}:{n}"
                decision = None
                if row is not None and row.decision is not None:
                    said = parsed.charts[slug].epic.decisions
                    text = next((d.text for d in said if d.id == row.decision), None)
                    decision = (row.decision, text)
                self.add(
                    link.id, kind, (s.state, s.cause),
                    self.chart_end(repo, parsed, link.source, place),
                    self.chart_end(repo, parsed, link.target, place),
                    declared="needs" if link.origin == "needs" else "row",
                    where=f"chart {slug}", at=read.committed_at,
                    reason=row.why if row is not None else None, decision=decision,
                )  # fmt: skip

    # --- from the published indexes of epics whose chart was not read ----------------------

    def index_target(self, repo: str, link: EpicLink, place: str) -> End:
        epic = QualifiedIssue.parse(link.epic, repo=repo) if link.epic else None
        issue = QualifiedIssue.parse(link.issue, repo=repo) if link.issue else None
        if epic is None:
            if issue is not None:  # a related issue
                return self.end(str(issue), self.rel.key(issue), issue)
            return self.end(f"?{place}", "a chart the index does not disclose")
        owner = self.by_epic.get(epic)
        other = self.rel.facts.epics.get(str(epic))
        name = self.rel.key(epic)
        if link.child is None:
            key = f"{repo}:{other.slug}" if other is not None else str(epic)
            return self.end(key, f"epic {name}", None, owner)
        key = (
            str(issue) if issue is not None
            else f"{repo}:{other.slug}#{link.child}" if other is not None
            else f"{epic}/{link.child}"
        )  # fmt: skip
        return self.end(key, f"{link.child} of {name}", issue, owner)

    def from_index(self, ini: Initiative, index: EpicIndex) -> str:
        """The links *index*, the published index of *ini*, discloses; its name."""
        assert ini.issue is not None
        repo, slug, name = ini.issue.repo, index.slug, self.rel.key(ini.issue)
        where = f"the published index on {name}"
        port: IssueStates = ReadOnce(FactStates(self.rel, repo))
        rows = {r.id: r for r in index.sub_features}

        def sub(sid: str) -> End:
            row = rows.get(sid)
            issue = issue_ref(row.issue, repo) if row is not None and row.issue else None
            key = str(issue) if issue is not None else f"{repo}:{slug}#{sid}"
            return self.end(key, f"{slug}#{sid}", issue, ini.anchor)

        def judged(sid: str, issue: str | None, what: str) -> tuple[str | None, str]:
            if issue is None:
                return "unknown", f"{what} {NO_ISSUE}"
            return delivery(SubFeature(sid, "", issue, (), ""), (), port)

        for row in index.sub_features:
            for need in row.needs:
                needed = rows[need].issue  # the index is validated: each need is a row of it
                self.add(
                    f"{name} {row.id}>{need}", "waits", judged(need, needed, need),
                    sub(row.id), sub(need), declared="index-needs", where=where,
                )  # fmt: skip
        for n, link in enumerate(index.links):
            place = f"{repo}:{name}:{link.id}:{n}"
            source = (
                sub(link.from_) if link.from_ is not None
                else self.end(f"{repo}:{slug}", f"chart {slug}", owner=ini.anchor)
            )  # fmt: skip
            target = self.index_target(repo, link, place)
            kind: Group
            state: tuple[str | None, str]
            if link.kind in ("part-of", "related"):
                kind, state = ("overview" if link.kind == "part-of" else "related"), (None, "")
            elif not link.binding:
                kind, state = "suggested", SUGGESTION
            elif link.epic is None:
                kind, state = "waits", ("unknown", UNDISCLOSED)
            else:
                kind, state = "waits", judged(link.child or "", link.issue, target.label)
            self.add(
                f"{name} {link.id}", kind, state, source, target, declared="index", where=where
            )
        return name

    # --- the cards ------------------------------------------------------------------------

    def graph(self) -> Graph:
        expand = {
            f"{chart[0]}:{chart[1]}": self.own[anchor] for chart, anchor in self.by_chart.items()
        }
        edges = [
            (dep.prerequisite.key, dependent, dep.state == "blocking")
            for dep in self.deps
            if dep.group == "waits" and dep.state in ("blocking", "unknown")
            for dependent in expand.get(dep.dependent.key, [dep.dependent.key])
        ]
        finished = [k for k, w in self.streams.items() if w.phase == "finished"]
        return Graph(edges, finished)

    def impact(self, graph: Graph, anchor: str) -> Impact:
        starts = self.unfinished[anchor]
        if not starts:
            return Impact()
        walk = graph.walk(starts)

        def reached(found: dict[str, bool]) -> tuple[Reached, ...]:
            ends = [self.ends.get(k) or self.end(k, k) for k in found]
            ends.sort(key=lambda e: (self.order.get(e.owner or "", len(self.order)), e.key))
            return tuple(Reached(e, found[e.key]) for e in ends)

        waiting = reached(walk.waiting)
        owners = [r.end.owner for r in waiting if r.end.owner is not None]
        return Impact(waiting, reached(walk.unknown), tuple(dict.fromkeys(owners)))

    def cards(self, indexes: Mapping[str, str], graph: Graph) -> dict[str, Card]:
        parts = {ini.anchor: _Parts() for ini in self.found}
        for dep in self.deps:
            mine = dep.dependent.cards
            for n, anchor in enumerate(mine):
                row = dep.id if n == 0 else unique_id(dep.id, self.used)
                if dep.group == "waits":
                    parts[anchor].waits_on.append((row, dep))
                elif dep.group == "suggested":
                    parts[anchor].suggested.append((row, dep))
                elif dep.group == "overview":
                    parts[anchor].overview.append(dep)
                else:
                    parts[anchor].related.append(dep)
            for anchor in dep.prerequisite.cards:
                if anchor in mine:
                    continue
                if dep.group == "waits":
                    parts[anchor].waiting.append(dep)
                elif dep.group == "suggested":
                    parts[anchor].suggested.append(("", dep))
                elif dep.group == "related":
                    parts[anchor].related.append(dep)
        out = {}
        for ini in self.found:
            got = parts[ini.anchor]
            unread: tuple[str, ...] = ()
            if ini.anchor not in indexes:
                missing = (
                    self.rel.missing(ini.chart) if ini.chart is not None
                    else self.rel.missing((ini.issue.repo, "")) if ini.issue is not None
                    else None
                )  # fmt: skip
                if missing is not None and (ini.chart is not None or missing[0] == "branch"):
                    unread = (missing[1],)
            out[ini.anchor] = Card(
                tuple(sorted(got.waits_on, key=lambda r: STATE_ORDER[r[1].state])),
                tuple(got.suggested),
                tuple(sorted(got.waiting, key=lambda d: STATE_ORDER[d.state])),
                tuple(got.overview), tuple(got.related), self.impact(graph, ini.anchor),
                indexes.get(ini.anchor), unread,
            )  # fmt: skip
        return out


def dependencies(
    found: Sequence[Initiative],
    facts: Facts,
    charts: Mapping[str, RepoCharts],
    lifecycles: Mapping[str, Lifecycle],
) -> Links:
    """The links of the initiatives `roadmap.initiatives` built (*found*, over the same *facts*
    and *charts*), their workstreams at the stages of *lifecycles* (`lifecycle.workstreams`):
    every link once, each card's part of them, and its downstream impact."""
    builder = _Builder(found, facts, charts, lifecycles)
    builder.from_charts(charts)
    indexes: dict[str, str] = {}
    for ini in found:
        index = facts.epics.get(str(ini.issue)) if ini.issue is not None else None
        if index is None or (ini.chart is not None and builder.rel.chart(ini.chart) is not None):
            continue
        indexes[ini.anchor] = builder.from_index(ini, index)
    graph = builder.graph()
    cards = builder.cards(indexes, graph)
    return Links(
        tuple(builder.deps), MappingProxyType(cards), graph, MappingProxyType(builder.ends),
        MappingProxyType({a: tuple(k) for a, k in builder.unfinished.items()}),
    )  # fmt: skip

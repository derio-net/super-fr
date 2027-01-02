"""What each initiative waits on and what waits on it (spec 2027-01-batch-roadmap-lifecycle
R9-R14, R17). Pure.

The links of the charts are `fr.epic.links`', the one rule for a link: every link of every chart
that was read, closed ones included, with the state and the cause `view` gives over one
`ReadOnce` of the facts' issue states per repo (`fr.triage.epics.FactStates`), in the group
`group` puts it; a row binds or suggests as `Link.binding` says, whatever its state. For an epic
whose chart was not read, the rows of its published index stand in: a target is judged by
`fr.epic.links.prerequisite` when its chart was read, else by `fr.epic.links.delivery` over the
issue its own index or the row gives, and is unknown, saying which, when neither gives one. An
index is read only when no chart of its epic was read, so no link is shown twice. Nothing here
words a state or its cause a second time.

Every end is placed by one resolver (`_Builder.node`): a chart's child, a whole chart, an index
row or a bare issue is resolved through its chart when that was read, else through its epic's
own index, else to a key of its own, and gives the workstream keys it stands for (`End.keys`: a
whole chart, or a row whose From is no child, stands for the chart's own sub-features, as
`fr.epic.links.holds` says). A key is a workstream's issue, else `<repo>:<chart>#S<n>`: one
issue is one workstream, whoever names it, so the walk counts it once. An end belongs to the
card of the chart or index that names it, which gives its label and the card it links to; a
bare issue belongs to the epic it is, else to a card that holds it. Each card holds every key it
is a workstream of, names, or is the epic of, and an end is on every card that holds one of its
keys. A chart's overview and related rows stand on its own card, and related work on the card it
names too. Each link row on a dependent's card has an id unique on the page; the first is the
link's address.

Downstream impact (R12) is a walk over one graph built once for the page, from every key a card
holds: over the confirmed links that are not satisfied, to dependents that are not
finished, each visited once, so a cycle ends it; what is reached only through a link of unknown
state is kept apart. It recurses nowhere, and a walk takes each link at most twice. Whether a
link's work is finished is asked of the workstreams each card holds of its dependent: for that
card, a link of finished work holds none of its work and stands apart, with its evidence. A card
shows a link once for each side it is on: on its prerequisite side when the work of another card
still waits through it, unless it shows the link as unfinished already.
"""

from __future__ import annotations

import re
from collections import deque
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from types import MappingProxyType
from typing import TYPE_CHECKING, Literal

from fr.epic.links import SUGGESTION, ReadOnce, delivery, group, holds, prerequisite, view
from fr.epic.links import End as ChartEnd
from fr.epic.model import SubFeature
from fr.issue_relations import QualifiedIssue
from fr.labels import FR_AWAITING_LIVE
from fr.triage.batch import PrIndex
from fr.triage.components import unique_id
from fr.triage.epics import EpicRelationships, FactStates, issue_ref
from fr.triage.lifecycle import MERGED, closed_stream, merged_work, owed_note
from fr.triage.model import issue_key

if TYPE_CHECKING:
    from fr.epic.links import Chart
    from fr.epic.ready import IssueStates
    from fr.triage.charts import RepoCharts
    from fr.triage.lifecycle import Lifecycle, MergedWork, Workstream
    from fr.triage.model import Batch, EpicIndex, EpicLink, Facts, Issue
    from fr.triage.roadmap import Initiative

Group = Literal["waits", "suggested", "overview", "related"]
Declared = Literal["row", "needs", "index", "index-needs"]

STATE_ORDER: Mapping[str | None, int] = MappingProxyType(
    {"blocking": 0, "unknown": 1, "satisfied": 2, "proposed": 3}
)
"""The order a card lists prerequisites in: blocking, then unknown, then satisfied (R9)."""

UNDISCLOSED = "the published index does not disclose its target, a chart with no issue"
NO_ISSUE = "has no issue in the published index, so whether it is delivered is not known"
INDEX_ONLY = "links from charts that are not published may be missing"
"""What a card whose links were read from its published index says (R13)."""

INDEX_LINKS_SCHEMA = 28
"""The facts schema from which a published index's relationships are collected
(`EpicIndex.links`): below it they read as none, so a card read from an index knows nothing of
its links but the Needs of its sub-features."""

FILTER: tuple[tuple[str, str], ...] = (
    ("waiting", "waiting on a prerequisite"),
    ("unknown-prerequisite", "unknown prerequisite"),
    ("waited-on", "has other initiatives waiting"),
    ("suggested", "has a suggested link"),
)
"""The values of the dependency filter (R15), each an id and a name."""


@dataclass(frozen=True)
class End:
    """One end of a link, as the page places it."""

    key: str
    """What it is: a workstream key (its issue, else `<repo>:<chart>#S<n>`), a whole chart
    (`<repo>:<chart>`), or `?...` for a target the page cannot place."""
    label: str
    """What it is called where the link is declared: `<chart>#S<n>`, an issue, a chart."""
    keys: tuple[str, ...]
    """The workstream keys it stands for: its own, or, for a whole chart and for a row whose
    From is no child of its chart, the chart's own sub-features (`fr.epic.links.holds`)."""
    issue: QualifiedIssue | None = None
    ref: str | None = None
    """Its issue's judgement key (`EpicRelationships.key`)."""
    owner: str | None = None
    """The anchor of the initiative it belongs to; `None`: it belongs to none."""
    stream: Workstream | None = None
    """Its workstream, when it is one on the page."""
    cards: tuple[str, ...] = ()
    """Every card that holds it: its owner's, then each it is a workstream of."""


@dataclass(frozen=True)
class Dep:
    """One link as Roadmap shows it (R9-R11, R14)."""

    id: str
    """Its address: the id of its row on its dependent's first card, unique on the page."""
    link: str
    """Its id where it is declared: `<chart>#L<n>`, `<chart>#S<n>><S<m>>`, or the index's."""
    group: Group
    """`waits` for a link that binds, `suggested` for one that does not, whatever its state."""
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
    owes: tuple[str, ...] = ()
    """For a satisfied prerequisite, what its work still owes or does not record of its
    verification, from its lifecycle, a nested card's included (R11)."""


@dataclass(frozen=True)
class Reached:
    end: End
    direct: bool


@dataclass(frozen=True)
class Impact:
    """What waits on an initiative's unfinished work (R12): each unfinished workstream of
    another initiative once, directly or not, and apart what waits only through a link of
    unknown state; and how many of its own wait on others of its own."""

    waiting: tuple[Reached, ...] = ()
    unknown: tuple[Reached, ...] = ()
    initiatives: tuple[str, ...] = ()
    """The anchors of the initiatives the waiting workstreams belong to, each card of a shared
    one included, in page order."""
    own: int = 0
    """How many of its own unfinished workstreams wait on others of its own, through a link
    known to block."""
    own_unknown: int = 0
    """How many more of its own unfinished workstreams wait on others of its own only through
    links of unknown state."""

    @property
    def direct(self) -> int:
        return sum(r.direct for r in self.waiting)


@dataclass(frozen=True)
class Card:
    """What one card shows of its links (R9-R14)."""

    waits_on: tuple[tuple[str, Dep], ...] = ()
    """Each prerequisite of its workstreams that are not finished, with its row's id: blocking,
    unknown, satisfied."""
    suggested: tuple[tuple[str, Dep], ...] = ()
    """Each suggestion either way of unfinished work; the row's id on the dependent's side, else
    empty."""
    finished: tuple[tuple[str, Dep], ...] = ()
    """The links whose work, of the workstreams it holds of them, is finished: they hold none
    of its work, set no filter value, and keep their evidence."""
    waiting: tuple[Dep, ...] = ()
    """Each prerequisite an unfinished workstream of another card has in its work, in the same
    order."""
    overview: tuple[Dep, ...] = ()
    related: tuple[Dep, ...] = ()
    impact: Impact = Impact()
    index: str | None = None
    """The published index its links were read from, its chart not read."""
    unread: tuple[str, ...] = ()
    """Why its own links were not read, neither from its chart nor from an index."""
    ambiguous: tuple[str, ...] = ()
    """Why its chart is not joined to it although a chart that may be its own was read: its
    index is then not read, and its links stand on that chart's card."""
    elsewhere: tuple[str, ...] = ()
    """Every chart of the scope that was not read, a whole branch included, with why, but its
    own chart file, which `unread` says: any could hold a link of it (R13), so a claim that
    nothing is linked names them."""
    unknown: tuple[str, ...] = ()
    """Why no claim that nothing is linked can be made of it: its ranked entry identifies
    nothing, no epic, chart or member, or the relationships of the index its links are read
    from were not collected (`INDEX_LINKS_SCHEMA`) (R13)."""
    unidentified: tuple[str, ...] = ()
    """The members of its group that cannot be identified, with why: any could hold a link
    of it, so a claim that nothing is linked names them."""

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
        for prerequisite_, dependent, known in edges:
            self._out.setdefault(prerequisite_, []).append((dependent, known))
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
    """The confirmed links that are not satisfied, over workstream keys."""
    confirmed: tuple[tuple[str, str, Dep], ...]
    """Every confirmed link in every state as (prerequisite key, dependent key, link), each end
    expanded to the keys it stands for: what a cycle is looked for over."""
    ends: Mapping[str, End]
    """Each end by key: every workstream, and every end a link names."""
    starts: Mapping[str, tuple[str, ...]]
    """Each card's keys, its workstreams and the keys only a link names: what its impact walks
    from. A finished one starts a walk too, as a link from it may still be unknown."""
    unread: tuple[str, ...]
    """Every chart of the scope that was not read, with why."""
    ids: frozenset[str]
    """Every id a link row takes on the page."""


@dataclass
class _Parts:
    waits_on: list[tuple[str, Dep]] = field(default_factory=list)
    suggested: list[tuple[str, Dep]] = field(default_factory=list)
    finished: list[tuple[str, Dep]] = field(default_factory=list)
    waiting: list[Dep] = field(default_factory=list)
    overview: list[Dep] = field(default_factory=list)
    related: list[Dep] = field(default_factory=list)


@dataclass(frozen=True, eq=False)
class _Home:
    """Where an end's children are read: a chart that was read, else its epic's index, else
    nothing; the card that owns them, and the key of the whole."""

    repo: str
    base: str
    """The key of the whole: `<repo>:<chart>`, or the epic's issue with no chart, and with an
    index whose slug is not certain to mean one chart (`_Builder.index_home`)."""
    sep: str
    """What joins the base and a child in a key of its own: `#`, or `/` after an issue."""
    slug: str | None
    chart: Chart | None
    index: EpicIndex | None
    owner: str | None
    subs: Mapping[str, str | None]
    """Each child with what its Issue cell or index row says, in table order: read once."""

    def children(self) -> tuple[str, ...]:
        """Every child, as a row from no child holds them (`fr.epic.links.holds`)."""
        return tuple(self.subs)

    def child_issue(self, sid: str) -> str | None:
        """What the chart's Issue cell or the index's row says of *sid*; None when neither
        holds it or it has none."""
        return self.subs.get(sid)

    def has(self, sid: str) -> bool:
        return sid in self.subs


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def stream_key(ini: Initiative, w: Workstream) -> str:
    """The key of workstream *w* of *ini*: its issue, else its chart's sub-feature, else the
    sub-feature of its epic's issue (an index whose slug names no one chart), else of its
    card."""
    if w.issue is not None:
        return str(w.issue)
    if ini.chart is not None:
        return f"{ini.chart[0]}:{ini.chart[1]}#{w.key}"
    if ini.issue is not None:
        return f"{ini.issue}/{w.key}"
    return f"{ini.anchor}#{w.key}"


class _Builder:
    def __init__(
        self,
        found: Sequence[Initiative],
        facts: Facts,
        charts: Mapping[str, RepoCharts],
        lifecycles: Mapping[str, Lifecycle],
        batches: Iterable[Batch],
    ) -> None:
        self.rel = EpicRelationships(facts, charts)
        self.facts_issues: dict[QualifiedIssue, Issue] = {
            QualifiedIssue(i.repo, i.number): i for i in facts.issues
        }
        self.batches: dict[str, list[Batch]] = {}
        for batch in batches:
            for key in batch.ids:
                self.batches.setdefault(key, []).append(batch)
        self._merged: dict[QualifiedIssue, MergedWork] = {}
        self._prs: PrIndex | None = None
        self._below: dict[QualifiedIssue, tuple[str, tuple[QualifiedIssue, ...]]] = {}
        self.read = {repo.lower(): r.charts for repo, r in charts.items() if r.charts is not None}
        self.found = found
        self.lifecycles = lifecycles
        self.by_anchor = {ini.anchor: ini for ini in found}
        self.order = {ini.anchor: n for n, ini in enumerate(found)}
        self.by_chart: dict[tuple[str, str], str] = {}
        self.by_epic: dict[QualifiedIssue, str] = {}
        for ini in found:
            if ini.chart is not None:
                self.by_chart.setdefault(ini.chart, ini.anchor)
            if ini.issue is not None:
                self.by_epic.setdefault(ini.issue, ini.anchor)
        self.slug_index: dict[tuple[str, str], tuple[QualifiedIssue, EpicIndex] | None] = {}
        for ref, index in sorted(facts.epics.items()):
            epic = QualifiedIssue.parse(ref)
            place = (epic.repo, index.slug)
            self.slug_index[place] = None if place in self.slug_index else (epic, index)
        self.homes: dict[tuple[str, str | None, int, int], _Home] = {}
        self.wholes: dict[_Home, tuple[str, ...]] = {}
        self.named: dict[QualifiedIssue, list[tuple[str, str]]] = {}
        self.lister: dict[str, str] = {}
        """The card of the chart that lists each key, else of the epic whose index does."""
        self.holders: dict[str, list[str]] = {}
        self.streams: dict[str, Workstream] = {}
        self.owned: dict[str, dict[str, None]] = {ini.anchor: {} for ini in found}
        self.ends: dict[str, End] = {}
        self.namers: dict[str, dict[str, None]] = {}
        self.issue: dict[str, QualifiedIssue] = {}
        self.used: set[str] = set()
        self.deps: list[Dep] = []
        labels: dict[str, str] = {}
        for ini in found:
            for w in lifecycles[ini.anchor].workstreams:
                key = stream_key(ini, w)
                self.streams.setdefault(key, w)
                held = self.holders.setdefault(key, [])
                if ini.anchor not in held:
                    held.append(ini.anchor)
                named = f"{ini.chart[1]}#{w.key}" if ini.chart is not None else w.key
                labels.setdefault(key, w.key if w.issue is not None else named)
        for key, label in labels.items():
            self.end(key, label, self.streams[key].issue)
        # each child of a chart is held by the card that owns the chart, named by a link or not
        for repo, parsed in sorted(self.read.items()):
            for slug, chart in sorted(parsed.charts.items()):
                if chart.epic.issue and (i := issue_ref(chart.epic.issue, repo)) is not None:
                    self.named.setdefault(i, []).append((repo, slug))
                home = self.home_chart(repo, slug)
                if home.owner is not None:
                    for sid in home.children():
                        key, issue = self.sub_key(home, sid)
                        self.lister.setdefault(key, home.owner)
                        self.end(key, f"{slug}#{sid}", issue, home.owner)
        for ref, index in sorted(facts.epics.items()):
            epic = QualifiedIssue.parse(ref)
            anchor = self.by_epic.get(epic)
            if anchor is None:
                continue
            home = self.index_home(epic, index, anchor)
            for sid in home.children():
                self.lister.setdefault(self.sub_key(home, sid)[0], anchor)

    # --- the resolver -----------------------------------------------------------------------

    def home_chart(self, repo: str, slug: str) -> _Home:
        """Chart *slug* of *repo*: read, else through the one index that carries its slug."""
        chart = self.rel.chart((repo, slug))
        base = f"{repo}:{slug}"
        if chart is not None:
            return self.home(repo, base, "#", slug, chart, None, self.by_chart.get((repo, slug)))
        found = self.slug_index.get((repo, slug))
        owner = self.by_chart.get((repo, slug)) or (self.by_epic.get(found[0]) if found else None)
        if found is not None:
            return self.index_home(found[0], found[1], owner)
        return self.home(repo, base, "#", slug, None, None, owner)

    def home_epic(self, epic: QualifiedIssue) -> _Home:
        """Epic *epic*: through its chart when that was read, else its own index, else itself."""
        ref = self.rel.issue_chart(epic)[0]
        if ref is not None and self.rel.chart(ref) is not None:
            return self.home_chart(*ref)
        index = self.rel.facts.epics.get(str(epic))
        if index is not None:
            owner = self.by_epic.get(epic) or self.by_chart.get((epic.repo, index.slug))
            return self.index_home(epic, index, owner)
        return self.home(epic.repo, str(epic), "/", None, None, None, self.by_epic.get(epic))

    def index_home(self, epic: QualifiedIssue, index: EpicIndex, owner: str | None) -> _Home:
        """The published index of *epic*: its sub-features keyed by its slug when that is
        certain to mean one chart, else by the epic's issue: when another index carries the
        slug, or a chart of that slug was read that is not this epic's."""
        repo, slug = epic.repo, index.slug
        one = self.slug_index.get((repo, slug)) is not None and self.rel.chart((repo, slug)) is None
        base, sep = (f"{repo}:{slug}", "#") if one else (str(epic), "/")
        return self.home(repo, base, sep, slug, None, index, owner)

    def home(
        self,
        repo: str,
        base: str,
        sep: str,
        slug: str | None,
        chart: Chart | None,
        index: EpicIndex | None,
        owner: str | None,
    ) -> _Home:
        """One home, its children read once for the page."""
        place = (base, owner, id(chart), id(index))
        if place not in self.homes:
            if chart is not None:
                first: dict[str, SubFeature] = {}
                for sub in chart.epic.sub_features:  # the first of a repeated id, as `Chart.child`
                    first.setdefault(sub.id, sub)
                subs = {sid: first[sid].issue for sid in holds(chart, None) if sid in first}
            else:
                subs = {r.id: r.issue for r in index.sub_features} if index is not None else {}
            self.homes[place] = _Home(repo, base, sep, slug, chart, index, owner, subs)
        return self.homes[place]

    def sub_key(
        self, home: _Home, sid: str, hint: QualifiedIssue | None = None
    ) -> tuple[str, QualifiedIssue | None]:
        text = home.child_issue(sid)
        issue = issue_ref(text, home.repo) if text else hint
        return (str(issue) if issue is not None else f"{home.base}{home.sep}{sid}"), issue

    def owner_of(self, key: str) -> str | None:
        """The card a workstream *key* is shown with where no chart or index names it (a bare
        issue, a count): the epic it is, else the chart that lists it, else the epic whose index
        does, else a card it is a workstream of, else a card that names it."""
        issue = self.issue.get(key)
        held = self.holders.get(key)
        return (
            (self.by_epic.get(issue) if issue is not None else None)
            or self.lister.get(key)
            or (held[0] if held else None)
            or next(iter(self.namers.get(key, ())), None)
        )  # fmt: skip

    def end(
        self,
        key: str,
        label: str,
        issue: QualifiedIssue | None = None,
        namer: str | None = None,
        keys: tuple[str, ...] | None = None,
    ) -> End:
        """An end: *key* alone, or the whole that stands for *keys*, each already placed. It
        belongs to *namer*, the card of the chart or index that names it; with none (a bare
        issue) to `owner_of`. The cards it is on are settled once every link is read
        (`settle`): every card that holds one of its keys."""
        if keys is not None:
            return End(key, label, keys, owner=namer)
        if namer is not None:
            self.namers.setdefault(key, {})[namer] = None
        if issue is not None:
            self.issue.setdefault(key, issue)
        found = End(key, label, (key,), issue, self.ref(issue), namer, self.streams.get(key))
        self.ends.setdefault(key, found)
        return found

    def settle(self) -> None:
        """The cards that hold each workstream key: every card it is a workstream of, every card
        whose chart or index names it, and the epic it is; each of them holds it. Every end is
        on the cards of its keys, its own card first; a key alone is shown with `owner_of`."""
        held: dict[str, tuple[str, ...]] = {}
        for key in self.ends:
            if key.startswith("?"):
                held[key] = ()
                continue
            issue = self.issue.get(key)
            epic = self.by_epic.get(issue) if issue is not None else None
            cards = tuple(
                dict.fromkeys(
                    [*self.holders.get(key, []), *self.namers.get(key, {}),
                     *([epic] if epic else [])]
                )
            )  # fmt: skip
            for card in cards:
                self.owned[card][key] = None
            held[key] = cards

        def fix(end: End, owner: str | None) -> End:
            on = tuple(c for k in end.keys for c in held[k])
            return replace(
                end, owner=owner, cards=tuple(dict.fromkeys([*([owner] if owner else []), *on]))
            )

        def shown(key: str) -> str | None:
            """The card a key alone is shown with: `owner_of`, when that card holds it."""
            owner = self.owner_of(key)
            on = held.get(key, ())
            return owner if owner in on else next(iter(on), None)

        def own(end: End) -> str | None:
            named = end.owner is not None or end.key.startswith("?")
            return end.owner if named else shown(end.key)

        self.ends = {k: fix(e, shown(k)) for k, e in self.ends.items()}
        self.deps = [
            replace(d, dependent=fix(d.dependent, own(d.dependent)),
                    prerequisite=fix(d.prerequisite, own(d.prerequisite)))
            for d in self.deps
        ]  # fmt: skip

    def ref(self, issue: QualifiedIssue | None) -> str | None:
        return self.rel.key(issue) if issue is not None else None

    def node(
        self,
        home: _Home,
        sid: str | None,
        label: str,
        *,
        source: bool = False,
        hint: QualifiedIssue | None = None,
    ) -> End:
        """The end *sid* of *home* names: a child, or, for none and for a From that names no
        child, the whole, which stands for every child (`fr.epic.links.holds`)."""
        if sid is not None and (home.has(sid) or not source):
            key, issue = self.sub_key(home, sid, hint)
            return self.end(key, label, issue, home.owner)
        if home not in self.wholes:
            self.wholes[home] = tuple(
                self.end(k, f"{home.slug}#{s}", i, home.owner).key
                for s in home.children()
                for k, i in (self.sub_key(home, s),)
            )
        keys = self.wholes[home]
        if not keys:
            return self.end(home.base, label, None, home.owner)
        whole = home.base if sid is None else f"{home.base}{home.sep}{sid}"
        return self.end(whole, label, namer=home.owner, keys=keys)

    def issue_end(self, issue: QualifiedIssue) -> End:
        return self.end(str(issue), self.rel.key(issue), issue)

    def nowhere(self, place: str, label: str) -> End:
        """A target the page cannot place: it belongs to no initiative."""
        found = End(f"?{place}", label, (f"?{place}",))
        self.ends.setdefault(found.key, found)
        return found

    # --- the links ----------------------------------------------------------------------------

    def done(self, key: str, issue: QualifiedIssue) -> bool:
        """Whether the work of *issue*, a key no card has a workstream of, is finished: closed,
        at what its merged work proves, by the rule of a closed member (`closed_stream`). An
        open issue or one whose state was not collected is not."""
        found = self.facts_issues.get(issue)
        if found is None or found.state != "closed":
            return False
        return closed_stream(key, issue, self.merged(issue), False).phase == "finished"

    def merged(self, issue: QualifiedIssue) -> MergedWork:
        """`merged_work` of *issue*, read once, as a card's completion reads it: its linked pull
        requests and those of the batches that list it, over one `PrIndex` for the page."""
        if issue not in self._merged:
            if self._prs is None:
                self._prs = PrIndex(self.rel.facts)
            batches = self.batches.get(issue_key(issue.repo, issue.number), ())
            found = self.facts_issues.get(issue) or issue
            self._merged[issue] = merged_work(found, self.rel.facts, batches, self._prs)
        return self._merged[issue]

    def below(self, issue: QualifiedIssue) -> tuple[str, tuple[QualifiedIssue, ...]]:
        """The issues nested right below *issue*, one set whether it has a card or not: the
        workstreams of the card of the epic it is, its native children, the rows of its
        published index and the children of every chart that names it as its epic; with what
        names where they are, its card's title, else its key."""
        if issue not in self._below:
            card = self.by_epic.get(issue)
            found: list[QualifiedIssue | None] = []
            if card is not None:
                found += [w.issue for w in self.lifecycles[card].workstreams]
            native = self.rel.parents.get(str(issue))
            found += [QualifiedIssue.parse(c) for c in native.children] if native else []
            index = self.rel.facts.epics.get(str(issue))
            found += [issue_ref(r.issue, issue.repo) if r.issue else None
                      for r in (index.sub_features if index else ())]  # fmt: skip
            for ref in self.named.get(issue, []):
                home = self.home_chart(*ref)
                found += [self.sub_key(home, sid)[1] for sid in home.children()]
            title = self.by_anchor[card].title or card if card is not None else self.rel.key(issue)
            self._below[issue] = (
                f"{title}, ",
                tuple(dict.fromkeys(i for i in found if i is not None)),
            )
        return self._below[issue]

    def owes(self, end: End) -> tuple[str, ...]:
        """What the work of a satisfied prerequisite *end* still owes or does not record of its
        verification (R11), asked of the work whatever its stage: of its own issue and of every
        issue nested below it at any depth (`below`), each by its merged work (`merged_work`)
        and whether it awaits its live walk. The walk keeps a stack, so no depth of nesting
        ends it."""
        owed: list[str] = []
        unrecorded: list[str] = []
        seen: set[QualifiedIssue] = set()
        todo = [(self.issue[k], "") for k in reversed(end.keys) if k in self.issue]
        while todo:
            issue, where = todo.pop()
            if issue in seen:
                continue
            seen.add(issue)
            key = self.rel.key(issue)
            lead = f"{where}{key}: " if where else ""
            found = self.facts_issues.get(issue)
            if found is not None and FR_AWAITING_LIVE.name in found.labels:
                owed.append(f"{lead}{MERGED['walk'][1]}")
            work = self.merged(issue)
            if work.kind == "owed":
                owed.append(f"{lead}{owed_note(work, issue.repo)}")
            elif work.kind == "unrecorded":
                unrecorded.append(f"{lead}{MERGED['unrecorded'][1]}")
            inner, nested = self.below(issue)
            todo += [(i, inner) for i in reversed(nested)]
        out = [f"its work still owes verification: {'; '.join(owed)}"] if owed else []
        return (*out, *unrecorded)

    def add(
        self,
        base: str,
        group_: Group,
        state_cause: tuple[str | None, str],
        dependent: End,
        prerequisite_: End,
        *,
        declared: Declared,
        where: str,
        at: str | None = None,
        reason: str | None = None,
        decision: tuple[str, str | None] | None = None,
    ) -> None:
        state, cause = state_cause
        owes = self.owes(prerequisite_) if state == "satisfied" else ()
        self.deps.append(
            Dep(
                unique_id(f"link-{_slug(base)}", self.used),
                base,
                group_,
                state,
                cause,
                dependent,
                prerequisite_,
                declared,
                where,
                at,
                reason,
                decision,
                owes,
            )  # fmt: skip
        )

    def chart_target(self, repo: str, end: ChartEnd, place: str) -> End:
        if end.raw is not None:
            return self.nowhere(place, end.raw)
        if end.epic is None:  # a related issue
            issue = issue_ref(end.issue or "", repo)
            return self.issue_end(issue) if issue is not None else self.nowhere(place, "")
        label = f"{end.epic}#{end.child}" if end.child else f"chart {end.epic}"
        return self.node(self.home_chart(repo, end.epic), end.child, label)

    def from_charts(self) -> None:
        for repo, parsed in sorted(self.read.items()):
            at = self.rel.charts[repo].committed_at
            shown = view(parsed, None, FactStates(self.rel, repo), closed=True)
            for n, s in enumerate(shown.links):
                link, row = s.link, s.link.row
                slug = link.source.epic or ""
                placed = group(link, slug)
                if placed in ("prerequisites", "within"):
                    kind: Group = "waits" if link.binding else "suggested"
                elif placed in ("overview", "related"):
                    kind = placed  # type: ignore[assignment]
                else:
                    continue
                decision = None
                if row is not None and row.decision is not None:
                    said = parsed.charts[slug].epic.decisions
                    text = next((d.text for d in said if d.id == row.decision), None)
                    decision = (row.decision, text)
                sid = link.source.child
                label = f"{slug}#{sid}" if sid else f"chart {slug}"
                self.add(
                    link.id, kind, (s.state, s.cause),
                    self.node(self.home_chart(repo, slug), sid, label, source=True),
                    self.chart_target(repo, link.target, f"{repo}:{link.id}:{n}"),
                    declared="needs" if link.origin == "needs" else "row",
                    where=f"chart {slug}", at=at,
                    reason=row.why if row is not None else None, decision=decision,
                )  # fmt: skip

    def judged(
        self, home: _Home, sid: str, end: End, label: str, port: IssueStates
    ) -> tuple[str, str]:
        """(state, cause) of prerequisite *sid* of *home*: by the chart when it was read,
        else by the issue its index or the row gives."""
        if home.chart is not None and home.slug is not None:
            return prerequisite(self.read[home.repo], ChartEnd(home.slug, sid), port)
        if end.issue is None:
            return "unknown", f"{label} {NO_ISSUE}"
        return delivery(SubFeature(sid, "", str(end.issue), (), ""), (), port)

    def from_index(self, ini: Initiative, index: EpicIndex) -> str:
        """The links *index*, the published index of *ini*, discloses; its name."""
        assert ini.issue is not None
        repo, name = ini.issue.repo, self.rel.key(ini.issue)
        where = f"the published index on {name}"
        port: IssueStates = ReadOnce(FactStates(self.rel, repo))
        home = self.index_home(ini.issue, index, ini.anchor)

        def sub(sid: str | None) -> End:
            label = f"{index.slug}#{sid}" if sid else f"chart {index.slug}"
            return self.node(home, sid, label, source=True)

        for row in index.sub_features:
            for need in row.needs:
                target = self.node(home, need, f"{index.slug}#{need}")
                self.add(
                    f"{name} {row.id}>{need}", "waits",
                    self.judged(home, need, target, need, port), sub(row.id), target,
                    declared="index-needs", where=where,
                )  # fmt: skip
        for n, link in enumerate(index.links):
            target = self.index_target(repo, link, f"{repo}:{name}:{link.id}:{n}")
            kind: Group
            state: tuple[str | None, str]
            if link.kind in ("part-of", "related"):
                kind, state = ("overview" if link.kind == "part-of" else "related"), (None, "")
            elif not link.binding:
                kind, state = "suggested", SUGGESTION
            elif link.epic is None or link.child is None:
                kind, state = "waits", ("unknown", UNDISCLOSED)
            else:
                epic = QualifiedIssue.parse(link.epic, repo=repo)
                there = self.home_epic(epic)
                kind = "waits"
                state = self.judged(there, link.child, target, target.label, port)
            self.add(
                f"{name} {link.id}", kind, state, sub(link.from_), target, declared="index",
                where=where,
            )  # fmt: skip
        return name

    def index_target(self, repo: str, link: EpicLink, place: str) -> End:
        hint = QualifiedIssue.parse(link.issue, repo=repo) if link.issue else None
        if link.epic is None:
            if hint is not None:  # a related issue
                return self.issue_end(hint)
            return self.nowhere(place, "a chart the index does not disclose")
        epic = QualifiedIssue.parse(link.epic, repo=repo)
        name = self.rel.key(epic)
        label = f"{link.child} of {name}" if link.child else f"epic {name}"
        return self.node(self.home_epic(epic), link.child, label, hint=hint)

    # --- the cards ------------------------------------------------------------------------

    def scope_unread(self) -> list[tuple[str, str | None, str]]:
        """Every chart of the scope that was not read: (repo, slug or None for the repo's whole
        branch, what a page says)."""
        out: list[tuple[str, str | None, str]] = []
        for repo, read in sorted(self.rel.charts.items()):
            if read.charts is None:
                out.append((repo, None, f"the charts of {repo} ({read.unread or 'not read'})"))
                continue
            for slug, why in sorted(read.charts.unread.items()):
                out.append((repo, slug, f"chart {slug} of {repo} ({why})"))
        return out

    def cards(self, indexes: Mapping[str, str], ambiguous: Mapping[str, tuple[str, ...]]) -> Links:
        self.settle()
        finished = frozenset(
            k for k, w in self.streams.items() if w.phase == "finished"
        ) | frozenset(k for k, i in self.issue.items() if k not in self.streams and self.done(k, i))

        def done(end: End, anchor: str | None = None) -> bool:
            """Whether the work of *end* is finished: of the keys card *anchor* holds of it, or,
            with none, of all of them."""
            mine = [k for k in end.keys if anchor is not None and k in self.owned[anchor]]
            keys = mine or end.keys
            return bool(keys) and all(k in finished for k in keys)

        confirmed = tuple(
            (p, d, dep)
            for dep in self.deps
            if dep.group == "waits"
            for p in dep.prerequisite.keys
            for d in dep.dependent.keys
        )
        open_ = [(p, d, dep) for p, d, dep in confirmed if dep.state in ("blocking", "unknown")]
        graph = Graph(((p, d, dep.state == "blocking") for p, d, dep in open_), finished)
        needs: dict[str, dict[str, bool]] = {}
        for p, d, dep in open_:
            known = needs.setdefault(d, {})
            known[p] = known.get(p, False) or dep.state == "blocking"
        parts = {ini.anchor: _Parts() for ini in self.found}
        for dep in self.deps:
            if dep.group in ("overview", "related"):
                # a chart's own row: on its card, and related work on the card it names too
                said, named = dep.dependent.owner, dep.prerequisite.owner
                if said is not None:
                    (parts[said].overview if dep.group == "overview" else parts[said].related
                     ).append(dep)  # fmt: skip
                if dep.group == "related" and named is not None and named != said:
                    parts[named].related.append(dep)
                continue
            # a card shows a link once for each side it is on, each side judged by its own work
            shown: set[str] = set()
            for n, anchor in enumerate(dep.dependent.cards):
                row = dep.id if n == 0 else unique_id(dep.id, self.used)
                if done(dep.dependent, anchor):
                    parts[anchor].finished.append((row, dep))
                    continue
                shown.add(anchor)
                (parts[anchor].waits_on if dep.group == "waits" else parts[anchor].suggested
                 ).append((row, dep))  # fmt: skip
            for anchor in dep.prerequisite.cards:
                held = self.owned[anchor]
                if anchor in shown or all(k in finished or k in held for k in dep.dependent.keys):
                    continue  # shown as unfinished already, or no other card's work waits here
                if dep.group == "waits":
                    parts[anchor].waiting.append(dep)
                else:
                    parts[anchor].suggested.append(("", dep))
        starts = {a: tuple(keys) for a, keys in self.owned.items()}
        unread = self.scope_unread()
        schema = self.rel.facts.schema_
        old = schema < INDEX_LINKS_SCHEMA
        uncollected = (
            f"its index's relationships were not collected: the facts are at schema {schema}, "
            f"and an index's relationships are collected from schema {INDEX_LINKS_SCHEMA}"
        )
        # below the schema, what each index read for its card would say of links is not known
        not_collected = [
            (a, f"the relationships of the published index on {name} (not collected: the facts "
                f"are at schema {schema}, below {INDEX_LINKS_SCHEMA})")
            for a, name in indexes.items() if old
        ]  # fmt: skip
        out = {}
        for ini in self.found:
            got = parts[ini.anchor]
            own: tuple[str, ...] = ()
            if ini.anchor not in indexes and ini.anchor not in ambiguous:
                missing = (
                    self.rel.missing(ini.chart) if ini.chart is not None
                    else self.rel.missing((ini.issue.repo, "")) if ini.issue is not None
                    else None
                )  # fmt: skip
                if missing is not None and (ini.chart is not None or missing[0] == "branch"):
                    own = (missing[1],)
            elsewhere = (
                *(said for r, slug, said in unread if (r, slug) != ini.chart),
                *(said for a, said in not_collected if a != ini.anchor),
            )
            lost = tuple(f"{m.key} ({m.why})" for m in ini.members if m.issue is None)
            seen = ini.issue is not None or ini.chart is not None
            seen = seen or any(m.issue is not None for m in ini.members)
            unknown = () if seen else (lost or ini.problems or ini.unknown)
            if old and ini.anchor in indexes:
                unknown = (*unknown, uncollected)
            out[ini.anchor] = Card(
                tuple(sorted(got.waits_on, key=lambda r: STATE_ORDER[r[1].state])),
                tuple(got.suggested), tuple(got.finished),
                tuple(sorted(got.waiting, key=lambda d: STATE_ORDER[d.state])),
                tuple(got.overview), tuple(got.related),
                self.impact(graph, ini.anchor, starts[ini.anchor], needs, finished),
                indexes.get(ini.anchor), own, ambiguous.get(ini.anchor, ()), elsewhere,
                unknown, lost if seen else (),
            )  # fmt: skip
        return Links(
            tuple(self.deps), MappingProxyType(out), graph, confirmed,
            MappingProxyType(self.ends), MappingProxyType(starts),
            tuple(said for _, _, said in unread), frozenset(self.used),
        )  # fmt: skip

    def impact(
        self,
        graph: Graph,
        anchor: str,
        starts: tuple[str, ...],
        needs: Mapping[str, Mapping[str, bool]],
        finished: frozenset[str],
    ) -> Impact:
        """What waits on the work of card *anchor*: of other initiatives (the walk), and of its
        own, directly on another of its own, through a blocking link or only an unknown one."""
        mine = self.owned[anchor]
        own = unknown = 0
        for k in starts:
            if k in finished:
                continue
            on = [blocks for p, blocks in needs.get(k, {}).items() if p in mine and p != k]
            own += any(on)
            unknown += bool(on) and not any(on)
        if not starts:
            return Impact()
        walk = graph.walk(starts)

        def reached(found: dict[str, bool]) -> tuple[Reached, ...]:
            ends = [self.ends[k] for k in found]
            ends.sort(key=lambda e: (self.order.get(e.owner or "", len(self.order)), e.key))
            return tuple(Reached(e, found[e.key]) for e in ends)

        waiting = reached(walk.waiting)
        names = [c for r in waiting for c in r.end.cards if c != anchor]
        names.sort(key=lambda c: self.order.get(c, len(self.order)))
        return Impact(waiting, reached(walk.unknown), tuple(dict.fromkeys(names)), own, unknown)


def dependencies(
    found: Sequence[Initiative],
    facts: Facts,
    charts: Mapping[str, RepoCharts],
    lifecycles: Mapping[str, Lifecycle],
    batches: Iterable[Batch] = (),
) -> Links:
    """The links of the initiatives `roadmap.initiatives` built (*found*, over the same *facts*
    and *charts*), their workstreams at the stages of *lifecycles* (`lifecycle.workstreams`):
    every link once, each card's part of them, and its downstream impact. An epic's published
    index is read only when no chart of it was read: neither the chart it joined, nor one its
    index names, nor one that names it. *batches*, the ranking's, give the merged work of the
    issues they list, as a card's completion reads it (`lifecycle.merged_work`)."""
    builder = _Builder(found, facts, charts, lifecycles, batches)
    builder.from_charts()
    indexes: dict[str, str] = {}
    ambiguous: dict[str, tuple[str, ...]] = {}
    for ini in found:
        if ini.issue is None:
            continue
        if ini.chart is not None and builder.rel.chart(ini.chart) is not None:
            continue
        index = facts.epics.get(str(ini.issue))
        named = [slug for _, slug in builder.named.get(ini.issue, [])]
        slug = index.slug if index is not None else None
        if named or (slug is not None and builder.rel.chart((ini.issue.repo, slug)) is not None):
            ambiguous[ini.anchor] = ini.problems or (
                f"chart {', '.join(named)} names it but is not joined to it" if named
                else f"its published index names chart {slug}, which was read but is not "
                "joined to it",
            )  # fmt: skip
            continue
        if index is not None:
            indexes[ini.anchor] = builder.from_index(ini, index)
    return builder.cards(indexes, ambiguous)

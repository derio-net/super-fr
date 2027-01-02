"""Relationships across charts (spec 2026-12-batch-epic-relationships R2-R11): charts in, links
with states out, and what a published index may disclose of them.

Pure: no console, no command, no forge beyond the `IssueStates` port. The input, `Charts`, is
every chart (live and closed), the ones that cannot be read with why, and, read only when a
judgement needs them, the specs that name each one and which charts are closed; `charts_from`
is its one constructor, whether a caller read the checkout (`check`, `links`) or what landed
(`fr.epic.intake`). A command builds it once and asks it about each chart it judges.

A row binds when its Decision cell is not empty, whatever it holds: the validator refuses a
cell that names no decision, and a reader that runs without the validator then holds work
rather than free it. Delivery is `fr.epic.ready.delivered`, the rule inside a chart.
"""

from __future__ import annotations

from collections.abc import Callable, Collection, Hashable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from functools import cached_property
from types import MappingProxyType
from typing import Any, Final

from fr.epic.model import (
    BARE_ISSUE_RE,
    EPIC_REF_RE,
    ID_RE,
    REPO_ISSUE_RE,
    Epic,
    EpicError,
    Relationship,
    SubFeature,
    parse_epic,
)
from fr.epic.ready import IssueStates, State, delivered
from fr.epic.speclink import SpecLink, UnreadSpec
from fr.issue_relations import QualifiedIssue

SCHEMA: Final = 1
"""The version of `document`'s JSON contract."""

GROUPS: Final = (
    "overview",
    "siblings",
    "parts",
    "prerequisites",
    "within",
    "dependents",
    "related",
)
"""What `view` shows of one chart, in order."""

UNREAD_SPECS: Final = "no readable spec delivers it, and an archived spec cannot be read"
"""Why a target child with no issue is unknown when an archived spec cannot be read."""

SUGGESTION: Final = ("proposed", "a suggestion")
"""The state of a row no decision confirms, and its cause: it never holds work."""

Node = tuple[str, str | None]
"""A chart and one of its children, or the whole chart (`None`)."""


def parse_text(text: str) -> Epic:
    """*text* as an epic; `EpicError` also for a byte that is no UTF-8, kept by a reader as a
    surrogate."""
    try:
        text.encode()
    except UnicodeEncodeError as e:
        raise EpicError("it is not UTF-8 text") from e
    return parse_epic(text)


@dataclass(frozen=True)
class Chart:
    slug: str
    epic: Epic
    file: str

    def child(self, sid: str | None) -> SubFeature | None:
        return self._children.get(sid) if sid is not None else None

    @cached_property
    def _children(self) -> dict[str, SubFeature]:
        """Each child by id, the first of a repeated one: read once, so a reader that asks
        about every child of a large chart takes time linear in it."""
        found: dict[str, SubFeature] = {}
        for sub in self.epic.sub_features:
            found.setdefault(sub.id, sub)
        return found

    @property
    def overview(self) -> str | None:
        """The chart its first well-formed `part-of` row names."""
        for row in self.epic.relationships:
            m = EPIC_REF_RE.match(row.target)
            if row.kind == "part-of" and m is not None and m["child"] is None:
                return m["slug"]
        return None


@dataclass(frozen=True)
class End:
    epic: str | None
    child: str | None
    issue: str | None = None
    """The issue a `related` row names; an end in a chart takes its issue from the chart."""
    raw: str | None = None
    """The To cell of a row it does not parse: the end names nothing."""


@dataclass(frozen=True)
class Link:
    id: str
    """`<slug>#L<n>`; a same-chart `Needs` is `<slug>#S<n>><S<m>>`."""
    kind: str
    origin: str
    """`relationship` (a row of the table) or `needs` (the Sub-features table's Needs)."""
    source: End
    target: End
    row: Relationship | None = field(default=None, compare=False)

    @property
    def binding(self) -> bool:
        return self.row.binding if self.row is not None else True


def _end(target: str) -> End | None:
    """The end a To cell names; `None` when it names nothing the grammar takes."""
    m = EPIC_REF_RE.match(target)
    if m is not None:
        return End(m["slug"], m["child"])
    if BARE_ISSUE_RE.match(target) or REPO_ISSUE_RE.match(target):
        return End(None, None, target)
    return None


def _row_link(slug: str, row: Relationship) -> Link:
    """The link one row of chart *slug* makes; a To it does not parse is kept as `raw`."""
    to = _end(row.target) or End(None, None, raw=row.target)
    return Link(f"{slug}#{row.id}", row.kind, "relationship", End(slug, row.source), to, row)


@dataclass(frozen=True)
class Charts:
    """The frozen input: every chart by slug, the slugs that cannot be read with why, and how to
    read the specs and the closed charts, each read once and only when asked."""

    charts: Mapping[str, Chart]
    unread: Mapping[str, str]
    read_specs: Callable[[], Iterable[SpecLink]] = field(repr=False, compare=False)
    read_closed: Callable[[], Collection[str]] = field(repr=False, compare=False)
    read_unread_specs: Callable[[], Iterable[UnreadSpec]] = field(
        default=tuple, repr=False, compare=False
    )

    @cached_property
    def spec_links(self) -> tuple[SpecLink, ...]:
        """Every spec that names a chart: what delivers a child with no issue."""
        return tuple(self.read_specs())

    @cached_property
    def unread_specs(self) -> tuple[UnreadSpec, ...]:
        """The archived specs that cannot be read or whose key is malformed: any may deliver a
        child with no issue."""
        return tuple(self.read_unread_specs())

    @cached_property
    def closed(self) -> frozenset[str]:
        return frozenset(self.read_closed())

    def specs_of(self, slug: str) -> list[SpecLink]:
        return [link for link in self.spec_links if link.epic == slug]

    @cached_property
    def links(self) -> tuple[Link, ...]:
        """Every link of every chart: each table row, then the Needs."""
        found: list[Link] = []
        for slug, chart in sorted(self.charts.items()):
            found += [_row_link(slug, row) for row in chart.epic.relationships]
            for sub in chart.epic.sub_features:
                found += [
                    Link(f"{slug}#{sub.id}>{need}", "needs", "needs",
                         End(slug, sub.id), End(slug, need))
                    for need in sub.needs
                ]  # fmt: skip
        return tuple(found)

    @cached_property
    def graphs(self) -> dict[str, dict[Node, list[tuple[Node, str]]]]:
        """The two graphs a cycle check walks (`_graph`), and their cycles."""
        return {kind: _graph(self, kind) for kind in ("needs", "part-of")}

    @cached_property
    def cycles(self) -> dict[str, list[set[Node]]]:
        return {kind: _components(edges) for kind, edges in self.graphs.items()}


def charts_from(
    texts: Mapping[str, tuple[str, str]],
    *,
    closed: Callable[[], Collection[str]],
    specs: Callable[[], Iterable[SpecLink]],
    unread: Mapping[str, str] | None = None,
    unread_specs: Callable[[], Iterable[UnreadSpec]] = tuple,
) -> Charts:
    """The one constructor of `Charts`: *texts* is slug -> (its file as a reader names it, its
    text); a text that cannot be parsed joins *unread*. *closed*, *specs* and *unread_specs*
    (the archived specs that cannot be read) are called at most once, when a judgement needs
    them."""
    parsed: dict[str, Chart] = {}
    bad = dict(unread or {})
    for slug, (file, text) in texts.items():
        try:
            epic = parse_text(text)
        except EpicError as e:
            bad[slug] = str(e)
        else:
            parsed[slug] = Chart(slug, epic, file)
    return Charts(MappingProxyType(parsed), MappingProxyType(bad), specs, closed, unread_specs)


class ReadOnce:
    """An `IssueStates` that reads each issue once."""

    def __init__(self, issues: IssueStates) -> None:
        self._issues = issues
        self._seen: dict[str, State | None] = {}

    def state(self, ref: str) -> State | None:
        if ref not in self._seen:
            self._seen[ref] = self._issues.state(ref)
        return self._seen[ref]


def prerequisite(charts: Charts, to: End, issues: IssueStates) -> tuple[str, str]:
    """(state, cause) of one target child of a binding link."""
    slug, sid = to.epic or "", to.child
    if slug in charts.unread:
        return "unknown", f"chart {slug} cannot be read ({charts.unread[slug]})"
    chart = charts.charts.get(slug)
    if chart is None:
        return "unknown", f"there is no chart {slug}"
    sub = chart.child(sid)
    if sub is None:
        return "unknown", f"chart {slug} has no {sid}"
    specs = charts.specs_of(slug) if sub.issue is None else []
    return delivery(sub, specs, issues, charts.unread_specs if sub.issue is None else ())


def delivery(
    sub: SubFeature,
    specs: Sequence[SpecLink],
    issues: IssueStates,
    unread_specs: Sequence[UnreadSpec] = (),
) -> tuple[str, str]:
    """(state, cause) of a prerequisite *sub*, a child that can be read: `satisfied` when it
    is delivered (`fr.epic.ready.delivered` over *specs*), `blocking` when it is not, and
    `unknown` when its issue cannot be read, or when it has no issue, nothing delivered it and
    an archived spec that could have cannot be read (*unread_specs*)."""
    done = delivered(sub, specs, issues)
    if done is None:
        return "unknown", f"cannot read {sub.issue}, so it may or may not be delivered"
    if not done and sub.issue is None and unread_specs:
        names = "; ".join(f"{u.name} ({u.why})" for u in unread_specs)
        return "unknown", f"{UNREAD_SPECS}: {names}"
    return ("satisfied", "it is delivered") if done else ("blocking", "it is not delivered")


def _malformed(link: Link) -> bool:
    """A binding link whose ends are not two children."""
    return not (
        link.source.child is not None
        and ID_RE["S"].match(link.source.child)
        and link.target.epic is not None
        and link.target.child is not None
    )


def _state(charts: Charts, link: Link, issues: IssueStates) -> tuple[str | None, str]:
    if link.target.raw is not None:
        return "unknown", "its To names no chart, child or issue"
    if link.kind in ("part-of", "related"):
        return None, ""
    if not link.binding:
        return SUGGESTION
    if _malformed(link):
        return "unknown", "its ends are not two children (From S<n>, To epic:<slug>#S<n>)"
    return prerequisite(charts, link.target, issues)


def holds(chart: Chart, source: str | None) -> tuple[str, ...]:
    """The children of *chart* a row from *source* holds, as `held` reads it: *source* alone
    when it is a child of the chart, else every child, in table order."""
    if source is not None and chart.child(source) is not None:
        return (source,)
    return tuple(sub.id for sub in chart.epic.sub_features)


def held(charts: Charts, slug: str, child: str, issues: IssueStates) -> list[str]:
    """Why a binding row of chart *slug* holds its *child*; `[]` when none does. A row whose
    From is a child of the chart holds that child alone, whatever its To; a row whose From
    names no child may name any, so it holds every child of the chart."""
    reasons: list[str] = []
    once = ReadOnce(issues)
    chart = charts.charts[slug]
    for row in chart.epic.relationships:
        if not row.binding:
            continue
        if row.source != child and chart.child(row.source) is not None:
            continue
        state, cause = _state(charts, _row_link(slug, row), once)
        if state != "satisfied":
            named = row.target.removeprefix("epic:")
            reasons.append(f"{row.id}: {child} needs {named} ({row.why}): {cause}")
    return reasons


# --- what a published index discloses (R9, R11) ----------------------------------------------


@dataclass(frozen=True)
class Disclosed:
    """What the published index of a chart says of a row's target chart: its parent issue
    (`epic`), the child the row names and that child's issue, each `#<n>`; `issue` is `None`
    until the child has one. A row to a chart with no parent issue has none: it is counted."""

    epic: str
    child: str | None = None
    issue: str | None = None


def _numbers(charts: Charts, target: str, repo: str) -> Disclosed | None:
    """What the chart the To cell *target* names holds now; `None` when it names no chart or
    one with no parent issue, or a number outside *repo*. `EpicError` when that chart cannot be
    read: whether it has a parent issue is not known."""
    m = EPIC_REF_RE.match(target)
    if m is not None and m["slug"] in charts.unread:
        raise EpicError(
            f"cannot read epic {m['slug']}, which a relationship names: {charts.unread[m['slug']]}"
        )
    chart = charts.charts.get(m["slug"]) if m is not None else None
    if m is None or chart is None or chart.epic.issue is None:
        return None
    sub = chart.child(m["child"])
    try:
        epic = f"#{QualifiedIssue.parse(chart.epic.issue, repo=repo).number}"
        issue = (
            f"#{QualifiedIssue.parse(sub.issue, repo=repo).number}" if sub and sub.issue else None
        )
    except ValueError:
        return None
    return Disclosed(epic, m["child"], issue)


def disclosure(charts: Charts, epic: Epic, repo: str) -> dict[str, Disclosed]:
    """What the index of *epic* may say of each row's target chart, by row id (R9)."""
    found = {row.id: _numbers(charts, row.target, repo) for row in epic.relationships}
    return {lid: told for lid, told in found.items() if told is not None}


def recorded(
    charts: Charts, epic: Epic, published: Mapping[str, Disclosed], repo: str
) -> Mapping[str, Disclosed] | None:
    """*published*, the disclosure an index of *epic* was rendered with, when each target in it
    still names the parent issue and child its chart holds now, and the child's issue or none
    yet: the input that renders *epic* as published (R11). `None` when one does not: a number
    no chart holds is an edit. `EpicError` when a chart a row names cannot be read."""
    now = {row.id: _numbers(charts, row.target, repo) for row in epic.relationships}
    for lid, then in published.items():
        held = now.get(lid)
        if held is None or (then.epic, then.child) != (held.epic, held.child):
            return None
        if then.issue not in (None, held.issue):
            return None
    return published


# --- what `fr epic check` refuses -------------------------------------------------------------


def _graph(charts: Charts, kind: str) -> dict[Node, list[tuple[Node, str]]]:
    """The edges a cycle check walks, each with the link it comes from: for `needs`, the
    same-chart Needs and the binding rows from one child to another; for `part-of`, each chart
    to its overview. A link to its own chart is the validator's."""
    edges: dict[Node, list[tuple[Node, str]]] = {}
    for link in charts.links:
        source, target = link.source, link.target
        if target.epic is None or (link.origin == "relationship" and target.epic == source.epic):
            continue
        if kind == "needs" and link.kind == "needs" and link.binding and not _malformed(link):
            pair: tuple[Node, Node] = (
                (source.epic or "", source.child),
                (target.epic, target.child),
            )
        elif kind == "part-of" == link.kind and target.child is None:
            pair = ((source.epic or "", None), (target.epic, None))
        else:
            continue
        edges.setdefault(pair[0], []).append((pair[1], link.id))
    return edges


def _components(edges: Mapping[Node, list[tuple[Node, str]]]) -> list[set[Node]]:
    """The strongly connected components of more than one node."""
    return [part for part in components(edges) if len(part) > 1]


def components[T: Hashable](edges: Mapping[T, Sequence[tuple[T, object]]]) -> list[set[T]]:
    """Every strongly connected component of *edges* (each node to its targets, each with what
    it comes from), Tarjan's walk without recursion: each component is listed after every one
    it reaches, so a reader that needs a node's targets first builds in this order."""
    index: dict[T, int] = {}
    low: dict[T, int] = {}
    stack: list[T] = []
    on: set[T] = set()
    found: list[set[T]] = []
    for root in list(edges):
        if root in index:
            continue
        work: list[tuple[T, Iterator[tuple[T, object]]]] = [(root, iter(edges.get(root, ())))]
        index[root] = low[root] = len(index)
        stack.append(root)
        on.add(root)
        while work:
            node, out = work[-1]
            nxt = next(out, None)
            if nxt is not None:
                to = nxt[0]
                if to not in index:
                    index[to] = low[to] = len(index)
                    stack.append(to)
                    on.add(to)
                    work.append((to, iter(edges.get(to, ()))))
                elif to in on:
                    low[node] = min(low[node], index[to])
                continue
            work.pop()
            if work:
                low[work[-1][0]] = min(low[work[-1][0]], low[node])
            if low[node] == index[node]:
                part: set[T] = set()
                while True:
                    top = stack.pop()
                    on.discard(top)
                    part.add(top)
                    if top == node:
                        break
                found.append(part)
    return found


def _loop(
    edges: Mapping[Node, list[tuple[Node, str]]], part: set[Node], start: Node
) -> tuple[str, str]:
    """The shortest walk inside *part* from *start* back to it, as `<node> -> ...`, and the
    rows it takes."""
    paths: dict[Node, tuple[list[Node], list[str]]] = {start: ([start], [])}
    queue = [start]
    while queue:
        node = queue.pop(0)
        for to, link in edges.get(node, ()):
            if to not in part:
                continue
            walked, taken = paths[node]
            if to == start:
                shown = [f"{s}#{c}" if c else s for s, c in (*walked, start)]
                rows = [taken_id for taken_id in (*taken, link) if "#L" in taken_id]
                return " -> ".join(shown), ", ".join(rows)
            if to not in paths:
                paths[to] = ([*walked, to], [*taken, link])
                queue.append(to)
    raise AssertionError("a strongly connected part holds a walk back")


def _cycle(charts: Charts, slug: str, kind: str) -> tuple[str, str] | None:
    """A cycle of *kind* through chart *slug* that crosses charts; one inside a single chart is
    the validator's."""
    for part in charts.cycles[kind]:
        mine = sorted((n for n in part if n[0] == slug), key=str)
        if mine and len({s for s, _ in part}) > 1:
            return _loop(charts.graphs[kind], part, mine[0])
    return None


def problems(charts: Charts, slug: str) -> list[tuple[str, str]]:
    """(code, message) of every relationship problem of chart *slug* that needs another chart:
    a target that is not there or cannot be read, a child another chart names that it lacks, and
    a cycle through it of binding prerequisites or of overviews. A chart that cannot be read and
    is no target is none of its problems."""
    found: list[tuple[str, str]] = []
    chart = charts.charts[slug]
    for row in chart.epic.relationships:
        to = _end(row.target)
        if to is None or to.epic is None or to.epic == slug:
            continue  # the validator's
        at = f"line {row.line}: {row.id} names"
        if to.epic in charts.unread:
            found.append(
                ("relationship-target-unreadable",
                 f"{at} chart {to.epic}, which cannot be read: {charts.unread[to.epic]}")
            )  # fmt: skip
        elif to.epic not in charts.charts:
            found.append(
                ("relationship-target-missing",
                 f"{at} chart {to.epic}, and there is no such chart, live or closed")
            )  # fmt: skip
        elif to.child is not None and charts.charts[to.epic].child(to.child) is None:
            found.append(
                ("relationship-child-missing",
                 f"{at} {to.epic}#{to.child}, which chart {to.epic} does not hold")
            )  # fmt: skip
    for link in charts.links:
        to = link.target
        if link.origin == "relationship" and link.source.epic != slug and to.epic == slug:
            if to.child is not None and chart.child(to.child) is None:
                found.append(
                    ("relationship-named-child-missing",
                     f"{link.id} names {slug}#{to.child}, which this chart does not hold: keep "
                     "the child, or correct that row first")
                )  # fmt: skip
    if cycle := _cycle(charts, slug, "needs"):
        found.append(
            ("relationship-cycle",
             f"a cycle of binding prerequisites across charts: {cycle[0]} (rows {cycle[1]})")
        )  # fmt: skip
    if cycle := _cycle(charts, slug, "part-of"):
        found.append(("overview-cycle", f"a cycle of overviews: {cycle[0]} (rows {cycle[1]})"))
    return found


# --- what `fr epic links` shows ---------------------------------------------------------------


@dataclass(frozen=True)
class Shown:
    link: Link
    state: str | None
    cause: str
    """What the state rests on: why it is satisfied, blocking, unknown or a suggestion; empty
    for an overview or related work, which has no state."""


@dataclass(frozen=True)
class View:
    """What `fr epic links` shows: one chart's groups (`slug` set), or every live chart's links
    (`slug` `None`, no groups). The text and the JSON both come from here."""

    slug: str | None
    groups: Mapping[str, list[Shown]]
    links: tuple[Shown, ...]
    charts: tuple[str, ...]
    unread: tuple[tuple[str, str], ...]
    specs: tuple[UnreadSpec, ...] = ()
    """The archived specs that cannot be read, when a shown target is unknown for them."""


def group(link: Link, slug: str, overview: str | None = None) -> str | None:
    """The group of `GROUPS` *link* stands in when chart *slug*, whose overview is *overview*,
    is shown; `None` when that chart shows it in none."""
    mine, at_me = link.source.epic == slug, link.target.epic == slug
    if link.kind == "part-of":
        if mine:
            return "overview"
        if at_me and link.target.child is None:
            return "parts"
        return "siblings" if overview is not None and link.target.epic == overview else None
    if link.origin == "needs":
        return "within" if mine else None
    if link.kind == "related":
        return "related" if mine or at_me else None
    return "prerequisites" if mine else "dependents" if at_me else None


def _groups(charts: Charts, slug: str) -> dict[str, list[int]]:
    """The position in `charts.links` of each link one chart shows, by group."""
    overview = charts.charts[slug].overview
    groups: dict[str, list[int]] = {name: [] for name in GROUPS}
    for at, link in enumerate(charts.links):
        if (name := group(link, slug, overview)) is not None:
            groups[name].append(at)
    return groups


def view(charts: Charts, slug: str | None, issues: IssueStates, *, closed: bool = False) -> View:
    """One chart's links by group, or (*slug* `None`) every link from a live chart, and with
    *closed* from a closed one too. Each issue is read once, and only for a binding
    prerequisite. Links are kept by position: two rows may share an id in a chart the validator
    has not passed."""
    once = ReadOnce(issues)
    every = charts.links
    if slug is not None:
        grouped = _groups(charts, slug)
        picked = [at for name in GROUPS for at in grouped[name]]
    else:
        live = set(charts.charts) - (frozenset() if closed else charts.closed)
        grouped = {}
        picked = [at for at, link in enumerate(every) if link.source.epic in live]
    states = {at: _state(charts, every[at], once) for at in picked}
    shown = {at: Shown(every[at], *states[at]) for at in picked}
    blind = any(cause.startswith(UNREAD_SPECS) for _, cause in states.values())
    named = {e for s in shown.values() for e in (s.link.source.epic, s.link.target.epic) if e}
    if slug is not None:
        named.add(slug)
    else:
        named |= set(charts.charts) - (frozenset() if closed else charts.closed)
    return View(
        slug,
        MappingProxyType({n: [shown[at] for at in grouped[n]] for n in grouped}),
        tuple(shown.values()),
        tuple(sorted(s for s in named if s in charts.charts)),
        tuple(sorted(charts.unread.items())),
        charts.unread_specs if blind else (),
    )


def _end_json(charts: Charts, end: End) -> dict[str, Any]:
    if end.raw is not None:
        return {"epic": None, "child": None, "issue": None, "raw": end.raw}
    chart = charts.charts.get(end.epic or "")
    issue = end.issue
    if chart is not None:
        sub = chart.child(end.child)
        issue = sub.issue if sub is not None else chart.epic.issue if end.child is None else None
    return {"epic": end.epic, "child": end.child, "issue": issue}


def _decision_json(charts: Charts, link: Link) -> dict[str, Any] | None:
    if link.row is None or link.row.decision is None:
        return None
    chart = charts.charts[link.source.epic or ""]
    row = next((d for d in chart.epic.decisions if d.id == link.row.decision), None)
    return {
        "id": link.row.decision,
        "text": row.text if row else None,
        "journal": row.journal if row else None,
    }


def document(charts: Charts, shown: View) -> dict[str, Any]:
    """The versioned JSON contract (R6): charts, links with their origin, state, reason and
    decision, and the charts that cannot be read. It names unpublished charts: a consumer that
    writes a shared page leaves out every chart whose `issue` is null."""
    return {
        "schema": SCHEMA,
        "charts": [
            {
                "slug": slug,
                "title": charts.charts[slug].epic.title,
                "file": charts.charts[slug].file,
                "issue": charts.charts[slug].epic.issue,
                "closed": slug in charts.closed,
                "overview": charts.charts[slug].overview,
            }
            for slug in shown.charts
        ],
        "links": [
            {
                "id": s.link.id,
                "kind": s.link.kind,
                "origin": s.link.origin,
                "from": _end_json(charts, s.link.source),
                "to": _end_json(charts, s.link.target),
                "state": s.state,
                "why": s.link.row.why if s.link.row else None,
                "decision": _decision_json(charts, s.link),
            }
            for s in shown.links
        ],
        "unread": [{"slug": slug, "why": why} for slug, why in shown.unread],
    }


LABELS: Final = {
    "overview": "overview",
    "parts": "parts",
    "prerequisites": "prerequisites",
    "within": "needs within the chart",
    "dependents": "dependents",
    "related": "related",
}


def _chart_line(charts: Charts, slug: str) -> str:
    chart = charts.charts.get(slug)
    if chart is None:
        why = charts.unread.get(slug)
        return f"{slug}: " + (f"cannot be read ({why})" if why else "no such chart")
    issue = f"issue {chart.epic.issue}" if chart.epic.issue else "no issue"
    closed = ", closed" if slug in charts.closed else ""
    return f"{slug}: {chart.epic.title} ({chart.file}, {issue}{closed})"


def _end_text(charts: Charts, end: End) -> str:
    if end.epic is None:
        return end.raw or end.issue or "?"
    issue = _end_json(charts, end)["issue"]
    named = f"{end.epic}#{end.child}" if end.child else end.epic
    return f"{named} ({issue})" if issue else named


def lines(charts: Charts, shown: View) -> list[str]:
    """`shown` (one chart's view) as `fr epic links` prints it: the chart, then each group that
    has a link, each link with the other chart it reaches."""
    slug = shown.slug or ""
    out = [_chart_line(charts, slug)]
    overview = charts.charts[slug].overview if slug in charts.charts else None
    for name in GROUPS:
        if not shown.groups.get(name):
            continue
        out.append(f"other charts of {overview}:" if name == "siblings" else f"{LABELS[name]}:")
        for item in shown.groups[name]:
            link, row = item.link, item.link.row
            state = f" [{item.state}]" if item.state else ""
            why = f" — {row.why}" if row is not None else ""
            decision = _decision_json(charts, link)
            said = f" (decision {decision['id']}: {decision['text']})" if decision else ""
            out.append(
                f"  {link.id}: {_end_text(charts, link.source)} {link.kind} "
                f"{_end_text(charts, link.target)}{state}{why}{said}"
            )
            other = link.target.epic if link.source.epic == slug else link.source.epic
            if other is not None and other != slug:
                out.append(f"    {_chart_line(charts, other)}")
    out += [
        f"cannot read archived spec {u.name} ({u.why}): a target with no issue it may "
        "deliver is unknown"
        for u in shown.specs
    ]
    return out

"""Read-time epic membership and order advice. Neither schedules work."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from functools import cached_property
from typing import TYPE_CHECKING, Literal

from fr.issue_relations import QualifiedIssue
from fr.triage.batch import is_open
from fr.triage.model import (
    Batch,
    EpicIndex,
    Facts,
    Feature,
    Judgements,
    NativeParent,
    issue_key,
)

if TYPE_CHECKING:
    from fr.epic.links import Chart
    from fr.epic.ready import State
    from fr.triage.charts import RepoCharts

Missing = Literal["branch", "file", "none"]
ChartRef = tuple[str, str]
"""A chart: (its repo, `owner/repo` lowercased; its slug)."""


def issue_ref(ref: str, repo: str) -> QualifiedIssue | None:
    """The issue a chart or an index names, read as `fr epic child` reads it: `<n>` or `#<n>`
    in *repo*, or `<owner>/<repo>#<n>`; None when *ref* names none."""
    owner, _, number = ref.strip().rpartition("#")
    if not (number.isascii() and number.isdigit()):
        return None
    try:
        return QualifiedIssue(owner or repo, int(number))
    except ValueError:
        return None


@dataclass(frozen=True)
class Resolved:
    """What a ranked entry names: the epic's issue and the chart, each when one is known, and
    why a name joins nothing."""

    issue: QualifiedIssue | None = None
    chart: ChartRef | None = None
    problems: tuple[str, ...] = ()


@dataclass(frozen=True)
class Members:
    keys: Sequence[str]
    native: NativeParent | None = None


@dataclass(frozen=True)
class RelationshipChecks:
    closed_parents_with_open_children: dict[str, list[str]]
    parents_with_all_children_closed: list[str]
    open_epics_without_feature: list[str]


@dataclass(frozen=True)
class UnmetNeed:
    member: QualifiedIssue
    needs: tuple[QualifiedIssue, ...]
    unjudged: bool = False
    """A binding prerequisite in another chart cannot be judged: the index has no issue for it
    (the chart is not published or the child has no issue yet), or its state cannot be read."""


def _prerequisites(
    index: EpicIndex, repo: str, indexed: Mapping[str, QualifiedIssue]
) -> Iterator[tuple[str, QualifiedIssue | None, bool]]:
    """(child, the issue it needs, whether in another chart) for each prerequisite the index
    records: a Needs within the chart whose child has an issue, and a binding link to another
    chart, whose issue is `None` when the index has none to give."""
    for row in index.sub_features:
        yield from ((row.id, indexed[b], False) for b in row.needs if b in indexed)
    for link in index.links:
        if link.binding and link.from_ is not None:
            issue = QualifiedIssue.parse(link.issue, repo=repo) if link.issue else None
            yield link.from_, issue, True


def ranked_epics(
    features: Iterable[Feature],
    facts: Facts,
    read_charts: Callable[[Facts], Mapping[str, RepoCharts]],
) -> tuple[list[str], list[tuple[Feature, str]]]:
    """The judgement keys of the epics ranked entries name, which collect reads even once they
    are closed (roadmap-priority R20): by `epic`, or by `chart` resolved through the indexes of
    *facts* (the previous collect's), else through the landed charts *read_charts* gives, asked
    once and only when an entry needs them. With them the entries whose chart resolves to no
    issue, each with why; a chart that was read and has no issue yet is none of these."""
    indexes, landed = EpicRelationships(facts), None
    keys: list[str] = []
    unresolved: list[tuple[Feature, str]] = []
    for feature in features:
        if feature.epic is not None:
            keys.append(feature.epic)
        elif feature.chart is not None:
            found = indexes.resolve(feature)
            if found.issue is None:
                landed = landed or EpicRelationships(facts, read_charts(facts))
                found = landed.resolve(feature)
                missing = landed.missing(found.chart) if found.chart is not None else None
                why = "; ".join(found.problems) or (missing[1] if missing is not None else "")
                if found.issue is None and why:
                    unresolved.append((feature, why))
            if found.issue is not None:
                keys.append(issue_key(found.issue.repo, found.issue.number))
    return list(dict.fromkeys(keys)), unresolved


class FactStates:
    """The `fr.epic.ready.IssueStates` port over the facts (`EpicRelationships.states`), for
    what a chart or an index of *repo* names: `#<n>` is an issue of *repo*. An issue the facts
    hold no state of, or only an unknown one, cannot be read (`None`)."""

    def __init__(self, rel: EpicRelationships, repo: str) -> None:
        self._states = rel.states[0]
        self._repo = repo

    def state(self, ref: str) -> State | None:
        issue = issue_ref(ref, self._repo)
        found = self._states.get(issue) if issue is not None else None
        return "closed" if found == "closed" else "open" if found == "open" else None


class EpicRelationships:
    """Epic membership and the one join of ranked entries, published indexes and charts
    (roadmap-priority R2): an issue and a chart are one epic when the chart names the issue or
    the issue's index carries the chart's slug. A name that fits more than one thing, or a chart
    and an index that disagree, joins nothing. *charts* are the charts that were read, by
    `owner/repo`; without them (`check`, placement) the indexes alone join. *features* are the
    ranking's entries: an issue one of them names as its epic is tracked, so a group whose only
    id is that issue is the same epic."""

    def __init__(
        self,
        facts: Facts,
        charts: Mapping[str, RepoCharts] | None = None,
        features: Iterable[Feature] = (),
    ) -> None:
        self.facts = facts
        self.parents = facts.native_parents()
        self.repos: dict[str, set[str]] = defaultdict(set)
        for repo in facts.repos:
            self.repos[repo.split("/", 1)[1].lower()].add(repo.lower())
        self.visible = {repo.lower() for repo in facts.collected}
        self.charts = {repo.lower(): read for repo, read in (charts or {}).items()}
        self.features = tuple(features)

    def repo(self, name: str) -> tuple[str | None, str | None]:
        """(the scope repo named *name*, None) or (None, why it names none)."""
        repos = self.repos.get(name.lower(), set())
        if len(repos) == 1:
            return next(iter(repos)), None
        if repos:
            return None, f"`{name}` names more than one repo: {', '.join(sorted(repos))}"
        return None, f"`{name}` names no repo of the scope"

    def chart(self, ref: ChartRef) -> Chart | None:
        read = self.charts.get(ref[0])
        return read.charts.charts.get(ref[1]) if read is not None and read.charts else None

    def missing(self, ref: ChartRef) -> tuple[Missing, str] | None:
        """What keeps chart *ref* from being read, and why: the repo's whole `branch`, its own
        `file`, or that there is `none`; None when it was read."""
        repo, slug = ref
        read = self.charts.get(repo)
        if read is None or read.charts is None:
            why = f": {read.unread}" if read is not None and read.unread else ""
            return "branch", f"the charts of {repo} were not read{why}"
        if slug in read.charts.unread:
            return "file", f"chart {slug} cannot be read: {read.charts.unread[slug]}"
        if slug not in read.charts.charts:
            return "none", f"there is no chart {slug} in {repo}"
        return None

    @cached_property
    def _slugs(self) -> dict[ChartRef, list[QualifiedIssue]]:
        """The published indexes that carry each slug."""
        out: dict[ChartRef, list[QualifiedIssue]] = defaultdict(list)
        for key, index in sorted(self.facts.epics.items()):
            issue = QualifiedIssue.parse(key)
            out[issue.repo, index.slug].append(issue)
        return out

    @cached_property
    def _named(
        self,
    ) -> tuple[dict[ChartRef, QualifiedIssue | str], dict[QualifiedIssue, list[ChartRef]]]:
        """The issue each chart that was read names (the raw text when it names no issue), and
        the charts that name each issue."""
        issue_of: dict[ChartRef, QualifiedIssue | str] = {}
        charts_of: dict[QualifiedIssue, list[ChartRef]] = defaultdict(list)
        for repo, read in sorted(self.charts.items()):
            for slug, chart in sorted((read.charts.charts if read.charts else {}).items()):
                if not chart.epic.issue:
                    continue
                issue = issue_ref(chart.epic.issue, repo)
                issue_of[repo, slug] = issue if issue is not None else chart.epic.issue
                if issue is not None:
                    charts_of[issue].append((repo, slug))
        return issue_of, charts_of

    def chart_issue(self, ref: ChartRef) -> tuple[QualifiedIssue | None, tuple[str, ...]]:
        """The issue of chart *ref*: the one its file names, else the one whose index carries
        its slug; None with why when a name fits more than one or the two disagree."""
        repo, slug = ref
        indexes = self._slugs.get(ref, [])
        if len(indexes) > 1:
            named = ", ".join(map(str, indexes))
            return None, (f"slug {slug} is carried by more than one published index: {named}",)
        index = indexes[0] if indexes else None
        problems: list[str] = []
        issue_of, charts_of = self._named
        named_issue = issue_of.get(ref)
        if isinstance(named_issue, str):
            return None, (f"chart {slug} names {named_issue!r} as its issue, which is no issue",)
        if named_issue is None:
            claimed = [s for r, s in charts_of.get(index, []) if (r, s) != ref] if index else []
            if index is not None and claimed:
                return None, (
                    f"the published index on {index} carries slug {slug}, but chart "
                    f"{', '.join(claimed)} names {index}",
                )
            return index, ()
        own = self.facts.epics.get(str(named_issue))
        if len(charts_of[named_issue]) > 1:
            others = ", ".join(s for _, s in charts_of[named_issue])
            problems.append(f"{named_issue} is named by more than one chart: {others}")
        elif index is not None and index != named_issue:
            problems.append(
                f"chart {slug} names {named_issue}, but the published index with its slug is "
                f"on {index}"
            )
        elif own is not None and own.slug != slug:
            problems.append(
                f"chart {slug} names {named_issue}, whose published index is chart {own.slug}"
            )
        else:
            return named_issue, tuple(problems)
        return None, tuple(problems)

    def issue_chart(self, issue: QualifiedIssue) -> tuple[ChartRef | None, tuple[str, ...]]:
        """The chart of epic *issue*, the inverse of `chart_issue`, with why none joins."""
        issue_of, charts_of = self._named
        named = charts_of.get(issue, [])
        index = self.facts.epics.get(str(issue))
        candidates = named if named else ([(issue.repo, index.slug)] if index else [])
        if not candidates:
            return None, ()
        joined, problems = self.chart_issue(candidates[0])
        return (candidates[0] if joined == issue else None), problems

    @cached_property
    def _tracked(self) -> set[QualifiedIssue]:
        """The epics a group's only id joins: published indexes, the issues charts name and the
        issues entries name as their epic."""
        tracked = {QualifiedIssue.parse(key) for key in self.facts.epics}
        tracked |= set(self._named[1])
        tracked |= {i for f in self.features if f.epic and (i := self.identity(f.epic))}
        return tracked

    def resolve(self, feature: Feature) -> Resolved:
        """What *feature* names: the one function that decides what an entry belongs to."""
        if feature.source == "ids":
            only = self.identity(feature.ids[0]) if len(feature.ids) == 1 else None
            if only is None or only not in self._tracked:
                return Resolved()
            chart, problems = self.issue_chart(only)
            return Resolved(only, chart, problems)
        if feature.epic is not None:
            name = feature.epic.partition("#")[0]
            issue = self.identity(feature.epic)
            if issue is None:
                return Resolved(problems=(self.repo(name)[1] or f"{feature.epic} is no issue",))
            chart, problems = self.issue_chart(issue)
            return Resolved(issue, chart, problems)
        name, _, slug = (feature.chart or "").partition(":")
        repo, why = self.repo(name)
        if repo is None:
            return Resolved(problems=(why or "",))
        issue, problems = self.chart_issue((repo, slug))
        return Resolved(issue, (repo, slug), problems)

    def listed(
        self, issue: QualifiedIssue | None, chart: ChartRef | None
    ) -> tuple[list[QualifiedIssue], list[str], list[str]]:
        """What epic *issue*'s published index and *chart*'s file list: the sub-features'
        issues, the sub-features with no issue, and why a row names no issue."""
        rows: dict[str, list[tuple[str | None, str]]] = defaultdict(list)
        if issue is not None and (index := self.facts.epics.get(str(issue))) is not None:
            for r in index.sub_features:
                rows[r.id].append((r.issue, issue.repo))
        if chart is not None and (read := self.chart(chart)) is not None:
            for s in read.epic.sub_features:
                rows[s.id].append((s.issue, chart[0]))
        issues: list[QualifiedIssue] = []
        unissued: list[str] = []
        bad: list[str] = []
        for sid, cells in rows.items():
            if all(ref is None for ref, _ in cells):
                unissued.append(sid)
            for ref, repo in cells:
                found = issue_ref(ref, repo) if ref else None
                if ref is not None and found is None:
                    bad.append(f"sub-feature {sid} names {ref}, which is no issue")
                elif found is not None and found not in issues:
                    issues.append(found)
        return issues, unissued, bad

    def key(self, issue: QualifiedIssue) -> str:
        """*issue*'s judgement key, or its `owner/repo#n` when the key would name another."""
        key = issue_key(issue.repo, issue.number)
        return key if self.identity(key) == issue else str(issue)

    def identity(self, key: str) -> QualifiedIssue | None:
        """The issue a judgement key names; None when its repo name is ambiguous or unknown."""
        name, _, number = key.partition("#")
        repos = self.repos.get(name, ())
        if len(repos) != 1:
            return None  # a basename naming more than one repo is ambiguous
        try:
            return QualifiedIssue.parse(f"#{number}", repo=next(iter(repos)))
        except ValueError:
            # Legacy manual keys such as #0 and #011 are not native issue identities.
            return None

    def members(self, feature: Feature) -> Members | None:
        resolved = self.resolve(feature)
        parent = resolved.issue
        if parent is None:
            if feature.source == "ids":
                return Members(list(dict.fromkeys(feature.ids)))
            if resolved.chart is None or resolved.problems or self.chart(resolved.chart) is None:
                return None
            issues = self.listed(None, resolved.chart)[0]
            return Members([self.key(i) for i in issues])
        if parent.repo not in self.visible:
            return None
        native = self.parents.get(str(parent))
        if native is None or not native.complete or native.state == "unknown":
            return None
        children = sorted(map(QualifiedIssue.parse, native.children))
        if any(child.repo not in self.visible for child in children):
            return None  # never show a partial group as complete
        return Members([self.key(c) for c in children], native)

    def checks(self, judgements: Judgements) -> RelationshipChecks:
        ranked = {self.resolve(f).issue for f in judgements.features}
        closed_open: dict[str, list[str]] = {}
        all_closed: list[str] = []
        missing_feature: list[str] = []
        for parent, native in sorted(self.parents.items()):
            identity = QualifiedIssue.parse(parent)
            if identity.repo not in self.visible:
                continue
            children = {
                child: state
                for child, state in native.children.items()
                if QualifiedIssue.parse(child).repo in self.visible
            }
            opened = sorted(k for k, s in children.items() if s == "open")
            if native.state == "closed" and opened:
                closed_open[parent] = opened
            if children and len(children) == len(native.children) and not native.unfinished:
                all_closed.append(parent)
            if native.state == "open" and parent in self.facts.epics and identity not in ranked:
                missing_feature.append(parent)
        return RelationshipChecks(closed_open, all_closed, missing_feature)

    @cached_property
    def states(self) -> tuple[dict[QualifiedIssue, str], set[QualifiedIssue]]:
        """The one reading of an issue's state in the facts: each issue's, then the native
        lists of a collected repo over them (a reconciled list may be newer than an untouched
        repo's issue list; open wins between two lists), and apart the issues whose only
        observed state is unknown. An issue in neither was not read."""
        states: dict[QualifiedIssue, str] = {
            QualifiedIssue(i.repo, i.number): i.state for i in self.facts.issues
        }
        native_states: dict[QualifiedIssue, str] = {}
        unread: set[QualifiedIssue] = set()

        def observe(key: str, state: str) -> None:
            issue = QualifiedIssue.parse(key)
            if issue.repo not in self.visible:
                return
            if state == "unknown":
                unread.add(issue)
            elif native_states.get(issue) != "open":
                native_states[issue] = state

        for ref, parent in self.parents.items():
            observe(ref, parent.state)
            for key, state in parent.children.items():
                observe(key, state)
        states.update(native_states)
        unread -= states.keys()
        return states, unread

    def batch_warnings(self, batches: Sequence[Batch]) -> dict[str, tuple[UnmetNeed, ...]]:
        if not self.facts.epics or not batches:
            return {}
        states, unread = self.states
        needs: dict[QualifiedIssue, set[QualifiedIssue]] = defaultdict(set)
        unjudged: set[QualifiedIssue] = set()
        unknown: dict[QualifiedIssue, set[QualifiedIssue]] = defaultdict(set)
        for key, index in self.facts.epics.items():
            repo = QualifiedIssue.parse(key).repo
            if repo not in self.visible:
                continue
            indexed = {
                row.id: QualifiedIssue.parse(row.issue, repo=repo)
                for row in index.sub_features
                if row.issue is not None
            }
            for sid, need, cross in _prerequisites(index, repo, indexed):
                member = indexed.get(sid)
                if member is None or states.get(member) != "open":
                    continue
                if need is None:
                    unjudged.add(member)
                elif cross and need in unread:
                    unknown[member].add(need)
                elif states.get(need) == "open":
                    needs[member].add(need)
        batch_members = {
            batch.id: {item for k in batch.ids if (item := self.identity(k)) is not None}
            for batch in batches
        }
        out = {}
        for batch in batches:
            members = batch_members[batch.id].intersection({*needs, *unjudged, *unknown})
            if not members or not is_open(batch, self.facts):
                continue
            covered = set().union(*(batch_members[d] for d in batch.after if d in batch_members))
            warnings = []
            for member in sorted(members):
                unmet = needs.get(member, set()) - covered
                doubt = member in unjudged or bool(unknown.get(member, set()) - covered)
                if unmet or doubt:
                    warnings.append(UnmetNeed(member, tuple(sorted(unmet)), doubt))
            if warnings:
                out[batch.id] = tuple(warnings)
        return out

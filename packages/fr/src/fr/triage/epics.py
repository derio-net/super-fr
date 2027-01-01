"""Read-time epic membership and order advice. Neither schedules work."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass

from fr.issue_relations import QualifiedIssue
from fr.triage.batch import is_open
from fr.triage.model import (
    Batch,
    EpicIndex,
    Facts,
    Feature,
    Issue,
    Judgements,
    NativeParent,
    issue_key,
)
from fr.triage.sets import is_set_apart


@dataclass(frozen=True)
class Members:
    keys: Sequence[str]
    native: NativeParent | None = None
    charted: bool = False
    """The epic's collected index lists sub-features, whatever the native links say."""

    @property
    def awaiting_design(self) -> bool:
        """An open epic with no child yet: `native` is only ever a complete read."""
        native = self.native
        return (
            native is not None
            and native.state == "open"
            and not native.children
            and not self.charted
        )

    def actionable(self, issue: Issue, facts: Facts) -> bool:
        if self.native is None:
            if issue.state != "open" or issue.key not in self.keys:
                return False
        else:
            if self.native.children.get(f"{issue.repo.lower()}#{issue.number}") != "open":
                return False
            if issue.state != "open":
                # A fresh native read can reopen a carried child. Apply the same
                # intake and owed-work filters as for any other open issue.
                issue = issue.model_copy(update={"state": "open"})
        return not is_set_apart(issue, facts)

    def counts(self, manual_open: set[str]) -> tuple[int, int]:
        """Known open and unknown, with no inference from a missing manual issue."""
        if self.native is None:
            return sum(key in manual_open for key in self.keys), 0
        opened = unknown = 0
        for state in self.native.children.values():
            opened += state == "open"
            unknown += state == "unknown"
        return opened, unknown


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


class EpicRelationships:
    def __init__(self, facts: Facts) -> None:
        self.facts = facts
        self.parents = facts.native_parents()
        self.repos: dict[str, set[str]] = defaultdict(set)
        for repo in facts.repos:
            self.repos[repo.split("/", 1)[1].lower()].add(repo.lower())
        self.visible = {repo.lower() for repo in facts.collected}

    def _identity(self, key: str) -> QualifiedIssue | None:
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
        if feature.source == "ids":
            return Members(feature.ids)
        if feature.epic is None:
            return None
        parent = self._identity(feature.epic)
        if parent is None or parent.repo not in self.visible:
            return None
        native = self.parents.get(str(parent))
        if native is None or not native.complete or native.state == "unknown":
            return None
        keys = []
        for child in sorted(map(QualifiedIssue.parse, native.children)):
            if child.repo not in self.visible:
                return None  # never show a partial group as complete
            key = issue_key(child.repo, child.number)
            keys.append(key if self._identity(key) == child else str(child))
        index = self.facts.epics.get(str(parent))
        return Members(keys, native, charted=index is not None and bool(index.sub_features))

    def checks(self, judgements: Judgements) -> RelationshipChecks:
        ranked = {self._identity(f.epic) for f in judgements.features if f.epic is not None}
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

    def batch_warnings(self, batches: Sequence[Batch]) -> dict[str, tuple[UnmetNeed, ...]]:
        if not self.facts.epics or not batches:
            return {}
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
        # The reconciled native list may be newer than an untouched repo's issue list.
        states.update(native_states)
        unread -= states.keys()  # an issue whose only observed state is unknown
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
            batch.id: {item for k in batch.ids if (item := self._identity(k)) is not None}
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

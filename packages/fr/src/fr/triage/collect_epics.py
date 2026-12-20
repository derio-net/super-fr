"""Collect native relationships independently of an author's epic index."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass
from typing import TYPE_CHECKING, Any

from fr.epic.index import IndexBlockError, find_index
from fr.ghclient import UnsupportedForgeOperation
from fr.issue_relations import QualifiedIssue
from fr.triage.errors import ForgeError
from fr.triage.intake import intake_reason, intake_trusted
from fr.triage.model import EpicIndex, Facts, Issue, NativeParent, RelatedState, TriageConfig

if TYPE_CHECKING:
    from fr.triage.collect import Forge


def _state(raw: object) -> RelatedState:
    return (
        "open"
        if raw in ("OPEN", "open")
        else "closed"
        if raw in ("CLOSED", "closed")
        else "unknown"
    )


def _index(raw: dict[str, Any], config: TriageConfig, viewer: str | None) -> EpicIndex | None:
    body, account = raw.get("body"), raw.get("author")
    author = account.get("login") if isinstance(account, dict) else None
    if (
        not isinstance(body, str)
        or "<!-- fr-epic:" not in body
        or not isinstance(author, str)
        or not author.strip()
    ):
        return None
    # An admission attests to issue text, not authority to prescribe dependencies.
    if intake_reason(author, raw.get("authorAssociation"), (), intake_trusted(config, viewer)):
        return None
    try:
        parsed = find_index(body)
    except IndexBlockError:
        return None
    if parsed is None:
        return None
    return EpicIndex.model_validate(asdict(parsed.data))


def _viewed_parent_index(
    forge: Forge,
    repo: str,
    number: int,
    raw: dict[str, Any],
    config: TriageConfig,
    viewer: str | None,
) -> EpicIndex | None:
    if "authorAssociation" not in raw and "<!-- fr-epic:" in (raw.get("body") or ""):
        author = raw.get("author")
        login = author.get("login") if isinstance(author, dict) else None
        if login and intake_reason(login, None, (), intake_trusted(config, viewer)):
            try:
                raw = {
                    **raw,
                    "authorAssociation": forge.issue_association(repo=repo, number=number),
                }
            except ForgeError, UnsupportedForgeOperation:
                return None
    return _index(raw, config, viewer)


def _carried_open(
    prior: NativeParent | None, carried_repos: frozenset[str]
) -> dict[QualifiedIssue, RelatedState]:
    return {
        child: state
        for key, state in (prior.children.items() if prior else ())
        if state == "open" and (child := QualifiedIssue.parse(key)).repo in carried_repos
    }


@dataclass(frozen=True)
class _ParentRead:
    state: RelatedState
    children: dict[QualifiedIssue, RelatedState] | None


@dataclass(frozen=True)
class RelationshipFacts:
    parents: dict[QualifiedIssue, NativeParent]
    epics: dict[str, EpicIndex]

    def attach(self, issues: list[Issue]) -> dict[str, NativeParent]:
        """Transfer each parent record into its issue when that issue was collected."""
        for pos, issue in enumerate(issues):
            if self.parents or issue.native is not None:
                native = self.parents.pop(QualifiedIssue(issue.repo, issue.number), None)
                if native != issue.native:
                    issues[pos] = issue.model_copy(update={"native": native})
        return {str(key): value for key, value in self.parents.items()}


def collect_relationships(
    forge: Forge,
    records: Iterable[tuple[str, dict[str, Any], RelatedState]],
    issues: Sequence[Issue],
    *,
    repos: Sequence[str],
    refreshed: Sequence[str],
    carried: frozenset[str],
    ranked: Iterable[str],
    previous: Facts | None,
    config: Mapping[str, TriageConfig],
    viewer: str | None,
    read_seen_parent: Callable[[QualifiedIssue], dict[str, Any] | None],
) -> RelationshipFacts:
    scope = {repo.lower(): repo for repo in repos}
    fresh_repos = {repo.lower() for repo in refreshed}
    carried_repos = {repo.lower() for repo in carried}
    old = (
        {QualifiedIssue.parse(key): native for key, native in previous.native_parents().items()}
        if previous is not None
        else {}
    )
    epics = (
        {
            key: index
            for key, index in previous.epics.items()
            if QualifiedIssue.parse(key).repo in carried_repos
        }
        if previous is not None
        else {}
    )
    states: dict[QualifiedIssue, RelatedState] = {}
    counts: dict[QualifiedIssue, int] = {}
    backlinks: dict[QualifiedIssue, QualifiedIssue | None] = {}
    inbound: dict[QualifiedIssue, dict[QualifiedIssue, RelatedState]] = defaultdict(dict)
    candidates = set(old)
    default = TriageConfig()

    for repo, raw, state in records:
        item = QualifiedIssue(repo, raw["number"])
        states[item] = state
        if (count := raw.get("nativeChildCount")) is not None and type(count) is int and count >= 0:
            counts[item] = count
            if count:
                candidates.add(item)
        if "nativeParent" in raw:
            parent = raw["nativeParent"]
            if parent is None:
                backlinks[item] = None
            elif isinstance(parent, str):
                try:
                    identity = QualifiedIssue.parse(parent)
                except ValueError:
                    pass
                else:
                    if identity != item:
                        backlinks[item] = identity
                        if identity.repo in scope:
                            inbound[identity][item] = state
                            candidates.add(identity)
        if (index := _index(raw, config.get(repo, default), viewer)) is not None:
            candidates.add(item)
            epics[str(item)] = index

    # An operator-ranked parent is a bounded candidate even if all its children
    # are closed and no open issue would otherwise bring it into view.
    if ranked_keys := list(ranked):
        by_name: dict[str, list[str]] = defaultdict(list)
        for repo in scope:
            by_name[repo.split("/", 1)[1]].append(repo)
        for key in ranked_keys:
            name, _, number = key.partition("#")
            if len(matches := by_name.get(name, [])) == 1:
                candidates.add(QualifiedIssue(matches[0], int(number)))
    if not candidates:
        return RelationshipFacts({}, epics)

    carried_states = {
        QualifiedIssue(i.repo, i.number): i.state for i in issues if i.repo.lower() in carried_repos
    }
    reads: dict[QualifiedIssue, _ParentRead] = {}
    fresh_owners: dict[QualifiedIssue, set[QualifiedIssue]] = defaultdict(set)
    for parent in sorted(candidates):
        if parent.repo not in fresh_repos:
            continue
        state = states.get(parent, "unknown")
        if parent not in states:
            raw = read_seen_parent(parent)
            if raw is None and parent not in inbound:
                continue  # no positive evidence that a ranked or previously known parent still exists
            if raw is not None:
                state = _state(raw.get("state"))
                if index := _viewed_parent_index(
                    forge,
                    scope[parent.repo],
                    parent.number,
                    raw,
                    config.get(scope[parent.repo], default),
                    viewer,
                ):
                    epics[str(parent)] = index
        try:
            children = {
                child.identity: _state(child.state.value)
                for child in forge.list_sub_issues(repo=scope[parent.repo], number=parent.number)
            }
        except ForgeError, UnsupportedForgeOperation:
            reads[parent] = _ParentRead(state, None)
        else:
            reads[parent] = _ParentRead(state, children)
            for child in children:
                fresh_owners[child].add(parent)

    parents: dict[QualifiedIssue, NativeParent] = {}
    for parent in sorted(candidates):
        prior = old.get(parent)
        read = reads.get(parent)
        raw_children: Mapping[QualifiedIssue, RelatedState]
        if read is not None:
            state = read.state
            complete = read.children is not None and state != "unknown"
            if read.children is not None:
                raw_children = read.children
                if parent in counts and counts[parent] != len(raw_children):
                    complete = False
            else:
                # A failed refresh does not keep a stale complete membership list. An
                # untouched child repo can still supply its earlier positive open evidence.
                raw_children = _carried_open(prior, carried_repos)
        elif parent.repo in carried_repos:
            state = carried_states.get(parent, prior.state if prior else "unknown")
            complete = prior is not None and prior.complete
            raw_children = (
                {QualifiedIssue.parse(k): s for k, s in prior.children.items()} if prior else {}
            )
        elif parent.repo in scope and (parent in inbound or prior is not None):
            state, complete = "unknown", False
            raw_children = _carried_open(prior, carried_repos)
            if not raw_children and parent not in inbound:
                continue
        else:
            # This repo failed its refresh, or is no longer in scope.
            continue

        fresh_list = read is not None and read.children is not None
        children: dict[str, RelatedState] = {}
        for child, known in raw_children.items():
            if child.repo not in scope or child == parent:
                complete = False
                continue
            if child in backlinks and backlinks[child] != parent:
                complete = False
                continue
            owners = fresh_owners.get(child)
            if owners and owners != {parent}:
                complete = False
                if parent not in owners:
                    continue
            live = states.get(child)
            if live is not None:
                if fresh_list and known not in (live, "unknown"):
                    complete = False
                    live = "open" if "open" in (known, live) else live
            elif child.repo not in carried_repos and (
                child.repo not in fresh_repos or not fresh_list
            ):
                # No fresh state from the other endpoint. A newly read open child is
                # still evidence, but an absent or failed refresh cannot prove closure.
                complete = False
                live = "open" if fresh_list and known == "open" else "unknown"
            children[str(child)] = live if live is not None else known
        for child, state_here in inbound.get(parent, {}).items():
            key = str(child)
            if key not in children:
                complete = False
                children[key] = state_here
            elif state_here == "open":
                children[key] = "open"
            if (owners := fresh_owners.get(child)) and owners != {parent}:
                complete = False
        parents[parent] = NativeParent(state=state, complete=complete, children=children)
    return RelationshipFacts(parents, epics)

"""Collect native relationships independently of an author's epic index."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any
from urllib.parse import urlsplit

from fr.epic.index import IndexBlockError, find_index
from fr.ghclient import UnsupportedForgeOperation
from fr.issue_relations import NativeSnapshot, QualifiedIssue
from fr.triage.errors import EpicIdentityError, ForgeError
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


def index_body(raw: dict[str, Any]) -> str | None:
    body = raw.get("body")
    return body if isinstance(body, str) and "<!-- fr-epic:" in body else None


def _index(raw: dict[str, Any], config: TriageConfig, viewer: str | None) -> EpicIndex | None:
    body, account = index_body(raw), raw.get("author")
    author = account.get("login") if isinstance(account, dict) else None
    if body is None or not isinstance(author, str) or not author.strip():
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
    index = EpicIndex.model_validate(parsed.data.payload())
    if config._owner_repo and config.pr_authors:
        # Decide before truncation, including for a parent with no Issue row.
        index._owner_only = (
            intake_reason(
                author, raw.get("authorAssociation"), (), intake_trusted(TriageConfig(), viewer)
            )
            is not None
        )
    return index


def check_view_identity(repo: str, number: int, raw: dict[str, Any]) -> None:
    """A transfer can redirect a single view. Never apply local index trust to it."""
    if raw.get("number", number) != number:
        raise EpicIdentityError(f"{repo}#{number}: mismatched issue number")
    if index_body(raw) is None:
        return
    url = raw.get("url")
    try:
        path = urlsplit(url).path if isinstance(url, str) else ""
    except ValueError:
        path = ""
    if type(raw.get("number")) is not int or path.lower() != f"/{repo.lower()}/issues/{number}":
        raise EpicIdentityError(f"{repo}#{number}: cannot verify the epic issue identity")


def _viewed_parent_index(
    forge: Forge,
    repo: str,
    number: int,
    raw: dict[str, Any],
    config: TriageConfig,
    viewer: str | None,
) -> EpicIndex | None:
    if index_body(raw) is None:
        return None
    if "authorAssociation" not in raw:
        author = raw.get("author")
        login = author.get("login") if isinstance(author, dict) else None
        independent = TriageConfig() if config._owner_repo else config
        if login and intake_reason(login, None, (), intake_trusted(independent, viewer)):
            try:
                raw = {
                    **raw,
                    "authorAssociation": forge.issue_association(repo=repo, number=number),
                }
            except ForgeError, UnsupportedForgeOperation:
                # The login may still qualify for this pass alone.
                return _index(raw, config, viewer)
    return _index(raw, config, viewer)


def _carried_open(
    prior: NativeParent | None, carried_repos: set[str]
) -> dict[QualifiedIssue, RelatedState]:
    return {
        child: state
        for key, state in (prior.children.items() if prior else ())
        if state == "open" and (child := QualifiedIssue.parse(key)).repo in carried_repos
    }


@dataclass(frozen=True)
class _ParentRead:
    children: dict[QualifiedIssue, RelatedState] | None
    complete: bool = False


@dataclass(frozen=True)
class RelationshipFacts:
    parents: dict[QualifiedIssue, NativeParent]
    epics: dict[str, EpicIndex]
    states: dict[QualifiedIssue, RelatedState]

    def attach(self, issues: list[Issue]) -> dict[str, NativeParent]:
        """Use the same fresh state for a child on its own row and in its parent's group."""
        for pos, issue in enumerate(issues):
            if not self.states and not self.parents and issue.native is None:
                continue
            identity = QualifiedIssue(issue.repo, issue.number)
            native = self.parents.pop(identity, None)
            state = self.states.get(identity, "unknown")
            if state not in ("unknown", issue.state):
                issues[pos] = issue.model_copy(
                    update={"native": native, "state": state, "closed_at": None}
                )
            elif native != issue.native:
                issues[pos] = issue.model_copy(update={"native": native})
        return {str(key): value for key, value in self.parents.items()}


def collect_relationships(
    forge: Forge,
    listed: Iterable[tuple[str, dict[str, Any]]],
    issues: Sequence[Issue],
    *,
    viewed: Iterable[tuple[str, dict[str, Any]]],
    failed: set[QualifiedIssue],
    refused: set[QualifiedIssue],
    repos: Sequence[str],
    refreshed: Sequence[str],
    carried: frozenset[str],
    ranked: Iterable[str],
    previous: Facts | None,
    ranked_indexes: Mapping[str, EpicIndex] | None = None,
    config: Mapping[str, TriageConfig],
    viewer: str | None,
    read_seen_parent: Callable[[QualifiedIssue], dict[str, Any]],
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
            if (identity := QualifiedIssue.parse(key)).repo in carried_repos
            and identity not in failed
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

    def ingest(item: QualifiedIssue, raw: dict[str, Any], *, individual: bool) -> None:
        repo = scope[item.repo]
        state: RelatedState = _state(raw.get("state")) if individual else "open"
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
        index = (
            _viewed_parent_index(forge, repo, item.number, raw, config.get(repo, default), viewer)
            if individual
            else _index(raw, config.get(repo, default), viewer)
        )
        if index is not None:
            candidates.add(item)
            epics[str(item)] = index
        elif individual:
            epics.pop(str(item), None)  # A new view supersedes even a carried index.

    for repo, raw in listed:
        ingest(QualifiedIssue(repo, raw["number"]), raw, individual=False)
    for repo, raw in viewed:
        ingest(QualifiedIssue(repo, raw["number"]), raw, individual=True)

    # An operator-ranked parent is a bounded candidate even if all its children
    # are closed and no open issue would otherwise bring it into view.
    ranked_parents: set[QualifiedIssue] = set()
    if ranked_keys := list(ranked):
        by_name: dict[str, list[str]] = defaultdict(list)
        for repo in scope:
            by_name[repo.split("/", 1)[1]].append(repo)
        for key in ranked_keys:
            name, _, number = key.partition("#")
            if len(matches := by_name.get(name, [])) == 1:
                ranked_parents.add(QualifiedIssue(matches[0], int(number)))
        candidates |= ranked_parents
    if not candidates:
        return RelationshipFacts({}, epics, {})

    carried_states: dict[QualifiedIssue, RelatedState] = {
        QualifiedIssue(i.repo, i.number): i.state for i in issues if i.repo.lower() in carried_repos
    }
    reads: dict[QualifiedIssue, _ParentRead] = {}
    fresh_owners: dict[QualifiedIssue, set[QualifiedIssue]] = defaultdict(set)
    disputed = set(failed)
    strangers = set(refused)

    # Finish the bounded view pass before merging any detail states. Each
    # in-scope ancestor reached by native backlink is viewed at most once.
    pending = sorted(candidates.difference(states), reverse=True)
    while pending:
        parent = pending.pop()
        if parent.repo not in fresh_repos or parent in states or parent in disputed:
            continue
        try:
            record = read_seen_parent(parent)
        except ForgeError as exc:
            disputed.add(parent)
            if isinstance(exc, EpicIdentityError):
                strangers.add(parent)
            continue
        ingest(parent, record, individual=True)
        if (ancestor := backlinks.get(parent)) is not None and ancestor.repo in fresh_repos:
            pending.append(ancestor)
    # A ranked epic whose view failed keeps its index from *ranked_indexes* (the previous
    # facts'), so a ranking that names its chart still finds it (roadmap-priority R20); its
    # state stays unknown. One the forge answers for with another item keeps nothing.
    for parent in ranked_parents - states.keys() - strangers:
        if (kept := (ranked_indexes or {}).get(str(parent))) is not None:
            epics.setdefault(str(parent), kept)

    # Reconcile a qualified issue once, even when it is itself a parent, or
    # two fresh lists report it. No ordering of the reads can hide open work.
    def observe(issue: QualifiedIssue, observed: RelatedState) -> None:
        known = states.get(issue)
        if known is not None and known != observed:
            disputed.add(issue)
            observed = "open" if "open" in (known, observed) else "unknown"
        states[issue] = observed

    for parent in sorted(candidates):
        if parent.repo not in fresh_repos or (parent not in states and parent not in inbound):
            continue
        try:
            listing = forge.list_sub_issues(repo=scope[parent.repo], number=parent.number)
        except ForgeError, UnsupportedForgeOperation:
            reads[parent] = _ParentRead(None)
            continue
        if isinstance(listing, NativeSnapshot):
            observe(parent, _state(listing.state.value))
            if listing.children is None:
                reads[parent] = _ParentRead(None)
                continue
            entries = listing.children
        else:
            entries = listing
        listed_children: dict[QualifiedIssue, RelatedState] = {}
        for entry in entries:
            child_state = _state(entry.state.value)
            observe(entry.identity, child_state)
            listed_children[entry.identity] = child_state
            fresh_owners[entry.identity].add(parent)
        reads[parent] = _ParentRead(
            listed_children,
            len(listed_children) == len(entries) == counts.get(parent, len(entries)),
        )

    parents: dict[QualifiedIssue, NativeParent] = {}
    for parent in sorted(candidates):
        prior = old.get(parent)
        read = reads.get(parent)
        raw_children: Mapping[QualifiedIssue, RelatedState]
        if read is not None:
            state = states.get(parent, "unknown")
            complete = read.complete and state != "unknown" and parent not in disputed
            if read.children is not None:
                raw_children = read.children
            else:
                # A failed refresh does not keep a stale complete membership list. An
                # untouched child repo can still supply its earlier positive open evidence.
                raw_children = _carried_open(prior, carried_repos)
        elif parent.repo in carried_repos:
            previous_state: RelatedState = (
                prior.state if prior else carried_states.get(parent, "unknown")
            )
            state = states.get(parent, previous_state)
            complete = (
                prior is not None
                and prior.complete
                and parent not in disputed
                and counts.get(parent, len(prior.children)) == len(prior.children)
            )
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
                if not fresh_list:
                    continue
            owners = fresh_owners.get(child)
            if owners and owners != {parent}:
                complete = False
                if parent not in owners:
                    continue
            live = states.get(child)
            if child in disputed or (
                child.repo not in carried_repos and (child.repo not in fresh_repos or live is None)
            ):
                complete = False
                if live != "open":
                    live = "unknown"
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
    return RelationshipFacts(parents, epics, states)

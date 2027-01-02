"""Collect the facts a triage board is built from (spec §3.B–C).

Pure: every function returns data. No Typer, no printing, no filesystem writes
— the command layer (`fr.commands.triage_cmd`) owns I/O.

`Forge` is the whole of decision d2's seam. `ClientForge` is its one
implementation and the ONLY place `fr.triage` touches a forge: it reads through
a `GhClient` adapter (`fr.hostclient`), so a second forge is that adapter
implementing the reads, not an edit to the collector (spec
2026-10-06-forge-remainder §4.A).
"""

from __future__ import annotations

import sys
from collections.abc import Collection, Iterable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime
from itertools import chain
from typing import Any, Protocol

import yaml
from pydantic import ValidationError

from fr import real_ghclient
from fr.artifacts.paths import KIND_DIRS
from fr.checkstate import verdict_of
from fr.config.space import forge_ref, rel
from fr.gates import OLD_GATE_NAMES, POST_MERGE_OPS_GATE
from fr.ghclient import GhClient, UnsupportedForgeOperation
from fr.hostclient import FORGE_ERRORS
from fr.issue_relations import NATIVE_ISSUE_FIELDS, ChildState, NativeSnapshot, QualifiedIssue
from fr.labels import (
    FR_CLAIMED,
    FR_IN_PROGRESS,
    PASSED_SUFFIX,
    gate_held,
    post_merge_passes,
    release_holds,
)
from fr.triage.admit import content_digest, latest_admit
from fr.triage.claims import read_claims, to_issue_claim
from fr.triage.collect_epics import check_view_identity, collect_relationships, index_body
from fr.triage.errors import EpicIdentityError, ForgeError, SwitchError, TriageError
from fr.triage.intake import ADMIT_UNSUPPORTED, intake_trusted, needs_admit_read, stored_reason
from fr.triage.logins import matches, record_is_bot, typed_login
from fr.triage.model import (
    BATCH_MARKER_PREFIX,
    FACTS_SCHEMA,
    NO_PLAN_EMITTED,
    PLANLESS_CHANGED,
    PLANLESS_UNREAD,
    CursorReader,
    Facts,
    GatedUnread,
    IgnoredClaims,
    InProgressState,
    Issue,
    IssueClaim,
    IssueState,
    PullRequest,
    Scope,
    Skipped,
    StaleInProgress,
    TriageConfig,
    Truncation,
    Unviewed,
    claim_trusted,
    issue_key,
    normalize_key,
    parse_triage_config,
)
from fr.triage.runview import ViewLookup
from fr.triage.scope_config import scope_id
from fr.triage.stage import pr_rank
from fr.triage.timestamps import parse_aware

ISSUE_LIMIT = 1000
PR_LIMIT = 200
REPO_LIMIT = 200
# `author` is who opened an issue: a debt digest counts only from a trusted one (facts 9).
# `authorAssociation` (facts 15, triage-intake R1) is REST's only: `fr.gh.list_issues` drops it
# for the gh CLI, which has no such field, and `_with_associations` reads it another way.
ISSUE_FIELDS = "number,title,labels,createdAt,updatedAt,url,body,author,authorAssociation"
_RELATIONSHIP_FIELDS = ",".join((ISSUE_FIELDS, *NATIVE_ISSUE_FIELDS))
ORIGINS_ISSUE_LIST_FIELDS = (
    real_ghclient.ORIGINS_ISSUE_LIST_FIELDS
)  # origins' own, wider issue fields
BODY_LIMIT = 2000
CONFIG_PATH = rel("triage")
# GitHub's contents API resolves HEAD to the default branch (verified live
# 2026-09-25), so the config read needs no default-branch lookup first.
DEFAULT_BRANCH_REF = "HEAD"
_NOT_FOUND = "HTTP 404"

# (owner login, repo name, issue number), lowercased — the key a closing reference names.
IssueRef = tuple[str, str, int]


class Forge(Protocol):
    """The forge calls triage needs — nothing more."""

    def list_repos(self, *, owner: str, limit: int) -> list[dict[str, Any]]: ...

    def list_issues(
        self,
        *,
        repo: str,
        state: str,
        limit: int,
        fields: str | None = None,
        labels: Sequence[str] | None = None,
    ) -> list[dict[str, Any]]: ...

    def list_sub_issues(
        self, *, repo: str, number: int
    ) -> NativeSnapshot | tuple[ChildState, ...]: ...

    def issue_associations(self, *, repo: str, state: str, limit: int) -> dict[int, str]: ...
    def issue_association(self, *, repo: str, number: int) -> str: ...

    def list_prs(self, *, repo: str, state: str, limit: int) -> list[dict[str, Any]]: ...
    def list_open_prs(self, *, repo: str, limit: int) -> list[dict[str, Any]]: ...
    def list_merged_prs_by_label(
        self, *, repo: str, label: str, limit: int, by_update: bool = False
    ) -> list[dict[str, Any]]: ...

    def list_label_names(self, *, repo: str, prefix: str) -> list[str]: ...

    def view_issue(self, *, repo: str, number: int) -> dict[str, Any]: ...

    def read_file_at_ref(self, *, repo: str, path: str, ref: str) -> str: ...

    def list_issue_comments(self, *, repo: str, number: int) -> list[dict[str, Any]]: ...

    def list_prs_by_head(self, *, repo: str, branch: str) -> list[dict[str, Any]]: ...

    def pr_labels(self, *, repo: str, number: int) -> list[str]: ...

    def vouched_passes(self, *, repo: str, number: int, labels: Sequence[str]) -> list[str]: ...

    def view_pr(self, *, repo: str, number: int) -> dict[str, Any]: ...

    def viewer_login(self) -> str: ...

    def rate_limit(self) -> dict[str, Any]: ...

    def probe(self, path: str, etag: str | None) -> tuple[bool, str | None]: ...

    def repo_visibility(self, *, repo: str) -> str | None: ...


GH_MISSING = (
    "gh (the GitHub CLI) was not found on PATH: install it from https://cli.github.com "
    "and run `gh auth login`"
)


# A forge CLI's own error, and an operation the backend does not implement.
_FAILURES: tuple[type[Exception], ...] = (*FORGE_ERRORS, UnsupportedForgeOperation)
_READ_FAILURES: tuple[type[Exception], ...] = (TriageError, *_FAILURES)


@contextmanager
def _forge_errors() -> Iterator[None]:
    """Translate every way a forge call fails into triage's own `ForgeError`:
    the forge CLI's error, an operation the backend does not implement, and a
    CLI that is not installed at all."""
    try:
        yield
    except _FAILURES as exc:
        raise ForgeError(str(exc)) from exc
    except FileNotFoundError as exc:  # subprocess could not exec `gh` at all
        raise ForgeError(GH_MISSING) from exc


class ClientForge:
    """`Forge` backed by a `GhClient` adapter. Raises only `ForgeError`."""

    def __init__(self, client: GhClient) -> None:
        self._client = client

    @property
    def client(self) -> GhClient:
        """The adapter itself: `fr triage collect` checks the approval label through it
        (merge-train-safety R4); collect's own reads stay behind `Forge`."""
        return self._client

    def list_repos(self, *, owner: str, limit: int) -> list[dict[str, Any]]:
        # Archived repos included: the caller counts the raw list against its limit
        # before dropping them, or a full list with archived repos would not warn.
        with _forge_errors():
            return self._client.list_repos(owner, limit)

    def list_issues(
        self,
        *,
        repo: str,
        state: str,
        limit: int,
        fields: str | None = None,
        labels: Sequence[str] | None = None,
    ) -> list[dict[str, Any]]:
        if fields is None:
            fields = _RELATIONSHIP_FIELDS if state == "open" and not labels else ISSUE_FIELDS
        with _forge_errors():
            return self._client.list_issues(repo, state, limit, fields, labels)

    def list_sub_issues(self, *, repo: str, number: int) -> NativeSnapshot:
        with _forge_errors():
            state, children = self._client.read_issue_children(repo, number)
            return NativeSnapshot(QualifiedIssue(repo, number), state, children)

    def issue_associations(self, *, repo: str, state: str, limit: int) -> dict[int, str]:
        with _forge_errors():
            return self._client.issue_associations(repo, state, limit)

    def issue_association(self, *, repo: str, number: int) -> str:
        with _forge_errors():
            return self._client.issue_association(repo, number)

    def list_prs(self, *, repo: str, state: str, limit: int) -> list[dict[str, Any]]:
        with _forge_errors():
            return self._client.list_prs(repo, state, limit)

    def list_open_prs(self, *, repo: str, limit: int) -> list[dict[str, Any]]:
        with _forge_errors():
            return self._client.list_open_prs(repo, limit)

    def list_merged_prs_by_label(
        self, *, repo: str, label: str, limit: int, by_update: bool = False
    ) -> list[dict[str, Any]]:
        with _forge_errors():
            return self._client.list_merged_prs_by_label(repo, label, limit, by_update=by_update)

    def list_label_names(self, *, repo: str, prefix: str) -> list[str]:
        with _forge_errors():
            return self._client.list_label_names(repo, prefix)

    def view_issue(self, *, repo: str, number: int) -> dict[str, Any]:
        with _forge_errors():
            return self._client.view_issue_record(repo, number, native=True)

    def issue_text(self, *, repo: str, number: int) -> dict[str, Any]:
        """Admission and issue show need the original record, not a relationship query."""
        with _forge_errors():
            return self._client.view_issue_record(repo, number)

    def read_file_at_ref(self, *, repo: str, path: str, ref: str) -> str:
        with _forge_errors():
            return self._client.read_file_at_ref(repo, path, ref)

    # The two batch reads are the adapter's own methods (spec
    # 2026-09-25-triage-batches §3.F), so each has ONE GitHub implementation
    # whether collect or a batch verb calls it.

    def list_issue_comments(self, *, repo: str, number: int) -> list[dict[str, Any]]:
        with _forge_errors():
            return self._client.list_issue_comments(repo, number)

    def list_prs_by_head(self, *, repo: str, branch: str) -> list[dict[str, Any]]:
        with _forge_errors():
            return self._client.list_prs_by_head(repo, branch)

    def pr_labels(self, *, repo: str, number: int) -> list[str]:
        """A PR's label names, read fresh: a merged batch PR's are its gate ledger
        (exit-gates R14), which no list read carries."""
        with _forge_errors():
            return [str(n) for n in self._client.pr_view(repo, number).get("labels") or [] if n]

    def vouched_passes(self, *, repo: str, number: int, labels: Sequence[str]) -> list[str]:
        """Which of a merged PR's pass labels count (`fr.triage.ops_pre_pass.vouched_passes`):
        the gate ledger's own rule, asked for a batch not closed out (only-operator-approves
        R8). A read that fails is a `ForgeError`."""
        from fr.triage.ops_pre_pass import OpsPreUnreadError, vouched_passes

        try:
            return list(vouched_passes(self._client, repo, number, labels))
        except OpsPreUnreadError as exc:
            raise ForgeError(str(exc)) from exc

    def view_pr(self, *, repo: str, number: int) -> dict[str, Any]:
        """One PR's `pr_view` record: a judged PR past the PR list's limit (R11)."""
        with _forge_errors():
            return self._client.pr_view(repo, number)

    def viewer_login(self) -> str:
        with _forge_errors():
            return self._client.viewer_login()

    def rate_limit(self) -> dict[str, Any]:
        with _forge_errors():
            return self._client.rate_limit()

    def probe(self, path: str, etag: str | None) -> tuple[bool, str | None]:
        with _forge_errors():
            return self._client.probe(path, etag)

    def repo_visibility(self, *, repo: str) -> str | None:
        with _forge_errors():
            return self._client.repo_visibility(repo)

    def branch_rules(self, *, repo: str, branch: str) -> Any:
        """The adapter's effective rules of *branch* (`fr.config.protection` judges them)."""
        with _forge_errors():
            return self._client.branch_rules(repo, branch)


def scope_repos(
    forge: Forge, scope: Scope, *, repo_limit: int = REPO_LIMIT
) -> tuple[list[str], list[Truncation]]:
    """The non-archived `OWNER/REPO` slugs in *scope*, sorted, plus any truncation.

    `list_repos` returns archived repos too, so a list that came back exactly
    at its limit is detected on the raw count (review r-p1-repo-cap).
    """
    repos, warnings, _ = _listed_repos(forge, scope, repo_limit=repo_limit)
    return repos, warnings


def _listed_repos(
    forge: Forge, scope: Scope, *, repo_limit: int
) -> tuple[list[str], list[Truncation], dict[str, str]]:
    """`scope_repos`, plus each listed repo's visibility where the repo list carries it
    (an org listing does, cloud-triage §B, p3-r9), lowercased; `{}` for a repo or group."""
    if scope.kind == "repo":
        return [scope.target], [], {}
    if scope.kind == "group":
        return list(scope.repos), [], {}
    raw = forge.list_repos(owner=scope.owner, limit=repo_limit)
    warnings = (
        [Truncation(source="repos", target=scope.owner, limit=repo_limit)]
        if len(raw) == repo_limit
        else []
    )
    kept = [r for r in raw if not r.get("isArchived", False)]
    repos = sorted(f"{scope.owner}/{r['name']}" for r in kept)
    visibility = {
        f"{scope.owner}/{r['name']}": str(r["visibility"]).lower()
        for r in kept
        if isinstance(r.get("visibility"), str) and r["visibility"]
    }
    return repos, warnings, visibility


def _ref(owner: str, name: str, number: int) -> IssueRef:
    """The normalised key: GitHub matches owner and repo names case-insensitively."""
    return (owner.lower(), name.lower(), number)


def parse_prs(repo: str, raw: Iterable[dict[str, Any]]) -> list[tuple[PullRequest, list[IssueRef]]]:
    """Parse `gh pr list` records from *repo* into PRs plus the issues each closes."""
    out: list[tuple[PullRequest, list[IssueRef]]] = []
    for r in raw:
        pr = PullRequest(
            repo=repo,
            number=r["number"],
            title=r["title"],
            state=r["state"],
            is_draft=r["isDraft"],
            created_at=r.get("createdAt"),
            merged_at=r.get("mergedAt"),
            updated_at=r.get("updatedAt"),
            url=r["url"],
            head_ref=r.get("headRefName") or "",
            head_oid=r.get("headRefOid") or "",
            files=[f["path"] for f in r.get("files") or [] if "path" in f],
            # Only a record that carries the field gets a value (super-fr#648).
            checks=_checks(r["statusCheckRollup"] or []) if "statusCheckRollup" in r else None,
            mergeable=(r["mergeable"] or "UNKNOWN") if "mergeable" in r else None,
            merge_state=((r["mergeStateStatus"] or "UNKNOWN") if "mergeStateStatus" in r else None),
            review=r.get("reviewDecision") or None,
            # Only an open-PR record carries labels; None is "never read" (merge-train §A).
            labels=[lb["name"] for lb in r["labels"] or []] if "labels" in r else None,
            author=_login(r),
            cross_repo=r.get("isCrossRepository"),
        )
        refs = [
            _ref(ref["repository"]["owner"]["login"], ref["repository"]["name"], ref["number"])
            for ref in r["closingIssuesReferences"]
        ]
        out.append((pr, refs))
    return out


def _login(raw: dict[str, Any]) -> str | None:
    """The PR author's login; None when the record carries none (never read, or a
    deleted account), which no batch attribution trusts."""
    author = raw.get("author")
    login = author.get("login") if isinstance(author, dict) else None
    return str(login) if login else None


def _latest_runs(raw: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """One entry per check: the most recent run of each (super-fr#1051).

    `statusCheckRollup` lists every run on the head commit, so a check re-run
    green keeps its superseded failure beside it. A check is its workflow plus
    its name (a status context: its context), as `gh pr checks` keys it; an
    entry carrying neither is counted on its own. A run not yet started has no
    real `startedAt` and is the newest, so a queued re-run reads pending rather
    than its predecessor's result. Two runs no timestamp orders keep the worse
    state, never whichever the rollup happened to list last.
    """
    latest: dict[tuple[str, str], tuple[tuple[int, str, int], dict[str, Any]]] = {}
    anonymous: list[dict[str, Any]] = []
    for check in raw:
        name = check.get("name") or check.get("context")
        if not name:
            anonymous.append(check)
            continue
        key = (str(check.get("workflowName") or ""), str(name))
        started = str(check.get("startedAt") or "")
        if started.startswith("0001-"):  # GraphQL's zero time: never started
            started = ""
        done = str(check.get("status") or "COMPLETED").upper() == "COMPLETED"
        severity = _SEVERITY[_bucket(check)]
        rank = (1, "", severity) if not started and not done else (0, started, severity)
        if key not in latest or rank > latest[key][0]:
            latest[key] = (rank, check)
    return [check for _, check in latest.values()] + anonymous


_SEVERITY = {"pass": 0, "pending": 1, "fail": 2}


def _bucket(check: dict[str, Any]) -> str:
    """A check's count bucket: `fr.checkstate`'s verdict, so a cancelled check is pending
    (spec 2026-11-24-ci-economy R3). `SUCCEEDED`/`PASS`/`PASSED` are other forges' passes."""
    state = str(check.get("conclusion") or check.get("state") or "").upper()
    if state in {"SUCCEEDED", "PASS", "PASSED"}:
        return "pass"
    return verdict_of(state)


def _checks(raw: Iterable[dict[str, Any]]) -> dict[str, int]:
    result = {"pass": 0, "fail": 0, "pending": 0}
    for check in _latest_runs(raw):
        result[_bucket(check)] += 1
    return result


def _anchor_file(paths: Iterable[str]) -> tuple[str, str] | None:
    """First spec-like or debug path in anchor priority order, independent of diff order."""
    paths = list(paths)
    for path in paths:
        if path.startswith(f"{KIND_DIRS['spec']}/") and path.endswith(".md"):
            return "spec", path
        if path.startswith(f"{KIND_DIRS['journal-specs']}/") and path.endswith(".md"):
            return "spec", path
        if path.startswith(f"{KIND_DIRS['plan']}/") and path.endswith("/_meta.yaml"):
            return "spec-meta", path
    for path in paths:
        if path.startswith(f"{KIND_DIRS['journal-debug']}/") and path.endswith(".md"):
            return "debug", path
    return None


def _anchor_pr(
    forge: Forge,
    pr: PullRequest,
    raw: dict[str, Any],
    views: ViewLookup | None = None,
) -> PullRequest:
    """Attach a file-derived intent anchor, degrading forge failures to unanchored. When the
    diff names none, a PR whose feature lives off the product branch (quiet, stealth) is
    anchored on the feature's own spec, read through the view *views* gives for its repo
    (spec 2026-12-03-metadata-off-product-branch R4); with no clone, the anchor is unread."""
    if pr.anchor == "issue":
        return pr
    match = _anchor_file(f["path"] for f in raw.get("files") or [] if "path" in f)
    if match is None:
        return _anchor_off_branch(pr, views)
    kind, path = match
    try:
        body = forge.read_file_at_ref(repo=pr.repo, path=path, ref=pr.head_ref)
        return _anchored(pr, kind, path, body)
    except (ForgeError, yaml.YAMLError, AttributeError) as exc:
        return pr.model_copy(update={"anchor_reason": str(exc)})


def _anchored(pr: PullRequest, kind: str, path: str, body: str) -> PullRequest:
    if kind == "spec-meta":
        spec = yaml.safe_load(body).get("spec")
        if not isinstance(spec, str):
            raise ForgeError("plan metadata has no spec reference")
        return pr.model_copy(
            update={"anchor": "spec", "anchor_path": spec, "anchor_body": body[:BODY_LIMIT]}
        )
    return pr.model_copy(
        update={"anchor": kind, "anchor_path": path, "anchor_body": body[:BODY_LIMIT]}
    )


def _anchor_off_branch(pr: PullRequest, views: ViewLookup | None) -> PullRequest:
    """The anchor of a PR whose diff names no intent file: the feature's own files when its
    placement keeps them off the product branch, else "no matching intent file"."""
    from fr.artifacts.paths import REPO as PLACEMENT_REPO
    from fr.settings import SettingsError
    from fr.triage.runview import intent_anchor

    none = pr.model_copy(update={"anchor_reason": "no matching intent file"})
    if views is None:
        return none
    try:
        view = views(pr.repo)
        if view is None:  # a lookup that was asked, with no clone to read: unread, not absent
            return pr.model_copy(
                update={"anchor_reason": f"no clone of {pr.repo}: intent not read"}
            )
        if view.placement == PLACEMENT_REPO:
            return none
        found = intent_anchor(view, pr.head_ref)
        if found is None:
            return none
        return _anchored(pr, *found)
    except (TriageError, SettingsError, yaml.YAMLError, AttributeError) as exc:
        return pr.model_copy(update={"anchor_reason": str(exc)})


def _in_scope(ref: IssueRef, scope: Scope) -> bool:
    owner, name, _ = ref
    if scope.kind == "repo":
        return f"{owner}/{name}" == scope.target.lower()
    if scope.kind == "group":
        return f"{owner}/{name}" in {r.lower() for r in scope.repos}
    return owner == scope.owner.lower()


def _issue_anchored(
    prs: Iterable[tuple[PullRequest, list[IssueRef]]], scope: Scope
) -> list[tuple[PullRequest, list[IssueRef]]]:
    """Mark a PR whose closing reference is in scope with the highest-priority anchor."""
    out: list[tuple[PullRequest, list[IssueRef]]] = []
    for pr, refs in prs:
        ref = next((candidate for candidate in refs if _in_scope(candidate, scope)), None)
        if ref is not None:
            owner, name, number = ref
            pr = pr.model_copy(
                update={"anchor": "issue", "anchor_path": f"{owner}/{name}#{number}"}
            )
        out.append((pr, refs))
    return out


def invert(
    prs: Iterable[tuple[PullRequest, list[IssueRef]]], scope: Scope
) -> dict[IssueRef, list[PullRequest]]:
    """Issue -> PRs, keyed on the REFERENCE's repository, never the PR's (review r2).

    References outside *scope* are dropped. Each issue's PRs are ordered most
    advanced first, ties broken by PR number, newest first. Pure: no forge.
    """
    links: dict[IssueRef, list[PullRequest]] = {}
    for pr, refs in prs:
        for ref in refs:
            if _in_scope(ref, scope):
                links.setdefault(ref, []).append(pr)
    for linked in links.values():
        linked.sort(key=lambda p: (pr_rank(p), -p.number))
    return links


def _body(body: str) -> str:
    """The body kept in facts: `BODY_LIMIT` characters, except a debt digest's, whose
    embedded figures sit at its end and so must survive (to `BODY_READ_LIMIT`)."""
    from fr.debt.render import BODY_READ_LIMIT
    from fr.triage.debt import has_marker

    return body[:BODY_READ_LIMIT] if has_marker(body) else body[:BODY_LIMIT]


def _issue(repo: str, raw: dict[str, Any], prs: list[PullRequest], *, state: IssueState) -> Issue:
    body = raw.get("body") or ""
    return Issue(
        repo=repo,
        number=raw["number"],
        title=raw["title"],
        state=state,
        labels=[label["name"] for label in raw.get("labels") or []],
        url=raw["url"],
        created_at=raw.get("createdAt"),
        updated_at=raw.get("updatedAt"),
        closed_at=raw.get("closedAt"),
        body=_body(body),
        prs=prs,
        author=_typed_login(raw),
        author_association=str(raw.get("authorAssociation") or "").upper() or None,
    )


def _typed_login(raw: dict[str, Any]) -> str | None:
    """The issue author's login with its account type in the spelling (`typed_login`): facts
    and intake keep only the string."""
    author = raw.get("author")
    return typed_login(_login(raw), record_is_bot(author) if isinstance(author, dict) else None)


Associations = dict[str, "dict[int, str] | None"]
"""Per repo, what one `issue_associations` read returned (`None`: it failed), so a collect
reads each repo's associations at most once however many issues need them."""


def _admitted(raw: dict[str, Any], trusted: frozenset[str]) -> bool:
    """Whether R2's login clause already admits *raw*, so its association cannot change the
    outcome. The `ready-fr` label does not: it admits only with an admit marker, which is read
    only when no other clause admits the issue (2026-11-22-triage-hardening R5)."""
    author = raw.get("author")
    is_bot = record_is_bot(author) if isinstance(author, dict) else None
    return matches(_login(raw), is_bot, trusted)


def _association_read(
    forge: Forge, repo: str, limit: int, cache: Associations, state: str = "open"
) -> dict[int, str] | None:
    """The repo's associations (open issues, or *state*'s), read once per collect. A failed
    or unsupported read is one stderr line and caches `None`: the association stays unread,
    never admitted."""
    if repo not in cache:
        try:
            cache[repo] = forge.issue_associations(repo=repo, state=state, limit=limit)
        except ForgeError as exc:
            print(f"fr triage: {repo}: author associations not read: {exc}", file=sys.stderr)
            cache[repo] = None
    return cache[repo]


def _with_association(
    forge: Forge,
    repo: str,
    raw: dict[str, Any],
    trusted: frozenset[str],
    limit: int,
    cache: Associations,
) -> dict[str, Any]:
    """A viewed record with its `authorAssociation` filled in through the per-repo read the
    list path uses (triage-intake R1), when it lacks one and no other clause admits it."""
    if "authorAssociation" in raw or _admitted(raw, trusted):
        return raw
    found = _association_read(forge, repo, limit, cache)
    if found is None or raw.get("number") not in found:
        return raw
    return {**raw, "authorAssociation": found[raw["number"]]}


def _with_associations(
    forge: Forge,
    repo: str,
    issues: list[dict[str, Any]],
    trusted: frozenset[str],
    limit: int,
    cache: Associations,
    state: str = "open",
    *,
    index_trusted: frozenset[str] | None = None,
) -> list[dict[str, Any]]:
    """*issues* with each record's `authorAssociation` filled in where the list lacked it
    (spec 2026-11-17-triage-intake R1).

    One read per repo, and none when every record carries the field or every record without
    it is admitted by its author's login (R2's login clause), so the
    read is made only for an issue whose answer can change the outcome. A failed or
    unsupported read leaves the association unread: never admitted.
    """
    # A grant-only login settles intake, but not whether an index can be saved.
    if all(
        "authorAssociation" in raw
        or _admitted(
            raw, index_trusted if index_trusted is not None and index_body(raw) else trusted
        )
        for raw in issues
    ):
        return issues
    found = _association_read(forge, repo, limit, cache, state)
    if found is None:
        return issues
    return [
        raw
        if "authorAssociation" in raw or raw["number"] not in found
        else {**raw, "authorAssociation": found[raw["number"]]}
        for raw in issues
    ]


def _withhold_untrusted_text(
    issues: list[Issue], config: Mapping[str, TriageConfig], viewer: str | None
) -> list[Issue]:
    """Every issue about to be written with its title and body cleared when intake finds it
    ineligible (spec 2026-11-17-triage-intake R3, 2026-11-22-triage-hardening R1): listed,
    viewed and carried alike, judged on its stored fields, so an outside author's text is
    never kept. Labels, URL, author and the digests stay; the next collect that finds the
    issue eligible stores its text again."""
    out: list[Issue] = []
    for issue in issues:
        reason = stored_reason(issue, config.get(issue.repo, TriageConfig()), viewer)
        withheld = reason and (issue.body or issue.title)
        out.append(issue.model_copy(update={"title": "", "body": ""}) if withheld else issue)
    return out


def _withhold_untrusted_pr_titles(facts: Facts) -> Facts:
    """*facts* with every PR's title cleared unless its author is in the claim-trust set of
    the PR's repo (the user collect ran as, and `pr_authors`), compared case-insensitively;
    a PR whose author was not read keeps none (2026-11-28-triage-privacy R6). Covers every
    PR facts hold: the top-level lists and each issue's linked PRs."""

    default = TriageConfig()

    def keep(pr: PullRequest) -> PullRequest:
        # Withholding a copy must not select that copy for a guarded action.
        trusted = claim_trusted(facts.config.get(pr.repo, default), facts.viewer)
        if not pr.title or matches(pr.author, None, trusted):
            return pr
        return pr.model_copy(update={"title": ""})

    return facts.model_copy(
        update={
            "prs": [keep(p) for p in facts.prs],
            "gated_prs": [keep(p) for p in facts.gated_prs],
            "passed_prs": [keep(p) for p in facts.passed_prs],
            "batch_prs": [keep(p) for p in facts.batch_prs],
            "judged_prs": [keep(p) for p in facts.judged_prs],
            "issues": [
                i.model_copy(update={"prs": [keep(p) for p in i.prs]}) if i.prs else i
                for i in facts.issues
            ],
        }
    )


def _withhold_untrusted(facts: Facts) -> Facts:
    """*facts* with every outsider's text withheld: issue titles and bodies, and PR titles.
    The one pass collect writes through and `load_facts` of an older schema runs
    (2026-11-28-triage-privacy R4, R6)."""
    facts = facts.model_copy(
        update={"issues": _withhold_untrusted_text(facts.issues, facts.config, facts.viewer)}
    )
    return _withhold_untrusted_pr_titles(facts)


def _judged_elsewhere(
    judged: Iterable[str], open_keys: set[str], repos: list[str]
) -> list[tuple[str, int]]:
    """(repo, number) for each judgement key not in the open set, in a collected repo.

    A key naming no collected repo is left for `check` to call orphaned.
    """
    by_name = {repo.split("/", 1)[1].lower(): repo for repo in repos}
    wanted: list[tuple[str, int]] = []
    for key in sorted({normalize_key(k) for k in judged} - open_keys):
        name, _, number = key.rpartition("#")
        repo = by_name.get(name)
        if repo is not None and number.isdigit():
            wanted.append((repo, int(number)))
    return wanted


@dataclass(frozen=True)
class CollectStats:
    """What one collect cost in single-issue reads (gh#911).

    *viewed* counts every `view_issue` call, failures and PR-past-limit answers
    included, plus the `view_pr` call each PR past the list limit then costs (R11);
    *carried* counts judged closed issues taken from the previous facts instead of
    being viewed.
    """

    viewed: int = 0
    carried: int = 0
    # OWNER/REPO -> the top-level `.fr/triage.yaml` keys a lenient read dropped (gh#998)
    ignored: Mapping[str, tuple[str, ...]] = field(default_factory=dict)
    # The repos a partial collect carried, not read (spec 2026-10-12-quota-pacing R10):
    # the one answer the drive's snapshot and ETag promotion both use (p2-r5).
    carried_repos: frozenset[str] = frozenset()


def collect_facts(
    forge: Forge,
    scope: Scope,
    *,
    now: datetime,
    judged: Iterable[str] = (),
    ranked_epics: Iterable[str] = (),
    batch_branches: Iterable[tuple[str, str, datetime]] = (),
    known_batch_prs: Iterable[PullRequest] = (),
    issue_limit: int = ISSUE_LIMIT,
    pr_limit: int = PR_LIMIT,
    repo_limit: int = REPO_LIMIT,
    ledger_branches: Iterable[tuple[str, str, datetime]] = (),
    cursor_at: CursorReader | None = None,
    known_labels: Mapping[tuple[str, int], list[str]] | None = None,
    anchor_views: ViewLookup | None = None,
) -> Facts:
    """`collect_facts_counted` without a carried set: every not-open judged key is viewed."""
    return collect_facts_counted(
        forge,
        scope,
        now=now,
        judged=judged,
        ranked_epics=ranked_epics,
        batch_branches=batch_branches,
        known_batch_prs=known_batch_prs,
        issue_limit=issue_limit,
        pr_limit=pr_limit,
        repo_limit=repo_limit,
        ledger_branches=ledger_branches,
        cursor_at=cursor_at,
        known_labels=known_labels,
        anchor_views=anchor_views,
    )[0]


def _visibility(
    forge: Forge, repos: Iterable[str], listed: Mapping[str, str] | None = None
) -> dict[str, str]:
    """Each repo's visibility (cloud-triage §B, §C): from the repo list where it carried
    it (*listed*, p3-r9), else one `repo_visibility` read per repo, once per collect. A
    repo whose read fails is left out, never guessed: the privacy guard reads a missing
    one live."""
    out: dict[str, str] = {}
    for repo in repos:
        if listed and repo in listed:
            out[repo] = listed[repo]
            continue
        try:
            value = forge.repo_visibility(repo=repo)
        except ForgeError:
            continue
        if value:
            out[repo] = value.lower()
    return out


def collect_facts_counted(
    forge: Forge,
    scope: Scope,
    *,
    now: datetime,
    judged: Iterable[str] = (),
    ranked_epics: Iterable[str] = (),
    batch_branches: Iterable[tuple[str, str, datetime]] = (),
    known_batch_prs: Iterable[PullRequest] = (),
    issue_limit: int = ISSUE_LIMIT,
    pr_limit: int = PR_LIMIT,
    repo_limit: int = REPO_LIMIT,
    carried: Iterable[Issue] = (),
    only: Iterable[str] | None = None,
    previous: Facts | None = None,
    ledger_branches: Iterable[tuple[str, str, datetime]] = (),
    cursor_at: CursorReader | None = None,
    known_labels: Mapping[tuple[str, int], list[str]] | None = None,
    anchor_views: ViewLookup | None = None,
) -> tuple[Facts, CollectStats]:
    """Build the facts for *scope*: two bulk calls per repo, inverted.

    *carried* is the previous facts' issues: a judged key that is not open now
    and was CLOSED there is taken from it instead of viewed (gh#911) — closed is
    terminal for the board, and its PR links are recomputed from this pass. A
    repo whose open-issue list was truncated carries nothing: a key missing from
    a cut-short list is not known to have left it, so each is viewed again.

    In org scope a repo whose lists, config or comment reads fail — or whose
    `.fr/triage.yaml` is invalid — is recorded under `skipped` and the rest
    still collect; in repo scope the one repo failing is the error, and
    in org scope so is collecting no repo at all (review r-p2-empty).
    Every config is read leniently (R4): an unknown top-level key is dropped and
    named in the stats' `ignored`, never refused; an invalid value still fails.
    Each *judged* key no longer open costs one `view_issue`, so the extra
    calls are bounded by the judgements, never by the backlog. The batch
    extras are bounded the same way (spec 2026-09-25-triage-batches §3.F): one
    config read per repo, one comment read per `fr:in-progress` issue, and one
    head-branch lookup per *batch_branches* entry — `(repo name, branch,
    dispatched at)` of each batch whose last event is a dispatch — that no
    collected PR of that dispatch is on and that is not already terminal:
    a merged or closed PR of that dispatch in *known_batch_prs* (the previous
    facts' `batch_prs`) is carried over instead of looked up again (review
    r2p-f3), so a finished batch costs nothing on later collects.

    *only* with *previous* is a partial collect (spec 2026-10-12-quota-pacing R10): a
    repo of *previous* outside *only* is not read at all. Its issues, unlinked PRs,
    batch PRs, config and judged keys are carried from *previous*; the repo
    list and the viewer too; never its visibility, which the privacy guard then reads
    live. Each issue's PR links are this pass's, plus the previous
    links whose PR lives in a carried repo, so a cross-repo link survives whichever side
    was read. A repo *previous* skipped is read regardless: it has nothing to carry.
    *only* None (or no *previous*) is the full collect, unchanged.

    *ledger_branches* are `(repo name, branch, dispatched at)` of the batches not yet
    finished (exit-gates §D Facts): each one's MERGED PR has its labels read once (the
    gate ledger, which no list read carries), and each one's OPEN PR gets the run
    cursor's position at its head from *cursor_at* (the command layer's `gitseam`
    reader; None reads no cursor). A carried repo is not read for either. A merged PR in
    *known_labels* (the previous facts read it with no gate held) is not read again.
    """
    keep = _carry_set(only, previous)
    if keep and previous is not None:
        from fr.triage.config_trust import shared_view

        # An in-process caller can supply the live previous pass instead of facts.json.
        previous = shared_view(previous)
        repos = list(previous.repos)
        warnings = [w for w in previous.warnings if w.source == "repos" or w.target in keep]
        listed_visibility: dict[str, str] = {}
        viewer = previous.viewer or forge.viewer_login() or None
    else:
        keep = frozenset()
        repos, warnings, listed_visibility = _listed_repos(forge, scope, repo_limit=repo_limit)
        viewer = forge.viewer_login() or None
    skipped: list[Skipped] = []
    collected: list[str] = []
    raw_issues: list[tuple[str, dict[str, Any]]] = []
    parsed_prs: list[tuple[PullRequest, list[IssueRef]]] = []
    open_prs: list[tuple[PullRequest, list[IssueRef]]] = []
    # Every PR either list returned, by judgement key: a judged PR is not an
    # issue, and must never reach `view_issue`, which answers for PRs too (gh#902).
    listed_prs: dict[str, PullRequest] = {}
    config: dict[str, TriageConfig] = {}
    associations: Associations = {}
    ignored: dict[str, tuple[str, ...]] = {}
    comment_facts: dict[tuple[str, int], CommentFacts] = {}
    open_cut: set[str] = set()  # repos whose open-PR list returned `pr_limit` records
    closed_hits: list[StaleInProgress] = []
    gated: list[PullRequest] = []
    gated_unread: list[GatedUnread] = []
    passed: list[PullRequest] = []
    passed_cut: dict[str, str] = {}
    counted_before = {  # only-operator-approves R8: a count carried while the PR is unchanged
        (p.repo, p.number): p for p in [*previous.gated_prs, *previous.passed_prs]
    } if previous is not None else {}  # fmt: skip
    for repo in repos:
        if repo in keep:
            continue
        try:
            issues = forge.list_issues(repo=repo, state="open", limit=issue_limit)
            prs = forge.list_prs(repo=repo, state="all", limit=pr_limit)
            current = forge.list_open_prs(repo=repo, limit=pr_limit)
            if len(current) >= pr_limit:
                open_cut.add(repo)  # a reopened PR may sit past the cut (R10)
            repo_config, dropped = read_config_lenient(forge, repo)
            trusted = claim_trusted(repo_config or TriageConfig(), viewer)
            issues = _with_associations(
                forge,
                repo,
                issues,
                intake_trusted(repo_config or TriageConfig(), viewer),
                issue_limit,
                associations,
                index_trusted=(
                    intake_trusted(TriageConfig(), viewer)
                    if repo_config and repo_config._owner_repo and repo_config.pr_authors
                    else None
                ),
            )
            # Kept local until the repo succeeds: a later claim-read failure skips the repo,
            # and none of its issues may then reach facts (review p1-r2).
            repo_comments = {
                (repo, raw["number"]): _comment_facts(
                    forge,
                    repo,
                    raw,
                    trusted,
                    pr_authors=(repo_config or TriageConfig()).pr_authors,
                )
                for raw in issues
            }
        except TriageError as exc:
            # A forge failure, or a config the repo's owner broke (review r2p-f4):
            # either way that one repo is skipped in org scope, never the collect.
            if scope.kind == "repo":
                raise
            skipped.append(Skipped(repo=repo, reason=str(exc)))
            continue
        collected.append(repo)
        comment_facts.update(repo_comments)
        closed_hits.extend(_closed_in_progress(forge, repo, scope, trusted, issue_limit, warnings))
        gated_found, gated_miss, passed_found, cut = _gated_prs(
            forge, repo, pr_limit, warnings, counted_before
        )
        gated.extend(gated_found)
        passed.extend(passed_found)
        gated_unread.extend(gated_miss)
        if cut is not None:
            passed_cut[repo] = cut
        if repo_config is not None:
            config[repo] = repo_config
        if dropped:
            ignored[repo] = dropped
        if len(issues) == issue_limit:
            warnings.append(Truncation(source="issues", target=repo, limit=issue_limit))
        if len(prs) == pr_limit:
            warnings.append(Truncation(source="prs", target=repo, limit=pr_limit))
        raw_issues.extend((repo, i) for i in issues)
        for pr, _ in [*parse_prs(repo, prs), *parse_prs(repo, current)]:
            listed_prs.setdefault(issue_key(pr.repo, pr.number), pr)
        parsed_prs.extend(_issue_anchored(parse_prs(repo, prs), scope))
        parsed_open = _issue_anchored(parse_prs(repo, current), scope)
        open_prs.extend(
            (_anchor_pr(forge, pr, raw, anchor_views), refs)
            for (pr, refs), raw in zip(parsed_open, current, strict=True)
        )
    if not collected and not keep:
        # Nothing to show is an error, never an empty board: an empty facts.json
        # would render as a clean backlog (spec §3.C, review r-p2-empty). Repo
        # scope already raised above; this is org scope.
        if skipped:
            reasons = "; ".join(f"{s.repo}: {s.reason}" for s in skipped)
            of = "the group" if scope.kind == "group" else scope.owner
            raise ForgeError(f"no repo of {of} could be read — {reasons}")
        raise ForgeError(f"{scope.owner} has no non-archived repos to triage")
    parsed_prs = join_open(parsed_prs, [pr for pr, _ in open_prs])
    links = invert(parsed_prs, scope)
    kept = _kept_links(previous, keep)

    def linked(repo: str, number: int) -> list[PullRequest]:
        owner, name = repo.split("/", 1)
        ref = _ref(owner, name, number)
        fresh = links.get(ref, [])
        if ref not in kept:
            return fresh
        both = {(p.repo, p.number): p for p in [*fresh, *kept[ref]]}
        return sorted(both.values(), key=lambda p: (pr_rank(p), -p.number))

    out = [
        _issue(repo, i, linked(repo, i["number"]), state="open").model_copy(
            update=comment_facts.get((repo, i["number"]), CommentFacts()).issue_update()
        )
        for repo, i in raw_issues
    ]
    ignored_claims = [
        IgnoredClaims(repo=repo, number=number, authors=found.ignored)
        for (repo, number), found in comment_facts.items()
        if found.ignored
    ]
    prior = previous if keep else None
    if prior is not None:
        config.update({r: c for r, c in prior.config.items() if r in keep})
        out.extend(
            i.model_copy(update={"prs": linked(i.repo, i.number)})
            for i in prior.issues
            if i.repo in keep and i.state == "open"
        )
    open_keys = {i.key for i in out}
    carry = {(i.repo.lower(), i.number): i for i in carried if i.state == "closed"}
    truncated = {w.target for w in warnings if w.source == "issues"}
    viewed = carried_n = 0
    unviewed: list[Unviewed] = []
    unviewed_issues: set[QualifiedIssue] = set()
    refused_issues: set[QualifiedIssue] = set()
    judged_prs: list[PullRequest] = []
    raw_viewed: list[tuple[str, dict[str, Any]]] = []
    finished_prs = {
        (p.repo.lower(), p.number): p
        for p in (previous.judged_prs if previous else [])
        # A CLOSED PR may have been reopened past a cut open-PR list: view it again (R10).
        if p.state == "MERGED" or (p.state == "CLOSED" and p.repo not in open_cut)
    }
    for repo, number in _judged_elsewhere(judged, open_keys, [*collected, *sorted(keep)]):
        if prior is not None and repo in keep:
            known = _carried_judgement(prior, issue_key(repo, number))
            if isinstance(known, PullRequest):
                judged_prs.append(known)
                continue
            if isinstance(known, Issue):
                out.append(known.model_copy(update={"prs": linked(repo, number)}))
                carried_n += 1
                continue
        if (listed := listed_prs.get(issue_key(repo, number))) is not None:
            judged_prs.append(listed)
            continue
        if (done := finished_prs.get((repo.lower(), number))) is not None:
            judged_prs.append(done)
            continue
        if repo not in truncated and (hit := carry.get((repo.lower(), number))) is not None:
            out.append(
                hit.model_copy(
                    update={"prs": linked(repo, number), "dispatch_marker_at": None, "claims": []}
                )
            )
            carried_n += 1
            continue
        viewed += 1
        try:
            raw = forge.view_issue(repo=repo, number=number)
            check_view_identity(repo, number, raw)
        except ForgeError as exc:
            # Deleted, rate-limited, 5xx or no access — indistinguishable here, so
            # recorded, never dropped: `check` must not call it orphaned (r-p2-unviewed).
            unviewed.append(Unviewed(key=issue_key(repo, number), reason=str(exc)))
            if number > 0:  # Older judgement keys can name #0, never a native issue.
                unviewed_issues.add(QualifiedIssue(repo, number))
                if isinstance(exc, EpicIdentityError):
                    refused_issues.add(QualifiedIssue(repo, number))
            continue
        if "/pull/" in str(raw.get("url", "")):
            # A PR past the PR list's limit: `gh issue view` resolves it anyway (R11).
            viewed += 1  # the second single read this PR costs
            try:
                view = forge.view_pr(repo=repo, number=number)
            except ForgeError as exc:
                unviewed.append(Unviewed(key=issue_key(repo, number), reason=str(exc)))
                continue
            judged_prs.append(
                PullRequest(
                    repo=repo,
                    number=number,
                    title=str(raw.get("title", "")),
                    state=str(view.get("state", "OPEN")).upper(),  # type: ignore[arg-type]
                    is_draft=bool(view.get("draft")),
                    url=str(raw["url"]),
                    head_ref=str(view.get("head_ref") or ""),
                    author=_login(raw),
                )
            )
            continue
        state: IssueState = "open" if str(raw.get("state", "")).upper() == "OPEN" else "closed"
        raw = _with_association(
            forge,
            repo,
            {"number": number, **raw},
            intake_trusted(config.get(repo, TriageConfig()), viewer),
            issue_limit,
            associations,
        )
        raw_viewed.append((repo, raw))
        trusted_here = intake_trusted(config.get(repo, TriageConfig()), viewer)
        admission = _comment_facts(
            forge,
            repo,
            raw,
            trusted_here,
            claims=False,
            pr_authors=config.get(repo, TriageConfig()).pr_authors,
        )
        out.append(
            _issue(repo, raw, linked(repo, number), state=state).model_copy(
                update={
                    "admit_read": admission.admit_read,
                    "admit_digest": admission.admit_digest,
                    "admit_unread": admission.admit_unread,
                    "content_digest": admission.content_digest,
                }
            )
        )

    def view_parent(parent: QualifiedIssue) -> dict[str, Any]:
        nonlocal viewed
        viewed += 1
        raw = forge.view_issue(repo=scope_repos_by_name[parent.repo], number=parent.number)
        check_view_identity(parent.repo, parent.number, raw)
        if "/pull/" in str(raw.get("url", "")):
            raise EpicIdentityError(f"{parent}: a pull request, not an issue")
        return raw

    scope_repos_by_name = {r.lower(): r for r in collected}
    relationships = collect_relationships(
        forge,
        raw_issues,
        out,
        viewed=raw_viewed,
        failed=unviewed_issues,
        refused=refused_issues,
        repos=repos,
        refreshed=collected,
        carried=keep,
        ranked=ranked_epics,
        ranked_indexes=previous.epics if previous is not None else {},
        previous=prior,
        config=config,
        viewer=viewer,
        read_seen_parent=view_parent,
    )
    other_parents = relationships.attach(out)
    # Keep active links even on a completed parent. A later partial refresh
    # can reopen its children without reading the PR's repository again.
    if open_prs and any(i.native is not None for i in out):
        active = invert(open_prs, scope)
        for pos, issue in enumerate(out):
            owner, name = issue.repo.split("/", 1)
            active_links = active.get(_ref(owner, name, issue.number))
            if active_links and issue.native is not None:
                joined = {(p.repo, p.number): p for p in chain(issue.prs, active_links)}
                out[pos] = issue.model_copy(
                    update={"prs": sorted(joined.values(), key=lambda p: (pr_rank(p), -p.number))}
                )
    linked_prs = {(p.repo, p.number) for issue in out for p in issue.prs}
    unlinked = [
        p
        for p, refs in open_prs
        if not any(_in_scope(ref, scope) for ref in refs) and (p.repo, p.number) not in linked_prs
    ]
    if prior is not None:
        unlinked += [p for p in prior.prs if p.repo in keep]
        ignored_claims += [c for c in prior.ignored_claims if c.repo in keep]
    batch_prs = _batch_prs(
        forge,
        batch_branches,
        collected,
        seen=[*linked_prs_all(out), *unlinked],
        known=list(known_batch_prs),
    )
    if prior is not None:
        batch_prs += [p for p in prior.batch_prs if p.repo in keep]
    if prior is not None:
        gated += [p for p in prior.gated_prs if p.repo in keep]
        passed += [p for p in prior.passed_prs if p.repo in keep]
        passed_cut.update({r: c for r, c in prior.passed_cut.items() if r in keep})
        gated_unread += [u for u in prior.gated_unread if u.repo in keep]
    in_facts = {(p.repo, p.number) for p in [*linked_prs_all(out), *unlinked, *batch_prs]}
    judged_prs = [p for p in judged_prs if (p.repo, p.number) not in in_facts]
    every = [*linked_prs_all(out), *unlinked, *batch_prs, *judged_prs]
    counted_now = {(p.repo, p.number): p for p in [*gated, *passed]}
    ledger = _ledger_reads(
        forge, every, ledger_branches, collected, cursor_at, known_labels or {}, keep, counted_now
    )
    if ledger:
        out = [i.model_copy(update={"prs": [ledger.get((p.repo, p.number), p) for p in i.prs]})
               for i in out]  # fmt: skip
        unlinked, batch_prs, judged_prs = (
            [ledger.get((p.repo, p.number), p) for p in group]
            for group in (unlinked, batch_prs, judged_prs)
        )
    facts = Facts(
        schema=FACTS_SCHEMA,
        scope=scope.name,
        kind=scope.kind,
        collected_at=now.isoformat(timespec="seconds"),
        repos=repos,
        issues=out,
        prs=unlinked,
        skipped=skipped,
        unviewed=unviewed,
        warnings=warnings,
        batch_prs=batch_prs,
        judged_prs=judged_prs,
        config=config,
        viewer=viewer,
        # Never carried: the privacy guard trusts a recorded visibility and reads a missing
        # one live, so a carried "public" could outlive the repo going private (R10).
        visibility=_visibility(forge, collected, listed_visibility),
        stale_in_progress=closed_hits,
        config_ignored={r: list(keys) for r, keys in ignored.items()},
        gated_prs=gated,
        gated_unread=gated_unread,
        passed_prs=passed,
        passed_cut=passed_cut,
        ignored_claims=ignored_claims,
        other_parents=other_parents,
        epics=relationships.epics,
    )
    return _withhold_untrusted(facts), CollectStats(
        viewed=viewed, carried=carried_n, ignored=ignored, carried_repos=keep
    )


GATE_LABELS = (
    "gate:tester",
    f"gate:{POST_MERGE_OPS_GATE}",
    "gate:ops-pre",  # l-errors-r5: merged with ops-pre unpassed holds a final (R29a)
    *(f"gate:{old}" for old in OLD_GATE_NAMES),  # R29b: a PR labelled before the split
)


def _gate_label_names(forge: Forge, repo: str) -> tuple[list[str], list[str]]:
    """`(holds, passes)`: `GATE_LABELS` plus every held env-instance label *repo* defines
    (`gate:tester@prod`; spec 2026-11-29-tester-gate-walker R5), and the post-merge pass
    labels of those instances that *repo* defines (only-operator-approves R8). The forge
    matches a label name exactly, so a PR held only by an env instance is found by that
    instance's own label, and one whose hold label was swapped for its pass by the pass. A
    name that is no gate instance is not read."""
    from fr.gates import GateInstance, read_old_gate
    from fr.labels import malformed_holds

    scoped: list[str] = []
    passes: list[str] = []
    for name in forge.list_label_names(repo=repo, prefix="gate:"):
        text = name.removeprefix("gate:")
        if malformed_holds([name]):  # l-errors-r5: a malformed hold holds a final (#1833)
            scoped.append(name)
            continue
        hold = text.removesuffix(PASSED_SUFFIX)
        if "@" not in hold and hold not in {g.removeprefix("gate:") for g in GATE_LABELS}:
            continue
        try:
            GateInstance.parse(read_old_gate(hold))  # an old label is read too (R29b)
        except ValueError:
            continue
        if hold != text:
            passes.extend(post_merge_passes([name]))
        elif "@" in hold:
            scoped.append(name)
    return [*GATE_LABELS, *sorted(set(scoped))], sorted(set(passes))


def _gated_prs(
    forge: Forge,
    repo: str,
    limit: int,
    warnings: list[Truncation],
    known: Mapping[tuple[str, int], PullRequest],
) -> tuple[list[PullRequest], list[GatedUnread], list[PullRequest], str | None]:
    """The merged PRs of *repo* still holding a gate (gate-backfill §I): one read per gate
    label, a PR holding both kept once, only those `release_holds` says hold a final; apart,
    those that carry a post-merge pass label and hold nothing by their labels (review t8-a2,
    only-operator-approves R8: the waiting list holds one again when its pass does not
    count), from the same reads and one read per pass label, newest update first; and the
    update time a pass-label read that returned its limit reached back to (the latest of them,
    `unknown` when a record has none), None when none did. A PR merged after a time was updated
    after it, so a cut list holds every such PR exactly when it reached back to that time.
    A hold read that returns its
    limit is a truncation; a failed read (or a backend without it) is recorded as unread, never
    fatal and never an empty answer: the PRs read before it are kept beside that. Each listed PR
    that carries a pass label has its passes counted (`passes_counted`, `_count`); a failed read
    is None, unknown."""
    found: dict[int, PullRequest] = {}
    passed: dict[int, PullRequest] = {}
    cuts: list[str] = []
    unread: list[GatedUnread] = []

    def keep(raw: list[dict[str, Any]]) -> list[PullRequest]:
        listed = [pr for pr, _ in parse_prs(repo, raw)]
        for pr in listed:
            if release_holds(pr.labels):  # l-errors-r5: as `fr release status` counts
                found.setdefault(pr.number, pr)
            elif post_merge_passes(pr.labels):
                passed.setdefault(pr.number, pr)
        return listed

    try:
        holds, passes = _gate_label_names(forge, repo)
        for label in holds:
            raw = forge.list_merged_prs_by_label(repo=repo, label=label, limit=limit)
            if len(raw) == limit:
                warnings.append(Truncation(source="gated-prs", target=repo, limit=limit))
            keep(raw)
        for label in passes:  # newest update first: a PR merged later was updated later
            raw = forge.list_merged_prs_by_label(repo=repo, label=label, limit=limit,
                                                 by_update=True)  # fmt: skip
            keep(raw)
            if len(raw) == limit:
                times = [str(r.get("updatedAt") or "") for r in raw]
                cuts.append(min(times) if all(times) else UNKNOWN_CUT)
    except ForgeError as exc:
        cause = exc.__cause__
        backend = cause.backend if isinstance(cause, UnsupportedForgeOperation) else None
        unread.append(GatedUnread(repo=repo, why=str(exc), unsupported_backend=backend))
    cut = (UNKNOWN_CUT if UNKNOWN_CUT in cuts else max(cuts)) if cuts else None
    for listed in (found, passed):
        for number, pr in listed.items():
            if post_merge_passes(pr.labels):
                listed[number] = pr.model_copy(
                    update={"passes_counted": _count(forge, pr, known.get((repo, number)))}
                )
    ordered = sorted(found.values(), key=lambda p: p.number)
    return ordered, unread, sorted(passed.values(), key=lambda p: p.number), cut


def _count(forge: Forge, pr: PullRequest, before: PullRequest | None) -> list[str] | None:
    """*pr*'s pass labels that count: *before*'s answer when it counted every one and the PR is
    unchanged, else read (`Forge.vouched_passes`); None when that read fails. An answer that
    counted less is read again on each pass: the repo's settings or a login's access can make
    a pass count while the PR stays as it is."""
    if (
        before is not None and before.passes_counted is not None and pr.updated_at
        and before.updated_at == pr.updated_at and before.labels == pr.labels
        and set(post_merge_passes(pr.labels)) <= set(before.passes_counted)
    ):  # fmt: skip
        return list(before.passes_counted)
    try:
        return forge.vouched_passes(repo=pr.repo, number=pr.number, labels=pr.labels or [])
    except ForgeError as exc:
        print(f"fr triage: {pr.repo}#{pr.number}: gate passes not read: {exc}", file=sys.stderr)
        return None


UNKNOWN_CUT = "unknown"
"""`Facts.passed_cut` for a pass-label read at its limit with a record of no update time."""


def _ledger_reads(
    forge: Forge,
    prs: Iterable[PullRequest],
    branches: Iterable[tuple[str, str, datetime]],
    collected: Sequence[str],
    cursor_at: CursorReader | None,
    known: Mapping[tuple[str, int], list[str]],
    carried: frozenset[str],
    judged: Mapping[tuple[str, int], PullRequest] | None = None,
) -> dict[tuple[str, int], PullRequest]:
    """(repo, number) -> the PR with its gate-ledger labels (merged) or its cursor
    position (open), for every PR of a *branches* entry this pass read (§D Facts). One
    label read per merged PR; a failed read leaves `labels` unread (None), never empty."""
    by_name = {repo.split("/", 1)[1].lower(): repo for repo in collected}
    wanted = {(by_name[n.lower()], b, at) for n, b, at in branches if n.lower() in by_name}
    out: dict[tuple[str, int], PullRequest] = {}
    for pr in prs:
        key = (pr.repo, pr.number)
        if key in out:
            continue
        if pr.repo in carried and pr.cursor and pr.cursor.planless_debug:
            # Even facts-25 can come from an older client. Recheck the exact claim
            # against the placement, not the forge. Never upgrade a carried verdict.
            checked = cursor_at(pr) if cursor_at else None
            if not checked or checked.read != "read" or checked.position != pr.cursor:
                # Its doubt is what the recheck met, never "no plan": nobody read that now,
                # and `fr ops gate`, which that doubt names, passes no planless fix.
                doubt = pr.cursor.pre_ops_unread
                if doubt == NO_PLAN_EMITTED:
                    again = checked.position if checked and checked.read == "read" else None
                    doubt = PLANLESS_UNREAD
                    if again is not None:  # a plan with no pre-merge op holds nothing itself
                        doubt = again.pre_ops_unread if again.pre_ops else PLANLESS_CHANGED
                held = pr.cursor.model_copy(
                    update={"planless_debug": None, "pre_ops_unread": doubt}
                )
                out[key] = pr.model_copy(update={"cursor": held})
            continue
        if not any(
            pr.repo == r and pr.head_ref == b and _created_since(pr, at) for r, b, at in wanted
        ):
            continue
        if pr.state == "MERGED" and key in known and not gate_held(known[key]):
            # settled (no gate held, or every one passed and counted): never read again (p4-r7)
            labels = list(known[key])
            counted = list(post_merge_passes(labels))
            out[key] = pr.model_copy(update={"labels": labels, "passes_counted": counted})
        elif pr.state == "MERGED":
            try:
                labels = forge.pr_labels(repo=pr.repo, number=pr.number)
            except ForgeError as exc:
                print(f"fr triage: {pr.repo}#{pr.number}: labels not read: {exc}", file=sys.stderr)
                continue
            counted = None
            same = (judged or {}).get(key)  # R8: this pass's count of the same labels, if any
            if same is not None and same.labels == labels and same.passes_counted is not None:
                counted = list(same.passes_counted)
            elif post_merge_passes(labels):  # a pass label counts by the one rule, read here
                try:
                    counted = forge.vouched_passes(repo=pr.repo, number=pr.number, labels=labels)
                except ForgeError as exc:
                    print(f"fr triage: {pr.repo}#{pr.number}: gate passes not read: {exc}",
                          file=sys.stderr)  # fmt: skip
            out[key] = pr.model_copy(update={"labels": labels, "passes_counted": counted})
        elif pr.state == "OPEN" and cursor_at is not None:
            got = cursor_at(pr)
            out[key] = pr.model_copy(update={"cursor": got.position, "cursor_read": got.read,
                                             "cursor_detail": got.detail or None})  # fmt: skip
    return out


def _carry_set(only: Iterable[str] | None, previous: Facts | None) -> frozenset[str]:
    """The repos a partial collect carries (R10): *previous*'s, outside *only*, that
    *previous* read. Empty for a full collect."""
    if only is None or previous is None:
        return frozenset()
    named, skipped = set(only), {s.repo for s in previous.skipped}
    return frozenset(r for r in previous.repos if r not in named and r not in skipped)


def _kept_links(previous: Facts | None, carry: frozenset[str]) -> dict[IssueRef, list[PullRequest]]:
    """Each previous issue's links whose PR lives in a carried repo: no read this pass
    can recompute them, so they are kept (R10)."""
    if previous is None or not carry:
        return {}
    kept: dict[IssueRef, list[PullRequest]] = {}
    for issue in previous.issues:
        prs = [p for p in issue.prs if p.repo in carry]
        if prs:
            owner, name = issue.repo.split("/", 1)
            kept[_ref(owner, name, issue.number)] = prs
    return kept


def _carried_judgement(previous: Facts, key: str) -> Issue | PullRequest | None:
    """What *previous* knew of a judged key of a carried repo: a PR or the issue; None
    when it never saw the key, which is viewed. A key *previous* could not view is never
    carried (p2-r2): its reason may be a rate limit, and carrying that would end every
    partial pass on it until the next full one."""
    for pr in [
        *previous.judged_prs,
        *previous.prs,
        *previous.batch_prs,
        *linked_prs_all(previous.issues),
    ]:
        if issue_key(pr.repo, pr.number) == key:
            return pr
    for issue in previous.issues:
        if issue.key == key:
            return issue
    return None


def linked_prs_all(issues: Iterable[Issue]) -> list[PullRequest]:
    """Every PR linked to one of *issues*."""
    return [p for issue in issues for p in issue.prs]


def join_open(
    prs: Iterable[tuple[PullRequest, list[IssueRef]]], open_prs: Iterable[PullRequest]
) -> list[tuple[PullRequest, list[IssueRef]]]:
    """Fill each PR from the open-PR record with the same (repo, number) (spec §3.F).

    A linked PR comes from `list_prs(state=all)`, whose fields carry no files,
    head oid, labels, checks or merge state; the open-PR list carries all of them. A
    batch PR is always linked, so without this join it would have none.
    """
    by_id = {(p.repo, p.number): p for p in open_prs}
    out: list[tuple[PullRequest, list[IssueRef]]] = []
    for pr, refs in prs:
        rec = by_id.get((pr.repo, pr.number))
        if rec is not None:
            pr = pr.model_copy(
                update={
                    "files": rec.files,
                    "labels": rec.labels if rec.labels is not None else pr.labels,
                    "head_oid": rec.head_oid,
                    "checks": rec.checks,
                    "mergeable": rec.mergeable,
                    "merge_state": rec.merge_state,
                    "review": rec.review,
                }
            )
        out.append((pr, refs))
    return out


def read_config_lenient(forge: Forge, repo: str) -> tuple[TriageConfig | None, tuple[str, ...]]:
    """*repo*'s `.fr/triage.yaml` at its default branch, and the top-level keys it ignored.

    None when it has no file (404): the defaults. An unknown top-level key is dropped
    and named, never refused (R4); a known key with a bad value, or a file that is not
    valid config, is refused naming the repo and file, which fails a repo-scope collect
    and skips just that repo in org scope (review r2p-f4). Any other forge failure
    propagates like the list calls' do, the quiet switch probe's included; a malformed
    switch on `fr-config` is refused like a bad config (review p1-r2)."""
    from fr.placement.quiet import parse_switch_text
    from fr.settings import SettingsError
    from fr.triage import config_trust

    try:
        ref = forge_ref(forge, repo) or DEFAULT_BRANCH_REF
        grant = config_trust.for_read(forge, repo) if ref != DEFAULT_BRANCH_REF else None
        if grant is not None:
            try:
                switch = forge.read_file_at_ref(repo=repo, path=SETTINGS_PATH, ref=grant.sha)
            except ForgeError as exc:
                if _NOT_FOUND not in str(exc):
                    raise
                raise SwitchError(
                    f"{repo}: cannot verify the quiet switch at {grant.sha}; "
                    "check access and renew the grant"
                ) from exc
            if parse_switch_text(switch, source=grant.sha, branch=ref) is None:
                raise SwitchError(f"{repo}: no quiet switch at {grant.sha}")
        body = forge.read_file_at_ref(repo=repo, path=CONFIG_PATH, ref=grant.sha if grant else ref)
    except SettingsError as exc:
        raise SwitchError(f"{repo}: its configuration switch cannot be read: {exc}") from exc
    except ForgeError as exc:
        if _NOT_FOUND in str(exc):
            return None, ()
        raise
    try:
        data = yaml.safe_load(body) or {}
    except yaml.YAMLError as exc:
        raise TriageError(f"{repo}: {CONFIG_PATH} is not valid triage config: {exc}") from exc
    if ref != DEFAULT_BRANCH_REF and grant is None:
        data = _guarded(forge, repo, ref, data)
    try:
        config, ignored = parse_triage_config(data)
        if grant is not None:
            config_trust.bind(grant, config)
        return config, ignored
    except ValidationError as exc:
        raise TriageError(f"{repo}: {CONFIG_PATH} is not valid triage config: {exc}") from exc


_IGNORED_SAID: set[tuple[str, str]] = set()
"""(repo, line) pairs this process has said, so a driver's passes say each once."""

SETTINGS_PATH = rel("settings")


class StateRepoUnread(Exception):  # noqa: N818 — a state, not a failure of the collect
    """The declared `triage.state_repo` could not be read (a forge error other than a 404,
    or a failed protection read; lens review l-errors-r5): neither "declared" nor "absent",
    so the state repo, decided once, is not decided this collect."""


def read_declared_state_repo(forge: Forge, repo: str) -> str | None:
    """The state repo *repo*'s `.fr/settings.yaml` names as `triage.state_repo` (spec
    2026-11-19 R20), read through the forge from the repo's configuration space: its default
    branch under `repo`, `fr-config` under quiet (`forge_ref`). The key decides where private
    issue data is pushed, so it is trust configuration: from `fr-config` it counts only while
    the forge enforces a pull-request rule there (R7, sec-1), and is otherwise ignored, said
    once. None when the file or the key is absent, when the file cannot be used (not valid
    settings, said once) and when the forge cannot read files at a ref: the state repo is
    then decided by the other rules. A read that fails (`StateRepoUnread`, lens review
    l-errors-r5) is neither: the caller leaves the state repo undecided this collect."""
    from fr.config import protection
    from fr.settings import SettingsError
    from fr.settings.load import parse_settings_text

    where = f"{repo}:{SETTINGS_PATH}"
    try:
        ref = forge_ref(forge, repo) or DEFAULT_BRANCH_REF
        body = forge.read_file_at_ref(repo=repo, path=SETTINGS_PATH, ref=ref)
        state_repo = parse_settings_text(body, source=where, servable=False).triage.state_repo
    except ForgeError as exc:
        if _NOT_FOUND in str(exc):
            return None
        raise StateRepoUnread(f"triage.state_repo of {where} not read: {exc}") from exc
    except (SettingsError, UnsupportedForgeOperation) as exc:
        _say_once(repo, f"triage.state_repo of {where} not used: {exc}")
        return None
    if state_repo is None or ref == DEFAULT_BRANCH_REF:
        return state_repo
    at = f"{repo}:{ref}:{SETTINGS_PATH}"
    try:
        answer = protection.branch_protection(forge, repo, ref)
    except protection.ProtectionReadError as exc:
        raise StateRepoUnread(f"triage.state_repo of {at} not read: {exc}") from exc
    if isinstance(answer, protection.Enforced):
        return state_repo
    _say_once(repo, protection.ignored_line(["triage.state_repo"], answer, at))
    return None


def _say_once(repo: str, line: str) -> None:
    if (repo, line) not in _IGNORED_SAID:
        _IGNORED_SAID.add((repo, line))
        print(f"fr triage: {line}", file=sys.stderr)


def _guarded(forge: Forge, repo: str, ref: str, data: object) -> object:
    """*data* read from the configuration branch *ref* (spec 2026-11-19 R7, findings sec-1 and
    p1-r1): its commands and trust keys (`fr.config.protection.GUARDED_TRIAGE_KEYS`) count only
    when the forge enforces a pull-request rule on *ref*; otherwise they are dropped, said once.
    A failed protection read refuses this repo's config, naming the error."""
    from fr.config import protection

    keys = protection.guarded_present(data)
    if not keys:
        return data
    try:
        answer = protection.branch_protection(forge, repo, ref)
    except protection.ProtectionReadError as exc:
        raise TriageError(f"{repo}: {CONFIG_PATH} on {ref} is not used: {exc}") from exc
    if isinstance(answer, protection.Enforced):
        return data
    line = protection.ignored_line(keys, answer, f"{repo}:{ref}:{CONFIG_PATH}")
    if (repo, line) not in _IGNORED_SAID:
        _IGNORED_SAID.add((repo, line))
        print(f"fr triage: {line}", file=sys.stderr)
    return protection.without_guarded(data)


@dataclass(frozen=True)
class CommentFacts:
    """What one issue's comment read gave: its latest fr-batch marker time (§3.E), its
    claims (triage-claims §3.H) and the logins of the claim markers ignored as untrusted
    (2026-11-22-triage-hardening R7), and its admission (R5): whether the comments were
    read for it, the latest trusted admit marker's digest, and the read's failure text."""

    marker_at: str | None = None
    claims: list[IssueClaim] = field(default_factory=list)
    ignored: list[str] = field(default_factory=list)
    admit_read: bool = False
    admit_digest: str | None = None
    admit_unread: str | None = None
    # The digest over the forge's full title and body and the issue's pinned comments
    # (2026-11-28-triage-privacy R4); None when the comments were not read for admission.
    content_digest: str | None = None

    def issue_update(self) -> dict[str, Any]:
        """The `Issue` fields this read sets."""
        return {
            "dispatch_marker_at": self.marker_at,
            "claims": self.claims,
            "admit_read": self.admit_read,
            "admit_digest": self.admit_digest,
            "admit_unread": self.admit_unread,
            "content_digest": self.content_digest,
        }


def _comment_needs(raw: dict[str, Any], trusted: frozenset[str]) -> tuple[bool, bool]:
    """(claim read, admit read): whether *raw*'s comments must be read for its claims (it is
    labelled `fr:in-progress` or `fr:claimed`) and for an admit marker (intake's
    `needs_admit_read`, judged once its association is known). The ONE decision; a single
    read serves both."""
    names = [str(label.get("name") or "") for label in raw.get("labels") or []]
    claim = bool(set(names) & {FR_IN_PROGRESS.name, FR_CLAIMED.name})
    association = str(raw.get("authorAssociation") or "").upper() or None
    admit = needs_admit_read(_typed_login(raw), association, names, trusted, raw.get("body") or "")
    return claim, admit


def _unread(exc: BaseException) -> str:
    """The text recorded for a failed admit read: `ADMIT_UNSUPPORTED` when the adapter
    cannot list comments at all (`ClientForge` wraps that as a `ForgeError`)."""
    if isinstance(exc, UnsupportedForgeOperation) or isinstance(
        exc.__cause__, UnsupportedForgeOperation
    ):
        return ADMIT_UNSUPPORTED
    return str(exc) or type(exc).__name__


def _comment_facts(
    forge: Forge,
    repo: str,
    raw: dict[str, Any],
    trusted: frozenset[str],
    *,
    claims: bool = True,
    pr_authors: Collection[str] = (),
) -> CommentFacts:
    """One comment read per issue that needs it (`_comment_needs`), none for the rest.

    Only *trusted* authors' claim and admit markers count (R17, 2026-11-22 R4). When the
    claim read needs the list, a failing read raises: called inside the per-repo collect,
    it skips that repo in org scope. When only the admit read needs it, a failure leaves
    `admit_read` False on this issue and nothing else changes. *claims* False (a viewed
    issue) reads for the admission only.
    """
    claim, admit = _comment_needs(raw, trusted)
    claim = claim and claims
    if not (claim or admit):
        return CommentFacts()
    try:
        comments = forge.list_issue_comments(repo=repo, number=raw["number"])
    except _READ_FAILURES as exc:
        if claim:
            raise
        return CommentFacts(admit_unread=_unread(exc))
    admission: dict[str, Any] = (
        {
            "admit_read": True,
            "admit_digest": latest_admit(comments, trusted),
            # Over the forge's full record, before `_body` cuts it, with the comments an
            # admission pins (2026-11-28-triage-privacy R1, R4).
            "content_digest": content_digest(
                str(raw["title"]),
                str(raw.get("body") or ""),
                comments=comments,
                pinned_authors=pr_authors,
            ),
        }
        if admit
        else {}
    )
    if not claim:
        return CommentFacts(**admission)
    stamps = [
        stamp
        for c in comments
        if str(c.get("body") or "").lstrip().startswith(BATCH_MARKER_PREFIX)
        and (stamp := str(c.get("created_at") or ""))  # no stamp is no time (r2p-f13)
    ]
    read = read_claims(comments, trusted)
    if read.untrusted or read.malformed:
        # Once per issue (p1-r7): a peer whose markers are dropped must be visible.
        print(
            f"fr triage: {repo}#{raw['number']}: ignored {read.untrusted} untrusted, "
            f"{read.malformed} malformed claim marker(s)",
            file=sys.stderr,
        )
    return CommentFacts(
        marker_at=max(stamps) if stamps else None,
        claims=[to_issue_claim(c) for c in read.claims],
        ignored=read.untrusted_authors,
        **admission,
    )


def _closed_labelled(
    forge: Forge, repo: str, limit: int, warnings: list[Truncation]
) -> list[dict[str, Any]]:
    """Closed issues of *repo* carrying `fr:in-progress` or `fr:claimed`, once each.

    gh ANDs repeated `--label` flags, so this is one read per label, merged by number
    (post-merge truth R3). A failed read is a warning on stderr and contributes nothing;
    a read that hits *limit* warns, per read."""
    merged: dict[int, dict[str, Any]] = {}
    for label in (FR_IN_PROGRESS, FR_CLAIMED):
        try:
            got = forge.list_issues(
                repo=repo,
                state="closed",
                limit=limit,
                fields=ORIGINS_ISSUE_LIST_FIELDS,
                labels=[label.name],
            )
        except _READ_FAILURES as exc:
            print(f"fr triage: {repo}: closed {label.name} issues not read: {exc}", file=sys.stderr)
            continue
        if len(got) == limit:
            warnings.append(Truncation(source="closed-in-progress", target=repo, limit=limit))
        for i in got:
            merged.setdefault(i["number"], i)
    return [merged[n] for n in sorted(merged)]


def _closed_in_progress(
    forge: Forge,
    repo: str,
    scope: Scope,
    trusted: frozenset[str],
    limit: int,
    warnings: list[Truncation],
) -> list[StaleInProgress]:
    """Closed issues of *repo* still labelled `fr:in-progress` or `fr:claimed` (board-truth §B R2,
    post-merge truth R3).

    Outside the per-repo skip: a failure here is a warning on stderr and an empty set,
    never a skipped repo. A hit that also carries `fr:claimed` has its comments read:
    this scope's own un-released claim makes it `release-pending` (the next `claim sync`
    takes both labels off), another scope's `held`, none `stale`."""
    raw = _closed_labelled(forge, repo, limit, warnings)
    me: str | None = None
    me_failed = False
    out: list[StaleInProgress] = []
    for i in raw:
        state: InProgressState = "stale"
        held: list[IssueClaim] = []
        names = {label["name"] for label in i.get("labels") or []}
        if FR_CLAIMED.name in names:
            try:
                comments = forge.list_issue_comments(repo=repo, number=i["number"])
            except _READ_FAILURES as exc:
                print(
                    f"fr triage: {repo}#{i['number']}: claim comments not read: {exc}",
                    file=sys.stderr,
                )
                comments = []
            read = read_claims(comments, trusted).claims
            held = [to_issue_claim(c) for c in read]  # whose they are: scope retire (gh#1210)
            signers = [c.signer for c in read]
            if signers and me is None and not me_failed:
                try:
                    me = scope_id(scope)
                except TriageError as exc:
                    me_failed = True
                    print(
                        f"fr triage: {repo}: this scope's id is unreadable ({exc}); closed "
                        "in-progress issues with a claim are shown as held",
                        file=sys.stderr,
                    )
            if signers and me is None:
                state = "held"  # conservative: never a clean-labels target
            elif any(s != me for s in signers):
                state = "held"
            elif signers:
                state = "release-pending"
        out.append(
            StaleInProgress(
                key=issue_key(repo, i["number"]),
                # Outside-author text: this list reads no association, so only a trusted
                # login keeps its title; any other is withheld, as an ineligible issue's is
                # (2026-11-22-triage-hardening R1, review p1-r1).
                title=i["title"] if _admitted(i, trusted) else "",
                url=i["url"],
                closed_at=i.get("closedAt"),
                state=state,
                claims=held,
            )
        )
    return out


def _created_since(pr: PullRequest, at: datetime) -> bool:
    """Whether *pr* was opened at or after *at*; unknown creation counts as yes."""
    created = parse_aware(pr.created_at)
    return created is None or created >= at


def _batch_prs(
    forge: Forge,
    branches: Iterable[tuple[str, str, datetime]],
    collected: list[str],
    *,
    seen: list[PullRequest],
    known: list[PullRequest],
) -> list[PullRequest]:
    """One head-branch lookup per dispatched, non-terminal batch (§3.A, §3.F).

    Skipped when a collected PR (*seen*) of THIS dispatch is already on the
    branch — a PR opened before the last dispatch belongs to an earlier one and
    must not hide the redispatch's PR (review r2p-f1) — or when *known* (the
    previous facts) holds a merged or closed PR of this dispatch whose identity
    was read: that batch is terminal, and its PR is carried over instead (review
    r2p-f3).
    """
    by_name = {repo.split("/", 1)[1].lower(): repo for repo in collected}
    found: list[PullRequest] = []
    for name, branch, at in sorted(set(branches)):
        repo = by_name.get(name.lower())
        if repo is None:
            continue
        ours = [
            p
            for p in [*seen, *known]
            if p.repo == repo and p.head_ref == branch and _created_since(p, at)
        ]
        if any(p in seen for p in ours):
            continue
        # A known PR whose author and origin were never read (facts from before gh#936)
        # is not carried over: no attribution would trust it, so it is read again.
        terminal = [
            p
            for p in ours
            if p in known
            and p.state in {"MERGED", "CLOSED"}
            and p.author is not None
            and p.cross_repo is not None
        ]
        if terminal:
            found.extend(terminal)
            continue
        raw = forge.list_prs_by_head(repo=repo, branch=branch)
        found.extend(pr for pr, _ in parse_prs(repo, raw))
    return found

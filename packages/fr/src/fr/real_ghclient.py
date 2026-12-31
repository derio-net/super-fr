"""Production GhClient — wraps the `gh` CLI for v2's read/write surface.

Conforms to `fr.ghclient.GhClient`. Read methods (`view_issue`,
`list_linked_prs`) shape gh's JSON output into the contract that
`observe`/`diff` expect. Write methods (`edit_issue_*`, `create_issue`,
`ensure_labels`) delegate to the same `fr.gh` helpers v1 uses, so
existing retry / auth behaviour comes along for free.

Intentionally thin — no caching, no batching, no rate-limit
accounting. Each call is an independent `gh` subprocess. If we ever
need bulk reads, GraphQL batching belongs in this module (not in
`observe`).
"""

from __future__ import annotations

import functools
import json
import re
import subprocess
import urllib.parse
from collections.abc import Callable, Iterator, Sequence
from pathlib import Path
from typing import Any, Concatenate, Literal, cast

from fr import gh as _gh
from fr.ghclient import (
    ACTIVITY_PAGE_CAP,
    MERGE_METHODS,
    BaseRules,
    CommandRunner,
    HeadChange,
    PublicationProject,
    activity_route,
    branch_moves_of,
    head_changes_of,
    label_event_records,
    next_cursor,
    permission_of,
    pr_label_names,
    require_closable,
    run_cli,
    split_response,
)
from fr.issue_relations import NATIVE_ISSUE_FIELDS, ChildState, IssueState, QualifiedIssue
from fr.labels import LabelDef

# Re-exported for `fr.triage.collect`, which reads the forge only through the
# adapter and so imports no `fr.gh` (spec 2026-10-06-forge-remainder §4.A).
ORIGINS_ISSUE_LIST_FIELDS = _gh.ORIGINS_ISSUE_LIST_FIELDS

# `gh pr checks` exits 8 when any check is still pending; its JSON is on stdout.
_CHECKS_PENDING_EXIT = 8
# gh's two "nothing here" answers, both exit 1: `no required checks reported`
# (checks exist, none required) and `no checks reported` (the head has none at
# all yet, as every head does for a moment after a push; gh#952, gh#947).
_NO_CHECKS = ("no required checks reported", "no checks reported")
_PR_URL = re.compile(r"/pull/(\d+)\s*$", re.MULTILINE)


def workflow_run_args(repo: str, workflow: str, inputs: dict[str, str]) -> list[str]:
    """The `gh` argv (without the leading `gh`) that dispatches *workflow* on
    the default branch with *inputs*. One builder, so `fr verification
    prerelease --dry-run` prints exactly what the real dispatch runs."""
    argv = ["workflow", "run", workflow, "--repo", repo]
    for key, value in inputs.items():
        argv += ["-f", f"{key}={value}"]
    return argv


def _hosted[**P, R](
    method: Callable[Concatenate[RealGhClient, P], R],
) -> Callable[Concatenate[RealGhClient, P], R]:
    """Run `method`'s `gh` calls against the client's host (`fr.gh.host_scope`,
    spec 2026-10-06-forge-remainder §4.E). Every method that reaches `fr.gh`
    carries it; `test_every_gh_method_is_hosted` keeps it that way."""

    @functools.wraps(method)
    def wrapper(self: RealGhClient, /, *args: P.args, **kwargs: P.kwargs) -> R:
        with _gh.host_scope(self._host):
            # The trust gate runs BEFORE the body: a soft-fail method catches
            # `GhError` and would turn a refused host into "no PR" / "no
            # file" (review p1-r1). `GhHostRefusedError` propagates instead.
            _gh.host_env()
            return method(self, *args, **kwargs)

    wrapper.__fr_hosted__ = True  # type: ignore[attr-defined]
    return wrapper


_ISSUE_FIELDS = "id number state repository { nameWithOwner }"
_PARENT_QUERY = (
    "query($owner: String!, $name: String!, $number: Int!) { "
    "repository(owner: $owner, name: $name) { issue(number: $number) { "
    + _ISSUE_FIELDS
    + " parent { number repository { nameWithOwner } } } } }"
)
_CHILDREN_QUERY = (
    "query($owner: String!, $name: String!, $number: Int!, $after: String) { "
    "repository(owner: $owner, name: $name) { issue(number: $number) { "
    + _ISSUE_FIELDS
    + " subIssues(first: 100, after: $after) { "
    "totalCount nodes { number state repository { nameWithOwner } } "
    "pageInfo { hasNextPage endCursor } } } } }"
)
_HINT_FIELDS = "parent { number repository { nameWithOwner } } subIssues(first: 1) { totalCount }"
_VIEW_HINTS_QUERY = (
    "query($owner: String!, $name: String!, $number: Int!) { "
    "repository(owner: $owner, name: $name) { issue(number: $number) { "
    + _ISSUE_FIELDS
    + " "
    + _HINT_FIELDS
    + " } } }"
)
_ISSUE_HINTS_QUERY = (
    "query($owner: String!, $name: String!, $first: Int!, $after: String) { "
    "repository(owner: $owner, name: $name) { "
    "issues(first: $first, after: $after, states: OPEN, "
    "orderBy: {field: CREATED_AT, direction: DESC}) { "
    "nodes { number " + _HINT_FIELDS + " } pageInfo { hasNextPage endCursor } } } }"
)
_ATTACH_MUTATION = (
    "mutation($parent: ID!, $child: ID!) { "
    "addSubIssue(input: {issueId: $parent, subIssueId: $child, replaceParent: false}) "
    "{ issue { id } subIssue { id } } }"
)


def _relationship_data(args: list[str]) -> dict[str, Any]:
    result = json.loads(_gh._run_gh(args))
    if not isinstance(result, dict) or result.get("errors", []) != []:
        raise _gh.GhError("GitHub returned errors reading or attaching sub-issues")
    data = result["data"]
    if not isinstance(data, dict):
        raise _gh.GhError("GitHub returned no issue data")
    return data


def _identity(node: dict[str, Any]) -> QualifiedIssue:
    return _gh.related_issue(node["repository"]["nameWithOwner"], node["number"])


def _issue_node(issue: QualifiedIssue, query: str, after: str | None = None) -> dict[str, Any]:
    owner, name = issue.repo.split("/")
    args = ["api", "graphql", "-f", f"query={query}", "-f", f"owner={owner}",
            "-f", f"name={name}", "-F", f"number={issue.number}"]  # fmt: skip
    if after is not None:
        args += ["-f", f"after={after}"]
    node = _relationship_data(args)["repository"]["issue"]
    if not isinstance(node, dict) or _identity(node) != issue:
        raise _gh.GhError(f"{issue}: GitHub did not return the requested issue")
    if not isinstance(node["id"], str) or not node["id"].strip():
        raise _gh.GhError(f"{issue}: missing GitHub issue ID")
    _gh.related_state(node["state"])
    return node


def _apply_hints(issue: QualifiedIssue, node: dict[str, Any], record: dict[str, Any]) -> None:
    summary = node.get("subIssues")
    count = summary.get("totalCount") if isinstance(summary, dict) else None
    if type(count) is int and count >= 0:
        record["nativeChildCount"] = count
    try:
        parent = _parent_of(issue, node)
    except _gh.GhError, KeyError, TypeError, ValueError:
        return  # An unread backlink loses neither the count nor other issues' hints.
    record["nativeParent"] = str(parent) if parent else None


def _issue_hints(repo: str, issues: list[dict[str, Any]], limit: int) -> None:
    """One bounded bulk companion read, never a request per ordinary issue."""
    if not issues:
        return
    owner, name = repo.split("/")
    by_number = {i["number"]: i for i in issues}
    wanted = len(by_number)
    seen: set[str] = set()
    remaining = limit
    args = ["api", "graphql", "-f", f"query={_ISSUE_HINTS_QUERY}", "-f", f"owner={owner}",
            "-f", f"name={name}"]  # fmt: skip
    cursor: list[str] = []
    try:
        while remaining > 0 and wanted:
            size = min(remaining, 100)
            conn = _relationship_data([*args, "-F", f"first={size}", *cursor])["repository"][
                "issues"
            ]
            nodes, page = conn["nodes"], conn["pageInfo"]
            if not isinstance(nodes, list) or not 0 < len(nodes) <= size:
                return
            for node in nodes:
                if not isinstance(node, dict) or type(node.get("number")) is not int:
                    continue
                record = by_number.pop(node["number"], None)
                if record is None:
                    continue
                _apply_hints(QualifiedIssue(repo, node["number"]), node, record)
                wanted -= 1
            if page["hasNextPage"] is not True:
                return
            after = page["endCursor"]
            if not isinstance(after, str) or not after or after in seen:
                return
            seen.add(after)
            cursor = ["-f", f"after={after}"]
            remaining -= size  # bound calls even if a page is short
    except _gh.GhError, KeyError, TypeError, ValueError:
        # Unread native fields are not an empty child list; keep the issue list usable.
        return


def _parent_of(issue: QualifiedIssue, node: dict[str, Any]) -> QualifiedIssue | None:
    parent = node["parent"]
    if parent is None:
        return None
    identity = _identity(parent)
    if identity == issue:
        raise _gh.GhError(f"{identity}: GitHub returned a self-linked parent")
    return identity


_COMMENT_ID = re.compile(r"#issuecomment-(\d+)$")


_COMMENT_FIELDS = (
    "nodes { author { __typename login } authorAssociation body createdAt url } "
    "pageInfo { hasNextPage endCursor }"
)
_COMMENTS_QUERY = (
    "query($owner: String!, $name: String!, $number: Int!, $cursor: String) { "
    "repository(owner: $owner, name: $name) { issueOrPullRequest(number: $number) { "
    f"... on Issue {{ comments(first: 100, after: $cursor) {{ {_COMMENT_FIELDS} }} }} "
    f"... on PullRequest {{ comments(first: 100, after: $cursor) {{ {_COMMENT_FIELDS} }} }} "
    "} } }"
)
"""`list_issue_comments`' query (spec 2026-11-30-forge-text-redaction §C)."""

_BOT_TYPES = {"Bot": True, "User": False, "Organization": False}


def _graphql_comment(c: dict[str, Any]) -> dict[str, Any]:
    """A comment node as `list_issue_comments`' record: `is_bot` from the author's
    `__typename` (None for a deleted author or a type fr does not know)."""
    author = c.get("author") or {}
    return {
        # R17 (triage-claims): OWNER, MEMBER, COLLABORATOR, CONTRIBUTOR, NONE, ...
        "association": c.get("authorAssociation") or "",
        "author": author.get("login", ""),
        "body": c.get("body", ""),
        "created_at": c.get("createdAt", ""),
        "id": _comment_id(c.get("url")),
        "is_bot": _BOT_TYPES.get(str(author.get("__typename") or "")),
    }


def _head_repo(raw: dict[str, Any]) -> str:
    """`gh pr view`'s head repository as `owner/name`; "" when it names none (a deleted
    fork), which is never the base repository (review l-security-r2)."""
    owner = (raw.get("headRepositoryOwner") or {}).get("login") or ""
    name = (raw.get("headRepository") or {}).get("name") or ""
    return f"{owner}/{name}" if owner and name else ""


def _comment_id(url: object) -> int | None:
    """The numeric comment id GitHub puts at the end of a comment's url, else None
    (`gh issue view --json comments` carries `url`, never the REST id)."""
    if not isinstance(url, str):
        return None
    m = _COMMENT_ID.search(url)
    return int(m.group(1)) if m else None


class RealGhClient:
    """Wraps `fr.gh` to satisfy the `GhClient` Protocol.

    `host` names a GitHub Enterprise instance: every `gh` this client runs
    gets `GH_HOST=<host>`. None (the default) leaves gh's own host resolution
    alone — the SaaS path, unchanged. A host gh is not logged into
    (`fr.gh.known_hosts`) is never threaded: each call fails closed with
    `GhError` instead — checked at call time, so building a client reads
    nothing (plan journal `p1-gh-host-trust-gate`)."""

    PER_PAGE = 100  # the REST page size of the routes this client pages itself

    def __init__(self, host: str | None = None) -> None:
        self._host = host

    def list_sub_issues(self, repo: str, number: int) -> tuple[ChildState, ...]:
        return self._children(repo, number, allow_unknown=False)[1]

    def read_issue_children(
        self, repo: str, number: int
    ) -> tuple[IssueState, tuple[ChildState, ...]]:
        return self._children(repo, number, allow_unknown=True)

    @_hosted
    def _children(
        self, repo: str, number: int, *, allow_unknown: bool
    ) -> tuple[IssueState, tuple[ChildState, ...]]:
        issue = QualifiedIssue(repo, number)
        with _gh.relationship_response(issue):
            node = _issue_node(issue, _CHILDREN_QUERY)
            children = _gh.SubIssues(issue, node["subIssues"]["totalCount"])
            seen: set[str] = set()
            while True:
                conn = node["subIssues"]
                items, page = conn["nodes"], conn["pageInfo"]
                if not isinstance(items, list) or type(page["hasNextPage"]) is not bool:
                    raise _gh.GhError(f"{issue}: invalid sub-issue page")
                for item in items:
                    child = _identity(item)
                    state = _gh.child_state(item.get("state"), allow_unknown=allow_unknown)
                    children.add(ChildState(child, state))
                if not page["hasNextPage"]:
                    return _gh.related_state(node["state"]), children.finish()
                cursor = page["endCursor"]
                if (
                    children.complete
                    or not items
                    or not isinstance(cursor, str)
                    or not cursor.strip()
                    or cursor in seen
                ):
                    raise _gh.GhError(f"{issue}: sub-issue pagination did not advance")
                seen.add(cursor)
                following = _issue_node(issue, _CHILDREN_QUERY, cursor)
                total = following["subIssues"]["totalCount"]
                if (
                    node["id"] != following["id"]
                    or node["state"] != following["state"]
                    or type(total) is not int
                    or total != children.total
                ):
                    raise _gh.GhError(f"{issue}: sub-issues changed while reading")
                node = following

    @_hosted
    def parent_issue(self, repo: str, number: int) -> QualifiedIssue | None:
        issue = QualifiedIssue(repo, number)
        with _gh.relationship_response(issue):
            return _parent_of(issue, _issue_node(issue, _PARENT_QUERY))

    @_hosted
    def attach_sub_issue(self, parent: QualifiedIssue, child: QualifiedIssue) -> None:
        with _gh.relationship_response(child):
            member = _issue_node(child, _PARENT_QUERY)
            if not _gh.needs_attachment(parent, child, _parent_of(child, member)):
                return
            target = _issue_node(parent, _PARENT_QUERY)
            result = _relationship_data(
                [
                    "api",
                    "graphql",
                    "-f",
                    f"query={_ATTACH_MUTATION}",
                    "-f",
                    f"parent={target['id']}",
                    "-f",
                    f"child={member['id']}",
                ]
            )["addSubIssue"]
            if result["issue"]["id"] != target["id"] or result["subIssue"]["id"] != member["id"]:
                raise _gh.GhError(f"{child}: GitHub did not confirm attachment to {parent}")

    @_hosted
    def view_issue(self, repo: str, number: int) -> dict[str, Any]:
        """Fetch state, labels, assignees, body for an Issue.

        gh returns labels as `[{name, ...}, ...]` and assignees as
        `[{login, ...}, ...]`; the v2 contract is plain string lists, so
        coerce here. State is already `OPEN`/`CLOSED` from gh.
        """
        out = _gh._run_gh(
            [
                "issue",
                "view",
                str(number),
                "--repo",
                repo,
                "--json",
                "state,labels,assignees,body",
            ]
        )
        raw: dict[str, Any] = json.loads(out)
        return {
            "state": raw.get("state", ""),
            "labels": [lbl["name"] for lbl in raw.get("labels", []) if "name" in lbl],
            "assignees": [a["login"] for a in raw.get("assignees", []) if "login" in a],
            "body": raw.get("body", ""),
        }

    @_hosted
    def list_linked_prs(self, repo: str, issue_number: int) -> list[dict[str, Any]]:
        """Return PRs that close this Issue, shaped for `observe._to_pr_observation`.

        Uses GraphQL `closingIssuesReferences` (the canonical reverse
        link). CI state comes from `statusCheckRollup`; we collapse to
        PASS/FAIL/PENDING/NONE.
        """
        owner, name = repo.split("/", 1)
        query = """
        query($owner: String!, $name: String!, $number: Int!) {
          repository(owner: $owner, name: $name) {
            issue(number: $number) {
              closedByPullRequestsReferences(first: 20, includeClosedPrs: true) {
                nodes {
                  url
                  state
                  merged
                  isDraft
                  statusCheckRollup { state }
                }
              }
            }
          }
        }
        """
        try:
            out = _gh._run_gh(
                [
                    "api",
                    "graphql",
                    "-f",
                    f"query={query}",
                    "-F",
                    f"owner={owner}",
                    "-F",
                    f"name={name}",
                    "-F",
                    f"number={issue_number}",
                ]
            )
        except _gh.GhError:
            # Fail soft: an unreachable PR query shouldn't blow up the
            # whole `fr apply --dry-run`. Return [] and let downstream
            # diff/render proceed without PR observations.
            return []
        data = json.loads(out)
        nodes = (
            data.get("data", {})
            .get("repository", {})
            .get("issue", {})
            .get("closedByPullRequestsReferences", {})
            .get("nodes", [])
        )
        result: list[dict[str, Any]] = []
        for n in nodes:
            rollup = (n.get("statusCheckRollup") or {}).get("state", "")
            ci = _coerce_ci_state(rollup)
            # GraphQL PullRequestState is OPEN / CLOSED / MERGED. Our
            # observe() contract is OPEN / CLOSED only — `merged` is a
            # separate boolean. Coerce MERGED → CLOSED so the validator
            # accepts it; the `merged` field below preserves the distinction.
            raw_state = n.get("state", "OPEN")
            state = "CLOSED" if raw_state == "MERGED" else raw_state
            result.append(
                {
                    "url": n.get("url", ""),
                    "state": state,
                    "merged": bool(n.get("merged", False)),
                    "draft": bool(n.get("isDraft", False)),
                    "ci": ci,
                }
            )
        return result

    @_hosted
    def pr_status_by_url(self, url: str) -> dict[str, Any] | None:
        """`gh pr view <url>` accepts a bare PR URL directly (unlike
        glab's `mr view` / tea's `pulls`, which require a repo + numeric
        id — see the sibling adapters). Fails soft: None on any error."""
        try:
            out = _gh._run_gh(["pr", "view", url, "--json", "state,isDraft"])
        except _gh.GhError:
            return None
        raw: dict[str, Any] = json.loads(out)
        return {"state": raw.get("state", "OPEN"), "draft": bool(raw.get("isDraft", False))}

    @_hosted
    def edit_issue_labels(
        self,
        repo: str,
        number: int,
        *,
        add: frozenset[str],
        remove: frozenset[str],
    ) -> None:
        _gh.swap_issue_labels(
            repo=repo,
            number=number,
            add=sorted(add),
            remove=sorted(remove),
        )

    def edit_pr_labels(
        self, repo: str, pr: int, *, add: frozenset[str], remove: frozenset[str]
    ) -> None:
        self.edit_issue_labels(repo, pr, add=add, remove=remove)  # a PR is an issue

    def comment_pr(self, repo: str, pr: int, body: str) -> None:
        self.comment_issue(repo, pr, body)

    @_hosted
    def edit_issue_state(
        self,
        repo: str,
        number: int,
        *,
        state: str,
        reason: str | None = None,
    ) -> None:
        if state == "CLOSED":
            _gh.close_issue(repo=repo, number=number)
            return
        if state == "OPEN":
            _gh._run_gh(["issue", "reopen", str(number), "--repo", repo])
            return
        raise ValueError(f"unknown issue state: {state!r}")

    @_hosted
    def edit_issue_body(self, repo: str, number: int, body: str) -> None:
        _gh.edit_issue_body(repo=repo, number=number, body=body)

    @_hosted
    def edit_issue(self, repo: str, number: int, *, title: str, body: str) -> None:
        _gh._run_gh(
            ["issue", "edit", str(number), "--repo", repo, "--title", title, "--body", body]
        )

    @_hosted
    def scan_issue_bodies(self, repo: str, *, limit: int) -> list[dict[str, Any]]:
        # As for open-body searches, page oldest first on either transport.
        from fr.real_ghrestclient import RealGhRestClient

        return RealGhRestClient(host=self._host).scan_issue_bodies(repo, limit=limit)

    @_hosted
    def list_open_issues_with_body(
        self, repo: str, *, search: tuple[str, ...], limit: int
    ) -> list[dict[str, Any]]:
        # REST works on either backend and can list oldest-first (GraphQL's
        # `gh issue list` is newest-first, so the debt issue would fall past the cap).
        from fr.real_ghrestclient import RealGhRestClient

        return RealGhRestClient(host=self._host).list_open_issues_with_body(
            repo, search=search, limit=limit
        )

    @_hosted
    def close_issue(self, repo: str, number: int, comment: str) -> None:
        require_closable(self, repo, number)
        _gh._run_gh(["issue", "close", str(number), "--repo", repo, "--comment", comment])

    @_hosted
    def create_issue(
        self,
        repo: str,
        *,
        title: str,
        body: str,
        labels: frozenset[str],
    ) -> str:
        return _gh.create_issue(
            repo=repo,
            title=title,
            body=body,
            labels=sorted(labels),
        )

    @_hosted
    def ensure_labels(self, repo: str, labels: list[Any]) -> None:
        """Coerce `list[str]` or `list[LabelDef]` to LabelDefs, then delegate."""
        defs: list[LabelDef] = []
        for lbl in labels:
            if isinstance(lbl, LabelDef):
                defs.append(lbl)
            elif isinstance(lbl, str):
                # Plain name → default color/description
                defs.append(LabelDef(name=lbl, color="ededed", description=""))
            else:
                # Dict-shaped or other; pull what we can
                name = getattr(lbl, "name", None) or lbl["name"]
                color = getattr(lbl, "color", None) or lbl.get("color", "ededed")
                description = getattr(lbl, "description", None) or lbl.get("description", "")
                defs.append(LabelDef(name=name, color=color, description=description))
        _gh.ensure_labels(repo=repo, labels=defs)

    @_hosted
    def comment_issue(self, repo: str, number: int, body: str) -> None:
        """Post a comment via `gh issue comment`."""
        _gh._run_gh(["issue", "comment", str(number), "--repo", repo, "--body", body])

    @_hosted
    def file_exists(self, repo: str, path: str, *, ref: str | None = None) -> bool:
        """Contents-API existence probe at ref (default branch if omitted).

        `gh api` exits non-zero on 404; any other error also reads as
        "not found" — the spec-archival callers treat unresolved as
        "leave the spec in place", which is the safe direction.
        """
        from fr.gh import GhError

        try:
            from fr.ghclient import contents_path

            _gh._run_gh(["api", contents_path(repo, path, ref), "--silent"])
            return True
        except GhError:
            return False

    @_hosted
    def repo_variable(self, repo: str, name: str) -> str | None:
        """`GET repos/{repo}/actions/variables/{name}`: its value, None on a 404."""
        from fr.gh import GhError

        try:
            raw = json.loads(
                _gh._run_gh(["api", f"repos/{repo}/actions/variables/{urllib.parse.quote(name)}"])
            )
        except GhError as exc:
            if "404" in str(exc) or "Not Found" in str(exc):
                return None
            raise
        except ValueError as exc:
            raise _gh.GhError(
                f"GET repos/{repo}/actions/variables/{name}: not JSON ({exc})"
            ) from exc
        value = raw.get("value") if isinstance(raw, dict) else None
        return value if isinstance(value, str) else None

    @_hosted
    def list_dir(self, repo: str, path: str, *, ref: str | None = None) -> list[str]:
        """Entry names under `path` (contents API). `[]` on any GhError.

        A 404 (missing dir) reads as "no such dir" — the safe direction, same
        fail-soft posture as `file_exists`. The contents API returns a JSON
        array for a directory; `--jq .[].name` yields one name per line.
        """
        from fr.gh import GhError

        try:
            from fr.ghclient import contents_path

            out = _gh._run_gh(["api", contents_path(repo, path, ref), "--jq", ".[].name"])
        except GhError:
            return []
        return [line for line in out.splitlines() if line.strip()]

    @_hosted
    def read_file(self, repo: str, path: str) -> str:
        """Raw file text (contents API, raw media type). Propagates GhError.

        The `application/vnd.github.raw` Accept header returns the file bytes
        directly, so there's no base64 to decode.
        """
        return _gh._run_gh(
            ["api", f"repos/{repo}/contents/{path}", "-H", "Accept: application/vnd.github.raw"]
        )

    # ---- batch operations (spec 2026-09-25-triage-batches §3.J) ----

    @_hosted
    def list_issue_comments(self, repo: str, number: int) -> list[dict[str, Any]]:
        # spec 2026-11-30-forge-text-redaction R4: GraphQL, not `gh issue view --json
        # comments`, so each author carries its `__typename` (a bot or not); paged.
        owner, name = repo.split("/", 1)
        records: list[dict[str, Any]] = []
        cursor: str | None = None
        while True:
            # `-f` sends a string as is; `-F` would turn an all-digit or `true`/`null` repo
            # name into another JSON type (p2-r1). Only the number is typed.
            args = ["api", "graphql", "-f", f"query={_COMMENTS_QUERY}", "-f", f"owner={owner}",
                    "-f", f"name={name}", "-F", f"number={number}"]  # fmt: skip
            if cursor is not None:
                args += ["-f", f"cursor={cursor}"]
            out = _gh._run_gh(args)
            data: dict[str, Any] = json.loads(out) if out else {}
            node = ((data.get("data") or {}).get("repository") or {}).get("issueOrPullRequest")
            conn = (node or {}).get("comments") or {}
            records += [_graphql_comment(c) for c in conn.get("nodes") or [] if c]
            page = conn.get("pageInfo") or {}
            if not page.get("hasNextPage"):
                return records
            cursor = page.get("endCursor")
            if not cursor:  # an unread page would leave an outside comment unpinned (p2-r2)
                raise _gh.GhError(
                    f"{repo}#{number}: the comment list has a next page but no cursor"
                )

    @_hosted
    def issue_association(self, repo: str, number: int) -> str:
        """The issue author's association with the repo (OWNER, MEMBER, ...), one REST read:
        `gh issue view --json` does not carry it (forge-text-redaction p4-r1)."""
        return _gh._run_gh(
            ["api", f"repos/{repo}/issues/{number}", "--jq", ".author_association"]
        ).strip()

    @_hosted
    def label_events(self, repo: str, number: int) -> list[dict[str, Any]]:
        # REST, paged as the REST client pages it: the events route has no GraphQL twin
        # that carries the actor of each label change as plainly.
        raw: list[Any] = []
        page = 1
        while True:
            out = _gh._run_gh(
                ["api", f"repos/{repo}/issues/{number}/events?per_page={self.PER_PAGE}&page={page}"]
            )
            items = json.loads(out) if out.strip() else []
            raw += items
            if len(items) < self.PER_PAGE:
                return label_event_records(raw)
            page += 1

    @_hosted
    def head_changes(self, repo: str, number: int) -> list[HeadChange] | None:
        # REST on purpose, as the REST client reads it: the activity log has no GraphQL twin.
        raw = _gh._run_gh(["api", f"repos/{repo}/pulls/{number}"])
        pull = json.loads(raw) if raw.strip() else {}
        branch = str((pull.get("head") or {}).get("ref") or "")
        return head_changes_of(pull, lambda cursor: self._activity_page(repo, branch, cursor))

    def branch_moves(
        self, repo: str, branch: str, pages: int = ACTIVITY_PAGE_CAP
    ) -> Iterator[HeadChange]:
        # Each page is read under the host on its own: the moves are read on demand, after
        # this method has returned.
        return branch_moves_of(lambda cursor: self._activity_page(repo, branch, cursor), pages)

    @_hosted
    def _activity_page(
        self, repo: str, branch: str, cursor: str | None
    ) -> tuple[list[Any] | None, str | None]:
        """One page of *branch*'s activity log (None for an answer with no body) and the cursor
        of the next (None on the last)."""
        route = activity_route(repo, branch, self.PER_PAGE, cursor)
        headers, body = split_response(_gh._run_gh(["api", "-i", route]))
        return (json.loads(body) if body.strip() else None), next_cursor(headers)

    @_hosted
    def repo_permission(self, repo: str, login: str) -> str:
        from fr.real_ghrestclient import _is_404

        route = f"repos/{repo}/collaborators/{urllib.parse.quote(login, safe='')}/permission"
        try:
            out = _gh._run_gh(["api", route])
        except _gh.GhError as exc:
            if _is_404(exc):
                return "none"  # no such user: no permission
            raise
        perm = permission_of(json.loads(out) if out.strip() else None)
        if perm is None:
            raise _gh.GhError(f"GET {route}: no permission in the answer")
        return perm

    @_hosted
    def edit_issue_comment(self, repo: str, comment_id: int, body: str) -> None:
        _gh._run_gh(
            [
                "api",
                "-X",
                "PATCH",
                f"repos/{repo}/issues/comments/{comment_id}",
                "-f",
                f"body={body}",
            ]
        )

    @_hosted
    def list_prs_by_head(self, repo: str, branch: str) -> list[dict[str, Any]]:
        return _gh.list_prs_by_head(repo=repo, branch=branch)

    @_hosted
    def prs_for_commit(self, repo: str, sha: str) -> list[dict[str, Any]]:
        return _gh.prs_for_commit(repo=repo, sha=sha)

    @_hosted
    def ref_kind(self, repo: str, number: int) -> Literal["issue", "pr"] | None:
        payload = json.loads(_gh._run_gh(["api", f"repos/{repo}/issues/{number}"]) or "null")
        if not isinstance(payload, dict):
            return None
        return "pr" if "pull_request" in payload else "issue"

    @_hosted
    def pr_body(self, ref: str, *, cwd: Path) -> str:
        return _gh.view_pr_body(ref, cwd=cwd)

    @_hosted
    def pr_view(self, repo: str, number: int) -> dict[str, Any]:
        out = _gh._run_gh(
            [
                "pr",
                "view",
                str(number),
                "--repo",
                repo,
                "--json",
                "state,isDraft,headRefOid,headRefName,baseRefName,mergeable,mergeStateStatus,"
                "mergeCommit,title,body,labels,headRepository,headRepositoryOwner",
            ]
        )
        raw: dict[str, Any] = json.loads(out)
        return {
            "state": raw.get("state", ""),
            "draft": bool(raw.get("isDraft", False)),
            "head_oid": raw.get("headRefOid", ""),
            "head_ref": raw.get("headRefName", ""),
            "base_ref": raw.get("baseRefName", ""),
            "mergeable": raw.get("mergeable") or "UNKNOWN",
            "merge_state": raw.get("mergeStateStatus") or "UNKNOWN",
            "merge_commit": (raw.get("mergeCommit") or {}).get("oid", ""),
            "title": raw.get("title", ""),
            "body": raw.get("body", ""),
            # a payload with no `labels` key is an unread label set, never "no labels"
            # (queue-followups R1: unread labels end no approval)
            "labels": pr_label_names(raw.get("labels")) if "labels" in raw else None,
            "head_repo": _head_repo(raw),
        }

    @_hosted
    def pr_ready(self, repo: str, number: int) -> None:
        _gh._run_gh(["pr", "ready", str(number), "--repo", repo])

    @_hosted
    def rerun_workflow_run(self, repo: str, run_id: int) -> None:
        """`POST actions/runs/{id}/rerun` through `gh api` (spec 2026-11-29-run-state-ci-cost
        R7), on this client's host."""
        _gh._run_gh(["api", "-X", "POST", f"repos/{repo}/actions/runs/{int(run_id)}/rerun"])

    @_hosted
    def rerun_failed_jobs(self, repo: str, run_id: int) -> None:
        """`POST actions/runs/{id}/rerun-failed-jobs` through `gh api` (spec
        2026-11-30-batch-driver-resilience R10), on this client's host."""
        _gh._run_gh(
            ["api", "-X", "POST", f"repos/{repo}/actions/runs/{int(run_id)}/rerun-failed-jobs"]
        )

    @_hosted
    def label_exists(self, repo: str, name: str) -> bool:
        from fr.real_ghrestclient import _is_404

        try:
            _gh._run_gh(["api", f"repos/{repo}/labels/{urllib.parse.quote(name, safe='')}"])
        except _gh.GhError as exc:
            if _is_404(exc):
                return False
            raise
        return True

    def commit_checks(self, repo: str, sha: str) -> list[dict[str, Any]]:
        """Spec 2026-10-07-cloud-triage §I: the same REST routes as the
        `github-rest` backend (`gh api` works on either), on this client's host."""
        from fr.real_ghrestclient import RealGhRestClient

        return RealGhRestClient(host=self._host).commit_checks(repo, sha)

    def check_annotations(self, repo: str, check_run_id: int) -> list[dict[str, Any]]:
        """Spec 2026-12-batch-queue-delivery-evidence R3: the `github-rest` backend's route."""
        from fr.real_ghrestclient import RealGhRestClient

        return RealGhRestClient(host=self._host).check_annotations(repo, check_run_id)

    def ruleset(self, repo: str, ruleset_id: int) -> Any:
        """Spec 2026-12-batch-queue-delivery-evidence R1: the `github-rest` backend's route."""
        from fr.real_ghrestclient import RealGhRestClient

        return RealGhRestClient(host=self._host).ruleset(repo, ruleset_id)

    def required_check_names(self, repo: str, base: str) -> list[str]:
        """Spec §I (p2-r1): the `github-rest` backend's REST routes, on this host."""
        from fr.real_ghrestclient import RealGhRestClient

        return RealGhRestClient(host=self._host).required_check_names(repo, base)

    def open_pr_in_repo(self, repo: str, branch: str) -> dict[str, Any] | None:
        from fr.real_ghrestclient import RealGhRestClient

        return RealGhRestClient(host=self._host).open_pr_in_repo(repo, branch)

    @_hosted
    def authenticated_login(self) -> str:
        return _gh.viewer_login()

    def branch_rules(self, repo: str, branch: str) -> Any:
        """Spec 2026-11-19-event-driven-a-la-carte R7: the `github-rest` backend's route."""
        from fr.real_ghrestclient import RealGhRestClient

        return RealGhRestClient(host=self._host).branch_rules(repo, branch)

    def base_rules(self, repo: str, branch: str) -> BaseRules:
        """Merge-train-safety §D: the `github-rest` backend's REST routes, on this host."""
        from fr.real_ghrestclient import RealGhRestClient

        return RealGhRestClient(host=self._host).base_rules(repo, branch)

    def open_pr_for_head(self, repo: str, branch: str) -> dict[str, Any] | None:
        """Spec §I (p2-r7): one REST page, no file list, on this host."""
        from fr.real_ghrestclient import RealGhRestClient

        return RealGhRestClient(host=self._host).open_pr_for_head(repo, branch)

    def pr_required_checks(self, repo: str, number: int) -> list[dict[str, Any]]:
        return self._checks(repo, number, required=True)

    def pr_checks(self, repo: str, number: int) -> list[dict[str, Any]]:
        return self._checks(repo, number, required=False)

    @_hosted
    def _checks(self, repo: str, number: int, *, required: bool) -> list[dict[str, Any]]:
        args = ["pr", "checks", str(number), "--repo", repo, *(["--required"] if required else [])]
        try:
            out = _gh._run_gh([*args, "--json", "name,bucket,state"])
        except _gh.GhError as exc:
            if exc.returncode == _CHECKS_PENDING_EXIT and exc.stdout.strip():
                out = exc.stdout
            elif any(phrase in str(exc).lower() for phrase in _NO_CHECKS):
                return []
            else:
                raise
        raw: list[dict[str, Any]] = json.loads(out) if out.strip() else []
        return [
            {"name": c.get("name", ""), "bucket": c.get("bucket", ""), "state": c.get("state", "")}
            for c in raw
        ]

    @_hosted
    def pr_merge(self, repo: str, number: int, *, head_sha: str, method: str) -> None:
        if method not in MERGE_METHODS:
            raise ValueError(f"merge method must be one of {sorted(MERGE_METHODS)}, got {method!r}")
        # Never `--admin`: a protection refusal propagates as GhError, verbatim.
        _gh._run_gh(
            [
                "pr",
                "merge",
                str(number),
                "--repo",
                repo,
                f"--{method}",
                "--match-head-commit",
                head_sha,
            ]
        )

    @_hosted
    def pr_create(self, repo: str, *, head: str, base: str, title: str, body: str) -> int:
        # Never `--draft`: the driver merges it once green (pages-goal R13).
        made = self.create_pr(repo, head=head, base=base, title=title, body=body, draft=False)
        return int(made["number"])

    @_hosted
    def create_pr(
        self, repo: str, *, head: str, base: str, title: str, body: str, draft: bool
    ) -> dict[str, Any]:
        out = _gh._run_gh(
            ["pr", "create", "--repo", repo, "--head", head, "--base", base,
             "--title", title, "--body", body, *(["--draft"] if draft else [])]
        )  # fmt: skip
        found = _PR_URL.search(out)
        if found is None:
            # a forge write failure (p4-r4): every caller catches FORGE_ERRORS
            raise _gh.GhError(f"`gh pr create` printed no PR URL: {out.strip()!r}", stdout=out)
        url = out[: found.end()].strip().splitlines()[-1].strip()
        return {"number": int(found.group(1)), "url": url}

    @_hosted
    def edit_pr(self, repo: str, number: int, *, body: str) -> None:
        _gh._run_gh(["pr", "edit", str(number), "--repo", repo, "--body", body])

    @_hosted
    def close_pr(self, repo: str, number: int) -> None:
        _gh._run_gh(["pr", "close", str(number), "--repo", repo])

    @_hosted
    def delete_branch(self, repo: str, branch: str) -> None:
        ref = urllib.parse.quote(branch, safe="/")  # a `#` or `?` is URL syntax (p1-r7)
        _gh._run_gh(["api", "-X", "DELETE", f"repos/{repo}/git/refs/heads/{ref}"])

    def closing_ref(self, repo: str, number: int) -> str:
        return f"Closes {repo}#{number}"

    @_hosted
    def dispatch_workflow(self, repo: str, workflow: str, *, inputs: dict[str, str]) -> None:
        _gh._run_gh(workflow_run_args(repo, workflow, inputs))

    @_hosted
    def repo_visibility(self, repo: str) -> str:
        # A conditional REST read (quota-pacing R12): GraphQL budget is not spent, and a
        # new client per push still shares the module-level ETag map.
        return _gh.repo_visibility(_gh._run_gh, self._host, repo)

    @_hosted
    def repo_default_branch(self, repo: str) -> str:
        """`default_branch` of `GET repos/{repo}`; raises `GhError` when the answer holds none
        or is not JSON (l-errors-r6: a decode failure is a forge failure, never a traceback)."""
        try:
            raw = json.loads(_gh._run_gh(["api", f"repos/{repo}"]))
        except ValueError as exc:
            raise _gh.GhError(f"GET repos/{repo}: the answer is not JSON ({exc})") from exc
        name = raw.get("default_branch") if isinstance(raw, dict) else None
        if not isinstance(name, str) or not name:
            raise _gh.GhError(f"GET repos/{repo}: no default_branch in the answer")
        return name

    @_hosted
    def pages_visibility(self, repo: str) -> str:
        """`public` of `GET repos/{repo}/pages`; `unknown` on a 404 (no site) or any failure."""
        from fr.acceptance.pages import UNKNOWN, from_github

        try:
            return from_github(json.loads(_gh._run_gh(["api", f"repos/{repo}/pages"])))
        except _gh.GhError, ValueError, OSError:
            return UNKNOWN

    @_hosted
    def repo_merge_methods(self, repo: str) -> dict[str, Any]:
        out = _gh._run_gh(
            [
                "repo",
                "view",
                repo,
                "--json",
                "viewerDefaultMergeMethod,mergeCommitAllowed,squashMergeAllowed,rebaseMergeAllowed",
            ]
        )
        raw: dict[str, Any] = json.loads(out)
        flags = (
            ("merge", "mergeCommitAllowed"),
            ("squash", "squashMergeAllowed"),
            ("rebase", "rebaseMergeAllowed"),
        )
        default = str(raw.get("viewerDefaultMergeMethod") or "").lower()
        return {
            "default": default if default in MERGE_METHODS else None,
            "allowed": [m for m, key in flags if raw.get(key)],
        }

    # Triage collect's reads: each delegates to `fr.gh`, so the records are
    # byte-identical to what collect read before (spec 2026-10-06 §4.A).

    @_hosted
    def list_repos(self, owner: str, limit: int) -> list[dict[str, Any]]:
        return cast(
            "list[dict[str, Any]]",
            _gh.list_repos(owner=owner, limit=limit, include_archived=True),
        )

    @_hosted
    def list_issues(
        self,
        repo: str,
        state: str,
        limit: int,
        fields: str | None = None,
        labels: Sequence[str] | None = None,
    ) -> list[dict[str, Any]]:
        wanted = fields.split(",") if fields is not None else ()
        native = state == "open" and not labels and any(f in NATIVE_ISSUE_FIELDS for f in wanted)
        cli_fields = (
            _gh.ISSUE_LIST_FIELDS
            if fields is None
            else ",".join(f for f in wanted if f not in NATIVE_ISSUE_FIELDS)
        )
        issues = cast(
            "list[dict[str, Any]]",
            _gh.list_issues(repo=repo, state=state, limit=limit, labels=labels, fields=cli_fields),
        )
        if native:
            _issue_hints(repo, issues, limit)
        return issues

    @_hosted
    def issue_associations(self, repo: str, state: str, limit: int) -> dict[int, str]:
        return _gh.issue_associations(repo=repo, state=state, limit=limit)

    @_hosted
    def list_prs(self, repo: str, state: str, limit: int) -> list[dict[str, Any]]:
        return cast("list[dict[str, Any]]", _gh.list_prs(repo=repo, state=state, limit=limit))

    @_hosted
    def list_open_prs(self, repo: str, limit: int) -> list[dict[str, Any]]:
        return cast("list[dict[str, Any]]", _gh.list_open_prs(repo=repo, limit=limit))

    @_hosted
    def list_label_names(self, repo: str, prefix: str) -> list[str]:
        return _gh.list_label_names(repo=repo, prefix=prefix)

    @_hosted
    def list_merged_prs_by_label(
        self, repo: str, label: str, limit: int, *, by_update: bool = False
    ) -> list[dict[str, Any]]:
        return cast(
            "list[dict[str, Any]]",
            _gh.list_merged_prs_by_label(repo=repo, label=label, limit=limit, by_update=by_update),
        )

    @_hosted
    def read_file_at_ref(self, repo: str, path: str, ref: str) -> str:
        return _gh.read_file_at_ref(repo=repo, path=path, ref=ref)

    @_hosted
    def latest_release(self, repo: str) -> str | None:
        # REST under either api: GraphQL's `latestRelease` would need a query for one field.
        try:
            raw = json.loads(_gh._run_gh(["api", f"repos/{repo}/releases/latest"]))
        except _gh.GhError as exc:
            text = f"{exc} {getattr(exc, 'stderr', '')}".lower()
            if "http 404" in text or "not found" in text:
                return None
            raise
        tag = raw.get("tag_name") if isinstance(raw, dict) else None
        return str(tag) if isinstance(tag, str) and tag else None

    @_hosted
    def viewer_login(self) -> str:
        return _gh.viewer_login()

    @_hosted
    def rate_limit(self) -> dict[str, Any]:
        return cast("dict[str, Any]", json.loads(_gh._run_gh(["api", "rate_limit"])))

    @_hosted
    def probe(self, path: str, etag: str | None) -> tuple[bool, str | None]:
        """A conditional REST read: unchanged on a 304 (spec 2026-10-12-quota-pacing R8)."""
        return _gh.probe(_gh._run_gh, path, etag)

    @_hosted
    def view_issue_record(self, repo: str, number: int, *, native: bool = False) -> dict[str, Any]:
        raw = cast("dict[str, Any]", _gh.view_issue(repo, number))
        if (
            native
            and raw.get("state") in ("OPEN", "CLOSED")
            and "/pull/" not in str(raw.get("url"))
        ):
            # A judged issue can close and move to another parent in the same refresh.
            issue = QualifiedIssue(repo, number)
            try:
                with _gh.relationship_response(issue):
                    _apply_hints(issue, _issue_node(issue, _VIEW_HINTS_QUERY), raw)
            except _gh.GhError:
                pass  # The ordinary issue view remains usable without native fields.
        return raw

    @_hosted
    def default_branch(self, *, cwd: Path, run: CommandRunner | None = None) -> str | None:
        result = _gh_runner(run)(
            [
                "gh",
                "repo",
                "view",
                "--json",
                "defaultBranchRef",
                "--jq",
                ".defaultBranchRef.name",
            ],
            cwd=cwd,
        )
        out = (result.stdout or "").strip()
        return out if result.returncode == 0 and out else None

    @_hosted
    def pr_for_branch(
        self, branch: str, *, cwd: Path, run: CommandRunner | None = None
    ) -> dict[str, Any] | None:
        result = _gh_runner(run)(
            [
                "gh",
                "pr",
                "view",
                branch,
                "--json",
                "state,url,mergedAt,updatedAt,headRefName,headRefOid,baseRefName,"
                "isCrossRepository,mergeCommit",
            ],
            cwd=cwd,
        )
        if result.returncode != 0 or not (result.stdout or "").strip():
            return None
        try:
            data = json.loads(result.stdout)
        except json.JSONDecodeError:
            return None
        return data if isinstance(data, dict) else None

    def publication_project(self, repo: str) -> PublicationProject:
        from fr.real_ghrestclient import RealGhRestClient

        return RealGhRestClient(host=self._host).publication_project(repo)

    @_hosted
    def issues_enabled(self, repo: str | None = None) -> bool | None:
        if not repo:
            return None
        try:
            raw = json.loads(_gh._run_gh(["repo", "view", repo, "--json", "hasIssuesEnabled"]))
        except _gh.GhError, ValueError, OSError:
            return None
        value = raw.get("hasIssuesEnabled") if isinstance(raw, dict) else None
        return value if isinstance(value, bool) else None


# Exempt from `fr.checkstate` on purpose (spec 2026-11-24-ci-economy Design §A): these read
# GitHub's aggregate `statusCheckRollup.state`, which has no CANCELLED of its own (GitHub
# folds a cancelled run before fr sees it), and feed only `list_linked_prs`' display `ci`.
_CI_PASS = {"SUCCESS"}
_CI_FAIL = {"FAILURE", "ERROR", "TIMED_OUT", "CANCELLED", "ACTION_REQUIRED"}
_CI_PENDING = {"PENDING", "EXPECTED", "QUEUED", "IN_PROGRESS"}


def _gh_runner(run: CommandRunner | None) -> Callable[..., subprocess.CompletedProcess[str]]:
    """*run* (else `run_cli`), handed the `GH_HOST` overlay — `_gh.host_env()`
    read at call time, so it is the calling method's `@_hosted` scope that
    applies. An injected runner is handed it too: returning *run* bare let the
    gate pass one host while gh talked to the remote's (gh#1015)."""
    runner = run or run_cli
    return lambda argv, *, cwd: runner(argv, cwd=cwd, env=_gh.host_env())


def _coerce_ci_state(rollup: str) -> str:
    """Map GraphQL StatusState → fr's PASS/FAIL/PENDING/NONE."""
    if rollup in _CI_PASS:
        return "PASS"
    if rollup in _CI_FAIL:
        return "FAIL"
    if rollup in _CI_PENDING:
        return "PENDING"
    return "NONE"

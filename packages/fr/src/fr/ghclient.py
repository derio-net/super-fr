"""GhClient Protocol — the single seam between fr and the GitHub world.

The renderer/applier never call `gh` directly. They call methods on a
`GhClient` instance. Production passes a real wrapper; tests pass
`FakeGhClient`. This makes every code path testable without network or
process spawning.
"""

from __future__ import annotations

import os
import re
import subprocess
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final, Literal, NamedTuple, Protocol
from urllib.parse import parse_qs, quote, urlsplit

from fr.issue_relations import (
    ChildState,
    CloseVerdict,
    IssueState,
    QualifiedIssue,
    child_close_verdict,
)
from fr.placement.pushlog import PushLogCutError, PushLogReadError
from fr.triage.timestamps import parse_aware

FORGE_PARITY_ISSUE = "gh#611"
"""Where the missing non-GitHub implementations are tracked (spec
2026-09-25-triage-batches §3.J, decision d6)."""

MERGE_METHODS = frozenset({"merge", "squash", "rebase"})


@dataclass(frozen=True)
class PublicationProject:
    """Canonical project and the current account's issue access."""

    url: str
    issues_enabled: bool
    writable: bool
    default_branch: str | None


def pull_landing(pull: dict[str, Any]) -> dict[str, Any]:
    """GitHub REST and Gitea expose the same head/base objects for a merge."""
    head, base = pull.get("head"), pull.get("base")
    if not isinstance(head, dict) or not isinstance(base, dict):
        return {}
    source, target = head.get("repo"), base.get("repo")
    same = (
        isinstance(source, dict)
        and isinstance(target, dict)
        and type(source.get("id")) is int
        and source["id"] > 0
        and source["id"] == target.get("id")
    )
    return {
        "headRefName": head.get("ref"),
        "headRefOid": head.get("sha"),
        "baseRefName": base.get("ref"),
        "isCrossRepository": not same,
        "mergeCommit": {"oid": pull.get("merge_commit_sha")},
    }


def pr_label_names(raw: Sequence[Any] | None) -> list[str]:
    """The label names of a forge payload's `labels` list (`[{name, ...}, ...]`), shared by
    both GitHub clients' `pr_view`; a payload with no `labels` key is theirs to report as
    None (unread), never passed here."""
    return [str(lb.get("name") or "") for lb in raw or [] if isinstance(lb, dict)]


LABEL_EVENTS: Final = frozenset({"labeled", "unlabeled"})


def label_event_records(raw: Sequence[Any]) -> list[dict[str, Any]]:
    """The `labeled`/`unlabeled` events of `repos/<repo>/issues/<n>/events` as
    `{event, label, actor, created_at}` (spec 2026-11-29-release-app-hardening-2 §A): the
    label from `.label.name`, the actor from `.actor.login`, `""` for a deleted actor."""
    out: list[dict[str, Any]] = []
    for e in raw:
        if not isinstance(e, dict) or e.get("event") not in LABEL_EVENTS:
            continue
        out.append({
            "event": e["event"],
            "label": str((e.get("label") or {}).get("name") or ""),
            "actor": str((e.get("actor") or {}).get("login") or ""),
            "created_at": str(e.get("created_at") or ""),
        })  # fmt: skip
    return out


class HeadChange(NamedTuple):
    """One move of a PR's head branch (spec 2026-12-07-gates-and-queue R33): when the push
    happened (`at`, as the forge gives it), the head before and after it, and whether it
    was forced. A branch's creation is one, with `before` empty."""

    at: str
    before: str
    after: str
    forced: bool


_ACTIVITY_KINDS = {"push": False, "force_push": True, "branch_creation": False}


ACTIVITY_PAGE_CAP = 30
"""Pages of the activity log one read follows before it gives up (None, never a hang)."""
RELEASE_PAGE_CAP = 500
"""Pages of `fr`'s activity log a release may follow (spec 2026-12-batch-release-fragment-pin
R2a): it reads only as far back as its oldest merge, so this only stops a forge that pages for
ever. `scripts/release_forge.py`'s `FR_PAGE_CAP` is a copy."""

_LINK_NEXT = re.compile(r'<([^>]*)>\s*;\s*rel="next"')


def split_response(out: str) -> tuple[str, str]:
    """`(headers, body)` of `gh api -i` stdout; an answer with no status line is all body."""
    if not out.startswith("HTTP/"):
        return "", out
    for sep in ("\r\n\r\n", "\n\n"):
        if sep in out:
            head, body = out.split(sep, 1)
            return head, body
    return out, ""


def activity_route(repo: str, branch: str, per_page: int, cursor: str | None) -> str:
    """The REST route of one page of *branch*'s activity log: the first page, or the one
    *cursor* (the `after` of the previous page's `Link`) names."""
    route = f"repos/{repo}/activity?ref=refs/heads/{quote(branch, safe='/')}&per_page={per_page}"
    return route if cursor is None else f"{route}&after={quote(cursor, safe='')}"


def next_cursor(headers: str) -> str | None:
    """The `after` cursor of the `Link: <...>; rel="next"` header, None when there is none.
    The activity log pages by cursor: `page=` is ignored and re-reads the first page."""
    for line in headers.splitlines():
        if line.lower().startswith("link:") and (found := _LINK_NEXT.search(line)):
            values = parse_qs(urlsplit(found.group(1)).query).get("after")
            return values[0] if values else None
    return None


def _activity_entries(
    fetch: Callable[[str | None], tuple[Sequence[Any] | None, str | None]],
    pages: int = ACTIVITY_PAGE_CAP,
) -> Iterator[dict[str, Any]]:
    """The entries of a repository activity log, newest first, ending after the branch's
    creation. *fetch(cursor)* answers one page and the cursor of the next, None on the
    last; a page is read only when the caller goes past the one before. Raises
    `PushLogCutError` on an end with no creation, or more than *pages* pages;
    `PushLogReadError` on a page or a cursor seen twice, and on a page that is no list of
    entries (an answer with no body is one)."""
    cursors: set[str | None] = set()
    firsts: set[Any] = set()
    cursor: str | None = None
    for _ in range(pages):
        if cursor in cursors:
            raise PushLogReadError("the log hands out a cursor twice")
        cursors.add(cursor)
        items, following = fetch(cursor)
        if not isinstance(items, list) or not all(isinstance(i, dict) for i in items):
            raise PushLogReadError("a page of the log is no list of entries")
        first_id = items[0].get("id") if items and isinstance(items[0], dict) else None
        if first_id is not None and first_id in firsts:
            raise PushLogReadError("the log hands out a page twice")
        firsts.add(first_id)
        for item in items:
            yield item
            if item.get("activity_type") == "branch_creation":
                return
        if following is None:
            raise PushLogCutError("the log ends with no creation of the branch")
        cursor = following
    raise PushLogCutError(f"the log runs past {pages} pages")


def head_changes_of(
    pull: Mapping[str, Any],
    fetch: Callable[[str | None], tuple[Sequence[Any] | None, str | None]],
) -> list[HeadChange] | None:
    """The head moves of the PR whose `pulls/<n>` answer is *pull*, oldest first, from the
    repository activity log (newest first). *fetch(cursor)* answers one page and the cursor
    of the next, None on the last. None when the order cannot be told: a PR from a fork or
    from a repository that is gone, a time that cannot be read, a log that ends before the
    PR's creation (an entry at or before it, or the branch's creation), a page or a cursor
    seen twice, or more than `ACTIVITY_PAGE_CAP` pages. Paged only as far as the creation."""
    head = pull.get("head") or {}
    head_repo = str((head.get("repo") or {}).get("full_name") or "").lower()
    base_repo = str(((pull.get("base") or {}).get("repo") or {}).get("full_name") or "").lower()
    created = parse_aware(str(pull.get("created_at") or ""))
    if not head_repo or head_repo != base_repo or created is None:
        return None
    seen: list[HeadChange] = []
    try:
        for item in _activity_entries(fetch):
            stamp = str(item.get("timestamp") or "")
            kind = str(item.get("activity_type") or "")
            at = parse_aware(stamp)
            if at is None:
                return None
            if kind in _ACTIVITY_KINDS:
                before, after = str(item.get("before") or ""), str(item.get("after") or "")
                seen.append(HeadChange(stamp, before, after, _ACTIVITY_KINDS[kind]))
            if at <= created or kind == "branch_creation":
                return seen[::-1]
    except PushLogCutError, PushLogReadError:
        return None
    return None


def branch_moves_of(
    fetch: Callable[[str | None], tuple[Sequence[Any] | None, str | None]],
    pages: int = ACTIVITY_PAGE_CAP,
) -> Iterator[HeadChange]:
    """Every move of a branch, newest first, from its activity log: a push, a forced push,
    a creation (`before` all zeros), a deletion (`after` all zeros) and a merge alike.
    Paged on demand, at most *pages* pages, and raising as `_activity_entries` does."""
    for item in _activity_entries(fetch, pages):
        yield HeadChange(
            str(item.get("timestamp") or ""),
            str(item.get("before") or ""),
            str(item.get("after") or ""),
            item.get("activity_type") == "force_push",
        )


def permission_of(raw: Any) -> str | None:
    """`.permission` of a `collaborators/<login>/permission` answer, or None when it holds
    none. A missing one is no answer: each GitHub backend raises its `GhError` on it, so the
    trust rule fails closed (this protocol module never imports `fr.gh`)."""
    perm = raw.get("permission") if isinstance(raw, dict) else None
    return perm if isinstance(perm, str) and perm else None


@dataclass(frozen=True)
class BaseRules:
    """What a base branch's rules require of a merge (2026-10-11-merge-train-safety §D,
    R12): *merge_queue* when a merge queue is required, *strict_checks* when a
    required status check must pass on a head that is up to date with the base."""

    merge_queue: bool = False
    strict_checks: bool = False


def no_such_commit(exc: Exception) -> bool:
    """Whether GitHub refused a read because it does not hold the commit asked about (a 422)."""
    said = (str(exc), getattr(exc, "stdout", ""), getattr(exc, "stderr", ""))
    return any("No commit found for SHA" in (text or "") for text in said)


class UnsupportedForgeOperation(Exception):  # noqa: N818 — the name the spec (§3.J) fixes
    """A `GhClient` method this backend declares it does not implement.

    Raised by the glab/tea adapters one method at a time (spec
    2026-09-25-triage-batches §3.J), so the unsupported cells of the forge
    parity table are readable in the adapters themselves rather than as a
    `backend != "github"` check scattered through callers. Callers turn it
    into exit 2 with its message; it is never a silent no-op.
    """

    def __init__(self, op: str, backend: str, tracked_by: str = FORGE_PARITY_ISSUE) -> None:
        self.op = op
        self.backend = backend
        self.tracked_by = tracked_by
        super().__init__(
            f"`{op}` is not supported on the {backend} backend yet (tracked in {tracked_by})"
        )


class ListingCapped(Exception):  # noqa: N818 — a signal carrying the partial answer, not a fault
    """A bulk issue listing hit its cap: `.issues` is what the scan found, and
    "nothing found" must not be read from it (no silent caps)."""

    def __init__(self, issues: list[dict[str, Any]], limit: int) -> None:
        super().__init__(f"listing capped at {limit} issues; the answer is partial")
        self.issues = issues
        self.limit = limit


def contents_path(repo: str, path: str, ref: str | None) -> str:
    """Contents endpoint shared by the GitHub and tea clients."""
    query = f"?ref={quote(ref, safe='')}" if ref is not None else ""
    return f"repos/{repo}/contents/{quote(path, safe='/')}{query}"


def filter_issues_by_body(
    raw: list[dict[str, Any]], search: tuple[str, ...], limit: int
) -> list[dict[str, Any]]:
    """The scanned issues whose body holds any of *search*, oldest first.

    Raises `ListingCapped` (carrying the matches) when the scan hit *limit*:
    an issue past the cap is unseen, so the caller must not read "none found".
    """

    def digits(i: dict[str, Any]) -> bool:
        n = str(i.get("number", ""))
        return n.isascii() and n.isdigit()

    # A forge-returned number that is not plain digits is skipped, never `int()`ed.
    hits = [i for i in raw if digits(i) and any(s in (i.get("body") or "") for s in search)]
    hits.sort(key=lambda i: int(i["number"]))
    if len(raw) >= limit:
        raise ListingCapped(hits, limit)
    return hits


class HostRefusedError(Exception):
    """A forge adapter's host trust gate refused to point its CLI at a host
    the CLI is not logged into (spec 2026-10-06-forge-remainder §4.E; gh#1014).
    Each backend's refusal (`GhHostRefusedError`, `GlabHostRefusedError`) also
    subclasses that backend's own error, so existing `except` clauses still
    see it. Classify a refusal by THIS type, never by its message: the message
    names the host, and a host can be called anything (gh#1013)."""


class CommandRunner(Protocol):
    """How an adapter's lookup runs one CLI command (spec
    2026-10-06-forge-remainder §4.B). The isolation lifecycle injects its own
    `Runner`, so its network env and timeout apply; `None` means the adapter's
    default, `run_cli`.

    `env` is the adapter's overlay: the variables that point the CLI at its
    host (`GH_HOST`, `GITLAB_HOST`), to set ON TOP of whatever environment the
    runner would use anyway — None when there is nothing to add. A runner that
    drops it talks to whatever host the checkout's remote names, not the one
    the trust gate passed (gh#1015)."""

    def __call__(
        self, argv: list[str], *, cwd: Path, env: dict[str, str] | None = None
    ) -> subprocess.CompletedProcess[str]: ...


# The exit a shell gives a command it cannot find: what `run_cli` answers for a
# missing binary, so a lookup reads it like any other failed call.
_NOT_FOUND_EXIT = 127


def run_cli(
    argv: list[str], *, cwd: Path, env: dict[str, str] | None = None
) -> subprocess.CompletedProcess[str]:
    """The adapters' default `CommandRunner`. Never raises for a missing
    binary: it comes back as exit 127, which every lookup reads as `None`.
    `env` is the overlay (see `CommandRunner`); none passes `env=None`, so the
    child inherits this process's environment unchanged."""
    full = {**os.environ, **env} if env else None
    try:
        return subprocess.run(argv, cwd=cwd, capture_output=True, text=True, env=full)
    except FileNotFoundError as exc:
        return subprocess.CompletedProcess(argv, _NOT_FOUND_EXIT, stdout="", stderr=str(exc))


class GhClient(Protocol):
    def read_issue_children(
        self, repo: str, number: int
    ) -> tuple[IssueState, tuple[ChildState, ...]]:
        """The parent's state and exhaustive child list from the same read."""
        ...

    def list_sub_issues(self, repo: str, number: int) -> tuple[ChildState, ...]:
        """Every direct child, including closed issues and issues in other repositories.

        An incomplete or failed read raises. Only explicitly unsupported adapters
        raise UnsupportedForgeOperation.
        """
        ...

    def parent_issue(self, repo: str, number: int) -> QualifiedIssue | None:
        """The direct parent, or None only for an issue known to have no parent."""
        ...

    def attach_sub_issue(self, parent: QualifiedIssue, child: QualifiedIssue) -> None:
        """Attach once on this host. Never replace a different parent."""
        ...

    def view_issue(self, repo: str, number: int) -> dict[str, Any]:
        """Return Issue state, labels, assignees as a dict."""
        ...

    def list_linked_prs(self, repo: str, issue_number: int) -> list[dict[str, Any]]:
        """Return PRs linked to the issue (via closingIssuesReferences or title pattern).

        Each dict has at minimum: `url`, `state` ("OPEN"|"CLOSED"), `merged` (bool),
        `draft` (bool), `ci` ("PASS"|"FAIL"|"PENDING"|"NONE"). The wrapper is
        responsible for shaping gh's GraphQL response into this contract.
        """
        ...

    def pr_status_by_url(self, url: str) -> dict[str, Any] | None:
        """Resolve a single PR/MR's merge/draft state from its own URL.

        Returns `{"state": "OPEN"|"CLOSED"|"MERGED", "draft": bool}`, or
        `None` on any not-found/error condition (fail soft — callers such
        as `fr push`, `fr pr` and run adoption treat an unresolvable PR as
        undeterminable, not an error). Distinct from `list_linked_prs`: this method
        takes a PR URL directly rather than deriving PRs from an Issue, and
        its `state` vocabulary includes `MERGED` as a third value (not
        collapsed into `CLOSED`) since the caller branches on it
        separately. See docs/fr/specs/
        2026-07-09-multi-backend-git-host-adapters-design.md §6 — added
        so no caller shells out to a literal `gh pr view` subprocess.
        """
        ...

    def pr_body(self, ref: str, *, cwd: Path) -> str:
        """The live body (GitLab: description) of one PR/MR, read fresh.

        `ref` is the PR's URL, number or head branch; a number or branch is
        resolved against the repository checked out at `cwd`. Raises the
        backend's own CLI error (`fr.hostclient.FORGE_ERRORS`) when the PR
        cannot be read. Implemented on every backend: `deliver`'s live-PR
        check (spec 2026-09-25 §5.C.4) reads through here, so a backend that
        lacked it could never deliver a run (gh#742).
        """
        ...

    def edit_issue_labels(
        self,
        repo: str,
        number: int,
        *,
        add: frozenset[str],
        remove: frozenset[str],
    ) -> None: ...

    def edit_pr_labels(
        self, repo: str, pr: int, *, add: frozenset[str], remove: frozenset[str]
    ) -> None:
        """Add and remove labels on a PR (exit-gates R7). On GitHub a PR is an
        issue, so this is the issue endpoint for the PR's number; a forge that
        cannot label a PR raises `UnsupportedForgeOperation`."""
        ...

    def comment_pr(self, repo: str, pr: int, body: str) -> None:
        """Comment on a PR (exit-gates §B); same forge rules as `edit_pr_labels`."""
        ...

    def edit_issue_state(
        self,
        repo: str,
        number: int,
        *,
        state: str,
        reason: str | None = None,
    ) -> None: ...

    def edit_issue_body(self, repo: str, number: int, body: str) -> None: ...

    def comment_issue(self, repo: str, number: int, body: str) -> None:
        """Post a comment on an Issue (`fr undispatch` leaves its trail here)."""
        ...

    def edit_issue(self, repo: str, number: int, *, title: str, body: str) -> None:
        """Replace an Issue's title and body in one call (`fr debt issue`, R26)."""
        ...

    def scan_issue_bodies(self, repo: str, *, limit: int) -> list[dict[str, Any]]:
        """Issue-only discovery, including closed issues, with number, body, state
        and author.login. A result of *limit* rows is incomplete, never an absence.
        Separate from the batch operations: every issue tracker supports recovery.
        """
        ...

    def list_open_issues_with_body(
        self, repo: str, *, search: tuple[str, ...], limit: int
    ) -> list[dict[str, Any]]:
        """Open issues whose body contains any of the *search* substrings, as
        `{number, title, body, labels}` oldest first. At most *limit* issues are
        scanned: a caller that gets back `limit` scanned issues must treat the
        answer as partial (the scan count is `len(raw)` before filtering, so
        implementations return the filtered list and raise `ListingCapped`
        carrying it when the cap was hit)."""
        ...

    def close_issue(self, repo: str, number: int, comment: str) -> None:
        """Comment on an Issue, then close it (`fr debt issue` at zero debt, R26)."""
        ...

    def create_issue(
        self,
        repo: str,
        *,
        title: str,
        body: str,
        labels: frozenset[str],
    ) -> str:
        """Return URL of the created Issue."""
        ...

    def ensure_labels(self, repo: str, labels: list[Any]) -> None:
        """Create or update label definitions on the repo. Idempotent.

        `labels` may be a list of strings (label names) or LabelDef-shaped
        objects with `.name`/`.color`/`.description`. The wrapper coerces.
        """
        ...

    def file_exists(self, repo: str, path: str, *, ref: str | None = None) -> bool:
        """True iff `path` exists at `ref` (default: repo's default branch).

        Read-only. Used by the spec-archival decision (`fr archive` /
        `fr migrate dirs`) to resolve cross-repo plan rows — the
        2026-06-05 spec's narrow gh-contents lookup.
        """
        ...

    def repo_variable(self, repo: str, name: str) -> str | None:
        """The value of *repo*'s Actions variable *name*, or None when it is not set (or the
        forge has no such thing: glab and tea answer None). Read-only. fr reads one,
        `FR_CONFIG_APP_ID`, to learn whether the configuration app serves the repo
        (spec 2026-12-09-quiet-cutover R21)."""
        ...

    def list_dir(self, repo: str, path: str, *, ref: str | None = None) -> list[str]:
        """Names directly under `path` at `ref` (default: repo's default
        branch). Empty list when `path` is absent or not a
        directory. Read-only. Used by `fr spec status` to enumerate a
        cross-repo plan folder's `NN.yaml` files (#339).
        """
        ...

    def read_file(self, repo: str, path: str) -> str:
        """Raw text of `path` on `repo`'s default branch (contents API).

        Raises on absence / non-file (caller degrades the row). Read-only.
        Used by `fr spec status` to read a cross-repo plan's phase files (#339).
        """
        ...

    # ---- batch operations (spec 2026-09-25-triage-batches §3.J) ----
    # Implemented for GitHub; the glab/tea adapters raise
    # `UnsupportedForgeOperation` for each (gh#611).

    def list_issue_comments(self, repo: str, number: int) -> list[dict[str, Any]]:
        """Every comment on the issue, oldest first:
        `{association, author, body, created_at, id, is_bot}`.

        `id` is the comment's numeric id (None when the forge gave none), the handle
        `edit_issue_comment` takes (spec 2026-10-06-triage-claims §3.C). `is_bot` says
        whether the author is a bot account: True or False, or None when the adapter
        cannot tell (a deleted author), which never matches a listed `x[bot]` (spec
        2026-11-30-forge-text-redaction R4)."""
        ...

    def edit_issue_comment(self, repo: str, comment_id: int, body: str) -> None:
        """Replace the body of comment *comment_id* on *repo* (a triage claim's
        heartbeat and release edit their marker in place, never repost it)."""
        ...

    def label_events(self, repo: str, number: int) -> list[dict[str, Any]]:
        """The `labeled` and `unlabeled` events of issue or PR *number*, oldest first, as
        `{event, label, actor, created_at}` (`repos/<repo>/issues/<n>/events`, paged; a
        deleted actor is `""`): who added a trust label (spec
        2026-11-29-release-app-hardening-2 R1). Raises on any failure."""
        ...

    def head_changes(self, repo: str, number: int) -> list[HeadChange] | None:
        """The pushes of PR *number*'s head branch, oldest first, from the repository
        activity log (`repos/<repo>/activity?ref=refs/heads/<branch>`, REST only, paged back
        to the PR's creation; it answers for a deleted branch too): None when the order
        cannot be told (a PR from a fork, a log that does not reach the PR's creation, a
        forge without one: glab and tea raise `UnsupportedForgeOperation`; the caller maps
        it to None). Raises on any other failure (spec 2026-12-07-gates-and-queue R33)."""
        ...

    def branch_moves(
        self, repo: str, branch: str, pages: int = ACTIVITY_PAGE_CAP
    ) -> Iterator[HeadChange]:
        """Every move of *branch* of *repo*, newest first, from the repository activity log
        (REST only): a push, a forced push, a creation, a deletion and a merge alike, ending
        after the branch's creation. A page is read only when the caller goes past the one
        before. Raises `PushLogCutError` when the log cannot be followed back to the
        creation (*pages* pages, an end with no creation), `PushLogReadError` for a page
        read twice or with no body; glab and tea raise `UnsupportedForgeOperation`; any other
        failure raises (spec 2026-12-batch-landing-evidence R3)."""
        ...

    def repo_permission(self, repo: str, login: str) -> str:
        """*login*'s permission on *repo* as GitHub reports it (`admin`, `write`, `read`,
        `none`; maintain reads as `write`, triage as `read`), from
        `repos/<repo>/collaborators/<login>/permission`. A 404 (no such user) is `none`;
        any other failure raises (R3: the caller records nothing on it)."""
        ...

    def list_prs_by_head(self, repo: str, branch: str) -> list[dict[str, Any]]:
        """Every PR (any state) whose head branch is *branch*, as `gh pr list`
        records with `fr.gh.PR_LIST_FIELDS` plus `headRefOid`, `headRepositoryOwner`,
        `baseRefName` and `files`. The REST backend lists only heads of *repo*'s own owner."""
        ...

    def prs_for_commit(self, repo: str, sha: str) -> list[dict[str, Any]]:
        """The PRs that contain commit *sha* (`GET repos/{repo}/commits/{sha}/pulls`), as
        `{number, state, url, merged, base}` records; glab and tea raise `UnsupportedForgeOperation`
        (`fr gate backfill` maps a squash commit to its PR with it)."""
        ...

    def ref_kind(self, repo: str, number: int) -> Literal["issue", "pr"] | None:
        """Whether *repo*'s `#number` is an issue or a PR (`adopt --list` classifies the
        refs in a session label); None when the forge says neither."""
        ...

    def pr_view(self, repo: str, number: int) -> dict[str, Any]:
        """`{state, draft, head_oid, head_ref, base_ref, mergeable, merge_state, merge_commit,
        title, body, labels, head_repo}` of one PR, read fresh. `head_repo` is the head's
        `owner/name` ("" when the forge names none, as for a deleted fork). `state` is
        OPEN | CLOSED | MERGED;
        `merge_commit` is the commit the merge made on the base ("" while unmerged); `labels`
        the label names, or None when the payload carried no `labels` key (unread: the merge
        paths read `approved-fr` here, live — 2026-10-11-merge-train-safety §A)."""
        ...

    def pr_ready(self, repo: str, number: int) -> None:
        """Mark draft PR *number* ready for review: the approval gate's one write before
        it lands an approved green draft (merge-train-safety §A "Merging", R3)."""
        ...

    def label_exists(self, repo: str, name: str) -> bool:
        """Whether *repo* defines label *name* (merge-train-safety §A "Label creation",
        R4). A missing label is False; any other failure raises."""
        ...

    def pr_required_checks(self, repo: str, number: int) -> list[dict[str, Any]]:
        """The PR's REQUIRED checks: `{name, bucket, state}`, where `bucket` is
        pass | fail | pending | skipping | cancel. Empty when none are required, or
        when the head has no check yet: R4 (`batch_drive.checks_verdict`) tells
        those apart by reading `pr_checks`."""
        ...

    def pr_checks(self, repo: str, number: int) -> list[dict[str, Any]]:
        """Every check on the PR's head, required or not, in the shape of
        `pr_required_checks`. Empty when none is reported (yet)."""
        ...

    def commit_checks(self, repo: str, sha: str) -> list[dict[str, Any]]:
        """Every check on commit *sha*: `{name, workflow, status, conclusion, url, base_sha,
        run_id, run_event, run_path, run_status, run_conclusion, run_attempt, run_created_at,
        run_prs, run_pr_bases, check_run_id, started_at, completed_at}` —
        check runs (latest per workflow and name, so a failed attempt re-run green is one green
        record) and commit statuses (latest per context; `workflow` ""). `status` is
        `completed` once finished; `conclusion` GitHub's word (`success`, `failure`,
        `skipped`, ...), "" while unfinished; `base_sha` the PR base GitHub reports for the
        run ("" when none); `run_id` the Actions run holding the check run (0 for a commit
        status, or a check run no Actions run holds); `run_event`/`run_path`/`run_status`/
        `run_conclusion` that run's event, workflow file, status and conclusion ("" when
        none), `run_attempt` its attempt (0 when none), `run_created_at` its `created_at` (""
        when none; spec 2026-11-30-queue-followups-2 R8d), `run_prs` the PR numbers its
        `pull_requests` lists ([] when none; review p3-sec1), `run_pr_bases` the base branch
        each of those entries names, by PR number ({} when none; l-security-r1), and
        `check_run_id` the check run's own id (0 for a commit status; spec
        2026-12-batch-queue-delivery-evidence R3), and `started_at`/`completed_at` the check
        run's own times as GitHub reports them ("" when none: a commit status, or a check run
        not started or not completed; spec 2026-12-batch-ci-reliability, l-security-r1). Spec
        2026-10-07-cloud-triage §I: CI as test evidence. Empty when nothing is reported (yet)."""
        ...

    def check_annotations(self, repo: str, check_run_id: int) -> list[dict[str, Any]]:
        """Every annotation of check run *check_run_id*, all pages (`GET
        check-runs/{id}/annotations`): where fr reads a gate's `fr-tested-merge` notice (spec
        2026-12-batch-queue-delivery-evidence R3). A forge without check runs raises
        `UnsupportedForgeOperation`."""
        ...

    def ruleset(self, repo: str, ruleset_id: int) -> Any:
        """Ruleset *ruleset_id* of *repo* as the forge answers it (`GET rulesets/{id}`: its
        `enforcement` and, for a token that may see it, `bypass_actors`), raising the forge's
        own error (spec 2026-12-batch-queue-delivery-evidence R1). A forge without rulesets
        raises `UnsupportedForgeOperation`."""
        ...

    def rerun_workflow_run(self, repo: str, run_id: int) -> None:
        """Re-run Actions run *run_id* in *repo* (`POST actions/runs/{id}/rerun`): fr's
        request for CI re-runs the run that holds a cancelled gate check (spec
        2026-11-29-run-state-ci-cost R7). A refusal raises with the forge's own message;
        a forge without Actions raises `UnsupportedForgeOperation`."""
        ...

    def rerun_failed_jobs(self, repo: str, run_id: int) -> None:
        """Re-run only the failed and cancelled jobs of Actions run *run_id*
        (`POST actions/runs/{id}/rerun-failed-jobs`): the wave driver's one re-run of a
        head whose gate failed only on cancelled jobs (spec 2026-11-30-batch-driver-resilience
        R10). A refusal raises with the forge's message; a forge without Actions raises
        `UnsupportedForgeOperation`."""
        ...

    def required_check_names(self, repo: str, base: str) -> list[str]:
        """The check NAMES branch *base* requires (classic protection's summary
        plus rulesets), sorted, whether or not any has reported on a commit: a
        required check not created yet is still named. Empty when none is
        required. Spec 2026-10-07-cloud-triage §I, gate checks (p2-r1)."""
        ...

    def branch_rules(self, repo: str, branch: str) -> Any:
        """*branch*'s effective rules as the forge answers them (GitHub's
        `GET rules/branches/{branch}`: a list of `{type, parameters, ...}`), raising the
        forge's own error (the free-plan 403 included) for `fr.config.protection` to judge
        (spec 2026-11-19-event-driven-a-la-carte R7). A forge that cannot read rules
        raises `UnsupportedForgeOperation`."""
        ...

    def base_rules(self, repo: str, branch: str) -> BaseRules:
        """The rules on *branch* (merge-train-safety §D, R12): a `merge_queue` rule, and a
        strict required-status-checks rule (rulesets, and classic protection's `strict`).
        A forge without the concepts has neither."""
        ...

    def open_pr_for_head(self, repo: str, branch: str) -> dict[str, Any] | None:
        """`{number, url}` of the open PR whose head is *branch*, None when there
        is none. Reads no file list (§I step 6, p2-r7): `pr_view` gives the rest."""
        ...

    def pr_merge(self, repo: str, number: int, *, head_sha: str, method: str) -> None:
        """Merge the PR only if its head is still *head_sha*; *method* is one of
        `MERGE_METHODS`. Never bypasses branch protection: a refusal raises
        with the forge's own message."""
        ...

    def pr_create(self, repo: str, *, head: str, base: str, title: str, body: str) -> int:
        """Open a ready (never draft) PR from *head* into *base*; its number. The
        driver's per-wave state export (pages-goal R13). A refusal raises with the
        forge's own message."""
        ...

    def create_pr(
        self, repo: str, *, head: str, base: str, title: str, body: str, draft: bool
    ) -> dict[str, Any]:
        """Open a PR from *head* into *base*, a draft when *draft*: `{number, url}`.
        Batch adopt's supersede (spec 2026-10-06-triage-batch-adopt §C). A refusal
        raises with the forge's own message."""
        ...

    def close_pr(self, repo: str, number: int) -> None:
        """Close PR *number* unmerged (batch adopt's supersede, §C)."""
        ...

    def open_pr_in_repo(self, repo: str, branch: str) -> dict[str, Any] | None:
        """`{number, url}` of the open PR whose head *branch* is in THIS repo (a
        fork's PR on the same name is skipped), None when there is none."""
        ...

    def authenticated_login(self) -> str:
        """The account the forge credentials act as (`fr debt issue` trusts only
        issues this account or the workflow bot wrote)."""
        ...

    def edit_pr(self, repo: str, number: int, *, body: str) -> None:
        """Replace PR *number*'s description (`fr debt archive-pr` refreshes its
        one draft PR, R12)."""
        ...

    def delete_branch(self, repo: str, branch: str) -> None:
        """Delete *branch* on the forge (batch adopt's old head, §C)."""
        ...

    def closing_ref(self, repo: str, number: int) -> str:
        """The PR-body line that closes issue *number* of *repo* on merge."""
        ...

    def repo_merge_methods(self, repo: str) -> dict[str, Any]:
        """`{default, allowed}`: the viewer's default merge method for *repo*
        (one of `MERGE_METHODS`, or None) and the methods the repo allows."""
        ...

    def dispatch_workflow(self, repo: str, workflow: str, *, inputs: dict[str, str]) -> None:
        """Trigger a `workflow_dispatch` workflow of *repo* (by file name) with
        *inputs*, on the repo's default branch. Fire and forget: the forge
        answers once the dispatch is accepted, not when the run finishes. A
        refusal raises with the forge's own message. Implemented for GitHub
        only (`fr verification prerelease`, spec 2026-10-06-verification-strategies §H)."""
        ...

    # ---- triage collect's reads (spec 2026-10-06-forge-remainder §4.A) ----
    # Implemented for GitHub with `fr.gh`'s records unchanged; the glab/tea
    # adapters raise `UnsupportedForgeOperation` for each (triage is
    # GitHub-only by its own scope).

    def list_repos(self, owner: str, limit: int) -> list[dict[str, Any]]:
        """Every repo of *owner*, archived ones included (`{name, isArchived}`),
        so the caller can count the raw list against *limit*."""
        ...

    def list_issues(
        self,
        repo: str,
        state: str,
        limit: int,
        fields: str | None = None,
        labels: Sequence[str] | None = None,
    ) -> list[dict[str, Any]]:
        """One bulk issue list; *fields* None means the forge's default set, *labels*
        keeps only issues carrying all of them."""
        ...

    def issue_association(self, repo: str, number: int) -> str: ...

    def issue_associations(self, repo: str, state: str, limit: int) -> dict[int, str]:
        """Each issue's author association (`OWNER`, `MEMBER`, `NONE`, ...) by number, for
        the issues of *state* (spec 2026-11-17-triage-intake R1). glab and tea raise
        `UnsupportedForgeOperation`."""
        ...

    def list_prs(self, repo: str, state: str, limit: int) -> list[dict[str, Any]]: ...

    def list_open_prs(self, repo: str, limit: int) -> list[dict[str, Any]]: ...

    def list_label_names(self, repo: str, prefix: str) -> list[str]:
        """The names of *repo*'s labels starting with *prefix* (spec
        2026-11-29-tester-gate-walker R5). glab and tea raise `UnsupportedForgeOperation`."""
        ...

    def list_merged_prs_by_label(
        self, repo: str, label: str, limit: int, *, by_update: bool = False
    ) -> list[dict[str, Any]]:
        """The MERGED PRs of *repo* carrying *label*: `fr.gh.PR_LIST_FIELDS` plus `labels`
        (spec 2026-11-01-gate-backfill §I); with *by_update*, newest update first, each with
        its `updatedAt`. glab and tea raise `UnsupportedForgeOperation`."""
        ...

    def read_file_at_ref(self, repo: str, path: str, ref: str) -> str:
        """Raw text of *path* at *ref*; raises the backend's error when absent."""
        ...

    def latest_release(self, repo: str) -> str | None:
        """The tag of *repo*'s latest published release (`GET repos/{repo}/releases/latest`),
        None when it has none (spec 2026-10-07-cloud-triage R17, R18: the fr version every
        session should run). Raises the backend's error on any other failure."""
        ...

    def viewer_login(self) -> str:
        """The login the forge CLI is authenticated as."""
        ...

    def rate_limit(self) -> dict[str, Any]:
        """The host's rate budgets (`GET /rate_limit`, which costs nothing): the raw
        `{"resources": {"core": {limit, remaining, reset}, "graphql": …}}` answer
        (spec 2026-10-12-quota-pacing R1)."""
        ...

    def probe(self, path: str, etag: str | None) -> tuple[bool, str | None]:
        """A conditional REST read of *path* sent with *etag*: `(changed, etag)`, where a
        304 is `(False, etag)`, a 200 `(True, its ETag)`, a commit the forge does not hold
        `(False, None)`, and anything else, any other failure included,
        `(True, None)` (spec 2026-10-12-quota-pacing R8). Never raises."""
        ...

    def view_issue_record(self, repo: str, number: int, *, native: bool = False) -> dict[str, Any]:
        """The RAW issue record (on GitHub, `gh issue view --json
        ISSUE_VIEW_FIELDS`: title, url, label objects…) — distinct from the
        projected `view_issue` that observe, apply and the bridge rely on.
        `native` asks for any available parent and child count hints too."""
        ...

    def default_branch(self, *, cwd: Path, run: CommandRunner | None = None) -> str | None:
        """The default branch of the repository checked out at *cwd*, as the
        forge reports it; None when the CLI fails, is missing or prints
        nothing usable. Never raises for a CLI failure (spec
        2026-10-06-forge-remainder R2)."""
        ...

    def pr_for_branch(
        self, branch: str, *, cwd: Path, run: CommandRunner | None = None
    ) -> dict[str, Any] | None:
        """The PR/MR whose head is *branch* in the repository at *cwd*:
        `{"state": "OPEN"|"MERGED"|"CLOSED", "url": str, "mergedAt": str|None,
        "updatedAt": str|None}`, each forge's own state vocabulary coerced to that
        one. A merged PR may also carry headRefName, headRefOid, baseRefName,
        isCrossRepository and mergeCommit.oid for isolation's landing check.
        None when there is none, or the CLI fails, is missing or prints something
        unparseable."""
        ...

    def publication_project(self, repo: str) -> PublicationProject:
        """Read the canonical web destination and access before publishing issue text."""
        ...

    def issues_enabled(self, repo: str | None = None) -> bool | None:
        """Whether the forge has issues switched on for *repo* (`owner/repo`):
        True / False as the forge answers, None when it cannot say (no repo, a
        failed call, an unexpected shape, or a backend that cannot ask). Never
        raises — `fr init scaffold --tracking auto` reads None as
        inconclusive and refuses, naming the flag."""
        ...

    def repo_default_branch(self, repo: str) -> str:
        """*repo*'s default branch as the forge reports it (`fr triage queue add`'s base
        check, spec 2026-11-24-wave-queue-gaps R11). Raises the backend's error when it
        cannot be read, so a refusal never rests on an unread answer."""
        ...

    def repo_visibility(self, repo: str) -> str:
        """*repo*'s visibility as the forge reports it, lowercased: `public`, `private`
        or `internal` (spec 2026-10-07-cloud-triage §B, §C). Raises the backend's error
        when it cannot be read: the privacy guard refuses on an unreadable answer."""
        ...

    def pages_visibility(self, repo: str) -> str:
        """Who can read *repo*'s Pages site, as the forge reports it: `controlled` (only
        people who can read the repo), `public` (anyone) or `unknown` (no site, a backend
        that cannot ask, a failed read or an unexpected shape). Never raises: the Pages
        decision fails closed on `unknown` (spec 2026-11-04-repo-feature-settings R21)."""
        ...


class UnsupportedBatchOps:
    """The §3.J batch operations, each declared unsupported for `backend`.

    Mixed into `RealGlabClient` and `RealTeaClient` (spec
    2026-09-25-triage-batches §3.J): one method per operation, each raising
    `UnsupportedForgeOperation` naming itself, so a backend that gains one
    overrides exactly that method and the rest stay declared. This is the
    surface gh#611's forge parity table reads.
    """

    backend: str = "unknown"

    def _unsupported(self, op: str) -> UnsupportedForgeOperation:
        return UnsupportedForgeOperation(op, self.backend)

    def read_issue_children(
        self, repo: str, number: int
    ) -> tuple[IssueState, tuple[ChildState, ...]]:
        raise self._unsupported("read_issue_children")

    def list_sub_issues(self, repo: str, number: int) -> tuple[ChildState, ...]:
        raise self._unsupported("list_sub_issues")

    def parent_issue(self, repo: str, number: int) -> QualifiedIssue | None:
        raise self._unsupported("parent_issue")

    def attach_sub_issue(self, parent: QualifiedIssue, child: QualifiedIssue) -> None:
        raise self._unsupported("attach_sub_issue")

    def edit_pr_labels(
        self, repo: str, pr: int, *, add: frozenset[str], remove: frozenset[str]
    ) -> None:
        raise self._unsupported("edit_pr_labels")

    def comment_pr(self, repo: str, pr: int, body: str) -> None:
        raise self._unsupported("comment_pr")

    def list_issue_comments(self, repo: str, number: int) -> list[dict[str, Any]]:
        raise self._unsupported("list_issue_comments")

    def edit_issue_comment(self, repo: str, comment_id: int, body: str) -> None:
        raise self._unsupported("edit_issue_comment")

    def label_events(self, repo: str, number: int) -> list[dict[str, Any]]:
        raise self._unsupported("label_events")

    def head_changes(self, repo: str, number: int) -> list[HeadChange] | None:
        raise self._unsupported("head_changes")

    def branch_moves(
        self, repo: str, branch: str, pages: int = ACTIVITY_PAGE_CAP
    ) -> Iterator[HeadChange]:
        raise self._unsupported("branch_moves")

    def repo_permission(self, repo: str, login: str) -> str:
        raise self._unsupported("repo_permission")

    def list_prs_by_head(self, repo: str, branch: str) -> list[dict[str, Any]]:
        raise self._unsupported("list_prs_by_head")

    def prs_for_commit(self, repo: str, sha: str) -> list[dict[str, Any]]:
        raise self._unsupported("prs_for_commit")

    def ref_kind(self, repo: str, number: int) -> Literal["issue", "pr"] | None:
        raise self._unsupported("ref_kind")

    def pr_view(self, repo: str, number: int) -> dict[str, Any]:
        raise self._unsupported("pr_view")

    def pr_ready(self, repo: str, number: int) -> None:
        raise self._unsupported("pr_ready")

    def label_exists(self, repo: str, name: str) -> bool:
        raise self._unsupported("label_exists")

    def pr_required_checks(self, repo: str, number: int) -> list[dict[str, Any]]:
        raise self._unsupported("pr_required_checks")

    def pr_checks(self, repo: str, number: int) -> list[dict[str, Any]]:
        raise self._unsupported("pr_checks")

    def commit_checks(self, repo: str, sha: str) -> list[dict[str, Any]]:
        raise self._unsupported("commit_checks")

    def check_annotations(self, repo: str, check_run_id: int) -> list[dict[str, Any]]:
        raise self._unsupported("check_annotations")

    def ruleset(self, repo: str, ruleset_id: int) -> Any:
        raise self._unsupported("ruleset")

    def rerun_workflow_run(self, repo: str, run_id: int) -> None:
        raise self._unsupported("rerun_workflow_run")

    def rerun_failed_jobs(self, repo: str, run_id: int) -> None:
        raise self._unsupported("rerun_failed_jobs")

    def required_check_names(self, repo: str, base: str) -> list[str]:
        raise self._unsupported("required_check_names")

    def branch_rules(self, repo: str, branch: str) -> Any:
        raise self._unsupported("branch_rules")

    def base_rules(self, repo: str, branch: str) -> BaseRules:
        return BaseRules()  # a forge without the concepts has neither: not an error (R12)

    def open_pr_for_head(self, repo: str, branch: str) -> dict[str, Any] | None:
        raise self._unsupported("open_pr_for_head")

    def pr_merge(self, repo: str, number: int, *, head_sha: str, method: str) -> None:
        raise self._unsupported("pr_merge")

    def pr_create(self, repo: str, *, head: str, base: str, title: str, body: str) -> int:
        raise self._unsupported("pr_create")

    def create_pr(
        self, repo: str, *, head: str, base: str, title: str, body: str, draft: bool
    ) -> dict[str, Any]:
        raise self._unsupported("create_pr")

    def close_pr(self, repo: str, number: int) -> None:
        raise self._unsupported("close_pr")

    def edit_pr(self, repo: str, number: int, *, body: str) -> None:
        raise self._unsupported("edit_pr")

    def open_pr_in_repo(self, repo: str, branch: str) -> dict[str, Any] | None:
        raise self._unsupported("open_pr_in_repo")

    def open_pr_identity(self, repo: str, branch: str) -> dict[str, Any] | None:
        """The native single-PR read on forges without GitHub's batch PR operations."""
        raise self._unsupported("open_pr_identity")

    def authenticated_login(self) -> str:
        raise self._unsupported("authenticated_login")

    def delete_branch(self, repo: str, branch: str) -> None:
        raise self._unsupported("delete_branch")

    def closing_ref(self, repo: str, number: int) -> str:
        raise self._unsupported("closing_ref")

    def repo_merge_methods(self, repo: str) -> dict[str, Any]:
        raise self._unsupported("repo_merge_methods")

    def dispatch_workflow(self, repo: str, workflow: str, *, inputs: dict[str, str]) -> None:
        raise self._unsupported("dispatch_workflow")

    # Triage collect's reads (spec 2026-10-06-forge-remainder §4.A).

    def list_repos(self, owner: str, limit: int) -> list[dict[str, Any]]:
        raise self._unsupported("list_repos")

    def list_issues(
        self,
        repo: str,
        state: str,
        limit: int,
        fields: str | None = None,
        labels: Sequence[str] | None = None,
    ) -> list[dict[str, Any]]:
        raise self._unsupported("list_issues")

    def issue_association(self, repo: str, number: int) -> str:
        raise self._unsupported("issue_association")

    def issue_associations(self, repo: str, state: str, limit: int) -> dict[int, str]:
        raise self._unsupported("issue_associations")

    def list_prs(self, repo: str, state: str, limit: int) -> list[dict[str, Any]]:
        raise self._unsupported("list_prs")

    def list_open_prs(self, repo: str, limit: int) -> list[dict[str, Any]]:
        raise self._unsupported("list_open_prs")

    def list_label_names(self, repo: str, prefix: str) -> list[str]:
        raise self._unsupported("list_label_names")

    def list_merged_prs_by_label(
        self, repo: str, label: str, limit: int, *, by_update: bool = False
    ) -> list[dict[str, Any]]:
        raise self._unsupported("list_merged_prs_by_label")

    def read_file_at_ref(self, repo: str, path: str, ref: str) -> str:
        raise self._unsupported("read_file_at_ref")

    def latest_release(self, repo: str) -> str | None:
        raise self._unsupported("latest_release")

    def viewer_login(self) -> str:
        raise self._unsupported("viewer_login")

    def rate_limit(self) -> dict[str, Any]:
        raise self._unsupported("rate_limit")

    def probe(self, path: str, etag: str | None) -> tuple[bool, str | None]:
        raise self._unsupported("probe")

    def view_issue_record(self, repo: str, number: int, *, native: bool = False) -> dict[str, Any]:
        raise self._unsupported("view_issue_record")

    def repo_visibility(self, repo: str) -> str:
        raise self._unsupported("repo_visibility")

    def repo_default_branch(self, repo: str) -> str:
        raise self._unsupported("repo_default_branch")

    def pages_visibility(self, repo: str) -> str:
        return "unknown"  # a backend with no route for it (Gitea): fail closed


def declares_unsupported(client: object, op: str) -> bool:
    """Whether *client*'s adapter declares *op* unsupported: its method is still the
    `UnsupportedBatchOps` stub, which raises `UnsupportedForgeOperation` when called. The
    one definition a caller that may not make the call (a render) reads, and the same
    method the caller that does make it catches; the stealth guard passes reads through,
    so a guarded client answers as its adapter."""
    method = getattr(client, op, None)
    return getattr(method, "__func__", None) is getattr(UnsupportedBatchOps, op, object())


def require_supported(client: object, op: str) -> None:
    """Raise `UnsupportedForgeOperation` when *client*'s adapter declares *op* unsupported,
    before a caller makes the write that would precede it (a label created on a repo whose
    PRs cannot be labelled)."""
    if declares_unsupported(client, op):
        raise UnsupportedForgeOperation(op, str(getattr(client, "backend", "unknown")))


def open_pr_identity(client: GhClient, repo: str, branch: str) -> dict[str, Any] | None:
    """One same-repo open PR, with its URL, number, head, base and live draft contents.

    Never pick the first of several candidates. GitHub CI also needs to know whether
    this head has ever belonged to a different PR, even one that has since closed.
    """
    from fr.hostclient import PrIdentityError

    if isinstance(client, UnsupportedBatchOps):
        return client.open_pr_identity(repo, branch)
    history = client.list_prs_by_head(repo, branch)
    if len(history) >= 100:
        raise PrIdentityError(f"{repo}: incomplete PR history for {branch}")
    peers = []
    for row in history:
        if (
            row.get("headRefName") != branch
            or type(row.get("isCrossRepository")) is not bool
            or row.get("state") not in ("OPEN", "MERGED", "CLOSED")
        ):
            raise PrIdentityError(f"{repo}: unreadable PR history for {branch}")
        if not row["isCrossRepository"]:
            peers.append(row)
    opened = [p for p in peers if p["state"] == "OPEN"]
    if not opened:
        return None
    if len(opened) != 1:
        raise PrIdentityError(f"{repo}: multiple open PRs for {branch}")
    number, url = opened[0].get("number"), opened[0].get("url")
    if type(number) is not int or number < 1 or not url:
        raise PrIdentityError(f"{repo}: unreadable PR identity for {branch}")
    view = client.pr_view(repo, number)
    if (
        view.get("state") != "OPEN"
        or view.get("head_ref") != branch
        or str(view.get("head_repo")).casefold() != repo.casefold()
    ):
        raise PrIdentityError(f"{repo}: PR #{number} no longer has the open head {branch}")
    return {**view, "number": number, "url": url, "sole_head": len(peers) == 1}


def native_children(client: GhClient, repo: str, number: int) -> tuple[ChildState, ...] | None:
    """Only an explicit capability declaration means unchecked, never a failed read."""
    from fr.hostclient import NativeIssueError

    if declares_unsupported(client, "list_sub_issues"):
        return None
    children = client.list_sub_issues(repo, number)
    if not isinstance(children, tuple):
        raise NativeIssueError(f"{repo}#{number}: incomplete native child list")
    return children


def forge_failure_kind(exc: Exception) -> str:
    """An operator diagnostic without forge argv, response bodies or credentials."""
    if isinstance(exc, HostRefusedError):
        return "host not trusted"
    from fr.hostclient import forge_error_kind

    message = str(exc).lower()
    if forge_error_kind(exc) == "rate_limit" or "http 429" in message:
        return "forge rate limit; wait before retrying"
    if "timed out" in message or "timeout" in message or isinstance(exc, TimeoutError):
        return "forge timeout"
    if "forbidden" in message or "403" in message:
        return "access denied"
    if "404" in message:
        return "issue not found or inaccessible"
    if isinstance(exc, ValueError) or "invalid json" in message:
        return "invalid forge response"
    return "forge request failed"


def live_close_verdict(client: GhClient, issue: QualifiedIssue) -> CloseVerdict:
    """A read failure holds the issue just like an open child, never like unsupported."""
    from fr.hostclient import FORGE_ERRORS

    failures: tuple[type[Exception], ...] = (
        *FORGE_ERRORS,
        OSError,
        ValueError,
        UnsupportedForgeOperation,
    )
    try:
        children = native_children(client, issue.repo, issue.number)
    except failures as exc:
        from dataclasses import replace

        held = child_close_verdict(issue, (), unreadable=True)
        return replace(held, reason=f"{forge_failure_kind(exc)}; {held.reason}")
    return child_close_verdict(issue, children)


def require_closable(client: GhClient, repo: str, number: int) -> None:
    """Preflight before any close-related write or instruction, not just the final state edit."""
    from fr.hostclient import NativeIssueError

    children = native_children(client, repo, number)
    if children is None:
        return
    issue = QualifiedIssue(repo, number)
    verdict = child_close_verdict(issue, children)
    if not verdict.allowed:
        raise NativeIssueError(f"not closing {issue}: {verdict.reason}")

"""In-memory fake GhClient for unit tests.

Records each successful mutation as a `("method", kwargs_dict)` tuple
in `.calls`. Failed mutations are NOT recorded — they're tracked
separately on `.attempted_mutations` so tests asserting on `.calls`
see only what actually happened.

Errors can be configured to fire on the Nth attempted mutation
(0-indexed) via `fail_on_mutation`.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from fr.gh import GhError
from fr.ghclient import BaseRules, HeadChange, PublicationProject
from fr.issue_relations import ChildState, IssueState, QualifiedIssue


class TrustAnswers:
    """The label-trust reads (spec 2026-11-29-release-app-hardening-2 R1-R3) for a forge
    fake: every trust label added by `trust_adder`, each login holding `trust_perms`' entry
    (default `admin`), and fr acting as `trust_adder`. A fake that mixes it in records an
    approval, release or lift exactly as it did before the rule; a test about trust sets
    the attributes."""

    trust_adder = "operator"
    trust_perms: dict[str, str] = {}  # noqa: RUF012 — read-only default; a test assigns
    TRUST_LABELS = ("approved-fr", "gate:ops-pre-passed", "fr-queue:release")

    def label_events(self, repo: str, number: int) -> list[dict[str, Any]]:
        """Each trust label, and each post-merge pass label the PR's view carries, added by
        `trust_adder` (whether a pass counts asks its adder: only-operator-approves R7)."""
        from fr.labels import post_merge_passes

        view = getattr(self, "pr_view", None)
        try:
            passes = post_merge_passes((view(repo, number) if view else {}).get("labels"))
        except KeyError:  # a fake with no such PR has no pass label; a failed read is raised
            passes = ()
        return [{"event": "labeled", "label": x, "actor": self.trust_adder,
                 "created_at": "2026-11-29T00:00:00Z"}
                for x in (*self.TRUST_LABELS, *passes)]  # fmt: skip

    def head_changes(self, repo: str, number: int) -> list[HeadChange] | None:
        """The push record (gates-and-queue R33): the head `pr_view` reads, pushed once, the
        day before the labels, so an approval is recorded at the head the test sees."""
        view = getattr(self, "pr_view", None)
        head = str((view(repo, number) if view is not None else {}).get("head_oid") or "")
        return [HeadChange("2026-11-28T00:00:00Z", "", head, False)]

    def repo_permission(self, repo: str, login: str) -> str:
        return self.trust_perms.get(login, "admin")

    def viewer_login(self) -> str:
        return self.trust_adder


@dataclass
class FakeIssue:
    number: int
    state: str = "OPEN"
    labels: set[str] = field(default_factory=set)
    assignees: tuple[str, ...] = ()
    body: str = ""
    linked_prs: list[dict[str, Any]] = field(default_factory=list)
    parent: QualifiedIssue | None = None


def valid_epic_index() -> str:
    """A local fr-authored marker, not a forge response."""
    import base64
    import json

    payload = json.dumps({"slug": "demo", "sub_features": []}).encode()
    data = base64.b64encode(payload).decode()
    return f"<!-- fr-epic:demo -->\n<!-- fr-epic-data: {data} -->\n<!-- /fr-epic -->"


class FakeGhError(GhError):
    """The fake's forge failure: a `GhError`, as `RealGhClient` would raise."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


def _ref_call(repo: str, path: str, ref: str | None) -> dict[str, str]:
    """A contents read as `calls` records it: the ref only when one was asked for."""
    return {"repo": repo, "path": path} if ref is None else {"repo": repo, "path": path, "ref": ref}


class FakeGhClient(TrustAnswers):
    """Test double for `GhClient`."""

    def __init__(self) -> None:
        self.issues: dict[tuple[str, int], FakeIssue] = {}
        self.issue_titles: dict[tuple[str, int], str] = {}
        self.issue_authors: dict[tuple[str, int], str] = {}
        self.repo_labels: dict[str, set[str]] = {}
        self.calls: list[tuple[str, dict[str, Any]]] = []
        self.label_checks: list[tuple[str, str]] = []
        # (repo, pr) -> labels `edit_pr_labels` leaves on the PR (exit-gates R7).
        self.pr_labels: dict[tuple[str, int], set[str]] = {}
        # The label events `edit_pr_labels` made, as GitHub records them: adding a label that is
        # already on, or removing one that is not, makes no event (only-operator-approves R7).
        self.label_log: list[dict[str, Any]] = []
        # repo -> the merged PR records `list_merged_prs_by_label` filters by label.
        self.merged_prs: dict[str, list[dict[str, Any]]] = {}
        self.labels_missing: set[str] = set()
        self.attempted_mutations: int = 0
        self._next_issue_number: dict[str, int] = {}
        # Fail on Nth attempted mutation (0-indexed). The mutation is NOT
        # recorded in .calls when it fails.
        self.fail_on_mutation: int | None = None
        # (repo, path) pairs the fake contents API reports as existing.
        self.remote_files: set[tuple[str, str]] = set()
        self.ref_files: set[tuple[str, str, str]] = set()
        # (repo, name) -> an Actions repository variable's value (`repo_variable`), and the
        # workflow dispatches the fake accepted; `dispatch_error` makes the next ones refuse.
        self.repo_variables: dict[tuple[str, str], str] = {}
        self.dispatches: list[tuple[str, str, dict[str, str]]] = []
        self.dispatch_error: Exception | None = None
        # (repo, path) -> raw file content, backing list_dir / read_file
        # (the cross-repo spec-status resolver, #339).
        self.remote_tree: dict[tuple[str, str], str] = {}
        # (repo, number) -> comments, oldest first, in the adapter's
        # `list_issue_comments` shape (spec 2026-09-25-triage-batches §3.J).
        self.issue_comments: dict[tuple[str, int], list[dict[str, Any]]] = {}
        # Ids `comment_issue` assigns, and the creation time it stamps.
        self.next_comment_id: int = 1000
        self.comment_created_at: str = "2026-09-26T00:00:00Z"
        self.comment_author: str = "operator"  # the login triage facts name as viewer
        self.comment_association: str = "NONE"  # GitHub's authorAssociation (R17)
        # (repo, number) -> PR record: `{number, title, body, state, draft, head_ref,
        # base_ref, url, created_at}` (batch adopt's supersede, spec 2026-10-06 §C).
        self.prs: dict[tuple[str, int], dict[str, Any]] = {}
        # (repo, branch) the fake forge holds; delete_branch removes one.
        self.remote_branches: set[tuple[str, str]] = set()
        self._next_pr_number: int = 100
        # When set, every PR create_pr opens is stamped with this creation time;
        # otherwise with the real clock, as the forge would.
        self.pr_created_at: str | None = None
        # (repo, sha) -> `commit_checks` records (spec 2026-10-07-cloud-triage §I),
        # loaded by a test from captured fixtures; an unknown sha reports none.
        self.commit_checks_by_sha: dict[tuple[str, str], list[dict[str, Any]]] = {}
        # (repo, ruleset id) -> the `ruleset` reply (queue-delivery-evidence R1); an
        # exception there is raised, an unknown id answers like a 404.
        self.rulesets: dict[tuple[str, int], Any] = {}
        # (repo, check run id) -> its `check_annotations` (R3); an unknown id has none.
        self.annotations: dict[tuple[str, int], Any] = {}
        # (repo, number) -> `pr_required_checks` rows.
        self.required_checks: dict[tuple[str, int], list[dict[str, Any]]] = {}
        # (repo, base branch) -> `required_check_names` (spec §I, p2-r1).
        self.required_names: dict[tuple[str, str], list[str]] = {}
        # OWNER/REPO -> visibility; a repo missing here cannot be read (GhError).
        self.visibility: dict[str, str] = {}
        # (repo, sha) -> PRs `prs_for_commit` maps the commit to (gate-backfill R3).
        self.commit_prs: dict[tuple[str, str], list[dict[str, Any]]] = {}
        self.commit_prs_error: Exception | None = None

    # ---- preload helpers (test setup) ----

    def add_pr(self, repo: str, number: int, **fields: Any) -> dict[str, Any]:
        record = {
            "number": number,
            "title": "",
            "body": "",
            "state": "OPEN",
            "draft": False,
            "head_ref": "",
            "base_ref": "main",
            "url": f"https://github.com/{repo}/pull/{number}",
            "created_at": "2026-10-01T00:00:00Z",
            "author": "operator",
            "cross_repo": False,
            "mergeable": "MERGEABLE",
            **fields,
        }
        self.prs[(repo, number)] = record
        return record

    def add_issue(
        self,
        repo: str,
        number: int,
        *,
        state: str = "OPEN",
        labels: set[str] | None = None,
        assignees: tuple[str, ...] = (),
        body: str = "",
        linked_prs: list[dict[str, Any]] | None = None,
        parent: QualifiedIssue | None = None,
    ) -> FakeIssue:
        issue = FakeIssue(
            number=number,
            state=state,
            labels=set(labels or set()),
            assignees=assignees,
            body=body,
            linked_prs=list(linked_prs or []),
            parent=parent,
        )
        self.issues[(repo, number)] = issue
        return issue

    # ---- read methods ----

    has_issues = True

    def publication_project(self, repo: str) -> PublicationProject:
        return PublicationProject(f"https://github.com/{repo}", self.has_issues, True, "main")

    def issues_enabled(self, repo: str | None = None) -> bool:
        return self.has_issues

    def ref_kind(self, repo: str, number: int) -> str | None:
        if (repo, number) in self.prs:
            return "pr"
        return "issue" if (repo, number) in self.issues else None

    def scan_issue_bodies(self, repo: str, *, limit: int) -> list[dict[str, Any]]:
        return self.list_issues(repo, "all", limit)

    def _issue(self, issue: QualifiedIssue) -> FakeIssue:
        try:
            return self.issues[(issue.repo, issue.number)]
        except KeyError as exc:
            raise FakeGhError(f"HTTP 404: issue {issue} not found") from exc

    def read_issue_children(
        self, repo: str, number: int
    ) -> tuple[IssueState, tuple[ChildState, ...]]:
        state = self._issue(QualifiedIssue(repo, number)).state
        return IssueState(state.lower()), self.list_sub_issues(repo, number)

    def list_sub_issues(self, repo: str, number: int) -> tuple[ChildState, ...]:
        self.calls.append(("list_sub_issues", {"repo": repo, "number": number}))
        parent = QualifiedIssue(repo, number)
        self._issue(parent)
        return tuple(
            ChildState(QualifiedIssue(owner, n), IssueState(child.state.lower()))
            for (owner, n), child in self.issues.items()
            if child.parent == parent
        )

    def parent_issue(self, repo: str, number: int) -> QualifiedIssue | None:
        self.calls.append(("parent_issue", {"repo": repo, "number": number}))
        return self._issue(QualifiedIssue(repo, number)).parent

    def view_issue_record(self, repo: str, number: int, *, native: bool = False) -> dict[str, Any]:
        """The raw record: title and body as the forge holds them now."""
        self.calls.append(("view_issue_record", {"repo": repo, "number": number}))
        if (repo, number) not in self.issues:
            raise FakeGhError(f"HTTP 404: issue {repo}#{number} not found")
        i = self.issues[(repo, number)]
        return {
            "number": number,
            "title": self.issue_titles.get((repo, number), ""),
            "body": i.body,
            "author": {"login": self.issue_authors.get((repo, number), self.comment_author)},
            "state": i.state,
            "labels": [{"name": n} for n in sorted(i.labels)],
            "url": f"https://github.com/{repo}/issues/{number}",
        }

    def view_issue(self, repo: str, number: int) -> dict[str, Any]:
        if (repo, number) not in self.issues:
            raise FakeGhError(f"HTTP 404: issue {repo}#{number} not found")
        i = self.issues[(repo, number)]
        return {
            "state": i.state,
            "labels": sorted(i.labels),
            "assignees": list(i.assignees),
            "body": i.body,
        }

    def list_linked_prs(self, repo: str, issue_number: int) -> list[dict[str, Any]]:
        i = self.issues.get((repo, issue_number))
        if i is None:
            return []
        return list(i.linked_prs)

    def file_exists(self, repo: str, path: str, *, ref: str | None = None) -> bool:
        self.calls.append(("file_exists", _ref_call(repo, path, ref)))
        if ref is not None:
            return (repo, ref, path) in self.ref_files
        return (repo, path) in self.remote_files

    def repo_variable(self, repo: str, name: str) -> str | None:
        self.calls.append(("repo_variable", {"repo": repo, "name": name}))
        return self.repo_variables.get((repo, name))

    def dispatch_workflow(self, repo: str, workflow: str, *, inputs: dict[str, str]) -> None:
        self.calls.append(("dispatch_workflow", {"repo": repo, "workflow": workflow}))
        if self.dispatch_error is not None:
            raise self.dispatch_error
        self.dispatches.append((repo, workflow, dict(inputs)))

    def list_dir(self, repo: str, path: str, *, ref: str | None = None) -> list[str]:
        self.calls.append(("list_dir", _ref_call(repo, path, ref)))
        prefix = f"{path.rstrip('/')}/"
        if ref is not None:
            return sorted(
                {
                    p[len(prefix) :].split("/", 1)[0]
                    for r, b, p in self.ref_files
                    if (r, b) == (repo, ref) and p.startswith(prefix)
                }
            )
        names: set[str] = set()
        for r, p in self.remote_tree:
            if r == repo and p.startswith(prefix):
                names.add(p[len(prefix) :].split("/", 1)[0])
        return sorted(names)

    def read_file(self, repo: str, path: str) -> str:
        self.calls.append(("read_file", {"repo": repo, "path": path}))
        try:
            return self.remote_tree[(repo, path)]
        except KeyError as e:
            raise FakeGhError(f"Not Found (HTTP 404): no such remote file: {repo}:{path}") from e

    def read_file_at_ref(self, repo: str, path: str, ref: str) -> str:
        """`remote_tree` at the default branch (`HEAD`); every other ref holds nothing, so no
        `fr-config` quiet switch is ever found. Not logged in `calls`: a forge-side read of a
        repo's configuration (`.fr/triage.yaml` for its `pr_authors`) is no test's subject
        unless it asks for it through `remote_tree`."""
        if ref == "HEAD" and (repo, path) in self.remote_tree:
            return self.remote_tree[(repo, path)]
        raise FakeGhError(f"Not Found (HTTP 404): no such remote file: {repo}:{path}@{ref}")

    # ---- mutation methods ----

    def _gate(self) -> None:
        """Increment the attempt counter; raise if this attempt is configured to fail."""
        idx = self.attempted_mutations
        self.attempted_mutations += 1
        if self.fail_on_mutation is not None and idx == self.fail_on_mutation:
            raise FakeGhError(f"configured failure on mutation {idx}")

    def attach_sub_issue(self, parent: QualifiedIssue, child: QualifiedIssue) -> None:
        member = self._issue(child)
        self._issue(parent)
        if parent == child:
            raise FakeGhError(f"{child}: cannot attach an issue to itself")
        if member.parent == parent:
            return
        if member.parent is not None:
            raise FakeGhError(f"{child}: already attached to {member.parent}")
        self._gate()
        member.parent = parent
        self.calls.append(("attach_sub_issue", {"parent": parent, "child": child}))

    def edit_issue_labels(
        self,
        repo: str,
        number: int,
        *,
        add: frozenset[str],
        remove: frozenset[str],
    ) -> None:
        self._gate()
        unknown = set(add or set()) - self.repo_labels.get(repo, set())
        if unknown:
            raise FakeGhError(f"label not found on {repo}: {sorted(unknown)}")
        self.calls.append(
            ("edit_issue_labels", {"repo": repo, "number": number, "add": add, "remove": remove})
        )
        i = self.issues[(repo, number)]
        i.labels = (i.labels | set(add)) - set(remove)

    def edit_pr_labels(
        self, repo: str, pr: int, *, add: frozenset[str], remove: frozenset[str]
    ) -> None:
        self._gate()
        self.calls.append(
            ("edit_pr_labels", {"repo": repo, "pr": pr, "add": add, "remove": remove})
        )
        p = self.prs.get((repo, pr))
        on = set(self.pr_view(repo, pr).get("labels") or []) if p is not None else set()
        at = f"2026-11-30T00:{len(self.label_log) // 60:02d}:{len(self.label_log) % 60:02d}Z"
        self.label_log += [{"event": "unlabeled", "label": n, "actor": self.trust_adder,
                            "created_at": at} for n in sorted(set(remove) & on)]  # fmt: skip
        self.label_log += [{"event": "labeled", "label": n, "actor": self.trust_adder,
                            "created_at": at} for n in sorted(set(add) - on)]  # fmt: skip
        if p is not None:
            p["labels"] = [n for n in p.get("labels", []) if n not in remove]
        labels = self.pr_labels.setdefault((repo, pr), set())
        self.pr_labels[(repo, pr)] = (labels | set(add)) - set(remove)

    def label_events(self, repo: str, number: int) -> list[dict[str, Any]]:
        """`TrustAnswers`' events for the labels `label_log` never names, then the log."""
        logged = {e["label"] for e in self.label_log}
        base = [e for e in super().label_events(repo, number) if e["label"] not in logged]
        return [*base, *self.label_log]

    def comment_pr(self, repo: str, pr: int, body: str) -> None:
        self._gate()
        self.calls.append(("comment_pr", {"repo": repo, "pr": pr, "body": body}))
        self.next_comment_id += 1  # like GitHub, a PR comment is an issue comment
        self.issue_comments.setdefault((repo, pr), []).append(
            {
                "association": self.comment_association,
                "author": self.comment_author,
                "body": body,
                "created_at": self.comment_created_at,
                "id": self.next_comment_id,
            }
        )

    def edit_issue_state(
        self,
        repo: str,
        number: int,
        *,
        state: str,
        reason: str | None = None,
    ) -> None:
        self._gate()
        if state not in ("OPEN", "CLOSED"):
            raise ValueError(f"unknown issue state: {state!r}")
        self.calls.append(
            ("edit_issue_state", {"repo": repo, "number": number, "state": state, "reason": reason})
        )
        self.issues[(repo, number)].state = state

    def edit_issue_body(self, repo: str, number: int, body: str) -> None:
        self._gate()
        self.calls.append(("edit_issue_body", {"repo": repo, "number": number, "body": body}))
        self.issues[(repo, number)].body = body

    def authenticated_login(self) -> str:
        return self.comment_author

    def open_pr_in_repo(self, repo: str, branch: str) -> dict[str, Any] | None:
        self.calls.append(("open_pr_in_repo", {"repo": repo, "branch": branch}))
        for (r, _), p in sorted(self.prs.items()):
            if (
                r == repo
                and p["head_ref"] == branch
                and p["state"] == "OPEN"
                and not p.get("cross_repo", False)
            ):
                return {"number": p["number"], "url": p["url"]}
        return None

    def edit_issue(self, repo: str, number: int, *, title: str, body: str) -> None:
        self._gate()
        self.calls.append(
            ("edit_issue", {"repo": repo, "number": number, "title": title, "body": body})
        )
        self.issues[(repo, number)].body = body
        self.issue_titles[(repo, number)] = title

    def list_open_issues_with_body(
        self, repo: str, *, search: tuple[str, ...], limit: int
    ) -> list[dict[str, Any]]:
        from fr.ghclient import filter_issues_by_body

        self.calls.append(("list_open_issues_with_body", {"repo": repo, "search": search}))
        raw = [
            {
                "number": n,
                "title": self.issue_titles.get((r, n), ""),
                "body": i.body,
                "labels": sorted(i.labels),
                "author": {"login": self.issue_authors.get((r, n), self.comment_author)},
            }
            for (r, n), i in sorted(self.issues.items())
            if r == repo and i.state == "OPEN"
        ]
        return filter_issues_by_body(raw, search, limit)

    def close_issue(self, repo: str, number: int, comment: str) -> None:
        self._gate()
        self.calls.append(("close_issue", {"repo": repo, "number": number, "comment": comment}))
        self.issues[(repo, number)].state = "CLOSED"

    def comment_issue(self, repo: str, number: int, body: str) -> None:
        self._gate()
        self.calls.append(("comment_issue", {"repo": repo, "number": number, "body": body}))
        self.next_comment_id += 1
        self.issue_comments.setdefault((repo, number), []).append(
            {
                "association": self.comment_association,
                "author": self.comment_author,
                "body": body,
                "created_at": self.comment_created_at,
                "id": self.next_comment_id,
            }
        )

    def list_issue_comments(self, repo: str, number: int) -> list[dict[str, Any]]:
        self.calls.append(("list_issue_comments", {"repo": repo, "number": number}))
        return [dict(c) for c in self.issue_comments.get((repo, number), [])]

    def edit_issue_comment(self, repo: str, comment_id: int, body: str) -> None:
        self._gate()
        self.calls.append(
            ("edit_issue_comment", {"repo": repo, "comment_id": comment_id, "body": body})
        )
        for (r, _), comments in self.issue_comments.items():
            for c in comments:
                if r == repo and c.get("id") == comment_id:
                    c["body"] = body
                    return
        raise FakeGhError(f"no comment {comment_id} on {repo}")

    def list_label_names(self, repo: str, prefix: str) -> list[str]:
        self.calls.append(("list_label_names", {"repo": repo, "prefix": prefix}))
        names = {lb["name"] for p in self.merged_prs.get(repo, []) for lb in p.get("labels", [])}
        return sorted(n for n in names if n.startswith(prefix))

    def list_merged_prs_by_label(
        self, repo: str, label: str, limit: int, *, by_update: bool = False
    ) -> list[dict[str, Any]]:
        self.calls.append(
            ("list_merged_prs_by_label", {"repo": repo, "label": label, "limit": limit})
        )
        return [
            dict(p)
            for p in self.merged_prs.get(repo, [])
            if label in {lb["name"] for lb in p.get("labels", [])}
        ][:limit]

    def list_prs_by_head(self, repo: str, branch: str) -> list[dict[str, Any]]:
        """`gh pr list --head` records (`number, title, state, isDraft, createdAt, url,
        headRefName, author, isCrossRepository`)."""
        self.calls.append(("list_prs_by_head", {"repo": repo, "branch": branch}))
        return [
            {
                "number": p["number"],
                "title": p["title"],
                "state": p["state"],
                "isDraft": p["draft"],
                "createdAt": p["created_at"],
                "url": p["url"],
                "headRefName": p["head_ref"],
                "author": {"login": p["author"]},
                "isCrossRepository": p["cross_repo"],
            }
            for (r, _), p in sorted(self.prs.items())
            if r == repo and p["head_ref"] == branch
        ]

    def base_rules(self, repo: str, branch: str) -> BaseRules:
        return getattr(self, "rules", BaseRules())

    def branch_rules(self, repo: str, branch: str) -> Any:
        """`rules/branches/<b>` (R7): the reply a test set in `branch_rule_replies`, else no
        rules; an exception there is raised."""
        self.calls.append(("branch_rules", {"repo": repo, "branch": branch}))
        reply = getattr(self, "branch_rule_replies", {}).get((repo, branch), [])
        if isinstance(reply, Exception):
            raise reply
        return reply

    def ruleset(self, repo: str, ruleset_id: int) -> Any:
        self.calls.append(("ruleset", {"repo": repo, "id": ruleset_id}))
        reply = self.rulesets.get((repo, ruleset_id))
        if reply is None:
            raise FakeGhError(f"HTTP 404: Not Found (repos/{repo}/rulesets/{ruleset_id})")
        if isinstance(reply, Exception):
            raise reply
        return reply

    def check_annotations(self, repo: str, check_run_id: int) -> list[dict[str, Any]]:
        self.calls.append(("check_annotations", {"repo": repo, "id": check_run_id}))
        reply = self.annotations.get((repo, check_run_id), [])
        if isinstance(reply, Exception):
            raise reply
        return list(reply)

    def required_check_names(self, repo: str, base: str) -> list[str]:
        self.calls.append(("required_check_names", {"repo": repo, "base": base}))
        return sorted(self.required_names.get((repo, base), []))

    def open_pr_for_head(self, repo: str, branch: str) -> dict[str, Any] | None:
        self.calls.append(("open_pr_for_head", {"repo": repo, "branch": branch}))
        for (r, _), p in sorted(self.prs.items()):
            if r == repo and p["head_ref"] == branch and p["state"] == "OPEN":
                return {"number": p["number"], "url": p["url"]}
        return None

    def commit_checks(self, repo: str, sha: str) -> list[dict[str, Any]]:
        self.calls.append(("commit_checks", {"repo": repo, "sha": sha}))
        return [dict(r) for r in self.commit_checks_by_sha.get((repo, sha), [])]

    def rerun_workflow_run(self, repo: str, run_id: int) -> None:
        """`POST actions/runs/{id}/rerun` (run-state-ci-cost R7): recorded, nothing else."""
        self._gate()
        self.calls.append(("rerun_workflow_run", {"repo": repo, "run_id": run_id}))

    def rerun_failed_jobs(self, repo: str, run_id: int) -> None:
        """`POST actions/runs/{id}/rerun-failed-jobs`: recorded, nothing else."""
        self._gate()
        self.calls.append(("rerun_failed_jobs", {"repo": repo, "run_id": run_id}))

    def pr_view(self, repo: str, number: int) -> dict[str, Any]:
        self.calls.append(("pr_view", {"repo": repo, "number": number}))
        p = self.prs[(repo, number)]
        return {
            "state": p["state"],
            "draft": p["draft"],
            "head_oid": p.get("head_oid", ""),
            **({"merge_commit": p["merge_commit"]} if "merge_commit" in p else {}),
            "head_ref": p["head_ref"],
            "base_ref": p["base_ref"],
            "mergeable": p["mergeable"],
            "title": p["title"],
            "body": p["body"],
            "labels": sorted(set(p.get("labels", [])) | self.pr_labels.get((repo, number), set())),
            # a cross-repo PR's head lives in a fork (l-security-r2); "" is a fork that is gone
            "head_repo": p.get(
                "head_repo", f"fork/{repo.split('/')[-1]}" if p.get("cross_repo") else repo
            ),
        }

    def prs_for_commit(self, repo: str, sha: str) -> list[dict[str, Any]]:
        """`GET repos/{repo}/commits/{sha}/pulls`: what a test loaded into `commit_prs`;
        a sha it never loaded maps to no PR. A test sets `commit_prs_error` to raise."""
        self.calls.append(("prs_for_commit", {"repo": repo, "sha": sha}))
        if self.commit_prs_error is not None:
            raise self.commit_prs_error
        return [dict(p) for p in self.commit_prs.get((repo, sha), [])]

    def viewer_login(self) -> str:
        return self.comment_author

    def issue_association(self, repo: str, number: int) -> str:
        self.calls.append(("issue_association", {"repo": repo, "number": number}))
        return self.comment_association

    def issue_associations(self, repo: str, state: str, limit: int) -> dict[int, str]:
        return {}

    def list_issues(
        self,
        repo: str,
        state: str,
        limit: int,
        fields: str | None = None,
        labels: Any = None,
    ) -> list[dict[str, Any]]:
        self.calls.append(
            ("list_issues", {"repo": repo, "state": state, "labels": list(labels or ())})
        )
        want = {state.upper()} if state != "all" else {"OPEN", "CLOSED"}
        return [
            {
                "number": n,
                "title": self.issue_titles.get((r, n), ""),
                "body": i.body,
                "labels": [{"name": x} for x in sorted(i.labels)],
                "author": {"login": self.issue_authors.get((r, n), self.comment_author)},
                "state": i.state,
            }
            for (r, n), i in sorted(self.issues.items())
            if r == repo and i.state in want and set(labels or ()) <= i.labels
        ][:limit]

    def pr_ready(self, repo: str, number: int) -> None:
        self.calls.append(("pr_ready", {"repo": repo, "number": number}))
        self.prs[(repo, number)]["draft"] = False

    def label_exists(self, repo: str, name: str) -> bool:
        """The approval label is defined unless a test lists *repo* in
        `labels_missing` (merge-train-safety R4); kept out of `calls`, which
        the call-sequence assertions predate."""
        self.label_checks.append((repo, name))
        if repo in self.labels_missing:  # only what `ensure_labels` has made since
            return name in self.repo_labels.get(repo, set())
        return True

    def pr_required_checks(self, repo: str, number: int) -> list[dict[str, Any]]:
        """`{name, bucket, state}` rows a test preloads in `required_checks`."""
        self.calls.append(("pr_required_checks", {"repo": repo, "number": number}))
        return [dict(r) for r in self.required_checks.get((repo, number), [])]

    def create_pr(
        self, repo: str, *, head: str, base: str, title: str, body: str, draft: bool
    ) -> dict[str, Any]:
        self._gate()
        self.calls.append(
            (
                "create_pr",
                {"repo": repo, "head": head, "base": base, "title": title, "body": body,
                 "draft": draft},
            )
        )  # fmt: skip
        number = self._next_pr_number
        self._next_pr_number += 1
        made = self.add_pr(
            repo, number, title=title, body=body, draft=draft, head_ref=head, base_ref=base,
            # whole seconds, as GitHub's createdAt is
            created_at=self.pr_created_at or datetime.now(UTC).replace(microsecond=0).isoformat(),
        )  # fmt: skip
        return {"number": number, "url": made["url"]}

    def edit_pr(self, repo: str, number: int, *, body: str) -> None:
        self._gate()
        self.calls.append(("edit_pr", {"repo": repo, "number": number, "body": body}))
        self.prs[(repo, number)]["body"] = body

    def close_pr(self, repo: str, number: int) -> None:
        self._gate()
        self.calls.append(("close_pr", {"repo": repo, "number": number}))
        self.prs[(repo, number)]["state"] = "CLOSED"

    def delete_branch(self, repo: str, branch: str) -> None:
        self._gate()
        self.calls.append(("delete_branch", {"repo": repo, "branch": branch}))
        self.remote_branches.discard((repo, branch))

    def closing_ref(self, repo: str, number: int) -> str:
        """GitHub's closing line, as `RealGhClient.closing_ref` spells it."""
        return f"Closes {repo}#{number}"

    def repo_merge_methods(self, repo: str) -> dict[str, Any]:
        """A repo allowing every method, merge by default (a push landing needs merge commits)."""
        return {"default": "merge", "allowed": ["merge", "rebase", "squash"]}

    def repo_visibility(self, repo: str) -> str:
        self.calls.append(("repo_visibility", {"repo": repo}))
        if repo not in self.visibility:
            raise GhError(f"HTTP 404: Not Found (repos/{repo})")
        return self.visibility[repo]

    def create_issue(
        self,
        repo: str,
        *,
        title: str,
        body: str,
        labels: frozenset[str],
    ) -> str:
        self._gate()
        unknown = set(labels or set()) - self.repo_labels.get(repo, set())
        if unknown:
            raise FakeGhError(f"label not found on {repo}: {sorted(unknown)}")
        self.calls.append(
            ("create_issue", {"repo": repo, "title": title, "body": body, "labels": labels})
        )
        n = self._next_issue_number.get(repo, 1)
        self._next_issue_number[repo] = n + 1
        self.issues[(repo, n)] = FakeIssue(number=n, body=body, labels=set(labels))
        self.issue_titles[repo, n] = title
        return f"https://github.com/{repo}/issues/{n}"

    def ensure_labels(self, repo: str, labels: list[Any]) -> None:
        self._gate()
        self.calls.append(("ensure_labels", {"repo": repo, "labels": list(labels)}))
        bag = self.repo_labels.setdefault(repo, set())
        for lbl in labels:
            name = lbl if isinstance(lbl, str) else lbl.name
            bag.add(name)

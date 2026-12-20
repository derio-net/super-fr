"""Production TeaClient — wraps the `tea` CLI for Gitea-backed repos.

Conforms to `fr.ghclient.GhClient` structurally. Read methods shape tea's
JSON output into the contract that `observe`/`diff` expect. Write methods
delegate to `fr.tea`'s helpers, mirroring `fr.real_ghclient.RealGhClient`'s
structure.

Gitea-specific shape notes (verified against Gitea's live swagger spec —
see docs/fr/specs/
2026-07-09-multi-backend-git-host-adapters-design.md §5):
- Issue state is lowercase `open`/`closed`.
- Issue `labels`/`assignees` ARE full objects (like GitHub's `[{name:...}]`
  / `[{login:...}]`), NOT plain strings (unlike GitLab's).
- `list_linked_prs` has no dedicated "related PRs" endpoint. Implemented
  via the issue's timeline (`tea api '/repos/{o}/{r}/issues/{n}/timeline'`),
  keeping only events whose `ref_issue` is populated AND
  `ref_issue.pull_request` is non-null (Gitea's Issue.pull_request, a
  PullRequestMeta, is only present when the referenced Issue is actually a
  PR). Deduplicated by URL since one PR can generate multiple timeline
  events. CI/Actions status is NOT attempted — every entry reports
  `ci: "NONE"`, a deliberate scope limit (see the spec).
- Contents lookups mirror GitHub's shape closely (base64-encoded content
  + `encoding` field, same as GitHub's Contents API, NOT GitLab's
  differently-shaped endpoint).
- Every read goes through `fr.tea.api_json` (Gitea's documented API shape,
  HTTP status checked) — never tea's `--fields` renderings, which are tea's
  own shape and broke six reads here in the Phase 9 live walk (see
  `fr.tea`'s module docstring and `tests/fixtures/gitea/`).
"""

from __future__ import annotations

import base64
import re
from pathlib import Path
from typing import Any, cast

from fr import tea as _tea
from fr.ghclient import (
    CommandRunner,
    PublicationProject,
    UnsupportedBatchOps,
    contents_path,
    filter_issues_by_body,
    pull_landing,
)
from fr.labels import LabelDef

# Gitea-specific PR URL shape (http(s)://{host}/{owner}/{repo}/pulls/{n}).
# Gitea has no GitLab-style arbitrary subgroup nesting, so a plain
# two-segment repo capture is sufficient — deliberately not shared with
# fr._urls (issue-URL-only) or fr.real_glabclient's MR-URL pattern (which
# needs the lazy-quantifier trick GitLab's nesting requires). Plain http is
# real: a LAN-hosted Gitea's ROOT_URL, and so every html_url it emits, can be
# http:// (the Phase 9 walk's instance is one).
_PR_URL_RE = re.compile(r"^https?://[^/]+/([^/]+/[^/]+)/pulls/(\d+)/?$")


def _login(author: Any) -> str:
    """A login from tea's `author` field: a bare name or a user object."""
    if isinstance(author, dict):
        return str(author.get("login") or author.get("username") or "")
    return str(author or "")


class RealTeaClient(UnsupportedBatchOps):
    """Wraps `fr.tea` to satisfy the `GhClient` Protocol for Gitea repos."""

    backend = "gitea"  # §3.J batch operations: declared unsupported (gh#611)

    def view_issue(self, repo: str, number: int) -> dict[str, Any]:
        raw = cast("dict[str, Any]", _tea.view_issue(repo, number))
        labels_raw = raw.get("labels", []) or []
        labels = [
            lbl["name"] if isinstance(lbl, dict) and "name" in lbl else lbl for lbl in labels_raw
        ]
        assignees_raw = raw.get("assignees", []) or []
        assignees = [a["login"] for a in assignees_raw if isinstance(a, dict) and "login" in a]
        return {
            "state": "CLOSED" if raw.get("state") == "closed" else "OPEN",
            "labels": labels,
            "assignees": assignees,
            "body": raw.get("body", "") or "",
        }

    def list_linked_prs(self, repo: str, issue_number: int) -> list[dict[str, Any]]:
        """PRs referencing this Issue, derived from its timeline (no
        dedicated endpoint exists — see module docstring). Fails soft: `[]` on
        a TeaError, except one naming a login page (`tea.names_login_page`),
        which is re-raised so the caller can name it (gh#1554)."""
        try:
            events = _tea.api_json(f"/repos/{repo}/issues/{issue_number}/timeline")
        except _tea.TeaError as exc:
            if _tea.names_login_page(exc):
                raise
            return []
        if not isinstance(events, list):
            return []
        seen_urls: set[str] = set()
        result: list[dict[str, Any]] = []
        for event in events:
            if not isinstance(event, dict):
                continue
            ref_issue = event.get("ref_issue")
            if not isinstance(ref_issue, dict):
                continue
            pr_meta = ref_issue.get("pull_request")
            if not isinstance(pr_meta, dict):
                continue  # a referencing Issue, not a PR — excluded
            url = ref_issue.get("html_url", "")
            if not url or url in seen_urls:
                continue
            seen_urls.add(url)
            merged = bool(pr_meta.get("merged", False))
            raw_state = ref_issue.get("state", "open")
            state = "CLOSED" if merged or raw_state == "closed" else "OPEN"
            result.append(
                {
                    "url": url,
                    "state": state,
                    "merged": merged,
                    "draft": bool(pr_meta.get("draft", False)),
                    "ci": "NONE",  # deliberate scope limit — see module docstring
                }
            )
        return result

    def pr_status_by_url(self, url: str) -> dict[str, Any] | None:
        """No lookup takes a bare URL (same reasoning as GitLab's `mr view`)
        — parse (repo, index) from the URL, then read the PR from the API
        (`tea pulls <n>` renders merge state as `hasMerged` and drops
        `draft`). Fails soft: None on an unparseable URL or a TeaError, except
        one naming a login page, which is re-raised (gh#1554)."""
        m = _PR_URL_RE.match(url)
        if not m:
            return None
        repo, index = m.group(1), m.group(2)
        try:
            raw = _tea.api_json(f"/repos/{repo}/pulls/{index}")
        except _tea.TeaError as exc:
            if _tea.names_login_page(exc):
                raise
            return None
        if not isinstance(raw, dict):
            return None
        merged = bool(raw.get("merged", False))
        state = "MERGED" if merged else ("CLOSED" if raw.get("state") == "closed" else "OPEN")
        return {"state": state, "draft": bool(raw.get("draft", False))}

    def open_pr_identity(self, repo: str, branch: str) -> dict[str, Any] | None:
        found = None
        for pull in _tea.api_pages(f"/repos/{repo}/pulls?state=open"):
            if not isinstance(pull, dict) or pull.get("state") != "open":
                raise _tea.TeaError("unreadable open Gitea pull request")
            head = pull.get("head")
            if not isinstance(head, dict) or not head.get("ref"):
                raise _tea.TeaError("unknown Gitea pull request head")
            if head["ref"] != branch:
                continue
            source = (head.get("repo") or {}).get("full_name")
            if not source:
                raise _tea.TeaError("unknown Gitea pull request repository")
            if source.casefold() != repo.casefold():
                continue
            if found is not None:
                raise _tea.TeaError(f"multiple open pull requests for {branch}")
            base = pull.get("base")
            if (
                type(pull.get("number")) is not int
                or not pull.get("html_url")
                or not head.get("sha")
                or not isinstance(base, dict)
                or not base.get("ref")
                or type(pull.get("draft")) is not bool
                or not isinstance(pull.get("title"), str)
                or not isinstance(pull.get("body", False), str | None)
            ):
                raise _tea.TeaError("incomplete Gitea pull request")
            found = {
                "number": pull["number"],
                "url": pull["html_url"],
                "head_repo": source,
                "head_ref": branch,
                "head_oid": head["sha"],
                "base_ref": base["ref"],
                "state": "OPEN",
                "draft": pull["draft"],
                "title": pull["title"],
                "body": pull["body"] or "",
            }
        return found

    def pr_body(self, ref: str, *, cwd: Path) -> str:
        """The PR's `body`, found in `tea pulls list` by URL, index or head
        branch — tea has no single-shot body read by branch (the same bounded
        listing `isolation.local._pr_from_gitea` uses), and `list`'s
        `--fields` is the documented way to ask for `body`. A URL names its
        repo; otherwise tea resolves it from the checkout at `cwd`. Raises
        TeaError, including when no listed PR matches."""
        m = _PR_URL_RE.match(ref)
        args = ["pulls", "list", "--state", "all", "--limit", "50"]
        args += ["--fields", "index,url,head,body", "--output", "json"]
        if m:
            args += ["--repo", m.group(1)]
        # Exit 0 with output fr cannot read is still the forge's failure: the
        # deliver gate refuses on a TeaError and would crash on anything else.
        entries = _tea.loads(_tea._run_tea(args, cwd=cwd) or "[]", "`tea pulls list` output")
        if not isinstance(entries, list):
            raise _tea.TeaError("unreadable `tea pulls list` output: not a JSON list")
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            head = entry.get("head")
            if isinstance(head, dict):
                head = head.get("label") or head.get("ref")
            if ref in (str(entry.get("url", "")), str(entry.get("index", "")), head) or (
                m and str(entry.get("index", "")) == m.group(2)
            ):
                return str(entry.get("body") or "")
        raise _tea.TeaError(f"no pull request matches {ref!r} in tea's listing")

    def edit_issue_labels(
        self,
        repo: str,
        number: int,
        *,
        add: frozenset[str],
        remove: frozenset[str],
    ) -> None:
        _tea.swap_issue_labels(
            repo=repo,
            number=number,
            add=sorted(add),
            remove=sorted(remove),
        )

    def edit_issue_state(
        self,
        repo: str,
        number: int,
        *,
        state: str,
        reason: str | None = None,
    ) -> None:
        if state == "CLOSED":
            _tea.close_issue(repo=repo, number=number)
            return
        if state == "OPEN":
            _tea.reopen_issue(repo=repo, number=number)
            return
        raise ValueError(f"unknown issue state: {state!r}")

    def edit_issue_body(self, repo: str, number: int, body: str) -> None:
        _tea.edit_issue_body(repo=repo, number=number, body=body)

    def publication_project(self, repo: str) -> PublicationProject:
        """Use the web URL, not the SSH hostname/port or a guessed scheme."""
        raw = _tea.api_json(f"/repos/{repo}")
        if not isinstance(raw, dict) or not isinstance(raw.get("html_url"), str):
            raise _tea.TeaError("unreadable Gitea repository")
        permissions = raw.get("permissions")
        return PublicationProject(
            raw["html_url"],
            raw.get("has_issues") is True,
            isinstance(permissions, dict)
            and permissions.get("push") is True
            and not raw.get("archived"),
            raw.get("default_branch"),
        )

    def authenticated_login(self) -> str:
        raw = _tea.api_json("/user")
        try:
            return str(raw["login"])
        except (KeyError, TypeError) as exc:
            raise _tea.TeaError(f"unreadable `tea api /user` output: {exc}") from exc

    def edit_issue(self, repo: str, number: int, *, title: str, body: str) -> None:
        _tea.edit_issue(repo=repo, number=number, title=title, body=body)

    def close_issue(self, repo: str, number: int, comment: str) -> None:
        _tea.comment_close_issue(repo=repo, number=number, comment=comment)

    def list_open_issues_with_body(
        self, repo: str, *, search: tuple[str, ...], limit: int
    ) -> list[dict[str, Any]]:
        return filter_issues_by_body(self._issue_bodies(repo, "open", limit), search, limit)

    def admission_issue(self, repo: str, number: int) -> dict[str, Any]:
        """Gitea returns PRs from the single issue route as well."""
        raw = _tea.api_json(f"/repos/{repo}/issues/{number}")
        if (
            not isinstance(raw, dict)
            or raw.get("pull_request") is not None
            or not isinstance(raw.get("body", False), str | None)
        ):
            raise _tea.TeaError("incomplete Gitea issue or pull request")
        return {
            "number": raw.get("number"),
            "state": raw.get("state"),
            "body": raw["body"] or "",
            "author": {"login": _login(raw.get("user"))},
        }

    def scan_issue_bodies(self, repo: str, *, limit: int) -> list[dict[str, Any]]:
        return self._issue_bodies(repo, "all", limit)

    def _issue_bodies(self, repo: str, state: str, limit: int) -> list[dict[str, Any]]:
        # The API, not `tea issues list`: tea renders `index` as a string and
        # `labels` space-separated, and a Gitea label name may contain a space.
        # `type=issues` keeps PRs out (Gitea lists them as issues otherwise).
        got = _tea.api_pages(f"/repos/{repo}/issues?state={state}&type=issues", max_items=limit)
        raw: list[dict[str, Any]] = []
        for i in got:
            if not isinstance(i, dict) or i.get("pull_request") is not None:
                raise _tea.TeaError("incomplete Gitea issue listing")
            if state == "all" and ("body" not in i or not isinstance(i["body"], str | None)):
                raise _tea.TeaError("missing or unreadable Gitea issue body")
            labels = [str(lbl["name"]) for lbl in i.get("labels") or [] if isinstance(lbl, dict)]
            raw.append(
                {
                    "number": i.get("number"),
                    "title": i.get("title") or "",
                    "body": i.get("body") or "",
                    "labels": labels,
                    "author": {"login": _login(i.get("user"))},
                }
            )
            if state == "all":
                raw[-1]["state"] = i.get("state")
        return raw

    def create_issue(
        self,
        repo: str,
        *,
        title: str,
        body: str,
        labels: frozenset[str],
    ) -> str:
        return _tea.create_issue(
            repo=repo,
            title=title,
            body=body,
            labels=sorted(labels),
        )

    def ensure_labels(self, repo: str, labels: list[Any]) -> None:
        """Coerce `list[str]` or `list[LabelDef]` to LabelDefs, then delegate."""
        defs: list[LabelDef] = []
        for lbl in labels:
            if isinstance(lbl, LabelDef):
                defs.append(lbl)
            elif isinstance(lbl, str):
                defs.append(LabelDef(name=lbl, color="ededed", description=""))
            else:
                name = getattr(lbl, "name", None) or lbl["name"]
                color = getattr(lbl, "color", None) or lbl.get("color", "ededed")
                description = getattr(lbl, "description", None) or lbl.get("description", "")
                defs.append(LabelDef(name=name, color=color, description=description))
        _tea.ensure_labels(repo=repo, labels=defs)

    def comment_issue(self, repo: str, number: int, body: str) -> None:
        """Post a comment via `tea comments add <n> <body> --repo <repo>`."""
        _tea._run_tea(["comments", "add", str(number), body, "--repo", repo])

    def default_branch(self, *, cwd: Path, run: CommandRunner | None = None) -> str | None:
        # `tea repos` LISTS repos and has no default_branch field; the API's
        # Repository does, and `{owner}/{repo}` resolves from the checkout at cwd.
        # None on a TeaError; a login page is re-raised, never read as "no
        # default branch" (gh#1554).
        try:
            parsed = _tea.api_json("/repos/{owner}/{repo}", cwd=cwd, run=run)
        except _tea.TeaError as exc:
            if _tea.names_login_page(exc):
                raise
            return None
        branch = parsed.get("default_branch") if isinstance(parsed, dict) else None
        return branch if isinstance(branch, str) and branch else None

    def pr_for_branch(
        self, branch: str, *, cwd: Path, run: CommandRunner | None = None
    ) -> dict[str, Any] | None:
        """No single-shot branch→PR query exists, so list the 50 most recently
        updated PRs of every state (a merged/closed PR for a torn-down branch is
        still found) and match `head.label` client-side — a real, bounded
        degradation vs. gh/glab, not a bug. The API, not `tea pulls list`:
        tea's listing has no `merged` field and no merge time. `label`, not
        `ref`: a same-repo PR's label is the bare branch, a fork's is
        `owner:branch`, so a fork's same-named branch is not this one. None on
        a TeaError, except one naming a login page, which is re-raised: a
        login page is not "no PR" (gh#1554). Any other TeaError (a timeout, a
        5xx, a non-zero tea exit) still reads as None."""
        try:
            entries = _tea.api_json(
                "/repos/{owner}/{repo}/pulls?state=all&sort=recentupdate&limit=50",
                cwd=cwd,
                run=run,
            )
        except _tea.TeaError as exc:
            if _tea.names_login_page(exc):
                raise
            return None
        if not isinstance(entries, list):
            return None
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            head = entry.get("head")
            if not isinstance(head, dict) or head.get("label") != branch:
                continue
            merged = bool(entry.get("merged", False))
            state = "MERGED" if merged else ("CLOSED" if entry.get("state") == "closed" else "OPEN")
            return {
                "state": state,
                "url": entry.get("html_url", ""),
                "mergedAt": entry.get("merged_at") if merged else None,
                "updatedAt": entry.get("updated_at"),
                **(pull_landing(entry) if merged else {}),
            }
        return None

    def issues_enabled(self, repo: str | None = None) -> bool | None:
        """tea has no command that says — unknown (spec §3.C)."""
        return None

    def repo_variable(self, repo: str, name: str) -> str | None:
        """Actions variables are GitHub's: this forge has none to read."""
        return None

    def file_exists(self, repo: str, path: str, *, ref: str | None = None) -> bool:
        """Contents-API existence probe. A TeaError reads as "not found" — the
        safe direction (same posture as the GitHub/GitLab adapters) — except one
        naming a login page, which is re-raised (gh#1554).
        `api_json` is what makes a 404 an error: tea itself exits 0."""
        try:
            _tea.api_json("/" + contents_path(repo, path, ref))
            return True
        except _tea.TeaError as exc:
            if _tea.names_login_page(exc):
                raise
            return False

    def list_dir(self, repo: str, path: str, *, ref: str | None = None) -> list[str]:
        """Entry names under `path`. `[]` on a TeaError, except one naming a
        login page, which is re-raised (gh#1554)."""
        try:
            entries = _tea.api_json("/" + contents_path(repo, path, ref))
        except _tea.TeaError as exc:
            if _tea.names_login_page(exc):
                raise
            return []
        if not isinstance(entries, list):
            return []
        return [e["name"] for e in entries if isinstance(e, dict) and "name" in e]

    def read_file(self, repo: str, path: str) -> str:
        """Raw file text. Gitea's Contents API mirrors GitHub's shape
        closely (base64-encoded `content` + `encoding` field). Raises
        TeaError on a missing path rather than returning ""."""
        data = _tea.api_json(f"/repos/{repo}/contents/{path}")
        if not isinstance(data, dict) or "content" not in data:
            raise _tea.TeaError(f"{path}: not a file in {repo}")
        return base64.b64decode(data.get("content") or "").decode("utf-8")

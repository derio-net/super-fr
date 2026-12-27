"""Shared fixtures for the `fr triage` tests (the `tests.unit.fakes` pattern).

Imported as a package module — `from tests.unit.triage_fixtures import ...` —
never through a `sys.path` insert (review r-p3-syspath).

- `NOW`, `SUPER_FR`, `ISSUES`, `PRS`: the CAPTURED super-fr `gh` fixtures and
  the scope they were captured for;
- `FakeForge` / `_super_fr_forge`: a Forge serving canned per-repo data;
- `forbidden_imports`: the AST import walker behind both the forge seam test
  (review r-p2-seam-ast) and the render-reads-no-clock test (review
  r-p3-clock-regex). One walker, so both checks catch the same spellings.
"""

from __future__ import annotations

import ast
import copy
import json
from collections.abc import Iterable, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from fr.issue_relations import ChildState
from fr.triage.errors import ForgeError
from fr.triage.model import Scope

FIXTURES = Path(__file__).resolve().parent.parent / "fixtures" / "triage"
NOW = datetime(2026, 9, 21, 12, 0, tzinfo=UTC)
SUPER_FR = Scope(kind="repo", target="derio-net/super-fr")


def _load(name: str) -> list[dict[str, Any]]:
    data: list[dict[str, Any]] = json.loads((FIXTURES / name).read_text(encoding="utf-8"))
    return data


ISSUES = _load("super-fr-issues.json")
PRS = _load("super-fr-prs.json")


def _captured_pr_with_refs() -> dict[str, Any]:
    """A captured PR record that carries at least one closing reference."""
    return next(p for p in PRS if p["closingIssuesReferences"])


def _pr_closing(*, owner: str, name: str, number: int, pr_number: int) -> dict[str, Any]:
    """A deep copy of a captured PR whose single reference names owner/name#number."""
    pr = copy.deepcopy(_captured_pr_with_refs())
    ref = pr["closingIssuesReferences"][0]
    ref["repository"]["owner"]["login"] = owner
    ref["repository"]["name"] = name
    ref["number"] = number
    pr["closingIssuesReferences"] = [ref]
    pr["number"] = pr_number
    return pr


def _issue(number: int, *, title: str = "t") -> dict[str, Any]:
    """A deep copy of a captured issue record, renumbered."""
    issue = copy.deepcopy(ISSUES[0])
    issue["number"] = number
    issue["title"] = title
    return issue


def rate_limit_answer(
    *, graphql: int = 5000, core: int = 5000, reset: int = 4_102_444_800
) -> dict[str, Any]:
    """The shape of `gh api rate_limit` (tests/fixtures/rate_limit.json is the capture)."""
    return {
        "resources": {
            "core": {"limit": 5000, "used": 5000 - core, "remaining": core, "reset": reset},
            "graphql": {
                "limit": 5000,
                "used": 5000 - graphql,
                "remaining": graphql,
                "reset": reset,
            },
        }
    }


def ample_rate_limit() -> dict[str, Any]:
    return rate_limit_answer()


class FakeForge:
    """A Forge serving per-repo canned data and recording every call."""

    def __init__(
        self,
        *,
        issues: dict[str, list[dict[str, Any]]],
        prs: dict[str, list[dict[str, Any]]],
        repos: list[dict[str, Any]] | None = None,
        failing: dict[str, str] | None = None,
        closed: dict[tuple[str, int], dict[str, Any]] | None = None,
        file_bodies: dict[tuple[str, str, str], str | Exception] | None = None,
        comments: dict[tuple[str, int], list[dict[str, Any]] | Exception] | None = None,
        head_prs: dict[tuple[str, str], list[dict[str, Any]]] | None = None,
        viewer: str = "operator",
        visibility: dict[str, str] | None = None,
        closed_in_progress: dict[str, list[dict[str, Any]]] | None = None,
        closed_listing_failing: dict[str, str] | None = None,
        pr_labels: dict[tuple[str, int], list[str]] | None = None,
        pr_views: dict[tuple[str, int], dict[str, Any] | Exception] | None = None,
        gated: dict[str, list[dict[str, Any]]] | None = None,
        gated_failing: dict[str, str] | None = None,
        associations: dict[str, dict[int, str]] | None = None,
        associations_failing: dict[str, str] | None = None,
        sub_issues: dict[tuple[str, int], tuple[ChildState, ...] | Exception] | None = None,
    ) -> None:
        self.sub_issues = sub_issues or {}
        # repo -> {issue number: author association} `issue_associations` answers; a repo in
        # `associations_failing` raises its message (triage-intake R1). Counted apart from
        # `calls`, like the visibility reads: the call-sequence assertions predate it.
        self.associations = associations or {}
        self.associations_failing = associations_failing or {}
        self.association_calls: list[str] = []
        # repo -> merged PR records (with `labels`) `list_merged_prs_by_label` filters;
        # a repo in `gated_failing` raises its message (gate-backfill §I).
        self.gated = gated or {}
        self.gated_failing = gated_failing or {}
        # (repo, number) -> the labels a merged batch PR carries (exit-gates §D Facts)
        self.merged_labels = pr_labels or {}
        # (repo, number) -> what `view_pr` answers (`pr_view`'s shape), or the error it raises
        self.pr_views = pr_views or {}
        self.closed_in_progress = closed_in_progress or {}
        self.closed_listing_failing = closed_listing_failing or {}
        self.issues = issues
        self.prs = prs
        self.repos = repos or []
        self.failing = failing or {}
        self.closed = closed or {}
        self.file_bodies = file_bodies or {}
        self.comments = comments or {}
        self.head_prs = head_prs or {}
        self.viewer = viewer
        self.visibility = visibility or {}
        self.calls: list[tuple[str, dict[str, Any]]] = []
        # Kept apart from `calls`: collect reads every repo's visibility (cloud-triage
        # §B), and the call-sequence assertions predate it.
        self.visibility_calls: list[str] = []
        # `/rate_limit` is free, so it is counted apart from `calls` too. Settable: the raw
        # `gh api rate_limit` dict, or an exception it raises (spec 2026-10-12-quota-pacing).
        self.rate_limit_calls = 0
        self.rate_limit_answer: dict[str, Any] | Exception = ample_rate_limit()
        # The scripted probe table (spec 2026-10-12-quota-pacing R8): path -> the ETag the
        # forge holds now. A probe sent with it answers 304; any other a 200 with it; a
        # path not in the table, or in `probe_failures`, answers changed with no ETag.
        # Counted apart from `calls`: a probe is not a collect read.
        self.probe_etags: dict[str, str] = {}
        self.probe_failures: set[str] = set()
        self.probe_calls: list[tuple[str, str | None]] = []

    def list_repos(self, *, owner: str, limit: int) -> list[dict[str, Any]]:
        self.calls.append(("list_repos", {"owner": owner, "limit": limit}))
        return self.repos

    def list_issues(
        self,
        *,
        repo: str,
        state: str,
        limit: int,
        fields: str | None = None,
        labels: Sequence[str] | None = None,
    ) -> list[dict[str, Any]]:
        call: dict[str, Any] = {"repo": repo, "state": state, "limit": limit}
        if labels is not None:
            call["labels"] = list(labels)
        self.calls.append(("list_issues", call))
        if state == "closed":  # the closed + fr:in-progress read (board-truth §B)
            if repo in self.closed_listing_failing:
                raise ForgeError(self.closed_listing_failing[repo])
            hits = self.closed_in_progress.get(repo, [])
            if labels is None:
                return hits
            return [
                h
                for h in hits
                if set(labels) <= {lb["name"] if isinstance(lb, dict) else lb for lb in h["labels"]}
            ]
        if repo in self.failing:
            raise ForgeError(self.failing[repo])
        return self.issues[repo]

    def issue_associations(self, *, repo: str, state: str, limit: int) -> dict[int, str]:
        self.association_calls.append(repo)
        if repo in self.associations_failing:
            raise ForgeError(self.associations_failing[repo])
        if repo in self.associations:
            return dict(self.associations[repo])
        # Unscripted: the captured records carry no association (`gh issue list --json` has
        # no such field), so every issue reads as the repo's own, as a maintainer's would.
        return {int(i["number"]): "OWNER" for i in self.issues.get(repo, [])}

    def issue_association(self, *, repo: str, number: int) -> str:
        return self.associations.get(repo, {}).get(number, "NONE")

    def list_sub_issues(self, *, repo: str, number: int) -> tuple[ChildState, ...]:
        self.calls.append(("list_sub_issues", {"repo": repo, "number": number}))
        rows = self.sub_issues[(repo, number)]
        if isinstance(rows, Exception):
            raise rows
        return rows

    def list_prs(self, *, repo: str, state: str, limit: int) -> list[dict[str, Any]]:
        self.calls.append(("list_prs", {"repo": repo, "state": state, "limit": limit}))
        return self.prs[repo]

    def list_open_prs(self, *, repo: str, limit: int) -> list[dict[str, Any]]:
        self.calls.append(("list_open_prs", {"repo": repo, "limit": limit}))
        return [p for p in self.prs[repo] if p.get("state") == "OPEN"]

    def view_issue(self, *, repo: str, number: int) -> dict[str, Any]:
        self.calls.append(("view_issue", {"repo": repo, "number": number}))
        return self.closed[(repo, number)]

    def read_file_at_ref(self, *, repo: str, path: str, ref: str) -> str:
        self.calls.append(("read_file_at_ref", {"repo": repo, "path": path, "ref": ref}))
        if (repo, path, ref) not in self.file_bodies:
            # What the contents API answers for an absent file (captured live
            # 2026-09-25, `gh api repos/derio-net/super-fr/contents/.fr/triage.yaml`).
            raise ForgeError("Not Found (HTTP 404)")
        body = self.file_bodies[(repo, path, ref)]
        if isinstance(body, Exception):
            raise body
        return body

    def list_issue_comments(self, *, repo: str, number: int) -> list[dict[str, Any]]:
        self.calls.append(("list_issue_comments", {"repo": repo, "number": number}))
        got = self.comments.get((repo, number), [])
        if isinstance(got, Exception):
            raise got
        return got

    def list_prs_by_head(self, *, repo: str, branch: str) -> list[dict[str, Any]]:
        self.calls.append(("list_prs_by_head", {"repo": repo, "branch": branch}))
        return self.head_prs.get((repo, branch), [])

    def list_label_names(self, *, repo: str, prefix: str) -> list[str]:
        """The repo's labels: every name a gated PR record carries."""
        self.calls.append(("list_label_names", {"repo": repo, "prefix": prefix}))
        if repo in self.gated_failing:
            raise ForgeError(self.gated_failing[repo])
        names = {lb["name"] for p in self.gated.get(repo, []) for lb in p.get("labels", [])}
        return sorted(n for n in names if n.startswith(prefix))

    def list_merged_prs_by_label(
        self, *, repo: str, label: str, limit: int, by_update: bool = False
    ) -> list[dict[str, Any]]:
        self.calls.append(
            ("list_merged_prs_by_label", {"repo": repo, "label": label, "limit": limit})
        )
        if repo in self.gated_failing:
            raise ForgeError(self.gated_failing[repo])
        return [
            dict(p)
            for p in self.gated.get(repo, [])
            if label in {lb["name"] for lb in p.get("labels", [])}
        ][:limit]

    def pr_labels(self, *, repo: str, number: int) -> list[str]:
        self.calls.append(("pr_labels", {"repo": repo, "number": number}))
        return list(self.merged_labels.get((repo, number), []))

    def vouched_passes(self, *, repo: str, number: int, labels: Any) -> list[str]:
        """Every pass label counts: fr passed each gate (only-operator-approves R7)."""
        from fr.labels import post_merge_passes

        self.calls.append(("vouched_passes", {"repo": repo, "number": number}))
        return list(post_merge_passes(labels))

    def view_pr(self, *, repo: str, number: int) -> dict[str, Any]:
        self.calls.append(("view_pr", {"repo": repo, "number": number}))
        got = self.pr_views[(repo, number)]
        if isinstance(got, Exception):
            raise got
        return got

    def viewer_login(self) -> str:
        self.calls.append(("viewer_login", {}))
        return self.viewer

    def rate_limit(self) -> dict[str, Any]:
        self.rate_limit_calls += 1
        if isinstance(self.rate_limit_answer, Exception):
            raise self.rate_limit_answer
        return self.rate_limit_answer

    def probe(self, path: str, etag: str | None) -> tuple[bool, str | None]:
        self.probe_calls.append((path, etag))
        current = self.probe_etags.get(path)
        if path in self.probe_failures or current is None:
            return True, None
        return (False, etag) if etag == current else (True, current)

    def repo_visibility(self, *, repo: str) -> str | None:
        self.visibility_calls.append(repo)
        return self.visibility.get(repo)

    def anchor_reads(self) -> list[dict[str, Any]]:
        """`read_file_at_ref` calls other than collect's config reads per repo: the quiet
        switch probe at `fr-config` (`fr.config.space.forge_ref`) and `.fr/triage.yaml`."""
        config = (".fr/triage.yaml", ".fr/settings.yaml")
        return [kw for kw in self.called("read_file_at_ref") if kw["path"] not in config]

    def called(self, name: str) -> list[dict[str, Any]]:
        return [kw for n, kw in self.calls if n == name]


def _super_fr_forge() -> FakeForge:
    return FakeForge(
        issues={"derio-net/super-fr": ISSUES},
        prs={"derio-net/super-fr": PRS},
        closed={},
    )


FORGE_MODULES = ("fr.gh", "subprocess")


def forbidden_imports(
    path: Path, package: str, modules: Iterable[str] = FORGE_MODULES
) -> list[str]:
    """Every import of one of *modules* in *path*, a module of *package*.

    Caught: `import m` (any alias), `from <parent> import <leaf>` (any alias,
    any grouping, or its relative spelling), `from m import ...`, submodules of
    `m`, imports nested in a function, and the same names through
    `importlib.import_module` / `__import__`. By default *modules* is the forge
    seam's pair (review r-p2-seam-ast).
    """
    banned = tuple(modules)

    def hit(name: str) -> bool:
        return any(name == m or name.startswith(m + ".") for m in banned)

    def absolute(node: ast.ImportFrom) -> str:
        if node.level == 0:
            return node.module or ""
        parts = package.split(".")
        base = parts[: len(parts) - (node.level - 1)]
        return ".".join([*base, *([node.module] if node.module else [])])

    found: list[str] = []
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"), filename=str(path))):
        if isinstance(node, ast.Import):
            found += [f"import {a.name}" for a in node.names if hit(a.name)]
        elif isinstance(node, ast.ImportFrom):
            module = absolute(node)
            found += [
                f"from {module} import {a.name}"
                for a in node.names
                if hit(module) or hit(f"{module}.{a.name}")
            ]
        elif (
            isinstance(node, ast.Call)
            and (
                (isinstance(node.func, ast.Name) and node.func.id == "__import__")
                or (isinstance(node.func, ast.Attribute) and node.func.attr == "import_module")
            )
            and node.args
            and isinstance(node.args[0], ast.Constant)
            and isinstance(node.args[0].value, str)
            and hit(node.args[0].value)
        ):
            found.append(f"dynamic import of {node.args[0].value}")
    return found

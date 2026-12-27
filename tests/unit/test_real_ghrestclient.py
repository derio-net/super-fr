"""`RealGhRestClient` — the `github-rest` backend (spec 2026-10-07-cloud-triage §A, R1).

Every read is answered from fixtures captured live in a Claude Code cloud
session (`tests/fixtures/github_rest/README.md`); the fake records each argv, so
the tests also pin that only `gh api` REST routes are spelled.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

import pytest
from fr.gh import ISSUE_LIST_FIELDS, ISSUE_VIEW_FIELDS, PR_LIST_FIELDS, GhError
from fr.ghclient import GhClient
from fr.issue_relations import NATIVE_ISSUE_FIELDS, ChildState, IssueState, QualifiedIssue
from fr.real_ghrestclient import RealGhRestClient

from tests.unit.github_rest_support import (
    FIXTURES,
    REPO,
    FixtureGh,
    R,
    forbidden,
    load,
    parse_api,
)

SHA_1080 = "095092b8f4ec27dffd445d5c8f1f717f9cd216e0"

READS = (
    "read_issue_children list_sub_issues parent_issue scan_issue_bodies "
    "view_issue view_issue_record list_issues list_prs list_open_prs list_prs_by_head pr_view "
    "list_merged_prs_by_label "
    "pr_checks pr_required_checks pr_status_by_url pr_body list_issue_comments list_linked_prs "
    "file_exists list_dir read_file read_file_at_ref list_repos viewer_login repo_merge_methods "
    "closing_ref default_branch pr_for_branch issues_enabled publication_project rate_limit"
).split()


def _client(**kw: Any) -> tuple[RealGhRestClient, FixtureGh]:
    fake = FixtureGh(**kw)
    return RealGhRestClient(run=fake), fake


def _assert_rest_only(fake: FixtureGh) -> None:
    assert fake.calls, "no gh call was made"
    for argv in fake.calls:
        assert argv[0] == "api", argv
        assert "graphql" not in argv, argv


def test_it_implements_every_ghclient_read() -> None:
    client: GhClient = RealGhRestClient()
    for name in READS:
        assert callable(getattr(client, name)), name


class _NativeGh(FixtureGh):
    """Reuse the captured parent issue itself for the issue-by-number preflight."""

    def __init__(self) -> None:
        super().__init__()
        self.parent = load(f"{R}/issues/1191/parent")
        self.child = load(f"{R}/issues/1191")

    def __call__(self, argv: list[str]) -> str:
        if argv == ["api", f"{R}/issues/1189"]:
            self.calls.append(argv)
            return json.dumps(self.parent)
        if argv == ["api", f"{R}/issues/1191"]:
            self.calls.append(argv)
            return json.dumps(self.child)
        return super().__call__(argv)


@pytest.mark.parametrize("comment", [True, False])
@pytest.mark.parametrize("partial", [True, False])
def test_parent_close_checks_all_pages_before_even_a_comment(comment: bool, partial: bool) -> None:
    fake = _NativeGh()
    if partial:
        fake.parent["sub_issues_summary"]["total"] += 1
    client = RealGhRestClient(run=fake)
    client.PER_PAGE = 2
    with pytest.raises(GhError, match="incomplete" if partial else "#1191.*#1193"):
        if comment:
            client.close_issue(REPO, 1189, "done")
        else:
            client.edit_issue_state(REPO, 1189, state="CLOSED")
    assert not any("-X" in call for call in fake.calls)


def test_rest_list_projects_native_hints_without_detail_reads():
    captured = _NativeGh()

    def run(argv):
        captured.calls.append(argv)
        assert f"{R}/issues?state=open" in argv[1]
        no_backlink = {**captured.child, "number": 1192, "sub_issues_summary": {"total": 0}}
        no_backlink.pop("parent_issue_url", None)
        return json.dumps([captured.parent, captured.child, no_backlink])

    records = RealGhRestClient(run=run).list_issues(
        REPO, "open", 100, ",".join(("number", *NATIVE_ISSUE_FIELDS))
    )
    parent, child, unknown = records
    assert parent["nativeChildCount"] == captured.parent["sub_issues_summary"]["total"]
    assert child["nativeParent"] == f"{REPO}#1189"
    assert unknown == {"number": 1192, "nativeChildCount": 0}
    assert len(captured.calls) == 1
    _assert_rest_only(captured)


def test_individual_view_keeps_native_hints_without_an_extra_request():
    fake = _NativeGh()
    raw = RealGhRestClient(run=fake).view_issue_record(REPO, 1189, native=True)
    assert raw["nativeChildCount"] == fake.parent["sub_issues_summary"]["total"]
    assert len(fake.calls) == 1


def test_rest_triage_keeps_unknown_child_but_action_reads_refuse():
    fake = _NativeGh()

    def run(argv):
        out = fake(argv)
        if argv[1].endswith("&page=1"):
            page = json.loads(out)
            del page[0]["state"]
            return json.dumps(page)
        return out

    client = RealGhRestClient(run=run)
    client.PER_PAGE = 2
    _, children = client.read_issue_children(REPO, 1189)
    assert len(children) == 5
    assert children[0] == ChildState(QualifiedIssue(REPO, 1190), IssueState.UNKNOWN)
    with pytest.raises(GhError, match="unreadable issue state"):
        client.list_sub_issues(REPO, 1189)


def test_rest_sub_issues_exhaust_pages_and_preserve_repository() -> None:
    fake = _NativeGh()

    def run(argv: list[str]) -> str:
        out = fake(argv)
        if argv[1].endswith("&page=2"):
            page = json.loads(out)
            # Derive a foreign child with the same number as a local one.
            child = page[0]
            child["repository_url"] = child["repository_url"].replace(REPO, "other/repo")
            child["number"] = 1191
            child["url"] = child["repository_url"] + "/issues/1191"
            return json.dumps(page)
        return out

    client = RealGhRestClient(run=run)
    client.PER_PAGE = 2
    assert client.list_sub_issues(REPO, 1189) == (
        ChildState(QualifiedIssue(REPO, 1190), IssueState.CLOSED),
        ChildState(QualifiedIssue(REPO, 1191), IssueState.OPEN),
        ChildState(QualifiedIssue("other/repo", 1191), IssueState.OPEN),
        ChildState(QualifiedIssue(REPO, 1193), IssueState.OPEN),
        ChildState(QualifiedIssue(REPO, 1194), IssueState.CLOSED),
    )
    assert fake.routes()[1:] == [
        f"{R}/issues/1189/sub_issues?per_page=2&page={n}" for n in (1, 2, 3)
    ]
    _assert_rest_only(fake)


@pytest.mark.parametrize(
    "fault", ["pr", "wrong_issue", "truncated", "page", "duplicate", "state", "403", "null"]
)
def test_rest_sub_issues_reject_incomplete_or_wrong_issue(fault: str) -> None:
    fake = _NativeGh()
    if fault == "pr":
        fake.parent["pull_request"] = True
    elif fault == "wrong_issue":
        fake.parent = fake.child

    def run(argv: list[str]) -> str:
        out = fake(argv)
        if not argv[1].endswith("&page=2"):
            return out
        page = json.loads(out)
        if fault == "403":
            raise forbidden(argv)
        if fault == "truncated":
            return json.dumps(page[:1])
        if fault == "page":
            return out[:-1]
        if fault == "duplicate":
            page[1] = page[0]
        if fault == "state":
            del page[1]["state"]
        if fault == "null":
            return json.dumps(None)
        return json.dumps(page)

    client = RealGhRestClient(run=run)
    client.PER_PAGE = 2
    with pytest.raises(GhError):
        client.list_sub_issues(REPO, 1189)


def test_rest_parent_specific_absence_and_masked_not_found() -> None:
    fake = _NativeGh()
    client = RealGhRestClient(run=fake)
    assert client.parent_issue(REPO, 1191) == QualifiedIssue(REPO, 1189)
    assert client.parent_issue(REPO, 1189) is None
    _assert_rest_only(fake)

    def masked(argv: list[str]) -> str:
        return fake(["api", f"{R}/issues/999999"] if argv[-1].endswith("/parent") else argv)

    with pytest.raises(GhError, match="404"):
        RealGhRestClient(run=masked).parent_issue(REPO, 1189)


def test_rest_parent_keeps_foreign_identity_and_rejects_contradictory_absence() -> None:
    fake = _NativeGh()
    fake.child["parent_issue_url"] = fake.child["parent_issue_url"].replace(REPO, "other/repo")

    def foreign(argv: list[str]) -> str:
        if argv[-1].endswith("/parent"):
            return fake(argv).replace(REPO, "other/repo")
        return fake(argv)

    assert RealGhRestClient(run=foreign).parent_issue(REPO, 1191) == QualifiedIssue(
        "other/repo", 1189
    )

    def missing(argv: list[str]) -> str:
        if argv[-1].endswith("/parent"):
            return fake(["api", f"{R}/issues/1189/parent"])
        return fake(argv)

    with pytest.raises(GhError, match="404"):
        RealGhRestClient(run=missing).parent_issue(REPO, 1191)


def test_rest_attach_refuses_pr_and_other_parent_before_post() -> None:
    fake = _NativeGh()
    client = RealGhRestClient(run=fake)
    parent, child = QualifiedIssue(REPO, 1189), QualifiedIssue(REPO, 1191)
    client.attach_sub_issue(parent, child)  # idempotent
    with pytest.raises(GhError, match=str(parent)):
        client.attach_sub_issue(QualifiedIssue("other/project", 1189), child)
    fake.child["pull_request"] = True
    with pytest.raises(GhError):
        client.attach_sub_issue(parent, child)
    assert all(parse_api(call)[0] == "GET" for call in fake.calls)


def test_rest_attach_uses_database_id_and_no_replacement(monkeypatch: pytest.MonkeyPatch) -> None:
    from fr import gh

    monkeypatch.setattr(gh, "known_hosts", lambda: frozenset({"ghe.example"}))
    fake = _NativeGh()
    # Derive an unattached child and use the specific captured no-parent response.
    fake.child.pop("parent_issue_url", None)
    writes: list[list[str]] = []

    def run(argv: list[str]) -> str:
        assert gh.host_env() == {"GH_HOST": "ghe.example"}
        method, _, route, _ = parse_api(argv)
        if method == "POST":
            writes.append(argv)
            raise forbidden(argv)
        if route == f"{R}/issues/1191/parent":
            return fake(["api", f"{R}/issues/1189/parent"])
        return fake(argv).replace("https://api.github.com/", "https://ghe.example/api/v3/")

    client = RealGhRestClient(host="ghe.example", run=run)
    with pytest.raises(GhError, match="403"):
        client.attach_sub_issue(QualifiedIssue(REPO, 1189), QualifiedIssue(REPO, 1191))
    (argv,) = writes
    assert parse_api(argv) == (
        "POST",
        None,
        f"{R}/issues/1189/sub_issues",
        ["-F", f"sub_issue_id={fake.child['id']}", "-F", "replace_parent=false"],
    )
    _assert_rest_only(fake)


@pytest.mark.parametrize("linked", [True, False])
def test_rest_attach_confirms_the_link_without_retrying_the_write(linked: bool) -> None:
    fake = _NativeGh()
    fake.child.pop("parent_issue_url")
    posts = 0

    def run(argv: list[str]) -> str:
        nonlocal posts
        method, _, route, _ = parse_api(argv)
        if method == "POST":
            posts += 1
            # As for other issue writes, use a captured issue as the opaque response.
            return (FIXTURES / "repo_issues_1191_parent.json").read_text()
        if route == f"{R}/issues/1191/parent" and not (posts and linked):
            return fake(["api", f"{R}/issues/1189/parent"])
        return fake(argv)

    client = RealGhRestClient(run=run)
    parent, child = QualifiedIssue(REPO, 1189), QualifiedIssue(REPO, 1191)
    if linked:
        client.attach_sub_issue(parent, child)
        assert client.parent_issue(REPO, 1191) == parent
    else:
        with pytest.raises(GhError, match="404"):
            client.attach_sub_issue(parent, child)
    assert posts == 1


def test_view_issue_projects_state_labels_assignees_body() -> None:
    client, fake = _client()
    raw = load(f"{R}/issues/1074")
    got = client.view_issue(REPO, 1074)
    assert got == {
        "state": raw["state"].upper(),
        "labels": [lbl["name"] for lbl in raw["labels"]],
        "assignees": [a["login"] for a in raw["assignees"]],
        "body": raw["body"] or "",
    }
    _assert_rest_only(fake)


@pytest.mark.parametrize("fault", ["absent", "mismatch", "malformed"])
def test_bad_issue_projection_names_the_requested_issue(fault: str) -> None:
    raw = load(f"{R}/issues/1191")
    if fault == "absent":
        del raw["number"]
    elif fault == "mismatch":
        raw["number"] = 1189
    else:
        raw["user"] = "unreadable"
    client = RealGhRestClient(run=lambda args: json.dumps(raw))
    with pytest.raises(GhError, match=f"{REPO}#1191"):
        client.view_issue_record(REPO, 1191)


def test_view_issue_record_has_the_issue_view_fields() -> None:
    client, _ = _client()
    got = client.view_issue_record(REPO, 1074)
    assert sorted(got) == sorted(ISSUE_VIEW_FIELDS.split(","))
    assert got["url"] == "https://github.com/derio-net/super-fr/issues/1074"
    assert got["state"] == "OPEN"


def test_the_issue_view_carries_what_closing_an_owed_issue_reads() -> None:
    """`fr journal resolve` closes an owed issue only when `owned_owed_key` accepts the
    one record it views: its author and labels, and whether it is still open (R14)."""
    assert {"author", "state", "labels", "body", "number"} <= set(ISSUE_VIEW_FIELDS.split(","))
    client, _ = _client()
    got = client.view_issue_record(REPO, 1074)
    assert isinstance(got["author"], dict) and got["author"].get("login")


def test_list_issues_pages_explicitly_and_drops_pull_requests(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # The two `per_page=2` pages were captured; per_page is the client's one knob.
    monkeypatch.setattr(RealGhRestClient, "PER_PAGE", 2)
    client, fake = _client()
    pages = [load(f"{R}/issues?state=open&per_page=2&page={n}") for n in (1, 2)]
    issues = [i for page in pages for i in page if "pull_request" not in i]
    got = client.list_issues(REPO, "open", limit=len(issues))
    assert [i["number"] for i in got] == [i["number"] for i in issues]
    assert all(sorted(i) == sorted(ISSUE_LIST_FIELDS.split(",")) for i in got)
    assert fake.routes() == [f"{R}/issues?state=open&per_page=2&page={n}" for n in (1, 2)]


def test_recovery_scan_keeps_closed_issues_after_page_one_and_rejects_a_blank_page(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(RealGhRestClient, "PER_PAGE", 2)
    first = load(f"{R}/issues?state=open&per_page=2&page=1")
    closed = load(f"{R}/issues/530")
    pages = [json.dumps(first), json.dumps([closed])]

    def read(args: list[str]) -> str:
        route = f"{R}/issues?state=all&sort=created&direction=asc&per_page=2&page="
        assert args[0] == "api" and args[1].startswith(route)
        return pages[int(args[1].removeprefix(route)) - 1]

    client = RealGhRestClient(run=read)
    rows = client.scan_issue_bodies(REPO, limit=100)
    assert [row["number"] for row in rows] == [
        item["number"] for item in [*first, closed] if "pull_request" not in item
    ]
    assert rows[-1]["state"] == "closed"
    assert rows[-1]["body"] == closed["body"]
    assert rows[-1]["author"]["login"] == closed["user"]["login"]
    pages[1] = ""
    with pytest.raises(GhError, match="incomplete"):
        client.scan_issue_bodies(REPO, limit=100)


def test_list_issues_honours_its_limit_without_reading_a_needless_page(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(RealGhRestClient, "PER_PAGE", 2)
    client, fake = _client()
    first = [i for i in load(f"{R}/issues?state=open&per_page=2&page=1") if "pull_request" not in i]
    got = client.list_issues(REPO, "open", limit=1)
    assert [i["number"] for i in got] == [first[0]["number"]]
    assert fake.routes() == [f"{R}/issues?state=open&per_page=2&page=1"]


def test_list_issues_takes_the_origins_fields() -> None:
    from fr.real_ghclient import ORIGINS_ISSUE_LIST_FIELDS

    fake = FixtureGh()
    client = RealGhRestClient(run=fake)
    client.PER_PAGE = 2  # type: ignore[misc]
    got = client.list_issues(REPO, "open", limit=1, fields=ORIGINS_ISSUE_LIST_FIELDS)
    assert sorted(got[0]) == sorted(ORIGINS_ISSUE_LIST_FIELDS.split(","))
    assert got[0]["state"] == "OPEN"


def test_list_open_prs_reads_per_pr_facts_with_per_page_100() -> None:
    client, fake = _client()
    got = client.list_open_prs(REPO, limit=1)
    assert len(got) == 1
    pr = got[0]
    assert pr["number"] == 1080
    assert pr["headRefOid"] == SHA_1080
    assert pr["isDraft"] is True
    assert pr["isCrossRepository"] is False
    assert pr["mergeable"] == "CONFLICTING"  # REST `mergeable: false`
    assert pr["mergeStateStatus"] == "DIRTY"
    assert pr["reviewDecision"] == ""  # no review
    files = load(f"{R}/pulls/1080/files?per_page=100&page=1")
    assert [f["path"] for f in pr["files"]] == [f["filename"] for f in files]
    runs = load(f"{R}/commits/{SHA_1080}/check-runs?per_page=100&page=1")["check_runs"]
    assert len(pr["statusCheckRollup"]) == len(runs)
    assert {c["workflowName"] for c in pr["statusCheckRollup"]} <= {
        r["name"]
        for r in load(f"{R}/actions/runs?head_sha={SHA_1080}&per_page=100&page=1")["workflow_runs"]
    }
    assert all("per_page=100" in r for r in fake.routes() if "?" in r and "head=" not in r)
    _assert_rest_only(fake)


def test_list_prs_projects_the_pr_list_fields() -> None:
    client, fake = _client()
    got = client.list_prs(REPO, "open", limit=2)
    assert [p["number"] for p in got] == [1080, 1079]
    assert all(sorted(p) == sorted(PR_LIST_FIELDS.split(",")) for p in got)
    assert fake.routes() == [f"{R}/pulls?state=open&per_page=100&page=1"]


@pytest.mark.parametrize("missing", ["state", "merged_at", "both", "base", "head"])
def test_by_head_does_not_invent_open_state(missing: str) -> None:
    def reply(argv: list[str]) -> str:
        if "/files?" in str(argv):
            return "[]"
        same = {"full_name": REPO}
        pull: dict[str, Any] = {
            "number": 7,
            "head": {"ref": "feat/job", "repo": same},
            "base": {"ref": "main", "repo": same},
        }
        if missing in ("head", "base"):
            pull.update(state="closed", merged_at="2026-03-01T10:00:00Z")
            del pull[missing]["repo"]
        elif missing == "state":
            pull["merged_at"] = None
        elif missing == "merged_at":
            pull["state"] = "closed"
        return json.dumps([pull])

    with pytest.raises(GhError, match="merge evidence"):
        RealGhRestClient(run=reply).list_prs_by_head(REPO, "feat/job")


def test_by_head_preserves_a_deleted_fork() -> None:
    def reply(argv: list[str]) -> str:
        if "/files?" in str(argv):
            return "[]"
        pull = {
            "number": 7,
            "state": "closed",
            "merged_at": "2026-03-01T10:00:00Z",
            "head": {"ref": "feat/job", "repo": None, "user": {"login": "alice"}},
            "base": {"ref": "main", "repo": {"full_name": REPO}},
        }
        return json.dumps([pull])

    (pr,) = RealGhRestClient(run=reply).list_prs_by_head(REPO, "feat/job")
    assert pr["state"] == "MERGED" and pr["isCrossRepository"]
    assert pr["headRepositoryOwner"] == {"login": "alice"} and pr["baseRefName"] == "main"


def test_list_prs_by_head_carries_head_oid_and_files() -> None:
    client, fake = _client()
    got = client.list_prs_by_head(REPO, "docs/r8-light-path-benchmark")
    assert [p["number"] for p in got] == [852]
    assert got[0]["headRefOid"].startswith("3b7d41e8")
    assert got[0]["headRepositoryOwner"] == {"login": "derio-net"}
    assert len(got[0]["files"]) == 5
    assert fake.routes()[0] == (
        f"{R}/pulls?head=derio-net:docs/r8-light-path-benchmark&state=all&per_page=100&page=1"
    )


@pytest.mark.parametrize("backend", ["rest", "gh"])
def test_a_commits_prs_name_the_branch_they_merge_into(
    backend: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The release facts count a commit's PR only when it merged into the default branch."""
    from fr import gh
    from fr.real_ghclient import RealGhClient

    asked: list[list[str]] = []

    def reply(argv: list[str]) -> str:
        asked.append(argv)
        return json.dumps([
            {"number": 7, "state": "closed", "merged_at": "2026-03-01T10:00:00Z",
             "html_url": "u", "base": {"ref": "main"}},
            {"number": 8, "state": "open", "merged_at": None, "html_url": "u"},
        ])  # fmt: skip

    monkeypatch.setattr(gh, "_run_gh", reply)
    client = RealGhRestClient(run=reply) if backend == "rest" else RealGhClient()
    got = client.prs_for_commit(REPO, SHA_1080)
    assert [(p["number"], p["merged"], p["base"]) for p in got] == [
        (7, True, "main"), (8, False, None)]  # fmt: skip
    assert f"commits/{SHA_1080}/pulls" in str(asked[0])


def test_pr_view_maps_merge_state_and_hides_the_test_merge_commit() -> None:
    client, _ = _client()
    got = client.pr_view(REPO, 1080)
    assert got["state"] == "OPEN"
    assert got["draft"] is True
    assert got["head_oid"] == SHA_1080
    assert got["base_ref"] == "main"
    assert (got["mergeable"], got["merge_state"]) == ("CONFLICTING", "DIRTY")
    assert got["merge_commit"] == ""


def test_pr_view_of_a_merged_pr_names_its_merge_commit() -> None:
    client, _ = _client()
    raw = load(f"{R}/pulls/508")
    got = client.pr_view(REPO, 508)
    assert got["state"] == "MERGED"
    assert got["merge_commit"] == raw["merge_commit_sha"]


def test_pr_checks_renders_gh_pr_checks_rows() -> None:
    client, _ = _client()
    rows = client.pr_checks(REPO, 1080)
    assert rows
    assert all(set(r) == {"name", "bucket", "state"} for r in rows)
    assert {r["bucket"] for r in rows} <= {"pass", "fail", "pending", "skipping", "cancel"}


def test_pr_required_checks_reads_branch_protection_and_rulesets() -> None:
    # main requires no status check (protection enforcement off, rulesets carry
    # deletion and non-fast-forward only): nothing required.
    client, fake = _client()
    assert client.pr_required_checks(REPO, 1080) == []
    assert f"{R}/branches/main" in fake.routes()
    assert f"{R}/rules/branches/main" in fake.routes()
    assert not any("protection/required_status_checks" in r for r in fake.routes())


def test_pr_status_by_url() -> None:
    client, _ = _client()
    got = client.pr_status_by_url("https://github.com/derio-net/super-fr/pull/1044")
    assert got == {"state": "CLOSED", "draft": True}


def test_pr_body_by_url_number_and_branch(tmp_path: Path) -> None:
    repo = _checkout(tmp_path)
    client, _ = _client()
    body = load(f"{R}/pulls/1080")["body"]
    assert client.pr_body("https://github.com/derio-net/super-fr/pull/1080", cwd=repo) == body
    assert client.pr_body("1080", cwd=repo) == body
    by_head = load(
        f"{R}/pulls?head=derio-net:docs/r8-light-path-benchmark&state=all&per_page=100&page=1"
    )[0]["body"]
    assert client.pr_body("docs/r8-light-path-benchmark", cwd=repo) == by_head


def test_list_issue_comments() -> None:
    client, _ = _client()
    raw = load(f"{R}/issues/1074/comments?per_page=100&page=1")
    got = client.list_issue_comments(REPO, 1074)
    assert [c["id"] for c in got] == [c["id"] for c in raw]
    assert got[0]["association"] == "MEMBER"
    assert set(got[0]) == {"association", "author", "body", "created_at", "id", "is_bot"}


def test_list_linked_prs_reads_the_timeline_and_keeps_closing_prs() -> None:
    client, fake = _client()
    got = client.list_linked_prs(REPO, 430)
    by_url = {p["url"]: p for p in got}
    # 517 (closed unmerged) and 508 (merged) both say they close #430.
    assert set(by_url) == {
        "https://github.com/derio-net/super-fr/pull/517",
        "https://github.com/derio-net/super-fr/pull/508",
    }
    assert by_url["https://github.com/derio-net/super-fr/pull/508"]["merged"] is True
    assert by_url["https://github.com/derio-net/super-fr/pull/517"]["state"] == "CLOSED"
    assert all(p["ci"] in {"PASS", "FAIL", "PENDING", "NONE"} for p in got)
    _assert_rest_only(fake)


def test_contents_reads() -> None:
    client, fake = _client()
    assert client.read_file_at_ref(REPO, ".fr/triage.yaml", "HEAD").startswith(
        "# fr triage batches"
    )
    assert parse_api(fake.calls[-1])[1] == "Accept: application/vnd.github.raw+json"


def test_a_ref_read_names_the_ref_on_the_contents_route() -> None:
    """l-tests-r2: a read at `fr` never falls back to the default branch."""
    routes: list[str] = []

    def reply(argv: list[str]) -> str:
        routes.extend(a for a in argv if a.startswith("repos/"))
        return json.dumps([{"name": "01.yaml"}])

    client = RealGhRestClient(run=reply)
    assert client.list_dir(REPO, "features/a", ref="fr/x") == ["01.yaml"]
    assert client.file_exists(REPO, "features/a/01.yaml", ref="fr/x")
    assert routes == [
        f"repos/{REPO}/contents/features/a?ref=fr%2Fx",
        f"repos/{REPO}/contents/features/a/01.yaml?ref=fr%2Fx",
    ]


def test_list_prs_by_head_requires_a_list_of_records() -> None:
    """l-tests-r6: an answer that is no list of records is no evidence, never an empty
    history: `{}` would otherwise read as "no PR of this branch ever merged"."""
    for answer in ("{}", '["x"]'):
        with pytest.raises(GhError, match="list of records"):
            RealGhRestClient(run=lambda argv, a=answer: a).list_prs_by_head(REPO, "feat/job")


def test_file_exists_and_list_dir_read_a_404_as_absent() -> None:
    # The captured 404 of a missing path (index: contents/docs/no-such-path).
    client, _ = _client()
    assert client.file_exists(REPO, "docs/no-such-path") is False
    assert client.list_dir(REPO, "docs/no-such-path") == []


def test_list_repos_is_refused_from_a_cloud_session() -> None:
    # Captured: `orgs/derio-net/repos` is 403 from a cloud session, and that
    # refusal must surface, never read as "no repos".
    client, _ = _client()
    with pytest.raises(GhError, match="403"):
        client.list_repos("derio-net", 100)


def test_viewer_login_and_repo_facts() -> None:
    client, _ = _client()
    assert client.viewer_login() == load("user")["login"]
    assert client.repo_merge_methods(REPO) == {
        "default": None,
        "allowed": ["merge", "squash", "rebase"],
    }
    assert client.issues_enabled(REPO) is True
    project = client.publication_project(REPO)
    assert project.default_branch == load(R)["default_branch"]
    assert (
        project.url == f"https://github.com/{REPO}" and project.writable and project.issues_enabled
    )
    assert client.closing_ref(REPO, 7) == f"Closes {REPO}#7"


# ---- the CommandRunner lookups ----


def _checkout(tmp_path: Path) -> Path:
    repo = tmp_path / "checkout"
    repo.mkdir()
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    subprocess.run(
        ["git", "-C", str(repo), "remote", "add", "origin", f"https://github.com/{REPO}.git"],
        check=True,
    )
    return repo


class _Runner:
    """A `CommandRunner` over the fixture fake."""

    def __init__(self, fake: FixtureGh) -> None:
        self.fake = fake
        self.argv: list[list[str]] = []

    def __call__(
        self, argv: list[str], *, cwd: Path, env: dict[str, str] | None = None
    ) -> subprocess.CompletedProcess[str]:
        self.argv.append(argv)
        assert argv[:2] == ["gh", "api"], argv
        try:
            out = self.fake([a for a in argv[1:] if a not in {"--jq", ".default_branch"}])
        except GhError as exc:
            return subprocess.CompletedProcess(argv, 1, stdout="", stderr=exc.stderr)
        if "--jq" in argv:
            import json

            out = json.loads(out)["default_branch"]
        return subprocess.CompletedProcess(argv, 0, stdout=out + "\n", stderr="")


def test_pr_for_branch_derives_the_repo_from_origin(tmp_path: Path) -> None:
    repo = _checkout(tmp_path)
    runner = _Runner(FixtureGh())
    got = RealGhRestClient().pr_for_branch("docs/r8-light-path-benchmark", cwd=repo, run=runner)
    assert got == {
        "state": "OPEN",
        "url": "https://github.com/derio-net/super-fr/pull/852",
        "mergedAt": None,
        "updatedAt": "2026-09-29T19:16:46Z",
    }


@pytest.mark.parametrize(("source", "cross"), [(7, False), (8, True), (None, True)])
def test_pr_for_branch_binds_a_squash_to_its_source(tmp_path: Path, source, cross) -> None:
    import json

    pull = {
        "state": "closed",
        "merged_at": "2026-10-01T00:00:00Z",
        "merge_commit_sha": "b" * 40,
        "head": {"repo": {"id": source}, "ref": "topic", "sha": "a" * 40},
        "base": {"repo": {"id": 7}, "ref": "trunk"},
    }

    def run(argv, **kwargs):
        return subprocess.CompletedProcess(argv, 0, stdout=json.dumps([pull]))

    pr = RealGhRestClient().pr_for_branch("topic", cwd=_checkout(tmp_path), run=run)
    assert pr is not None and pr["state"] == "MERGED"
    assert pr["headRefName"] == "topic" and pr["baseRefName"] == "trunk"
    assert pr["isCrossRepository"] is cross
    assert pr["headRefOid"] == "a" * 40 and pr["mergeCommit"]["oid"] == "b" * 40


def test_default_branch_derives_the_repo_from_origin(tmp_path: Path) -> None:
    repo = _checkout(tmp_path)
    runner = _Runner(FixtureGh())
    assert RealGhRestClient().default_branch(cwd=repo, run=runner) == "main"
    assert runner.argv[0][:3] == ["gh", "api", f"{R}"]


def test_list_issues_pages_use_per_page_100_by_default() -> None:
    fake = FixtureGh(fail=forbidden)
    with pytest.raises(GhError):
        RealGhRestClient(run=fake).list_issues(REPO, "open", limit=5)
    assert fake.routes() == [f"{R}/issues?state=open&per_page=100&page=1"]


# ---- writes and the error contract (P1.T4) ----

# A write's answer is the resource it made; the captured GET of a resource of
# that kind stands in for it (only `html_url` / `number` are read back).
_ISSUE_JSON = (FIXTURES / "repo_issues_1074.json").read_text().strip()
_PULL_JSON = (FIXTURES / "repo_pulls_1080.json").read_text().strip()


def _writes() -> dict[tuple[str, str], str]:
    return {
        ("POST", f"{R}/issues/7/labels"): "[]",
        ("DELETE", f"{R}/issues/7/labels/fr%3Ain-progress"): "",
        ("PATCH", f"{R}/issues/7"): _ISSUE_JSON,
        ("POST", f"{R}/issues/7/comments"): "{}",
        ("POST", f"{R}/issues"): _ISSUE_JSON,
        ("POST", f"{R}/labels"): "{}",
        ("PATCH", f"{R}/issues/comments/9"): "{}",
        ("PUT", f"{R}/pulls/7/merge"): "{}",
        ("POST", f"{R}/pulls"): _PULL_JSON,
        ("PATCH", f"{R}/pulls/7"): "{}",
        ("DELETE", f"{R}/git/refs/heads/feat/x%23y"): "",
        ("POST", f"{R}/actions/workflows/prerelease.yml/dispatches"): "",
    }


def _call(fake: FixtureGh, method: str, route: str) -> list[str]:
    hits = [a for a in fake.calls if parse_api(a)[0] == method and parse_api(a)[2] == route]
    assert len(hits) == 1, (method, route, fake.calls)
    return parse_api(hits[0])[3]


def test_truncated_create_response_is_a_forge_failure() -> None:
    client = RealGhRestClient(run=lambda args: "{")
    with pytest.raises(GhError, match="invalid JSON"):
        client.create_issue(REPO, title="t", body="b", labels=frozenset())


def test_issue_writes_use_the_rest_routes(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(RealGhRestClient, "list_sub_issues", lambda *_: ())
    fake = FixtureGh(writes=_writes())
    client = RealGhRestClient(run=fake)
    client.edit_issue_labels(
        REPO, 7, add=frozenset({"b", "a"}), remove=frozenset({"fr:in-progress"})
    )
    assert _call(fake, "POST", f"{R}/issues/7/labels") == ["-f", "labels[]=a", "-f", "labels[]=b"]
    _call(fake, "DELETE", f"{R}/issues/7/labels/fr%3Ain-progress")
    client.edit_issue_state(REPO, 7, state="CLOSED", reason="completed")
    assert _call(fake, "PATCH", f"{R}/issues/7") == [
        "-f", "state=closed", "-f", "state_reason=completed",
    ]  # fmt: skip
    client.comment_issue(REPO, 7, "@not-a-file")
    assert _call(fake, "POST", f"{R}/issues/7/comments") == ["-f", "body=@not-a-file"]
    url = client.create_issue(REPO, title="t", body="b", labels=frozenset({"x"}))
    assert url == "https://github.com/derio-net/super-fr/issues/1074"
    client.edit_issue_comment(REPO, 9, "new")
    assert _call(fake, "PATCH", f"{R}/issues/comments/9") == ["-f", "body=new"]
    client.ensure_labels(REPO, ["fresh"])
    assert _call(fake, "POST", f"{R}/labels")[:2] == ["-f", "name=fresh"]
    _assert_rest_only(fake)


def test_edit_issue_body_patches_the_issue() -> None:
    fake = FixtureGh(writes=_writes())
    RealGhRestClient(run=fake).edit_issue_body(REPO, 7, "body")
    assert _call(fake, "PATCH", f"{R}/issues/7") == ["-f", "body=body"]


def test_ensure_labels_updates_a_label_that_exists() -> None:
    stderr = (FIXTURES / "refused" / "label-create-exists.stderr").read_text()
    stdout = (FIXTURES / "refused" / "label-create-exists.stdout").read_text()

    def exists(argv: list[str]) -> GhError | None:
        if parse_api(argv)[:3] == ("POST", None, f"{R}/labels"):
            return GhError(stderr.strip(), stderr=stderr, returncode=1, stdout=stdout)
        return None

    writes = {("PATCH", f"{R}/labels/bug"): "{}"}
    fake = FixtureGh(writes=writes, fail=exists)
    RealGhRestClient(run=fake).ensure_labels(REPO, ["bug"])
    assert _call(fake, "PATCH", f"{R}/labels/bug") == [
        "-f", "color=ededed", "-f", "description=",
    ]  # fmt: skip


def test_pr_writes_use_the_rest_routes() -> None:
    fake = FixtureGh(writes=_writes())
    client = RealGhRestClient(run=fake)
    client.pr_merge(REPO, 7, head_sha="abc", method="squash")
    assert _call(fake, "PUT", f"{R}/pulls/7/merge") == [
        "-f", "merge_method=squash", "-f", "sha=abc",
    ]  # fmt: skip
    made = client.create_pr(REPO, head="h", base="main", title="t", body="b", draft=True)
    assert made == {"number": 1080, "url": "https://github.com/derio-net/super-fr/pull/1080"}
    assert _call(fake, "POST", f"{R}/pulls")[-2:] == ["-F", "draft=true"]
    client.close_pr(REPO, 7)
    assert _call(fake, "PATCH", f"{R}/pulls/7") == ["-f", "state=closed"]
    client.delete_branch(REPO, "feat/x#y")
    _call(fake, "DELETE", f"{R}/git/refs/heads/feat/x%23y")
    client.dispatch_workflow(REPO, "prerelease.yml", inputs={"version": "1.2.3"})
    assert _call(fake, "POST", f"{R}/actions/workflows/prerelease.yml/dispatches") == [
        "-f", "ref=main", "-f", "inputs[version]=1.2.3",
    ]  # fmt: skip
    _assert_rest_only(fake)


def test_pr_create_opens_a_ready_pr() -> None:
    fake = FixtureGh(writes=_writes())
    assert (
        RealGhRestClient(run=fake).pr_create(REPO, head="h", base="b", title="t", body="x") == 1080
    )
    assert _call(fake, "POST", f"{R}/pulls")[-2:] == ["-F", "draft=false"]


def test_pr_merge_refuses_an_unknown_method() -> None:
    with pytest.raises(ValueError, match="merge method"):
        RealGhRestClient(run=FixtureGh()).pr_merge(REPO, 7, head_sha="a", method="ff")


# The methods whose `GhClient` contract answers None when the forge cannot say
# (ghclient.py: pr_for_branch, issues_enabled, default_branch "never raises",
# pr_status_by_url "None on any not-found/error condition"). Every other method
# raises the 403 — never a soft empty answer.
_SOFT = {"pr_for_branch", "issues_enabled", "default_branch", "pr_status_by_url"}


def _every_call(client: RealGhRestClient, repo_dir: Path, run: Any) -> dict[str, Any]:
    return {
        "view_issue": lambda: client.view_issue(REPO, 1),
        "parent_issue": lambda: client.parent_issue(REPO, 1),
        "read_issue_children": lambda: client.read_issue_children(REPO, 1),
        "list_sub_issues": lambda: client.list_sub_issues(REPO, 1),
        "attach_sub_issue": lambda: client.attach_sub_issue(
            QualifiedIssue(REPO, 1), QualifiedIssue(REPO, 2)
        ),
        "view_issue_record": lambda: client.view_issue_record(REPO, 1),
        "list_issues": lambda: client.list_issues(REPO, "open", 5),
        "scan_issue_bodies": lambda: client.scan_issue_bodies(REPO, limit=5),
        "list_prs": lambda: client.list_prs(REPO, "all", 5),
        "list_open_prs": lambda: client.list_open_prs(REPO, 5),
        "list_merged_prs_by_label": lambda: client.list_merged_prs_by_label(REPO, "x", 5),
        "list_prs_by_head": lambda: client.list_prs_by_head(REPO, "b"),
        "pr_view": lambda: client.pr_view(REPO, 1),
        "pr_checks": lambda: client.pr_checks(REPO, 1),
        "pr_required_checks": lambda: client.pr_required_checks(REPO, 1),
        "pr_status_by_url": lambda: client.pr_status_by_url(f"https://github.com/{REPO}/pull/1"),
        "pr_body": lambda: client.pr_body("1", cwd=repo_dir),
        "list_issue_comments": lambda: client.list_issue_comments(REPO, 1),
        "list_linked_prs": lambda: client.list_linked_prs(REPO, 1),
        "file_exists": lambda: client.file_exists(REPO, "x"),
        "list_dir": lambda: client.list_dir(REPO, "x"),
        "read_file": lambda: client.read_file(REPO, "x"),
        "read_file_at_ref": lambda: client.read_file_at_ref(REPO, "x", "HEAD"),
        "list_repos": lambda: client.list_repos("derio-net", 5),
        "viewer_login": lambda: client.viewer_login(),
        "rate_limit": lambda: client.rate_limit(),
        "repo_merge_methods": lambda: client.repo_merge_methods(REPO),
        "default_branch": lambda: client.default_branch(cwd=repo_dir, run=run),
        "pr_for_branch": lambda: client.pr_for_branch("b", cwd=repo_dir, run=run),
        "issues_enabled": lambda: client.issues_enabled(REPO),
        "publication_project": lambda: client.publication_project(REPO),
        "edit_issue_labels": lambda: client.edit_issue_labels(
            REPO, 1, add=frozenset({"a"}), remove=frozenset()
        ),
        "edit_issue_state": lambda: client.edit_issue_state(REPO, 1, state="CLOSED"),
        "edit_issue_body": lambda: client.edit_issue_body(REPO, 1, "b"),
        "comment_issue": lambda: client.comment_issue(REPO, 1, "b"),
        "create_issue": lambda: client.create_issue(REPO, title="t", body="b", labels=frozenset()),
        "ensure_labels": lambda: client.ensure_labels(REPO, ["x"]),
        "edit_issue_comment": lambda: client.edit_issue_comment(REPO, 1, "b"),
        "pr_merge": lambda: client.pr_merge(REPO, 1, head_sha="a", method="merge"),
        "pr_create": lambda: client.pr_create(REPO, head="h", base="b", title="t", body="x"),
        "create_pr": lambda: client.create_pr(
            REPO, head="h", base="b", title="t", body="x", draft=True
        ),
        "close_pr": lambda: client.close_pr(REPO, 1),
        "pr_ready": lambda: client.pr_ready(REPO, 1),
        "label_exists": lambda: client.label_exists(REPO, "approved-fr"),
        "delete_branch": lambda: client.delete_branch(REPO, "b"),
        "dispatch_workflow": lambda: client.dispatch_workflow(REPO, "w.yml", inputs={}),
    }


def test_a_403_is_raised_by_every_method_except_the_soft_contracts(tmp_path: Path) -> None:
    repo_dir = _checkout(tmp_path)
    fake = FixtureGh(fail=forbidden)
    client = RealGhRestClient(run=fake)
    run = _Runner(fake)
    calls = _every_call(client, repo_dir, run)
    assert set(READS) - {"closing_ref"} <= set(calls)  # closing_ref calls no forge
    for name, call in calls.items():
        if name in _SOFT:
            assert call() is None, name
        else:
            with pytest.raises(GhError, match="403"):
                call()
    _assert_rest_only(fake)


def test_a_host_refusal_is_never_softened() -> None:
    from fr.gh import GhHostRefusedError

    client = RealGhRestClient(host="ghe.example.invalid", run=FixtureGh())
    with pytest.raises(GhHostRefusedError):
        client.issues_enabled(REPO)
    with pytest.raises(GhHostRefusedError):
        client.pr_status_by_url(f"https://github.com/{REPO}/pull/1")


# ---- review fixes (phase 1 review, p1-r1 / p1-r2) ----


def _captured_error(name: str) -> GhError:
    stderr = (FIXTURES / "refused" / f"{name}.stderr").read_text()
    stdout = (FIXTURES / "refused" / f"{name}.stdout").read_text()
    return GhError(stderr.strip(), stderr=stderr, returncode=1, stdout=stdout)


def test_removing_a_label_the_issue_does_not_carry_is_success() -> None:
    # p1-r1: `gh issue edit --remove-label` is idempotent; the REST DELETE answers
    # 404 "Label does not exist" (captured), which is the label already being gone.
    def absent(argv: list[str]) -> GhError | None:
        if parse_api(argv)[0] == "DELETE":
            return _captured_error("label-remove-absent")
        return None

    fake = FixtureGh(fail=absent)
    RealGhRestClient(run=fake).edit_issue_labels(
        REPO, 7, add=frozenset(), remove=frozenset({"fr:claimed", "fr:in-progress"})
    )
    assert [parse_api(a)[0] for a in fake.calls] == ["DELETE", "DELETE"]


def test_removing_a_label_from_a_missing_issue_still_raises() -> None:
    # p1-r1: any other 404 (here: no such issue, captured) is not "already gone".
    def missing(argv: list[str]) -> GhError | None:
        return _captured_error("label-remove-missing-issue")

    client = RealGhRestClient(run=FixtureGh(fail=missing))
    with pytest.raises(GhError, match="Not Found"):
        client.edit_issue_labels(REPO, 7, add=frozenset(), remove=frozenset({"fr:claimed"}))


@pytest.mark.parametrize(
    ("reason", "sent"),
    [
        ("completed", "completed"),
        ("not planned", "not_planned"),
        ("NOT_PLANNED", "not_planned"),
        ("not_planned", "not_planned"),
        ("reopened", "reopened"),
    ],
)
def test_close_reason_is_sent_in_githubs_spelling(
    monkeypatch: pytest.MonkeyPatch, reason: str, sent: str
) -> None:
    monkeypatch.setattr(RealGhRestClient, "list_sub_issues", lambda *_: ())
    # p1-r2: `fr undispatch` passes "not planned"; GitHub takes `not_planned`.
    fake = FixtureGh(writes=_writes())
    RealGhRestClient(run=fake).edit_issue_state(REPO, 7, state="CLOSED", reason=reason)
    assert _call(fake, "PATCH", f"{R}/issues/7") == [
        "-f", "state=closed", "-f", f"state_reason={sent}",
    ]  # fmt: skip


def test_an_unknown_close_reason_is_refused_before_any_call() -> None:
    fake = FixtureGh(writes=_writes())
    with pytest.raises(ValueError, match="close reason.*'duplicate-ish'"):
        RealGhRestClient(run=fake).edit_issue_state(REPO, 7, state="CLOSED", reason="duplicate-ish")
    assert fake.calls == []


# ---- p1-r3: closing references are parsed as GitHub parses them ----


def _refs(text: str, *, host: str = "github.com", repo: str = "o/r") -> list[tuple[str, int]]:
    from fr.real_ghrestclient import _closing_refs

    return [
        (f"{r['repository']['owner']['login']}/{r['repository']['name']}", r["number"])
        for r in _closing_refs(repo, text, host=host)
    ]


@pytest.mark.parametrize(
    "text",
    [
        "prefixes #3",
        "unresolved #5",
        "hotfixes #6",
        "```\nCloses #7\n```",
        "~~~\nfixes #7\n~~~",
        "quoting `Closes #8` inline",
        "Closes https://gitlab.example.com/o/r/issues/9",
        "Closes https://ghe.example.com/o/r/issues/9",
    ],
)
def test_a_non_closing_mention_is_not_a_ref(text: str) -> None:
    assert _refs(text) == []


@pytest.mark.parametrize(
    ("text", "want"),
    [
        ("Closes #3", [("o/r", 3)]),
        ("fixed: #4", [("o/r", 4)]),
        ("(resolves #5)", [("o/r", 5)]),
        ("Fixes other/repo#6", [("other/repo", 6)]),
        ("closes https://github.com/x/y/issues/7", [("x/y", 7)]),
        ("```\ncode\n```\nCloses #8", [("o/r", 8)]),
    ],
)
def test_a_closing_keyword_at_a_word_boundary_is_a_ref(
    text: str, want: list[tuple[str, int]]
) -> None:
    assert _refs(text) == want


def test_refs_are_built_on_the_repos_own_host() -> None:
    from fr.real_ghrestclient import _closing_refs

    ghe = "ghe.example.com"
    text = "Closes #3, closes https://ghe.example.com/x/y/issues/4, fixes https://github.com/z/w/issues/5"
    got = _closing_refs("o/r", text, host=ghe)
    assert [r["url"] for r in got] == [
        "https://ghe.example.com/o/r/issues/3",
        "https://ghe.example.com/x/y/issues/4",
    ]


def test_a_ghe_client_builds_closing_refs_on_its_host() -> None:
    from fr.real_ghrestclient import _pr_record

    pull = load(f"{R}/pulls/508")
    pull = {**pull, "body": "Closes #430"}
    refs = _pr_record(REPO, pull, host="ghe.example.com")["closingIssuesReferences"]
    assert [r["url"] for r in refs] == ["https://ghe.example.com/derio-net/super-fr/issues/430"]


# ---- p1-r4: list_linked_prs reads the timeline's own records ----

_TIMELINE_430 = f"{R}/issues/430/timeline?per_page=100&page=1"


class _TimelineWithMention(FixtureGh):
    """The captured issue-430 timeline plus one cross-repo PR that only MENTIONS
    #430 (no closing keyword) — derived from the captured 517 event, its repo
    and text changed — whose `pulls/{n}` answers the captured 403."""

    FORK = "example-org/fork"

    def __call__(self, argv: list[str]) -> str:
        import json

        route = parse_api(argv)[2]
        if route.startswith(f"repos/{self.FORK}/"):
            self.calls.append(list(argv))
            raise forbidden(argv)
        out = super().__call__(argv)
        if route != _TIMELINE_430:
            return out
        events = json.loads(out)
        src_517 = [
            e for e in events if (e.get("source") or {}).get("issue", {}).get("number") == 517
        ]
        mention = json.loads(json.dumps(src_517[0]))
        src = mention["source"]["issue"]
        src.update(number=9, title="Port the parser", body="see derio-net/super-fr#430 for context")
        src["repository"]["full_name"] = self.FORK
        src["html_url"] = f"https://github.com/{self.FORK}/pull/9"
        return json.dumps([*events, mention])


def test_list_linked_prs_fetches_pulls_only_for_closing_prs() -> None:
    fake = _TimelineWithMention()
    got = RealGhRestClient(run=fake).list_linked_prs(REPO, 430)
    assert {p["url"] for p in got} == {
        "https://github.com/derio-net/super-fr/pull/517",
        "https://github.com/derio-net/super-fr/pull/508",
    }
    pulls = sorted(r for r in fake.routes() if "/pulls/" in r)
    assert pulls == [f"{R}/pulls/508", f"{R}/pulls/517"]


def test_list_linked_prs_takes_state_and_draft_from_the_timeline() -> None:
    timeline = load(_TIMELINE_430)
    src = {e["source"]["issue"]["html_url"]: e["source"]["issue"] for e in timeline
           if e.get("event") == "cross-referenced"}  # fmt: skip
    got = RealGhRestClient(run=FixtureGh()).list_linked_prs(REPO, 430)
    for pr in got:
        issue = src[pr["url"]]
        assert pr["draft"] is bool(issue.get("draft"))
        assert pr["merged"] is bool(issue["pull_request"].get("merged_at"))
        assert pr["state"] == ("CLOSED" if issue["state"] == "closed" else "OPEN")


# ---- p1-r8: pr_required_checks joins required contexts to runs and statuses ----


class _RequiredChecksGh(FixtureGh):
    """The captured forge, with `main` requiring checks. No branch of a repo this
    session may read requires a status check (captured `branches/main`: protection
    off, rulesets carry deletion and non-fast-forward only), and PR 1080's head has
    no commit status, so these three answers are the captured JSON with the
    required lists and statuses filled in — GitHub's documented shapes, the
    captured envelopes. Everything else is the capture."""

    def __init__(self) -> None:
        super().__init__()
        branch = load(f"{R}/branches/main")
        branch["protection"] = {
            "enabled": True,
            "required_status_checks": {
                "enforcement_level": "non_admins",
                "contexts": ["lint", "test"],
                "checks": [
                    {"context": "lint", "app_id": 15368},
                    {"context": "test", "app_id": None},
                ],
            },
        }
        rules = load(f"{R}/rules/branches/main")
        rules.append(
            {
                **rules[0],
                "type": "required_status_checks",
                "parameters": {
                    "strict_required_status_checks_policy": False,
                    "do_not_enforce_on_create": False,
                    "required_status_checks": [
                        {"context": "typecheck", "integration_id": 15368},
                        {"context": "ci/external"},
                    ],
                },
            }
        )
        status = load(f"{R}/commits/{SHA_1080}/status")
        status["statuses"] = [
            {"context": "ci/external", "state": "success", "target_url": "https://ci.example.com/1",
             "created_at": "2026-10-08T00:00:00Z"},
            {"context": "ci/optional", "state": "failure", "target_url": "https://ci.example.com/2",
             "created_at": "2026-10-08T00:00:00Z"},
        ]  # fmt: skip
        self.answers = {
            f"{R}/branches/main": branch,
            f"{R}/rules/branches/main": rules,
            f"{R}/commits/{SHA_1080}/status": status,
        }

    def __call__(self, argv: list[str]) -> str:
        import json

        route = parse_api(argv)[2]
        if route in self.answers:
            self.calls.append(list(argv))
            return json.dumps(self.answers[route])
        return super().__call__(argv)


def test_pr_required_checks_matches_runs_by_name_and_statuses_by_context() -> None:
    client = RealGhRestClient(run=_RequiredChecksGh())
    rows = {r["name"]: r for r in client.pr_required_checks(REPO, 1080)}
    # lint/test from classic protection, typecheck/ci/external from the ruleset;
    # the unrequired check runs and the unrequired status are left out.
    assert set(rows) == {"lint", "test", "typecheck", "ci/external"}
    assert rows["lint"] == {"name": "lint", "bucket": "pass", "state": "SUCCESS"}
    assert rows["ci/external"] == {"name": "ci/external", "bucket": "pass", "state": "SUCCESS"}
    every = {r["name"] for r in client.pr_checks(REPO, 1080)}
    assert {"opencode-plugin-test", "ci/optional"} <= every - set(rows)


# ---- p1-r10: an unknown field raises, as `gh --json` does ----


def test_a_field_the_rest_record_cannot_produce_raises() -> None:
    client = RealGhRestClient(run=FixtureGh())
    client.PER_PAGE = 2  # type: ignore[misc]  # the captured pages are per_page=2
    with pytest.raises(GhError, match='Unknown JSON field: "assignees"'):
        client.list_issues(REPO, "open", limit=1, fields="number,assignees")


@pytest.mark.parametrize(
    "fields",
    [
        ISSUE_LIST_FIELDS,
        ISSUE_VIEW_FIELDS,
        "number,title,labels,createdAt,updatedAt,url,body,state,closedAt,stateReason",
        "number,url,body,author",  # fr.archive_followups
    ],
)
def test_every_field_set_fr_requests_is_produced(fields: str) -> None:
    client = RealGhRestClient(run=FixtureGh())
    client.PER_PAGE = 2  # type: ignore[misc]
    [got] = client.list_issues(REPO, "open", limit=1, fields=fields)
    assert sorted(got) == sorted(fields.split(","))


# ---- free-plan rulesets 403 (super-fr#1135, R12/R13) ----

_FREE_PLAN_403 = (
    "gh: Upgrade to GitHub Pro or make this repository public to enable this feature. (HTTP 403)"
)


def _rules_run(error: Exception) -> Any:
    """A `gh api` fake: classic protection requires `ci`, the rules route raises *error*."""

    def run(argv: list[str]) -> str:
        route = parse_api(argv)[2]
        if route.endswith("/rules/branches/main"):
            raise error
        assert route.endswith("/branches/main"), route
        return '{"protection": {"required_status_checks": {"contexts": ["ci"]}}}'

    return run


def test_a_free_plan_rulesets_403_means_no_rulesets() -> None:
    client = RealGhRestClient(run=_rules_run(GhError(_FREE_PLAN_403)))
    assert client.required_check_names(REPO, "main") == ["ci"]


def test_any_other_403_on_the_rules_route_still_raises() -> None:
    err = GhError("gh: Resource not accessible by integration (HTTP 403)")
    client = RealGhRestClient(run=_rules_run(err))
    with pytest.raises(GhError, match="not accessible"):
        client.required_check_names(REPO, "main")


def test_a_host_refusal_on_the_rules_route_is_reraised() -> None:
    from fr.gh import GhHostRefusedError

    client = RealGhRestClient(run=_rules_run(GhHostRefusedError(_FREE_PLAN_403)))
    with pytest.raises(GhHostRefusedError):
        client.required_check_names(REPO, "main")


def test_rate_limit_is_one_free_rest_route() -> None:
    captured = (Path(__file__).parent.parent / "fixtures" / "rate_limit.json").read_text()
    argvs: list[list[str]] = []

    def run(argv: list[str]) -> str:
        argvs.append(argv)
        return captured

    got = RealGhRestClient(run=run).rate_limit()
    assert argvs == [["api", "rate_limit"]]
    assert got == json.loads(captured)


def test_probe_is_a_conditional_rest_route() -> None:
    argvs: list[list[str]] = []

    def run(argv: list[str]) -> str:
        argvs.append(argv)
        raise GhError("x", stdout='HTTP/2.0 304 Not Modified\nEtag: W/"e"\n', returncode=1)

    assert RealGhRestClient(run=run).probe("repos/o/r/issues", 'W/"e"') == (False, 'W/"e"')
    assert argvs == [["api", "-i", "-H", 'If-None-Match: W/"e"', "repos/o/r/issues"]]


def test_probe_200_and_failure() -> None:
    ok = 'HTTP/2.0 200 OK\nEtag: W/"n"\n\n[]'
    assert RealGhRestClient(run=lambda argv: ok).probe("p", None) == (True, 'W/"n"')

    def boom(argv: list[str]) -> str:
        raise GhError("HTTP 403: rate limit", stderr="HTTP 403", returncode=1)

    assert RealGhRestClient(run=boom).probe("p", 'W/"e"') == (True, None)


def test_probe_of_a_commit_the_forge_does_not_hold_is_no_change() -> None:
    """A queue slot whose push is refused: nothing to read there, on any pass."""

    def absent(argv: list[str]) -> str:
        body = 'HTTP/2.0 422 Unprocessable Entity\n\n{"message":"No commit found for SHA: abc"}'
        raise GhError("gh: No commit found for SHA: abc (HTTP 422)", stdout=body, returncode=1)

    path = "repos/o/r/commits/abc/check-runs"
    assert RealGhRestClient(run=absent).probe(path, None) == (False, None)


# ------------------------------------------- the author association (triage-intake R1)


def _stub_pages(client: RealGhRestClient, pages: list[list[dict[str, Any]]]) -> list[str]:
    """Answer `client._api` from *pages* in order (an empty list past the end); return the
    routes it was asked for."""
    asked: list[str] = []

    def api(route: str, **_: Any) -> Any:
        asked.append(route)
        return pages[len(asked) - 1] if len(asked) <= len(pages) else []

    client._api = api  # type: ignore[method-assign]
    return asked


def test_issue_associations_drops_prs_nulls_and_upper_cases(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(RealGhRestClient, "PER_PAGE", 3)
    client = RealGhRestClient(run=lambda argv: "[]")
    asked = _stub_pages(
        client,
        [
            [
                {"number": 1, "author_association": "none"},
                {"number": 2, "author_association": "MEMBER", "pull_request": {"url": "u"}},
                {"number": 3, "author_association": None},
            ],
            [{"number": 4, "author_association": "owner"}],
        ],
    )
    got = client.issue_associations(REPO, "open", 10)
    # PR #2 excluded; a null association (#3) is absent, never "NONE" and never admitted.
    assert got == {1: "NONE", 4: "OWNER"}
    assert asked == [
        f"repos/{REPO}/issues?state=open&per_page=3&page=1",
        f"repos/{REPO}/issues?state=open&per_page=3&page=2",
    ]


def test_issue_associations_limit_counts_issues_not_prs(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(RealGhRestClient, "PER_PAGE", 3)
    client = RealGhRestClient(run=lambda argv: "[]")
    asked = _stub_pages(
        client,
        [
            [
                {"number": 1, "author_association": "NONE"},
                {"number": 2, "author_association": "NONE", "pull_request": {}},
                {"number": 3, "author_association": "MEMBER"},
            ],
            [{"number": 4, "author_association": "OWNER"}],
        ],
    )
    assert client.issue_associations(REPO, "open", 2) == {1: "NONE", 3: "MEMBER"}
    assert len(asked) == 1  # the limit was met on page one: no needless second read


def test_a_rollup_holding_only_a_cancelled_check_is_pending() -> None:
    """Spec 2026-11-24-ci-economy R3: the REST rollup reads a cancelled run as superseded."""
    from fr.real_ghrestclient import _check_row, _ci

    cancelled = {"__typename": "CheckRun", "name": "test", "status": "COMPLETED",
                 "conclusion": "CANCELLED"}  # fmt: skip
    timed_out = dict(cancelled, name="lint", conclusion="TIMED_OUT")
    assert _ci([cancelled]) == "PENDING"
    assert _ci([cancelled, timed_out]) == "FAIL"
    assert _check_row(cancelled)["bucket"] == "cancel"
    assert (
        _check_row({"__typename": "StatusContext", "context": "x", "state": "error"})["bucket"]
        == "fail"
    )


# ------------------------------- who added a label (release-app-hardening-2 R1-R3)

# Both GitHub clients answer from the same captures (README: issue 1797's events, the
# operator's and octocat's permission, a login that is no user): the gh-CLI client's
# `_run_gh` is the same argv -> stdout seam as the REST client's runner.


def _both(fake: FixtureGh, monkeypatch: pytest.MonkeyPatch) -> list[Any]:
    from fr import gh as _gh
    from fr.real_ghclient import RealGhClient

    monkeypatch.setattr(_gh, "_run_gh", fake)
    return [RealGhRestClient(run=fake), RealGhClient()]


@pytest.mark.parametrize("which", [0, 1], ids=["rest", "gh"])
def test_label_events_keeps_label_events_only(which: int, monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FixtureGh()
    client = _both(fake, monkeypatch)[which]
    raw = load(f"{R}/issues/1797/events?per_page=100&page=1")
    got = client.label_events(REPO, 1797)
    assert got == [
        {
            "event": e["event"],
            "label": e["label"]["name"],
            "actor": e["actor"]["login"],
            "created_at": e["created_at"],
        }
        for e in raw
        if e["event"] in {"labeled", "unlabeled"}
    ]
    assert {"event": "unlabeled", "label": "approved-fr"}.items() <= next(
        e for e in got if e["event"] == "unlabeled"
    ).items()
    assert fake.routes() == [f"{R}/issues/1797/events?per_page=100&page=1"]
    _assert_rest_only(fake)


@pytest.mark.parametrize("which", [0, 1], ids=["rest", "gh"])
def test_repo_permission_reads_the_collaborator_permission(
    which: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = FixtureGh()
    client = _both(fake, monkeypatch)[which]
    assert client.repo_permission(REPO, "YiannisDermitzakis") == "admin"
    # a public repo answers `read` for an account that is no collaborator
    assert client.repo_permission(REPO, "octocat") == "read"
    # a login that is no user is 404: no permission at all
    assert client.repo_permission(REPO, "no-such-user-fr-test-xyz") == "none"
    _assert_rest_only(fake)


@pytest.mark.parametrize("which", [0, 1], ids=["rest", "gh"])
def test_the_trust_reads_raise_any_other_failure(
    which: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = _both(FixtureGh(fail=forbidden), monkeypatch)[which]
    with pytest.raises(GhError, match="403"):
        client.label_events(REPO, 1797)
    with pytest.raises(GhError, match="403"):
        client.repo_permission(REPO, "octocat")


@pytest.mark.parametrize("which", ["rest", "gh"])
def test_label_events_pages_and_reads_a_deleted_actor_as_empty(
    which: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Both clients page the events route past page 1 (lens l-tests-r3): with a page size
    of 2 the labeler of the second page is read, and a deleted actor reads as `""`."""
    from fr import gh as _gh
    from fr.real_ghclient import RealGhClient

    labeled = {"event": "labeled", "label": {"name": "x"}, "created_at": "t1"}
    pages = [
        [{**labeled, "actor": {"login": "a"}}, {"event": "closed", "actor": None}],
        [{**labeled, "actor": None, "created_at": "t2"},
         {**labeled, "actor": {"login": "b"}, "created_at": "t3"}],
        [],
    ]  # fmt: skip
    asked: list[str] = []

    def run(argv: list[str]) -> str:
        route = argv[-1]
        asked.append(route)
        page = int(route.rsplit("page=", 1)[1])
        return json.dumps(pages[page - 1] if page <= len(pages) else [])

    monkeypatch.setattr(RealGhRestClient, "PER_PAGE", 2)
    monkeypatch.setattr(RealGhClient, "PER_PAGE", 2)
    monkeypatch.setattr(_gh, "_run_gh", run)
    client: Any = RealGhRestClient(run=run) if which == "rest" else RealGhClient()
    got = client.label_events(REPO, 5)
    assert got == [
        {"event": "labeled", "label": "x", "actor": "a", "created_at": "t1"},
        {"event": "labeled", "label": "x", "actor": "", "created_at": "t2"},
        {"event": "labeled", "label": "x", "actor": "b", "created_at": "t3"},
    ]
    assert asked == [f"{R}/issues/5/events?per_page=2&page={n}" for n in (1, 2, 3)]


# ------------------------------- the pushes of a PR's head branch (gates-and-queue R33)

# Captured byte for byte from derio-net's own public repo: PR 2078's head branch, already
# deleted when the activity list was read (its last entry is the deletion), and the PR's
# timeline. See tests/fixtures/github_rest/README.md.

ACTIVITY = f"{R}/activity?ref=refs/heads/fix/omp-recover-no-brief&per_page=100"
CREATION_SHA = "4092723ec68c6bf6223250c3c82a1ede8e168d80"
LATE_SHA = "f149965c8cdaa8ed0b3c8de8413cc6f1d17d231a"


@pytest.mark.parametrize("which", [0, 1], ids=["rest", "gh"])
def test_head_changes_lists_the_pushes_of_a_deleted_head_branch_oldest_first(
    which: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.ghclient import HeadChange

    fake = FixtureGh()
    client = _both(fake, monkeypatch)[which]
    got = client.head_changes(REPO, 2078)
    assert got is not None
    # the branch's creation, then four pushes; the deletion is no move of the head
    assert [(c.before, c.after, c.forced) for c in got][:2] == [
        ("0" * 40, CREATION_SHA, False),
        (CREATION_SHA, LATE_SHA, False),
    ]
    assert all(isinstance(c, HeadChange) for c in got) and len(got) == 5
    assert [c.at for c in got] == sorted(c.at for c in got)
    assert got[1].at == "2026-12-16T23:43:03Z"
    assert fake.routes() == [f"{R}/pulls/2078", ACTIVITY]
    _assert_rest_only(fake)


def test_the_pr_timeline_does_not_say_when_a_head_was_pushed() -> None:
    """A commit event carries the commit's own date: `f149965` is dated 23:41:42, before the
    `ci:run` label of 23:42:56, and the activity list shows it pushed at 23:43:03, after
    it. `head_changes` follows the activity list, so the head the label named is the
    earlier one."""
    timeline = load(f"{R}/issues/2078/timeline?per_page=100&page=1")
    dated = next(e for e in timeline if e.get("sha") == LATE_SHA)
    label = next(
        e for e in timeline if e.get("event") == "labeled" and e["label"]["name"] == "ci:run"
    )
    assert dated["committer"]["date"] < label["created_at"]
    pushes = {e["after"]: e["timestamp"] for e in load(ACTIVITY)}
    assert pushes[LATE_SHA] > label["created_at"]


def _pager(pages: list[list[Any]], follow: bool = True) -> Any:
    """A `fetch(cursor)` over *pages*, cursors `"1"`, `"2"`, ...; the last page has none."""

    def fetch(cursor: str | None) -> tuple[list[Any], str | None]:
        n = 0 if cursor is None else int(cursor)
        return pages[n], (str(n + 1) if follow and n + 1 < len(pages) else None)

    return fetch


def test_head_changes_is_none_when_the_order_cannot_be_told() -> None:
    from fr.ghclient import head_changes_of

    pull = load(f"{R}/pulls/2078")
    activity = load(ACTIVITY)

    assert head_changes_of(pull, _pager([activity])) is not None
    # a PR from a fork: the activity of the base repository says nothing of its head
    fork = {**pull, "head": {**pull["head"], "repo": {"full_name": "someone/super-fr"}}}
    assert head_changes_of(fork, _pager([activity])) is None
    # a head repository that is gone
    gone = {**pull, "head": {**pull["head"], "repo": None}}
    assert head_changes_of(gone, _pager([activity])) is None
    # a log that ends before the PR's creation and holds no creation of the branch
    short = [e for e in activity if e["activity_type"] == "push"][:2]
    assert head_changes_of(pull, _pager([short])) is None
    # a PR time or a push time that cannot be read
    assert head_changes_of({**pull, "created_at": "yesterday"}, _pager([activity])) is None
    assert head_changes_of(pull, _pager([[{**activity[1], "timestamp": "x"}]])) is None


def test_the_creation_time_is_compared_as_a_time_not_as_text() -> None:
    """p6-r3: the same instant in another offset still reaches the PR's creation."""
    from fr.ghclient import head_changes_of

    pull = {**load(f"{R}/pulls/2078"), "created_at": "2026-12-17T00:40:01+01:00"}  # 23:40:01Z
    push = {"activity_type": "push", "before": "a" * 40, "after": "b" * 40,
            "timestamp": "2026-12-16T23:39:59Z"}  # fmt: skip
    got = head_changes_of(pull, _pager([[push]]))
    assert got is not None and got[0].after == "b" * 40


def test_head_changes_follows_the_link_cursor_to_the_creation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Captured `gh api -i` pages of two entries each, paged by the `Link` header's `after`
    cursor (the log ignores `page=`): the creation is on the third."""
    monkeypatch.setattr(RealGhRestClient, "PER_PAGE", 2)
    fake = FixtureGh()
    got = RealGhRestClient(run=fake).head_changes(REPO, 2078)
    assert got is not None and len(got) == 5
    routes = fake.routes()
    assert len(routes) == 4 and routes[0] == f"{R}/pulls/2078"
    assert "after=" not in routes[1] and all("after=" in r for r in routes[2:])
    assert all("&page=" not in r for r in routes)
    assert all(a[:2] == ["api", "-i"] for a in fake.calls[1:])


def test_a_log_that_ignores_the_cursor_ends_in_a_refusal_not_a_hang() -> None:
    from fr.ghclient import head_changes_of

    pull = load(f"{R}/pulls/2078")
    full = [e for e in load(ACTIVITY) if e["activity_type"] == "push"][:2]
    calls: list[str | None] = []

    def same_page(cursor: str | None) -> tuple[list[Any], str | None]:
        calls.append(cursor)
        return full, "c"  # every page the same, every Link naming the same cursor

    assert head_changes_of(pull, same_page) is None
    assert len(calls) <= 3

    def endless(cursor: str | None) -> tuple[list[Any], str | None]:
        calls.append(cursor)
        n = len(calls)
        return [{**full[0], "id": n}], str(n)  # fresh pages that never reach the creation

    calls.clear()
    assert head_changes_of(pull, endless) is None
    from fr.ghclient import ACTIVITY_PAGE_CAP

    assert len(calls) == ACTIVITY_PAGE_CAP


@pytest.mark.parametrize("backend", ["glab", "tea"])
def test_glab_and_tea_keep_no_push_record(backend: str) -> None:
    from fr.ghclient import UnsupportedBatchOps, UnsupportedForgeOperation

    class Stub(UnsupportedBatchOps):
        pass

    Stub.backend = backend  # type: ignore[attr-defined]
    with pytest.raises(UnsupportedForgeOperation):
        Stub().head_changes(REPO, 1)


# --------------------------- the moves of a placement branch (batch-landing-evidence R3)

# Captured byte for byte from this repository's `fr` branch at `per_page=3`: its first two
# pages and its two oldest ones, the last ending with the branch's creation. See
# tests/fixtures/github_rest/README.md.

FR_ACTIVITY = f"{R}/activity?ref=refs/heads/fr&per_page=3"


def _page_body(name: str) -> list[Any]:
    from fr.ghclient import split_response

    return json.loads(split_response((FIXTURES / name).read_text())[1])


@pytest.mark.parametrize("which", [0, 1], ids=["rest", "gh"])
def test_branch_moves_reads_a_page_only_when_the_caller_goes_past_the_last(
    which: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.real_ghclient import RealGhClient

    monkeypatch.setattr(RealGhRestClient, "PER_PAGE", 3)
    monkeypatch.setattr(RealGhClient, "PER_PAGE", 3)
    fake = FixtureGh()
    moves = _both(fake, monkeypatch)[which].branch_moves(REPO, "fr")
    first = [next(moves) for _ in range(3)]
    assert fake.routes() == [FR_ACTIVITY]
    fourth = next(moves)
    routes = fake.routes()
    assert len(routes) == 2 and routes[1].startswith(f"{FR_ACTIVITY}&after=")
    got = [*first, fourth]
    assert [m.at for m in got] == sorted((m.at for m in got), reverse=True)
    assert all(newer.before == older.after for newer, older in zip(got, got[1:], strict=False))
    assert not any(m.forced for m in got)
    assert all(a[:2] == ["api", "-i"] for a in fake.calls)
    _assert_rest_only(fake)


@pytest.mark.parametrize("which", [0, 1], ids=["rest", "gh"])
def test_branch_moves_reads_as_many_pages_as_it_is_asked_to(
    which: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    """2026-12-batch-release-fragment-pin R2a (review p1-r29): 31 pages are one more than the
    default limit, and a release asks for 500."""
    from fr.ghclient import RELEASE_PAGE_CAP
    from fr.placement.pushlog import PushLogCutError

    client = _both(FixtureGh(), monkeypatch)[which]

    def page(self: Any, repo: str, branch: str, cursor: str | None) -> tuple[list[Any], str | None]:
        n = int(cursor or 0)
        entry = {"id": n, "activity_type": "push" if n < 30 else "branch_creation",
                 "before": f"{31 - n - 1:040d}", "after": f"{31 - n:040d}",
                 "timestamp": f"2026-12-20T10:{59 - n}:00Z"}  # fmt: skip
        return [entry], str(n + 1) if n < 30 else None

    monkeypatch.setattr(type(client), "_activity_page", page)
    assert len(list(client.branch_moves(REPO, "fr", RELEASE_PAGE_CAP))) == 31
    with pytest.raises(PushLogCutError):
        list(client.branch_moves(REPO, "fr"))


def test_branch_moves_end_after_the_creation() -> None:
    from fr.ghclient import branch_moves_of

    pages = [_page_body(f"repo_activity_fr-per_page-3-{n}.i.txt") for n in ("last-but-one", "last")]
    asked: list[str | None] = []

    def fetch(cursor: str | None) -> tuple[list[Any], str | None]:
        asked.append(cursor)
        return pages[0 if cursor is None else 1], "next" if cursor is None else "never-read"

    got = list(branch_moves_of(fetch))
    assert asked == [None, "next"]
    assert len(got) == 4
    assert got[-1].before == "0" * 40 and got[-1].at == "2026-12-11T14:34:30Z"
    assert all(newer.before == older.after for newer, older in zip(got, got[1:], strict=False))


def test_branch_moves_count_every_kind_of_move() -> None:
    from fr.ghclient import HeadChange, branch_moves_of

    kinds = ["pr_merge", "merge_queue_merge", "force_push", "branch_deletion", "push",
             "branch_creation"]  # fmt: skip
    shas = [f"{n:040d}" for n in range(len(kinds) + 1)]
    page = [
        {"id": n, "activity_type": kind, "before": shas[n + 1], "after": shas[n],
         "timestamp": f"2026-12-20T1{9 - n}:00:00Z"}
        for n, kind in enumerate(kinds)
    ]  # fmt: skip
    got = list(branch_moves_of(_pager([page])))
    assert got == [
        HeadChange(f"2026-12-20T1{9 - n}:00:00Z", shas[n + 1], shas[n], kind == "force_push")
        for n, kind in enumerate(kinds)
    ]


def test_a_push_log_past_the_cap_or_with_no_creation_is_cut() -> None:
    from fr.ghclient import ACTIVITY_PAGE_CAP, branch_moves_of
    from fr.placement.pushlog import PushLogCutError

    push = _page_body("repo_activity_fr-per_page-3-page-1.i.txt")
    calls: list[str | None] = []

    def endless(cursor: str | None) -> tuple[list[Any], str | None]:
        calls.append(cursor)
        n = len(calls)
        return [{**push[0], "id": n}], str(n)

    with pytest.raises(PushLogCutError):
        list(branch_moves_of(endless))
    assert len(calls) == ACTIVITY_PAGE_CAP
    # a log that ends with no creation of the branch
    with pytest.raises(PushLogCutError):
        list(branch_moves_of(_pager([push])))


@pytest.mark.parametrize("again", ["page", "cursor"])
def test_a_page_or_a_cursor_handed_out_twice_is_a_failed_read(again: str) -> None:
    """Lens l-errors-r1: the forge answered wrongly, so the log is not known to be cut."""
    from fr.ghclient import branch_moves_of
    from fr.placement.pushlog import PushLogReadError

    push = _page_body("repo_activity_fr-per_page-3-page-1.i.txt")
    calls: list[str | None] = []

    def fetch(cursor: str | None) -> tuple[list[Any], str | None]:
        calls.append(cursor)
        n = len(calls)
        return ([{**push[0], "id": n}], "c") if again == "cursor" else (push, str(n))

    with pytest.raises(PushLogReadError, match=f"{again} twice"):
        list(branch_moves_of(fetch))
    assert len(calls) == 2


@pytest.mark.parametrize("which", [0, 1], ids=["rest", "gh"])
@pytest.mark.parametrize("body", ["", "\n", "[]"], ids=["empty", "blank", "no entry"])
def test_a_page_with_no_body_is_a_failed_read_and_an_empty_list_ends_the_log(
    which: int, body: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Lens l-errors-r1: `gh api -i` prints the headers alone for a 200 with no body."""
    from fr.placement.pushlog import PushLogCutError, PushLogReadError

    entry = {"id": 1, "activity_type": "push", "before": "a" * 40, "after": "b" * 40,
             "timestamp": "2026-12-20T10:00:00Z"}  # fmt: skip

    def run(args: list[str]) -> str:
        if "after=c1" in args[-1]:
            return f"HTTP/2.0 200 OK\r\nX: y\r\n\r\n{body}"
        link = 'Link: <https://api.github.com/x?after=c1>; rel="next"'
        return f"HTTP/2.0 200 OK\r\n{link}\r\n\r\n{json.dumps([entry])}"

    moves = _both(run, monkeypatch)[which].branch_moves(REPO, "fr")  # type: ignore[arg-type]
    assert next(moves).after == "b" * 40
    with pytest.raises(PushLogCutError if body == "[]" else PushLogReadError):
        next(moves)


@pytest.mark.parametrize("body", [{"message": "x"}, ["not an entry"]], ids=["object", "entry"])
def test_a_malformed_push_log_is_a_read_that_may_pass(body: Any) -> None:
    """p1-r7: a body that is no list of entries is a failed read, never a cut of the log."""
    from fr.ghclient import branch_moves_of, head_changes_of
    from fr.placement.pushlog import PushLogReadError

    with pytest.raises(PushLogReadError):
        list(branch_moves_of(lambda cursor: (body, None)))
    assert head_changes_of(load(f"{R}/pulls/2078"), lambda cursor: (body, None)) is None


@pytest.mark.parametrize("backend", ["glab", "tea"])
def test_glab_and_tea_keep_no_branch_moves(backend: str) -> None:
    from fr.ghclient import UnsupportedBatchOps, UnsupportedForgeOperation

    class Stub(UnsupportedBatchOps):
        pass

    Stub.backend = backend  # type: ignore[attr-defined]
    with pytest.raises(UnsupportedForgeOperation):
        Stub().branch_moves(REPO, "fr")

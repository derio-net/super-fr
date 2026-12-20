"""Tests for the production GhClient (`vk.real_ghclient.RealGhClient`).

The wire-level shaping (gh CLI subprocess, GraphQL response → observe
contract) is the seam where bugs hide. We monkeypatch `vk.gh._run_gh`
to return canned JSON and assert the coercion logic without spawning
real subprocesses.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from fr import gh as _gh
from fr.ghclient import UnsupportedForgeOperation, declares_unsupported
from fr.issue_relations import NATIVE_ISSUE_FIELDS, ChildState, IssueState, QualifiedIssue
from fr.real_ghclient import RealGhClient, _coerce_ci_state
from fr.real_glabclient import RealGlabClient
from fr.real_teaclient import RealTeaClient

from tests.unit.github_rest_support import FIXTURES, REPO, forbidden


def _native_page(number: int, page: int = 1) -> dict[str, Any]:
    path = FIXTURES / "graphql" / f"sub_issues_{number}_page_{page}.json"
    return dict(json.loads(path.read_text()))


def test_graphql_list_has_bounded_native_hints_and_preserves_issues_on_failure(monkeypatch):
    captured = _native_page(1189)["data"]["repository"]["issue"]
    parent = {"number": captured["number"], "repository": captured["repository"]}
    calls = []

    def run(args):
        calls.append(args)
        if args[:2] == ["issue", "list"]:
            assert not any("nativeParent" in arg for arg in args)
            return json.dumps([{"number": n} for n in range(1100, 1200)] + [{"number": 1200}])
        assert args[:2] == ["api", "graphql"]
        assert not any(arg.startswith("number=") for arg in args)
        if "after=first" in args:
            raise _gh.GhError("relationship query unavailable")
        nodes = [
            {
                "number": n,
                "parent": parent if n == 1191 else None,
                "subIssues": {
                    "totalCount": captured["subIssues"]["totalCount"] if n == 1189 else 0
                },
            }
            for n in range(1100, 1200)
        ]
        nodes[91]["subIssues"] = None  # The backlink and subsequent nodes are independent.
        return json.dumps(
            {
                "data": {
                    "repository": {
                        "issues": {
                            "nodes": nodes,
                            "pageInfo": {"hasNextPage": True, "endCursor": "first"},
                        }
                    }
                }
            }
        )

    monkeypatch.setattr(_gh, "_run_gh", run)
    records = RealGhClient().list_issues(
        REPO, "open", 101, ",".join(("number", *NATIVE_ISSUE_FIELDS))
    )
    by_id = {i["number"]: i for i in records}
    assert by_id[1191]["nativeParent"] == f"{REPO}#1189"
    assert "nativeChildCount" not in by_id[1191]
    assert by_id[1192]["nativeChildCount"] == 0
    assert by_id[1189]["nativeChildCount"] == captured["subIssues"]["totalCount"]
    assert by_id[1200] == {"number": 1200}
    assert len(calls) == 3 and "first=100" in calls[1] and "first=1" in calls[2]


def test_open_view_beyond_list_limit_keeps_a_parent_with_only_closed_children(monkeypatch):
    page = _native_page(1189)
    node = page["data"]["repository"]["issue"]
    node["state"] = "OPEN"
    node["parent"] = None

    def run(args):
        if args[:2] == ["issue", "view"]:
            return json.dumps({"number": 1189, "state": "OPEN"})
        assert "subIssues(first: 1)" in " ".join(args)
        return json.dumps(page)

    monkeypatch.setattr(_gh, "_run_gh", run)
    raw = RealGhClient().view_issue_record(REPO, 1189, native=True)
    assert raw["nativeChildCount"] == node["subIssues"]["totalCount"]


def test_closed_individual_view_keeps_changed_native_parent(monkeypatch):
    page = _native_page(1189)
    node = page["data"]["repository"]["issue"]
    node.update(state="CLOSED", parent={"number": 88, "repository": node["repository"]})

    def run(args):
        if args[:2] == ["issue", "view"]:
            return json.dumps({"number": 1189, "state": "CLOSED"})
        return json.dumps(page)

    monkeypatch.setattr(_gh, "_run_gh", run)
    raw = RealGhClient().view_issue_record(REPO, 1189, native=True)
    assert raw["nativeParent"] == f"{REPO}#88"


def test_github_publication_checks_the_hosted_project(monkeypatch: pytest.MonkeyPatch) -> None:
    def run(args: list[str]) -> str:
        assert args == ["api", f"repos/{REPO}"]
        assert _gh.host_env() == {"GH_HOST": "ghe.example"}
        return (FIXTURES / "repo.json").read_text().replace("github.com", "ghe.example")

    monkeypatch.setattr(_gh, "known_hosts", lambda: frozenset({"ghe.example"}))
    monkeypatch.setattr(_gh, "_run_gh", run)
    project = RealGhClient(host="ghe.example").publication_project(REPO)
    assert project.url == f"https://ghe.example/{REPO}" and project.writable
    assert project.default_branch == "main"
    with pytest.raises(_gh.GhError):
        RealGhClient(host="unknown.example").publication_project(REPO)


def test_graphql_triage_keeps_unknown_child_but_action_reads_refuse(monkeypatch):
    def run(args):
        cursor = next((arg for arg in args if arg.startswith("after=")), None)
        page = _native_page(1189)
        conn = page["data"]["repository"]["issue"]["subIssues"]
        if cursor:
            second = cursor == f"after={conn['pageInfo']['endCursor']}"
            return json.dumps(_native_page(1189, 2 if second else 3))
        conn["nodes"][0]["state"] = None
        return json.dumps(page)

    monkeypatch.setattr(_gh, "_run_gh", run)
    client = RealGhClient()
    _, children = client.read_issue_children(REPO, 1189)
    assert len(children) == 5
    assert children[0] == ChildState(QualifiedIssue(REPO, 1190), IssueState.UNKNOWN)
    with pytest.raises(_gh.GhError, match="unreadable issue state"):
        client.list_sub_issues(REPO, 1189)


def test_graphql_sub_issues_follow_cursors_on_host(monkeypatch: pytest.MonkeyPatch) -> None:
    pages = [_native_page(1189, n) for n in (1, 2, 3)]
    # A later foreign child can have the same number as a local one.
    foreign = pages[1]["data"]["repository"]["issue"]["subIssues"]["nodes"][0]
    foreign["repository"]["nameWithOwner"] = "elsewhere/split"
    foreign["number"] = 1191
    cursors: list[str] = []

    def run(args: list[str]) -> str:
        assert _gh.host_env() == {"GH_HOST": "ghe.example"}
        assert args[:2] == ["api", "graphql"]
        assert {"owner=derio-net", "name=super-fr", "number=1189"} <= set(args)
        query = next(a for a in args if a.startswith("query="))
        assert "issue(" in query and "subIssues(" in query and "after:" in query
        assert "issueOrPullRequest" not in query
        cursors.append(next((a for a in args if a.startswith("after=")), ""))
        return json.dumps(pages[len(cursors) - 1])

    monkeypatch.setattr(_gh, "known_hosts", lambda: frozenset({"ghe.example"}))
    monkeypatch.setattr(_gh, "_run_gh", run)
    client = RealGhClient(host="ghe.example")
    assert client.list_sub_issues(REPO, 1189) == (
        ChildState(QualifiedIssue(REPO, 1190), IssueState.CLOSED),
        ChildState(QualifiedIssue(REPO, 1191), IssueState.OPEN),
        ChildState(QualifiedIssue("elsewhere/split", 1191), IssueState.OPEN),
        ChildState(QualifiedIssue(REPO, 1193), IssueState.OPEN),
        ChildState(QualifiedIssue(REPO, 1194), IssueState.CLOSED),
    )
    assert cursors == [""] + [
        "after=" + page["data"]["repository"]["issue"]["subIssues"]["pageInfo"]["endCursor"]
        for page in pages[:2]
    ]


@pytest.mark.parametrize("operation", ["state", "comment", "wrapper"])
@pytest.mark.parametrize("partial", [False, True])
def test_parent_close_never_writes_before_a_complete_clear_read(
    monkeypatch: pytest.MonkeyPatch, operation: str, partial: bool
) -> None:
    pages = iter(_native_page(1189, n) for n in (1, 2, 3))
    writes = []

    def run(args: list[str]) -> str:
        if args[:2] != ["api", "graphql"]:
            writes.append(args)
            return ""
        if partial and "after=" in " ".join(args):
            raise _gh.GhError("page unavailable")
        return json.dumps(next(pages))

    monkeypatch.setattr(_gh, "_run_gh", run)
    client = RealGhClient()
    with pytest.raises(_gh.GhError, match="page unavailable" if partial else "#1191.*#1193"):
        if operation == "state":
            client.edit_issue_state(REPO, 1189, state="CLOSED")
        elif operation == "comment":
            client.close_issue(REPO, 1189, "done")
        else:
            _gh.close_issue(repo=REPO, number=1189)
    assert writes == []


def test_graphql_parent_and_childless_issue(monkeypatch: pytest.MonkeyPatch) -> None:
    child = _native_page(1191)
    parent = child["data"]["repository"]["issue"]["parent"]
    parent["repository"]["nameWithOwner"] = "another/project"

    def run(args: list[str]) -> str:
        assert args[:2] == ["api", "graphql"]
        return json.dumps(child if "number=1191" in args else _native_page(1189))

    monkeypatch.setattr(_gh, "_run_gh", run)
    client = RealGhClient()
    assert client.parent_issue(REPO, 1191) == QualifiedIssue("another/project", 1189)
    assert client.parent_issue(REPO, 1189) is None
    assert client.list_sub_issues(REPO, 1191) == ()


@pytest.mark.parametrize(
    "fault",
    [
        "partial",
        "null",
        "identity",
        "missing",
        "cursor",
        "cycle",
        "duplicate",
        "count",
        "changed_total",
        "empty_page",
        "state",
    ],
)
def test_graphql_sub_issues_refuse_incomplete_pages(
    monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    pages = [_native_page(1189, n) for n in (1, 2)]
    page = pages[1]
    issue = page["data"]["repository"]["issue"]
    conn = issue["subIssues"]
    first = pages[0]["data"]["repository"]["issue"]["subIssues"]
    if fault == "partial":
        page["errors"] = [forbidden([]).stderr]
    elif fault == "null":
        page["data"]["repository"]["issue"] = None
    elif fault == "identity":
        issue["number"] += 1
    elif fault == "missing":
        del conn["nodes"]
    elif fault == "cursor":
        conn["pageInfo"]["endCursor"] = None
    elif fault == "cycle":
        conn["pageInfo"]["endCursor"] = first["pageInfo"]["endCursor"]
    elif fault == "duplicate":
        conn["nodes"][0] = first["nodes"][0]
    elif fault == "count":
        conn["pageInfo"]["hasNextPage"] = False
    elif fault == "changed_total":
        conn["totalCount"] += 1
    elif fault == "empty_page":
        conn["nodes"].clear()
    else:
        del conn["nodes"][0]["state"]
    monkeypatch.setattr(_gh, "_run_gh", lambda args: json.dumps(pages.pop(0)))
    with pytest.raises(_gh.GhError):
        RealGhClient().list_sub_issues(REPO, 1189)


@pytest.mark.parametrize("fault", ["absent_key", "pr", "partial", "denied", "invalid_json", "self"])
def test_graphql_parent_requires_an_explicit_answer(
    monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    page = _native_page(1189)
    if fault == "absent_key":
        del page["data"]["repository"]["issue"]["parent"]
    elif fault == "pr":
        page["data"]["repository"]["issue"] = None
    elif fault == "self":
        page["data"]["repository"]["issue"]["parent"] = _native_page(1191)["data"]["repository"][
            "issue"
        ]["parent"]
    elif fault == "partial":
        page["errors"] = [forbidden([]).stderr]

    def run(args: list[str]) -> str:
        if fault == "denied":
            raise forbidden(args)
        return json.dumps(page)[:-1] if fault == "invalid_json" else json.dumps(page)

    monkeypatch.setattr(_gh, "_run_gh", run)
    with pytest.raises(_gh.GhError):
        RealGhClient().parent_issue(REPO, 1189)


def test_graphql_attach_uses_node_ids_and_never_replaces(monkeypatch: pytest.MonkeyPatch) -> None:
    parent, child = _native_page(1189), _native_page(1191)
    child_node = child["data"]["repository"]["issue"]
    calls: list[list[str]] = []

    def run(args: list[str]) -> str:
        assert args[:2] == ["api", "graphql"]
        if any("addSubIssue" in arg for arg in args):
            calls.append(args)
            raise forbidden(args)  # No successful write was captured.
        return json.dumps(child if "number=1191" in args else parent)

    monkeypatch.setattr(_gh, "_run_gh", run)
    client = RealGhClient()
    target, member = QualifiedIssue(REPO, 1189), QualifiedIssue(REPO, 1191)
    client.attach_sub_issue(target, member)  # already linked
    child_node["parent"]["repository"]["nameWithOwner"] = "elsewhere/split"
    with pytest.raises(_gh.GhError, match="elsewhere/split"):
        client.attach_sub_issue(target, member)
    assert not calls
    child_node["parent"] = None
    with pytest.raises(_gh.GhError, match="403"):
        client.attach_sub_issue(target, member)
    (args,) = calls
    assert f"parent={parent['data']['repository']['issue']['id']}" in args
    assert f"child={child_node['id']}" in args
    query = "".join(next(a for a in args if a.startswith("query=")).split())
    assert "issueId:$parent" in query and "subIssueId:$child" in query
    assert "replaceParent:false" in query


@pytest.mark.parametrize("adapter", [RealGlabClient, RealTeaClient])
def test_native_relationships_explicitly_unsupported(
    adapter: type[RealGlabClient | RealTeaClient],
) -> None:
    client = adapter()
    for op, args in (
        ("read_issue_children", (REPO, 1189)),
        ("list_sub_issues", (REPO, 1189)),
        ("parent_issue", (REPO, 1191)),
        ("attach_sub_issue", (QualifiedIssue(REPO, 1189), QualifiedIssue(REPO, 1191))),
    ):
        assert declares_unsupported(client, op)
        with pytest.raises(UnsupportedForgeOperation) as exc:
            getattr(client, op)(*args)
        assert exc.value.op == op and exc.value.backend == client.backend


def _fake_run_gh_factory(returns: dict[tuple[str, ...], str]):
    """Build a `_run_gh` stand-in that dispatches by argv prefix."""

    def _run(args: list[str]) -> str:
        for prefix, value in returns.items():
            if tuple(args[: len(prefix)]) == prefix:
                return value
        raise AssertionError(f"unexpected gh call: {args}")

    return _run


class TestListLinkedPrs:
    def test_coerces_merged_state_to_closed(self, monkeypatch):
        """GraphQL returns state=MERGED; observe contract demands OPEN/CLOSED.
        The `merged` boolean preserves the distinction."""
        graphql_response = {
            "data": {
                "repository": {
                    "issue": {
                        "closedByPullRequestsReferences": {
                            "nodes": [
                                {
                                    "url": "https://github.com/x/y/pull/1",
                                    "state": "MERGED",
                                    "merged": True,
                                    "isDraft": False,
                                    "statusCheckRollup": {"state": "SUCCESS"},
                                }
                            ]
                        }
                    }
                }
            }
        }
        monkeypatch.setattr(
            _gh,
            "_run_gh",
            _fake_run_gh_factory({("api", "graphql"): json.dumps(graphql_response)}),
        )
        prs = RealGhClient().list_linked_prs("derio-net/x", 42)
        assert len(prs) == 1
        assert prs[0]["state"] == "CLOSED"  # coerced from MERGED
        assert prs[0]["merged"] is True
        assert prs[0]["ci"] == "PASS"

    def test_passes_through_open_state(self, monkeypatch):
        graphql_response = {
            "data": {
                "repository": {
                    "issue": {
                        "closedByPullRequestsReferences": {
                            "nodes": [
                                {
                                    "url": "https://github.com/x/y/pull/2",
                                    "state": "OPEN",
                                    "merged": False,
                                    "isDraft": True,
                                    "statusCheckRollup": {"state": "PENDING"},
                                }
                            ]
                        }
                    }
                }
            }
        }
        monkeypatch.setattr(
            _gh,
            "_run_gh",
            _fake_run_gh_factory({("api", "graphql"): json.dumps(graphql_response)}),
        )
        prs = RealGhClient().list_linked_prs("derio-net/x", 42)
        assert prs[0]["state"] == "OPEN"
        assert prs[0]["draft"] is True
        assert prs[0]["ci"] == "PENDING"

    def test_returns_empty_on_gh_error(self, monkeypatch):
        """Soft-fail: an unreachable PR query shouldn't blow up `fr apply`."""

        def _raise(args):
            raise _gh.GhError("transient failure")

        monkeypatch.setattr(_gh, "_run_gh", _raise)
        assert RealGhClient().list_linked_prs("derio-net/x", 42) == []


class TestCoerceCIState:
    @pytest.mark.parametrize(
        ("rollup", "expected"),
        [
            ("SUCCESS", "PASS"),
            ("FAILURE", "FAIL"),
            ("ERROR", "FAIL"),
            ("TIMED_OUT", "FAIL"),
            ("CANCELLED", "FAIL"),
            ("ACTION_REQUIRED", "FAIL"),
            ("PENDING", "PENDING"),
            ("EXPECTED", "PENDING"),
            ("QUEUED", "PENDING"),
            ("IN_PROGRESS", "PENDING"),
            ("", "NONE"),
            ("UNKNOWN_NEW_STATE", "NONE"),
        ],
    )
    def test_mapping(self, rollup, expected):
        assert _coerce_ci_state(rollup) == expected


class TestViewIssue:
    def test_coerces_label_and_assignee_dicts_to_names(self, monkeypatch):
        """gh returns labels/assignees as `[{name|login: ..., ...}]`;
        observe contract is plain string lists."""
        gh_response = {
            "state": "OPEN",
            "labels": [{"name": "fr:ready", "color": "0E8AE6"}, {"name": "phase:1"}],
            "assignees": [{"login": "alice"}],
            "body": "the body",
        }
        monkeypatch.setattr(
            _gh,
            "_run_gh",
            _fake_run_gh_factory({("issue", "view"): json.dumps(gh_response)}),
        )
        info = RealGhClient().view_issue("derio-net/x", 42)
        assert info["state"] == "OPEN"
        assert info["labels"] == ["fr:ready", "phase:1"]
        assert info["assignees"] == ["alice"]
        assert info["body"] == "the body"

    def test_handles_missing_optional_fields(self, monkeypatch):
        gh_response = {"state": "CLOSED"}
        monkeypatch.setattr(
            _gh,
            "_run_gh",
            _fake_run_gh_factory({("issue", "view"): json.dumps(gh_response)}),
        )
        info = RealGhClient().view_issue("derio-net/x", 42)
        assert info["state"] == "CLOSED"
        assert info["labels"] == []
        assert info["assignees"] == []
        assert info["body"] == ""


class TestPrStatusByUrl:
    """gh accepts a bare PR URL directly (`gh pr view <url>`) — confirmed
    against real gh usage; the other two backends' adapters cannot do the
    same (see test_real_glabclient.py / test_real_teaclient.py)."""

    def test_open_non_draft(self, monkeypatch):
        monkeypatch.setattr(
            _gh,
            "_run_gh",
            _fake_run_gh_factory({("pr", "view"): json.dumps({"state": "OPEN", "isDraft": False})}),
        )
        result = RealGhClient().pr_status_by_url("https://github.com/o/r/pull/1")
        assert result == {"state": "OPEN", "draft": False}

    def test_merged(self, monkeypatch):
        monkeypatch.setattr(
            _gh,
            "_run_gh",
            _fake_run_gh_factory(
                {("pr", "view"): json.dumps({"state": "MERGED", "isDraft": False})}
            ),
        )
        result = RealGhClient().pr_status_by_url("https://github.com/o/r/pull/1")
        assert result == {"state": "MERGED", "draft": False}

    def test_returns_none_on_error(self, monkeypatch):
        def _raise(args):
            raise _gh.GhError("not found")

        monkeypatch.setattr(_gh, "_run_gh", _raise)
        assert RealGhClient().pr_status_by_url("https://github.com/o/r/pull/999") is None


class TestIssueComments:
    """Comment ids and comment edits (spec 2026-10-06-triage-claims §3.C, R12)."""

    def test_list_issue_comments_parses_the_id_from_the_url(self, monkeypatch):
        nodes = [
            {
                "author": {"__typename": "User", "login": "a"},
                "body": "x",
                "createdAt": "2026-10-06T10:00:00Z",
                "url": "https://github.com/o/r/issues/7#issuecomment-123",
            },
            {"author": {"login": "b"}, "body": "y", "createdAt": "2026-10-06T11:00:00Z"},
            {
                "author": {"login": "c"},
                "body": "z",
                "createdAt": "2026-10-06T12:00:00Z",
                "url": "https://github.com/o/r/issues/7",
            },
        ]
        page = {"nodes": nodes, "pageInfo": {"hasNextPage": False, "endCursor": None}}
        raw = {"data": {"repository": {"issueOrPullRequest": {"comments": page}}}}
        monkeypatch.setattr(
            _gh, "_run_gh", _fake_run_gh_factory({("api", "graphql"): json.dumps(raw)})
        )
        got = RealGhClient().list_issue_comments("o/r", 7)
        assert [c["id"] for c in got] == [123, None, None]
        assert got[0] == {
            "association": "",
            "author": "a",
            "body": "x",
            "created_at": "2026-10-06T10:00:00Z",
            "id": 123,
            "is_bot": False,
        }

    def test_edit_issue_comment_patches_the_comment(self, monkeypatch):
        calls: list[list[str]] = []

        def _run(args: list[str]) -> str:
            calls.append(list(args))
            return "{}"

        monkeypatch.setattr(_gh, "_run_gh", _run)
        RealGhClient().edit_issue_comment("o/r", 123, "new body")
        assert calls == [
            ["api", "-X", "PATCH", "repos/o/r/issues/comments/123", "-f", "body=new body"]
        ]


# ----------------------------------------- batch adopt's PR supersede (spec 2026-10-06 §C)

_GH_FIXTURES = __import__("pathlib").Path(__file__).resolve().parent.parent / "fixtures" / "gh"
_ADOPT_REPO = "derio-net/super-fr"


class _Recorder:
    """`_run_gh` stand-in answering from the live captures in tests/fixtures/gh."""

    def __init__(self) -> None:
        self.calls: list[list[str]] = []

    def __call__(self, args: list[str]) -> str:
        self.calls.append(list(args))
        if args[:2] == ["pr", "create"]:
            return (_GH_FIXTURES / "pr-create-draft.stdout").read_text()
        if args[:2] == ["pr", "view"]:
            return (_GH_FIXTURES / "pr-view-adopt.json").read_text()
        return ""  # `pr close` and `api -X DELETE` print nothing on stdout (captured)


@pytest.fixture
def recorder(monkeypatch: pytest.MonkeyPatch) -> _Recorder:
    fake = _Recorder()
    monkeypatch.setattr(_gh, "_run_gh", fake)
    return fake


def _flag(call: list[str], flag: str) -> str:
    return call[call.index(flag) + 1]


class TestAdoptPrOperations:
    @pytest.mark.parametrize("draft", [True, False])
    def test_create_pr_issues_gh_pr_create_and_parses_number_and_url(
        self, recorder: _Recorder, draft: bool
    ) -> None:
        got = RealGhClient().create_pr(
            _ADOPT_REPO, head="feat/batch-x", base="main", title="T", body="B", draft=draft
        )
        assert got == {"number": 1044, "url": "https://github.com/derio-net/super-fr/pull/1044"}
        (call,) = recorder.calls
        assert call[:4] == ["pr", "create", "--repo", _ADOPT_REPO]
        assert (_flag(call, "--head"), _flag(call, "--base")) == ("feat/batch-x", "main")
        assert (_flag(call, "--title"), _flag(call, "--body")) == ("T", "B")
        assert ("--draft" in call) is draft

    def test_pr_create_still_opens_a_ready_pr_and_returns_its_number(
        self, recorder: _Recorder
    ) -> None:
        got = RealGhClient().pr_create(_ADOPT_REPO, head="h", base="main", title="t", body="b")
        assert got == 1044
        assert "--draft" not in recorder.calls[0]

    def test_close_pr_issues_gh_pr_close(self, recorder: _Recorder) -> None:
        assert RealGhClient().close_pr(_ADOPT_REPO, 1044) is None
        assert recorder.calls == [["pr", "close", "1044", "--repo", _ADOPT_REPO]]

    def test_delete_branch_deletes_the_ref_through_the_api(self, recorder: _Recorder) -> None:
        assert RealGhClient().delete_branch(_ADOPT_REPO, "feat/hand-started") is None
        assert recorder.calls == [
            [
                "api",
                "-X",
                "DELETE",
                f"repos/{_ADOPT_REPO}/git/refs/heads/feat/hand-started",
            ]
        ]

    def test_pr_view_carries_title_and_body(self, recorder: _Recorder) -> None:
        got = RealGhClient().pr_view(_ADOPT_REPO, 1044)
        assert got["title"] == "scratch: fr batch adopt capture (closed immediately)"
        assert got["body"].startswith("Live capture of `gh pr create --draft`")
        assert got["draft"] is True and got["base_ref"] == "main"
        fields = _flag(recorder.calls[0], "--json").split(",")
        assert {"title", "body"} <= set(fields)


class TestRateLimit:
    def test_it_is_gh_api_rate_limit_and_returns_the_parsed_answer(self, monkeypatch):
        captured = (Path(__file__).parent.parent / "fixtures" / "rate_limit.json").read_text()
        seen: list[list[str]] = []

        def run(args: list[str]) -> str:
            seen.append(args)
            return captured

        monkeypatch.setattr(_gh, "_run_gh", run)
        assert RealGhClient().rate_limit() == json.loads(captured)
        assert seen == [["api", "rate_limit"]]


# `gh api -i` answering a conditional request with 304: gh exits 1 and prints the status
# line first (captured live 2026-10-12, spec 2026-10-12-quota-pacing Background).
_NOT_MODIFIED = 'HTTP/2.0 304 Not Modified\nEtag: W/"abc"\nX-Github-Request-Id: X\n'
_OK = 'HTTP/2.0 200 OK\nContent-Type: application/json\nETag: W/"abc"\n\n[{"number": 1}]'


class TestProbe:
    def _run(self, monkeypatch, answer):
        seen: list[list[str]] = []

        def run(args: list[str]) -> str:
            seen.append(args)
            if isinstance(answer, Exception):
                raise answer
            return answer

        monkeypatch.setattr(_gh, "_run_gh", run)
        return seen

    def test_a_304_is_unchanged_and_keeps_the_sent_etag(self, monkeypatch):
        seen = self._run(
            monkeypatch, _gh.GhError("gh: HTTP 304", stdout=_NOT_MODIFIED, returncode=1)
        )
        assert RealGhClient().probe("repos/o/r/issues", 'W/"abc"') == (False, 'W/"abc"')
        assert seen == [["api", "-i", "-H", 'If-None-Match: W/"abc"', "repos/o/r/issues"]]

    def test_a_304_on_stderr_is_unchanged_too(self, monkeypatch):
        self._run(monkeypatch, _gh.GhError("x", stderr=_NOT_MODIFIED, returncode=1))
        assert RealGhClient().probe("p", 'W/"abc"') == (False, 'W/"abc"')

    def test_a_200_is_changed_with_its_new_etag(self, monkeypatch):
        seen = self._run(monkeypatch, _OK)
        assert RealGhClient().probe("p", 'W/"old"') == (True, 'W/"abc"')
        assert seen[0][-1] == "p"

    def test_no_etag_sends_no_if_none_match(self, monkeypatch):
        seen = self._run(monkeypatch, _OK)
        assert RealGhClient().probe("p", None) == (True, 'W/"abc"')
        assert seen == [["api", "-i", "p"]]

    def test_any_other_error_is_changed_with_no_etag(self, monkeypatch):
        self._run(monkeypatch, _gh.GhError("HTTP 500", stdout="HTTP/2.0 500 Oops\n", returncode=1))
        assert RealGhClient().probe("p", 'W/"abc"') == (True, None)

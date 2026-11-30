"""Both GitHub comment adapters report whether a comment's author is a bot (spec
2026-11-30-forge-text-redaction R4, §C).

The fixtures are captures from the public derio-net/super-fr issue #1758, taken once on
2026-11-30: `tests/fixtures/github_rest/issue_1758_comments.json` is
`gh api repos/derio-net/super-fr/issues/1758/comments`, and
`tests/fixtures/gh/issue_1758_comments_graphql.json` is `gh api graphql` with the query
`real_ghclient` runs. No network is touched: `_gh._run_gh` is monkeypatched."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

import pytest
from fr import gh as _gh
from fr.real_ghclient import RealGhClient
from fr.real_ghrestclient import _comment_record

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
REST = json.loads((FIXTURES / "github_rest" / "issue_1758_comments.json").read_text("utf-8"))
GRAPHQL = json.loads((FIXTURES / "gh" / "issue_1758_comments_graphql.json").read_text("utf-8"))
REPO = "derio-net/super-fr"


def _bot_rest() -> dict[str, Any]:
    """The first captured REST comment with ONLY `user.type` set to `Bot` and `user.login`
    to `fr-bot[bot]` (edited: no bot commented on the captured issue)."""
    c = copy.deepcopy(REST[0])
    c["user"]["type"] = "Bot"
    c["user"]["login"] = "fr-bot[bot]"
    return c


def test_the_rest_record_reads_is_bot_from_user_type() -> None:
    assert [_comment_record(c)["is_bot"] for c in REST] == [False, False]
    bot = _comment_record(_bot_rest())
    assert bot["is_bot"] is True and bot["author"] == "fr-bot[bot]"


def _connection(payload: dict[str, Any]) -> dict[str, Any]:
    return payload["data"]["repository"]["issueOrPullRequest"]["comments"]


def _pages() -> list[dict[str, Any]]:
    """The captured GraphQL payload split into two pages, one node each: the first page
    says `hasNextPage: true` with the captured `endCursor`, the last page is as captured.
    Only the node lists and the first page's `hasNextPage` are edited."""
    first, last = copy.deepcopy(GRAPHQL), copy.deepcopy(GRAPHQL)
    nodes = _connection(GRAPHQL)["nodes"]
    _connection(first)["nodes"] = nodes[:1]
    _connection(first)["pageInfo"]["hasNextPage"] = True
    _connection(last)["nodes"] = nodes[1:]
    return [first, last]


class _Gh:
    def __init__(self, pages: list[dict[str, Any]]) -> None:
        self.pages = list(pages)
        self.calls: list[list[str]] = []

    def __call__(self, args: list[str], *rest: Any, **kw: Any) -> str:
        self.calls.append(list(args))
        return json.dumps(self.pages.pop(0))


def _read(monkeypatch: pytest.MonkeyPatch, pages: list[dict[str, Any]], number: int = 1758):
    fake = _Gh(pages)
    monkeypatch.setattr(_gh, "_run_gh", fake)
    return RealGhClient().list_issue_comments(REPO, number), fake


def test_graphql_pages_by_end_cursor_until_no_next_page(monkeypatch: pytest.MonkeyPatch) -> None:
    got, fake = _read(monkeypatch, _pages())
    assert len(got) == 2 and len(fake.calls) == 2
    first, second = fake.calls
    assert first[:2] == ["api", "graphql"]
    assert "owner=derio-net" in first and "name=super-fr" in first and "number=1758" in first
    assert not any(a.startswith("cursor=") for a in first)
    cursor = _connection(GRAPHQL)["pageInfo"]["endCursor"]
    assert f"cursor={cursor}" in second


def test_graphql_keeps_every_field_the_rest_record_has(monkeypatch: pytest.MonkeyPatch) -> None:
    """The fields a canonical comment reads stay what they were: the GraphQL and REST
    records of one capture agree on all of them."""
    got, _ = _read(monkeypatch, [GRAPHQL])
    rest = [_comment_record(c) for c in REST]
    assert got == rest
    assert set(got[0]) == {"association", "author", "body", "created_at", "id", "is_bot"}
    assert got[0]["association"] == "MEMBER" and got[0]["id"] == 7248197692


@pytest.mark.parametrize(
    ("typename", "is_bot"), [("Bot", True), ("User", False), ("Organization", False)]
)
def test_graphql_reads_is_bot_from_the_author_typename(
    monkeypatch: pytest.MonkeyPatch, typename: str, is_bot: bool
) -> None:
    """The captured payload with ONLY the first node's `author.__typename` edited (and
    `author.login` set to `fr-bot` for the Bot case)."""
    payload = copy.deepcopy(GRAPHQL)
    node = _connection(payload)["nodes"][0]
    node["author"]["__typename"] = typename
    if typename == "Bot":
        node["author"]["login"] = "fr-bot"
    got, _ = _read(monkeypatch, [payload])
    assert got[0]["is_bot"] is is_bot


def test_graphql_reads_a_deleted_author_as_unknown(monkeypatch: pytest.MonkeyPatch) -> None:
    """The captured payload with ONLY the first node's `author` set to null (a deleted
    account)."""
    payload = copy.deepcopy(GRAPHQL)
    _connection(payload)["nodes"][0]["author"] = None
    got, _ = _read(monkeypatch, [payload])
    assert got[0]["is_bot"] is None and got[0]["author"] == ""


def test_graphql_reads_a_pull_request_through_issue_or_pull_request(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The query asks `issueOrPullRequest`, so a PR number reads the same way; the payload
    shape is the captured one (a PR's comments connection has the same nodes)."""
    got, fake = _read(monkeypatch, [GRAPHQL], number=1807)
    query = next(a for a in fake.calls[0] if a.startswith("query="))
    assert "issueOrPullRequest" in query and "... on PullRequest" in query
    assert "... on Issue" in query and "number=1807" in fake.calls[0]
    assert len(got) == 2


def _empty(has_next: bool, cursor: str | None) -> dict[str, Any]:
    return {
        "data": {
            "repository": {
                "issueOrPullRequest": {
                    "comments": {
                        "pageInfo": {"hasNextPage": has_next, "endCursor": cursor},
                        "nodes": [],
                    }
                }
            }
        }
    }


def test_graphql_reads_an_issue_with_no_comments_in_one_call(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    got, fake = _read(monkeypatch, [_empty(False, None)])
    assert got == []
    assert len(fake.calls) == 1


def test_graphql_sends_owner_and_name_as_strings(monkeypatch: pytest.MonkeyPatch) -> None:
    _, fake = _read(monkeypatch, [_empty(False, None)])
    args = fake.calls[0]
    assert args[args.index("owner=derio-net") - 1] == "-f"
    assert args[args.index("name=super-fr") - 1] == "-f"
    assert args[args.index("number=1758") - 1] == "-F"


def test_graphql_refuses_a_next_page_without_a_cursor(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(_gh.GhError, match="next page but no cursor"):
        _read(monkeypatch, [_empty(True, None)])


def test_graphql_failure_raises_gh_error(monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(args: list[str], *rest: Any, **kw: Any) -> str:
        raise _gh.GhError("gh: Could not resolve to an issue or pull request", returncode=1)

    monkeypatch.setattr(_gh, "_run_gh", boom)
    with pytest.raises(_gh.GhError):
        RealGhClient().list_issue_comments(REPO, 999999)


def test_graphql_reads_an_unknown_author_typename_as_unknown(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """l-tests-r2: a type fr does not name is neither bot nor user, so a listed `x[bot]`
    never matches it."""
    payload = copy.deepcopy(GRAPHQL)
    _connection(payload)["nodes"][0]["author"]["__typename"] = "Mannequin"
    got, _ = _read(monkeypatch, [payload])
    assert got[0]["is_bot"] is None


@pytest.mark.parametrize(
    ("user", "is_bot"),
    [
        (None, None),
        ({"login": "x", "type": "Mannequin"}, None),
        ({"login": "x"}, None),
        ({"login": "x", "type": "Organization"}, False),
    ],
)
def test_the_rest_record_with_no_user_or_an_unknown_type(user: Any, is_bot: bool | None) -> None:
    raw = copy.deepcopy(REST[0])
    raw["user"] = user
    assert _comment_record(raw)["is_bot"] is is_bot

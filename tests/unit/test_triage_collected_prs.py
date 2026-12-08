"""`Facts.collected_prs` and `Facts.find_pr` (spec 2026-12-01-restart-fresh-sessions R10)."""

from __future__ import annotations

from fr.triage.model import Facts, Issue, PullRequest, Truncation

REPO = "o/r"


def _pr(number: int, *, repo: str = REPO, state: str = "OPEN", title: str = "t") -> PullRequest:
    return PullRequest(
        repo=repo, number=number, title=title, state=state, is_draft=False,  # type: ignore[arg-type]
        url=f"https://example.com/{repo}/pull/{number}",
    )  # fmt: skip


def _facts(**lists: list[PullRequest]) -> Facts:
    issue_prs = lists.pop("issue_prs", [])
    return Facts(
        schema=3, scope="o--r", kind="repo", collected_at="2026-12-01T00:00:00+00:00",
        repos=[REPO],
        issues=[Issue(repo=REPO, number=1, title="i", state="open", url="https://example.com/i",
                      author_association="OWNER", prs=issue_prs)],
        **lists,
    )  # fmt: skip


def test_collected_prs_lists_every_collected_list_in_order() -> None:
    facts = _facts(
        prs=[_pr(1)], issue_prs=[_pr(2, state="MERGED")], batch_prs=[_pr(3, state="CLOSED")],
        judged_prs=[_pr(4)], gated_prs=[_pr(5, state="MERGED")],
    )  # fmt: skip

    assert [p.number for p in facts.collected_prs()] == [1, 2, 3, 4, 5]


def test_a_pr_in_two_lists_appears_once_and_the_first_copy_wins() -> None:
    facts = _facts(prs=[_pr(1, title="top")], issue_prs=[_pr(1, title="issue")],
                   batch_prs=[_pr(1, title="batch")])  # fmt: skip

    (only,) = facts.collected_prs()
    assert only.title == "top"


def test_the_repo_filter_is_case_blind() -> None:
    facts = _facts(prs=[_pr(1), _pr(2, repo="x/y")])

    assert [p.number for p in facts.collected_prs("O/R")] == [1]
    assert [p.number for p in facts.collected_prs("x/Y")] == [2]


def test_closed_and_merged_prs_are_returned() -> None:
    facts = _facts(issue_prs=[_pr(1, state="CLOSED"), _pr(2, state="MERGED")])

    assert {p.state for p in facts.collected_prs()} == {"CLOSED", "MERGED"}


def test_find_pr_reads_every_list_and_misses_cleanly() -> None:
    facts = _facts(issue_prs=[_pr(7, state="MERGED")], gated_prs=[_pr(8, state="MERGED")])

    found = facts.find_pr(REPO, 7)
    assert found is not None and found.number == 7
    assert facts.find_pr("O/R", 8) is not None
    assert facts.find_pr(REPO, 99) is None
    assert facts.find_pr("x/y", 7) is None


def test_the_prs_truncation_names_the_all_state_history() -> None:
    text = Truncation(source="prs", target=REPO, limit=200).describe(REPO)

    assert "open and closed" in text and "200" in text
    assert "open PRs are listed separately" in text
    assert "--pr-limit" in text
    other = Truncation(source="issues", target=REPO, limit=200).describe(REPO)
    assert other == (
        "the issue list for o/r returned exactly its limit (200), so it may be cut short; "
        "no flag raises this limit"
    )
    gated = Truncation(source="gated-prs", target=REPO, limit=200).describe(REPO)
    assert "gate-labelled merged PR list" in gated and "raise it with --pr-limit" in gated

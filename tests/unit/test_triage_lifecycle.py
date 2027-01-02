"""What the merged work of an issue proves, the stage of each workstream and the main stage of
each initiative (spec 2027-01-batch-roadmap-lifecycle R1-R3, R6-R8): `fr.triage.lifecycle`."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from fr.triage.lifecycle import MergedWork, merged_work
from fr.triage.model import (
    Batch,
    DispatchEvent,
    Facts,
    GatedUnread,
    Issue,
    PullRequest,
    Truncation,
)

REPO = "team/product"
AT = "2027-01-01T10:00:00+00:00"
VIEWER = "operator"


def _pr(
    n: int,
    labels: list[str] | None = None,
    counted: list[str] | None = None,
    *,
    state: str = "MERGED",
    draft: bool = False,
    head: str = "",
    repo: str = REPO,
) -> PullRequest:
    return PullRequest(
        repo=repo, number=n, title=f"PR {n}", state=state, is_draft=draft,
        url=f"https://github.com/{repo}/pull/{n}", head_ref=head, labels=labels,
        passes_counted=counted, author=VIEWER, cross_repo=False,
        created_at="2026-12-20T10:00:00Z",
    )  # fmt: skip


def _issue(
    n: int, state: str = "closed", prs: tuple[PullRequest, ...] = (), labels: tuple[str, ...] = ()
) -> Issue:
    return Issue(
        repo=REPO, number=n, title=f"Work {n}", state=state, labels=list(labels),
        url=f"https://github.com/{REPO}/issues/{n}", prs=list(prs),
    )  # fmt: skip


def _facts(
    *issues: Issue,
    gated: tuple[PullRequest, ...] = (),
    passed: tuple[PullRequest, ...] = (),
    batch_prs: tuple[PullRequest, ...] = (),
    unread: tuple[str, ...] = (),
    cut: tuple[str, ...] = (),
    truncated: tuple[str, ...] = (),
    schema: int = 29,
) -> Facts:
    return Facts(
        schema=schema, scope=REPO, kind="repo", collected_at=AT, repos=[REPO],
        issues=list(issues), gated_prs=list(gated), passed_prs=list(passed),
        batch_prs=list(batch_prs), viewer=VIEWER,
        gated_unread=[GatedUnread(repo=r, why="HTTP 502") for r in unread],
        passed_cut={r: "2026-12-01T00:00:00Z" for r in cut},
        warnings=[Truncation(source="gated-prs", target=r, limit=200) for r in truncated],
    )  # fmt: skip


def _batch(bid: str, *ids: str) -> Batch:
    start = datetime(2026, 12, 19, tzinfo=UTC)
    return Batch(
        id=bid, title=bid, ids=list(ids),
        events=[DispatchEvent(kind="dispatch", at=start, runner="r", handle="h",
                              branch=f"feat/batch-{bid}")],
    )  # fmt: skip


def _work(issue: Issue, facts: Facts | None = None, batches: tuple[Batch, ...] = ()) -> MergedWork:
    return merged_work(issue, facts or _facts(issue), batches)


# ------------------------------------------------------------- merged_work (R2, R8)


def test_an_issue_with_no_merged_pull_request_has_none() -> None:
    closed_pr = _pr(5, [], state="CLOSED")
    assert _work(_issue(1)).kind == "none"
    assert _work(_issue(1, prs=(closed_pr,))).kind == "none"


@pytest.mark.parametrize(
    ("labels", "counted", "kind", "gates"),
    [
        (["gate:tester"], None, "owed", ("gate:tester",)),
        (["gate:devops"], None, "owed", ("gate:ops-post",)),
        (["gate:ops-post@Prod"], None, "owed", ("gate:ops-post@Prod",)),
        (["gate:tester-passed"], ["gate:tester-passed"], "passed", ()),
        (["gate:tester-passed"], [], "owed", ("gate:tester",)),
        (["gate:tester", "gate:tester-passed"], ["gate:tester-passed"], "passed", ()),
        (["gate:tester", "gate:ops-post-passed"], ["gate:ops-post-passed"], "owed",
         ("gate:tester",)),
        (["ci:run", "verification:candidate"], None, "unasked", ()),
        ([], None, "unasked", ()),
    ],
    ids=["held", "old-name", "malformed-hold", "pass-counts", "pass-not-counted",
         "hold-and-its-pass", "hold-beside-another-pass", "no-gate-label", "no-label"],
)  # fmt: skip
def test_the_gate_labels_of_a_merged_pull_request(
    labels: list[str], counted: list[str] | None, kind: str, gates: tuple[str, ...]
) -> None:
    work = _work(_issue(1, prs=(_pr(5, labels, counted),)))
    assert (work.kind, work.gates) == (kind, gates)
    if kind == "owed":
        assert [(p.number, g) for p, g in work.held] == [(5, gates)]


# Captured from the live scope's facts on 2027-01-02 (the gate-labelled and pass-labelled
# merged PRs, schema 29): each distinct label set with its counted passes. Redacted to the
# labels alone.
LIVE_LABEL_SETS: list[tuple[list[str], list[str] | None, str]] = [
    (["approved-fr", "ci:run", "gate:tester", "verification:candidate", "verification:live",
      "verification:none"], None, "owed"),
    (["approved-fr", "ci:run", "gate:tester-passed", "verification:candidate",
      "verification:live"], ["gate:tester-passed"], "passed"),
    (["ci:run", "fr-queue:postmerge-done", "fr-queue:release", "gate:devops-passed",
      "verification:candidate", "verification:live"], ["gate:devops-passed"], "passed"),
    (["ci:run", "gate:ops-post-passed", "verification:candidate", "verification:live",
      "verification:none"], ["gate:ops-post-passed"], "passed"),
    (["gate:devops"], None, "owed"),
    (["gate:devops-passed", "gate:tester-passed", "verification:candidate", "verification:live",
      "verification:none"], ["gate:devops-passed", "gate:tester-passed"], "passed"),
    (["gate:tester", "verification:candidate", "verification:live"], None, "owed"),
    (["gate:tester-passed", "verification:live", "verification:none"], ["gate:tester-passed"],
     "passed"),
    (["approved-fr", "verification:candidate", "verification:none", "ci:run"], None, "unasked"),
]  # fmt: skip


@pytest.mark.parametrize(("labels", "counted", "kind"), LIVE_LABEL_SETS)
def test_real_label_sets_read_as_the_live_scope_holds_them(
    labels: list[str], counted: list[str] | None, kind: str
) -> None:
    pr = _pr(5, labels, counted)
    listed = (pr,) if any(label.startswith("gate:") for label in labels) else ()
    issue = _issue(1, prs=(pr.model_copy(update={"labels": None, "passes_counted": None}),))
    assert merged_work(issue, _facts(issue, gated=listed), ()).kind == kind


@pytest.mark.parametrize(
    "case",
    ["pass-count-unread", "gated-list-unread", "gated-list-truncated", "pass-list-cut",
     "facts-below-27"],
)  # fmt: skip
def test_labels_that_cannot_be_told_are_not_recorded(case: str) -> None:
    if case == "pass-count-unread":
        issue = _issue(1, prs=(_pr(5, ["gate:tester-passed"], None),))
        facts = _facts(issue)
    else:
        issue = _issue(1, prs=(_pr(5, None),))
        facts = _facts(
            issue,
            unread=(REPO,) if case == "gated-list-unread" else (),
            truncated=(REPO,) if case == "gated-list-truncated" else (),
            cut=(REPO,) if case == "pass-list-cut" else (),
            schema=26 if case == "facts-below-27" else 29,
        )
    work = merged_work(issue, facts, ())
    assert work.kind == "unrecorded"
    assert [p.number for p in work.unread] == [5]


def test_labels_never_read_are_told_by_the_lists_of_gated_and_passed_pull_requests() -> None:
    issue = _issue(1, prs=(_pr(5, None),))
    assert merged_work(issue, _facts(issue), ()).kind == "unasked"
    gated = _pr(5, ["gate:tester"])
    assert merged_work(issue, _facts(issue, gated=(gated,)), ()).gates == ("gate:tester",)
    other = _facts(issue, unread=("other/repo",), truncated=("other/repo",), cut=("other/repo",))
    assert merged_work(issue, other, ()).kind == "unasked"


def test_of_two_merged_pull_requests_a_hold_wins_then_an_unread_one() -> None:
    held, unread, plain = _pr(5, ["gate:tester"]), _pr(6, ["gate:tester-passed"]), _pr(7, [])
    work = _work(_issue(1, prs=(held, unread)))
    assert (work.kind, work.gates) == ("owed", ("gate:tester",))
    assert [p.number for p in work.unread] == [6]
    assert _work(_issue(1, prs=(plain, unread))).kind == "unrecorded"
    passed = _pr(8, ["gate:tester-passed"], ["gate:tester-passed"])
    assert _work(_issue(1, prs=(plain, passed))).kind == "passed"
    assert [p.number for p in _work(_issue(1, prs=(plain, passed))).prs] == [7, 8]


def test_a_batch_pull_request_that_closes_no_issue_is_the_merged_work_of_each_it_lists() -> None:
    pr = _pr(40, ["gate:tester"], head="feat/batch-b1")
    issue = _issue(12)
    facts = _facts(issue, _issue(13), batch_prs=(pr,))
    work = merged_work(issue, facts, (_batch("b1", "product#12", "product#13"),))
    assert (work.kind, work.gates) == ("owed", ("gate:tester",))
    assert [p.number for p in work.prs] == [40]
    assert merged_work(issue, facts, (_batch("b2", "product#13"),)).kind == "none"
    linked = _issue(12, prs=(pr,))
    again = merged_work(linked, _facts(linked, batch_prs=(pr,)), (_batch("b1", "product#12"),))
    assert [p.number for p in again.prs] == [40], "one pull request, found twice, counts once"

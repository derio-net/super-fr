"""What the merged work of an issue proves, the stage of each workstream and the main stage of
each initiative (spec 2027-01-batch-roadmap-lifecycle R1-R3, R6-R8): `fr.triage.lifecycle`."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from fr.epic.links import charts_from
from fr.epic.speclink import SpecLink, UnreadSpec
from fr.issue_relations import QualifiedIssue
from fr.triage.charts import RepoCharts
from fr.triage.lifecycle import (
    STAGES,
    Lifecycle,
    MergedWork,
    Workstream,
    at,
    main_stage,
    merged_work,
    workstreams,
)
from fr.triage.model import (
    Batch,
    CursorPosition,
    DispatchEvent,
    Facts,
    GatedUnread,
    Issue,
    Judgements,
    PullRequest,
    Truncation,
)
from fr.triage.roadmap import initiatives

from tests.unit.test_triage_roadmap import _chart, _index, _native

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


@pytest.mark.parametrize("repo", ["team/elsewhere", "Team/Elsewhere"])
def test_labels_never_read_of_a_pull_request_outside_the_scope_are_not_recorded(repo: str) -> None:
    """p1-r3: no gate-labelled list was read for a repo outside the scope, so its absence from
    them proves nothing; beside a counted pass the issue is still not Verified."""
    outside = _pr(5, None, repo=repo)
    passed = _pr(6, ["gate:tester-passed"], ["gate:tester-passed"])
    assert _work(_issue(1, prs=(outside,))).kind == "unrecorded"
    assert _work(_issue(1, prs=(outside, passed))).kind == "unrecorded"
    inside = _pr(5, None, repo=REPO.upper())
    assert _work(_issue(1, prs=(inside,))).kind == "unasked", "a scope repo in other case"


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


@pytest.mark.parametrize(
    ("labels", "counted", "kind"),
    [(["gate:tester"], None, "owed"), (["gate:tester-passed"], ["gate:tester-passed"],
      "unrecorded"), ([], None, "unrecorded"), (None, None, "none")],
    ids=["held", "passed", "no-gate", "no-batch-pr"],
)  # fmt: skip
def test_a_closed_issue_missing_from_the_facts_has_its_linked_pull_requests_unread(
    labels: list[str] | None, counted: list[str] | None, kind: str
) -> None:
    """p1-r4: its linked pull requests were never read, so only its batch's pull request is
    known: a hold on it is owed, anything else not recorded, never Verified."""
    missing = QualifiedIssue(REPO, 12)
    prs = () if labels is None else (_pr(40, labels, counted, head="feat/batch-b1"),)
    work = merged_work(missing, _facts(_issue(13), batch_prs=prs), (_batch("b1", "product#12"),))
    assert (work.kind, work.linked) == (kind, False)


def test_a_closed_member_missing_from_the_facts_reads_closed_and_says_its_prs_were_not_read() -> (
    None
):
    facts = _facts(_issue(10, "closed")).model_copy(
        update={"other_parents": {f"{REPO}#10": _native("closed", {12: "closed"})}}
    )
    lc = _lifecycles(facts, _judged({"epic": "product#10"}))
    [w] = next(iter(lc.values())).workstreams
    assert w.stage == "closed"
    assert w.note == (
        "closed; its pull requests were not collected, so whether merged work of it exists "
        "is not known"
    )


# ----------------------------------------------------------- a stage per workstream (R1)


def _judged(*features: dict[str, Any], parked: tuple[int, ...] = ()) -> Judgements:
    return Judgements.model_validate({
        "schema": 23, "tiers": [{"n": 1, "title": "Now"}],
        "issues": {f"product#{n}": {"tier": 1, "kind": "parked", "detail": "later"}
                   for n in parked},
        "features": [{"rank": 1, "title": "G", **f} for f in features],
    })  # fmt: skip


def _lifecycles(
    facts: Facts, judged: Judgements, charts: dict[str, RepoCharts] | None = None
) -> dict[str, Lifecycle]:
    charts = charts or {}
    return workstreams(initiatives(facts, judged, charts), facts, charts)


def _group(*issues: Issue, parked: tuple[int, ...] = (), facts: Facts | None = None) -> Lifecycle:
    facts = facts or _facts(*issues)
    ids = [f"product#{i.number}" for i in issues]
    return _lifecycles(facts, _judged({"ids": ids}, parked=parked))["initiative-g"]


def _one(issue: Issue, facts: Facts | None = None) -> Workstream:
    [only] = _group(issue, facts=facts).workstreams
    return only


def _draft(cursor: str | None, read: str = "read") -> PullRequest:
    position = CursorPosition(run="r", step="deliver", kind=cursor) if cursor else None  # type: ignore[arg-type]
    pr = _pr(5, [], state="OPEN", draft=True)
    return pr.model_copy(update={"cursor": position, "cursor_read": read})


@pytest.mark.parametrize(
    ("labels", "prs", "stage", "merged"),
    [
        ((), (), "planned", None),
        (("blocked",), (), "planned", None),
        (("fr:in-progress",), (), "building", None),
        ((), (_draft(None),), "building", None),
        ((), (_draft("gate"),), "building", None),
        ((), (_draft("deliver-done"),), "in-review", None),
        ((), (_pr(5, [], state="OPEN"),), "in-review", None),
        ((), (_pr(5, ["gate:tester-passed"], ["gate:tester-passed"]),), "merged", "open"),
        (("fr:awaiting-live",), (), "merged", "walk"),
    ],
    ids=["backlog", "blocked", "dispatched", "draft", "draft-at-a-gate", "draft-delivered",
         "ready", "merged-issue-open", "awaiting-live"],
)  # fmt: skip
def test_the_stage_of_an_open_issue(
    labels: tuple[str, ...], prs: tuple[PullRequest, ...], stage: str, merged: str | None
) -> None:
    got = _one(_issue(1, "open", prs, labels))
    assert (got.stage, got.merged) == (stage, merged)


@pytest.mark.parametrize("labels", [(), ("fr:awaiting-live",)])
def test_an_open_issue_whose_merged_pull_request_holds_a_gate_names_it(
    labels: tuple[str, ...],
) -> None:
    """p1-r7."""
    got = _one(_issue(1, "open", (_pr(5, ["gate:tester"]),), labels))
    assert got.stage == "merged" and got.phase == "under-way"
    assert "gate:tester is still owed (#5)" in got.note


@pytest.mark.parametrize("read", ["unread", "no-clone"])
def test_a_draft_whose_cursor_was_not_read_is_building_and_says_delivery_was_not_read(
    read: str,
) -> None:
    got = _one(_issue(1, "open", (_draft(None, read),)))
    assert got.stage == "building" and "whether its run delivered was not read" in got.note


@pytest.mark.parametrize(
    ("prs", "stage", "merged", "said"),
    [
        ((), "closed", None, "no merged pull request of it is on record"),
        ((_pr(5, ["gate:tester"]),), "merged", "owed", "gate:tester"),
        ((_pr(5, ["gate:tester-passed"]),), "merged", "unrecorded", "not recorded"),
        ((_pr(5, ["gate:tester-passed"], ["gate:tester-passed"]),), "verified", None,
         "gate:tester passed"),
        ((_pr(5, ["ci:run"]),), "merged", "unasked", "no post-merge check was asked for"),
    ],
    ids=["none", "owed", "unrecorded", "passed", "unasked"],
)  # fmt: skip
def test_the_stage_of_a_closed_issue_is_what_its_merged_work_proves(
    prs: tuple[PullRequest, ...], stage: str, merged: str | None, said: str
) -> None:
    got = _one(_issue(1, "closed", prs))
    assert (got.stage, got.merged) == (stage, merged)
    assert said in got.note


def test_an_issue_whose_state_is_unknown_is_unknown_with_why() -> None:
    lc = _lifecycles(_facts(), _judged({"ids": ["product#9"]}))["initiative-g"]
    [got] = lc.workstreams
    assert got.stage == "unknown" and "not collected" in got.note


def _demo(
    rows: tuple[tuple[str, int | None], ...],
    *,
    closed: bool = False,
    specs: tuple[SpecLink, ...] = (),
    unread: tuple[UnreadSpec, ...] = (),
    reads: list[str] | None = None,
) -> dict[str, RepoCharts]:
    def read_specs() -> tuple[SpecLink, ...]:
        if reads is not None:
            reads.append("specs")
        return specs

    files = {"demo": ("epic:demo", _chart(None, rows))}
    read = charts_from(
        files, closed=lambda: {"demo"} if closed else set(), specs=read_specs,
        unread_specs=lambda: unread,
    )  # fmt: skip
    return {REPO: RepoCharts(read, "2026-12-30T09:00:00+00:00")}


def _sub(charts: dict[str, RepoCharts], facts: Facts | None = None) -> Workstream:
    facts = facts or _facts(_issue(11, "open"))
    lc = _lifecycles(facts, _judged({"chart": "product:demo"}), charts)
    return next(w for w in lc["initiative-product-demo"].workstreams if w.key == "S2")


ARCHIVED = SpecLink(Path("2026-12-01-second.md"), "demo", "S2", True)


@pytest.mark.parametrize(
    ("case", "stage", "said"),
    [
        ({}, "exploring", ""),
        ({"specs": (SpecLink(Path("live.md"), "demo", "S2", False),)}, "exploring", ""),
        ({"specs": (ARCHIVED,)}, "closed", "2026-12-01-second.md"),
        ({"closed": True}, "closed", "its chart is recorded closed"),
        ({"unread": (UnreadSpec("old.md", "bad YAML", True, Path("old.md")),)}, "unknown",
         "old.md (bad YAML)"),
    ],
    ids=["nothing-delivered", "a-live-spec", "archived-spec", "closed-chart", "specs-unread"],
)  # fmt: skip
def test_a_sub_feature_with_no_issue(case: dict[str, Any], stage: str, said: str) -> None:
    got = _sub(_demo((("S1", 11), ("S2", None)), **case))
    assert got.stage == stage and said in got.note and got.issue is None


@pytest.mark.parametrize(("specs", "stage"), [((), "exploring"), ((ARCHIVED,), "closed")])
def test_a_repo_named_with_capitals_finds_its_charts(
    specs: tuple[SpecLink, ...], stage: str
) -> None:
    """p1-r1: the charts are keyed by the repo's own spelling, the chart reference by its
    lower case; the lookup is case-blind."""
    upper = "Team/Product"
    facts = _facts(_issue(11, "open")).model_copy(
        update={"repos": [upper], "scope": upper, "issues": [
            _issue(11, "open").model_copy(update={"repo": upper})]}
    )  # fmt: skip
    charts = {upper: _demo((("S1", 11), ("S2", None)), specs=specs)[REPO]}
    assert _sub(charts, facts).stage == stage


def test_no_spec_is_read_for_a_scope_whose_sub_features_all_have_issues() -> None:
    reads: list[str] = []
    charts = _demo((("S1", 11), ("S2", 12)), reads=reads)
    _lifecycles(_facts(_issue(11, "open"), _issue(12, "closed")),
                _judged({"chart": "product:demo"}), charts)  # fmt: skip
    assert reads == []
    _sub(_demo((("S1", 11), ("S2", None)), reads=reads))
    assert reads == ["specs"], "read once, when a sub-feature with no issue needs them"


def test_a_sub_feature_of_a_chart_that_was_not_read_is_unknown() -> None:
    facts = Facts.model_validate({
        **_facts(_issue(10, "open"), _issue(11, "open")).model_dump(by_alias=True),
        "epics": {f"{REPO}#10": _index("demo", ("S1", 11), ("S2", None)).model_dump()},
        "other_parents": {f"{REPO}#10": _native("open", {11: "open"}).model_dump()},
    })  # fmt: skip
    lc = _lifecycles(facts, _judged({"epic": "product#10"}))
    [sub] = [w for w in next(iter(lc.values())).workstreams if w.key == "S2"]
    assert sub.stage == "unknown" and "not read" in sub.note


# ------------------------------------------------------------- the main stage (R3)


def _ws(stage: str, merged: str | None = None) -> Workstream:
    return at(f"k-{stage}-{merged}", None, stage, merged=merged)  # type: ignore[arg-type]


def _main(*streams: Workstream, complete: bool = True, closed: bool = False) -> str:
    return main_stage(streams, complete=complete, chart_closed=closed)[0]


@pytest.mark.parametrize(
    ("streams", "stage"),
    [
        ((("building",), ("unknown",)), "building"),
        ((("planned",), ("unknown",)), "planned"),
        ((("verified",), ("unknown",)), "unknown"),
        ((("in-review",), ("merged", "owed")), "in-review"),
        ((("verified",), ("merged", "owed")), "merged"),
        ((("planned",), ("merged", "walk")), "merged"),
        ((("exploring",), ("merged", "open")), "merged"),
        ((("verified",), ("merged", "unasked")), "merged"),
        ((("verified",), ("merged", "unrecorded"), ("closed",)), "merged"),
        ((("verified",), ("closed",)), "closed"),
        ((("verified",),), "verified"),
        ((("planned",), ("exploring",), ("verified",)), "exploring"),
        ((("planned",), ("verified",)), "planned"),
        (((("merged", "unasked"),) * 6) + ((("building",),) * 2) + ((("planned",),) * 4),
         "building"),
    ],
    ids=["unknown-beside-building", "unknown-beside-planned", "unknown-beside-finished",
         "least-advanced-under-way", "merged-gate-owed", "merged-awaiting-walk",
         "merged-issue-open", "merged-nothing-asked", "merged-not-recorded", "closed",
         "verified", "exploring-before-planned", "planned", "the-operator-s-example"],
)  # fmt: skip
def test_the_main_stage(streams: tuple[tuple[str, ...], ...], stage: str) -> None:
    assert _main(*(_ws(*s) for s in streams)) == stage


def test_the_main_stage_of_an_empty_or_partly_read_list() -> None:
    assert _main() == "exploring"
    assert _main(closed=True) == "closed"
    assert _main(complete=False) == "unknown"
    assert _main(_ws("verified"), complete=False) == "unknown"
    assert _main(_ws("building"), complete=False) == "building"


def test_the_breakdown_counts_each_stage_in_order_and_says_what_unknown_could_change() -> None:
    issues = [_issue(n, "closed", (_pr(n + 100, ["ci:run"]),)) for n in range(1, 7)]
    issues += [_issue(n, "open", labels=("fr:in-progress",)) for n in (7, 8)]
    issues += [_issue(n, "open") for n in (9, 10, 11, 12)]
    facts = _facts(*issues)
    ids = [f"product#{i.number}" for i in issues] + ["product#99"]
    lc = _lifecycles(facts, _judged({"ids": ids}))["initiative-g"]
    assert lc.stage == "building" and lc.phase == "under-way"
    assert lc.breakdown() == (("planned", 4), ("building", 2), ("merged", 6), ("unknown", 1))
    assert lc.unknown == 1
    assert [s.id for s in STAGES] == [
        "exploring", "planned", "building", "in-review", "merged", "verified", "closed", "unknown",
    ]  # fmt: skip


# -------------------------------------------------- nested, parked and shared (R6, R7)


def _nested(
    children: dict[int, dict[int, str]],
    *issues: Issue,
    reasons: tuple[int, ...] = (),
    parked: tuple[int, ...] = (),
) -> dict[str, Lifecycle]:
    """Open epics nesting each other, each ranked (parked by reason when in *reasons*), the
    issues in *parked* judged parked."""
    everything = {i.number: i for i in issues}
    for parent, kids in children.items():
        everything.setdefault(parent, _issue(parent, "open"))
        for n in kids:
            everything.setdefault(n, _issue(n, "open"))
    facts = Facts.model_validate({
        **_facts(*everything.values()).model_dump(by_alias=True),
        "issues": [
            i.model_copy(update={"native": _native("open", children[i.number])}).model_dump(
                by_alias=True) if i.number in children else i.model_dump(by_alias=True)
            for i in everything.values()
        ],
        "epics": {f"{REPO}#{p}": _index(f"e{p}").model_dump() for p in children},
    })  # fmt: skip
    entries = [{"epic": f"product#{p}", "title": f"E{p}"} for p in children]
    for entry, p in zip(entries, children, strict=True):
        if p in reasons:
            entry["parked"] = "later"
    judged = _judged(*entries, parked=parked)
    return _lifecycles(facts, judged)


def test_a_nested_epic_takes_the_main_stage_of_its_own_card_and_links_to_it() -> None:
    found = _nested({10: {20: "open", 11: "open"}, 20: {21: "open"}},
                    _issue(21, "open", labels=("fr:in-progress",)))  # fmt: skip
    inner = found["initiative-product-e20"]
    [nested] = [w for w in found["initiative-product-e10"].workstreams if w.key == "product#20"]
    assert inner.stage == "building"
    assert (nested.stage, nested.card) == ("building", "initiative-product-e20")
    assert found["initiative-product-e10"].stage == "building"


def test_a_chain_of_two_thousand_nested_epics_takes_the_innermost_stage() -> None:
    """p1-r6: nested cards are built in the order of the component walk, without recursion."""
    depth = 2000
    found = _nested({k: {k + 1: "open"} for k in range(1, depth + 1)},
                    _issue(depth + 1, "open", labels=("fr:in-progress",)))  # fmt: skip
    assert len(found) == depth
    assert {lc.stage for lc in found.values()} == {"building"}


@pytest.mark.parametrize(
    ("reasons", "parked", "mark"), [((20,), (), True), ((), (20,), False)],
    ids=["inner-parked-by-its-ranking", "inner-issue-judged-parked-for-tracking"],
)  # fmt: skip
def test_a_nested_epic_is_marked_parked_by_its_own_card_s_parking(
    reasons: tuple[int, ...], parked: tuple[int, ...], mark: bool
) -> None:
    """p1-r9."""
    found = _nested({10: {20: "open"}, 20: {21: "open"}}, reasons=reasons, parked=parked)
    [nested] = found["initiative-product-e10"].workstreams
    assert nested.parked is mark


def test_a_loop_of_nested_epics_is_unknown() -> None:
    found = _nested({10: {20: "open"}, 20: {10: "open"}})
    for anchor in ("initiative-product-e10", "initiative-product-e20"):
        [w] = found[anchor].workstreams
        assert w.stage == "unknown" and "loop" in w.note


def test_a_parked_workstream_keeps_its_stage() -> None:
    lc = _group(_issue(1, "open", labels=("fr:in-progress",)), parked=(1,))
    [w] = lc.workstreams
    assert (w.stage, w.parked) == ("building", True)


def test_an_issue_two_initiatives_share_is_a_workstream_of_both() -> None:
    facts = _facts(_issue(1, "open"), _issue(2, "closed"))
    judged = _judged({"ids": ["product#1", "product#2"], "title": "A"},
                     {"ids": ["product#1"], "title": "B", "rank": 2})  # fmt: skip
    found = _lifecycles(facts, judged)
    assert [w.key for w in found["initiative-a"].workstreams] == ["product#1", "product#2"]
    assert [w.key for w in found["initiative-b"].workstreams] == ["product#1"]

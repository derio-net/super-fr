"""One initiative per epic, chart or group (spec 2027-01-batch-roadmap-priority R2, R4, R5,
R10-R12, R14): `initiatives()` over facts, judgements and the charts that were read."""

from __future__ import annotations

import itertools
from typing import Any

import pytest
from fr.epic.links import Charts, charts_from
from fr.issue_relations import QualifiedIssue
from fr.triage.charts import RepoCharts
from fr.triage.model import (
    EpicIndex,
    EpicSubFeature,
    Facts,
    Issue,
    Judgements,
    NativeParent,
    PullRequest,
    Skipped,
    Unviewed,
)
from fr.triage.roadmap import Initiative, Named, initiatives
from fr.triage.views import next_up

from tests.unit.epic_helpers import EPIC

REPO = "team/product"
TWIN = "other/product"
AT = "2027-01-01T10:00:00+00:00"

Row = tuple[str, "int | str | None"]


def _issue(n: int, state: str = "open", repo: str = REPO, title: str | None = None) -> Issue:
    return Issue(
        repo=repo, number=n, title=f"Work {n}" if title is None else title, state=state,
        url=f"https://github.com/{repo}/issues/{n}",
    )  # fmt: skip


def _index(slug: str, *rows: Row) -> EpicIndex:
    return EpicIndex(
        slug=slug,
        sub_features=[
            EpicSubFeature(id=sid, issue=f"#{n}" if isinstance(n, int) else n, needs=[])
            for sid, n in rows
        ],
    )


def _native(state: str, children: dict[int, str], complete: bool = True) -> NativeParent:
    return NativeParent(
        state=state, complete=complete, children={f"{REPO}#{n}": s for n, s in children.items()}
    )  # fmt: skip


def _facts(
    *issues: Issue,
    parents: dict[int, NativeParent] | None = None,
    epics: dict[int, EpicIndex] | None = None,
    repos: tuple[str, ...] = (REPO,),
) -> Facts:
    """Facts whose parents are carried as `other_parents` unless the parent is an issue here."""
    here = {i.number: i for i in issues}
    own = {n: p for n, p in (parents or {}).items() if n in here}
    issues = tuple(i.model_copy(update={"native": own.get(i.number)}) for i in issues)
    return Facts(
        scope=REPO, kind="repo" if len(repos) == 1 else "group", collected_at=AT,
        repos=list(repos), issues=list(issues),
        other_parents={f"{REPO}#{n}": p for n, p in (parents or {}).items() if n not in here},
        epics={f"{REPO}#{n}": index for n, index in (epics or {}).items()},
    )  # fmt: skip


def _chart(issue: str | None = None, rows: tuple[Row, ...] = (), title: str = "Demo epic") -> str:
    head = f"fr_schema: 1\nissue: '{issue}'" if issue else "fr_schema: 1"
    table = "".join(
        f"| {sid} | part-{sid.lower()} | {f'#{n}' if isinstance(n, int) else (n or '')} | | x |\n"
        for sid, n in rows
    )
    text = EPIC.replace("fr_schema: 1", head).replace("# Demo epic", f"# {title}")
    start = text.index("| S1 | first |")
    end = text.index("\n## Open questions")
    return text[:start] + table + text[end:]


def _charts(
    texts: dict[str, str], closed: frozenset[str] = frozenset(), repo: str = REPO
) -> dict[str, RepoCharts]:
    files = {slug: (f"epic:{slug}", text) for slug, text in texts.items()}
    read = charts_from(files, closed=lambda: closed, specs=list)
    return {repo: RepoCharts(read, "2026-12-30T09:00:00+00:00")}


def _judged(*features: dict[str, Any], parked: tuple[int, ...] = ()) -> Judgements:
    return Judgements.model_validate(
        {
            "schema": 23,
            "tiers": [{"n": 1, "title": "Now"}],
            "issues": {f"product#{n}": {"tier": 1, "kind": "parked", "detail": f"why {n}"}
                       for n in parked},
            "features": [{"rank": 1, "title": "Entry", **f} for f in features],
        }
    )  # fmt: skip


def _one(found: list[Initiative]) -> Initiative:
    assert len(found) == 1, [(i.anchor, i.problems) for i in found]
    return found[0]


def _by(found: list[Initiative], anchor: str) -> Initiative:
    return next(i for i in found if i.anchor == anchor)


# ----------------------------------------------------------------------------- joins (R2)

PUBLISHED = _chart(f"{REPO}#10", (("S1", 11),))
SOURCES = {
    "epic-entry": {"feature": {"epic": "product#10"}},
    "chart-entry": {"feature": {"chart": "product:demo"}},
    "only-id": {"feature": {"ids": ["product#10"]}},
    "index": {"index": True},
    "chart": {"chart": True},
}


@pytest.mark.parametrize("pair", list(itertools.combinations(SOURCES, 2)))
def test_every_pair_of_sources_is_one_initiative(pair: tuple[str, str]) -> None:
    chosen = [SOURCES[name] for name in pair]
    index = any("index" in s for s in chosen)
    chart = any("chart" in s for s in chosen)
    if "chart-entry" in pair and not (index or chart):
        index = True  # a chart and an issue join only through the index or the chart's issue
    features = [s["feature"] for s in chosen if "feature" in s]
    facts = _facts(
        _issue(10), _issue(11),
        parents={10: _native("open", {11: "open"})},
        epics={10: _index("demo", ("S1", 11))} if index else None,
    )  # fmt: skip
    charts = _charts({"demo": PUBLISHED} if chart else {})
    got = _one(initiatives(facts, _judged(*features), charts))
    assert len(got.entries) == len(features)
    assert got.issue == QualifiedIssue(REPO, 10)
    assert got.anchor == ("initiative-product-demo" if index or chart else "initiative-product-10")
    assert "epic" in got.sources and "group" not in got.sources
    assert not got.problems


def test_a_chart_keeps_its_card_and_anchor_when_it_gets_its_issue_and_index() -> None:
    entry = _judged({"chart": "product:demo", "title": "Roadmap"})
    before = _one(
        initiatives(_facts(_issue(11)), entry, _charts({"demo": _chart(None, (("S1", 11),))}))
    )
    after = _one(
        initiatives(
            _facts(_issue(10), _issue(11), parents={10: _native("open", {11: "open"})},
                   epics={10: _index("demo", ("S1", 11))}),
            entry,
            _charts({"demo": PUBLISHED}),
        )
    )  # fmt: skip
    assert before.anchor == after.anchor == "initiative-product-demo"
    assert before.title == after.title == "Roadmap"
    assert before.issue is None and after.issue == QualifiedIssue(REPO, 10)
    assert before.sources == {"chart"} and after.sources == {"chart", "epic"}


def test_an_initiative_ranked_twice_is_one_card_at_its_best_rank() -> None:
    judged = _judged(
        {"epic": "product#10", "rank": 4, "title": "Later", "why": "second"},
        {"chart": "product:demo", "rank": 2, "title": "Sooner", "why": "first"},
    )
    facts = _facts(_issue(10), epics={10: _index("demo")})
    got = _one(initiatives(facts, judged, {}))
    assert [e.rank for e in got.entries] == [2, 4]
    assert got.rank == 2 and got.title == "Sooner"


@pytest.mark.parametrize("feature", [{"epic": "product#10"}, {"chart": "product:demo"}])
def test_a_repo_name_two_repos_share_joins_nothing(feature: dict[str, Any]) -> None:
    facts = _facts(_issue(10), _issue(10, repo=TWIN), repos=(REPO, TWIN))
    got = _one(initiatives(facts, _judged(feature), {}))
    assert got.issue is None and got.progress == "unknown"
    assert any(REPO in p and TWIN in p for p in got.problems), got.problems


def test_one_slug_in_two_indexes_joins_nothing() -> None:
    facts = _facts(_issue(10), _issue(20), epics={10: _index("demo"), 20: _index("demo")})
    found = initiatives(facts, _judged({"chart": "product:demo"}), {})
    ranked = _by(found, "initiative-product-demo")
    assert ranked.issue is None and ranked.progress == "unknown" and ranked.problems
    for n in (10, 20):
        alone = _by(found, f"initiative-product-{n}")
        assert alone.issue == QualifiedIssue(REPO, n) and alone.problems
    assert len(found) == 3


def test_one_issue_in_two_charts_joins_nothing() -> None:
    charts = _charts({"demo": _chart(f"{REPO}#10"), "twin": _chart("#10")})
    found = initiatives(_facts(_issue(10)), _judged({"chart": "product:demo"}), charts)
    demo, twin = _by(found, "initiative-product-demo"), _by(found, "initiative-product-twin")
    assert demo.issue is None and twin.issue is None
    assert demo.problems and twin.problems and demo.progress == "unknown"
    assert demo.entries and not twin.entries


def test_a_chart_and_an_index_that_disagree_join_nothing() -> None:
    facts = _facts(_issue(10), _issue(20), epics={20: _index("demo")})
    charts = _charts({"demo": _chart(f"{REPO}#10", (("S1", 11),))})
    found = initiatives(facts, _judged({"chart": "product:demo"}), charts)
    ranked = _by(found, "initiative-product-demo")
    assert ranked.issue is None and ranked.progress == "unknown"
    assert any("#10" in p and "#20" in p for p in ranked.problems), ranked.problems
    index = _by(found, "initiative-product-20")
    assert index.issue == QualifiedIssue(REPO, 20) and index.problems and not index.entries


def test_an_unranked_chart_and_an_unranked_epic_are_initiatives() -> None:
    facts = _facts(_issue(10), _issue(11), parents={10: _native("open", {11: "open"})},
                   epics={10: _index("demo", ("S1", 11))})  # fmt: skip
    found = initiatives(facts, _judged(), _charts({"draft": _chart(None, (("S1", None),))}))
    assert sorted(i.anchor for i in found) == [
        "initiative-product-demo",
        "initiative-product-draft",
    ]
    assert all(not i.entries and i.rank is None for i in found)


def test_a_chart_that_is_not_there_says_so_and_an_unread_repo_says_why() -> None:
    gone = _one(initiatives(_facts(), _judged({"chart": "product:gone"}), _charts({})))
    assert gone.progress == "unknown" and any("gone" in u for u in gone.unknown), gone.unknown
    unread = {REPO: RepoCharts(unread="no clone of it here")}
    blind = _one(initiatives(_facts(), _judged({"chart": "product:gone"}), unread))
    assert blind.progress == "unknown" and any("no clone" in u for u in blind.unknown)


# --------------------------------------------------------------------------- progress (R11, R12)


def _epic(
    epic_state: str = "closed",
    children: dict[int, str] | None = None,
    complete: bool = True,
    rows: tuple[Row, ...] = (),
    chart: str | None = None,
    closed: bool = False,
) -> Initiative:
    children = {11: "closed", 12: "closed"} if children is None else children
    facts = _facts(
        _issue(10, epic_state if epic_state != "unknown" else "open"),
        *(_issue(n, s if s != "unknown" else "open") for n, s in children.items()),
        parents={10: _native(epic_state, children, complete)},
        epics={10: _index("demo", *rows)},
    )
    texts = {"demo": chart} if chart is not None else {}
    found = initiatives(
        facts,
        _judged({"epic": "product#10"}),
        _charts(texts, frozenset({"demo"} if closed else ())),
    )
    return _one(found)


@pytest.mark.parametrize(
    ("case", "progress"),
    [
        ({}, "completed"),
        ({"children": {11: "closed", 12: "unknown"}}, "unknown"),
        ({"complete": False}, "unknown"),
        ({"epic_state": "unknown"}, "unknown"),
        ({"rows": (("S1", 11), ("S2", None))}, "open"),
        ({"chart": _chart(f"{REPO}#10", (("S1", 11), ("S2", None)))}, "open"),
        ({"chart": _chart(f"{REPO}#10", (("S1", 11), ("S2", None))), "closed": True}, "completed"),
        ({"children": {11: "open", 12: "closed"}, "closed": True,
          "chart": _chart(f"{REPO}#10", (("S1", 11),))}, "open"),
        ({"epic_state": "open"}, "open"),
        ({"epic_state": "open", "children": {}}, "awaiting-design"),
        ({"epic_state": "open", "children": {}, "rows": (("S1", None),)}, "open"),
        ({"epic_state": "closed", "children": {}}, "completed"),
    ],
)  # fmt: skip
def test_an_epic_is_completed_only_on_evidence(case: dict[str, Any], progress: str) -> None:
    got = _epic(**case)
    assert got.progress == progress, (got.unknown, got.members, got.unissued)
    if progress == "unknown":
        assert got.unknown
    else:
        assert not got.unknown


def test_an_unread_child_list_shows_the_listed_sub_features_but_never_as_the_whole_list() -> None:
    got = _epic(complete=False, children={12: "closed"}, rows=(("S1", 11), ("S2", None)))
    assert not got.listed_in_full and [m.key for m in got.members] == ["product#11", "product#12"]
    assert got.unissued == ("S2",)


@pytest.mark.parametrize(
    ("ids", "closed", "progress"),
    [
        (["product#11", "product#12"], {11, 12}, "completed"),
        (["product#11", "product#12"], {11}, "open"),
        (["product#11", "product#99"], {11}, "unknown"),
        ([], set(), "open"),
    ],
)
def test_a_group_is_completed_only_when_each_id_is_known_closed(
    ids: list[str], closed: set[int], progress: str
) -> None:
    facts = _facts(*(_issue(n, "closed" if n in closed else "open") for n in (11, 12)))
    got = _one(initiatives(facts, _judged({"ids": ids}), {}))
    assert got.progress == progress and got.sources == {"group"}
    if "product#99" in ids:
        [missing] = [m for m in got.members if m.key == "product#99"]
        assert missing.state == "unknown" and missing.why


@pytest.mark.parametrize(
    ("closed", "rows", "progress"),
    [
        (False, (("S1", 11),), "open"),
        (True, (("S1", 11),), "completed"),
        (True, (("S1", 11), ("S2", None)), "completed"),
        (False, (), "awaiting-design"),
        (True, (("S1", 12),), "open"),
    ],
)
def test_a_chart_with_no_issue_is_completed_only_when_recorded_closed(
    closed: bool, rows: tuple[Row, ...], progress: str
) -> None:
    facts = _facts(_issue(11, "closed"), _issue(12, "open"))
    charts = _charts({"demo": _chart(None, rows)}, frozenset({"demo"} if closed else ()))
    got = _one(initiatives(facts, _judged({"chart": "product:demo"}), charts))
    assert got.progress == progress and got.listed_in_full and got.chart_closed is closed


def _merged(n: int, labels: list[str] | None) -> PullRequest:
    return PullRequest(
        repo=REPO, number=n, title=f"PR {n}", state="MERGED", is_draft=False,
        url=f"https://github.com/{REPO}/pull/{n}", labels=labels,
    )  # fmt: skip


def test_a_held_gate_keeps_an_initiative_whose_issues_are_all_closed_open_and_names_it() -> None:
    """spec 2027-01-batch-roadmap-lifecycle R8."""
    held = _issue(1, "closed").model_copy(update={"prs": [_merged(40, ["gate:tester"])]})
    facts = _facts(held, _issue(2, "closed"))
    got = _one(initiatives(facts, _judged({"ids": ["product#1", "product#2"]}), {}))
    assert got.progress == "open"
    assert [(key, w.gates, [p.number for p, _ in w.held]) for key, w in got.owed] == [
        ("product#1", ("gate:tester",), [40])
    ]
    assert [key for key, _ in got.merged] == ["product#1", "product#2"]


def test_merged_work_whose_verification_is_not_recorded_leaves_an_initiative_completed() -> None:
    unread = _issue(1, "closed").model_copy(update={"prs": [_merged(40, None)]})
    facts = _facts(unread).model_copy(update={"passed_cut": {REPO: "2026-12-01T00:00:00Z"}})
    got = _one(initiatives(facts, _judged({"ids": ["product#1"]}), {}))
    assert got.progress == "completed" and not got.owed
    assert [(key, w.kind) for key, w in got.merged] == [("product#1", "unrecorded")]


def test_a_held_gate_of_a_closed_child_keeps_a_closed_epic_open() -> None:
    held = _issue(11, "closed").model_copy(update={"prs": [_merged(40, ["gate:ops-post"])]})
    facts = _facts(_issue(10, "closed"), held, parents={10: _native("closed", {11: "closed"})})
    got = _one(initiatives(facts, _judged({"epic": "product#10"}), {}))
    assert got.progress == "open" and got.owed[0][1].gates == ("gate:ops-post",)


def _epics(
    children: dict[int, dict[int, str]], *extra: Issue, complete: tuple[int, ...] = ()
) -> dict[str, Initiative]:
    """Closed epics nesting each other: *children* by parent, every issue closed unless *extra*
    says otherwise, each child list read in full, or only those of *complete* when given; the
    charts read and none there."""
    issues = {i.number: i for i in extra}
    for parent, kids in children.items():
        issues.setdefault(parent, _issue(parent, "closed"))
        for n in kids:
            issues.setdefault(n, _issue(n, "closed"))
    parents = {p: _native("closed", kids, complete=not complete or p in complete)
               for p, kids in children.items()}  # fmt: skip
    facts = _facts(*issues.values(), parents=parents,
                   epics={p: _index(f"e{p}") for p in children})  # fmt: skip
    return {i.anchor: i for i in initiatives(facts, _judged(), _charts({}))}


def test_a_gate_nested_work_owes_keeps_the_outer_epic_open_and_names_the_card() -> None:
    """p1-r2: Outer nests Inner, whose closed issue's merged work still owes a gate."""
    held = _issue(12, "closed").model_copy(update={"prs": [_merged(40, ["gate:tester"])]})
    found = _epics({10: {11: "closed"}, 11: {12: "closed"}}, held)
    inner, outer = found["initiative-product-e11"], found["initiative-product-e10"]
    assert inner.progress == "open"
    assert outer.progress == "open" and outer.waits_on == (inner.anchor,)


def test_a_nested_card_of_unknown_progress_makes_the_outer_one_unknown_naming_it() -> None:
    found = _epics({10: {11: "closed"}, 11: {12: "closed"}}, complete=(10,))
    inner, outer = found["initiative-product-e11"], found["initiative-product-e10"]
    assert inner.progress == "unknown"
    assert outer.progress == "unknown"
    assert any("product#11" in why and "unknown progress" in why for why in outer.unknown)


def test_a_completed_nested_card_leaves_the_outer_one_completed() -> None:
    found = _epics({10: {11: "closed"}, 11: {12: "closed"}})
    assert {i.progress for i in found.values()} == {"completed"}


def test_a_loop_of_nested_epics_and_whatever_nests_it_are_of_unknown_progress() -> None:
    found = _epics({10: {11: "closed"}, 11: {12: "closed"}, 12: {11: "closed"}})
    for anchor in ("initiative-product-e11", "initiative-product-e12"):
        assert found[anchor].progress == "unknown"
        assert any("loop" in why for why in found[anchor].unknown)
    assert found["initiative-product-e10"].progress == "unknown"


def test_a_gate_the_epic_s_own_merged_work_holds_keeps_it_open() -> None:
    """p1-r8."""
    own = _issue(10, "closed").model_copy(update={"prs": [_merged(40, ["gate:tester"])]})
    found = _epics({10: {11: "closed"}}, own)
    got = found["initiative-product-e10"]
    assert got.progress == "open"
    assert [(key, w.gates) for key, w in got.owed] == [("product#10", ("gate:tester",))]


# ------------------------------------------------------------------------------- parking (R10)


def _parking(
    features: list[dict[str, Any]], parked: tuple[int, ...], ids: tuple[int, ...] = (11, 12)
) -> Initiative:
    facts = _facts(_issue(11), _issue(12))
    found = initiatives(facts, _judged(*features, parked=parked), {})
    return found[0]


def test_parked_by_reason() -> None:
    got = _parking([{"ids": ["product#11"], "parked": "waits for Q3"}], ())
    assert got.parking is not None and got.parking.by == "reason"
    assert [r for _, r in got.parking.reasons] == ["waits for Q3"]


def test_parked_by_issues_names_them() -> None:
    got = _parking([{"ids": ["product#11", "product#12"]}], (11, 12))
    assert got.parking is not None and got.parking.by == "issues"
    assert [m.key for m in got.parking.issues] == ["product#11", "product#12"]


def test_parked_by_both() -> None:
    got = _parking([{"ids": ["product#11"], "parked": "later"}], (11,))
    assert got.parking is not None and got.parking.by == "both"


def test_one_of_two_entries_with_a_reason_parks_it() -> None:
    got = _one(
        initiatives(
            _facts(_issue(10), epics={10: _index("demo")}),
            _judged({"epic": "product#10", "parked": "not now"}, {"chart": "product:demo"}),
            {},
        )
    )
    assert got.parking is not None and len(got.parking.reasons) == 1


def test_one_open_issue_not_parked_keeps_it_unparked() -> None:
    assert _parking([{"ids": ["product#11", "product#12"]}], (11,)).parking is None


def test_an_unknown_issue_keeps_it_unparked() -> None:
    assert _parking([{"ids": ["product#11", "product#99"]}], (11,)).parking is None


def test_an_unissued_sub_feature_keeps_it_unparked() -> None:
    charts = _charts({"demo": _chart(None, (("S1", 11), ("S2", None)))})
    got = _one(initiatives(_facts(_issue(11)), _judged({"chart": "product:demo"}, parked=(11,)),
                           charts))  # fmt: skip
    assert got.parking is None


def test_an_epic_s_own_parked_issue_never_parks_it() -> None:
    facts = _facts(_issue(10), _issue(11), parents={10: _native("open", {11: "open"})},
                   epics={10: _index("demo", ("S1", 11))})  # fmt: skip
    got = _one(initiatives(facts, _judged({"epic": "product#10"}, parked=(10,)), {}))
    assert got.parking is None
    both = _one(initiatives(facts, _judged({"epic": "product#10"}, parked=(10, 11)), {}))
    assert both.parking is not None and [m.key for m in both.parking.issues] == ["product#11"]


# ------------------------------------------------------------- shared issues, part of (R14)


def test_two_initiatives_that_share_issues_name_each_other() -> None:
    facts = _facts(
        _issue(1), _issue(10), _issue(11), _issue(12), _issue(13),
        parents={1: _native("open", {10: "open"}), 10: _native("open", {11: "open", 13: "open"})},
        epics={10: _index("demo", ("S1", 11), ("S2", 13))},
    )  # fmt: skip
    judged = _judged({"epic": "product#10"}, {"ids": ["product#11", "product#12"], "title": "G"})
    found = initiatives(facts, judged, {})
    epic = _by(found, "initiative-product-demo")
    group = _by(found, "initiative-g")
    eleven = (Named("product#11", QualifiedIssue(REPO, 11)),)
    assert [(s.anchor, s.issues) for s in epic.shares] == [("initiative-g", eleven)]
    assert [(s.anchor, s.issues) for s in group.shares] == [("initiative-product-demo", eleven)]
    assert epic.part_of == (Named("product#1", QualifiedIssue(REPO, 1)),) and group.part_of == ()


# -------------------------------------------------------------------------------- titles


def test_hostile_and_withheld_titles_pass_through_as_data() -> None:
    hostile = "<script>alert(1)</script> & **x**"
    facts = _facts(_issue(10, title=""), _issue(20), epics={10: _index("one"), 20: _index("two")})
    charts = _charts({"two": _chart(f"{REPO}#20", title=hostile)})
    found = initiatives(facts, _judged({"ids": ["product#20"], "title": hostile}), charts)
    assert _by(found, "initiative-product-one").title == ""
    ranked = _by(found, "initiative-product-two")
    assert ranked.title == hostile
    assert _by(found, "initiative-product-one").anchor.isascii()


def test_anchors_are_unique_in_order_of_rank_and_title() -> None:
    judged = _judged(
        {"ids": ["product#11"], "title": "Same", "rank": 2},
        {"ids": ["product#12"], "title": "Same", "rank": 1},
    )
    found = initiatives(_facts(_issue(11), _issue(12)), judged, {})
    assert [(i.rank, i.anchor) for i in found] == [(1, "initiative-same"), (2, "initiative-same-2")]


# ------------------------------------------------------------- review of phase 1 (p1-r*)


def _listed_epic(
    epic_state: str, native: dict[int, str], rows: tuple[Row, ...], *issues: Issue, **kw: Any
) -> Initiative:
    facts = _facts(
        _issue(10, epic_state), *issues,
        parents={10: _native(epic_state, native)}, epics={10: _index("demo", *rows)},
    )  # fmt: skip
    return _one(initiatives(facts, _judged({"epic": "product#10"}, **kw), _charts({})))


def test_an_issue_the_index_lists_beside_the_native_children_is_a_member() -> None:
    got = _listed_epic("closed", {11: "closed"}, (("S1", 11), ("S2", 12)),
                       _issue(11, "closed"), _issue(12))  # fmt: skip
    assert got.progress == "open"
    assert [(m.key, m.state) for m in got.members] == [
        ("product#11", "closed"),
        ("product#12", "open"),
    ]


def test_an_open_epic_whose_index_lists_an_issue_does_not_await_design() -> None:
    got = _listed_epic("open", {}, (("S2", 12),), _issue(12))
    assert got.progress == "open" and [m.key for m in got.members] == ["product#12"]


def test_a_listed_open_issue_that_is_not_parked_keeps_the_epic_unparked() -> None:
    got = _listed_epic("open", {11: "open"}, (("S1", 11), ("S2", 12)), _issue(11), _issue(12),
                       parked=(11,))  # fmt: skip
    assert got.parking is None


def test_a_listed_issue_nobody_collected_is_unknown_with_why() -> None:
    got = _listed_epic("closed", {11: "closed"}, (("S1", 11), ("S2", 12)), _issue(11, "closed"))
    assert got.progress == "unknown" and any("product#12" in u for u in got.unknown)


def test_a_sub_feature_whose_issue_cell_names_no_issue_is_unknown_beside_an_epic() -> None:
    facts = _facts(_issue(10, "closed"), _issue(11, "closed"),
                   parents={10: _native("closed", {11: "closed"})},
                   epics={10: _index("demo", ("S1", 11))})  # fmt: skip
    charts = _charts({"demo": _chart(f"{REPO}#10", (("S1", 11), ("S2", "TBD")))})
    got = _one(initiatives(facts, _judged({"epic": "product#10"}), charts))
    assert got.progress == "unknown" and any("TBD" in u for u in got.unknown), got.unknown


@pytest.mark.parametrize("issue", ["TBD", "team/product/10"])
def test_a_chart_whose_issue_names_no_issue_is_unknown(issue: str) -> None:
    facts = _facts(_issue(10), _issue(11, "closed"))
    charts = _charts({"demo": _chart(issue, (("S1", 11),))}, frozenset({"demo"}))
    got = _one(initiatives(facts, _judged({"chart": "product:demo"}), charts))
    assert got.progress == "unknown" and any(issue in p for p in got.problems), got.problems


def test_a_chart_whose_issue_is_a_bare_number_names_that_issue_as_fr_epic_child_reads_it() -> None:
    facts = _facts(_issue(10), _issue(11, "closed"))
    charts = _charts({"demo": _chart("10", (("S1", 11),))}, frozenset({"demo"}))
    got = _one(initiatives(facts, _judged({"chart": "product:demo"}), charts))
    assert got.issue == QualifiedIssue(REPO, 10) and got.progress != "completed"


def _closed_published() -> Facts:
    return _facts(_issue(10, "closed"), _issue(11, "closed"),
                  parents={10: _native("closed", {11: "closed"})},
                  epics={10: _index("demo", ("S1", 11))})  # fmt: skip


def test_an_unparsable_chart_beside_its_index_is_unknown() -> None:
    charts = _charts({"demo": "garbage"})
    for judged in (_judged({"chart": "product:demo"}), _judged()):
        got = _one(initiatives(_closed_published(), judged, charts))
        assert got.progress == "unknown" and any("demo" in u for u in got.unknown), got.unknown


def test_a_chart_that_is_not_there_beside_its_index_is_said_and_unknown_when_ranked_by_it() -> None:
    ranked = _one(initiatives(_closed_published(), _judged({"chart": "product:demo"}), _charts({})))
    assert ranked.progress == "unknown" and any("no chart demo" in u for u in ranked.unknown)
    alone = _one(initiatives(_closed_published(), _judged(), _charts({})))
    assert alone.progress == "completed" and any("no chart demo" in n for n in alone.notes)


@pytest.mark.parametrize("second", [(), (("S2", None),)], ids=["all-closed", "only-unissued-left"])
def test_a_closed_epic_whose_chart_branch_was_not_read_is_unknown(
    second: tuple[Row, ...],
) -> None:
    facts = _closed_published().model_copy(
        update={"epics": {f"{REPO}#10": _index("demo", ("S1", 11), *second)}}
    )
    unread = {REPO: RepoCharts(unread="no clone of it here")}
    for judged in (_judged({"chart": "product:demo"}), _judged()):
        got = _one(initiatives(facts, judged, unread))
        assert got.progress == "unknown" and got.notes == ()
        assert got.unknown == ("the charts of team/product were not read: no clone of it here",)


def test_an_open_epic_with_nothing_listed_is_unknown_when_its_chart_branch_was_not_read() -> None:
    facts = _facts(_issue(10), parents={10: _native("open", {})}, epics={10: _index("demo")})
    rows = (("S1", None), ("S2", None))
    read = _charts({"demo": _chart(f"{REPO}#10", rows)})
    assert _one(initiatives(facts, _judged(), read)).progress == "open"
    got = _one(initiatives(facts, _judged(), {REPO: RepoCharts(unread="no clone of it here")}))
    assert got.progress == "unknown" and got.notes == ()
    assert got.unknown == ("the charts of team/product were not read: no clone of it here",)


@pytest.mark.parametrize("epic_state", ["open", "closed"])
def test_an_epic_with_a_known_open_issue_stays_open_beside_an_unread_chart_branch(
    epic_state: str,
) -> None:
    facts = _facts(_issue(10, epic_state), _issue(11),
                   parents={10: _native(epic_state, {11: "open"})},
                   epics={10: _index("demo", ("S1", 11), ("S2", None))})  # fmt: skip
    got = _one(initiatives(facts, _judged(), {REPO: RepoCharts(unread="no clone of it here")}))
    assert got.progress == "open" and any("no clone" in n for n in got.notes)


def test_a_sub_feature_issued_in_the_chart_but_not_in_the_index_is_issued() -> None:
    facts = _facts(_issue(10), _issue(11), _issue(12),
                   parents={10: _native("open", {11: "open", 12: "open"})},
                   epics={10: _index("demo", ("S1", 11), ("S2", None))})  # fmt: skip
    charts = _charts({"demo": _chart(f"{REPO}#10", (("S1", 11), ("S2", 12)))})
    got = _one(initiatives(facts, _judged({"epic": "product#10"}, parked=(11, 12)), charts))
    assert got.unissued == ()
    assert got.parking is not None and got.parking.by == "issues"


def test_anchors_stay_unique_when_a_suffix_is_another_title() -> None:
    judged = _judged(
        {"ids": ["product#11"], "title": "Same", "rank": 1},
        {"ids": ["product#12"], "title": "Same", "rank": 2},
        {"ids": ["product#13"], "title": "Same 2", "rank": 3},
    )
    found = initiatives(_facts(_issue(11), _issue(12), _issue(13)), judged, {})
    anchors = [i.anchor for i in found]
    assert len(set(anchors)) == 3, anchors


def test_a_shared_issue_names_the_right_card_when_titles_collide() -> None:
    judged = _judged(
        {"ids": ["product#11", "product#12"], "title": "Same", "rank": 1},
        {"ids": ["product#12"], "title": "Same", "rank": 2},
        {"ids": ["product#13"], "title": "Same 2", "rank": 3},
    )
    found = initiatives(_facts(_issue(11), _issue(12), _issue(13)), judged, {})
    first, second, third = found
    assert [s.anchor for s in first.shares] == [second.anchor]
    assert third.shares == ()


def test_publishing_a_chart_keeps_its_anchor_beside_a_same_named_repo() -> None:
    title = _chart(None, (), title="Plan")
    other = {**_charts({"demo": title}, repo=TWIN)}
    before = initiatives(
        _facts(_issue(10), repos=(REPO, TWIN)), _judged(), {**_charts({"demo": title}), **other}
    )
    after = initiatives(
        _facts(_issue(10), epics={10: _index("demo")}, repos=(REPO, TWIN)),
        _judged(),
        {**_charts({"demo": _chart(f"{REPO}#10", (), title="Plan")}), **other},
    )

    def anchors(found: list[Initiative]) -> dict[str, str]:
        return {str(i.chart[0] if i.chart else ""): i.anchor for i in found}

    assert anchors(before) == anchors(after)
    assert len(set(anchors(after).values())) == 2


def test_a_slug_two_indexes_carry_joins_nothing_even_when_the_chart_names_one() -> None:
    facts = _facts(_issue(10), _issue(20), _issue(11),
                   parents={10: _native("open", {11: "open"})},
                   epics={10: _index("demo"), 20: _index("demo")})  # fmt: skip
    charts = _charts({"demo": _chart(f"{REPO}#10")})
    found = initiatives(facts, _judged({"chart": "product:demo"}), charts)
    ranked = next(i for i in found if i.entries)
    assert ranked.issue is None and ranked.members == () and ranked.progress == "unknown"


def test_an_issue_another_chart_claims_does_not_join_through_its_index() -> None:
    facts = _facts(_issue(10), epics={10: _index("demo")})
    charts = _charts({"demo": _chart(None), "other": _chart(f"{REPO}#10")})
    found = initiatives(facts, _judged({"chart": "product:demo"}), charts)
    ranked = next(i for i in found if i.entries)
    assert ranked.issue is None and ranked.problems


def test_a_repeated_id_in_a_group_is_one_member() -> None:
    got = _one(initiatives(_facts(_issue(11)), _judged({"ids": ["product#11", "product#11"]}), {}))
    assert [m.key for m in got.members] == ["product#11"]


def test_the_work_of_shares_and_part_of_grows_linearly(monkeypatch: pytest.MonkeyPatch) -> None:
    def work(entries: int) -> int:
        issues = [_issue(n) for n in range(1, entries * 10 + 1)]
        parents = {e * 10 + 1: _native("open", {e * 10 + k: "open" for k in range(2, 11)})
                   for e in range(entries)}  # fmt: skip
        features = [{"ids": [f"product#{e * 10 + k}" for k in range(1, 11)], "title": f"G{e}"}
                    for e in range(entries)]  # fmt: skip
        facts, judged = _facts(*issues, parents=parents), _judged(*features)
        count = 0
        real_lt, real_parse = QualifiedIssue.__lt__, QualifiedIssue.parse.__func__

        def lt(a: QualifiedIssue, b: QualifiedIssue) -> bool:
            nonlocal count
            count += 1
            return real_lt(a, b)

        def parse(cls: type, *a: Any, **kw: Any) -> QualifiedIssue:
            nonlocal count
            count += 1
            return real_parse(cls, *a, **kw)

        with monkeypatch.context() as m:
            m.setattr(QualifiedIssue, "__lt__", lt)
            m.setattr(QualifiedIssue, "parse", classmethod(parse))
            initiatives(facts, judged, {})
        return count

    small, large = work(40), work(160)
    assert large <= 5 * small, (small, large)


def test_the_merged_work_of_many_batches_reads_the_pull_requests_once(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """p1-r5: every closed member's batch pull request and gate labels come from one index of
    the facts, so the pull requests read do not grow with the members times the batches."""
    from fr.triage import batch as batch_mod

    def reads(n: int) -> tuple[int, int]:
        issues = [_issue(k, "closed") for k in range(1, n + 1)]
        prs = [
            _merged(100 + k, None).model_copy(update={
                "head_ref": f"feat/batch-b{k}", "author": "operator", "cross_repo": False,
                "created_at": "2026-12-20T10:00:00Z"})
            for k in range(1, n + 1)
        ]  # fmt: skip
        facts = _facts(*issues).model_copy(
            update={"batch_prs": prs, "gated_prs": [p.model_copy(update={"labels": []})
                                                    for p in prs], "viewer": "operator"}
        )  # fmt: skip
        judged = Judgements.model_validate({
            "schema": 23, "tiers": [{"n": 1, "title": "Now"}],
            "issues": {f"product#{k}": {"tier": 1} for k in range(1, n + 1)},
            "features": [
                {"rank": 1, "title": "G", "ids": [f"product#{k}" for k in range(1, n + 1)]}],
            "batches": [{"id": f"b{k}", "title": f"b{k}", "ids": [f"product#{k}"], "events": [
                {"kind": "dispatch", "at": "2026-12-19T00:00:00Z", "runner": "r", "handle": "h",
                 "branch": f"feat/batch-b{k}"}]} for k in range(1, n + 1)],
        })  # fmt: skip
        read, listed = 0, 0
        real = Facts.collected_prs

        def collected(self: Facts, repo: str | None = None) -> list[PullRequest]:
            nonlocal read
            got = real(self, repo)
            read += len(got)
            return got

        def gate_listed(facts: Facts) -> Any:
            nonlocal listed
            listed += 1
            return real_listed(facts)

        real_listed = getattr(batch_mod, "gate_listed", lambda f: {})
        with monkeypatch.context() as m:
            m.setattr(Facts, "collected_prs", collected)
            m.setattr(batch_mod, "gate_listed", gate_listed, raising=False)
            found = _one(initiatives(facts, judged, {}))
        assert {w.kind for _, w in found.merged} == {"unasked"}
        return read, listed

    assert reads(10) == (10, 1)
    assert reads(80) == (80, 1)


def test_membership_counts_a_repeated_id_once() -> None:
    from fr.triage.epics import EpicRelationships
    from fr.triage.model import Feature

    twice = Feature(rank=1, title="G", ids=["product#11", "product#11"])
    members = EpicRelationships(_facts(_issue(11))).members(twice)
    assert members is not None and list(members.keys) == ["product#11"]


# ------------------------------------------------------------------- Next up (R10, R17)


def _ours(n: int, state: str = "open") -> Issue:
    """An issue intake admits, so Next up may offer it."""
    return _issue(n, state).model_copy(update={"author_association": "OWNER"})


def _next(facts: Facts, judged: Judgements, charts: dict[str, RepoCharts] | None = None) -> Any:
    found = initiatives(facts, judged, charts or {})
    return [r for r in next_up(facts, judged, roadmap=found) if r.kind == "feature"]


@pytest.mark.parametrize(
    "parents",
    [
        {10: _native("open", {11: "open"}, complete=False)},
        {10: _native("unknown", {11: "open"})},
        {10: _native("open", {11: "open"}).model_copy(
            update={"children": {f"{REPO}#11": "open", "hidden/repo#3": "open"}})},
        {},
    ],
    ids=["partial-list", "unknown-parent", "invisible-child", "index-only"],
)  # fmt: skip
def test_next_up_leaves_out_an_epic_it_cannot_read_whole(parents: dict[int, NativeParent]) -> None:
    facts = _facts(_ours(10), _ours(11), parents=parents, epics={10: _index("demo", ("S1", 11))})
    assert _next(facts, _judged({"epic": "product#10"})) == []
    whole = _facts(_ours(10), _ours(11), parents={10: _native("open", {11: "open"})})
    assert [r.title for r in _next(whole, _judged({"epic": "product#10"}))] == ["Entry"]


@pytest.mark.parametrize("entry", [{"ids": ["product#11", "product#12"]}, {"epic": "product#10"}])
def test_next_up_weighs_an_initiative_by_all_its_issues_not_only_the_open_ones(
    entry: dict[str, Any],
) -> None:
    facts = _facts(_ours(10), _ours(11, "closed"), _ours(12),
                   parents={10: _native("open", {11: "closed", 12: "open"})})  # fmt: skip
    judged = Judgements.model_validate({
        "schema": 23,
        "tiers": [{"n": 1, "title": "First"}, {"n": 3, "title": "Third"}],
        "issues": {"product#11": {"tier": 1, "cx": "L", "severity": "high"},
                   "product#12": {"tier": 3, "cx": "S", "severity": "low"}},
        "features": [{"rank": 1, "title": "Entry", **entry}],
    })  # fmt: skip
    [row] = _next(facts, judged)
    assert (row.tier, row.size, row.severity) == (1, "L", "high")


def test_next_up_offers_no_epic_for_an_open_issue_only_its_index_lists() -> None:
    facts = _facts(_ours(10), _ours(11, "closed"), _ours(12),
                   parents={10: _native("open", {11: "closed"})},
                   epics={10: _index("demo", ("S1", 11), ("S2", 12))})  # fmt: skip
    assert _next(facts, _judged({"epic": "product#10"})) == []


def test_an_epic_card_has_a_number_address_beside_the_one_its_chart_gives() -> None:
    facts = _facts(_ours(10), _ours(11), parents={10: _native("open", {11: "open"})})
    charts = _charts({"hush": _chart(f"{REPO}#10", (("S1", 11),)),
                      "10": _chart(None, (("S1", None),), title="Numbered")})  # fmt: skip
    judged = _judged({"epic": "product#10"})
    found = initiatives(facts, judged, charts)
    epic = _by(found, "initiative-product-hush")
    assert epic.alias == "initiative-product-10-2", "another card's anchor keeps its name"
    assert _by(found, "initiative-product-10").alias is None
    assert [r.anchor for r in _next(facts, judged, charts)] == [epic.alias]
    plain = _one(initiatives(facts, judged, {}))
    assert (plain.anchor, plain.alias) == ("initiative-product-10", None)


def test_an_epic_in_a_repo_that_shares_its_name_is_known_by_its_full_name() -> None:
    facts = _facts(_issue(10, repo=TWIN), repos=(REPO, TWIN)).model_copy(
        update={"epics": {f"{TWIN}#10": _index("demo")}}
    )
    assert _one(initiatives(facts, _judged(), {})).key == f"{TWIN}#10"
    alone = _facts(_issue(10), epics={10: _index("demo")})
    assert _one(initiatives(alone, _judged(), {})).key == "product#10"


# ------------------------------------------------- why something was not read (R13)


def test_what_is_unknown_carries_the_recorded_reason() -> None:
    other = "team/other"
    facts = _facts(_issue(1), repos=(REPO, other)).model_copy(
        update={
            "unviewed": [Unviewed(key="product#7", reason="HTTP 404 deleted"),
                         Unviewed(key="product#10", reason="HTTP 403 limited")],
            "skipped": [Skipped(repo=other, reason="issues are disabled")],
            "other_parents": {f"{REPO}#20": NativeParent(
                state="open", complete=True, children={f"{REPO}#7": "unknown"})},
        }
    )  # fmt: skip
    judged = _judged(
        {"ids": ["product#7", "product#8", "other#3"], "title": "Group"},
        {"epic": "product#10", "title": "Epic"},
        {"epic": "product#20", "title": "Parent"},
    )
    group, epic, parent = (
        next(i for i in initiatives(facts, judged, {}) if i.title == t)
        for t in ("Group", "Epic", "Parent")
    )
    assert group.unknown == (
        "product#7: not collected: HTTP 404 deleted",
        "product#8: not collected",
        "other#3: its repo was not collected: issues are disabled",
    )
    assert "the state of product#10 was not collected: HTTP 403 limited" in epic.unknown
    assert parent.unknown == ("product#7: the forge did not give its state: HTTP 404 deleted",)


def test_a_reason_recorded_under_a_name_two_repos_share_is_given_to_neither() -> None:
    facts = _facts(repos=(REPO, TWIN)).model_copy(
        update={
            "epics": {f"{REPO}#10": _index("demo", ("S1", 7))},
            "unviewed": [Unviewed(key="product#7", reason="HTTP 404 deleted")],
        }
    )
    [got] = [i for i in initiatives(facts, _judged(), {}) if i.issue]
    assert f"{REPO}#7: not collected" in got.unknown


def test_a_chart_with_an_odd_name_has_a_plain_anchor() -> None:
    read = RepoCharts(Charts({}, {"x\\udcff y": "no epic slug"}, list, frozenset), "2026-12-30")
    got = _one(initiatives(_facts(), _judged(), {REPO: read}))
    assert got.anchor == "initiative-product-x-udcff-y" and got.progress == "unknown"

"""One initiative per epic, chart or group (spec 2027-01-batch-roadmap-priority R2, R4, R5,
R10-R12, R14): `initiatives()` over facts, judgements and the charts that were read."""

from __future__ import annotations

import itertools
from typing import Any

import pytest
from fr.epic.links import charts_from
from fr.issue_relations import QualifiedIssue
from fr.triage.charts import RepoCharts
from fr.triage.model import (
    EpicIndex,
    EpicSubFeature,
    Facts,
    Issue,
    Judgements,
    NativeParent,
)
from fr.triage.roadmap import Initiative, initiatives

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
    got = _epic(complete=False, rows=(("S1", 11), ("S2", None)))
    assert not got.listed_in_full and [m.key for m in got.members] == ["product#11"]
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
    assert [(s.anchor, s.keys) for s in epic.shares] == [("initiative-g", ("product#11",))]
    assert [(s.anchor, s.keys) for s in group.shares] == [
        ("initiative-product-demo", ("product#11",))
    ]
    assert epic.part_of == (QualifiedIssue(REPO, 1),) and group.part_of == ()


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

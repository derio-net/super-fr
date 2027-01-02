"""The Roadmap page (spec 2027-01-batch-roadmap-priority R1, R5-R11, R13, R14, R16, R18):
`render_roadmap` over the initiatives, and `AGE_SCRIPT` on a card's dates."""

from __future__ import annotations

import html
import json
import re
from datetime import UTC, datetime
from typing import Any

import pytest
from fr.triage.charts import RepoCharts
from fr.triage.components import skew_banner
from fr.triage.lifecycle import workstreams
from fr.triage.model import Facts, Judgements, NativeParent, Skipped, Truncation
from fr.triage.records import marked
from fr.triage.render import render_issues, render_overview
from fr.triage.roadmap import initiatives
from fr.triage.roadmap_links import dependencies
from fr.triage.roadmap_render import render_roadmap
from fr.triage.shell import AGE_SCRIPT

from tests.unit.node_dom import DOM, needs_node, run_node
from tests.unit.test_triage_roadmap import (
    AT,
    REPO,
    _chart,
    _charts,
    _facts,
    _index,
    _issue,
    _native,
)

NOW = datetime(2027, 1, 2, 9, 30, tzinfo=UTC)


def _judged(
    *features: dict[str, Any],
    parked: dict[int, str] | None = None,
    ranked_at: str | None = "2026-12-30",
) -> Judgements:
    data: dict[str, Any] = {
        "schema": 23,
        "tiers": [{"n": 1, "title": "Now"}],
        "issues": {f"product#{n}": {"tier": 1, "kind": "parked", "detail": d}
                   for n, d in (parked or {}).items()},
        "features": [{"rank": 1, "title": "Entry", **f} for f in features],
    }  # fmt: skip
    if ranked_at is not None:
        data["ranked_at"] = ranked_at
    return Judgements.model_validate(data)


def _page(
    facts: Facts,
    judged: Judgements,
    charts: dict[str, RepoCharts] | None = None,
    present: tuple[str, ...] = ("overview", "roadmap", "issues"),
) -> str:
    charts = {} if charts is None else charts
    found = initiatives(facts, judged, charts)
    return render_roadmap(
        facts, judged, found, charts, lifecycles=(lc := workstreams(found, facts, charts)),
        links=dependencies(found, facts, charts, lc), present=present, rendered_at=NOW,
    )  # fmt: skip


def _main(page: str) -> str:
    return page.split("<main>", 1)[1].split("</main>", 1)[0]


def _text(fragment: str) -> str:
    """What a reader sees of *fragment*: no tags, entities read, spaces collapsed."""
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", fragment)).split())


def _card(page: str, anchor: str) -> str:
    found = re.search(rf'<article [^>]*id="{re.escape(anchor)}"[^>]*>.*?</article>', page, re.S)
    assert found, f"no card {anchor}"
    return found[0]


def _without_workstreams(card: str) -> str:
    """*card* without its workstreams by stage, which name its issues a second time."""
    return re.sub(r'<details id="[^"]*-ws" class="ws show-all".*?</details>', "", card, flags=re.S)


def _counts(card: str) -> str:
    found = re.search(r'<span class="counts">(.*?)</span>', card)
    assert found, "no counts"
    return _text(found[1])


def _section(page: str, id_: str) -> str:
    """The fold *id_*, up to the `</details>` that closes it."""
    start = page.find(f'<details id="{id_}" class="fold"')
    assert start >= 0, f"no section {id_}"
    depth = 0
    for tag in re.finditer(r"<(/?)details\b[^>]*>", page[start:]):
        depth += -1 if tag[1] else 1
        if depth == 0:
            return page[start : start + tag.end()]
    raise AssertionError(f"section {id_} is not closed")


def _groups(*features: dict[str, Any], closed: tuple[int, ...] = ()) -> tuple[Facts, list[int]]:
    numbers = sorted({int(k.partition("#")[2]) for f in features for k in f.get("ids", [])})
    issues = [_issue(n, "closed" if n in closed else "open") for n in numbers]
    return _facts(*issues), numbers


# -------------------------------------------------------------------- sections (R6, R13)


def test_three_sections_in_order_and_only_completed_starts_closed() -> None:
    facts = _facts(_issue(11), _issue(12, "closed"))
    charts = _charts({"draft": _chart(None, (("S1", None),), title="Draft chart")})
    page = _page(
        facts,
        _judged({"ids": ["product#11"], "title": "Open work"},
                {"ids": ["product#12"], "title": "Closed work", "rank": 2}),
        charts,
    )  # fmt: skip
    opens = re.findall(r'<details id="(ranked|unranked|completed)" class="fold"[^>]*>', page)
    assert opens == ["ranked", "unranked", "completed"]
    tags = {m[1]: m[0] for m in re.finditer(r'<details id="(\w+)" class="fold"[^>]*>', page)}
    assert " open" in tags["ranked"] and " open" in tags["unranked"]
    assert " open" not in tags["completed"]
    assert "initiative-closed-work" in _section(page, "completed")
    assert "initiative-product-draft" in _section(page, "unranked")
    assert "initiative-open-work" in _section(page, "ranked")
    assert "Rank is importance" in _text(_section(page, "ranked"))
    assert _text(page).count("Rank is importance") == 1


def test_a_tie_says_it_is_equally_important_and_listed_by_title_and_completed_do_not_count() -> (
    None
):
    facts, _ = _groups({"ids": ["product#1", "product#2", "product#3", "product#4"]}, closed=(3,))
    page = _page(
        facts,
        _judged({"ids": ["product#1"], "title": "Beta"}, {"ids": ["product#2"], "title": "Alpha"},
                {"ids": ["product#3"], "title": "Done before"},
                {"ids": ["product#4"], "title": "Alone", "rank": 2}),
    )  # fmt: skip
    ranked = _section(page, "ranked")
    heads = [_text(h) for h in re.findall(r'<h3 class="rank-head">.*?</h3>', ranked, re.S)]
    assert heads == ["Rank 1 · 2 tied: equally important, listed by title", "Rank 2"]
    assert ranked.index("initiative-alpha") < ranked.index("initiative-beta")
    assert "initiative-done-before" not in ranked


# ------------------------------------------------------------------ why and start (R7)


def test_why_and_start_show_and_their_absence_is_said() -> None:
    facts, _ = _groups({"ids": ["product#1", "product#2"]})
    charts = _charts({"draft": _chart(None, (("S1", None),))})
    page = _page(
        facts,
        _judged({"ids": ["product#1"], "title": "Reasoned", "why": "money **first**",
                 "start": "`/fr-goal pay`"},
                {"ids": ["product#2"], "title": "Bare"}),
        charts,
    )  # fmt: skip
    reasoned = _card(page, "initiative-reasoned")
    assert "<strong>first</strong>" in reasoned and "<code>/fr-goal pay</code>" in reasoned
    assert "Why" in _text(reasoned) and "Start" in _text(reasoned)
    assert "No reason recorded." in _text(_card(page, "initiative-bare"))
    assert "Start" not in _text(_card(page, "initiative-bare"))
    assert "Nobody has ranked it yet." in _text(_card(page, "initiative-product-draft"))


# ------------------------------------------------------------ assessment and evidence (R8, R9)


def test_the_assessment_and_the_evidence_are_separate_lines() -> None:
    charts = _charts({"demo": _chart(None, (("S1", 11),))})
    facts = _facts(_issue(11))
    page = _page(facts, _judged({"chart": "product:demo", "assessed_at": "2026-12-20"}), charts)
    card = _card(page, "initiative-product-demo")
    lines = re.findall(r'<p class="when">.*?</p>', card, re.S)
    assert len(lines) == 2, lines
    assessed, evidence = lines
    assert '<time datetime="2026-12-20">2026-12-20</time><span class="age"></span>' in assessed
    assert "Assessed" in _text(assessed) and "collected" not in _text(assessed)
    assert "Issue states collected" in _text(evidence) and "chart branch" in _text(evidence)
    assert '<time datetime="2027-01-01T10:00:00Z">' in evidence
    assert '<time datetime="2026-12-30T09:00:00Z">' in evidence


@pytest.mark.parametrize(
    ("ranked_at", "said"),
    [
        ("2026-12-30", "No assessment date of its own; the ranking is dated 2026-12-30"),
        (None, "No assessment date of its own, and the ranking has none."),
    ],
)
def test_an_entry_without_a_date_names_the_ranking_s_or_says_there_is_none(
    ranked_at: str | None, said: str
) -> None:
    facts, _ = _groups({"ids": ["product#1"]})
    page = _page(facts, _judged({"ids": ["product#1"], "title": "Undated"}, ranked_at=ranked_at))
    card = _text(_card(page, "initiative-undated"))
    assert said in card
    assert "out of date" not in card and "stale" not in card


def test_the_masthead_names_each_source_and_one_chart_branch_per_read_repo() -> None:
    other = "team/other"
    facts = _facts(_issue(1), repos=(REPO, other))
    charts = {**_charts({}), other: RepoCharts(unread="no clone of it here")}
    page = _page(facts, _judged({"ids": ["product#1"]}), charts)
    sources = _text(re.search(r'<p class="sources">.*?</p>', page, re.S)[0])  # type: ignore[index]
    assert sources.startswith("forge facts")
    assert "chart branch (product) 2026-12-30 09:00 UTC" in sources
    assert "chart branch (other)" not in sources
    assert "ranking 2026-12-30" in sources and "rendered 2027-01-02 09:30 UTC" in sources
    single = _page(_facts(_issue(1)), _judged({"ids": ["product#1"]}), _charts({}))
    assert "chart branch 2026-12-30 09:00 UTC" in _text(single)


# ------------------------------------------------------------------------ parking (R10)


def test_parked_by_reason_and_by_issues_say_which_with_the_reason_or_the_detail() -> None:
    facts, _ = _groups({"ids": ["product#1", "product#2", "product#3"]})
    page = _page(
        facts,
        _judged({"ids": ["product#1"], "title": "Reason", "parked": "waits for <Q3> budget"},
                {"ids": ["product#2", "product#3"], "title": "Issues", "rank": 2},
                parked={2: "blocked upstream", 3: "tracking only"}),
    )  # fmt: skip
    reason = _card(page, "initiative-reason")
    assert 'data-f-parking="parked"' in reason
    assert "Parked by its ranking: waits for <Q3> budget" in _text(reason)
    assert "&lt;Q3&gt;" in reason
    issues = _card(page, "initiative-issues")
    assert "Parked: every open issue is judged parked" in _text(issues)
    assert "product#2 blocked upstream" in _text(issues)
    assert "product#3 tracking only" in _text(issues)
    assert 'data-f-parking="not-parked"' not in issues
    assert "initiative-issues" in _section(page, "ranked"), "parking hides no card"


def test_a_parked_issue_s_detail_is_marked_up_as_the_reason_is() -> None:
    facts, _ = _groups({"ids": ["product#1", "product#2"]})
    page = _page(
        facts,
        _judged({"ids": ["product#1"], "title": "Issues"},
                parked={1: "`gc()` is **off** until #2, <b>x</b>"}),
    )  # fmt: skip
    card = _card(page, "initiative-issues")
    assert "<code>gc()</code> is <strong>off</strong>" in card
    assert 'data-inspect="product#2">#2</a>, &lt;b&gt;x&lt;/b&gt;' in card


# ------------------------------------------------------------------------- counts (R11)


def test_counts_say_closed_open_unknown_and_unissued_and_leave_out_zero() -> None:
    charts = _charts({"demo": _chart(None, (("S1", 11), ("S2", 12), ("S3", None)))})
    facts = _facts(_issue(11), _issue(12, "closed"))
    page = _page(facts, _judged({"chart": "product:demo"}), charts)
    counts = _counts(_card(page, "initiative-product-demo"))
    assert counts == "1 closed, 1 open, 1 sub-feature with no issue yet"
    group = _page(_facts(_issue(1)), _judged({"ids": ["product#1", "product#9"], "title": "G"}))
    assert _counts(_card(group, "initiative-g")) == "1 open, 1 unknown"


def test_closed_work_with_no_merged_pull_request_reads_closed_never_done_or_verified() -> None:
    """spec 2027-01-batch-roadmap-lifecycle R1, R2: only a counted pass is Verified."""
    facts = _facts(_issue(1, "closed"), _issue(2))
    page = _page(facts, _judged({"ids": ["product#1"], "title": "C"},
                                {"ids": ["product#2"], "title": "O"}))  # fmt: skip
    assert "done" not in set(_text(_main(page)).lower().split())
    card = _card(page, "initiative-c")
    assert '<span class="pill stage-closed">Closed</span>' in card
    assert "no merged pull request of it is on record" in _text(card)
    body = _main(page)
    assert "stage-verified" not in body and 'data-stage="verified"' not in body


def test_an_epic_with_nothing_yet_awaits_design_and_an_empty_group_says_so() -> None:
    facts = _facts(_issue(10), parents={10: _native("open", {})}, epics={10: _index("demo")})
    judged = _judged({"epic": "product#10", "title": "Empty epic"}, {"title": "Nothing"})
    page = _page(facts, judged, _charts({}))
    epic = _card(page, "initiative-product-demo")
    assert 'data-f-progress="awaiting-design"' in epic and "awaiting design" in _text(epic)
    assert _counts(epic) == "no issue and no sub-feature", "the pill alone says it awaits design"
    assert "no issue and no sub-feature" in _text(_card(page, "initiative-nothing"))
    unread = _card(_page(facts, judged), "initiative-product-demo")
    assert _counts(unread) == "no issue and no sub-feature known"


def test_a_child_list_not_read_in_full_is_not_collected_never_a_number() -> None:
    facts = _facts(_issue(10), _issue(11), parents={10: _native("open", {11: "open"}, False)},
                   epics={10: _index("demo", ("S1", 11))})  # fmt: skip
    card = _card(_page(facts, _judged({"epic": "product#10"})), "initiative-product-demo")
    counts = _counts(card)
    assert counts.startswith("child list not collected")
    assert "listed: 1 open" in counts


def test_an_epic_whose_children_are_all_closed_but_whose_issue_is_open_says_why_not_completed() -> (
    None
):
    facts = _facts(_issue(10), _issue(11, "closed"),
                   parents={10: _native("open", {11: "closed"})},
                   epics={10: _index("demo", ("S1", 11))})  # fmt: skip
    page = _page(facts, _judged({"epic": "product#10"}))
    card = _card(page, "initiative-product-demo")
    assert 'data-f-progress="open"' in card and "initiative-product-demo" in _section(
        page, "ranked"
    )
    assert "Not completed: its epic issue product#10 is still open." in _text(card)


# ------------------------------------------------------------------------ unknown (R13)


def test_unknown_progress_stays_open_and_says_what_is_unknown_and_why() -> None:
    facts = _facts(_issue(10), parents={10: _native("open", {11: "unknown"})},
                   epics={10: _index("demo", ("S1", 11))})  # fmt: skip
    page = _page(facts, _judged({"epic": "product#10"}))
    card = _card(page, "initiative-product-demo")
    assert "initiative-product-demo" in _section(page, "ranked")
    assert 'data-f-progress="unknown"' in card
    assert "Unknown product#11: the forge did not give its state" in _text(card)


def test_a_name_that_joins_nothing_says_why_on_the_card() -> None:
    twin = "other/product"
    facts = _facts(_issue(10), _issue(10, repo=twin), repos=(REPO, twin))
    page = _page(facts, _judged({"epic": "product#10", "title": "Ambiguous"}))
    card = _text(_card(page, "initiative-ambiguous"))
    assert "Unknown `product` names more than one repo: other/product, team/product" in card


def test_a_note_that_leaves_progress_reaches_the_card() -> None:
    facts = _facts(_issue(10), _issue(11), parents={10: _native("open", {11: "open"})},
                   epics={10: _index("demo", ("S1", 11))})  # fmt: skip
    charts = {REPO: RepoCharts(unread="no clone of it here")}
    card = _card(_page(facts, _judged({"epic": "product#10"}), charts), "initiative-product-demo")
    assert "The charts of team/product were not read: no clone of it here." in _text(card)


def test_an_epic_whose_own_issue_is_judged_parked_says_that_this_never_parks_it() -> None:
    facts = _facts(_issue(10), _issue(11), parents={10: _native("open", {11: "open"})},
                   epics={10: _index("demo", ("S1", 11))})  # fmt: skip
    judged = _judged({"epic": "product#10"}, parked={10: "tracking only"})
    card = _card(_page(facts, judged), "initiative-product-demo")
    assert 'data-f-parking="not-parked"' in card
    assert "Its epic issue product#10 is judged parked, which never parks the initiative" in (
        _text(card)
    )
    unjudged = _card(_page(facts, _judged({"epic": "product#10"})), "initiative-product-demo")
    assert "is judged parked" not in unjudged


# ----------------------------------------------------------------- ranked twice (R5)


def test_an_initiative_ranked_twice_shows_every_entry_and_says_so() -> None:
    facts = _facts(_issue(10), epics={10: _index("demo")})
    page = _page(
        facts,
        _judged({"epic": "product#10", "rank": 4, "title": "Later", "why": "second reason"},
                {"chart": "product:demo", "rank": 2, "title": "Sooner", "why": "first reason",
                 "parked": "only this one"}),
    )  # fmt: skip
    card = _card(page, "initiative-product-demo")
    text = _text(card)
    assert "The ranking names it more than once." in text
    assert text.index("first reason") < text.index("second reason")
    assert "Rank 2" in text and "Rank 4" in text
    heads = re.findall(r'<h3 class="rank-head">.*?</h3>', page, re.S)
    assert [_text(h) for h in heads] == ["Rank 2"]
    assert "only this one" in text


# ------------------------------------------------------ shared issues and part of (R14)


def test_shared_issues_and_part_of_link_to_the_other_card() -> None:
    facts = _facts(
        _issue(1), _issue(10), _issue(11), _issue(12),
        parents={1: _native("open", {10: "open"}), 10: _native("open", {11: "open"})},
        epics={1: _index("outer"), 10: _index("demo", ("S1", 11))},
    )  # fmt: skip
    judged = _judged(
        {"epic": "product#10", "title": "Epic"},
        {"ids": ["product#11", "product#12"], "title": "Group"},
    )
    page = _page(facts, judged)
    epic = _card(page, "initiative-product-demo")
    group = _card(page, "initiative-group")
    assert re.search(r'Shares .*product#11.* with <a href="#initiative-group">Group</a>', epic)
    assert re.search(r'with <a href="#initiative-product-demo">Epic</a>', group)
    assert 'Part of <a href="#initiative-product-outer">' in epic


TWIN = "other/product"


def test_a_card_names_an_epic_whose_repo_shares_its_name_by_its_own_issue_everywhere() -> None:
    twin = [_issue(n, repo=TWIN, title=f"Twin {n}") for n in (1, 10, 11)]
    facts = _facts(_issue(1), _issue(10), _issue(11), *twin, repos=(REPO, TWIN)).model_copy(
        update={
            "epics": {f"{TWIN}#10": _index("demo", ("S1", 11)), f"{TWIN}#20": _index("more")},
            "other_parents": {
                f"{TWIN}#1": NativeParent(
                    state="open", complete=True, children={f"{TWIN}#10": "open"}),
                f"{TWIN}#10": NativeParent(
                    state="open", complete=True, children={f"{TWIN}#11": "open"}),
                f"{TWIN}#20": NativeParent(
                    state="open", complete=True, children={f"{TWIN}#11": "open"}),
            },
        }
    )  # fmt: skip
    page = _page(facts, _judged(parked={10: "tracking only"}))
    card = _card(page, "initiative-other-product-demo")
    url = f"https://github.com/{TWIN}/issues"
    for n in (1, 10, 11):
        assert f'<a href="{url}/{n}" rel="noopener noreferrer">{TWIN}#{n}</a>' in card
    assert _without_workstreams(card).count(f'href="{url}/11"') == 2, (
        "as a member and as the issue it shares"
    )
    assert f"github.com/{REPO}/" not in card and "data-inspect" not in card
    assert "is judged parked" not in card
    assert f"{TWIN}#10" in html.unescape(card.split('data-search="', 1)[1].split('"', 1)[0])


# ------------------------------------------------------------- issues on a card (R16)


def test_open_issues_come_first_behind_show_all_above_five_and_closed_behind_another() -> None:
    ids = [f"product#{n}" for n in range(1, 10)]
    facts, _ = _groups({"ids": ids}, closed=(8, 9))
    card = _without_workstreams(
        _card(_page(facts, _judged({"ids": ids, "title": "Big"})), "initiative-big")
    )
    opened = card.index('id="initiative-big-open"')
    closed = card.index('id="initiative-big-closed"')
    assert opened < closed
    assert "Show all 7" in card
    assert card.index("product#1<") < opened < card.index("product#7<") < closed
    assert card.index("product#8<") > closed
    assert "Closed issues: 2" in _text(card)
    small = _card(_page(*_groups_page(5)), "initiative-small")
    assert "Show all" not in small


def _groups_page(n: int) -> tuple[Facts, Judgements]:
    ids = [f"product#{i}" for i in range(1, n + 1)]
    facts, _ = _groups({"ids": ids})
    return facts, _judged({"ids": ids, "title": "Small"})


def test_issue_keys_open_in_the_inspector_and_every_marked_key_has_one_record() -> None:
    facts, _ = _groups({"ids": ["product#1", "product#2"]})
    page = _page(facts, _judged({"ids": ["product#1", "product#2"]},
                                {"ids": ["product#1"], "title": "Again", "rank": 2}))  # fmt: skip
    keys = marked(_main(page))
    assert keys == ["product#1", "product#2"]
    for key in keys:
        assert page.count(f'<template data-record="{key}">') == 1


# -------------------------------------------------------------- page notes (R18), empty (R1)


def test_unread_repos_and_charts_are_page_notes_with_their_reason() -> None:
    other = "team/other"
    bad = _charts({"broken": "---\nnot: [valid\n"})
    facts = _facts(_issue(1), repos=(REPO, other))
    charts = {**bad, other: RepoCharts(unread="no clone of it here")}
    page = _page(facts, _judged({"ids": ["product#1"]}), charts)
    notes = _text(re.search(r'<ul class="notes">.*?</ul>\s*</header>', page, re.S)[0])  # type: ignore[index]
    assert "The charts of team/other were not read: no clone of it here" in notes
    assert "broken" in notes and "team/product" in notes


def test_what_the_facts_miss_is_said_as_on_overview_and_issues() -> None:
    other = "team/other"
    facts = _facts(_issue(1), repos=(REPO, other)).model_copy(
        update={
            "skipped": [Skipped(repo=other, reason="HTTP <502>")],
            "warnings": [Truncation(source="issues", target=REPO, limit=200)],
            "config_ignored": {REPO: ["newer_key"]},
        }
    )
    judged = _judged({"ids": ["product#1"]})
    roadmap = _page(facts, judged)
    for page in (roadmap, render_overview(facts, judged), render_issues(facts, judged)):
        assert skew_banner(facts) in page
        assert "returned exactly its limit" in _text(page)
    assert "HTTP &lt;502&gt;" in roadmap and "newer_key" in roadmap
    notes = re.search(r'<ul class="notes">.*?</ul>', roadmap, re.S)
    assert notes is not None and "exactly its limit" in notes[0].split("</li>", 1)[0], "first"
    assert 'class="skew"' not in _page(_facts(_issue(1)), judged)


def test_an_empty_roadmap_says_so_and_how_an_initiative_is_made() -> None:
    page = _page(_facts(), _judged())
    text = _text(_main(page))
    assert "No initiative yet" in text and "features:" in text and "chart" in text
    assert 'class="fold"' not in page and "data-item" not in _main(page)


# ------------------------------------------------------------- safety and determinism


HOSTILE = '<img src=x onerror="alert(1)">'


def test_hostile_text_from_a_chart_the_ranking_and_the_facts_stays_text() -> None:
    charts = _charts({"draft": _chart(None, (("S1", 11),), title=f"Chart {HOSTILE}")})
    facts = _facts(_issue(11, title=f"Issue {HOSTILE}"), _issue(12))
    page = _page(
        facts,
        _judged({"ids": ["product#12"], "title": f"Entry {HOSTILE}", "why": HOSTILE,
                 "start": HOSTILE, "parked": HOSTILE}),
        charts,
    )  # fmt: skip
    body = _main(page)
    assert "<img" not in body and "onerror=" not in body.replace("onerror=&quot;", "")
    assert body.count("&lt;img src=x onerror=&quot;alert(1)&quot;&gt;") >= 4
    assert "<img" not in page.split("</main>", 1)[1]


def test_two_renders_give_the_same_bytes() -> None:
    charts = _charts({"demo": _chart(None, (("S1", 11),))})
    facts = _facts(_issue(11))
    judged = _judged({"chart": "product:demo", "assessed_at": "2026-12-20"})
    assert _page(facts, judged, charts) == _page(facts, judged, charts)


# --------------------------------------------------------------------- AGE_SCRIPT (R8)

AGE_ON_PAGE = """
const main = new El("main", {}, fromHtml(%s));
const now = Date.parse("2027-01-02T09:30:00Z");
vm.runInNewContext(%s, {
  Date: { parse: Date.parse, now: () => now }, Math: Math, isNaN: isNaN, Array: Array,
  document: { querySelectorAll: (s) => main.querySelectorAll(s) },
  setInterval: () => 0,
});
console.log(JSON.stringify(main.querySelectorAll("time").map((t) => {
  const next = t.nextElementSibling;
  return [t.getAttribute("datetime"), next ? next.textContent : null];
})));
"""


@needs_node
def test_the_age_script_ages_a_card_s_dates_and_leaves_a_time_with_no_age_span_alone() -> None:
    charts = _charts({"demo": _chart(None, (("S1", 11),))})
    judged = _judged({"chart": "product:demo", "assessed_at": "2026-12-20"})
    page = _page(_facts(_issue(11)), judged, charts)
    card = _card(page, "initiative-product-demo")
    bare = '<p><time datetime="2026-12-01">2026-12-01</time><span class="other">kept</span></p>'
    aged = json.loads(
        run_node(DOM + AGE_ON_PAGE % (json.dumps(card + bare), json.dumps(AGE_SCRIPT)))
    )
    assert ["2026-12-20", " (13 days ago)"] in aged
    assert ["2027-01-01T10:00:00Z", " (23 h ago)"] in aged
    assert ["2026-12-01", "kept"] in aged
    assert aged[1][0] == AT.replace("+00:00", "Z")


# ----------------------------------------------------------------- the filter bar (R15)


def _filterable() -> str:
    charts = _charts({"demo": _chart(f"{REPO}#10", (("S1", 11),))})
    facts = _facts(_issue(1), _issue(2), _issue(3, "closed"), _issue(10), _issue(11),
                   parents={10: _native("open", {11: "open"})},
                   epics={10: _index("demo", ("S1", 11))})  # fmt: skip
    return _page(
        facts,
        _judged({"ids": ["product#1"], "title": "Alpha"},
                {"ids": ["product#2"], "title": "Beta", "rank": 2, "parked": "later"},
                {"ids": ["product#3"], "title": "Old", "rank": 3}),
        charts,
    )  # fmt: skip


def test_the_search_finds_the_title_of_every_issue_a_card_shows() -> None:
    ids = ["product#1", "product#2"]
    facts = _facts(_issue(1, title="Roadmap Lifecycle"), _issue(2, "closed", title="Gate stops"))
    card = _card(_page(facts, _judged({"ids": ids, "title": "G"})), "initiative-g")
    search = card.split('data-search="', 1)[1].split('"', 1)[0]
    assert "roadmap lifecycle" in search and "gate stops" in search


def _values(card: str) -> dict[str, str]:
    return dict(re.findall(r'data-f-([a-z]+)="([^"]*)"', card.split(">", 1)[0]))


def test_each_card_carries_its_progress_ranking_parking_and_sources() -> None:
    page = _filterable()
    assert _values(_card(page, "initiative-alpha")) == {
        "progress": "open", "stage": "planned", "ranking": "ranked", "parking": "not-parked",
        "source": "group",
    }  # fmt: skip
    assert _values(_card(page, "initiative-beta"))["parking"] == "parked"
    assert _values(_card(page, "initiative-old"))["progress"] == "completed"
    joined = _values(_card(page, "initiative-product-demo"))
    assert joined["source"] == "epic chart" and joined["ranking"] == "unranked"


def test_the_bar_offers_the_values_the_page_holds_and_the_two_built_in_views() -> None:
    page = _filterable()
    bar = re.search(r'<div class="fbar".*?</ul></div>', page, re.S)
    assert bar is not None
    dims = {
        d: re.findall(r'<li data-value="([a-z-]+)"( data-held)?>', body)
        for d, body in re.findall(r'<li data-dim="([a-z]+)"[^>]*><ul>(.*?)</ul>', bar[0])
    }
    assert [v for v, h in dims["progress"] if h] == ["open", "completed"]
    assert [v for v, h in dims["progress"] if not h] == ["awaiting-design", "unknown"]
    assert [v for v, h in dims["source"] if h] == ["epic", "chart", "group"]
    assert [v for v, h in dims["parking"] if h] == ["parked", "not-parked"]
    views = re.findall(r"<li data-view ([^>]*)>([^<]*)</li>", bar[0])
    assert views == [
        ('data-f-parking="parked"', "Parked"), ('data-f-ranking="unranked"', "Unranked"),
    ]  # fmt: skip
    assert 'aria-label="Filter the initiatives"' in bar[0]


FILTERED = """
const page = %s;
function load(hash, opts) {
  opts = opts || {};
  const main = new El("main", {}, fromHtml(page));
  const body = new El("body", { "data-scope": "team-product", "data-page": "roadmap" }, [main]);
  const store = opts.store || { data: {},
                  getItem(k) { return k in this.data ? this.data[k] : null; },
                  setItem(k, v) { this.data[k] = String(v); } };
  const p = openPage(body, %s, Object.assign({ storage: store, hash: hash || "" }, opts));
  p.settle();
  p.body = body;
  p.group = (rank) => body.querySelector('div.rank-group[data-rank="' + rank + '"]');
  p.card = (id) => body.querySelector("article#" + id);
  p.store = store;
  p.section = (id) => body.querySelector("details#" + id);
  p.toggle = (id) => p.click(p.section(id).firstElementChild);
  p.clear = () => p.click(body.querySelector("button.fbar-clear"));
  p.search = (text) => {
    const q = body.querySelector("input.fbar-q");
    q.value = text;
    q.fire("input", { target: q });
  };
  // The page loaded again at its address, its history entry kept (a reload).
  p.reload = () => {
    p.scroll(p.window.scrollY + 1);
    p.settle();
    return load(p.location.hash, { store: store, navigation: "reload", state: p.history.state });
  };
  return p;
}
"""


def _filtered(scenario: str) -> None:
    from fr.triage.components import PAGE_SCRIPT
    from fr.triage.filters import FILTER_SCRIPT
    from fr.triage.inspector import ADDRESS_SCRIPT
    from fr.triage.roadmap_render import SCRIPT

    script = ADDRESS_SCRIPT + SCRIPT + FILTER_SCRIPT + PAGE_SCRIPT + "frAddress.settle();"
    main = _main(_filterable())
    run_node(DOM + FILTERED % (json.dumps(main), json.dumps(script)) + scenario)


@needs_node
def test_a_rank_with_no_card_shown_is_hidden_and_comes_back() -> None:
    _filtered("""
const p = load("#parking=parked");
assert.ok(p.card("initiative-alpha").hidden, "the filter hides Alpha");
assert.ok(p.group(1).hidden, "and rank 1 with it");
assert.ok(!p.group(2).hidden && !p.card("initiative-beta").hidden);
const none = (id) => p.body.querySelector("details#" + id + " p[data-f-empty]");
assert.ok(!none("unranked").hidden, "a section whose every card is hidden says so");
assert.ok(none("ranked").hidden, "one that still shows a card does not");
p.click(p.body.querySelector("button.fbar-clear"));
assert.ok(!p.group(1).hidden && !p.card("initiative-alpha").hidden, "back once cleared");
assert.ok(none("unranked").hidden);
""")


@needs_node
def test_a_link_to_a_card_a_filter_or_the_closed_section_hides_shows_it() -> None:
    _filtered("""
const p = load("#parking=parked");
assert.ok(p.group(1).hidden);
p.go("#initiative-alpha");
p.settle();
assert.ok(!p.card("initiative-alpha").hidden && !p.group(1).hidden, "the filter is cleared");
const completed = p.body.querySelector("details#completed");
assert.ok(!completed.open, "Completed starts closed");
p.go("#initiative-old");
p.settle();
assert.ok(completed.open, "a link into it opens it");
assert.ok(p.card("initiative-old").scrolled, "and scrolls to the card");
""")


@needs_node
def test_a_closed_section_opens_while_the_filters_show_a_card_in_it() -> None:
    _filtered("""
const kept = (p) => JSON.stringify(Object.keys(p.store.data).filter((k) => k.includes(":fold:"))
  .map((k) => [k, JSON.parse(p.store.data[k]).open]));
const p = load("#progress=completed");
assert.ok(p.section("completed").open && !p.card("initiative-old").hidden, "at the address");
const before = kept(p);
p.clear();
assert.ok(!p.section("completed").open, "closed again once the filter is gone");
p.search("old");
assert.ok(p.section("completed").open, "a search opens it");
p.search("old and nothing");
assert.ok(!p.section("completed").open, "no match, nothing to open");
p.search("old");
p.clear();
assert.ok(!p.section("completed").open);
assert.strictEqual(kept(p), before, "the reader's own choice is as it was");
const q = load("#progress=open");
assert.ok(!q.section("completed").open, "a filter that matches nothing in it opens nothing");
""")


@needs_node
def test_a_section_the_reader_left_closed_opens_for_a_match_also_after_a_reload() -> None:
    _filtered("""
const own = (p, id) => JSON.parse(p.store.data["fr-triage:team-product:roadmap:fold:" + id]).open;
let p = load("");
p.toggle("completed"); p.toggle("completed"); p.toggle("ranked");
assert.ok(!own(p, "completed") && !own(p, "ranked"));
p.search("old");
p = p.reload();
assert.ok(p.section("completed").open, "the address's search opens it on a reload");
assert.ok(!own(p, "completed"), "and stores nothing");
assert.ok(!p.section("ranked").open, "a section with no match stays as the reader left it");
p.search("alpha");
assert.ok(p.section("ranked").open && !p.section("completed").open);
p.clear();
assert.ok(!p.section("ranked").open && !p.section("completed").open);
p = p.reload();
assert.ok(!p.section("ranked").open && !p.section("completed").open, "nothing is left over");
""")


@needs_node
def test_a_section_the_reader_closes_while_filtered_stays_closed_until_the_filter_goes() -> None:
    _filtered("""
let p = load("");
p.search("ol");
assert.ok(p.section("completed").open);
p.toggle("completed");
p.search("old");
assert.ok(!p.section("completed").open, "another letter does not open it again");
p = p.reload();
assert.ok(!p.section("completed").open, "nor does a reload");
p.search("ol");
assert.ok(!p.section("completed").open, "nor a letter after the reload");
p.clear();
assert.ok(!p.section("completed").open);
p.search("old");
assert.ok(p.section("completed").open, "a new search starts over");
p.toggle("completed"); p.toggle("completed");
p.clear();
assert.ok(p.section("completed").open, "one the reader opened is the reader's");
p = load("", { store: p.store });
assert.ok(p.section("completed").open, "and is remembered");
p.search("alpha");
assert.ok(p.section("completed").open, "a section the reader opened is never closed by a filter");
""")


@needs_node
def test_a_link_into_a_section_a_filter_opened_keeps_it_open() -> None:
    _filtered("""
const p = load("#progress=completed");
p.go("#initiative-old");
p.settle();
assert.ok(p.section("completed").open);
p.clear();
assert.ok(p.section("completed").open, "the link opened it for this visit");
""")


@needs_node
def test_a_section_count_stays_the_number_it_holds_while_the_bar_filters() -> None:
    """Only Issues, Overview and Origins count `total (matching)` (spec
    2027-01-batch-issue-filters R9): the bar they share leaves Roadmap's counts as written."""
    _filtered("""
const ids = ["ranked", "unranked", "completed"];
const counts = (p) => ids.map((id) => p.section(id).querySelector("summary .count").textContent);
const p = load("");
const before = counts(p);
p.search("old");
assert.deepStrictEqual(counts(p), before, "a search leaves them");
p.clear();
const q = load("#parking=parked");
assert.deepStrictEqual(counts(q), before, "and so does a filter");
""")

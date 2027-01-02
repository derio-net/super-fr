"""The Issues page's one list (spec 2027-01-batch-issue-filters R2, R5-R8): each issue's group by
R2's order, its state, the reason a parked one shows and the values its row carries."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from fr.triage.issue_list import (
    AWAITING,
    DEBT,
    DUPLICATES,
    OTHER,
    PARKED,
    UNRANKED,
    issue_group,
    issue_state,
    parking_reason,
    tier_list,
)
from fr.triage.model import Facts, Judgement, Judgements

from tests.unit.triage_board_fixtures import REPO, facts, issue, j, judgements, pr
from tests.unit.triage_debt_fixtures import digest, figures

OWED = ["fr:owed"]
AWAITING_LABEL = ["fr:awaiting-live"]
TIERS = (1, 2)


def _one(**kw: object) -> tuple[Facts, object]:
    f = facts([issue(1, **kw)])
    return f, f.issues[0]


def _group(judgement: Judgement | None, **kw: object) -> str:
    f, i = _one(**kw)
    return issue_group(i, judgement, f, TIERS)  # type: ignore[arg-type]


def _j(tier: int = 1, **kw: object) -> Judgement:
    return Judgement.model_validate(j(tier, **kw))


@pytest.mark.parametrize(
    ("judged", "kw", "group", "why"),
    [
        (_j(), {"labels": [*AWAITING_LABEL, *OWED]}, AWAITING, "awaiting live before owed"),
        (_j(kind="parked"), {"labels": OWED}, DEBT, "owed before parked"),
        (_j(kind="parked", duplicate_of="widgets#9"), {}, DUPLICATES, "a duplicate before parked"),
        (_j(kind="parked"), {"state": "closed"}, tier_list(1), "parked only while open"),
        (_j(kind="parked"), {}, PARKED, "an open parked issue"),
        (_j(2), {}, tier_list(2), "a judged issue in its tier"),
        (_j(7), {}, OTHER, "a tier the ranking does not hold"),
        (None, {}, UNRANKED, "open, unjudged and admitted"),
        (None, {"author_association": "NONE", "author": "stranger"}, OTHER, "not admitted"),
        (None, {"state": "closed"}, OTHER, "closed and unjudged"),
        (_j(duplicate_of="widgets#9"), {"state": "closed"}, DUPLICATES, "a closed duplicate"),
    ],
)
def test_each_issue_is_in_the_first_group_of_r2_that_applies(
    judged: Judgement | None, kw: dict[str, object], group: str, why: str
) -> None:
    assert _group(judged, **kw) == group, why


def test_a_debt_report_is_debt_before_its_tier() -> None:
    f = facts([digest(3, figures())], config={"example-org/widgets": {}})
    assert issue_group(f.issues[0], _j(), f, TIERS) == DEBT


@pytest.mark.parametrize(
    ("kw", "state"),
    [
        ({"labels": AWAITING_LABEL}, "awaiting-live"),
        ({"state": "closed", "labels": AWAITING_LABEL}, "done"),
        ({"state": "closed"}, "done"),
        ({"prs": [pr(40, "fix/x", state="MERGED")]}, "done"),
        ({"prs": [pr(40, "fix/x")]}, "not-done"),
        ({}, "not-done"),
    ],
)
def test_an_issue_has_one_state(kw: dict[str, object], state: str) -> None:
    _, i = _one(**kw)
    assert issue_state(i) == state  # type: ignore[arg-type]


def test_an_open_issue_whose_pr_merged_is_not_done_while_a_sub_issue_is_unfinished() -> None:
    merged = pr(40, "fix/x", state="MERGED")
    native = {"state": "open", "complete": True, "children": {"example-org/widgets#2": "open"}}
    i = facts([issue(1, prs=[merged], native=native)], schema=26).issues[0]
    assert issue_state(i) == "not-done"


@pytest.mark.parametrize(
    ("judged", "state", "reason"),
    [
        (_j(kind="parked", note="Later <b>", detail="d"), "open", ("note", "Later <b>")),
        (_j(kind="parked", detail="Waits on X"), "open", ("detail", "Waits on X")),
        (_j(kind="parked"), "open", ("none", "")),
        (_j(kind="parked", note=" \n", detail=" Waits on X\n"), "open", ("detail", "Waits on X")),
        (_j(kind="parked", note=" Later ", detail="d"), "open", ("note", "Later")),
        (_j(kind="parked", note=" ", detail="\t"), "open", ("none", "")),
        (_j(kind="parked", note="n"), "closed", None),
        (_j(note="n"), "open", None),
        (None, "open", None),
    ],
)
def test_a_parked_issue_says_why_in_the_rankings_own_words(
    judged: Judgement | None, state: str, reason: tuple[str, str] | None
) -> None:
    _, i = _one(state=state)
    assert parking_reason(i, judged) == reason  # type: ignore[arg-type]


# ------------------------------------------------------------------ the page (render.py)

GEARS = "example-org/gears"


def scope(*, several: bool = True, empty_tier: bool = False) -> tuple[Facts, Judgements]:
    """One issue of each group of the list, a debt report, two repos (or one) and two open pull
    requests, the first conflicting: the fixture of the render tests and of the script's tests
    under node. *empty_tier*: the ranking also holds a tier 3 no issue is in."""
    issues = [
        issue(1, title="alpha core", created_at="2026-09-01T00:00:00Z"),
        issue(2, title="beta ui", labels=["fr:in-progress"], created_at="2026-09-03T00:00:00Z"),
        issue(3, state="closed", title="gamma done", created_at="2026-09-02T00:00:00Z"),
        issue(4, title="delta later"),
        issue(5, title="epsilon walk", labels=["fr:awaiting-live", "fr:owed"]),
        issue(6, title="zeta new"),
        issue(7, title="eta twin"),
        issue(8, title="theta owed", labels=["fr:owed"]),
        issue(10, title="", author="stranger", author_association="NONE"),
        issue(11, state="closed", title="kappa closed unjudged"),
        issue(12, title="lambda reasonless"),
        issue(13, title="mu detail"),
        digest(14, figures()),
    ]
    if several:
        issues.append(issue(9, repo=GEARS, title="iota gears", url=f"{GEARS_URL}/issues/9"))
    prs = [
        pr(20, "fix/a", title="pull twenty", mergeable="CONFLICTING"),
        pr(21, "fix/b", title="pull twenty-one", checks={"pass": 0, "fail": 1, "pending": 0},
           created_at="2026-09-30T00:00:00Z"),
    ]  # fmt: skip
    f = facts(issues, prs=prs, config={REPO: {}}, **({"repos": [REPO, GEARS]} if several else {}))
    judged = {
        "widgets#1": j(1, severity="high", theme="core"),
        "widgets#2": j(2, theme="ui", cx="M", severity="low"),
        "widgets#3": j(1, theme="core"),
        "widgets#4": j(2, kind="parked", note="Waits on <b>the</b> `release` #2", detail="d"),
        "widgets#5": j(1),
        "widgets#7": j(1, duplicate_of="widgets#1"),
        "widgets#12": j(2, kind="parked"),
        "widgets#13": j(2, kind="parked", detail="Blocked upstream"),
    }
    if several:
        judged["gears#9"] = j(2, theme="ui", kind="feature")
    tiers = [{"n": 1, "title": "Now"}, {"n": 2, "title": "Later"}]
    if empty_tier:
        tiers.append({"n": 3, "title": "Someday"})
    return f, judgements(judged, tiers=tiers)


GEARS_URL = f"https://github.com/{GEARS}"


def _render(several: bool = True) -> str:
    from fr.triage.render import render_issues

    return render_issues(*scope(several=several))


def _rows(page: str) -> dict[str, str]:
    """Each row's opening tag and summary, by key."""
    return {
        m[1]: m[0]
        for m in re.finditer(r'<details class="row" data-key="([^"]+)".*?</summary>', page, re.S)
    }


def test_every_issue_of_the_facts_is_in_exactly_one_row_in_the_group_of_r2() -> None:
    page = _render()
    f, _ = scope()
    keys = re.findall(r'<details class="row" data-key="([^"]+)"', page)
    issues = sorted(i.key for i in f.issues)
    assert sorted(k for k in keys if not k.endswith(("#20", "#21"))) == issues, "each once"
    groups = dict(re.findall(r'<details class="row" data-key="([^"]+)"[^>]*data-list="([^"]+)"',
                             page))  # fmt: skip
    assert groups == {
        "widgets#6": UNRANKED, "widgets#1": tier_list(1), "widgets#3": tier_list(1),
        "widgets#2": tier_list(2), "gears#9": tier_list(2), "widgets#4": PARKED,
        "widgets#12": PARKED, "widgets#13": PARKED, "widgets#5": AWAITING,
        "widgets#7": DUPLICATES, "widgets#8": DEBT, "widgets#14": DEBT, "widgets#10": OTHER,
        "widgets#11": OTHER, "widgets#20": "prs", "widgets#21": "prs",
    }  # fmt: skip
    for group in (UNRANKED, tier_list(1), tier_list(2), PARKED, AWAITING, DUPLICATES, DEBT,
                  OTHER, "backlog-by-tier", "prs"):  # fmt: skip
        assert page.count(f'<details id="{group}" class="fold"') == 1, group
    assert "<template data-record=" not in page, "every issue has a row: no template"


def test_a_group_other_than_a_tier_or_unranked_is_written_only_when_it_holds_an_issue() -> None:
    from fr.triage.render import render_issues

    page = render_issues(facts([issue(1)]), judgements({"widgets#1": j(2)}))
    ids = re.findall(r'<details id="((?:backlog-tier|parked|awaiting|duplicates|issue-debt|other)'
                     r'[^"]*)" class="fold"', page)  # fmt: skip
    assert ids == [UNRANKED, tier_list(1), tier_list(2)]


def test_each_row_carries_the_values_of_the_new_filters() -> None:
    rows = _rows(_render())

    def values(key: str) -> dict[str, str]:
        return dict(re.findall(r'data-f-([a-z]+)="([^"]*)"', rows[key]))

    five = values("widgets#5")
    assert (five["state"], five["debt"], five["parked"]) == ("awaiting-live", "owed", "no")
    assert values("widgets#3")["state"] == "done" and values("widgets#1")["state"] == "not-done"
    assert (
        values("widgets#4")["parked"] == "reason" and values("widgets#12")["parked"] == "no-reason"
    )
    assert values("widgets#4")["kind"] == "parked" and values("gears#9")["kind"] == "feature"
    assert values("widgets#7")["duplicates"] == "judged"
    assert values("widgets#1")["duplicates"] == "has"
    assert values("widgets#14")["debt"] == "report" and values("widgets#6")["debt"] == "none"
    assert values("gears#9")["repo"] == "example-org/gears"
    assert values("widgets#6")["tier"] == "unranked"
    for unjudged in ("widgets#10", "widgets#11"):
        assert values(unjudged)["tier"] == "not-set", "not admitted, or closed: no tier"
    assert 'data-f-repo="' not in _render(several=False), "one repo: no repo filter"


def test_a_possible_duplicate_carries_its_value() -> None:
    from fr.triage.render import render_issues

    f = facts([issue(1, title="deliver gate refuses the plan"),
               issue(2, title="deliver gate refuses the plan again")])  # fmt: skip
    rows = _rows(render_issues(f, judgements({})))
    assert all('data-f-duplicates="possible"' in r for r in rows.values())


def test_a_parked_row_says_why_in_plain_text_of_the_rankings_words() -> None:
    rows = _rows(_render())
    note = rows["widgets#4"]
    assert (
        '<span class="why"><span class="by">Ranking\'s note:</span> Waits on &lt;b&gt;the'
        "&lt;/b&gt; <code>release</code> #2</span>"
    ) in note, "the note before the detail, its markup inert, no link"
    assert "Ranking's detail:</span> Blocked upstream" in rows["widgets#13"]
    assert '<span class="why none">No reason recorded</span>' in rows["widgets#12"]
    assert "why" not in rows["widgets#1"]
    for key, row in rows.items():
        summary = row.split("<summary>", 1)[1]
        assert summary.count("<a ") <= 1, f"one link in {key}'s summary: its number"
    assert 'data-search="widgets#4 #4 delta later core waits on' in note, "the search finds it"


def test_a_row_whose_note_is_blank_shows_the_detail_and_is_filtered_as_with_a_reason() -> None:
    from fr.triage.render import render_issues

    f = facts([issue(1), issue(2)])
    judged = {"widgets#1": j(2, kind="parked", note="  ", detail=" Blocked "),
              "widgets#2": j(2, kind="parked", note=" \n ")}  # fmt: skip
    rows = _rows(render_issues(f, judgements(judged)))
    assert "Ranking's detail:</span> Blocked</span>" in rows["widgets#1"]
    assert 'data-f-parked="reason"' in rows["widgets#1"]
    assert '<span class="why none">No reason recorded</span>' in rows["widgets#2"]
    assert 'data-f-parked="no-reason"' in rows["widgets#2"]


def test_no_id_occurs_twice_on_the_issues_page_of_several_repos() -> None:
    ids = re.findall(r'\sid="([^"]*)"', _render())
    assert [i for i in set(ids) if ids.count(i) > 1] == []


def test_a_list_with_no_issue_says_so() -> None:
    from fr.triage.render import render_issues

    page = render_issues(facts([], prs=[pr(20, "fix/a")]), judgements({}))
    listed = page[page.index('<details id="backlog-by-tier"') : page.index('<details id="prs"')]
    assert '<p class="empty">No issues.</p>' in listed
    assert "No issues." not in _render(), "only where the list holds none"


def _rule(css: str, selector: str) -> str:
    """The declarations of *css*'s rule for exactly *selector*."""
    m = re.search(r"(?:^|[}\n])\s*" + re.escape(selector) + r"\s*\{([^}]*)\}", css)
    assert m, selector
    return m[1]


def test_a_count_never_wraps_and_a_row_keeps_its_left_edge_in_every_grouping() -> None:
    page = _render()
    for selector in ("details.fold > summary .count", ".decide .wave > h3 .count"):
        assert "white-space: nowrap" in _rule(page, selector), selector
    assert "border-left: 4px solid var(--sev, var(--line))" in _rule(page, "details.row")


def test_a_withheld_title_stays_withheld_in_its_row() -> None:
    row = _rows(_render())["widgets#10"]
    assert '<span class="title"><span class="quiet">title withheld</span></span>' in row


@pytest.mark.parametrize("several", [True, False])
def test_the_debt_section_links_each_repos_owed_issues_and_report_in_the_list(
    several: bool,
) -> None:
    from html import unescape

    page = _render(several=several)
    debt = page[page.index('<details id="debt"') :]
    links = [unescape(h) for h in re.findall(r'<p class="debt-list"><a href="([^"]+)">', debt)]
    only = "&repo=example-org%2Fwidgets" if several else ""
    assert links == [f"#backlog-by-tier&debt=owed,report{only}&group=none"], (
        "gears has none: no link; no grouping, so no closed group hides them"
    )
    assert "Show the 3 owed issues and debt reports in the list" in debt


def test_a_manifest_naming_parked_and_awaiting_live_still_renders_and_says_where_they_went(
    tmp_path: Path,
) -> None:
    from fr.triage.fragments import resolve_manifest
    from fr.triage.render import (
        ISSUES_GENERATED,
        ISSUES_MOVED,
        ISSUES_RENAMED,
        OVERVIEW_GENERATED,
        OVERVIEW_MOVED,
        render_issues,
        render_overview,
    )

    (tmp_path / "manifest.yaml").write_text(
        "sections: [prs, parked, awaiting-live, debt]\n", encoding="utf-8"
    )
    resolved = resolve_manifest(tmp_path, ISSUES_GENERATED, ISSUES_MOVED, ISSUES_RENAMED)
    page = render_issues(*scope(), resolved=resolved)
    for old in ("parked", "awaiting-live"):
        assert f"manifest names `{old}`, now a group of the issue list, `backlog`" in page
    assert page.index('<details id="prs"') < page.index('<details id="backlog-by-tier"')
    assert page.index('<details id="backlog-by-tier"') < page.index('<details id="debt"')
    overview = render_overview(
        *scope(), resolved=resolve_manifest(tmp_path, OVERVIEW_GENERATED, OVERVIEW_MOVED)
    )
    for old in ("parked", "awaiting-live"):
        assert f"manifest names `{old}`, which is now on the Issues page; skipped" in overview

"""The board's decision views (wave-driver R16-R20; Test Plan 8 and 13; spec
2026-12-batch-triage-shell R11-R15).

Pure render over constructed facts: Overview's Needs you now, Active waves, Next up, Other
unfinished waves, Since last report and All batches, in that order, with everything the
board showed before still present. The scripts' behaviour is unit-tested under node and seen
in the browser evidence; here the markup they act on is asserted.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from typing import Any

import pytest
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.triage.batch_drive import drive_pass
from fr.triage.model import Facts, Judgements
from fr.triage.render import render_issues, render_overview, wave_table
from fr.triage.snapshot import diff_snapshots, take_snapshot
from fr.triage.views import (
    active_waves,
    batch_stages,
    drive_snapshot,
    needs_you,
    next_up,
)

from tests.unit.triage_board_fixtures import (
    REPO,
    URL,
    batch,
    busy,
    dispatch,
    element_by_id,
    facts,
    healthy,
    issue,
    j,
    judgements,
    pr,
)


def _section(page: str, sid: str) -> str:
    return element_by_id(page, sid)


def _needs(page: str) -> list[tuple[str, str]]:
    return re.findall(r'data-need="([a-z-]+)" data-ref="([^"]*)"', _section(page, "needs-you-now"))


def _both_waves(page: str) -> str:
    """Active waves and Other unfinished waves, the two sections that hold wave blocks."""
    return _section(page, "waves") + _section(page, "other-waves")


# -------------------------------------------------------------- the order (R20)


def _order(page: str, *needles: str) -> list[int]:
    return [page.index(n) for n in needles]


def _with_pattern() -> tuple[Facts, Judgements]:
    f, jd = busy()
    pattern = {"title": "Shared cause", "ids": ["widgets#3"], "body": "one `root` cause"}
    return f, Judgements.model_validate(
        {**jd.model_dump(mode="json", by_alias=True), "patterns": [pattern]}
    )


def test_overview_is_ordered_needs_waves_next_then_the_closed_folds() -> None:
    page = render_overview(*_with_pattern())
    at = _order(
        page,
        'class="mast"',
        'id="needs-you-now"',
        'id="waves"',
        'id="next-up"',
        'id="other-waves"',
        'id="since-last-report"',
        'id="batches"',
    )
    assert at == sorted(at) and len(set(at)) == len(at)


def test_the_issues_page_is_ordered_tiers_features_parked_patterns_then_prs() -> None:
    page = render_issues(*_with_pattern())
    at = _order(
        page,
        'class="mast"',
        'id="backlog-by-tier"',
        'id="ranked-features"',
        'id="parked"',
        'id="patterns"',
        'id="prs"',
    )
    assert at == sorted(at) and len(set(at)) == len(at)


@pytest.mark.parametrize(
    ("render_page", "sids"),
    [
        (render_issues, ("backlog-by-tier", "ranked-features", "parked", "patterns", "prs")),
    ],
)
def test_the_issues_page_sections_are_closed_folds_with_their_count(
    render_page: Any, sids: tuple[str, ...]
) -> None:
    page = render_page(*_with_pattern())
    for sid in sids:
        m = re.search(rf'<details id="{sid}" class="fold"([^>]*)>(.*?)</summary>', page, re.S)
        assert m, sid
        assert "open" not in m.group(1), sid
        assert re.search(r'<span class="count">\d+</span>', m.group(2)), sid


def test_overview_opens_needs_waves_and_next_up_and_closes_the_rest() -> None:
    """R11: three open folds, then three closed ones, each a heading that carries its set."""
    page = render_overview(*_with_pattern())
    for sid, title, open_ in (
        ("needs-you-now", "Needs you now", True),
        ("waves", "Active waves", True),
        ("next-up", "Next up", True),
        ("other-waves", "Other unfinished waves", False),
        ("since-last-report", "Since last report", False),
        ("batches", "All batches", False),
    ):
        state = " open" if open_ else ""
        assert re.search(
            rf'<details id="{sid}" class="fold" data-rev="[0-9a-f]{{12}}"{state}><summary>'
            rf"<h2>{title}</h2>",
            page,
        ), sid


def test_the_issues_debt_section_is_a_closed_fold_with_a_heading() -> None:
    page = render_issues(*busy())
    assert re.search(r'<details id="debt" class="fold"><summary><h2>Debt</h2>', page)


def test_the_backlog_has_one_nested_fold_per_tier_and_unranked_with_the_filter_bar_inside() -> None:
    page = render_issues(*busy())
    start = page.index('<details id="backlog-by-tier"')
    end = page.index('id="ranked-features"')
    backlog = page[start:end]
    assert backlog.index('id="q"') < backlog.index('data-tier="unranked"')
    assert 'id="q"' not in page[:start] and 'id="q"' not in page[end:]
    ids = re.findall(r'<details id="(backlog-tier-[^"]+)" class="fold"', backlog)
    assert ids == ["backlog-tier-unranked", "backlog-tier-1", "backlog-tier-2"]
    assert '<details id="backlog-tier-1" class="fold" open' not in backlog


def test_everything_the_board_showed_before_is_still_there() -> None:
    f, jd = busy()
    backlog, issues = render_overview(f, jd), render_issues(f, jd)
    for needle in ('class="mast"', 'id="batches"', "<h1>Overview</h1>", '<footer class="foot">'):
        assert needle in backlog, needle
    for needle in (
        'class="mast"',  # masthead and its counts
        'id="q"',  # the filter bar
        'id="prs"',  # PRs
        'data-tier="unranked"',  # unranked
        'data-tier="1"',
        'data-tier="2"',
        "Issues",
        '<footer class="foot">',
    ):
        assert needle in issues, needle
    for key in ("widgets#3", "widgets#9", "widgets#13"):
        assert f'data-key="{key}"' in issues, key
    # the lists moved to their own page (triage-pages-ux R4)
    assert issues.index('data-tier="unranked"') < issues.index('id="prs"')
    assert 'data-tier="unranked"' not in backlog


# ------------------------------------------------------- since last report (R17)


def test_the_first_render_says_there_is_no_earlier_snapshot() -> None:
    page = render_overview(*busy())
    assert "No earlier snapshot" in _section(page, "since-last-report")


def _changed() -> tuple[Facts, Judgements, str]:
    f, jd = busy()
    before = take_snapshot(f, jd, acceptance={"row-a": "skipped"})
    merged = pr(11, "feat/batch-b-draft", state="MERGED")
    issues = [i.model_dump(mode="json") for i in f.issues]
    for d in issues:
        if d["number"] in (3, 4):
            d.update(state="closed", prs=[merged.copy()])
    issues.append(issue(14))
    f2 = facts(issues)
    after = take_snapshot(f2, jd, acceptance={"row-a": "ci"})
    return f2, jd, render_overview(f2, jd, diff_snapshots(before, after))


def _rows(sect: str) -> list[list[str]]:
    out = []
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", sect, flags=re.S)[1:]:
        out.append(
            [re.sub(r"<[^>]+>", "", c) for c in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)]
        )
    return out


def test_since_last_report_is_a_table_of_transitions() -> None:
    _, _, page = _changed()
    sect = _section(page, "since-last-report")
    heads = re.findall(r"<th(?:\s[^>]*)?>(.*?)</th>", sect)
    assert heads == ["Change", "Item", "Before", "After"]
    rows = _rows(sect)
    assert ["Merged or closed", "widgets#3", "open", "closed"] in rows
    assert ["Merged or closed", "PR example-org/widgets#11", "open", "merged"] in rows
    assert ["Filed", "widgets#14", "", "open"] in rows
    assert ["Batch stage", "b-draft", "pr-open", "merged"] in rows
    assert ["Acceptance row", "row-a", "skipped", "ci"] in rows
    assert any(r[0] == "Figure" and r[1] == "open" for r in rows)
    assert "No earlier snapshot" not in sect and "<ul>" not in sect


def test_a_batch_row_links_to_its_card() -> None:
    _, _, page = _changed()
    sect = _section(page, "since-last-report")
    assert '<a href="#batch-b-draft">b-draft</a>' in sect
    assert sect.count('href="#batch-') == 1


# ---------------------------------------------------------- needs you now (R18)


def test_needs_you_now_lists_each_kind_and_the_unplaced_issues() -> None:
    page = render_overview(*busy(delivered=True))
    got = set(_needs(page))
    assert got == {
        ("approve-pr", "b-draft"),
        ("failing-ci", "c-red"),
        ("stale-dispatch", "widgets#8"),
        ("blocked-batch", "d-blocked"),
        ("post-merge", "a-merged"),
        ("unplaced", "widgets#7"),
        ("unplaced", "widgets#8"),
        ("unplaced", "widgets#9"),
    }


def test_every_need_row_names_and_links_its_pr_issue_or_batch() -> None:
    page = render_overview(*busy(delivered=True))
    rows = re.findall(r'<li class="need".*?</li>', _section(page, "needs-you-now"), flags=re.S)
    assert len(rows) == 8
    for row in rows:
        assert re.search(r'<a href="(https://[^"]+|#batch-[a-z-]+)"', row), row
    ready = next(r for r in rows if 'data-need="approve-pr"' in r)
    assert "https://github.com/example-org/widgets/pull/11" in ready and "PR #11" in ready
    unplaced = next(r for r in rows if 'data-ref="widgets#9"' in r)
    assert "https://github.com/example-org/widgets/issues/9" in unplaced
    assert 'href="#batch-d-blocked"' in next(r for r in rows if 'data-need="blocked-batch"' in r)


def test_a_healthy_board_needs_nothing() -> None:
    page = render_overview(*healthy())
    assert _needs(page) == []
    sect = _section(page, "needs-you-now")
    assert "Nothing needs you now" in sect and 'class="need-group"' not in sect


def _groups(page: str) -> list[tuple[str, int, int, str | None]]:
    """Each Needs you now group: its label, its count, the rows it shows, and the label of
    its "Show all" (None without one)."""
    out = []
    sect = _section(page, "needs-you-now")
    for m in re.finditer(r'<div class="need-group" data-label="[^"]*">', sect):
        group = _div_at(sect[m.start() :])
        label, count = re.search(  # type: ignore[union-attr]
            r'<h3>(.*?) <span class="count">(\d+)</span></h3>', group
        ).groups()
        head = group.split('<details id="needs-all-', 1)[0]
        more = re.search(r'<details id="needs-all-[^"]+" class="show-all" data-remember>'
                         r"<summary>(Show all \d+)</summary>", group)  # fmt: skip
        out.append((label, int(count), head.count('<li class="need"'), more and more.group(1)))
    return out


def _div_at(text: str) -> str:
    """The `div` *text* starts with, nested `div`s counted."""
    depth = 0
    for t in re.finditer(r"<(/?)div\b", text):
        depth += -1 if t.group(1) else 1
        if depth == 0:
            return text[: t.end() + 1]
    raise AssertionError("the group never closes")


def _needing(rows: list[tuple[str, str]]) -> Any:
    """`needs_you` patched to return one Need per `(kind, ref)` of *rows*, in order."""
    from fr.triage.views import Need

    return lambda *a, **k: [Need(kind, ref, f"{kind} {ref}", None) for kind, ref in rows]


def test_needs_you_now_groups_rows_by_label_in_the_order_of_their_first_rows(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """R12: `ledger-unread` and `gated-unread` share a label, so they are one group; the
    groups come in the order their first rows have; each shows 5 rows, the rest behind
    "Show all <n>", and no control for a group of 5 or fewer."""
    from fr.triage import render

    rows = [("needs-tester", f"t{n}") for n in range(7)]
    rows[1:1] = [("ledger-unread", "l1")]
    rows += [("gated-unread", "g1"), ("approve-pr", "p1")]
    rows += [("ledger-unread", f"l{n}") for n in range(2, 6)]
    monkeypatch.setattr(render, "needs_you", _needing(rows))
    page = render_overview(*healthy())
    assert _groups(page) == [
        ("Needs you · Tester", 7, 5, "Show all 7"),
        ("Gate labels unread", 6, 5, "Show all 6"),
        ("Label a green PR approved-fr", 1, 1, None),
    ]
    sect = _section(page, "needs-you-now")
    assert 'id="needs-all-needs-you-tester"' in sect and 'id="needs-all-gate-labels-unread"' in sect
    # every row is there once, and the section counts them all
    assert sorted(_needs(page)) == sorted(rows)
    assert re.search(r'<h2>Needs you now</h2> <span class="count">14</span>', sect)


def test_a_group_of_exactly_five_has_no_show_all(monkeypatch: pytest.MonkeyPatch) -> None:
    from fr.triage import render

    monkeypatch.setattr(render, "needs_you", _needing([("unplaced", f"w#{n}") for n in range(5)]))
    page = render_overview(*healthy())
    assert _groups(page) == [("Unplaced issue", 5, 5, None)]
    assert "needs-all-" not in page


def test_needs_you_reads_the_same_facts_the_driver_reads() -> None:
    f, jd = busy()
    plan = drive_pass(drive_snapshot(f, jd))
    driver_blocked = {a.batch for a in plan.actions if a.kind == "blocked"}
    driver_failing = {a.batch for a in plan.actions if a.kind == "warn"}
    rows = needs_you(f, jd)
    assert {r.ref for r in rows if r.kind == "blocked-batch"} == driver_blocked == {"d-blocked"}
    assert {r.ref for r in rows if r.kind == "failing-ci"} == driver_failing == {"c-red"}


def test_removing_the_driver_signal_removes_the_row() -> None:
    """The failing-CI row is the driver's `warn`: with green checks it is gone."""
    f, jd = busy()
    green = [i.model_dump(mode="json") for i in f.issues]
    for d in green:
        for p in d["prs"]:
            p["checks"] = {"pass": 3, "fail": 0, "pending": 0}
    f2 = facts(green, config={"example-org/widgets": {"post_merge": ["make", "deploy"]}})
    assert not [r for r in needs_you(f2, jd) if r.kind == "failing-ci"]


def test_a_foreign_pr_on_a_batch_branch_needs_the_operator() -> None:
    """gh#936: the driver reports it and never merges it; the board lists it."""
    fork = pr(40, "feat/batch-x", cross_repo=True, is_draft=True)  # green: never "label it"
    f = facts([issue(1, prs=[fork])], prs=[fork])
    jd = judgements({"widgets#1": j(1)}, [batch("x", [1], wave=1, events=[dispatch("x")])])
    rows = [r for r in needs_you(f, jd) if r.kind == "foreign-pr"]
    assert [(r.ref, r.href) for r in rows] == [("x", f"{URL}/pull/40")]
    assert "opened from a fork" in rows[0].text
    assert ("foreign-pr", "x") in _needs(render_overview(f, jd))
    assert not [r for r in needs_you(f, jd) if r.kind == "approve-pr"]


def _merged_by_hand(**kw: object) -> tuple[Facts, Judgements]:
    merged = pr(10, "feat/batch-old", state="MERGED", merged_at="2026-09-01T09:00:00Z")
    f = facts(
        [issue(1, state="closed", prs=[merged])],
        config={"example-org/widgets": {"post_merge": ["make", "deploy"]}},
    )
    return f, judgements({"widgets#1": j(1)}, [batch("old", [1], events=[dispatch("old")], **kw)])


def test_an_unwaved_old_merged_batch_has_no_post_merge_row() -> None:
    f, jd = _merged_by_hand()
    assert not [r for r in needs_you(f, jd) if r.kind == "post-merge"]


def test_a_waved_merged_batch_gets_the_row_and_says_when_it_applies() -> None:
    f, jd = _merged_by_hand(wave=1)
    rows = [r for r in needs_you(f, jd) if r.kind == "post-merge"]
    assert [r.ref for r in rows] == ["old"]
    assert "it failed, or no driver is running" in rows[0].text


def test_there_is_no_operator_answer_row_because_no_deterministic_signal_exists() -> None:
    """R18's 'waiting on an operator answer' is not in the facts or the driver's
    snapshot (decision p4-operator-answer-not-derivable); a row of that kind must
    never be invented."""
    assert not [r for r in needs_you(*busy()) if r.kind == "operator-answer"]


# -------------------------------------------------------------- next up (R19)


def _free_batches() -> tuple[Facts, Judgements]:
    f = facts([issue(n) for n in range(1, 6)])
    jd = judgements(
        {f"widgets#{n}": j(tier=n, cx=cx) for n, cx in zip(range(1, 6), "XS S M S XS".split())},
        [
            batch("w2-late", [1], wave=2, after=["w1-first"], rationale="after first"),
            batch("w1-first", [2], wave=1),
            batch("w1-second", [3], wave=1, order=2),
            batch("w1-third", [4], wave=1, order=1),
            batch("w2-free", [5], wave=2),
        ],
        tiers=[{"n": n, "title": f"T{n}"} for n in range(1, 6)],
    )
    return f, jd


@pytest.mark.parametrize("ci", [{}, {"ci": "push"}])
def test_retired_release_blocks_the_whole_repo_on_the_board(ci: dict[str, str]) -> None:
    f = facts([issue(1), issue(2)], config={REPO: {"queue": {"release": "workflow", **ci}}})
    jd = judgements(
        {"widgets#1": j(), "widgets#2": j()},
        [batch("one", [1], wave=1), batch("two", [2], wave=2)],
    )
    assert not next_up(f, jd)
    assert any("release: workflow" in n.text for n in needs_you(f, jd))


def test_next_up_is_the_order_a_drive_plan_prints() -> None:
    f, jd = _free_batches()
    plan = drive_pass(drive_snapshot(f, jd, max_inflight=3))
    printed = [a.batch for a in plan.actions if a.kind == "dispatch"]
    rows = next_up(f, jd, max_inflight=3)
    assert [r.ref for r in rows if r.kind == "batch" and not r.waiting] == printed
    assert printed == ["w1-third", "w1-second", "w1-first"]


def test_next_up_carries_tier_size_dependencies_and_the_reason() -> None:
    f, jd = _free_batches()
    rows = {r.ref: r for r in next_up(f, jd, max_inflight=3)}
    first = rows["w1-first"]
    assert (first.tier, first.size, first.deps) == (2, "S", ())
    assert first.wave == "1" and "wave" not in first.reason
    late = rows["w2-late"]
    assert late.waiting and late.deps == ("w1-first",)
    assert "w1-first" in late.reason
    free = rows["w2-free"]
    assert free.waiting and "in-flight cap" in free.reason
    # the driver's own count (batch-driver-truth R1): the three it starts fill the cap
    assert "(3 of 3 in flight)" in free.reason


def test_next_up_page_rows_follow_that_order_and_features_follow_in_rank_order() -> None:
    f, jd = busy()
    page = render_overview(f, jd)
    refs = re.findall(r'data-next="([a-z]+)" data-ref="([^"]*)"', _section(page, "next-up"))
    assert refs == [
        ("batch", "e-next"),
        ("feature", "First feature"),
        ("feature", "Second feature"),
    ]
    sect = _section(page, "next-up")
    assert "most value" in sect and "/fr-goal first" in sect


@pytest.mark.parametrize(("n", "more"), [(10, None), (11, "Show all 11")])
def test_next_up_shows_ten_rows_and_puts_the_rest_behind_show_all(n: int, more: str | None) -> None:
    """R12: ten rows fit with no control; the eleventh goes behind "Show all 11"."""
    f = facts([issue(k) for k in range(1, n + 1)])
    jd = judgements(
        {f"widgets#{k}": j(1) for k in range(1, n + 1)},
        [batch(f"b{k:02}", [k], wave=1) for k in range(1, n + 1)],
    )
    sect = _section(render_overview(f, jd), "next-up")
    head = sect.split('<details id="next-up-all"', 1)[0]
    assert head.count('<li class="next"') == 10
    assert sect.count('<li class="next"') == n, "no row is dropped"
    got = re.search(r'id="next-up-all" class="show-all" data-remember><summary>(.*?)<', sect)
    assert (got and got.group(1)) == more


# ----------------------------------------------------------- closing order (R9)


def test_the_closing_order_counts_kinds_and_draws_waves_features_and_parked() -> None:
    page = render_overview(*busy())
    sect = _both_waves(page)
    counts = dict(re.findall(r'data-kind="([a-z-]+)"><b>(\d+)</b>', sect))
    assert counts == {"defect": "7", "feature": "2", "parked": "1", "unkinded": "1"}
    for header in ("Batch", "Skill", "Issues", "Why", "Size", "Depends on", "Stage"):
        assert f"<th>{header}</th>" in sect, header
    assert "needs z" in sect and "z-cancelled" in sect
    # the ranked features and the parked list are their own folds, on the Issues page
    issues = render_issues(*busy())
    features = re.search(r'<details id="ranked-features".*?</details>', issues, re.S)
    assert features and features.group(0).index("First feature") < features.group(0).index(
        "Second feature"
    )
    assert "First feature" not in sect
    parked = re.search(r'<details id="parked".*?</details>', issues, re.S)
    assert parked and "widgets#10" in parked.group(0)


def test_a_file_without_kind_renders_the_old_page_plus_empty_closing_order() -> None:
    f = facts([issue(1)])
    jd = judgements({"widgets#1": j()})
    assert 'data-kind="unkinded"><b>1</b>' in render_overview(f, jd)
    assert 'data-key="widgets#1"' in render_issues(f, jd)


# ------------------------------------------- active and other waves (shell R13, R14)


def _blocks(sect: str) -> list[str]:
    return re.findall(r'<div class="wave" id="wave-panel-([^"]+)"', sect)


def _spread() -> tuple[Facts, Judgements]:
    """Wave 1 finished (its one batch cancelled), waves 2 and 4 each with a dispatched batch,
    wave 3 with none, and one batch with no wave."""
    cancel = {"kind": "cancel", "at": "2026-10-01T12:00:00Z"}
    f = facts([issue(n) for n in range(1, 7)])
    jd = judgements(
        {f"widgets#{n}": j() for n in range(1, 7)},
        [
            batch("one", [1], wave=1, events=[dispatch("one"), cancel]),
            batch("two", [2], wave=2, events=[dispatch("two")]),
            batch("two-b", [3], wave=2),
            batch("three", [4], wave=3),
            batch("four", [5], wave=4, events=[dispatch("four")]),
            batch("loose", [6]),
        ],
    )
    return f, jd


def test_a_wave_with_a_dispatched_batch_is_active_and_a_finished_one_is_in_neither() -> None:
    f, jd = _spread()
    active, other = active_waves(jd, batch_stages(f, jd))
    assert list(active) == ["4", "2"], "highest wave first"
    assert [b.id for b in active["2"]] == ["two", "two-b"]
    assert list(other) == ["3", "none"], "the batches with no wave come last"
    page = render_overview(f, jd)
    assert _blocks(_section(page, "waves")) == ["4", "2"]
    assert _blocks(_section(page, "other-waves")) == ["3", "none"]
    assert 'id="wave-panel-1"' not in page
    assert re.search(r'<h2>Active waves</h2> <span class="count">2</span>', page)
    assert re.search(r'<h2>Other unfinished waves</h2> <span class="count">2</span>', page)


def test_each_wave_block_has_its_heading_its_summary_and_its_table() -> None:
    page = render_overview(*_spread())
    block = re.search(r'<div class="wave" id="wave-panel-2" data-wave="2">.*?</table>', page, re.S)
    assert block
    assert "<h3>Wave 2</h3>" in block.group(0)
    assert '<p class="wave-sum">1 in flight, 1 waiting</p>' in block.group(0)
    assert block.group(0).count("<tr data-batch=") == 2
    assert "<h3>No wave</h3>" in _section(page, "other-waves")


def test_wave_counts_put_every_stage_in_one_group() -> None:
    from fr.triage.batch import BATCH_STAGES
    from fr.triage.render import WAVE_COUNTS

    grouped = [s for _, stages in WAVE_COUNTS for s in stages]
    assert sorted(grouped) == sorted(BATCH_STAGES) and len(grouped) == len(set(grouped))


def test_a_wave_summary_adds_up_to_its_batches_and_leaves_out_zero_counts() -> None:
    from fr.triage.render import _wave_summary, _Waves

    stages = ["merged", "partial", "dispatched", "pr-open", "proposed", "proposed", "cancelled",
              "abandoned", "obsolete", "left-scope"]  # fmt: skip
    batches = judgements(
        {f"widgets#{n}": j() for n in range(len(stages))},
        [batch(f"b{n}", [n], wave=5) for n in range(len(stages))],
    ).batches
    w = _Waves({}, {}, {f"b{n}": s for n, s in enumerate(stages)}, frozenset({"b2"}))
    line = _wave_summary(batches, w)
    assert line == (
        "1 merged, 1 merged with issues still open, 2 in flight, 2 waiting, "
        "4 ended without merging · 1 needs you"
    )
    counts = [int(part.split(" ")[0]) for part in line.split(" · ")[0].split(", ")]
    assert sum(counts) == len(batches)
    w = _Waves({}, {}, {"b0": "merged", "b1": "merged"}, frozenset())
    assert _wave_summary(batches[:2], w) == "2 merged"


def test_a_batch_needs_you_through_its_id_its_pr_or_an_issue_key_and_counts_once() -> None:
    from fr.triage.render import _waves
    from fr.triage.views import Need

    f, jd = busy()
    needs = [
        Need("blocked-batch", "d-blocked", "t", None),
        Need("approve-pr", "example-org/widgets#11", "t", None),  # b-draft's PR
        Need("unplaced", "widgets#5", "t", None),  # c-red's issue
        Need("post-merge", "d-blocked", "t", None),  # the same batch again
        Need("unplaced", "widgets#9", "t", None),  # in no batch
    ]
    w = _waves(f, jd, needs)
    assert w.needing == {"d-blocked", "b-draft", "c-red"}
    wave2 = [b for b in jd.batches if b.wave == 2]
    assert _wave_summary_need(wave2, w) == "2 need you"


def _wave_summary_need(batches: list[Any], w: Any) -> str:
    from fr.triage.render import _wave_summary

    return _wave_summary(batches, w).split(" · ")[1]


def test_the_needs_you_count_on_a_wave_comes_from_the_rows_needs_you_now_shows() -> None:
    page = render_overview(*busy(delivered=True))
    block = re.search(r'id="wave-panel-2".*?<p class="wave-sum">([^<]*)</p>', page, re.S)
    assert block and block.group(1).endswith("· 2 need you")  # b-draft's label, c-red's CI


def test_no_active_wave_says_so_and_keeps_the_kind_toolbar() -> None:
    f = facts([issue(1), issue(2)])
    jd = judgements({"widgets#1": j(), "widgets#2": j()}, [batch("w", [1], wave=3)])
    sect = _section(render_overview(f, jd), "waves")
    assert "No active wave: no unfinished wave has a dispatched batch." in sect
    assert 'id="closing-order"' in sect and 'role="toolbar"' in sect
    assert _blocks(sect) == []


# Runs `KIND_FILTER_SCRIPT` against a small DOM: elements with attributes and children, and a
# selector engine for what the script asks (`#id`, `.class`, `tag`, `[attr]`, `[attr="v"]`,
# joined by spaces and commas).
KIND_HARNESS = """
const vm = require("vm");
const assert = require("assert");
const SCRIPT = %s;
class El {
  constructor(tag, attrs, kids) {
    this.tagName = tag.toUpperCase(); this.attrs = Object.assign({}, attrs || {});
    this.hidden = "hidden" in this.attrs; this.children = []; this.parentElement = null;
    this.listeners = [];
    const self = this;
    this.dataset = new Proxy({}, { get: (t, k) => self.attrs["data-" + k] });
    (kids || []).forEach((k) => { k.parentElement = this; this.children.push(k); });
  }
  getAttribute(n) { return n in this.attrs ? this.attrs[n] : null; }
  setAttribute(n, v) { this.attrs[n] = String(v); }
  addEventListener(t, f) { if (t === "click") { this.listeners.push(f); } }
  click() { this.listeners.forEach((f) => f({ target: this })); }
  all() { return this.children.reduce((acc, c) => acc.concat([c], c.all()), []); }
  is(simple) {
    const m = /^([a-z]+)?(?:#([\\w-]+))?(?:\\.([\\w-]+))?(?:\\[([\\w-]+)(?:="([^"]*)")?\\])?$/
      .exec(simple);
    if (m[1] && this.tagName !== m[1].toUpperCase()) { return false; }
    if (m[2] && this.attrs.id !== m[2]) { return false; }
    if (m[3] && (" " + (this.attrs.class || "") + " ").indexOf(" " + m[3] + " ") < 0) {
      return false;
    }
    if (m[4] && (!(m[4] in this.attrs) || (m[5] !== undefined && this.attrs[m[4]] !== m[5]))) {
      return false;
    }
    return true;
  }
  matches(sel) {
    return sel.split(",").some((one) => {
      const chain = one.trim().split(/\\s+/);
      if (!this.is(chain.pop())) { return false; }
      let n = this.parentElement;
      while (chain.length && n) {
        if (n.is(chain[chain.length - 1])) { chain.pop(); }
        n = n.parentElement;
      }
      return chain.length === 0;
    });
  }
  querySelectorAll(sel) { return this.all().filter((e) => e.matches(sel)); }
  querySelector(sel) { return this.querySelectorAll(sel)[0] || null; }
}
const row = (kinds) => new El("tr", { "data-kinds": kinds });
const empty = () => new El("p", { class: "quiet kinds-empty", hidden: "" });
const wave = (key, kids) => new El("div", { class: "wave", id: "wave-panel-" + key },
  [new El("table", {}, kids), empty()]);
const button = (kind) => new El("button", { "data-kind": kind, "aria-pressed": "true" });
const buttons = ["defect", "feature", "parked", "unkinded"].map(button);
const body = new El("body", {}, [
  new El("details", { id: "waves" }, [
    new El("div", { id: "closing-order" }, [new El("div", { role: "toolbar" }, buttons)]),
    wave("2", [row("defect"), row("feature")]),
  ]),
  new El("details", { id: "other-waves" }, [
    wave("3", [row("defect")]), wave("none", [row("unkinded")]),
  ]),
]);
const document = { querySelector: (s) => body.querySelector(s),
                   querySelectorAll: (s) => body.querySelectorAll(s) };
vm.runInNewContext(SCRIPT, { document: document, Array: Array });
const get = (key) => body.querySelector("#wave-panel-" + key);
const shown = (key) => get(key).querySelectorAll("tr").map((r) => !r.hidden);
const said = (key) => !get(key).querySelector("p").hidden;
"""


@pytest.mark.skipif(
    shutil.which("node") is None and not os.environ.get("CI"),
    reason="node is not installed (CI always runs it: a missing node there fails)",
)
def test_the_kind_filter_hides_rows_in_both_wave_sections_and_says_when_a_block_is_empty() -> None:
    from fr.triage.render import KIND_FILTER_SCRIPT

    scenario = """
assert.deepStrictEqual([shown("2"), shown("3"), shown("none")], [[true, true], [true], [true]]);
buttons[0].click();  // defect off
assert.deepStrictEqual([shown("2"), shown("3"), shown("none")], [[false, true], [false], [true]]);
assert.deepStrictEqual([said("2"), said("3"), said("none")], [false, true, false]);
buttons[1].click();  // feature off too
assert.deepStrictEqual([said("2"), said("3")], [true, true]);
buttons[0].click();  // defect back on
assert.deepStrictEqual([shown("2"), shown("3")], [[true, false], [true]]);
assert.deepStrictEqual([said("2"), said("3")], [false, false]);
"""
    program = KIND_HARNESS % json.dumps(KIND_FILTER_SCRIPT) + scenario
    done = subprocess.run(
        ["node", "-e", program], capture_output=True, text=True, timeout=30, check=False
    )
    assert done.returncode == 0, done.stderr


# ------------------------------------------------- the page itself (R12), no patch


def test_the_page_has_a_real_title_and_the_three_theme_variants() -> None:
    page = render_overview(*busy())
    assert re.search(r"<title>[^<]*widgets[^<]*</title>", page)
    css = re.search(r"<style>(.*?)</style>", page, flags=re.S)
    assert css is not None
    css_text = css.group(1)
    assert "prefers-color-scheme: dark" in css_text
    assert ':root[data-theme="dark"]' in css_text and ':root[data-theme="light"]' in css_text
    assert "color-scheme: light dark" in css_text


def test_the_phone_gutter_is_sixteen_pixels() -> None:
    css = re.search(r"<style>(.*?)</style>", render_overview(*busy()), flags=re.S).group(1)  # type: ignore[union-attr]
    assert "@media (max-width: 480px) { :root { --pad: 16px; } }" in css
    assert "minmax(var(--pad), 1fr) minmax(0, var(--max)) minmax(var(--pad), 1fr)" in css
    assert "padding: 0 10px" not in css


def test_render_stays_deterministic_and_escapes_new_text() -> None:
    f, jd = busy()
    assert render_overview(f, jd) == render_overview(f, jd)
    evil = judgements(
        {"widgets#1": j()},
        [batch("x", [1], wave=1, rationale="<script>alert(1)</script>")],
    )
    page = render_overview(facts([issue(1)]), evil)
    assert "<script>alert(1)</script>" not in page


def test_no_waves_says_so_and_keeps_the_toolbar() -> None:
    f = facts([issue(1)])
    page = render_overview(f, judgements({"widgets#1": j()}))
    sect = _section(page, "waves")
    assert "No active wave: no batch carries a <code>wave</code> yet." in sect
    assert 'id="closing-order"' in sect
    assert "No other unfinished wave." in _section(page, "other-waves")


# ------------------------------------------------- finished waves (triage-pages-goal R8)

CANCEL = {"kind": "cancel", "at": "2026-10-02T10:00:00Z", "reason": "no longer wanted"}
CLOSEOUT = {
    "kind": "closeout",
    "at": "2026-10-03T10:00:00Z",
    "runner": "fake",
    "handle": "h",
    "archived": 12,
}


def _stages(f: Facts, jd: Judgements) -> dict[str, str]:
    from fr.triage.batch import derive_batch_stage

    return {b.id: derive_batch_stage(b, f) for b in jd.batches}


def test_finished_waves_needs_every_batch_terminal() -> None:
    from fr.triage.views import finished_waves

    merged = pr(10, "feat/batch-c", state="MERGED")
    closed = pr(11, "feat/batch-d", state="CLOSED")
    f = facts(
        [
            issue(1),
            issue(2, state="closed", prs=[merged]),
            issue(3, prs=[closed]),
            issue(4, state="closed", prs=[merged]),
            issue(5),
        ]
    )
    jd = judgements(
        {f"widgets#{n}": j() for n in range(1, 6)},
        [
            # wave 1: cancelled + archived-by-closeout
            batch("a", [1], wave=1, events=[dispatch("a"), CANCEL]),
            batch("c", [2], wave=1, events=[dispatch("c"), CLOSEOUT]),
            # wave 2: abandoned (PR closed unmerged) + archived
            batch("d", [3], wave=2, events=[dispatch("d")]),
            batch("e", [4], wave=2, events=[dispatch("e"), CLOSEOUT]),
            # wave 3: a merged-but-unarchived batch holds the wave open
            batch("g", [2], wave=3, events=[dispatch("c")]),
            # no wave: never yields a key
            batch("z", [5], events=[dispatch("z"), CANCEL]),
        ],
    )
    done = finished_waves(jd.batches, _stages(f, jd))
    assert done == frozenset({"1", "2"})


def test_finished_waves_is_the_driver_predicate_re_exported() -> None:
    from fr.triage import batch_drive, views

    assert views.finished_waves is batch_drive.finished_waves


def test_batch_stages_derives_every_batch() -> None:
    from fr.triage.views import batch_stages

    f = facts([issue(1)])
    jd = judgements({"widgets#1": j()}, [batch("a", [1], wave=1, events=[dispatch("a")])])
    assert batch_stages(f, jd) == {"a": "dispatched"}


# ------------------------------------------------------------- the Tier column (R4)


def test_the_wave_table_has_a_tier_column_after_batch() -> None:
    page = render_overview(*busy())
    heads = re.findall(r"<th(?:\s[^>]*)?>(.*?)</th>", _section(page, "waves"))
    assert heads[:8] == [
        "Batch",
        "Tier",
        "Skill",
        "Issues",
        "Why",
        "Size",
        "Depends on",
        "Stage",
    ]


def test_the_tier_is_the_lowest_member_tier_or_a_dash() -> None:
    from fr.triage.views import batch_tier

    f = facts([issue(1), issue(2), issue(3)])
    jd = judgements({"widgets#1": j(2), "widgets#2": j(1)}, [batch("lo", [1, 2], wave=1)])
    assert batch_tier(jd.batches[0].ids, jd.issues) == 1
    assert batch_tier(["widgets#3"], jd.issues) is None
    unjudged = jd.batches[0].model_copy(update={"id": "none", "ids": ["widgets#3"]})
    rows = {r[0]: r[1] for r in _rows(wave_table([*jd.batches, unjudged], f, jd))}
    assert rows == {"lo": "1", "none": "—"}


def test_the_wave_tables_scroll_sideways_instead_of_wrapping_by_the_letter() -> None:
    from fr.triage.components import GRID_CSS

    assert "min-width" in GRID_CSS and "white-space: nowrap" in GRID_CSS
    page = render_overview(*busy())
    assert GRID_CSS in page
    assert 'class="tablewrap"' in _section(page, "waves")


# ------------------------------------------------- cancelled waves (gh#1000)


def test_a_wave_that_left_the_board_because_it_was_cancelled_is_named() -> None:
    """gh#1000: a wave of cancelled batches counts as finished and leaves Overview; the
    board says so, rather than letting it vanish."""
    cancel = {"kind": "cancel", "at": "2026-10-01T12:00:00Z"}
    f = facts([issue(1), issue(2)])
    jd = judgements(
        {"widgets#1": j(), "widgets#2": j()},
        [
            batch("a", [1], wave=1, events=[dispatch("a"), cancel]),
            batch("b", [2], wave=2, events=[dispatch("b")]),
        ],
    )
    page = render_overview(f, jd)
    sect = _section(page, "waves")
    assert 'id="wave-panel-1"' not in page
    assert "Wave 1</a> was cancelled" in sect and 'href="history.html"' in sect
    assert 'href="history.html#history-wave-panel-1">Wave 1</a>' in sect  # R12: its History tab


# ------------------------------------------------- phone width (gh#1001)


def test_the_wave_table_stacks_into_labelled_cards_at_phone_width() -> None:
    """gh#1001: eight columns in a 720px scroller still wrap ids at every hyphen at
    390px; under the phone breakpoint each row is a card and each cell names its column."""
    f, jd = busy()
    table = wave_table(jd.batches, f, jd)
    assert 'class="grid stack"' in table
    cells = re.findall(r'<td[^>]*data-label="([^"]+)"', table)
    assert cells[:8] == ["Batch", "Tier", "Skill", "Issues", "Why", "Size", "Depends on", "Stage"]
    page = render_overview(f, jd)
    assert re.search(r"@media \(max-width: 480px\) \{[^}]*table\.grid\.stack", page)


# --------------------------------------- archive PR lines are not Needs (merge-truth R9)


def test_archive_warn_is_not_a_failing_ci_need(monkeypatch: object) -> None:
    """A warn whose text starts `archive PR` is a status line the drive prints, never
    a `failing-ci` Need: the batch PR it would look up is merged, not failing."""
    from dataclasses import replace

    from fr.triage import views
    from fr.triage.batch_drive import Action

    f, jd = busy()
    real = views.drive_pass

    def _with_archive_warn(snap: object) -> object:
        plan = real(snap)  # type: ignore[arg-type]
        warn = Action("warn", "a-merged", "archive PR #77: checks pending")
        return replace(plan, actions=(*plan.actions, warn))

    monkeypatch.setattr(views, "drive_pass", _with_archive_warn)  # type: ignore[attr-defined]
    rows = needs_you(f, jd)
    assert not [r for r in rows if r.ref == "a-merged" and r.kind == "failing-ci"]
    assert {r.ref for r in rows if r.kind == "failing-ci"} == {"c-red"}


def test_held_archive_conflict_is_an_archive_conflict_need() -> None:
    """merge-truth R12: a held `archive_conflict` whose head is still the archive PR's is
    the operator's: an `archive-conflict` Need, never `failing-ci` or `merge-conflict`.
    Once the head moves, it is not."""
    merged = pr(10, "feat/batch-m", state="MERGED", merged_at="2026-10-01T09:00:00Z")
    archive = pr(30, "chore/archive-m", files=[f"{ARTIFACT_ROOT}/runs/r-m.yaml"])
    closeout = {"kind": "closeout", "at": "2026-10-01T10:00:00Z", "runner": "fake",
                "handle": "c", "run": "r-m", "archive": "chore/archive-m"}  # fmt: skip
    held = {"kind": "archive_conflict", "at": "2026-10-01T11:00:00Z", "head": "sha-30",
            "pr": 30, "delivered": "held"}  # fmt: skip
    f = facts([issue(1, state="closed", prs=[merged])], prs=[archive])
    jd = judgements({"widgets#1": j(1)},
                    [batch("m", [1], wave=1, events=[dispatch("m"), closeout, held])],
                    schema=11)  # fmt: skip
    rows = needs_you(f, jd)
    (need,) = [r for r in rows if r.kind == "archive-conflict"]
    assert need.ref == "m" and "PR #30" in need.text and need.href == f"{URL}/pull/30"
    assert not [r for r in rows if r.kind in ("failing-ci", "merge-conflict")]
    moved = facts([issue(1, state="closed", prs=[merged])],
                  prs=[{**archive, "head_oid": "sha-new"}])  # fmt: skip
    assert not [r for r in needs_you(moved, jd) if r.kind == "archive-conflict"]


def test_the_board_plan_blocks_a_batch_with_an_untrusted_member() -> None:
    """Triage-intake R6: `drive_snapshot` fills `rejected`, so the board and `drive --plan`
    show the batch blocked, as the live pass does."""
    from fr.triage.model import Facts as _Facts

    f, jd = busy()
    stages = drive_snapshot(f, jd).stages
    proposed = next(b for b in jd.batches if stages[b.id] == "proposed" and b.after == [])
    data = f.to_json()
    member = next(
        i for i in data["issues"] if f"{i['repo'].split('/')[1]}#{i['number']}" == proposed.ids[0]
    )
    member.update(author="eve", author_association="NONE", labels=[])
    snap = drive_snapshot(_Facts.model_validate(data), jd)
    assert set(snap.rejected) == {proposed.id}
    plan = drive_pass(snap)
    assert proposed.id in {a.batch for a in plan.actions if a.kind == "blocked"}


# --------------------------------------------------- wave and batch links (R12), prose (R11)


def test_next_up_shows_the_wave_as_a_linked_field_and_links_batch_and_dependencies() -> None:
    page = render_overview(*busy())
    sect = _section(page, "next-up")
    row = re.search(r'<li class="next" data-next="batch" data-ref="e-next".*?</li>', sect, re.S)
    assert row
    assert 'href="overview.html#batch-e-next"' in row.group(0)
    assert '<span class="tag wave"><a href="overview.html#wave-panel-3">wave 3</a></span>' in (
        row.group(0)
    )
    # each link names an element of the page: a card in All batches, a block in a wave section
    assert 'id="batch-e-next"' in _section(page, "batches")
    assert 'id="wave-panel-3"' in _both_waves(page)


def test_a_waiting_batch_links_its_dependencies_to_their_cards() -> None:
    f, jd = _free_batches()
    sect = _section(render_overview(f, jd), "next-up")
    deps = re.findall(r'after <a href="(overview\.html#batch-[^"]+)">', sect)
    assert deps and "overview.html#batch-w1-first" in deps


def test_a_feature_row_has_no_wave_field() -> None:
    page = render_overview(*busy())
    sect = _section(page, "next-up")
    row = re.search(r'<li class="next" data-next="feature".*?</li>', sect, re.S)
    assert row and 'class="tag wave"' not in row.group(0)


def test_next_up_wave_links_go_to_the_overview_block_since_only_live_batches_are_listed() -> None:
    cancel = {"kind": "cancel", "at": "2026-10-01T12:00:00Z"}
    f = facts([issue(1), issue(2)])
    jd = judgements(
        {"widgets#1": j(), "widgets#2": j()},
        [
            batch("a", [1], wave=1, events=[dispatch("a"), cancel]),
            batch("b", [2], wave=1),
        ],
    )
    rows = next_up(f, jd)
    assert [r.wave for r in rows if r.ref == "b"] == ["1"]
    sect = _section(render_overview(f, jd), "next-up")
    # a batch Next up lists is not terminal, so its wave is never finished: never a History link
    assert "history.html" not in sect
    assert 'href="overview.html#wave-panel-1">wave 1</a>' in sect


def test_reasons_and_rationale_link_forge_references_outside_code() -> None:
    f = facts([issue(1), issue(2)])
    jd = judgements(
        {"widgets#1": j(), "widgets#2": j()},
        [batch("a", [1], wave=1, rationale="fixes #2, see `#1` and example-org/widgets#1")],
    )
    sect = _both_waves(render_overview(f, jd))
    assert 'href="https://github.com/example-org/widgets/issues/2"' in sect
    assert "<code>#1</code>" in sect
    assert sect.count(">example-org/widgets#1</a>") == 1  # the prose; `#1` is code


# ------------------------------------------------------------ the kind filter (R13)


def test_the_closing_order_kinds_are_pressed_toggles_in_a_toolbar() -> None:
    sect = _section(render_overview(*busy()), "closing-order")
    assert 'role="toolbar"' in sect
    buttons = re.findall(r"<button[^>]*>", sect)
    assert len(buttons) == 4
    assert all('aria-pressed="true"' in b and 'type="button"' in b for b in buttons)
    assert [re.search(r'data-kind="([a-z]+)"', b).group(1) for b in buttons] == [  # type: ignore[union-attr]
        "defect", "feature", "parked", "unkinded",
    ]  # fmt: skip


def test_the_kind_toolbar_says_it_filters_both_wave_sections_and_what_its_numbers_count() -> None:
    """Review p2-r4: the toolbar sits under Active waves but also filters Other unfinished
    waves, and its numbers are open issues, not the batches it shows or hides."""
    sect = _section(render_overview(*busy()), "closing-order")
    heading = re.search(r"<h3>([^<]*)</h3>", sect)
    assert heading and heading.group(1) == "Show batches by issue kind"
    text = re.sub(r"<[^>]+>", "", sect)
    assert "Active waves and Other unfinished waves" in text
    assert "The numbers count open issues." in text
    assert "Closing order" not in text


def test_each_wave_row_names_its_kinds_and_each_block_holds_a_hidden_message() -> None:
    f = facts([issue(n) for n in range(1, 4)])
    jd = judgements(
        {"widgets#1": j(kind="defect"), "widgets#2": j(kind="feature"), "widgets#3": j()},
        [
            batch("a", [1, 2], wave=1),
            batch("b", [3], wave=1),
        ],
    )
    sect = _both_waves(render_overview(f, jd))
    kinds = dict(re.findall(r'<tr data-batch="([^"]+)" data-kinds="([^"]*)"', sect))
    assert kinds == {"a": "defect feature", "b": "unkinded"}
    blocks = re.findall(r'<div class="wave".*?</table></div>(.*?)</div>', sect, re.S)
    assert blocks and all(
        b == '<p class="quiet kinds-empty" hidden>No batch of the selected kinds.</p>'
        for b in blocks
    )


def test_the_kind_filter_has_the_structure_its_script_acts_on() -> None:
    from fr.triage.render import KIND_FILTER_SCRIPT

    page = render_overview(*busy())
    assert KIND_FILTER_SCRIPT in page and KIND_FILTER_SCRIPT not in render_issues(*busy())
    waves = _both_waves(page)
    closed = {"defect", "feature", "parked", "unkinded"}
    kinds = re.findall(r'<tr data-batch="[^"]+" data-kinds="([^"]*)"', waves)
    assert kinds and all(set(k.split(" ")) <= closed and k for k in kinds)
    toolbar = _section(page, "closing-order")
    assert re.findall(r'aria-pressed="([a-z]+)"', toolbar) == ["true"] * 4
    # every block the script looks in, in both sections, holds rows and its message, hidden
    # to start with
    blocks = re.findall(r'<div class="wave".*?<p class="quiet kinds-empty"([^>]*)>', waves, re.S)
    assert len(blocks) == len(_blocks(waves)) > 1 and all(" hidden" in p for p in blocks)
    assert waves.count("<tr data-batch=") == len(kinds)

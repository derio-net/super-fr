"""The board's Batches section and the in-progress stage
(spec 2026-09-25-triage-batches §3.E, §3.G; Test Plan 10, 20).

Pure render over constructed facts and judgements: no forge, no clock.
"""

from __future__ import annotations

import re
from typing import Any

from fr.triage.model import Facts, Issue, Judgements, PullRequest
from fr.triage.render import IN_FLIGHT, render_issues, render_overview

REPO = "derio-net/super-fr"
SHARED = "packages/fr/src/fr/isolation/local.py"


def _pr(number: int, head: str, files: list[str], state: str = "OPEN") -> PullRequest:
    return PullRequest(
        author="operator",
        cross_repo=False,
        repo=REPO,
        number=number,
        title=f"batch pr {number}",
        state=state,  # type: ignore[arg-type]
        is_draft=False,
        url=f"https://github.com/{REPO}/pull/{number}",
        head_ref=head,
        files=files,
    )


LIFE = _pr(50, "feat/batch-lifecycle", [SHARED, "packages/fr/src/fr/isolation/cmd.py"])
DOCS = _pr(51, "feat/batch-docs", [SHARED, "README.md"])


def _issue(number: int, *, prs: list[PullRequest] = (), labels: list[str] = ()) -> Issue:
    return Issue(
        repo=REPO,
        number=number,
        title=f"issue {number}",
        state="open",
        labels=list(labels),
        url=f"https://github.com/{REPO}/issues/{number}",
        prs=list(prs),
        author_association="OWNER",  # intake admits a maintainer's issue
    )


FACTS = Facts(
    viewer="operator",
    schema=3,
    scope="derio-net--super-fr",
    kind="repo",
    collected_at="2026-09-26T12:00:00+00:00",
    repos=[REPO],
    issues=[
        _issue(577, prs=[LIFE]),
        _issue(575, prs=[LIFE]),
        _issue(471, prs=[DOCS]),
        _issue(438, labels=["fr:in-progress"]),
        _issue(420),
    ],
)


def _dispatch(branch: str, version: str) -> dict[str, Any]:
    return {
        "kind": "dispatch",
        "at": "2026-09-25T10:00:00Z",
        "runner": "herdr",
        "handle": "w2:p1K",
        "branch": branch,
        "reserved_version": version,
    }


JUDGEMENTS = Judgements.model_validate(
    {
        "schema": 2,
        "tiers": [{"n": 1, "title": "Now"}],
        "issues": {
            k: {"tier": 1}
            for k in (
                "super-fr#577",
                "super-fr#575",
                "super-fr#471",
                "super-fr#438",
                "super-fr#420",
            )
        },
        "batches": [
            {
                "id": "lifecycle",
                "title": "Separate lifecycles",
                "ids": ["super-fr#577", "super-fr#575"],
                "order": 1,
                "events": [_dispatch("feat/batch-lifecycle", "4.22.0")],
            },
            {
                "id": "docs",
                "title": "Docs <sweep>",
                "ids": ["super-fr#471"],
                "events": [_dispatch("feat/batch-docs", "4.23.0")],
            },
            {"id": "later", "title": "Not yet", "ids": ["super-fr#420"]},
        ],
    }
)


def _section(html: str) -> str:
    match = re.search(r'<section class="batches">.*?</section>', html, re.S)
    assert match, "no Batches section"
    return match.group(0)


def test_all_batches_is_a_closed_fold_on_overview_and_the_tiers_are_on_issues() -> None:
    overview, issues = render_overview(FACTS, JUDGEMENTS), render_issues(FACTS, JUDGEMENTS)
    assert '<section class="batches">' in overview and '<section class="tier' not in overview
    assert '<section class="tier' in issues and '<section class="batches">' not in issues
    fold = re.search(r'<details id="batches" class="fold" data-rev="[0-9a-f]{12}">', overview)
    assert fold and fold.start() > overview.index('id="since-last-report"')
    assert "<summary><h2>All batches</h2>" in overview


def test_each_batch_card_shows_members_stage_version_and_pr() -> None:
    section = _section(render_overview(FACTS, JUDGEMENTS))
    card = re.search(r'<details class="batch" data-batch="lifecycle".*?</details>', section, re.S)
    assert card
    body = card.group(0)
    assert "super-fr#577" in body and "super-fr#575" in body
    assert 'class="pill bstage-pr-open"' in body
    assert "4.22.0" in body
    assert f'href="https://github.com/{REPO}/pull/50"' in body
    later = re.search(r'data-batch="later".*?</details>', section, re.S)
    assert later and "bstage-proposed" in later.group(0)


def test_batch_titles_are_escaped() -> None:
    section = _section(render_overview(FACTS, JUDGEMENTS))
    assert "Docs &lt;sweep&gt;" in section
    assert "<sweep>" not in section


def test_pr_open_batches_show_the_planned_order_with_shared_files() -> None:
    section = _section(render_overview(FACTS, JUDGEMENTS))
    plan = re.search(r'<ol class="merge-order">.*?</ol>', section, re.S)
    assert plan
    steps = re.findall(r"<li.*?</li>", plan.group(0), re.S)
    assert [re.search(r'data-batch="([^"]+)"', s).group(1) for s in steps] == [  # type: ignore[union-attr]
        "lifecycle",
        "docs",
    ]
    assert SHARED in steps[0]  # shared with a later step
    assert "4.22.0" in steps[0] and "PR #50" in steps[0]


def test_members_render_in_their_tier_with_a_batch_chip() -> None:
    html = render_issues(FACTS, JUDGEMENTS)
    row = re.search(r'<details class="row"[^>]*data-key="super-fr#577".*?</details>', html, re.S)
    assert row
    assert '<span class="tag batch">batch lifecycle</span>' in row.group(0)


def test_in_progress_is_in_flight_with_its_own_pill() -> None:
    assert "in-progress" in IN_FLIGHT
    html = render_issues(FACTS, JUDGEMENTS)
    row = re.search(r'<details class="row"[^>]*data-key="super-fr#438"[^>]*>', html)
    assert row and 'data-f-stage="in-progress"' in row.group(0)
    assert '<li data-view data-f-stage="pr-ready pr-draft in-progress">In flight</li>' in html
    assert '<span class="pill stage-in-progress">in-progress</span>' in html
    assert ".pill.stage-in-progress" in html


def test_no_batches_renders_no_batches_section() -> None:
    plain = Judgements.model_validate({"schema": 1, "tiers": [{"n": 1, "title": "Now"}]})
    assert '<section class="batches">' not in render_overview(FACTS, plain)


def test_the_board_is_deterministic_with_batches() -> None:
    assert render_overview(FACTS, JUDGEMENTS) == render_overview(FACTS, JUDGEMENTS)


def test_every_card_is_a_closed_details_with_its_stage_and_a_linkable_id() -> None:
    from fr.triage.batch import derive_batch_stage

    section = _section(render_overview(FACTS, JUDGEMENTS))
    cards = re.findall(r'<details class="batch"[^>]*>', section)
    assert len(cards) == len(JUDGEMENTS.batches) == 3
    for tag, b in zip(cards, JUDGEMENTS.batches, strict=True):
        assert f'id="batch-{b.id}"' in tag
        assert f'data-f-stage="{derive_batch_stage(b, FACTS)}"' in tag
        assert " open" not in tag


def test_the_bar_offers_each_batch_stage_the_cards_hold_and_is_hidden_without_scripts() -> None:
    """Spec 2026-12-batch-triage-interactions R15: the stage boxes left for the bar's batch
    stage filter, which offers the stages of the cards and starts with none chosen."""
    page = render_overview(FACTS, JUDGEMENTS)
    bar = re.search(r'<div class="fbar"[^>]*>', page)
    assert bar and " hidden" in bar.group(0)
    dim = re.search(r'<li data-dim="stage" data-name="Batch stage"><ul>(.*?)</ul>', page)
    assert dim is not None
    held = re.findall(r'data-value="([^"]+)" data-held>', dim.group(1))
    stages = re.findall(r'data-f-stage="([^"]+)"', _section(page))
    assert sorted(held) == sorted(set(stages))
    assert "<fieldset" not in page


def test_no_batches_means_no_filter_and_the_fold_script_ships_once() -> None:
    page = render_overview(FACTS, JUDGEMENTS)
    from fr.triage.components import FOLD_SCRIPT
    from fr.triage.filters import FILTER_SCRIPT

    assert page.count(FILTER_SCRIPT) == 1 and page.count(FOLD_SCRIPT) == 1
    plain = Judgements.model_validate({"schema": 1, "tiers": [{"n": 1, "title": "Now"}]})
    assert 'class="fbar"' not in render_overview(FACTS, plain)


def test_the_bar_clears_what_hides_an_anchor_and_leaves_opening_to_the_fold_script() -> None:
    from fr.triage.components import FOLD_SCRIPT
    from fr.triage.filters import FILTER_SCRIPT

    # the anchor comes from the address script (spec 2026-12-batch-triage-interactions R19)
    assert '"fr:anchor"' in FILTER_SCRIPT and "location.hash" not in FILTER_SCRIPT
    # opening every ancestor and scrolling are the shared fold script's job, once (p2-r3)
    for duplicated in ('tagName === "DETAILS"', "scrollIntoView"):
        assert duplicated not in FILTER_SCRIPT
        assert duplicated in FOLD_SCRIPT


def test_an_empty_filter_says_so_and_the_merge_order_follows_it() -> None:
    """Review p2-r1, p2-r3: with every card hidden the fold says nothing matches, and the
    merge-order rows hide with their batch's card."""
    from fr.triage.render import MERGE_ORDER_SCRIPT

    section = _section(render_overview(FACTS, JUDGEMENTS))
    empty = re.search(r'<p class="empty" data-f-empty hidden>([^<]*)</p>', section)
    assert empty and empty.group(1) == "No batch matches the filters."
    assert "ol.merge-order li" in MERGE_ORDER_SCRIPT and '"data-batch"' in MERGE_ORDER_SCRIPT


def test_wide_tables_show_that_they_scroll() -> None:
    """Review p2-r2: a `.tablewrap` carries scroll shadows, so a clipped column reads as
    'scroll sideways', not as cut off."""
    from fr.triage.components import GRID_CSS

    wrap = re.search(r"\.tablewrap \{[^}]*\}", GRID_CSS)
    assert wrap and "local" in wrap.group(0) and "scroll" in wrap.group(0)


def test_the_merge_plan_hides_whole_when_no_step_is_shown() -> None:
    """Review p2-r5: the plan's intro and list sit in one `.merge-plan` the script hides
    when the filter leaves no step visible, so no intro is orphaned above an empty list."""
    from fr.triage.render import MERGE_ORDER_SCRIPT

    assert "div.merge-plan" in MERGE_ORDER_SCRIPT
    section = _section(render_overview(FACTS, JUDGEMENTS))
    if 'class="merge-order"' in section:
        plan = re.search(r'<div class="merge-plan">(.*?)</div>', section, re.S)
        assert (
            plan
            and 'class="merge-order"' in plan.group(1)
            and "Planned merge order" in plan.group(1)
        )


# ---------------------------------------------- the Activity panel (batch-train-truth R23)


def _panel(page: str) -> str:
    m = re.search(r'<section class="activity">.*?</section>', page, re.S)
    assert m
    return m.group(0)


def _render(activity: list[str] | None = None) -> str:
    from datetime import UTC, datetime

    from fr.triage.kanban import build_board
    from fr.triage.model import Judgements
    from fr.triage.operations_render import render_operations

    board = build_board(FACTS, Judgements(), {})
    extra = {} if activity is None else {"activity": activity}
    return render_operations(
        board, scope_args=[], rendered_at=datetime(2026, 11, 19, tzinfo=UTC), refresh=0, notes=[],
        **extra,  # type: ignore[arg-type]
    )  # fmt: skip


def test_the_board_says_no_driver_has_run_without_a_log() -> None:
    assert "no driver has run" in _panel(_render())


def test_the_activity_panel_lists_entries_newest_first_and_escapes_them() -> None:
    panel = _panel(
        _render(["2026-11-19T12:00:01Z pass old", "2026-11-19T12:00:02Z pass <b>new</b>"])
    )
    assert panel.index("&lt;b&gt;new&lt;/b&gt;") < panel.index("old")
    assert "<b>" not in panel and "no driver has run" not in panel


def test_the_activity_panel_wraps_at_phone_width_with_the_token_styles() -> None:
    from fr.triage.kanban_render import CSS

    rule = re.search(r"\.activity li \{[^}]*\}", CSS, re.S)
    assert rule and "overflow-wrap: anywhere" in rule.group(0) and "var(--mono)" in rule.group(0)
    assert "var(--line)" in re.search(r"\.activity \{[^}]*\}", CSS, re.S).group(0)  # type: ignore[union-attr]


def test_write_board_reads_the_newest_four_hundred_log_entries(tmp_path) -> None:  # type: ignore[no-untyped-def]
    """Spec 2027-01-batch-wave-operations R15: the page folds the newest 400 lines."""
    from datetime import UTC, datetime

    from fr.commands.triage_kanban_cmd import _activity_entries
    from fr.triage.drive_log import DriveLog

    log = DriveLog(tmp_path)
    for i in range(450):
        log.append("action", f"entry {i}", datetime(2026, 11, 19, tzinfo=UTC))
    got = _activity_entries(tmp_path)
    assert len(got) == 400 and got[0].endswith("entry 50") and got[-1].endswith("entry 449")
    assert _activity_entries(tmp_path / "nowhere") == []

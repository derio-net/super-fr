"""What a page embeds of an issue (spec 2026-12-batch-triage-interactions R2, R4, R5, R20-R22):
the records, the Linker's markers and the templates. Every input is an in-memory fixture."""

from __future__ import annotations

import re
from datetime import UTC, date, datetime
from pathlib import Path

import pytest
from fr.cli import app
from fr.triage.components import Linker
from fr.triage.kanban import build_board
from fr.triage.model import Facts, Scope
from fr.triage.operations_render import render_operations
from fr.triage.origins import Origin, OriginIssue, Origins, OriginsFacts, render_origins
from fr.triage.records import (
    TITLE_WITHHELD,
    forge_records,
    inline,
    marked,
    published_copy,
)
from fr.triage.render import render_issues, render_overview

from tests.unit.triage_board_fixtures import (
    REPO,
    URL,
    batch,
    busy,
    dispatch,
    element_by_id,
    facts,
    issue,
    j,
    judgements,
    pr,
)
from tests.unit.triage_debt_fixtures import LEGACY, digest, figures

AT = datetime(2026, 12, 30, 9, 0, tzinfo=UTC)
ALL = ("overview", "issues", "operations", "origins", "architecture", "history")
HOSTILE = '<img src=x onerror="alert(1)">'


def _scope() -> tuple[object, object]:
    """A ranked issue in a batch, an unranked one with a body, a withheld one, an original
    with its duplicate, and a hostile one."""
    f = facts(
        [
            issue(1, labels=["bug", HOSTILE], closed_at=None),
            issue(2, body="line one\nline two " + "x" * 700),
            issue(3, title="", body=""),
            issue(4),
            issue(5),
            issue(6, title=HOSTILE),
            issue(7),
        ]
    )
    jd = judgements(
        {
            "widgets#1": j(1, cx="M", kind="defect", severity="high", verified=True,
                           detail=f"see widgets#4 and {HOSTILE}", note="mind **this**"),
            "widgets#4": j(2, theme=""),
            "widgets#5": j(2, duplicate_of="widgets#4"),
            "widgets#6": j(2),
            "widgets#7": j(2, kind="parked"),
        },
        [batch("one", [1], wave=3, events=[dispatch("one")])],
        patterns=[{"title": "Same root", "ids": ["widgets#1", "widgets#4"], "body": "b"}],
    )  # fmt: skip
    return f, jd


def test_a_forge_record_names_the_parent_the_closed_date_and_each_pull_requests_state() -> None:
    f = facts(
        [
            issue(1, native={"state": "open", "complete": True,
                             "children": {"example-org/widgets#2": "closed"}}),
            issue(2, state="closed", closed_at="2026-09-30T09:00:00Z",
                  prs=[pr(10, "fix/two", state="MERGED"), pr(11, "fix/more", state="CLOSED")]),
        ],
        schema=28,
    )  # fmt: skip
    _, records = forge_records(f, judgements({}), issues_link=False)
    r = records.record("widgets#2") or ""
    assert _dd(r, "Closed") == "2026-09-30"
    parent = _dd(r, "Parent issue") or ""
    assert 'data-inspect="widgets#1">example-org/widgets#1</a>' in parent
    assert '>PR #10</a> <span class="mono">merged</span>' in r
    assert '>PR #11</a> <span class="mono">closed</span>' in r
    assert _dd(records.record("widgets#1") or "", "Parent issue") is None


def _records(issues_link: bool = True):  # noqa: ANN202
    f, jd = _scope()
    return forge_records(f, jd, issues_link=issues_link)  # type: ignore[arg-type]


def _dd(record: str, name: str) -> str | None:
    m = re.search(rf"<dt>{name}</dt><dd>(.*?)</dd>", record)
    return m.group(1) if m else None


def test_a_ranked_issue_shows_what_the_ranking_holds_and_where_it_was_read() -> None:
    _, records = _records()
    r = records.record("widgets#1")
    assert r is not None
    assert '<p class="record-key"><a href="https://github.com/example-org/widgets/issues/1"' in r
    assert '<h2 class="record-title">issue 1</h2>' in r
    assert _dd(r, "Stage") == "backlog"
    assert (_dd(r, "Tier"), _dd(r, "Kind"), _dd(r, "Severity")) == ("1", "defect", "high")
    assert (_dd(r, "Size"), _dd(r, "Theme"), _dd(r, "Verified in code")) == ("M", "core", "yes")
    assert _dd(r, "Filed") == "2026-09-20" and _dd(r, "Closed") is None
    assert '<p class="note"><strong>Note.</strong> mind <strong>this</strong></p>' in r
    assert '<p class="pattern">Pattern: Same root</p>' in r
    assert "Labels: bug, &lt;img" in r
    assert "Read from the forge facts of 2026-10-02 12:00 UTC and the ranking of 2026-10-01." in r


def test_a_batch_reads_as_the_batch_s_with_its_wave() -> None:
    _, records = _records()
    r = records.record("widgets#1") or ""
    assert (
        '<li>Batch <a href="overview.html#batch-one">one</a> · wave 3 · the batch is dispatched'
        "</li>" in r
    )
    assert _dd(r, "Stage") == "backlog", "the issue's own stage is not the batch's"


def test_an_unranked_issue_shows_the_excerpt_and_leaves_out_what_no_source_holds() -> None:
    _, records = _records()
    r = records.record("widgets#2") or ""
    assert '<div class="body">line one\nline two ' in r and "…</div>" in r
    for absent in ("Tier", "Kind", "Severity", "Size", "Theme", "Verified in code", "Closed"):
        assert _dd(r, absent) is None, absent
    assert "Read from the forge facts of 2026-10-02 12:00 UTC." in r and "ranking" not in r
    theme_less = records.record("widgets#4") or ""
    assert _dd(theme_less, "Theme") is None and _dd(theme_less, "Kind") is None


def test_a_withheld_title_and_body_stay_withheld() -> None:
    _, records = _records()
    r = records.record("widgets#3") or ""
    assert f'<h2 class="record-title">{TITLE_WITHHELD}</h2>' in r
    assert 'class="body"' not in r


def test_an_original_lists_its_duplicate_and_the_duplicate_names_its_original() -> None:
    _, records = _records()
    original = records.record("widgets#4") or ""
    assert '<ul class="dupes"><li><a href="https://github.com/example-org/widgets/issues/5"' in (
        original
    )
    assert 'data-inspect="widgets#5">widgets#5</a> issue 5' in original
    dupe = records.record("widgets#5") or ""
    assert 'Duplicate of <a href="https://github.com/example-org/widgets/issues/4"' in dupe


def test_a_closed_original_lists_its_duplicates_too_in_its_record_and_its_row() -> None:
    f = facts([issue(4, state="closed", closed_at="2026-09-30T09:00:00Z"), issue(5)])
    jd = judgements({"widgets#4": j(2), "widgets#5": j(2, duplicate_of="widgets#4")})
    _, records = forge_records(f, jd, issues_link=False)  # type: ignore[arg-type]
    assert 'data-inspect="widgets#5">widgets#5</a> issue 5' in (records.record("widgets#4") or "")
    page = render_issues(f, jd, present=ALL, rendered_at=AT)  # type: ignore[arg-type]
    row = page.split('<details class="row" data-key="widgets#4"', 1)[1].split("</details>", 1)[0]
    assert "+1 duplicate" in row and 'data-inspect="widgets#5">widgets#5</a> issue 5' in row


def test_hostile_titles_details_and_labels_stay_text() -> None:
    _, records = _records()
    for key in ("widgets#1", "widgets#6"):
        r = records.record(key) or ""
        assert "<img" not in r and "&lt;img src=x onerror=&quot;alert(1)&quot;&gt;" in r


def test_a_pull_request_row_holds_its_record() -> None:
    fix = pr(40, "fix/a", title="a fix", checks={"pass": 1, "fail": 1, "pending": 0},
             merge_state="DIRTY", mergeable="CONFLICTING", anchor_path="src/a.py")  # fmt: skip
    jd = judgements({"widgets#40": j(1, delivery="partial", delivery_note="needs **tests**")})
    page = render_issues(facts([], prs=[fix]), jd, present=ALL, rendered_at=AT)
    row = page.split('<details class="row" data-key="widgets#40"', 1)[1].split("</details>", 1)[0]
    summary, r = row.split("</summary>", 1)
    assert '<span class="title">a fix</span>' in summary
    assert r.startswith('<div class="detail record" data-src="forge facts">'), r
    assert '<dl class="record-facts in-summary">' in r
    assert _dd(r, "CI") == '<span class="badge fail">✗ CI fail</span>'
    assert _dd(r, "Merge state") == '<span class="badge merge">DIRTY</span>'
    assert (_dd(r, "Conflicts"), _dd(r, "Delivery")) == ("yes", "partial")
    assert "<strong>Anchor:</strong> src/a.py" in r and "needs <strong>tests</strong>" in r
    assert f'<a href="{URL}/pull/40" rel="noopener noreferrer">PR #40</a>' in r


# ------------------------------------------------------------------ the Linker's markers


def test_key_link_and_prose_mark_the_inspectable_issues_never_a_pull_request() -> None:
    linker, _ = _records()
    assert 'data-inspect="widgets#1"' in linker.key_link("widgets#1")
    assert "data-inspect" not in linker.key_link("widgets#99"), "a key the facts lack"
    f, jd = busy()
    linker, _ = forge_records(f, jd, issues_link=False)
    pr_link = linker.prose("see #11 and #3")
    assert 'href="https://github.com/example-org/widgets/pull/11"' in pr_link
    assert re.search(r'pull/11" rel="noopener noreferrer">#11', pr_link), "a PR is never marked"
    assert 'data-inspect="widgets#3">#3</a>' in pr_link


def test_two_repositories_with_one_number_stay_apart() -> None:
    f = facts(
        [issue(1), issue(1, repo="example-org/gears",
                         url="https://github.com/example-org/gears/issues/1")],
        kind="org", repos=[REPO, "example-org/gears"],
    )  # fmt: skip
    linker, records = forge_records(f, judgements({}), issues_link=False)
    embedded = records.templates(["widgets#1", "gears#1", "widgets#1", "gears#2"])
    assert re.findall(r'<template data-record="([^"]+)">.*?/example-org/(\w+)/issues/1"',
                      embedded) == [("widgets#1", "widgets"), ("gears#1", "gears")]  # fmt: skip
    out = linker.prose("example-org/gears#1 then example-org/widgets#1 then #1")
    assert 'gears/issues/1" rel="noopener noreferrer" data-inspect="gears#1">' in out
    assert 'widgets/issues/1" rel="noopener noreferrer" data-inspect="widgets#1">' in out
    assert out.endswith(" then #1"), "a bare number names no repo of a scope of two"


@pytest.mark.parametrize(
    "command",
    [["overview"], ["operations"], ["origins", "render"], ["architecture", "render"],
     ["history", "render"], ["batch", "drive"]],
)  # fmt: skip
def test_a_scope_of_two_owners_repos_sharing_a_name_never_reaches_a_page(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, command: list[str]
) -> None:
    """`one/same#5` and `two/same#5` would share the key `same#5`, its record and its
    `#inspect=` address. Every page's command refuses that scope before it reads a fact,
    even with facts for it on disk, so no page can show one as the other (first-review-19)."""
    from typer.testing import CliRunner

    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    repos = ["one/same", "two/same"]
    planted = Facts.model_validate(
        {
            "schema": 4, "scope": Scope.group(repos).name, "kind": "group",
            "collected_at": "2026-10-02T12:00:00+00:00", "repos": repos,
            "issues": [issue(5, repo=r, url=f"https://github.com/{r}/issues/5") for r in repos],
        }
    )  # fmt: skip
    state = tmp_path / "state"
    state.mkdir()
    (state / "facts.json").write_text(planted.model_dump_json(by_alias=True), encoding="utf-8")
    result = CliRunner().invoke(
        app, ["triage", *command, "--repo", ",".join(repos), "--dir", str(state)]
    )
    assert result.exit_code == 2, result.output
    assert "share the repo name same" in " ".join(result.output.split())
    assert sorted(p.name for p in state.iterdir()) == ["facts.json"], "nothing is written"


def test_a_reference_to_another_owners_repo_of_the_same_name_is_never_marked() -> None:
    """The only items a page's Linker holds are its scope's, so `other-org/widgets#1`, whose
    key `widgets#1` is the scope's inspectable issue, stays text: no link, no marker. A
    reference is judged by the text before it as it reads, so a repo name in a code or bold
    span does not leave its `#1` to read as the scope's own (p3-r1)."""
    linker, _ = _records()
    text = "other-org/widgets#1 is not example-org/widgets#1"
    out = linker.prose(text)
    assert out.startswith("other-org/widgets#1 is not <a ")
    assert out.count("data-inspect") == 1 and "example-org/widgets/issues/1" in out
    for glued in ("`other-org/widgets`#1", "**other-org/widgets**#1", "`widgets`#1",
                  "**see `gears`**#1", "`x`example-org/widgets#1"):  # fmt: skip
        assert "<a " not in inline(glued, linker), glued
    for linked in ("**#1**", "**see #1**", "`x` #1", "**(#1)**", "`x`, #1", "see #1"):
        assert 'data-inspect="widgets#1">#1</a>' in inline(linked, linker), linked
    f = facts(
        [issue(1), issue(1, repo="example-org/gears",
                         url="https://github.com/example-org/gears/issues/1")],
        kind="org", repos=[REPO, "example-org/gears"],
    )  # fmt: skip
    several, _ = forge_records(f, judgements({}), issues_link=False)
    out = inline("`gears`#1, `x`example-org/gears#1 and **example-org/gears#1**", several)
    assert out.count("<a ") == 1 and 'data-inspect="gears#1">example-org/gears#1</a></strong>' in (
        out
    )


# --------------------------------------------------------------------- pages and templates


def _templates(page: str) -> list[str]:
    after = page.split("</main>", 1)[1]
    assert "<template" not in page.split("</main>", 1)[0], "every template is after main"
    return re.findall(r'<template data-record="([^"]+)">', after)


def test_overview_embeds_one_template_per_marked_key_in_order_of_first_use() -> None:
    f, jd = busy()
    page = render_overview(f, jd, present=ALL, rendered_at=AT)
    body = page.split("</main>", 1)[0]
    assert marked(body) and _templates(page) == marked(body)
    assert len(set(_templates(page))) == len(_templates(page))
    tpl = re.search(r'<template data-record="widgets#3">(.*?)</template>', page, re.S)
    assert tpl and 'href="issues.html#inspect=widgets%233">Open on the Issues page</a>' in tpl[1]


def test_a_row_holds_its_record_without_the_heading_and_the_source_line_the_page_holds_once() -> (
    None
):
    f, jd = busy()
    page = render_issues(f, jd, present=ALL, rendered_at=AT)
    body, after = page.split("</main>", 1)
    rows = re.findall(r'<details class="row" .*?</details>', body, re.S)
    assert rows and not any("record-head" in r or "record-src" in r for r in rows)
    named = set(re.findall(r'<div class="detail record" data-src="([^"]+)">', body))
    assert named == {"forge facts", "forge facts+ranking"}
    lines = dict(re.findall(r'<template data-record-src="([^"]+)">(.*?)</template>', after))
    facts_line = "Read from the forge facts of 2026-10-02 12:00 UTC"
    assert lines == {
        "forge facts": f'<p class="record-src">{facts_line}.</p>',
        "forge facts+ranking": f'<p class="record-src">{facts_line} and the ranking of '
        "2026-10-01.</p>",
    }
    assert "<template data-record-src" not in render_overview(f, jd, present=ALL, rendered_at=AT)


def test_issues_embeds_a_template_for_every_issue_of_its_facts_without_a_row() -> None:
    f, jd = busy()
    page = render_issues(f, jd, present=ALL, rendered_at=AT)
    rows = re.findall(r'<details class="row" data-key="([^"]+)"', page)
    issues = [i.key for i in f.issues]
    assert _templates(page) == [k for k in issues if k not in rows]
    assert "Open on the Issues page" not in page, "Issues links nowhere but itself"
    num = (
        r'<a class="num" href="[^"]+/issues/3" rel="noopener noreferrer" data-inspect="widgets#3">'
    )
    assert re.search(num + "#3</a>", page), "a row's number is a link to the forge"
    pr_row = re.search(r'<details class="row" data-key="widgets#11"[^>]*>', page)
    assert pr_row and 'data-inspect="widgets#11"' in pr_row[0], "a PR row carries its own marker"


def test_no_link_inside_a_row_summary_is_a_stop_of_its_own() -> None:
    """Every issue is a row (spec 2027-01-batch-issue-filters R2): a parked or duplicate row's
    summary names its reason and its original as plain text, its number the one marked link, so
    `j` and `k` stop once per row."""
    f, jd = _scope()
    page = render_issues(f, jd, present=ALL, rendered_at=AT)  # type: ignore[arg-type]
    for summary in re.findall(r'<details class="row"[^>]*>(<summary>.*?</summary>)', page, re.S):
        assert summary.count("<a ") <= 1 and summary.count("data-inspect=") <= 1, summary
    dupe = re.search(r'<details class="row"[^>]*data-key="widgets#5".*?</summary>', page, re.S)
    assert dupe and "duplicate of widgets#4" in dupe.group(0)


def _marks(page: str, section: str) -> list[str]:
    """The keys section *section* of *page* marks, each of which must have its record: in a
    template or in a row."""
    keys = marked(element_by_id(page, section))
    rows = re.findall(r'<details class="row" data-key="([^"]+)"', page)
    assert set(keys) <= {*_templates(page), *rows}, section
    return keys


def test_each_section_that_links_an_issue_marks_it() -> None:
    """R2, an issue key on any page: the sections of Issues and Overview that write their own
    links (the parked list has a test of its own)."""
    f = facts(
        [
            issue(1, title="deliver gate refuses the plan"),
            issue(2, title="deliver gate refuses the plan again"),
            issue(3, state="closed", closed_at="2026-09-30T09:00:00Z"),
            digest(4, figures()),
        ],
        stale_in_progress=[
            {"key": "widgets#3", "title": "issue 3", "url": f"{URL}/issues/3",
             "closed_at": "2026-09-30T09:00:00Z", "state": "stale"},
        ],
    )  # fmt: skip
    page = render_issues(f, judgements({}), present=ALL, rendered_at=AT)
    assert _marks(page, "possible-duplicates") == ["widgets#1", "widgets#2"]
    assert _marks(page, "closed-in-progress") == ["widgets#3"]
    assert _marks(page, "debt") == ["widgets#4"]
    legacy = facts([digest(4, None, marker=LEGACY)])
    page = render_issues(legacy, judgements({}), present=ALL, rendered_at=AT)
    assert _marks(page, "debt") == ["widgets#4"]
    f, jd = busy()
    needs = _marks(render_overview(f, jd, present=ALL, rendered_at=AT), "needs-you-now")
    assert "widgets#9" in needs, "an unplaced issue"


def test_history_marks_a_finished_waves_issues_and_embeds_their_records() -> None:
    from fr.triage.fragments import Entry, Resolved
    from fr.triage.history import GENERATED, render_history

    cancel = {"kind": "cancel", "at": "2026-10-02T10:00:00Z", "reason": "no longer wanted"}
    page = render_history(
        facts([issue(1), issue(2)]),
        judgements(
            {"widgets#1": j(), "widgets#2": j()},
            [batch("a", [1, 2], wave=1, events=[dispatch("a"), cancel])],
        ),
        snapshots=[], resolved=Resolved(order=[Entry(g) for g in GENERATED]), present=ALL,
        rendered_at=AT,
    )  # fmt: skip
    assert _marks(page, "finished-waves") == ["widgets#1", "widgets#2"] == _templates(page)


def test_without_issues_present_no_record_links_there() -> None:
    f, jd = busy()
    page = render_overview(f, jd, present=("overview",), rendered_at=AT)
    assert _templates(page) and "Open on the Issues page" not in page


def test_the_batches_members_and_architecture_keys_are_marked() -> None:
    from fr.triage.architecture import Subsystems, render_architecture
    from fr.triage.fragments import Entry, Resolved

    f, jd = busy()
    linker, records = forge_records(f, jd, issues_link=True)
    board = render_operations(
        build_board(f, jd, {}, now=AT), scope_args=[], rendered_at=AT, refresh=0, notes=[],
        present=ALL, linker=linker, records=records,
    )  # fmt: skip
    assert re.search(r'<li><a href="[^"]+/issues/3" rel="noopener noreferrer" '
                     r'data-inspect="widgets#3">issue 3</a>', board)  # fmt: skip
    assert _templates(board) == marked(board.split("</main>", 1)[0])
    arch = render_architecture(
        f, jd, subsystems=Subsystems(),
        measurement=None, resolved=Resolved(order=[Entry("subsystems")]), present=ALL,
        rendered_at=AT,
    )  # fmt: skip
    assert '<li data-issue="widgets#3"><a href=' in arch and 'data-inspect="widgets#3"' in arch
    assert "widgets#3" in _templates(arch)


def test_architectures_other_lists_open_their_issues_by_theme() -> None:
    """Other's lists by theme (spec 2026-12-batch-origins-freshness R8) hold inspectable keys
    and titles as every list does: escaped, or withheld."""
    from fr.triage.architecture import Subsystems, render_architecture
    from fr.triage.fragments import Entry, Resolved

    f, jd = _scope()
    page = render_architecture(
        f, jd, subsystems=Subsystems(), measurement=None,  # type: ignore[arg-type]
        resolved=Resolved(order=[Entry("subsystems")]), present=ALL, rendered_at=AT,
    )  # fmt: skip
    other = page.split('id="subsystem-other"', 1)[1].split("</article>", 1)[0]
    themes = re.findall(r'<details class="theme" id="([^"]+)"[^>]*>(.*?)</details>', other, re.S)
    assert themes and len({i for i, _ in themes}) == len(themes)
    keys = [k for _, body in themes for k in re.findall(r'data-inspect="([^"]+)"', body)]
    assert sorted(keys) == sorted(re.findall(r'<li data-issue="([^"]+)"', other)) and keys
    assert set(keys) <= set(_templates(page))
    assert re.search(rf'data-inspect="widgets#3">widgets#3</a> {re.escape(TITLE_WITHHELD)}', other)
    assert HOSTILE not in page


def test_the_published_batches_copy_holds_no_template_and_no_marker() -> None:
    f, jd = busy()
    linker, records = forge_records(f, jd, issues_link=True)
    page = render_operations(
        build_board(f, jd, {}, now=AT), scope_args=[], rendered_at=AT, refresh=0, notes=[],
        present=ALL, linker=linker, records=records,
    )  # fmt: skip
    copy = published_copy(page)
    assert "<template" not in copy and "data-inspect=" not in copy and "<nav" not in copy
    assert re.search(r'<li><a href="[^"]+/issues/3" rel="noopener noreferrer">issue 3</a>', copy)


def _origins(classified_at: date | None = date(2026, 12, 30)) -> str:
    facts_ = OriginsFacts(
        scope="example-org/widgets", since="2026-09-01", collected_at="2026-12-29T22:00:00Z",
        issues=[
            OriginIssue(key="widgets#1", repo=REPO, number=1, title="held", labels=["bug"],
                        url="https://github.com/example-org/widgets/issues/1",
                        created_at="2026-09-02T08:00:00Z", closed_at="2026-09-03T08:00:00Z",
                        state="closed", reason="completed", hours_to_close=24.0,
                        closing_prs=[{"repo": REPO, "number": 9, "title": "fix",
                                      "url": "https://github.com/example-org/widgets/pull/9"}]),
            OriginIssue(key="widgets#2", repo=REPO, number=2, title="not in the forge facts",
                        url="https://github.com/example-org/widgets/issues/2",
                        created_at="2026-09-02T08:00:00Z", state="open"),
        ],
    )  # fmt: skip
    origins = Origins(classified_at=classified_at, issues={"widgets#1": Origin(
        category="regression", source="pipeline", pr="example-org/widgets#8", severity="high",
        reason="it broke", evidence="the log",
    )})  # fmt: skip
    return render_origins(
        facts_,
        origins,
        present=ALL,
        scope="example-org--widgets",
        rendered_at=AT,
        forge=facts([issue(1)]),
        scope_args=["--repo", REPO],
    )


def test_an_origins_record_holds_the_classification_and_links_issues_only_when_held() -> None:
    page = _origins()
    one = re.search(r'<template data-record="widgets#1">(.*?)</template>', page, re.S)
    two = re.search(r'<template data-record="widgets#2">(.*?)</template>', page, re.S)
    assert one and two
    r = one[1]
    assert _dd(r, "State") == "closed completed in 24.0 h"
    assert (_dd(r, "Filed"), _dd(r, "Closed")) == ("2026-09-02", "2026-09-03")
    assert (_dd(r, "Category"), _dd(r, "Found by"), _dd(r, "Severity")) == (
        "regression", "pipeline", "high",
    )  # fmt: skip
    assert "pull/9" in (_dd(r, "Closed by") or "") and "it broke" in r and "the log" in r
    assert "Labels: bug" in r
    assert 'href="issues.html#inspect=widgets%231"' in r
    assert "Open on the Issues page" not in two[1], "Issues cannot open what its facts lack"
    assert re.search(r'<td><a href="[^"]+/issues/1" rel="noopener noreferrer" '
                     r'data-inspect="widgets#1">widgets#1</a></td>', page)  # fmt: skip


def test_an_origins_record_names_the_classification_and_its_date_where_it_holds_one() -> None:
    """The defect facts hold no classification: `origins.yaml` does, and is dated apart."""

    def line(page: str, key: str) -> str:
        found = re.search(rf'<template data-record="{key}">.*?<p class="record-src">(.*?)</p>',
                          page, re.S)  # fmt: skip
        assert found
        return found[1]

    facts_line = "Read from the defect facts of 2026-12-29 22:00 UTC"
    page = _origins()
    assert line(page, "widgets#1") == f"{facts_line} and the classification of 2026-12-30."
    assert line(page, "widgets#2") == f"{facts_line}.", "unclassified"
    undated = _origins(classified_at=None)
    assert line(undated, "widgets#1") == f"{facts_line} and the classification, undated."


def test_an_issue_only_the_forge_facts_hold_opens_on_origins_from_them() -> None:
    """Coverage's issues not collected yet (spec 2026-12-batch-origins-freshness R4) open in the
    inspector as on every other page, read from the forge facts and the ranking; one the defect
    facts hold is read from those."""
    f = facts([issue(1), issue(7, title="", created_at=None), issue(8, title=HOSTILE)])
    page = render_origins(
        OriginsFacts(
            scope=REPO, since="2026-09-01", collected_at="2026-09-01T00:00:00Z",
            issues=[OriginIssue(key="widgets#1", repo=REPO, number=1, title="held", state="open",
                                url="https://github.com/example-org/widgets/issues/1",
                                created_at="2026-09-02T08:00:00Z")],
        ),
        Origins(), judgements({"widgets#8": j(2, kind="defect")}), present=ALL,
        scope="example-org--widgets", rendered_at=AT, forge=f, scope_args=["--repo", REPO],
    )  # fmt: skip
    coverage = page.split('<section id="coverage">', 1)[1].split("</section>", 1)[0]
    for n in (1, 7, 8):
        assert re.search(rf'<a href="[^"]+/issues/{n}" rel="noopener noreferrer" '
                         rf'data-inspect="widgets#{n}">widgets#{n}</a>', coverage), n  # fmt: skip
    records = dict(re.findall(r'<template data-record="([^"]+)">(.*?)</template>', page, re.S))
    assert "Read from the defect facts of" in records["widgets#1"]
    assert "Read from the forge facts of" in records["widgets#7"]
    assert "ranking" not in records["widgets#7"] and TITLE_WITHHELD in records["widgets#7"]
    assert "and the ranking of" in records["widgets#8"] and _dd(records["widgets#8"], "Kind")
    assert 'href="issues.html#inspect=widgets%238"' in records["widgets#8"]
    assert HOSTILE not in page


def test_an_origins_record_leaves_out_a_related_pull_request_the_sources_do_not_hold() -> None:
    from fr.triage.origins import origin_record

    held = OriginIssue(key="widgets#3", repo=REPO, number=3, title="t", state="open",
                       url="https://github.com/example-org/widgets/issues/3",
                       created_at="2026-09-02T08:00:00Z")  # fmt: skip
    origin = Origin(category="latent", source="hand", severity="low", reason="r")
    r = origin_record(
        held, origin, {}, Linker({}, {}), collected_at="2026-12-29T22:00:00Z",
        classified_at=None, issues_link=False,
    )  # fmt: skip
    assert _dd(r, "Related PR") is None and _dd(r, "Severity") == "low"


def test_two_renders_give_equal_bytes() -> None:
    f, jd = busy()
    for render in (render_overview, render_issues):
        assert render(f, jd, present=ALL, rendered_at=AT) == render(
            f, jd, present=ALL, rendered_at=AT
        )
    assert _origins() == _origins()

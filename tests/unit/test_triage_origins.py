"""`fr triage origins collect|check|render` (wave-driver R10, R12, R20; Test Plan 9, 13).

Fifteen fictional issues; every expected figure below was computed by hand from
`triage_origins_fixtures.ROWS`, not by the code under test.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pytest
import yaml
from fr.cli import app
from typer.testing import CliRunner

from tests.unit.triage_origins_fixtures import (
    MAINTAINER,
    REPO,
    SINCE,
    OriginsForge,
    ViewerReads,
    classification_yaml,
    raw_pr,
)

CAUSES = """causes:
  - title: Feature work lands half-done
    categories: [new-feature, leftover]
    batches: [finish-widgets, ghost-batch]
    process_change: Require a follow-up checklist before merge
  - title: Nothing guards the happy path
    categories: [latent]
    batches: []
    process_change: Add a regression test per fix
"""

JUDGEMENTS = """schema: 3
tiers:
  - {n: 1, title: Now, description: first}
issues:
  'widgets#3': {tier: 1}
batches:
  - id: finish-widgets
    title: Finish the widgets
    ids: ['widgets#3']
    rationale: close the gaps
"""


def _run(monkeypatch: pytest.MonkeyPatch, verb: str, d: Path, *args: str, forge: Any = None) -> Any:
    import fr.commands.triage_cmd as triage_cmd

    monkeypatch.setattr(triage_cmd, "make_forge", lambda: forge or OriginsForge())
    return CliRunner().invoke(
        app, ["triage", "origins", verb, "--repo", REPO, "--dir", str(d), *args]
    )


def _collect(monkeypatch: pytest.MonkeyPatch, d: Path) -> dict[str, Any]:
    r = _run(monkeypatch, "collect", d, "--since", SINCE)
    assert r.exit_code == 0, r.output
    data: dict[str, Any] = json.loads((d / "origins-facts.json").read_text(encoding="utf-8"))
    return data


def _page(monkeypatch: pytest.MonkeyPatch, d: Path, *, causes: str = CAUSES) -> str:
    _collect(monkeypatch, d)
    (d / "origins.yaml").write_text(classification_yaml(causes=causes), encoding="utf-8")
    (d / "judgements.yaml").write_text(JUDGEMENTS, encoding="utf-8")
    r = _run(monkeypatch, "render", d)
    assert r.exit_code == 0, r.output
    return (d / "origins.html").read_text(encoding="utf-8")


def _section(page: str, sid: str) -> str:
    m = re.search(rf'<section[^>]*id="{sid}".*?</section>', page, flags=re.S)
    assert m, f"no section {sid}"
    return m.group(0)


def _text(fragment: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", fragment)).strip()


# ----------------------------------------------------------------- collect


def test_collect_since_keeps_only_issues_created_in_the_window(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    facts = _collect(monkeypatch, tmp_path)
    assert [i["number"] for i in facts["issues"]] == list(range(1, 16))
    assert facts["since"] == SINCE


def test_collect_records_state_reason_closing_prs_and_hours_to_close(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    by_n = {i["number"]: i for i in _collect(monkeypatch, tmp_path)["issues"]}
    # #2 created 09-01 10:00, closed 09-02 10:00: 24h, closed by merged PR 302.
    assert by_n[2]["state"] == "closed" and by_n[2]["reason"] == "completed"
    assert by_n[2]["hours_to_close"] == 24.0
    assert [p["number"] for p in by_n[2]["closing_prs"]] == [302]
    assert [p["number"] for p in by_n[10]["closing_prs"]] == [302]
    assert [p["number"] for p in by_n[1]["closing_prs"]] == [301]
    assert by_n[1]["hours_to_close"] == 6.0
    # an unmerged PR never counts as the one that closed it
    assert by_n[4]["closing_prs"] == [] and by_n[4]["hours_to_close"] == 2.0
    # #6 closed as not planned; #3 still open: no hours, no reason
    assert by_n[6]["reason"] == "not_planned"
    assert by_n[3]["state"] == "open" and by_n[3]["reason"] is None
    assert by_n[3]["hours_to_close"] is None and by_n[3]["closed_at"] is None
    assert by_n[3]["labels"] == ["bug"] and by_n[3]["title"] == "Widget defect 3"


def test_collect_needs_a_valid_since(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    r = _run(monkeypatch, "collect", tmp_path, "--since", "last tuesday")
    assert r.exit_code == 2
    assert not (tmp_path / "origins-facts.json").exists()


def test_a_facts_file_with_no_prs_key_loads_as_no_prs(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from fr.triage.origins import load_origins_facts

    _collect(monkeypatch, tmp_path)
    path = tmp_path / "origins-facts.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    del data["prs"]  # a file an earlier fr wrote
    path.write_text(json.dumps(data), encoding="utf-8")
    facts = load_origins_facts(path)
    assert facts.prs == [] and len(facts.issues) == 15


def test_collect_keeps_the_prs_merged_in_the_window_with_one_list_read_per_repo(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    forge = OriginsForge()
    # merged before --since: dropped; closed unmerged (303): never a merged PR
    forge.prs.append({**raw_pr(300, True, []), "mergedAt": "2026-08-31T23:59:59Z"})
    r = _run(monkeypatch, "collect", tmp_path, "--since", SINCE, forge=forge)
    assert r.exit_code == 0, r.output
    facts = json.loads((tmp_path / "origins-facts.json").read_text(encoding="utf-8"))
    assert facts["prs"] == [
        {
            "repo": REPO,
            "number": n,
            "title": f"Widget change {n}",
            "url": f"https://github.com/{REPO}/pull/{n}",
            "merged_at": "2026-09-01T01:00:00Z",
        }
        for n in (301, 302)
    ]
    assert [c for c in forge.calls if c[0] == "list_prs"] == [("list_prs", "all")]


def test_each_repo_of_a_group_keeps_its_own_merged_prs() -> None:
    from fr.triage.model import Scope

    forge = _ManyForge(["example-org/alpha", "example-org/beta"])
    facts = _collect_scope(forge, Scope.group(["example-org/alpha", "example-org/beta"]))
    assert [(p.repo, p.title, p.merged_at) for p in facts.prs] == [
        ("example-org/alpha", "fix alpha", "2026-09-02T09:00:00Z"),
        ("example-org/beta", "fix beta", "2026-09-02T09:00:00Z"),
    ]


# ------------------------------------------------------------------- check


def test_check_lists_issues_with_no_classification_and_always_exits_0(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _collect(monkeypatch, tmp_path)
    stray = (
        "  widgets#500:\n    category: gap\n    source: hand\n    severity: low\n"
        "    reason: not in the facts\n"
    )
    (tmp_path / "origins.yaml").write_text(
        classification_yaml(skip=(7, 13), extra=stray), encoding="utf-8"
    )
    r = _run(monkeypatch, "check", tmp_path)
    assert r.exit_code == 0
    assert "unclassified (2)" in r.output
    assert "widgets#7" in r.output and "widgets#13" in r.output
    assert "not in the facts (1)" in r.output and "widgets#500" in r.output
    # the stray classification is never pruned
    assert "widgets#500" in (tmp_path / "origins.yaml").read_text(encoding="utf-8")


def test_check_without_any_classification_lists_everything(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _collect(monkeypatch, tmp_path)
    r = _run(monkeypatch, "check", tmp_path)
    assert r.exit_code == 0 and "unclassified (15)" in r.output


def test_check_and_render_without_facts_name_the_collect_command(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    for verb in ("check", "render"):
        r = _run(monkeypatch, verb, tmp_path)
        assert r.exit_code == 2 and "origins collect" in r.output.replace("\n", " ")


def test_a_bad_classification_is_refused_with_its_path(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _collect(monkeypatch, tmp_path)
    (tmp_path / "origins.yaml").write_text(
        "schema: 1\nissues:\n  widgets#1: {category: nonsense, source: hand, severity: low,"
        " reason: x}\n",
        encoding="utf-8",
    )
    r = _run(monkeypatch, "check", tmp_path)
    assert r.exit_code == 2 and "origins.yaml" in r.output.replace("\n", "")


# ------------------------------------------------------------------ render


def test_render_counts_by_category_and_source_with_shares(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    page = _page(monkeypatch, tmp_path)
    counts = _section(page, "origin-counts")
    cat = dict(re.findall(r'data-category-count="([a-z-]+)">(\d+)<', counts))
    assert cat == {
        "latent": "3", "regression": "2", "new-feature": "3",
        "leftover": "3", "gap": "2", "duplicate": "2",
    }  # fmt: skip
    src = dict(re.findall(r'data-source-count="([a-z]+)">(\d+)<', counts))
    assert src == {"pipeline": "8", "recording": "3", "hand": "4"}
    shares = dict(re.findall(r'data-source-share="([a-z]+)">(\d+)%<', counts))
    assert shares == {"pipeline": "53", "recording": "20", "hand": "27"}


def test_render_buckets_filings_per_day_and_draws_them_to_scale(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    page = _page(monkeypatch, tmp_path)
    chart = _section(page, "filings-per-day")
    bars = re.findall(r'data-day="([\d-]+)" data-count="(\d+)"[^>]*height="([\d.]+)"', chart)
    assert [(d, int(c)) for d, c, _ in bars] == [
        ("2026-09-01", 3), ("2026-09-02", 3), ("2026-09-03", 0),
        ("2026-09-04", 3), ("2026-09-05", 6),
    ]  # fmt: skip
    h = {d: float(x) for d, _c, x in bars}
    assert h["2026-09-05"] == pytest.approx(2 * h["2026-09-01"])
    assert h["2026-09-03"] == 0
    # labels and bars take their colour from theme tokens, never a literal
    assert "var(--" in chart and not re.search(r"#[0-9a-fA-F]{3,6}", chart)


def test_render_median_hours_to_fix_counts_completed_closes_only(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    page = _page(monkeypatch, tmp_path)
    rows = {
        m[0]: m[1:]
        for m in re.findall(
            r'data-ttf="([a-z-]+)"[^>]*>\s*<td[^>]*>[^<]*</td>\s*<td[^>]*>([^<]*)</td>\s*'
            r"<td[^>]*>([^<]*)</td>\s*<td[^>]*>([^<]*)</td>",
            _section(page, "time-to-fix"),
        )
    }
    # by hand: latent 6,6,24 -> 6; regression 24,3 -> 13.5; new-feature 12 (+2 open);
    # leftover 2,24 -> 13 (+1 open); gap 48 (+1 open); duplicate: none completed
    assert rows["latent"] == ("6.0 h", "0", "0")
    assert rows["regression"] == ("13.5 h", "0", "0")
    assert rows["new-feature"] == ("12.0 h", "2", "0")
    assert rows["leftover"] == ("13.0 h", "1", "0")
    assert rows["gap"] == ("48.0 h", "1", "0")
    assert rows["duplicate"] == ("—", "0", "2")


def test_render_per_pr_leaderboards_list_the_producers(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    page = _page(monkeypatch, tmp_path)
    boards = _section(page, "pr-leaderboards")

    def board(category: str) -> list[tuple[str, str]]:
        m = re.search(rf'data-board="{category}".*?</table>', boards, flags=re.S)
        assert m
        return re.findall(r'data-pr="([^"]+)" data-n="(\d+)"', m.group(0))

    assert board("new-feature") == [
        ("example-org/widgets#102", "2"),
        ("example-org/widgets#103", "1"),
    ]
    assert board("leftover") == [
        ("example-org/widgets#103", "2"),
        ("example-org/widgets#102", "1"),
    ]


def _pr_row(page: str, pr: str, category: str = "new-feature") -> str:
    board = re.search(
        rf'<div data-board="{category}">.*?</table>', _section(page, "pr-leaderboards"), re.S
    )
    assert board
    m = re.search(rf'<tr data-pr="{re.escape(pr)}".*?</tr>', board.group(0), re.S)
    assert m, pr
    return m.group(0)


def test_a_collected_pr_shows_its_link_title_merge_date_and_the_issues_naming_it(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    row = _pr_row(_page_with_prs(monkeypatch, tmp_path), "example-org/widgets#102")
    assert f'href="https://github.com/{REPO}/pull/102"' in row
    assert "Widget change 102" in row
    assert "2026-09-01 01:00 UTC" in row  # stamp_text of the PR's merged_at
    assert "not collected" not in row
    # a plain details of the group's issues naming it: new-feature #3 and #11, each linked,
    # with the id a history entry keeps it open by (spec 2026-12-batch-triage-interactions R9)
    detail = re.search(
        r'<details id="named-new-feature-example-org%2Fwidgets%23102">(.*?)</details>', row, re.S
    )
    assert detail and "<summary>2</summary>" in detail.group(1)
    links = re.findall(r'<a href="([^"]+)"[^>]*>([^<]*)</a>', detail.group(1))
    assert links == [
        (f"https://github.com/{REPO}/issues/3", "widgets#3"),
        (f"https://github.com/{REPO}/issues/11", "widgets#11"),
    ]
    assert "Widget defect 3" in detail.group(1)


def test_the_issues_of_another_group_that_name_the_pr_stay_in_their_own_leaderboard(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    page = _page_with_prs(monkeypatch, tmp_path)
    row = _pr_row(page, "example-org/widgets#102", "leftover")
    assert re.findall(r">(widgets#\d+)</a>", row) == ["widgets#4"]


def test_a_pr_the_facts_do_not_hold_shows_its_link_and_not_collected(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    row = _pr_row(_page_with_prs(monkeypatch, tmp_path), "example-org/widgets#103")
    assert f'href="https://github.com/{REPO}/issues/103"' in row  # github.com: redirects
    assert "not collected" in row
    assert "Widget change" not in row and "UTC" not in row


def test_a_file_with_no_prs_renders_every_leaderboard_pr_as_not_collected(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _collect(monkeypatch, tmp_path)
    path = tmp_path / "origins-facts.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    del data["prs"]
    path.write_text(json.dumps(data), encoding="utf-8")
    (tmp_path / "origins.yaml").write_text(classification_yaml(causes=CAUSES), encoding="utf-8")
    assert _run(monkeypatch, "render", tmp_path).exit_code == 0
    page = (tmp_path / "origins.html").read_text(encoding="utf-8")
    board = _section(page, "pr-leaderboards")
    # new-feature names 102 and 103, leftover 103 and 102: four rows, none collected
    assert board.count("not collected") == 4


def test_a_pr_on_a_forge_the_inputs_do_not_know_stays_text() -> None:
    from fr.triage.origins import (
        ForgeGap,
        Origin,
        OriginIssue,
        Origins,
        OriginsFacts,
        render_origins,
    )

    issue = OriginIssue(
        key="proj#1", repo="grp/proj", number=1, title="t", url="https://git.example.test/grp/proj/-/issues/1",
        created_at="2026-09-01T00:00:00Z", state="open",
    )  # fmt: skip
    origins = Origins(
        issues={
            "proj#1": Origin(
                category="new-feature", source="hand", severity="low", reason="r", pr="grp/proj#5"
            )
        }
    )
    page = render_origins(
        OriginsFacts(
            scope="grp/proj",
            since="2026-09-01",
            collected_at="2026-09-02T00:00:00Z",
            issues=[issue],
        ),
        origins,
        scope="grp--proj",
        forge=ForgeGap("missing"),
        scope_args=["--repo", "grp/proj"],
    )
    row = _pr_row(page, "grp/proj#5")
    assert "grp/proj#5" in row and 'href="https://github.com/' not in row
    assert not re.search(r"<a [^>]*>grp/proj#5</a>", row)


def test_the_ended_cell_links_each_closing_pr_and_keeps_an_unsafe_one_as_text(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from fr.triage.origins import (
        ClosingPr,
        ForgeGap,
        OriginIssue,
        Origins,
        OriginsFacts,
        render_origins,
    )

    page = _page_with_prs(monkeypatch, tmp_path)
    ended = re.findall(r"<td>(closed completed in 6\.0 h by .*?)</td>", _row(page, "widgets#1"))
    assert ended == [
        f'closed completed in 6.0 h by <a href="https://github.com/{REPO}/pull/301" '
        'rel="noopener noreferrer">#301</a>'
    ]

    def row_for(url: str, issue_url: str) -> str:
        issue = OriginIssue(
            key="b#1", repo="a/b", number=1, title="t", url=issue_url,
            created_at="2026-09-01T00:00:00Z", state="closed", reason="completed",
            closing_prs=[ClosingPr(repo="a/b", number=5, title="x", url=url)],
        )  # fmt: skip
        facts = OriginsFacts(
            scope="a/b", since="2026-09-01", collected_at="2026-09-02T00:00:00Z", issues=[issue]
        )
        page = render_origins(
            facts, Origins(), scope="a--b", forge=ForgeGap("missing"), scope_args=["--repo", "a/b"]
        )
        return _row(page, "b#1")

    unsafe = row_for("javascript:alert(1)", "http://example.test/a/b/issues/1")
    assert "by #5" in unsafe and "javascript:" not in unsafe
    assert not re.search(r"<a [^>]*>#5</a>", unsafe)
    # the same PR with a known https url links to it
    safe = row_for("https://example.test/a/b/pull/5", "https://example.test/a/b/issues/1")
    assert 'href="https://example.test/a/b/pull/5"' in safe


def test_a_non_https_pr_url_is_never_an_href() -> None:
    from fr.triage.origins import (
        ForgeGap,
        MergedPr,
        Origin,
        OriginIssue,
        Origins,
        OriginsFacts,
        render_origins,
    )

    issue = OriginIssue(
        key="b#1", repo="a/b", number=1, title="t", url="https://example.test/a/b/issues/1",
        created_at="2026-09-01T00:00:00Z", state="open",
    )  # fmt: skip
    origins = Origins(
        issues={
            "b#1": Origin(
                category="new-feature", source="hand", severity="low", reason="r", pr="a/b#5"
            )
        }
    )
    facts = OriginsFacts(
        scope="a/b", since="2026-09-01", collected_at="2026-09-02T00:00:00Z", issues=[issue],
        prs=[MergedPr(repo="a/b", number=5, title="<img src=x onerror=1>",
                      url="javascript:alert(1)", merged_at="2026-09-02T00:00:00Z")],
    )  # fmt: skip
    page = render_origins(
        facts, origins, scope="a--b", forge=ForgeGap("missing"), scope_args=["--repo", "a/b"]
    )
    row = _pr_row(page, "a/b#5")
    assert "javascript:" not in row and "<img" not in row
    assert "&lt;img src=x onerror=1&gt;" in row  # the title is shown, as text


def _page_with_prs(
    monkeypatch: pytest.MonkeyPatch, d: Path, *, merged: tuple[int, ...] = (102,)
) -> str:
    """The page with the PRs numbered *merged* collected: 102 is named by two new-feature
    issues (3, 11) and one leftover (4); 103 is named but, by default, not collected."""
    forge = OriginsForge()
    forge.prs += [raw_pr(n, True, []) for n in merged]
    assert _run(monkeypatch, "collect", d, "--since", SINCE, forge=forge).exit_code == 0
    (d / "origins.yaml").write_text(classification_yaml(causes=CAUSES), encoding="utf-8")
    (d / "judgements.yaml").write_text(JUDGEMENTS, encoding="utf-8")
    assert _run(monkeypatch, "render", d).exit_code == 0
    return (d / "origins.html").read_text(encoding="utf-8")


def _details_without_id(page: str) -> list[str]:
    """The opening tag of each `details` in *page*'s `main` that holds an inspectable link
    and has no id; a `details` that is itself an item to inspect (an Issues row) opens in the
    inspector, not in place, so it needs none."""
    main = page[page.index("<main>") : page.index("</main>")]
    out, stack = [], []
    for m in re.finditer(r"<details\b[^>]*>|</details>|\sdata-inspect=", main):
        tag = m.group(0)
        if tag.startswith("<details"):
            stack.append([tag, False])
        elif tag == "</details>":
            opened, holds = stack.pop()
            itself = "data-inspect=" in opened
            if holds and not itself and not re.search(r'\sid="[^"]+"', opened):
                out.append(opened)
        else:
            for frame in stack:
                frame[1] = True
    return out


def test_every_details_holding_an_inspectable_link_has_a_stable_unique_id_on_every_page(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Review p1-r23 (spec 2026-12-batch-triage-interactions R9): the history entry keeps a
    section open by its id, so a reload or a return keeps open every `details` around an
    inspected issue only when each has one. Origins here holds its PR leaderboards' lists."""
    from tests.unit.test_triage_history import _finished
    from tests.unit.test_triage_history import _page as history
    from tests.unit.test_triage_roadmap_render import _filterable
    from tests.unit.test_triage_shell import six

    pages = six()
    pages["origins"] = _page_with_prs(monkeypatch, tmp_path)
    pages["history"] = history(*_finished())
    pages["roadmap"] = _filterable()
    assert '<details id="named-new-feature-' in pages["origins"]
    for key, page in pages.items():
        assert _details_without_id(page) == [], key
        main = page[page.index("<main>") : page.index("</main>")]
        assert ' data-inspect="' in main, f"{key} has no key to inspect: it proves nothing"
        ids = re.findall(r'<details\b[^>]*\sid="([^"]+)"', main)
        assert len(ids) == len(set(ids)), key
    (tmp_path / "again").mkdir()
    again = _page_with_prs(monkeypatch, tmp_path / "again")
    assert re.findall(r'<details id="(named-[^"]+)"', again) == re.findall(
        r'<details id="(named-[^"]+)"', pages["origins"]
    ), "the same ids from the same inputs"


def _folds(section: str) -> list[tuple[str, str, str]]:
    """(category, count, body) of each group fold in the "Every issue" section."""
    return re.findall(
        r'<details id="issue-group-([a-z-]+)" class="fold"[^>]*><summary>[^<]*'
        r'<span class="count" data-f-count="items">(\d+)</span></summary>(.*?)</details>',
        section,
        re.S,
    )


def test_every_issue_is_a_plain_section_with_a_closed_fold_per_group(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from fr.triage.origins import CATEGORIES

    page = _page(monkeypatch, tmp_path)
    section = _section(page, "issue-table")
    assert re.search(r"<h2>Every issue</h2>", section)
    assert 'id="issue-table-fold"' not in page  # no longer one fold around the table
    folds = _folds(section)
    # CATEGORIES order then unclassified, each closed, each with its count (by hand from ROWS)
    assert [c for c, _, _ in folds] == [*CATEGORIES, "unclassified"]
    assert [n for _, n, _ in folds] == ["3", "2", "3", "3", "2", "2", "0"]
    assert not re.search(r'<details id="issue-group-[^>]*\bopen\b', section)
    for category, count, body in folds:
        rows = re.findall(r'<tr data-key=[^>]*data-f-category="([a-z-]+)"', body)
        assert rows == [category] * int(count), category
    # the folds replace the category buttons
    assert 'data-filter="' not in page


def test_the_bar_before_every_issue_filters_state_and_category_and_is_hidden_without_scripts(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from fr.triage.origins import CATEGORIES

    page = _page(monkeypatch, tmp_path)
    section = _section(page, "issue-table")
    bar = re.search(r'<div class="fbar"[^>]*>.*?</ul></div>', page, re.S)
    assert bar and " hidden>" in bar.group(0)[:200]
    assert bar.end() <= page.index('<section id="issue-table">'), "before it, outside it"
    dims = dict(re.findall(r'<li data-dim="([a-z]+)" data-name="[^"]+"><ul>(.*?)</ul>', bar[0]))
    assert re.findall(r'data-value="([a-z]+)"', dims["state"]) == ["open", "closed"]
    assert re.findall(r'data-value="([a-z-]+)"', dims["category"]) == [
        *CATEGORIES, "unclassified",
    ]  # fmt: skip
    # with scripts off every row shows
    assert not re.search(r"<tr (?![^>]*class=\"none\")[^>]*\bhidden\b", section)


def test_each_group_table_holds_a_hidden_placeholder_the_filter_shows_when_no_row_does(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    section = _section(_page(monkeypatch, tmp_path), "issue-table")
    folds = [(c, b) for c, n, b in _folds(section) if n != "0"]
    assert len(folds) == 6
    for category, body in folds:
        placeholder = re.findall(r'<tr class="none"([^>]*)><td colspan="8">([^<]*)</td></tr>', body)
        assert len(placeholder) == 1, category
        attrs, text = placeholder[0]
        assert attrs.split() == ["data-f-empty", "hidden"] and text == "No issue.", category
        # inside the table body the bar toggles, and not an item the group counts
        assert body.index('class="none"') > body.index("<tbody>")
        assert "data-item" not in attrs


def test_each_row_carries_its_state_for_the_filter_to_read(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    section = _section(_page(monkeypatch, tmp_path), "issue-table")
    states = {
        key: state
        for key, state in re.findall(
            r'<tr [^>]*data-item="([^"]+)"[^>]*data-f-state="([a-z]+)"', section
        )
    }
    assert len(states) == 15
    # by hand from ROWS: 3, 8, 11 and 13 are still open
    assert {k for k, v in states.items() if v == "open"} == {
        "widgets#3", "widgets#8", "widgets#11", "widgets#13"
    }  # fmt: skip


def test_the_bar_counts_the_groups_as_the_one_script_beside_the_shared_page_script(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The shared bar's script writes the groups' counts (spec 2027-01-batch-issue-filters R9):
    Origins has no counting script of its own."""
    from fr.triage import origins
    from fr.triage.components import PAGE_SCRIPT
    from fr.triage.filters import FILTER_SCRIPT

    page = _page(monkeypatch, tmp_path)
    assert page.count("<script") == 3, "the address script, the page's own, then the shell's"
    assert not hasattr(origins, "STATE_FILTER_SCRIPT")
    assert not hasattr(origins, "GROUP_COUNT_SCRIPT")
    assert f"<script>{FILTER_SCRIPT}</script>" in page
    assert PAGE_SCRIPT in page


def test_render_ends_in_a_conclusion_linking_each_cause_to_its_batch(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    page = _page(monkeypatch, tmp_path)
    sections = re.findall(r'<section[^>]*id="([a-z-]+)"', page)
    assert sections[2] == "conclusion"  # R7: right after where the issues came from
    concl = _section(page, "conclusion")
    assert "Feature work lands half-done" in concl
    assert "Require a follow-up checklist before merge" in concl
    assert 'href="overview.html#batch-finish-widgets"' in concl
    # a batch the judgements do not hold is shown as unresolved, never dropped
    assert re.search(r'class="unresolved"[^>]*>[^<]*ghost-batch', concl)
    # a cause with no batch says so
    assert "no batch yet" in _text(concl)


def test_sections_follow_r7_and_the_issue_table_is_a_closed_fold(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    page = _page(monkeypatch, tmp_path)
    ids = re.findall(r'<section[^>]*id="([a-z-]+)"', page)
    assert ids == [
        "coverage",
        "origin-counts",
        "conclusion",
        "filings-per-day",
        "time-to-fix",
        "pr-leaderboards",
        "issue-table",
    ]
    table = _section(page, "issue-table")
    assert "<h2>Every issue</h2>" in table and "<table" in table


def test_the_origins_page_carries_its_nav_and_goal(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    page = _page(monkeypatch, tmp_path)
    assert re.search(r'<a [^>]*href="origins.html"[^>]*aria-current="page"', page)
    assert "Where do defects come from, and what process change stops them?" in page
    assert page.index('class="pages"') < page.index("</header>") < page.index('id="origin-counts"')


def test_a_manifest_fragment_survives_render_at_its_position(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _collect(monkeypatch, tmp_path)
    (tmp_path / "origins.yaml").write_text(classification_yaml(causes=CAUSES), encoding="utf-8")
    d = tmp_path / "origins"
    d.mkdir()
    (d / "manifest.yaml").write_text(
        "sections:\n  - origin-counts\n  - analysis.html\n  - conclusion\n", encoding="utf-8"
    )
    (d / "analysis.html").write_text("<p>HAND WRITTEN</p>", encoding="utf-8")
    for _ in range(2):  # a second render loses nothing
        assert _run(monkeypatch, "render", tmp_path).exit_code == 0
        page = (tmp_path / "origins.html").read_text(encoding="utf-8")
        at = [page.index(x) for x in ('id="origin-counts"', "HAND WRITTEN", 'id="conclusion"')]
        assert at == sorted(at)
        assert 'id="issue-table"' in page  # omitted generated names are appended


def test_a_malformed_origins_fragment_is_refused_and_nothing_is_written(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _collect(monkeypatch, tmp_path)
    (tmp_path / "origins.yaml").write_text(classification_yaml(), encoding="utf-8")
    d = tmp_path / "origins"
    d.mkdir()
    (d / "manifest.yaml").write_text("sections:\n  - bad.html\n", encoding="utf-8")
    (d / "bad.html").write_text("<div>open", encoding="utf-8")
    r = _run(monkeypatch, "render", tmp_path)
    assert r.exit_code == 2 and "bad.html" in r.output
    assert not (tmp_path / "origins.html").exists()


def test_every_batch_is_unresolved_when_there_is_no_judgements_file(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _collect(monkeypatch, tmp_path)
    (tmp_path / "origins.yaml").write_text(classification_yaml(causes=CAUSES), encoding="utf-8")
    assert _run(monkeypatch, "render", tmp_path).exit_code == 0
    concl = _section((tmp_path / "origins.html").read_text(encoding="utf-8"), "conclusion")
    assert len(re.findall(r'class="unresolved"', concl)) == 2 and "href=" not in concl


def test_render_is_a_proper_page_on_the_shared_components(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from fr.triage.shell import SHELL_CSS

    page = _page(monkeypatch, tmp_path)
    assert re.search(r"<title>[^<]*widgets[^<]*</title>", page)
    assert SHELL_CSS in page
    assert ':root[data-theme="dark"]' in page


def test_a_missing_figure_is_an_em_dash_never_zero(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _collect(monkeypatch, tmp_path)
    (tmp_path / "origins.yaml").write_text("schema: 1\nissues: {}\n", encoding="utf-8")
    assert _run(monkeypatch, "render", tmp_path).exit_code == 0
    page = (tmp_path / "origins.html").read_text(encoding="utf-8")
    assert "15 unclassified" in _text(page)
    ttf = _text(_section(page, "time-to-fix"))
    assert "—" in ttf
    shares = _text(_section(page, "origin-counts"))
    assert "0%" not in shares and "—" in shares


def test_render_escapes_untrusted_text(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    forge = OriginsForge()
    forge.issues[0]["title"] = "<script>alert(1)</script>"
    r = _run(monkeypatch, "collect", tmp_path, "--since", SINCE, forge=forge)
    assert r.exit_code == 0
    (tmp_path / "origins.yaml").write_text(classification_yaml(), encoding="utf-8")
    assert _run(monkeypatch, "render", tmp_path).exit_code == 0
    page = (tmp_path / "origins.html").read_text(encoding="utf-8")
    assert "<script>alert" not in page and page.count("<script") == 3


def test_origins_classification_vocabulary_is_closed() -> None:
    from fr.triage.origins import CATEGORIES, SOURCES

    assert CATEGORIES == ("latent", "regression", "new-feature", "leftover", "gap", "duplicate")
    assert SOURCES == ("pipeline", "recording", "hand")
    assert yaml.safe_load(classification_yaml())["schema"] == 1


def test_a_regression_without_its_pr_is_refused(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _collect(monkeypatch, tmp_path)
    (tmp_path / "origins.yaml").write_text(
        "schema: 1\nissues:\n  widgets#2: {category: regression, source: pipeline,"
        " severity: low, reason: x}\n",
        encoding="utf-8",
    )
    r = _run(monkeypatch, "check", tmp_path)
    assert r.exit_code == 2 and "must name the PR" in r.output.replace("\n", " ")


# ------------------------------------------- review rj-1..rj-5 (legibility, scope, fields)


def _days_facts(n_days: int) -> Any:
    """Facts with `n_days` consecutive days, day i holding 1 + i % 4 issues."""
    from datetime import UTC, datetime

    from fr.triage.model import Scope
    from fr.triage.origins import collect_origins, parse_since

    forge = OriginsForge()
    forge.issues = []
    forge.prs = []
    n = 1
    base = datetime(2026, 7, 1, tzinfo=UTC)
    for i in range(n_days):
        day = base.toordinal() + i
        stamp = datetime.fromordinal(day).strftime("%Y-%m-%d")
        for _ in range(1 + i % 4):
            forge.issues.append(
                __import__("tests.unit.triage_origins_fixtures", fromlist=["raw_issue"]).raw_issue(
                    n, f"{stamp}T08:00:00Z", None, ""
                )
            )
            n += 1
    return collect_origins(
        forge,
        Scope(kind="repo", target=REPO),
        since=parse_since("2026-07-01"),
        now=datetime(2026, 10, 1, tzinfo=UTC),
    )


def _chart_numbers(svg: str) -> dict[str, Any]:
    view = re.search(r'viewBox="0 0 (\d+) (\d+)"', svg)
    assert view
    labels = [
        (float(x), t)
        for x, t in re.findall(r'<text[^>]*x="([\d.]+)" y="140"[^>]*>([^<]+)</text>', svg)
    ]
    bars = [
        (int(c), float(h)) for c, h in re.findall(r'data-count="(\d+)"[^>]*height="([\d.]+)"', svg)
    ]
    return {"w": int(view.group(1)), "labels": labels, "bars": bars, "svg": svg}


@pytest.mark.parametrize("days", [5, 14, 60])
def test_chart_is_drawn_at_its_natural_size_never_stretched(days: int) -> None:
    from fr.triage.origins import CSS as PAGE_CSS
    from fr.triage.origins import _chart
    from fr.triage.shell import SHELL_CSS

    css = SHELL_CSS + PAGE_CSS
    page = _chart(_days_facts(days))
    c = _chart_numbers(page)
    # a fixed pixel size: the svg carries its own width and caps at it
    assert f'width="{c["w"]}"' in c["svg"] and f"max-width:{c['w']}px" in c["svg"]
    assert c["w"] >= 28 * days  # at least one natural slot per day
    assert c["w"] >= 280  # a minimum width, so five days is not blown up either
    # only the chart scrolls: it sits in an overflow-x wrapper, the CSS never makes it 100%
    assert '<div class="scroll"><svg class="chart"' in page
    assert re.search(r"\.scroll\s*\{[^}]*overflow-x:\s*auto", css)
    rule = re.search(r"svg\.chart\s*\{([^}]*)\}", css)
    assert rule and "width: 100%" not in rule.group(1) and "width:100%" not in rule.group(1)
    assert "stroke:var(--line)" in page and "fill:var(--accent)" in page
    assert "fill:var(--muted)" in page


@pytest.mark.parametrize("days", [5, 14, 60])
def test_chart_x_labels_never_overlap_and_stay_inside_the_chart(days: int) -> None:
    from fr.triage.origins import _chart

    c = _chart_numbers(_chart(_days_facts(days)))
    char_w = 6.0  # a 10px monospace glyph advances ~6px
    spans = [(x - len(t) * char_w / 2, x + len(t) * char_w / 2) for x, t in c["labels"]]
    assert spans
    for (_, right), (left, _) in zip(spans, spans[1:], strict=False):
        assert right < left, "x labels overlap"
    assert spans[0][0] >= 0 and spans[-1][1] <= c["w"]
    assert c["labels"][0][1] == "07-01"  # the first day is always labelled


@pytest.mark.parametrize("days", [5, 14, 60])
def test_chart_bar_heights_stay_proportional_to_the_count(days: int) -> None:
    from fr.triage.origins import _chart

    bars = _chart_numbers(_chart(_days_facts(days)))["bars"]
    assert len(bars) == days
    per_issue = {round(h / count, 2) for count, h in bars if count}
    assert len(per_issue) == 1  # every bar is the same height per issue
    assert max(h for _, h in bars) == 100.0  # the tallest fills the plot


def test_issue_table_keeps_short_columns_whole_and_scrolls_instead() -> None:
    from fr.triage.origins import CSS

    assert not re.search(r"th,\s*td\s*\{[^}]*overflow-wrap:\s*anywhere", CSS)
    assert re.search(r"table\s*\{[^}]*min-width:\s*\d+px", CSS)
    assert re.search(r"(td|th)\.(wrap|title|why)[^{]*\{[^}]*overflow-wrap:\s*break-word", CSS)


def test_issue_table_sits_in_the_scroll_wrapper_and_title_why_cells_may_wrap(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    table = _section(_page(monkeypatch, tmp_path), "issue-table")
    assert '<div class="scroll"><table' in table
    assert re.search(r'<th class="wrap">Title</th>', table)
    assert re.search(r'<th class="wrap">Why</th>', table)
    assert re.search(r'<td class="wrap">Widget defect 1</td>', table)
    assert "<th>Severity</th>" in table  # a short column stays a plain cell


class _ManyForge(ViewerReads):
    """Per-repo issues and PRs, with optional repos that fail and optional full lists."""

    def __init__(self, repos: list[str], *, fail: tuple[str, ...] = ()) -> None:
        self.associations = {}
        self.association_calls = []
        self.repos = repos
        self.fail = fail
        self.listed: list[str] = []
        self.fields: list[Any] = []

    def list_repos(self, *, owner: str, limit: int) -> list[dict[str, Any]]:
        return [{"name": r.split("/")[1], "isArchived": False} for r in self.repos]

    def list_issues(self, *, repo: str, state: str, limit: int, **kw: Any) -> list[dict[str, Any]]:
        from fr.triage.errors import ForgeError

        from tests.unit.triage_origins_fixtures import raw_issue

        if repo in self.fail:
            raise ForgeError("HTTP 404")
        self.listed.append(repo)
        self.fields.append(kw.get("fields"))
        row = raw_issue(1, "2026-09-02T08:00:00Z", "2026-09-02T09:00:00Z", "COMPLETED")
        row["url"] = f"https://github.com/{repo}/issues/1"
        return [row]

    def list_prs(self, *, repo: str, state: str, limit: int) -> list[dict[str, Any]]:
        owner, name = repo.split("/")
        pr: dict[str, Any] = {
            "number": 7 if name == "alpha" else 8,
            "title": f"fix {name}",
            "author": {"login": MAINTAINER},
            "state": "MERGED",
            "isDraft": False,
            "createdAt": "2026-09-01T00:00:00Z",
            "mergedAt": "2026-09-02T09:00:00Z",
            "url": f"https://github.com/{repo}/pull/9",
            "headRefName": "x",
            "closingIssuesReferences": [
                {"number": 1, "repository": {"name": name, "owner": {"login": owner}}}
            ],
        }
        return [pr]


def _collect_scope(forge: Any, scope: Any, **kw: Any) -> Any:
    from datetime import UTC, datetime

    from fr.triage.origins import collect_origins, parse_since

    return collect_origins(
        forge, scope, since=parse_since("2026-09-01"), now=datetime(2026, 10, 1, tzinfo=UTC), **kw
    )


def test_group_scope_collects_each_repo_with_its_own_closing_pr_map() -> None:
    from fr.triage.model import Scope

    forge = _ManyForge(["example-org/alpha", "example-org/beta"])
    facts = _collect_scope(forge, Scope.group(["example-org/beta", "example-org/alpha"]))
    assert forge.listed == ["example-org/alpha", "example-org/beta"]
    by_repo = {i.repo: i for i in facts.issues}
    # #1 of each repo is closed by THAT repo's PR, not the other's
    assert [(p.repo, p.number) for p in by_repo["example-org/alpha"].closing_prs] == [
        ("example-org/alpha", 7)
    ]
    assert [(p.repo, p.number) for p in by_repo["example-org/beta"].closing_prs] == [
        ("example-org/beta", 8)
    ]
    assert facts.warnings == []


def test_org_scope_lists_the_owners_repos_and_skips_archived() -> None:
    from fr.triage.model import Scope

    forge = _ManyForge(["example-org/alpha", "example-org/beta"])
    facts = _collect_scope(forge, Scope(kind="org", target="example-org"))
    assert forge.listed == ["example-org/alpha", "example-org/beta"]
    assert facts.scope == "example-org" and len(facts.issues) == 2


def test_org_with_more_repos_than_the_limit_warns_it_is_truncated() -> None:
    from fr.triage.model import Scope

    forge = _ManyForge(["example-org/alpha", "example-org/beta"])
    facts = _collect_scope(forge, Scope(kind="org", target="example-org"), repo_limit=2)
    assert any("repo list" in w and "(2)" in w and "example-org" in w for w in facts.warnings)
    quiet = _collect_scope(forge, Scope(kind="org", target="example-org"), repo_limit=3)
    assert quiet.warnings == []


def test_a_repo_that_cannot_be_read_is_a_warning_and_the_rest_collect() -> None:
    from fr.triage.model import Scope

    forge = _ManyForge(["example-org/alpha", "example-org/beta"], fail=("example-org/beta",))
    facts = _collect_scope(forge, Scope.group(["example-org/alpha", "example-org/beta"]))
    assert [i.repo for i in facts.issues] == ["example-org/alpha"]
    assert facts.warnings == ["skipped example-org/beta: HTTP 404"]


def test_no_readable_repo_is_the_error() -> None:
    from fr.triage.errors import ForgeError
    from fr.triage.model import Scope

    forge = _ManyForge(["example-org/alpha"], fail=("example-org/alpha",))
    with pytest.raises(ForgeError, match="no repo of .* could be read.*HTTP 404"):
        _collect_scope(forge, Scope.group(["example-org/alpha"]))


def test_a_full_issue_list_and_a_full_pr_list_inside_the_window_each_refuse() -> None:
    """gh#888: a full page that does not reach the window's start is refused, never
    collected with a warning and partial counts."""
    from fr.triage.errors import TriageError
    from fr.triage.model import Scope

    scope = Scope(kind="repo", target="example-org/alpha")
    forge = _ManyForge(["example-org/alpha"])
    with pytest.raises(TriageError) as err:
        _collect_scope(forge, scope, issue_limit=1, pr_limit=1)
    assert "issue list returned its newest 1" in str(err.value)
    assert "PR list returned its newest 1" in str(err.value)
    quiet = _collect_scope(forge, scope, issue_limit=2, pr_limit=2)
    assert quiet.warnings == []


class _FullPrForge(_ManyForge):
    """A PR list that reaches back before --since and is exactly as long as its limit."""

    def list_prs(self, *, repo: str, state: str, limit: int) -> list[dict[str, Any]]:
        (inside,) = super().list_prs(repo=repo, state=state, limit=limit)
        older = {**inside, "number": 3, "createdAt": "2026-08-01T00:00:00Z"}
        return [inside, older][:limit]


def test_a_full_pr_list_warns_that_prs_created_before_the_page_may_be_missing() -> None:
    """The PR list is ordered by creation: a PR created before --since but merged inside the
    window can sit beyond a full page, so a full list is named, never silently trusted."""
    from fr.triage.model import Scope

    scope = Scope(kind="repo", target="example-org/alpha")
    full = _collect_scope(_FullPrForge(["example-org/alpha"]), scope, pr_limit=2)
    assert len(full.warnings) == 1
    warning = full.warnings[0]
    assert "example-org/alpha" in warning and "PR list" in warning and "not collected" in warning
    # a list shorter than its limit read everything: no warning
    short = _collect_scope(_FullPrForge(["example-org/alpha"]), scope, pr_limit=3)
    assert short.warnings == []


def test_origins_asks_for_its_own_issue_fields_and_triage_collect_is_unchanged() -> None:
    from fr import gh
    from fr.triage.model import Scope

    # the shared constant is what it was before origins existed
    assert gh.ISSUE_LIST_FIELDS == "number,title,labels,createdAt,updatedAt,url,body"
    for needed in ("state", "closedAt", "stateReason"):
        assert needed in gh.ORIGINS_ISSUE_LIST_FIELDS.split(",")
    assert set(gh.ISSUE_LIST_FIELDS.split(",")) <= set(gh.ORIGINS_ISSUE_LIST_FIELDS.split(","))
    forge = _ManyForge(["example-org/alpha"])
    _collect_scope(forge, Scope(kind="repo", target="example-org/alpha"))
    assert forge.fields == [gh.ORIGINS_ISSUE_LIST_FIELDS]


def test_gh_issue_list_passes_the_fields_it_is_given(monkeypatch: pytest.MonkeyPatch) -> None:
    from fr import gh

    seen: list[list[str]] = []
    monkeypatch.setattr(gh, "_run_gh", lambda args: seen.append(args) or "[]")
    gh.list_issues(repo="example-org/alpha", state="open", limit=5)
    gh.list_issues(
        repo="example-org/alpha", state="all", limit=5, fields=gh.ORIGINS_ISSUE_LIST_FIELDS
    )
    assert seen[0][-1] == gh.ISSUE_LIST_FIELDS
    # `authorAssociation` is REST-only: the gh CLI has no such field, so it is dropped here
    assert seen[1][-1] == gh.ORIGINS_ISSUE_LIST_FIELDS.replace(",authorAssociation", "")


def test_a_bad_origins_yaml_fails_every_verb_that_reads_it(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _collect(monkeypatch, tmp_path)
    (tmp_path / "origins.yaml").write_text(
        "schema: 1\nissues:\n  widgets#2: {category: regression, source: pipeline,"
        " severity: low, reason: x}\n",
        encoding="utf-8",
    )
    for verb in ("check", "render"):
        assert _run(monkeypatch, verb, tmp_path).exit_code == 2
    skill = Path("plugins/super-fr/skills/fr-origins/SKILL.md").read_text(encoding="utf-8")
    assert "fails every verb that reads it" in skill
    # A duplicate's target is checked since schema 2 (triage-pages-goal R10); only its
    # `reason` stays prose, and the skill must say which is which (review p5-r5).
    assert "prose-only" not in skill
    assert "duplicate_of" in skill and "still prose" in skill


# ------------------------------------------------ schema 2 (triage-pages-goal R10)


def _write_classification(d: Path, body: str, *, schema: int = 2) -> None:
    (d / "origins.yaml").write_text(f"schema: {schema}\n" + body, encoding="utf-8")


def test_facts_are_schema_2_and_origins_yaml_loads_1_and_2(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from fr.triage.origins import (
        CLASSIFICATION_SCHEMA,
        FACTS_SCHEMA,
        load_origins,
        load_origins_facts,
    )

    facts = _collect(monkeypatch, tmp_path)
    assert facts["schema"] == FACTS_SCHEMA == 2
    assert CLASSIFICATION_SCHEMA == 3
    assert load_origins_facts(tmp_path / "origins-facts.json").scope
    for schema in (1, 2, 3):
        (tmp_path / "origins.yaml").write_text(
            classification_yaml().replace("schema: 1", f"schema: {schema}"), encoding="utf-8"
        )
        assert len(load_origins(tmp_path / "origins.yaml").issues) == 15
    (tmp_path / "origins.yaml").write_text(
        classification_yaml().replace("schema: 1", "schema: 4"), encoding="utf-8"
    )
    with pytest.raises(Exception, match="`schema: 1`, `schema: 2` or `schema: 3`"):
        load_origins(tmp_path / "origins.yaml")


def test_duplicate_of_needs_the_duplicate_category(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _collect(monkeypatch, tmp_path)
    _write_classification(
        tmp_path,
        "issues:\n  widgets#3: {category: gap, source: hand, severity: low, reason: x,"
        " duplicate_of: 'widgets#4'}\n",
    )
    r = _run(monkeypatch, "check", tmp_path)
    assert r.exit_code == 2 and "duplicate" in r.output.replace("\n", " ")


def test_introduced_in_on_a_regression_is_refused(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _collect(monkeypatch, tmp_path)
    _write_classification(
        tmp_path,
        "issues:\n  widgets#2: {category: regression, source: hand, severity: low, reason: x,"
        " pr: 'example-org/widgets#101', introduced_in: 'example-org/widgets#100'}\n",
    )
    r = _run(monkeypatch, "check", tmp_path)
    assert r.exit_code == 2 and "introduced_in" in r.output.replace("\n", " ")


def test_duplicate_of_is_normalised() -> None:
    from fr.triage.origins import Origin

    o = Origin(
        category="duplicate", source="hand", severity="low", reason="x", duplicate_of="Widgets#4"
    )
    assert o.duplicate_of == "widgets#4"


def test_check_reports_a_duplicate_target_outside_the_window(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _collect(monkeypatch, tmp_path)
    (tmp_path / "origins.yaml").write_text(
        classification_yaml()
        .replace("schema: 1", "schema: 2")
        .replace(
            "  widgets#6:\n    category: duplicate\n",
            "  widgets#6:\n    duplicate_of: widgets#99\n    category: duplicate\n",
        ),
        encoding="utf-8",
    )
    r = _run(monkeypatch, "check", tmp_path)
    assert r.exit_code == 0
    out = r.output.replace("\n", " ")
    assert "duplicate target outside the window (1)" in out and "widgets#6" in out


def _dup_page(monkeypatch: pytest.MonkeyPatch, d: Path, extra_6: str, extra_14: str = "") -> str:
    _collect(monkeypatch, d)
    text = classification_yaml().replace("schema: 1", "schema: 2")
    text = text.replace(
        "  widgets#6:\n    category: duplicate\n",
        f"  widgets#6:\n    category: duplicate\n{extra_6}",
    )
    text = text.replace(
        "  widgets#14:\n    category: duplicate\n",
        f"  widgets#14:\n    category: duplicate\n{extra_14}",
    )
    (d / "origins.yaml").write_text(text, encoding="utf-8")
    r = _run(monkeypatch, "render", d)
    assert r.exit_code == 0, r.output
    return (d / "origins.html").read_text(encoding="utf-8")


def _row(page: str, key: str) -> str:
    m = re.search(rf'<tr[^>]*id="origin-{re.escape(key)}".*?</tr>', page, flags=re.S)
    assert m, f"no row {key}"
    return m.group(0)


def test_every_issue_row_has_an_anchor_and_a_duplicate_links_its_original(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    page = _dup_page(
        monkeypatch,
        tmp_path,
        "    duplicate_of: widgets#5\n",
        "    duplicate_of: widgets#99\n",
    )
    assert 'id="origin-widgets#1"' in page
    # original inside the window: anchor link to its row
    assert 'href="#origin-widgets%235"' in _row(page, "widgets#6")
    # outside the window, same repo: the duplicate's own url with the number replaced
    assert f"https://github.com/{REPO}/issues/99" in _row(page, "widgets#14")


def test_a_duplicate_of_another_repo_outside_the_window_is_plain_text(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    page = _dup_page(monkeypatch, tmp_path, "    duplicate_of: gadgets#7\n")
    row = _row(page, "widgets#6")
    assert "gadgets#7" in row and "<a" not in row.split("duplicate")[-1].split("</td>")[0]


def test_related_pr_cell_shows_introduced_in_and_fixed_by(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    page = _dup_page(monkeypatch, tmp_path, "")
    _collect(monkeypatch, tmp_path)
    text = (
        classification_yaml()
        .replace("schema: 1", "schema: 2")
        .replace(
            "  widgets#3:\n    category: new-feature\n",
            "  widgets#3:\n    category: new-feature\n    introduced_in: example-org/widgets#90\n"
            "    fixed_by: example-org/widgets#91\n",
        )
    )
    (tmp_path / "origins.yaml").write_text(text, encoding="utf-8")
    assert _run(monkeypatch, "render", tmp_path).exit_code == 0
    row = _row((tmp_path / "origins.html").read_text(encoding="utf-8"), "widgets#3")
    # neither PR is in the facts, so the link is the github.com base plus the number (R11)
    assert "introduced in" in row and "widgets/issues/90" in row
    assert "fixed by" in row and "widgets/issues/91" in row
    assert "introduced in" not in _row(page, "widgets#3")


@pytest.mark.parametrize("target", ["foo", "widgets#", "#4", "widgets 4"])
def test_an_origins_duplicate_of_off_the_key_grammar_is_refused(target: str) -> None:
    """Review p3-r1: `Origin.duplicate_of` is held to the key grammar, as the judgement
    field is."""
    from fr.triage.origins import Origin

    with pytest.raises(ValueError, match="duplicate_of"):
        Origin(category="duplicate", source="hand", severity="low", reason="x", duplicate_of=target)


def test_an_origins_entry_that_duplicates_itself_is_refused(tmp_path: Path) -> None:
    """Review p3-r1: a self-reference is refused at load, naming the key."""
    from fr.triage.origins import load_origins

    (tmp_path / "origins.yaml").write_text(
        "schema: 2\nissues:\n  widgets#6: {category: duplicate, source: hand, severity: low,"
        " reason: x, duplicate_of: 'Widgets#6'}\n",
        encoding="utf-8",
    )
    with pytest.raises(Exception, match="widgets#6"):
        load_origins(tmp_path / "origins.yaml")


def test_origins_render_refreshes_the_nav_of_a_sibling_page(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from fr.triage.components import nav_html

    (tmp_path / "overview.html").write_text(
        f"<html>{nav_html('overview', ('overview',))}</html>\n", encoding="utf-8"
    )
    _page(monkeypatch, tmp_path)
    sibling = (tmp_path / "overview.html").read_text(encoding="utf-8")
    assert 'href="origins.html"' in sibling


def test_origins_render_writes_its_page_atomically(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    import fr.commands.triage_origins_cmd as cmd

    written: list[Path] = []
    real = cmd.write_text_atomic
    monkeypatch.setattr(
        cmd, "write_text_atomic", lambda p, t: (written.append(Path(p)), real(p, t))
    )
    _page(monkeypatch, tmp_path)
    assert tmp_path / "origins.html" in written

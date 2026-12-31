"""Origins dates its sources apart and says what it does not cover (spec
2026-12-batch-origins-freshness R1-R7; rows origins-separate-dates, origins-coverage,
origins-refresh-path).

Fictional scope `example-org/widgets`. The defect facts hold issues 1-6, four of them
classified; the forge facts hold 1-6 too, plus #20 (filed the day before the window), #21 (on
its first day), #22 (no creation date) and #23 (title withheld). Every expected figure is
worked out by hand from that: 4 classified of 6, 2 unclassified, 3 not collected yet.
"""

from __future__ import annotations

import html
import json
import re
import shlex
from collections.abc import Sequence
from datetime import UTC, date, datetime
from pathlib import Path

import pytest
from fr.cli import app
from fr.commands.triage_origins_cmd import read_forge, write_origins
from fr.triage.errors import TriageError
from fr.triage.model import Facts, Issue, Scope, Skipped, Truncation
from fr.triage.origins import (
    ForgeGap,
    OriginIssue,
    OriginsFacts,
    later_issues,
    load_origins,
    write_facts,
)
from typer.testing import CliRunner

REPO = "example-org/widgets"
SCOPE = Scope("repo", REPO)
SINCE = "2026-09-01"
DEFECT_AT = "2026-12-01T19:07:00Z"
FORGE_AT = "2026-12-31T08:40:00Z"
AT = datetime(2026, 12, 31, 8, 41, tzinfo=UTC)
URL = f"https://github.com/{REPO}/issues"
ARGS = ["--repo", REPO, "--dir", "/state/example"]


def _held(n: int) -> OriginIssue:
    return OriginIssue(
        key=f"widgets#{n}", repo=REPO, number=n, title=f"Widget defect {n}", url=f"{URL}/{n}",
        created_at=f"2026-09-{n + 1:02d}T10:00:00Z", state="open",
    )  # fmt: skip


def _forge_issue(n: int, created: str | None, title: str | None = None) -> Issue:
    return Issue(
        repo=REPO, number=n, title=f"Widget defect {n}" if title is None else title,
        state="open", url=f"{URL}/{n}", created_at=created,
    )  # fmt: skip


NEW = [
    _forge_issue(20, "2026-08-31T23:59:59Z"),  # before the window: out
    _forge_issue(21, "2026-09-01T00:00:00Z"),  # its first day: in
    _forge_issue(22, None),  # no creation date: in, with a dash
    _forge_issue(23, "2026-12-30T10:00:00Z", title=""),  # withheld
]


def _defect(n: int = 6, *, collected: str = DEFECT_AT) -> OriginsFacts:
    return OriginsFacts(
        scope=REPO, since=SINCE, collected_at=collected, issues=[_held(i) for i in range(1, n + 1)]
    )


def _forge(
    extra: Sequence[Issue] = NEW, *, collected: str = FORGE_AT, scope: str = "example-org--widgets"
) -> Facts:
    held = [_forge_issue(i, f"2026-09-{i + 1:02d}T10:00:00Z") for i in range(1, 7)]
    return Facts(
        scope=scope, kind="repo", collected_at=collected, repos=[REPO], issues=[*held, *extra]
    )


def _classification(keys: Sequence[int], classified_at: str | None = "2026-12-01") -> str:
    lines = ["schema: 3"]
    if classified_at is not None:
        lines.append(f"classified_at: {classified_at}")
    lines.append("issues:" if keys else "issues: {}")
    for n in keys:
        lines.append(f"  widgets#{n}: {{category: gap, source: hand, severity: low, reason: r{n}}}")
    return "\n".join(lines) + "\n"


def _state(
    d: Path,
    *,
    defect: OriginsFacts | None = None,
    forge: Facts | str | None = None,
    classified: Sequence[int] = (1, 2, 3, 4),
    classified_at: str | None = "2026-12-01",
) -> Path:
    d.mkdir(parents=True, exist_ok=True)
    write_facts(d / "origins-facts.json", defect or _defect())
    (d / "origins.yaml").write_text(_classification(classified, classified_at), encoding="utf-8")
    if isinstance(forge, str):
        (d / "facts.json").write_text(forge, encoding="utf-8")
    elif forge is not None:
        (d / "facts.json").write_text(json.dumps(forge.to_json()), encoding="utf-8")
    return d


def _page(d: Path, scope_args: Sequence[str] = ARGS) -> str:
    return write_origins(
        SCOPE, d, now=AT, scope_args=scope_args, warn=lambda m: None
    ).path.read_text(encoding="utf-8")


def _section(page: str, sid: str) -> str:
    m = re.search(rf'<section id="{sid}">.*?</section>', page, flags=re.S)
    assert m, f"no section {sid}"
    return m.group(0)


def _text(fragment: str) -> str:
    return html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", fragment)).strip())


def _sources(page: str) -> list[str]:
    line = re.search(r'<p class="sources">(.*?)</p>', page)
    assert line is not None
    return re.findall(r'<span class="source">(.*?)(?:<span class="age"></span>)?</span>', line[1])


def _counts(page: str) -> list[str]:
    block = re.search(r'<div class="counts">(.*?)</div>', page)
    assert block is not None
    return [_text(c) for c in re.findall(r'<span class="count">(.*?)</span>', block[1])]


# ------------------------------------------------------------ R1: classified_at


@pytest.mark.parametrize("schema", [1, 2, 3])
def test_classified_at_loads_on_every_schema_and_defaults_to_none(
    tmp_path: Path, schema: int
) -> None:
    path = tmp_path / "origins.yaml"
    path.write_text(f"schema: {schema}\nclassified_at: 2026-12-01\nissues: {{}}\n", "utf-8")
    assert load_origins(path).classified_at == date(2026, 12, 1)
    path.write_text(f"schema: {schema}\nissues: {{}}\n", "utf-8")
    assert load_origins(path).classified_at is None


@pytest.mark.parametrize("value", [
    "yesterday", "2026-12-01T10:00:00", "20261", "[2026]", "2026-13-40", "'20261201'",
    "'2026-W49-2'",
])  # fmt: skip
def test_a_classified_at_that_is_no_date_is_refused_with_the_file_name(
    tmp_path: Path, value: str
) -> None:
    path = tmp_path / "origins.yaml"
    path.write_text(f"schema: 3\nclassified_at: {value}\nissues: {{}}\n", "utf-8")
    with pytest.raises(TriageError, match=re.escape(str(path))):
        load_origins(path)


# --------------------------------------------------------- R2: the source line


def test_the_source_line_dates_defects_classification_forge_and_render_in_order(
    tmp_path: Path,
) -> None:
    shown = _sources(_page(_state(tmp_path, forge=_forge())))
    assert shown == [
        'defect facts <time datetime="2026-12-01T19:07:00Z">2026-12-01 19:07 UTC</time>',
        'classification <time datetime="2026-12-01">2026-12-01</time>',
        'forge facts <time datetime="2026-12-31T08:40:00Z">2026-12-31 08:40 UTC</time>',
        'rendered <time datetime="2026-12-31T08:41:00Z">2026-12-31 08:41 UTC</time>',
    ]


def test_no_classified_at_and_no_facts_json_say_never(tmp_path: Path) -> None:
    shown = _sources(_page(_state(tmp_path, classified_at=None)))
    assert shown[1:3] == ["classification never", "forge facts never"]


@pytest.mark.parametrize(
    ("forge", "text"),
    [("{not json", "unreadable"), (_forge(scope="example-org--gears"), "for another scope")],
    ids=["unreadable", "another-scope"],
)
def test_an_unreadable_or_other_scope_facts_json_is_plain_text_with_no_time(
    tmp_path: Path, forge: Facts | str, text: str
) -> None:
    page = _page(_state(tmp_path, forge=forge))
    assert f'<span class="source">forge facts {text}</span>' in page
    assert _sources(page)[2] == f"forge facts {text}"


# ------------------------------------------------------------- R3-R5: coverage


def test_three_figures_that_differ_and_the_masthead_shows_the_last_two(tmp_path: Path) -> None:
    page = _page(_state(tmp_path, forge=_forge()))
    cov = _section(page, "coverage")
    assert 'data-coverage="classified">4</b> of 6 (<span data-coverage="share">67%</span>)' in cov
    assert 'data-coverage="unclassified">2</b>' in cov
    assert 'data-coverage="not-collected">3</b>' in cov
    assert _counts(page) == [
        "6 issues filed since 2026-09-01",
        "2 unclassified",
        "3 not collected yet",
    ]


def test_the_window_rule_and_the_rows_of_the_new_issues(tmp_path: Path) -> None:
    later = later_issues(_defect(), _forge())
    assert [i.number for i in later.issues] == [23, 21, 22]  # newest first, undated last
    cov = _section(_page(_state(tmp_path, forge=_forge())), "coverage")
    rows = dict(re.findall(r'<li data-key="([^"]+)">(.*?)</li>', cov))
    assert "widgets#20" not in rows
    assert _text(rows["widgets#21"]) == "widgets#21 Widget defect 21 filed 2026-09-01"
    assert _text(rows["widgets#22"]) == "widgets#22 Widget defect 22 filed —"
    assert _text(rows["widgets#23"]) == "widgets#23 title withheld filed 2026-12-30"
    assert "open and judged issues only, so there can be more" in _text(cov)


def test_the_new_issues_enter_no_other_section_or_count(tmp_path: Path) -> None:
    """Every section after Coverage, byte for byte, and the first two counts are the same with
    and without the forge facts."""
    without = _page(_state(tmp_path / "a"))
    with_ = _page(_state(tmp_path / "b", forge=_forge()))
    # After `main` come the records the inspector shows, the new issues' among them.
    tail, end = 'id="origin-counts"', "</main>"
    assert (
        with_[with_.index(tail) : with_.index(end)]
        == (without[without.index(tail) : without.index(end)])
    )
    assert _counts(with_)[:2] == _counts(without)[:2]


def _many(tmp_path: Path) -> str:
    """11 unclassified and 11 not collected yet."""
    new = [_forge_issue(30 + i, f"2026-10-{i + 1:02d}T00:00:00Z") for i in range(11)]
    defect = OriginsFacts(
        scope=REPO, since=SINCE, collected_at=DEFECT_AT, issues=[_held(i) for i in range(1, 12)]
    )
    return _section(
        _page(_state(tmp_path, defect=defect, forge=_forge(new), classified=())), "coverage"
    )


@pytest.mark.parametrize("list_id", ["coverage-later-all", "coverage-unclassified-all"])
def test_eleven_rows_show_ten_and_keep_one_behind_show_all(tmp_path: Path, list_id: str) -> None:
    cov = _many(tmp_path)
    m = re.search(
        rf'(<ul class="cards">(?:(?!</ul>).)*</ul>)<details id="{list_id}" class="show-all" '
        r"data-remember><summary>Show all 11</summary>(.*?)</details>",
        cov,
        flags=re.S,
    )
    assert m, list_id
    assert m.group(1).count("<li ") == 10 and m.group(2).count("<li ") == 1


def test_an_empty_window_says_no_issue_was_collected(tmp_path: Path) -> None:
    cov = _section(_page(_state(tmp_path, defect=_defect(0), classified=())), "coverage")
    assert "None: no issue was collected." in _text(cov)
    assert "classified 0 of 0 ( — )" in _text(cov)


@pytest.mark.parametrize("bad", ["yesterday", "2026-12-31T08:40:00"])  # unreadable, no zone
@pytest.mark.parametrize("side", ["defect", "forge"])
def test_collect_times_that_cannot_be_compared_give_no_figure(
    tmp_path: Path, side: str, bad: str
) -> None:
    defect = _defect(collected=bad) if side == "defect" else _defect()
    forge = _forge(collected=bad) if side == "forge" else _forge()
    page = _page(_state(tmp_path, defect=defect, forge=forge))
    later = _section(page, "coverage").split("<h3>Unclassified</h3>")[0]
    assert _counts(page)[2] == "— not collected yet"
    assert "Not known: the collect times cannot be compared" in _text(later)
    assert later.count("<li data-key") == 3


def test_a_creation_time_is_compared_in_utc(tmp_path: Path) -> None:
    before = _forge_issue(24, "2026-09-01T00:30:00+02:00")  # 31 August in UTC
    assert _counts(_page(_state(tmp_path, forge=_forge([before]))))[2] == "0 not collected yet"


def test_a_group_compares_issues_and_cut_lists_repo_by_repo() -> None:
    """gears#1 is held, widgets#1 is not; only gears' cut list goes back past the window."""

    def at(repo: str, n: int, created: str) -> Issue:
        url = f"https://github.com/example-org/{repo}/issues/{n}"
        return _forge_issue(n, created).model_copy(
            update={"repo": f"example-org/{repo}", "url": url}
        )

    held = _held(1).model_copy(update={"key": "gears#1", "repo": "example-org/gears"})
    defect = _defect().model_copy(update={"issues": [held]})
    issues = [
        at("gears", 1, "2026-09-02T10:00:00Z"), at("gears", 2, "2026-08-01T10:00:00Z"),
        at("widgets", 1, "2026-10-01T10:00:00Z"), at("widgets", 2, "2026-10-02T10:00:00Z"),
    ]  # fmt: skip
    base = _forge().model_copy(update={"issues": issues, "kind": "group"})

    def cut(repo: str) -> Facts:
        lost = Truncation(source="issues", target=f"example-org/{repo}", limit=2)
        return base.model_copy(update={"warnings": [lost]})

    whole = later_issues(defect, cut("gears"))
    assert [i.key for i in whole.issues] == ["widgets#2", "widgets#1"] and whole.count == 2
    short = later_issues(defect, cut("widgets"))
    assert short.count is None and "example-org/widgets" in (short.unknown or "")


@pytest.mark.parametrize(
    "scope",
    [Scope("org", "example-org"), Scope.group(["example-org/gears", "example-org/widgets"])],
    ids=["org", "group"],
)
def test_the_forge_facts_of_a_group_or_an_org_are_read(tmp_path: Path, scope: Scope) -> None:
    facts = _forge(scope=scope.name).model_copy(update={"kind": scope.kind})
    (tmp_path / "facts.json").write_text(json.dumps(facts.to_json()), encoding="utf-8")
    assert isinstance(read_forge(tmp_path, scope), Facts)


def test_facts_a_newer_fr_wrote_are_not_to_be_collected_again(tmp_path: Path) -> None:
    raw = {**_forge().to_json(), "schema": 9999}
    page = _page(_state(tmp_path, forge=json.dumps(raw)))
    text = _text(page)
    assert "the forge facts (facts.json) cannot be read" in text
    assert "install an fr that reads schema 9999" in text
    assert "To read the forge facts again" not in text


def test_nothing_unclassified_says_so(tmp_path: Path) -> None:
    cov = _section(_page(_state(tmp_path, forge=_forge(), classified=range(1, 7))), "coverage")
    assert "None: every collected issue is classified." in _text(cov)
    assert "coverage-unclassified-all" not in cov


@pytest.mark.parametrize(
    ("forge", "reason"),
    [
        (None, "this scope has no forge facts (facts.json)"),
        ("{not json", "the forge facts (facts.json) cannot be read"),
        (_forge(scope="example-org--gears"), "the forge facts (facts.json) are for another scope"),
    ],
    ids=["missing", "unreadable", "another-scope"],
)
def test_no_answer_is_a_dash_with_its_reason_never_zero(
    tmp_path: Path, forge: Facts | str | None, reason: str
) -> None:
    page = _page(_state(tmp_path, forge=forge))
    cov = _section(page, "coverage")
    assert _counts(page)[2] == "— not collected yet"
    assert 'data-coverage="not-collected">—</b>' in cov
    assert f"— Not known: {reason}." in _text(cov)
    assert "<li data-key" not in cov.split("<h3>Unclassified</h3>")[0]


@pytest.mark.parametrize(
    ("change", "reason", "again"),
    [
        (
            {"skipped": [Skipped(repo="example-org/gears", reason="HTTP 502")]},
            "the forge facts could not read example-org/gears (HTTP 502), so newer issues there "
            "cannot be known",
            True,
        ),
        (
            {"warnings": [Truncation(source="issues", target=REPO, limit=100)]},
            f"the issue list for {REPO} returned exactly its limit (100), so it may be cut "
            "short; no flag raises this limit",
            False,
        ),
        (
            {"warnings": [Truncation(source="repos", target="example-org", limit=100)]},
            "the repo list for example-org returned exactly its limit (100), so it may be cut "
            "short; no flag raises this limit",
            False,
        ),
    ],
    ids=["skipped-repo", "issue-list-cut", "repo-list-cut"],
)
def test_forge_facts_that_did_not_read_everything_give_no_figure(
    tmp_path: Path, change: dict[str, object], reason: str, again: bool
) -> None:
    for extra, listed in ((NEW, 3), ([], 0)):
        forge = _forge(extra).model_copy(update=change)
        page = _page(_state(tmp_path / str(listed), forge=forge))
        later = _section(page, "coverage").split("<h3>Unclassified</h3>")[0]
        assert _counts(page)[2] == "— not collected yet"
        assert f"— Not known: {reason}." in _text(later)
        assert later.count("<li data-key") == listed
        assert ("To read the forge facts again" in later) is again


@pytest.mark.parametrize(("oldest", "known"), [("2026-08-31T23:59:59Z", True), (SINCE, False)])
def test_a_full_issue_list_that_goes_back_past_the_window_is_complete(
    tmp_path: Path, oldest: str, known: bool
) -> None:
    """The list is newest first: cut at 3, its third issue tells how far back it goes. The
    closed issue and the open one behind the cut were read one by one and tell nothing."""
    issues = [
        _forge_issue(31, "2026-12-30T10:00:00Z"),
        _forge_issue(30, "2026-12-29T10:00:00Z"),
        _forge_issue(29, oldest if known else f"{oldest}T00:00:00Z"),
        _forge_issue(2, "2026-01-01T00:00:00Z"),
        _forge_issue(28, "2026-12-28T00:00:00Z").model_copy(update={"state": "closed"}),
    ]
    cut = [Truncation(source="issues", target=REPO, limit=3)]
    forge = _forge().model_copy(update={"issues": issues, "warnings": cut})
    page = _page(_state(tmp_path, forge=forge))
    assert _counts(page)[2] == ("3 not collected yet" if known else "— not collected yet")


def test_a_cut_pr_list_does_not_hide_the_figure(tmp_path: Path) -> None:
    cut = [Truncation(source="prs", target=REPO, limit=100)]
    page = _page(_state(tmp_path, forge=_forge().model_copy(update={"warnings": cut})))
    assert _counts(page)[2] == "3 not collected yet"


def test_nothing_new_says_none_and_shows_no_empty_list(tmp_path: Path) -> None:
    page = _page(_state(tmp_path, forge=_forge([])))
    later = _section(page, "coverage").split("<h3>Unclassified</h3>")[0]
    assert _counts(page)[2] == "0 not collected yet"
    assert "None: the defect facts hold every issue of the forge facts" in _text(later)
    assert "there can be more" in _text(later) and "<ul" not in later


@pytest.mark.parametrize(
    ("total", "classified", "share"), [(300, 299, ">99%"), (300, 1, "<1%"), (300, 300, "100%")]
)
def test_only_everything_is_100_percent(
    tmp_path: Path, total: int, classified: int, share: str
) -> None:
    issues = [_held(1).model_copy(update={"key": f"widgets#{n}"}) for n in range(1, total + 1)]
    defect = _defect().model_copy(update={"issues": issues})
    page = _page(_state(tmp_path, defect=defect, classified=range(1, classified + 1)))
    assert f"classified {classified} of {total} ( {share} )" in _text(_section(page, "coverage"))


def test_the_remedy_for_an_unknown_figure_is_the_scopes_own_collect(tmp_path: Path) -> None:
    d = _state(tmp_path / "my state dir")
    r = CliRunner().invoke(app, ["triage", "origins", "render", "--repo", REPO, "--dir", str(d)])
    assert r.exit_code == 0, r.output
    text = _text(_section((d / "origins.html").read_text(encoding="utf-8"), "coverage"))
    want = shlex.join(["fr", "triage", "collect", "--repo", REPO, "--dir", str(d.resolve())])
    assert f"To read the forge facts again: {want}" in text
    assert f"to read the forge facts again: {want}" in _check(d)
    known = _page(_state(tmp_path / "known", forge=_forge()))
    assert "To read the forge facts again" not in _text(known)


def test_forge_facts_collected_before_the_defect_facts_still_list_what_they_hold(
    tmp_path: Path,
) -> None:
    page = _page(_state(tmp_path, forge=_forge(collected="2026-11-30T00:00:00Z")))
    cov = _section(page, "coverage")
    assert _counts(page)[2] == "— not collected yet"
    assert (
        "Not known: the forge facts were collected before the defect facts, so newer issues "
        "cannot be known."
    ) in _text(cov)
    later = cov.split("<h3>Unclassified</h3>")[0]
    assert re.findall(r'<li data-key="([^"]+)"', later) == [
        "widgets#23",
        "widgets#21",
        "widgets#22",
    ]


def test_coverage_is_first_by_default_and_appended_with_the_note_when_a_manifest_omits_it(
    tmp_path: Path,
) -> None:
    d = _state(tmp_path, forge=_forge())
    page = _page(d)
    assert re.findall(r'<section id="([a-z-]+)"', page)[0] == "coverage"
    (d / "origins").mkdir()
    (d / "origins" / "manifest.yaml").write_text("sections:\n  - origin-counts\n", "utf-8")
    page = _page(d)
    ids = re.findall(r'<section id="([a-z-]+)"', page)
    assert ids[0] == "origin-counts" and ids[1] == "coverage"
    notes = re.search(r'<ul class="notes">(.*?)</ul>', page)
    assert notes and "does not name coverage" in notes.group(1)
    assert page.index('class="counts"') < page.index('id="origin-counts"')


# --------------------------------------------------- R6: the refresh path


def _commands(page: str) -> list[list[str]]:
    cov = _section(page, "coverage")
    return [
        shlex.split(html.unescape(c)) for c in re.findall(r'<code class="cmd">(.*?)</code>', cov)
    ]


@pytest.mark.parametrize(
    ("flag", "target", "facts_scope", "folder"),
    [
        ("--repo", REPO, REPO, "state"),
        ("--repo", "example-org/gears,example-org/widgets", "example-org/gears,example-org/widgets",
         "state"),
        ("--org", "example-org", "example-org", "state"),
        ("--repo", REPO, REPO, "my state dir"),
    ],
    ids=["repo", "group", "org", "dir-with-a-space"],
)  # fmt: skip
def test_the_three_commands_are_the_ones_the_cli_takes_for_the_scope(
    tmp_path: Path, flag: str, target: str, facts_scope: str, folder: str
) -> None:
    d = tmp_path / folder
    defect = OriginsFacts(scope=facts_scope, since=SINCE, collected_at=DEFECT_AT, issues=[])
    _state(d, defect=defect, classified=())
    r = CliRunner().invoke(app, ["triage", "origins", "render", flag, target, "--dir", str(d)])
    assert r.exit_code == 0, r.output
    scope = [flag, target, "--dir", str(d.resolve())]
    assert _commands((d / "origins.html").read_text(encoding="utf-8")) == [
        ["fr", "triage", "origins", "collect", *scope, "--since", SINCE],
        ["fr", "triage", "origins", "check", *scope],
        ["fr", "triage", "origins", "render", *scope],
    ]
    for argv in _commands((d / "origins.html").read_text(encoding="utf-8"))[1:]:
        ran = CliRunner().invoke(app, argv[1:])
        assert ran.exit_code == 0, ran.output


def test_the_page_says_rendering_neither_collects_nor_classifies_and_calls_no_date_old(
    tmp_path: Path,
) -> None:
    for forge in (_forge(), _forge(collected="2026-11-30T00:00:00Z"), None):
        name = "x" if forge is None else forge.collected_at[:10]
        page = _page(_state(tmp_path / name, forge=forge))
        text = _text(_section(page, "coverage"))
        assert (
            "Rendering only redraws this page from the files it reads: it neither collects "
            "nor classifies." in text
        )
        assert "sets classified_at" in text
        assert not re.search(r"\b(old|older|stale|outdated|out of date)\b", _text(page), re.I)


# --------------------------------------------------------------- R7: check


def _check(d: Path) -> str:
    r = CliRunner().invoke(app, ["triage", "origins", "check", "--repo", REPO, "--dir", str(d)])
    assert r.exit_code == 0, r.output
    return re.sub(r"\s+", " ", r.output)


def test_check_prints_the_classification_date_and_the_issues_not_collected_yet(
    tmp_path: Path,
) -> None:
    out = _check(_state(tmp_path, forge=_forge()))
    assert "classification 2026-12-01" in out
    assert "not collected yet (3)" in out
    assert "widgets#23 (title withheld)" in out and "widgets#21 Widget defect 21" in out
    assert "widgets#20" not in out


@pytest.mark.parametrize(
    ("forge", "reason"),
    [
        (None, "this scope has no forge facts (facts.json)"),
        ("{not json", "the forge facts (facts.json) cannot be read"),
        (_forge(scope="example-org--gears"), "the forge facts (facts.json) are for another scope"),
        (
            _forge(collected="2026-11-30T00:00:00Z"),
            "the forge facts were collected before the defect facts",
        ),
    ],
    ids=["missing", "unreadable", "another-scope", "before-the-defect-facts"],
)
def test_check_prints_the_reason_and_still_exits_0(
    tmp_path: Path, forge: Facts | str | None, reason: str
) -> None:
    out = _check(_state(tmp_path, forge=forge, classified_at=None))
    assert "classification never" in out
    assert "not collected yet (—)" in out and f"not known: {reason}" in out


def test_read_forge_turns_every_failure_into_a_reason(tmp_path: Path) -> None:
    assert read_forge(tmp_path, SCOPE) == ForgeGap("missing", f"no {tmp_path / 'facts.json'}")
    (tmp_path / "facts.json").write_text("{not json", encoding="utf-8")
    assert isinstance(gap := read_forge(tmp_path, SCOPE), ForgeGap) and gap.reason == "unreadable"
    (tmp_path / "facts.json").write_text(json.dumps(_forge().to_json()), encoding="utf-8")
    assert isinstance(read_forge(tmp_path, SCOPE), Facts)
    assert read_forge(tmp_path, Scope("org", "example-org")).reason == "another scope"  # type: ignore[union-attr]

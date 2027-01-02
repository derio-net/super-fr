"""`fr triage render` — deterministic, self-contained, safe (spec §3.G).

Facts are built from the CAPTURED `gh` fixtures through `collect_facts`, then
loaded back through the `fr.triage.model` loaders the command uses, so the
renderer is proven to read the derived `Issue.stage` rather than raw JSON
(review r-p2-render-model). Every state directory is under tmp_path.
"""

from __future__ import annotations

import datetime as _dt
import json
import os
import re
import shutil
import subprocess
from collections.abc import Callable
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

import pytest
import yaml
from fr.cli import app
from fr.commands import triage_kanban_cmd
from fr.triage.model import Facts, Judgements, load_facts, load_judgements
from fr.triage.records import inline
from fr.triage.render import render_issues, render_overview
from typer.testing import CliRunner

from tests.unit.triage_fixtures import NOW, SUPER_FR, _super_fr_forge, forbidden_imports


@pytest.mark.parametrize(
    ("text", "html"),
    [
        ("`x`", "<code>x</code>"),
        ("**x**", "<strong>x</strong>"),
        ("a `b` and **c**", "a <code>b</code> and <strong>c</strong>"),
        ("<b>x</b>", "&lt;b&gt;x&lt;/b&gt;"),
        ('<a href="javascript:x">y</a>', "&lt;a href=&quot;javascript:x&quot;&gt;y&lt;/a&gt;"),
        ("<img src=x onerror=alert(1)>", "&lt;img src=x onerror=alert(1)&gt;"),
        ("a & b", "a &amp; b"),
        ("`<script>`", "<code>&lt;script&gt;</code>"),
        ("*one* _two_ [l](u)", "*one* _two_ [l](u)"),
        # r-p3-inline-nesting: one pass, so matches never overlap and code is literal.
        ("`a**`b**", "<code>a**</code>b**"),
        ("**a`b**c`", "<strong>a`b</strong>c`"),
        ("`**x**`", "<code>**x**</code>"),
        ("**`x`**", "<strong><code>x</code></strong>"),  # code inside bold nests validly
    ],
)
def test_inline_escapes_first_then_allows_only_code_and_bold(text: str, html: str) -> None:
    assert inline(text) == html


# ------------------------------------------------------------ P3.T3 renderer

JUDGEMENTS = """schema: 1
ranked_at: 2026-09-19
tiers:
  - {n: 1, title: Data loss, description: Work destroyed with no prompt or salvage.}
  - {n: 2, title: Silent wrongness, description: "The failure looks like **success**."}
issues:
  "super-fr#529": {tier: 1, theme: isolation, cx: S, verified: true,
                   detail: "`self_heal()` retires a **fresh** one <img src=x onerror=alert(3)>"}
  "super-fr#333": {tier: 2, theme: secrets, cx: M, detail: "waits on upstream"}
patterns:
  - {title: Remote fact justifies local destruction, ids: ["super-fr#529"], body: "`gc` trusts it"}
"""


def _state(tmp_path: Path, *, hostile: bool = False) -> tuple[Facts, Judgements]:
    """Captured facts written to disk and read back through the model loaders."""
    from fr.triage.collect import collect_facts

    facts = collect_facts(_super_fr_forge(), SUPER_FR, now=NOW)
    doc = facts.to_json()
    if hostile:
        doc["issues"][0]["title"] = "<script>alert(1)</script>"
        doc["issues"][0]["body"] = "before </script><script>alert(2)</script> after"
        doc["issues"][0]["labels"] = ['"><svg onload=alert(4)>']
    (tmp_path / "facts.json").write_text(json.dumps(doc), encoding="utf-8")
    (tmp_path / "judgements.yaml").write_text(JUDGEMENTS, encoding="utf-8")
    return load_facts(tmp_path / "facts.json"), load_judgements(tmp_path / "judgements.yaml")


def _sections(page: str) -> list[str]:
    return re.findall(r'<section class="tier\b[^"]*"[^>]*data-tier="([^"]+)"', page)


def _row(page: str, key: str) -> str:
    m = re.search(rf'<details class="row"[^>]*data-key="{re.escape(key)}"[^>]*>', page)
    assert m is not None, f"no row for {key}"
    return m.group(0)


def _section_of(page: str, key: str) -> str:
    idx = page.index(f'data-key="{key}"')
    found: list[str] = re.findall(
        r'<section class="tier\b[^"]*"[^>]*data-tier="([^"]+)"', page[:idx]
    )
    return found[-1]


def test_an_unranked_issue_renders_in_the_first_tier_labelled_not_yet_triaged(
    tmp_path: Path,
) -> None:
    page = render_issues(*_state(tmp_path))

    assert _sections(page)[0] == "unranked"
    assert _section_of(page, "super-fr#535") == "unranked"
    first = page[page.index('id="backlog-tier-unranked"') : page.index('id="backlog-tier-1"')]
    assert "not yet triaged" in first
    assert "fr-triage" in first


def test_a_judged_issue_renders_in_its_own_tier_with_its_data_attributes(
    tmp_path: Path,
) -> None:
    page = render_issues(*_state(tmp_path))

    assert _sections(page) == ["unranked", "1", "2"]
    assert _section_of(page, "super-fr#529") == "1"
    assert _section_of(page, "super-fr#333") == "2"
    row = _row(page, "super-fr#529")
    for attr in ('data-f-tier="1"', 'data-f-size="S"', 'data-f-theme="isolation"', "data-f-stage="):
        assert attr in row


def test_stage_comes_from_the_model_not_from_facts_json(tmp_path: Path) -> None:
    """r-p2-render-model: stage is derived, never on disk — yet every row carries it."""
    facts, judgements = _state(tmp_path)
    page = render_issues(facts, judgements)

    assert '"stage"' not in (tmp_path / "facts.json").read_text(encoding="utf-8")
    for issue in facts.issues:
        assert f'data-f-stage="{issue.stage}"' in _row(page, issue.key)
    assert 'data-f-stage="pr-draft"' in _row(page, "super-fr#529")
    assert 'data-f-stage="blocked"' in _row(page, "super-fr#333")


def test_hostile_facts_render_inert_and_never_inside_a_script(tmp_path: Path) -> None:
    page = render_issues(*_state(tmp_path, hostile=True))

    assert "<script>alert(1)" not in page
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in page
    assert "</script><script>alert(2)" not in page
    assert "<img src=x" not in page and "<svg onload" not in page
    assert "<code>self_heal()</code>" in page and "<strong>fresh</strong>" in page
    scripts = re.findall(r"<script\b[^>]*>(.*?)</script>", page, flags=re.S | re.I)
    assert len(scripts) == 3, "the address script, the viewer's, then the shell's"
    for needle in ("alert", "super-fr#", "Explainer", "isolation"):
        assert all(needle not in script for script in scripts)


def test_two_renders_are_byte_identical_whatever_the_clock_says(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    facts, judgements = _state(tmp_path)

    def at(moment: _dt.datetime) -> str:
        class Frozen(_dt.datetime):
            @classmethod
            def now(cls, tz: _dt.tzinfo | None = None) -> Frozen:
                return cls.fromtimestamp(moment.timestamp(), tz)

            @classmethod
            def today(cls) -> Frozen:
                return cls.fromtimestamp(moment.timestamp())

        monkeypatch.setattr(_dt, "datetime", Frozen)
        monkeypatch.setattr("time.time", lambda: moment.timestamp())
        return render_issues(facts, judgements)

    first = at(_dt.datetime(2020, 1, 1, tzinfo=_dt.UTC))
    second = at(_dt.datetime(2031, 6, 30, 23, 59, tzinfo=_dt.UTC))
    assert first == second


CLOCKS = ("time", "datetime")


def _clock_imports(path: Path) -> list[str]:
    """Clock imports in *path*, through the seam test's AST walker (not a copy of it)."""
    return forbidden_imports(path, "fr.triage", CLOCKS)


def test_render_reads_no_clock() -> None:
    """The structural half of determinism: render.py imports neither clock."""
    assert _clock_imports(Path(render_overview.__code__.co_filename)) == []


@pytest.mark.parametrize(
    "source",
    [
        "import time",
        "import os, time",
        "import datetime as dt",
        "from datetime import date",
        "from time import monotonic as m",
        "def f():\n    import time",
        "import importlib\nimportlib.import_module('datetime')",
        "__import__('time')",
    ],
)
def test_the_clock_check_catches_every_spelling(tmp_path: Path, source: str) -> None:
    """Non-vacuity (review r-p3-clock-regex): each planted clock import is caught."""
    plant = tmp_path / "plant.py"
    plant.write_text(source + "\n", encoding="utf-8")

    assert _clock_imports(plant) != []


@pytest.mark.parametrize("source", ["import timeit", "from fr.triage import model", "x = 'time'"])
def test_the_clock_check_does_not_flag_lookalikes(tmp_path: Path, source: str) -> None:
    plant = tmp_path / "plant.py"
    plant.write_text(source + "\n", encoding="utf-8")

    assert _clock_imports(plant) == []


def test_the_page_carries_collected_at_and_ranked_at(tmp_path: Path) -> None:
    facts, judgements = _state(tmp_path)
    page = render_issues(facts, judgements)

    assert facts.collected_at in page
    assert "2026-09-19" in page and "ranked" in page


def test_the_page_is_self_contained_and_themed(tmp_path: Path) -> None:
    page = render_issues(*_state(tmp_path))

    assert "--accent: #2F6F5E" in page
    assert "@media (prefers-color-scheme: dark)" in page
    assert "IBM Plex Sans" in page and "system-ui" in page
    assert 'name="viewport"' in page
    assert "localStorage" in page and "try" in page


# ------------------------------------------------------------- P3.T4 command


def _render_cmd(tmp_path: Path, *extra: str) -> Any:
    return CliRunner().invoke(
        app, ["triage", "overview", "--repo", "derio-net/super-fr", "--dir", str(tmp_path), *extra]
    )


def test_overview_writes_overview_html_and_exits_0(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # read from the clone the command runs in, here the suite's own, and its forge
    monkeypatch.setattr(triage_kanban_cmd, "local_ci_none", lambda facts: (frozenset(), []))
    facts, judgements = _state(tmp_path)
    result = _render_cmd(tmp_path)

    assert result.exit_code == 0, result.output
    from fr.triage.page_notes import limits_notes

    stamp = re.compile(r'<span class="source">rendered <time [^<]*</time><span class="age">')
    never = '<span class="source">rendered never'
    pages = ("overview", "roadmap", "issues")
    # no driver ran here: Overview says so, and its Next up plans at the defaults
    notes = {"overview": limits_notes(None, None), "issues": []}
    for name, render_page in (("overview", render_overview), ("issues", render_issues)):
        written = (tmp_path / f"{name}.html").read_text(encoding="utf-8")
        assert stamp.search(written), "the command passes the render time in (R5)"
        unstamped = render_page(facts, judgements, present=pages, notes=notes[name])
        unstamped = unstamped.replace(never, "<stamp>")
        assert stamp.sub("<stamp>", written).replace("<stamp></span>", "<stamp>") == unstamped


def test_overview_and_the_batches_page_name_the_last_drivers_limits(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """batch-worker-capacity R11 (p1-r10): both pages read `drive-limits.json`."""
    from datetime import UTC, datetime

    from fr.triage.drive_limits import Record, save_record

    monkeypatch.setattr(triage_kanban_cmd, "local_ci_none", lambda facts: (frozenset(), []))
    launch = {"runner": "fake", "harness": "claude", "model": "claude-opus-5-5"}
    batch = {"id": "b1", "title": "b1", "ids": ["super-fr#529"], "wave": 1, "launch": launch}
    _state_with(tmp_path, judgements_edit=lambda d: d.update(schema=3, batches=[batch]))
    at = datetime(2026, 12, 30, 11, 0, tzinfo=UTC)
    save_record(tmp_path, Record(at=at, max_inflight=5, max_workers=2, outstanding={},
                                 workers={"x1": "working", "x2": "working"}))  # fmt: skip
    assert _render_cmd(tmp_path).exit_code == 0
    board = CliRunner().invoke(
        app, ["triage", "operations", "--repo", "derio-net/super-fr", "--dir", str(tmp_path)]
    )
    assert board.exit_code == 0, board.output
    for name in ("overview.html", "operations.html"):
        assert "--max-inflight 5, --max-workers 2" in (tmp_path / name).read_text(), name
    # l-tests-r4: the pages plan with the record's limits and workers, not the defaults
    assert "held by the worker limit" in (tmp_path / "operations.html").read_text()
    assert (
        "the worker limit (--max-workers 2) is full: x1 (working), x2 (working)"
        in (tmp_path / "overview.html").read_text()
    )


def test_the_pages_count_only_the_records_named_batches_as_outstanding(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """l-tests-r6: a driver named b1 alone; b0, in flight outside the names, holds no
    outstanding slot on the pages, so b1 is not held by the outstanding limit."""
    from datetime import UTC, datetime

    from fr.triage.drive_limits import Record, save_record

    monkeypatch.setattr(triage_kanban_cmd, "local_ci_none", lambda facts: (frozenset(), []))
    launch = {"runner": "fake", "harness": "claude", "model": "claude-opus-5-5"}
    dispatch = {"kind": "dispatch", "at": "2026-09-18T10:00:00Z", "runner": "fake",
                "handle": "h", "branch": "feat/batch-b0"}  # fmt: skip
    b0 = {"id": "b0", "title": "b0", "ids": ["super-fr#333"], "wave": 1, "launch": launch,
          "events": [dispatch]}  # fmt: skip
    b1 = {"id": "b1", "title": "b1", "ids": ["super-fr#529"], "wave": 1, "launch": launch}
    _state_with(tmp_path, judgements_edit=lambda d: d.update(schema=3, batches=[b0, b1]))
    at = datetime(2026, 12, 30, 11, 0, tzinfo=UTC)
    save_record(tmp_path, Record(at=at, max_inflight=1, max_workers=4, named=("b1",),
                                 outstanding={}, workers={}))  # fmt: skip
    board = CliRunner().invoke(
        app, ["triage", "operations", "--repo", "derio-net/super-fr", "--dir", str(tmp_path)]
    )
    assert board.exit_code == 0, board.output
    assert "held by the outstanding limit" not in (tmp_path / "operations.html").read_text()


def test_render_open_hands_the_file_uri_to_webbrowser_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _state(tmp_path)
    opened: list[str] = []
    monkeypatch.setattr("webbrowser.open", lambda url, *a, **k: opened.append(url) or True)
    result = _render_cmd(tmp_path, "--open")

    assert result.exit_code == 0, result.output
    assert opened == [(tmp_path / "overview.html").resolve().as_uri()]


def test_render_without_judgements_renders_everything_unranked(tmp_path: Path) -> None:
    _state(tmp_path)
    (tmp_path / "judgements.yaml").unlink()
    result = _render_cmd(tmp_path)

    assert result.exit_code == 0, result.output
    page = (tmp_path / "issues.html").read_text(encoding="utf-8")
    assert _sections(page) == ["unranked"]
    assert _section_of(page, "super-fr#529") == "unranked"


def test_render_without_facts_names_the_collect_command(tmp_path: Path) -> None:
    result = _render_cmd(tmp_path)

    assert result.exit_code != 0
    assert "fr triage collect --repo derio-net/super-fr" in result.output
    assert not (tmp_path / "overview.html").exists()


# ------------------------------------------- review r-p3-row-overclaims
#
# The acceptance row triage-untrusted-text-inert claims every forge- or
# judgement-sourced string is inert. The hostile test above covers element
# content only; these cover the attribute, href and masthead/tier/pattern
# contexts. Each was proven non-vacuous by mutating render.py (dropping the
# esc() or loosening _safe_url) and watching it go red.

PAYLOAD = '"><img src=x onerror=alert(9)>'
PAYLOAD_RAW = "<img src=x onerror=alert(9)>"
PAYLOAD_ESCAPED = "&quot;&gt;&lt;img src=x onerror=alert(9)&gt;"


class _Elements(HTMLParser):
    """Every start tag's attributes, as the browser's tokenizer would see them."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.tags: list[tuple[str, dict[str, str | None]]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.tags.append((tag, dict(attrs)))


def _elements(page: str) -> list[tuple[str, dict[str, str | None]]]:
    parser = _Elements()
    parser.feed(page)
    return parser.tags


def _state_with(
    tmp_path: Path,
    *,
    facts_edit: Callable[[dict[str, Any]], None] = lambda d: None,
    judgements_edit: Callable[[dict[str, Any]], None] = lambda d: None,
) -> tuple[Facts, Judgements]:
    """`_state`, with the raw facts and judgements documents edited before loading."""
    from fr.triage.collect import collect_facts

    doc = collect_facts(_super_fr_forge(), SUPER_FR, now=NOW).to_json()
    facts_edit(doc)
    jdoc = yaml.safe_load(JUDGEMENTS)
    judgements_edit(jdoc)
    (tmp_path / "facts.json").write_text(json.dumps(doc), encoding="utf-8")
    (tmp_path / "judgements.yaml").write_text(yaml.safe_dump(jdoc), encoding="utf-8")
    return load_facts(tmp_path / "facts.json"), load_judgements(tmp_path / "judgements.yaml")


def _row_block(page: str, key: str) -> str:
    start = page.index(f'data-key="{key}"')
    return page[start : page.index("</details>", start)]


def test_a_title_cannot_break_out_of_the_data_search_attribute(tmp_path: Path) -> None:
    title = 'x" onmouseover="alert(1)'

    def edit(doc: dict[str, Any]) -> None:
        doc["issues"][0]["title"] = title

    facts, judgements = _state_with(tmp_path, facts_edit=edit)
    key = facts.issues[0].key
    page = render_issues(facts, judgements)

    assert '" onmouseover="' not in page
    assert "x&quot; onmouseover=&quot;alert(1)" in _row(page, key)
    for _, attrs in _elements(page):
        assert not any(name.startswith("on") for name in attrs), attrs
    rows = [a for t, a in _elements(page) if t == "details" and a.get("data-key") == key]
    assert len(rows) == 1
    assert rows[0]["data-search"] is not None and title in rows[0]["data-search"]


@pytest.mark.parametrize(
    "url",
    ["javascript:alert(1)", "HTTPS://x.example", "  https://x.example", "data:text/html,x"],
)
def test_a_non_https_url_produces_no_href(tmp_path: Path, url: str) -> None:
    def edit(doc: dict[str, Any]) -> None:
        issue = next(i for i in doc["issues"] if i["prs"])
        issue["url"] = url
        for pr in issue["prs"]:
            pr["url"] = url

    facts, judgements = _state_with(tmp_path, facts_edit=edit)
    issue = next(i for i in facts.issues if i.prs)
    page = render_issues(facts, judgements)

    block = _row_block(page, issue.key)
    assert "href=" not in block
    assert f"issue #{issue.number}" not in block
    from fr.triage.components import PAGES

    nav = {p.file for p in PAGES}  # the page chrome's own relative links, constants
    hrefs = [a.get("href") for t, a in _elements(page) if t == "a"]
    assert all(h is None or h.startswith("https://") or h in nav for h in hrefs), hrefs


def _hostile_theme(facts: dict[str, Any], judgements: dict[str, Any]) -> None:
    judgements["issues"]["super-fr#529"]["theme"] = PAYLOAD


def _hostile_tier_title(facts: dict[str, Any], judgements: dict[str, Any]) -> None:
    judgements["tiers"][0]["title"] = PAYLOAD


def _hostile_tier_description(facts: dict[str, Any], judgements: dict[str, Any]) -> None:
    judgements["tiers"][0]["description"] = PAYLOAD


def _hostile_pattern_title(facts: dict[str, Any], judgements: dict[str, Any]) -> None:
    judgements["patterns"][0]["title"] = PAYLOAD


def _hostile_skipped(facts: dict[str, Any], judgements: dict[str, Any]) -> None:
    facts["skipped"] = [{"repo": "derio-net/" + PAYLOAD, "reason": PAYLOAD}]


def _hostile_unviewed_reason(facts: dict[str, Any], judgements: dict[str, Any]) -> None:
    facts["unviewed"] = [{"key": "super-fr#99999", "reason": PAYLOAD}]
    judgements["issues"]["super-fr#99999"] = {"tier": 2, "cx": "S"}


def _hostile_scope(facts: dict[str, Any], judgements: dict[str, Any]) -> None:
    facts["scope"] = PAYLOAD


@pytest.mark.parametrize(
    "edit",
    [
        _hostile_theme,
        _hostile_tier_title,
        _hostile_tier_description,
        _hostile_pattern_title,
        _hostile_skipped,
        _hostile_unviewed_reason,
        _hostile_scope,
    ],
    ids=lambda f: f.__name__.removeprefix("_hostile_"),
)
def test_hostile_text_in_every_context_renders_escaped(
    tmp_path: Path, edit: Callable[[dict[str, Any], dict[str, Any]], None]
) -> None:
    holder: dict[str, dict[str, Any]] = {}
    facts, judgements = _state_with(
        tmp_path,
        facts_edit=lambda d: holder.setdefault("facts", d),
        judgements_edit=lambda d: edit(holder["facts"], d),
    )
    page = render_issues(facts, judgements)

    assert PAYLOAD_RAW not in page
    assert PAYLOAD_ESCAPED in page
    assert not any(t == "img" for t, _ in _elements(page))


def test_hostile_pattern_ids_render_escaped_even_past_the_loader(tmp_path: Path) -> None:
    """The loader refuses a non-key id (r-p2-pattern-ids); the renderer does not rely on it."""
    facts, judgements = _state(tmp_path)
    pattern = judgements.patterns[0].model_copy(update={"ids": ["super-fr#529", PAYLOAD]})
    page = render_issues(facts, judgements.model_copy(update={"patterns": [pattern]}))

    assert PAYLOAD_RAW not in page
    assert PAYLOAD_ESCAPED in page
    assert not any(t == "img" for t, _ in _elements(page))


def test_render_classifies_once(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """One classify() per render, shared by masthead and tiers (review r-p3-classify-twice)."""
    import fr.triage.render as mod

    calls: list[int] = []
    real = mod.classify

    def counting(facts: Facts, judgements: Judgements) -> Any:
        calls.append(1)
        return real(facts, judgements)

    monkeypatch.setattr(mod, "classify", counting)
    render_issues(*_state(tmp_path))

    assert len(calls) == 1


def test_a_long_repo_label_can_wrap_instead_of_overflowing() -> None:
    """Review r-p3-num-overflow: in org scope `.num` is `repo#n`, which may be long.

    `overflow-wrap: anywhere` alone is not enough: a `flex: none` item never
    shrinks below its max-content width, so the label must also be shrinkable.
    """
    from fr.triage.render import CSS

    m = re.search(r"^\.num \{([^}]*)\}", CSS, flags=re.M)
    assert m is not None
    decls = {
        k.strip(): v.strip()
        for k, v in (d.split(":", 1) for d in m.group(1).split(";") if d.strip())
    }
    assert decls.get("overflow-wrap") == "anywhere"
    assert decls.get("min-width") == "0"
    assert decls.get("flex") == "0 1 auto"


# ------------------------------------------------------ review r-p3-copy


@pytest.mark.parametrize(
    ("n", "text"), [(0, "0 repos"), (1, "1 repo"), (2, "2 repos"), (37, "37 repos")]
)
def test_counts_pluralise(n: int, text: str) -> None:
    from fr.triage.components import plural

    assert plural(n, "repo") == text


def _with_repos(n: int) -> Callable[[dict[str, Any]], None]:
    def edit(doc: dict[str, Any]) -> None:
        doc["repos"] = [f"derio-net/r{i}" for i in range(n)]

    return edit


def test_one_collected_repo_is_one_repo_not_one_repos(tmp_path: Path) -> None:
    page = render_issues(*_state_with(tmp_path, facts_edit=_with_repos(1)))

    assert '<span class="count"><b>1</b> repo</span>' in page
    assert "1</b> repos" not in page


def test_two_collected_repos_are_repos(tmp_path: Path) -> None:
    page = render_issues(*_state_with(tmp_path, facts_edit=_with_repos(2)))

    assert '<span class="count"><b>2</b> repos</span>' in page


def _warned(source: str, target: str) -> Callable[[dict[str, Any]], None]:
    def edit(doc: dict[str, Any]) -> None:
        doc["warnings"] = [{"source": source, "target": target, "limit": 200}]

    return edit


@pytest.mark.parametrize(
    ("source", "target", "words", "fix"),
    [
        (
            "prs",
            "derio-net/super-fr",
            "PR history (open and closed PRs)",
            "raise it with --pr-limit",
        ),
        ("issues", "derio-net/super-fr", "issue list", "no flag raises this limit"),
        ("repos", "derio-net", "repo list", "no flag raises this limit"),
    ],
)
def test_a_truncation_note_names_its_list_in_plain_words_and_its_remedy(
    tmp_path: Path, source: str, target: str, words: str, fix: str
) -> None:
    page = render_issues(*_state_with(tmp_path, facts_edit=_warned(source, target)))
    notes = re.search(r'<ul class="notes">(.*?)</ul>', page, flags=re.S)

    assert notes is not None
    assert f"The {words} for {target} returned exactly its limit (200)" in notes.group(1)
    assert fix in notes.group(1)
    assert f"The {source} list" not in notes.group(1)
    if source != "prs":
        assert "--" not in notes.group(1), "no flag exists for this list: none may be named"


# ------------------------------------------------ page chrome and finished waves (R1, R8)


def _board_waves(page: str) -> str:
    from tests.unit.triage_board_fixtures import element_by_id

    return element_by_id(page, "waves")


_CANCEL = {"kind": "cancel", "at": "2026-10-02T10:00:00Z", "reason": "no longer wanted"}
_CLOSEOUT = {
    "kind": "closeout",
    "at": "2026-10-03T10:00:00Z",
    "runner": "fake",
    "handle": "h",
    "archived": 12,
}


def _waved(*waves: tuple[int, list[dict[str, Any]]]) -> tuple[Facts, Judgements]:
    from tests.unit.triage_board_fixtures import batch, dispatch, facts, issue, j, judgements

    n = len(waves)
    f = facts([issue(i) for i in range(1, n + 1)])
    jd = judgements(
        {f"widgets#{i}": j() for i in range(1, n + 1)},
        [
            batch(f"b{i}", [i], wave=w, events=[dispatch(f"b{i}"), *tail])
            for i, (w, tail) in enumerate(waves, start=1)
        ],
    )
    return f, jd


def test_the_board_carries_its_nav_and_goal() -> None:
    from tests.unit.triage_board_fixtures import busy

    page = render_overview(*busy(), present=("overview", "operations", "origins", "history"))
    assert re.search(r'<a [^>]*href="overview.html"[^>]*aria-current="page"', page)
    assert 'class="goal">What do I do next?<' in page
    assert (
        page.index('class="pages"') < page.index("</header>") < page.index('id="since-last-report"')
    )
    assert 'href="history.html"' in page and 'href="origins.html"' in page


def _blocks(page: str) -> list[str]:
    return re.findall(r'<div class="wave" id="wave-panel-([^"]+)"', page)


def test_a_finished_wave_is_in_neither_wave_section() -> None:
    f, jd = _waved((1, [_CANCEL]), (2, [_CLOSEOUT]), (3, []))
    page = render_overview(f, jd)
    assert _blocks(_board_waves(page)) == ["3"]
    assert _blocks(page) == ["3"]


def test_an_earlier_wave_with_live_work_stays_when_the_top_wave_is_finished() -> None:
    f, jd = _waved((1, []), (3, [_CANCEL]))
    page = render_overview(f, jd)
    assert _blocks(_board_waves(page)) == ["1"]
    assert 'id="wave-panel-3"' not in page


def test_when_every_wave_is_finished_the_board_says_so_and_links_history() -> None:
    f, jd = _waved((1, [_CANCEL]), (2, [_CLOSEOUT]))
    page = render_overview(f, jd)
    sect = _board_waves(page)
    assert "No active wave: every wave is finished" in sect
    assert 'href="history.html"' in sect
    assert _blocks(page) == []
    assert 'class="tier-desc kind-counts"' in sect, "the kind counts stay"


def test_a_board_fragment_survives_a_render(tmp_path: Path) -> None:
    from fr.triage.fragments import resolve_manifest
    from fr.triage.render import OVERVIEW_GENERATED

    from tests.unit.triage_board_fixtures import busy

    board = tmp_path / "backlog"
    board.mkdir()
    (board / "note.html").write_text("<p>operator note</p>", encoding="utf-8")
    (board / "manifest.yaml").write_text(
        yaml.safe_dump({"sections": ["since", "note.html", "needs"]}), encoding="utf-8"
    )
    resolved = resolve_manifest(board, OVERVIEW_GENERATED)
    page = render_overview(*busy(), resolved=resolved)
    assert page.index('id="since-last-report"') < page.index("operator note")
    assert page.index("operator note") < page.index('id="needs-you-now"')
    # a generated section the manifest omits is still shown, after its entries
    assert 'id="batches"' in page
    assert resolved.appended and "since" not in resolved.appended


def test_the_render_command_reads_the_board_manifest(tmp_path: Path) -> None:
    from tests.unit.test_triage_render_command import _render, _state

    state = _state(tmp_path)
    (state / "board").mkdir()
    (state / "board" / "n.html").write_text("<p>kept</p>", encoding="utf-8")
    (state / "board" / "manifest.yaml").write_text(
        yaml.safe_dump({"sections": ["n.html"]}), encoding="utf-8"
    )
    _render(state)
    assert "<p>kept</p>" in (state / "overview.html").read_text(encoding="utf-8")
    assert "<p>kept</p>" in (state / "issues.html").read_text(encoding="utf-8")


# ------------------------------- severity and duplicates on the board (triage-pages-goal R11)


def _sev_board(**overrides: dict[str, Any]) -> tuple[Facts, Judgements]:
    from tests.unit.triage_board_fixtures import busy

    f, jd = busy()
    data = jd.model_dump(mode="json", by_alias=True)
    for key, extra in overrides.items():
        data["issues"][key.replace("_", "#")].update(extra)
    return f, Judgements.model_validate(data)


def _row_of(page: str, key: str) -> str:
    m = re.search(rf'<details class="row"[^>]*data-key="{re.escape(key)}".*?</details>', page, re.S)
    assert m, f"no row {key}"
    return m.group(0)


def test_backlog_rows_show_a_severity_pill_or_a_dash() -> None:
    page = render_issues(*_sev_board(widgets_3={"severity": "high"}))
    assert 'data-severity="high"' in _row_of(page, "widgets#3")
    plain = _row_of(page, "widgets#4")
    assert 'data-severity=""' in plain and "—" in plain


def test_a_next_up_row_shows_the_most_severe_member_severity() -> None:
    from fr.triage.views import next_up

    f, jd = _sev_board(widgets_13={"severity": "low"}, widgets_12={"severity": "high"})
    data = jd.model_dump(mode="json", by_alias=True)
    for b in data["batches"]:
        if b["id"] == "e-next":
            b["ids"] = ["widgets#13", "widgets#12"]
    data["features"] = []
    jd2 = Judgements.model_validate(data)
    row = next(r for r in next_up(f, jd2) if r.ref == "e-next")
    assert row.severity == "high"
    page = render_overview(f, jd2)
    m = re.search(r'<li class="next" data-next="batch" data-ref="e-next".*?</li>', page, re.S)
    assert m and 'data-severity="high"' in m.group(0)
    low = next(r for r in next_up(*_sev_board(widgets_13={"severity": "low"})) if r.ref == "e-next")
    assert low.severity == "low"
    none = next(r for r in next_up(*_sev_board()) if r.ref == "e-next")
    assert none.severity is None


def _group_of(page: str, key: str) -> str:
    """The id of the fold of the issue list that holds *key*'s row."""
    row = re.search(
        rf'<details class="row"[^>]*data-key="{re.escape(key)}"[^>]*data-list="([^"]+)"', page
    )
    assert row, f"no row {key}"
    return row.group(1)


def test_a_duplicate_leaves_the_tier_sections_and_is_in_the_duplicates_group() -> None:
    f, jd = _sev_board(widgets_6={"duplicate_of": "widgets#7"})
    page = render_issues(f, jd)
    assert _group_of(page, "widgets#6") == "duplicates"
    assert _group_of(page, "widgets#7") == "backlog-tier-2"
    group = re.search(r'<details id="duplicates".*?</details>', page, re.S)
    assert group and 'data-key="widgets#6"' in group.group(0)
    assert '<span class="tag dupe-of">duplicate of widgets#7</span>' in _row_of(page, "widgets#6")
    assert 'data-f-duplicates="judged"' in _row_of(page, "widgets#6")


def test_a_duplicate_of_an_unknown_issue_is_plain_text_in_its_row() -> None:
    page = render_issues(*_sev_board(widgets_6={"duplicate_of": "widgets#99"}))
    summary = _row_of(page, "widgets#6").split("</summary>", 1)[0]
    assert "duplicate of widgets#99" in summary and "issues/99" not in summary


# ------------------------------------------------ the board link (batch-board R13)


def test_the_batches_section_links_the_board_only_when_asked() -> None:
    from tests.unit.triage_board_fixtures import busy

    facts, judgements = busy()
    assert 'href="operations.html"' in render_overview(facts, judgements, board=True)
    assert 'href="operations.html"' not in render_overview(facts, judgements)
    assert 'href="operations.html"' not in render_overview(facts, judgements, board=False)


# ------------------------------------------- duplicates on the board (triage-dedupe R8, R9)

_REPO = "derio-net/super-fr"


def _dupe_state(
    issues: list[tuple[int, str, str]], judged: dict[int, dict[str, Any]]
) -> tuple[Facts, Judgements]:
    facts = Facts.model_validate(
        {
            "schema": 4,
            "scope": "derio-net--super-fr",
            "kind": "repo",
            "collected_at": "2026-10-06T12:00:00+00:00",
            "repos": [_REPO],
            "issues": [
                {
                    "repo": _REPO,
                    "number": n,
                    "title": title,
                    "state": state,
                    "url": f"https://github.com/{_REPO}/issues/{n}",
                    "author_association": "OWNER",  # intake admits a maintainer's issue
                }
                for n, title, state in issues
            ],
        }
    )
    judgements = Judgements.model_validate(
        {
            "schema": 3,
            "tiers": [{"n": 1, "title": "T1"}],
            "issues": {f"super-fr#{n}": {"tier": 1, **j} for n, j in judged.items()},
        }
    )
    return facts, judgements


def _row_html(page: str, key: str) -> str:
    m = re.search(rf'<details class="row"[^>]*data-key="{re.escape(key)}".*?</details>', page, re.S)
    assert m is not None, f"no row for {key}"
    return m.group(0)


def _has_row(page: str, key: str) -> bool:
    return re.search(rf'<details class="row"[^>]*data-key="{re.escape(key)}"', page) is not None


_CMD = (
    "gh issue close {n} --repo derio-net/super-fr "
    "--duplicate-of https://github.com/derio-net/super-fr/issues/3"
)


def test_an_open_duplicate_nests_in_its_originals_row_with_the_close_command() -> None:
    facts, judgements = _dupe_state(
        [(3, "the original", "open"), (9, "the dupe", "open")],
        {3: {}, 9: {"duplicate_of": "super-fr#3"}},
    )
    page = render_issues(facts, judgements)

    assert _group_of(page, "super-fr#9") == "duplicates", "in its own group, not a tier"
    original = _row_html(page, "super-fr#3")
    assert "+1 duplicate<" in original and "+1 duplicates" not in original
    assert "Duplicates" in original
    assert 'href="https://github.com/derio-net/super-fr/issues/9"' in original
    assert f"<code>{_CMD.format(n=9)}</code>" in original


def test_two_duplicates_read_plural() -> None:
    facts, judgements = _dupe_state(
        [(3, "o", "open"), (8, "d1", "open"), (9, "d2", "open")],
        {3: {}, 8: {"duplicate_of": "super-fr#3"}, 9: {"duplicate_of": "super-fr#3"}},
    )
    original = _row_html(render_issues(facts, judgements), "super-fr#3")

    assert "+2 duplicates" in original
    assert _CMD.format(n=8) in original and _CMD.format(n=9) in original


def test_a_closed_duplicate_of_an_open_original_nests_tagged_closed_with_no_command() -> None:
    facts, judgements = _dupe_state(
        [(3, "o", "open"), (9, "d", "closed")], {3: {}, 9: {"duplicate_of": "super-fr#3"}}
    )
    page = render_issues(facts, judgements)
    original = _row_html(page, "super-fr#3")

    assert _group_of(page, "super-fr#9") == "duplicates"
    assert "closed" in original.split("Duplicates", 1)[1]
    assert "gh issue close" not in original


@pytest.mark.parametrize(
    "issues",
    [[(3, "o", "closed"), (9, "d", "open")], [(9, "d", "open")]],
)
def test_a_duplicate_whose_original_is_not_open_is_in_the_duplicates_group(
    issues: list[tuple[int, str, str]],
) -> None:
    """Off the tiers like every duplicate (triage-pages-goal R11), in the Duplicates group of the
    list (spec 2027-01-batch-issue-filters R2), its row naming its original."""
    facts, judgements = _dupe_state(issues, {9: {"duplicate_of": "super-fr#3"}})
    page = render_issues(facts, judgements)

    assert _group_of(page, "super-fr#9") == "duplicates"
    assert "duplicate of super-fr#3" in _row_html(page, "super-fr#9")


def test_possible_duplicates_lists_each_group_escaped_before_the_backlog() -> None:
    facts, judgements = _dupe_state(
        [(1, "deliver gate refuses <X>", "open"), (2, "deliver gate refuses <X> again", "open")],
        {},
    )
    page = render_issues(facts, judgements)

    m = re.search(r'<details id="possible-duplicates".*?</details>', page, re.S)
    assert m is not None
    section = m.group(0)
    assert 'href="https://github.com/derio-net/super-fr/issues/1"' in section
    assert "super-fr#1" in section and "super-fr#2" in section and "title 0.75" in section
    assert "<X>" not in section
    after = page[m.end() :].removeprefix("</div>").lstrip()
    assert after.startswith('<div class="fbar"'), "the filter bar stands before the backlog"
    assert after[after.index("<div data-side=") :].startswith(
        '<div data-side="issues"><details id="backlog-by-tier"'
    )


def test_a_large_candidate_group_lists_ten_pairs_then_a_count() -> None:
    """Review p1-r8: 30 near-identical issues gave 406 pair lines; the board caps them."""
    facts, judgements = _dupe_state(
        [(n, "deliver gate refuses X", "open") for n in range(1, 7)], {}
    )
    page = render_issues(facts, judgements)

    m = re.search(r'<details id="possible-duplicates".*?</details>', page, re.S)
    assert m is not None
    assert m.group(0).count(" ~ ") == 10  # 6 issues make 15 pairs
    assert "+5 more" in m.group(0)


def test_possible_duplicates_says_so_when_there_are_none() -> None:
    facts, judgements = _dupe_state([(1, "alpha", "open"), (2, "wholly other", "open")], {})
    page = render_issues(facts, judgements)

    assert 'id="possible-duplicates"' in page
    assert "No candidate duplicates among the open issues." in page


def test_the_board_with_duplicates_is_deterministic() -> None:
    facts, judgements = _dupe_state(
        [(3, "o", "open"), (9, "d", "open"), (1, "x y z", "open"), (2, "x y z again", "open")],
        {3: {}, 9: {"duplicate_of": "super-fr#3"}},
    )
    assert render_issues(facts, judgements) == render_issues(facts, judgements)


def test_an_issue_row_with_a_withheld_title_shows_the_key_and_a_quiet_note() -> None:
    """2026-11-22-triage-hardening R1: a page never shows an ineligible issue's title."""
    from fr.triage.model import Issue
    from fr.triage.records import TITLE_WITHHELD, issue_title
    from fr.triage.render import _row

    issue = Issue(
        repo="example-org/widgets",
        number=4,
        title="",
        state="open",
        url="https://github.com/example-org/widgets/issues/4",
    )
    row = _row(issue, judgement=None, order=0, show_repo=True, record="", values={}, group="x")
    assert TITLE_WITHHELD in row and "widgets#4" in row
    assert issue_title("a <b>") == "a &lt;b&gt;"


# ------------------------------- the filter script without its bar (triage-hardening R13)


def test_a_page_without_the_filter_bar_carries_no_filter_script() -> None:
    from fr.triage.components import PAGE_SCRIPT
    from fr.triage.filters import FILTER_SCRIPT
    from fr.triage.fragments import Entry, Resolved

    from tests.unit.triage_board_fixtures import busy

    page = render_issues(*busy(), resolved=Resolved(order=[Entry("since")]))
    assert 'class="fbar' not in page and FILTER_SCRIPT not in page
    assert PAGE_SCRIPT in page
    full = render_issues(*busy())
    assert full.index(FILTER_SCRIPT) < full.index(PAGE_SCRIPT), "the page's own script runs first"


@pytest.mark.skipif(
    shutil.which("node") is None and not os.environ.get("CI"),
    reason="node is not installed (CI always runs it: a missing node there fails)",
)
def test_the_filter_script_runs_without_throwing_when_the_filter_bar_is_absent() -> None:
    """R13, executed: a document with no bar and whose every other DOM read throws. The
    script must return before touching anything else."""
    from fr.triage.filters import FILTER_SCRIPT

    stub = (
        "function boom(){ throw new Error('touched the DOM past the guard'); }\n"
        "var frAddress = {}, frDom = {};"
        " var document = { querySelector: function(){ return null; },"
        " querySelectorAll: boom, addEventListener: boom, documentElement: null };\n"
        "var window = { addEventListener: boom }; var localStorage = { getItem: boom };\n"
    )
    done = subprocess.run(
        ["node", "-e", stub + FILTER_SCRIPT],
        capture_output=True, text=True, timeout=30, check=False,
    )  # fmt: skip
    assert done.returncode == 0, done.stderr


def test_a_member_of_an_obsolete_batch_is_not_tagged_in_batch(tmp_path: Path) -> None:
    """T4: an obsolete batch (every member closed or awaiting its live walk) holds nothing,
    so its open awaiting-live member carries no "batch" tag; a live batch's member does."""

    def facts_edit(doc: dict[str, Any]) -> None:
        for issue in doc["issues"]:
            if issue["number"] == 529:
                issue["labels"] = [*issue.get("labels", []), "fr:awaiting-live"]

    def judgements_edit(doc: dict[str, Any]) -> None:
        doc["schema"] = 2
        doc["batches"] = [
            {"id": "gone", "title": "gone", "ids": ["super-fr#529"]},
            {"id": "live", "title": "live", "ids": ["super-fr#333"]},
        ]

    facts, judgements = _state_with(
        tmp_path, facts_edit=facts_edit, judgements_edit=judgements_edit
    )
    from fr.triage.batch import derive_batch_stage

    stages = {b.id: derive_batch_stage(b, facts) for b in judgements.batches}
    assert stages == {"gone": "obsolete", "live": "proposed"}
    page = render_issues(facts, judgements)
    assert "batch gone" not in _row_block(page, "super-fr#529")
    assert "batch live" in _row_block(page, "super-fr#333")

"""The site build's pure parts (spec 2026-11-11-docs-currency §C, R12-R17).

`scripts/build-site.py` runs without `fr`, so it is loaded by path. Rendering is a
subprocess and is not exercised here; the page set, routes, link rewrite and index
list are pure and need no renderer.
"""

from __future__ import annotations

import hashlib
import importlib.util
import re
import subprocess
import sys
from pathlib import Path

import pytest
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.docs.globs import match as fr_match

pytestmark = pytest.mark.own_artifacts

REPO = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("build_site", REPO / "scripts" / "build-site.py")
assert _spec is not None and _spec.loader is not None
bs = importlib.util.module_from_spec(_spec)
sys.modules.setdefault("build_site", bs)
_spec.loader.exec_module(bs)

REF = "0123456789abcdef0123456789abcdef01234567"
BLOB = f"https://github.com/derio-net/super-fr/blob/{REF}"
TREE = f"https://github.com/derio-net/super-fr/tree/{REF}"

TRACKED = [
    "README.md",
    "docs/explainers/index.md",
    "docs/explainers/01-fr-goal.md",
    "docs/explainers/fr-isolation.md",
    "docs/ops.md",
    "docs/reference/cli.md",
    f"{ARTIFACT_ROOT}/specs/x.md",
    "packages/fr/src/fr/docs/check.py",
    "scripts/build-site.py",
]
PATTERNS = ["docs/explainers/*.md", "docs/*.md", "docs/reference/*.md"]

GLOB_TABLE = [
    ("docs/*.md", "docs/ops.md"),
    ("docs/*.md", f"{ARTIFACT_ROOT}/x.md"),
    ("docs/**", f"{ARTIFACT_ROOT}/x.md"),
    ("docs/**/x.md", "docs/x.md"),
    ("docs/**/x.md", "docs/a/b/x.md"),
    ("**/x.md", "x.md"),
    ("a?.md", "ab.md"),
    ("a?.md", "a/.md"),
    ("docs/explainers/*.md", "docs/explainers/a/b.md"),
    ("*.md", "docs/ops.md"),
]


@pytest.mark.parametrize(("pattern", "path"), GLOB_TABLE)
def test_the_matcher_agrees_with_fr_docs(pattern: str, path: str) -> None:
    assert bs.match(pattern, path) is fr_match(pattern, path)


def test_the_page_set_is_the_tracked_files_the_globs_select() -> None:
    assert bs.select_pages(PATTERNS, TRACKED) == [
        "docs/explainers/01-fr-goal.md",
        "docs/explainers/fr-isolation.md",
        "docs/explainers/index.md",
        "docs/ops.md",
        "docs/reference/cli.md",
    ]


@pytest.mark.parametrize(
    ("path", "route"),
    [
        ("docs/explainers/index.md", "index.html"),
        ("docs/explainers/01-fr-goal.md", "01-fr-goal.html"),
        ("docs/explainers/fr-isolation.md", "fr-isolation.html"),
        ("docs/ops.md", "guides/ops.html"),
        ("docs/reference/cli.md", "reference/cli.html"),
    ],
)
def test_routes(path: str, route: str) -> None:
    assert bs.route(path) == route


def test_this_repos_published_urls_keep_working(own_config_root: Path) -> None:
    config = bs.load_config(own_config_root / ".fr" / "docs.yaml")
    routes = {bs.route(p) for p in bs.select_pages(config, bs.tracked_files(REPO))}
    assert {"index.html", "01-fr-goal.html", "fr-isolation.html"} <= routes
    assert "guides/ops.html" in routes


def _rewrite(href: str, page: str = "docs/explainers/index.md") -> str:
    return bs.rewrite_href(href, page, PATTERNS, TRACKED, REF)


def test_a_page_source_becomes_its_route_relative_to_the_linking_page() -> None:
    assert _rewrite("fr-isolation.md") == "fr-isolation.html"
    assert _rewrite("./01-fr-goal.md#why") == "01-fr-goal.html#why"
    assert _rewrite("../ops.md") == "guides/ops.html"
    assert _rewrite("explainers/index.md", "docs/ops.md") == "../index.html"
    assert _rewrite("../ops.md", "docs/reference/cli.md") == "../guides/ops.html"


def test_a_tracked_non_page_becomes_a_blob_url_at_the_ref() -> None:
    assert _rewrite("../../README.md") == f"{BLOB}/README.md"
    assert _rewrite("../../packages/fr/src/fr/docs/check.py#L3") == (
        f"{BLOB}/packages/fr/src/fr/docs/check.py#L3"
    )


def test_a_tracked_directory_becomes_a_tree_url() -> None:
    assert _rewrite("../../packages/fr/src/fr/docs/") == f"{TREE}/packages/fr/src/fr/docs"
    # the artifact root, as a page in docs/explainers/ links it
    assert _rewrite(f"../{ARTIFACT_ROOT.rsplit('/', 1)[-1]}") == f"{TREE}/{ARTIFACT_ROOT}"


def test_an_untracked_relative_path_fails_the_build() -> None:
    with pytest.raises(bs.BuildError, match="nope.md"):
        _rewrite("nope.md")
    with pytest.raises(bs.BuildError):
        _rewrite("../../../outside.md")


@pytest.mark.parametrize(
    "href",
    [
        "https://example.com/x",
        "http://example.com",
        "mailto:a@example.com",
        "#section",
        "./acceptance/",
        "../acceptance/",
        "acceptance/",
        "./media/film.mp4",
        "../media/film.mp4",
    ],
)
def test_absolute_urls_fragments_and_site_routes_are_untouched(href: str) -> None:
    assert _rewrite(href) == href


def test_links_in_code_are_not_rewritten() -> None:
    text = "see [x](fr-isolation.md) and `[y](nope.md)`\n\n```md\n[z](nope.md)\n```\n"
    out = bs.rewrite_markdown(text, "docs/explainers/index.md", PATTERNS, TRACKED, REF)
    assert "[x](fr-isolation.html)" in out
    assert "`[y](nope.md)`" in out
    assert "[z](nope.md)" in out


@pytest.mark.parametrize(
    "line",
    [
        "[x]: fr-isolation.md\n",
        "![shot](img/shot.png)\n",
        '<a href="fr-isolation.md">x</a>\n',
        '<img src="img/shot.png">\n',
        '<video poster="img/shot.png">\n',
    ],
)
def test_a_relative_link_in_a_shape_the_build_does_not_rewrite_is_refused(line: str) -> None:
    with pytest.raises(bs.BuildError, match="not rewritten"):
        bs.rewrite_markdown(line, "docs/explainers/index.md", PATTERNS, TRACKED, REF)


def test_absolute_links_in_those_shapes_and_code_samples_pass() -> None:
    text = (
        "[x]: https://example.org/a\n"
        "![shot](https://example.org/s.png)\n"
        '<a href="#top">x</a> and `<a href="nope.md">`\n'
        '<video src="./media/film.mp4" poster="./media/film.jpg">\n'
        '```html\n<a href="nope.md">x</a>\n```\n'
    )
    assert bs.rewrite_markdown(text, "docs/explainers/index.md", PATTERNS, TRACKED, REF) == text


def test_a_leading_h1_repeating_the_title_is_dropped() -> None:
    page = "---\ntitle: T\n---\n\n# T\n\nBody\n\n# Later\n"
    out = bs.drop_leading_h1(page)
    assert "# T\n" not in out
    assert "# Later" in out and "Body" in out and out.startswith("---\ntitle: T\n---")
    assert bs.drop_leading_h1("---\ntitle: T\n---\n\n## Sub\n") == "---\ntitle: T\n---\n\n## Sub\n"
    assert bs.drop_leading_h1("no front\n# T\n") == "no front\n# T\n"


def test_the_first_sentence_of_a_tldr() -> None:
    assert bs.first_sentence("One two.\n  Three four. Five.") == "One two."
    assert bs.first_sentence("no stop") == "no stop"
    assert bs.first_sentence("Use v1.2 now. Done.") == "Use v1.2 now."


def test_the_pages_marker_becomes_a_list_grouped_by_section() -> None:
    entries = [
        bs.Entry("docs/explainers/index.md", "Home", "Welcome. More."),
        bs.Entry("docs/explainers/fr-isolation.md", "Isolation", "The box. Detail."),
        bs.Entry("docs/ops.md", "Ops", "Manual operations."),
        bs.Entry("docs/reference/cli.md", "CLI", "Every command."),
    ]
    text = "intro\n\n<!-- site:pages -->\n\noutro\n"
    out = bs.fill_pages(text, "docs/explainers/index.md", entries)
    assert "<!-- site:pages -->" not in out
    assert out.index("### Explainers") < out.index("### Guides") < out.index("### Reference")
    assert "- [Isolation](fr-isolation.md): The box." in out
    assert "- [Ops](../ops.md): Manual operations." in out
    assert "- [CLI](../reference/cli.md): Every command." in out
    assert "[Home]" not in out
    assert "Detail" not in out
    assert out.startswith("intro\n") and out.rstrip().endswith("outro")


def test_a_marker_shown_in_a_fence_or_followed_by_text_is_left_as_written() -> None:
    entries = [bs.Entry("docs/ops.md", "Ops", "Manual operations.")]
    page = "docs/explainers/index.md"
    fenced = "show:\n\n```\n<!-- site:pages -->\n```\n"
    assert bs.fill_pages(fenced, page, entries) == fenced
    tilde = "~~~\n<!-- site:pages -->\n~~~\n"
    assert bs.fill_pages(tilde, page, entries) == tilde
    trailing = "<!-- site:pages --> and more\n"
    assert bs.fill_pages(trailing, page, entries) == trailing
    both = fenced + "\n<!-- site:pages -->\n"
    out = bs.fill_pages(both, page, entries)
    assert out.startswith(fenced) and "- [Ops](../ops.md)" in out


def test_a_text_without_the_marker_is_unchanged() -> None:
    assert bs.fill_pages("plain\n", "docs/explainers/index.md", []) == "plain\n"


def test_a_rendered_page_without_embedded_fonts_fails() -> None:
    with pytest.raises(bs.BuildError, match="@font-face"):
        bs.check_rendered("<html>no fonts</html>", "x.html")
    bs.check_rendered("@font-face{src:url(data:font/woff2;base64,AAAA)}", "x.html")


def test_the_cli_refuses_a_missing_renderer(tmp_path: Path) -> None:
    done = subprocess.run(
        [
            sys.executable,
            str(REPO / "scripts" / "build-site.py"),
            str(tmp_path / "out"),
            "--blog-craft",
            str(tmp_path / "absent"),
        ],
        capture_output=True,
        text=True,
        cwd=REPO,
    )
    assert done.returncode != 0
    assert "render_explainer.py" in done.stderr


# -- the landing source (spec 2026-11-12-landing-front-page R1, R3, R4, R9) -----------

FRONT = """---
title: "T"
tldr: "A tldr."
layout: landing
hero:
  eyebrow: "super-fr"
  headline: "A headline"
  subline: "A subline."
  command: "/fr-goal do a thing"
  primary: {label: "Go", href: "01-fr-goal.md"}
  secondary:
    - {label: "Install", href: "../reference/cli.md"}
    - {label: "GitHub", href: "https://github.com/derio-net/super-fr"}
facts:
  - {figure: "1", caption: "round"}
---
"""

FLOW = (
    "## How a run goes\n<!-- landing:flow -->\n\n"
    "1. {you} Answer the round.\n2. The agent builds.\n3. {you} You merge.\n\n"
)
PAGES = "## Every page\n<!-- landing:pages -->\n\nIntro.\n\n<!-- site:pages -->\n\n"
CTA = "## Try it\n<!-- landing:cta -->\n\n[Go](01-fr-goal.md)\n"


def guarantee(n: int, *, problem: bool = True, link: bool = True) -> str:
    out = f"## Headline {n}\n<!-- landing:guarantee -->\n\n"
    if problem:
        out += f"> Problem {n}.\n\n"
    out += f"**What you gain.** Gain {n}.\n\n- how one\n- how two\n\n"
    if link:
        out += f"[Read more {n}](fr-isolation.md)\n\n"
    return out


def landing_text(n: int = 7, front: str = FRONT, extra: str = "") -> str:
    return (
        front + "\n" + FLOW + "".join(guarantee(i) for i in range(1, n + 1)) + PAGES + extra + CTA
    )


def parse(text: str):
    return bs.parse_landing(text, "docs/explainers/index.md")


def test_only_layout_landing_is_a_landing() -> None:
    assert bs.is_landing({"layout": "landing"}) is True
    assert bs.is_landing({"layout": "other"}) is False
    assert bs.is_landing({}) is False


def test_a_landing_parses_into_hero_facts_and_ordered_sections() -> None:
    land = parse(landing_text())
    assert land.hero.eyebrow == "super-fr"
    assert land.hero.headline == "A headline"
    assert land.hero.subline == "A subline."
    assert land.hero.command == "/fr-goal do a thing"
    assert (land.hero.primary.label, land.hero.primary.href) == ("Go", "01-fr-goal.md")
    assert [(s.label, s.href) for s in land.hero.secondary] == [
        ("Install", "../reference/cli.md"),
        ("GitHub", "https://github.com/derio-net/super-fr"),
    ]
    assert [(f.figure, f.caption) for f in land.facts] == [("1", "round")]
    assert [s.kind for s in land.sections] == ["flow"] + ["guarantee"] * 7 + ["pages", "cta"]
    assert land.sections[1].heading == "Headline 1"


def test_the_optional_hero_keys_may_be_absent() -> None:
    front = (
        "---\ntitle: T\nlayout: landing\nhero:\n  headline: H\n  subline: S\n"
        "  primary: {label: Go, href: x.md}\n---\n"
    )
    land = parse(landing_text(front=front))
    assert land.hero.eyebrow == "" and land.hero.command == ""
    assert land.hero.secondary == () and land.facts == ()


def test_a_guarantee_section_exposes_problem_link_and_body() -> None:
    sec = parse(landing_text()).sections[1]
    assert sec.problem == "Problem 1."
    assert (sec.link.label, sec.link.href) == ("Read more 1", "fr-isolation.md")
    assert "Gain 1." in sec.body and "how two" in sec.body
    assert "Problem 1" not in sec.body and "Read more" not in sec.body


def test_a_flow_section_marks_the_operators_steps() -> None:
    sec = parse(landing_text()).sections[0]
    assert [(s.text, s.yours) for s in sec.steps] == [
        ("Answer the round.", True),
        ("The agent builds.", False),
        ("You merge.", True),
    ]


def test_a_section_without_a_marker_is_prose_and_a_heading_inside_a_fence_is_not_one() -> None:
    text = landing_text(extra="## Long read\n\n```md\n## not a heading\n```\n\nText.\n\n")
    secs = parse(text).sections
    prose = [s for s in secs if s.kind == "prose"]
    assert len(prose) == 1 and prose[0].heading == "Long read"
    assert "## not a heading" in prose[0].body
    assert len(secs) == 11


def _refused(text: str, match: str) -> None:
    with pytest.raises(bs.BuildError, match=match) as err:
        parse(text)
    assert "docs/explainers/index.md" in str(err.value)


@pytest.mark.parametrize(
    ("old", "new", "match"),
    [
        ("hero:\n", "nothero:\n", "hero"),
        ('  headline: "A headline"\n', "", "hero.headline"),
        ('  subline: "A subline."\n', "", "hero.subline"),
        ('{label: "Go", href: "01-fr-goal.md"}', '{href: "01-fr-goal.md"}', "primary.label"),
        ('{label: "Go", href: "01-fr-goal.md"}', '{label: "Go"}', "primary.href"),
    ],
)
def test_a_missing_hero_key_is_refused_naming_the_key(old: str, new: str, match: str) -> None:
    assert old in FRONT
    _refused(landing_text(front=FRONT.replace(old, new)), match)


def test_an_unknown_section_kind_is_refused() -> None:
    _refused(landing_text(extra="## X\n<!-- landing:carousel -->\n\ntext\n\n"), "carousel")


def test_a_guarantee_without_its_problem_or_its_link_is_refused() -> None:
    base = FRONT + "\n" + FLOW + "".join(guarantee(i) for i in range(2, 8))
    tail = PAGES + CTA
    _refused(base + guarantee(1, problem=False) + tail, "problem")
    _refused(base + guarantee(1, link=False) + tail, "link")


def test_a_guarantee_whose_last_paragraph_is_not_exactly_one_link_is_refused() -> None:
    bad = guarantee(1).replace(
        "[Read more 1](fr-isolation.md)", "See [Read more 1](fr-isolation.md) now"
    )
    base = FRONT + "\n" + FLOW + "".join(guarantee(i) for i in range(2, 8))
    _refused(base + bad + PAGES + CTA, "link")


@pytest.mark.parametrize("n", [0, 5, 9])
def test_fewer_than_six_or_more_than_eight_guarantees_is_refused(n: int) -> None:
    _refused(landing_text(n), "six to eight")


@pytest.mark.parametrize("n", [6, 8])
def test_six_and_eight_guarantees_are_accepted(n: int) -> None:
    assert len([s for s in parse(landing_text(n)).sections if s.kind == "guarantee"]) == n


@pytest.mark.parametrize(
    "body",
    [
        "- a\n- b\n",
        "1. a\n\nProse after.\n",
        "Prose first.\n\n1. a\n",
        "",
    ],
)
def test_a_flow_that_is_not_exactly_one_ordered_list_is_refused(body: str) -> None:
    bad = f"## Flow\n<!-- landing:flow -->\n\n{body}\n"
    text = FRONT + "\n" + bad + "".join(guarantee(i) for i in range(1, 7)) + PAGES + CTA
    _refused(text, "ordered list")


def test_a_pages_section_without_the_marker_is_refused() -> None:
    text = landing_text().replace("<!-- site:pages -->", "")
    _refused(text, "site:pages")


# -- acts, the grid, terminal lines and figure markers (spec 2026-11-12-front-page-second-pass A, B)


def act(n: int, intro: str = "Intro paragraph.") -> str:
    return f"## Act {n} title\n<!-- landing:act -->\n\n{intro}\n\n"


def cards(n: int = 4) -> str:
    return "".join(
        f"- **Card {i}.** Sentence {i}. [Go {i}](fr-isolation.md)\n" for i in range(1, n + 1)
    )


def grid(body: str | None = None) -> str:
    body = cards() if body is None else body
    return f"## Also included\n<!-- landing:grid -->\n\nSome prose.\n\n{body}\n"


def acts_text(first: int = 3, second: int = 3, tail: str = "", front: str = FRONT) -> str:
    return (
        front
        + "\n"
        + FLOW
        + act(1)
        + "".join(guarantee(i) for i in range(1, first + 1))
        + act(2)
        + "".join(guarantee(i) for i in range(first + 1, first + second + 1))
        + grid()
        + PAGES
        + tail
        + CTA
    )


def test_the_act_and_grid_kinds_are_known() -> None:
    assert {"act", "grid"} <= set(bs.SECTION_KINDS)


def test_an_act_exposes_its_title_and_introduction_and_is_numbered_in_order() -> None:
    secs = parse(acts_text()).sections
    acts = [s for s in secs if s.kind == "act"]
    assert [(a.heading, a.act) for a in acts] == [("Act 1 title", 1), ("Act 2 title", 2)]
    assert acts[0].body.strip() == "Intro paragraph."


def test_each_guarantee_records_its_act_and_none_before_the_first_act() -> None:
    gs = [s for s in parse(acts_text()).sections if s.kind == "guarantee"]
    assert [g.act for g in gs] == [1, 1, 1, 2, 2, 2]
    assert all(g.act == 0 for g in parse(landing_text()).sections if g.kind == "guarantee")
    early = FRONT + "\n" + FLOW + guarantee(1) + act(1) + "".join(guarantee(i) for i in (2, 3))
    early += "".join(guarantee(i) for i in (4, 5, 6)) + PAGES + CTA
    assert [g.act for g in parse(early).sections if g.kind == "guarantee"] == [0, 1, 1, 1, 1, 1]


def test_a_landing_with_no_act_still_parses() -> None:
    assert len(parse(landing_text()).sections) == 10


def test_an_act_with_no_guarantee_before_the_next_act_or_the_end_is_refused() -> None:
    mid = (
        FRONT
        + "\n"
        + FLOW
        + act(1)
        + act(2)
        + "".join(guarantee(i) for i in range(1, 7))
        + PAGES
        + CTA
    )
    _refused(mid, r"act.*no numbered section|no numbered section.*act")
    end = FRONT + "\n" + FLOW + "".join(guarantee(i) for i in range(1, 7)) + act(1) + PAGES + CTA
    _refused(end, r"no numbered section")


def test_a_grid_exposes_its_cards_with_title_text_and_one_link() -> None:
    sec = next(s for s in parse(acts_text()).sections if s.kind == "grid")
    assert sec.body.strip() == "Some prose."
    assert [(c.title, c.text, c.link.label, c.link.href) for c in sec.cards][:2] == [
        ("Card 1", "Sentence 1.", "Go 1", "fr-isolation.md"),
        ("Card 2", "Sentence 2.", "Go 2", "fr-isolation.md"),
    ]
    assert len(sec.cards) == 4


def test_a_grid_with_no_prose_is_accepted() -> None:
    text = acts_text().replace("Some prose.\n\n", "")
    assert len(next(s for s in parse(text).sections if s.kind == "grid").cards) == 4


@pytest.mark.parametrize("n", [3, 8])
def test_three_and_eight_cards_are_accepted(n: int) -> None:
    text = acts_text().replace(cards(), cards(n))
    assert len(next(s for s in parse(text).sections if s.kind == "grid").cards) == n


@pytest.mark.parametrize("n", [0, 2, 9])
def test_fewer_than_three_or_more_than_eight_cards_is_refused(n: int) -> None:
    text = acts_text().replace(cards(), cards(n) if n else "")
    _refused(text, r"grid|card")


@pytest.mark.parametrize(
    "item",
    [
        "- **No link.** A sentence with no link.\n",
        "- **Two.** One [a](fr-isolation.md) and [b](fr-isolation.md).\n",
        "- Untitled sentence. [a](fr-isolation.md)\n",
    ],
)
def test_a_card_that_is_not_a_title_a_sentence_and_exactly_one_link_is_refused(item: str) -> None:
    _refused(acts_text().replace(cards(), cards(3) + item), r"card")


def test_a_grid_that_is_not_prose_then_one_unordered_list_is_refused() -> None:
    _refused(acts_text().replace(cards(), cards() + "\nTrailing prose.\n"), r"grid")
    _refused(acts_text().replace(cards(), "1. **A.** b [c](fr-isolation.md)\n" * 3), r"grid")


TERMINAL = (
    "terminal:\n"
    '    - {kind: prompt, text: "/fr-goal do a thing"}\n'
    '    - {kind: out, text: "workspace ready"}\n'
    '    - {kind: you, text: "answer the round"}\n'
    '    - {kind: ok, text: "pull request opened"}\n'
)


def with_terminal(block: str) -> str:
    return FRONT.replace("  primary:", "  " + block.replace("\n    ", "\n    ") + "  primary:", 1)


def test_hero_terminal_is_an_optional_list_of_kind_and_text() -> None:
    assert parse(landing_text()).hero.terminal == ()
    term = parse(landing_text(front=with_terminal(TERMINAL))).hero.terminal
    assert [(t.kind, t.text) for t in term] == [
        ("prompt", "/fr-goal do a thing"),
        ("out", "workspace ready"),
        ("you", "answer the round"),
        ("ok", "pull request opened"),
    ]


@pytest.mark.parametrize(
    "block",
    [
        'terminal:\n    - {kind: banner, text: "x"}\n',
        "terminal:\n    - {kind: out}\n",
        'terminal:\n    - {text: "x"}\n',
        'terminal: "not a list"\n',
    ],
)
def test_an_unknown_terminal_kind_or_a_missing_text_is_refused(block: str) -> None:
    _refused(landing_text(front=with_terminal(block)), r"terminal")


def marker(name: str = "gate-ledger") -> str:
    return f"<!-- site:figure {name} -->\n\n"


def test_a_figure_marker_is_lifted_out_of_a_flow_guarantee_or_prose_section() -> None:
    flow = FLOW.replace("1. {you}", marker("run-pipeline") + "1. {you}")
    g1 = guarantee(1).replace("**What", marker("isolation-boundary") + "**What")
    prose = "## Read\n\nText.\n\n" + marker("gate-ledger")
    text = (
        FRONT + "\n" + flow + g1 + "".join(guarantee(i) for i in range(2, 7)) + prose + PAGES + CTA
    )
    secs = parse(text).sections
    assert secs[0].figure == "run-pipeline" and secs[0].steps
    assert secs[1].figure == "isolation-boundary" and "site:figure" not in secs[1].body
    assert secs[7].kind == "prose" and secs[7].figure == "gate-ledger"
    assert "site:figure" not in secs[7].body
    assert all(s.figure == "" for s in secs[2:7])


def test_a_second_figure_marker_in_one_section_is_refused() -> None:
    g1 = guarantee(1).replace("**What", marker() + marker("run-pipeline") + "**What")
    text = FRONT + "\n" + FLOW + g1 + "".join(guarantee(i) for i in range(2, 7)) + PAGES + CTA
    _refused(text, r"one figure|second figure|more than one")


@pytest.mark.parametrize("kind", ["act", "grid", "pages", "cta"])
def test_a_figure_marker_in_a_section_that_cannot_place_one_is_refused(kind: str) -> None:
    text = acts_text()
    if kind == "act":
        text = text.replace("Intro paragraph.", "Intro paragraph.\n\n" + marker(), 1)
    elif kind == "grid":
        text = text.replace("Some prose.", "Some prose.\n\n" + marker())
    elif kind == "pages":
        text = text.replace("Intro.\n", "Intro.\n\n" + marker())
    else:
        text = text.replace("[Go](01-fr-goal.md)", marker() + "[Go](01-fr-goal.md)")
    _refused(text, r"figure")


def test_a_figure_marker_with_an_invalid_name_is_refused_in_the_landing() -> None:
    g1 = guarantee(1).replace("**What", marker("Bad_Name") + "**What")
    text = FRONT + "\n" + FLOW + g1 + "".join(guarantee(i) for i in range(2, 7)) + PAGES + CTA
    _refused(text, r"Bad_Name")


# -- rendering the landing (R1-R6, R10) -----------------------------------------------

LANDING_TRACKED = [
    *TRACKED,
    "docs/explainers/fr-isolation.md",
    "docs/reference/install.md",
    "README.md",
]
LANDING_ENTRIES = [
    bs.Entry("docs/explainers/index.md", "Home", "Welcome. More."),
    bs.Entry("docs/explainers/fr-isolation.md", "Isolation", "The box. Detail."),
    bs.Entry("docs/explainers/01-fr-goal.md", "The goal", "One run. Detail."),
    bs.Entry("docs/ops.md", "Ops", "Manual operations."),
    bs.Entry("docs/reference/cli.md", "CLI", "Every command."),
]


def fake_html(md: str) -> str:
    """A stand-in for python-markdown: structure only, never converted markup."""
    return "".join(f"<p>{b}</p>" for b in bs.split_blocks(md))


def render_landing(text: str | None = None, **kw) -> str:
    land = bs.parse_landing(text or landing_text(), "docs/explainers/index.md")
    args = {
        "title": "Front <page>",
        "entries": LANDING_ENTRIES,
        "patterns": PATTERNS,
        "tracked": LANDING_TRACKED,
        "ref": REF,
        "repo_url": bs.DEFAULT_REPO_URL,
        "to_html": fake_html,
    }
    args.update(kw)
    return bs.render_landing(land, **args)


def test_the_hero_headline_is_the_only_h1_and_the_title_is_escaped() -> None:
    html = render_landing()
    assert html.count("<h1") == 1
    assert "A headline" in html.split("</h1>")[0]
    assert "<title>Front &lt;page&gt;</title>" in html
    assert "/fr-goal do a thing" in html


def test_hero_links_go_through_the_one_link_rule() -> None:
    front = FRONT.replace("../reference/cli.md", "../reference/install.md")
    html = render_landing(landing_text(front=front))
    assert 'href="01-fr-goal.html"' in html
    assert 'href="reference/install.html"' in html
    assert 'href="https://github.com/derio-net/super-fr"' in html


def test_an_untracked_front_matter_href_fails_the_build() -> None:
    front = FRONT.replace("../reference/cli.md", "../nope.md")
    with pytest.raises(bs.BuildError, match="nope.md"):
        render_landing(landing_text(front=front))


def test_guarantee_sections_are_numbered_in_order() -> None:
    html = render_landing()
    nums = re.findall(r'class="num">(\d\d)</span><span class="of"> / (\d\d)', html)
    assert nums == [(f"0{i}", "07") for i in range(1, 8)]
    assert html.index("Headline 1") < html.index("Headline 7")
    assert 'href="fr-isolation.html"' in html


def test_a_you_flow_step_carries_the_class_yours() -> None:
    html = render_landing()
    items = re.findall(r'<li class="([^"]*)">', html)
    steps = [c for c in items if c.startswith("step")]
    assert [("yours" in c.split()) for c in steps] == [True, False, True]


def test_the_page_list_has_anchored_groups_and_every_entry_but_the_index() -> None:
    html = render_landing()
    for anchor in ("explainers", "guides", "reference"):
        assert f'id="{anchor}"' in html
    assert html.index('id="explainers"') < html.index('id="guides"') < html.index('id="reference"')
    assert 'href="fr-isolation.html"' in html and "The box." in html
    assert "Detail." not in html
    assert 'href="guides/ops.html"' in html and 'href="reference/cli.html"' in html
    assert ">Home<" not in html


def test_body_links_are_rewritten_like_any_other_page() -> None:
    extra = "## Read\n\nSee [iso](fr-isolation.md) and [the report](./acceptance/).\n\n"
    html = render_landing(landing_text(extra=extra))
    assert "iso](fr-isolation.html)" in html or 'href="fr-isolation.html">iso' in html
    assert "(./acceptance/)" in html or 'href="./acceptance/"' in html
    with pytest.raises(bs.BuildError, match="nope.md"):
        render_landing(landing_text(extra="## R\n\n[x](nope.md)\n\n"))


def test_a_cta_paragraph_of_links_becomes_buttons() -> None:
    html = render_landing()
    tail = html[html.rindex("cta") :]
    assert 'class="btn' in tail and 'href="01-fr-goal.html"' in tail


def test_the_landing_embeds_no_font_no_script_and_no_foreign_request() -> None:
    html = render_landing()
    assert "@font-face" not in html
    assert 'name="color-scheme" content="dark light"' in html
    assert "<script" not in html
    assert not re.search(r"(?:src=|url\()\s*[\"']?(?:https?:)?//", html)
    assert re.findall(r'<link[^>]*href="([^"]+)"', html) == ["fonts/broadsheet-fonts.css"]
    assert re.search(r"@media \(prefers-color-scheme: light\)", html)


def test_render_landing_takes_neither_fonts_nor_a_theme_block() -> None:
    import inspect

    params = set(inspect.signature(bs.render_landing).parameters)
    assert not params & {"font_css", "theme_css"}
    for gone in ("extract_font_css", "extract_theme_css", "THEME_PROPERTIES"):
        assert not hasattr(bs, gone)


# -- the top bar (R8, R9, R11) ---------------------------------------------------------

PAGE_HTML = "<html><head><title>x</title></head><body>\n<article>a</article></body></html>"


@pytest.mark.parametrize(
    ("route_name", "home"),
    [
        ("index.html", "index.html"),
        ("x.html", "index.html"),
        ("guides/x.html", "../index.html"),
        ("reference/x.html", "../index.html"),
    ],
)
def test_the_bar_links_are_right_from_every_route_depth(route_name: str, home: str) -> None:
    out = bs.insert_bar(PAGE_HTML, route_name, "https://github.com/o/r", "/*bar*/")
    nav = re.search(r'<nav class="site-bar".*?</nav>', out, re.DOTALL)
    assert nav is not None
    hrefs = re.findall(r'href="([^"]+)"', nav.group(0))
    assert hrefs == [
        home,
        f"{home}#explainers",
        f"{home}#guides",
        f"{home}#reference",
        "https://github.com/o/r",
    ]
    assert "super-fr" in nav.group(0)


def test_the_bar_sits_right_after_the_body_tag_and_its_style_before_the_head_closes() -> None:
    out = bs.insert_bar(PAGE_HTML, "x.html", "https://github.com/o/r", "/*bar*/")
    assert re.search(r'<body>\s*<nav class="site-bar"', out)
    assert "<style>/*bar*/</style></head>" in out
    assert out.count('site-bar"') == 1
    out2 = bs.insert_bar(
        PAGE_HTML.replace("<body>", '<body class="a">'), "x.html", "https://x/y", "/**/"
    )
    assert re.search(r'<body class="a">\s*<nav class="site-bar"', out2)


@pytest.mark.parametrize(
    "html",
    [
        "<html><head></head><p>no body</p></html>",
        "<html><head></head><body><body></body></html>",
        "<html><body>no head close</body></html>",
        "<html><head></head><head></head><body></body></html>",
    ],
)
def test_a_page_that_cannot_take_the_bar_exactly_once_is_refused(html: str) -> None:
    with pytest.raises(bs.BuildError, match="y/x.html"):
        bs.insert_bar(html, "y/x.html", "https://github.com/o/r", "/**/")


@pytest.fixture(autouse=True)
def site_media(tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch) -> Path:
    """No test builds with this repo's own media: that would download it. An empty manifest and
    no captions, in the directory returned."""
    media = tmp_path_factory.mktemp("site-media")
    (media / "media.sha256").write_text("")
    (media / "captions").mkdir()
    monkeypatch.setattr(bs, "MEDIA_MANIFEST", media / "media.sha256")
    monkeypatch.setattr(bs, "CAPTIONS_DIR", media / "captions")
    return media


def _mini_repo(tmp_path: Path) -> tuple[Path, Path]:
    root = tmp_path / "repo"
    (root / ".fr").mkdir(parents=True)
    (root / "docs").mkdir()
    (root / ".fr" / "docs.yaml").write_text("pages:\n  - docs/*.md\n")
    for name in ("a", "b"):
        (root / "docs" / f"{name}.md").write_text(f"---\ntitle: {name}\n---\n\nBody {name}\n")
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    craft = tmp_path / "craft"
    (craft / "tools").mkdir(parents=True)
    (craft / "tools" / "render_explainer.py").write_text("")
    (craft / bs.FONTS_SUBDIR).mkdir(parents=True)
    return root, craft


def _fake_renderer(bad: str | None):
    good = (
        "<html><head><style>@font-face{src:url(data:font/woff2;base64,AA)}</style></head>"
        "<body><article>x</article></body></html>"
    )

    def render(renderer, fonts, source, out):
        html = good
        if bad and source.name == f"{bad}.md":
            html = "<html><head></head><p>no body at all</p></html>"
        out.write_text(html, encoding="utf-8")
        return html

    return render


@pytest.mark.parametrize(
    ("marker", "error"),
    [
        ("<!-- site:illustration ../outside -->\n<h2>Title</h2>", "invalid illustration name"),
        ("<!-- site:illustration badge-gate -->\n<p>Body</p>", "must precede"),
    ],
)
def test_invalid_margin_art_is_refused(marker: str, error: str) -> None:
    with pytest.raises(bs.BuildError, match=error):
        bs._illustrate(marker, "docs/explainers/story.md")


def test_margin_art_keeps_the_heading_and_leaves_code_examples_alone() -> None:
    example = "<pre><code>&lt;!-- site:illustration example --&gt;</code></pre>"
    article, names = bs._illustrate(
        f'<article><div class="content">{example}\n'
        "<!-- site:illustration badge-gate -->\n<h3>Why <em>here</em>?</h3></div></article>",
        "docs/explainers/story.md",
    )
    assert names == ["badge-gate"]
    assert example in article and "Why <em>here</em>?</h3>" in article
    assert "illustrations/badge-gate.webp" in article


def test_guide_art_resolves_from_the_subdirectory_but_reference_art_is_refused() -> None:
    source = (
        '<article><div class="content">\n'
        "<!-- site:illustration badge-gate -->\n<h2>Access</h2></div></article>"
    )
    guide, _ = bs._illustrate(source, "docs/access.md")
    assert "url(../illustrations/badge-gate.webp)" in guide
    assert "url(../illustrations/badge-gate@2x.webp)" in guide
    with pytest.raises(bs.BuildError, match="reference pages"):
        bs._illustrate(source, "docs/reference/access.md")


def test_companions_release_the_margin_at_another_portrait_a_figure_and_the_end() -> None:
    article, names = bs._illustrate(
        '<article><div class="content">\n'
        "<!-- site:illustration up-cage -->\n<h2>First</h2><p>One</p>\n"
        "<!-- site:illustration badge-gate -->\n<h2>Second</h2><p>Two</p>\n"
        '<figure class="site-figure"></figure><p>Wide</p>\n'
        "<!-- site:illustration crib -->\n<h2>Third</h2><p>Three</p></div></article>",
        "docs/explainers/story.md",
    )
    assert names == ["up-cage", "badge-gate", "crib"]
    assert 'One</p>\n</div></div><div class="illustrated"' in article
    assert 'Two</p>\n</div></div><figure class="site-figure">' in article
    assert article.endswith("Three</p></div></div></div></article>")


def test_a_page_that_cannot_take_the_bar_leaves_no_file_in_the_output(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root, craft = _mini_repo(tmp_path)
    out = tmp_path / "out"
    monkeypatch.setattr(bs, "render_page", _fake_renderer("b"))
    with pytest.raises(bs.BuildError, match="guides/b.html"):
        bs.build(root, out, craft, REF, "https://github.com/o/r")
    assert not (out / "guides" / "b.html").exists()
    assert not list(out.rglob("*.html"))


def test_a_page_with_no_embedded_font_leaves_no_file_in_the_output(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root, craft = _mini_repo(tmp_path)
    out = tmp_path / "out"

    def render(renderer, fonts, source, target):
        html = "<html><head></head><body>x</body></html>"
        target.write_text(html, encoding="utf-8")
        return html

    monkeypatch.setattr(bs, "render_page", render)
    with pytest.raises(bs.BuildError, match="@font-face"):
        bs.build(root, out, craft, REF, "https://github.com/o/r")
    assert not list(out.rglob("*.html"))


def test_a_good_build_writes_every_page_with_its_bar(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root, craft = _mini_repo(tmp_path)
    out = tmp_path / "out"
    monkeypatch.setattr(bs, "render_page", _fake_renderer(None))
    written = bs.build(root, out, craft, REF, "https://github.com/o/r")
    assert sorted(written) == ["guides/a.html", "guides/b.html"]
    guide = (out / "guides" / "a.html").read_text()
    assert 'href="../index.html"' in guide
    assert 'href="a.html" aria-current="page"' in guide
    assert 'href="b.html"' in guide


def test_a_mixed_build_links_only_same_section_siblings(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root, craft = _mini_repo(tmp_path)
    (root / ".fr" / "docs.yaml").write_text("pages:\n  - docs/*.md\n  - docs/reference/*.md\n")
    references = root / "docs" / "reference"
    references.mkdir()
    for name in ("a", "c"):
        (references / f"{name}.md").write_text(f"---\ntitle: Reference {name}\n---\n\nBody\n")
    _g(root, "add", "-A")
    monkeypatch.setattr(bs, "render_page", _fake_renderer(None))

    out = tmp_path / "out"
    bs.build(root, out, craft, REF, "https://github.com/o/r")
    for section, active, expected in (
        ("guides", "b", ["a.html", "b.html"]),
        ("reference", "a", ["a.html", "c.html"]),
    ):
        page = (out / section / f"{active}.html").read_text()
        sidebar = re.search(r'<nav class="section-nav"[^>]*>(.*?)</nav>', page, re.S)
        assert sidebar is not None, f"{section}/{active}.html has no sibling navigation"
        links = re.findall(r"<a\b[^>]*>", sidebar.group(1))
        assert [re.search(r'href="([^"]+)"', link)[1] for link in links] == expected
        assert ['aria-current="page"' in link for link in links] == [
            href == f"{active}.html" for href in expected
        ]


def test_layout_landing_on_a_page_not_routed_to_index_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root, craft = _mini_repo(tmp_path)
    (root / "docs" / "a.md").write_text("---\ntitle: a\nlayout: landing\n---\n\nBody\n")
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    monkeypatch.setattr(bs, "render_page", _fake_renderer(None))
    out = tmp_path / "out"
    with pytest.raises(bs.BuildError, match=r"docs/a.md.*landing"):
        bs.build(root, out, craft, REF, "https://github.com/o/r")
    assert not list(out.rglob("*.html"))


def test_this_repos_front_page_is_a_valid_landing_whose_links_all_resolve(
    own_config_root: Path,
) -> None:
    page = "docs/explainers/index.md"
    text = (REPO / page).read_text(encoding="utf-8")
    assert bs.is_landing(bs.parse_front_matter(text))
    land = bs.parse_landing(text, page)
    assert land.hero.headline == "Give an agent a goal. Merge a PR you trust."
    guarantees = [s for s in land.sections if s.kind == "guarantee"]
    acts = [s for s in land.sections if s.kind == "act"]
    assert len(acts) == 2 and len(guarantees) == 6
    assert [g.act for g in guarantees] == [1, 1, 1, 1, 2, 2]
    assert [g.link.href for g in guarantees if g.link] == [
        "fr-isolation.md",
        "fr-brainstorming-and-plan.md",
        "01-fr-goal.md",
        "01-fr-goal.md",
        "fr-exit-gates.md",
        "fr-wave-driver.md",
    ]
    grid = next(s for s in land.sections if s.kind == "grid")
    links = {c.link.href for c in grid.cards}
    assert {
        "fr-acceptance.md",
        "fr-audit.md",
        "fr-debugging.md",
        "fr-triage.md",
        "../reference/install.md",
    } <= links
    kinds = {t.kind for t in land.hero.terminal}
    assert {"prompt", "you"} <= kinds
    figures = [(s.kind, s.figure) for s in land.sections if s.figure]
    assert ("flow", "run-pipeline") in figures
    assert sorted(f for k, f in figures if k == "guarantee") == [
        "gate-ledger",
        "isolation-boundary",
        "wave-of-batches",
    ]
    assert any(s.kind == "pages" for s in land.sections) and any(
        s.kind == "cta" for s in land.sections
    )
    assert "](./acceptance/)" in text
    tracked = bs.tracked_files(REPO)
    patterns = bs.load_config(own_config_root / ".fr" / "docs.yaml")
    hrefs = [land.hero.primary.href, *(x.href for x in land.hero.secondary)]
    hrefs += [s.link.href for s in guarantees if s.link] + [c.link.href for c in grid.cards]
    for h in hrefs:
        bs.rewrite_href(h, page, patterns, tracked, REF)
    for sec in land.sections:
        bs.rewrite_markdown(sec.body, page, patterns, tracked, REF)
    assert bs.rewrite_href("01-fr-goal.md", page, patterns, tracked, REF) == "01-fr-goal.html"
    # every figure the page names is a real, checked file
    for _, name in figures:
        bs.load_figure(name)


# -- figures (spec 2026-11-12-front-page-second-pass B, R6, R10) ---------------------------

FIGURES = REPO / "scripts" / "site" / "figures"

GOOD_FIGURE = (
    '<svg viewBox="0 0 10 10" role="img">\n'
    "<title>A box</title>\n"
    '<defs><linearGradient id="box--fade"><stop offset="0" class="fig-accent"/>'
    "</linearGradient></defs>\n"
    '<rect id="box--r" class="fig-panel" fill="url(#box--fade)" stroke="currentColor"/>\n'
    '<use href="#box--r"/>\n'
    "</svg>"
)


def test_the_figures_directory_exists() -> None:
    assert FIGURES.is_dir()


def test_a_valid_figure_passes() -> None:
    bs.check_figure(GOOD_FIGURE, "box")


@pytest.mark.parametrize(
    ("old", "new", "phrase"),
    [
        (' role="img"', "", 'has no role="img"'),
        (' role="img"', ' data-role="img"', 'has no role="img"'),
        (' role="img"', ' role="presentation"', 'has no role="img"'),
        ("<title>A box</title>", "<title> </title>", "not a non-empty <title>"),
        ("<title>A box</title>\n", "<g/><title>A box</title>\n", "not a non-empty <title>"),
        ("<rect", "<script>1</script><rect", "contains a <script> element"),
        ("<rect", '<rect onclick="x()"', "event attribute onclick"),
        ("<rect", '<rect ONLOAD="x()"', "event attribute onload"),
        ("<rect", '<image href="#a"/><rect', "contains an <image> element"),
        ("<rect", "<foreignObject/><rect", "contains a <foreignObject> element"),
        ('href="#box--r"', 'href="https://example.com/a.svg"', "is not a same-document #id"),
        ('href="#box--r"', 'xlink:href="a.svg"', "is not a same-document #id"),
        ("url(#box--fade)", "url(https://example.com/x)", "is not a same-document #id"),
        ('stroke="currentColor"', 'stroke="#fff"', "not a class-driven paint"),
        ('stroke="currentColor"', 'stroke="rgb(1,2,3)"', "not a class-driven paint"),
        ('stroke="currentColor"', 'stroke="hsl(1,2%,3%)"', "not a class-driven paint"),
        ('stroke="currentColor"', 'stroke="red"', "not a class-driven paint"),
        ('stroke="currentColor"', 'stroke="oklch(0.7 0.1 30)"', "not a class-driven paint"),
        ('stroke="currentColor"', 'stroke="color-mix(in srgb, red, blue)"', "not a class-driven"),
        ('stroke="currentColor"', 'style="stop-color:#000"', "not a class-driven paint"),
        ('stroke="currentColor"', 'style="fill:red !important"', "not a class-driven paint"),
        ('stroke="currentColor"', 'style="STROKE:red"', "not a class-driven paint"),
        ('stroke="currentColor"', 'STROKE="red"', "not a class-driven paint"),
        ("<rect", "<style>.a{fill:#123456}</style><rect", "not a class-driven paint"),
        ("<rect", "<style>.a{FILL:red !important}</style><rect", "not a class-driven paint"),
        ("<rect", "<style>@import 'x.css';</style><rect", "uses @import"),
        ("<rect", '<animate attributeName="fill" to="red"/><rect', "SMIL animation element"),
        ("<rect", '<set attributeName="fill" to="red"/><rect', "SMIL animation element"),
        ("<rect", '<animateTransform attributeName="transform"/><rect', "SMIL animation"),
        ('id="box--r"', 'id="r"', "does not start with 'box--'"),
        ('id="box--fade"', 'id="fade"', "does not start with 'box--'"),
        ("<rect", '<rect xml:id="loose"/><rect', "does not start with 'box--'"),
        ("<rect", "<rect", "not well-formed XML"),
    ],
)
def test_a_defective_figure_is_refused_naming_it_and_the_defect(
    old: str, new: str, phrase: str
) -> None:
    source = GOOD_FIGURE.replace(old, new, 1)
    if phrase == "not well-formed XML":
        source = GOOD_FIGURE.replace("</svg>", "")
    with pytest.raises(bs.BuildError, match=rf"figure box: .*{re.escape(phrase)}"):
        bs.check_figure(source, "box")


def test_a_gt_inside_a_root_attribute_value_and_equals_in_text_are_accepted() -> None:
    svg = GOOD_FIGURE.replace('role="img"', 'role="img" data-note="a > b"').replace(
        "<use", "<text>one = 1</text><use"
    )
    bs.check_figure(svg, "box")


def test_an_allowed_paint_in_a_style_attribute_and_a_style_element_passes() -> None:
    svg = GOOD_FIGURE.replace(
        "<rect",
        '<style>.a{fill:var(--x);stroke:none !important}</style><rect style="color:inherit"',
        1,
    )
    bs.check_figure(svg, "box")


@pytest.mark.parametrize("value", ["none", "currentColor", "inherit", "transparent", "var(--x)"])
def test_the_allowed_paint_keywords_pass(value: str) -> None:
    bs.check_figure(GOOD_FIGURE.replace('stroke="currentColor"', f'stroke="{value}"'), "box")


def test_a_narrow_figure_prefixes_its_ids_with_the_narrow_name() -> None:
    narrow = GOOD_FIGURE.replace("box--", "box-narrow--")
    bs.check_figure(narrow, "box.narrow")
    with pytest.raises(bs.BuildError, match="id"):
        bs.check_figure(GOOD_FIGURE, "box.narrow")


def _figure_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    d = tmp_path / "figures"
    d.mkdir()
    monkeypatch.setattr(bs, "FIGURES_DIR", d)
    return d


def test_load_figure_inlines_the_wide_and_narrow_forms(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    d = _figure_dir(tmp_path, monkeypatch)
    (d / "box.svg").write_text(GOOD_FIGURE)
    (d / "box.narrow.svg").write_text(GOOD_FIGURE.replace("box--", "box-narrow--"))
    out = bs.load_figure("box")
    assert out.startswith('<figure class="site-figure">') and out.endswith("</figure>")
    assert out.count("<svg") == 2
    assert 'class="fig-wide"' in out and 'class="fig-narrow"' in out


def test_load_figure_without_a_narrow_form_has_only_the_wide_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    d = _figure_dir(tmp_path, monkeypatch)
    (d / "box.svg").write_text(GOOD_FIGURE)
    out = bs.load_figure("box")
    assert out.count("<svg") == 1 and "fig-narrow" not in out
    assert "fig-wide" not in out  # a lone figure is never hidden by the width switch


def test_a_defective_figure_reached_through_fill_figures_names_the_page(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    d = _figure_dir(tmp_path, monkeypatch)
    (d / "box.svg").write_text(GOOD_FIGURE.replace(' role="img"', ""))
    with pytest.raises(bs.BuildError, match=r"docs/x\.md.*figure box"):
        bs.fill_figures("<!-- site:figure box -->\n", "docs/x.md")


def test_fill_figures_emits_load_figures_markup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    d = _figure_dir(tmp_path, monkeypatch)
    (d / "box.svg").write_text(GOOD_FIGURE)
    (d / "box.narrow.svg").write_text(GOOD_FIGURE.replace("box--", "box-narrow--"))
    text, inserted = bs.fill_figures("<!-- site:figure box -->\n", "x.md")
    assert bs.load_figure("box") in text
    assert len(inserted) == 2 and 'class="fig-wide"' in inserted[0]


def test_figures_css_switches_between_the_forms_at_860px_and_sets_the_svg_paint() -> None:
    css = (REPO / "scripts" / "site" / "figures.css").read_text()
    assert re.search(
        r"@media\s*\(max-width:\s*860px\)\s*\{[^}]*\.fig-wide\{display:none\}"
        r"[^}]*\.fig-narrow\{display:block\}",
        css,
    )
    base = re.search(r"\.site-figure svg\{([^}]*)\}", css)
    assert base is not None
    for prop in ("fill", "color", "stroke"):
        assert re.search(rf"(?<![\w-]){prop}:", base.group(1)), prop
    assert "max-width" in re.search(r"\.fig-narrow\{([^}]*)\}", css).group(1)


def test_a_missing_figure_is_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _figure_dir(tmp_path, monkeypatch)
    with pytest.raises(bs.BuildError, match="nope"):
        bs.load_figure("nope")


def test_a_defective_figure_file_is_refused_on_load(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    d = _figure_dir(tmp_path, monkeypatch)
    (d / "box.svg").write_text(GOOD_FIGURE.replace(' role="img"', ""))
    with pytest.raises(bs.BuildError, match="box"):
        bs.load_figure("box")


def test_blank_lines_inside_a_figure_are_removed_so_markdown_keeps_one_block(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    d = _figure_dir(tmp_path, monkeypatch)
    (d / "box.svg").write_text(GOOD_FIGURE.replace("\n", "\n\n"))
    assert "\n\n" not in bs.load_figure("box")


# -- the marker (P1.T2) ---------------------------------------------------------------------


def test_a_marker_line_becomes_the_figure_padded_by_blank_lines(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    d = _figure_dir(tmp_path, monkeypatch)
    (d / "box.svg").write_text(GOOD_FIGURE)
    text, inserted = bs.fill_figures("a\n\n<!-- site:figure box -->\nb\n", "x.md")
    assert text.startswith("a\n\n\n<figure")
    assert text.endswith("</figure>\n\nb\n")
    assert len(inserted) == 1 and inserted[0].startswith("<svg") and inserted[0] in text
    assert inserted[0].endswith("</svg>")


def test_a_marker_naming_a_missing_figure_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _figure_dir(tmp_path, monkeypatch)
    with pytest.raises(bs.BuildError, match=r"x\.md.*nope"):
        bs.fill_figures("<!-- site:figure nope -->\n", "x.md")


def test_a_marker_inside_a_fenced_block_is_left_alone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _figure_dir(tmp_path, monkeypatch)
    src = "```\n<!-- site:figure nope -->\n```\n"
    assert bs.fill_figures(src, "x.md") == (src, [])


def test_a_text_without_a_marker_is_unchanged_by_fill_figures() -> None:
    assert bs.fill_figures("plain\n", "x.md") == ("plain\n", [])


def test_a_marker_with_an_invalid_name_is_refused() -> None:
    with pytest.raises(bs.BuildError, match="Bad_Name"):
        bs.fill_figures("<!-- site:figure Bad_Name -->\n", "x.md")


def test_a_figure_that_survives_rendering_passes() -> None:
    svg = '<svg role="img"><title>t</title></svg>'
    bs.check_figures_survived(f"<body><figure>{svg}</figure></body>", [svg], "x.html")


def test_a_figure_the_renderer_altered_is_refused() -> None:
    svg = '<svg role="img"><title>t</title></svg>'
    with pytest.raises(bs.BuildError, match="x.html"):
        bs.check_figures_survived("<body><p>&lt;svg</p></body>", [svg], "x.html")


def test_the_figure_stylesheet_is_added_only_to_a_page_with_a_figure() -> None:
    with_css = bs.insert_figure_css(PAGE_HTML, "x.html", "/*fig*/")
    assert "<style>/*fig*/</style></head>" in with_css
    barred = bs.insert_bar(PAGE_HTML, "x.html", "https://github.com/o/r", "/*bar*/")
    assert 'class="site-bar"' in barred and "/*fig*/" not in barred


def test_an_article_page_without_a_figure_is_built_with_the_bar_and_no_figure_css(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root, craft = _mini_repo(tmp_path)
    out = tmp_path / "out"
    monkeypatch.setattr(bs, "render_page", _fake_renderer(None))
    bs.build(root, out, craft, REF, "https://github.com/o/r")
    page = (out / "guides" / "a.html").read_text()
    assert 'class="site-bar"' in page and "site-figure" not in page
    assert ".fig-ink" not in page


def test_a_built_page_with_a_figure_carries_it_and_the_figure_css(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root, craft = _mini_repo(tmp_path)
    (root / "docs" / "a.md").write_text(
        "---\ntitle: a\n---\n\nBody\n\n<!-- site:figure gate-ledger -->\n"
    )
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    svg = bs.load_figure("gate-ledger")

    def render(renderer, fonts, source, out):
        body = source.read_text(encoding="utf-8")
        html = (
            "<html><head><style>@font-face{src:url(data:font/woff2;base64,AA)}</style></head>"
            f"<body><article>{body}</article></body></html>"
        )
        out.write_text(html, encoding="utf-8")
        return html

    monkeypatch.setattr(bs, "render_page", render)
    out = tmp_path / "out"
    bs.build(root, out, craft, REF, "https://github.com/o/r")
    a = (out / "guides" / "a.html").read_text()
    assert svg in a and ".fig-ink" in a
    assert ".fig-ink" not in (out / "guides" / "b.html").read_text()


def test_a_figure_the_renderer_drops_fails_the_build_and_writes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root, craft = _mini_repo(tmp_path)
    (root / "docs" / "a.md").write_text("---\ntitle: a\n---\n\n<!-- site:figure gate-ledger -->\n")
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    monkeypatch.setattr(bs, "render_page", _fake_renderer(None))
    out = tmp_path / "out"
    with pytest.raises(bs.BuildError, match="guides/a.html"):
        bs.build(root, out, craft, REF, "https://github.com/o/r")
    assert not list(out.rglob("*.html"))


def _strip_media(css: str, query: str) -> str:
    """`css` with every `@media (<query>) { … }` block removed (balanced braces)."""
    pattern = re.compile(rf"@media\s*\(\s*{query}\s*\)\s*\{{")
    while (m := pattern.search(css)) is not None:
        depth, i = 1, m.end()
        while depth and i < len(css):
            depth += {"{": 1, "}": -1}.get(css[i], 0)
            i += 1
        css = css[: m.start()] + css[i:]
    return css


def test_every_animation_in_figures_css_sits_under_no_preference_with_a_reduce_block() -> None:
    css = (REPO / "scripts" / "site" / "figures.css").read_text()
    reduce_blocks = re.findall(
        r"@media\s*\(\s*prefers-reduced-motion:\s*reduce\s*\)\s*\{(.*)", css, re.DOTALL
    )
    assert reduce_blocks, "figures.css needs a prefers-reduced-motion: reduce block"
    assert "animation:none" in reduce_blocks[0].replace(" ", "")
    outside = _strip_media(
        _strip_media(css, r"prefers-reduced-motion:\s*no-preference"),
        r"prefers-reduced-motion:\s*reduce",
    )
    assert "animation" not in outside, outside


def test_every_shipped_figure_passes_the_checks_and_all_four_exist() -> None:
    files = sorted(FIGURES.glob("*.svg"))
    names = {f.name for f in files}
    assert {
        "gate-ledger.svg",
        "wave-of-batches.svg",
        "run-pipeline.svg",
        "isolation-boundary.svg",
    } <= names
    for f in files:
        bs.check_figure(f.read_text(encoding="utf-8"), f.name.removesuffix(".svg"))
        bs.load_figure(f.name.removesuffix(".svg").removesuffix(".narrow"))


@pytest.mark.parametrize("name", ["fr-wave-driver", "fr-exit-gates"])
def test_each_new_explainer_has_exactly_one_figure_marker_naming_a_real_figure(
    name: str,
) -> None:
    text = (REPO / "docs" / "explainers" / f"{name}.md").read_text(encoding="utf-8")
    markers = re.findall(r"^<!-- site:figure ([a-z0-9-]+) -->$", text, re.MULTILINE)
    assert len(markers) == 1
    assert (FIGURES / f"{markers[0]}.svg").is_file()


# -- the second-pass landing: acts, grid, terminal, figures (R4-R9, spec B, C) ----------


def test_numbering_runs_across_acts_and_an_act_opener_carries_its_label() -> None:
    html = render_landing(acts_text())
    assert re.findall(r'class="num">(\d\d)</span><span class="of"> / (\d\d)', html) == [
        (f"0{i}", "06") for i in range(1, 7)
    ]
    assert html.index("Act one") < html.index("Headline 1") < html.index("Act two")
    assert html.index("Act two") < html.index("Headline 4")
    assert "Act 1 title" in html and "Intro paragraph." in html


def test_the_grid_renders_one_card_per_item_with_its_rewritten_link() -> None:
    html = render_landing(acts_text())
    assert html.count('class="card') >= 4
    section = html[html.index("Also included") :]
    section = section[: section.index("</section>")]
    assert section.count('href="fr-isolation.html"') == 4
    assert "Card 1" in section and "Sentence 3." in section


def test_the_terminal_renders_a_line_per_entry_with_a_class_per_kind_and_chars() -> None:
    html = render_landing(landing_text(front=with_terminal(TERMINAL)))
    lines = re.findall(r'<p class="tl tl-(\w+)[^"]*"([^>]*)>', html)
    assert [k for k, _ in lines] == ["prompt", "out", "you", "ok"]
    n = len("/fr-goal do a thing")
    assert f"--chars:{n}" in lines[0][1]
    assert all("--chars" not in attrs for _, attrs in lines[1:])
    assert "workspace ready" in html and "/fr-goal do a thing" in html
    assert html.count('<p class="tl tl-prompt') == 1 and "caret" in html


def test_without_a_terminal_the_single_command_line_is_the_fallback() -> None:
    html = render_landing()
    assert 'class="command"' in html and "/fr-goal do a thing" in html
    assert '<p class="tl' not in html


def test_a_headline_of_two_sentences_accents_the_second() -> None:
    front = FRONT.replace('headline: "A headline"', 'headline: "First part. Second part."')
    h1 = re.search(r"<h1[^>]*>(.*?)</h1>", render_landing(landing_text(front=front)), re.S)
    assert h1 is not None
    assert re.sub(r"<[^>]+>", "", h1.group(1)).split() == ["First", "part.", "Second", "part."]
    assert 'class="accent"' in h1.group(1)


def test_a_figure_is_emitted_where_its_section_kind_places_it() -> None:
    flow = FLOW.replace("1. {you}", marker("gate-ledger") + "1. {you}")
    g1 = guarantee(1).replace("**What", marker("gate-ledger") + "**What")
    prose = "## Read\n\nText before.\n\n" + marker("wave-of-batches")
    text = (
        FRONT + "\n" + flow + g1 + "".join(guarantee(i) for i in range(2, 7)) + prose + PAGES + CTA
    )
    html = render_landing(text)
    assert html.count("<figure") == 3
    flow_html = html[html.index('class="band flow') :]
    assert flow_html.index("<figure") < flow_html.index('<ol class="steps"')
    g = html[html.index("Headline 1") :]
    g = g[: g.index("</section>")]
    assert g.index("Gain 1.") < g.index("<figure") < g.index('class="more"')
    p = html[html.index("Text before.") :]
    assert p.index("Text before.") < p.index("<figure")


def test_figures_css_is_in_the_head_only_when_a_section_has_a_figure() -> None:
    plain = render_landing()
    assert "fig-dash" not in plain and "<figure" not in plain
    g1 = guarantee(1).replace("**What", marker("gate-ledger") + "**What")
    text = FRONT + "\n" + FLOW + g1 + "".join(guarantee(i) for i in range(2, 7)) + PAGES + CTA
    html = render_landing(text)
    assert html.index("fig-dash") < html.index("<body")


# -- the landing's own stylesheet: tokens, contrast, motion (R7, R8) --------------------

LANDING_CSS = (REPO / "scripts" / "site" / "landing.css").read_text(encoding="utf-8")
_LIGHT = "@media (prefers-color-scheme: light)"


def _tokens(block: str) -> dict[str, str]:
    return dict(re.findall(r"(--[a-z0-9-]+)\s*:\s*([^;}]+)", block))


def scheme_tokens() -> tuple[dict[str, str], dict[str, str]]:
    dark_part, _, light_part = LANDING_CSS.partition(_LIGHT)
    dark = re.search(r":root\s*\{([^}]*)\}", dark_part)
    light = re.search(r":root\s*\{([^}]*)\}", light_part)
    assert dark is not None and light is not None
    return _tokens(dark.group(1)), _tokens(light.group(1))


def _luminance(hex6: str) -> float:
    chans = [int(hex6[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in chans]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def contrast(a: str, b: str) -> float:
    hi, lo = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def test_every_property_the_site_stylesheets_use_is_defined_in_both_schemes() -> None:
    dark, light = scheme_tokens()
    sheets = {
        "landing.css": LANDING_CSS,
        "bar.css": (bs.SITE_DIR / "bar.css").read_text(encoding="utf-8"),
        "figures.css": (bs.SITE_DIR / "figures.css").read_text(encoding="utf-8"),
    }
    for name, css in sheets.items():
        if name == "landing.css":
            # only a use without a fallback; the landing defines what it reads
            used = set(re.findall(r"var\((--[a-z0-9-]+)\s*\)", css))
        else:
            used = set(re.findall(r"var\((--[a-z0-9-]+)", css))
        for prop in sorted(used):
            assert prop in dark, f"{name} uses {prop}, which the dark block does not define"
            assert prop in light, f"{name} uses {prop}, which the light block does not define"
    assert {"--display", "--serif", "--mono"} <= set(dark) & set(light)


def test_text_tokens_meet_4_5_to_1_on_both_surfaces_in_both_schemes() -> None:
    for tokens in scheme_tokens():
        for name in ("--text", "--text-muted", "--link", "--canvas", "--surface"):
            assert re.fullmatch(r"#[0-9a-fA-F]{6}", tokens[name].strip()), name
        for text in ("--text", "--text-muted", "--link"):
            for surface in ("--canvas", "--surface"):
                ratio = contrast(tokens[text].strip(), tokens[surface].strip())
                assert ratio >= 4.5, f"{text} on {surface}: {ratio:.2f}"
        for stop in ("--accent-a", "--accent-b"):
            assert re.fullmatch(r"#[0-9a-fA-F]{6}", tokens[stop].strip()), stop
            assert contrast(tokens[stop].strip(), tokens["--canvas"].strip()) >= 3, stop


def test_operator_ok_and_accent_text_tokens_are_readable_in_both_schemes() -> None:
    for tokens in scheme_tokens():
        for name in ("--you", "--ok", "--on-accent"):
            assert re.fullmatch(r"#[0-9a-fA-F]{6}", tokens[name].strip()), name
        for text in ("--you", "--ok"):
            for surface in ("--canvas", "--surface"):
                ratio = contrast(tokens[text].strip(), tokens[surface].strip())
                assert ratio >= 4.5, f"{text} on {surface}: {ratio:.2f}"
        muted = contrast(tokens["--text-muted"].strip(), tokens["--surface-2"].strip())
        assert muted >= 4.5, f"--text-muted on --surface-2: {muted:.2f}"
        for stop in ("--accent-a", "--accent-b"):
            ratio = contrast(tokens["--on-accent"].strip(), tokens[stop].strip())
            assert ratio >= 4.5, f"--on-accent on {stop}: {ratio:.2f}"


def test_a_dashed_you_box_has_a_fill_only_panel_under_its_outline() -> None:
    for name in ("run-pipeline", "run-pipeline.narrow"):
        svg = (FIGURES / f"{name}.svg").read_text(encoding="utf-8")
        for m in re.finditer(r'<rect ([^>]*) class="fig-you-line"/>', svg):
            assert f'<rect {m.group(1)} class="fig-panel-fill"/>' in svg, m.group(1)


def test_every_motion_in_landing_css_sits_under_no_preference_with_a_reduce_block() -> None:
    reduce_blocks = re.findall(
        r"@media\s*\(\s*prefers-reduced-motion:\s*reduce\s*\)\s*\{(.*)", LANDING_CSS, re.DOTALL
    )
    assert reduce_blocks, "landing.css needs a prefers-reduced-motion: reduce block"
    squashed = reduce_blocks[0].replace(" ", "")
    assert "animation:none" in squashed and "transition:none" in squashed
    outside = _strip_media(
        _strip_media(LANDING_CSS, r"prefers-reduced-motion:\s*no-preference"),
        r"prefers-reduced-motion:\s*reduce",
    )
    assert "animation" not in outside and "transition" not in outside, outside


def test_the_landing_is_built_without_a_renderer_page_or_an_embedded_font(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, craft = _mini_repo(tmp_path)
    only = tmp_path / "only"
    (only / ".fr").mkdir(parents=True)
    (only / "docs" / "explainers").mkdir(parents=True)
    (only / ".fr" / "docs.yaml").write_text(
        "pages:\n  - docs/explainers/*.md\n  - docs/reference/*.md\n"
    )
    (only / "docs" / "reference").mkdir()
    (only / "docs" / "reference" / "cli.md").write_text("---\ntitle: c\n---\n\nB\n")
    (only / "docs" / "explainers" / "index.md").write_text(acts_text())
    for name in ("fr-isolation", "01-fr-goal"):
        (only / "docs" / "explainers" / f"{name}.md").write_text("---\ntitle: t\n---\n\nB\n")
    subprocess.run(["git", "init", "-q"], cwd=only, check=True)
    subprocess.run(["git", "add", "-A"], cwd=only, check=True)
    monkeypatch.setattr(bs, "_markdown_converter", lambda: fake_html)
    seen: list[str] = []

    def render(renderer, fonts, source, out):
        seen.append(source.name)
        html = "<html><head></head><body>no font</body></html>"  # no @font-face
        out.write_text(html, encoding="utf-8")
        return html

    monkeypatch.setattr(bs, "render_page", render)
    # renderer pages still need their embedded font ...
    with pytest.raises(bs.BuildError, match="@font-face"):
        bs.build(only, tmp_path / "bad", craft, REF, "https://github.com/o/r")
    # ... but the landing never does
    monkeypatch.setattr(bs, "render_page", _fake_renderer(None))
    out = tmp_path / "out"
    bs.build(only, out, craft, REF, "https://github.com/o/r")
    index = (out / "index.html").read_text()
    assert "@font-face" not in index and 'class="site-bar"' in index


def test_figures_css_keeps_the_wide_form_legible_in_an_article_column() -> None:
    """An article column is about 720px: the wide form is shown only where it can break
    out to its full width, and the narrow form below that (deliver check, 2026-11-12)."""
    css = (bs.SITE_DIR / "figures.css").read_text(encoding="utf-8")
    assert re.search(
        r"@media\s*\(max-width:\s*1079px\)\s*\{article\.explainer \.site-figure \.fig-wide"
        r"\{display:none\}",
        css,
    )
    assert re.search(
        r"@media\s*\(min-width:\s*1080px\)\s*\{article\.explainer \.site-figure\{width:960px",
        css,
    )


# -- R13: the pages marker fills only on a line of its own -------------------------------


def test_the_pages_marker_fills_only_when_it_stands_on_a_line_of_its_own() -> None:
    entries = [bs.Entry("docs/ops.md", "Ops", "Manual operations.")]
    text = (
        "1. Write `<!-- site:pages -->` in the page.\n\n"
        "<!-- site:pages -->\n\n"
        "   <!-- site:pages -->  \n"
    )
    out = bs.fill_pages(text, "docs/explainers/index.md", entries)
    assert "1. Write `<!-- site:pages -->` in the page." in out
    assert out.count("<!-- site:pages -->") == 1
    assert out.count("- [Ops](../ops.md): Manual operations.") == 2


def test_a_marker_only_inside_inline_code_leaves_the_text_unchanged() -> None:
    text = "1. Put `<!-- site:pages -->` here.\n"
    assert bs.fill_pages(text, "docs/explainers/index.md", []) == text


# -- R12: a fenced block that does not render as a code block is refused -----------------


def _fence_renderer(renderer, fonts, source, out):
    """Stand-in for python-markdown's rule: a fence renders as <pre> only at the start of a
    line; indented under a list item it leaves inline code (checked against markdown 3.11)."""
    lines = source.read_text(encoding="utf-8").split("\n")
    parts, i = [], 0
    while i < len(lines):
        m = re.match(r"^( *)```(\w*)\s*$", lines[i])
        if not m:
            i += 1
            continue
        j = i + 1
        while j < len(lines) and not re.match(r"^ *```\s*$", lines[j]):
            j += 1
        body = "\n".join(x.strip() for x in lines[i + 1 : j])
        if len(m.group(1)) == 0:
            parts.append(f"<pre><code>{body}</code></pre>")
        else:
            parts.append(f"<p><code>{m.group(2)} {body}</code></p>")
        i = j + 1
    html = (
        "<html><head><style>@font-face{src:url(data:font/woff2;base64,AA)}</style></head>"
        f"<body><article>{''.join(parts)}</article></body></html>"
    )
    out.write_text(html, encoding="utf-8")
    return html


def _fence_repo(tmp_path: Path, body: str) -> tuple[Path, Path]:
    root, craft = _mini_repo(tmp_path)
    (root / "docs" / "a.md").write_text(f"---\ntitle: a\n---\n\n{body}")
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    return root, craft


@pytest.mark.parametrize(
    ("body", "line"),
    [
        ("1. Step\n\n  ```bash\n  echo hi\n  ```\n", 7),
        ("1. Step\n\n   ```\n   echo hi\n   ```\n", 7),
        ("1. Step\n\n    ```bash\n    echo hi\n    ```\n", 7),
        ("<!-- site:pages -->\n\n1. Step\n\n  ```bash\n  echo hi\n  ```\n", 9),
    ],
)
def test_a_fence_that_renders_without_pre_is_refused_and_no_page_is_written(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, body: str, line: int
) -> None:
    root, craft = _fence_repo(tmp_path, body)
    out = tmp_path / "out"
    monkeypatch.setattr(bs, "render_page", _fence_renderer)
    with pytest.raises(bs.BuildError, match=rf"docs/a\.md:{line}\b"):
        bs.build(root, out, craft, REF, "https://github.com/o/r")
    assert not list(out.rglob("*.html"))


def test_a_top_level_fence_builds_and_an_indented_block_in_a_list_is_no_fence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    body = "1. Step\n\n        echo hi\n\n```yaml\na: 1\n```\n"
    root, craft = _fence_repo(tmp_path, body)
    out = tmp_path / "out"
    monkeypatch.setattr(bs, "render_page", _fence_renderer)
    assert "guides/a.html" in bs.build(root, out, craft, REF, "https://github.com/o/r")


def test_a_pre_elsewhere_on_the_page_does_not_satisfy_a_fence() -> None:
    raw = "x\n\n  ```bash\n  echo hi\n  ```\n"
    with pytest.raises(bs.BuildError, match=r"a\.md:3"):
        bs.check_fences_render(raw, "<pre>other</pre><p><code>echo hi</code></p>", "a.md")
    bs.check_fences_render(
        raw, "<pre><code>echo&nbsp;hi</code></pre>".replace("&nbsp;", " "), "a.md"
    )


def test_a_fence_rendered_as_literal_text_in_a_pre_is_refused() -> None:
    # a fence indented 8 spaces in a list item is an indented code block: the renderer
    # keeps the fence lines as text, so the body sits in a <pre> beside its own fence
    raw = "- item\n\n        ```bash\n        echo hi\n        ```\n"
    shown = "<ul><li><p>item</p><pre><code>```bash\necho hi\n```</code></pre></li></ul>"
    with pytest.raises(bs.BuildError, match=r"a\.md:3:"):
        bs.check_fences_render(raw, shown, "a.md")


def test_a_short_fence_body_is_not_satisfied_by_a_longer_pre() -> None:
    raw = "- a\n\n  ```\n  foo\n  ```\n"
    with pytest.raises(bs.BuildError, match=r"a\.md:3:"):
        bs.check_fences_render(raw, "<pre>foo bar</pre><p><code>foo</code></p>", "a.md")


def test_two_fences_with_one_body_each_need_their_own_pre() -> None:
    raw = "```\nfoo\n```\n\n- a\n\n  ```\n  foo\n  ```\n"
    with pytest.raises(bs.BuildError, match=r"a\.md:7:"):
        bs.check_fences_render(raw, "<pre><code>foo</code></pre><p><code>foo</code></p>", "a.md")
    bs.check_fences_render(raw, "<pre><code>foo</code></pre><pre><code>foo</code></pre>", "a.md")


def _real_render(src: str) -> str:
    markdown = pytest.importorskip("markdown")
    # the extensions the pinned blog-craft renderer (tools/render_explainer.py) passes
    return markdown.markdown(src, extensions=["fenced_code", "codehilite", "tables", "sane_lists"])


@pytest.mark.parametrize("indent", [2, 3, 4])
def test_the_real_converter_leaves_an_indented_fence_in_a_list_without_pre(indent: int) -> None:
    pad = " " * indent
    raw = f"1. Step\n\n{pad}```bash\n{pad}echo hi\n{pad}```\n"
    with pytest.raises(bs.BuildError, match=r"a\.md:3:"):
        bs.check_fences_render(raw, _real_render(raw), "a.md")


def test_the_real_converter_renders_a_top_level_fence_and_an_8_space_block_as_pre() -> None:
    raw = "```bash\necho hi\n```\n"
    bs.check_fences_render(raw, _real_render(raw), "a.md")
    listed = "1. Step\n\n        echo hi\n"
    assert "<pre>" in _real_render(listed)
    bs.check_fences_render(listed, _real_render(listed), "a.md")


def test_a_mermaid_fence_is_the_renderers_to_place_and_is_not_checked() -> None:
    raw = "x\n\n```mermaid\nflowchart LR\n  a --> b\n```\n"
    assert bs.source_fences(raw) == []
    bs.check_fences_render(raw, '<pre class="mermaid">flowchart</pre>', "a.md")


def _css_block(css: str, query: str) -> str:
    """The body of the `@media (<query>){...}` block, braces balanced."""
    start = css.index(f"@media ({query})")
    open_at = css.index("{", start)
    depth = 0
    for i in range(open_at, len(css)):
        depth += {"{": 1, "}": -1}.get(css[i], 0)
        if depth == 0:
            return css[open_at + 1 : i]
    raise AssertionError(f"unbalanced @media ({query})")


def test_the_bar_reads_as_two_rows_on_a_phone() -> None:
    """R14: the site name alone on row 1, the four links in a no-wrap row 2."""
    css = (bs.SITE_DIR / "bar.css").read_text(encoding="utf-8")
    phone = re.sub(r"\s+", "", _css_block(css, "max-width:480px"))
    assert ".site-bar.site-name{" in phone and "flex-basis:100%" in phone
    assert "margin-right:0" in phone
    # the links share one row: they may not wrap or be given a basis of their own
    assert "white-space:nowrap" in phone
    assert ".site-bara:not(.site-name){padding:.35rem0}" in phone  # a tap target of about 24px


def test_the_landing_bar_takes_the_wrap_gutter_on_a_phone() -> None:
    """R15: at 720px the landing bar's padding matches `.wrap`'s phone gutter."""
    css = (bs.SITE_DIR / "landing.css").read_text(encoding="utf-8")
    phone = re.sub(r"\s+", "", _css_block(css, "max-width:720px"))
    gutter = re.search(r"\.wrap\{padding:0([\d.]+rem)\}", phone)
    assert gutter is not None
    assert (
        f"body.landing.site-bar{{padding-left:{gutter.group(1)};padding-right:{gutter.group(1)}}}"
        in phone
    )


def test_the_article_bar_follows_the_broadsheet_column() -> None:
    """R15: the bar's text starts where the 720px article column does, at any width."""
    css = re.sub(r"\s+", "", (bs.SITE_DIR / "bar.css").read_text(encoding="utf-8"))
    assert "padding:.7remmax(1.25rem,calc((100%-720px)/2+1.25rem))" in css


# ── R25: the page globs are read where the repo keeps its configuration ───────────────────


def _g(repo: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@e.invalid", *args],
        cwd=repo,
        check=True,
        capture_output=True,
    )


def _quiet_clone(tmp_path: Path, *, config: str | None) -> Path:
    origin = tmp_path / "origin"
    origin.mkdir()
    _g(origin, "init", "-q", "-b", "main")
    (origin / "docs").mkdir()
    (origin / "docs" / "a.md").write_text("---\ntitle: a\n---\n\nB\n")
    _g(origin, "add", "-A")
    _g(origin, "commit", "-q", "-m", "main")
    _g(origin, "checkout", "-q", "--orphan", "fr")
    _g(origin, "rm", "-rfq", ".")
    (origin / "features").mkdir()
    (origin / "features" / "x").write_text("x\n")
    _g(origin, "add", "-A")
    _g(origin, "commit", "-q", "-m", "fr")
    if config is not None:
        _g(origin, "checkout", "-q", "--orphan", "fr-config")
        _g(origin, "rm", "-rfq", ".")
        (origin / ".fr").mkdir()
        (origin / ".fr" / "settings.yaml").write_text("placement: quiet\n")
        (origin / ".fr" / "docs.yaml").write_text(config)
        _g(origin, "add", "-A")
        _g(origin, "commit", "-q", "-m", "config")
    _g(origin, "checkout", "-q", "main")
    clone = tmp_path / "clone"
    _g(tmp_path, "clone", "-q", str(origin), str(clone))
    return clone


def test_the_page_globs_come_from_fr_config_when_the_switch_there_says_quiet(
    tmp_path: Path,
) -> None:
    clone = _quiet_clone(tmp_path, config="pages:\n  - docs/*.md\n")
    assert not (clone / ".fr").exists()
    assert bs.docs_patterns(clone) == ["docs/*.md"]


def test_a_quiet_repo_ignores_a_docs_yaml_the_checkout_itself_holds(tmp_path: Path) -> None:
    clone = _quiet_clone(tmp_path, config="pages:\n  - docs/*.md\n")
    (clone / ".fr").mkdir()
    (clone / ".fr" / "docs.yaml").write_text("pages:\n  - evil/*.md\n")
    assert bs.docs_patterns(clone) == ["docs/*.md"]


def test_an_unfetched_fr_config_fails_naming_the_fetch(tmp_path: Path) -> None:
    clone = _quiet_clone(tmp_path, config=None)
    with pytest.raises(bs.ConfigRefMissingError, match="git fetch origin fr-config"):
        bs.docs_patterns(clone)


def test_the_unfetched_ref_exits_2_not_1(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _, craft = _mini_repo(tmp_path)
    clone = _quiet_clone(tmp_path, config=None)
    # main() builds REPO; point it at the clone through the module's one root
    bs_root = bs.REPO
    try:
        bs.REPO = clone
        assert bs.main([str(tmp_path / "out"), "--blog-craft", str(craft)]) == 2
    finally:
        bs.REPO = bs_root
    assert "git fetch origin fr-config" in capsys.readouterr().err


def test_under_repo_the_checkout_file_is_read(tmp_path: Path) -> None:
    root, _ = _mini_repo(tmp_path)
    assert bs.docs_patterns(root) == ["docs/*.md"]


# -- media (spec explainer-video-pilot R4, R6) -----------------------------------------------------

HELD = {"film.mp4", "film.jpg", "film.vtt"}


def _check_media(source: str, page: str = "docs/explainers/story.md") -> None:
    """The check as the build runs it: over the page's rendered HTML."""
    bs.check_media_names(_real_render(source), page, HELD)


PLAYER = """<figure class="explainer-video">
<video controls preload="none" playsinline poster="./media/film.jpg">
<source src="./media/film.mp4" type="video/mp4">
<track kind="captions" src="./media/film.vtt" srclang="en" label="English">
</video>
<figcaption>The film</figcaption>
</figure>
"""


def test_a_player_whose_files_are_all_held_passes() -> None:
    _check_media(PLAYER)
    _check_media("[the film](../media/film.mp4#t=10)\n", "docs/ops.md")


@pytest.mark.parametrize(
    ("source", "named"),
    [
        ('<video src="./media/nope.mp4"></video>', "nope.mp4"),
        ("<video src=./media/nope.mp4></video>", "nope.mp4"),
        ('<video src="./media/film.mp4" poster="./media/nope.jpg"></video>', "nope.jpg"),
        (PLAYER.replace("film.mp4", "nope.mp4"), "nope.mp4"),
        (PLAYER.replace("film.vtt", "nope.vtt"), "nope.vtt"),
        ("see [the film](./media/nope.mp4)", "nope.mp4"),
        ("see [the film](./media/)", "media/"),
        ('<video src="./media/cuts/film.mp4"></video>', "cuts/film.mp4"),
        ('<video src="./media/cuts/../film.mp4"></video>', "cuts/../film.mp4"),
    ],
)
def test_a_media_name_nothing_holds_is_refused_naming_the_page(source: str, named: str) -> None:
    with pytest.raises(bs.BuildError, match=rf"docs/explainers/story\.md.*{re.escape(named)}"):
        _check_media(source + "\n")


@pytest.mark.parametrize(
    "path",
    [
        # GitHub serves a release asset as a download, and a preview must play its own copy
        "https://github.com/derio-net/super-fr/releases/download/site-media/abc-film.mp4",
        "https://derio-net.github.io/super-fr/media/film.mp4",
        "//example.com/film.mp4",
        "/media/film.mp4",
        "film.mp4",
        "./acceptance/../media/film.mp4",
    ],
)
@pytest.mark.parametrize(
    "player",
    [
        '<video src="{}"></video>',
        "<video src={}></video>",
        '<video poster="{}"></video>',
        '<video controls\n  src=\n  "{}"></video>',
        '<video><source src="{}"></video>',
        '<video><track src="{}"></video>',
    ],
)
def test_a_player_that_takes_a_file_from_elsewhere_is_refused(player: str, path: str) -> None:
    with pytest.raises(bs.BuildError, match=rf"story\.md.*{re.escape(path)}.*media/<name>"):
        _check_media(player.format(path) + "\n")


@pytest.mark.parametrize(
    ("page", "href"),
    [
        ("docs/ops.md", "./media/film.mp4"),
        ("docs/reference/cli.md", "../../media/film.mp4"),
        ("docs/explainers/story.md", "../media/film.mp4"),
    ],
)
def test_a_prefix_that_misses_the_sites_media_from_the_pages_route_is_refused(
    page: str, href: str
) -> None:
    with pytest.raises(bs.BuildError, match=rf"{re.escape(page)}.*film\.mp4"):
        _check_media(f"[film]({href})\n", page)


def test_media_names_shown_as_code_are_ignored() -> None:
    _check_media(
        'Write `<video src="./media/nope.mp4">` or:\n\n'
        '```html\n<video src="./media/nope.mp4" poster="./media/nope.jpg"></video>\n```\n\n'
        "```md\n[x](./media/nope.mp4)\n```\n"
    )


def _markdown_renderer(renderer, fonts, source, out):
    """A stand-in for the renderer that converts the page's Markdown."""
    html = (
        "<html><head><style>@font-face{src:url(data:font/woff2;base64,AA)}</style></head>"
        f"<body><article>{_real_render(source.read_text())}</article></body></html>"
    )
    out.write_text(html, encoding="utf-8")
    return html


@pytest.fixture
def film_site(
    tmp_path: Path, site_media: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[Path, Path, Path]:
    """A repo whose page `a` plays a film the manifest names, the renderer, and the files."""
    root, craft = _mini_repo(tmp_path)
    (root / "docs" / "a.md").write_text(
        "---\ntitle: a\n---\n\n" + PLAYER.replace("./media/", "../media/")
    )
    files = tmp_path / "files"
    files.mkdir()
    lines = []
    for name in ("film.mp4", "film.jpg"):
        (files / name).write_text(name)
        lines.append(f"{hashlib.sha256(name.encode()).hexdigest()}  {name}\n")
    (site_media / "media.sha256").write_text("".join(lines))
    (site_media / "captions" / "film.vtt").write_text("WEBVTT\n")
    monkeypatch.setattr(bs, "render_page", _markdown_renderer)
    return root, craft, files


def test_a_build_puts_the_media_and_the_captions_beside_the_pages(
    tmp_path: Path, film_site: tuple[Path, Path, Path]
) -> None:
    root, craft, files = film_site
    out = tmp_path / "out"
    bs.build(root, out, craft, REF, "https://github.com/o/r", files)
    assert {p.name: p.read_text() for p in (out / "media").iterdir()} == {
        "film.mp4": "film.mp4",
        "film.jpg": "film.jpg",
        "film.vtt": "WEBVTT\n",
    }
    assert 'src="../media/film.mp4"' in (out / "guides" / "a.html").read_text()


@pytest.mark.parametrize(
    ("wrong", "reason"), [(None, "it is not in .*files"), ("another cut", "its sha256 is")]
)
def test_a_missing_or_wrong_media_file_fails_the_build_and_writes_no_page(
    tmp_path: Path, film_site: tuple[Path, Path, Path], wrong: str | None, reason: str
) -> None:
    root, craft, files = film_site
    (files / "film.mp4").unlink()
    if wrong:
        (files / "film.mp4").write_text(wrong)
    out = tmp_path / "out"
    nowhere = "http://127.0.0.1:1/o/r"  # nothing listens: the test stays off the network
    with pytest.raises(bs.BuildError, match=rf"film\.mp4: {reason}"):
        bs.build(root, out, craft, REF, nowhere, files)
    assert not list(out.rglob("*.html"))


def test_a_page_naming_media_nothing_holds_fails_the_build(
    tmp_path: Path, film_site: tuple[Path, Path, Path], site_media: Path
) -> None:
    root, craft, files = film_site
    (site_media / "captions" / "film.vtt").unlink()
    out = tmp_path / "out"
    with pytest.raises(bs.BuildError, match=r"docs/a\.md.*film\.vtt"):
        bs.build(root, out, craft, REF, "https://github.com/o/r", files)
    assert not out.exists()


def test_the_front_page_is_checked_for_media_too(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root, craft = _mini_repo(tmp_path)
    explainers = root / "docs" / "explainers"
    explainers.mkdir()
    (root / ".fr" / "docs.yaml").write_text(
        "pages:\n  - docs/explainers/*.md\n  - docs/reference/*.md\n"
    )
    (root / "docs" / "reference").mkdir()
    (root / "docs" / "reference" / "cli.md").write_text("---\ntitle: c\n---\n\nB\n")
    front = FRONT.replace('"01-fr-goal.md"', '"./media/nope.mp4"', 1)
    assert front != FRONT
    (explainers / "index.md").write_text(acts_text(front=front))
    for name in ("fr-isolation", "01-fr-goal"):
        (explainers / f"{name}.md").write_text("---\ntitle: t\n---\n\nB\n")
    _g(root, "add", "-A")
    monkeypatch.setattr(bs, "_markdown_converter", lambda: fake_html)
    monkeypatch.setattr(bs, "render_page", _fake_renderer(None))
    with pytest.raises(bs.BuildError, match=r"docs/explainers/index\.md.*nope\.mp4"):
        bs.build(root, tmp_path / "out", craft, REF, "https://github.com/o/r")


def test_a_caption_the_manifest_also_names_is_refused(
    tmp_path: Path, film_site: tuple[Path, Path, Path], site_media: Path
) -> None:
    root, craft, files = film_site
    (site_media / "captions" / "film.mp4.vtt").write_text("WEBVTT\n")
    with (site_media / "media.sha256").open("a") as f:
        f.write(f"{'a' * 64}  film.mp4.vtt\n")
    with pytest.raises(bs.BuildError, match=r"film\.mp4\.vtt"):
        bs.build(root, tmp_path / "out", craft, REF, "https://github.com/o/r", files)


def test_no_media_and_no_captions_make_no_media_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root, craft = _mini_repo(tmp_path)
    monkeypatch.setattr(bs, "render_page", _fake_renderer(None))
    out = tmp_path / "out"
    bs.build(root, out, craft, REF, "https://github.com/o/r")
    assert (out / "guides" / "a.html").exists() and not (out / "media").exists()


def test_the_cli_takes_media_from_a_directory_and_exits_1_when_a_file_is_wrong(
    tmp_path: Path,
    film_site: tuple[Path, Path, Path],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    root, craft, files = film_site
    monkeypatch.setattr(bs, "REPO", root)
    args = ["--ref", REF, "--blog-craft", str(craft), "--media-from", str(files)]
    assert bs.main([str(tmp_path / "out"), *args]) == 0
    assert (tmp_path / "out" / "media" / "film.mp4").exists()
    (files / "film.mp4").write_text("another cut")
    assert bs.main([str(tmp_path / "again"), *args]) == 1
    err = capsys.readouterr().err
    assert err.startswith("build-site: ") and "film.mp4" in err


def test_a_malformed_manifest_fails_the_build(
    tmp_path: Path, film_site: tuple[Path, Path, Path], site_media: Path
) -> None:
    root, craft, files = film_site
    (site_media / "media.sha256").write_text("film.mp4\n")
    with pytest.raises(bs.BuildError, match=r"media\.sha256:1"):
        bs.build(root, tmp_path / "out", craft, REF, "https://github.com/o/r", files)

"""The shared fold, page CSS/script and the Linker (spec 2026-11-18-triage-pages-ux R8, R11,
R12, R17; §D, §E, §I). Every input is an in-memory fixture."""

from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Any

import pytest
from fr.triage import components
from fr.triage.architecture import Subsystems, render_architecture
from fr.triage.components import (
    FOLD_CSS,
    FOLD_SCRIPT,
    PAGE_CSS,
    PAGE_SCRIPT,
    TABS_CSS,
    TABS_SCRIPT,
    Linker,
    batch_href,
    fold,
    wave_href,
)
from fr.triage.fragments import Entry, Resolved
from fr.triage.history import GENERATED as HISTORY_GENERATED
from fr.triage.history import render_history
from fr.triage.kanban import build_board
from fr.triage.kanban_render import render_board
from fr.triage.model import Facts
from fr.triage.origins import Origins, OriginsFacts, render_origins
from fr.triage.render import inline, render_issues, render_overview

from tests.unit.triage_board_fixtures import busy, facts, issue, j, judgements

AT = datetime(2026, 11, 18, 9, 30, tzinfo=UTC)

# ------------------------------------------------------------------------- the fold


def test_a_fold_renders_its_summary_with_heading_and_count() -> None:
    h = fold("needs", "Needs <you>", 3, "<p>b</p>", open_=True, heading="h2")
    assert h.startswith('<details id="needs" class="fold" open>')
    assert '<summary><h2>Needs &lt;you&gt;</h2> <span class="count">3</span></summary>' in h
    assert h.endswith("<p>b</p></details>")


def test_a_fold_is_closed_unless_it_says_open_and_a_count_is_optional() -> None:
    h = fold("x", "T", None, "")
    assert h == '<details id="x" class="fold"><summary>T</summary></details>'
    assert " open" not in h.split(">")[0]


def test_a_fold_refuses_a_heading_that_is_not_a_heading() -> None:
    with pytest.raises(ValueError):
        fold("x", "T", None, "", heading="script")


def test_collapsed_is_gone() -> None:
    assert not hasattr(components, "collapsed")


def test_page_css_and_script_carry_the_tab_and_fold_pieces() -> None:
    assert TABS_CSS in PAGE_CSS and FOLD_CSS in PAGE_CSS
    assert TABS_SCRIPT in PAGE_SCRIPT and FOLD_SCRIPT in PAGE_SCRIPT
    assert PAGE_SCRIPT.index(TABS_SCRIPT) < PAGE_SCRIPT.index(FOLD_SCRIPT)  # tab, then fold


def _every_page() -> dict[str, str]:
    f, jd = busy()
    resolved = Resolved(order=[Entry(g) for g in HISTORY_GENERATED])
    return {
        "overview": render_overview(f, jd, rendered_at=AT),
        "issues": render_issues(f, jd, rendered_at=AT),
        "history": render_history(f, jd, snapshots=[], resolved=resolved),
        "architecture": render_architecture(
            f, jd, subsystems=Subsystems(), measured={}, resolved=Resolved(order=[])
        ),
        "origins": render_origins(
            OriginsFacts(scope=f.scope, since="2026-01-01", collected_at=f.collected_at, issues=[]),
            Origins(),
        ),
    }


@pytest.mark.parametrize("name", ["overview", "issues", "history", "architecture", "origins"])
def test_every_renderer_includes_the_page_css_and_script(name: str) -> None:
    page = _every_page()[name]
    assert PAGE_CSS in page and PAGE_SCRIPT in page


def test_the_batches_page_includes_the_page_css_and_script() -> None:
    f, jd = busy()
    page = render_board(
        build_board(f, jd, {}), scope_args=["--repo", "example-org/widgets"],
        rendered_at=AT, refresh=0, notes=[],
    )  # fmt: skip
    assert PAGE_CSS in page and PAGE_SCRIPT in page


# --------------------------------------------------------------- the tabs contract


# An authored fragment's tab set, as an operator writes one for Architecture's dated pipeline
# diagrams: no page generates tabs any more, so `TABS_SCRIPT` and `TABS_CSS` serve these.
TAB_FRAGMENT = """<div class="tabs" data-tabs>
<div role="tablist" aria-label="Pipeline by date" hidden>
<button type="button" role="tab" id="pipe-tab-a" aria-controls="pipe-panel-a"
 aria-selected="false" tabindex="-1">2026-12-01</button>
<button type="button" role="tab" id="pipe-tab-b" aria-controls="pipe-panel-b"
 aria-selected="true" tabindex="0">2026-12-08</button>
<button type="button" role="tab" id="pipe-tab-c" aria-controls="pipe-panel-c"
 aria-selected="false" tabindex="-1">2026-12-15</button>
</div>
<div role="tabpanel" id="pipe-panel-a" aria-labelledby="pipe-tab-a" tabindex="0">
<h3 class="panel-label">2026-12-01</h3><p>a</p></div>
<div role="tabpanel" id="pipe-panel-b" aria-labelledby="pipe-tab-b" tabindex="0">
<h3 class="panel-label">2026-12-08</h3><p>b</p></div>
<div role="tabpanel" id="pipe-panel-c" aria-labelledby="pipe-tab-c" tabindex="0">
<h3 class="panel-label">2026-12-15</h3><p id="inner-c">c</p></div>
</div>"""


def _architecture_with_tabs() -> str:
    """Architecture with `TAB_FRAGMENT` as an authored fragment, through the real splice."""
    from fr.triage.fragments import validate_fragment

    validate_fragment("pipeline.html", TAB_FRAGMENT)
    f, jd = busy()
    resolved = Resolved(order=[Entry("pipeline.html")], fragments={"pipeline.html": TAB_FRAGMENT})
    return render_architecture(f, jd, subsystems=Subsystems(), measured={}, resolved=resolved)


def test_every_tab_of_a_rendered_page_controls_a_panel_a_hash_can_name() -> None:
    from tests.unit.triage_board_fixtures import id_ancestors

    pages = {**_every_page(), "architecture-with-tabs": _architecture_with_tabs()}
    found = 0
    for name, page in pages.items():
        assert TABS_SCRIPT in page, name  # every page runs the script an authored set needs
        ids = id_ancestors(page)
        for target in re.findall(r'role="tab"[^>]*aria-controls="([^"]+)"', page):
            assert target in ids, (name, target)
            found += 1
    assert found == 3, "the authored tab set is the only one, and every tab was checked"
    overview = _every_page()["overview"]
    ids = id_ancestors(overview)
    assert "wave-panel-1" in ids and '<div class="tabs" data-tabs>' not in overview
    # a link to a wave (overview.html#wave-panel-<k>) names an element that exists
    links = re.findall(r'href="overview\.html#(wave-panel-[^"]+)"', overview)
    assert links
    for href in links:
        assert href in ids, href


def _tree(html_text: str) -> list[Any]:
    """*html_text* as nested `[tag, attrs, children]`, text dropped: what the node DOM below
    is built from, so the script runs over the fixture's own markup."""
    from html.parser import HTMLParser

    root: list[Any] = ["body", {}, []]
    stack = [root]

    class P(HTMLParser):
        def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
            node: list[Any] = [tag, {k: v or "" for k, v in attrs}, []]
            stack[-1][2].append(node)
            stack.append(node)

        def handle_endtag(self, tag: str) -> None:
            while len(stack) > 1 and stack.pop()[0] != tag:
                pass

    P().feed(html_text)
    return root


# A small DOM for `TABS_SCRIPT`: elements with attributes, `hidden`, class lists, focus and
# listeners, selectors of the forms the script uses (`[attr]`, `[attr="v"]`), a document, a
# window and a location. `load(hash)` runs the script once, as a page load does.
TABS_HARNESS = """
const vm = require("vm");
const assert = require("assert");
const SCRIPT = %s;
const TREE = %s;
let focused = null;
class El {
  constructor(tag, attrs, kids) {
    this.tagName = tag.toUpperCase(); this.attrs = Object.assign({}, attrs);
    this.id = this.attrs.id || ""; this.hidden = "hidden" in this.attrs;
    this.children = []; this.parentElement = null; this.on = {};
    const cls = new Set((this.attrs.class || "").split(" ").filter(Boolean));
    this.classList = { add: (c) => cls.add(c), contains: (c) => cls.has(c) };
    kids.forEach((k) => { const e = new El(k[0], k[1], k[2]); e.parentElement = this;
      this.children.push(e); });
  }
  getAttribute(n) { return n in this.attrs ? this.attrs[n] : null; }
  setAttribute(n, v) { this.attrs[n] = String(v); }
  addEventListener(t, f) { (this.on[t] = this.on[t] || []).push(f); }
  fire(t, e) { (this.on[t] || []).forEach((f) => f(e)); return e; }
  focus() { focused = this; }
  all() { return this.children.reduce((acc, c) => acc.concat([c], c.all()), []); }
  matches(sel) {
    const m = /^\\[([\\w-]+)(?:="([^"]*)")?\\]$/.exec(sel);
    return !!m && m[1] in this.attrs && (m[2] === undefined || this.attrs[m[1]] === m[2]);
  }
  querySelectorAll(sel) { return this.all().filter((e) => e.matches(sel)); }
  querySelector(sel) { return this.querySelectorAll(sel)[0] || null; }
  contains(x) { for (let n = x; n; n = n.parentElement) { if (n === this) { return true; } }
    return false; }
  closest() { return null; }
}
function load(hash) {
  const body = new El(TREE[0], TREE[1], TREE[2]);
  const on = { click: [], hashchange: [] };
  const location = { hash: hash || "", pathname: "/architecture.html" };
  const document = {
    querySelectorAll: (s) => body.querySelectorAll(s),
    getElementById: (id) => body.all().find((e) => e.id === id) || null,
    addEventListener: (t, f) => on[t].push(f),
  };
  vm.runInNewContext(SCRIPT, { document: document, location: location, Array: Array,
    decodeURIComponent: decodeURIComponent,
    window: { addEventListener: (t, f) => on[t].push(f) } });
  const get = (id) => document.getElementById(id);
  return {
    get: get,
    selected: () => ["a", "b", "c"].filter((k) =>
      get("pipe-tab-" + k).getAttribute("aria-selected") === "true"),
    shown: () => ["a", "b", "c"].filter((k) => !get("pipe-panel-" + k).hidden),
    order: () => ["a", "b", "c"].map((k) => get("pipe-tab-" + k).getAttribute("tabindex")),
    key: (k, name) => get("pipe-tab-" + k).fire("keydown",
      { key: name, prevented: false, preventDefault() { this.prevented = true; } }),
    go: (h) => { location.hash = h; on.hashchange.forEach((f) => f()); },
  };
}
"""


def _tabs_node(scenario: str) -> None:
    import json
    import os
    import shutil
    import subprocess

    if shutil.which("node") is None and not os.environ.get("CI"):
        pytest.skip("node is not installed (CI always runs it: a missing node there fails)")
    tree = json.dumps(_tree(TAB_FRAGMENT))
    program = TABS_HARNESS % (json.dumps(TABS_SCRIPT), tree) + scenario
    done = subprocess.run(
        ["node", "-e", program], capture_output=True, text=True, timeout=30, check=False
    )
    assert done.returncode == 0, done.stderr


def test_the_tab_script_shows_the_row_and_only_the_selected_panel() -> None:
    """With the script the tab row shows, the set is marked live (`js`: its CSS then hides each
    panel's own heading visually), only the selected panel shows, and only its tab is in the
    tab order. With no script the markup shows every panel and hides the row."""
    _tabs_node("""
const p = load("");
assert.strictEqual(p.get("pipe-tab-a").parentElement.hidden, false);
assert.ok(p.get("pipe-panel-a").parentElement.classList.contains("js"));
assert.deepStrictEqual(p.selected(), ["b"]);
assert.deepStrictEqual(p.shown(), ["b"]);
assert.deepStrictEqual(p.order(), ["-1", "0", "-1"]);
""")


def test_the_tab_script_moves_with_the_arrows_home_and_end_and_a_click() -> None:
    _tabs_node("""
const p = load("");
let e = p.key("b", "ArrowRight");
assert.ok(e.prevented);
assert.deepStrictEqual([p.selected(), p.shown()], [["c"], ["c"]]);
assert.strictEqual(focused, p.get("pipe-tab-c"));
p.key("c", "ArrowRight");  // wraps to the first
assert.deepStrictEqual(p.selected(), ["a"]);
p.key("a", "ArrowLeft");   // wraps to the last
assert.deepStrictEqual(p.selected(), ["c"]);
p.key("c", "Home");
assert.deepStrictEqual([p.selected(), p.shown()], [["a"], ["a"]]);
p.key("a", "End");
assert.deepStrictEqual([p.selected(), p.order()], [["c"], ["-1", "-1", "0"]]);
e = p.key("c", "x");       // any other key does nothing
assert.ok(!e.prevented);
assert.deepStrictEqual(p.selected(), ["c"]);
p.get("pipe-tab-b").fire("click", {});
assert.deepStrictEqual([p.selected(), p.shown()], [["b"], ["b"]]);
""")


def test_a_hash_naming_a_panel_or_an_element_in_one_selects_its_tab() -> None:
    _tabs_node("""
let p = load("#inner-c");
assert.deepStrictEqual([p.selected(), p.shown()], [["c"], ["c"]]);
p.go("#pipe-panel-a");
assert.deepStrictEqual([p.selected(), p.shown()], [["a"], ["a"]]);
p.go("#nothing-here");     // a hash naming nothing changes nothing
assert.deepStrictEqual(p.selected(), ["a"]);
""")


def test_the_fold_targets_a_hash_can_reach_sit_inside_their_details() -> None:
    from tests.unit.triage_board_fixtures import id_ancestors

    page = _every_page()["overview"]
    ids = id_ancestors(page)
    folds = [i for i, chain in ids.items() if i in {
        "since-last-report", "needs-you-now", "next-up", "waves", "other-waves", "batches"
    }]  # fmt: skip
    assert len(folds) == 6
    for card in re.findall(r'<details class="batch"[^>]*\bid="(batch-[^"]+)"', page):
        assert ("details", "batches") in ids[card], card  # a card link opens All batches
    blocks = re.findall(r'<div class="wave" id="(wave-panel-[^"]+)"', page)
    assert blocks
    for block in blocks:  # a wave link opens the wave section that holds it (R15)
        assert {("details", "waves"), ("details", "other-waves")} & set(ids[block]), block
    issues = id_ancestors(render_issues(*busy(), rendered_at=AT))
    for row in [i for i in issues if i.startswith("backlog-tier-")]:
        assert ("details", "backlog-by-tier") in issues[row], row


# --------------------------------------------------------------------- the Linker


def _linked() -> tuple[Facts, Linker]:
    f = facts([issue(12), issue(13), issue(14)])
    return f, Linker.from_facts(f)


def test_a_known_key_links_to_its_own_url() -> None:
    f, linker = _linked()
    out = inline("see example-org/widgets#12", linker)
    assert (
        '<a href="https://github.com/example-org/widgets/issues/12" rel="noopener noreferrer">'
        "example-org/widgets#12</a>" in out
    )


def test_qualified_and_bare_references_link_in_a_single_repo_scope() -> None:
    _, linker = _linked()
    out = inline("see example-org/widgets#12 and #13", linker)
    assert out.count("<a ") == 2
    assert 'href="https://github.com/example-org/widgets/issues/13"' in out


def test_only_qualified_references_link_in_an_org_scope() -> None:
    f = facts([issue(12), issue(13)], kind="org", repos=["example-org/widgets"])
    out = inline("see example-org/widgets#12 and #13", Linker.from_facts(f))
    assert out.count("<a ") == 1
    assert "#13" in out and 'issues/13"' not in out


def test_an_unknown_number_links_to_issues_on_github_and_stays_text_elsewhere() -> None:
    _, linker = _linked()
    assert 'href="https://github.com/example-org/widgets/issues/99"' in inline("#99", linker)
    gl = Linker(
        {"corp/app#1": "https://git.example.com/corp/app/-/issues/1"},
        {"corp/app": "https://git.example.com/corp/app"},
        None,
    )
    out = inline("corp/app#1 and corp/app#2", gl)
    assert (
        out.count("<a ") == 1
        and "corp/app#2" in out
        and 'href="https://git.example.com/corp/app/-/issues/1"' in out
    )


def test_text_in_backticks_is_never_linked() -> None:
    _, linker = _linked()
    out = inline("`#12` and **`#13`** and **#14**", linker)
    assert "<code>#12</code>" in out and "<code>#13</code>" in out
    assert out.count("<a ") == 1  # only the bold #14, outside code
    assert "<strong><a " in out


def test_prose_cannot_make_an_href_or_inject_markup() -> None:
    _, linker = _linked()
    out = inline('<script>x</script> "#12" a/b#1"onmouseover="x', linker)
    assert "<script>" not in out and "&lt;script&gt;" in out
    assert out.count("<a ") == 1  # `#12` only; a/b is unknown and not github-based
    for href in re.findall(r'href="([^"]*)"', out):
        assert href == "https://github.com/example-org/widgets/issues/12"
    assert 'onmouseover="x' not in out.replace("&quot;onmouseover=&quot;x", "")


def test_an_entity_and_a_word_inside_text_are_not_references() -> None:
    _, linker = _linked()
    assert "<a " not in inline("it's fine, abc#12 and 5#12 and ##12", linker)
    assert "<a " not in inline("a path foo/bar/baz#12", linker)


def test_without_a_linker_nothing_links() -> None:
    assert "<a " not in inline("example-org/widgets#12 and #13")


def test_a_non_https_url_is_never_kept() -> None:
    f = facts([issue(1, url="javascript:alert(1)")])
    linker = Linker.from_facts(f)
    assert "<a " not in inline("example-org/widgets#1", linker)


def test_wave_and_batch_targets() -> None:
    assert wave_href("2", False) == "overview.html#wave-panel-2"
    assert wave_href("2", True) == "history.html#history-wave-panel-2"
    assert batch_href("a-b") == "overview.html#batch-a-b"
    assert batch_href("a b") == "overview.html#batch-a%20b"


def test_the_linker_is_built_from_every_item_the_inputs_hold() -> None:
    f, jd = busy()
    linker = Linker.from_facts(f)
    assert linker.single == "example-org/widgets"
    assert (
        linker.href("example-org/widgets", 11) == "https://github.com/example-org/widgets/pull/11"
    )
    assert (
        linker.href("Example-Org/Widgets", 3) == "https://github.com/example-org/widgets/issues/3"
    )
    assert jd.batches


def test_the_linker_is_built_from_the_issues_and_prs_origins_facts_hold() -> None:
    from fr.triage.origins import ClosingPr, MergedPr, OriginIssue, OriginsFacts

    issue = OriginIssue(
        key="widgets#1", repo="example-org/widgets", number=1, title="t",
        url="https://github.com/example-org/widgets/issues/1", created_at="2026-09-01T00:00:00Z",
        state="closed",
        closing_prs=[ClosingPr(repo="example-org/widgets", number=7, title="c",
                               url="https://github.com/example-org/widgets/pull/7")],
    )  # fmt: skip
    bad = OriginIssue(
        key="other#2", repo="x/other", number=2, title="t", url="http://insecure.test/other/2",
        created_at="2026-09-01T00:00:00Z", state="open",
    )  # fmt: skip
    pr = MergedPr(repo="example-org/widgets", number=9, title="p",
                  url="https://git.example.test/example-org/widgets/pull/9",
                  merged_at="2026-09-02T00:00:00Z")  # fmt: skip
    facts = OriginsFacts(
        scope="example-org/widgets", since="2026-09-01", collected_at="2026-09-03T00:00:00Z",
        issues=[issue, bad], prs=[pr],
    )  # fmt: skip
    linker = Linker.from_origins(facts)
    assert linker.single == "example-org/widgets"
    assert linker.href("example-org/widgets", 7) == "https://github.com/example-org/widgets/pull/7"
    assert (
        linker.href("example-org/widgets", 9)
        == "https://git.example.test/example-org/widgets/pull/9"
    )
    assert (
        linker.href("example-org/widgets", 50) == "https://github.com/example-org/widgets/issues/50"
    )
    assert linker.href("x/other", 2) is None  # an http url is never kept
    # a group or an org scope is not a single repo
    group = facts.model_copy(update={"scope": "a/b,c/d"})
    assert Linker.from_origins(group).single is None
    assert Linker.from_origins(facts.model_copy(update={"scope": "example-org"})).single is None


# ------------------------------------------------ issue keys in lists link (review p2-r1)


def test_a_known_key_renders_as_a_link_and_an_unknown_one_as_text() -> None:
    _, linker = _linked()
    assert linker.key_link("widgets#12") == (
        '<a href="https://github.com/example-org/widgets/issues/12" '
        'rel="noopener noreferrer">widgets#12</a>'
    )
    assert linker.key_link("widgets#99") == "widgets#99"
    assert linker.key_links(["widgets#12", "widgets#99"]).count("<a ") == 1
    assert linker.key_links([]) == ""


def test_a_key_link_never_takes_a_non_https_url_and_escapes_the_text() -> None:
    f = facts([issue(1, url="javascript:alert(1)")])
    linker = Linker.from_facts(f)
    assert linker.key_link("widgets#1") == "widgets#1"
    assert "&lt;b&gt;" in linker.key_link("<b>")


def test_the_lists_that_name_issues_link_them() -> None:
    f, jd = busy()
    waves = render_overview(f, jd, rendered_at=AT)
    href = 'href="https://github.com/example-org/widgets/issues/6"'
    row = re.search(r'<tr data-batch="d-blocked".*?</tr>', waves, re.S)
    assert row and href in row.group(0)  # the wave table's Issues column
    card = re.search(r'<details class="batch" data-batch="e-next".*?</details>', waves, re.S)
    assert card and 'issues/13"' in card.group(0)  # the batch card's members
    issues = render_issues(f, jd, rendered_at=AT)
    feature = re.search(r'<tr data-feature="First feature".*?</tr>', issues, re.S)
    assert feature and ">widgets#11</a>" in feature.group(0)  # the feature's ids


def test_a_pattern_lists_its_issues_as_links() -> None:
    f = facts([issue(1), issue(2)])
    jd = judgements(
        {"widgets#1": j(), "widgets#2": j()},
        patterns=[{"title": "P", "ids": ["widgets#1", "widgets#2"], "body": "b"}],
    )
    page = render_issues(f, jd, rendered_at=AT)
    pat = re.search(r"<article><h3>P</h3>.*?</article>", page, re.S)
    assert pat and pat.group(0).count('<a href="https://github.com/') == 2


def test_the_history_wave_table_links_its_issues_too() -> None:
    from tests.unit.test_triage_history import _finished, _page

    page = _page(*_finished())
    sect = page[page.index('id="finished-waves"') :]
    assert 'href="https://github.com/example-org/widgets/issues/1"' in sect


# ------------------------------------------- Depends on links to the cards (review p2-r2)


def test_a_wave_tables_depends_on_links_each_batch_to_its_card() -> None:
    f, jd = busy()
    page = render_overview(f, jd, rendered_at=AT)
    row = re.search(r'<tr data-batch="d-blocked".*?</tr>', page, re.S)
    assert row
    cell = re.search(r'data-label="Depends on">(.*?)</td>', row.group(0), re.S)
    assert cell and cell.group(1) == '<a href="overview.html#batch-z-cancelled">z-cancelled</a>'
    none = re.search(r'<tr data-batch="e-next".*?</tr>', page, re.S)
    assert none and 'data-label="Depends on">-</td>' in none.group(0)


def test_an_escaped_literal_entity_is_not_a_reference() -> None:
    _, linker = _linked()
    out = inline("a literal &#12; and &#x27; text", linker)
    assert "<a " not in out
    assert "&amp;#12;" in out
    # the reference next to it still links
    assert inline("&#12; but #12", linker).count("<a ") == 1

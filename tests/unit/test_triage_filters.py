"""The one filter bar of Issues, Overview and Origins (spec 2026-12-batch-triage-interactions
R13-R19, R21): what the pages write, and `FILTER_SCRIPT` under node after `ADDRESS_SCRIPT`, on
a page read from the bar's own markup."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from fr.triage.filters import (
    FILTER_CSS,
    FILTER_SCRIPT,
    NOT_SET,
    Dimension,
    View,
    filter_bar,
    held,
    item_attrs,
    value_id,
)
from fr.triage.inspector import ADDRESS_SCRIPT, INSPECT_SCRIPT
from fr.triage.render import MERGE_ORDER_SCRIPT

from tests.unit.node_dom import DOM, needs_node, run_node

DIMS = (
    Dimension(
        "stage", "Stage",
        (("backlog", "backlog"), ("in-progress", "in-progress"), ("merged", "merged"),
         ("closed", "closed")),
    ),
    Dimension("size", "Size", (("XS", "XS"), ("S", "S"), ("M", "M"), NOT_SET)),
    Dimension("theme", "Theme", (("ui", "the <ui>"), NOT_SET)),
    Dimension("ci", "CI", (("pass", "passing"), ("fail", "failing"))),
)  # fmt: skip
VIEWS = (View("Done", (("stage", ("merged", "closed")),)), View("Red CI", (("ci", ("fail",)),)))
SORTS = (("priority", "priority"), ("cheap", "cheapest first"), ("oldest", "oldest"),
         ("number", "number"))  # fmt: skip


def _row(id_: str, n: int, order: int, filed: str, cxrank: int, title: str, values: dict) -> str:
    key = f"o/r#{n}"
    return (
        f'<details class="row" id="{id_}" data-inspect="{key}" data-order="{order}" '
        f'data-num="{n}" data-filed="{filed}" data-cxrank="{cxrank}" '
        f"{item_attrs(key, f'{key} {title}', values)}><summary>"
        f'<a class="num" href="https://forge/{n}" data-inspect="{key}">#{n}</a>'
        f'<span class="title">{title}</span></summary>'
        f'<div class="detail record"><p>{title}</p></div></details>'
    )


ISSUE_2 = {"stage": ["in-progress"], "size": ["S"], "theme": ["not-set"]}
ROWS = (
    _row("row-1", 1, 3, "2026-01-03", 0, "alpha", {"stage": ["backlog"], "size": ["XS"],
                                                    "theme": ["ui"]}),
    _row("row-2", 2, 1, "2026-01-01", 1, "beta", ISSUE_2),
    _row("row-3", 3, 2, "2026-01-02", 3, "gamma", {"stage": ["merged"], "size": ["M"],
                                                    "theme": ["ui"]}),
    _row("pr-4", 4, 4, "", 0, "delta pull request", {"ci": ["fail"]}),
)  # fmt: skip
LISTS = (
    '<section id="list"><div class="rows" data-f-sort>' + "".join(ROWS) + "</div>"
    '<p class="empty" id="list-empty" data-f-empty hidden>No row matches.</p></section>'
    f'<section id="cards"><div id="card-2" {item_attrs("o/r#2", "o/r#2 beta", ISSUE_2)}>beta'
    '</div><p id="cards-empty" data-f-empty hidden>No card matches.</p></section>'
    '<h2 id="elsewhere">Elsewhere</h2>'
)
PAGE = filter_bar(DIMS, body=LISTS, noun="items", sorts=SORTS, views=VIEWS) + LISTS


# ---------------------------------------------------------------- what the pages write


def test_the_bar_knows_every_value_marks_the_held_ones_and_is_hidden_until_its_script_runs() -> (
    None
):
    bar = filter_bar(DIMS, body=LISTS, noun="items", sorts=SORTS, views=VIEWS)
    assert re.match(r'<div class="fbar"[^>]* hidden>', bar)
    held_values = re.findall(r'<li data-value="([^"]+)" data-held>', bar)
    assert held_values == ["backlog", "in-progress", "merged", "XS", "S", "M", "ui", "not-set",
                           "fail"]  # fmt: skip
    assert '<li data-value="closed">closed</li>' in bar, "a value no item holds is known"
    assert "the &lt;ui&gt;" in bar and "the <ui>" not in bar, "names are text"
    assert '<li data-view data-f-stage="merged closed">Done</li>' in bar
    assert [o for o in re.findall(r'<option value="([^"]+)"', bar)] == [s for s, _ in SORTS]
    assert filter_bar(DIMS, body="<p>no item</p>", noun="items") == "", "no item, no bar"
    assert held(LISTS)["ci"] == {"fail"}


def test_an_item_carries_its_identity_its_search_and_only_the_values_it_has() -> None:
    attrs = item_attrs('o/r#9 "x"', "O/R#9 Title <b>", {"stage": ["backlog"], "ci": []})
    assert attrs == (
        'data-item="o/r#9 &quot;x&quot;" data-search="o/r#9 title &lt;b&gt;" data-f-stage="backlog"'
    )


def _rows(page: str, cls: str = "row") -> dict[str, str]:
    return {
        m.group(1): m.group(0)
        for m in re.finditer(rf'<details class="{cls}"[^>]*data-item="([^"]+)"[^>]*>', page)
    }


def test_issues_rows_carry_the_issue_values_and_pull_request_rows_only_theirs() -> None:
    from fr.triage.model import issue_key
    from fr.triage.render import render_issues

    from tests.unit.triage_board_fixtures import busy

    f, jd = busy()
    rows = _rows(render_issues(f, jd))
    prs = {issue_key(p.repo, p.number) for p in f.prs}
    assert prs and set(rows) >= prs
    assert set(rows) == prs | {i.key for i in f.issues}, "every issue once, as a row"
    for key, row in rows.items():
        names = set(re.findall(r"data-f-([a-z]+)=", row))
        if key in prs:
            assert names == {"ci", "conflicts"}, key
        else:
            assert names == {"state", "stage", "tier", "size", "severity", "theme", "kind",
                             "parked", "duplicates", "debt", "verified"}, key  # fmt: skip
        assert 'data-search="' in row
    unranked = [r for r in rows.values() if 'data-f-tier="unranked"' in r]
    assert unranked
    for row in unranked:
        for dim in ("size", "severity", "theme", "kind"):
            assert f'data-f-{dim}="not-set"' in row
        assert 'data-f-verified="no"' in row


def test_the_built_in_views_of_each_side_select_what_their_names_say() -> None:
    """Spec 2027-01-batch-issue-filters R14: the issues' side and the pull requests' each have
    their own, each selecting nothing else."""
    from fr.triage.render import render_issues

    from tests.unit.triage_board_fixtures import busy

    page = render_issues(*busy())
    issues, prs = page.split('aria-label="Filter the pull requests"', 1)
    assert re.findall(r"<li data-view ([^>]*)>([^<]*)</li>", issues) == [
        ('data-f-state="not-done"', "Not done"),
        ('data-f-state="awaiting-live"', "Awaiting live"),
        ('data-f-parked="reason no-reason"', "Parked"),
        ('data-f-duplicates="judged"', "Duplicates"),
        ('data-f-debt="owed report"', "Debt"),
        ('data-f-state="done"', "Done"),
        ('data-f-stage="pr-ready pr-draft in-progress"', "In flight"),
        ('data-f-stage="blocked backlog"', "Untouched"),
        ('data-f-verified="yes"', "Verified"),
        ('data-f-size="XS S"', "XS and S"),
    ]
    assert re.findall(r"<li data-view ([^>]*)>([^<]*)</li>", prs) == [
        ('data-f-ci="fail"', "Red CI"),
        ('data-f-conflicts="yes"', "Conflicts"),
    ]


def test_the_bar_offers_every_size_severity_and_kind_the_model_knows() -> None:
    from typing import get_args

    from fr.triage.model import Cx, Kind, Severity
    from fr.triage.render import render_issues, render_overview

    from tests.unit.triage_board_fixtures import busy

    def values(page: str, dim: str) -> list[tuple[str, str]]:
        listed = page.split(f'<li data-dim="{dim}"', 1)[1].split("</ul>", 1)[0]
        return re.findall(r'<li data-value="([^"]+)"[^>]*>([^<]*)</li>', listed)

    issues, overview = render_issues(*busy()), render_overview(*busy())
    sizes = [(s, s) for s in get_args(Cx) if s != "-"]
    assert values(issues, "size") == [*sizes, NOT_SET], "smallest first"
    severities = [(s, s) for s in reversed(get_args(Severity))]
    assert values(issues, "severity") == [*severities, NOT_SET], "highest first"
    kinds = [(k, k) for k in get_args(Kind)]
    assert values(overview, "kind") == [*kinds, ("unkinded", "no kind")]


def test_the_bar_stands_before_the_first_section_it_acts_on_outside_every_fold() -> None:
    """On Issues, each side's bar stands directly before the section it filters, wherever the
    manifest puts it (spec 2027-01-batch-issue-filters R1)."""
    from fr.triage.fragments import Entry, Resolved
    from fr.triage.render import render_issues, render_overview

    from tests.unit.triage_board_fixtures import busy

    for order in (("backlog", "prs"), ("prs", "backlog")):
        issues = render_issues(*busy(), resolved=Resolved(order=[Entry(n) for n in order]))
        assert issues.count('<div class="fbar"') == 2
        for side, section in (("issues", "backlog-by-tier"), ("prs", "prs")):
            at = issues.index(f'<div data-side="{side}"><details id="{section}"')
            bar_at = issues.rindex('<div class="fbar"', 0, at)
            assert f'data-side="{side}"' in issues[bar_at : issues.index(">", bar_at)]
            assert issues.index('<div data-side="', bar_at) == at, "directly before it"
            before = issues[:bar_at]
            assert before.count("<details") == before.count("</details>"), "outside every fold"
        assert issues.index('<div class="fsides"') < issues.index('<div class="fbar"')
    overview = render_overview(*busy())
    assert overview.index('<div class="fbar"') < overview.index('<details id="waves"')
    none = render_issues(*busy(), resolved=Resolved(order=[Entry("since"), Entry("patterns")]))
    assert 'class="fbar"' not in none and FILTER_SCRIPT not in none, "nothing to act on"


def test_overview_batches_are_items_of_kind_and_stage_and_the_kind_counts_are_text() -> None:
    from fr.triage.render import render_overview

    from tests.unit.triage_board_fixtures import busy

    page = render_overview(*busy())
    cards = _rows(page, "batch")
    assert cards
    for card in cards.values():
        assert re.search(r'data-f-kind="[a-z ]+"', card) and 'data-f-stage="' in card
    wave_rows = re.findall(r'<tr data-batch="([^"]+)" data-item="([^"]+)"', page)
    assert wave_rows and all(b == i for b, i in wave_rows)
    assert re.search(
        r'<p class="tier-desc kind-counts">Open issues by kind: <span data-kind=', page
    )
    for gone in ("closing-order", "stage-filter", "kinds-empty", "filter-empty"):
        assert gone not in page, gone


def test_the_four_older_filters_are_gone_from_the_code_and_the_pages() -> None:
    from fr.triage import origins, render

    for name in ("SCRIPT", "FILTER_BAR", "STAGE_FILTER_SCRIPT", "KIND_FILTER_SCRIPT", "ISSUES_CSS"):
        assert not hasattr(render, name), name
    assert not hasattr(origins, "STATE_FILTER_SCRIPT")
    from tests.unit.test_triage_shell import six

    for key, page in six().items():
        assert "fr-triage:view" not in page and 'data-filter="' not in page, key


# ---------------------------------------------------------------- the script, under node

HARNESS = """
const SCRIPT = %s;
const PAGE = %s;
function memory(seed) {
  const data = Object.assign({}, seed || {});
  return { data: data, getItem: (k) => (k in data ? data[k] : null),
           setItem: (k, v) => { data[k] = String(v); } };
}
function broken() {
  return { getItem() { throw new Error("denied"); }, setItem() { throw new Error("denied"); } };
}
function load(opts) {
  opts = opts || {};
  const main = new El("main", {}, fromHtml(opts.html || PAGE));
  const body = new El("body", { "data-scope": opts.scope || "o/r",
    "data-page": opts.page || "issues" }, [main].concat(opts.after || []));
  const p = openPage(body, opts.script || SCRIPT, Object.assign({ storage: memory() }, opts));
  // The bar the helpers act on: the first, or the one of the side `p.on` names.
  p.bar = body.querySelector("div.fbar");
  p.on = (side) => {
    p.bar = body.querySelectorAll("div.fbar").find((b) => b.getAttribute("data-side") === side);
    return p;
  };
  p.storage = p.context.localStorage;
  p.shown = () => body.querySelectorAll("[data-item]").filter((n) => !n.hidden).map((n) => n.id)
    .sort();
  p.count = () => p.bar.querySelector("span.fbar-count").textContent;
  p.note = () => {
    const n = p.bar.querySelector("p.fbar-note");
    return n.hidden ? "" : n.textContent;
  };
  p.chips = () => p.bar.querySelectorAll("button.fbar-chip-edit").map((b) => b.textContent);
  p.menu = () => {
    const all = body.querySelectorAll("div.fbar-menu");
    return all.find((m) => !m.hidden) || all[0];
  };
  p.entries = () => p.menu().hidden ? [] : p.menu().querySelectorAll("button")
    .map((b) => b.textContent);
  p.pick = (text) => {
    const b = p.menu().querySelectorAll("button").find((x) => x.textContent === text);
    assert.ok(b && !p.menu().hidden, "no menu item " + text + " in " + p.entries());
    p.click(b);
    return b;
  };
  p.esc = () => p.key(p.document.activeElement || body, "Escape");
  p.add = (dim, values) => {
    p.click(p.bar.querySelector("button.fbar-add"));
    p.pick(dim);
    values.forEach(p.pick);
    p.esc();
  };
  p.edit = (dim) => p.click(p.bar.querySelectorAll("button.fbar-chip-edit")
    .find((b) => b.textContent.indexOf(dim + ":") === 0));
  p.remove = (dim) => p.click(p.bar.querySelectorAll("button.fbar-chip-x")
    .find((b) => b.getAttribute("aria-label") === "Remove the filter " + dim));
  p.search = (text) => {
    const q = p.bar.querySelector("input.fbar-q");
    q.value = text;
    q.fire("input", { target: q });
    p.settle();
  };
  p.sortBy = (v) => {
    const s = p.bar.querySelector("select.fbar-sort");
    s.value = v;
    s.fire("change", { target: s });
  };
  p.groupBy = (v) => {
    const s = p.bar.querySelector("select.fbar-grouper");
    s.value = v;
    s.fire("change", { target: s });
  };
  p.order = () => body.querySelector("div.rows").children.map((n) => n.id);
  p.clear = () => p.click(p.bar.querySelector("button.fbar-clear"));
  p.views = () => p.click(p.bar.querySelector("button.fbar-views"));
  p.save = (name) => {
    p.views();
    p.menu().querySelector("input").value = name;
    p.pick("Save the current view");
  };
  p.kept = (key) => {
    const v = p.storage && p.storage.data ? p.storage.data[key || "fr-triage:o/r:issues:filters"]
      : undefined;
    return v === undefined ? null : JSON.parse(v);
  };
  return p;
}
const same = (a, b, why) => (why === undefined
  ? assert.strictEqual(JSON.stringify(a), JSON.stringify(b))
  : assert.strictEqual(JSON.stringify(a), JSON.stringify(b), why));
const ALL = ["card-2", "pr-4", "row-1", "row-2", "row-3"];
"""


def _node(scenario: str, script: str = ADDRESS_SCRIPT + FILTER_SCRIPT) -> None:
    run_node(DOM + HARNESS % (json.dumps(script), json.dumps(PAGE)) + scenario)


@needs_node
def test_values_of_a_filter_are_alternatives_and_filters_all_apply() -> None:
    _node("""
const p = load();
assert.ok(!p.bar.hidden, "the script shows the bar");
same(p.shown(), ALL);
assert.strictEqual(p.count(), "4 of 4 items", "each item once, the card and its row one");
p.add("Stage", ["backlog", "merged"]);
same(p.shown(), ["row-1", "row-3"], "any of the values");
same(p.chips(), ["Stage: backlog, merged"]);
p.add("Theme", ["the <ui>"]);
same(p.shown(), ["row-1", "row-3"]);
p.edit("Stage");
p.pick("backlog");
p.esc();
same(p.shown(), ["row-3"], "all of the filters");
same(p.chips(), ["Stage: merged", "Theme: the <ui>"]);
p.remove("Stage");
p.add("Stage", ["in-progress"]);
same(p.shown(), [], "no item is both");
assert.strictEqual(p.count(), "Nothing matches: 0 of 4 items");
assert.ok(!p.get("list-empty").hidden && !p.get("cards-empty").hidden, "the page says so");
p.clear();
p.add("CI", ["failing"]);
same(p.shown(), ["pr-4"], "an item with no value for a filter never matches it");
assert.ok(!p.get("cards-empty").hidden && p.get("list-empty").hidden);
assert.strictEqual(p.count(), "1 of 4 items");
""")


@needs_node
def test_the_search_goes_with_the_filters_and_the_four_orders_sort_the_lists() -> None:
    _node("""
const p = load();
p.search("BETA");
same(p.shown(), ["card-2", "row-2"]);
assert.strictEqual(p.count(), "1 of 4 items");
p.add("Stage", ["backlog"]);
same(p.shown(), [], "the search and the filters both apply");
p.clear();
same(p.shown(), ALL, "Clear removes the filters and the search");
assert.strictEqual(p.bar.querySelector("input.fbar-q").value, "");
same(p.order(), ["row-2", "row-3", "row-1", "pr-4"], "priority on load");
p.sortBy("cheap");
same(p.order(), ["row-1", "pr-4", "row-2", "row-3"]);
p.sortBy("oldest");
same(p.order(), ["pr-4", "row-2", "row-3", "row-1"]);
p.sortBy("number");
same(p.order(), ["row-1", "row-2", "row-3", "pr-4"]);
""")


@needs_node
def test_a_menu_lists_the_held_values_and_esc_closes_it_before_anything_else() -> None:
    _node("""
const p = load();
p.click(p.bar.querySelector("button.fbar-add"));
same(p.entries(), ["Stage", "Size", "Theme", "CI"]);
p.pick("Stage");
same(p.entries(), ["backlog", "in-progress", "merged"], "only what the page holds");
same(p.chips(), ["Stage: choose"], "a new chip filters nothing yet");
same(p.shown(), ALL);
const e = p.esc();
assert.ok(e.defaultPrevented && p.menu().hidden, "Esc closes the menu");
same(p.chips(), [], "a filter left with no value goes");
p.add("Stage", ["merged"]);
p.click(p.bar.querySelector("button.fbar-add"));
same(p.entries(), ["Size", "Theme", "CI"], "a filter in use is not offered again");
p.click(p.get("elsewhere"));
assert.ok(p.menu().hidden, "a click elsewhere closes it");
""")


@needs_node
def test_overview_merge_order_follows_the_cards_and_origins_counts_its_groups() -> None:
    _node(
        """
const order = '<ol class="merge-order"><li data-batch="b1">one</li><li data-batch="b2">two</li>' +
  '</ol>';
const html = PAGE.replace('<h2 id="elsewhere">', '<div class="merge-plan" id="plan">' + order +
  '</div><details id="batch-b1" class="batch" data-item="b1" data-search="b1" ' +
  'data-f-stage="merged"></details><details id="batch-b2" class="batch" data-item="b2" ' +
  'data-search="b2" data-f-stage="backlog"></details><h2 id="elsewhere">');
const p = load({ html: html, script: SCRIPT });
const steps = () => p.document.querySelectorAll("ol.merge-order li").filter((l) => !l.hidden)
  .map((l) => l.getAttribute("data-batch"));
same(steps(), ["b1", "b2"]);
p.add("Stage", ["merged"]);
same(steps(), ["b1"]);
p.edit("Stage"); p.pick("merged"); p.pick("in-progress"); p.esc();
assert.ok(p.get("plan").hidden, "no step shows, the plan goes");
""",
        script=ADDRESS_SCRIPT + MERGE_ORDER_SCRIPT + FILTER_SCRIPT,
    )
    _node(
        """
const group = '<section id="issue-table"><details id="issue-group-a" class="fold"><summary>a ' +
  '<span class="count" data-f-count="items">2</span></summary><table><tbody>' +
  '<tr id="o1" data-item="o1" data-search="o1" data-f-stage="merged"></tr>' +
  '<tr id="o2" data-item="o2" data-search="o2" data-f-stage="backlog"></tr>' +
  '<tr class="none" id="none-a" data-f-empty hidden></tr></tbody></table></details></section>';
const o = load({ html: PAGE.replace('<h2 id="elsewhere">', group + '<h2 id="elsewhere">'),
  page: "origins" });
const count = () => o.get("issue-group-a").querySelector("summary .count");
const n = () => count().textContent;
assert.strictEqual(n(), "2", "the total alone while nothing filters");
o.add("Stage", ["merged"]);
assert.strictEqual(count().firstChild.textContent, "2 (1)", "total (matching)");
assert.strictEqual(count().querySelector("span.fbar-vh").textContent, "2 in all, 1 matching");
o.clear(); o.add("Stage", ["in-progress"]);
assert.strictEqual(count().firstChild.textContent, "2 (0)");
assert.ok(!o.get("none-a").hidden, "the group says so");
""",
        script=ADDRESS_SCRIPT + FILTER_SCRIPT,
    )


# ---------------------------------------------------------------- views, memory, the address


@needs_node
def test_views_are_saved_applied_replaced_and_deleted_and_the_built_in_ones_stay() -> None:
    _node("""
const p = load();
p.views();
same(p.entries(), ["Done", "Red CI", "Save the current view"], "no saved view yet");
assert.ok(p.menu().textContent.indexOf("No saved views.") >= 0);
p.esc();
p.add("Stage", ["backlog"]);
p.search("alp");
p.sortBy("number");
p.save("Mine <b>");
assert.ok(p.note().indexOf("Saved the view Mine <b>") === 0);
const kept = JSON.parse(p.storage.data["fr-triage:o/r:issues:views"]);
same(kept, [{ name: "Mine <b>", f: { stage: ["backlog"] }, q: "alp", sort: "number" }]);
p.views();
p.pick("Done");
same(p.chips(), ["Stage: merged, closed"], "a built-in view selects what its chip did");
same(p.shown(), ["row-3"]);
assert.strictEqual(p.bar.querySelector("input.fbar-q").value, "", "and replaces the search");
assert.strictEqual(p.bar.querySelector("select.fbar-sort").value, "priority", "and the sort");
p.views();
const labels = p.menu().querySelectorAll("button").map((b) => b.getAttribute("aria-label"));
assert.ok(labels.indexOf("Delete the view Done") < 0, "a built-in view cannot be deleted");
p.pick("Mine <b>");
same(p.chips(), ["Stage: backlog"]);
same(p.shown(), ["row-1"]);
assert.strictEqual(p.bar.querySelector("select.fbar-sort").value, "number");
p.add("Theme", ["the <ui>"]);
p.views();
p.pick("Replace");
same(JSON.parse(p.storage.data["fr-triage:o/r:issues:views"])[0].f,
  { stage: ["backlog"], theme: ["ui"] });
p.views();
p.pick("Delete");
same(JSON.parse(p.storage.data["fr-triage:o/r:issues:views"]), []);
p.views();
same(p.entries(), ["Done", "Red CI", "Save the current view"]);
""")


@needs_node
def test_filters_and_sort_come_back_the_search_does_not_and_scopes_and_pages_share_nothing() -> (
    None
):
    _node("""
const storage = memory();
const p = load({ storage: storage });
p.add("Stage", ["merged"]);
p.sortBy("oldest");
p.search("gam");
same(p.kept(), { f: { stage: ["merged"] }, sort: "oldest" }, "never the search");
const again = load({ storage: storage });
same(again.chips(), ["Stage: merged"]);
assert.strictEqual(again.bar.querySelector("select.fbar-sort").value, "oldest");
assert.strictEqual(again.bar.querySelector("input.fbar-q").value, "");
assert.strictEqual(again.location.hash, "", "what is remembered is not written to the address");
for (const other of [{ scope: "o/s" }, { page: "overview" }]) {
  const q = load(Object.assign({ storage: storage }, other));
  same(q.chips(), [], JSON.stringify(other));
}
""")


@needs_node
def test_an_address_with_filters_wins_and_is_remembered_once_the_reader_changes_something() -> None:
    _node("""
const storage = memory({ "fr-triage:o/r:issues:filters": JSON.stringify(
  { f: { stage: ["merged"] }, sort: "oldest" }) });
const p = load({ storage: storage, hash: "#stage=backlog&size=XS,S&q=al&sort=number" });
same(p.chips(), ["Stage: backlog", "Size: XS, S"]);
same(p.shown(), ["row-1"]);
same(p.kept(), { f: { stage: ["merged"] }, sort: "oldest" }, "what is remembered stays");
p.remove("Size");
same(p.kept(), { f: { stage: ["backlog"] }, sort: "number" });
assert.strictEqual(p.location.hash, "#stage=backlog&q=al&sort=number");
p.clear();
assert.strictEqual(p.location.hash, "#sort=number&filter=none", "none left: filter=none");
const back = load({ storage: memory({ "fr-triage:o/r:issues:filters": JSON.stringify(
  { f: { stage: ["merged"] }, sort: "oldest" }) }), hash: "#sort=number&filter=none" });
same(back.chips(), [], "filter=none wins over what is remembered");
assert.strictEqual(back.bar.querySelector("select.fbar-sort").value, "number");
""")


@needs_node
def test_names_and_values_the_page_lacks_are_left_out_and_named_and_stored_text_is_text() -> None:
    _node("""
const p = load({ hash: "#colour=red&stage=merged,shipped&sort=random" });
same(p.chips(), ["Stage: merged"]);
assert.strictEqual(p.note(),
  "Left out what this page does not have, from the address: colour, Stage shipped, sort random.");
p.add("Theme", ["the <ui>"]);
assert.strictEqual(p.note(), "", "a change of the reader's clears the note");
assert.strictEqual(p.location.hash, "#stage=merged&sort=priority&theme=ui",
  "the names the page lacks leave the address");
const odd = load({ storage: memory({
  "fr-triage:o/r:issues:filters": JSON.stringify({ f: { stage: ["<img src=x>", "backlog"],
    nope: ["1"] }, sort: 5 }),
  "fr-triage:o/r:issues:views": JSON.stringify([{ name: "<i>x</i>", f: { size: ["XXL"] } },
    { name: 7 }, "junk"]),
}) });
same(odd.chips(), ["Stage: backlog"]);
assert.ok(odd.note().indexOf("Stage <img src=x>") > 0 && odd.note().indexOf("nope") > 0);
odd.views();
same(odd.entries().slice(0, 3), ["Done", "Red CI", "<i>x</i>"], "a stored name is text");
assert.strictEqual(odd.menu().querySelectorAll("i").length, 0, "never markup");
odd.pick("<i>x</i>");
same(odd.chips(), []);
assert.ok(odd.note().indexOf("from the view <i>x</i>: Size XXL") > 0);
""")


@needs_node
def test_a_link_to_a_target_the_filters_hide_clears_them_first_and_stores_nothing() -> None:
    _node("""
const storage = memory();
const p = load({ storage: storage });
p.add("Stage", ["backlog"]);
const kept = p.kept();
p.go("#row-3");
same(p.shown(), ALL, "the filters and the search are cleared");
assert.ok(p.note().indexOf("cleared to show the link's target") >= 0);
same(p.kept(), kept, "what is remembered does not change");
assert.strictEqual(p.location.hash, "#row-3&sort=priority&filter=none", "the anchor stays");
p.add("Stage", ["merged"]);
p.go("#row-3");
same(p.chips(), ["Stage: merged"], "a target that shows clears nothing");
const visit = load({ storage: storage, hash: "#row-1" });
same(visit.shown(), ALL, "on a visit too, before the page scrolls");
""")


@needs_node
def test_back_after_a_filter_change_keeps_the_filter() -> None:
    _node(
        """
const p = load({ after: [] });
p.click(p.get("row-2").querySelector("a.num"));
assert.strictEqual(p.location.hash, "#inspect=o%2Fr%232");
p.add("Stage", ["merged"]);
assert.ok(p.get("row-2").hidden && p.get("row-2").classList.contains("inspected"),
  "the inspected issue a filter hides stays open and marked");
assert.strictEqual(p.document.querySelector("span.insp-pos").textContent, "not in the list");
p.back();
assert.ok(p.document.querySelector("aside.inspector").hidden, "Back closes the inspector");
same(p.chips(), ["Stage: merged"], "and keeps the filter");
assert.strictEqual(p.location.hash, "#stage=merged&sort=priority");
const q = load({ hash: "#inspect=o%2Fr%231&stage=merged" });
assert.ok(!q.document.querySelector("aside.inspector").hidden, "it opens under the filter");
same(q.chips(), ["Stage: merged"], "and the filters stay");
""",
        script=ADDRESS_SCRIPT + FILTER_SCRIPT + INSPECT_SCRIPT,
    )


@needs_node
def test_saving_a_view_where_storage_throws_says_why_and_the_bar_still_filters() -> None:
    _node("""
const p = load({ storage: broken() });
p.add("Stage", ["merged"]);
same(p.shown(), ["row-3"]);
p.views();
assert.ok(p.menu().textContent.indexOf("does not let the page keep views") >= 0);
p.esc();
p.save("x");
assert.strictEqual(p.note(),
  "Views cannot be saved: this browser does not let the page keep anything.");
""")


@pytest.mark.parametrize("text", ["</script>", "<img src=x onerror=1>"])
def test_no_page_text_reaches_the_script(text: str) -> None:
    bar = filter_bar(
        (Dimension("theme", text, ((text.replace(" ", "-"), text),)),),
        body=item_attrs(text, text, {"theme": [text.replace(" ", "-")]}).join(("<p ", ">")),
        noun=text,
    )
    assert text not in bar and text not in FILTER_SCRIPT


@needs_node
def test_the_bar_sets_its_height_at_once_on_load_and_when_a_note_shows() -> None:
    _node("""
const p = load();
const note = p.bar.querySelector("p.fbar-note");
p.bar.getBoundingClientRect = () => ({ top: 0, height: note.hidden ? 20 : 40 });
const local = () => p.document.documentElement.style.props["--local"];
same(local(), "20px", "on load, before the observer's turn, so the first scroll lands below");
p.add("Stage", ["backlog"]);
p.go("#row-3");
same(local(), "40px", "the line of the note the cleared filters bring counts before the scroll");
""")


@needs_node
def test_a_menu_closes_with_its_chip_on_scroll_and_on_tab_and_the_focus_is_never_lost() -> None:
    _node("""
const p = load();
const add = p.bar.querySelector("button.fbar-add");
p.add("Stage", ["backlog"]);
p.edit("Stage");
assert.ok(!p.menu().hidden);
p.remove("Stage");
assert.ok(p.menu().hidden, "removing the chip closes its menu");
p.click(add);
p.pick("Stage");
p.esc();
same(p.chips(), [], "a filter left with no value goes");
assert.strictEqual(p.document.activeElement, add, "and the focus goes to Add filter");
p.add("Stage", ["backlog"]);
p.edit("Stage");
p.pick("backlog");
p.esc();
same(p.chips(), [], "unticking the last value and Esc: the same");
assert.strictEqual(p.document.activeElement, add);
p.views();
p.scroll(235);
assert.ok(p.menu().hidden, "a page scroll closes the menu");
p.views();
p.document.dispatchEvent({ type: "focusin", target: p.document.body.querySelector("#elsewhere") });
assert.ok(p.menu().hidden, "the focus leaving the menu closes it");
""")


@needs_node
def test_a_typed_address_naming_only_an_issue_keeps_the_filters_one_naming_a_filter_wins() -> None:
    _node(
        """
const p = load({ after: [] });
p.add("Stage", ["backlog"]);
p.go("#inspect=o%2Fr%231");
assert.strictEqual(p.location.hash, "#inspect=o%2Fr%231&stage=backlog&sort=priority");
same(p.chips(), ["Stage: backlog"]);
p.go("#inspect=o%2Fr%231&stage=merged");
same(p.chips(), ["Stage: merged"], "an address naming a filter replaces them");
p.edit("Stage");
p.go("#stage=backlog");
same(p.chips(), ["Stage: backlog"]);
assert.ok(p.menu().hidden, "and closes a menu, which still ticked the old values");
""",
        script=ADDRESS_SCRIPT + FILTER_SCRIPT + INSPECT_SCRIPT,
    )


@needs_node
def test_j_with_nothing_open_skips_an_item_under_the_stuck_filter_bar() -> None:
    _node(
        """
// In priority order: row-2, row-3, row-1.
const at = { "row-2": 5, "row-3": 30 };
const p = load({ after: [], shift: (doc, el) => {
  const r = el.closest ? el.closest("details.row") : null;
  return r ? (at[r.id] || 600) : 0;
} });
p.key(p.document.body, "j");
const f = p.document.activeElement;
assert.strictEqual(f && f.parentElement.id, "row-3",
  "the item 5px down sits under the 20px bar: the first in view is the next");
""",
        script=ADDRESS_SCRIPT + FILTER_SCRIPT + INSPECT_SCRIPT,
    )


@needs_node
def test_a_search_still_to_be_written_never_outlives_a_link_or_an_address() -> None:
    _node("""
const p = load();
const q = p.bar.querySelector("input.fbar-q");
q.value = "beta";
q.fire("input", { target: q });
p.go("#row-3");
p.settle();
assert.strictEqual(p.location.hash, "#row-3&sort=priority&filter=none", "the anchor stays");
same(p.kept(), null, "what is remembered does not change");
q.value = "gamma";
q.fire("input", { target: q });
p.go("#row-3");
p.settle();
assert.strictEqual(p.location.hash, "#row-3&sort=priority&filter=none&q=gamma",
  "a target that shows keeps the search, written with the anchor");
""")


@needs_node
def test_an_address_followed_drops_a_search_still_to_be_written_and_is_not_remembered() -> None:
    _node("""
for (const typed of ["", "beta"]) {
  const p = load();
  p.add("Size", ["M"]);
  const kept = p.kept();
  same(kept.f, { size: ["M"] });
  if (typed) {
    const q = p.bar.querySelector("input.fbar-q");
    q.value = typed;
    q.fire("input", { target: q });
  }
  p.go("#stage=merged");
  p.settle();
  same(p.kept(), kept, "what is remembered stays, after " + JSON.stringify(typed));
  same(p.chips(), ["Stage: merged"]);
  assert.strictEqual(p.location.hash, "#stage=merged", "the address is the one followed");
}
""")


@needs_node
def test_the_bar_wraps_before_the_clicked_row_is_put_back_below_it() -> None:
    """Review p2-r2: the bar is 40px high, 80px once its chips take a second line, which they
    do beside the docked inspector; the row clicked at 50px must not end up under it."""
    _node(
        """
const p = load({ after: [], shift: (doc, el) => (el.closest && el.closest("#row-2") ? 550 : 0) });
const inner = p.bar.querySelector("div.fbar-in");
Object.defineProperty(inner, "scrollWidth", { value: 900 });
Object.defineProperty(inner, "clientWidth", {
  get: () => (p.document.body.classList.contains("inspecting") ? 600 : 1000) });
p.bar.getBoundingClientRect = () => ({ top: 0, height: p.bar.hasAttribute("data-two") ? 80 : 40 });
p.settle();
p.window.scrollY = 500;
const top = () => p.get("row-2").getBoundingClientRect().top;
assert.ok(top() === 50 && !p.bar.hasAttribute("data-two"));
p.click(p.get("row-2").querySelector("a.num"));
assert.ok(p.bar.hasAttribute("data-two"), "the narrower bar took its second line");
assert.strictEqual(top(), 80);
""",
        script=ADDRESS_SCRIPT + FILTER_SCRIPT + INSPECT_SCRIPT,
    )


@needs_node
def test_stored_text_that_is_not_json_is_as_nothing_stored() -> None:
    _node("""
const p = load({ storage: memory({ "fr-triage:o/r:issues:filters": "{oops",
  "fr-triage:o/r:issues:views": "{oops" }) });
assert.ok(!p.bar.hidden, "the bar shows");
same(p.shown(), ALL);
p.views();
same(p.entries(), ["Done", "Red CI", "Save the current view"]);
""")


@needs_node
def test_replace_and_delete_keep_a_view_saved_meanwhile_in_another_tab() -> None:
    _node("""
const storage = memory();
const KEY = "fr-triage:o/r:issues:views";
const p = load({ storage: storage });
p.save("one");
p.views();
const other = JSON.parse(storage.data[KEY]);
other.push({ name: "two", f: {}, q: "", sort: "priority" });
storage.data[KEY] = JSON.stringify(other);
p.pick("Replace");
same(JSON.parse(storage.data[KEY]).map((v) => v.name), ["one", "two"]);
p.views();
storage.data[KEY] = JSON.stringify(JSON.parse(storage.data[KEY]).concat(
  [{ name: "three", f: {}, q: "", sort: "priority" }]));
p.pick("Delete");
same(JSON.parse(storage.data[KEY]).map((v) => v.name), ["two", "three"]);
""")


@needs_node
def test_a_stored_value_that_is_not_text_is_named_and_the_bar_still_shows() -> None:
    _node("""
const storage = memory({ "fr-triage:o/r:issues:filters":
  JSON.stringify({ f: { stage: [{ toString: 1, valueOf: 1 }, "merged"] } }) });
const p = load({ storage: storage });
assert.ok(!p.bar.hidden, "the bar shows");
same(p.chips(), ["Stage: merged"]);
assert.ok(p.note().indexOf("Stage (not a text)") >= 0, p.note());
""")


@needs_node
def test_a_page_without_a_sort_takes_sort_out_of_the_address() -> None:
    _node(
        """
const p = load({ html: NOSORT, hash: "#sort=cheap&stage=merged" });
assert.ok(p.note().indexOf("sort cheap") >= 0);
p.clear();
assert.strictEqual(p.location.hash, "#filter=none", "the sort the page lacks is gone");
""".replace("NOSORT", json.dumps(filter_bar(DIMS, body=LISTS, noun="items") + LISTS))
    )


def test_values_that_share_an_id_are_listed_once_and_not_set_stays_reserved() -> None:
    themes = ("Merge queue", "merge-queue", "not set")
    dim = Dimension("theme", "Theme", (*((value_id(t), t) for t in themes), NOT_SET))
    bar = filter_bar(
        (dim,), body=f"<div {item_attrs('k', 'k', {'theme': ['merge-queue']})}></div>", noun="x"
    )
    ids = re.findall(r'data-value="([^"]+)"', bar)
    assert ids == ["merge-queue", "named-not-set", "not-set"]
    assert ">Merge queue</li>" in bar


@needs_node
def test_chips_that_do_not_fit_take_a_second_line_and_say_how_many_are_in_use() -> None:
    _node("""
const p = load();
const inner = p.bar.querySelector("div.fbar-in"), box = p.bar.querySelector("span.fbar-chips");
const more = p.bar.querySelector("span.fbar-more");
Object.assign(inner, { scrollWidth: 900, clientWidth: 600 });
Object.assign(box, { scrollWidth: 400, clientWidth: 200 });
p.add("Stage", ["backlog"]);
assert.ok(p.bar.hasAttribute("data-two"), "the chips do not fit one line");
assert.ok(!more.hidden && more.textContent === "1 filter", more.textContent);
Object.assign(inner, { scrollWidth: 500 });
Object.assign(box, { scrollWidth: 200 });
p.remove("Stage");
assert.ok(!p.bar.hasAttribute("data-two") && more.hidden, "back on one line");
""")


@needs_node
def test_where_the_bar_is_too_narrow_for_the_sort_the_views_menu_holds_it() -> None:
    _node("""
const p = load();
const sorter = p.bar.querySelector("select.fbar-sort"), views = p.bar.querySelector(
  "button.fbar-views");
p.views();
assert.ok(p.entries().indexOf("cheapest first") < 0, "the bar shows the sort itself");
p.esc();
sorter.getClientRects = () => [];
p.views();
const radios = () => p.menu().querySelectorAll('[role="menuitemradio"]');
same(radios().map((b) => [b.getAttribute("aria-label"), b.getAttribute("aria-checked")]),
  [["Sort: priority", "true"], ["Sort: cheapest first", "false"], ["Sort: oldest", "false"],
   ["Sort: number", "false"]]);
assert.strictEqual(p.document.activeElement, radios()[0], "the keyboard starts at the sort");
p.pick("cheapest first");
same(p.order(), ["row-1", "pr-4", "row-2", "row-3"]);
assert.strictEqual(sorter.value, "cheap", "the bar's own sort follows, for a wider window");
assert.strictEqual(p.location.hash, "#sort=cheap&filter=none");
same(p.kept(), { f: {}, sort: "cheap" });
assert.ok(p.menu().hidden && p.document.activeElement === views, "the focus is back on Views");
p.views();
same(radios().map((b) => b.getAttribute("aria-checked")), ["false", "true", "false", "false"]);
""")


@needs_node
def test_of_several_chips_that_come_at_once_the_first_is_scrolled_into_view() -> None:
    _node("""
// Chips 100px wide side by side in a strip 150px wide.
const p = load();
const box = p.bar.querySelector("span.fbar-chips");
const kids = () => box.children;
const rect = El.prototype.getBoundingClientRect;
El.prototype.getBoundingClientRect = function () {
  const r = rect.call(this), at = kids().indexOf(this);
  if (this === box) { return Object.assign(r, { left: 0, width: 150 }); }
  return at < 0 ? r : Object.assign(r, { left: at * 100 - (box.scrollLeft || 0), width: 100 });
};
box.scrollLeft = 0;
p.go("#stage=backlog&size=S&theme=ui");
same(p.chips().length, 3);
assert.strictEqual(box.scrollLeft, 0, "an address's chips show from the first");
p.add("CI", ["failing"]);
assert.strictEqual(box.scrollLeft, 250, "one added shows itself");
""")


@needs_node
def test_a_value_ticked_keeps_its_menu_open_when_the_shorter_page_scrolls_by_itself() -> None:
    _node("""
const p = load();
p.scroll(300);
p.document.addEventListener("fr:filtered", () => {
  if (p.shown().length < ALL.length) { p.window.scrollY = 120; }
});
p.click(p.bar.querySelector("button.fbar-add"));
p.pick("Stage");
p.pick("backlog");
p.fireWindow("scroll");
assert.ok(!p.menu().hidden, "the page got shorter: the reader scrolled nothing");
p.pick("merged");
same(p.chips(), ["Stage: backlog, merged"], "so a second value can be ticked");
p.scroll(100);
assert.ok(p.menu().hidden, "the reader's own scroll closes it");
""")


@needs_node
def test_j_skips_an_item_under_the_note_of_the_stuck_filter_bar() -> None:
    """The note is a line of the bar, not an overlay the inspector does not measure (R3)."""
    rule = re.search(r"\.fbar-note \{([^}]*)\}", FILTER_CSS)
    assert rule is not None
    _node(
        """
const p = load({ after: [], hash: "#stage=bogus", shift: (doc, el) => {
  const r = el.closest ? el.closest("details.row") : null;
  return r ? ({ "row-2": 30, "row-3": 70 }[r.id] || 600) : 0;
} });
assert.ok(p.note());
p.bar.getBoundingClientRect = () => ({ top: 0, height: IN_FLOW && p.note() ? 60 : 20 });
p.key(p.document.body, "j");
assert.strictEqual(p.document.activeElement.parentElement.id, "row-3",
  "the item 30px down lies under the note, which ends at 60");
""".replace("IN_FLOW", json.dumps("position:" not in rule[1])),
        script=ADDRESS_SCRIPT + FILTER_SCRIPT + INSPECT_SCRIPT,
    )


@needs_node
def test_a_mouse_press_with_an_empty_chips_menu_open_reaches_what_it_was_aimed_at() -> None:
    _node("""
const start = () => {
  const p = load({ hash: "#size=S" });
  p.click(p.bar.querySelector("button.fbar-add"));
  p.pick("Stage");
  same(p.chips(), ["Stage: choose", "Size: S"]);
  return p;
};
const chip = (p, dim, part) => p.bar.querySelectorAll("span.fbar-chip")
  .find((c) => c.getAttribute("data-chip") === dim).querySelector("button.fbar-chip-" + part);
let p = start();
p.press(chip(p, "size", "edit"));
same(p.chips(), ["Size: S"], "the empty chip goes");
same(p.entries(), ["XS", "S", "M"], "and the pressed chip's menu opens");
p = start();
p.press(chip(p, "size", "x"));
same(p.chips(), [], "the pressed remove control removes its filter");
assert.ok(p.menu().hidden);
p = start();
p.press(chip(p, "stage", "x"));
same(p.chips(), ["Size: S"], "the empty chip's own remove control");
assert.strictEqual(p.document.activeElement, p.bar.querySelector("button.fbar-add"));
p = start();
p.press(p.get("row-2").querySelector("a.num"));
assert.ok(p.menu().hidden, "a press outside the bar closes the menu");
same(p.chips(), ["Size: S"]);
p = start();
p.document.dispatchEvent({ type: "focusin", target: p.get("row-2").querySelector("a.num") });
assert.ok(p.menu().hidden, "a focus the keyboard moved closes it");
""")


@needs_node
def test_a_refused_view_name_says_why_beside_the_field_and_leaves_the_bar_as_it_is() -> None:
    _node("""
const p = load({ hash: "#stage=bogus" });
const note = p.note();
assert.ok(note);
p.views();
const field = p.menu().querySelector("input");
const why = () => p.menu().querySelectorAll('[role="status"]')
  .find((n) => n.id === field.getAttribute("aria-describedby"));
field.focus();
for (const [name, reason] of [["", "Name the view first."],
    ["Done", "A built-in view is called Done: choose another name."]]) {
  field.value = name;
  p.key(field, "Enter");
  assert.ok(!p.menu().hidden, "the menu stays");
  assert.strictEqual(why().textContent, reason);
  assert.strictEqual(field.getAttribute("aria-invalid"), "true");
  assert.strictEqual(field.value, name, "and so does the typed name");
  assert.strictEqual(p.document.activeElement, field);
  assert.strictEqual(p.note(), note, "the bar's own note does not change");
}
p.menu().querySelectorAll("button").find((b) => b.textContent === "Save the current view").focus();
p.pick("Save the current view");
assert.strictEqual(p.document.activeElement, field, "refused by the button: back to the field");
field.value = "Mine";
field.fire("input", { target: field });
assert.ok(!field.hasAttribute("aria-invalid") && !why(), "typing takes the reason away");
p.key(field, "Enter");
assert.ok(p.menu().hidden);
assert.strictEqual(p.note(), "Saved the view Mine.", "said by the bar once the menu closed");
""")


# ------------------------------------- two sides, groupings and counts (2027-01 issue filters)


def _sided_page(page: str = "") -> str:
    """The main of *page*, by default an Issues page of two repos, one issue of each group of
    the list and two pull requests (`test_triage_issue_list.scope`), as the renderer writes it."""
    from fr.triage.render import render_issues

    from tests.unit.test_triage_issue_list import scope

    page = page or render_issues(*scope())
    return page.split("<main>\n", 1)[1].split("</main>", 1)[0]


SIDED = """
const ISSUES_KEY = "fr-triage:o/r:issues:filters", PRS_KEY = "fr-triage:o/r:issues:prs:filters";
const shownKeys = (p) => p.document.body.querySelectorAll("details.row")
  .filter((n) => n.getClientRects().length).map((n) => n.getAttribute("data-key"));
const showSide = (p, s) => p.click(p.document.body.querySelector(
  'div.fsides button[data-show="' + s + '"]'));
const pressed = (p) => p.document.body.querySelectorAll("div.fsides button")
  .filter((b) => b.getAttribute("aria-pressed") === "true").map((b) => b.getAttribute("data-show"));
// A count as it shows: the total, or `total (matching)` beside the words a screen reader hears.
const shows = (n) => (n.children.length ? n.children[0].textContent : n.textContent);
const heading = (p, id) => shows(p.get(id).querySelector("summary .count"));
const sideCount = (p, s) => shows(p.document.body.querySelector(
  'div.fsides button[data-show="' + s + '"] .count'));
const pairs = (p) => p.location.hash.replace(/^#/, "").split("&").filter(Boolean).sort();
const OPEN = ["widgets#6", "widgets#1", "widgets#2", "gears#9", "widgets#4", "widgets#12",
  "widgets#13", "widgets#5", "widgets#7", "widgets#8", "widgets#14", "widgets#10"];
const EVERY = ["widgets#6", "widgets#1", "widgets#3", "widgets#2", "gears#9", "widgets#4",
  "widgets#12", "widgets#13", "widgets#5", "widgets#7", "widgets#8", "widgets#14", "widgets#10",
  "widgets#11"];
const PULLS = ["widgets#20", "widgets#21"];
// The id of the fold, or the grouping, whose list holds the row of *key*.
const rowBox = (p, key) => {
  const n = p.document.body.querySelectorAll("details.row")
    .find((r) => r.getAttribute("data-key") === key);
  const at = n.parentElement.closest("details, [data-group]");
  return at.id || at.getAttribute("data-group");
};
"""


def _sided(scenario: str, script: str = ADDRESS_SCRIPT + FILTER_SCRIPT, page: str = "") -> None:
    run_node(DOM + HARNESS % (json.dumps(script), json.dumps(_sided_page(page))) + SIDED + scenario)


WITH_INSPECTOR = ADDRESS_SCRIPT + FILTER_SCRIPT + INSPECT_SCRIPT


@needs_node
def test_each_side_is_searched_filtered_and_remembered_apart() -> None:
    _sided("""
const p = load();
same(shownKeys(p), OPEN, "the issues' side, under its starting filter");
same(pressed(p), ["issues"]);
assert.ok(!p.on("issues").bar.hidden && p.on("prs").bar.hidden, "one bar at a time");
assert.ok(!p.document.body.querySelector("div.fsides").hidden, "the switch shows");
showSide(p, "prs");
same(pressed(p), ["prs"]);
same(shownKeys(p), PULLS, "the pull requests' side shows the open pull requests");
same(pairs(p), ["filter=none", "show=prs", "sort=listed"], "the address is the side's");
p.on("prs").search("twenty-one");
same(shownKeys(p), ["widgets#21"]);
p.on("prs").add("CI", ["failing"]);
same(p.kept(PRS_KEY), { f: { ci: ["fail"] }, sort: "listed", group: "none" });
showSide(p, "issues");
same(shownKeys(p), OPEN, "nothing set on one side changes the other");
same(p.on("issues").chips(), ["State: not done, awaiting live"]);
same(p.kept(ISSUES_KEY), null, "and its memory stays as it was");
same(pairs(p), ["sort=priority", "state=not-done,awaiting-live"], "no name of the other side");
p.on("issues").add("Repo", ["example-org/gears"]);
same(shownKeys(p), ["gears#9"]);
showSide(p, "prs");
same(shownKeys(p), ["widgets#21"], "each side keeps its own");
same(p.on("prs").chips(), ["CI: failing"]);
const again = load({ storage: p.storage });
same(again.on("issues").chips(), ["State: not done, awaiting live", "Repo: example-org/gears"]);
same(again.on("prs").chips(), ["CI: failing"], "each side's last filters come back apart");
""")


@needs_node
def test_the_address_opens_the_side_it_names_or_derives() -> None:
    _sided("""
for (const [hash, side] of [["#show=prs", "prs"], ["#ci=fail", "prs"],
    ["#conflicts=no&sort=priority", "prs"], ["#stage=backlog&sort=priority", "issues"],
    ["#filter=none", "issues"], ["#inspect=widgets%2321", "prs"],
    ["#repo=example-org%2Fwidgets&sort=priority", "issues"],
    ["#inspect=widgets%231", "issues"],
    ["#prs", "prs"], ["#parked", "issues"], ["", "issues"]]) {
  const p = load({ hash: hash });
  same(pressed(p), [side], hash);
  assert.ok(!p.on(side).bar.hidden, hash);
}
const old = load({ hash: "#conflicts=no&sort=priority" });
same(old.on("prs").chips(), ["Merge conflicts: no conflicts"]);
assert.strictEqual(old.on("prs").bar.querySelector("select.fbar-sort").value, "listed",
  "a sort only the issues' side has is read as the default");
assert.strictEqual(old.on("prs").note(), "", "with no word");
same(old.on("issues").chips(), ["State: not done, awaiting live"], "the other side starts as ever");
const none = load({ hash: "#filter=none" });
same(none.on("issues").chips(), [], "an address with a state has exactly it");
same(shownKeys(none), EVERY);
const copied = load({ hash: "#show=prs&ci=fail&sort=number&group=ci" });
same(shownKeys(copied), ["widgets#21"], "a copied address shows the same list");
assert.strictEqual(copied.on("prs").bar.querySelector("select.fbar-grouper").value, "ci");
""")


@needs_node
def test_the_issues_side_starts_with_not_done_or_awaiting_live_until_the_reader_chooses() -> None:
    _sided("""
const storage = memory();
let p = load({ storage: storage });
same(p.chips(), ["State: not done, awaiting live"], "a chip like any other");
same(p.kept(ISSUES_KEY), null, "never stored by itself");
p.remove("State");
same(shownKeys(p), EVERY);
p = load({ storage: storage });
same(p.chips(), [], "once cleared it stays cleared on the next visit");
p.add("Stage", ["backlog"]);
p.clear();
p = load({ storage: storage });
same(p.chips(), [], "and after Clear");
const kept = load({ storage: memory({ [ISSUES_KEY]: JSON.stringify(
  { f: { stage: ["backlog"] }, sort: "number" }) }) });
same(kept.chips(), ["Stage: backlog"], "a memory, of before too, wins over the start");
assert.strictEqual(kept.bar.querySelector("select.fbar-grouper").value, "tier",
  "one with no grouping groups by tier");
const addressed = load({ hash: "#q=alpha&sort=priority" });
same(addressed.chips(), [], "an address with a search has exactly that");
same(shownKeys(addressed), ["widgets#1"]);
""")


@needs_node
def test_remembered_filters_and_views_of_before_move_to_the_side_whose_filters_they_name() -> None:
    _sided("""
const VIEWS = "fr-triage:o/r:issues:views", PRS_VIEWS = "fr-triage:o/r:issues:prs:views";
const storage = memory({
  [ISSUES_KEY]: JSON.stringify({ f: { ci: ["fail"] }, sort: "oldest" }),
  [VIEWS]: JSON.stringify([
    { name: "red", f: { ci: ["fail"] }, q: "", sort: "priority" },
    { name: "mine", f: { stage: ["backlog"] }, q: "", sort: "number" },
    { name: "mixed", f: { stage: ["backlog"], ci: ["fail"] }, q: "", sort: "priority" }]) });
const p = load({ storage: storage });
same(p.kept(PRS_KEY), { f: { ci: ["fail"] }, sort: "oldest" }, "moved, with a sort it has");
same(p.kept(ISSUES_KEY), null);
same(p.on("issues").chips(), ["State: not done, awaiting live"]);
same(p.on("prs").chips(), ["CI: failing"]);
same(JSON.parse(storage.data[VIEWS]).map((v) => v.name), ["mine", "mixed"], "mixed ones stay");
same(JSON.parse(storage.data[PRS_VIEWS]), [{ name: "red", f: { ci: ["fail"] }, q: "", sort: "" }]);
load({ storage: storage });
same(JSON.parse(storage.data[PRS_VIEWS]).length, 1, "moved once");
p.on("issues").views();
p.pick("mixed");
same(p.chips(), ["Stage: backlog"]);
assert.ok(p.note().indexOf("from the view mixed: ci") > 0, "its unknown filters: " + p.note());
p.views();
p.pick("mine");
assert.strictEqual(p.bar.querySelector("select.fbar-grouper").value, "tier", "a view of before");
""")


@needs_node
def test_storage_that_throws_leaves_both_sides_working() -> None:
    _sided("""
const p = load({ storage: broken() });
same(shownKeys(p), OPEN);
showSide(p, "prs");
p.on("prs").add("CI", ["failing"]);
same(shownKeys(p), ["widgets#21"]);
showSide(p, "issues");
p.on("issues").search("zeta");
same(shownKeys(p), ["widgets#6"]);
""")


@needs_node
def test_slash_finds_the_search_that_shows_and_the_inspector_stays_over_a_switch() -> None:
    _sided(
        """
const p = load({ after: [] });
p.key(p.document.body, "/");
assert.strictEqual(p.document.activeElement, p.on("issues").bar.querySelector("input.fbar-q"));
showSide(p, "prs");
p.key(p.document.body, "/");
assert.strictEqual(p.document.activeElement, p.on("prs").bar.querySelector("input.fbar-q"));
const row = p.document.body.querySelectorAll("details.row")
  .find((n) => n.getAttribute("data-key") === "widgets#21");
p.click(row.querySelector("summary"));
const panel = p.document.querySelector("aside.inspector");
assert.ok(!panel.hidden, "the pull request opens in the inspector");
showSide(p, "issues");
assert.ok(!panel.hidden, "a switch keeps it open");
assert.ok(pairs(p).indexOf("inspect=widgets%2321") >= 0, pairs(p).join("&"));
p.on("issues").groupBy("theme");
p.on("issues").sortBy("number");
assert.ok(!panel.hidden, "and so do a grouping and a sort");
""",
        WITH_INSPECTOR,
    )


@needs_node
def test_j_on_the_pull_requests_side_skips_a_row_under_its_own_bar() -> None:
    _sided(
        """
const at = { "widgets#20": 5, "widgets#21": 60 };
const p = load({ after: [], hash: "#show=prs", shift: (doc, el) => {
  const r = el.closest ? el.closest("details.row") : null;
  return r ? (at[r.getAttribute("data-key")] || 900) : 0;
} });
p.document.body.querySelectorAll("details.fold").forEach((d) => { d.open = true; });
p.on("prs").bar.getBoundingClientRect = () => ({ top: 0, height: 40 });
p.key(p.document.body, "j");
const f = p.document.activeElement;
assert.strictEqual(f && f.parentElement.getAttribute("data-key"), "widgets#21",
  "the row 5px down is under the pull requests' bar, the one that shows");
""",
        WITH_INSPECTOR,
    )


@needs_node
def test_each_grouping_puts_every_row_in_one_group_and_tier_puts_each_back() -> None:
    _sided("""
const p = load({ hash: "#filter=none" });
const rows = () => p.document.body.querySelectorAll("details.row")
  .filter((n) => p.on("issues") && n.hasAttribute("data-f-state"));
const foldOf = (n) => n.parentElement.closest("details");
const NOT_SET_LAST = { theme: ["core", "ui", "not-set"], severity: ["high", "low", "not-set"],
  kind: ["feature", "parked", "not-set"], state: ["not-done", "awaiting-live", "done"],
  repo: ["example-org/gears", "example-org/widgets"] };
for (const g of ["state", "stage", "theme", "severity", "size", "kind", "repo"]) {
  p.on("issues").groupBy(g);
  const box = p.document.body.querySelector('div[data-group="' + g + '"]');
  assert.ok(!box.hidden && p.document.body.querySelector('div[data-group="tier"]').hidden, g);
  for (const n of rows()) {
    const v = n.getAttribute("data-f-" + g).split(" ")[0];
    assert.strictEqual(foldOf(n).id, "group-" + g + "-" + v, g + " " + n.getAttribute("data-key"));
  }
  const folds = box.children.map((f) => f.id.replace("group-" + g + "-", ""));
  if (NOT_SET_LAST[g]) { same(folds, NOT_SET_LAST[g], "the values' order, not set last: " + g); }
  same(shownKeys(p).slice().sort(), EVERY.slice().sort(), "every row once: " + g);
}
p.on("issues").groupBy("none");
const one = p.document.body.querySelector('div[data-group="none"] div.rows');
same(one.children.length, EVERY.length, "no grouping: one list");
p.on("issues").groupBy("tier");
for (const n of rows()) {
  assert.strictEqual(foldOf(n).id, n.getAttribute("data-list"), "back in its own group");
}
same(shownKeys(p), EVERY, "as it was");
showSide(p, "prs");
p.on("prs").groupBy("ci");
same(p.document.body.querySelector('div[data-group="ci"]').children.map((f) => f.id),
  ["group-prs-ci-pass", "group-prs-ci-fail"]);
same(shownKeys(p), PULLS);
p.on("prs").groupBy("conflicts");
same([rowBox(p, "widgets#20"), rowBox(p, "widgets#21")],
  ["group-prs-conflicts-yes", "group-prs-conflicts-no"], "each pull request in the fold it holds");
""")


@needs_node
def test_the_sorts_order_the_rows_inside_each_group_and_a_search_moves_none() -> None:
    _sided("""
const p = load({ hash: "#filter=none&group=theme" });
const inBox = (g) => p.get(g).querySelector("div.rows").children
  .map((n) => n.getAttribute("data-key"));
const ORDER = {
  priority: ["widgets#1", "widgets#3", "widgets#4", "widgets#12", "widgets#13", "widgets#5",
    "widgets#7"],
  number: ["widgets#1", "widgets#3", "widgets#4", "widgets#5", "widgets#7", "widgets#12",
    "widgets#13"],
  oldest: ["widgets#1", "widgets#3", "widgets#4", "widgets#5", "widgets#7", "widgets#12",
    "widgets#13"],
  newest: ["widgets#13", "widgets#12", "widgets#7", "widgets#5", "widgets#4", "widgets#3",
    "widgets#1"],
  severity: ["widgets#1", "widgets#3", "widgets#4", "widgets#12", "widgets#13", "widgets#5",
    "widgets#7"],
  cheap: ["widgets#1", "widgets#3", "widgets#4", "widgets#12", "widgets#13", "widgets#5",
    "widgets#7"],
};
for (const s of Object.keys(ORDER)) {
  p.sortBy(s);
  same(inBox("group-theme-core"), ORDER[s], s);
}
same(inBox("group-theme-ui"), ["gears#9", "widgets#2"], "cheap inside each group, S before M");
p.sortBy("priority");
const before = p.document.body.querySelectorAll("details.row").map((n) => n.parentElement);
p.search("a");
p.search("al");
const after = p.document.body.querySelectorAll("details.row").map((n) => n.parentElement);
assert.ok(after.every((box, i) => box === before[i]), "a key of the search moves no row");
showSide(p, "prs");
const prs = () => p.get("prs").querySelector("div.rows").children
  .map((n) => n.getAttribute("data-key"));
p.on("prs");
for (const [s, want] of [["number", PULLS], ["listed", PULLS],
    ["oldest", ["widgets#21", "widgets#20"]]]) {
  p.sortBy(s);
  same(prs(), want, s);
}
""")


@needs_node
def test_a_group_no_row_matches_is_left_out_and_counted_and_nothing_matching_says_so() -> None:
    _sided("""
const p = load({ hash: "#filter=none" });
const left = () => {
  const n = p.document.body.querySelector('div[data-side="issues"] p[data-f-left]');
  return n.hidden ? "" : n.textContent;
};
const groupsShown = () => p.document.body.querySelector('div[data-group="tier"]').children
  .filter((f) => !f.hidden).map((f) => f.id);
same(left(), "");
p.search("zeta");
same(groupsShown(), ["backlog-tier-unranked"]);
same(left(), "7 groups have no match.", "the groups with a row that all fail");
p.search("nothing like it");
same(left(), "Nothing in the list matches the filters.");
p.search("");
same(groupsShown().length, 8, "back, all of them");
p.groupBy("theme");
p.search("gears");
same(p.document.body.querySelector('div[data-group="theme"]').children
  .filter((f) => !f.hidden).map((f) => f.id), ["group-theme-ui"]);
same(left(), "2 groups have no match.");
""")


@needs_node
def test_an_anchor_turns_to_the_grouping_and_side_that_hold_it_and_clears_what_hides_it() -> None:
    _sided("""
const storage = memory();
const p = load({ storage: storage });
p.groupBy("theme");
const kept = p.kept(ISSUES_KEY);
p.go("#parked");
assert.strictEqual(p.bar.querySelector("select.fbar-grouper").value, "tier", "back to tier");
assert.ok(!p.document.body.querySelector('div[data-group="tier"]').hidden);
same(p.kept(ISSUES_KEY), kept, "without changing what is remembered");
same(p.chips(), ["State: not done, awaiting live"], "a target that shows clears nothing");
assert.ok(pairs(p).indexOf("parked") >= 0, "the address keeps the anchor");
p.search("zeta");
const searched = p.kept(ISSUES_KEY);
p.go("#awaiting-live");
same(p.chips(), [], "a group the filters leave out: they are cleared");
assert.ok(p.note().indexOf("cleared to show the link's target") >= 0);
same(p.kept(ISSUES_KEY), searched);
p.go("#prs");
same(pressed(p), ["prs"], "a link to the pull requests turns to their side");
p.on("prs").add("CI", ["failing"]);
p.go("#backlog-tier-2");
same(pressed(p), ["issues"]);
""")


@needs_node
def test_j_and_k_follow_the_order_the_rows_show() -> None:
    _sided(
        """
const p = load({ after: [], hash: "#filter=none&group=theme&sort=number" });
p.document.body.querySelectorAll("details.fold").forEach((d) => { d.open = true; });
const walked = [];
for (let i = 0; i < EVERY.length; i += 1) {
  p.key(p.document.body, "j");
  walked.push(p.document.activeElement.parentElement.getAttribute("data-key"));
}
same(walked, shownKeys(p), "in the order they show");
p.key(p.document.body, "k");
same(p.document.activeElement.parentElement.getAttribute("data-key"),
  shownKeys(p)[EVERY.length - 2]);
""",
        WITH_INSPECTOR,
    )


@needs_node
def test_a_grouping_comes_back_from_a_view_the_address_and_memory() -> None:
    _sided("""
const storage = memory();
const p = load({ storage: storage });
p.groupBy("kind");
assert.ok(pairs(p).indexOf("group=kind") >= 0, "the address carries it");
same(p.kept(ISSUES_KEY).group, "kind");
p.save("by kind");
p.groupBy("tier");
assert.ok(pairs(p).every((x) => x.indexOf("group=") !== 0), "the default is not written");
p.views();
p.pick("by kind");
assert.strictEqual(p.bar.querySelector("select.fbar-grouper").value, "kind", "a saved view's");
assert.strictEqual(rowBox(p, "widgets#1"), "group-kind-not-set", "and the rows in its folds");
p.views();
p.pick("Done");
assert.strictEqual(p.bar.querySelector("select.fbar-grouper").value, "kind",
  "a built-in view selects nothing else");
same(p.chips(), ["State: done"]);
const again = load({ storage: storage });
assert.strictEqual(again.bar.querySelector("select.fbar-grouper").value, "kind", "and a reload");
const linked = load({ hash: "#group=size" });
assert.ok(!linked.get("group-size-M").parentElement.hidden);
""")


@needs_node
def test_a_fold_of_a_hidden_grouping_is_remembered_and_not_read() -> None:
    from fr.triage.components import FOLD_SCRIPT

    _sided(
        """
const rev = (p, id) => p.get(id).getAttribute("data-rev");
const seed = () => memory({ "fr-triage:o/r:issues:fold:backlog-tier-1":
  JSON.stringify({ open: true, seen: "older" }) });
let storage = seed();
let p = load({ storage: storage, hash: "#group=theme" });
same(JSON.parse(storage.data["fr-triage:o/r:issues:fold:backlog-tier-1"]).seen, "older",
  "a fold of a grouping that does not show is not read");
storage = seed();
p = load({ storage: storage });
same(JSON.parse(storage.data["fr-triage:o/r:issues:fold:backlog-tier-1"]).seen,
  rev(p, "backlog-tier-1"), "it is, where it shows");
p = load({ storage: storage, hash: "#group=theme" });
p.click(p.get("group-theme-ui").querySelector("summary"));
same(JSON.parse(storage.data["fr-triage:o/r:issues:fold:group-theme-ui"]), { open: true });
const back = load({ storage: storage, hash: "#group=theme" });
assert.ok(back.get("group-theme-ui").open, "a grouping's fold is remembered");
assert.ok(!back.get("group-theme-ui").hasAttribute("data-rev"), "and never marked changed");
""",
        ADDRESS_SCRIPT + FILTER_SCRIPT + FOLD_SCRIPT,
    )


@needs_node
def test_every_heading_counts_total_and_matching() -> None:
    _sided("""
const p = load({ hash: "#filter=none" });
same([heading(p, "backlog-by-tier"), heading(p, "backlog-tier-1"), heading(p, "parked"),
  heading(p, "prs")], ["14", "2", "3", "2"], "the total alone while nothing filters");
same([sideCount(p, "issues"), sideCount(p, "prs")], ["14", "2"]);
p.add("Theme", ["ui"]);
same([heading(p, "backlog-by-tier"), heading(p, "backlog-tier-2"), heading(p, "backlog-tier-1")],
  ["14 (2)", "2 (2)", "2 (0)"]);
same([sideCount(p, "issues"), sideCount(p, "prs")], ["14 (2)", "2"], "both sides at all times");
const said = p.get("backlog-by-tier").querySelector("summary .count .fbar-vh").textContent;
same(said, "14 in all, 2 matching", "a screen reader hears the two named");
assert.strictEqual(p.get("backlog-by-tier").querySelector("summary .count").children[0]
  .getAttribute("aria-hidden"), "true");
p.clear();
p.search("gears");
same(heading(p, "backlog-by-tier"), "14 (1)", "a search too");
p.search("");
p.groupBy("theme");
same(heading(p, "group-theme-ui"), "2", "each group of every grouping");
p.search("gears");
same(heading(p, "group-theme-ui"), "2 (1)");
assert.strictEqual(p.count(), "1 of 14 issues", "the bar keeps its own sentence");
""")


@needs_node
def test_the_waves_count_waves_and_a_heading_counts_an_item_once() -> None:
    _node("""
const waves = '<details id="waves" class="fold" open><summary><h2>Active waves</h2> ' +
  '<span class="count" data-f-count="waves">2</span></summary>' +
  '<div class="wave" data-wave="1"><h3>Wave 1 <span class="count" data-f-count="items">2</span>' +
  '</h3><table><tr data-item="b1" data-search="b1" data-f-stage="merged"></tr>' +
  '<tr data-item="b2" data-search="b2" data-f-stage="backlog"></tr></table></div>' +
  '<div class="wave" data-wave="2"><h3>Wave 2 <span class="count" data-f-count="items">1</span>' +
  '</h3><table><tr data-item="b3" data-search="b3" data-f-stage="backlog"></tr></table></div>' +
  '</details><details id="twice" class="fold"><summary>Twice <span class="count" ' +
  'data-f-count="items">2</span></summary><div data-item="b1" data-search="b1" ' +
  'data-f-stage="merged"></div><div data-item="b1" data-search="b1" data-f-stage="merged">' +
  '</div><div data-item="b2" data-search="b2" data-f-stage="backlog"></div></details>';
const p = load({ html: PAGE.replace('<h2 id="elsewhere">', waves + '<h2 id="elsewhere">'),
  page: "overview" });
const c = (id) => p.get(id).querySelector(".count");
const shown = (n) => (n.children.length ? n.children[0].textContent : n.textContent);
same([shown(c("waves")), shown(c("twice"))], ["2", "2"], "an item shown twice counts once");
p.add("Stage", ["merged"]);
same(shown(c("waves")), "2 (1)", "a wave matches when one of its batches does");
const wave = (k) => shown(p.document.body.querySelectorAll("div.wave")
  .find((w) => w.getAttribute("data-wave") === k).querySelector(".count"));
same([wave("1"), wave("2")], ["2 (1)", "1 (0)"], "a wave's heading counts its batches");
same(shown(c("twice")), "2 (1)");
""")


@needs_node
def test_a_menu_value_counts_what_choosing_it_would_show() -> None:
    _sided("""
const p = load({ hash: "#filter=none" });
p.add("Theme", ["ui"]);
p.click(p.bar.querySelector("button.fbar-add"));
p.pick("State");
const counts = () => p.menu().querySelectorAll("button").map((b) => [b.textContent,
  b.getAttribute("data-n")]);
same(counts(), [["not done", "11 (2)"], ["awaiting live", "1 (0)"], ["done", "2 (0)"]],
  "each value's total and, in brackets, with the search and the other filters");
const label = p.menu().querySelectorAll("button")[0].getAttribute("aria-label");
same(label, "not done, 11 in all, 2 with the other filters");
p.pick("not done");
same(shownKeys(p).length, 2, "choosing it shows that many");
same(counts()[0], ["not done", "11 (2)"], "worked out again after a change in the menu");
p.esc();
p.remove("Theme");
p.remove("State");
p.click(p.bar.querySelector("button.fbar-add"));
p.pick("Kind");
same(counts()[0], ["feature", "1"], "the total alone while nothing filters");
""")


@needs_node
def test_pull_requests_grouped_by_repo_are_in_the_fold_of_their_repo() -> None:
    _sided("""
const p = load({ hash: "#show=prs" });
p.on("prs").groupBy("repo");
const keysOf = (side) => p.document.body.querySelector(
  'div[data-side="' + side + '"] div[data-group="repo"]').children.map((f) => [f.id,
  f.querySelector("div.rows").children.map((n) => n.getAttribute("data-key"))]);
same(keysOf("prs"), [["group-prs-repo-example-org/widgets", PULLS]], "each in its repo's fold");
same(shownKeys(p), PULLS);
showSide(p, "issues");
p.on("issues").groupBy("repo");
same(keysOf("issues").map((g) => g[0]),
  ["group-repo-example-org/gears", "group-repo-example-org/widgets"], "the issues' own folds");
same(shownKeys(p).slice().sort(), OPEN.slice().sort());
""")


@needs_node
def test_a_link_to_a_group_while_grouped_otherwise_judges_what_the_filters_hide_by_tier() -> None:
    _sided("""
const hidden = (p, id) => {
  for (let n = p.get(id); n; n = n.parentElement) { if (n.hidden) { return true; } }
  return false;
};
let p = load();
p.groupBy("theme");
p.search("zeta");
p.go("#parked");
assert.strictEqual(p.bar.querySelector("select.fbar-grouper").value, "tier");
assert.ok(!hidden(p, "parked"), "the search hid Parked: it is cleared");
same(p.chips(), []);
assert.ok(p.note().indexOf("cleared to show the link's target") >= 0, p.note());
p = load();
p.search("zeta");
p.groupBy("theme");
p.search("core");
p.go("#parked");
assert.ok(!hidden(p, "parked"));
same(p.chips(), ["State: not done, awaiting live"], "a search that no longer hides it stays");
same(p.bar.querySelector("input.fbar-q").value, "core");
same(p.note(), "");
p = load({ hash: "#parked", storage: memory({ [ISSUES_KEY]: JSON.stringify(
  { f: { state: ["done"] }, sort: "priority", group: "theme" }) }) });
assert.strictEqual(p.bar.querySelector("select.fbar-grouper").value, "tier", "on load too");
assert.ok(!hidden(p, "parked"));
same(p.chips(), []);
""")


@needs_node
def test_a_copied_address_with_an_inspected_item_opens_the_side_it_was_copied_on() -> None:
    _sided(
        """
const click = (p, key) => p.click(p.document.body.querySelectorAll("details.row")
  .find((n) => n.getAttribute("data-key") === key).querySelector("summary"));
let p = load({ after: [] });
showSide(p, "prs");
click(p, "widgets#21");
showSide(p, "issues");
p.on("issues").remove("State");
let copy = load({ after: [], hash: p.location.hash });
same(pressed(copy), ["issues"], p.location.hash);
same(shownKeys(copy), EVERY);
p = load({ after: [] });
click(p, "widgets#1");
showSide(p, "prs");
p.on("prs").add("CI", ["failing"]);
copy = load({ after: [], hash: p.location.hash });
same(pressed(copy), ["prs"], p.location.hash);
same(shownKeys(copy), ["widgets#21"]);
""",
        WITH_INSPECTOR,
    )


@needs_node
def test_a_link_naming_only_an_item_turns_to_its_side_which_keeps_its_own_state() -> None:
    _sided(
        """
const p = load({ after: [] });
p.on("issues").search("alpha");
p.go("#inspect=widgets%2321");
same(pressed(p), ["prs"], "a pull request: its side");
same(p.on("prs").bar.querySelector("input.fbar-q").value || "", "",
  "the issues' search stays there");
same(shownKeys(p), PULLS);
assert.ok(pairs(p).indexOf("q=alpha") < 0 && pairs(p).indexOf("show=prs") >= 0,
  pairs(p).join("&"));
p.go("#inspect=widgets%231");
same(pressed(p), ["issues"], "an issue: its side");
same(p.on("issues").bar.querySelector("input.fbar-q").value, "alpha");
same(shownKeys(p), ["widgets#1"]);
p.on("issues").add("Stage", ["backlog"]);
p.go("#inspect=widgets%2321");
same(pressed(p), ["prs"], "with a filter on the side left, too");
same(p.on("prs").chips(), []);
p.go("#inspect=widgets%2399");
same(pressed(p), ["prs"], "an item neither side lists turns nothing");
""",
        WITH_INSPECTOR,
    )


@needs_node
def test_an_address_with_only_a_grouping_keeps_the_remembered_or_starting_filters() -> None:
    _sided("""
let p = load({ hash: "#group=theme" });
same(p.chips(), ["State: not done, awaiting live"], "the starting filter");
assert.strictEqual(p.bar.querySelector("select.fbar-grouper").value, "theme");
p = load({ hash: "#group=theme", storage: memory({ [ISSUES_KEY]: JSON.stringify(
  { f: { stage: ["backlog"] }, sort: "number", group: "kind" }) }) });
same(p.chips(), ["Stage: backlog"], "what is remembered");
assert.strictEqual(p.bar.querySelector("select.fbar-sort").value, "number");
assert.strictEqual(p.bar.querySelector("select.fbar-grouper").value, "theme", "the address's");
p.go("#group=size");
same(p.chips(), ["Stage: backlog"], "a link too");
assert.strictEqual(p.bar.querySelector("select.fbar-grouper").value, "size");
assert.strictEqual(rowBox(p, "widgets#2"), "group-size-M", "its rows in its folds");
""")


@needs_node
def test_a_side_its_inspected_item_chose_stays_named_once_the_inspector_moves_on() -> None:
    _sided(
        """
// A link to an issue in the record shown: the inspector follows it, with no turn of side.
const follow = (p, key) => {
  const a = new El("a", { href: "#inspect=" + encodeURIComponent(key), "data-inspect": key });
  p.document.querySelector("aside.inspector div.insp-body").appendChild(a);
  p.click(a);
};
const storage = memory();
let p = load({ after: [], storage: storage, hash: "#inspect=widgets%2321" });
same(pressed(p), ["prs"]);
assert.ok(pairs(p).indexOf("show=prs") >= 0, "on load: " + pairs(p).join("&"));
assert.ok(pairs(p).indexOf("inspect=widgets%2321") >= 0);
same(p.at(), 0, "no step in the history");
same(p.kept(PRS_KEY), null, "nothing remembered");
same(p.on("prs").chips(), [], "no filter made up");
follow(p, "widgets#1");
same(pressed(p), ["prs"]);
assert.ok(pairs(p).indexOf("inspect=widgets%231") >= 0 && pairs(p).indexOf("show=prs") >= 0,
  pairs(p).join("&"));
const again = load({ after: [], hash: p.location.hash });
same(pressed(again), ["prs"], "a reload or a copy opens the same side");
same(shownKeys(again), PULLS);
p = load({ after: [] });
p.go("#inspect=widgets%2321");
same(pressed(p), ["prs"]);
follow(p, "widgets#1");
same(pressed(load({ after: [], hash: p.location.hash })), ["prs"], "after a followed link too");
""",
        WITH_INSPECTOR,
    )


@needs_node
def test_whatever_chose_the_side_that_shows_the_address_names_it_through_a_reload() -> None:
    _sided(
        """
const follow = (p, key) => {
  const a = new El("a", { href: "#inspect=" + encodeURIComponent(key), "data-inspect": key });
  p.document.querySelector("aside.inspector div.insp-body").appendChild(a);
  p.click(a);
};
const click = (p, key) => p.click(p.document.body.querySelectorAll("details.row")
  .find((n) => n.getAttribute("data-key") === key).querySelector("summary"));
const red = () => memory({ [PRS_KEY]: JSON.stringify({ f: { ci: ["fail"] }, sort: "number" }) });
// After the side shows, the inspector moves to an issue; a reload of the address shows the
// same side with the same filters and the same note, and changes nothing in the address.
const holds = (p, storage, why) => {
  const side = pressed(p), chips = p.on(side[0]).chips(), note = p.on(side[0]).note();
  follow(p, "widgets#1");
  same(pressed(p), side, why);
  const again = load({ after: [], storage: storage, hash: p.location.hash });
  same(pressed(again), side, why + ": reloaded " + p.location.hash);
  same(again.on(side[0]).chips(), chips, why + ": its filters");
  same(again.on(side[0]).note(), note, why + ": its note");
  same(again.location.hash, p.location.hash, why + ": a second load changes nothing");
};
for (const [hash, seed, why] of [
    ["#inspect=widgets%2321", memory, "the inspected item"],
    ["#prs", memory, "the anchor"],
    ["#prs", red, "the anchor, with remembered filters"],
    ["#prs&inspect=widgets%2321", red, "the anchor and the inspected item"],
    ["#group-prs-repo-example-org%2Fwidgets", memory, "an anchor into a grouping"],
    ["#ci=fail", memory, "pull request filters"],
    ["#conflicts=no&sort=priority", memory, "an address of before"],
    ["#ci=fail&sort=priority", red, "an address of before, with remembered filters"]]) {
  const storage = seed(), kept = storage.data[PRS_KEY];
  const p = load({ after: [], storage: storage, hash: hash });
  same(pressed(p), ["prs"], why);
  assert.ok(pairs(p).indexOf("show=prs") >= 0, why + ": " + p.location.hash);
  same(p.at(), 0, why + ": no step in the history");
  same(storage.data[PRS_KEY], kept, why + ": nothing remembered");
  const anchor = hash.replace(/^#/, "").split("&")[0];
  if (anchor.indexOf("=") < 0) {
    assert.ok(p.location.hash.indexOf("#" + anchor) === 0, why + ": the anchor kept");
  }
  if (hash.indexOf("inspect=") >= 0) {
    assert.ok(pairs(p).indexOf("inspect=widgets%2321") >= 0, why + ": the item kept");
  }
  assert.ok(pairs(p).indexOf("sort=priority") < 0, why + ": a sort read as the default goes");
  same(p.on("prs").note(), "", why + ": with no word");
  holds(p, storage, why);
}
let storage = memory();
let p = load({ after: [], storage: storage });
showSide(p, "prs");
holds(p, storage, "a switch");
storage = memory();
p = load({ after: [], storage: storage });
p.go("#prs");
holds(p, storage, "a followed anchor");
storage = memory();
p = load({ after: [], storage: storage });
p.go("#ci=fail");
holds(p, storage, "followed pull request filters");
storage = memory();
p = load({ after: [], storage: storage });
p.go("#conflicts=no&sort=priority");
assert.ok(pairs(p).indexOf("sort=priority") < 0, "followed, a sort read as the default goes");
holds(p, storage, "a followed address of before");
storage = memory();
p = load({ after: [], storage: storage, hash: "#show=prs" });
p.on("prs").add("CI", ["failing"]);
p.on("prs").clear();
holds(p, storage, "Clear");
storage = memory();
p = load({ after: [], storage: storage, hash: "#show=prs" });
p.on("prs").views();
p.pick("Red CI");
holds(p, storage, "a built-in view");
storage = memory();
p = load({ after: [], storage: storage, hash: "#prs" });
click(p, "widgets#21");
follow(p, "widgets#1");
p.back();
same(pressed(p), ["prs"], "Back");
same(pressed(load({ after: [], storage: storage, hash: p.location.hash })), ["prs"],
  "Back, reloaded " + p.location.hash);
""",
        WITH_INSPECTOR,
    )


DEBT_LINK = "#backlog-by-tier&debt=owed,report&repo=example-org%2Fwidgets&group=none"


@needs_node
def test_the_debt_link_shows_its_issues_in_one_list_however_it_is_reached() -> None:
    _sided(
        """
const OWED = ["widgets#14", "widgets#5", "widgets#8"];
const none = (p) => p.document.body.querySelector(
  'div[data-side="issues"] div[data-group="none"] div.rows').children
  .filter((n) => !n.hidden).map((n) => n.getAttribute("data-key")).sort();
const check = (p, why) => {
  same(pressed(p), ["issues"], why);
  same(shownKeys(p).slice().sort(), OWED, why + ": the owed issues and the report show");
  same(none(p), OWED, why + ": in the one list");
};
check(load({ hash: LINK }), "on load");
let p = load();
p.groupBy("theme");
p.go(LINK);
check(p, "from the issues' side");
p = load({ hash: "#show=prs" });
p.go(LINK);
check(p, "from the pull requests' side");
""".replace("LINK", json.dumps(DEBT_LINK))
    )


@needs_node
def test_a_menu_value_counts_with_the_search_and_the_other_filters_but_not_its_own() -> None:
    _sided("""
const p = load();
const counts = () => p.menu().querySelectorAll("button").map((b) => [b.textContent,
  b.getAttribute("data-n")]);
p.edit("State");
same(counts(), [["not done", "11 (11)"], ["awaiting live", "1 (1)"], ["done", "2 (2)"]],
  "the chosen values of the filter itself do not count");
p.esc();
p.search("alpha");
p.edit("State");
same(counts(), [["not done", "11 (1)"], ["awaiting live", "1 (0)"], ["done", "2 (0)"]],
  "the search does");
""")


@needs_node
def test_old_memory_moves_with_a_sort_the_side_has_and_never_over_its_own() -> None:
    _sided("""
const VIEWS = "fr-triage:o/r:issues:views", PRS_VIEWS = "fr-triage:o/r:issues:prs:views";
let storage = memory({
  [ISSUES_KEY]: JSON.stringify({ f: { ci: ["fail"] }, sort: "priority" }),
  [VIEWS]: JSON.stringify([{ name: "old", f: { ci: ["fail"] }, q: "", sort: "oldest" }]) });
let p = load({ storage: storage });
same(p.kept(PRS_KEY), { f: { ci: ["fail"] }, sort: "" }, "the old default is none of its sorts");
same(p.on("prs").chips(), ["CI: failing"]);
assert.strictEqual(p.on("prs").bar.querySelector("select.fbar-sort").value, "listed");
same(p.on("prs").note(), "", "with no word");
same(JSON.parse(storage.data[PRS_VIEWS]), [{ name: "old", f: { ci: ["fail"] }, q: "",
  sort: "oldest" }], "a view's sort the side has stays");
const own = JSON.stringify({ f: { conflicts: ["no"] }, sort: "number" });
storage = memory({ [ISSUES_KEY]: JSON.stringify({ f: { ci: ["fail"] }, sort: "priority" }),
  [PRS_KEY]: own });
p = load({ storage: storage });
same(storage.data[PRS_KEY], own, "what the side remembered itself is kept");
same(p.on("prs").chips(), ["Merge conflicts: no conflicts"]);
""")


@needs_node
def test_leaving_the_pull_requests_side_reached_by_its_anchor_drops_the_anchor() -> None:
    _sided("""
const p = load({ hash: "#prs" });
showSide(p, "issues");
assert.ok(p.location.hash.indexOf("#prs") !== 0, p.location.hash);
same(pressed(load({ hash: p.location.hash })), ["issues"], "a reload shows the side chosen");
""")


@needs_node
def test_most_severe_and_newest_order_by_severity_and_by_the_filing_date() -> None:
    _sided("""
const p = load({ hash: "#filter=none&group=none" });
const list = () => p.document.body.querySelector(
  'div[data-side="issues"] div[data-group="none"] div.rows').children
  .map((n) => n.getAttribute("data-key"));
same(list(), EVERY, "priority");
p.sortBy("severity");
same(list(), ["widgets#1", "widgets#2", "widgets#6", "widgets#3", "gears#9", "widgets#4",
  "widgets#12", "widgets#13", "widgets#5", "widgets#7", "widgets#8", "widgets#14", "widgets#10",
  "widgets#11"], "high, then low, then by priority");
p.sortBy("newest");
same(list(), ["widgets#14", "widgets#13", "widgets#12", "widgets#11", "widgets#10", "gears#9",
  "widgets#8", "widgets#7", "widgets#6", "widgets#5", "widgets#4", "widgets#2", "widgets#3",
  "widgets#1"], "filed last first, then the higher number");
""")


@needs_node
def test_each_side_shows_its_own_sections_and_an_authored_one_shows_on_both(
    tmp_path: Path,
) -> None:
    from fr.triage.fragments import resolve_manifest
    from fr.triage.render import ISSUES_GENERATED, ISSUES_MOVED, ISSUES_RENAMED, render_issues

    from tests.unit.test_triage_issue_list import scope

    (tmp_path / "manifest.yaml").write_text("sections: [backlog, note.html, prs]\n", "utf-8")
    (tmp_path / "note.html").write_text('<p id="authored">Read me.</p>', "utf-8")
    resolved = resolve_manifest(tmp_path, ISSUES_GENERATED, ISSUES_MOVED, ISSUES_RENAMED)
    _sided(
        """
const p = load();
const sides = (s) => p.document.body.querySelectorAll('[data-side="' + s + '"]');
const gone = (n) => { for (; n; n = n.parentElement) { if (n.hidden) { return true; } } };
for (const [on, off] of [["issues", "prs"], ["prs", "issues"], ["issues", "prs"]]) {
  showSide(p, on);
  assert.ok(sides(off).length > 1 && sides(off).every((n) => n.hidden), off + " hides");
  assert.ok(sides(on).every((n) => !gone(n)), on + " shows");
  assert.ok(!gone(p.get("authored")), "an authored section shows on " + on);
}
""",
        page=render_issues(*scope(), resolved=resolved),
    )


@needs_node
def test_at_a_phone_the_views_menu_groups_the_list() -> None:
    _sided("""
const p = load();
const grouper = p.bar.querySelector("select.fbar-grouper");
grouper.getClientRects = () => [];
p.views();
const radios = () => p.menu().querySelectorAll('[role="menuitemradio"]')
  .filter((b) => b.getAttribute("aria-label").indexOf("Group by: ") === 0);
same(radios().map((b) => b.getAttribute("aria-checked"))[0], "true", "Tier is checked");
p.pick("Theme");
assert.ok(!p.document.body.querySelector('div[data-side="issues"] div[data-group="theme"]')
  .hidden, "the list is grouped by theme");
assert.strictEqual(grouper.value, "theme", "the select follows, for a wider window");
assert.ok(p.menu().hidden && p.document.activeElement === p.bar.querySelector(
  "button.fbar-views"), "the focus is back on Views");
""")


@needs_node
def test_an_unknown_grouping_is_named_and_a_search_typed_on_a_side_left_writes_nothing() -> None:
    _sided("""
for (const hash of ["#group=zzz", "#filter=none&group=zzz"]) {
  const p = load({ hash: hash });
  assert.ok(p.note().indexOf("group zzz") > 0, hash + ": " + p.note());
  assert.strictEqual(p.bar.querySelector("select.fbar-grouper").value, "tier", hash);
}
const p = load();
const q = p.on("issues").bar.querySelector("input.fbar-q");
q.value = "alpha";
q.fire("input", { target: q });
showSide(p, "prs");
p.settle();
assert.ok(pairs(p).indexOf("show=prs") >= 0 && pairs(p).indexOf("q=alpha") < 0,
  pairs(p).join("&"));
same(p.kept(ISSUES_KEY), null, "nor remembers it");
""")


@needs_node
def test_an_empty_tier_shows_while_nothing_filters_and_is_not_counted_as_left_out() -> None:
    from fr.triage.render import render_issues

    from tests.unit.test_triage_issue_list import scope

    _sided(
        """
const p = load({ hash: "#filter=none" });
const left = () => {
  const n = p.document.body.querySelector('div[data-side="issues"] p[data-f-left]');
  return n.hidden ? "" : n.textContent;
};
assert.ok(!p.get("backlog-tier-3").hidden, "an empty tier shows while nothing filters");
p.search("zeta");
assert.ok(p.get("backlog-tier-3").hidden, "and is left out under a search");
same(left(), "7 groups have no match.", "without being counted");
p.search("");
assert.ok(!p.get("backlog-tier-3").hidden, "back");
""",
        page=render_issues(*scope(empty_tier=True)),
    )


@needs_node
def test_old_memory_refused_at_its_new_place_stays_at_its_old_one() -> None:
    _sided("""
const VIEWS = "fr-triage:o/r:issues:views", PRS_VIEWS = "fr-triage:o/r:issues:prs:views";
// Storage that is nearly full: a write that needs more room is refused, a smaller one is not.
const full = (seed) => {
  const s = memory(seed);
  const size = () => Object.keys(s.data).reduce((n, k) => n + k.length + s.data[k].length, 0);
  const room = size() + 8;
  s.setItem = (k, v) => {
    const after = size() - (k in s.data ? k.length + s.data[k].length : 0) + k.length + v.length;
    if (after > room) { throw new Error("quota"); }
    s.data[k] = String(v);
  };
  return s;
};
const filters = JSON.stringify({ f: { ci: ["fail"] }, sort: "priority" });
const views = JSON.stringify([{ name: "red", f: { ci: ["fail"] }, q: "", sort: "" },
  { name: "mine", f: { stage: ["backlog"] }, q: "", sort: "" }]);
const storage = full({ [ISSUES_KEY]: filters, [VIEWS]: views });
load({ storage: storage });
same(storage.data[ISSUES_KEY], filters, "the filters are not lost");
same(storage.data[VIEWS], views, "nor the views");
assert.ok(!(PRS_KEY in storage.data) && !(PRS_VIEWS in storage.data));
""")


@needs_node
def test_the_old_address_of_the_ranked_features_shows_its_line_beside_either_side() -> None:
    """roadmap-priority R17 on a page of two sides: the line the old address lands on is in
    neither side, so it shows beside both and a link to it turns none."""
    _sided("""
const gone = (n) => {
  for (; n; n = n.parentElement) { if (n.hidden) { return true; } }
  return false;
};
let p = load({ hash: "#ranked-features" });
same(pressed(p), ["issues"]);
assert.ok(!gone(p.get("ranked-features")), "on load");
p = load({ hash: "#show=prs" });
p.go("#ranked-features");
same(pressed(p), ["prs"], "a link to it turns no side");
assert.ok(!gone(p.get("ranked-features")), "it shows beside the pull requests too");
""")

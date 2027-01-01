"""Remembered sections (spec 2026-12-batch-triage-shell R7-R9): `fold(items=)` and
`FOLD_SCRIPT`, run under node against stub elements and a stub storage."""

from __future__ import annotations

import json

import pytest
from fr.triage.components import FOLD_SCRIPT, fold, rev
from fr.triage.inspector import ADDRESS_SCRIPT

from tests.unit.node_dom import DOM, needs_node, run_node


def test_fold_items_write_a_rev_equal_for_the_same_set_in_any_order() -> None:
    a = fold("s", "S", 2, "", items=["x#1", "y#2"])
    b = fold("s", "S", 2, "", items=["y#2", "x#1", "x#1"])
    c = fold("s", "S", 2, "", items=["x#1", "y#3"])
    assert f'data-rev="{rev(["x#1", "y#2"])}"' in a
    assert a == b and a != c
    assert "data-rev" not in fold("s", "S", 2, "")


# Folds, a storage, and `load`: a page of *kids* opened once with `FOLD_SCRIPT`, after the
# address script, which announces the anchors it reveals.
HARNESS = """
const SCRIPT = %s;
function details(id, attrs, kids) {
  const a = Object.assign({ id: id, class: "fold" }, attrs || {});
  if (a.class === null) { delete a.class; }
  return new El("details", a, [new El("summary", {}, [new El("h2", {})])].concat(kids || []));
}
function memory(seed) {
  const data = Object.assign({}, seed || {});
  return { data: data, getItem: (k) => (k in data ? data[k] : null),
           setItem: (k, v) => { data[k] = String(v); } };
}
function broken() {
  return { getItem() { throw new Error("denied"); }, setItem() { throw new Error("denied"); } };
}
function load(kids, storage, opts) {
  opts = opts || {};
  const where = { "data-scope": opts.scope || "o/r", "data-page": opts.page || "issues" };
  const p = openPage(new El("body", where, kids), SCRIPT, { hash: opts.hash, storage: storage });
  p.marked = (id) => !!p.get(id).firstElementChild.querySelector(".changed");
  p.summary = (id) => p.get(id).firstElementChild.firstElementChild;
  return p;
}
"""


def _node(scenario: str) -> None:
    run_node(DOM + HARNESS % json.dumps(ADDRESS_SCRIPT + FOLD_SCRIPT) + scenario)


@needs_node
def test_closing_and_opening_survive_a_reload() -> None:
    _node("""
const store = memory();
const page = () => [details("open-one", { open: "" }), details("closed-one"),
  details("wave-time-40", { class: null, "data-remember": "" })];
let p = load(page(), store);
p.click(p.summary("open-one"));
p.click(p.summary("closed-one"));
p.click(p.summary("wave-time-40"));
assert.strictEqual(p.get("open-one").open, false);
p = load(page(), store);
assert.strictEqual(p.get("open-one").open, false, "closing survives a reload");
assert.strictEqual(p.get("closed-one").open, true, "opening survives a reload");
assert.strictEqual(p.get("wave-time-40").open, true, "a remembered block survives a reload");
""")


@needs_node
def test_a_rerender_with_another_set_marks_a_closed_section_and_opening_clears_it() -> None:
    _node("""
const store = memory();
let p = load([details("since", { "data-rev": "r1" }), details("prs", { "data-rev": "q1" })], store);
assert.ok(!p.marked("since") && !p.marked("prs"), "the first visit marks nothing");
p = load([details("since", { "data-rev": "r2" }), details("prs", { "data-rev": "q1" })], store);
assert.strictEqual(p.get("since").open, false, "a change never opens a section");
assert.ok(p.marked("since"), "another set marks the closed section");
const changed = p.get("since").firstElementChild.querySelector(".changed");
assert.strictEqual(changed.textContent, "changed");
assert.ok(!p.marked("prs"), "the same set is not marked");
p.click(p.summary("since"));
assert.ok(p.get("since").open && !p.marked("since"), "opening clears the mark");
p.click(p.summary("since"));
p = load([details("since", { "data-rev": "r2" }), details("prs", { "data-rev": "q1" })], store);
assert.ok(!p.marked("since"), "what was seen open is not marked again");
""")


@needs_node
def test_a_hash_link_opens_a_closed_section_and_changes_nothing_stored() -> None:
    _node("""
const store = memory();
const page = () => [details("prs", { "data-rev": "q1" }, [new El("div", { id: "pr-7" })])];
load(page(), store);
const before = JSON.stringify(store.data);
const p = load(page(), store, { hash: "#pr-7" });
assert.strictEqual(p.get("prs").open, true, "the link opens what is around its target");
assert.ok(p.get("pr-7").scrolled, "and shows it");
assert.strictEqual(JSON.stringify(store.data), before, "nothing stored changes");
assert.strictEqual(load(page(), store).get("prs").open, false, "the next visit is as left");
""")


@needs_node
def test_a_hash_link_opens_a_section_the_reader_closed_and_keeps_it_stored_closed() -> None:
    _node("""
const store = memory();
const key = "fr-triage:o/r:issues:fold:prs";
const page = () => [details("prs", { "data-rev": "q1" }, [new El("div", { id: "pr-7" })])];
let p = load(page(), store);
p.click(p.summary("prs"));
p.click(p.summary("prs"));
assert.strictEqual(JSON.parse(store.data[key]).open, false, "the reader left it closed");
const before = JSON.stringify(store.data);
p = load(page(), store, { hash: "#pr-7" });
assert.strictEqual(p.get("prs").open, true, "the link wins over what is stored");
assert.ok(p.get("pr-7").scrolled);
assert.strictEqual(JSON.stringify(store.data), before, "and changes none of it");
""")


@needs_node
def test_a_link_followed_on_the_open_page_opens_the_section_around_its_target() -> None:
    """A new hash fires `hashchange`; a link to the hash already shown fires only a click."""
    _node("""
const store = memory();
const link = new El("a", { href: "#pr-7" });
link.hash = "#pr-7"; link.pathname = "/page.html";
const p = load([link, details("prs", {}, [new El("div", { id: "pr-7" })])], store);
p.click(link);
assert.strictEqual(p.get("prs").open, false, "a new hash is the browser's to announce");
p.go("#pr-7");
assert.ok(p.get("prs").open && p.get("pr-7").scrolled);
p.click(p.summary("prs"));
p.get("pr-7").scrolled = false;
p.click(link);
assert.ok(p.get("prs").open && p.get("pr-7").scrolled, "the same link works again");
""")


@needs_node
def test_an_inner_section_is_seen_only_when_what_is_around_it_is_open() -> None:
    _node("""
const store = memory();
const key = "fr-triage:o/r:issues:fold:inner";
const page = (rev) => [details("outer", {}, [details("inner", { open: "", "data-rev": rev })])];
load(page("i1"), store);
let p = load(page("i2"), store);
assert.ok(p.marked("inner"), "unseen inside a closed section");
assert.strictEqual(JSON.parse(store.data[key]).seen, "i1");
p.click(p.summary("outer"));
assert.strictEqual(JSON.parse(store.data[key]).seen, "i2", "seen once the outer one opens");
assert.ok(!p.marked("inner"));
""")


@needs_node
def test_two_scopes_and_two_pages_do_not_share_a_key() -> None:
    _node("""
const store = memory();
const page = () => [details("prs", { open: "" })];
const p = load(page(), store, { scope: "a/one", page: "issues" });
p.click(p.summary("prs"));
assert.strictEqual(load(page(), store, { scope: "a/one", page: "issues" }).get("prs").open, false);
assert.strictEqual(load(page(), store, { scope: "b/two", page: "issues" }).get("prs").open, true);
assert.strictEqual(load(page(), store, { scope: "a/one", page: "origins" }).get("prs").open, true);
assert.deepStrictEqual(Object.keys(store.data), ["fr-triage:a/one:issues:fold:prs"]);
""")


@needs_node
def test_a_storage_that_throws_changes_nothing() -> None:
    _node("""
const p = load(
  [details("since", { open: "", "data-rev": "r1" }), details("prs", { "data-rev": "q" })],
  broken(), { hash: "" });
assert.ok(p.get("since").open && !p.get("prs").open, "every section in its default state");
assert.ok(!p.marked("since") && !p.marked("prs"));
p.click(p.summary("prs"));
assert.strictEqual(p.get("prs").open, true, "the reader's click still opens it");
""")


@needs_node
def test_a_click_on_a_link_inside_a_summary_is_not_a_toggle() -> None:
    _node("""
const store = memory();
const link = new El("a", { href: "#x" });
const d = details("prs");
d.firstElementChild.appendChild(link);
const p = load([d], store);
const e = p.click(link);
assert.ok(!e.defaultPrevented && !p.get("prs").open);
assert.deepStrictEqual(store.data, {});
""")


def test_the_issues_folds_but_debt_and_the_origins_groups_carry_their_items() -> None:
    import re

    from tests.unit.test_triage_shell import six

    pages = six()
    issues = re.findall(
        r'<details id="([^"]+)" class="fold"( data-rev="[0-9a-f]{12}")?', pages["issues"]
    )
    assert {i for i, _ in issues} >= {"backlog-by-tier", "backlog-tier-unranked", "prs", "debt"}
    for id_, marked in issues:
        # A grouping's folds are remembered, never marked changed (2027-01 issue filters).
        assert bool(marked) == (not id_.startswith(("debt", "group-"))), id_
    groups = re.findall(
        r'<details id="issue-group-[^"]+" class="fold" data-rev="', pages["origins"]
    )
    assert len(groups) == 7


def test_the_wave_time_blocks_are_remembered_by_their_wave() -> None:
    from fr.triage.dwell import WaveTime
    from fr.triage.kanban_render import wave_block

    assert '<details class="wave-time-block" id="wave-time-40" data-remember ' in wave_block(
        WaveTime(40, ("a",), (), ()), hidden=False
    )
    assert 'id="wave-time-none" data-remember ' in wave_block(WaveTime(None, (), (), ()), False)


# ------------------------------------------------------- "Show all" (spec R12, pulled forward)


def test_show_all_shows_the_first_rows_and_keeps_the_rest_in_a_remembered_details() -> None:
    from fr.triage.components import show_all

    rows = [f"<li>r{i}</li>" for i in range(12)]
    html = show_all(rows, 10, "next-up-all")
    head, rest = html.split('<details id="next-up-all"', 1)
    assert head == '<ul class="cards">' + "".join(rows[:10]) + "</ul>"
    assert rest.startswith(' class="show-all" data-remember><summary>Show all 12</summary>')
    assert rest.endswith('<ul class="cards">' + "".join(rows[10:]) + "</ul></details>")
    fits = show_all(rows[:10], 10, "next-up-all")
    assert fits == '<ul class="cards">' + "".join(rows[:10]) + "</ul>", "no control when they fit"


@needs_node
def test_closing_a_section_a_link_opened_counts_as_having_seen_it() -> None:
    """Review p1-r2: the reader read it while it was open, so the mark does not come back."""
    _node("""
const store = memory();
const page = (rev) => [details("parked", { "data-rev": rev }, [new El("div", { id: "k-81" })])];
load(page("p1"), store);
let p = load(page("p2"), store, { hash: "#k-81" });
assert.ok(p.get("parked").open && p.marked("parked"), "the link opens it, marked");
p.click(p.summary("parked"));
assert.strictEqual(p.get("parked").open, false);
p = load(page("p2"), store);
assert.ok(!p.marked("parked"), "seen before it was closed");
""")


BOARD_HARNESS = """
const store = { "fr-board:/page.html": JSON.stringify({ open: [], y: 600 }) };
const storage = { getItem: (k) => (k in store ? store[k] : null), setItem: () => {} };
const body = new El("body", { "data-scope": "s", "data-refresh": "0" });
const p = openPage(body, %s, { hash: %s, navigation: %s, state: %s, storage: storage,
  loaded: false });
const before = p.window.scrollY;
p.ready();
console.log(JSON.stringify([before, p.window.scrollY]));
"""


@needs_node
@pytest.mark.parametrize(
    ("hash_", "navigation", "after"),
    [
        ("", "navigate", 600),
        ("#wave-time-2", "navigate", 0),
        ("#inspect=widgets%233", "navigate", 0),
        ("#wave-time-2&inspect=widgets%233", "reload", 650),
        ("#wave-time-2", "back_forward", 650),
    ],
)
def test_batches_restores_its_scroll_once_the_shell_has_reopened_the_blocks(
    hash_: str, navigation: str, after: int
) -> None:
    """Review p1-r4: the shell's script reopens remembered blocks after the page's own runs,
    so the saved position is applied on DOMContentLoaded. On a visit an anchor or an
    inspected issue wins over it; a return to the page (a reload, a step back) restores the
    position its history entry kept (spec 2026-12-batch-triage-interactions R9)."""
    from fr.triage.kanban_render import SCRIPT

    program = BOARD_HARNESS % (
        json.dumps(ADDRESS_SCRIPT + SCRIPT),
        json.dumps(hash_),
        json.dumps(navigation),
        json.dumps(None if navigation == "navigate" else {"fr": 1, "y": 650}),
    )
    assert json.loads(run_node(DOM + program)) == [0, after]

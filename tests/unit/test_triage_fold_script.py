"""Remembered sections (spec 2026-12-batch-triage-shell R7-R9): `fold(items=)` and
`FOLD_SCRIPT`, run under node against stub elements and a stub storage."""

from __future__ import annotations

import json
import os
import shutil
import subprocess

import pytest
from fr.triage.components import FOLD_SCRIPT, fold, rev

needs_node = pytest.mark.skipif(
    shutil.which("node") is None and not os.environ.get("CI"),
    reason="node is not installed (CI always runs it: a missing node there fails)",
)


def test_fold_items_write_a_rev_equal_for_the_same_set_in_any_order() -> None:
    a = fold("s", "S", 2, "", items=["x#1", "y#2"])
    b = fold("s", "S", 2, "", items=["y#2", "x#1", "x#1"])
    c = fold("s", "S", 2, "", items=["x#1", "y#3"])
    assert f'data-rev="{rev(["x#1", "y#2"])}"' in a
    assert a == b and a != c
    assert "data-rev" not in fold("s", "S", 2, "")


# A small DOM: elements with attributes, children, `open`, `closest` over the selectors the
# script uses, a document, a window and a storage. `load` runs the script once in a fresh
# context, as a page load does.
HARNESS = """
const vm = require("vm");
const assert = require("assert");
const SCRIPT = %s;
class El {
  constructor(tag, attrs, kids) {
    this.tagName = tag.toUpperCase(); this.attrs = Object.assign({}, attrs || {});
    this.id = this.attrs.id || ""; this.className = this.attrs.class || "";
    this.open = "open" in this.attrs; this.children = []; this.parentElement = null;
    this.textContent = "";
    const self = this;
    this.classList = { contains: (c) => (" " + self.className + " ").indexOf(" " + c + " ") >= 0 };
    (kids || []).forEach((k) => this.appendChild(k));
  }
  appendChild(k) { k.parentElement = this; this.children.push(k); return k; }
  removeChild(k) { this.children = this.children.filter((c) => c !== k); k.parentElement = null; }
  getAttribute(n) { return n in this.attrs ? this.attrs[n] : null; }
  hasAttribute(n) { return n in this.attrs; }
  get firstElementChild() { return this.children[0] || null; }
  all() { return this.children.reduce((acc, c) => acc.concat([c], c.all()), []); }
  matches(sel) {
    return sel.split(",").some((one) => {
      one = one.trim();
      if (one[0] === ".") { return this.classList.contains(one.slice(1)); }
      const m = /^([a-z]+)(\\[([a-z-]+)\\])?$/.exec(one);
      return this.tagName === m[1].toUpperCase() && (!m[3] || this.hasAttribute(m[3]));
    });
  }
  querySelector(sel) { return this.all().find((e) => e.matches(sel)) || null; }
  closest(sel) {
    for (let n = this; n; n = n.parentElement) { if (n.matches(sel)) { return n; } }
    return null;
  }
  contains(x) {
    for (let n = x; n; n = n.parentElement) { if (n === this) { return true; } }
    return false;
  }
  scrollIntoView() { this.scrolled = true; }
}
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
  const body = new El("body", where, kids);
  const on = { click: [], hashchange: [] };
  const document = {
    body: body,
    querySelectorAll: (sel) => body.all().filter((e) => e.tagName === "DETAILS" && e.id),
    getElementById: (id) => body.all().find((e) => e.id === id) || null,
    createElement: (tag) => new El(tag, {}),
    addEventListener: (t, f) => on[t].push(f),
  };
  vm.runInNewContext(SCRIPT, {
    document: document, localStorage: storage, JSON: JSON, Array: Array,
    window: { addEventListener: (t, f) => on[t].push(f) },
    location: { hash: opts.hash || "", pathname: "/issues" },
    decodeURIComponent: decodeURIComponent,
  });
  return {
    get: (id) => document.getElementById(id),
    marked: (id) => !!document.getElementById(id).firstElementChild.querySelector(".changed"),
    click: (el) => {
      const e = { target: el, defaultPrevented: false,
                  preventDefault() { this.defaultPrevented = true; } };
      on.click.forEach((f) => f(e));
      return e;
    },
    summary: (id) => document.getElementById(id).firstElementChild.firstElementChild,
  };
}
"""


def _node(scenario: str) -> None:
    program = HARNESS % json.dumps(FOLD_SCRIPT) + scenario
    done = subprocess.run(
        ["node", "-e", program], capture_output=True, text=True, timeout=30, check=False
    )
    assert done.returncode == 0, done.stderr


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
        assert bool(marked) == (not id_.startswith("debt")), id_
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


def test_next_up_shows_ten_rows_and_every_other_behind_show_all() -> None:
    import re

    from fr.triage.render import render_overview

    from tests.unit.triage_board_fixtures import batch, facts, issue, j, judgements

    f = facts([issue(n) for n in range(1, 15)])
    jd = judgements(
        {f"widgets#{n}": j(1, kind="defect") for n in range(1, 15)},
        [batch(f"b{n:02}", [n], wave=1) for n in range(1, 15)],
    )
    page = render_overview(f, jd)
    section = page[
        page.index('id="next-up"') : page.index("</details>", page.index('id="next-up-all"'))
    ]
    head, rest = section.split('<details id="next-up-all"', 1)
    shown, hidden = re.findall(r'data-next="batch"', head), re.findall(r'data-next="batch"', rest)
    total = len(shown) + len(hidden)
    assert len(shown) == 10 and total == 14, "no row is dropped"
    assert f"<summary>Show all {total}</summary>" in rest and "data-remember" in rest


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
const vm = require("vm");
const scrolls = [], loaded = [];
const store = { "fr-board:/b.html": JSON.stringify({ open: [], y: 600 }) };
const document = {
  body: { dataset: { scope: "s", refresh: "0" } },
  querySelectorAll: () => [], getElementById: () => null,
  addEventListener: (t, f) => { if (t === "DOMContentLoaded") { loaded.push(f); } },
};
const window = { scrollY: 0, scrollTo: (x, y) => scrolls.push(y), addEventListener: () => {} };
vm.runInNewContext(%s, {
  document: document, window: window, JSON: JSON, Array: Array, Number: Number,
  parseInt: parseInt, setTimeout: () => 0,
  location: { pathname: "/b.html", hash: %s, reload: () => {} },
  localStorage: { getItem: (k) => (k in store ? store[k] : null), setItem: () => {} },
});
const before = scrolls.slice();
loaded.forEach((f) => f());
console.log(JSON.stringify([before, scrolls]));
"""


@needs_node
@pytest.mark.parametrize(("hash_", "after"), [("''", [600]), ("'#wave-time-2'", [])])
def test_batches_restores_its_scroll_once_the_shell_has_reopened_the_blocks(
    hash_: str, after: list[int]
) -> None:
    """Review p1-r4: the shell's script reopens remembered blocks after the page's own runs,
    so the saved position is applied on DOMContentLoaded, and not over a hash link."""
    from fr.triage.kanban_render import SCRIPT

    done = subprocess.run(
        ["node", "-e", BOARD_HARNESS % (json.dumps(SCRIPT), hash_)],
        capture_output=True, text=True, timeout=30, check=False,
    )  # fmt: skip
    assert done.returncode == 0, done.stderr
    assert json.loads(done.stdout) == [[], after]

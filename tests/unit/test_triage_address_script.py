"""The one owner of the address after `#` (spec 2026-12-batch-triage-interactions R8, R9, R19):
`ADDRESS_SCRIPT` under node, with a history that pushes, replaces, goes back and forward."""

from __future__ import annotations

import json
import re

from fr.triage.inspector import ADDRESS_SCRIPT

from tests.unit.node_dom import DOM, needs_node, run_node

# `load(hash, opts)`: a page with a link to `#batch-x`, opened with the address script. `log`
# holds what it announced: `anchor:<id>` and `state:<how>:<inspected>`.
HARNESS = """
const ADDRESS = %s;
function load(hash, opts) {
  opts = Object.assign({ hash: hash, loaded: false }, opts || {});
  const link = new El("a", { href: "#batch-x", id: "to-x" });
  link.hash = "#batch-x"; link.pathname = "/page.html";
  const p = openPage(new El("body", {}, [link, new El("div", { id: "batch-x" })]), ADDRESS, opts);
  const A = p.context.frAddress;
  p.A = A;
  p.log = [];
  p.document.addEventListener("fr:anchor", (e) => p.log.push("anchor:" + e.detail.id));
  p.document.addEventListener("fr:state", (e) => p.log.push("state:" + e.detail.how + ":" +
    A.value("inspect")));
  p.ready();
  p.link = link;
  p.marked = () => !!p.history.state && p.history.state.fr === 1;
  return p;
}
const same = (a, b, why) => assert.strictEqual(JSON.stringify(a), JSON.stringify(b), why);
"""


def _node(scenario: str) -> None:
    run_node(DOM + HARNESS % json.dumps(ADDRESS_SCRIPT) + scenario)


def test_the_address_script_is_the_first_of_every_page_and_the_only_one_to_read_the_hash() -> None:
    from tests.unit.test_triage_shell import six

    for key, page in six().items():
        code = re.findall(r"<script>(.*?)</script>", page, re.S)
        assert code[0] == ADDRESS_SCRIPT, key
        for other in code[1:]:
            for word in ("location.hash", "hashchange", "popstate", "pushState", "replaceState"):
                assert word not in other, (key, word)


@needs_node
def test_it_reads_and_writes_the_anchor_and_the_pairs_percent_encoded() -> None:
    _node("""
const p = load("#batch-x&inspect=super-fr%232311&stage=pr-ready,in-progress&q=a%26b%3Dc");
assert.strictEqual(p.A.anchor(), "batch-x");
assert.strictEqual(p.A.value("inspect"), "super-fr#2311");
same(p.A.values("stage"), ["pr-ready", "in-progress"]);
assert.strictEqual(p.A.value("q"), "a&b=c");
assert.strictEqual(p.A.values("nothing"), null);
p.A.write({ inspect: ["o/r#7, é"], stage: null }, "replace");
assert.strictEqual(p.location.hash, "#inspect=o%2Fr%237%2C%20%C3%A9&q=a%26b%3Dc",
  "the anchor is dropped, a removed name goes, a value is encoded whole");
assert.strictEqual(p.A.value("inspect"), "o/r#7, é");
const bad = load("#%E0%A4%A&inspect=k&x=%E0%A4%A");
assert.strictEqual(bad.A.anchor(), "", "an anchor that does not decode is left out");
assert.strictEqual(bad.A.value("inspect"), "k");
assert.strictEqual(bad.A.values("x"), null, "so is a pair");
""")


@needs_node
def test_a_followed_link_is_marked_gets_the_state_and_announces_its_anchor_once() -> None:
    _node("""
const p = load("");
assert.ok(p.marked(), "the first entry is marked on load");
p.A.write({ inspect: ["k#1"], stage: ["a"] }, "push");
p.log.length = 0;
p.go("#batch-x");
assert.strictEqual(p.location.hash, "#batch-x&inspect=k%231&stage=a",
  "the current state follows the anchor");
assert.ok(p.marked(), "the new entry is marked");
same(p.log, ["anchor:batch-x"]);
same(p.entries().length, 3);
p.go("#inspect=k%232");  // an address typed over: its own state wins
same(p.log, ["anchor:batch-x", "state:link:k#2"]);
""")


@needs_node
def test_an_address_typed_over_that_carries_a_state_is_announced_and_names_its_pairs() -> None:
    """The filter bar takes the state of an address followed or typed over (R17): the script
    says so even when the inspected issue stays the same, and lists the address's names."""
    _node("""
const p = load("#stage=a&inspect=k%231");
same(p.A.names(), ["stage", "inspect"]);
p.log.length = 0;
p.go("#size=S&inspect=k%231");
same(p.log, ["state:link:k#1"], "announced, the issue unchanged");
same(p.A.names(), ["size", "inspect"]);
p.go("#batch-x");
same(p.log, ["state:link:k#1", "anchor:batch-x"], "an anchor alone keeps the state");
same(p.A.names(), ["size", "inspect"]);
""")


@needs_node
def test_back_and_forward_take_only_the_inspected_issue_and_keep_the_filters() -> None:
    _node("""
const p = load("");
p.A.write({ stage: ["a"] }, "replace");
p.A.write({ inspect: ["k#1"] }, "push");
p.A.write({ stage: ["b"] }, "replace");  // a filter changed while the issue was open
p.log.length = 0;
p.back();
assert.strictEqual(p.location.hash, "#stage=b", "Back closes and keeps the filter");
same(p.log, ["state:history:"], "no anchor is announced");
p.forward();
assert.strictEqual(p.A.value("inspect"), "k#1");
same(p.A.values("stage"), ["b"]);
same(p.log, ["state:history:", "state:history:k#1"]);
assert.strictEqual(p.window.scrollY, 0, "nothing moves the page");
""")


@needs_node
def test_back_to_an_anchor_entry_reveals_nothing_and_a_second_activation_announces_again() -> None:
    _node("""
const p = load("#batch-x");
same(p.log, ["anchor:batch-x"], "on load, once the page's scripts ran");
p.click(p.link);
same(p.log, ["anchor:batch-x", "anchor:batch-x"], "the same anchor again is announced again");
p.click(p.link, { metaKey: true });
p.click(p.link, { button: 1 });
assert.strictEqual(p.log.length, 2, "a modified activation is the browser's");
p.A.write({ inspect: ["k#1"] }, "push");
assert.strictEqual(p.location.hash, "#inspect=k%231", "the open drops the anchor");
p.back();
assert.strictEqual(p.location.hash, "#batch-x");
same(p.log, ["anchor:batch-x", "anchor:batch-x", "state:history:"]);
""")


@needs_node
def test_a_reload_or_a_return_announces_the_anchor_and_keeps_the_readers_position() -> None:
    _node("""
for (const how of ["reload", "back_forward"]) {
  const p = load("#batch-x&inspect=k%231",
    { navigation: how, state: { fr: 1, opened: 1, y: 40 } });
  same(p.log, ["anchor:batch-x"], how);
  assert.ok(p.A.returned);
  assert.strictEqual(p.window.scrollY, 40, "the reader's position wins over the anchor's");
  const { n, ...kept } = p.history.state;
  same(kept, { fr: 1, opened: 1, y: 40 }, "the entry keeps its mark");
  assert.strictEqual(typeof n, "string", "and is told apart from any other entry");
}
assert.ok(!load("#batch-x").A.returned);
""")


@needs_node
def test_the_position_is_kept_while_the_page_is_alive_and_restored_on_a_return() -> None:
    _node("""
let p = load("");
assert.strictEqual(p.history.scrollRestoration, "manual", "Back and Forward move nothing");
p.A.write({ inspect: ["k#1"] }, "push");
p.scroll(300);
p.settle();
p.hide();  // as in Chrome, a write made while the page is left is lost
const left = p.history.state;
const { n, ...kept } = left;
assert.strictEqual(typeof n, "string", "each entry is told apart from any other");
same(kept, { fr: 1, opened: 1, y: 300, s: { o: [], c: [] } },
  "kept with the entry, its mark and its sections as it scrolled");
for (const how of ["reload", "back_forward"]) {
  p = load("#inspect=k%231", { navigation: how, state: left });
  assert.strictEqual(p.window.scrollY, 300, how + " restores it");
}
p = load("#inspect=k%231", { state: left });
assert.strictEqual(p.window.scrollY, 0, "another visit does not");
p = load("");
p.window.scrollY = 120;
p.click(p.link, { metaKey: true });  // a link to another page, scrolled just before
assert.strictEqual(p.history.state.y, 120, "activating a link keeps the position at once");
""")


@needs_node
def test_the_position_is_set_again_at_load_unless_the_reader_moved_meanwhile() -> None:
    _node("""
let p = load("", { navigation: "back_forward", state: { fr: 1, y: 300 } });
p.window.scrollY = 298;  // a font came in and the browser kept the lines' shift
p.fireWindow("load");
assert.strictEqual(p.window.scrollY, 300, "set again");
p = load("", { navigation: "reload", state: { fr: 1, y: 300 } });
p.fireWindow("wheel");
p.window.scrollY = 500;
p.fireWindow("load");
assert.strictEqual(p.window.scrollY, 500, "the reader's own move wins");
p = load("", { state: { fr: 1, y: 300 } });
p.window.scrollY = 40;
p.fireWindow("load");
assert.strictEqual(p.window.scrollY, 40, "a visit restores nothing");
""")


@needs_node
def test_no_entry_of_the_page_restores_a_position_so_forward_moves_nothing() -> None:
    _node("""
const p = load("");
p.A.write({ inspect: ["k#1"] }, "push");
assert.strictEqual(p.history.scrollRestoration, "manual", "the entry the open pushed");
p.window.scrollY = 500;
p.back();
p.window.scrollY = 700;  // the reader moved on after the close
p.forward();
assert.strictEqual(p.window.scrollY, 700, "Forward moves nothing");
p.go("#batch-x");  // a link followed: the browser's own entry
assert.strictEqual(p.history.scrollRestoration, "manual");
p.window.scrollY = 900;
p.back();
p.forward();
assert.strictEqual(p.window.scrollY, 900);
""")


@needs_node
def test_closing_goes_back_only_from_the_entry_the_open_pushed() -> None:
    _node("""
let p = load("");
p.A.write({ inspect: ["k#1"] }, "push");
p.A.write({ inspect: ["k#2"] }, "replace");
same(p.entries(), ["", "#inspect=k%232"], "moving to another issue adds no step");
p.A.write({ inspect: null }, "close");
p.settle();
same([p.at(), p.location.hash], [0, ""], "closed by going back");
same(p.log, [], "the close was fr's own: nothing to announce");

p = load("#inspect=k%231");  // a page opened at the address
p.A.write({ inspect: null }, "close");
p.settle();
same([p.entries(), p.at()], [[""], 0], "replaced in place");

p = load("");
p.A.write({ inspect: ["k#1"] }, "push");
p.go("#batch-x");  // an anchor followed meanwhile
p.A.write({ inspect: null }, "close");
p.settle();
same([p.entries(), p.at()], [["", "#inspect=k%231", ""], 2], "replaced, not back");
""")

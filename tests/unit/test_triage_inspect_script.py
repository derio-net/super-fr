"""The inspector and its keys (spec 2026-12-batch-triage-interactions R1-R3, R6-R12):
`INSPECT_SCRIPT` after `ADDRESS_SCRIPT`, under node, on a stub page with a layout in which the
page's items move down by a tenth of their height on the page while the docked inspector
narrows it."""

from __future__ import annotations

import json
import re

from fr.triage.components import PAGE_SCRIPT
from fr.triage.history import SCRIPT as HISTORY_SCRIPT
from fr.triage.inspector import ADDRESS_SCRIPT, INSPECT_CSS, INSPECT_SCRIPT
from fr.triage.kanban_render import SCRIPT as BATCHES_SCRIPT

from tests.unit.node_dom import DOM, needs_node, run_node

# A page: the top bar, then rows k1 and k2 (each with its number link and title, its record
# without the heading and the source line), links to k2, k3 and k5 (one twice in a row), a
# closed fold holding k9, a hidden link to k8, a link with no record (n#1), the templates of
# k2, k3, k4, k5, k8 and k9, and the page's one source line.
HARNESS = """
const SCRIPT = %s;
function record(k) {
  return new El("div", { class: "detail record" }, [
    Object.assign(new El("h2", { class: "record-title" }), { textContent: "title " + k }),
    new El("a", { href: "https://forge/o/r/issues/2", "data-inspect": "k2" }),
  ]);
}
function row(k, y) {
  const num = new El("a", { class: "num", href: "https://forge/" + k, "data-inspect": k });
  const title = Object.assign(new El("span", { class: "title" }), { textContent: "title " + k });
  const held = new El("div", { class: "detail record", "data-src": "forge facts" },
    [new El("a", { href: "https://forge/o/r/issues/2", "data-inspect": "k2" })]);
  const r = new El("details", { class: "row", "data-inspect": k },
    [new El("summary", {}, [num, title]), held]);
  r.y = y; num.y = y; r.firstElementChild.y = y;
  return r;
}
function link(k, y, attrs) {
  const a = new El("a", Object.assign({ href: "https://forge/" + k, "data-inspect": k }, attrs));
  a.y = y;
  return a;
}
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
  const nav = new El("nav", { class: "pages" }, [new El("a", { href: "issues.html" })]);
  const bar = new El("div", { class: "topbar" }, [new El("div", { class: "topbar-in" }, [nav])]);
  const fold = new El("details", { id: "fold", class: "fold" },
    [new El("summary", {}), link("k9", 900)]);
  const search = new El("input", { type: "search" });
  const main = new El("main", {}, [search, row("k1", 100), row("k2", 200), link("k2", 300),
    link("k2", 310), fold, link("k8", 950, { hidden: "" }), link("k3", 1000),
    link("n#1", 1100), link("k5", 1200)].concat(opts.extra || []));
  const tpls = ["k2", "k3", "k5", "k8", "k9", "k4"].map((k) =>
    new El("template", { "data-record": k }, [record(k)]));
  const line = Object.assign(new El("p", { class: "record-src" }),
    { textContent: "Read from the facts." });
  tpls.push(new El("template", { "data-record-src": "forge facts" }, [line]));
  const where = { "data-scope": opts.scope || "o/r", "data-page": opts.page || "overview" };
  const body = new El("body", where, [bar, main].concat(tpls));
  const p = openPage(body, SCRIPT, Object.assign({
    storage: memory(), height: 1600,
    shift: (d, el) => (d.body.classList.contains("inspecting") ? Math.round(el.y / 10) : 0),
  }, opts));
  if (!p.window.scrollY) { p.window.scrollY = 50; }
  p.panel = () => body.querySelector("aside.inspector");
  p.open = () => !p.panel().hidden;
  p.shows = () => {
    const t = p.panel().querySelector(".record-title");
    return t ? t.textContent : null;
  };
  p.top = (el) => el.getBoundingClientRect().top;
  const keyed = (k) => (n) => n.getAttribute("data-inspect") === k;
  p.links = (k) => main.querySelectorAll("a[data-inspect]").filter(keyed(k));
  p.row = (k) => main.querySelectorAll("details.row").find(keyed(k));
  p.edge = () => body.querySelector("div.insp-edge");
  p.button = (cls) => body.querySelector("button." + cls);
  p.body = () => body.querySelector("div.insp-body");
  p.pos = () => p.panel().querySelector("span.insp-pos").textContent;
  p.search = search;
  p.main = main;
  p.bar = bar;
  return p;
}
"""


def _node(scenario: str, script: str = ADDRESS_SCRIPT + INSPECT_SCRIPT) -> None:
    run_node(DOM + HARNESS % json.dumps(script) + scenario)


# ---------------------------------------------------------------- the panel (R1-R3, R6-R9)


@needs_node
def test_a_plain_activation_opens_and_a_modified_one_or_one_with_no_record_is_the_browsers() -> (
    None
):
    _node("""
const p = load();
assert.ok(!p.open(), "nothing is shown until an issue is chosen");
for (const init of [{ metaKey: true }, { ctrlKey: true }, { shiftKey: true }, { altKey: true },
                    { button: 1 }]) {
  assert.ok(!p.click(p.links("k3")[0], init).defaultPrevented && !p.open(), JSON.stringify(init));
}
assert.ok(!p.click(p.links("n#1")[0]).defaultPrevented && !p.open(), "no record: the forge");
let e = p.click(p.links("k3")[0]);
assert.ok(e.defaultPrevented && p.open());
assert.strictEqual(p.shows(), "title k3");
assert.strictEqual(p.location.hash, "#inspect=k3");
const summary = p.row("k1").firstElementChild;
e = p.click(summary);
assert.ok(e.defaultPrevented && !p.row("k1").open, "a row opens in the inspector, not in place");
assert.strictEqual(p.shows(), "title k1");
assert.ok(p.row("k1").classList.contains("inspected"));
assert.strictEqual(p.row("k1").getAttribute("aria-current"), "true");
assert.ok(!p.links("k3")[0].classList.contains("inspected"), "the mark moved with it");
""")


@needs_node
def test_the_used_item_keeps_its_height_on_open_change_close_and_drag() -> None:
    _node("""
const p = load();
const k3 = p.links("k3")[0], k5 = p.links("k5")[0];
const was = p.top(k3);
p.click(k3);
assert.strictEqual(p.top(k3), was, "open: the page narrowed under it, the item did not move");
assert.strictEqual(p.window.scrollY, 150);
const k5was = p.top(k5);
p.click(k5);
assert.strictEqual(p.top(k5), k5was, "change");
p.edge().fire("pointerdown", { pointerId: 1, preventDefault() {} });
p.edge().fire("pointermove", { clientX: 1000 });
p.edge().fire("pointerup", {});
assert.strictEqual(p.top(k5), k5was, "drag");
p.button("insp-close").click();
assert.strictEqual(p.top(k5), k5was, "close");
p.click(k3);
p.window.scrollY = 1300;  // the reader went on: k3 is above the window, k5 in it
const k5now = p.top(k5);
p.button("insp-close").click();
assert.strictEqual(p.top(k5), k5now, "an item out of the window gives its part to one in it");
""")


@needs_node
def test_closing_holds_and_focuses_the_item_used_not_the_first_of_its_key() -> None:
    _node("""
const p = load({ extra: [link("k3", 1250)] });
const second = p.links("k3")[1];
second.focus();
const was = p.top(second);
p.click(second);
assert.strictEqual(p.top(second), was, "open");
p.key(p.document.body, "Escape");
assert.ok(focused === second, "the focus goes back to the item used");
assert.strictEqual(p.top(second), was, "close");
""")


@needs_node
def test_a_drag_and_a_run_of_keys_keep_the_item_where_it_was_when_they_began() -> None:
    _node("""
// Each 16px of width moves the item 0.48px: a browser scrolls in whole pixels.
const shift = (d, el) => (d.body.classList.contains("inspecting")
  ? el.y * parseInt(d.documentElement.style.props["--insp-w"], 10) / 40000 : 0);
const p = load({ shift: shift });
const k5 = p.links("k5")[0];
p.click(k5);
const was = p.top(k5);
p.edge().fire("pointerdown", { pointerId: 1, preventDefault() {} });
for (let x = 944; x > 700; x -= 16) { p.edge().fire("pointermove", { clientX: x }); }
p.edge().fire("pointerup", {});
assert.ok(Math.abs(p.top(k5) - was) < 1, "drag: " + (p.top(k5) - was));
const then = p.top(k5);
for (let i = 0; i < 16; i += 1) { p.key(p.edge(), "ArrowRight"); }
assert.ok(Math.abs(p.top(k5) - then) < 1, "keys: " + (p.top(k5) - then));
""")


@needs_node
def test_a_return_through_the_history_reveals_the_issue_and_keeps_the_readers_position() -> None:
    _node("""
const p = load({ hash: "#inspect=k9", navigation: "back_forward", state: { fr: 1, y: 700 } });
assert.ok(p.get("fold").open, "the section around it opens, as on a visit");
assert.ok(!p.links("k9")[0].scrolled && p.window.scrollY === 700, "the reader's place wins");
assert.ok(p.shows() === "title k9" && p.pos() !== "not in the list");
""")


@needs_node
def test_an_anchor_followed_over_the_covering_inspector_shows_its_target() -> None:
    _node("""
let p = load({ width: 390 });
p.click(p.links("k3")[0]);
p.go("#fold");  // a link in the record to a part of the page
assert.ok(!p.open() && !p.main.hasAttribute("inert"), "below 900px the inspector closes");
assert.strictEqual(p.location.hash, "#fold", "the address keeps the anchor");
p.back();
assert.ok(p.open() && p.shows() === "title k3", "and Back brings the issue back");
p = load();
p.click(p.links("k3")[0]);
p.button("insp-full").click();
p.go("#fold");
assert.ok(p.open() && !p.document.body.classList.contains("inspect-full"),
  "full width gives the page back and stays open");
p = load({ width: 390, hash: "#fold&inspect=k3" });
assert.ok(p.open(), "the anchor a load announces leaves the issue its address names open");
""")


@needs_node
def test_opening_an_issue_after_an_anchor_drops_it_from_the_address_on_every_page() -> None:
    """S2 (The address): opening is a change the reader makes, so the anchor goes (p1-r18's
    fix must not keep it); a fresh visit to an address with both an anchor and an issue opens
    the issue and the sections around the anchor."""
    _node("""
for (const page of ["overview", "issues", "history", "operations"]) {
  let p = load({ page: page });
  p.go("#fold");
  p.click(p.links("k3")[0]);
  assert.strictEqual(p.location.hash, "#inspect=k3", page);
  p = load({ page: page, hash: "#fold&inspect=k9" });
  assert.ok(p.open() && p.shows() === "title k9", page + ": the issue the address names");
  assert.ok(p.get("fold").open, page + ": the sections around the anchor");
  assert.strictEqual(p.location.hash, "#fold&inspect=k9", page);
}
""")


@needs_node
def test_in_full_width_the_covered_page_takes_no_focus_and_slash_leaves_full_width() -> None:
    _node("""
const p = load();
p.click(p.links("k3")[0]);
p.button("insp-full").click();
assert.ok(p.main.hasAttribute("inert") && !p.bar.hasAttribute("inert"),
  "the page behind is out of reach, the top bar above the panel is not");
assert.ok(p.key(p.document.body, "/").defaultPrevented && focused === p.search);
assert.ok(!p.document.body.classList.contains("inspect-full") && !p.main.hasAttribute("inert"),
  "/ leaves full width first");
p.button("insp-full").click();
p.key(p.document.body, "j");
assert.ok(p.shows() === "title k5" && focused === p.body(), "j keeps the focus in the panel");
""")


@needs_node
def test_a_temporary_narrow_window_keeps_the_width_the_reader_chose() -> None:
    _node("""
const store = memory({ "fr-triage:o/r:inspector": "1008" });
const p = load({ storage: store });
p.click(p.links("k3")[0]);
p.resize(950);
assert.strictEqual(p.edge().getAttribute("aria-valuenow"), "665");
p.resize(1440);
assert.strictEqual(p.edge().getAttribute("aria-valuenow"), "1008");
assert.strictEqual(store.data["fr-triage:o/r:inspector"], "1008");
""")


@needs_node
def test_when_the_covering_view_ends_the_item_stepped_to_is_brought_into_the_window() -> None:
    _node("""
// A window 300px high: k5, three stops on from k1, is below it.
const walk = (p) => {
  p.click(p.row("k1").firstElementChild);
  for (let i = 0; i < 3; i += 1) { p.key(p.document.body, "j"); }
  assert.strictEqual(p.shows(), "title k5");
};
let p = load({ width: 390, height: 300 });
walk(p);
const k5 = p.links("k5")[0];
assert.ok(!k5.scrolled, "the covered page does not move under the panel");
p.key(p.document.body, "Escape");
assert.ok(k5.scrolled && focused === k5, "Esc: the item is brought in and takes the focus");
p = load({ height: 300 });
p.click(p.row("k1").firstElementChild);
p.button("insp-full").click();
for (let i = 0; i < 3; i += 1) { p.key(p.document.body, "j"); }
p.button("insp-full").click();
assert.ok(p.links("k5")[0].scrolled, "leaving full width");
p = load({ width: 390, height: 300 });
walk(p);
p.resize(1440);
assert.ok(p.links("k5")[0].scrolled, "widening the window from below 900px");
p = load({ height: 300 });
p.click(p.row("k1").firstElementChild);
p.button("insp-full").click();
for (let i = 0; i < 3; i += 1) { p.key(p.document.body, "j"); }
p.go("#fold");
assert.ok(!p.links("k5")[0].scrolled, "an anchor followed shows its own target");
p = load({ width: 390 });
p.click(p.row("k1").firstElementChild);
p.key(p.document.body, "Escape");
assert.ok(!p.row("k1").firstElementChild.scrolled, "an item in the window stays where it is");
""")


@needs_node
def test_an_issue_forward_reopens_uses_the_item_it_was_last_opened_from() -> None:
    _node("""
const p = load({ extra: [link("k3", 1250)] });
const second = p.links("k3")[1];
p.click(second);
assert.strictEqual(p.pos(), "5 of 5");
p.key(p.document.body, "Escape");
p.settle();
p.forward();
assert.ok(p.open() && p.pos() === "5 of 5", "the same occurrence: " + p.pos());
p.key(p.document.body, "Escape");
assert.ok(focused === second, "and the focus goes back to it");
""")


@needs_node
def test_opening_the_issue_shown_from_another_occurrence_moves_to_it() -> None:
    _node("""
const p = load({ extra: [link("k3", 1250)] });
p.click(p.links("k3")[0]);
assert.strictEqual(p.pos(), "3 of 5");
p.click(p.links("k3")[1]);
assert.strictEqual(p.pos(), "5 of 5", "the occurrence the reader chose");
assert.strictEqual(p.entries().length, 2, "no step for it in the history");
p.key(p.document.body, "Escape");
p.settle();
p.click(p.links("k3")[1]);
assert.ok(p.open() && p.pos() === "5 of 5", "the item last shown opens again once closed");
""")


@needs_node
def test_the_position_follows_a_section_that_opens_or_closes() -> None:
    _node("""
const p = load();
p.click(p.links("k3")[0]);
assert.strictEqual(p.pos(), "3 of 4");
p.get("fold").open = true;
p.document.dispatchEvent({ type: "toggle" });
assert.strictEqual(p.pos(), "4 of 5", "k9 in the opened section is now before it");
""")


@needs_node
def test_back_reopens_each_issue_from_the_item_last_used_for_it() -> None:
    _node("""
const p = load({ extra: [link("k3", 1250), link("k4", 1300)] });
p.click(p.links("k3")[1]);
assert.strictEqual(p.pos(), "5 of 6");
p.go("#fold");  // an anchor followed: the inspector stays open beside the page
p.key(p.document.body, "j");
assert.strictEqual(p.shows() + " " + p.pos(), "title k4 6 of 6");
p.back();
assert.strictEqual(p.shows() + " " + p.pos(), "title k3 5 of 6", "k3's own last item");
""")


@needs_node
def test_back_or_forward_moves_the_covered_page_only_after_a_step_or_a_resize() -> None:
    _node("""
let p = load({ width: 390, height: 300 });
const k5 = p.links("k5")[0];
p.click(k5);
p.key(p.document.body, "Escape");
p.settle();
assert.ok(!k5.scrolled, "Esc with no step: the page does not move");
p.forward();
p.back();
assert.ok(!k5.scrolled && !p.open(), "nor does Back");
p = load({ width: 390, height: 300 });
p.click(p.links("k3")[0]);
p.key(p.document.body, "j");
p.back();
assert.ok(p.links("k5")[0].scrolled, "after a step, Back brings the item in");
p = load({ width: 390, height: 300 });
const k3 = p.links("k3")[0];
p.click(k3);
p.resize(380);
p.back();
assert.ok(k3.scrolled, "after a resize too");
""")


@needs_node
def test_narrowing_the_window_below_900px_moves_the_focus_into_the_inspector() -> None:
    _node("""
const p = load();
const k3 = p.links("k3")[0];
k3.focus();
p.click(k3);
assert.ok(focused === k3);
p.resize(390);
assert.ok(p.main.hasAttribute("inert") && focused === p.body(), "not left on the covered page");
""")


@needs_node
def test_opening_pushes_one_entry_next_replaces_it_and_closing_goes_back() -> None:
    _node("""
let p = load();
p.click(p.links("k3")[0]);
p.click(p.links("k5")[0]);
p.button("insp-next").click();
assert.strictEqual(p.entries().length, 2, "one step for the open, none for the moves");
p.button("insp-close").click();
p.settle();
assert.deepStrictEqual([p.at(), p.location.hash, p.open()], [0, "", false]);
p = load({ hash: "#inspect=k3" });
assert.ok(p.open() && p.shows() === "title k3", "an address opens it");
p.key(p.document.body, "Escape");
p.settle();
assert.deepStrictEqual([p.entries(), p.open()], [[""], false], "closed in place");
p = load();
p.click(p.links("k3")[0]);
p.back();
assert.ok(!p.open(), "the browser's Back closes");
p.forward();
assert.ok(p.open() && p.shows() === "title k3", "and Forward opens it again");
""")


@needs_node
def test_an_unknown_key_says_so_and_links_to_issues() -> None:
    _node("""
const p = load({ hash: "#inspect=gone%231" });
assert.ok(p.open());
const note = p.panel().querySelector("p.insp-missing");
assert.ok(note && note.children[0].textContent === "gone#1");
const to = p.panel().querySelectorAll("a")
  .find((a) => a.textContent === "Look for it on the Issues page");
assert.strictEqual(to.getAttribute("href"), "issues.html#inspect=gone%231");
const q = load({ hash: "#inspect=gone%231", page: "issues" });
assert.ok(!q.panel().querySelectorAll("a").some((a) => a.textContent.includes("Issues page")));
const live = p.document.body.querySelector("p.insp-live");
assert.strictEqual(live.textContent, "Showing gone#1, not on this page");
assert.ok(live.parentElement === p.document.body && !p.panel().contains(live),
  "the live region is outside the panel, which is hidden until the first issue is shown");
""")


@needs_node
def test_a_rows_record_gets_its_heading_from_the_summary_and_the_pages_source_line() -> None:
    _node("""
const p = load();
p.click(p.row("k1").firstElementChild);
const rec = p.panel().querySelector("div.record");
const ref = rec.querySelector("p.record-key").children[0];
assert.deepStrictEqual([ref.tagName, ref.getAttribute("href"), ref.textContent,
  ref.getAttribute("data-inspect")], ["A", "https://forge/k1", "k1", null]);
assert.strictEqual(rec.querySelector("h2.record-title").textContent, "title k1");
assert.strictEqual(rec.children[0].className, "record-head", "the heading comes first");
assert.strictEqual(rec.querySelector("p.record-src").textContent, "Read from the facts.");
assert.ok(!p.row("k1").querySelector("div.record").querySelector("p.record-src"),
  "the row itself is left as it was");
""")


@needs_node
def test_an_address_reveals_its_issue_in_a_closed_section_and_a_reload_keeps_the_place() -> None:
    _node("""
let p = load({ hash: "#inspect=k9" });
assert.ok(p.get("fold").open && p.links("k9")[0].scrolled && p.shows() === "title k9");
assert.ok(p.get("fold").hasAttribute("data-revealed"), "marked, as every section fr opens");
p = load({ hash: "#inspect=k9", navigation: "reload", state: { fr: 1, y: 700 } });
assert.ok(p.get("fold").open && !p.links("k9")[0].scrolled && p.window.scrollY === 700,
  "a reload opens the section around it and keeps the reader's position");
assert.ok(p.shows() === "title k9" && p.pos() !== "not in the list", "and the issue");
p = load({ hash: "#inspect=k2" });
assert.ok(!p.row("k1").open, "a mention of k2 in k1's record opens nothing");
assert.ok(p.row("k2").classList.contains("inspected"));
p = load();
p.go("#inspect=k9");  // the address typed over on the open page
assert.ok(p.get("fold").open && p.shows() === "title k9", "a typed address reveals too");
p.get("fold").open = false;
p.back();
p.forward();
assert.ok(!p.get("fold").open && p.shows() === "title k9", "Forward moves nothing");
""")


@needs_node
def test_a_reload_opens_the_section_around_the_anchor_and_keeps_the_readers_position() -> None:
    _node(
        """
const p = load({ hash: "#fold", navigation: "reload", state: { fr: 1, y: 700 } });
assert.ok(p.get("fold").open, "the section the anchor opened before the reload opens again");
assert.strictEqual(p.window.scrollY, 700, "and the reader's position wins over the anchor's");
""",
        ADDRESS_SCRIPT + PAGE_SCRIPT + INSPECT_SCRIPT,
    )


@needs_node
def test_a_return_restores_the_sections_the_entry_kept_and_reveals_nothing_again() -> None:
    _node(
        """
// p1-r21: the reader closed the section the address's issue opened; a reload keeps it shut.
let p = load({ hash: "#inspect=k9" });
assert.ok(p.get("fold").open);
p.get("fold").open = false;
p.scroll(300);
p.settle();
const shut = p.history.state;
p = load({ hash: "#inspect=k9", navigation: "reload", state: shut });
assert.ok(!p.get("fold").open && p.window.scrollY === 300, "closed as the reader left it");
// The same for the section an anchor opened.
p = load({ hash: "#fold" });
assert.ok(p.get("fold").open);
p.get("fold").open = false;
p.scroll(300);
p.settle();
p = load({ hash: "#fold", navigation: "reload", state: p.history.state });
assert.ok(!p.get("fold").open && p.window.scrollY === 300, "the anchor opens nothing again");
// p1-r22: an anchor opened the section, Back left the address naming none of it.
p = load();
p.go("#fold");
assert.ok(p.get("fold").open);
p.scroll(700);
p.settle();
p.back();
const left = p.history.state;
p = load({ navigation: "reload", state: left });
assert.ok(p.get("fold").open && p.window.scrollY === 700, "open as the reader left it");
const card = p.get("fold");
assert.ok(card.hasAttribute("data-revealed"), "marked, so a page's own memory does not keep it");
""",
        ADDRESS_SCRIPT + PAGE_SCRIPT + INSPECT_SCRIPT,
    )


@needs_node
def test_a_return_restores_a_wave_row_through_its_button() -> None:
    _node(
        """
const waveRow = () => new El("tr", { class: "wave-detail", id: "wave-detail-3", hidden: "" },
  [new El("td", {}, [link("k4", 1300)])]);
const waveButton = () => new El("button", { class: "wave-toggle", "aria-controls": "wave-detail-3",
  "aria-expanded": "false" });
let detail = waveRow(), toggle = waveButton();
let p = load({ extra: [toggle, new El("table", {}, [detail])] });
toggle.click();
assert.ok(!detail.hidden);
p.scroll(400);
p.settle();
const left = p.history.state;
detail = waveRow(); toggle = waveButton();
p = load({ extra: [toggle, new El("table", {}, [detail])], navigation: "reload", state: left });
assert.ok(!detail.hidden && toggle.getAttribute("aria-expanded") === "true");
""",
        ADDRESS_SCRIPT + HISTORY_SCRIPT + INSPECT_SCRIPT,
    )


@needs_node
def test_a_reveal_opens_a_wave_row_on_history_through_its_button() -> None:
    _node(
        """
const detail = new El("tr", { class: "wave-detail", id: "wave-detail-3", hidden: "" },
  [new El("td", {}, [link("k4", 1300)])]);
const toggle = new El("button", { class: "wave-toggle", "aria-controls": "wave-detail-3",
  "aria-expanded": "false" });
const p = load({ hash: "#inspect=k4", extra: [toggle, new El("table", {}, [detail])] });
assert.ok(!detail.hidden && toggle.getAttribute("aria-expanded") === "true");
assert.strictEqual(p.shows(), "title k4");
""",
        ADDRESS_SCRIPT + HISTORY_SCRIPT + INSPECT_SCRIPT,
    )


@needs_node
def test_a_card_opened_by_a_reveal_is_not_remembered_until_the_reader_uses_it() -> None:
    _node(
        """
const store = memory();
const card = new El("details", { class: "card", id: "card-a" },
  [new El("summary", {}), link("k4", 1300)]);
const p = load({ hash: "#inspect=k4", extra: [card], storage: store });
assert.ok(card.open && card.hasAttribute("data-revealed"));
p.document.dispatchEvent({ type: "toggle" });
assert.deepStrictEqual(JSON.parse(store.data["fr-board:/page.html"]).open, []);
p.click(card.firstElementChild);
card.open = true;
p.document.dispatchEvent({ type: "toggle" });
assert.deepStrictEqual(JSON.parse(store.data["fr-board:/page.html"]).open, ["card-a"]);
""",
        ADDRESS_SCRIPT + BATCHES_SCRIPT + INSPECT_SCRIPT,
    )


@needs_node
def test_the_width_is_kept_per_scope_clamped_and_set_by_the_keys() -> None:
    _node("""
const store = memory({ "fr-triage:o/r:inspector": "2000" });
let p = load({ storage: store });
const edge = p.edge();
assert.strictEqual(edge.getAttribute("aria-valuenow"), "1008", "at most 70% of 1440px");
p.click(p.links("k3")[0]);
p.key(edge, "ArrowRight");
assert.strictEqual(store.data["fr-triage:o/r:inspector"], "992");
p.key(edge, "End");
assert.strictEqual(edge.getAttribute("aria-valuenow"), "1008");
p.key(edge, "Home");
assert.strictEqual(store.data["fr-triage:o/r:inspector"], "320", "at least 320px");
p.key(edge, "ArrowLeft", { shiftKey: true });
assert.strictEqual(p.document.documentElement.style.props["--insp-w"], "384px");
p = load({ storage: store, page: "history" });
assert.strictEqual(p.edge().getAttribute("aria-valuenow"), "384", "the width on another page");
p = load({ storage: store, scope: "o/other" });
assert.strictEqual(p.edge().getAttribute("aria-valuenow"), "480", "another scope's own");
""")


@needs_node
def test_a_width_set_by_dragging_is_kept_and_a_move_without_a_press_changes_nothing() -> None:
    _node("""
const store = memory();
const p = load({ storage: store });
p.click(p.links("k3")[0]);
const edge = p.edge();
edge.fire("pointermove", { clientX: 700 });
edge.fire("pointerup", {});
assert.strictEqual(edge.getAttribute("aria-valuenow"), "480");
assert.deepStrictEqual(store.data, {}, "nothing was dragged");
edge.fire("pointerdown", { pointerId: 1, preventDefault() {} });
edge.fire("pointermove", { clientX: 800 });
edge.fire("pointerup", {});
assert.strictEqual(store.data["fr-triage:o/r:inspector"], "640", "kept at the release");
edge.fire("pointermove", { clientX: 700 });
assert.strictEqual(edge.getAttribute("aria-valuenow"), "640", "the drag is over");
""")


@needs_node
def test_a_key_in_the_panel_opens_its_record_there_and_one_with_no_record_goes_to_the_forge() -> (
    None
):
    _node("""
const p = load();
p.click(p.links("k3")[0]);
const held = p.body().querySelector("a[data-inspect]");
held.focus();
assert.ok(p.click(held).defaultPrevented);
assert.deepStrictEqual([p.shows(), p.pos()], ["title k2", "2 of 4"]);
assert.ok(focused === p.body(), "the link is gone with its record: the focus stays in the panel");
assert.strictEqual(p.entries().length, 2, "a step in the panel adds none to the history");
p.body().appendChild(link("n#2", 0));
const lacks = p.body().querySelectorAll("a[data-inspect]")
  .find((a) => a.getAttribute("data-inspect") === "n#2");
assert.ok(!p.click(lacks).defaultPrevented && p.shows() === "title k2", "no record: the forge");
""")


@needs_node
def test_below_900px_the_whole_page_is_out_of_reach_and_from_900px_none_of_it() -> None:
    _node("""
let p = load({ width: 899 });
p.click(p.links("k3")[0]);
assert.ok(p.main.hasAttribute("inert") && p.bar.hasAttribute("inert"),
  "neither the page nor its top bar takes Tab");
assert.ok(!p.key(p.document.body, "/").defaultPrevented && focused === p.body(),
  "the search field is behind the panel");
p.key(p.document.body, "Escape");
assert.ok(!p.main.hasAttribute("inert") && !p.bar.hasAttribute("inert"));
p = load({ width: 900 });
p.click(p.links("k3")[0]);
assert.ok(p.document.body.classList.contains("inspecting"), "docked");
assert.ok(!p.main.hasAttribute("inert") && !p.bar.hasAttribute("inert"));
""")


def test_the_styles_change_at_the_width_the_script_does() -> None:
    narrow = re.search(r"NARROW = (\d+)", INSPECT_SCRIPT)
    assert narrow and f"@media (max-width: {int(narrow[1]) - 1}.98px)" in INSPECT_CSS


@needs_node
def test_a_page_with_nothing_to_inspect_gets_no_panel_and_no_keys() -> None:
    _node("""
const bar = new El("div", { class: "topbar" }, [new El("div", { class: "topbar-in" })]);
const plain = new El("a", { href: "https://forge/o/r/issues/1" });
const p = openPage(new El("body", { "data-scope": "o/r", "data-page": "operations" },
  [bar, new El("main", {}, [plain])]), SCRIPT, { storage: memory() });
assert.strictEqual(p.document.body.querySelector("aside.inspector"), null);
assert.strictEqual(p.document.body.querySelector("button.keys-btn"), null);
assert.ok(!p.click(plain).defaultPrevented && !p.key(p.document.body, "?").defaultPrevented);
""")


@needs_node
def test_a_storage_that_throws_changes_nothing() -> None:
    _node("""
const p = load({ storage: broken() });
p.click(p.links("k3")[0]);
p.key(p.edge(), "ArrowLeft");
p.key(p.document.body, "j");
assert.strictEqual(p.shows(), "title k5");
p.key(p.document.body, "Escape");
assert.ok(!p.open());
""")


@needs_node
def test_full_width_and_back_and_the_phone_view() -> None:
    _node("""
let p = load();
p.click(p.links("k3")[0]);
p.button("insp-full").click();
assert.ok(p.document.body.classList.contains("inspect-full"));
assert.strictEqual(p.button("insp-full").getAttribute("aria-pressed"), "true");
p.button("insp-full").click();
assert.ok(!p.document.body.classList.contains("inspect-full"));
p = load({ width: 390 });
const k3 = p.links("k3")[0];
k3.focus();
const at = p.window.scrollY;
p.click(k3);
assert.ok(p.document.body.classList.contains("inspect-cover"));
assert.ok(p.main.hasAttribute("inert"), "the page behind can be neither reached nor scrolled");
assert.ok(p.document.documentElement.classList.contains("inspect-cover"));
assert.ok(focused === p.panel().querySelector("div.insp-body"), "focus moves in at once");
p.button("insp-back").click();
assert.ok(!p.open() && !p.main.hasAttribute("inert"));
assert.ok(p.window.scrollY === at && focused === k3, "Back returns to the same place");
assert.ok(!k3.focusScrolls, "and the focus it returns to the item scrolls nothing");
""")


# ----------------------------------------------------------------- the keys (R10-R12)


@needs_node
def test_j_and_k_walk_the_visible_issues_one_stop_per_run_of_a_key() -> None:
    _node("""
const p = load();
const seen = () => (focused.tagName === "SUMMARY" ? focused.parentElement : focused)
  .getAttribute("data-inspect");
const order = [];
for (let i = 0; i < 6; i += 1) { p.key(p.document.body, "j"); order.push(seen()); }
assert.deepStrictEqual(order, ["k1", "k2", "k3", "k5", "k5", "k5"],
  "the number link is its row's stop, the folded k9 and hidden k8 are skipped, n#1 has no record");
p.key(p.document.body, "k");
assert.strictEqual(seen(), "k3");
assert.ok(!p.open(), "j and k move the focus while nothing is open");
""")


@needs_node
def test_with_the_inspector_open_j_k_previous_next_and_the_position_agree() -> None:
    _node("""
const p = load();
p.click(p.row("k1").firstElementChild);
const pos = () => p.panel().querySelector("span.insp-pos").textContent;
assert.strictEqual(pos(), "1 of 4");
assert.ok(p.button("insp-prev").disabled);
p.key(p.document.body, "j");
assert.deepStrictEqual([p.shows(), pos()], ["title k2", "2 of 4"]);
p.button("insp-next").click();
assert.deepStrictEqual([p.shows(), pos()], ["title k3", "3 of 4"]);
p.button("insp-prev").click();
p.key(p.document.body, "k");
assert.deepStrictEqual([p.shows(), pos()], ["title k1", "1 of 4"]);
assert.strictEqual(p.entries().length, 2, "moving adds no step to the history");
assert.strictEqual(p.document.body.querySelector("p.insp-live").textContent,
  "Showing k1: title k1");
""")


@needs_node
def test_j_k_and_the_position_follow_the_item_used_where_a_key_comes_back_later() -> None:
    _node("""
const p = load({ extra: [link("k3", 1250), link("k4", 1300)] });
p.click(p.row("k1").firstElementChild);
const walk = [];
for (let i = 0; i < 5; i += 1) {
  p.key(p.document.body, "j");
  walk.push(p.shows() + " " + p.pos());
}
assert.deepStrictEqual(walk, ["title k2 2 of 6", "title k3 3 of 6", "title k5 4 of 6",
  "title k3 5 of 6", "title k4 6 of 6"]);
p.button("insp-prev").click();
assert.strictEqual(p.shows() + " " + p.pos(), "title k3 5 of 6");
""")


@needs_node
def test_enter_on_next_keeps_the_focus_on_it_until_it_is_disabled() -> None:
    _node("""
const p = load();
p.click(p.row("k1").firstElementChild);
const next = p.button("insp-next");
next.focus();
next.click();
next.click();
assert.ok(p.shows() === "title k3" && focused === next, "the focus stays on Next");
next.click();
assert.ok(next.disabled && focused === p.body(), "at the last issue it moves in");
""")


@needs_node
def test_the_page_keys_work_while_the_width_separator_has_the_focus() -> None:
    _node("""
const p = load();
p.click(p.links("k3")[0]);
p.key(p.edge(), "ArrowLeft");
p.key(p.edge(), "j");
assert.strictEqual(p.shows(), "title k5");
assert.ok(p.key(p.edge(), "Escape").defaultPrevented && !p.open());
""")


@needs_node
def test_the_keys_do_nothing_in_a_field_in_a_menu_or_with_a_modifier() -> None:
    _node("""
const menu = new El("div", { role: "menu" }, [new El("button", { id: "item" })]);
const p = load({ extra: [menu, new El("select", { id: "sort" }),
  new El("textarea", { id: "t" })] });
p.click(p.links("k3")[0]);
for (const [target, init] of [[p.search, {}], [p.get("item"), {}], [p.get("sort"), {}],
                              [p.get("t"), {}],
                              [p.document.body, { ctrlKey: true }],
                              [p.document.body, { metaKey: true }],
                              [p.document.body, { altKey: true }]]) {
  const e = p.key(target, "j", init);
  assert.ok(!e.defaultPrevented && p.shows() === "title k3", JSON.stringify(init));
}
assert.ok(!p.key(p.search, "Escape").defaultPrevented && p.open(), "Esc in a field is the field's");
assert.ok(p.key(p.document.body, "/").defaultPrevented);
assert.ok(focused === p.search, "/ goes to the search field");
""")


@needs_node
def test_escape_closes_the_key_list_before_the_inspector_and_the_switch_turns_letters_off() -> None:
    _node("""
const store = memory();
let p = load({ storage: store });
const button = p.document.body.querySelector("div.topbar-in button.keys-btn");
assert.ok(button, "a visible button opens the key list");
p.click(p.links("k3")[0]);
p.key(p.document.body, "?");
const list = p.document.body.querySelector("div.keylist");
assert.ok(!list.hidden && button.getAttribute("aria-expanded") === "true");
assert.deepStrictEqual(list.querySelectorAll("kbd").map((k) => k.textContent),
  ["j", "k", "Enter", "Esc", "/", "?"], "the list is the handler's table");
const box = list.querySelector("input");
assert.ok(focused === box, "the key list takes the focus");
assert.ok(!p.key(box, "j").defaultPrevented && p.shows() === "title k3", "no letter key in it");
p.key(box, "Escape");
assert.ok(list.hidden && p.open(), "Esc closes the key list first, its switch in focus");
p.key(p.document.body, "Escape");
assert.ok(!p.open(), "then the inspector");
button.click();
box.checked = false;
box.fire("change", {});
assert.strictEqual(store.data["fr-triage:keys"], "off");
p = load({ storage: store, page: "issues" });
p.click(p.links("k3")[0]);
assert.ok(!p.key(p.document.body, "j").defaultPrevented && p.shows() === "title k3",
  "off on every page");
assert.ok(!p.key(p.document.body, "?").defaultPrevented);
p.key(p.document.body, "Escape");
assert.ok(!p.open(), "Esc still works");
// Switched on again from the button, which the close gives the focus back to.
const keys = p.document.body.querySelector("button.keys-btn");
const again = p.document.body.querySelector("div.keylist"), on = again.querySelector("input");
keys.focus();
keys.click();
assert.ok(!on.checked, "the switch shows what is kept");
on.checked = true;
on.fire("change", {});
p.key(on, "Escape");
assert.ok(again.hidden && focused === keys, "the focus is back on Keys");
keys.click();
again.querySelector("button.keylist-close").click();
assert.ok(again.hidden && focused === keys, "and after its Close");
p = load({ storage: store });
p.click(p.links("k3")[0]);
p.key(p.document.body, "j");
assert.strictEqual(p.shows(), "title k5", "the letter keys are back");
""")


@needs_node
def test_focus_stays_in_the_list_enter_on_the_item_shown_moves_in_and_close_returns_it() -> None:
    _node("""
const p = load();
const summary = p.row("k2").firstElementChild;
summary.focus();
p.click(summary, { detail: 0 });  // Enter on a summary is a click with no detail
assert.ok(p.open() && focused === summary, "on a wide window the focus stays in the list");
p.click(summary, { detail: 0 });
assert.ok(focused === p.panel().querySelector("div.insp-body"), "Enter again moves in");
p.key(focused, "Escape");
assert.ok(focused === summary, "closing puts it back on the item");
""")


def test_an_inspected_link_with_the_keyboard_focus_shows_a_ring_of_its_own() -> None:
    def outline(selector: str) -> str | None:
        m = re.search(r"(?m)^" + re.escape(selector) + r" \{[^}]*?outline: ([^;]+);", INSPECT_CSS)
        return m.group(1) if m else None

    mark, focus = outline(".inspected"), outline("a.inspected:focus-visible")
    assert mark and focus and focus != mark


def test_the_inspected_title_has_one_weight_whether_cloned_from_a_row_or_a_template() -> None:
    """Review p1-seen-at-head: a row's title, cloned into the heading, kept the row's lighter
    weight (500) where a template's heading has the heading's (600)."""
    rule = re.search(r"\.record \.record-title \.title \{([^}]*)\}", INSPECT_CSS)
    assert rule and "font-weight: inherit" in rule.group(1)


# ---------------------------------------------------------------- a sticky filter bar (R3)


def _body_scrolls_while_covered() -> bool:
    """Whether the styles make `body` a scroll container behind the covering inspector: what
    sticks then sticks to `body`, which does not scroll, and leaves the window's top."""
    rules = re.findall(r"([^{}]+)\{([^{}]*)\}", INSPECT_CSS)
    return any(
        re.search(r"overflow(-y)?:\s*(hidden|auto|scroll)", held)
        and any(s.split()[-1].split(".")[0] == "body" for s in selectors.split(","))
        for selectors, held in rules
    )


# The top bar is 20px high; the filter bar sticks below it, 40px high, `p.grown` more while
# the inspector is docked.
STICKY = """
const BODY_SCROLLS = %s;
function sticky(opts) {
  const f = new El("div", { class: "fbar" });
  let grown = 0;
  f.getBoundingClientRect = () => {
    const on = f.page.document.body.classList;
    const left = BODY_SCROLLS && on.contains("inspect-cover");
    return { top: left ? -900 : 20, height: 40 + (on.contains("inspecting") ? grown : 0) };
  };
  const p = load(Object.assign({ extra: [f] }, opts));
  p.grow = (by) => { grown = by; };
  return p;
}
"""


@needs_node
def test_a_close_leaves_an_item_under_the_stuck_filter_bar_where_it_is() -> None:
    _node(
        STICKY % json.dumps(_body_scrolls_while_covered())
        + """
for (const width of [600, 1440]) {
  const p = sticky({ width: width, hash: "#inspect=k3", navigation: "reload",
    state: { fr: 1, y: 970 }, shift: () => 0 });
  assert.ok(p.open());
  assert.strictEqual(p.window.scrollY, 970, "the reload restored the position");
  assert.strictEqual(p.top(p.links("k3")[0]), 30, "the item is under the bar, which ends at 60");
  p.key(p.document.body, "Escape");
  assert.ok(!p.open());
  assert.strictEqual(p.top(p.links("k3")[0]), 30, "closing moved nothing, at " + width);
}
"""
    )


@needs_node
def test_a_filter_bar_that_grows_beside_the_docked_inspector_lifts_a_visible_item_just_enough() -> (
    None
):
    _node(
        STICKY % json.dumps(_body_scrolls_while_covered())
        + """
for (const [top, want] of [[62, 95], [95, 95], [300, 300], [50, 50]]) {
  const p = sticky();
  p.grow(35);
  p.window.scrollY = 1000 - top;
  const k3 = p.links("k3")[0];
  assert.strictEqual(p.top(k3), top);
  p.click(k3);
  assert.strictEqual(p.top(k3), want, "the bar grew from 60 to 95 over an item at " + top);
}
"""
    )


# ------------------------------------------ Operations' view and the inspector (p1-r17)

VIEWS = """
function operations(opts) {
  opts = opts || {};
  const flowBtn = new El("button", { "data-view": "flow" });
  const kanbanBtn = new El("button", { "data-view": "kanban" });
  const control = new El("div", { id: "views", hidden: "" }, [flowBtn, kanbanBtn]);
  const flow = new El("section", { id: "flow" }, [new El("a", { href: "#card-b1" })]);
  const kanban = new El("section", { id: "kanban" }, [new El("details", { id: "card-b1" })]);
  const p = load(Object.assign({ page: "operations", extra: [control, flow, kanban] }, opts));
  p.flowBtn = flowBtn; p.kanbanBtn = kanbanBtn;
  p.shown = () => (flow.hidden ? "kanban" : "flow");
  p.viewed = () => (/view=(\\w+)/.exec(p.location.hash) || [])[1];
  p.reload = () => operations({ storage: opts.storage, hash: p.location.hash,
    state: p.context.history.state, navigation: "reload" });
  return p;
}
"""


@needs_node
def test_the_readers_last_view_survives_the_inspectors_own_close() -> None:
    """p1-r17: a view chosen while an issue is inspected wins over the entry that Esc or the
    Close control goes back to, in either order and through a reload; the browser's Back
    still returns to the view of the entry it reaches (p1-r10), and a link's view survives
    inspecting (p1-r4)."""
    from fr.triage.operations_render import VIEW_SCRIPT

    _node(
        VIEWS
        + """
const shut = {
  esc: (p) => p.key(p.document.body, "Escape"),
  close: (p) => p.button("insp-close").click(),
};
for (const [first, then] of [["kanban", "flow"], ["flow", "kanban"]]) {
  for (const how of Object.keys(shut)) {
    const storage = memory();
    let p = operations({ storage: storage });
    p.click(first === "kanban" ? p.kanbanBtn : p.flowBtn);
    p.click(p.links("k3")[0]);
    assert.ok(p.open(), "opened by a click");
    p.click(then === "kanban" ? p.kanbanBtn : p.flowBtn);
    shut[how](p);
    const at = first + " then " + then + " by " + how;
    assert.ok(!p.open(), at);
    assert.strictEqual(p.shown(), then, at);
    assert.strictEqual(p.viewed(), then, at);
    p.forward();
    assert.ok(p.open() && p.shown() === then, "Forward: the issue, in the view left: " + at);
    p.back();
    assert.strictEqual(p.shown(), then, at);
    p = p.reload();
    assert.strictEqual(p.shown(), then, "a reload keeps it: " + at);
  }
}
// an issue the address opened: its close replaces the entry, the choice stays
let p = operations({ storage: memory(), hash: "#inspect=k3&view=kanban" });
assert.ok(p.open() && p.shown() === "kanban");
p.click(p.flowBtn);
p.key(p.document.body, "Escape");
assert.ok(!p.open() && p.shown() === "flow" && p.viewed() === "flow");
assert.strictEqual(p.reload().shown(), "flow");
// the browser's Back returns to the entry's view (p1-r10)
p = operations({ storage: memory() });
p.click(p.kanbanBtn);
p.click(p.links("k3")[0]);
p.click(p.flowBtn);
p.back();
assert.ok(!p.open() && p.shown() === "kanban" && p.viewed() === "kanban", "Back: its entry");
p = operations({ storage: memory() });
p.click(p.flowBtn);
p.go("#card-b1");
assert.strictEqual(p.shown(), "kanban");
p.back();
assert.ok(p.shown() === "flow" && p.viewed() === "flow", "Back after a link: its entry");
// a link's view survives inspecting and a reload (p1-r4)
p = operations({ storage: memory(), hash: "#card-b1" });
p.click(p.links("k3")[0]);
assert.strictEqual(p.viewed(), "kanban");
assert.strictEqual(p.reload().shown(), "kanban");
""",
        ADDRESS_SCRIPT + VIEW_SCRIPT + INSPECT_SCRIPT,
    )

"""The filter bars of Overview, Roadmap, Issues and Origins (specs
2026-12-batch-triage-interactions R13-R19, R21, 2027-01-batch-issue-filters R1-R16 and
2027-01-batch-roadmap-priority R15).

- **What items carry.** `item_attrs` writes an item's `data-item` (its identity: the count
  takes each once, however often the page shows it), its `data-search` and one
  `data-f-<filter>` for each filter it has a value for, a space-separated list of value ids.
  An item with no value for a filter matches none of that filter's values (R14).
- **`filter_bar`** writes the bar from the page's `Dimension`s, its sort orders and its
  built-in `View`s, hidden until `FILTER_SCRIPT` shows it, so with scripts off no control
  that does nothing shows (R20). Each filter lists every value it knows, those the page holds
  marked: a menu offers the held ones, and a known value the page does not hold (a built-in
  view's, say) selects nothing rather than being dropped. `noting` and `place` put the bar
  before the first section it acts on that the page shows, outside every fold.
- **Sides.** A page of two sides (Issues: issues and pull requests) has a bar per side, each
  standing before the section it filters, and `side_switch` before every section. A bar of a
  side sees only the items inside `[data-side="<side>"]`; a page with one bar and no side runs
  the same code, over every item of the page.
- **Groupings.** Each row carries `data-list`, the id of its group in the default grouping;
  `group_boxes` writes the hidden container of every other grouping, which the script moves the
  rows into, never copying one.
- **`FILTER_SCRIPT`** is one constant for these pages. Its code for one bar is a function
  called for each `div.fbar`; one owner around them holds which side shows and alone listens
  to `fr:anchor`, `fr:state` and the switch. A bar reads the filters and the items from the
  markup, takes the state from the address when the address carries one for its side, else
  from what it remembers (`fr-triage:<scope>:<page>:<store>filters`, filters, sort and
  grouping, never the search), else its starting filter, and checks every set of filters,
  whatever it came from, with one function: a name or value the page does not have is left
  out and the bar says so (R17). A change the reader makes writes the address through
  `frAddress` (`filter=none` once none is left) and is remembered; one the page makes to show
  an anchor's target is not (R19). After each change it writes every count of its side as
  `total (matching)`, marks the bar `data-on` while a filter or the search is in use, then
  dispatches `fr:filtered` on `document`, which the page's own small script, the fold
  script's sections that open for a match and the inspector's position text follow. Views
  (`:views`) are kept per scope, page and side (R16).
- **Its height.** The bar sets `--local` (its height, a note's line included) at once whenever
  what it shows changes, so an anchor scrolled to next lands below it; a size change from outside
  (the window, the inspector docking, which says so with `fr:layout`) lays it out again.

Nothing from the facts, the ranking, the address or the browser's storage reaches the script
or is read as markup: names and values are attributes and text of the bar, read with
`getAttribute` and `textContent`, and every text the script writes is `textContent`.
"""

from __future__ import annotations

import html
import re
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass

from fr.triage.components import fold
from fr.triage.records import esc

NOT_SET = ("not-set", "not set")
"""The value an item with no size, severity or theme carries (R14): id and name."""


@dataclass(frozen=True)
class Dimension:
    """One filter: its *id* (the address's name, `data-f-<id>`), its readable *name*, and the
    *values* it knows, in order, each an id (no space in it) and a name."""

    id: str
    name: str
    values: tuple[tuple[str, str], ...]


@dataclass(frozen=True)
class View:
    """A built-in view (R16): its *name* and the values it selects, by filter id."""

    name: str
    filters: tuple[tuple[str, tuple[str, ...]], ...]


def value_id(text: str) -> str:
    """A free text value (a theme) as a value id: lower case, runs of space as one `-`, never
    the id `NOT_SET` keeps for an item with no value."""
    vid = "-".join(text.lower().split())
    return vid if vid != NOT_SET[0] else f"named-{vid}"


def item_attrs(item: str, search: str, values: Mapping[str, Iterable[str]]) -> str:
    """The attributes of an item (R14, R15): `data-item`, `data-search` (lower case) and a
    `data-f-<filter>` for each filter of *values* the item has a value for."""
    parts = [f'data-item="{esc(item)}"', f'data-search="{esc(search.lower())}"']
    for dim, vals in values.items():
        if joined := " ".join(vals):
            parts.append(f'data-f-{dim}="{esc(joined)}"')
    return " ".join(parts)


_HELD = re.compile(r'\sdata-f-([a-z][a-z0-9-]*)="([^"]*)"')
_ITEM = re.compile(r'\sdata-item="')


def held(body: str) -> dict[str, set[str]]:
    """The values the items of *body* (the page's own markup) carry, by filter id."""
    out: dict[str, set[str]] = {}
    for dim, vals in _HELD.findall(body):
        out.setdefault(dim, set()).update(html.unescape(vals).split())
    return out


def _unique(values: Iterable[tuple[str, str]]) -> list[tuple[str, str]]:
    """*values* with one entry per id, its first name: two themes that differ only in case or
    spacing are one value."""
    out: dict[str, str] = {}
    for v, name in values:
        out.setdefault(v, name)
    return list(out.items())


def _values(filters: Iterable[tuple[str, Sequence[str]]]) -> str:
    """The `data-f-<filter>` attributes of a set of filters (a view's, the starting one)."""
    return " ".join(f'data-f-{d}="{esc(" ".join(vs))}"' for d, vs in filters)


def filter_bar(
    dims: Sequence[Dimension],
    *,
    body: str,
    noun: str,
    sorts: Sequence[tuple[str, str]] = (),
    views: Sequence[View] = (),
    side: str | None = None,
    store: str = "",
    groups: Sequence[tuple[str, str]] = (),
    start: Sequence[tuple[str, Sequence[str]]] = (),
) -> str:
    """The bar (R13-R16) over the items of *body*, counted as *noun*; empty when *body* holds
    no item and the bar is of no side. *sorts* are the sort orders (id, name), the first the
    default; *views* the built-in views. *side* is the side of the page it filters
    (`side_switch`, spec 2027-01-batch-issue-filters R1), whose items and counts are those
    inside `[data-side="<side>"]`, and *store* what its storage keys add after the page's.
    *groups* are its groupings (id, name), the first the default (R3); *start* its starting
    filter, used while neither the address nor the browser's memory holds a choice (R5).
    Every text is escaped here."""
    if side is None and not _ITEM.search(body):
        return ""
    on_page = held(body)
    dim_html = "".join(
        f'<li data-dim="{esc(d.id)}" data-name="{esc(d.name)}"><ul>'
        + "".join(
            f'<li data-value="{esc(v)}"{" data-held" if v in on_page.get(d.id, ()) else ""}>'
            f"{esc(name)}</li>"
            for v, name in _unique(d.values)
        )
        + "</ul></li>"
        for d in dims
    )
    view_html = "".join(f"<li data-view {_values(v.filters)}>{esc(v.name)}</li>" for v in views)
    sort_html = (
        '<select class="fbar-sort" aria-label="Sort">'
        + "".join(f'<option value="{esc(s)}">{esc(name)}</option>' for s, name in sorts)
        + "</select>"
        if sorts
        else ""
    )
    group_html = (
        '<select class="fbar-grouper" aria-label="Group by">'
        + "".join(
            f'<option value="{esc(g)}" data-name="{esc(name)}">Group: {esc(name)}</option>'
            for g, name in groups
        )
        + "</select>"
        if len(groups) > 1
        else ""
    )
    side_attrs = "" if side is None else f' data-side="{esc(side)}" data-store="{esc(store)}"'
    start_html = f'<span class="fbar-start" {_values(start)} hidden></span>' if start else ""
    return (
        f'<div class="fbar" role="search" aria-label="Filter the {esc(noun)}" '
        f'data-noun="{esc(noun)}"{side_attrs} hidden><div class="fbar-in">'
        f'<input type="search" class="fbar-q" placeholder="Search" '
        f'aria-label="Search the {esc(noun)}">'
        '<button type="button" class="fbar-add" aria-haspopup="menu" aria-expanded="false">'
        'Add filter</button><span class="fbar-chips"></span>'
        '<button type="button" class="fbar-views" aria-haspopup="menu" aria-expanded="false">'
        f"Views</button>{group_html}{sort_html}"
        '<button type="button" class="fbar-clear">Clear</button>'
        '<span class="fbar-more" hidden></span>'
        '<span class="fbar-count" role="status"></span></div>'
        '<span class="fbar-w" aria-hidden="true"></span>'
        '<p class="fbar-note" role="status" hidden></p>'
        f'<ul class="fbar-dims" hidden>{dim_html}</ul>'
        f'<ul class="fbar-builtin" hidden>{view_html}</ul>{start_html}</div>'
    )


def side_switch(sides: Sequence[tuple[str, str]]) -> str:
    """The switch between the sides of a page (spec 2027-01-batch-issue-filters R1): a button per
    side (id, name), the first pressed, each with the count its side's bar writes; hidden until
    `FILTER_SCRIPT` shows it, so with scripts off every side shows and no switch does."""
    buttons = "".join(
        f'<button type="button" data-show="{esc(s)}" '
        f'aria-pressed="{"true" if i == 0 else "false"}">'
        f'{esc(name)} <span class="count" data-f-count="side"></span></button>'
        for i, (s, name) in enumerate(sides)
    )
    return f'<div class="fsides" role="group" aria-label="Show" hidden>{buttons}</div>'


def group_boxes(
    groups: Sequence[tuple[str, str]], dims: Sequence[Dimension], body: str, side: str = ""
) -> str:
    """The hidden container of each grouping but the default one (spec 2027-01-batch-issue-filters
    R3), which `FILTER_SCRIPT` moves the items of *body* into: `none`, one list; any other, one
    closed fold per value an item holds, `group-<grouping>-<value>`, in the order of its
    filter's values, or `group-<side>-<grouping>-<value>` for a side other than the first, so
    no id is on the page twice; the container names what its ids start with (`data-ids`).
    Each list is empty: an item is never copied."""
    on_page = held(body)
    by_id = {d.id: d for d in dims}
    out = []
    for g, _ in groups[1:]:
        if g == "none":
            out.append(f'<div data-group="none" hidden>{rows_box()}</div>')
            continue
        ids = f"group-{side}-{g}-" if side else f"group-{g}-"
        folds = "".join(
            fold(f"{ids}{v}", name, 0, rows_box(), counts="items")
            for v, name in _unique(by_id[g].values)
            if v in on_page.get(g, ())
        )
        out.append(f'<div data-group="{esc(g)}" data-ids="{esc(ids)}" hidden>{folds}</div>')
    return "".join(out)


def rows_box(rows: Sequence[str] = ()) -> str:
    """A list of items the bar's sort orders and its groupings move (`data-f-sort`): *rows*,
    or none."""
    return f'<div class="rows" data-f-sort>{"".join(rows)}</div>'


LEFT_LINE = '<p class="quiet fbar-left" data-f-left hidden></p>'
"""Where a list says how many of its groups no item matches, or that nothing does (R11)."""


def noting(
    builders: Mapping[str, Callable[[], str]], names: Collection[str]
) -> tuple[dict[str, Callable[[], str]], list[str]]:
    """*builders*, those of *names* (the sections the bar acts on) wrapped to note what they
    render, in order, into the list returned beside them."""
    seen: list[str] = []

    def wrap(build: Callable[[], str]) -> Callable[[], str]:
        def built() -> str:
            out = build()
            if out:
                seen.append(out)
            return out

        return built

    return {n: wrap(b) if n in names else b for n, b in builders.items()}, seen


def place(body: Sequence[str], seen: Sequence[str], bar: str) -> list[str]:
    """*body* with *bar* before the first section of *seen* (`noting`), the one object."""
    if not bar or not seen:
        return list(body)
    at = next(i for i, s in enumerate(body) if s is seen[0])
    return [*body[:at], bar, *body[at:]]


FILTER_CSS = """
.fbar { position: sticky; top: var(--bar); z-index: 3; container: fbar / inline-size;
  margin: 12px 0 0; background: var(--ground); border-bottom: 1px solid var(--line); }
.fbar-in { display: flex; flex-wrap: nowrap; gap: 0 8px; align-items: center; padding: 5px 0;
  min-width: 0; }
.fbar-in > * { flex: 0 0 auto; margin: 3px 0; }
.fbar-w { position: absolute; left: 0; right: 0; top: 0; height: 0; visibility: hidden;
  pointer-events: none; }
.fbar input, .fbar button, .fbar select { font: inherit; font-size: .85rem; color: var(--ink);
  background: var(--surface); border: 1px solid var(--line); border-radius: 6px;
  padding: 4px 10px; min-width: 0; }
.fbar button { cursor: pointer; }
.fbar input.fbar-q { flex: 0 1 220px; width: 220px; min-width: 110px; }
.fbar button.fbar-views { margin-left: auto; }
.fbar-chips { display: flex; gap: 6px; padding-bottom: 1px; }
.fbar-chips:empty { display: none; }
.fbar-chips::-webkit-scrollbar { display: none; }
.fbar-chip { display: inline-flex; flex: 0 0 auto; max-width: 100%; border: 1px solid var(--accent);
  border-radius: 999px; overflow: hidden; background: var(--surface); }
.fbar .fbar-chip button { border: 0; border-radius: 999px 0 0 999px; background: transparent;
  padding: 3px 8px; white-space: nowrap; max-width: 280px; overflow: hidden;
  text-overflow: ellipsis; }
.fbar .fbar-chip .fbar-chip-x { border-left: 1px solid var(--line); color: var(--muted);
  border-radius: 0 999px 999px 0; }
.fbar-count, .fbar-more { order: 6; }
.fbar-more { font-size: .8rem; color: var(--muted); white-space: nowrap; }
.fbar-count { font: .82rem var(--mono); color: var(--muted); white-space: nowrap; }
.fbar-count b { color: var(--ink); font-weight: 500; }
.fbar[data-two] .fbar-in { flex-wrap: wrap; }
.fbar[data-two] .fbar-in::after { content: ""; order: 5; flex: 0 0 100%; height: 0; }
.fbar[data-two] .fbar-chips { order: 10; flex: 1 1 0; min-width: 0; overflow-x: auto;
  scrollbar-width: none; }
main .fbar-note { max-width: none; margin: 0; padding: 0 0 6px; font-size: .85rem;
  color: var(--sev-2); overflow-wrap: anywhere; }
html:has(.fbar-q:focus) { scroll-padding-top: 0; }
.fbar :focus-visible, .fbar-menu :focus-visible { outline: 2px solid var(--accent);
  outline-offset: 1px; }
.fbar .fbar-chip button:focus-visible { outline-offset: -3px; }
.fbar-menu { position: fixed; z-index: 25; min-width: 200px; max-width: 360px;
  overflow-y: auto; padding: 6px; background: var(--surface); border: 1px solid var(--line);
  border-radius: 8px; box-shadow: 0 8px 24px rgba(0, 0, 0, .18); font-size: .88rem; }
.fbar-menu p { margin: 4px 8px; color: var(--muted); }
.fbar-menu .fbar-group { margin: 6px 8px 2px; font-size: .75rem; font-weight: 600; }
.fbar-menu button { display: block; width: 100%; text-align: left; font: inherit;
  color: var(--ink); background: transparent; border: 0; border-radius: 4px; padding: 5px 8px;
  cursor: pointer; overflow-wrap: anywhere; }
.fbar-menu button:hover { background: var(--ground); }
.fbar-menu [role="menuitemcheckbox"]::before { content: "\\2610\\00a0"; color: var(--muted); }
.fbar-menu [role="menuitemcheckbox"][aria-checked="true"]::before { content: "\\2611\\00a0";
  color: var(--accent); }
.fbar-menu [role="menuitemradio"]::before { content: "\\25CB\\00a0"; color: var(--muted); }
.fbar-menu [role="menuitemradio"][aria-checked="true"]::before { content: "\\25C9\\00a0";
  color: var(--accent); }
.fbar-saved { display: flex; gap: 2px; align-items: center; }
.fbar-menu .fbar-saved button { width: auto; }
.fbar-menu .fbar-saved button:first-child { flex: 1 1 auto; }
.fbar-menu .fbar-saved button + button { flex: 0 0 auto; color: var(--muted); font-size: .8rem;
  white-space: nowrap; overflow-wrap: normal; }
.fbar-save { display: flex; gap: 6px; padding: 6px 8px 2px; border-top: 1px solid var(--line);
  margin-top: 6px; }
.fbar-save input { flex: 1 1 auto; min-width: 0; font: inherit; color: var(--ink);
  background: var(--ground); border: 1px solid var(--line); border-radius: 4px;
  padding: 3px 6px; }
.fbar-menu .fbar-save button { width: auto; border: 1px solid var(--line); }
.fbar-menu .fbar-why { color: var(--sev-2); font-size: .85rem; overflow-wrap: anywhere; }
.fbar-menu .fbar-why:empty { margin: 0; }
.fbar-menu button[data-n]::after { content: attr(data-n); float: right; margin-left: 12px;
  font: .8rem var(--mono); color: var(--muted); }
.fbar-vh { position: absolute; width: 1px; height: 1px; margin: -1px; padding: 0;
  overflow: hidden; clip: rect(0 0 0 0); white-space: nowrap; border: 0; }
.fsides { display: flex; flex-wrap: wrap; gap: 8px; margin: 16px 0 0; }
.fsides button { font: inherit; font-size: .92rem; color: var(--muted); cursor: pointer;
  background: var(--surface); border: 1px solid var(--line); border-radius: 999px;
  padding: 5px 14px; }
.fsides button[aria-pressed="true"] { color: var(--ink); font-weight: 600;
  border-color: var(--accent); box-shadow: inset 0 0 0 1px var(--accent); }
.fsides button:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
.fsides .count { font: 500 .8rem var(--mono); color: var(--muted); margin-left: 4px; }
main .fbar-left { max-width: none; margin: 10px 0 4px; font-size: .9rem; }
@container fbar (max-width: 639px) {
  .fbar-in { flex-wrap: wrap; }
  .fbar-in::after { content: ""; order: 5; flex: 0 0 100%; height: 0; }
  .fbar input.fbar-q { flex: 1 1 0; width: auto; min-width: 70px; }
  .fbar button.fbar-views { margin-left: 0; }
  .fbar-noun, .fbar select.fbar-sort, .fbar select.fbar-grouper { display: none; }
  .fbar-chips { order: 10; flex: 1 1 0; min-width: 0; overflow-x: auto; scrollbar-width: none; }
}
"""
"""The bar's and its menus' styles (R13), laid out by the bar's own width, never more than two
lines. Wide, one line while the chips fit (`FILTER_SCRIPT` measures), else the controls on
the first, the count and the chips on the second, scrolling sideways, after the number of
filters when some are out of sight. Narrow (a phone, or beside the docked inspector) it is
always two lines, and the grouping and the sort are groups of the Views menu. A value of a
filter's menu shows its count after its name (`data-n`); the side switch is a row of two
pressed-or-not buttons. No chip is wider than its line,
so the first is always whole; the pixel below the chips keeps their lower edge where their line
scrolls. A note is a line of its own below these. The search field's caret, which a
browser keeps in view at each key, lies in the page's scroll padding while the bar is stuck: the
padding goes while the field has the focus, so typing does not scroll the page."""

# The sort orders read the rows' `data-order`, `data-cxrank`, `data-sev`, `data-filed` and
# `data-num` in each `[data-f-sort]` list; a page without a sort has none.
FILTER_SCRIPT = """
(function () {
  if (!document.querySelector("div.fbar")) { return; }
  var A = frAddress, each = frDom.each, el = frDom.el, button = frDom.button;
  var barEls = Array.prototype.slice.call(document.querySelectorAll("div.fbar"));
  var root = document.documentElement, body = document.body;
  var KEY = "fr-triage:" + (body.getAttribute("data-scope") || "") + ":" +
    (body.getAttribute("data-page") || "") + ":";
  // The names of the address that are not a filter's.
  var OWN = ["q", "sort", "filter", "group", "show", "inspect"];
  function words(v) { return v ? v.split(" ").filter(function (w) { return w !== ""; }) : []; }
  function slice(list) { return Array.prototype.slice.call(list); }
  var store = null;
  try { store = localStorage; store.getItem(KEY + "filters"); } catch (e) { store = null; }
  function read(key) {
    try { return JSON.parse(store.getItem(key) || "null"); } catch (e) { return null; }
  }
  function keep(key, v) {
    try { store.setItem(key, JSON.stringify(v)); return true; } catch (e) { return false; }
  }
  // The side an element is on: the `data-side` of the nearest element around it that has one;
  // "" on a page of no sides.
  function sideOf(n) {
    var s = n && n.closest ? n.closest("[data-side]") : null;
    return s ? s.getAttribute("data-side") : "";
  }
  // How many items *list* holds, and how many of them *ok* passes, each item once (R9).
  function tally(list, ok) {
    var all = Object.create(null), good = Object.create(null), t = { total: 0, match: 0 };
    list.forEach(function (it) {
      if (!(it.id in all)) { all[it.id] = true; t.total += 1; }
      if (!(it.id in good) && ok(it)) { good[it.id] = true; t.match += 1; }
    });
    return t;
  }
  function isOk(it) { return it.ok; }
  // Every count in one form (R9, R10): the total alone while nothing filters, else
  // `total (matching)`, which a screen reader hears named.
  function counted(total, match, filtering) {
    return filtering ? total + " (" + match + ")" : String(total);
  }
  function writeCount(n, total, match, filtering) {
    n.textContent = "";
    if (!filtering) { n.textContent = String(total); return; }
    var seen = el("span", "", counted(total, match, true));
    seen.setAttribute("aria-hidden", "true");
    n.appendChild(seen);
    n.appendChild(el("span", "fbar-vh", total + " in all, " + match + " matching"));
  }
  // Every filter any bar has: a bar's address takes out the names of the others.
  var everyDim = [];
  each(document.querySelectorAll("div.fbar li[data-dim]"), function (n) {
    var id = n.getAttribute("data-dim");
    if (everyDim.indexOf(id) < 0) { everyDim.push(id); }
  });
  var ORDERS = {
    priority: function (a, b) { return a.dataset.order - b.dataset.order; },
    cheap: function (a, b) {
      return (a.dataset.cxrank - b.dataset.cxrank) || (a.dataset.order - b.dataset.order);
    },
    severity: function (a, b) {
      return (b.dataset.sev - a.dataset.sev) || (a.dataset.order - b.dataset.order);
    },
    oldest: function (a, b) {
      return a.dataset.filed < b.dataset.filed ? -1 : a.dataset.filed > b.dataset.filed ? 1
        : a.dataset.num - b.dataset.num;
    },
    newest: function (a, b) {
      return a.dataset.filed > b.dataset.filed ? -1 : a.dataset.filed < b.dataset.filed ? 1
        : b.dataset.num - a.dataset.num;
    },
    number: function (a, b) { return a.dataset.num - b.dataset.num; }
  };
  // The pull requests as listed: the order they are written in.
  ORDERS.listed = ORDERS.priority;

  // One bar: its side's items, state, memory, address and counts.
  function Bar(bar, done) {
    var api = {};
    var id = bar.getAttribute("data-side") || "";
    function own(n) { return sideOf(n) === id; }
    function within(sel) { return slice(document.querySelectorAll(sel)).filter(own); }
    var mine = KEY + (bar.getAttribute("data-store") || "");
    var NOUN = bar.getAttribute("data-noun") || "";
    var q = bar.querySelector("input.fbar-q"), add = bar.querySelector("button.fbar-add");
    var chipBox = bar.querySelector("span.fbar-chips");
    var viewsButton = bar.querySelector("button.fbar-views");
    var sorter = bar.querySelector("select.fbar-sort");
    var grouper = bar.querySelector("select.fbar-grouper");
    var clear = bar.querySelector("button.fbar-clear");
    var count = bar.querySelector("span.fbar-count"), note = bar.querySelector("p.fbar-note");
    var inner = bar.querySelector("div.fbar-in"), more = bar.querySelector("span.fbar-more");
    var gauge = bar.querySelector("span.fbar-w");

    // The filters, as the bar lists them: each value's name, and whether the page holds it.
    var dims = [], byId = Object.create(null);
    each(bar.querySelectorAll("li[data-dim]"), function (n) {
      var d = { id: n.getAttribute("data-dim"), name: n.getAttribute("data-name"), values: [],
        names: Object.create(null), held: Object.create(null) };
      each(n.querySelectorAll("li[data-value]"), function (v) {
        var vid = v.getAttribute("data-value");
        d.values.push(vid);
        d.names[vid] = v.textContent;
        if (v.hasAttribute("data-held")) { d.held[vid] = true; }
      });
      dims.push(d);
      byId[d.id] = d;
    });
    var sorts = sorter ? slice(sorter.querySelectorAll("option")).map(function (o) {
      return o.getAttribute("value");
    }) : [];
    var groups = grouper ? slice(grouper.querySelectorAll("option")).map(function (o) {
      return { id: o.getAttribute("value"), name: o.getAttribute("data-name") || "" };
    }) : [];
    function grouping(g) { return groups.some(function (x) { return x.id === g; }); }
    function valuesOf(n) {
      var f = Object.create(null);
      dims.forEach(function (d) {
        var v = words(n.getAttribute("data-f-" + d.id));
        if (v.length) { f[d.id] = v; }
      });
      return f;
    }
    var builtin = [];
    each(bar.querySelectorAll("li[data-view]"), function (n) {
      builtin.push({ name: n.textContent, f: valuesOf(n), q: "", sort: "" });
    });
    var start = bar.querySelector("span.fbar-start");
    api.startF = start ? valuesOf(start) : null;
    var items = [], byNode = new Map();
    within("[data-item]").forEach(function (n) {
      var it = { n: n, id: n.getAttribute("data-item"), search: n.getAttribute("data-search") || "",
        f: valuesOf(n), list: n.getAttribute("data-list") || "", ok: true };
      items.push(it);
      byNode.set(n, it);
    });
    // The items inside *n*, as the bar knows them.
    function inside(n) {
      var out = [];
      each(n.querySelectorAll("[data-item]"), function (x) {
        var it = byNode.get(x);
        if (it) { out.push(it); }
      });
      return out;
    }
    var boxes = within("[data-f-sort]"), leftLines = within("[data-f-left]");
    // A container's folds, by id: looked up in it alone.
    var containers = within("[data-group]").map(function (n) {
      var folds = null;
      slice(n.children).forEach(function (f) {
        if (f.matches("details")) { folds = folds || Object.create(null); folds[f.id] = f; }
      });
      return { n: n, id: n.getAttribute("data-group"), home: n.hasAttribute("data-home"),
        ids: n.getAttribute("data-ids") || "", folds: folds };
    });
    var containerOf = Object.create(null);
    containers.forEach(function (c) { containerOf[c.id] = c; });
    var countSpans = within("[data-f-count]").filter(function (n) {
      return n.getAttribute("data-f-count") !== "side";
    });

    // The state: the values chosen per filter (an empty list while a new chip is being set,
    // which filters nothing), the search, the sort and the grouping.
    function fresh() {
      return { f: Object.create(null), q: "", sort: sorts[0] || "",
        group: groups.length ? groups[0].id : "" };
    }
    var st = fresh();
    // The names of the address the bar does not have: removed at the next write.
    var stray = [];
    function inOrder(d, vals) {
      return d.values.filter(function (v) { return vals.indexOf(v) >= 0; });
    }
    // One check for a set of filters, whatever it came from: the address, a view or what is
    // remembered (R17). What the bar has is kept, the rest named; *quiet*: a sort this side
    // lacks, which an address of before could only carry for the other side, goes unnamed.
    function check(raw, quiet) {
      var out = fresh(), dropped = [];
      var f = raw && raw.f && typeof raw.f === "object" ? raw.f : {};
      Object.keys(f).forEach(function (name) {
        var d = byId[name];
        if (!d) { dropped.push(name); return; }
        var known = [];
        (Array.isArray(f[name]) ? f[name] : [f[name]]).forEach(function (v) {
          if (typeof v === "string" && v in d.names) { known.push(v); }
          else { dropped.push(d.name + " " + (typeof v === "string" ? v : "(not a text)")); }
        });
        if (known.length) { out.f[name] = inOrder(d, known); }
      });
      if (raw && typeof raw.q === "string") { out.q = raw.q; }
      if (raw && typeof raw.sort === "string" && raw.sort) {
        if (sorts.indexOf(raw.sort) >= 0) { out.sort = raw.sort; }
        else if (!quiet) { dropped.push("sort " + raw.sort); }
      }
      if (raw && typeof raw.group === "string" && raw.group) {
        if (grouping(raw.group)) { out.group = raw.group; }
        else { dropped.push("group " + raw.group); }
      }
      return { st: out, dropped: dropped };
    }
    api.has = function (name) { return name in byId; };
    api.hasSort = function (s) { return sorts.indexOf(s) >= 0; };
    api.key = function (name) { return mine + name; };
    // The address's state for this bar: every name but the inspected issue and the side.
    function fromAddress() {
      var raw = { f: {}, q: A.value("q"), sort: A.value("sort"), group: A.value("group") };
      stray = [];
      A.names().forEach(function (n) {
        if (OWN.indexOf(n) >= 0) { return; }
        raw.f[n] = A.values(n);
        if (!byId[n]) { stray.push(n); }
      });
      return raw;
    }
    function say(text) {
      note.textContent = text;
      note.hidden = !text;
      height();
    }
    function take(raw, from, quiet) {
      var c = check(raw, quiet);
      st = c.st;
      q.value = st.q;
      if (sorter) { sorter.value = st.sort; }
      if (grouper) { grouper.value = st.group; }
      say(c.dropped.length ? "Left out what this page does not have, from " + from + ": " +
        c.dropped.join(", ") + "." : "");
    }
    function active() {
      return dims.filter(function (d) { return d.id in st.f && st.f[d.id].length; });
    }
    // Values within a filter are alternatives, filters all apply, and an item with no value
    // for a filter matches none of its values (R14). *but*: a filter left out.
    function matches(it, on, needle, but) {
      if (needle && it.search.indexOf(needle) < 0) { return false; }
      return on.every(function (d) {
        if (d === but) { return true; }
        var mine = it.f[d.id] || [];
        return st.f[d.id].some(function (v) { return mine.indexOf(v) >= 0; });
      });
    }
    function needle() { return st.q.trim().toLowerCase(); }

    // Where an item goes in a grouping (R3): its own group in the default one (`data-home`),
    // the one list of a grouping with no folds, else the fold of its value in the container,
    // "not set" for none.
    function boxOf(it, c) {
      var at = c.n;
      if (c.home) { at = it.list ? document.getElementById(it.list) : null; }
      else if (c.folds) { at = c.folds[c.ids + (it.f[c.id] || ["not-set"])[0]] || null; }
      return at ? at.querySelector("div.rows") : null;
    }
    // What the counts and the groups count, taken again whenever the items move.
    var tallies = [], groupsShown = [], empties = [];
    function measure() {
      // A count counts what the fold or the wave around it holds.
      tallies = countSpans.map(function (n) {
        var c = n.parentElement.closest("details, [data-wave]");
        var kind = n.getAttribute("data-f-count");
        var t = { n: n, kind: kind, items: c ? inside(c) : [] };
        if (kind === "waves") {
          t.units = c ? slice(c.querySelectorAll("[data-wave]")).map(inside) : [];
        }
        return t;
      });
      var c = containerOf[st.group];
      groupsShown = c ? slice(c.n.children).filter(function (g) {
        return g.matches("details");
      }).map(function (g) { return { n: g, items: inside(g) }; }) : [];
      empties = within("[data-f-empty]").map(function (m) {
        return { n: m, items: inside(m.parentElement) };
      });
    }
    // The items to the lists of the grouping shown, then each list in the sort's order: only
    // when the grouping or the sort changes, never at a key of the search.
    function arrange() {
      var c = containerOf[st.group];
      containers.forEach(function (x) { x.n.hidden = x !== c; });
      if (c) {
        items.forEach(function (it) {
          var box = boxOf(it, c);
          if (box && it.n.parentElement !== box) { box.appendChild(it.n); }
        });
      }
      var order = ORDERS[st.sort];
      if (order) {
        boxes.forEach(function (box) {
          var kids = slice(box.children);
          kids.sort(order);
          kids.forEach(function (k) { box.appendChild(k); });
        });
      }
      measure();
    }
    api.tally = { total: 0, seen: 0, filtering: false };
    function apply() {
      var on = active(), n = needle(), filtering = on.length > 0 || n !== "";
      items.forEach(function (it) {
        it.ok = matches(it, on, n);
        it.n.hidden = !it.ok;
      });
      var whole = tally(items, isOk), total = whole.total, seen = whole.match;
      api.tally = { total: total, seen: seen, filtering: filtering };
      // A group whose items all fail the filters is left out, and the list says how many were
      // (R11); one with no item shows while nothing filters.
      var out = 0;
      groupsShown.forEach(function (g) {
        var any = g.items.some(function (it) { return it.ok; });
        g.n.hidden = filtering && !any;
        if (g.n.hidden && g.items.length) { out += 1; }
      });
      leftLines.forEach(function (p) {
        p.textContent = total && !seen ? "Nothing in the list matches the filters."
          : out ? out + (out === 1 ? " group has no match." : " groups have no match.") : "";
        p.hidden = !p.textContent;
      });
      empties.forEach(function (e) {
        e.n.hidden = !e.items.length || e.items.some(function (it) { return it.ok; });
      });
      tallies.forEach(function (t) {
        if (t.kind === "waves") {
          writeCount(t.n, t.units.length, t.units.filter(function (u) {
            return u.some(function (it) { return it.ok; });
          }).length, filtering);
          return;
        }
        var c = tally(t.items, isOk);
        writeCount(t.n, c.total, c.match, filtering);
      });
      count.textContent = "";
      if (total && !seen) { count.appendChild(el("span", "fbar-noun", "Nothing matches: ")); }
      count.appendChild(el("b", "", String(seen)));
      count.appendChild(document.createTextNode(" of " + total));
      count.appendChild(el("span", "fbar-noun", " " + NOUN));
      done();
      if (filtering) { bar.setAttribute("data-on", ""); } else { bar.removeAttribute("data-on"); }
      document.dispatchEvent(new CustomEvent("fr:filtered"));
      // Last, once the page has its new height: an open menu is placed again.
      chips();
    }
    // The address carries the whole state once the reader changed it (R17): `filter=none`
    // when no filter is left, the names no bar of this side has taken out, the side when it is
    // not the first, the grouping when it is not the default.
    function changes() {
      var out = {};
      everyDim.forEach(function (d) {
        out[d] = d in byId && d in st.f && st.f[d].length ? st.f[d] : null;
      });
      out.q = st.q ? [st.q] : null;
      out.sort = sorter ? [st.sort] : null;
      out.group = groups.length && st.group !== groups[0].id ? [st.group] : null;
      out.filter = active().length ? null : ["none"];
      out.show = api.first ? null : [id];
      stray.forEach(function (n) { out[n] = null; });
      stray = [];
      return out;
    }
    function remembered() {
      var f = {};
      active().forEach(function (d) { f[d.id] = st.f[d.id]; });
      var r = { f: f, sort: st.sort };
      if (groups.length) { r.group = st.group; }
      return r;
    }
    // A change the reader made: shown at once, written and remembered (the search a moment
    // after the typing stops). *keepAnchor*: the address keeps its anchor.
    var typing = 0;
    // Drops the search still to be written; whether there was one.
    function cancelTyping() {
      var pending = typing !== 0;
      clearTimeout(typing);
      typing = 0;
      return pending;
    }
    function write(keepAnchor) {
      cancelTyping();
      A.write(changes(), "replace", keepAnchor);
      keep(mine + "filters", remembered());
    }
    function commit(later) {
      apply();
      cancelTyping();
      if (later) { typing = setTimeout(function () { write(false); }, 300); } else { write(false); }
    }

    // The chips: one per filter in use, in the bar's order, each opening its values and with a
    // control that removes it.
    var chipOf = Object.create(null), changed = null;
    function chips() {
      dims.forEach(function (d, i) {
        var c = chipOf[d.id];
        if (!(d.id in st.f)) {
          if (c) { chipBox.removeChild(c.n); delete chipOf[d.id]; }
          return;
        }
        if (!c) {
          c = { n: el("span", "fbar-chip") };
          c.n.setAttribute("data-chip", d.id);
          c.edit = button("fbar-chip-edit", "",
            { "aria-haspopup": "menu", "aria-expanded": "false" });
          c.x = button("fbar-chip-x", "\\u00d7", { "aria-label": "Remove the filter " + d.name });
          c.edit.addEventListener("click", function () {
            toggle(c.edit, function (m) { valueMenu(m, d); }, dropEmpty);
          });
          c.x.addEventListener("click", function () {
            closeMenu(false);
            delete st.f[d.id];
            say("");
            commit();
            add.focus();
          });
          c.n.appendChild(c.edit);
          c.n.appendChild(c.x);
          var after = null;
          for (var j = i + 1; j < dims.length && !after; j += 1) {
            if (chipOf[dims[j].id]) { after = chipOf[dims[j].id].n; }
          }
          chipBox.insertBefore(c.n, after);
          chipOf[d.id] = c;
        }
        var vals = st.f[d.id];
        var text = d.name + ": " + (vals.length
          ? vals.map(function (v) { return d.names[v]; }).join(", ") : "choose");
        if (c.edit.textContent !== text) {
          c.edit.textContent = text;
          changed = changed || c.n;
        }
      });
      fit();
      if (changed) { into(changed); changed = null; }
    }
    // The bar that shows is the page's sticky bar: `--local` is its height, set at once
    // whenever it changes, so an anchor scrolled to next lands below it.
    function height() {
      if (bar.hidden) { return; }
      root.style.setProperty("--local", Math.ceil(bar.getBoundingClientRect().height) + "px");
    }
    // One line while everything fits, else the count and the chips on a second line, scrolling
    // sideways, after the number of filters in use when some are out of sight.
    function fit() {
      bar.removeAttribute("data-two");
      if (inner.scrollWidth > inner.clientWidth + 1) { bar.setAttribute("data-two", ""); }
      var n = active().length, hid = chipBox.scrollWidth > chipBox.clientWidth + 1;
      more.textContent = hid ? n + (n === 1 ? " filter" : " filters") : "";
      more.hidden = !hid;
      if (opener) { position(); }
      height();
    }
    // A chip just added or changed, the first of several, scrolls into the chip line's view,
    // not the page.
    function into(n) {
      var b = chipBox.getBoundingClientRect(), r = n.getBoundingClientRect();
      if (r.left + r.width > b.left + b.width) {
        chipBox.scrollLeft += r.left + r.width - (b.left + b.width);
      } else if (r.left < b.left) { chipBox.scrollLeft -= b.left - r.left; }
    }

    // One menu at a time, placed in the window beside its opener, never cut by the bar.
    var menu = el("div", "fbar-menu");
    menu.setAttribute("role", "menu");
    menu.hidden = true;
    body.appendChild(menu);
    var opener = null, closing = null, shutting = false, placedAt = 0;
    // The one way a menu closes (`Esc`, an outside press, its chip removed, the page scrolled
    // or resized, the focus gone elsewhere, another state from the address). The focus goes
    // back to the opener when asked or when it was in the menu, to Add filter when the opener
    // went with an empty filter.
    function closeMenu(refocus) {
      if (menu.hidden) { return; }
      var inside = menu.contains(document.activeElement);
      shutting = true;
      menu.hidden = true;
      while (menu.firstChild) { menu.removeChild(menu.firstChild); }
      if (opener) { opener.setAttribute("aria-expanded", "false"); }
      var back = opener, then = closing;
      opener = null;
      closing = null;
      if (then) { then(); }
      shutting = false;
      if (refocus || inside) { (back && bar.contains(back) ? back : add).focus(); }
    }
    function position() {
      var r = opener.getBoundingClientRect(), w = window.innerWidth, h = window.innerHeight;
      var bottom = r.top + r.height, below = h - bottom - 12, above = r.top - 12;
      menu.style.maxWidth = Math.min(360, w - 16) + "px";
      if (below < 200 && above > below) {
        menu.style.top = "";
        menu.style.bottom = (h - r.top + 4) + "px";
        menu.style.maxHeight = above + "px";
      } else {
        menu.style.bottom = "";
        menu.style.top = (bottom + 4) + "px";
        menu.style.maxHeight = below + "px";
      }
      var mw = menu.getBoundingClientRect().width || 0;
      menu.style.left = Math.max(8, Math.min(r.left || 0, w - mw - 8)) + "px";
      placedAt = window.scrollY;
    }
    function toggle(from, fill, then) {
      var was = opener;
      closeMenu(false);
      if (was === from) { return; }
      opener = from;
      closing = then || null;
      menu.setAttribute("aria-label", from.textContent);
      fill(menu);
      from.setAttribute("aria-expanded", "true");
      menu.hidden = false;
      position();
      var first = menu.querySelector("button");
      if (first) { first.focus(); }
    }
    function heading(m, text) { m.appendChild(el("p", "fbar-group", text)); }
    // What choosing each value would show (R10): how many items have it, and how many of those
    // pass the search and the other filters; worked out when the menu opens and after each
    // change made in it.
    function valueCounts(d, list) {
      var on = active(), n = needle(), filtering = on.length > 0 || n !== "";
      list.forEach(function (x) {
        var c = tally(items.filter(function (it) {
          return (it.f[d.id] || []).indexOf(x.v) >= 0;
        }), function (it) { return matches(it, on, n, d); });
        x.b.setAttribute("data-n", counted(c.total, c.match, filtering));
        x.b.setAttribute("aria-label", d.names[x.v] + ", " + (filtering
          ? c.total + " in all, " + c.match + " with the other filters" : c.total + " in all"));
      });
    }
    function valueMenu(m, d) {
      var list = [];
      d.values.forEach(function (v) {
        var on = (st.f[d.id] || []).indexOf(v) >= 0;
        if (!d.held[v] && !on) { return; }
        var b = button("", d.names[v],
          { role: "menuitemcheckbox", "aria-checked": on ? "true" : "false" });
        b.addEventListener("click", function () {
          var vals = (st.f[d.id] || []).slice(), at = vals.indexOf(v);
          if (at >= 0) { vals.splice(at, 1); } else { vals.push(v); }
          st.f[d.id] = inOrder(d, vals);
          b.setAttribute("aria-checked", at >= 0 ? "false" : "true");
          say("");
          commit();
          valueCounts(d, list);
        });
        m.appendChild(b);
        list.push({ v: v, b: b });
      });
      valueCounts(d, list);
    }
    // A filter left with no value goes when its menu closes.
    function dropEmpty() {
      var gone = dims.some(function (d) { return d.id in st.f && !st.f[d.id].length; });
      dims.forEach(function (d) {
        if (d.id in st.f && !st.f[d.id].length) { delete st.f[d.id]; }
      });
      if (gone) { apply(); }
    }
    add.addEventListener("click", function () {
      toggle(add, function (m) {
        var any = false;
        dims.forEach(function (d) {
          if (d.id in st.f || !Object.keys(d.held).length) { return; }
          any = true;
          var b = button("", d.name, { role: "menuitem" });
          b.addEventListener("click", function () {
            closeMenu(false);
            st.f[d.id] = [];
            chips();
            var c = chipOf[d.id];
            toggle(c.edit, function (mm) { valueMenu(mm, d); }, dropEmpty);
          });
          m.appendChild(b);
        });
        if (!any) { m.appendChild(el("p", "", "Every filter is in use.")); }
      });
    });

    // Views (R16): the built-in ones, then the reader's, kept per scope, page and side.
    function saved() {
      var v = read(mine + "views");
      return Array.isArray(v) ? v.filter(function (x) {
        return x && typeof x === "object" && typeof x.name === "string" && x.name !== "";
      }) : [];
    }
    function current(name) {
      var v = { name: name, f: remembered().f, q: st.q, sort: st.sort };
      if (groups.length) { v.group = st.group; }
      return v;
    }
    // A built-in view keeps the grouping; a saved one brings its own, the default when it was
    // saved before there were groupings.
    function applyView(v, from, kept) {
      take({ f: v.f, q: v.q, sort: v.sort, group: kept ? st.group : v.group }, from);
      arrange();
      commit();
    }
    function keepViews(list, said) {
      say(store && keep(mine + "views", list) ? said
        : "Views cannot be saved: this browser does not let the page keep anything.");
    }
    // The current view as *name*, in place of the saved one of that name: the views are read
    // again, so one saved meanwhile elsewhere stays. *said*: what the bar says it did.
    function putView(name, said) {
      var all = saved(), at = -1;
      all.forEach(function (v, i) { if (v.name === name) { at = i; } });
      if (at >= 0) { all[at] = current(name); } else { all.push(current(name)); }
      closeMenu(true);
      keepViews(all, (said || (at >= 0 ? "Replaced" : "Saved")) + " the view " + name + ".");
    }
    function sortBy(v) {
      st.sort = v;
      sorter.value = v;
      say("");
      arrange();
      commit();
    }
    function groupBy(v) {
      st.group = v;
      grouper.value = v;
      say("");
      arrange();
      commit();
    }
    // Where the bar is too narrow to show the grouping and the sort, the Views menu holds them.
    function radios(m, title, list, current, choose) {
      heading(m, title);
      list.forEach(function (o) {
        var b = button("", o.name, { role: "menuitemradio", "aria-label": title + ": " + o.name,
          "aria-checked": o.id === current ? "true" : "false" });
        b.addEventListener("click", function () {
          closeMenu(true);
          choose(o.id);
        });
        m.appendChild(b);
      });
    }
    function viewButton(v, kept) {
      var b = button("", v.name, { role: "menuitem" });
      b.addEventListener("click", function () {
        closeMenu(true);
        applyView(v, "the view " + v.name, kept);
      });
      return b;
    }
    // A saved view: apply, replace, delete.
    function savedRow(v) {
      var row = el("div", "fbar-saved");
      var swap = button("", "Replace", { role: "menuitem",
        "aria-label": "Replace the view " + v.name + " with the current one" });
      swap.addEventListener("click", function () { putView(v.name, "Replaced"); });
      var del = button("", "Delete", { role: "menuitem",
        "aria-label": "Delete the view " + v.name });
      del.addEventListener("click", function () {
        closeMenu(true);
        keepViews(saved().filter(function (x) { return x.name !== v.name; }),
          "Deleted the view " + v.name + ".");
      });
      [viewButton(v, false), swap, del].forEach(function (b) { row.appendChild(b); });
      return row;
    }
    function viewMenu(m) {
      if (grouper && !grouper.getClientRects().length) {
        radios(m, "Group by", groups, st.group, groupBy);
      }
      if (sorter && !sorter.getClientRects().length) {
        radios(m, "Sort", slice(sorter.querySelectorAll("option")).map(function (o) {
          return { id: o.getAttribute("value"), name: o.textContent };
        }), st.sort, sortBy);
      }
      if (builtin.length) {
        heading(m, "Built-in");
        builtin.forEach(function (v) { m.appendChild(viewButton(v, true)); });
      }
      heading(m, "Saved");
      var list = saved();
      if (!store) { m.appendChild(el("p", "", "This browser does not let the page keep views.")); }
      else if (!list.length) { m.appendChild(el("p", "", "No saved views.")); }
      list.forEach(function (v) { m.appendChild(savedRow(v)); });
      saveForm(m);
    }
    function saveForm(m) {
      var form = el("div", "fbar-save");
      var name = el("input", "");
      name.type = "text";
      name.setAttribute("type", "text");
      name.setAttribute("aria-label", "Name of the view");
      name.setAttribute("placeholder", "Name");
      var save = button("", "Save the current view", { role: "menuitem" });
      // Why a name is refused is said here, beside the field, while the menu stays open: a note
      // in the bar would move the page under it.
      var why = el("p", "fbar-why");
      why.id = "fbar-why";
      why.setAttribute("role", "status");
      function refuse(text) {
        why.textContent = text;
        if (!text) {
          name.removeAttribute("aria-invalid");
          name.removeAttribute("aria-describedby");
          return;
        }
        name.setAttribute("aria-invalid", "true");
        name.setAttribute("aria-describedby", why.id);
        name.focus();
        menu.scrollTop = menu.scrollHeight;
      }
      function saveAs() {
        var n = (name.value || "").trim();
        if (!n) { refuse("Name the view first."); return; }
        if (builtin.some(function (v) { return v.name === n; })) {
          refuse("A built-in view is called " + n + ": choose another name.");
          return;
        }
        putView(n);
      }
      save.addEventListener("click", saveAs);
      name.addEventListener("input", function () { refuse(""); });
      name.addEventListener("keydown", function (e) {
        if (e.key === "Enter") { e.preventDefault(); saveAs(); }
      });
      form.appendChild(name);
      form.appendChild(save);
      m.appendChild(form);
      m.appendChild(why);
    }
    viewsButton.addEventListener("click", function () { toggle(viewsButton, viewMenu); });

    // `Esc` closes an open menu before anything else (R11); the arrows move within it.
    document.addEventListener("keydown", function (e) {
      if (menu.hidden || e.defaultPrevented) { return; }
      if (e.key === "Escape" || e.key === "Esc") {
        e.preventDefault();
        closeMenu(true);
        return;
      }
      if (!menu.contains(e.target)) { return; }
      var stops = slice(menu.querySelectorAll("button, input"));
      var at = stops.indexOf(e.target), to = -1;
      if (e.key === "ArrowDown") { to = (at + 1) % stops.length; }
      else if (e.key === "ArrowUp") { to = (at + stops.length - 1) % stops.length; }
      else if (e.key === "Home") { to = 0; }
      else if (e.key === "End") { to = stops.length - 1; }
      if (to >= 0 && e.target.tagName !== "INPUT") { e.preventDefault(); stops[to].focus(); }
    });
    // A click elsewhere closes the menu; one on an item a menu just took away does not.
    document.addEventListener("click", function (e) {
      var t = e.target;
      if (menu.hidden || !body.contains(t) || menu.contains(t) || (opener && opener.contains(t))) {
        return;
      }
      closeMenu(false);
    });
    // The focus landing anywhere but the menu or its opener (Tab past its last control, round
    // to the top bar) closes it, the focus staying where the reader sent it. Not the focus a
    // mouse press or a tap moves: closing may take an empty chip away and move what was pressed
    // before the button is released, so its click closes the menu instead.
    var pressing = false;
    document.addEventListener("mousedown", function (e) { pressing = !e.button; }, true);
    ["mouseup", "dragend"].forEach(function (t) {
      document.addEventListener(t, function () { pressing = false; }, true);
    });
    document.addEventListener("focusin", function (e) {
      var to = e.target;
      if (menu.hidden || shutting || pressing || !to || menu.contains(to) ||
          (opener && opener.contains(to))) {
        return;
      }
      closeMenu(false);
    });
    // Not a scroll the browser makes when a filter leaves the page shorter: the menu was placed
    // after it.
    window.addEventListener("scroll", function () {
      if (window.scrollY !== placedAt) { closeMenu(false); }
    });
    window.addEventListener("resize", function () { closeMenu(false); fit(); });
    // The inspector docking or leaving changes the bar's width at once.
    document.addEventListener("fr:layout", fit);

    q.addEventListener("input", function () {
      st.q = q.value || "";
      say("");
      commit(true);
    });
    if (sorter) {
      sorter.addEventListener("change", function () { sortBy(sorter.value); });
    }
    if (grouper) {
      grouper.addEventListener("change", function () { groupBy(grouper.value); });
    }
    clear.addEventListener("click", function () {
      st.f = Object.create(null);
      st.q = "";
      q.value = "";
      say("");
      commit();
    });

    api.id = id;
    api.read = function (name) { return read(mine + name); };
    api.take = take;
    api.fromAddress = fromAddress;
    api.arrange = arrange;
    api.apply = apply;
    // The side shows or goes: its bar and every section of it.
    api.display = function (on) {
      bar.hidden = !on;
      if (id) {
        each(document.querySelectorAll("[data-side]"), function (n) {
          if (n !== bar && n.getAttribute("data-side") === id && !bar.contains(n)) {
            n.hidden = !on;
          }
        });
      }
      if (on) { fit(); }
    };
    // The address shows this side as it is now; *keepAnchor*: it keeps its anchor.
    api.address = function (keepAnchor) { A.write(changes(), "replace", keepAnchor); };
    // A grouping the address names alone: the rest of the state stays (R12).
    api.regroup = function (g) {
      if (grouping(g)) {
        st.group = g;
        if (grouper) { grouper.value = g; }
      } else { say("Left out what this page does not have, from the address: group " + g + "."); }
    };
    // An anchor into this side (R13, R19): the grouping that holds it shows, and the filters
    // and the search, when they hide it, are cleared and the bar says so; the address keeps the
    // anchor, and nothing is remembered. A search still to be written is the reader's: written
    // with the anchor kept, or dropped with the filters the link clears. *turned*: the page
    // turned to this side for it.
    api.anchored = function (t, turned) {
      var pending = cancelTyping();
      closeMenu(false);
      var moved = !!turned;
      if (t) {
        var g = t.closest("[data-group]");
        if (g && g.hidden && grouping(g.getAttribute("data-group"))) {
          st.group = g.getAttribute("data-group");
          if (grouper) { grouper.value = st.group; }
          arrange();
          moved = true;
        }
        // What hides the target is judged in the grouping that now shows. A tab panel not
        // selected hides nothing the filters could show: its tab set selects it for the anchor.
        if (moved) { apply(); }
        var hid = false;
        for (var n = t; n; n = n.parentElement) {
          if (n.hidden && n.getAttribute("role") !== "tabpanel") { hid = true; }
        }
        if (hid) {
          st = { f: Object.create(null), q: "", sort: st.sort, group: st.group };
          q.value = "";
          apply();
          say("The filters and the search were cleared to show the link's target.");
          moved = true;
        }
      }
      if (moved) { A.write(changes(), "replace", true); }
      else if (pending) { write(true); }
    };
    // An address followed or typed over that carries a state brings it (R8).
    api.follow = function (quiet) {
      cancelTyping();
      closeMenu(false);
      take(fromAddress(), "the address", quiet);
      arrange();
      apply();
    };
    // The side goes: a search still to be written and an open menu go with it.
    api.leave = function () { cancelTyping(); closeMenu(false); };
    // A width change from outside lays the bar out again; its own changes already did.
    var wide = -1;
    new ResizeObserver(function () {
      var w = gauge.getBoundingClientRect().width;
      if (w !== wide) { wide = w; fit(); }
    }).observe(gauge);
    return api;
  }

  // The owner: which side shows (R1, R12), the switch and its counts, and the address.
  var switcher = document.querySelector("div.fsides");
  var switches = switcher ? slice(switcher.querySelectorAll("button[data-show]")) : [];
  var sides = [], showing = null;
  function side(name) {
    for (var i = 0; i < sides.length; i += 1) { if (sides[i].id === name) { return sides[i]; } }
    return null;
  }
  function tallied() {
    switches.forEach(function (b) {
      var s = side(b.getAttribute("data-show")), c = b.querySelector("[data-f-count]");
      if (s && c) { writeCount(c, s.tally.total, s.tally.seen, s.tally.filtering); }
    });
  }
  barEls.forEach(function (b) { sides.push(Bar(b, tallied)); });
  var first = (switches.length && side(switches[0].getAttribute("data-show"))) || sides[0];
  sides.forEach(function (s) { s.first = s === first; });
  function nodeSide(n) { return side(sideOf(n)); }
  function show(s) {
    if (showing && showing !== s) { showing.leave(); }
    showing = s;
    sides.forEach(function (x) { x.display(x === s); });
    switches.forEach(function (b) {
      b.setAttribute("aria-pressed", b.getAttribute("data-show") === s.id ? "true" : "false");
    });
  }
  // The side other than the first whose filters *names* all are, none of them the first's:
  // where an address, a view or a memory of before named only pull request filters.
  function onlyOf(names) {
    if (!names.length) { return null; }
    for (var i = 0; i < sides.length; i += 1) {
      var s = sides[i];
      if (s !== first && names.every(function (n) { return s.has(n) && !first.has(n); })) {
        return s;
      }
    }
    return null;
  }
  // The side that lists the issue or pull request *k*, if one does.
  function lister(k) {
    var found = null;
    each(document.querySelectorAll("details.row[data-inspect]"), function (n) {
      if (!found && n.getAttribute("data-inspect") === k) { found = nodeSide(n); }
    });
    return found;
  }
  // The side an address opens (R12): the one `show` names, else the one its filters are all
  // of; one that names only an inspected item, the side that lists it; else the one its
  // anchor is in. What an address derives from goes once the inspector shows another item or
  // the anchor is dropped, so the side that shows, when not the first, is named (`nameSide`).
  function addressed() {
    var asked = side(A.value("show") || "");
    if (asked) { return asked; }
    var names = A.names();
    var filters = names.filter(function (n) { return OWN.indexOf(n) < 0; });
    if (filters.length) { return onlyOf(filters) || first; }
    if (names.length && names.every(function (n) { return n === "inspect"; })) {
      var found = lister(A.value("inspect"));
      if (found) { return found; }
    }
    var t = A.anchor() ? document.getElementById(A.anchor()) : null;
    return (t && nodeSide(t)) || first;
  }
  // The address holds a state of the bar: a grouping alone is not one, it leaves the rest.
  function stated() {
    return A.names().some(function (n) {
      return n !== "inspect" && n !== "show" && n !== "group";
    });
  }
  // An address of before carried the sort of the issues' side: the side it now opens on reads
  // one it lacks as its own default, with no word (R12).
  function quiet(s) { return s !== first && !A.value("show"); }
  // What a side remembered before there were sides: an entry or a view whose filters are all of
  // another side moves there, once; one that mixes them stays, and so does one the browser
  // refuses to keep at its new place.
  function move() {
    if (!store || sides.length < 2) { return; }
    function names(f) { return f && typeof f === "object" ? Object.keys(f) : []; }
    var last = first.read("filters"), to = last && typeof last === "object"
      ? onlyOf(names(last.f)) : null;
    if (to && to.read("filters") === null &&
        keep(to.key("filters"), { f: last.f, sort: to.hasSort(last.sort) ? last.sort : "" })) {
      keep(first.key("filters"), null);
    }
    var views = first.read("views");
    if (!Array.isArray(views)) { return; }
    var stay = [], moved = false;
    views.forEach(function (v) {
      var s = v && typeof v === "object" ? onlyOf(names(v.f)) : null;
      if (!s) { stay.push(v); return; }
      var theirs = s.read("views");
      theirs = Array.isArray(theirs) ? theirs : [];
      theirs.push({ name: v.name, f: v.f, q: v.q, sort: s.hasSort(v.sort) ? v.sort : "" });
      if (keep(s.key("views"), theirs)) { moved = true; } else { stay.push(v); }
    });
    if (moved) { keep(first.key("views"), stay); }
  }
  // The side that shows, when not the first, is named in the address, however it was chosen:
  // the entry is replaced, nothing is remembered, the anchor and everything else stay but a
  // sort of the other side, which the address was read without (`quiet`).
  function nameSide() {
    if (showing !== first && !A.value("show")) {
      var sort = A.value("sort"), changes = { show: [showing.id] };
      if (sort && !showing.hasSort(sort)) { changes.sort = null; }
      A.write(changes, "replace", true);
    }
  }
  switches.forEach(function (b) {
    b.addEventListener("click", function () {
      var s = side(b.getAttribute("data-show"));
      if (!s || s === showing) { return; }
      show(s);
      s.address();
    });
  });
  document.addEventListener("fr:anchor", function (e) {
    var t = document.getElementById(e.detail.id), s = t ? nodeSide(t) : null;
    if (!s) { showing.anchored(null, false); return; }
    var turned = s !== showing;
    if (turned) { show(s); }
    s.anchored(t, turned);
    nameSide();
  });
  // An address followed or typed over that carries a state brings it; Back and Forward keep
  // the current one (R8).
  // A link that names only an issue or a pull request turns to the side that lists it, which
  // keeps its own state; one neither side lists turns nothing.
  document.addEventListener("fr:state", function (e) {
    if (e.detail.how !== "link") { return; }
    if (e.detail.only) {
      var to = lister(A.value("inspect"));
      if (to && to !== showing) { show(to); to.address(true); }
      nameSide();
      return;
    }
    var s = addressed();
    if (s !== showing) { show(s); }
    if (stated()) { s.follow(quiet(s)); }
    else if (A.value("group")) {
      s.regroup(A.value("group"));
      s.arrange();
      s.apply();
      s.address(true);
    }
    nameSide();
  });

  // On load the address wins for the side it opens when it carries a state, and is not
  // remembered until the reader changes something; else each side's filters, sort and grouping
  // last used come back, never the search (R18), else its starting filter (R5).
  move();
  var at = addressed(), given = stated();
  sides.forEach(function (s) {
    if (s === at && given) { s.take(s.fromAddress(), "the address", quiet(s)); return; }
    var last = s.read("filters");
    if (last && typeof last === "object") {
      s.take({ f: last.f, sort: last.sort, group: last.group }, "what this page remembered");
    } else if (s.startF) { s.take({ f: s.startF }, "its start"); }
    if (s === at && A.value("group")) { s.regroup(A.value("group")); }
  });
  show(at);
  if (switcher) { switcher.hidden = false; }
  sides.forEach(function (s) { s.arrange(); s.apply(); });
  nameSide();
})();
"""
"""The filter bars' one script (R13-R19; spec 2027-01-batch-issue-filters R1-R16), the same on
every page that has a bar, after `ADDRESS_SCRIPT` and the page's own listener."""

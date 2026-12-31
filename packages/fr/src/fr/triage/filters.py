"""The one filter bar of Issues, Overview and Origins (spec 2026-12-batch-triage-interactions
R13-R19, R21).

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
- **`FILTER_SCRIPT`** is one constant for the three pages. It reads the filters and the items
  from the markup, takes the state from the address when the address carries one, else from
  what the page remembers (`fr-triage:<scope>:<page>:filters`, filters and sort, never the
  search), and checks every set of filters, whatever it came from, with one function:
  a name or value the page does not have is left out and the bar says so (R17). A change the
  reader makes writes the address through `frAddress` (`filter=none` once none is left) and
  is remembered; one the page makes to show an anchor's target is not (R19). After each
  change it dispatches `fr:filtered` on `document`, which the page's own small script and the
  inspector's position text follow. Views (`:views`) are kept per scope and page (R16).

Nothing from the facts, the ranking, the address or the browser's storage reaches the script
or is read as markup: names and values are attributes and text of the bar, read with
`getAttribute` and `textContent`, and every text the script writes is `textContent`.
"""

from __future__ import annotations

import html
import re
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass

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
    """A free text value (a theme) as a value id: lower case, runs of space as one `-`."""
    return "-".join(text.lower().split())


def _esc(s: str) -> str:
    return html.escape(s, quote=True)


def item_attrs(item: str, search: str, values: Mapping[str, Iterable[str]]) -> str:
    """The attributes of an item (R14, R15): `data-item`, `data-search` (lower case) and a
    `data-f-<filter>` for each filter of *values* the item has a value for."""
    parts = [f'data-item="{_esc(item)}"', f'data-search="{_esc(search.lower())}"']
    for dim, vals in values.items():
        if joined := " ".join(vals):
            parts.append(f'data-f-{dim}="{_esc(joined)}"')
    return " ".join(parts)


_HELD = re.compile(r'\sdata-f-([a-z][a-z0-9-]*)="([^"]*)"')
_ITEM = re.compile(r'\sdata-item="')


def held(body: str) -> dict[str, set[str]]:
    """The values the items of *body* (the page's own markup) carry, by filter id."""
    out: dict[str, set[str]] = {}
    for dim, vals in _HELD.findall(body):
        out.setdefault(dim, set()).update(html.unescape(vals).split())
    return out


def filter_bar(
    dims: Sequence[Dimension],
    *,
    body: str,
    noun: str,
    sorts: Sequence[tuple[str, str]] = (),
    views: Sequence[View] = (),
) -> str:
    """The bar (R13-R16) over the items of *body*, counted as *noun*; empty when *body* holds
    no item. *sorts* are the sort orders (id, name), the first the default; *views* the
    built-in views. Every text is escaped here."""
    if not _ITEM.search(body):
        return ""
    on_page = held(body)
    dim_html = "".join(
        f'<li data-dim="{_esc(d.id)}" data-name="{_esc(d.name)}"><ul>'
        + "".join(
            f'<li data-value="{_esc(v)}"{" data-held" if v in on_page.get(d.id, ()) else ""}>'
            f"{_esc(name)}</li>"
            for v, name in d.values
        )
        + "</ul></li>"
        for d in dims
    )
    view_html = "".join(
        f"<li data-view {' '.join(f'data-f-{d}="{_esc(" ".join(vs))}"' for d, vs in v.filters)}>"
        f"{_esc(v.name)}</li>"
        for v in views
    )
    sort_html = (
        '<select class="fbar-sort" aria-label="Sort">'
        + "".join(f'<option value="{_esc(s)}">{_esc(name)}</option>' for s, name in sorts)
        + "</select>"
        if sorts
        else ""
    )
    return (
        f'<div class="fbar" role="search" aria-label="Filter the {_esc(noun)}" '
        f'data-noun="{_esc(noun)}" hidden>'
        f'<input type="search" class="fbar-q" placeholder="Search" '
        f'aria-label="Search the {_esc(noun)}">'
        '<button type="button" class="fbar-add" aria-haspopup="menu" aria-expanded="false">'
        'Add filter</button><span class="fbar-chips"></span>'
        '<button type="button" class="fbar-views" aria-haspopup="menu" aria-expanded="false">'
        f'Views</button>{sort_html}<button type="button" class="fbar-clear">Clear</button>'
        '<span class="fbar-count" role="status"></span>'
        '<p class="fbar-note" role="status" hidden></p>'
        f'<ul class="fbar-dims" hidden>{dim_html}</ul>'
        f'<ul class="fbar-builtin" hidden>{view_html}</ul></div>'
    )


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
.fbar { position: sticky; top: var(--bar); z-index: 3; display: flex; flex-wrap: wrap;
  gap: 6px 8px; align-items: center; margin: 12px 0 0; padding: 8px 0;
  background: var(--ground); border-bottom: 1px solid var(--line); min-width: 0; }
.fbar > * { flex: 0 0 auto; }
.fbar input, .fbar button, .fbar select { font: inherit; font-size: .85rem; color: var(--ink);
  background: var(--surface); border: 1px solid var(--line); border-radius: 6px;
  padding: 4px 10px; min-width: 0; }
.fbar button { cursor: pointer; }
.fbar input.fbar-q { flex: 0 1 220px; width: 220px; min-width: 110px; }
.fbar-chips { display: flex; gap: 6px; flex: 1 1 0; min-width: 0; overflow-x: auto;
  scrollbar-width: none; }
.fbar-chips::-webkit-scrollbar { display: none; }
.fbar-chip { display: inline-flex; flex: 0 0 auto; border: 1px solid var(--accent);
  border-radius: 999px; overflow: hidden; background: var(--surface); }
.fbar .fbar-chip button { border: 0; border-radius: 0; background: transparent;
  padding: 3px 8px; white-space: nowrap; max-width: 280px; overflow: hidden;
  text-overflow: ellipsis; }
.fbar .fbar-chip .fbar-chip-x { border-left: 1px solid var(--line); color: var(--muted); }
.fbar-count { font: .82rem var(--mono); color: var(--muted); white-space: nowrap; }
.fbar-count b { color: var(--ink); font-weight: 500; }
main .fbar-note { flex: 1 0 100%; max-width: none; margin: 0; font-size: .85rem;
  color: var(--sev-2); overflow-wrap: anywhere; }
.fbar :focus-visible, .fbar-menu :focus-visible { outline: 2px solid var(--accent);
  outline-offset: 1px; }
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
@media (max-width: 720px) {
  .fbar { flex-wrap: wrap; }
  .fbar input.fbar-q { flex: 1 1 140px; width: auto; }
  .fbar-chips { order: 10; flex: 1 0 100%; flex-wrap: wrap; overflow: visible; }
  .fbar-chips:empty { display: none; }
  .fbar-note { order: 11; }
}
"""
"""The bar's and its menus' styles (R13): one line on a wide window, where the chips take the
room left and scroll within it; the chips on their own line below 720px, where nothing scrolls
sideways. A note takes a line of its own."""

# The four sort orders of Issues (R15) read the rows' `data-order`, `data-cxrank`,
# `data-filed` and `data-num` in each `[data-f-sort]` list; a page without a sort has none.
FILTER_SCRIPT = """
(function () {
  var A = frAddress, bar = document.querySelector("div.fbar");
  if (!bar) { return; }
  var root = document.documentElement, body = document.body;
  var KEY = "fr-triage:" + (body.getAttribute("data-scope") || "") + ":" +
    (body.getAttribute("data-page") || "") + ":";
  var NOUN = bar.getAttribute("data-noun") || "";
  function each(list, f) { Array.prototype.forEach.call(list, f); }
  function words(v) { return v ? v.split(" ").filter(function (w) { return w !== ""; }) : []; }
  function el(tag, cls, text) {
    var n = document.createElement(tag);
    if (cls) { n.className = cls; }
    if (text) { n.textContent = text; }
    return n;
  }
  function button(cls, text, role) {
    var b = el("button", cls, text);
    b.type = "button";
    b.setAttribute("type", "button");
    if (role) { b.setAttribute("role", role); }
    return b;
  }
  var q = bar.querySelector("input.fbar-q"), add = bar.querySelector("button.fbar-add");
  var chipBox = bar.querySelector("span.fbar-chips");
  var viewsButton = bar.querySelector("button.fbar-views");
  var sorter = bar.querySelector("select.fbar-sort");
  var clear = bar.querySelector("button.fbar-clear");
  var count = bar.querySelector("span.fbar-count"), note = bar.querySelector("p.fbar-note");

  // The filters, as the bar lists them: each value's name, and whether the page holds it.
  var dims = [], byId = Object.create(null);
  each(bar.querySelectorAll("li[data-dim]"), function (n) {
    var d = { id: n.getAttribute("data-dim"), name: n.getAttribute("data-name"), values: [],
      names: Object.create(null), held: Object.create(null) };
    each(n.querySelectorAll("li[data-value]"), function (v) {
      var id = v.getAttribute("data-value");
      d.values.push(id);
      d.names[id] = v.textContent;
      if (v.hasAttribute("data-held")) { d.held[id] = true; }
    });
    dims.push(d);
    byId[d.id] = d;
  });
  var sorts = sorter ? Array.prototype.map.call(sorter.querySelectorAll("option"),
    function (o) { return o.getAttribute("value"); }) : [];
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
  var items = [];
  each(document.querySelectorAll("[data-item]"), function (n) {
    items.push({ n: n, id: n.getAttribute("data-item"),
      search: n.getAttribute("data-search") || "", f: valuesOf(n) });
  });
  // A message that shows when its parent holds items and the filters hide every one.
  var empties = [];
  each(document.querySelectorAll("[data-f-empty]"), function (m) {
    empties.push({ n: m, items: items.filter(function (it) {
      return m.parentElement.contains(it.n);
    }) });
  });

  // The state: the values chosen per filter (an empty list while a new chip is being set,
  // which filters nothing), the search and the sort.
  function fresh() { return { f: Object.create(null), q: "", sort: sorts[0] || "" }; }
  var st = fresh();
  // The names of the address the page does not have: removed at the next write.
  var stray = [];
  function inOrder(d, vals) {
    return d.values.filter(function (v) { return vals.indexOf(v) >= 0; });
  }
  // One check for a set of filters, whatever it came from: the address, a view or what is
  // remembered (R17). What the page has is kept, the rest named.
  function check(raw) {
    var out = fresh(), dropped = [];
    var f = raw && raw.f && typeof raw.f === "object" ? raw.f : {};
    Object.keys(f).forEach(function (name) {
      var d = byId[name];
      if (!d) { dropped.push(name); return; }
      var keep = [];
      (Array.isArray(f[name]) ? f[name] : [f[name]]).forEach(function (v) {
        if (typeof v === "string" && v in d.names) { keep.push(v); }
        else { dropped.push(d.name + " " + String(v)); }
      });
      if (keep.length) { out.f[name] = inOrder(d, keep); }
    });
    if (raw && typeof raw.q === "string") { out.q = raw.q; }
    if (raw && typeof raw.sort === "string" && raw.sort) {
      if (sorts.indexOf(raw.sort) >= 0) { out.sort = raw.sort; }
      else { dropped.push("sort " + raw.sort); }
    }
    return { st: out, dropped: dropped };
  }
  // The address's state, when it carries one: any name but the inspected issue's.
  function fromAddress() {
    var names = A.names().filter(function (n) { return n !== "inspect"; });
    if (!names.length) { return null; }
    var raw = { f: {}, q: A.value("q"), sort: A.value("sort") };
    stray = [];
    names.forEach(function (n) {
      if (n === "q" || n === "sort" || n === "filter") { return; }
      raw.f[n] = A.values(n);
      if (!byId[n]) { stray.push(n); }
    });
    return raw;
  }
  var store = null;
  try { store = localStorage; store.getItem(KEY + "filters"); } catch (e) { store = null; }
  function read(name) {
    try { return JSON.parse(store.getItem(KEY + name) || "null"); } catch (e) { return null; }
  }
  function keep(name, v) {
    try { store.setItem(KEY + name, JSON.stringify(v)); return true; } catch (e) { return false; }
  }
  function say(text) {
    note.textContent = text;
    note.hidden = !text;
  }
  function take(raw, from) {
    var c = check(raw);
    st = c.st;
    q.value = st.q;
    if (sorter) { sorter.value = st.sort; }
    say(c.dropped.length ? "Left out what this page does not have, from " + from + ": " +
      c.dropped.join(", ") + "." : "");
  }
  function active() {
    return dims.filter(function (d) { return d.id in st.f && st.f[d.id].length; });
  }

  var ORDERS = {
    priority: function (a, b) { return a.dataset.order - b.dataset.order; },
    cheap: function (a, b) {
      return (a.dataset.cxrank - b.dataset.cxrank) || (a.dataset.order - b.dataset.order);
    },
    oldest: function (a, b) {
      return a.dataset.filed < b.dataset.filed ? -1 : a.dataset.filed > b.dataset.filed ? 1
        : a.dataset.num - b.dataset.num;
    },
    number: function (a, b) { return a.dataset.num - b.dataset.num; }
  };
  // Values within a filter are alternatives, filters all apply, and an item with no value
  // for a filter matches none of its values (R14).
  function matches(it, on, needle) {
    if (needle && it.search.indexOf(needle) < 0) { return false; }
    return on.every(function (d) {
      var mine = it.f[d.id] || [];
      return st.f[d.id].some(function (v) { return mine.indexOf(v) >= 0; });
    });
  }
  function apply() {
    var on = active(), needle = st.q.trim().toLowerCase();
    var all = Object.create(null), shown = Object.create(null), total = 0, seen = 0;
    items.forEach(function (it) {
      var ok = matches(it, on, needle);
      it.n.hidden = !ok;
      if (!(it.id in all)) { all[it.id] = true; total += 1; }
      if (ok && !(it.id in shown)) { shown[it.id] = true; seen += 1; }
    });
    var order = ORDERS[st.sort];
    if (order) {
      each(document.querySelectorAll("[data-f-sort]"), function (box) {
        var kids = Array.prototype.slice.call(box.children);
        kids.sort(order);
        kids.forEach(function (k) { box.appendChild(k); });
      });
    }
    empties.forEach(function (e) {
      e.n.hidden = !e.items.length || e.items.some(function (it) { return !it.n.hidden; });
    });
    count.textContent = "";
    if (total && !seen) { count.appendChild(document.createTextNode("Nothing matches: ")); }
    count.appendChild(el("b", "", String(seen)));
    count.appendChild(document.createTextNode(" of " + total + " " + NOUN));
    chips();
    document.dispatchEvent(new CustomEvent("fr:filtered", {
      detail: { shown: seen, total: total } }));
  }
  // The address carries the whole state once the reader changed it (R17): `filter=none`
  // when no filter is left, and the names the page does not have are taken out.
  function changes() {
    var out = {};
    dims.forEach(function (d) {
      out[d.id] = d.id in st.f && st.f[d.id].length ? st.f[d.id] : null;
    });
    out.q = st.q ? [st.q] : null;
    if (sorter) { out.sort = [st.sort]; }
    out.filter = active().length ? null : ["none"];
    stray.forEach(function (n) { out[n] = null; });
    stray = [];
    return out;
  }
  function remembered() {
    var f = {};
    active().forEach(function (d) { f[d.id] = st.f[d.id]; });
    return { f: f, sort: st.sort };
  }
  // A change the reader made: shown at once, written and remembered (the search a moment
  // after the typing stops).
  var typing = 0;
  function write() {
    clearTimeout(typing);
    typing = 0;
    A.write(changes(), "replace");
    keep("filters", remembered());
  }
  function commit(later) {
    apply();
    clearTimeout(typing);
    if (later) { typing = setTimeout(write, 300); } else { write(); }
  }

  // The chips: one per filter in use, in the bar's order, each opening its values and with a
  // control that removes it.
  var chipOf = Object.create(null);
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
        c.edit = button("fbar-chip-edit", "");
        c.edit.setAttribute("aria-haspopup", "menu");
        c.edit.setAttribute("aria-expanded", "false");
        c.x = button("fbar-chip-x", "\\u00d7");
        c.x.setAttribute("aria-label", "Remove the filter " + d.name);
        c.edit.addEventListener("click", function () {
          toggle(c.edit, function (m) { valueMenu(m, d); }, dropEmpty);
        });
        c.x.addEventListener("click", function () {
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
      c.edit.textContent = d.name + ": " + (vals.length
        ? vals.map(function (v) { return d.names[v]; }).join(", ") : "choose");
    });
  }
  // The bar is the page's sticky bar: `--local` follows its height, so an anchor lands below it.
  function height() {
    root.style.setProperty("--local", Math.ceil(bar.getBoundingClientRect().height) + "px");
  }

  // One menu at a time, placed in the window beside its opener, never cut by the bar.
  var menu = el("div", "fbar-menu");
  menu.setAttribute("role", "menu");
  menu.hidden = true;
  body.appendChild(menu);
  var opener = null, closing = null;
  function closeMenu(refocus) {
    if (menu.hidden) { return; }
    menu.hidden = true;
    while (menu.firstChild) { menu.removeChild(menu.firstChild); }
    if (opener) { opener.setAttribute("aria-expanded", "false"); }
    var back = opener, then = closing;
    opener = null;
    closing = null;
    if (then) { then(); }
    if (refocus && back) { back.focus(); }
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
    var r = from.getBoundingClientRect(), w = window.innerWidth, h = window.innerHeight;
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
    var first = menu.querySelector("button");
    if (first) { first.focus(); }
  }
  function heading(m, text) { m.appendChild(el("p", "fbar-group", text)); }
  function valueMenu(m, d) {
    d.values.forEach(function (v) {
      var on = (st.f[d.id] || []).indexOf(v) >= 0;
      if (!d.held[v] && !on) { return; }
      var b = button("", d.names[v], "menuitemcheckbox");
      b.setAttribute("aria-checked", on ? "true" : "false");
      b.addEventListener("click", function () {
        var vals = (st.f[d.id] || []).slice(), at = vals.indexOf(v);
        if (at >= 0) { vals.splice(at, 1); } else { vals.push(v); }
        st.f[d.id] = inOrder(d, vals);
        b.setAttribute("aria-checked", at >= 0 ? "false" : "true");
        say("");
        commit();
      });
      m.appendChild(b);
    });
  }
  // A filter left with no value goes when its menu closes.
  function dropEmpty() {
    var gone = dims.some(function (d) { return d.id in st.f && !st.f[d.id].length; });
    dims.forEach(function (d) { if (d.id in st.f && !st.f[d.id].length) { delete st.f[d.id]; } });
    if (gone) { apply(); }
  }
  add.addEventListener("click", function () {
    toggle(add, function (m) {
      var any = false;
      dims.forEach(function (d) {
        if (d.id in st.f || !Object.keys(d.held).length) { return; }
        any = true;
        var b = button("", d.name, "menuitem");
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

  // Views (R16): the built-in ones, then the reader's, kept per scope and page.
  function saved() {
    var v = read("views");
    return Array.isArray(v) ? v.filter(function (x) {
      return x && typeof x === "object" && typeof x.name === "string" && x.name !== "";
    }) : [];
  }
  function current(name) {
    return { name: name, f: remembered().f, q: st.q, sort: st.sort };
  }
  function applyView(v, from) {
    take({ f: v.f, q: v.q, sort: v.sort }, from);
    commit();
  }
  function keepViews(list, done) {
    if (!store || !keep("views", list)) {
      say("Views cannot be saved: this browser does not let the page keep anything.");
      return false;
    }
    say(done);
    return true;
  }
  function viewMenu(m) {
    if (builtin.length) {
      heading(m, "Built-in");
      builtin.forEach(function (v) {
        var b = button("", v.name, "menuitem");
        b.addEventListener("click", function () {
          closeMenu(true);
          applyView(v, "the view " + v.name);
        });
        m.appendChild(b);
      });
    }
    heading(m, "Saved");
    var list = saved();
    if (!store) { m.appendChild(el("p", "", "This browser does not let the page keep views.")); }
    else if (!list.length) { m.appendChild(el("p", "", "No saved views.")); }
    list.forEach(function (v, i) {
      var row = el("div", "fbar-saved");
      var use = button("", v.name, "menuitem");
      use.addEventListener("click", function () {
        closeMenu(true);
        applyView(v, "the view " + v.name);
      });
      var swap = button("", "Replace", "menuitem");
      swap.setAttribute("aria-label", "Replace the view " + v.name + " with the current one");
      swap.addEventListener("click", function () {
        list[i] = current(v.name);
        closeMenu(true);
        keepViews(list, "Replaced the view " + v.name + ".");
      });
      var del = button("", "Delete", "menuitem");
      del.setAttribute("aria-label", "Delete the view " + v.name);
      del.addEventListener("click", function () {
        list.splice(i, 1);
        closeMenu(true);
        keepViews(list, "Deleted the view " + v.name + ".");
      });
      row.appendChild(use);
      row.appendChild(swap);
      row.appendChild(del);
      m.appendChild(row);
    });
    var form = el("div", "fbar-save");
    var name = el("input", "");
    name.type = "text";
    name.setAttribute("type", "text");
    name.setAttribute("aria-label", "Name of the view");
    name.setAttribute("placeholder", "Name");
    var save = button("", "Save the current view", "menuitem");
    function saveAs() {
      var n = (name.value || "").trim();
      if (!n) { say("Name the view first."); return; }
      if (builtin.some(function (v) { return v.name === n; })) {
        say("A built-in view is called " + n + ": choose another name.");
        return;
      }
      var all = saved(), at = -1;
      all.forEach(function (v, i) { if (v.name === n) { at = i; } });
      if (at >= 0) { all[at] = current(n); } else { all.push(current(n)); }
      closeMenu(true);
      keepViews(all, (at >= 0 ? "Replaced" : "Saved") + " the view " + n + ".");
    }
    save.addEventListener("click", saveAs);
    name.addEventListener("keydown", function (e) {
      if (e.key === "Enter") { e.preventDefault(); saveAs(); }
    });
    form.appendChild(name);
    form.appendChild(save);
    m.appendChild(form);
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
    var stops = Array.prototype.slice.call(menu.querySelectorAll("button, input"));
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
  window.addEventListener("resize", function () { closeMenu(false); });

  q.addEventListener("input", function () {
    st.q = q.value || "";
    say("");
    commit(true);
  });
  if (sorter) {
    sorter.addEventListener("change", function () {
      st.sort = sorter.value;
      say("");
      commit();
    });
  }
  clear.addEventListener("click", function () {
    st.f = Object.create(null);
    st.q = "";
    q.value = "";
    say("");
    commit();
  });

  // An anchor whose target the filters or the search hide clears them first (R19); what is
  // remembered stays, and the address keeps the anchor.
  function hides(n) {
    for (; n; n = n.parentElement) {
      if (n.hidden && n.hasAttribute("data-item")) { return true; }
    }
    return false;
  }
  document.addEventListener("fr:anchor", function (e) {
    var t = document.getElementById(e.detail.id);
    if (!t || !hides(t)) { return; }
    st = { f: Object.create(null), q: "", sort: st.sort };
    q.value = "";
    apply();
    say("The filters and the search were cleared to show the link's target.");
    A.write(changes(), "replace", true);
  });
  // An address followed or typed over that carries a state brings it; Back and Forward keep
  // the current one (R8).
  document.addEventListener("fr:state", function (e) {
    if (e.detail.how !== "link") { return; }
    var raw = fromAddress();
    if (raw) {
      take(raw, "the address");
      apply();
    }
  });

  // On load the address wins when it carries a state, and is not remembered until the reader
  // changes something; else the filters and sort last used come back, never the search (R18).
  var start = fromAddress();
  if (start) { take(start, "the address"); }
  else {
    var last = read("filters");
    if (last && typeof last === "object") {
      take({ f: last.f, sort: last.sort }, "what this page remembered");
    }
  }
  if (sorter) { sorter.value = st.sort; }
  bar.hidden = false;
  apply();
  new ResizeObserver(height).observe(bar);
})();
"""
"""The filter bar's one script (R13-R19), the same on the three pages, after `ADDRESS_SCRIPT`
and the page's own listener."""

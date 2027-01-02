"""The issue inspector's address, panel and keys (spec 2026-12-batch-triage-interactions R1-R12).

Constants only: this module imports nothing from the renderers, so the shell imports it.

- **`ADDRESS_SCRIPT`** is the first script of every page and the one reader and writer of the
  part of the address after `#`: `#[anchor][&]name=value&name=value`, names and values percent-
  encoded, a list comma-separated. It marks every history entry it has seen
  (`history.state.fr`) and so tells a followed link or a typed address (an unmarked entry: it
  is marked, the current state is added after its anchor, and `fr:anchor` announces the
  anchor), Back and Forward (a marked entry: only the inspected item, its tab and the view are
  taken from it, only the item on the inspector's own close, `fr:state` says so and `fr:step`
  follows) and a change fr makes (`frAddress.write`) apart. What the reader chose for the visit
  (`frAddress.visit`, a batch's tab) is kept in every entry fr writes. On load it announces the
  anchor once the page's scripts ran. The browser restores no scroll position, so a step through
  the history moves nothing (the inspector closes by going back); the position is kept in the
  entry's state while the page is alive (Chrome drops a write made while the page is left),
  with the sections that differ from the state the page loaded in, and a return to the page (a
  reload, or a step back to it from another page) restores those sections, then the position,
  revealing nothing again. Only a visit reveals the anchor or the issue. It starts with
  `frDom`, the three element helpers the inspector and the filter bar build their controls
  with.
- **`INSPECT_SCRIPT`** and **`INSPECT_CSS`** are the inspector: one panel at the right edge,
  docked from 900px and covering the window below it; the separator that sets its width; the
  place keeping; the keys and the key list; and the tabs of a batch's record on Operations
  (spec 2027-01-batch-wave-operations R16-R18), whose tab is in the address while the batch is
  shown. An issue has no tabs.

Nothing from the facts, the ranking, the address or the browser's storage is parsed as HTML
or put in a selector: a record is cloned from its row or its `<template>`, found by comparing
attribute values, and every text the script writes is `textContent`.
"""

from __future__ import annotations

import json

from fr.triage.components import page

ADDRESS_SCRIPT = """
var frDom = {
  each: function (list, f) { Array.prototype.forEach.call(list, f); },
  el: function (tag, cls, text) {
    var n = document.createElement(tag);
    if (cls) { n.className = cls; }
    if (text) { n.textContent = text; }
    return n;
  },
  // *attrs* maps an attribute's name to its value.
  button: function (cls, text, attrs) {
    var b = frDom.el("button", cls, text);
    b.setAttribute("type", "button");
    Object.keys(attrs || {}).forEach(function (name) { b.setAttribute(name, attrs[name]); });
    return b;
  }
};
var frAddress = (function () {
  var each = frDom.each;
  function parse(hash) {
    var out = { anchor: "", pairs: [] };
    (hash || "").replace(/^#/, "").split("&").forEach(function (part, i) {
      if (!part) { return; }
      var eq = part.indexOf("=");
      try {
        if (eq < 0) {
          if (i === 0) { out.anchor = decodeURIComponent(part); }
          return;
        }
        var name = decodeURIComponent(part.slice(0, eq));
        var values = part.slice(eq + 1).split(",").map(decodeURIComponent)
          .filter(function (v) { return v !== ""; });
        if (name) { out.pairs.push([name, values]); }
      } catch (e) { /* a part that does not decode is left out */ }
    });
    return out;
  }
  function format(anchor, pairs) {
    var parts = anchor ? [encodeURIComponent(anchor)] : [];
    pairs.forEach(function (p) {
      parts.push(encodeURIComponent(p[0]) + "=" + p[1].map(encodeURIComponent).join(","));
    });
    return parts.length ? "#" + parts.join("&") : "";
  }
  function find(pairs, name) {
    for (var i = 0; i < pairs.length; i += 1) { if (pairs[i][0] === name) { return pairs[i]; } }
    return null;
  }
  function first(pairs, name) {
    var p = find(pairs, name);
    return p && p[1].length ? p[1][0] : "";
  }
  function marked(state) { return !!state && typeof state === "object" && state.fr === 1; }
  // The id of what the page shows for a link its entry followed (`state.a`, spec
  // 2027-01-batch-wave-operations R2): kept with the entry, not in the address, carried to the
  // entry an issue opened from it pushes, and cleared once the reader moves on (`moveOn`).
  function held(state) { return marked(state) && typeof state.a === "string" ? state.a : ""; }
  // The address holds a tab exactly while a batch the page holds is shown (spec
  // 2027-01-batch-wave-operations R18): an issue, a batch the page does not hold and no item
  // never carry one, however the address was reached. `put`, the one place that writes the
  // address, holds to it.
  function lawful(pairs) {
    var k = first(pairs, "inspect"), shown = false;
    if (k.indexOf("batch:") === 0) {
      each(document.querySelectorAll("template[data-record]"), function (t) {
        if (t.getAttribute("data-record") === k) { shown = true; }
      });
    }
    return shown ? pairs : pairs.filter(function (p) { return p[0] !== "tab"; });
  }
  function base() { return location.href.split("#")[0]; }
  function emit(type, detail) {
    document.dispatchEvent(new CustomEvent(type, { detail: detail }));
  }
  // What an entry of the history owns: a step to it takes these from it (the inspected item,
  // its tab and the view it showed, spec 2027-01-batch-wave-operations R3, R18), and keeps
  // every other name.
  var OWN = ["inspect", "tab", "view"];
  // The names an address that names only the item holds.
  var ITEM = ["inspect", "tab"];
  // The inspector's own close, going back: what its entry still held, or null.
  var closing = null;
  var how = "navigate";
  try {
    var nav = performance.getEntriesByType("navigation")[0];
    if (nav && nav.type) { how = nav.type; }
  } catch (e) { /* an older browser: a plain visit */ }
  var cur = parse(location.hash);
  var seen = location.href;
  var entry = history.state;
  // What the reader chose for the visit that the address holds only while it is shown (the
  // inspector's tab, R18): kept in every entry fr writes, so a step and a reload keep it.
  var visit = marked(entry) && entry.v && typeof entry.v === "object" ? entry.v : {};
  if (!marked(entry)) {
    try { history.replaceState({ fr: 1 }, "", location.href); } catch (e) { /* none */ }
  }
  // The sections, by id: each `details` with one, and each row a button shows (History's
  // waves), open or not.
  function sections() {
    var out = Object.create(null);
    each(document.querySelectorAll("details[id]"), function (d) { out[d.id] = d.open; });
    each(document.querySelectorAll("button[aria-controls]"), function (b) {
      var t = document.getElementById(b.getAttribute("aria-controls"));
      if (t && !(t.id in out)) { out[t.id] = !t.hidden; }
    });
    return out;
  }
  // `loaded`: the sections as the page loaded in, its own memory applied (remembered folds,
  // Batches' cards) and before any reveal (`settle`). The entry keeps the ones that differ
  // now: `o` opened, `c` closed; an id the page no longer has is ignored, a new one keeps the
  // state the page gives it.
  // `loads`: the sections the filters open, as a load at the current address gives them: a
  // filter that opens or closes one is no difference, the reader closing it is.
  var loaded = null, loads = Object.create(null);
  function differ() {
    var now = sections(), o = [], c = [];
    Object.keys(now).forEach(function (id) {
      var was = id in loads ? loads[id] : loaded[id];
      if (id in loaded && now[id] !== was) { (now[id] ? o : c).push(id); }
    });
    return { o: o, c: c };
  }
  // How a return (`settle`) and the inspector's reveal open or close a section: a `details`,
  // or a row through the button that shows it; any other element is left as it is. A
  // `details` opened here is marked, so a page's own memory does not keep it as one the
  // reader opened.
  function setOpen(n, open) {
    if (n.tagName === "DETAILS") {
      if (open && !n.open) { n.setAttribute("data-revealed", ""); }
      n.open = open;
      return;
    }
    if (!n.id || n.hidden !== open) { return; }
    each(document.querySelectorAll("button[aria-controls]"), function (b) {
      if (b.getAttribute("aria-controls") === n.id && n.hidden === open) { b.click(); }
    });
  }
  // A return whose entry holds a set restores it over the page's own state (one winner);
  // nothing is revealed again.
  var kept = how !== "navigate" && marked(entry) && !!entry.s && Array.isArray(entry.s.o) &&
    Array.isArray(entry.s.c);
  function settle() {
    if (loaded) { return; }
    loaded = sections();
    if (!kept) { return; }
    [[entry.s.o, true], [entry.s.c, false]].forEach(function (set) {
      set[0].forEach(function (id) {
        var n = typeof id === "string" ? document.getElementById(id) : null;
        if (n) { setOpen(n, set[1]); }
      });
    });
  }
  // A step through the history moves nothing (R8): the browser restores no position (a
  // setting each later entry of the page takes over). The entry keeps the position it shows
  // and its sections, written while the page is alive: shortly after a scroll, a section
  // opened or closed or a click, at once when a link is activated, and when fr writes the
  // address.
  history.scrollRestoration = "manual";
  var timer = 0;
  function keep(state) {
    state.y = window.scrollY;
    if (Object.keys(visit).length) { state.v = visit; }
    if (loaded) { state.s = differ(); }
    return state;
  }
  function remember() {
    clearTimeout(timer);
    timer = 0;
    var state = marked(history.state) ? history.state : { fr: 1 };
    var was = JSON.stringify([state.y, state.s]);
    keep(state);
    if (JSON.stringify([state.y, state.s]) === was) { return; }
    try { history.replaceState(state, "", location.href); } catch (e) { /* none */ }
  }
  function later() { if (!timer) { timer = setTimeout(remember, 150); } }
  window.addEventListener("scroll", later);
  document.addEventListener("toggle", later, true);
  function put(state, push) {
    cur = { anchor: cur.anchor, pairs: lawful(cur.pairs) };
    var url = base() + format(cur.anchor, cur.pairs);
    if (push) { remember(); }
    keep(state);
    try {
      if (push) { history.pushState(state, "", url); }
      else { history.replaceState(state, "", url); }
    } catch (e) { /* a browser that refuses keeps the address as it was */ }
    seen = location.href;
  }
  // A step to another entry: through Back or Forward (marked), or a link followed or an
  // address typed over (not yet marked).
  function arrive() {
    if (location.href === seen) { return; }
    seen = location.href;
    var next = parse(location.hash);
    var state = history.state;
    var was = first(cur.pairs, "inspect"), tabbed = first(cur.pairs, "tab");
    if (marked(state)) {
      // The inspector's own close takes only the issue back: the view chosen while it was
      // open stays, and the entry reached is rewritten with it; its anchor and what it held
      // stay only if the reader had not moved on from them meanwhile.
      var own = closing !== null ? ["inspect"] : OWN;
      var stays = closing === null || closing === held(state);
      closing = null;
      if (!stays) { delete state.a; }
      var viewed = first(cur.pairs, "view");
      var others = cur.pairs.filter(function (p) { return own.indexOf(p[0]) < 0; });
      var taken = next.pairs.filter(function (p) { return own.indexOf(p[0]) >= 0; });
      cur = { anchor: stays ? next.anchor : "", pairs: taken.concat(others) };
      put(state, false);
      if (!stays) { emit("fr:moved", {}); }
      emit("fr:step", {});
      if (first(cur.pairs, "inspect") !== was || first(cur.pairs, "view") !== viewed ||
          first(cur.pairs, "tab") !== tabbed) {
        emit("fr:state", { how: "history" });
      }
      return;
    }
    // An address that names only an item (and its tab) keeps the other names in force (the
    // filters, the view); one that names anything else replaces them.
    var only = next.pairs.length &&
      next.pairs.every(function (p) { return ITEM.indexOf(p[0]) >= 0; });
    cur = !next.pairs.length ? { anchor: next.anchor, pairs: cur.pairs }
      : only ? { anchor: next.anchor, pairs: next.pairs.concat(cur.pairs.filter(
        function (p) { return ITEM.indexOf(p[0]) < 0; })) }
      : next;
    put({ fr: 1 }, false);
    // Its own state, when it carries one, wins: the filter bar takes it too. `only`: the link
    // named nothing but the inspected item.
    if (next.pairs.length || first(cur.pairs, "inspect") !== was) {
      emit("fr:state", { how: "link", only: !!only });
    }
    if (cur.anchor) { emit("fr:anchor", { id: cur.anchor }); }
  }
  window.addEventListener("popstate", arrive);
  window.addEventListener("hashchange", arrive);
  // A link to the address already shown moves nothing in the history: announce it again.
  document.addEventListener("click", function (e) {
    var a = e.target && e.target.closest ? e.target.closest("a[href]") : null;
    if (a) { remember(); } else { later(); }
    if (!a || e.defaultPrevented || e.button || e.metaKey || e.ctrlKey || e.shiftKey ||
        e.altKey) { return; }
    if (a.hash && a.hash === location.hash && a.pathname === location.pathname && cur.anchor) {
      emit("fr:anchor", { id: cur.anchor });
    }
  });
  // A return to the page (a reload, or a step through the history from another page) gets its
  // sections back, then its position (R9); one with no set kept opens the sections around the
  // anchor as a visit does. The position is set again once the fonts are in and at `load`,
  // unless the reader has moved: a font that comes in later shifts the lines.
  var returned = how !== "navigate";
  var left = returned && marked(entry) && typeof entry.y === "number" ? entry.y : -1;
  var moved = false;
  function restore() { if (left >= 0 && !moved) { window.scrollTo(0, left); } }
  ["wheel", "touchstart"].forEach(function (t) {
    window.addEventListener(t, function () { moved = true; });
  });
  ["keydown", "pointerdown"].forEach(function (t) {
    document.addEventListener(t, function () { moved = true; });
  });
  document.addEventListener("DOMContentLoaded", function () {
    if (lawful(cur.pairs).length !== cur.pairs.length) {
      put(marked(history.state) ? history.state : { fr: 1 }, false);
    }
    settle();
    if (cur.anchor && !kept) { emit("fr:anchor", { id: cur.anchor }); }
    restore();
    if (left >= 0 && document.fonts && document.fonts.ready) {
      document.fonts.ready.then(restore);
    }
  });
  window.addEventListener("load", restore);
  return {
    // A return to the page, whose position this script restores, not a visit; `kept`: its
    // entry also held its sections, which `settle` restores. A page script that reveals calls
    // `settle` first (the shell's, once the remembered blocks are open).
    returned: returned,
    kept: kept,
    settle: settle,
    setOpen: setOpen,
    loads: function (id, open) { loads[id] = open; },
    anchor: function () { return cur.anchor; },
    held: function () { return held(history.state); },
    // The page shows *id* for the link its entry followed; only ever looked up by id.
    hold: function (id) {
      var state = marked(history.state) ? history.state : { fr: 1 };
      if (state.a === id) { return; }
      state.a = id;
      try { history.replaceState(state, "", location.href); } catch (e) { /* none */ }
    },
    // The reader moved on (a view, a column or a filter of the page's own): the anchor and
    // what the entry held go, *changes* are written, and `fr:moved` says so.
    moveOn: function (changes) {
      var state = history.state;
      if (held(state)) {
        delete state.a;
        try { history.replaceState(state, "", location.href); } catch (e) { /* none */ }
      }
      this.write(changes, "replace");
      emit("fr:moved", {});
    },
    // The visit's choice *name* (a string), or "" when none; with *value*, it is set.
    visit: function (name, value) {
      if (arguments.length < 2) { return typeof visit[name] === "string" ? visit[name] : ""; }
      if (visit[name] === value) { return value; }
      visit[name] = value;
      var state = marked(history.state) ? history.state : { fr: 1 };
      state.v = visit;
      try { history.replaceState(state, "", location.href); } catch (e) { /* none */ }
      return value;
    },
    names: function () { return cur.pairs.map(function (p) { return p[0]; }); },
    value: function (name) { return first(cur.pairs, name); },
    values: function (name) {
      var p = find(cur.pairs, name);
      return p ? p[1].slice() : null;
    },
    // *changes* maps a name to its values (a list) or to null, which removes it. `push`
    // adds an entry marked as the one that opened; `replace` keeps the entry and its mark;
    // `close` goes back from the entry that opened, keeping the view in force, and replaces
    // any other. The anchor is dropped (the reader has moved on), but with *keepAnchor*; what
    // the entry held goes with the entry an opening pushes and survives a close.
    write: function (changes, how, keepAnchor) {
      var pairs = cur.pairs.map(function (p) { return [p[0], p[1].slice()]; });
      Object.keys(changes).forEach(function (name) {
        var p = find(pairs, name);
        var v = changes[name];
        if (v === null || !v.length) {
          pairs = pairs.filter(function (q) { return q[0] !== name; });
        } else if (p) { p[1] = v.slice(); } else { pairs.push([name, v.slice()]); }
      });
      cur = { anchor: keepAnchor ? cur.anchor : "", pairs: pairs };
      var state = marked(history.state) ? history.state : { fr: 1 };
      var fresh = held(state) ? { fr: 1, a: state.a } : { fr: 1 };
      if (how === "push") {
        fresh.opened = 1;
        put(fresh, true);
      } else if (how === "close" && state.opened === 1) {
        seen = "";
        closing = held(state);
        history.back();
      } else { put(how === "close" ? fresh : state, false); }
    }
  };
})();
"""
"""The one owner of the address after `#` (R8, R9, R19): the first script of every page."""

# One table of keys (R10, R11) feeds the handler and the key list. `letter`: switched off
# with the letter and symbol keys.
INSPECT_SCRIPT = """
(function () {
  var A = frAddress, each = frDom.each, el = frDom.el, button = frDom.button;
  var body = document.body, ISSUES = ISSUES_FILE, OPERATIONS = OPERATIONS_FILE;
  A.settle();
  var NARROW = 900, MIN = 320, STEP = 16, FIRST = 480;
  var scope = body.getAttribute("data-scope") || "";
  var WIDTH_KEY = "fr-triage:" + scope + ":inspector", KEYS_KEY = "fr-triage:keys";
  function read(key) { try { return localStorage.getItem(key); } catch (e) { return null; } }
  function keep(key, v) { try { localStorage.setItem(key, v); } catch (e) { /* none */ } }
  // The records, by key: a row holds its own, every other one is a template.
  var rows = Object.create(null), tpls = Object.create(null);
  each(document.querySelectorAll("details.row[data-inspect]"), function (r) {
    var k = r.getAttribute("data-inspect");
    if (!(k in rows)) { rows[k] = r; }
  });
  each(document.querySelectorAll("template[data-record]"), function (t) {
    var k = t.getAttribute("data-record");
    if (!(k in tpls)) { tpls[k] = t; }
  });
  // A page with nothing to inspect (the published Batches copy, R22) gets no panel, keys
  // or key list: no control that does nothing.
  if (!Object.keys(rows).length && !Object.keys(tpls).length) { return; }
  function batchKey(k) { return k.indexOf("batch:") === 0; }
  // A page that holds batches (Operations) says "item" where the word names what is shown
  // (spec 2027-01-batch-wave-operations R16); every other page keeps "issue".
  var ITEM = Object.keys(tpls).some(batchKey) ? "item" : "issue";
  function has(k) { return k in rows || k in tpls; }
  function keyOf(n) { return n.getAttribute("data-inspect") || ""; }
  // An item of the list: a row, or a link outside the panel and outside a row's record (a
  // record's own links are mentions, which reveal nothing).
  function listed(n) {
    if (panel.contains(n)) { return false; }
    if (n.tagName === "DETAILS") { return true; }
    return n.tagName === "A" && !(n.closest && n.closest(".record"));
  }

  // The panel, built here: a page with scripts off has none.
  var panel = el("aside", "inspector");
  panel.setAttribute("aria-label", ITEM.charAt(0).toUpperCase() + ITEM.slice(1) + " inspector");
  panel.hidden = true;
  var edge = el("div", "insp-edge");
  edge.setAttribute("role", "separator");
  edge.setAttribute("aria-orientation", "vertical");
  edge.setAttribute("aria-label", "Inspector width");
  edge.setAttribute("tabindex", "0");
  var bar = el("div", "insp-bar");
  var back = button("insp-back", "Back", { "aria-label": "Back to the list" });
  var prev = button("insp-prev", "Previous", { "aria-label": "Previous " + ITEM });
  var next = button("insp-next", "Next", { "aria-label": "Next " + ITEM });
  var pos = el("span", "insp-pos");
  var full = button("insp-full", "Full width", { "aria-pressed": "false" });
  var shut = button("insp-close", "Close", { "aria-label": "Close the inspector" });
  [back, prev, next, pos, full, shut].forEach(function (n) { bar.appendChild(n); });
  var inner = el("div", "insp-body");
  inner.setAttribute("tabindex", "-1");
  // The live region is outside the panel, which is hidden until the first issue is shown.
  var live = el("p", "insp-live");
  live.setAttribute("aria-live", "polite");
  panel.appendChild(edge);
  panel.appendChild(bar);
  panel.appendChild(inner);
  body.appendChild(panel);
  body.appendChild(live);
  var main = document.querySelector("main"), top = document.querySelector(".topbar");

  // `item`: the element the issue was opened from, which places, steps and closes; the key
  // stands in only when that element is gone or hidden. `last`: the item last used for each
  // key, which an issue the history reopens comes back to. `wide`: full width. `strayed`:
  // while the page was covered, the reader moved to another item or the window changed.
  var now = { key: "", item: null }, last = new Map(), wide = false, covering = false;
  var strayed = false;
  function narrow() { return window.innerWidth < NARROW; }
  // The page is behind the panel: below 900px, or in full width.
  function covered() { return !!now.key && (narrow() || wide); }
  function most() { return Math.max(MIN, Math.floor(window.innerWidth * 7 / 10)); }
  function clamp(w) { return Math.max(MIN, Math.min(most(), Math.round(w))); }
  // The width the reader chose, and the one this window allows.
  var wanted = Number(read(WIDTH_KEY)) || FIRST, width = clamp(wanted);
  // Chrome keeps the boxes of what a closed `details` holds: only `checkVisibility` says it
  // is not shown.
  function shown(n) {
    if (!n) { return false; }
    return n.checkVisibility ? n.checkVisibility() : n.getClientRects().length > 0;
  }

  // The elements that open an issue, in page order, rendered and not hidden, one stop per
  // run of the same key (R10); `of` gives the stop of every element of a run.
  function items() {
    var out = [], lastKey = "";
    out.of = new Map();
    each(document.querySelectorAll("[data-inspect]"), function (n) {
      var k = keyOf(n);
      if (!listed(n) || !has(k) || !shown(n)) { return; }
      if (k !== lastKey) {
        lastKey = k;
        out.push(n);
      }
      out.of.set(n, out.length - 1);
      out.of.set(itemOf(n), out.length - 1);
    });
    return out;
  }
  // The stop of *item*, or, when it is gone or hidden, the first stop of key *k*.
  function stopOf(list, item, k) {
    if (item && keyOf(item) === k && list.of.has(item)) { return list.of.get(item); }
    for (var i = 0; i < list.length; i += 1) { if (keyOf(list[i]) === k) { return i; } }
    return -1;
  }
  // The item last used for key *k* (kept after a close), while it is shown; else the first
  // shown one of the key.
  function used(k) {
    var n = last.get(k);
    return n && shown(n) ? n : firstOf(k, true);
  }
  // A row's link stands for its row.
  function itemOf(n) {
    var row = n.closest ? n.closest("details.row") : null;
    return row && keyOf(row) === keyOf(n) ? row : n;
  }
  function target(n) { return n.tagName === "DETAILS" ? n.firstElementChild || n : n; }
  function firstOf(k, visible) {
    var found = null;
    each(document.querySelectorAll("[data-inspect]"), function (n) {
      if (!found && keyOf(n) === k && listed(n) && (!visible || shown(n))) {
        found = itemOf(n);
      }
    });
    return found;
  }
  // The first of *list* that shows, or null: a page of two sides shows one side's bar and
  // search field at a time.
  function showing(list) {
    var found = null;
    each(list, function (n) { if (!found && !n.hidden && shown(n)) { found = n; } });
    return found;
  }
  // The bottom of what sticks at the top of the window: the top bar, and the filter bar that
  // shows while it is stuck below it. Measured each time, so a bar that grew or wrapped counts.
  function barHeight() {
    var bottom = top ? top.getBoundingClientRect().height : 0;
    var f = showing(document.querySelectorAll("div.fbar"));
    if (f) {
      var r = f.getBoundingClientRect();
      if (r.top <= bottom + 1 && r.top + r.height > bottom) { bottom = r.top + r.height; }
    }
    return bottom;
  }
  function inView() {
    var list = items(), edgeTop = barHeight();
    for (var i = 0; i < list.length; i += 1) {
      if (list[i].getBoundingClientRect().top >= edgeTop) { return list[i]; }
    }
    return null;
  }
  function inWindow(n) {
    if (!shown(n)) { return false; }
    var r = n.getBoundingClientRect();
    return r.top + r.height > barHeight() && r.top < window.innerHeight;
  }
  // When the covering view ends (a close, full width left, the window widened), the page
  // moves only if the reader strayed meanwhile and the used item is out of the window below
  // the sticky bars: then it is brought in. *n* null: an anchor shows its own target.
  function uncover(n) {
    if (n && strayed && shown(n)) {
      var r = n.getBoundingClientRect();
      if (r.top < barHeight() || r.top + r.height > window.innerHeight) {
        n.scrollIntoView({ block: "nearest" });
      }
    }
    strayed = false;
  }

  // Place (R3): the used item stays at the same height in the window while the page
  // narrows or widens; if it is hidden by then, or out of the window (an anchor followed
  // meanwhile), the first item in view takes its part. `hold` takes the height once and
  // `putBack` corrects against it, so a run of changes does not add up rounding errors.
  function hold(item) {
    var n = inWindow(item) ? item : inView();
    return n ? { n: n, top: n.getBoundingClientRect().top, edge: barHeight() } : null;
  }
  // A sticky bar that grew meanwhile (the filter bar wrapping beside the docked inspector)
  // keeps the item below it rather than at a height it now covers.
  function putBack(a) {
    if (!a) { return; }
    var at = a.n.getBoundingClientRect().top;
    var moved = at - (a.top >= a.edge ? Math.max(a.top, barHeight()) : a.top);
    if (moved) { window.scrollBy(0, moved); }
  }
  function place(item, change) {
    var a = hold(item);
    change();
    // The filter bar lays itself out for its new width before the item is put back.
    document.dispatchEvent(new CustomEvent("fr:layout"));
    putBack(a);
  }
  function setWidth(w) {
    width = clamp(w);
    document.documentElement.style.setProperty("--insp-w", width + "px");
    edge.setAttribute("aria-valuemin", String(MIN));
    edge.setAttribute("aria-valuemax", String(most()));
    edge.setAttribute("aria-valuenow", String(width));
  }
  function inert(n, on) {
    if (!n) { return; }
    if (on) { n.setAttribute("inert", ""); } else { n.removeAttribute("inert"); }
  }
  // The page behind the panel can be neither reached nor scrolled; the top bar stays
  // reachable while it shows, above the full-width panel.
  function layout() {
    var open = !!now.key;
    var cover = open && narrow();
    body.classList.toggle("inspecting", open && !cover);
    body.classList.toggle("inspect-cover", cover);
    body.classList.toggle("inspect-full", open && wide);
    document.documentElement.classList.toggle("inspect-cover", cover);
    inert(main, covered());
    inert(top, cover);
    full.setAttribute("aria-pressed", wide ? "true" : "false");
    panel.hidden = !open;
    covering = cover;
  }
  function mark(k) {
    each(document.querySelectorAll(".inspected"), function (n) {
      n.classList.remove("inspected");
      n.removeAttribute("aria-current");
    });
    if (!k) { return; }
    each(document.querySelectorAll("[data-inspect]"), function (n) {
      if (keyOf(n) === k && !panel.contains(n)) {
        var it = itemOf(n);
        it.classList.add("inspected");
        it.setAttribute("aria-current", "true");
      }
    });
  }
  // A row's record is written without its heading, which its summary shows, and without its
  // source line, which the page holds once (`template[data-record-src]`): both are built
  // here from nodes of the page.
  function fromRow(row) {
    var r = row.querySelector(".record");
    if (!r) { return null; }
    var rec = r.cloneNode(true);
    var head = el("div", "record-head"), ref = el("p", "record-key");
    var num = row.querySelector("summary .num"), name = row.querySelector("summary .title");
    var link = num && num.tagName === "A" ? num.cloneNode(false) : el("span", "");
    link.removeAttribute("data-inspect");
    link.removeAttribute("class");
    link.textContent = keyOf(row);
    ref.appendChild(link);
    var title = el("h2", "record-title");
    if (name) { title.appendChild(name.cloneNode(true)); }
    head.appendChild(ref);
    head.appendChild(title);
    rec.insertBefore(head, rec.firstChild);
    var named = rec.getAttribute("data-src"), line = null;
    each(document.querySelectorAll("template[data-record-src]"), function (t) {
      if (!line && t.getAttribute("data-record-src") === named) {
        line = t.content.cloneNode(true);
      }
    });
    if (line) { rec.appendChild(line); }
    return rec;
  }
  // A batch's record holds its panels as `[data-tab]` (spec 2027-01-batch-wave-operations
  // R17, R18): they become tabs with the ARIA pattern of `TABS_SCRIPT`, by mouse and by the
  // arrow keys, Home and End. `tabs` is the set shown, null for an issue, which has none. The
  // tab shown is the one the address names, else the visit's (`frAddress.visit`), else the
  // first; it is in the address while its batch is shown.
  var tabs = null;
  function pick(name, focus) {
    var at = Math.max(0, tabs.names.indexOf(name));
    tabs.buttons.forEach(function (t, j) {
      t.setAttribute("aria-selected", j === at ? "true" : "false");
      t.setAttribute("tabindex", j === at ? "0" : "-1");
      tabs.panels[j].hidden = j !== at;
    });
    if (focus) { tabs.buttons[at].focus(); }
    return tabs.names[at];
  }
  function wantedTab() {
    var named = A.value("tab"), kept = A.visit("tab");
    return tabs.names.indexOf(named) >= 0 ? named : tabs.names.indexOf(kept) >= 0 ? kept
      : tabs.names[0];
  }
  // The tab the address names is the one shown: the visit keeps it, the address is set to it.
  function settleTab(name) {
    A.visit("tab", name);
    if (A.value("tab") !== name) { A.write({ tab: [name] }, "replace", true); }
  }
  function choose(name, focus) { settleTab(pick(name, focus)); }
  function makeTabs() {
    var panels = [];
    each(inner.querySelectorAll("[data-tab]"), function (p) { panels.push(p); });
    if (!panels.length) { return null; }
    var list = el("div", "insp-tabs");
    list.setAttribute("role", "tablist");
    list.setAttribute("aria-label", "Tabs");
    var set = { buttons: [], panels: panels, names: [] };
    panels.forEach(function (p, i) {
      var name = p.getAttribute("data-tab");
      var t = button("", p.getAttribute("data-label") || name,
        { role: "tab", id: "insp-tab-" + i, "aria-controls": "insp-panel-" + i });
      p.id = "insp-panel-" + i;
      p.setAttribute("role", "tabpanel");
      p.setAttribute("aria-labelledby", "insp-tab-" + i);
      p.setAttribute("tabindex", "0");
      t.addEventListener("click", function () { choose(name, false); });
      t.addEventListener("keydown", function (e) {
        var n = panels.length;
        var to = e.key === "ArrowRight" ? (i + 1) % n : e.key === "ArrowLeft" ? (i + n - 1) % n
          : e.key === "Home" ? 0 : e.key === "End" ? n - 1 : -1;
        if (to < 0) { return; }
        e.preventDefault();
        choose(set.names[to], true);
      });
      set.buttons.push(t);
      set.names.push(name);
      list.appendChild(t);
    });
    var rec = panels[0].parentElement;
    rec.insertBefore(list, panels[0]);
    rec.classList.add("tabs");
    rec.classList.add("js");
    return set;
  }
  // A batch's record holds only what its card lacks: what the card holds (its verdict's
  // facts, its PR, its timeline: `data-part`) is built here from the card (R17), without what
  // the card marks as its own (`data-card-only`: Summary has the one party and the one action
  // of the record, R10).
  function fromCard(rec) {
    each(rec.querySelectorAll("[data-from]"), function (slot) {
      var card = document.getElementById(slot.getAttribute("data-from"));
      var part = card ? card.querySelector('[data-part="' + slot.getAttribute("data-part") +
        '"]') : null;
      if (!part) { return; }
      var copy = part.cloneNode(true);
      copy.removeAttribute("data-part");
      each(copy.querySelectorAll("[data-card-only]"), function (own) {
        own.parentElement.removeChild(own);
      });
      slot.appendChild(copy);
    });
    return rec;
  }
  function fill(k) {
    while (inner.firstChild) { inner.removeChild(inner.firstChild); }
    tabs = null;
    var rec = null;
    if (k in rows) { rec = fromRow(rows[k]); }
    else if (k in tpls) { rec = fromCard(tpls[k].content.cloneNode(true)); }
    if (rec) {
      inner.appendChild(rec);
      tabs = makeTabs();
      return true;
    }
    var note = el("p", "insp-missing");
    note.appendChild(el("b", "", k));
    note.appendChild(document.createTextNode(" is not on this page."));
    inner.appendChild(note);
    // A batch is looked for on Operations, an issue on Issues.
    var home = batchKey(k) ? OPERATIONS : ISSUES, found = null;
    var name = batchKey(k) ? "operations" : "issues";
    each(document.querySelectorAll("nav.pages a[href]"), function (n) {
      if (n.getAttribute("href") === home) { found = n; }
    });
    if (found && body.getAttribute("data-page") !== name) {
      var a = el("a", "", "Look for it on the " + (batchKey(k) ? "Operations" : "Issues") +
        " page");
      a.setAttribute("href", home + "#inspect=" + encodeURIComponent(k));
      var p = el("p", "");
      p.appendChild(a);
      inner.appendChild(p);
    }
    return false;
  }
  function where() {
    var list = items();
    var at = stopOf(list, now.item, now.key);
    pos.textContent = at < 0 ? "not in the list" : (at + 1) + " of " + list.length;
    prev.disabled = !list.length || at === 0;
    next.disabled = !list.length || at === list.length - 1;
  }
  function announce(found) {
    var t = inner.querySelector(".record-title");
    var what = found && t ? ": " + t.textContent : ", not on this page";
    live.textContent = "Showing " + now.key + what;
  }

  // Opening, moving and closing go through `show`, which owns the place arithmetic.
  function show(k, item, write) {
    var opening = !now.key;
    var found = false;
    if (covered() && item !== now.item) { strayed = true; }
    if (item && keyOf(item) === k) { last.set(k, item); }
    var tab = "";
    place(item, function () {
      found = fill(k);
      if (tabs) { tab = pick(wantedTab(), false); }
      now.key = k;
      now.item = item;
      mark(k);
      layout();
    });
    inner.scrollTop = 0;
    // The tab is in the address while a batch is shown, and only then (R18).
    var tabbed = tab ? [tab] : null;
    if (write) { A.write({ inspect: [k], tab: tabbed }, opening ? "push" : "replace"); }
    else if (tab !== A.value("tab")) { A.write({ tab: tabbed }, "replace", true); }
    if (tab) { A.visit("tab", tab); }
    where();
    announce(found);
  }
  // *how*: `user` (Close, Back, Esc: the address goes back), `history` (the address already
  // did) or `anchor` (an anchor followed in the covering view: the page shows its target, the
  // address keeps it, and Back brings the issue back).
  function close(how) {
    if (!now.key) { return; }
    var item = used(now.key);
    var wasCovered = covered();
    var focus = panel.contains(document.activeElement) || wasCovered;
    var leave = function () {
      now.key = "";
      tabs = null;
      wide = false;
      mark("");
      layout();
    };
    if (how === "anchor") { leave(); } else { place(item, leave); }
    if (wasCovered) { uncover(how === "anchor" || !item ? null : target(item)); }
    if (how !== "history") { A.write({ inspect: null, tab: null }, "close", how === "anchor"); }
    // The item is where it was: focusing it must not scroll it below the sticky bars.
    if (item && how !== "anchor" && (focus || how === "user")) {
      target(item).focus({ preventScroll: true });
    }
  }
  function into() { inner.focus({ preventScroll: true }); }

  // Revealing an issue an address names (R8, R9): the sections around it open for this visit
  // (`frAddress.setOpen`). *scroll*: bring it into view (a return through the history restores
  // the reader's position instead).
  function reveal(k, scroll) {
    var n = firstOf(k, false);
    if (!n) { return null; }
    for (var p = n.parentElement; p; p = p.parentElement) { A.setOpen(p, true); }
    if (scroll && n.scrollIntoView) { n.scrollIntoView({ block: "center" }); }
    return n;
  }

  // A step from the item in use, or from the focus while nothing is open. The focus stays on
  // Previous or Next when the step started there and it is still enabled; else it moves into
  // the inspector when it was there or the page is covered, and to the item when not.
  function step(dir) {
    var list = items();
    if (!list.length) { return; }
    var f = document.activeElement, at = -1;
    if (now.key) { at = stopOf(list, now.item, now.key); }
    else {
      var from = f && f.closest ? f.closest("[data-inspect]") : null;
      if (from && list.of.has(from)) { at = list.of.get(from); }
    }
    var to;
    if (at >= 0) { to = at + dir; }
    else {
      var first = inView();
      to = first ? list.indexOf(first) : 0;
      if (dir < 0) { to -= 1; }
    }
    if (to < 0 || to >= list.length) { return; }
    var n = list[to];
    if (!now.key) {
      target(n).focus();
      if (n.scrollIntoView) { n.scrollIntoView({ block: "nearest" }); }
      return;
    }
    var inside = panel.contains(f);
    show(keyOf(n), itemOf(n), true);
    if (!covered() && n.scrollIntoView) { n.scrollIntoView({ block: "nearest" }); }
    if ((f === prev || f === next) && !f.disabled) { return; }
    if (inside || covered()) { into(); } else { target(n).focus(); }
  }

  // The key list (R10-R12): a dialog the visible button and `?` open.
  var keyList = el("div", "keylist");
  keyList.setAttribute("role", "dialog");
  keyList.setAttribute("aria-label", "Keys");
  keyList.hidden = true;
  var opener = null;
  function off() { return read(KEYS_KEY) === "off"; }
  function search() { return showing(document.querySelectorAll('input[type="search"]')); }
  var KEYS = [
    { keys: ["j"], shown: "j", what: "Next " + ITEM, letter: true,
      run: function () { step(1); } },
    { keys: ["k"], shown: "k", what: "Previous " + ITEM, letter: true,
      run: function () { step(-1); } },
    { keys: ["Enter"], shown: "Enter",
      what: "Open the " + ITEM + " in focus; again, move into the inspector", native: true },
    { keys: ["Escape", "Esc"], shown: "Esc", what: "Close the key list, then the inspector",
      run: function () {
        if (!keyList.hidden) { closeList(); return true; }
        if (now.key) { close("user"); return true; }
        return false;
      } },
    // Full width leaves first, so the field is not behind the panel; on a phone it stays.
    { keys: ["/"], shown: "/", what: "Go to the search field", letter: true,
      run: function () {
        var s = search();
        if (!s || (now.key && narrow())) { return false; }
        if (wide) { setFull(false); }
        s.focus();
        return true;
      } },
    { keys: ["?"], shown: "?", what: "List the keys", letter: true,
      run: function () { openList(); } }
  ];
  keyList.appendChild(el("h2", "", "Keys"));
  var table = el("table", "");
  KEYS.forEach(function (k) {
    var tr = el("tr", "");
    var th = el("th", "");
    th.appendChild(el("kbd", "", k.shown));
    tr.appendChild(th);
    tr.appendChild(el("td", "", k.what));
    table.appendChild(tr);
  });
  keyList.appendChild(table);
  var label = el("label", "keys-switch");
  var box = el("input", "");
  box.type = "checkbox";
  box.setAttribute("type", "checkbox");
  label.appendChild(box);
  label.appendChild(document.createTextNode(" Letter and symbol keys (j, k, /, ?) on every page"));
  keyList.appendChild(label);
  var done = button("keylist-close", "Close");
  keyList.appendChild(done);
  body.appendChild(keyList);
  var keysButton = button("keys-btn", "Keys",
    { "aria-haspopup": "dialog", "aria-expanded": "false" });
  var barIn = document.querySelector(".topbar-in");
  if (barIn) { barIn.appendChild(keysButton); }
  function openList() {
    opener = document.activeElement;
    box.checked = !off();
    keyList.hidden = false;
    keysButton.setAttribute("aria-expanded", "true");
    box.focus();
  }
  function closeList() {
    keyList.hidden = true;
    keysButton.setAttribute("aria-expanded", "false");
    if (opener && opener.focus) { opener.focus(); }
  }
  keysButton.addEventListener("click", function () {
    if (keyList.hidden) { openList(); } else { closeList(); }
  });
  done.addEventListener("click", closeList);
  box.addEventListener("change", function () { keep(KEYS_KEY, box.checked ? "on" : "off"); });

  // A text field: a checkbox or a button is not one.
  var TEXT = ["", "text", "search", "email", "url", "tel", "number", "password"];
  function typing(n) {
    if (!n || !n.tagName) { return false; }
    if (n.tagName === "INPUT") {
      return TEXT.indexOf((n.getAttribute("type") || "").toLowerCase()) >= 0;
    }
    return n.tagName === "TEXTAREA" || n.tagName === "SELECT" || n.isContentEditable === true;
  }
  function inMenu(n) {
    return !!(n && n.closest && n.closest('[role="menu"], [role="listbox"]'));
  }
  document.addEventListener("keydown", function (e) {
    if (e.defaultPrevented || e.metaKey || e.ctrlKey || e.altKey) { return; }
    var t = e.target;
    if (typing(t)) { return; }
    var entry = null;
    KEYS.forEach(function (k) { if (k.keys.indexOf(e.key) >= 0) { entry = k; } });
    if (!entry || entry.native) { return; }
    if (inMenu(t)) { return; }
    if (entry.letter && (off() || (!keyList.hidden && keyList.contains(t)))) { return; }
    if (entry.run() === false) { return; }
    e.preventDefault();
  });

  // A plain activation of a marked link or of a row opens it; a modifier key, the middle
  // button (which fires no click) or a link with no record is left to the browser.
  document.addEventListener("click", function (e) {
    if (e.defaultPrevented || e.button || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) {
      return;
    }
    var t = e.target;
    var n = t && t.closest ? t.closest("[data-inspect]") : null;
    if (!n) { return; }
    if (n.tagName === "DETAILS") {
      var s = t.closest("summary");
      if (!s || s.parentElement !== n) { return; }
    } else if (n.tagName !== "A") { return; }
    var k = keyOf(n);
    if (!has(k)) { return; }
    e.preventDefault();
    var inPanel = panel.contains(n);
    var item = inPanel ? used(k) || now.item : itemOf(n);
    // The item shown, activated again: Enter moves into the inspector. Another occurrence of
    // the same issue becomes the item used.
    if (k === now.key && item === now.item && !inPanel) {
      if (e.detail === 0) { into(); }
      return;
    }
    show(k, item, true);
    if (covered() || inPanel) { into(); }
  });
  // A section opened or closed, or a filter changed, changes the list: the position follows.
  document.addEventListener("toggle", function () { if (now.key) { where(); } }, true);
  document.addEventListener("fr:filtered", function () { if (now.key) { where(); } });
  back.addEventListener("click", function () { close("user"); });
  shut.addEventListener("click", function () { close("user"); });
  prev.addEventListener("click", function () { step(-1); });
  next.addEventListener("click", function () { step(1); });
  // *anchored*: leaving for an anchor followed, which shows its own target.
  function setFull(on, anchored) {
    place(now.item, function () {
      wide = on;
      layout();
    });
    if (!on) { uncover(anchored ? null : target(used(now.key))); }
  }
  full.addEventListener("click", function () { setFull(!wide); });

  // The width (R6): the separator by drag and by arrow keys, kept per scope. A drag, or a run
  // of keys the reader does not scroll between, keeps the height the used item had when it
  // began.
  var held = null, heldAt = 0;
  function resize(w) {
    if (!held || window.scrollY !== heldAt) { held = hold(now.item); }
    wanted = clamp(w);
    setWidth(wanted);
    putBack(held);
    heldAt = window.scrollY;
  }
  edge.addEventListener("keydown", function (e) {
    var by = e.shiftKey ? STEP * 4 : STEP;
    var to = e.key === "ArrowLeft" ? width + by : e.key === "ArrowRight" ? width - by
      : e.key === "Home" ? MIN : e.key === "End" ? most() : 0;
    if (!to) { return; }
    e.preventDefault();
    resize(to);
    keep(WIDTH_KEY, String(wanted));
  });
  edge.addEventListener("blur", function () { held = null; });
  var dragging = false;
  edge.addEventListener("pointerdown", function (e) {
    dragging = true;
    held = null;
    if (e.pointerId !== undefined) { edge.setPointerCapture(e.pointerId); }
    e.preventDefault();
  });
  edge.addEventListener("pointermove", function (e) {
    if (dragging) { resize(window.innerWidth - e.clientX); }
  });
  function drop() {
    if (!dragging) { return; }
    dragging = false;
    held = null;
    keep(WIDTH_KEY, String(wanted));
  }
  edge.addEventListener("pointerup", drop);
  edge.addEventListener("pointercancel", drop);
  // A window narrowed below 900px covers the page: the focus moves in, as an open there does.
  window.addEventListener("resize", function () {
    var was = covering;
    setWidth(wanted);
    layout();
    if (was || covered()) { strayed = true; }
    if (covering && !was && !panel.contains(document.activeElement)) { into(); }
    if (was && !covered() && now.key) { uncover(target(used(now.key))); }
  });

  // The address: Back and Forward move nothing; an address followed or typed over brings its
  // issue into view, as a load does.
  document.addEventListener("fr:state", function (e) {
    var k = A.value("inspect");
    if (k === now.key) {
      if (k && tabs) { settleTab(pick(wantedTab(), false)); }
      return;
    }
    if (!k) { close("history"); return; }
    var item = e.detail.how === "link" ? reveal(k, true) : used(k);
    show(k, item || now.item, false);
  });
  // An anchor followed while the panel covers the page shows its target (R7, R19): below
  // 900px the inspector closes and Back brings it back; full width gives the page back.
  // The anchor a load announces leaves the issue the same address names open.
  var ready = false;
  document.addEventListener("fr:anchor", function () {
    if (!ready || !now.key) { return; }
    if (narrow()) { close("anchor"); } else if (wide) { setFull(false, true); }
  });
  document.addEventListener("DOMContentLoaded", function () { ready = true; });
  setWidth(wanted);
  var start = A.value("inspect");
  if (start) { show(start, A.kept ? firstOf(start, true) : reveal(start, !A.returned), false); }
})();
""".replace("ISSUES_FILE", json.dumps(page("issues").file)).replace(
    "OPERATIONS_FILE", json.dumps(page("operations").file)
)
"""The inspector, its keys and its key list (R1-R12), part of the shell's closing script; the
Issues page's file comes from the registry."""

INSPECT_CSS = """
:root { --insp-w: 480px; }
.inspector { position: fixed; top: var(--bar); right: 0; bottom: 0; z-index: 15;
  width: var(--insp-w); max-width: 100%; display: flex; flex-direction: column;
  background: var(--surface); border-left: 1px solid var(--line);
  box-shadow: -6px 0 16px rgba(0, 0, 0, .08); }
body.inspecting main { margin-right: var(--insp-w); }
body.inspect-full .inspector { width: 100%; }
.insp-edge { position: absolute; left: -5px; top: 0; bottom: 0; width: 10px;
  cursor: col-resize; touch-action: none; }
.insp-edge::after { content: ""; position: absolute; left: 4px; top: 0; bottom: 0; width: 2px; }
.insp-edge:hover::after, .insp-edge:focus-visible::after { background: var(--accent); }
.insp-edge:focus-visible { outline: 2px solid var(--accent); outline-offset: -2px; }
.insp-bar { display: flex; flex-wrap: wrap; gap: 6px; align-items: center;
  padding: 8px 12px; border-bottom: 1px solid var(--line); }
.insp-bar button, .keys-btn, .keylist button { font: inherit; font-size: .85rem;
  color: var(--ink); background: var(--ground); border: 1px solid var(--line);
  border-radius: 6px; padding: 3px 10px; cursor: pointer; }
.insp-bar button[disabled] { color: var(--muted); cursor: default; }
.insp-bar button[aria-pressed="true"] { border-color: var(--accent); }
.insp-bar button:focus-visible, .keys-btn:focus-visible, .keylist button:focus-visible,
.keylist input:focus-visible, .insp-body:focus-visible, .inspector a:focus-visible {
  outline: 2px solid var(--accent); outline-offset: 2px; }
.insp-pos { color: var(--muted); font: .85rem var(--mono); margin-right: auto; }
.insp-back { display: none; }
.insp-body { flex: 1 1 auto; overflow-y: auto; overscroll-behavior: contain;
  padding: 12px 16px 24px; overflow-wrap: anywhere; }
.insp-body .detail.record { border-top: 0; padding: 0; font-size: .92rem; }
.insp-live { position: absolute; width: 1px; height: 1px; margin: -1px; overflow: hidden;
  clip: rect(0 0 0 0); white-space: nowrap; }
.record p { margin: 8px 0; }
.record .record-key { margin: 0; font: .85rem var(--mono); }
.record .record-title { margin: 2px 0 10px; }
.record .record-title .title { font-weight: inherit; }
.record dl.record-facts, .record [data-from] dl { display: grid;
  grid-template-columns: max-content minmax(0, 1fr); gap: 2px 12px; margin: 8px 0;
  font-size: .88rem; }
.record dl.record-facts dt, .record [data-from] dt { color: var(--muted); }
.record dl.record-facts dd, .record [data-from] dd { margin: 0; }
.record .body { white-space: pre-wrap; font-family: var(--mono); font-size: .8rem;
  color: var(--muted); background: var(--ground); border-radius: 4px; padding: 8px; }
.record ul { margin: 4px 0 8px; padding-left: 20px; }
.record .record-src { color: var(--muted); font-size: .82rem; }
details.row .in-summary { display: none; }
.insp-missing b { font-family: var(--mono); font-weight: 500; }
.inspected { outline: 2px solid var(--accent); outline-offset: 2px; }
a.inspected:focus-visible { outline: 3px solid var(--ink); outline-offset: 4px; }
a.inspected::before, details.inspected > summary::before { content: "\\25B8\\00a0";
  color: var(--accent); }
.keys-btn { flex: 0 0 auto; margin-left: auto; }
.keylist { position: fixed; z-index: 40; top: calc(var(--bar) + 8px); right: 16px;
  width: min(360px, calc(100% - 32px)); background: var(--surface);
  border: 1px solid var(--line); border-radius: 8px; padding: 12px 16px;
  box-shadow: 0 8px 24px rgba(0, 0, 0, .18); font-size: .9rem; }
.keylist h2 { margin: 0 0 8px; }
.keylist table { width: 100%; min-width: 0; border: 0; background: none; }
.keylist th, .keylist td { border: 0; padding: 3px 6px 3px 0; }
.keylist kbd { font: .85rem var(--mono); border: 1px solid var(--line); border-radius: 4px;
  padding: 0 6px; }
.keys-switch { display: block; margin: 10px 0; }
@media (max-width: 899.98px) {
  body.inspecting main { margin-right: 0; }
  .inspector { top: 0; left: 0; width: 100%; z-index: 30; border-left: 0; box-shadow: none; }
  .insp-back { display: inline-block; }
  .insp-edge, .insp-full { display: none; }
  html.inspect-cover { overflow: hidden; }
}
"""
"""The inspector's styles (R1, R3, R6, R7), part of the shell's CSS. The covered page stops
scrolling at `html` alone: a `body` that scrolled of its own would take the sticky bars with it,
and the place keeping measures them."""

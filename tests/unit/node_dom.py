"""A small DOM for the triage pages' scripts, run under node.

`DOM` is JavaScript a test puts before its own setup: `El`, an element with attributes,
children, listeners and a selector engine for the forms the scripts use (`tag`, `#id`,
`.class`, `[attr]`, `[attr="v"]`, joined by spaces and commas), and `openPage(body, script,
opts)`, which runs *script* once in a fresh context, as a page load does, then fires
`DOMContentLoaded`.

The page has a history of entries (`history.pushState`, `replaceState`, `back`, `forward`;
a step through it fires `popstate`, and `hashchange` when the hash differs, on the next
`settle()`, which also runs the `setTimeout` callbacks due), a `performance` navigation type
(`opts.navigation`, `navigate` by default), a window `opts.width` wide and `opts.height` high,
scrolled in whole pixels as a browser does (`scroll(y)` scrolls as the reader does, firing
`scroll`; `press(el)` sends a whole mouse press), and a layout: an element's
`getBoundingClientRect().top` is its `y` plus
`opts.shift(document, element)` minus the window's scroll; `getClientRects()` is empty for an
element that is hidden, and, as in Chrome, `checkVisibility()` is also false inside a closed
`details` (but for its summary). As in Chrome, a history write made while the page is left
(`hide()`, `pagehide`) is lost, `history.scrollRestoration` belongs to the current entry and
an entry added after it takes it over, and a step into an `auto` entry restores the position
the page was left at there. A `ResizeObserver` measures what it observes once, after layout
as in a browser: at the next `settle()`, never while the script that observes runs.

`fromHtml(html)` reads markup the renderers write (no script or style in it) into `El`s: tags,
quoted and bare attributes, the five entities `html.escape` writes, text, and a `template`'s
children as its `content`."""

from __future__ import annotations

import os
import shutil
import subprocess

import pytest

needs_node = pytest.mark.skipif(
    shutil.which("node") is None and not os.environ.get("CI"),
    reason="node is not installed (CI always runs it: a missing node there fails)",
)


def run_node(program: str) -> str:
    """What *program* prints under node; a failed assertion or a throw fails the test. It goes
    in by stdin: Linux refuses one argument over 128 KiB, which a page's scripts and its
    markup pass."""
    done = subprocess.run(
        ["node", "-"], input=program, capture_output=True, text=True, timeout=30, check=False
    )
    assert done.returncode == 0, done.stderr
    return done.stdout


DOM = r"""
const vm = require("vm");
const assert = require("assert");
let focused = null;
class El {
  constructor(tag, attrs, kids) {
    this.tagName = tag.toUpperCase(); this.attrs = Object.assign({}, attrs || {});
    this.id = this.attrs.id || ""; this.className = this.attrs.class || "";
    this.open = "open" in this.attrs; this.hidden = "hidden" in this.attrs;
    this.children = []; this.parentElement = null; this._text = ""; this.on = {};
    this.y = 0; this.style = { props: {}, setProperty(n, v) { this.props[n] = v; } };
    const names = () => this.className.split(" ").filter(Boolean);
    this.classList = { contains: (c) => names().includes(c),
      add: (c) => { this.className = [...new Set([...names(), c])].join(" "); },
      remove: (c) => { this.className = names().filter((n) => n !== c).join(" "); },
      toggle: (c, on) => {
        const want = on === undefined ? !names().includes(c) : !!on;
        if (want) { this.classList.add(c); } else { this.classList.remove(c); }
        return want;
      } };
    this.dataset = new Proxy({}, { get: (t, k) => this.attrs["data-" + k] });
    if (this.tagName === "TEMPLATE") { this.content = new El("#fragment", {}, kids); }
    else { (kids || []).forEach((k) => this.appendChild(k)); }
  }
  // As in the DOM: an element's text is its own and its children's; setting it drops them.
  get textContent() { return this._text + this.children.map((c) => c.textContent).join(""); }
  set textContent(v) {
    this._text = String(v);
    this.children.forEach((c) => { c.parentElement = null; });
    this.children = [];
  }
  appendChild(k) { return this.insertBefore(k, null); }
  insertBefore(k, ref) {
    if (k.tagName === "#FRAGMENT") {
      k.children.slice().forEach((c) => this.insertBefore(c, ref));
      return k;
    }
    if (k.parentElement) { k.parentElement.removeChild(k); }
    k.parentElement = this;
    const at = ref ? this.children.indexOf(ref) : -1;
    if (at < 0) { this.children.push(k); } else { this.children.splice(at, 0, k); }
    return k;
  }
  removeChild(k) { this.children = this.children.filter((c) => c !== k); k.parentElement = null; }
  get firstChild() { return this.children[0] || null; }
  getAttribute(n) { return n in this.attrs ? this.attrs[n] : null; }
  setAttribute(n, v) {
    this.attrs[n] = String(v);
    if (n === "class") { this.className = String(v); }
  }
  removeAttribute(n) { delete this.attrs[n]; }
  hasAttribute(n) { return n in this.attrs; }
  get firstElementChild() { return this.children[0] || null; }
  get nextElementSibling() {
    const kin = this.parentElement ? this.parentElement.children : [];
    return kin.slice(kin.indexOf(this) + 1).find((k) => k.tagName !== "#TEXT") || null;
  }
  addEventListener(t, f) { (this.on[t] = this.on[t] || []).push(f); }
  fire(t, e) { (this.on[t] || []).forEach((f) => f(e)); return e; }
  focus(opts) { focused = this; this.focusScrolls = !(opts && opts.preventScroll); }
  click() { return this.page.click(this); }
  scrollIntoView() { this.scrolled = true; }
  setPointerCapture() {}
  cloneNode(deep) {
    const c = new El(this.tagName.toLowerCase(), Object.assign({}, this.attrs));
    c.className = this.className; c._text = this._text;
    c.y = this.y; c.page = this.page;
    if (deep) { this.children.forEach((k) => c.appendChild(k.cloneNode(true))); }
    return c;
  }
  all() { return this.children.reduce((acc, c) => acc.concat([c], c.all()), []); }
  contains(x) {
    for (let n = x; n; n = n.parentElement) { if (n === this) { return true; } }
    return false;
  }
  // As in Chrome: what a closed `details` holds keeps its boxes (its slot is only
  // `content-visibility: hidden`), so only `checkVisibility` tells it is not shown.
  getClientRects() {
    for (let n = this; n; n = n.parentElement) { if (n.hidden) { return []; } }
    return [{}];
  }
  checkVisibility() {
    for (let n = this, kid = null; n; kid = n, n = n.parentElement) {
      if (n.hidden) { return false; }
      const folded = n.tagName === "DETAILS" && !n.open && kid !== n.firstElementChild;
      if (kid && folded) { return false; }
    }
    return true;
  }
  getBoundingClientRect() {
    const page = this.page;
    return { top: this.y + (page ? page.shift(this) : 0) - (page ? page.window.scrollY : 0),
             height: 20 };
  }
  // `:not([name])` reads `hidden` and `open` from the properties, as the DOM reflects them.
  is(simple) {
    const m = new RegExp("^([a-z][a-z0-9]*)?(?:#([\\w-]+))?(?:\\.([\\w-]+))?" +
      "(?:\\[([\\w-]+)(?:=\"([^\"]*)\")?\\])?(?::not\\(\\[([\\w-]+)\\]\\))?$").exec(simple);
    if (!m) { throw new Error("no such selector here: " + simple); }
    const has = (n) => (n === "hidden" || n === "open" ? this[n] : n in this.attrs);
    return (!m[1] || this.tagName === m[1].toUpperCase()) && (!m[2] || this.id === m[2]) &&
      (!m[3] || this.classList.contains(m[3])) &&
      (!m[4] || (m[4] in this.attrs && (m[5] === undefined || this.attrs[m[4]] === m[5]))) &&
      (!m[6] || !has(m[6]));
  }
  matches(sel) {
    return sel.split(",").some((one) => {
      const chain = one.trim().split(/\s+/);
      if (!this.is(chain.pop())) { return false; }
      for (let n = this.parentElement; chain.length && n; n = n.parentElement) {
        if (n.is(chain[chain.length - 1])) { chain.pop(); }
      }
      return chain.length === 0;
    });
  }
  querySelectorAll(sel) { return this.all().filter((e) => e.matches(sel)); }
  querySelector(sel) { return this.querySelectorAll(sel)[0] || null; }
  closest(sel) {
    for (let n = this; n; n = n.parentElement) { if (n.matches(sel)) { return n; } }
    return null;
  }
}
const VOID = new Set(["input", "br", "meta", "img", "hr", "link", "col", "wbr"]);
const ENTITY = { amp: "&", lt: "<", gt: ">", quot: '"', "#x27": "'", "#39": "'" };
const unescape = (s) => s.replace(/&(amp|lt|gt|quot|#x27|#39);/g, (m, e) => ENTITY[e]);
function fromHtml(html) {
  const root = new El("#fragment"), stack = [root];
  const token = new RegExp("<!--[\\s\\S]*?-->|<\\/([a-zA-Z0-9]+)\\s*>|" +
    "<([a-zA-Z0-9]+)((?:\\s+[^\\s=>\"']+(?:=\"[^\"]*\")?)*)\\s*\\/?>|([^<]+)", "g");
  let m;
  while ((m = token.exec(html))) {
    const top = stack[stack.length - 1];
    const into = top.tagName === "TEMPLATE" ? top.content : top;
    if (m[1]) {
      const tag = m[1].toUpperCase();
      for (let i = stack.length - 1; i > 0; i -= 1) {
        if (stack[i].tagName === tag) { stack.length = i; break; }
      }
    } else if (m[2]) {
      const attrs = {}, pair = /([^\s=]+)(?:="([^"]*)")?/g;
      let a;
      while ((a = pair.exec(m[3]))) { attrs[a[1]] = a[2] === undefined ? "" : unescape(a[2]); }
      const e = new El(m[2].toLowerCase(), attrs);
      into.appendChild(e);
      if (!VOID.has(m[2].toLowerCase())) { stack.push(e); }
    } else if (m[4] !== undefined && m[4].trim()) {
      const t = new El("#text");
      t._text = unescape(m[4]);
      into.appendChild(t);
    }
  }
  return root.children.slice();
}
function openPage(body, script, opts) {
  opts = opts || {};
  focused = null;
  const on = {}, won = {};
  const listen = (map) => (t, f) => { (map[t] = map[t] || []).push(f); };
  const fire = (map, t, e) => { (map[t] || []).slice().forEach((f) => f(e || { type: t })); };
  const location = { hash: opts.hash || "", pathname: "/page.html", search: "",
    get href() { return "file:///page.html" + this.hash; } };
  const hashOf = (url) => { const i = String(url).indexOf("#"); return i < 0 ? "" : url.slice(i); };
  const entries = [{ state: opts.state === undefined ? null : opts.state, hash: location.hash }];
  let at = 0;
  const tasks = [], timers = new Map();
  let timerId = 0;
  const setTimeout = (f) => {
    timerId += 1;
    const id = timerId;
    timers.set(id, f);
    tasks.push(() => { const g = timers.get(id); timers.delete(id); if (g) { g(); } });
    return id;
  };
  const clearTimeout = (id) => { timers.delete(id); };
  const copy = (s) => (s === null || s === undefined ? null : JSON.parse(JSON.stringify(s)));
  const go = (n) => {
    if (at + n < 0 || at + n >= entries.length) { return; }
    const was = location.hash;
    entries[at].left = window.scrollY;
    at += n; location.hash = entries[at].hash;
    if (entries[at].mode !== "manual" && entries[at].left !== undefined) {
      window.scrollY = entries[at].left;
    }
    fire(won, "popstate", { type: "popstate", state: entries[at].state });
    if (was !== location.hash) { fire(won, "hashchange"); }
  };
  const history = {
    get state() { return copy(entries[at].state); },
    get length() { return entries.length; },
    get scrollRestoration() { return entries[at].mode || "auto"; },
    set scrollRestoration(m) { entries[at].mode = m; },
    pushState(s, t, url) {
      const mode = entries[at].mode;
      entries.splice(at + 1); entries.push({ state: copy(s), hash: hashOf(url), mode: mode });
      at += 1; location.hash = hashOf(url);
    },
    replaceState(s, t, url) {
      Object.assign(entries[at], { state: copy(s), hash: hashOf(url) });
      location.hash = hashOf(url);
    },
    back() { tasks.push(() => go(-1)); }, forward() { tasks.push(() => go(1)); },
    go(n) { tasks.push(() => go(n)); },
  };
  const window = { addEventListener: listen(won),
    innerWidth: opts.width || 1440, innerHeight: opts.height || 900,
    scrollY: 0, scrollBy(x, y) { this.scrollY = Math.round(this.scrollY + y); },
    scrollTo(x, y) { this.scrollY = Math.round(y); } };
  const html = new El("html", {}, [body]);
  const get = (id) => body.all().find((e) => e.id === id) || null;
  const document = { body: body, documentElement: html, getElementById: get,
    addEventListener: listen(on),
    dispatchEvent: (e) => { fire(on, e.type, e); return true; },
    querySelector: (s) => body.querySelector(s),
    querySelectorAll: (s) => body.querySelectorAll(s),
    createElement: (tag) => { const e = new El(tag); e.page = page; return e; },
    createTextNode: (text) => {
      const e = new El("#text");
      e.textContent = text; e.page = page;
      return e;
    },
    get activeElement() { return focused; } };
  class CustomEvent {
    constructor(type, init) { this.type = type; this.detail = init && init.detail; }
  }
  const page = {
    window: window, history: history, location: location, document: document, get: get,
    shift: (el) => (opts.shift ? opts.shift(document, el) : 0),
    entries: () => entries.map((e) => e.hash), at: () => at,
    settle: () => { while (tasks.length) { tasks.shift()(); } },
    // A link followed or an address typed: a new entry, unmarked.
    go: (hash) => {
      entries[at].left = window.scrollY;
      const mode = entries[at].mode;
      entries.splice(at + 1); entries.push({ state: null, hash: hash, mode: mode }); at += 1;
      const was = location.hash; location.hash = hash;
      fire(won, "popstate", { type: "popstate", state: null });
      if (was !== hash) { fire(won, "hashchange"); }
    },
    back: () => { history.back(); page.settle(); },
    forward: () => { history.forward(); page.settle(); },
    click: (el, init) => {
      const e = Object.assign({ target: el, defaultPrevented: false, button: 0, detail: 1,
                  preventDefault() { this.defaultPrevented = true; } }, init || {});
      for (let n = el; n; n = n.parentElement) { n.fire("click", e); }
      fire(on, "click", e);
      return e;
    },
    // A mouse press as a browser sends it: the focus moves on `mousedown`, and the click is
    // lost when what was pressed is gone or elsewhere by the time the button is released.
    press: (el) => {
      const send = (t, to) => {
        const e = { type: t, target: to, button: 0, defaultPrevented: false, preventDefault() {} };
        for (let n = to; n; n = n.parentElement) { n.fire(t, e); }
        fire(on, t, e);
      };
      const place = () => {
        const at = [];
        for (let n = el; n; n = n.parentElement) {
          at.push(n.parentElement ? n.parentElement.children.indexOf(n) : n === html);
        }
        return at.join();
      };
      const was = place();
      send("pointerdown", el);
      send("mousedown", el);
      focused = el.closest("button, input, select, a, summary");
      if (focused) { send("focusin", focused); }
      send("pointerup", el);
      send("mouseup", el);
      if (!html.contains(focused)) { focused = null; }
      return place() === was ? page.click(el) : null;
    },
    key: (el, key, init) => {
      const e = Object.assign({ type: "keydown", key: key, target: el, defaultPrevented: false,
                  preventDefault() { this.defaultPrevented = true; } }, init || {});
      for (let n = el; n; n = n.parentElement) { n.fire("keydown", e); }
      fire(on, "keydown", e);
      return e;
    },
    resize: (width) => { window.innerWidth = width; fire(won, "resize"); },
    scroll: (y) => { window.scrollY = Math.round(y); fire(won, "scroll"); },
    // The window's own events: `load`, and the reader's `wheel`.
    fireWindow: (t) => fire(won, t),
    ready: () => fire(on, "DOMContentLoaded"),
    hide: () => {
      const kept = entries.map((e) => Object.assign({}, e));
      fire(won, "pagehide");
      kept.forEach((e, i) => { entries[i] = e; });
    },
  };
  html.all().forEach((e) => { e.page = page; });
  const navigation = opts.navigation || "navigate";
  page.context = {
    document: document, window: window, location: location, localStorage: opts.storage,
    history: history, CustomEvent: CustomEvent, setTimeout: setTimeout,
    clearTimeout: clearTimeout,
    // As in a browser, an observed element is measured once, after layout: not at once.
    ResizeObserver: class {
      constructor(f) { this.f = f; }
      observe() { setTimeout(() => this.f()); }
    },
    performance: { getEntriesByType: () => [{ type: navigation }] },
  };
  vm.runInNewContext(script, page.context);
  if (opts.loaded !== false) { page.ready(); }
  html.all().forEach((e) => { e.page = page; });
  return page;
}
"""

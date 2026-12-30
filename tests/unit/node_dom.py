"""A small DOM for the triage pages' scripts, run under node.

`DOM` is JavaScript a test puts before its own setup: `El`, an element with attributes,
children, listeners and a selector engine for the forms the scripts use (`tag`, `#id`,
`.class`, `[attr]`, `[attr="v"]`, joined by spaces and commas), and `openPage(body, script,
opts)`, which runs *script* once in a fresh context, as a page load does."""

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
    """What *program* prints under node; a failed assertion or a throw fails the test."""
    done = subprocess.run(
        ["node", "-e", program], capture_output=True, text=True, timeout=30, check=False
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
    this.children = []; this.parentElement = null; this.textContent = ""; this.on = {};
    const names = () => this.className.split(" ").filter(Boolean);
    this.classList = { contains: (c) => names().includes(c),
      add: (c) => { this.className = [...new Set([...names(), c])].join(" "); } };
    this.dataset = new Proxy({}, { get: (t, k) => this.attrs["data-" + k] });
    (kids || []).forEach((k) => this.appendChild(k));
  }
  appendChild(k) { k.parentElement = this; this.children.push(k); return k; }
  removeChild(k) { this.children = this.children.filter((c) => c !== k); k.parentElement = null; }
  getAttribute(n) { return n in this.attrs ? this.attrs[n] : null; }
  setAttribute(n, v) { this.attrs[n] = String(v); }
  hasAttribute(n) { return n in this.attrs; }
  get firstElementChild() { return this.children[0] || null; }
  addEventListener(t, f) { (this.on[t] = this.on[t] || []).push(f); }
  fire(t, e) { (this.on[t] || []).forEach((f) => f(e)); return e; }
  focus() { focused = this; }
  scrollIntoView() { this.scrolled = true; }
  all() { return this.children.reduce((acc, c) => acc.concat([c], c.all()), []); }
  contains(x) {
    for (let n = x; n; n = n.parentElement) { if (n === this) { return true; } }
    return false;
  }
  is(simple) {
    const m = /^([a-z][a-z0-9]*)?(?:#([\w-]+))?(?:\.([\w-]+))?(?:\[([\w-]+)(?:="([^"]*)")?\])?$/
      .exec(simple);
    if (!m) { throw new Error("no such selector here: " + simple); }
    return (!m[1] || this.tagName === m[1].toUpperCase()) && (!m[2] || this.id === m[2]) &&
      (!m[3] || this.classList.contains(m[3])) &&
      (!m[4] || (m[4] in this.attrs && (m[5] === undefined || this.attrs[m[4]] === m[5])));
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
function openPage(body, script, opts) {
  opts = opts || {};
  const on = { click: [], hashchange: [] };
  const listen = (t, f) => on[t].push(f);
  const location = { hash: opts.hash || "", pathname: "/page.html" };
  const get = (id) => body.all().find((e) => e.id === id) || null;
  vm.runInNewContext(script, {
    document: { body: body, getElementById: get, addEventListener: listen,
      querySelector: (s) => body.querySelector(s),
      querySelectorAll: (s) => body.querySelectorAll(s),
      createElement: (tag) => new El(tag) },
    window: { addEventListener: listen }, location: location, localStorage: opts.storage,
  });
  return {
    get: get,
    location: location,
    go: (hash) => { location.hash = hash; on.hashchange.forEach((f) => f()); },
    click: (el) => {
      const e = { target: el, defaultPrevented: false,
                  preventDefault() { this.defaultPrevented = true; } };
      for (let n = el; n; n = n.parentElement) { n.fire("click", e); }
      on.click.forEach((f) => f(e));
      return e;
    },
  };
}
"""

"""Page pieces every generated triage page shares (wave-driver R12, R16).

- **Colour tokens** with a light, a dark (`prefers-color-scheme`) and an explicit
  `:root[data-theme]` variant, generated from ONE pair of dicts so the three can never
  drift. `fr.triage.shell` builds every page's document on them.
- **`fold()`**, the one section fold, and `FOLD_SCRIPT`, which keeps each fold the reader
  opened or closed that way and marks a closed one whose items changed.
- **`TABS_SCRIPT`** and **`TABS_CSS`**, for a tab set an authored fragment writes
  (`[data-tabs]`: a `tablist` of buttons with roving `tabindex`, one `tabpanel` each). No
  generated section uses tabs. The markup is complete with scripts off: no panel carries
  `hidden` and the tab row is itself `hidden`, so every pane shows; the script hides all but
  the selected one, reveals the row, and selects the tab of a panel an anchor names.

Untrusted text never reaches a script: every one is a constant.
"""

from __future__ import annotations

import hashlib
import html
import json
import re
import urllib.parse
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from typing import TYPE_CHECKING, NamedTuple

if TYPE_CHECKING:
    from pathlib import Path

    from fr.triage.model import Facts
    from fr.triage.origins import OriginsFacts

LIGHT = {
    "ground": "#F4F5F2", "surface": "#FFFFFF", "ink": "#1B2021", "muted": "#5E6A66",
    "line": "#DCE0D9", "accent": "#2F6F5E", "live": "#6B4FA0",
    "sev-1": "#B03A2E", "sev-2": "#C2761B", "sev-3": "#4A6FA5", "sev-4": "#7B8783",
    "wave-0": "#1F63A8", "wave-1": "#B0431B", "wave-2": "#2E7A33", "wave-3": "#8A3A9C",
    "wave-4": "#806200", "wave-5": "#00747F", "wave-6": "#B8195A", "wave-7": "#5D4037",
}  # fmt: skip
DARK = {
    "ground": "#14181A", "surface": "#1C2124", "ink": "#E7EBE8", "muted": "#9AA6A1",
    "line": "#2C3337", "accent": "#65B79B", "live": "#A58BD6",
    "sev-1": "#E4796A", "sev-2": "#DFA357", "sev-3": "#8AACDC", "sev-4": "#8F9A96",
    "wave-0": "#6FA8E8", "wave-1": "#F08A5D", "wave-2": "#7BC47F", "wave-3": "#C792EA",
    "wave-4": "#E6C35C", "wave-5": "#4DD0E1", "wave-6": "#F48FB1", "wave-7": "#BCAAA4",
}  # fmt: skip
WAVE_HUES = 8
"""How many `--wave-<k>` tokens each theme defines; wave *n* takes hue *n* mod this. Each
reads at 4.5:1 or better on its theme's ground and surface (gh#1842)."""

FONT_TOKENS = (
    '--sans: "IBM Plex Sans", system-ui, -apple-system, "Segoe UI", Roboto,\n'
    '    "Helvetica Neue", Arial, sans-serif;\n'
    '  --mono: "IBM Plex Mono", ui-monospace, SFMono-Regular, Menlo, Consolas,\n'
    '    "Liberation Mono", monospace;'
)


class Legacy(NamedTuple):
    """What a page was called before (spec 2026-11-18-triage-pages-ux R3,
    2026-12-batch-triage-shell R10): its old files, each removed by a render, its old
    fragment directories, newest first, the first that exists read when the page's own is
    absent, and its old files a render rewrites as pages that forward to it (*forward*, spec
    2027-01-batch-wave-operations R2). Any may be empty."""

    files: tuple[str, ...] = ()
    dirs: tuple[str, ...] = ()
    forward: tuple[str, ...] = ()


class Page(NamedTuple):
    key: str
    file: str
    title: str
    goal: str
    dir: str | None = None
    """The page's fragment directory (`<state>/<dir>/manifest.yaml`); None for a page that
    reads no manifest."""
    legacy: Legacy | None = None


PAGES = (
    Page(
        "overview",
        "overview.html",
        "Overview",
        "What do I do next?",
        "overview",
        Legacy(("backlog.html", "triage.html"), ("backlog", "board")),
    ),
    Page("roadmap", "roadmap.html", "Roadmap", "What matters most, and why?"),
    Page(
        "issues",
        "issues.html",
        "Issues",
        "What is open, and how is it ranked?",
        "issues",
        Legacy(dirs=("board",)),
    ),
    Page(
        "operations",
        "operations.html",
        "Operations",
        "What is running, and what needs me?",
        None,
        Legacy(files=("board.html",), forward=("batches.html",)),
    ),
    Page(
        "origins",
        "origins.html",
        "Origins",
        "Where do defects come from, and what process change stops them?",
        "origins",
    ),
    Page(
        "architecture",
        "architecture.html",
        "Architecture",
        "What is the system, and where does it hurt?",
        "architecture",
    ),
    Page("history", "history.html", "History", "How did we get here?", "history"),
)
"""The seven pages the triage engine writes, in nav order: one goal each (spec §A). This is
the registry (board-truth R9): a page is shown in a nav only when it is present, and every
file, directory and title a page is known by is read from here (triage-pages-ux R1)."""

_BY_KEY = {p.key: p for p in PAGES}


def page(key: str) -> Page:
    """The registry entry for *key*; a KeyError for a key no page has."""
    return _BY_KEY[key]


def _vars(tokens: dict[str, str]) -> str:
    return " ".join(f"--{name}: {value};" for name, value in tokens.items())


TOKENS_CSS = f"""
:root {{
  {_vars(LIGHT)}
  {FONT_TOKENS}
  color-scheme: light dark;
}}
@media (prefers-color-scheme: dark) {{
  :root:not([data-theme="light"]) {{ {_vars(DARK)} }}
}}
:root[data-theme="light"] {{ {_vars(LIGHT)} color-scheme: light; }}
:root[data-theme="dark"] {{ {_vars(DARK)} color-scheme: dark; }}
"""

COUNT_PILL = """font: 500 .8rem var(--mono); color: var(--muted);
  border: 1px solid var(--line); border-radius: 999px; padding: 0 8px; margin-left: 6px;
  white-space: nowrap;"""
"""A count drawn as a pill, never broken over two lines: the declarations of every rule that
draws one."""

FOLD_CSS = (
    """
details.fold { margin-top: 20px; background: var(--surface); border: 1px solid var(--line);
  border-radius: 8px; padding: 0 14px; }
details.fold > summary { cursor: pointer; padding: 10px 0; font-weight: 600; font-size: 1.05rem; }
"""
    + "details.fold > summary .count { "
    + COUNT_PILL
    + " }"
    + """
details.fold[open] > summary { border-bottom: 1px solid var(--line); margin-bottom: 8px; }

details.fold > summary > h2, details.fold > summary > h3 { display: inline; margin: 0;
  font-weight: 600; }
details.fold > summary > .count { margin-left: 8px; }
details.fold > summary > .fold-line { margin-left: 8px; font-weight: 400; font-size: .88rem;
  color: var(--muted); overflow-wrap: anywhere; }
"""
)
"""The shared fold: a section-level `details` with a title and an optional count on its
summary line (triage-pages-ux R8)."""


REPORT_CSS = """
section { margin-top: 28px; }
section > h2 { margin: 0 0 8px; }
.lede, .src { color: var(--muted); font-size: .85rem; margin: 0 0 10px; }
.quiet { color: var(--muted); }
.chips { display: flex; flex-wrap: wrap; gap: 8px; margin: 6px 0; }
.chip { background: var(--surface); border: 1px solid var(--line); border-radius: 999px;
  padding: 2px 10px; font-size: .85rem; }
.chip b { font-family: var(--mono); font-weight: 500; }
table { width: 100%; min-width: 560px; border-collapse: collapse; background: var(--surface);
  border: 1px solid var(--line); font-size: .88rem; }
th, td { text-align: left; padding: 6px 8px; border-bottom: 1px solid var(--line);
  vertical-align: top; }
th { color: var(--muted); font-weight: 500; }
td.n, th.n { text-align: right; font-family: var(--mono); }
svg.chart { display: block; height: auto; }
svg.chart text { font-family: var(--mono); font-size: 10px; }
"""
"""What the Origins, Architecture and History pages share after the shell: sections, figures,
chips, tables and charts."""

GRID_CSS = """
.tablewrap { overflow-x: auto;
  /* scroll shadows: an edge with more table beyond it is shaded (review p2-r2) */
  background:
    linear-gradient(to right, var(--ground) 30%, transparent) left / 32px 100% no-repeat local,
    linear-gradient(to left, var(--ground) 30%, transparent) right / 32px 100% no-repeat local,
    radial-gradient(farthest-side at 0 50%, rgba(0,0,0,.25), transparent)
      left / 12px 100% no-repeat scroll,
    radial-gradient(farthest-side at 100% 50%, rgba(0,0,0,.25), transparent)
      right / 12px 100% no-repeat scroll; }
table.grid { border-collapse: collapse; width: 100%; min-width: 720px; font-size: .88rem; }
table.grid th, table.grid td { text-align: left; vertical-align: top;
  border-bottom: 1px solid var(--line); padding: 4px 8px; }
table.grid th { color: var(--muted); font-weight: 500; white-space: nowrap; }
table.grid td.mono { overflow-wrap: anywhere; min-width: 7em; }
table.grid.narrow { min-width: 0; }
table.grid.narrow td { overflow-wrap: anywhere; }
@media (max-width: 480px) {
  table.grid.stack { min-width: 0; }
  table.grid.stack thead { position: absolute; width: 1px; height: 1px; overflow: hidden;
    clip: rect(0 0 0 0); white-space: nowrap; }
  table.grid.stack tbody, table.grid.stack tr, table.grid.stack td { display: block; }
  table.grid.stack tr { border-bottom: 1px solid var(--line); padding: 8px 0; }
  table.grid.stack td { border: 0; padding: 2px 0; text-align: left; min-width: 0;
    overflow-wrap: anywhere; }
  table.grid.stack td::before { content: attr(data-label); display: inline-block;
    width: 6.5em; color: var(--muted); font-family: var(--sans); }
}
"""
"""Wide data tables: a `.tablewrap` scrolls sideways, so a table keeps readable columns at
phone width (a 390px page never scrolls as a whole) instead of wrapping letter by letter;
`.narrow` is for a table of short columns that fits. `.stack` goes further for a table
whose rows read as records (the wave table, gh#1001): under 480px each row is a card and
each cell is labelled from its `data-label`, so nothing scrolls at all."""

TAG_CSS = """
.tag { font-size: .75rem; color: var(--muted); border: 1px solid var(--line); border-radius: 4px;
  padding: 0 6px; }
"""
"""A small bordered label: an issue row's facts on Issues, a card's rank on Roadmap."""

PILL_CSS = """
.pill { font-size: .75rem; border-radius: 999px; padding: 1px 9px; color: var(--surface);
  background: var(--muted); white-space: nowrap; }
.pill.bstage-dispatched, .pill.bstage-pr-open { background: var(--live); }
.pill.bstage-merged { background: var(--accent); }
.pill.bstage-partial { background: var(--sev-2); }
.pill.bstage-cancelled, .pill.bstage-abandoned, .pill.bstage-obsolete { background: var(--sev-4); }
.pill.bstage-left-scope { background: var(--muted); }
.pill.bstage-proposed { background: transparent; color: var(--muted);
  border: 1px solid var(--line); }
"""
"""A batch's stage pill (`bstage-<stage>`), on Overview's cards and every wave table."""

WAVE_REPORT_CSS = """
.wave-scroll { overflow-x: auto; max-width: 100%; }
.wave-report h3, .wave-report .meta { overflow-wrap: anywhere; }
"""
"""A queue report and a wave's time table, on the Operations and History pages."""

TABS_CSS = """
[hidden] { display: none !important; }
.tabs [role="tablist"] { display: flex; flex-wrap: wrap; gap: 4px; margin: 8px 0;
  border-bottom: 1px solid var(--line); }
.tabs [role="tab"] { font: inherit; font-size: .9rem; color: var(--muted);
  background: transparent; border: 1px solid transparent; border-bottom: 0;
  border-radius: 6px 6px 0 0; padding: 6px 14px; cursor: pointer; }
.tabs [role="tab"][aria-selected="true"] { color: var(--ink); background: var(--surface);
  border-color: var(--line); font-weight: 600; }
.tabs [role="tab"]:focus-visible { outline: 2px solid var(--accent); outline-offset: 1px; }
.tabs [role="tabpanel"] { padding: 4px 0 8px; }
.tabs [role="tabpanel"] > h3 { margin: 12px 0 6px; font-size: 1rem; }
/* The heading names the panel with no script; once the tab row is the label it stays
   in the DOM for assistive tech but is visually hidden, so it does not repeat the tab. */
.tabs.js [role="tabpanel"] > h3.panel-label { position: absolute; width: 1px; height: 1px;
  margin: -1px; padding: 0; overflow: hidden; clip: rect(0 0 0 0); white-space: nowrap;
  border: 0; }
"""

SHOW_ALL_CSS = """
details.show-all > summary { cursor: pointer; color: var(--accent); font-size: .9rem;
  padding: 4px 0; }
"""

PAGE_CSS = TABS_CSS + FOLD_CSS + SHOW_ALL_CSS
"""What every page's CSS includes after its own: the tab and fold styles (R17), so a
fragment's tab set or fold works on any page, and `show_all`'s control."""

# Roving focus per the ARIA tabs pattern: arrows move and select, Home/End jump.
# Panels are toggled with the `hidden` attribute; with this script absent none is hidden.
TABS_SCRIPT = """
(function () {
  var groups = [];
  Array.prototype.forEach.call(document.querySelectorAll("[data-tabs]"), function (root) {
    var list = root.querySelector('[role="tablist"]');
    var tabs = Array.prototype.slice.call(list.querySelectorAll('[role="tab"]'));
    var panels = tabs.map(function (t) {
      return document.getElementById(t.getAttribute("aria-controls"));
    });
    root.classList.add("js");
    function select(i, focus) {
      tabs.forEach(function (t, j) {
        t.setAttribute("aria-selected", j === i ? "true" : "false");
        t.setAttribute("tabindex", j === i ? "0" : "-1");
        if (panels[j]) { panels[j].hidden = j !== i; }
      });
      if (focus) { tabs[i].focus(); }
    }
    groups.push({ panels: panels, select: select });
    tabs.forEach(function (t, i) {
      t.addEventListener("click", function () { select(i, false); });
      t.addEventListener("keydown", function (e) {
        var n = tabs.length, to = -1;
        if (e.key === "ArrowRight") { to = (i + 1) % n; }
        else if (e.key === "ArrowLeft") { to = (i + n - 1) % n; }
        else if (e.key === "Home") { to = 0; }
        else if (e.key === "End") { to = n - 1; }
        if (to >= 0) { e.preventDefault(); select(to, true); }
      });
    });
    var start = tabs.findIndex(function (t) { return t.getAttribute("aria-selected") === "true"; });
    list.hidden = false;
    select(start < 0 ? 0 : start, false);
  });
  // An anchor the address announces (`fr:anchor`) that names a tab panel, or an element
  // inside one, selects that panel's tab (an outer group first, so a nested one is reached).
  document.addEventListener("fr:anchor", function (e) {
    var target = document.getElementById(e.detail.id);
    if (!target) { return; }
    groups.forEach(function (g) {
      g.panels.forEach(function (p, i) {
        if (p && (p === target || p.contains(target))) { g.select(i, false); }
      });
    });
  });
})();
"""

# The one script for folds, remembered blocks and hash links (spec 2026-12-batch-triage-shell
# R7-R9). Every `details.fold` and `details[data-remember]` with an id keeps one entry in
# localStorage, `fr-triage:<scope>:<page>:fold:<id>`: `open`, written only when the reader
# activates its summary, and `seen`, the `data-rev` last shown while it and every `details`
# around it were open (or the one present on the first visit). On load: the stored `open` is
# applied, then a closed section whose `data-rev` differs from `seen` is marked `changed`,
# then the element an anchor the address announces (`fr:anchor`, spec
# 2026-12-batch-triage-interactions R8, R19) names is revealed: every `details` around it
# opens and it is scrolled to, without touching storage. A closed section with `data-f-open`
# opens while the filter bar is in use (its `data-on`) and shows an item in it, and closes
# again after, without touching storage; once the reader clicks its summary or follows a link
# into it, it is left as that leaves it until no filter is in use. Every storage access is
# guarded. A constant: no page text reaches it.
FOLD_SCRIPT = """
(function () {
  var body = document.body;
  var prefix = "fr-triage:" + ((body && body.getAttribute("data-scope")) || "") + ":" +
    ((body && body.getAttribute("data-page")) || "") + ":fold:";
  function read(id) {
    try {
      var v = JSON.parse(localStorage.getItem(prefix + id) || "null");
      return v && typeof v === "object" ? v : null;
    } catch (e) { return null; }
  }
  function write(id, entry) {
    try { localStorage.setItem(prefix + id, JSON.stringify(entry)); } catch (e) { /* none */ }
  }
  function kept(d) {
    return !!d && d.tagName === "DETAILS" && !!d.id &&
      (d.classList.contains("fold") || d.hasAttribute("data-remember"));
  }
  var folds = Array.prototype.filter.call(document.querySelectorAll("details[id]"), kept);
  // Read only while it and every `details` around it are open, and nothing around it is
  // hidden (a grouping or a side that does not show).
  function shown(d) {
    for (var n = d; n; n = n.parentElement) {
      if ((n.tagName === "DETAILS" && !n.open) || n.hidden) { return false; }
    }
    return true;
  }
  function mark(d, on) {
    var s = d.firstElementChild;
    if (!s || s.tagName !== "SUMMARY") { return; }
    var m = s.querySelector(".changed");
    if (on && !m) {
      m = document.createElement("span");
      m.className = "changed";
      m.textContent = "changed";
      s.appendChild(m);
    } else if (!on && m) { s.removeChild(m); }
  }
  function see(d) {
    var rev = d.getAttribute("data-rev");
    if (!rev || !shown(d)) { return; }
    mark(d, false);
    var entry = read(d.id) || {};
    if (entry.seen !== rev) { entry.seen = rev; write(d.id, entry); }
  }
  function seeInside(d) {
    folds.forEach(function (x) { if (d.contains(x)) { see(x); } });
  }
  folds.forEach(function (d) {
    var entry = read(d.id);
    if (entry && typeof entry.open === "boolean") { d.open = entry.open; }
  });
  folds.forEach(function (d) {
    var rev = d.getAttribute("data-rev");
    if (!rev) { return; }
    var entry = read(d.id);
    if (!entry || typeof entry.seen !== "string") {
      entry = entry || {};
      entry.seen = rev;
      write(d.id, entry);
    } else if (shown(d)) { see(d); }
    else if (entry.seen !== rev) { mark(d, true); }
  });
  // Who holds each `data-f-open` section while a filter is in use: "filter", which opened it,
  // or "reader".
  var follows = folds.filter(function (d) { return d.hasAttribute("data-f-open"); });
  var own = Object.create(null), holds = Object.create(null);
  follows.forEach(function (d) { own[d.id] = d.open; });
  function filtering() { return !!document.querySelector("div.fbar[data-on]"); }
  function take(d) {
    if (follows.indexOf(d) >= 0 && filtering()) { holds[d.id] = "reader"; }
  }
  function follow() {
    var on = filtering();
    follows.forEach(function (d) {
      var match = on && Array.prototype.some.call(d.querySelectorAll("[data-item]"),
        function (n) { return !n.hidden; });
      // Closed by a return to the page, which gives back what the reader had closed.
      if (holds[d.id] === "filter" && !d.open) { holds[d.id] = "reader"; }
      if (holds[d.id] === "reader") {
        if (!on) { holds[d.id] = ""; }
      } else if (holds[d.id] === "filter" ? !match : match && !d.open) {
        holds[d.id] = match ? "filter" : "";
        d.open = match;
      }
      frAddress.loads(d.id, match || own[d.id]);
    });
  }
  follow();
  document.addEventListener("fr:filtered", follow);
  document.addEventListener("click", function (e) {
    if (e.defaultPrevented || !e.target || !e.target.closest) { return; }
    var s = e.target.closest("summary");
    var d = s ? s.parentElement : null;
    if (!kept(d) || d.firstElementChild !== s) { return; }
    var inner = e.target.closest("a[href], button, input, select, textarea, label");
    if (inner && s.contains(inner)) { return; }
    e.preventDefault();
    // What was open was read; what opens now is read.
    seeInside(d);
    d.open = !d.open;
    var entry = read(d.id) || {};
    entry.open = d.open;
    write(d.id, entry);
    seeInside(d);
    take(d);
  });
  document.addEventListener("fr:anchor", function (e) {
    var target = document.getElementById(e.detail.id);
    if (!target) { return; }
    for (var n = target; n; n = n.parentElement) {
      if (n.tagName === "DETAILS") { n.open = true; take(n); }
    }
    target.scrollIntoView();
  });
})();
"""

PAGE_SCRIPT = TABS_SCRIPT + FOLD_SCRIPT
"""What the shell's closing script starts with (R17): tabs, then folds, so an anchor selects
its tab before the fold script opens what is around it and scrolls."""


BOARD_CSS = """
.board { display: grid; grid-template-columns: repeat(12, minmax(0, 1fr)); gap: 12px;
  align-items: start; margin-top: 16px; }
.col { background: color-mix(in srgb, var(--line) 35%, transparent); border-radius: 8px;
  padding: 10px; min-width: 0; margin: 0; }
.col > h2 { margin: 0 0 8px; font-size: .95rem; font-weight: 600; display: flex;
  justify-content: space-between; gap: 6px; }
.count { color: var(--muted); font-weight: 400; }
/* A column's header carries its toggle and its count (R10, gh#1842). `.collapsed` is the
   column's own state: an empty column starts with it, a viewer can set or clear it on any
   column, and the script keeps it per scope and per board. In the wide layout a collapsed
   column is a strip with its title turned on its side (gh#1417); in the narrow layouts it
   only hides its cards. */
button.coltoggle { font: inherit; color: inherit; background: transparent; border: 0; padding: 0;
  cursor: pointer; text-align: left; font-weight: 600; }
button.coltoggle:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
button.coltoggle::before { content: "\\25BE\\00a0"; color: var(--muted); }
.col.collapsed button.coltoggle::before { content: "\\25B8\\00a0"; }
.col.collapsed .col-body, .col.collapsed .owners { display: none; }
@media (min-width: 1101px) {
  .board { display: flex; }
  .col { flex: 1 1 0; }
  .col.collapsed { flex: 0 0 2.4rem; padding: 10px 6px; }
  .col.collapsed h2 { writing-mode: vertical-rl; transform: rotate(180deg);
    margin: 0 auto; gap: 8px; white-space: nowrap; justify-content: flex-start; }
}
@media (max-width: 1100px) { .board { grid-template-columns: repeat(3, minmax(0, 1fr)); } }
@media (max-width: 720px) { .board { grid-template-columns: minmax(0, 1fr); } }
/* Beside the docked inspector the board has less room than the window: its columns wrap in
   rows of equal width, as on a narrower window (spec 2026-12-batch-triage-interactions R1). */
body.inspecting .board { display: grid;
  grid-template-columns: repeat(auto-fill, minmax(220px, 1fr)); }
body.inspecting .col.collapsed { padding: 10px; }
body.inspecting .col.collapsed h2 { writing-mode: horizontal-tb; transform: none; margin: 0; }
"""
"""The board's columns, shared by the Kanban and the History replay (gh#1842): every
column takes an equal share of the page's width, so a board never scrolls sideways, also
beside the inspector."""

COLUMN_SCRIPT = """
var frColumns = (function () {
  function key(col) {
    var board = col.closest(".board");
    var scope = (board && board.dataset.scope) || document.body.dataset.scope || "";
    var kind = (board && board.dataset.columns) || "col";
    return "fr-triage:" + scope + ":" + kind + ":" + col.dataset.column;
  }
  function remembered(col) {
    try { return localStorage.getItem(key(col)); } catch (e) { return null; }
  }
  function remember(col, collapsed) {
    try { localStorage.setItem(key(col), collapsed ? "1" : "0"); } catch (e) { /* unavailable */ }
  }
  function set(col, collapsed) {
    col.classList.toggle("collapsed", collapsed);
    var toggle = col.querySelector("button.coltoggle");
    if (toggle) { toggle.setAttribute("aria-expanded", collapsed ? "false" : "true"); }
  }
  // A column's count (its issues); with *settle*, a column the viewer never toggled
  // follows its *cards* the way the server renders it (collapsed when it holds none).
  function count(col, n, settle, cards) {
    var el = col.querySelector(".count");
    if (el) { el.textContent = String(n); }
    var was = remembered(col);
    if (settle && was !== "1" && was !== "0") { set(col, (cards === undefined ? n : cards) === 0); }
  }
  Array.prototype.forEach.call(document.querySelectorAll("section.col"), function (col) {
    var was = remembered(col);
    if (was === "1" || was === "0") { set(col, was === "1"); }
    var toggle = col.querySelector("button.coltoggle");
    if (toggle) {
      toggle.addEventListener("click", function () {
        var collapsed = !col.classList.contains("collapsed");
        set(col, collapsed);
        remember(col, collapsed);
        document.dispatchEvent(new CustomEvent("fr:column", { detail: { column: col } }));
      });
    }
  });
  // *set* shows a column collapsed or not without remembering it (a column set aside for a
  // link, spec 2027-01-batch-wave-operations R2).
  return { count: count, set: set };
})();
"""
"""The columns' collapse toggles, each kept in `localStorage` under its scope, its board
(`data-columns` on the `.board`, `col` by default) and its column key; a toggle the reader
uses is announced (`fr:column`)."""


def board_column(
    key: str,
    title: str,
    count: int,
    body: str,
    *,
    empty: bool | None = None,
    header_extra: str = "",
    id_prefix: str = "col-",
) -> str:
    """One board column: a toggle and *count* (the issues it holds) in its header,
    *header_extra* (trusted HTML) under it, then *body* (trusted HTML) in the region the
    toggle controls. An *empty* column (no card; by default, a count of 0) starts collapsed."""
    collapsed = count == 0 if empty is None else empty
    k = _esc(key)
    return (
        f'<section class="col{" collapsed" if collapsed else ""}" data-column="{k}">'
        f'<h2><button type="button" class="coltoggle" '
        f'aria-expanded="{"false" if collapsed else "true"}" aria-controls="{id_prefix}{k}">'
        f'{_esc(title)}</button> <span class="count">{count}</span></h2>'
        f'{header_extra}<div class="col-body" id="{id_prefix}{k}">{body}</div></section>'
    )


def _esc(s: str) -> str:
    return html.escape(s, quote=True)


def card_tone(wave: int | None, index: int, size: int) -> str:
    """A card's colour, a CSS value built from the shared tokens only: its wave's hue,
    shaded by its place (*index* of *size*) in the wave. The middle card takes the hue; the
    first leans up to 35% toward the ink, the last up to 15% toward the surface, so a wave's
    cards read as a family in either theme. No wave: the muted token."""
    if wave is None:
        return "var(--muted)"
    hue = f"var(--wave-{wave % WAVE_HUES})"
    t = 0.0 if size <= 1 else (2 * index / (size - 1)) - 1  # -1 .. 1
    if abs(t) < 1e-9:
        return hue
    other, share = ("var(--ink)", round(-t * 35)) if t < 0 else ("var(--surface)", round(t * 15))
    return f"color-mix(in srgb, {hue}, {other} {share}%)"


def pages_present(state_dir: Path, current: str, *also: str) -> tuple[str, ...]:
    """The keys of the pages present in *state_dir* (R9): those whose file exists there,
    plus *current* and *also*, the pages being rendered. Nothing else decides it, so every
    page a nav links has a file once the render finishes. Registry order."""
    writing = {current, *also}
    return tuple(p.key for p in PAGES if p.key in writing or (state_dir / p.file).is_file())


def fragment_dir(state_dir: Path, key: str) -> tuple[Path, str | None]:
    """The directory page *key* reads its manifest and fragments from, and a note when it
    is an old one (triage-pages-ux R3): the page's own directory when it exists, else the
    first of its legacy directories that exists, else its own (absent: the default order).
    A page with no fragment directory raises ValueError."""
    entry = page(key)
    if entry.dir is None:
        raise ValueError(f"the {entry.title} page reads no manifest")
    own = state_dir / entry.dir
    olds = entry.legacy.dirs if entry.legacy else ()
    old = next((d for d in olds if (state_dir / d).is_dir()), None)
    if own.is_dir() or old is None:
        return own, None
    note = (
        f"{entry.title}: no {entry.dir}/ directory, so its manifest and fragments are read "
        f"from {old}/; copy them to {entry.dir}/ to keep them once {old}/ is gone"
    )
    return state_dir / old, note


def remove_legacy(state_dir: Path, key: str) -> None:
    """Delete each of page *key*'s old-named files from *state_dir* (triage-pages-ux R3), so
    no stale copy stays beside the page. A file that cannot be removed raises OSError, which
    the caller reports."""
    entry = page(key)
    for name in entry.legacy.files if entry.legacy else ():
        (state_dir / name).unlink(missing_ok=True)


def _forward_script(key: str) -> str:
    """The forwarding page's one script: the part after `#` is kept, so a link to a card still
    reaches it (spec 2027-01-batch-wave-operations R2). It holds the registry's file alone."""
    return f"location.replace({json.dumps(page(key).file)} + location.hash);"


def forward_page(key: str) -> str:
    """The small page an old file of page *key* becomes: it forwards at once, and with scripts
    off it shows a plain link, which cannot keep the part after `#` (spec
    2027-01-batch-wave-operations R2). It has no page links, so no nav lists it."""
    entry = page(key)
    return (
        '<!DOCTYPE html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f"<title>{_esc(entry.title)}</title>\n<script>{_forward_script(key)}</script>\n</head>\n"
        f'<body>\n<p>This page is now <a href="{_esc(entry.file)}">{_esc(entry.title)}</a>.</p>\n'
        "</body>\n</html>\n"
    )


def forward_legacy(state_dir: Path, key: str) -> None:
    """Write each of page *key*'s forwarded old files in *state_dir* as `forward_page`, once
    the page itself is written: until then an older fr's file stays as it is. A file that
    cannot be written raises OSError, which the caller reports."""
    from fr.artifacts.atomic import write_text_atomic

    entry = page(key)
    for name in entry.legacy.forward if entry.legacy else ():
        write_text_atomic(state_dir / name, forward_page(key))


def published_name(key: str) -> str:
    """The file name page *key* is handed to `publish` under: its first forwarded old name,
    so a published address holds (spec 2027-01-batch-wave-operations R20), else its own."""
    entry = page(key)
    return entry.legacy.forward[0] if entry.legacy and entry.legacy.forward else entry.file


NAV_BLOCK = re.compile(r'<nav class="pages"[^\n>]*>[^\n]*?</nav>')
"""The one-line nav block `nav_html` writes into the top bar: what `refresh_navs` replaces and
the publish copy strips. fr's own markup, so it never spans a line."""


def nav_html(current: str, present: Sequence[str]) -> str:
    """The `<nav class="pages">` block alone: links to the *present* pages only, *current*
    marked `aria-current="page"`."""
    here = ' aria-current="page"'
    links = "".join(
        f'<a href="{_esc(p.file)}"{here if p.key == current else ""}>{_esc(p.title)}</a>'
        for p in PAGES
        if p.key in present
    )
    return f'<nav class="pages" aria-label="Triage pages">{links}</nav>'


def refresh_navs(state_dir: Path, current: str, warn: Callable[[str], None] | None = None) -> None:
    """After *current* is written, bring the nav of every other present page into
    agreement (R11): replace its nav block in place, atomically, skipping a page that is
    already current. A page with no nav block is left byte-identical and named to *warn*.
    Nothing around the block is touched, so a page an older fr wrote is refreshed too.

    Every block of a page is replaced, the same as `published_copy` removes every block. A page
    is written only if it still holds what was read: the file is read again just before the
    write and a change in between skips it silently (the other writer's own render
    refreshes the navs). A page that cannot be read or written is warned about, never
    raised, so the caller's own work (a snapshot, a publish) still happens."""
    from fr.artifacts.atomic import write_text_atomic

    present = pages_present(state_dir, current)
    for other in PAGES:
        if other.key == current or other.key not in present:
            continue
        path = state_dir / other.file
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            if warn:
                warn(f"{path}: nav not refreshed ({exc})")
            continue
        if NAV_BLOCK.search(text) is None:
            if warn:
                warn(f"{path}: no nav block found; left as it was")
            continue
        nav = nav_html(other.key, present)
        new = NAV_BLOCK.sub(lambda _m: nav, text)
        if new == text:
            continue
        try:
            if path.read_text(encoding="utf-8") != text:
                continue  # another render wrote it meanwhile; its own refresh covers the nav
            write_text_atomic(path, new)
        except (OSError, UnicodeDecodeError) as exc:
            if warn:
                warn(f"{path}: nav not refreshed ({exc})")


SKEW_CSS = (
    ".skew { margin: 12px 0; padding: 10px 14px; border: 1px solid var(--line);"
    " border-left: 4px solid var(--sev-1); border-radius: 6px; font-size: .9rem; }"
    " .skew ul { margin: 6px 0 0; padding-left: 18px; }"
    " .skew li { overflow-wrap: anywhere; }"
)


def skew_banner(facts: Facts) -> str:
    """The version-skew banner (R5): "" when nothing was skipped or ignored, else a
    `role="alert"` block naming each repo's ignored `.fr/triage.yaml` keys and each
    skipped repo with its reason. Everything is escaped."""
    from fr.triage.check import skew_entries

    ignored, skipped = skew_entries(facts)
    if not ignored and not skipped:
        return ""
    items = [
        f"<li><b>{_esc(repo)}</b>: ignored {_esc(', '.join(keys))} — written for a newer fr:"
        " upgrade fr to read them</li>"
        for repo, keys in ignored
    ] + [f"<li><b>{_esc(repo)}</b>: skipped — {_esc(reason)}</li>" for repo, reason in skipped]
    return (
        '<div class="skew" role="alert"><strong>This page is not the whole truth.</strong>'
        f"<ul>{''.join(items)}</ul></div>"
    )


def rev(items: Iterable[str]) -> str:
    """A short hash of the set *items*: the same for the same set in any order, with
    repeats, and different (but for a hash collision) for another set."""
    text = "\n".join(sorted(set(items)))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]


def noun(n: int, word: str) -> str:
    """*word* as a count of *n* needs it: `repo` for one, `repos` otherwise."""
    if n == 1:
        return word
    return f"{word}es" if word.endswith(("ch", "sh", "s", "x")) else f"{word}s"


def plural(n: int, word: str) -> str:
    """`1 repo`, `2 repos` (review r-p3-copy)."""
    return f"{n} {noun(n, word)}"


def fold(
    id_: str,
    title: str,
    count: int | None,
    body: str,
    *,
    open_: bool = False,
    heading: str | None = None,
    items: Iterable[str] | None = None,
    line: str = "",
    counts: str | None = None,
    filtered: bool = False,
) -> str:
    """A section-level collapsible (triage-pages-ux R8): the title and, when known, an item
    count show on the summary line, then *line*, what the section holds in one line, readable
    while it is closed (spec 2027-01-batch-wave-operations R6, R14). It starts open when
    *open_*. *heading* (`h2`, `h3`)
    keeps the title a heading inside the summary, so the section stays a landmark and its
    *id_* a link target. *items* are the identities of what the section holds: `data-rev`
    is their `rev`, which `FOLD_SCRIPT` compares with the set the reader last saw (spec
    2026-12-batch-triage-shell R8); None, a fold that is remembered but never marked.
    *counts* is what the filter bar's script counts in it, `items` or `waves`, as `total
    (matching)` (spec 2027-01-batch-issue-filters R9); None, a count it leaves as written.
    *filtered*: closed, it opens while the page's filter bar shows an item in it
    (`data-f-open`, roadmap-priority R15).
    *title* and *line* are escaped here; *body* is the caller's and must be safe."""
    if heading is not None and heading not in ("h2", "h3", "h4"):
        raise ValueError(f"a fold heading is h2, h3 or h4, not {heading!r}")
    label = _esc(title) if heading is None else f"<{heading}>{_esc(title)}</{heading}>"
    n = "" if count is None else f" {count_span(count, counts)}"
    said = f' <span class="fold-line">{_esc(line)}</span>' if line else ""
    mark = "" if items is None else f' data-rev="{rev(items)}"'
    follows = " data-f-open" if filtered else ""
    return (
        f'<details id="{_esc(id_)}" class="fold"{mark}{follows}{" open" if open_ else ""}>'
        f"<summary>{label}{n}{said}</summary>{body}</details>"
    )


def count_span(count: int, counts: str | None = None) -> str:
    """A heading's count: *count*, and, with *counts* (`items`, `waves`), the kind the filter
    bar's script counts again as `total (matching)` (spec 2027-01-batch-issue-filters R9)."""
    kind = "" if counts is None else f' data-f-count="{_esc(counts)}"'
    return f'<span class="count"{kind}>{count}</span>'


def unique_id(base: str, used: set[str]) -> str:
    """*base*, numbered from 2 when *used* holds it, and added to *used*: two names can slug
    alike (`a_b.html`, `a-b.html`)."""
    name, n = base, 2
    while name in used:
        name, n = f"{base}-{n}", n + 1
    used.add(name)
    return name


def show_all(rows: Sequence[str], shown: int, id_: str) -> str:
    """A list of *rows* (trusted `<li>` HTML) that shows its first *shown* and keeps the rest
    behind "Show all <n>", *n* the total: a plain `<details>` with the fixed id *id_*, which
    `FOLD_SCRIPT` remembers (`data-remember`) and which opens with scripts off. No row is
    dropped; when the rows fit there is no control (spec 2026-12-batch-triage-shell R12)."""
    head = '<ul class="cards">' + "".join(rows[:shown]) + "</ul>"
    if len(rows) <= shown:
        return head
    return (
        f'{head}<details id="{_esc(id_)}" class="show-all" data-remember>'
        f"<summary>Show all {len(rows)}</summary>"
        f'<ul class="cards">{"".join(rows[shown:])}</ul></details>'
    )


Moment = datetime
"""The type of a render's moment, for a module that must not import a clock module itself
(render.py, whose clock-freedom a test checks structurally)."""


def when(moment: datetime) -> str:
    """A moment as the board spells it everywhere: `YYYY-MM-DD HH:MM UTC`."""
    return moment.astimezone(UTC).strftime("%Y-%m-%d %H:%M UTC")


def stamp_text(text: str) -> str:
    """A forge timestamp as `when` spells it; *text* itself (unescaped) when unreadable."""
    try:
        moment = datetime.fromisoformat(text)
    except ValueError:
        return text
    return when(moment) if moment.tzinfo else text


def wave_href(key: str, finished: bool) -> str:
    """Where wave *key* is shown (triage-pages-ux R12): `history-wave-panel-<key>` on History
    when finished, else its block on Overview, `wave-panel-<key>` (spec
    2026-12-batch-triage-shell R15)."""
    frag = urllib.parse.quote(key, safe="-_.")
    if finished:
        return f"{page('history').file}#history-wave-panel-{frag}"
    return f"{page('overview').file}#wave-panel-{frag}"


def batch_href(batch_id: str) -> str:
    """Where batch *batch_id*'s card is: on Overview (R12)."""
    return f"{page('overview').file}#batch-{urllib.parse.quote(batch_id, safe='-_.')}"


def batch_key(batch_id: str) -> str:
    """The inspector's key of batch *batch_id*: `batch:<id>`. A batch id holds neither `#` nor
    `:`, and an issue's key is `<repo-name>#<n>`, so the two never meet (spec
    2027-01-batch-wave-operations R16)."""
    from fr.triage.model import normalize_key

    return normalize_key(f"batch:{batch_id}")


_REF = re.compile(
    r"(?<!&amp;)(?<![\w/.&#-])(?:([A-Za-z0-9][A-Za-z0-9_.-]*/[A-Za-z0-9_.-]+)#|#)(\d{1,9})\b"
)
"""`owner/repo#n` or a bare `#n`, in text that is already escaped. The lookbehind keeps it out
of a longer word, a path, an entity (`&#x27;`) and another `#`."""


@dataclass(frozen=True)
class Linker:
    """Where each PR or issue reference links (triage-pages-ux R11), built once per render
    from the page's inputs. *urls* maps a lower-cased `owner/repo#n` the inputs hold to that
    item's own url, *bases* each repo to its url base (the issue or PR url up to `/issues/`
    or `/pull/`), and *single* is the one repo of a single-repo scope (a bare `#n` is there,
    nowhere else). Only https urls from the inputs are kept: no href is ever built from
    prose, only from one of these or from a github.com base plus a number."""

    urls: Mapping[str, str]
    bases: Mapping[str, str]
    single: str | None = None
    keys: Mapping[str, str] = field(default_factory=dict)
    """Each issue or PR the inputs hold by its judgement key (`<repo-name>#<n>`, normalised)
    to its own url: what `key_link` renders a key in a list from."""
    inspect: frozenset[str] = frozenset()
    """The issue keys the page can show in its inspector (spec
    2026-12-batch-triage-interactions R2): a link to one carries `data-inspect="<key>"`.
    Issues, and on Operations batches (`batch_key`), never a pull request."""

    def inspecting(self, keys: Iterable[str]) -> Linker:
        """This Linker, marking the issues of *keys* (judgement keys) inspectable."""
        from fr.triage.model import normalize_key

        return replace(self, inspect=frozenset(normalize_key(k) for k in keys))

    def batch_mark(self, batch_id: str) -> str:
        """The marker of a link to batch *batch_id* where the page shows it in its inspector
        (spec 2027-01-batch-wave-operations R16); "" elsewhere."""
        key = batch_key(batch_id)
        return f' data-inspect="{_esc(key)}"' if key in self.inspect else ""

    def _mark(self, key: str, href: str) -> str:
        """The marker of a link to *href* for *key*: only an inspectable issue's, never a
        link to a pull request."""
        if key not in self.inspect or "/pull/" in href:
            return ""
        return f' data-inspect="{_esc(key)}"'

    @classmethod
    def _of(cls, items: Iterable[tuple[str, int, str]], single: str | None) -> Linker:
        """The Linker over *items*, each `(repo, number, url)` an input holds."""
        from fr.triage.model import issue_key

        urls: dict[str, str] = {}
        bases: dict[str, str] = {}
        keys: dict[str, str] = {}
        for repo, number, url in items:
            if not url.startswith("https://"):
                continue
            urls.setdefault(f"{repo.lower()}#{number}", url)
            keys.setdefault(issue_key(repo, number), url)
            for marker in ("/issues/", "/pull/"):
                if marker in url:
                    bases.setdefault(repo.lower(), url.split(marker, 1)[0])
                    break
        return cls(urls, bases, single, keys)

    @classmethod
    def from_facts(cls, facts: Facts) -> Linker:
        def held() -> Iterator[tuple[str, int, str]]:
            for pr in facts.collected_prs():
                yield pr.repo, pr.number, pr.url
            for issue in facts.issues:
                yield issue.repo, issue.number, issue.url

        single = facts.repos[0].lower() if facts.kind == "repo" and len(facts.repos) == 1 else None
        return cls._of(held(), single)

    @classmethod
    def from_origins(cls, facts: OriginsFacts) -> Linker:
        """The Linker over `origins-facts.json`: its issues, their closing PRs and the PRs it
        holds. The scope is one repo when it names a single `owner/repo`."""

        def held() -> Iterator[tuple[str, int, str]]:
            for issue in facts.issues:
                yield issue.repo, issue.number, issue.url
                for pr in issue.closing_prs:
                    yield pr.repo, pr.number, pr.url
            for merged in facts.prs:
                yield merged.repo, merged.number, merged.url

        single = facts.scope.lower() if "/" in facts.scope and "," not in facts.scope else None
        return cls._of(held(), single)

    def key_link(self, key: str, text: str | None = None, url: str | None = None) -> str:
        """Judgement key *key* for a list: a link to the item's own url when the inputs hold
        it, else to *url*, both https only, marked when the page can inspect it; else *text*
        alone. *text* is the link's HTML (the escaped key by default) and must be safe."""
        from fr.triage.model import normalize_key

        norm = normalize_key(key)
        shown = _esc(key) if text is None else text
        href = self.keys.get(norm) or url
        if href is None or not href.startswith("https://"):
            return shown
        mark = self._mark(norm, href)
        return f'<a href="{_esc(href)}" rel="noopener noreferrer"{mark}>{shown}</a>'

    def key_links(self, keys: Sequence[str]) -> str:
        """`key_link` of each of *keys*, comma-separated."""
        return ", ".join(self.key_link(k) for k in keys)

    def href(self, repo: str, number: int) -> str | None:
        """The link for `repo#number` (unescaped), or None: the item's own url when the
        inputs hold it, else `<base>/issues/<n>` on a github.com base (GitHub redirects a
        PR there), else nothing."""
        repo = repo.lower()
        known = self.urls.get(f"{repo}#{number}")
        if known is not None:
            return known
        base = self.bases.get(repo)
        if base is not None and urllib.parse.urlsplit(base).hostname == "github.com":
            return f"{base}/issues/{number}"
        return None

    def prose(self, escaped: str, before: str = "") -> str:
        """*escaped* (text already HTML-escaped, outside any code span) with each reference
        that has a link turned into one; every other character is returned as it was.
        *before* is the escaped text that reads just before *escaped* where it was cut from
        (a code or bold span's content), so a reference glued to it is judged as in the
        whole text: `other-org/widgets`#5 is no bare `#5` (review p3-r1)."""

        def link(m: re.Match[str]) -> str:
            from fr.triage.model import issue_key

            repo = m.group(1) or self.single
            if repo is None:
                return m.group(0)
            href = self.href(repo, int(m.group(2)))
            if href is None:
                return m.group(0)
            mark = self._mark(issue_key(repo, int(m.group(2))), href)
            return f'<a href="{_esc(href)}" rel="noopener noreferrer"{mark}>{m.group(0)}</a>'

        # A search from `len(before)` still lets the lookbehind read *before*.
        text = before + escaped
        out, last = [], len(before)
        for m in _REF.finditer(text, last):
            out += [text[last : m.start()], link(m)]
            last = m.end()
        out.append(text[last:])
        return "".join(out)

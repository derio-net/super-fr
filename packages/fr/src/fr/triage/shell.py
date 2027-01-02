"""The one document every triage page is written into (spec 2026-12-batch-triage-shell R1-R6).

`page_shell` owns the document: the `<head>` with the embedded fonts and the shell's CSS, the
sticky top bar (the scope and the page links), the masthead (title, goal, source dates,
counts, notes, banner), the page's body, the footer naming the command, and the closing
scripts. A renderer passes its body, its own CSS and script, and what its masthead shows.

- **Fonts.** IBM Plex Sans (400, 500, 600) and IBM Plex Mono (400, 500), the unmodified
  `Latin1` WOFF2 files of the npm packages `@ibm/plex-sans` 2.0.0 and `@ibm/plex-mono`
  2.5.0, ship in `fonts/` with their licence (SIL OFL 1.1, `fonts/LICENSE.txt`). They are
  read once per process and embedded as `data:` URLs, so a page requests nothing.
- **Source dates.** Each `Source` renders as its name and its exact UTC time in a
  `<time datetime>`; `AGE_SCRIPT` writes the age beside it in the browser, so a render reads
  no clock and the same inputs give the same bytes.
- **Untrusted text is inert.** Every caller's text is escaped here; the body, the banner and
  the page's CSS and script are the caller's and must already be safe. Every script is a
  constant.
"""

from __future__ import annotations

import base64
import html
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime
from functools import cache
from importlib import resources
from typing import TYPE_CHECKING

from fr.triage.components import (
    PAGE_CSS,
    PAGE_SCRIPT,
    SKEW_CSS,
    TOKENS_CSS,
    nav_html,
    page,
    when,
)
from fr.triage.inspector import ADDRESS_SCRIPT, INSPECT_CSS, INSPECT_SCRIPT
from fr.triage.page_notes import Note, notes_html
from fr.triage.timestamps import parse_aware

if TYPE_CHECKING:
    from fr.triage.records import Records

FONT_FILES = (
    ("IBM Plex Sans", 400, "IBMPlexSans-Regular-Latin1.woff2"),
    ("IBM Plex Sans", 500, "IBMPlexSans-Medium-Latin1.woff2"),
    ("IBM Plex Sans", 600, "IBMPlexSans-SemiBold-Latin1.woff2"),
    ("IBM Plex Mono", 400, "IBMPlexMono-Regular-Latin1.woff2"),
    ("IBM Plex Mono", 500, "IBMPlexMono-Medium-Latin1.woff2"),
)
"""The embedded faces: family, weight, file in `fonts/`."""


def _esc(s: str) -> str:
    return html.escape(s, quote=True)


@cache
def font_faces() -> str:
    """The `@font-face` rules of `FONT_FILES`, each a `data:font/woff2` URL of the shipped
    file's bytes; read once per process."""
    folder = resources.files("fr.triage").joinpath("fonts")
    rules = []
    for family, weight, name in FONT_FILES:
        data = base64.b64encode(folder.joinpath(name).read_bytes()).decode("ascii")
        rules.append(
            f'@font-face {{ font-family: "{family}"; font-style: normal; font-weight: {weight};'
            f' font-display: swap; src: url(data:font/woff2;base64,{data}) format("woff2"); }}'
        )
    return "\n".join(rules) + "\n"


SHELL_CSS = (
    TOKENS_CSS
    + """
:root { --bar: 44px; --local: 0px; --max: 1600px; --pad: 24px; }
@media (max-width: 480px) { :root { --pad: 16px; } }
* { box-sizing: border-box; }
html { scroll-padding-top: calc(var(--bar) + var(--local) + 8px); }
:is(.topbar, .fbar, nav.sticky), :is(.topbar, .fbar, nav.sticky) * {
  scroll-margin-top: calc(-1 * (var(--bar) + var(--local) + 8px)); }
html, body { margin: 0; overflow-x: clip; }
body { background: var(--ground); color: var(--ink); font: 15px/1.5 var(--sans);
  font-feature-settings: "mark" 0; }
a { color: var(--accent); }
code { font-family: var(--mono); font-size: .92em; overflow-wrap: anywhere; }
h1 { font-size: 1.6rem; font-weight: 600; }
h2 { font-size: 1.15rem; font-weight: 600; }
h3 { font-size: 1rem; font-weight: 600; }
.topbar { position: sticky; top: 0; z-index: 20; height: var(--bar);
  background: var(--surface); border-bottom: 1px solid var(--line); }
.topbar-in { max-width: calc(var(--max) + 2 * var(--pad)); height: 100%; margin: 0 auto;
  padding: 0 var(--pad); display: flex; align-items: center; gap: 20px; }
.topbar .scope { flex: 0 0 auto; max-width: 40%; overflow: hidden;
  text-overflow: ellipsis; white-space: nowrap; font: 500 .85rem var(--mono); }
nav.pages { flex: 1 1 0; min-width: 0; height: 100%; display: flex; align-items: center;
  gap: 18px; overflow-x: auto; white-space: nowrap; scrollbar-width: none; font-size: .9rem; }
nav.pages::-webkit-scrollbar { display: none; }
nav.pages a { color: var(--muted); text-decoration: none; padding: 2px 0;
  border-bottom: 2px solid transparent; }
nav.pages a[aria-current="page"] { color: var(--ink); border-bottom-color: var(--accent); }
main, main > .wide:not(.board) { display: grid;
  grid-template-columns: minmax(var(--pad), 1fr) minmax(0, var(--max)) minmax(var(--pad), 1fr); }
main { padding-bottom: 48px; }
main > *, main > .wide:not(.board) > * { grid-column: 2; min-width: 0; }
main > .wide { grid-column: 1 / -1; }
main > .board.wide { padding-left: var(--pad); padding-right: var(--pad); }
main > .wide > .board { grid-column: 1 / -1; margin-left: var(--pad); margin-right: var(--pad); }
main p, main .lede, header.mast .notes li { max-width: 55ch; }
header.mast { padding: 24px 0 14px; border-bottom: 2px solid var(--ink); }
header.mast h1 { margin: 0; overflow-wrap: anywhere; }
header.mast .goal { margin: 4px 0 0; font-size: 1.05rem; }
header.mast .sources { max-width: none; margin: 8px 0 0; color: var(--muted);
  font-size: .85rem; overflow-wrap: anywhere; }
.sources .source { display: inline-block; }
.sources time, .when time { font-family: var(--mono); font-size: .92em; color: var(--ink); }
header.mast .counts, .decide .counts { display: flex; flex-wrap: wrap; gap: 8px;
  margin-top: 12px; }
header.mast .count, .need-group .count { background: var(--surface);
  border: 1px solid var(--line); border-radius: 999px; padding: 2px 10px; font-size: .85rem; }
header.mast .count b { font-family: var(--mono); font-weight: 500; }
header.mast .notes { margin: 12px 0 0; padding: 0; list-style: none; font-size: .85rem; }
header.mast .notes li { overflow-wrap: anywhere; }
header.mast .notes > li + li { margin-top: 6px; }
header.mast .notes .warn { color: var(--ink); border-left: 3px solid var(--sev-2);
  padding-left: 8px; }
header.mast .notes .info { color: var(--muted); border-left: 3px solid var(--line);
  padding-left: 8px; }
header.mast .notes details { margin: 2px 0 6px; color: var(--ink); }
header.mast .notes summary { cursor: pointer; width: fit-content; color: var(--muted); }
header.mast .notes details ul { margin: 4px 0 0; padding-left: 1.2em; }
.meta { color: var(--muted); font-size: .85rem; }
.scroll { overflow-x: auto; }
.fragment { margin-top: 28px; }
footer.foot { margin-top: 40px; color: var(--muted); font-size: .8rem; }
footer.foot p { margin: 4px 0; }
summary .changed { font: 500 .75rem var(--mono); color: var(--sev-2);
  border: 1px solid var(--sev-2); border-radius: 999px; padding: 0 8px; margin-left: 8px; }
details[open] > summary > .changed { display: none; }
"""
    + PAGE_CSS
    + SKEW_CSS
    + INSPECT_CSS
)
"""The CSS every page carries, byte for byte, after the font rules and before its own: the
tokens, the base type, the top bar, the width (children up to `--max`; a `.wide` child's
board edge to edge, the rest of it at the content width), the masthead, the footer, and the
tab and fold styles, and the inspector's. `--bar` is the top bar's height, `--local` a page's
own sticky bar's (0 without one); anchors land below both. What sticks there takes that padding
back: the browser would else count a stuck bar's control as out of view when it takes the focus,
and scroll the page."""

# The age of each date a page shows, the masthead's sources (R6) and a Roadmap card's
# (roadmap-priority R8): every `<time datetime>` followed by an age span, refreshed every 30
# seconds. A date (`YYYY-MM-DD`) counts UTC days; a time counts seconds, minutes, hours, days.
# A time a minute or more ahead, or one it cannot read, gets no age. A constant.
AGE_SCRIPT = """
(function () {
  var times = Array.prototype.slice.call(document.querySelectorAll("time[datetime]"));
  if (!times.length) { return; }
  var DAY = 86400000;
  function age(at, now) {
    if (/^\\d{4}-\\d\\d-\\d\\d$/.test(at)) {
      var day = Date.parse(at + "T00:00:00Z");
      if (isNaN(day)) { return ""; }
      var days = Math.round((Math.floor(now / DAY) * DAY - day) / DAY);
      if (days < 0) { return ""; }
      return days === 0 ? "today" : days === 1 ? "1 day ago" : days + " days ago";
    }
    var ms = Date.parse(at);
    if (isNaN(ms) || ms - now >= 60000) { return ""; }
    var s = Math.max(0, Math.floor((now - ms) / 1000));
    if (s < 60) { return s + " s ago"; }
    var m = Math.floor(s / 60);
    if (m < 60) { return m + " min ago"; }
    var h = Math.floor(m / 60);
    if (h < 24) { return h + " h ago"; }
    var d = Math.floor(h / 24);
    return d === 1 ? "1 day ago" : d + " days ago";
  }
  function tick() {
    var now = Date.now();
    times.forEach(function (t) {
      var out = t.nextElementSibling;
      if (!out || out.className !== "age") { return; }
      var text = age(t.getAttribute("datetime") || "", now);
      out.textContent = text ? " (" + text + ")" : "";
    });
  }
  tick();
  setInterval(tick, 30000);
})();
"""

# On a bar too narrow for its links, scrolls them sideways so the current page's is in view.
BAR_SCRIPT = """
(function () {
  var nav = document.querySelector(".topbar nav.pages");
  var here = nav ? nav.querySelector('a[aria-current="page"]') : null;
  if (!here || nav.scrollWidth <= nav.clientWidth) { return; }
  nav.scrollLeft = here.offsetLeft - nav.offsetLeft - (nav.clientWidth - here.offsetWidth) / 2;
})();
"""

SHELL_SCRIPT = PAGE_SCRIPT + AGE_SCRIPT + BAR_SCRIPT + INSPECT_SCRIPT
"""The closing script of every page, after the page's own: tabs and folds, ages, the bar, and
the inspector (spec 2026-12-batch-triage-interactions R1). `ADDRESS_SCRIPT` comes first,
before the page's own script."""


@dataclass(frozen=True)
class Source:
    """One source a page shows (R5): its fixed *name* and its raw time *at*: an aware
    datetime, a date (shown as a date, aged in days), an ISO 8601 text, or None or an empty
    text (never)."""

    name: str
    at: datetime | date | str | None


def source_html(source: Source) -> str:
    """*source* as the masthead shows it: the name, then `<time>` with the exact UTC time
    and an empty age the script fills; `never` or the text as written, with no `<time>`,
    when there is no time or fr cannot read it."""
    name = _esc(source.name)
    moment = parse_aware(source.at) if isinstance(source.at, str) else source.at
    if moment is None:
        shown = _esc(str(source.at)) if source.at else "never"
        return f'<span class="source">{name} {shown}</span>'
    if isinstance(moment, datetime):
        stamp = moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        text = when(moment)
    else:
        stamp = text = moment.isoformat()
    return (
        f'<span class="source">{name} <time datetime="{stamp}">{text}</time>'
        '<span class="age"></span></span>'
    )


def top_bar(key: str, present: Sequence[str], scope: str) -> str:
    """The top bar (R2): *scope*, then the one-line `<nav class="pages">` block linking the
    *present* pages with *key* current. The same on every page, but for the current link."""
    return (
        f'<div class="topbar"><div class="topbar-in"><span class="scope">{_esc(scope)}</span>'
        f"{nav_html(key, present)}</div></div>"
    )


def page_shell(
    key: str,
    *,
    scope: str,
    present: Sequence[str],
    sources: Sequence[Source],
    command: str,
    body: str,
    counts: Sequence[tuple[str, int | None]] = (),
    notes: Sequence[Note | str] = (),
    banner: str = "",
    css: str = "",
    script: str = "",
    footer: str = "",
    attrs: Mapping[str, str] | None = None,
    records: Records | None = None,
    record_keys: Sequence[str] | None = None,
) -> str:
    """The whole document of page *key* (R1): same inputs, same bytes.

    *scope* heads the top bar, beside the links to the *present* pages. The masthead holds
    the page's title and goal (from the registry), the *sources* line, *counts* (label,
    figure; None is a dash, never 0), *notes* and *banner*. *command* is named in the footer,
    after *footer*. *body*, *banner*, *footer*, *css* and *script* are the caller's HTML, CSS
    and script and must be safe; every other text is escaped here. *attrs* are the page's own
    `body` attributes, after `data-scope` and `data-page`. After `main` come the *records* the
    inspector shows (spec 2026-12-batch-triage-interactions R1, R5): one inert template for
    each of *record_keys*, or, when None, for each key *body* marks, in order of first use."""
    entry = page(key)
    body_attrs = {"data-scope": scope, "data-page": key, **(attrs or {})}
    attr_html = "".join(f' {name}="{_esc(value)}"' for name, value in body_attrs.items())
    dates = " · ".join(source_html(s) for s in sources)
    count_html = (
        '<div class="counts">'
        + "".join(
            f'<span class="count"><b>{"—" if n is None else n}</b> {_esc(label)}</span>'
            for label, n in counts
        )
        + "</div>"
        if counts
        else ""
    )
    note_html = notes_html(notes)
    page_script = f"<script>{script}</script>\n" if script else ""
    embedded = records.embed(body, record_keys) if records is not None else ""
    templates = f"{embedded}\n" if embedded else ""
    return (
        "<!DOCTYPE html>\n"
        '<html lang="en">\n<head>\n<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f"<title>{_esc(entry.title)} · {_esc(scope)}</title>\n"
        f"<style>{font_faces()}{SHELL_CSS}{css}</style>\n</head>\n"
        f"<body{attr_html}>\n{top_bar(key, present, scope)}\n<main>\n"
        f'<header class="mast"><h1>{_esc(entry.title)}</h1>'
        f'<p class="goal">{_esc(entry.goal)}</p><p class="sources">{dates}</p>'
        f"{count_html}{note_html}{banner}</header>\n"
        f"{body}\n"
        f'<footer class="foot">{footer}<p>Rendered by <code>{_esc(command)}</code>.</p></footer>\n'
        f"</main>\n{templates}<script>{ADDRESS_SCRIPT}</script>\n{page_script}"
        f"<script>{SHELL_SCRIPT}</script>\n</body>\n</html>\n"
    )

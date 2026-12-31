"""`render` — one self-contained, deterministic, safe HTML board (spec §3.G).

Follows `fr.acceptance.report`'s pattern: pure Python, CSS and JS as module
constants, `html.escape` on every forge-sourced string.

- **Built from the model.** `render` takes `fr.triage.model.Facts` and reads the
  derived `Issue.stage`; stage is never stored in `facts.json`, so a renderer
  reading raw JSON would find none (review r-p2-render-model).
- **Rows are rendered here**, grouped by tier with Unranked first, carrying the
  filter and sort keys as `data-*` attributes. `SCRIPT` only shows, hides and
  reorders them; the page is complete with JavaScript off.
- **Untrusted text is inert.** Titles, bodies, labels and URLs come from anyone
  who can file an issue. Every one is escaped, and no facts text is ever placed
  inside the `<script>` element — `SCRIPT` is a constant.
- **Deterministic.** No clock is read: the only timestamps shown are
  `collected_at` and `ranked_at`, which are data. Same inputs, same bytes.
"""

from __future__ import annotations

import html
import re
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass
from functools import cache
from typing import TYPE_CHECKING

from fr.acceptance.model import DEBT_STATUSES, LISTED_STATUSES
from fr.triage.batch import BATCH_STAGES, derive_batch_stage, last_dispatch, planned_merge_order
from fr.triage.batch import batch_pr as find_batch_pr
from fr.triage.batch_drive import finished_waves
from fr.triage.check import CLEARING_RULE, CheckResult, classify
from fr.triage.components import (
    GRID_CSS,
    PILL_CSS,
    Linker,
    batch_href,
    fold,
    page,
    show_all,
    skew_banner,
    stamp_text,
    wave_href,
)
from fr.triage.debt import digest_for, issue_figures, untrusted_for
from fr.triage.drive_limits import Record
from fr.triage.driver_record import DriverView
from fr.triage.epics import EpicRelationships, UnmetNeed
from fr.triage.fragments import Entry, Resolved, moved_notes, splice
from fr.triage.merge_stops import MergeStop
from fr.triage.mergeability import conflicting
from fr.triage.model import issue_key
from fr.triage.sets import is_set_apart
from fr.triage.shell import Source, page_shell
from fr.triage.stage import IN_FLIGHT
from fr.triage.views import (
    CX_RANK,
    NEED_LABELS,
    UNWAVED,
    Need,
    batch_stages,
    batch_tier,
    cancelled_waves,
    kind_counts,
    needs_you,
    next_up,
    page_now,
    size_of,
    split_unfinished_waves,
)

if TYPE_CHECKING:
    from fr.triage.activity import WaitRow
    from fr.triage.batch import MergeStep
    from fr.triage.board_reads import BoardReads
    from fr.triage.components import Moment
    from fr.triage.dedupe import CandidateGroup
    from fr.triage.gated_merged import GatedInputs
    from fr.triage.model import (
        Batch,
        Facts,
        Issue,
        Judgement,
        Judgements,
        PullRequest,
        StaleInProgress,
    )
    from fr.triage.page_notes import Note
    from fr.triage.snapshot import SnapshotDiff

_CODE = re.compile(r"`([^`\n]+)`")
# One pass over code OR bold, so two matches can never overlap and a code span is
# never rescanned for bold (review r-p3-inline-nesting).
_INLINE = re.compile(r"`([^`\n]+)`|\*\*([^*\n]+)\*\*")

DASH = "—"
DONE = frozenset({"closed", "merged"})
UNTOUCHED = frozenset({"backlog", "blocked"})
EXCERPT = 600  # characters of an unranked issue's body shown on the page
SEVERITIES = 4  # tiers past the fourth share the last severity colour

CSS = (
    """
code, .mono { font-family: var(--mono); font-size: .92em; }
code { background: var(--ground); border: 1px solid var(--line); border-radius: 4px;
  padding: 0 4px; overflow-wrap: anywhere; }
button.count { font: inherit; font-size: .85rem; color: var(--ink); cursor: pointer; }
button.count[aria-pressed="false"] { color: var(--muted); background: transparent;
  border-style: dashed; }
button.count[aria-pressed="true"] { border-color: var(--accent); }
button.count:focus-visible { outline: 2px solid var(--accent); outline-offset: 1px; }
.tag.wave a { color: inherit; }
/* The Issues filter sticks below the top bar, one line high at every width: what does not
   fit scrolls sideways (spec 2026-12-batch-triage-shell R2). Its height is `--local`. */
.bar { position: sticky; top: var(--bar); z-index: 2; height: var(--local);
  background: var(--ground); border-bottom: 1px solid var(--line); display: flex;
  flex-wrap: nowrap; gap: 8px; align-items: center; overflow-x: auto; scrollbar-width: thin; }
.bar > * { flex: 0 0 auto; }
.bar input, .bar select { font: inherit; color: var(--ink); background: var(--surface);
  border: 1px solid var(--line); border-radius: 6px; padding: 5px 8px; min-width: 0; }
.bar input { flex: 1 0 180px; }
.chip { white-space: nowrap; }
.chip { font: inherit; font-size: .82rem; color: var(--muted); background: var(--surface);
  border: 1px solid var(--line); border-radius: 999px; padding: 3px 10px; cursor: pointer; }
.chip[aria-pressed="true"] { color: var(--surface); background: var(--accent);
  border-color: var(--accent); }
section.tier { margin: 0 0 8px; }
details.fold details.fold { margin-top: 10px; }
details.fold > .bar { margin-top: 0; }
.tier-desc { margin: 2px 0 10px; color: var(--muted); font-size: .9rem; }
.unranked .tier-desc { color: var(--ink); }
.empty { color: var(--muted); font-size: .9rem; }
.sev-1 { --sev: var(--sev-1); } .sev-2 { --sev: var(--sev-2); }
.sev-3 { --sev: var(--sev-3); } .sev-4 { --sev: var(--sev-4); }
.sev-u { --sev: var(--accent); }
details.row { background: var(--surface); border: 1px solid var(--line);
  border-left: 4px solid var(--sev); border-radius: 6px; margin: 6px 0; }
details.row[data-done="1"] { opacity: .62; }
details.row > summary { list-style: none; cursor: pointer; padding: 8px 12px; display: flex;
  flex-wrap: wrap; gap: 4px 10px; align-items: baseline; }
details.row > summary::-webkit-details-marker { display: none; }
.num { font-family: var(--mono); color: var(--muted); flex: 0 1 auto; min-width: 0;
  overflow-wrap: anywhere; }
.title { flex: 1 1 260px; min-width: 0; overflow-wrap: anywhere; font-weight: 500; }
.tags { display: flex; flex-wrap: wrap; gap: 4px; }
.tag { font-size: .75rem; color: var(--muted); border: 1px solid var(--line); border-radius: 4px;
  padding: 0 6px; }
.tag.ok { color: var(--accent); border-color: var(--accent); }
.cx { font-family: var(--mono); font-size: .75rem; border: 1px solid var(--ink);
  border-radius: 4px; padding: 0 6px; }
.sevtag-high { color: var(--sev-1); border-color: var(--sev-1); }
.sevtag-med { color: var(--sev-2); border-color: var(--sev-2); }
.pill.stage-pr-draft, .pill.stage-pr-ready { background: var(--live); }
.pill.stage-merged { background: var(--accent); }
.pill.stage-blocked { background: var(--sev-2); }
.pill.stage-closed { background: var(--sev-4); }
.pill.stage-backlog { background: transparent; color: var(--muted);
  border: 1px solid var(--line); }
.pill.stage-in-progress { background: transparent; color: var(--live);
  border: 1px solid var(--live); }
.tag.batch { color: var(--live); border-color: var(--live); }
.tag.dupe { color: var(--muted); border-style: dashed; }
.possible-duplicates p, .possible-duplicates li, .detail ul.dupes li { overflow-wrap: anywhere; }
.possible-duplicates ul.dupes, .detail ul.dupes { margin: 4px 0 8px; padding-left: 20px; }
.batches p { margin: 4px 0; font-size: .9rem; overflow-wrap: anywhere; }
fieldset.stage-filter { border: 1px solid var(--line); border-radius: 6px; margin: 0 0 8px;
  padding: 4px 10px 8px; display: flex; flex-wrap: wrap; gap: 4px 14px; font-size: .88rem; }
fieldset.stage-filter legend { color: var(--muted); font-size: .8rem; padding: 0 4px; }
fieldset.stage-filter label { display: inline-flex; gap: 6px; align-items: center; }
details.batch { background: var(--surface); border: 1px solid var(--line);
  border-left: 4px solid var(--live); border-radius: 6px; margin: 6px 0; }
details.batch > summary { cursor: pointer; padding: 8px 12px; display: flex; flex-wrap: wrap;
  gap: 4px 10px; align-items: baseline; overflow-wrap: anywhere; }
details.batch > .detail { padding: 4px 12px 10px; }
.merge-order { margin: 8px 0 0; padding-left: 22px; font-size: .9rem; }
.merge-order li { margin: 2px 0; overflow-wrap: anywhere; }
.detail { padding: 4px 12px 12px; border-top: 1px dashed var(--line); font-size: .92rem; }
.detail p { margin: 8px 0; overflow-wrap: anywhere; }
.detail .body { white-space: pre-wrap; overflow-wrap: anywhere; font-family: var(--mono);
  font-size: .8rem; color: var(--muted); background: var(--ground); border-radius: 4px;
  padding: 8px; margin: 8px 0; }
.patterns article { background: var(--surface); border: 1px solid var(--line);
  border-radius: 6px; padding: 10px 12px; margin: 6px 0; }
.patterns h3 { margin: 0 0 4px; font-size: 1rem; }
.prs { margin-top: 28px; }
.prs h2 { margin: 0 0 10px; font-size: 1.15rem; }
.pr-meta { display: flex; flex-wrap: wrap; gap: 4px; }
.badge { font-size: .75rem; border: 1px solid var(--line); border-radius: 4px; padding: 0 6px; }
.badge.pass { color: var(--accent); border-color: var(--accent); }
.badge.fail { color: var(--sev-1); border-color: var(--sev-1); }
.badge.pending { color: var(--sev-2); border-color: var(--sev-2); }
.badge.merge { font-family: var(--mono); }
.decide { margin: 0; padding-bottom: 8px; }
.decide h3 { margin: 14px 0 4px; color: var(--muted); }
.decide ul { margin: 4px 0; padding-left: 20px; }
.decide li { margin: 3px 0; overflow-wrap: anywhere; }
.decide .quiet { color: var(--muted); font-size: .9rem; margin: 4px 0; }
.decide ul.cards { padding: 0; list-style: none; }
.need { padding: 6px 10px; background: var(--surface);
  border: 1px solid var(--line); border-left: 4px solid var(--sev-1); border-radius: 6px; }
.need-group > h3 { color: var(--ink); }
.next { padding: 6px 10px; background: var(--surface);
  border: 1px solid var(--line); border-left: 4px solid var(--accent); border-radius: 6px; }
.next[data-waiting="1"] { border-left-color: var(--sev-4); }
.next .why { color: var(--muted); font-size: .88rem; }
/* A need's text and a Next up reason are prose: the same line length as a paragraph. */
.need .text, .next .why { display: block; max-width: 55ch; }
.decide .wave { margin: 14px 0 0; }
.decide .wave > h3 { margin: 0 0 2px; color: var(--ink); }
.decide .wave-sum { margin: 0 0 6px; color: var(--muted); font-size: .9rem; }
"""
    + GRID_CSS
    + PILL_CSS
    + """
@media (max-width: 480px) {
  .title { flex-basis: 100%; }
}
"""
)

ISSUES_CSS = ":root { --local: 52px; }\n"
"""The Issues page's own sticky bar, the filter, is `--local` high."""

# The viewer's script: shows, hides and reorders rows by their data-*
# attributes. A constant — no facts text ever reaches a <script> element.
# localStorage holds only the viewer's own chips and sort, inside try/catch.
SCRIPT = """
(function () {
  var KEY = "fr-triage:view";
  var q = document.getElementById("q"), sort = document.getElementById("sort");
  if (!q || !sort) return;
  var chips = Array.prototype.slice.call(document.querySelectorAll(".chip"));
  var rows = Array.prototype.slice.call(document.querySelectorAll("details.row"));
  var TESTS = {
    inflight: function (r) { return r.dataset.inflight === "1"; },
    untouched: function (r) { return r.dataset.untouched === "1"; },
    verified: function (r) { return r.dataset.verified === "1"; },
    small: function (r) { return r.dataset.cx === "XS" || r.dataset.cx === "S"; },
    done: function (r) { return r.dataset.done === "1"; }
    ,redci: function (r) { return r.dataset.redci === "1"; }
    ,conflicts: function (r) { return r.dataset.conflicts === "1"; }
  };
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
  function active() {
    return chips.filter(function (c) { return c.getAttribute("aria-pressed") === "true"; })
      .map(function (c) { return c.dataset.filter; });
  }
  function save() {
    try {
      localStorage.setItem(KEY, JSON.stringify({ sort: sort.value, chips: active() }));
    } catch (e) { /* storage unavailable: the view is simply not remembered */ }
  }
  function load() {
    try {
      var v = JSON.parse(localStorage.getItem(KEY) || "{}");
      if (v.sort && ORDERS[v.sort]) { sort.value = v.sort; }
      (v.chips || []).forEach(function (f) {
        chips.forEach(function (c) {
          if (c.dataset.filter === f) { c.setAttribute("aria-pressed", "true"); }
        });
      });
    } catch (e) { /* a bad or blocked store falls back to the defaults */ }
  }
  function apply() {
    var needle = q.value.trim().toLowerCase(), on = active();
    rows.forEach(function (r) {
      var show = (!needle || r.dataset.search.indexOf(needle) !== -1) &&
        on.every(function (f) { return TESTS[f](r); });
      r.hidden = !show;
    });
    Array.prototype.forEach.call(document.querySelectorAll(".rows"), function (list) {
      var mine = Array.prototype.slice.call(list.children);
      mine.sort(ORDERS[sort.value] || ORDERS.priority);
      mine.forEach(function (r) { list.appendChild(r); });
    });
  }
  chips.forEach(function (c) {
    c.addEventListener("click", function () {
      c.setAttribute("aria-pressed", c.getAttribute("aria-pressed") === "true" ? "false" : "true");
      save(); apply();
    });
  });
  q.addEventListener("input", apply);
  sort.addEventListener("change", function () { save(); apply(); });
  load(); apply();
})();
"""

# The Batches section's script (R5): toggles cards by `data-stage`, and switches a card's stage on
# when a `#batch-<id>` link names it (the fold script opens and scrolls). A constant.
STAGE_FILTER_SCRIPT = """
(function () {
  var boxes = Array.prototype.slice.call(document.querySelectorAll("input[data-stage-filter]"));
  var cards = Array.prototype.slice.call(document.querySelectorAll("details.batch"));
  var filter = document.querySelector("fieldset.stage-filter");
  var empty = document.querySelector("p.filter-empty");
  var steps = Array.prototype.slice.call(document.querySelectorAll("ol.merge-order li"));
  var plan = document.querySelector("div.merge-plan");
  function apply() {
    var on = {}, shown = {}, any = false;
    boxes.forEach(function (b) { on[b.value] = b.checked; });
    cards.forEach(function (c) {
      c.hidden = !on[c.dataset.stage];
      if (!c.hidden) { any = true; shown[c.id.slice(6)] = true; }
    });
    // A merge step follows its batch's card; an empty selection says so (review p2-r1, p2-r3).
    var anyStep = false;
    steps.forEach(function (li) {
      li.hidden = !shown[li.dataset.batch];
      anyStep = anyStep || !li.hidden;
    });
    if (plan) { plan.hidden = !anyStep; }
    if (empty) { empty.hidden = any || !cards.length; }
  }
  // A hash naming a card of a stage that is switched off switches that stage on, so the card
  // is there for the fold script, which opens what is around it and scrolls (review p2-r3).
  function reveal() {
    var id = "";
    try { id = decodeURIComponent(location.hash.slice(1)); } catch (e) { return; }
    var target = id ? document.getElementById(id) : null;
    if (!target || !target.dataset.stage) { return; }
    boxes.forEach(function (b) {
      if (target.dataset.stage === b.value) { b.checked = true; }
    });
    apply();
  }
  boxes.forEach(function (b) { b.addEventListener("change", apply); });
  document.addEventListener("click", function (e) {
    var a = e.target.closest ? e.target.closest('a[href*="#batch-"]') : null;
    // only a link to the hash already shown fires no `hashchange`
    if (a && a.hash === location.hash && a.pathname === location.pathname) { reveal(); }
  });
  window.addEventListener("hashchange", reveal);
  if (filter) { filter.hidden = false; }
  apply();
  reveal();
})();
"""

# The kind filter (R13; spec 2026-12-batch-triage-shell R14): each toggle in the kind toolbar
# (`#closing-order`) shows or hides the rows whose `data-kinds` include its kind, several at
# once, in the wave blocks of both Active waves and Other unfinished waves; a block with every
# row hidden shows its message. A constant: no page text reaches it.
KIND_FILTER_SCRIPT = """
(function () {
  var bar = document.querySelector('#closing-order [role="toolbar"]');
  if (!bar) { return; }
  var buttons = Array.prototype.slice.call(bar.querySelectorAll("button[data-kind]"));
  function apply() {
    var on = buttons.filter(function (b) { return b.getAttribute("aria-pressed") === "true"; })
      .map(function (b) { return b.dataset.kind; });
    Array.prototype.forEach.call(document.querySelectorAll("#waves .wave, #other-waves .wave"),
      function (panel) {
        var rows = Array.prototype.slice.call(panel.querySelectorAll("tr[data-kinds]"));
        var shown = 0;
        rows.forEach(function (r) {
          var show = r.dataset.kinds.split(" ").some(function (k) { return on.indexOf(k) !== -1; });
          r.hidden = !show;
          if (show) { shown += 1; }
        });
        var empty = panel.querySelector("p.kinds-empty");
        if (empty) { empty.hidden = shown > 0 || rows.length === 0; }
      });
  }
  buttons.forEach(function (b) {
    b.addEventListener("click", function () {
      b.setAttribute("aria-pressed", b.getAttribute("aria-pressed") === "true" ? "false" : "true");
      apply();
    });
  });
  apply();
})();
"""

FILTER_BAR = """<div class="bar" role="toolbar" aria-label="Filter and sort">
<input id="q" type="search" placeholder="Search number, title, theme" aria-label="Search">
<select id="sort" aria-label="Sort">
<option value="priority">priority</option>
<option value="cheap">cheapest first</option>
<option value="oldest">oldest</option>
<option value="number">number</option>
</select>
<button class="chip" type="button" data-filter="inflight" aria-pressed="false">in-flight</button>
<button class="chip" type="button" data-filter="untouched" aria-pressed="false">untouched</button>
<button class="chip" type="button" data-filter="verified" aria-pressed="false">verified</button>
<button class="chip" type="button" data-filter="small" aria-pressed="false">XS&amp;S only</button>
<button class="chip" type="button" data-filter="done" aria-pressed="false">done</button>
<button class="chip" type="button" data-filter="redci" aria-pressed="false">red CI</button>
<button class="chip" type="button" data-filter="conflicts" aria-pressed="false">conflicts</button>
</div>"""

OVERVIEW_GENERATED = ("needs", "waves", "next-up", "other-waves", "since", "batches")
"""Overview's generated sections, the decisions, in default order (spec
2026-12-batch-triage-shell R11): Needs you now, Active waves, Next up, Other unfinished
waves, Since last report, All batches. The masthead and nav sit outside the manifest, always
first; the kind toolbar belongs to `waves`, the stage filter to `batches`."""

ISSUES_GENERATED = (
    "possible-duplicates", "backlog", "features", "parked", "awaiting-live",
    "closed-in-progress", "patterns", "debt", "prs",
)  # fmt: skip
"""The Issues page's generated sections, the lists, in default order (R4); `FILTER_BAR`
belongs to `backlog` (Backlog by tier)."""

OVERVIEW_MOVED = dict.fromkeys(ISSUES_GENERATED, "issues")
"""The sections an Overview manifest may name that the Issues page owns (page keys)."""

ISSUES_MOVED = dict.fromkeys(OVERVIEW_GENERATED, "overview")
"""The sections an Issues manifest may name that Overview owns (page keys)."""

UNRANKED_TITLE = "Unranked — not yet triaged"
UNRANKED_DESC = (
    "These open issues carry no judgement, so the board "
    "cannot place them. Run the <code>fr-triage</code> skill to rank them."
)


def noun(n: int, word: str) -> str:
    """*word* as a count of *n* needs it: `repo` for one, `repos` otherwise."""
    if n == 1:
        return word
    return f"{word}es" if word.endswith(("ch", "sh", "s", "x")) else f"{word}s"


def plural(n: int, word: str) -> str:
    """`1 repo`, `2 repos` (review r-p3-copy)."""
    return f"{n} {noun(n, word)}"


def share(n: int, total: int) -> str:
    """*n* of *total* in percent, where only all is 100% and only none is 0%; a dash when
    there is no total."""
    if not total:
        return DASH
    pct = round(100 * n / total)
    if 0 < n < total and pct in (0, 100):
        return "<1%" if pct == 0 else ">99%"
    return f"{pct}%"


def esc(s: str) -> str:
    return html.escape(s, quote=True)


TITLE_WITHHELD = '<span class="quiet">title withheld</span>'


def issue_title(title: str) -> str:
    """An issue's title for a page: escaped, or a quiet "title withheld" where collect
    withheld it, an ineligible issue's text (2026-11-22-triage-hardening R1)."""
    return esc(title) if title else TITLE_WITHHELD


def inline(text: str, linker: Linker | None = None) -> str:
    """Escape first, then allow exactly `code` and **bold** (spec §3.D), then, with a
    *linker*, link each PR or issue reference outside a code span (triage-pages-ux R11).

    A single left-to-right pass: code content is literal, and code inside bold
    nests validly (`<strong><code>x</code></strong>`) because only the bold
    span's own text is scanned for code. A link's href comes from the linker's inputs,
    never from the text, and the text it wraps is already escaped.
    """

    def plain(escaped: str) -> str:
        return escaped if linker is None else linker.prose(escaped)

    def bold(escaped: str) -> str:
        out, last = [], 0
        for m in _CODE.finditer(escaped):
            out.append(plain(escaped[last : m.start()]))
            out.append(f"<code>{m.group(1)}</code>")
            last = m.end()
        out.append(plain(escaped[last:]))
        return "".join(out)

    escaped = esc(text)
    out, last = [], 0
    for m in _INLINE.finditer(escaped):
        out.append(plain(escaped[last : m.start()]))
        out.append(
            f"<code>{m.group(1)}</code>"
            if m.group(1) is not None
            else f"<strong>{bold(m.group(2))}</strong>"
        )
        last = m.end()
    out.append(plain(escaped[last:]))
    return "".join(out)


def _keys(ids: Sequence[str], linker: Linker | None) -> str:
    """A list of judgement keys: each a link to its issue when *linker* knows it (R11)."""
    return linker.key_links(ids) if linker is not None else esc(", ".join(ids))


def _capitalise(s: str) -> str:
    return s[:1].upper() + s[1:]


def _safe_url(url: str) -> str | None:
    """An issue or PR URL fit for an href: https only, escaped."""
    return esc(url) if url.startswith("https://") else None


@dataclass(frozen=True)
class Nested:
    """A judged duplicate rendered inside its open original's row (R8)."""

    issue: Issue
    command: str  # "" for a closed one: there is nothing left to close


def _duplicates_block(duplicates: Sequence[Nested]) -> str:
    lines = []
    for d in duplicates:
        url = _safe_url(d.issue.url)
        link = (
            f'<a href="{url}" rel="noopener noreferrer">{esc(d.issue.key)}</a>'
            if url
            else esc(d.issue.key)
        )
        closed = ' <span class="tag">closed</span>' if d.issue.state == "closed" else ""
        cmd = f" <code>{esc(d.command)}</code>" if d.command else ""
        lines.append(f"<li>{link} {issue_title(d.issue.title)}{closed}{cmd}</li>")
    return (
        f'<p class="dupes"><strong>Duplicates</strong></p><ul class="dupes">{"".join(lines)}</ul>'
    )


NEXT_UP_SHOWN = 10
"""Next up's rows shown before its "Show all" (spec 2026-12-batch-triage-shell R12)."""

PAIRS_SHOWN = 10
"""Pairs listed per candidate group on the board; the rest read "+N more"."""


def _possible_duplicates(groups: Sequence[CandidateGroup], by_key: dict[str, Issue]) -> str:
    if not groups:
        body = '<p class="empty">No candidate duplicates among the open issues.</p>'
    else:

        def link(key: str) -> str:
            issue = by_key.get(key)
            url = _safe_url(issue.url) if issue else None
            return f'<a href="{url}" rel="noopener noreferrer">{esc(key)}</a>' if url else esc(key)

        blocks = []
        for g in groups:
            shown, hidden = g.pairs[:PAIRS_SHOWN], len(g.pairs) - PAIRS_SHOWN
            pairs = "".join(
                f"<li>{link(p.a)} ~ {link(p.b)}: {esc('; '.join(p.reasons))}</li>" for p in shown
            )
            if hidden > 0:  # `fr triage check --json` keeps every pair (review p1-r8)
                pairs += f'<li class="more">+{hidden} more</li>'
            blocks.append(
                f'<div class="dupe-group"><p>{", ".join(link(k) for k in g.keys)}</p>'
                f'<ul class="dupes">{pairs}</ul></div>'
            )
        body = (
            '<p class="tier-desc">Proposed by the engine, not judged: set '
            "<code>duplicate_of</code> or <code>distinct_from</code> to settle each.</p>"
            + "".join(blocks)
        )
    return fold(
        "possible-duplicates",
        "Possible duplicates",
        len(groups),
        f'<div class="possible-duplicates">{body}</div>',
        heading="h2",
        items=[k for g in groups for k in g.keys],
    )


def _sev_pill(severity: str | None) -> str:
    """The severity pill (R11), or an em dash: always present so a row's cells line up."""
    if severity is None:
        return '<span class="tag sevtag" data-severity="">—</span>'
    sev = esc(severity)
    return f'<span class="tag sevtag sevtag-{sev}" data-severity="{sev}">{sev}</span>'


def _row(
    issue: Issue,
    *,
    judgement: Judgement | None,
    tier: str,
    order: int,
    show_repo: bool,
    patterns: list[str],
    batches: Sequence[str] = (),
    duplicates: Sequence[Nested] = (),
    linker: Linker | None = None,
) -> str:
    stage = issue.stage
    cx = judgement.cx if judgement else "-"
    theme = judgement.theme if judgement else ""
    verified = bool(judgement and judgement.verified)
    filed = (issue.created_at or "")[:10]
    label = issue.key if show_repo else f"#{issue.number}"
    attrs = {
        "data-key": issue.key,
        "data-tier": tier,
        "data-stage": stage,
        "data-cx": cx,
        "data-cxrank": str(CX_RANK[cx]),
        "data-theme": theme,
        "data-num": str(issue.number),
        "data-filed": filed,
        "data-order": str(order),
        "data-verified": "1" if verified else "0",
        "data-inflight": "1" if stage in IN_FLIGHT else "0",
        "data-untouched": "1" if stage in UNTOUCHED else "0",
        "data-done": "1" if stage in DONE else "0",
        "data-search": f"{issue.key} #{issue.number} {issue.title} {theme}".lower(),
    }
    tags: list[str] = [_sev_pill(judgement.severity if judgement else None)]
    if theme:
        tags.append(f'<span class="tag">{esc(theme)}</span>')
    if filed:
        tags.append(f'<span class="tag mono">{esc(filed)}</span>')
    if verified:
        tags.append('<span class="tag ok">verified in code</span>')
    tags.extend(f'<span class="tag mono">PR #{pr.number}</span>' for pr in issue.prs)
    tags.extend(f'<span class="tag batch">batch {esc(b)}</span>' for b in batches)
    if duplicates:
        tags.append(f'<span class="tag dupe">+{plural(len(duplicates), "duplicate")}</span>')
    detail: list[str] = []
    if judgement and judgement.detail:
        detail.append(f"<p>{inline(judgement.detail, linker)}</p>")
    if judgement and judgement.note:
        detail.append(
            f'<p class="note"><strong>Note.</strong> {inline(judgement.note, linker)}</p>'
        )
    detail.extend(f'<p class="pattern">Pattern: {p}</p>' for p in patterns)
    if duplicates:
        detail.append(_duplicates_block(duplicates))
    if judgement is None and issue.body:
        excerpt = issue.body[:EXCERPT] + ("…" if len(issue.body) > EXCERPT else "")
        detail.append(f'<div class="body">{esc(excerpt)}</div>')
    if issue.labels:
        labels = ", ".join(esc(label_) for label_ in issue.labels)
        detail.append(f"<p>Labels: {labels}</p>")
    links = []
    if (url := _safe_url(issue.url)) is not None:
        links.append(f'<a href="{url}" rel="noopener noreferrer">issue #{issue.number}</a>')
    for pr in issue.prs:
        if (pr_url := _safe_url(pr.url)) is not None:
            links.append(
                f'<a href="{pr_url}" rel="noopener noreferrer">PR #{pr.number}</a> '
                f'<span class="mono">{esc(pr.state.lower())}</span>'
            )
    if links:
        detail.append(f"<p>{' · '.join(links)}</p>")
    attr_s = " ".join(f'{k}="{esc(v)}"' for k, v in attrs.items())
    cx_chip = f'<span class="cx">{esc(cx)}</span>' if judgement else ""
    return (
        f'<details class="row" {attr_s}>'
        f'<summary><span class="num">{esc(label)}</span>'
        f'<span class="title">{issue_title(issue.title)}</span>'
        f'<span class="tags">{"".join(tags)}</span>{cx_chip}'
        f'<span class="pill stage-{stage}">{stage}</span></summary>'
        f'<div class="detail">{"".join(detail)}</div></details>'
    )


def _section(
    tier: str, sev: str, title: str, desc: str, rows: list[str], keys: Sequence[str]
) -> str:
    """One backlog tier as a nested closed fold (spec 2026-10-05-triage-pages-goal R2); *keys*
    are its issues'."""
    extra = " unranked" if tier == "unranked" else ""
    body = (
        f'<div class="rows">{"".join(rows)}</div>'
        if rows
        else '<p class="empty">No issues in this tier.</p>'
    )
    inner = (
        f'<section class="tier {sev}{extra}" data-tier="{esc(tier)}">'
        f'<p class="tier-desc">{desc}</p>{body}</section>'
    )
    return fold(f"backlog-tier-{tier}", title, len(rows), inner, items=keys)


def _pr_row(
    pr: PullRequest,
    judgement: Judgement | None,
    order: int,
    collected_at: str,
    linker: Linker | None = None,
) -> str:
    """Render an open PR with the forge's status, never an inferred status."""
    checks = pr.checks or {}
    if checks.get("fail", 0):
        ci_class, ci_symbol, ci_label = "fail", "✗", "fail"
    elif checks.get("pending", 0):
        ci_class, ci_symbol, ci_label = "pending", "●", "pending"
    else:
        ci_class, ci_symbol, ci_label = "pass", "✓", "pass"
    merge = pr.merge_state or "UNKNOWN"
    conflict = conflicting(pr.mergeable, merge)  # BLOCKED is branch protection (gh#1197)
    delivery = judgement.delivery if judgement and judgement.delivery else "unranked"
    delivery_note = judgement.delivery_note if judgement else ""
    anchor = pr.anchor_path or pr.anchor_body or pr.anchor_reason or pr.anchor
    url = _safe_url(pr.url)
    attrs = {
        "data-key": issue_key(pr.repo, pr.number),
        "data-num": str(pr.number),
        "data-order": str(order),
        "data-search": f"{pr.repo} {pr.number} {pr.title}".lower(),
        "data-redci": "1" if ci_class == "fail" else "0",
        "data-conflicts": "1" if conflict else "0",
        "data-cxrank": "0",
        "data-filed": "",
        "data-stage": "pr-ready",
        "data-cx": "-",
    }
    attr_s = " ".join(f'{k}="{esc(v)}"' for k, v in attrs.items())
    link = (
        f'<a href="{url}" rel="noopener noreferrer">PR #{pr.number}</a>'
        if url
        else f"PR #{pr.number}"
    )
    detail = [f'<p class="anchor"><strong>Anchor:</strong> {esc(anchor)}</p>']
    if delivery_note:
        detail.append(f"<p>{inline(delivery_note, linker)}</p>")
    return (
        f'<details class="row" {attr_s}>'
        f'<summary><span class="num">{esc(issue_key(pr.repo, pr.number))}</span>'
        f'<span class="title">{issue_title(pr.title)}</span><span class="pr-meta">'
        f'<span class="badge {ci_class}">{ci_symbol} CI {ci_label}</span>'
        f'<span class="badge merge">merge: {esc(merge)}</span>'
        f'<span class="badge">delivery: {esc(delivery)}</span>'
        f'<span class="tag mono">collected {esc(collected_at)}</span>'
        f'</span></summary><div class="detail">{"".join(detail)}<p>{link}</p></div></details>'
    )


def _prs_section(
    prs: list[PullRequest],
    judgements: Judgements,
    start: int,
    collected_at: str,
    linker: Linker | None = None,
) -> str:
    rows = []
    for offset, pr in enumerate(prs):
        key = issue_key(pr.repo, pr.number)
        rows.append(_pr_row(pr, judgements.issues.get(key), start + offset, collected_at, linker))
    body = "".join(rows) if rows else '<p class="empty">No open pull requests.</p>'
    inner = (
        '<section class="prs"><p class="tier-desc">Open pull requests, with their '
        f'implementation anchor and delivery verdict.</p><div class="rows">{body}</div></section>'
    )
    return fold(
        "prs", "PRs", len(prs), inner, heading="h2", items=[f"{p.repo}#{p.number}" for p in prs]
    )


def _masthead(
    facts: Facts, judgements: Judgements, result: CheckResult, notes: Sequence[Note | str]
) -> tuple[list[tuple[str, int]], list[Note | str]]:
    """The counts and the notes both Overview and Issues show in the masthead: the facts' own
    warnings and the judgements fr could not place, then *notes*."""
    open_n = sum(1 for i in facts.issues if i.state == "open")
    in_flight = sum(1 for i in facts.issues if i.stage in IN_FLIGHT)
    counts = [
        ("open", open_n),
        ("unranked", len(result.unranked)),
        ("in flight", in_flight),
        ("settled", len(result.settled) + len(result.settled_prs)),
        (noun(len(facts.collected), "repo"), len(facts.collected)),
    ]
    lines = [_capitalise(w.describe(w.target)) + "." for w in facts.warnings]
    lines += [f"Unreachable judgement {u.key}: {u.reason}" for u in result.unreachable]
    lines += [
        f"Orphaned judgement {k}: it names no repo this collect read (a typo or a renamed repo)."
        for k in result.orphaned
    ]
    return counts, [*lines, *notes]


def epic_order_warning(warnings: Sequence[UnmetNeed]) -> str:
    if not warnings:
        return ""
    unjudged = (
        "has a prerequisite in another chart that cannot be judged from the index "
        "(the chart is not published, the child has no issue yet, "
        "or its issue's state cannot be read)"
    )
    items = "".join(
        f"<li>{esc(str(w.member))} "
        + " and ".join(
            ([f"needs {esc(', '.join(map(str, w.needs)))} still open"] if w.needs else [])
            + ([unjudged] if w.unjudged else [])
        )
        + "</li>"
        for w in warnings
    )
    return (
        f'<div class="epic-order-warning"><strong>Epic order warning</strong><ul>{items}</ul></div>'
    )


def _batch_card(
    batch: Batch,
    facts: Facts,
    linker: Linker | None = None,
    warnings: Sequence[UnmetNeed] = (),
) -> str:
    """A closed `details` the board's links open (R5); `data-stage` is what the stage
    filter toggles."""
    stage = derive_batch_stage(batch, facts)
    event = last_dispatch(batch)
    pr = find_batch_pr(batch, facts)
    lines = [f'<p class="mono">{_keys(batch.ids, linker)}</p>']
    if batch.rationale:
        lines.append(f"<p>{inline(batch.rationale, linker)}</p>")
    if event and event.reserved_version:
        lines.append(
            f'<p>reserved version <span class="mono">{esc(event.reserved_version)}</span></p>'
        )
    if event:
        lines.append(f'<p>branch <span class="mono">{esc(event.branch)}</span></p>')
    if pr is not None:
        url = _safe_url(pr.url)
        link = (
            f'<a href="{url}" rel="noopener noreferrer">PR #{pr.number}</a>'
            if url
            else f"PR #{pr.number}"
        )
        lines.append(f'<p>{link} <span class="mono">{esc(pr.state.lower())}</span></p>')
    return (
        f'<details class="batch" data-batch="{esc(batch.id)}" id="batch-{esc(batch.id)}" '
        f'data-stage="{stage}"><summary><span class="mono">{esc(batch.id)}</span> '
        f'{esc(batch.title)} <span class="pill bstage-{stage}">{stage}</span></summary>'
        f'{epic_order_warning(warnings)}<div class="detail">{"".join(lines)}</div></details>'
    )


def _merge_step(step: MergeStep) -> str:
    parts = [f"batch <code>{esc(step.batch.id)}</code>", f"PR #{step.pr.number}"]
    if step.reserved_version:
        parts.append(f'<span class="mono">{esc(step.reserved_version)}</span>')
    if step.shared:
        shared = ", ".join(f"<code>{esc(f)}</code>" for f in step.shared)
        parts.append(f"shares {shared} with a later step")
    return f'<li data-batch="{esc(step.batch.id)}">{" · ".join(parts)}</li>'


def _stage_filter(judgements: Judgements, facts: Facts) -> str:
    """One checkbox per derived batch stage present, all on. Rendered `hidden`:
    `STAGE_FILTER_SCRIPT` shows it, so without JavaScript there is no control that does nothing."""
    present = {derive_batch_stage(b, facts) for b in judgements.batches}
    boxes = "".join(
        f'<label><input type="checkbox" data-stage-filter value="{s}" checked> {s}</label>'
        for s in BATCH_STAGES
        if s in present
    )
    return f'<fieldset class="stage-filter" hidden><legend>Show stages</legend>{boxes}</fieldset>'


def _batches(
    judgements: Judgements, facts: Facts, *, board: bool = False, linker: Linker | None = None
) -> str:
    """All batches (spec 2026-09-25-triage-batches §3.G, 2026-12-batch-triage-shell R15): the
    cards, the stage filter and the planned merge order in a closed fold; empty with no
    batches."""
    if not judgements.batches:
        return ""
    warnings = EpicRelationships(facts).batch_warnings(judgements.batches)
    cards = "".join(
        _batch_card(b, facts, linker, warnings.get(b.id, ())) for b in judgements.batches
    )
    cards += '<p class="filter-empty" hidden>No batches match the selected stages.</p>'
    steps = planned_merge_order(judgements.batches, facts, judgements.issues)
    order = (
        '<div class="merge-plan"><p class="tier-desc">Planned merge order of the open batch '
        "PRs, with the files each shares with a later step (a conflict forecast). The "
        "merge queue lands entries in the order they became ready; this order only breaks "
        "ties between entries ready together.</p>"
        f'<ol class="merge-order">{"".join(_merge_step(s) for s in steps)}</ol></div>'
        if steps
        else ""
    )
    link = (
        f'<p class="tier-desc"><a href="{page("batches").file}">Open the Batches page</a> '
        "(<code>fr triage batches</code>): the same batches as a Kanban, with session status.</p>"
        if board
        else ""
    )
    inner = (
        '<section class="batches"><p class="tier-desc">Groups of judged issues delivered as '
        f"one run. Members also appear in their tiers, with a batch chip.</p>{link}"
        f"{_stage_filter(judgements, facts)}{cards}{order}</section>"
    )
    return fold(
        "batches", "All batches", len(judgements.batches), inner, heading="h2",
        items=[f"{b.id} {derive_batch_stage(b, facts)}" for b in judgements.batches],
    )  # fmt: skip


def _patterns(judgements: Judgements, linker: Linker | None = None) -> str:
    if not judgements.patterns:
        return ""
    items = "".join(
        f"<article><h3>{esc(p.title)}</h3>"
        f'<p class="mono">{_keys(p.ids, linker)}</p><p>{inline(p.body, linker)}</p></article>'
        for p in judgements.patterns
    )
    return fold(
        "patterns",
        "Patterns",
        len(judgements.patterns),
        f'<section class="patterns">{items}</section>',
        heading="h2",
        items=[p.title for p in judgements.patterns],
    )


# ------------------------------------------------------- the decision views (R17-R20)


def _href(href: str | None) -> str | None:
    """A link target fit for an href: an https URL, or an anchor on this page."""
    if href is None:
        return None
    return esc(href) if href.startswith("#batch-") else _safe_url(href)


def _link(text: str, href: str | None) -> str:
    target = _href(href)
    if target is None:
        return esc(text)
    return f'<a href="{target}" rel="noopener noreferrer">{esc(text)}</a>'


CHANGE_LABELS = {
    "merged-or-closed": "Merged or closed",
    "filed": "Filed",
    "batch-stage": "Batch stage",
    "acceptance": "Acceptance row",
    "figure": "Figure",
}


def _since_table(since: SnapshotDiff | None) -> str:
    """Since last report: one row per transition (R3); a batch row links to its card."""
    if since is None:
        body = (
            '<p class="quiet">No earlier snapshot: this is the first report, so there is '
            "nothing to compare with yet.</p>"
        )
    elif not since.transitions:
        body = '<p class="quiet">Nothing changed since the last report.</p>'
    else:
        rows = []
        for t in since.transitions:
            item = (
                f'<a href="#batch-{esc(t.batch)}">{esc(t.item)}</a>'
                if t.batch is not None
                else esc(t.item)
            )
            rows.append(
                f'<tr data-change="{esc(t.change)}"><td>{esc(CHANGE_LABELS[t.change])}</td>'
                f"<td>{item}</td><td>{esc(t.before)}</td><td>{esc(t.after)}</td></tr>"
            )
        cols = "".join(f"<th>{c}</th>" for c in ("Change", "Item", "Before", "After"))
        body = (
            '<div class="tablewrap"><table class="grid narrow"><thead><tr>'
            f"{cols}</tr></thead><tbody>{''.join(rows)}</tbody></table></div>"
        )
    if since is not None and since.acceptance_note:
        body += f'<p class="quiet">{esc(since.acceptance_note)}</p>'
    transitions = since.transitions if since is not None else ()
    return fold(
        "since-last-report", "Since last report", len(transitions) or None,
        f'<div class="decide">{body}</div>', heading="h2",
        items=[f"{t.change} {t.item} {t.before} {t.after}" for t in transitions],
    )  # fmt: skip


NEEDS_SHOWN = 5
"""Rows each Needs you now group shows before its "Show all" (spec 2026-12-batch-triage-shell
R12)."""


def _label_slug(label: str) -> str:
    """A need label as the tail of its "Show all" id: `Needs you · Tester` is
    `needs-you-tester`."""
    return re.sub(r"[^a-z0-9]+", "-", label.lower()).strip("-")


def _needs_section(rows: Sequence[Need]) -> str:
    """Needs you now (R12): one group per label a row shows (two kinds that share a label are
    one group), in the order of each group's first row; each shows its label, its count and
    its first `NEEDS_SHOWN` rows, the rest behind "Show all"."""

    def section(body: str, count: int | None) -> str:
        return fold(
            "needs-you-now", "Needs you now", count, f'<div class="decide">{body}</div>',
            open_=True, heading="h2", items=[f"{r.kind} {r.ref}" for r in rows],
        )  # fmt: skip

    if not rows:
        return section('<p class="quiet">Nothing needs you now.</p>', None)
    groups: dict[str, list[str]] = {}
    for r in rows:
        groups.setdefault(NEED_LABELS[r.kind], []).append(
            f'<li class="need" data-need="{esc(r.kind)}" data-ref="{esc(r.ref)}">'
            f'<span class="text">{_link(r.text, r.href)}</span></li>'
        )
    body = "".join(
        f'<div class="need-group" data-label="{esc(label)}"><h3>{esc(label)} '
        f'<span class="count">{len(group)}</span></h3>'
        f"{show_all(group, NEEDS_SHOWN, f'needs-all-{_label_slug(label)}')}</div>"
        for label, group in groups.items()
    )
    return section(body, len(rows))


def _next_section(
    facts: Facts, judgements: Judgements, linker: Linker | None = None, now: Moment | None = None,
    limits: Record | None = None, reads: BoardReads | None = None,
) -> str:  # fmt: skip
    rows = next_up(facts, judgements, limits=limits, now=now, reads=reads)

    def section(body: str, count: int | None) -> str:
        return fold(
            "next-up", "Next up", count, f'<div class="decide">{body}</div>',
            open_=True, heading="h2", items=[f"{r.kind} {r.ref}" for r in rows],
        )  # fmt: skip

    if not rows:
        return section('<p class="quiet">Nothing is waiting to start.</p>', None)
    items = []
    for r in rows:
        tier = f"tier {r.tier}" if r.tier is not None else "no tier"
        deps = (
            "after " + ", ".join(f'<a href="{batch_href(d)}">{esc(d)}</a>' for d in r.deps)
            if r.deps
            else "no dependencies"
        )
        mark = '<span class="pill bstage-proposed">held</span> ' if r.waiting else ""
        name = esc(r.ref if r.kind == "batch" else r.title)
        if r.kind == "batch":
            name = f'<a href="{batch_href(r.ref)}">{name}</a>'
        wave = (
            f'<span class="tag wave"><a href="{wave_href(r.wave, False)}">'
            f"wave {esc(r.wave)}</a></span>"
            if r.wave is not None
            else ""
        )
        items.append(
            f'<li class="next" data-next="{esc(r.kind)}" data-ref="{esc(r.ref)}" '
            f'data-waiting="{"1" if r.waiting else "0"}">{mark}'
            f"<strong>{name}</strong> {wave}"
            f'<span class="tag">{tier}</span><span class="tag">size {esc(r.size)}</span>'
            f'<span class="tag">{deps}</span>{_sev_pill(r.severity)}'
            f'<span class="why">{inline(r.reason, linker)}</span></li>'
        )
    return section(show_all(items, NEXT_UP_SHOWN, "next-up-all"), len(rows))


KINDS = ("defect", "feature", "parked", "unkinded")
"""The issue kinds, in the order the kind toolbar lists them; `unkinded` is no kind."""


def _kinds_of(ids: Sequence[str], judgements: Judgements) -> str:
    """The space-separated kinds of a batch's issues, in `KINDS` order (R13)."""
    found = {
        (
            j.kind
            if (j := judgements.issues.get(k)) is not None and j.kind is not None
            else "unkinded"
        )
        for k in ids
    }
    return " ".join(k for k in KINDS if k in found) or "unkinded"


def _pr_cell(pr: PullRequest | None) -> str:
    """A batch's PR for History's table (R16): its link, title and merge date, or a dash."""
    if pr is None:
        return DASH
    url = _safe_url(pr.url)
    ref = f"#{pr.number}"
    link = f'<a href="{url}" rel="noopener noreferrer">{ref}</a>' if url else ref
    when_ = stamp_text(pr.merged_at) if pr.merged_at else pr.state.lower()
    return f'{link} {issue_title(pr.title)} <span class="quiet">{esc(when_)}</span>'


def wave_table(
    batches: Sequence[Batch],
    facts: Facts,
    judgements: Judgements,
    href_prefix: str = "",
    *,
    linker: Linker | None = None,
    prs: Mapping[str, PullRequest | None] | None = None,
) -> str:
    """One wave's table; *href_prefix* is put before each batch link's `#batch-<id>`, so the
    history page (another file) links to the board's cards. Each row carries `data-kinds`
    for the kind filter (R13). *prs*, when given, adds a PR column: each batch's PR by
    batch id, None for none (R16)."""
    cols = ["Batch", "Tier", "Skill", "Issues", "Why", "Size", "Depends on", "Stage"]
    if prs is not None:
        cols.append("PR")
    rows = []
    for b in batches:
        stage = derive_batch_stage(b, facts)
        tier = batch_tier(b.ids, judgements.issues)
        cells = [
            ("", f'<a href="{esc(href_prefix)}#batch-{esc(b.id)}">{esc(b.id)}</a>'),
            (' class="n"', f"{DASH if tier is None else tier}"),
            ("", esc(b.skill)),
            (' class="mono"', _keys(b.ids, linker)),
            ("", inline(b.rationale, linker)),
            ("", esc(size_of(b.ids, judgements.issues))),
            (
                "",
                ", ".join(f'<a href="{batch_href(d)}">{esc(d)}</a>' for d in b.after) or "-",
            ),
            ("", f'<span class="pill bstage-{stage}">{stage}</span>'),
        ]
        if prs is not None:
            cells.append(("", _pr_cell(prs.get(b.id))))
        # data-label names the column on each cell, for the stacked phone layout (gh#1001)
        tds = "".join(
            f'<td{attrs} data-label="{label}">{body}</td>'
            for label, (attrs, body) in zip(cols, cells, strict=True)
        )
        rows.append(
            f'<tr data-batch="{esc(b.id)}" data-kinds="{_kinds_of(b.ids, judgements)}">{tds}</tr>'
        )
    head = "".join(f"<th>{c}</th>" for c in cols)
    return (
        f'<div class="tablewrap"><table class="grid stack"><thead><tr>{head}</tr></thead>'
        f"<tbody>{''.join(rows)}</tbody></table></div>"
    )


def _features_table(judgements: Judgements, facts: Facts, linker: Linker | None = None) -> str:
    if not judgements.features:
        return ""
    open_keys = {i.key for i in facts.issues if i.state == "open"}
    relationships = EpicRelationships(facts)
    rows = []
    for f in sorted(judgements.features, key=lambda f: (f.rank, f.title)):
        members = relationships.members(f)
        keys = _keys(members.keys, linker) if members is not None else ""
        state = "epic not collected"
        if members is not None:
            opened, unknown = members.counts(open_keys)
            state = f"{opened} open"
            if unknown:
                state += f", {unknown} unknown"
            if members.awaiting_design:
                state = "awaiting design"
        rows.append(
            f'<tr data-feature="{esc(f.title)}"><td>{f.rank}</td><td>{esc(f.title)}</td>'
            f'<td class="mono">{keys}</td><td>{inline(f.why, linker)}</td>'
            f"<td>{inline(f.start, linker)}</td><td>{state}</td></tr>"
        )
    head = "".join(f"<th>{c}</th>" for c in ("Rank", "Feature", "Issues", "Why", "Start", "State"))
    table = (
        f'<div class="tablewrap"><table class="grid"><thead><tr>'
        f"{head}</tr></thead><tbody>{''.join(rows)}</tbody></table></div>"
    )
    return fold(
        "ranked-features", "Ranked features", len(judgements.features), table, heading="h2",
        items=[f.title for f in judgements.features],
    )  # fmt: skip


def _parked(facts: Facts, judgements: Judgements) -> str:
    """Issues parked by kind, plus open duplicates, which leave the tier sections (R11).
    An awaiting-live one shows in its own group only (spec §F, R18)."""
    parked = [
        i for i in facts.issues
        if i.state == "open"
        and not is_set_apart(i, facts)
        and (j := judgements.issues.get(i.key))
        and (j.kind == "parked" or j.duplicate_of)
    ]  # fmt: skip
    if not parked:
        return ""
    by_key = {i.key: i for i in facts.issues}
    lis: list[str] = []
    for i in parked:
        dup = judgements.issues[i.key].duplicate_of
        note = ""
        if dup:
            original = by_key.get(dup)
            ref = _link(dup, original.url) if original else esc(dup)
            note = f" <em>duplicate of {ref}</em>"
        lis.append(f"<li>{_link(i.key, i.url)} {issue_title(i.title)}{note}</li>")
    items = "".join(lis)
    return fold(
        "parked", "Parked", len(parked), f"<ul>{items}</ul>", heading="h2",
        items=[i.key for i in parked],
    )  # fmt: skip


WAVE_COUNTS = (
    ("merged", ("merged",)),
    ("merged with issues still open", ("partial",)),
    ("in flight", ("dispatched", "pr-open")),
    ("waiting", ("proposed",)),
    ("ended without merging", ("cancelled", "abandoned", "obsolete", "left-scope")),
)
"""What a wave's summary counts (spec 2026-12-batch-triage-shell R13): each derived batch
stage in exactly one group, so the counts add up to the wave's batches."""


@dataclass(frozen=True)
class _Waves:
    """What both wave sections draw from, computed once per render: the unfinished waves
    split (`split_unfinished_waves`), each batch's stage, and the batches that need you."""

    active: dict[str, list[Batch]]
    other: dict[str, list[Batch]]
    stages: dict[str, str]
    needing: frozenset[str]


def _waves(facts: Facts, judgements: Judgements, needs: Sequence[Need]) -> _Waves:
    """The waves of a render. A batch needs you when a row of *needs* names its id, its PR
    (`owner/repo#n`) or one of its issue keys; it counts once (R13)."""
    stages = batch_stages(facts, judgements)
    active, other = split_unfinished_waves(judgements, stages)
    refs = {r.ref.lower() for r in needs}
    needing = set()
    for b in judgements.batches:
        names = {b.id.lower(), *(k.lower() for k in b.ids)}
        if (pr := find_batch_pr(b, facts)) is not None:
            names.add(f"{pr.repo}#{pr.number}".lower())
        if names & refs:
            needing.add(b.id)
    return _Waves(active, other, stages, frozenset(needing))


def _wave_summary(batches: Sequence[Batch], w: _Waves) -> str:
    """`3 merged, 4 in flight, 9 waiting · 1 needs you`: a count of zero is left out."""
    parts = []
    for label, stages in WAVE_COUNTS:
        if n := sum(w.stages[b.id] in stages for b in batches):
            parts.append(f"{n} {label}")
    line = ", ".join(parts)
    if need := sum(b.id in w.needing for b in batches):
        line += f" · {need} {'needs' if need == 1 else 'need'} you"
    return line


def _wave_blocks(
    grouped: Mapping[str, Sequence[Batch]],
    w: _Waves,
    facts: Facts,
    judgements: Judgements,
    linker: Linker | None,
) -> str:
    """One block per wave, `wave-panel-<key>` (the id `wave_href` links), with its summary and
    its batch table; the kind filter's message stays hidden until every row is."""
    empty = '<p class="quiet kinds-empty" hidden>No batch of the selected kinds.</p>'
    return "".join(
        f'<div class="wave" id="wave-panel-{esc(key)}" data-wave="{esc(key)}">'
        f"<h3>{'No wave' if key == UNWAVED else f'Wave {esc(key)}'}</h3>"
        f'<p class="wave-sum">{_wave_summary(batches, w)}</p>'
        f"{wave_table(batches, facts, judgements, linker=linker)}{empty}</div>"
        for key, batches in grouped.items()
    )


def _wave_items(grouped: Mapping[str, Sequence[Batch]], w: _Waves) -> list[str]:
    return [f"{key} {b.id} {w.stages[b.id]}" for key, batches in grouped.items() for b in batches]


def _waves_section(
    facts: Facts, judgements: Judgements, w: _Waves, linker: Linker | None = None
) -> str:
    """Active waves (R13): each unfinished wave with a dispatched batch, highest first, under
    the kind toolbar, which stays when no wave is active."""
    counts = kind_counts(facts, judgements)
    # One toggle per kind (R13), all on; `KIND_FILTER_SCRIPT` hides the rows of no pressed
    # kind. `data-kind` stays the last attribute, the counts' own hook.
    chips = "".join(
        f'<button type="button" class="count" aria-pressed="true" data-kind="{k}">'
        f"<b>{n}</b> {k}</button>"
        for k, n in counts.items()
    )
    head = (
        '<div id="closing-order"><h3>Show batches by issue kind</h3>'
        '<p class="tier-desc">Each button shows or hides the batches with issues of its kind, '
        "in Active waves and Other unfinished waves. The numbers count open issues.</p>"
        f'<div class="counts" role="toolbar" aria-label="Show batches with issues of kind">'
        f"{chips}</div></div>"
    )

    def finished(keys: Sequence[str]) -> str:
        return ", ".join(f'<a href="{wave_href(k, True)}">Wave {esc(k)}</a>' for k in keys)

    done = finished_waves(judgements.batches, w.stages)
    if w.active:
        body = _wave_blocks(w.active, w, facts, judgements, linker)
    elif done and all(k == UNWAVED for k in w.other):
        body = (
            '<p class="quiet">No active wave: every wave is finished; see '
            f'<a href="{page("history").file}">the History page</a> '
            f"({finished(sorted(done, key=int))}).</p>"
        )
    elif any(b.wave is not None for b in judgements.batches):
        body = '<p class="quiet">No active wave: no unfinished wave has a dispatched batch.</p>'
    else:
        body = '<p class="quiet">No active wave: no batch carries a <code>wave</code> yet.</p>'
    if cancelled := sorted(cancelled_waves(judgements.batches, w.stages), key=int):
        # gh#1000: a wave of cancelled batches is finished and leaves the page; say so.
        verb = "was" if len(cancelled) == 1 else "were"
        body += (
            f'<p class="quiet">{finished(cancelled)} {verb} cancelled: every batch in it was '
            f'cancelled or abandoned, so it left the board; see <a href="{page("history").file}">'
            "the History page</a>.</p>"
        )
    return fold(
        "waves", "Active waves", len(w.active) or None,
        f'<div class="decide waves">{head}{body}</div>', open_=True, heading="h2",
        items=_wave_items(w.active, w),
    )  # fmt: skip


def _other_waves_section(
    facts: Facts, judgements: Judgements, w: _Waves, linker: Linker | None = None
) -> str:
    """Other unfinished waves (R14): each unfinished wave with no dispatched batch, highest
    first, then the batches with no wave; a closed fold."""
    body = (
        _wave_blocks(w.other, w, facts, judgements, linker)
        if w.other
        else '<p class="quiet">No other unfinished wave.</p>'
    )
    return fold(
        "other-waves", "Other unfinished waves", len(w.other) or None,
        f'<div class="decide waves">{body}</div>', heading="h2",
        items=_wave_items(w.other, w),
    )  # fmt: skip


def _slug(repo: str) -> str:
    return "".join(c if c.isalnum() else "-" for c in repo.lower())


def _moved(name: str, now: int, before: dict[str, int] | None) -> str:
    """`name now`, or `name was → now` when *before* knows a different figure."""
    was = None if before is None else before.get(name, 0)
    return f"{esc(name)} {was} → {now}" if was is not None and was != now else f"{esc(name)} {now}"


def _debt_repo(facts: Facts, repo: str, since: SnapshotDiff | None, show_note: list[bool]) -> str:
    digest = digest_for(facts, repo)
    ignored = "".join(
        f'<p class="quiet">untrusted digest ignored ({esc("#" + str(i.number))})</p>'
        for i in untrusted_for(facts, repo)
    )
    if digest is None:
        return fold(f"debt-{_slug(repo)}", repo, None, '<p class="quiet">no report</p>' + ignored)
    link = _link(f"#{digest.number}", _safe_url(digest.url))
    fig = issue_figures(digest)
    if fig is None:
        body = f'<p class="quiet">legacy digest — no figures ({link})</p>' + ignored
        return fold(f"debt-{_slug(repo)}", repo, None, body)
    before_all = since.debt_before if since is not None else None
    before = before_all.get(repo) if before_all else None
    acc_before = before["acceptance"] if before else None
    if (
        before is not None
        and "skipped" in before["acceptance"]
        and "skipped" not in fig["acceptance"]
    ):
        show_note[0] = True
    # Debt is the DEBT_STATUSES only; `walked` and `manual` are listed beside it, never
    # counted, and `ci` or `scheduled` rows are not debt at all.
    names = sorted((set(fig["acceptance"]) | set(acc_before or {})) & DEBT_STATUSES)
    parts = [_moved(n, fig["acceptance"].get(n, 0), acc_before) for n in names]
    if fig.get("local_debt"):  # local rows that are debt by their stamp (spec 2026-11-14 §B)
        parts.append(f"local debt {fig['local_debt']}")
    acc = ", ".join(parts) or "none"
    listed = (
        ", ".join(
            f"{n} {fig['acceptance'][n]}"
            for n in sorted(LISTED_STATUSES - DEBT_STATUSES)
            if n in fig["acceptance"]
        )
        or "none"
    )
    # `manual_open` is never counted in the total (its items count under Owed), so it is
    # listed beside the debt, not in it.
    manual = fig["plans"].get("manual_open")
    if manual is not None:
        sep = "" if listed == "none" else listed + ", "
        listed = f"{sep}manual phases open {manual} (counted under Owed)"
    plans_before = before["plans"] if before else None
    plans = (
        ", ".join(_moved(n, c, plans_before) for n, c in fig["plans"].items() if n != "manual_open")
        or "none"
    )
    if fig["acceptance_available"]:
        acc_li = f'<li>Acceptance debt: <span class="debt-acceptance">{acc}</span></li>'
    else:
        acc_li = '<li><span class="debt-acceptance">Acceptance: matrix unavailable</span></li>'
    owed = "not reported" if fig["owed"] is None else str(fig["owed"])
    if fig["owed"] is not None and before and before.get("owed") not in (None, fig["owed"]):
        owed = f"{before['owed']} → {fig['owed']}"
    when_ = f" · as of {esc(fig['generated_at'])}" if fig["generated_at"] else ""
    body = (
        '<ul class="debt-figures">'
        f"{acc_li}"
        f'<li>Listed, not debt: <span class="debt-listed">{esc(listed)}</span></li>'
        f'<li>Plan debt: <span class="debt-plans">{plans}</span></li>'
        f'<li>Owed: <span class="debt-owed">{esc(owed)}</span></li></ul>'
        f'<p class="quiet">{link}{when_}</p>{ignored}'
    )
    return fold(f"debt-{_slug(repo)}", repo, fig["total"], body)


def _debt_panel(facts: Facts, since: SnapshotDiff | None) -> str:
    """The Debt panel: one collapsed section per collected repo (debt-engine R15)."""
    if not facts.collected:
        return ""
    note = [False]
    parts = [_debt_repo(facts, repo, since, note) for repo in facts.collected]
    notes = ""
    if since is not None and since.debt_before is None:
        notes = (
            '<p class="quiet">The previous snapshot predates debt figures (schema 1), so there '
            "is no trend yet.</p>"
        )
    if note[0]:
        notes += (
            '<p class="quiet">The status split moved acceptance rows out of <code>skipped</code>: '
            "the first trend after it shows that one-time move.</p>"
        )
    return fold(
        "debt",
        "Debt",
        None,
        '<div class="decide">' + "".join(parts) + notes + "</div>",
        heading="h2",
    )


def _awaiting_live(
    issues: list[Issue],
    row: Callable[[Issue, Judgement | None, str], str],
    judgements: Judgements,
) -> str:
    """The awaiting-live issues as a closed group of their own, out of every tier."""
    if not issues:
        return ""
    inner = (
        '<section class="tier awaiting-live" data-tier="awaiting-live">'
        '<p class="tier-desc">Merged, and a post-merge acceptance row still awaits its live '
        "walk. Not ranked or proposed as work; the walk's close command frees each one.</p>"
        '<div class="rows">'
        + "".join(row(i, judgements.issues.get(i.key), "awaiting-live") for i in issues)
        + "</div></section>"
    )
    return fold(
        "awaiting-live", "Awaiting live", len(issues), inner, heading="h2",
        items=[i.key for i in issues],
    )  # fmt: skip


def _closed_in_progress(entries: Sequence[StaleInProgress]) -> str:
    """Closed issues still labelled `fr:in-progress` or `fr:claimed`, a collapsed group of their own
    (board-truth R2): absent when there are none."""
    if not entries:
        return ""
    items = "".join(
        f"<li>{_link(e.title, e.url) if e.title else _link(e.key, e.url) + ' ' + TITLE_WITHHELD} "
        f'<span class="mono">{esc(e.key)}</span> · '
        f"<strong>{esc(e.state)}</strong>"
        + (f" · closed {esc(e.closed_at)}" if e.closed_at else "")
        + "</li>"
        for e in entries
    )
    rule = re.sub(r"`([^`]+)`", r"<code>\1</code>", esc(CLEARING_RULE))
    inner = (
        '<p class="tier-desc">Closed, but the <code>fr:in-progress</code> or '
        f"<code>fr:claimed</code> label is still on: {rule}. "
        "<strong>held</strong> ones belong to another scope.</p>"
        f"<ul>{items}</ul>"
    )
    return fold(
        "closed-in-progress", "Closed but in progress", len(entries), inner, heading="h2",
        items=[e.key for e in entries],
    )  # fmt: skip


@dataclass(frozen=True)
class _Sections:
    """Every generated section of Overview and Issues, as lazy builders over one shared
    load and one classification, plus that classification for the masthead."""

    result: CheckResult
    builders: dict[str, Callable[[], str]]


def _sections(
    facts: Facts,
    judgements: Judgements,
    since: SnapshotDiff | None,
    *,
    board: bool,
    session_notes: Mapping[str, str] | None,
    ci_none: Collection[str],
    stops: Mapping[str, MergeStop] | None,
    driver: DriverView = (None, None),
    sessions: Mapping[str, str] | None = None,
    final_envs: Mapping[str, Mapping[str, bool] | None] | None = None,
    gated: GatedInputs | None = None,
    reads: BoardReads | None = None,
    waits: Sequence[WaitRow] = (),
    limits: Record | None = None,
    rendered_at: Moment | None = None,
) -> _Sections:
    show_repo = facts.kind != "repo"
    linker = Linker.from_facts(facts)
    result = classify(facts, judgements)  # the one classification, shared below
    patterns_by_key: dict[str, list[str]] = {}
    for p in judgements.patterns:
        for key in p.ids:
            patterns_by_key.setdefault(key, []).append(esc(p.title))
    by_key = {i.key: i for i in facts.issues}
    batches_by_key: dict[str, list[str]] = {}
    for b in judgements.batches:
        if derive_batch_stage(b, facts) not in {"cancelled", "obsolete"}:
            for key in b.ids:
                batches_by_key.setdefault(key, []).append(b.id)
    order = 0

    commands = {d.key: d.command for d in result.duplicates}
    nested: dict[str, list[Nested]] = {}  # original key -> the duplicates shown in its row
    for key, j in judgements.issues.items():
        original = by_key.get(j.duplicate_of) if j.duplicate_of else None
        if key in by_key and original is not None and original.state == "open":
            nested.setdefault(original.key, []).append(Nested(by_key[key], commands.get(key, "")))

    def row(issue: Issue, judgement: Judgement | None, tier: str) -> str:
        nonlocal order
        order += 1
        return _row(
            issue,
            judgement=judgement,
            tier=tier,
            order=order,
            show_repo=show_repo,
            patterns=patterns_by_key.get(issue.key, []),
            batches=batches_by_key.get(issue.key, []),
            duplicates=nested.get(issue.key, []),
            linker=linker,
        )

    def backlog() -> str:
        keys = [i.key for i in result.unranked]
        folds = [
            _section(
                "unranked",
                "sev-u",
                UNRANKED_TITLE,
                UNRANKED_DESC,
                [row(i, None, "unranked") for i in result.unranked],
                keys,
            )
        ]
        for pos, tier in enumerate(sorted(judgements.tiers, key=lambda t: t.n)):
            tiered = [
                (key, j)
                for key, j in judgements.issues.items()
                if j.tier == tier.n
                and key in by_key
                and not j.duplicate_of
                and not is_set_apart(by_key[key], facts)
            ]
            rows = [row(by_key[key], j, str(tier.n)) for key, j in tiered]
            keys += [key for key, _ in tiered]
            sev = f"sev-{min(pos + 1, SEVERITIES)}"
            title = f"Tier {tier.n} · {tier.title}"
            desc = inline(tier.description, linker)
            folds.append(_section(str(tier.n), sev, title, desc, rows, [k for k, _ in tiered]))
        return fold(
            "backlog-by-tier", "Backlog by tier", len(keys), FILTER_BAR + "".join(folds),
            heading="h2", items=keys,
        )  # fmt: skip

    @cache
    def needs() -> list[Need]:
        """Needs you now's rows, computed once per render: its section and the waves'
        "needs you" counts both read them (R13)."""
        return needs_you(
            facts, judgements, session_notes, ci_none=ci_none, stops=stops,
            driver=driver[0], last_pass=driver[1], sessions=sessions, final_envs=final_envs,
            gated=gated, reads=reads, waits=waits, now=page_now(facts, rendered_at),
        )  # fmt: skip

    @cache
    def wave_groups() -> _Waves:
        return _waves(facts, judgements, needs())

    builders: dict[str, Callable[[], str]] = {
        "since": lambda: _since_table(since),
        "needs": lambda: _needs_section(needs()),
        "next-up": lambda: _next_section(
            facts, judgements, linker, page_now(facts, rendered_at), limits, reads
        ),
        "waves": lambda: _waves_section(facts, judgements, wave_groups(), linker),
        "other-waves": lambda: _other_waves_section(facts, judgements, wave_groups(), linker),
        "batches": lambda: _batches(judgements, facts, board=board, linker=linker),
        "possible-duplicates": lambda: _possible_duplicates(result.candidates, by_key),
        "backlog": backlog,
        "features": lambda: _features_table(judgements, facts, linker),
        "parked": lambda: _parked(facts, judgements),
        "awaiting-live": lambda: _awaiting_live(result.awaiting_live, row, judgements),
        "closed-in-progress": lambda: _closed_in_progress(result.closed_in_progress),
        "patterns": lambda: _patterns(judgements, linker),
        "debt": lambda: _debt_panel(facts, since),
        "prs": lambda: _prs_section(facts.prs, judgements, 1, facts.collected_at, linker),
    }
    return _Sections(result, builders)


def _page(
    key: str,
    facts: Facts,
    judgements: Judgements,
    sections: _Sections,
    resolved: Resolved,
    *,
    notes: Sequence[Note | str],
    present: Sequence[str],
    rendered_at: Moment | None,
    script: str,
) -> str:
    owned = OVERVIEW_GENERATED if key == "overview" else ISSUES_GENERATED
    body = [s for s in splice(resolved, {n: sections.builders[n] for n in owned}) if s]
    counts, lines = _masthead(facts, judgements, sections.result, [*notes, *moved_notes(resolved)])
    return page_shell(
        key,
        scope=facts.scope,
        present=present,
        sources=[
            Source("forge facts", facts.collected_at),
            Source("ranking", judgements.ranked_at),
            Source("rendered", rendered_at),
        ],
        command="fr triage overview",
        body="\n".join(body),
        counts=counts,
        notes=lines,
        banner=skew_banner(facts),
        css=CSS if key == "overview" else CSS + ISSUES_CSS,
        script=script,
        footer="<p>Stages are derived from the forge; re-run <code>fr triage collect</code> "
        "to refresh.</p>",
    )


def render_overview(
    facts: Facts,
    judgements: Judgements,
    since: SnapshotDiff | None = None,
    resolved: Resolved | None = None,
    *,
    board: bool = False,
    session_notes: Mapping[str, str] | None = None,
    ci_none: Collection[str] = (),
    present: Sequence[str] = ("overview",),
    stops: Mapping[str, MergeStop] | None = None,
    notes: Sequence[Note | str] = (),
    rendered_at: Moment | None = None,
    driver: DriverView = (None, None),
    sessions: Mapping[str, str] | None = None,
    final_envs: Mapping[str, Mapping[str, bool] | None] | None = None,
    gated: GatedInputs | None = None,
    reads: BoardReads | None = None,
    waits: Sequence[WaitRow] = (),
    limits: Record | None = None,
) -> str:
    """Overview, the decisions (triage-pages-ux R4, spec 2026-12-batch-triage-shell R11):
    same inputs, same bytes.

    *since* is the diff against the previous snapshot (`fr.triage.snapshot`); None means
    there is none, and the page says so. *resolved* is the page's manifest
    (`fragments.resolve_manifest` over `OVERVIEW_GENERATED` and `OVERVIEW_MOVED`): it orders
    the generated sections and places authored fragments among them; None is the default
    order, and a section it names that the Issues page owns is a page note. *board* links
    the Batches page (`fr triage batches`) from All batches; the caller says
    whether one exists. *session_notes* are blocked sessions' notes by item id
    (cloud-triage R15), listed under Needs you now. *stops* are the driver's recorded merge
    stops: a conflicting export PR's is listed too (merge-truth R12). *notes* are the
    command's own page notes (a fragment-directory fallback, R3). *rendered_at* is the
    moment the masthead states (R5). *driver* is the scope's `driver.yaml` and the lease's
    last pass (`driver_record.view_inputs`): a driver stopped on a refusal is listed first
    under Needs you now (batch-train-truth R8). *sessions* are the batch sessions' statuses
    by batch id, where they were read: an owed hand-back's Need names its session's.
    *gated* is the waiting list's window and vouch reader, read as the driver reads them
    (review t8 leftovers B1, A2), and *reads* the driver's live answers Needs you now judges
    by (`views.needs_you`, triage-board-fixes R1-R3). *waits* are the activity record's open
    waits for an answer, each a row of Needs you now (wait-alerts R8). *limits* is the last
    driver's record on this host: Next up plans with it (batch-worker-capacity R11).
    """
    sections = _sections(
        facts, judgements, since, board=board, session_notes=session_notes, ci_none=ci_none,
        stops=stops, driver=driver, sessions=sessions, final_envs=final_envs, gated=gated,
        reads=reads, waits=waits, limits=limits, rendered_at=rendered_at,
    )  # fmt: skip
    return _page(
        "overview", facts, judgements, sections,
        resolved or Resolved(order=[Entry(g) for g in OVERVIEW_GENERATED]),
        notes=notes, present=present, rendered_at=rendered_at,
        script=STAGE_FILTER_SCRIPT + KIND_FILTER_SCRIPT,
    )  # fmt: skip


def render_issues(
    facts: Facts,
    judgements: Judgements,
    since: SnapshotDiff | None = None,
    resolved: Resolved | None = None,
    *,
    present: Sequence[str] = ("issues",),
    notes: Sequence[str] = (),
    rendered_at: Moment | None = None,
) -> str:
    """The Issues page, the lists (triage-pages-ux R4): same inputs, same bytes. *since*
    feeds the Debt panel's moves; *resolved*, *present*, *notes* and *rendered_at* are as
    for `render_overview`, over `ISSUES_GENERATED` and `ISSUES_MOVED`."""
    sections = _sections(
        facts, judgements, since, board=False, session_notes=None, ci_none=(), stops=None,
        rendered_at=rendered_at,
    )  # fmt: skip
    return _page(
        "issues", facts, judgements, sections,
        resolved or Resolved(order=[Entry(g) for g in ISSUES_GENERATED]),
        notes=notes, present=present, rendered_at=rendered_at, script=SCRIPT,
    )  # fmt: skip

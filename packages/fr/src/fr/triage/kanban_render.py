"""The board page (spec 2026-10-05-triage-batch-board §D): one deterministic HTML file.

Follows `fr.triage.render`'s rules: CSS and JS are module constants, every
forge- or judgement-sourced string goes through `html.escape`, and none reaches
the `<script>` element (the refresh interval travels as a `data-refresh`
attribute on `<body>`). Cards are `<details>`, so expanding works with scripts
off. The renderer reads no clock: `rendered_at` is passed in.

The copied command is `shlex.join(["fr", "triage", "batch", "focus", id, *scope_args])`
(plus `--closeout`), each word shell-quoted before the whole is HTML-escaped.
"""

from __future__ import annotations

import shlex
from collections.abc import Mapping, Sequence
from datetime import datetime
from typing import TYPE_CHECKING, cast

from fr.triage.components import (
    CHROME_CSS,
    GUTTER_CSS,
    PAGE_CSS,
    PAGE_SCRIPT,
    SKEW_CSS,
    TOKENS_CSS,
    page_header,
    stamp_text,
    when,
)
from fr.triage.dwell import Ledger, TimeRow, WaveTime, card_dwell, format_duration, wave_time
from fr.triage.kanban import (
    COLUMN_TITLES,
    NEEDS_YOU_COLUMNS,
    Board,
    BoardStatus,
    Card,
    ColumnView,
    GatedCard,
    HeldIssue,
    Member,
    PrView,
    cutoff_hidden_waves,
)
from fr.triage.readiness import Readiness
from fr.triage.render import FONTS, _safe_url, esc, issue_title, noun
from fr.triage.waits import Role, Wait
from fr.triage.wave_report import WaveReport, span

if TYPE_CHECKING:
    from fr.triage.quota import Budget

STATUS_LABELS: dict[BoardStatus, str] = {
    "working": "working",
    "blocked": "blocked",
    "idle": "idle",
    "done": "done",
    "unknown": "unknown",
    "absent": "no session",
}

CSS = (
    TOKENS_CSS
    + """
* { box-sizing: border-box; }
body { margin: 0; background: var(--ground); color: var(--ink); font: 15px/1.45 var(--sans); }
main { padding: 20px; }
h1 { margin: 0 0 4px; font-size: 1.4rem; }
h2 { margin: 0 0 8px; font-size: .95rem; display: flex; justify-content: space-between; }
h4 { margin: 12px 0 4px; font-size: .78rem; text-transform: uppercase; letter-spacing: .04em;
  color: var(--muted); }
a { color: var(--accent); }
code, .mono { font-family: var(--mono); font-size: .85em; }
.meta, .hint, .notes { color: var(--muted); font-size: .85rem; }
.notes { margin: 8px 0; padding-left: 18px; }
.empty { margin: 32px 0; color: var(--muted); }
.board { display: grid; grid-template-columns: repeat(12, minmax(0, 1fr)); gap: 12px;
  align-items: start; margin-top: 16px; }
.col { background: color-mix(in srgb, var(--line) 35%, transparent); border-radius: 8px;
  padding: 10px; min-width: 0; }
.held { margin-top: 16px; background: color-mix(in srgb, var(--line) 35%, transparent);
  border-radius: 8px; padding: 10px; }
.activity { margin-top: 16px; background: color-mix(in srgb, var(--line) 35%, transparent);
  border-radius: 8px; padding: 10px; }
.activity h2 { display: block; }
.activity ol { margin: 0; padding: 0; list-style: none; }
.activity li { margin: 4px 0; font-family: var(--mono); font-size: .8rem;
  white-space: pre-wrap; overflow-wrap: anywhere; }
.held ul { margin: 0; padding-left: 18px; }
.held li { margin: 4px 0; overflow-wrap: anywhere; }
.count { color: var(--muted); font-weight: 400; }
.card { background: var(--surface); border: 1px solid var(--line); border-radius: 6px;
  margin: 0 0 8px; overflow-wrap: anywhere; }
.card.needs-you { border-color: var(--sev-1); box-shadow: inset 4px 0 0 var(--sev-1); }
.card > summary { cursor: pointer; padding: 8px 10px; list-style: none; display: block; }
.card > summary::-webkit-details-marker { display: none; }
.card > summary:focus-visible { outline: 2px solid var(--accent); outline-offset: 1px; }
.card .title { display: block; font-weight: 600; margin: 2px 0; }
.card .body { padding: 0 10px 10px; border-top: 1px solid var(--line); font-size: .88rem; }
.card ul, .card ol { margin: 0; padding-left: 18px; }
.card dl { margin: 0; display: grid; grid-template-columns: minmax(0, 1fr); gap: 0; }
.card dt { color: var(--muted); font-size: .74rem; margin-top: 4px; }
.card dd { margin: 0; overflow-wrap: break-word; }
.pill { display: inline-block; font-size: .72rem; border-radius: 999px; padding: 0 8px;
  border: 1px solid var(--line); color: var(--muted); white-space: nowrap; }
.status-working { color: var(--accent); border-color: var(--accent); }
.status-blocked { color: var(--sev-1); border-color: var(--sev-1); font-weight: 600; }
.status-done { color: var(--live); border-color: var(--live); }
.wait-you { color: var(--sev-1); border-color: var(--sev-1); font-weight: 600; }
.wait-agent, .wait-background { color: var(--accent); border-color: var(--accent); }
.wait-ci, .wait-queue, .wait-dependency { color: var(--muted); border-color: var(--line); }
.dwell { display: block; margin-top: 2px; font-size: .74rem; color: var(--muted); }
section.wave-time details { margin: 4px 0; }
section.wave-time summary { cursor: pointer; }
section.wave-time td.time { white-space: nowrap; }
section.wave-time th, section.wave-time td { padding: 4px 8px; text-align: left;
  vertical-align: top; }
section.wave-time td.longest { overflow-wrap: anywhere; }
.wave-scroll { overflow-x: auto; max-width: 100%; }
.wait-owners { display: block; font-size: .72rem; color: var(--muted); overflow-wrap: anywhere; }
.owners { margin: 2px 0 6px; font-size: .78rem; color: var(--muted); }
.owners span { display: block; overflow-wrap: anywhere; }
.stage-cancelled, .stage-abandoned, .stage-partial, .stage-left-scope {
  color: var(--sev-2); border-color: var(--sev-2); }
.flag { color: var(--sev-1); }
.hint { display: block; margin-top: 2px; }
.verdict { display: block; font-weight: 600; margin-bottom: 2px; }
.verdict.tone-ok { color: var(--accent); }
.verdict.tone-wait { color: var(--muted); }
.verdict.tone-move { color: var(--sev-2); }
.verdict.tone-bad { color: var(--sev-1); }
.readiness { margin-top: 8px; padding-top: 4px; }
.readiness p.meta { margin: 4px 0 0; }
.other-pr { margin: 4px 0; }
section.queue ul.others { margin: 4px 0 0; padding-left: 18px; }
.needs-you .hint { color: var(--sev-1); font-weight: 600; }
button.jump { font: inherit; font-size: .78rem; color: var(--accent); background: transparent;
  border: 1px solid var(--accent); border-radius: 4px; padding: 0 8px; cursor: pointer; }
code.cmd { display: block; margin: 4px 0; padding: 4px 6px; background: var(--ground);
  border: 1px solid var(--line); border-radius: 4px; white-space: pre-wrap;
  overflow-wrap: break-word; user-select: all; }
/* A column's header carries its toggle (R10). `.collapsed` is the column's own state: an empty
   column starts with it, a viewer can set or clear it on any column, and the script keeps it
   per scope. In the wide layout a collapsed column is a strip with its title turned on its side
   (gh#1417); in the narrow layouts it only hides its cards. */
.toolbar { display: flex; gap: 8px; margin-top: 16px; }
button.chip { font: inherit; font-size: .82rem; color: var(--muted); background: transparent;
  border: 1px solid var(--line); border-radius: 999px; padding: 2px 12px; cursor: pointer; }
button.chip[aria-pressed="true"] { color: var(--surface); background: var(--accent);
  border-color: var(--accent); }
button.chip:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
.card[hidden] { display: none; }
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
"""
    + CHROME_CSS
    + PAGE_CSS
    + GUTTER_CSS
    + SKEW_CSS
)

# One constant script: copy buttons, the reload timer, and the expanded cards and scroll
# position kept across a reload. Nothing from the facts reaches it; the interval is read
# from `<body data-refresh>`. Every storage access is guarded (it throws in private modes).
SCRIPT = """
(function () {
  var KEY = "fr-board:" + location.pathname;
  function read() {
    try { return JSON.parse(localStorage.getItem(KEY) || "{}") || {}; } catch (e) { return {}; }
  }
  function write(state) {
    try { localStorage.setItem(KEY, JSON.stringify(state)); } catch (e) { /* unavailable */ }
  }
  function cards() { return Array.prototype.slice.call(document.querySelectorAll("details.card")); }
  function save() {
    var open = cards().filter(function (c) { return c.open; }).map(function (c) { return c.id; });
    write({ open: open, y: window.scrollY });
  }
  var scope = document.body.dataset.scope || "";
  function colKey(col) { return "fr-triage:" + scope + ":col:" + col.dataset.column; }
  function remembered(col) {
    try { return localStorage.getItem(colKey(col)); } catch (e) { return null; }
  }
  function remember(col, collapsed) {
    try {
      localStorage.setItem(colKey(col), collapsed ? "1" : "0");
    } catch (e) { /* unavailable */ }
  }
  function setCollapsed(col, collapsed) {
    col.classList.toggle("collapsed", collapsed);
    var toggle = col.querySelector("button.coltoggle");
    if (toggle) { toggle.setAttribute("aria-expanded", collapsed ? "false" : "true"); }
  }
  Array.prototype.forEach.call(document.querySelectorAll("section.col"), function (col) {
    var was = remembered(col);
    if (was === "1" || was === "0") { setCollapsed(col, was === "1"); }
    var toggle = col.querySelector("button.coltoggle");
    if (toggle) {
      toggle.addEventListener("click", function () {
        var collapsed = !col.classList.contains("collapsed");
        setCollapsed(col, collapsed);
        remember(col, collapsed);
      });
    }
  });
  // The wave cutoff (R18). The server decides which cards the cutoff hides, from the render
  // time (`kanban.cutoff_hidden_waves`), and marks each with `data-cutoff-hidden`; this
  // script only applies the marker or clears it.
  var cutoff = document.getElementById("cutoff");
  var cutoffKey = "fr-triage:" + scope + ":cutoff";
  function cutoffWas() {
    try { return localStorage.getItem(cutoffKey); } catch (e) { return null; }
  }
  function cutoffRemember(on) {
    try { localStorage.setItem(cutoffKey, on ? "1" : "0"); } catch (e) { /* unavailable */ }
  }
  function applyCutoff() {
    var on = !cutoff || cutoff.getAttribute("aria-pressed") === "true";
    cards().forEach(function (c) { c.hidden = on && c.hasAttribute("data-cutoff-hidden"); });
    Array.prototype.forEach.call(document.querySelectorAll("details.wave-time-block"),
      function (b) { b.hidden = on && b.hasAttribute("data-cutoff-hidden"); });
    Array.prototype.forEach.call(document.querySelectorAll("section.col"), function (col) {
      var count = col.querySelector(".count");
      if (count) { count.textContent = String(col.querySelectorAll(".card:not([hidden])").length); }
    });
    if (cutoff) { cutoff.textContent = on ? "last 30 days" : "all waves"; }
  }
  if (cutoff) {
    var chosen = cutoffWas();
    if (chosen === "1" || chosen === "0") {
      cutoff.setAttribute("aria-pressed", chosen === "1" ? "true" : "false");
    }
    cutoff.addEventListener("click", function () {
      var on = cutoff.getAttribute("aria-pressed") !== "true";
      cutoff.setAttribute("aria-pressed", on ? "true" : "false");
      cutoffRemember(on);
      applyCutoff();
    });
    applyCutoff();
  }
  var saved = read();
  (saved.open || []).forEach(function (id) {
    var card = document.getElementById(id);
    if (card && card.tagName === "DETAILS") { card.open = true; }
  });
  if (typeof saved.y === "number") { window.scrollTo(0, saved.y); }
  document.addEventListener("toggle", save, true);
  window.addEventListener("scroll", function () {
    if (!window.__frBoardTimer) {
      window.__frBoardTimer = setTimeout(function () { window.__frBoardTimer = 0; save(); }, 150);
    }
  });
  function select(code) {
    var range = document.createRange();
    range.selectNodeContents(code);
    var sel = window.getSelection();
    sel.removeAllRanges();
    sel.addRange(range);
  }
  function manual(button) {
    var code = document.getElementById(button.getAttribute("data-target"));
    var card = button.closest("details");
    if (card) { card.open = true; }
    if (code) { select(code); }
  }
  function confirmed(button) {
    var was = button.getAttribute("data-label") || button.textContent;
    button.setAttribute("data-label", was);
    button.textContent = "copied";
    setTimeout(function () { button.textContent = was; }, 1500);
  }
  Array.prototype.forEach.call(document.querySelectorAll("button.jump"), function (button) {
    button.addEventListener("click", function (e) {
      e.preventDefault();
      e.stopPropagation();
      var command = button.getAttribute("data-command") || "";
      try {
        navigator.clipboard.writeText(command).then(
          function () { confirmed(button); },
          function () { manual(button); }
        );
      } catch (err) { manual(button); }
    });
  });
  var seconds = parseInt(document.body.dataset.refresh, 10);
  if (seconds > 0) {
    setTimeout(function () {
      try { save(); } catch (e) { /* reload anyway */ }
      location.reload();
    }, seconds * 1000);
  }
})();
"""


_when = when


def _stamp(text: str) -> str:
    """A forge timestamp as `_when` spells it; the escaped text itself when unreadable."""
    return esc(stamp_text(text))


def _link(text: str, url: str | None) -> str:
    safe = _safe_url(url) if url else None
    if safe is None:
        return esc(text)
    return f'<a href="{safe}" rel="noopener noreferrer">{esc(text)}</a>'


def _command(batch_id: str, scope_args: Sequence[str], *, closeout: bool) -> str:
    words = ["fr", "triage", "batch", "focus", batch_id, *scope_args]
    if closeout:
        words.append("--closeout")
    return shlex.join(words)


def _jump(batch_id: str, scope_args: Sequence[str], *, closeout: bool) -> str:
    target = f"cmd-{batch_id}{'-closeout' if closeout else ''}"
    command = _command(batch_id, scope_args, closeout=closeout)
    return (
        f'<button type="button" class="jump" data-command="{esc(command)}" '
        f'data-target="{esc(target)}">jump</button>'
    )


def _code(batch_id: str, scope_args: Sequence[str], *, closeout: bool) -> str:
    target = f"cmd-{batch_id}{'-closeout' if closeout else ''}"
    command = _command(batch_id, scope_args, closeout=closeout)
    return f'<code class="cmd" id="{esc(target)}">{esc(command)}</code>'


def _status(status: BoardStatus) -> str:
    return f'<span class="pill status-{status}">{STATUS_LABELS[status]}</span>'


def _member(member: Member) -> str:
    return (
        f'<li>{_link(member.title, member.url)} <span class="pill">{esc(member.stage)}</span></li>'
    )


def _checks(checks: dict[str, int] | None) -> str:
    if not checks:
        return "no checks"
    order = {"pass": 0, "fail": 1, "pending": 2}
    ranked = sorted(checks.items(), key=lambda kv: (order.get(kv[0], 3), kv[0]))
    return " · ".join(f"{n} {esc(name)}" for name, n in ranked)


_BAD = frozenset(
    {"ci-red", "conflicting", "approval-voided", "refused", "other-base", "queue-held"}
)
_MOVE = frozenset({"ready-for-approval", "gate-held"})
_OK = frozenset({"merges-next", "queued-behind"})


def _tone(r: Readiness) -> str:
    """The colour token class of a verdict: the queue merges it, it waits on the operator,
    something is wrong, or it only waits (R5)."""
    if r.kind in _OK:
        return "tone-ok"
    if r.kind in _BAD:
        return "tone-bad"
    return "tone-move" if r.kind in _MOVE else "tone-wait"


def _verdict(r: Readiness) -> str:
    return f'<span class="verdict {_tone(r)}">{esc(r.verdict)}</span>'


def _readiness(r: Readiness, collected_at: str = "") -> str:
    """R6: the facts the verdict came from; a non-batch entry's trust rule takes the place
    of Delivered (R8). *collected_at* is when the facts were read: where they may lag the
    driver's live reads (R4), the page says so."""
    f = r.facts
    rows = [
        ("Trust rule" if r.entry is not None else "Delivered", esc(f.delivered)),
        ("CI", esc(f.ci)),
        ("Merge", esc(f.merge)),
        ("Approval", esc(f.approval)),
        ("Whose move", esc(f.whose_move)),
        ("Next action", _link(f.next_action, f.link or None)),
    ]
    if f.command:
        rows.append(("Command", f'<code class="mono">{esc(f.command)}</code>'))
    lag = (
        f'<p class="meta">as of facts collected {_stamp(collected_at)}</p>' if collected_at else ""
    )
    return f'<div class="readiness">{_dl(rows)}{lag}</div>'


def _other_pr(r: Readiness, collected_at: str) -> str:
    key = r.entry.key if r.entry is not None else ""
    return (
        f'<li class="other-pr"><span class="mono">{esc(key)}</span>: {esc(r.verdict)}'
        f"{_readiness(r, collected_at)}</li>"
    )


def _pr(pr: PrView) -> str:
    word = "draft" if pr.draft else "ready"
    rows = [
        ("PR", f"{_link(f'#{pr.number}', pr.url)} {esc(pr.state.lower())}, {word}"),
        ("Checks", _checks(pr.checks)),
        ("Mergeable", esc(pr.mergeable or "—")),
        ("Review", esc(pr.review or "—")),
    ]
    return "<h4>Pull request</h4>" + _dl(rows)


def _dl(rows: Sequence[tuple[str, str]]) -> str:
    return "<dl>" + "".join(f"<dt>{k}</dt><dd>{v}</dd>" for k, v in rows) + "</dl>"


def _setting(value: str | None, is_default: bool) -> str:
    if value is None:
        return "—"
    return f"{esc(value)} (default)" if is_default else esc(value)


def _lifecycle(card: Card) -> str:
    after = ", ".join(f"{esc(d.batch_id)} ({esc(d.state)})" for d in card.after) or "—"
    flag = ' <span class="flag">blocked</span>' if card.blocked else ""
    rows = [
        ("Wave", esc(str(card.wave)) if card.wave is not None else "—"),
        ("After", after + flag),
        ("Branch", esc(card.branch) if card.branch else "—"),
        ("Reserved version", esc(card.reserved_version) if card.reserved_version else "—"),
        ("Runner", esc(card.runner) if card.runner else "—"),
        ("Harness", _setting(card.harness.value, card.harness.is_default)),
        ("Model", _setting(card.model.value, card.model.is_default)),
        ("Skill", esc(card.skill)),
        ("Rationale", esc(card.rationale) if card.rationale else "—"),
    ]
    return "<h4>Lifecycle</h4>" + _dl(rows)


def _timeline(card: Card) -> str:
    if not card.events:
        return '<h4>Timeline</h4><p class="meta">No events yet.</p>'
    items = "".join(
        f'<li><span class="mono">{esc(e.kind)}</span> {_when(e.at)}'
        f"{' · ' + esc(e.detail) if e.detail else ''}</li>"
        for e in card.events
    )
    return f"<h4>Timeline</h4><ol>{items}</ol>"


def _pill_class(card: Card) -> str:
    """`stage-<stage>`; the stage's own words are the pill's, bar `left-scope`'s longer ones,
    which also carry the stage pill class of the other pages."""
    if card.stage == "left-scope":
        return "stage-left-scope bstage-left-scope"
    return f"stage-{esc(card.pill or '')}"


def _body(card: Card, scope_args: Sequence[str], collected_at: str = "") -> str:
    bid = card.batch.id
    parts = []
    if card.readiness is not None:
        parts.append(_readiness(card.readiness, collected_at))
    parts.append("<h4>Issues</h4><ul>" + "".join(_member(m) for m in card.members) + "</ul>")
    closed = [m.key for m in card.members if m.stage == "closed"]
    if closed and card.column in ("proposed", "waiting"):
        parts.append(f'<p class="meta">already closed: {esc(", ".join(closed))}</p>')
    if card.others:
        items = "".join(_other_pr(r, collected_at) for r in card.others)
        parts.append(f"<h4>Related PRs</h4><ul>{items}</ul>")
    if card.pr is not None:
        parts.append(_pr(card.pr))
    if card.overlaps:
        parts.append(f'<p class="overlap">{esc(" ".join(card.overlaps))}</p>')
    parts.append(_lifecycle(card))
    parts.append(_timeline(card))
    if card.status is not None:
        session = f"<p>{_status(card.status)}"
        if card.show_jump:
            session += f" {_jump(bid, scope_args, closeout=False)}"
        session += "</p>"
        if card.show_jump:
            session += f"<p>{_code(bid, scope_args, closeout=False)}</p>"
        parts.append("<h4>Session</h4>" + session)
    if card.closeout_status is not None:
        closeout = f"<p>{_status(card.closeout_status)}"
        if card.show_closeout_jump:
            closeout += f" {_jump(bid, scope_args, closeout=True)}"
        closeout += "</p>"
        if card.show_closeout_jump:
            closeout += f"<p>{_code(bid, scope_args, closeout=True)}</p>"
        parts.append("<h4>Close-out session</h4>" + closeout)
    return f'<div class="body">{"".join(parts)}</div>'


def _logins(logins: Sequence[str]) -> str:
    return ", ".join(f"@{x}" for x in logins) if logins else "unassigned"


def _wait(wait: Wait, owners: Sequence[str] | None = None) -> str:
    """The pill that names who the card waits for (spec 2026-11-27-board-session-state R1,
    R4). *owners* is the lane's logins when the card sits in a Needs-you lane (None
    elsewhere, so a role outside a lane names no one); they ride on their own muted line
    under the short pill, `(unassigned)` when the lane has none, as the header does."""
    text = f"waits for {wait.party}"
    if wait.role is not None:
        text += f" · {wait.role}"
    pill = f'<span class="pill wait-{esc(wait.party)}">{esc(text)}</span>'
    if wait.role is not None and owners is not None:
        pill += f'<span class="wait-owners">({esc(_logins(owners))})</span>'
    return pill


def _owners(column: ColumnView) -> str:
    """A Needs-you column's owners under its title (R4): one line when every repo names the
    same, one per repo when they differ."""
    if column.key not in NEEDS_YOU_COLUMNS:
        return ""
    distinct = {tuple(v) for v in column.owners.values()}
    if len(distinct) <= 1:
        owner = next(iter(distinct), ())
        return f'<p class="owners"><span>owner: {esc(_logins(owner))}</span></p>'
    lines = "".join(
        f"<span>{esc(repo)}: {esc(_logins(logins))}</span>"
        for repo, logins in sorted(column.owners.items())
    )
    return f'<p class="owners">{lines}</p>'


def _card(
    card: Card,
    scope_args: Sequence[str],
    *,
    hidden: bool = False,
    collected_at: str = "",
    owners: Mapping[str, tuple[str, ...]] | None = None,
    dwell: str | None = None,
) -> str:
    bid = card.batch.id
    classes = "card needs-you" if card.needs_you else "card"
    count = len(card.members)
    meta = [f"{count} {noun(count, 'issue')}"]
    if card.wave is not None:
        meta.insert(0, f"wave {card.wave}")
    if card.claim_expiry is not None:
        word = "expired" if card.claim_expiry.expired else "expire"
        meta.append(f"claims {word} {_when(card.claim_expiry.at)}")
    pills = ""
    front_closeout = card.front == "closeout"
    front_status = card.closeout_status if front_closeout else card.status
    if front_status is not None:
        pills += " " + _status(front_status)
    if card.wait is not None:
        in_lane = card.column in NEEDS_YOU_COLUMNS
        pills += " " + _wait(
            card.wait, (owners or {}).get(card.repo or "", ()) if in_lane else None
        )
    if card.pill:
        pills += f' <span class="pill {_pill_class(card)}">{esc(card.pill)}</span>'
    if card.blocked:
        pills += ' <span class="pill flag">blocked</span>'
    show = card.show_closeout_jump if front_closeout else card.show_jump
    jump = " " + _jump(bid, scope_args, closeout=front_closeout) if show else ""
    lead = _verdict(card.readiness) if card.readiness is not None else ""
    dwell_line = "" if dwell is None else f'<span class="dwell">{esc(dwell)}</span>'
    summary = (
        f'<summary>{lead}<span class="mono">{esc(bid)}</span>'
        f'<span class="title">{esc(card.batch.title)}</span>'
        f'<span class="meta">{esc(" · ".join(meta))}</span>{pills}{jump}'
        f'<span class="hint">{esc(card.hint)}</span>{dwell_line}</summary>'
    )
    return (
        f'<details class="{classes}" id="card-{esc(bid)}" data-batch="{esc(bid)}" '
        f'data-wave="{"" if card.wave is None else card.wave}"'
        f"{' data-cutoff-hidden' if hidden else ''}>"
        f"{summary}{_body(card, scope_args, collected_at)}</details>"
    )


def _held_item(h: HeldIssue) -> str:
    flag = ' <span class="pill flag">expired</span>' if h.expired else ""
    hint = '<br><span class="meta">' + esc(h.line) + "</span>" if h.expired else ""
    return (
        f'<li>{_link(h.title, h.url)} <span class="mono">{esc(h.key)}</span> · held by '
        f'<span class="mono">{esc(h.holder)}</span> for batch '
        f'<span class="mono">{esc(h.batch)}</span> · expires '
        f'<time datetime="{esc(h.expires.isoformat())}">{_when(h.expires)}</time>{flag}{hint}</li>'
    )


def _held(held: Sequence[HeldIssue]) -> str:
    """The "Held elsewhere" group (R13): absent when no other scope holds an issue."""
    if not held:
        return ""
    items = "".join(_held_item(h) for h in held)
    return (
        f'<section class="held" data-held="{len(held)}">'
        f'<h2>Held elsewhere <span class="count">{len(held)}</span></h2>'
        f'<p class="meta">Claimed by other triage scopes; this scope leaves them alone.</p>'
        f"<ul>{items}</ul></section>"
    )


def report_table(report: WaveReport) -> str:
    """One queue report: its PRs with outcome, CI cycles, wall time and approvals, and the
    release the drain asked for. The Batches page and the History page print the same bytes."""
    which = "between waves" if report.wave is None else f"wave {report.wave}"
    rows = "".join(
        f'<tr><td class="mono">{esc(p.key)}</td><td>{esc(p.outcome)}</td>'
        f"<td>{p.cycles}</td><td>{esc(span(p.wall))}</td><td>{p.approvals}</td>"
        f"<td>{esc(p.detail)}</td></tr>"
        for p in report.prs
    )
    return (
        f'<div class="wave-report"><h3>{esc(report.repo)}, {which}</h3>'
        "<table><thead><tr><th>PR</th><th>outcome</th><th>CI cycles</th><th>wall time</th>"
        f"<th>approvals</th><th>detail</th></tr></thead><tbody>{rows}</tbody></table>"
        f'<p class="meta">Release: {esc(report.release or "none asked yet")}</p></div>'
    )


def newest_between_waves(reports: Sequence[WaveReport]) -> list[WaveReport]:
    """Per repo, the last `wave is None` report in record order, in the order those repos
    first appear."""
    last: dict[str, WaveReport] = {}
    for report in reports:
        if report.wave is None:
            last[report.repo] = report
    return list(last.values())


def older_between_waves(reports: Sequence[WaveReport]) -> list[WaveReport]:
    """The `wave is None` reports the Batches page drops (history-page-ux R1, R3): every one
    but each repo's newest, in record order. The History page folds these."""
    newest = {id(r) for r in newest_between_waves(reports)}
    return [r for r in reports if r.wave is None and id(r) not in newest]


def _unfinished_reports(board: Board) -> list[WaveReport]:
    """The reports the Batches page keeps (history-page-ux R1): none of a finished wave's,
    and per repo only the newest between-waves one, each at its place in record order."""
    keep = {id(r) for r in newest_between_waves(board.wave_reports)}
    return [
        r
        for r in board.wave_reports
        if (id(r) in keep if r.wave is None else str(r.wave) not in board.finished)
    ]


def _queue_section(board: Board) -> str:
    """The merge queue's line per repo (R25) and the report of each unfinished wave its queue
    ran (R28; history-page-ux R1)."""
    reports_kept = _unfinished_reports(board)
    if not board.queue_lines and not reports_kept and not board.others:
        return ""
    lines = "".join(f'<li class="queue-line mono">{esc(line)}</li>' for line in board.queue_lines)
    reports = "".join(report_table(r) for r in reports_kept)
    others = "".join(_other_pr(r, board.collected_at) for r in board.others)
    return (
        '<section class="queue"><h2>Merge queue</h2>'
        f"{'<ul>' + lines + '</ul>' if lines else ''}"
        f"{'<ul class=others>' + others + '</ul>' if others else ''}{reports}</section>"
    )


def _time(seconds: float, at_least: bool) -> str:
    return esc(("≥" if at_least else "") + format_duration(seconds))


def _time_row(label: str, row: TimeRow) -> str:
    """One table row; the longest batch's id and its time are separate elements, and the
    cell wraps anywhere, so a long id never widens the page (p2-r4)."""
    longest = (
        ""
        if row.longest is None
        else f'<span class="mono">{esc(row.longest)}</span> · '
        f"{_time(row.longest_seconds, row.longest_at_least)}"
    )
    return (
        f'<tr><td>{esc(label)}</td><td class="time">{_time(row.seconds, row.at_least)}</td>'
        f'<td class="longest">{longest}</td></tr>'
    )


def wave_block(w: WaveTime, hidden: bool) -> str:
    which = "no wave" if w.wave is None else f"wave {w.wave}"
    rows = "".join(_time_row(COLUMN_TITLES[r.key], r) for r in w.columns)  # type: ignore[index]
    rows += "".join(_time_row(f"waits for {r.key}", r) for r in w.parties)
    table = (
        '<div class="wave-scroll"><table class="grid narrow"><thead><tr><th></th><th>total</th>'
        f"<th>longest (batch)</th></tr></thead><tbody>{rows}</tbody></table></div>"
        if rows
        else '<p class="meta">No time measured outside Done.</p>'
    )
    count = len(w.batches)
    return (
        f'<details class="wave-time-block" data-wave="{"" if w.wave is None else w.wave}"'
        f"{' data-cutoff-hidden' if hidden else ''}>"
        f"<summary>{which} · {count} {noun(count, 'batch')}</summary>{table}</details>"
    )


def _wave_time_section(
    ledger: Ledger | None, board: Board, rendered_at: datetime, hidden_waves: frozenset[str]
) -> str:
    """The "Time per wave" section (board-session-state R7): one block per wave, the batches
    with no wave last; a wave the cutoff hides carries the same `data-cutoff-hidden`."""
    if ledger is None:
        return ""
    waves = [
        w
        for w in wave_time(
            ledger, {c.batch.id: c.wave for col in board.columns for c in col.cards}, rendered_at
        )
        if w.wave is None or str(w.wave) not in board.finished
    ]
    if not waves:
        return ""
    blocks = "".join(
        wave_block(w, w.wave is not None and str(w.wave) in hidden_waves) for w in waves
    )
    return (
        '<section class="wave-time"><h2>Time per wave</h2>'
        '<p class="meta">Time each wave\'s batches spent per column and per wait, as the board '
        "saw it; ≥ marks time first seen already under way.</p>"
        f"{blocks}</section>"
    )


def _gated_card(g: GatedCard, column: ColumnView) -> str:
    role = column.key.removeprefix("needs-")
    wait = _wait(Wait("you", cast(Role, role)), column.owners.get(g.repo, ()))
    return (
        f'<div class="card needs-you" data-gated-pr="{esc(g.repo)}#{g.number}">'
        f'<span class="mono">{_link(f"PR #{g.number}", g.url)}</span> '
        f'<span class="meta">{esc(g.repo)}</span>'
        f'{wait}<span class="title">{issue_title(g.title)}</span>'
        f'<span class="hint">{esc(g.reason)}</span></div>'
    )


def _column(
    column: ColumnView,
    scope_args: Sequence[str],
    hidden_waves: frozenset[str] = frozenset(),
    collected_at: str = "",
    dwell: Mapping[str, str] | None = None,
) -> str:
    cards = "".join(
        _card(c, scope_args, hidden=c.wave is not None and str(c.wave) in hidden_waves,
              collected_at=collected_at, owners=column.owners,
              dwell=(dwell or {}).get(c.batch.id))
        for c in column.cards
    )  # fmt: skip
    cards += "".join(_gated_card(g, column) for g in column.gated)
    count = len(column.cards) + len(column.gated)
    collapsed = count == 0
    key = esc(column.key)
    return (
        f'<section class="col{" collapsed" if collapsed else ""}" data-column="{key}">'
        f'<h2><button type="button" class="coltoggle" '
        f'aria-expanded="{"false" if collapsed else "true"}" aria-controls="col-{key}">'
        f'{esc(column.title)}</button> <span class="count">{count}</span></h2>'
        f"{_owners(column)}"
        f'<div class="col-body" id="col-{key}">{cards}</div></section>'
    )


def _activity(entries: Sequence[str]) -> str:
    """The Activity panel (R23): the driver's newest log entries, newest first, escaped."""
    if not entries:
        return (
            '<section class="activity"><h2>Activity</h2>'
            '<p class="meta">no driver has run</p></section>'
        )
    items = "".join(f"<li>{esc(e)}</li>" for e in entries)
    return f'<section class="activity"><h2>Activity</h2><ol>{items}</ol></section>'


def render_board(
    board: Board,
    *,
    scope_args: Sequence[str],
    rendered_at: datetime,
    refresh: int,
    notes: Sequence[str],
    budget: Budget | None = None,
    banner: str = "",
    present: Sequence[str] = ("batches",),
    activity: Sequence[str] = (),
    dwell: Ledger | None = None,
) -> str:
    """The board page: same inputs, same bytes. *budget* is the drive's last recorded forge
    budget (quota-pacing R14): the footer says what it was and how old the facts are, so a
    board that stopped moving is told apart from a quiet one. None: no quota clause.
    *scope_args* are the `--repo`/`--org` (and `--dir`, when given) words the copied
    commands carry; *refresh* is the reload interval in seconds, 0 for none. *activity* is the
    newest `drive.log` entries, newest first (batch-train-truth R23). *dwell* is the ledger
    `write_board` observed at *rendered_at* (board-session-state R6, R7): each card's dwell
    line and the "Time per wave" section; None renders neither."""
    hidden_waves = cutoff_hidden_waves((c for col in board.columns for c in col.cards), rendered_at)
    lines = (
        {}
        if dwell is None
        else {
            c.batch.id: card_dwell(dwell.batches[c.batch.id], c, rendered_at)
            for col in board.columns
            for c in col.cards
            if c.batch.id in dwell.batches
        }
    )
    if board.batch_count or board.gated_count:
        body = (
            '<div class="toolbar" role="toolbar" aria-label="Which waves to show">'
            '<button type="button" class="chip" id="cutoff" aria-pressed="true">'
            "last 30 days</button>"
            "</div>"
            '<div class="board">'
            + "".join(
                _column(c, scope_args, hidden_waves, board.collected_at, lines)
                for c in board.columns
            )
            + "</div>"
        )
    else:
        body = '<p class="empty">No batches in judgements.yaml: nothing to show yet.</p>'
    note_list = (
        '<ul class="notes">' + "".join(f"<li>{esc(n)}</li>" for n in notes) + "</ul>"
        if notes
        else ""
    )
    quota = (
        ""
        if budget is None
        else (
            f'<p class="meta quota">forge quota: {esc(budget.resource)} '
            f"{budget.remaining}/{budget.limit}, resets {budget.reset:%H:%M}Z · "
            f"facts collected {_stamp(board.collected_at)}</p>\n"
        )
    )
    return (
        "<!DOCTYPE html>\n"
        '<html lang="en">\n<head>\n<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f"<title>Batches · {esc(board.scope)}</title>\n"
        f"{FONTS}\n<style>{CSS}</style>\n</head>\n"
        f'<body data-refresh="{max(0, int(refresh))}" data-scope="{esc(board.scope)}">\n<main>\n'
        f"<header><h1>Batches</h1>"
        f'<p class="meta">{esc(board.scope)} · rendered {_when(rendered_at)} · '
        f"facts collected {_stamp(board.collected_at)}</p>{note_list}</header>\n"
        f"{page_header('batches', present)}\n{banner}\n"
        f"{_held(board.held)}\n"
        f"{_queue_section(board)}\n"
        f"{_wave_time_section(dwell, board, rendered_at, hidden_waves)}\n"
        f"{body}\n"
        f"{_activity(activity)}\n"
        f'<footer class="meta">{quota}Rendered by <code>fr triage batches</code> from facts.json '
        "and judgements.yaml.</footer>\n"
        f"</main>\n<script>{SCRIPT}{PAGE_SCRIPT}</script>\n</body>\n</html>\n"
    )

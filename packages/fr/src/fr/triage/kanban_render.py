"""The Kanban, a view of the Operations page (spec 2026-10-05-triage-batch-board §D, spec
2027-01-batch-wave-operations R4), and the page's sections it shares with Flow.

`fr.triage.operations_render` writes the document; this module keeps the columns, the cards
and their script. Follows `fr.triage.render`'s rules: CSS and JS are module constants, every
forge- or judgement-sourced string goes through `html.escape`, and none reaches the
`<script>` element (the refresh interval travels as a `data-refresh` attribute on `<body>`).
Cards are `<details>`, so expanding works with scripts off; the cutoff toggle and the jump
buttons are `hidden` until the script shows them. The renderer reads no clock: `rendered_at`
is passed in.

The copied command is `shlex.join(["fr", "triage", "batch", "focus", id, *scope_args])`
(plus `--closeout`), each word shell-quoted before the whole is HTML-escaped.
"""

from __future__ import annotations

import shlex
from collections import Counter
from collections.abc import Mapping, Sequence
from datetime import datetime
from typing import TYPE_CHECKING, cast

from fr.triage.components import (
    BOARD_CSS,
    COLUMN_SCRIPT,
    WAVE_REPORT_CSS,
    Linker,
    batch_key,
    board_column,
    fold,
    stamp_text,
    when,
)
from fr.triage.drive_log import digest
from fr.triage.dwell import (
    Ledger,
    TimeRow,
    WaveTime,
    card_dwell,
    column_dwell,
    format_duration,
    wave_time,
)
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
from fr.triage.operations import (
    COPY_VERDICTS,
    GateHold,
    checks_words,
    copy_action,
    copy_hint,
    gate_holds,
    loose_holds,
)
from fr.triage.readiness import Readiness
from fr.triage.records import esc, issue_title, safe_url
from fr.triage.render import epic_order_warning, noun
from fr.triage.views import UNWAVED
from fr.triage.waits import Role, Wait
from fr.triage.wave_queue import STATE_KINDS, QueueView, state_kind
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
    """
h4 { margin: 12px 0 4px; font-size: .78rem; text-transform: uppercase; letter-spacing: .04em;
  color: var(--muted); }
code, .mono { font-family: var(--mono); font-size: .85em; }
.hint { color: var(--muted); font-size: .85rem; }
section.held > h2, section.activity > h2, section.queue > h2, section.wave-time > h2 {
  margin: 0 0 8px; }
.empty { margin: 32px 0; color: var(--muted); }
section.queue, section.wave-time { margin-top: 16px; }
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
.card { background: var(--surface); border: 1px solid var(--line); border-radius: 6px;
  margin: 0 0 8px; overflow-wrap: anywhere; }
.card.needs-you { border-color: var(--sev-1); box-shadow: inset 4px 0 0 var(--sev-1); }
.card > summary { cursor: pointer; padding: 8px 10px; list-style: none; display: block; }
.card[data-gated-pr] { padding: 8px 10px; }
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
.card .pill { max-width: 100%; white-space: normal; border-radius: 8px; }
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
.toolbar { display: flex; gap: 8px; margin-top: 16px; }
button.chip { font: inherit; font-size: .82rem; color: var(--muted); background: transparent;
  border: 1px solid var(--line); border-radius: 999px; padding: 2px 12px; cursor: pointer; }
button.chip[aria-pressed="true"] { color: var(--surface); background: var(--accent);
  border-color: var(--accent); }
button.chip:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
.card[hidden] { display: none; }
"""
    + BOARD_CSS
    + WAVE_REPORT_CSS
)

# One constant script: the shared column toggles, copy buttons, the reload timer, and the
# expanded cards and scroll position kept across a reload. Nothing from the facts reaches it;
# the interval is read from `<body data-refresh>`. Every storage access is guarded (it throws
# in private modes). A card the inspector opened only to show an issue carries
# `data-revealed` and is not kept as opened until the reader uses it (spec
# 2026-12-batch-triage-interactions R9).
SCRIPT = (
    COLUMN_SCRIPT
    + """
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
    var open = cards().filter(function (c) {
      return c.open && !c.hasAttribute("data-revealed");
    }).map(function (c) { return c.id; });
    write({ open: open, y: window.scrollY });
  }
  document.addEventListener("click", function (e) {
    var s = e.target && e.target.closest ? e.target.closest("summary") : null;
    var card = s ? s.parentElement : null;
    if (card && card.tagName === "DETAILS" && card.classList.contains("card")) {
      card.removeAttribute("data-revealed");
    }
  }, true);
  var scope = document.body.dataset.scope || "";
  // The wave cutoff (R18). The server decides which cards the cutoff hides, from the render
  // time (`kanban.cutoff_hidden_waves`), and marks each with `data-cutoff-hidden`; this
  // script only applies the marker or clears it.
  var cutoff = document.getElementById("cutoff");
  if (cutoff && cutoff.parentElement) { cutoff.parentElement.hidden = false; }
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
      var issues = 0;
      Array.prototype.forEach.call(col.querySelectorAll(".card:not([hidden])"), function (c) {
        issues += Number(c.dataset.issues || 0);
      });
      frColumns.count(col, issues, false);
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
  // A card or a column an anchor names (a link, an old address, a Flow row) is shown for that
  // visit, before the fold script opens it and scrolls: the cutoff and the column's collapse
  // are set aside for it, and nothing about either is stored (spec
  // 2027-01-batch-wave-operations R2). A load and a step through the history show the one the
  // address names, else the one its entry holds (`frAddress.held`: an issue opened from it
  // dropped the anchor), without scrolling. The reader moves on with the cutoff or a
  // column's toggle (`frAddress.moveOn`, spec 2026-12-batch-triage-interactions, The
  // address); then (`fr:moved`) what was set aside ends.
  var aside = [];
  function linked() { return frAddress.anchor() || frAddress.held(); }
  function endAside() {
    aside.forEach(function (col) { frColumns.set(col, true); });
    aside = [];
    if (cutoff) { applyCutoff(); }
  }
  function showNamed(id) {
    var target = id ? document.getElementById(id) : null;
    if (!target || !target.closest) { return; }
    var card = target.closest("details.card");
    if (card) { card.hidden = false; }
    var col = target.closest("section.col");
    if (col && col.classList.contains("collapsed")) {
      frColumns.set(col, false);
      aside.push(col);
    }
  }
  document.addEventListener("fr:anchor", function (e) { showNamed(e.detail && e.detail.id); });
  showNamed(linked());
  document.addEventListener("fr:step", function () {
    endAside();
    showNamed(linked());
  });
  function movedOn() { if (linked()) { frAddress.moveOn({}); } }
  document.addEventListener("fr:column", movedOn);
  if (cutoff) { cutoff.addEventListener("click", movedOn); }
  document.addEventListener("fr:moved", endAside);
  var saved = read();
  (saved.open || []).forEach(function (id) {
    var card = document.getElementById(id);
    if (card && card.tagName === "DETAILS") { card.open = true; }
  });
  // The shell's script, which runs after this one, reopens the remembered blocks above the
  // board; the position is restored once it has, on a visit whose address names nothing. A
  // return to the page restores the position the address script kept with its entry.
  var named = frAddress.anchor() !== "" || frAddress.value("inspect") !== "";
  if (typeof saved.y === "number" && !frAddress.returned && !named) {
    document.addEventListener("DOMContentLoaded", function () { window.scrollTo(0, saved.y); });
  }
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
  Array.prototype.forEach.call(document.querySelectorAll("a.card-inspect"), function (a) {
    a.hidden = false;
  });
  Array.prototype.forEach.call(document.querySelectorAll("button.jump"), function (button) {
    button.hidden = false;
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
)


def _stamp(text: str) -> str:
    """A forge timestamp as `when` spells it; the escaped text itself when unreadable."""
    return esc(stamp_text(text))


def _link(text: str, url: str | None) -> str:
    safe = safe_url(url) if url else None
    if safe is None:
        return esc(text)
    return f'<a href="{safe}" rel="noopener noreferrer">{esc(text)}</a>'


def focus_command(batch_id: str, scope_args: Sequence[str], *, closeout: bool) -> str:
    """`fr triage batch focus <id>`, the command that reaches a batch's session."""
    words = ["fr", "triage", "batch", "focus", batch_id, *scope_args]
    if closeout:
        words.append("--closeout")
    return shlex.join(words)


def _jump(batch_id: str, scope_args: Sequence[str], *, closeout: bool) -> str:
    target = f"cmd-{batch_id}{'-closeout' if closeout else ''}"
    command = focus_command(batch_id, scope_args, closeout=closeout)
    return (
        f'<button type="button" class="jump" data-command="{esc(command)}" '
        f'data-target="{esc(target)}" hidden>jump</button>'
    )


def _code(batch_id: str, scope_args: Sequence[str], *, closeout: bool) -> str:
    target = f"cmd-{batch_id}{'-closeout' if closeout else ''}"
    command = focus_command(batch_id, scope_args, closeout=closeout)
    return f'<code class="cmd" id="{esc(target)}">{esc(command)}</code>'


def status_pill(status: BoardStatus) -> str:
    return f'<span class="pill status-{status}">{STATUS_LABELS[status]}</span>'


def member_item(member: Member, linker: Linker) -> str:
    """One issue of a batch with its own stage, on a card, a Flow row and the batch's record."""
    link = linker.key_link(member.key, issue_title(member.title), member.url)
    return f'<li>{link} <span class="pill">{esc(member.stage)}</span></li>'


_BAD = frozenset(
    {"ci-red", "conflicting", "approval-voided", "refused", "other-base", "queue-held"}
)
_MOVE = frozenset({"ready-for-approval", "gate-held"})
_MOVE_IF_THEIRS = "queue-unproven"
"""A lapse is the operator's move; a failed read is the driver's, which only waits."""
_OK = frozenset({"merges-next", "queued-behind"})


def _tone(r: Readiness) -> str:
    """The colour token class of a verdict: the queue merges it, it waits on the operator,
    something is wrong, or it only waits (R5)."""
    if r.kind in _OK:
        return "tone-ok"
    if r.kind in _BAD:
        return "tone-bad"
    theirs = r.kind == _MOVE_IF_THEIRS and r.facts.whose_move == "the operator"
    return "tone-move" if r.kind in _MOVE or theirs else "tone-wait"


def _verdict(r: Readiness) -> str:
    return f'<span class="verdict {_tone(r)}">{esc(r.verdict)}</span>'


def readiness_rows(r: Readiness, *, whose: bool = True) -> list[tuple[str, str]]:
    """R6: the facts the verdict came from, as the card and the batch's record name them; a
    non-batch entry's trust rule takes the place of Delivered (R8). Without *whose*, no "Whose
    move": on the record the party is Flow's one answer (spec 2027-01-batch-wave-operations
    R10, R17)."""
    f = r.facts
    rows = [
        ("Trust rule" if r.entry is not None else "Delivered", esc(f.delivered)),
        ("CI", esc(f.ci)),
        ("Merge", esc(f.merge)),
        ("Approval", esc(f.approval)),
        *([("Whose move", esc(f.whose_move))] if whose else []),
        ("Next action", next_action(r)),
    ]
    if f.command:
        rows.append(("Command", f'<code class="mono">{esc(f.command)}</code>'))
    return rows


def next_action(r: Readiness) -> str:
    return _link(r.facts.next_action, r.facts.link or None)


def lag_line(collected_at: str) -> str:
    """Where the facts may lag the driver's live reads (R4), the page says when they were read."""
    if not collected_at:
        return ""
    return f'<p class="meta">as of facts collected {_stamp(collected_at)}</p>'


def _gate_words(g: GateHold) -> str:
    if g.malformed:
        return (
            f"label {esc(g.gate)} · {esc(g.who)} · malformed: "
            "relabel it gate:&lt;gate&gt; or gate:&lt;gate&gt;@&lt;env&gt;"
        )
    unread = "" if g.counted else " · its pass label was not counted"
    return f"gate:{esc(g.gate)} · {esc(g.who)}{unread}"


def gate_item(g: GateHold) -> str:
    """A gate that holds a batch or a merged PR (spec 2027-01-batch-wave-operations R13), with
    who passes it; a pass label not counted and a malformed label say so, and the malformed one
    names its fix."""
    cls = " gate-malformed" if g.malformed else "" if g.counted else " gate-unread"
    return f'<li class="gate{cls}">{_gate_words(g)}</li>'


def _gates_line(holds: Sequence[GateHold]) -> str:
    """The gates that hold it, on a card of the copy, where a gate's reason would hand out its
    command (R20)."""
    said = "; ".join(_gate_words(h) for h in holds)
    return f'<span class="hint gates">{said}</span>' if said else ""


def _copy_rows(r: Readiness) -> list[tuple[str, str]]:
    """The verdict's facts as the published copy says them (spec 2027-01-batch-wave-operations
    R20): no "Whose move" and no command, and a next action only where `copy_action` allows."""
    rows = readiness_rows(r, whose=False)
    kept = [(k, v) for k, v in rows if k not in ("Next action", "Command")]
    return [*kept, ("Next action", next_action(r) if copy_action(r) else "not shown")]


def _readiness(r: Readiness, collected_at: str = "", published: bool = False) -> str:
    """The verdict's facts (`readiness_rows`); *collected_at* is when they were read;
    *published*: the copy's (`_copy_rows`), `not shown` for a verdict it does not list."""
    if published and r.kind not in COPY_VERDICTS:
        return '<div class="readiness"><p>not shown</p></div>'
    rows = _copy_rows(r) if published else readiness_rows(r)
    return f'<div class="readiness">{_dl(rows)}{lag_line(collected_at)}</div>'


def _other_pr(r: Readiness, collected_at: str, published: bool) -> str:
    key = r.entry.key if r.entry is not None else ""
    verdict = "" if published and r.kind not in COPY_VERDICTS else f": {esc(r.verdict)}"
    return (
        f'<li class="other-pr"><span class="mono">{esc(key)}</span>{verdict}'
        f"{_readiness(r, collected_at, published)}</li>"
    )


def pr_rows(pr: PrView) -> list[tuple[str, str]]:
    """A batch's PR as the card and the batch's record name it."""
    word = "draft" if pr.draft else "ready"
    return [
        ("PR", f"{_link(f'#{pr.number}', pr.url)} {esc(pr.state.lower())}, {word}"),
        ("Checks", esc(checks_words(pr.checks))),
        ("Mergeable", esc(pr.mergeable or "—")),
        ("Review", esc(pr.review or "—")),
    ]


def _pr(pr: PrView) -> str:
    return "<h4>Pull request</h4>" + _dl(pr_rows(pr))


def _dl(rows: Sequence[tuple[str, str]]) -> str:
    return "<dl>" + "".join(f"<dt>{k}</dt><dd>{v}</dd>" for k, v in rows) + "</dl>"


def _setting(value: str | None, is_default: bool) -> str:
    if value is None:
        return "—"
    return f"{esc(value)} (default)" if is_default else esc(value)


def lifecycle_rows(card: Card) -> list[tuple[str, str]]:
    """A batch's lifecycle as the card and the batch's record name it."""
    after = ", ".join(f"{esc(d.batch_id)} ({esc(d.state)})" for d in card.after) or "—"
    flag = ' <span class="flag">blocked</span>' if card.blocked else ""
    return [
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


def _lifecycle(card: Card) -> str:
    return "<h4>Lifecycle</h4>" + _dl(lifecycle_rows(card))


def timeline(card: Card) -> str:
    """A batch's recorded events with their times, on the card and in the batch's record."""
    if not card.events:
        return '<p class="meta">No events yet.</p>'
    items = "".join(
        f'<li><span class="mono">{esc(e.kind)}</span> {when(e.at)}'
        f"{' · ' + esc(e.detail) if e.detail else ''}</li>"
        for e in card.events
    )
    return f"<ol>{items}</ol>"


def _pill_class(card: Card) -> str:
    """`stage-<stage>`; the stage's own words are the pill's, bar `left-scope`'s longer ones,
    which also carry the stage pill class of the other pages."""
    if card.stage == "left-scope":
        return "stage-left-scope bstage-left-scope"
    return f"stage-{esc(card.pill or '')}"


def _body(
    card: Card, scope_args: Sequence[str], collected_at: str, linker: Linker, published: bool
) -> str:
    bid = card.batch.id
    parts = []
    if card.readiness is not None:  # `data-part`: a batch's record takes it from here (R17)
        parts.append(
            f'<div data-part="readiness">{_readiness(card.readiness, collected_at, published)}'
            "</div>"
        )
    members = "".join(member_item(m, linker) for m in card.members)
    parts.append(f"<h4>Issues</h4><ul>{members}</ul>")
    if card.epic_warnings:
        parts.append(epic_order_warning(card.epic_warnings))
    closed = [m.key for m in card.members if m.stage == "closed"]
    if closed and card.column in ("proposed", "waiting"):
        parts.append(f'<p class="meta">already closed: {esc(", ".join(closed))}</p>')
    if card.others:
        items = "".join(_other_pr(r, collected_at, published) for r in card.others)
        parts.append(f"<h4>Related PRs</h4><ul>{items}</ul>")
    if card.pr is not None:
        parts.append(f'<div data-part="pr">{_pr(card.pr)}</div>')
    if card.overlaps:
        parts.append(f'<p class="overlap">{esc(" ".join(card.overlaps))}</p>')
    parts.append(_lifecycle(card))
    parts.append(f'<h4>Timeline</h4><div data-part="timeline">{timeline(card)}</div>')
    if published:  # the copy holds nothing observed from a session (R20)
        return f'<div class="body">{"".join(parts)}</div>'
    if card.status is not None:
        session = f"<p>{status_pill(card.status)}"
        if card.show_jump:
            session += f" {_jump(bid, scope_args, closeout=False)}"
        session += "</p>"
        if card.show_jump:
            session += f"<p>{_code(bid, scope_args, closeout=False)}</p>"
        parts.append("<h4>Session</h4>" + session)
    if card.closeout_status is not None:
        closeout = f"<p>{status_pill(card.closeout_status)}"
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
    linker: Linker,
    hidden: bool = False,
    collected_at: str = "",
    owners: Mapping[str, tuple[str, ...]] | None = None,
    dwell: str | None = None,
    published: bool = False,
) -> str:
    """A batch's card; *published*: the copy's, without its session's status, its wait, its
    jump command and its dwell line, and with no link to the inspector (R20)."""
    bid = card.batch.id
    classes = "card needs-you" if card.needs_you else "card"
    count = len(card.members)
    meta = [f"{count} {noun(count, 'issue')}"]
    if card.wave is not None:
        meta.insert(0, f"wave {card.wave}")
    if card.claim_expiry is not None:
        word = "expired" if card.claim_expiry.expired else "expire"
        meta.append(f"claims {word} {when(card.claim_expiry.at)}")
    pills = ""
    front_closeout = card.front == "closeout"
    front_status = card.closeout_status if front_closeout else card.status
    if front_status is not None and not published:
        pills += " " + status_pill(front_status)
    if card.wait is not None and not published:
        in_lane = card.column in NEEDS_YOU_COLUMNS
        pills += " " + _wait(
            card.wait, (owners or {}).get(card.repo or "", ()) if in_lane else None
        )
    if card.pill:
        pills += f' <span class="pill {_pill_class(card)}">{esc(card.pill)}</span>'
    if card.blocked:
        pills += ' <span class="pill flag">blocked</span>'
    show = not published and (card.show_closeout_jump if front_closeout else card.show_jump)
    jump = " " + _jump(bid, scope_args, closeout=front_closeout) if show else ""
    r = card.readiness
    shown = r is not None and (not published or r.kind in COPY_VERDICTS)
    lead = _verdict(r) if r is not None and shown else ""
    hint = copy_hint(card) if published else card.hint
    dwell_line = "" if dwell is None or published else f'<span class="dwell">{esc(dwell)}</span>'
    key = esc(batch_key(bid))
    link = f' <a class="card-inspect" href="#card-{esc(bid)}" data-inspect="{key}" hidden>'
    inspect = "" if published else f"{link}inspect</a>"
    summary = (
        f'<summary>{lead}<span class="mono">{esc(bid)}</span>{inspect}'
        f'<span class="title">{esc(card.batch.title)}</span>'
        f'<span class="meta">{esc(" · ".join(meta))}</span>{pills}{jump}'
        f'<span class="hint">{esc(hint)}</span>{dwell_line}'
        f"{_gates_line(gate_holds(card)) if published else ''}</summary>"
    )
    return (
        f'<details class="{classes}" id="card-{esc(bid)}" data-batch="{esc(bid)}" '
        f'data-issues="{len(card.members)}" '
        f'data-wave="{"" if card.wave is None else card.wave}"'
        f"{' data-cutoff-hidden' if hidden else ''}>"
        f"{summary}{_body(card, scope_args, collected_at, linker, published)}</details>"
    )


def _held_item(h: HeldIssue, linker: Linker) -> str:
    flag = ' <span class="pill flag">expired</span>' if h.expired else ""
    hint = '<br><span class="meta">' + esc(h.line) + "</span>" if h.expired else ""
    link = linker.key_link(h.key, issue_title(h.title), h.url)
    return (
        f'<li>{link} <span class="mono">{esc(h.key)}</span> · held by '
        f'<span class="mono">{esc(h.holder)}</span> for batch '
        f'<span class="mono">{esc(h.batch)}</span> · expires '
        f'<time datetime="{esc(h.expires.isoformat())}">{when(h.expires)}</time>{flag}{hint}</li>'
    )


def held_section(held: Sequence[HeldIssue], linker: Linker) -> str:
    """The "Held elsewhere" group (R13), one closed line with its count (spec
    2027-01-batch-wave-operations R14): absent when no other scope holds an issue."""
    if not held:
        return ""
    items = "".join(_held_item(h, linker) for h in held)
    n = len(held)
    body = (
        f'<section class="held" data-held="{n}">'
        f'<p class="meta">Claimed by other triage scopes; this scope leaves them alone.</p>'
        f"<ul>{items}</ul></section>"
    )
    return fold(
        "held", "Held elsewhere", None, body, heading="h2",
        line=f"{n} {noun(n, 'issue')} other scopes hold", items=[h.key for h in held],
    )  # fmt: skip


def report_table(report: WaveReport, label: str = "") -> str:
    """One queue report: its PRs with outcome, CI cycles, wall time and approvals, and the
    release the drain asked for, headed by its repo and *label* (a wave, when the History page
    shows the wave's part of it). The Batches page and the History page print the same bytes.
    The table scrolls inside its own `.wave-scroll` box, so neither page is wider than a phone
    because of it (triage-board-fixes R9)."""
    head = f"{report.repo}, {label}" if label else report.repo
    rows = "".join(
        f'<tr><td class="mono">{esc(p.key)}</td><td>{esc(p.outcome)}</td>'
        f"<td>{p.cycles}</td><td>{esc(span(p.wall))}</td><td>{p.approvals}</td>"
        f"<td>{esc(p.detail)}</td></tr>"
        for p in report.prs
    )
    return (
        f'<div class="wave-report"><h3>{esc(head)}</h3>'
        '<div class="wave-scroll"><table><thead><tr><th>PR</th><th>outcome</th>'
        "<th>CI cycles</th><th>wall time</th><th>approvals</th><th>detail</th></tr></thead>"
        f"<tbody>{rows}</tbody></table></div>"
        f'<p class="meta">Release: {esc(report.release or "none asked yet")}</p></div>'
    )


def newest_per_repo(reports: Sequence[WaveReport]) -> list[WaveReport]:
    """Per repo, the last report in record order, in the order those repos first appear: the
    ones the Batches page shows (history-page-ux R1)."""
    last: dict[str, WaveReport] = {}
    for report in reports:
        last[report.repo] = report
    return list(last.values())


def older_per_repo(reports: Sequence[WaveReport]) -> list[WaveReport]:
    """The reports the Batches page drops (history-page-ux R1, R3): every one but each repo's
    newest, in record order. The History page folds these."""
    newest = {id(r) for r in newest_per_repo(reports)}
    return [r for r in reports if id(r) not in newest]


def queue_summary(views: Sequence[QueueView]) -> tuple[str, bool]:
    """The merge queue in one line (spec 2027-01-batch-wave-operations R14), from its views
    only: its entries counted by state, the nearest to landing first, then the landed ones,
    then a halt, a hold or a release on hold, which also opens the section."""
    counts = Counter(state_kind(state) for v in views for _, state in v.entries)
    parts = [", ".join(f"{counts[k]} {k}" for k in reversed(STATE_KINDS) if counts[k])]
    if landed := sum(len(v.landed) for v in views):
        parts.append(f"{landed} landed")
    named = len(views) > 1
    stops = [f"{v.repo} " * named + f"halted ({v.halted})" for v in views if v.halted]
    stops += [f"{v.repo} " * named + f"held: {v.hold}" for v in views if v.hold]
    stops += [f"{v.repo} " * named + v.release_hold for v in views if v.release_hold]
    return " · ".join(p for p in (*parts, *stops) if p), bool(stops)


def queue_section(board: Board, published: bool = False) -> str:
    """The merge queue's line per repo (R25) and the report of each unfinished wave its queue
    ran (R28; history-page-ux R1), behind one line (`queue_summary`); *published*: the copy's,
    whose operator PRs say only the verdict facts it lists (`_copy_rows`)."""
    reports_kept = newest_per_repo(board.wave_reports)  # a finished wave's PRs left out
    if not board.queue_lines and not reports_kept and not board.others:
        return ""
    lines = "".join(f'<li class="queue-line mono">{esc(line)}</li>' for line in board.queue_lines)
    reports = "".join(report_table(r) for r in reports_kept)
    others = "".join(_other_pr(r, board.collected_at, published) for r in board.others)
    body = (
        '<section class="queue">'
        f"{'<ul>' + lines + '</ul>' if lines else ''}"
        f"{'<ul class=others>' + others + '</ul>' if others else ''}{reports}</section>"
    )
    line, open_ = queue_summary(board.queue_views)
    return fold(
        "queue", "Merge queue", None, body, open_=open_, heading="h2", line=line,
        items=[f"{k} {state}" for v in board.queue_views for k, state in v.entries],
    )  # fmt: skip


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
    key = UNWAVED if w.wave is None else str(w.wave)
    return (
        f'<details class="wave-time-block" id="wave-time-{esc(key)}" data-remember '
        f'data-wave="{"" if w.wave is None else w.wave}"'
        f"{' data-cutoff-hidden' if hidden else ''}>"
        f"<summary>{which} · {count} {noun(count, 'batch')}</summary>{table}</details>"
    )


def wave_time_section(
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
    body = (
        '<section class="wave-time">'
        '<p class="meta">Time each wave\'s batches spent per column and per wait, as the board '
        "saw it; ≥ marks time first seen already under way.</p>"
        f"{blocks}</section>"
    )
    n = len(waves)
    line = f"{n} {noun(n, 'wave')}"
    return fold("wave-time", "Time per wave", None, body, heading="h2", line=line)


def _gated_card(g: GatedCard, column: ColumnView, published: bool = False) -> str:
    """A merged PR a gate holds; *published*: without its reason, which hands out the pass
    command (spec 2027-01-batch-wave-operations R20)."""
    role = column.key.removeprefix("needs-")
    wait = _wait(Wait("you", cast(Role, role)), column.owners.get(g.repo, ()))
    hint = f'<span class="hint">{esc(g.reason)}</span>'
    reason = _gates_line(loose_holds(g)) if published else hint
    return (
        f'<div class="card needs-you" data-gated-pr="{esc(g.repo)}#{g.number}">'
        f'<span class="mono">{_link(f"PR #{g.number}", g.url)}</span> '
        f'<span class="meta">{esc(g.repo)}</span>'
        f'{wait}<span class="title">{issue_title(g.title)}</span>{reason}</div>'
    )


def _column(
    column: ColumnView,
    scope_args: Sequence[str],
    linker: Linker,
    hidden_waves: frozenset[str] = frozenset(),
    collected_at: str = "",
    dwell: Mapping[str, str] | None = None,
    published: bool = False,
) -> str:
    cards = "".join(
        _card(c, scope_args, linker=linker,
              hidden=c.wave is not None and str(c.wave) in hidden_waves,
              collected_at=collected_at, owners=column.owners,
              dwell=(dwell or {}).get(c.batch.id), published=published)
        for c in column.cards
    )  # fmt: skip
    cards += "".join(_gated_card(g, column, published) for g in column.gated)
    # The header counts issues (gh#1842); a gated card is a merged PR, so it adds none, but a
    # column holding one is not empty.
    issues = sum(len(c.members) for c in column.cards)
    empty = not column.cards and not column.gated
    return board_column(
        column.key, column.title, issues, cards, empty=empty, header_extra=_owners(column)
    )


def activity_section(entries: Sequence[str]) -> str:
    """The Activity panel (R23): the driver's newest log entries, *entries* oldest first, as
    `drive_log.digest` folds them, newest first and escaped, behind one line that counts them
    (spec 2027-01-batch-wave-operations R14, R15)."""
    if not entries:
        body = '<section class="activity"><p class="meta">no driver has run</p></section>'
        return fold("activity", "Activity", None, body, heading="h2", line="no driver has run")
    lines = digest(entries)
    folded = ' class="folded"'
    items = "".join(f"<li{folded if d.folded else ''}>{esc(d.words)}</li>" for d in lines)
    whole = sum(not d.folded for d in lines)
    n = len(entries)
    said = f"{n} {noun(n, 'line')}: {whole} whole, {len(lines) - whole} folded"
    body = f'<section class="activity"><ol>{items}</ol></section>'
    return fold("activity", "Activity", None, body, heading="h2", line=said)


def card_lines(
    board: Board, rendered_at: datetime, dwell: Ledger | None, doing: Mapping[str, str]
) -> dict[str, str]:
    """Each card's dwell line (board-session-state R6): its column's time from the ledger, then
    the facts of its activity record with their ages (`activity.card_lines`, wait-alerts R1),
    which take the place of the line's `waits for …`, so a card shows one age per fact."""
    lines = {}
    for c in (c for col in board.columns for c in col.cards):
        bid = c.batch.id
        kept = dwell.batches.get(bid) if dwell is not None else None
        if bid in doing and doing[bid]:
            column = f"{column_dwell(kept, c, rendered_at)} · " if kept is not None else ""
            lines[bid] = column + doing[bid]
        elif kept is not None:
            lines[bid] = card_dwell(kept, c, rendered_at)
    return lines


def kanban_view(
    board: Board,
    *,
    scope_args: Sequence[str],
    rendered_at: datetime,
    dwell: Ledger | None = None,
    doing: Mapping[str, str] | None = None,
    linker: Linker | None = None,
    published: bool = False,
) -> str:
    """The Kanban (spec 2027-01-batch-wave-operations R4): the wave cutoff's toggle, which
    `SCRIPT` shows, and one column per lifecycle stage with its cards, each with its link to
    the inspector, which `SCRIPT` shows too. *scope_args* are the words the copied commands
    carry; *dwell* and *doing* are `card_lines`'. *linker* marks the issue keys the inspector
    opens; without it every issue key is a link to the forge. *published*: the copy's cards
    (R20). Same inputs, same bytes."""
    linker = linker or Linker({}, {})
    if not (board.batch_count or board.gated_count):
        return '<p class="empty">No batches in judgements.yaml: nothing to show yet.</p>'
    hidden_waves = cutoff_hidden_waves((c for col in board.columns for c in col.cards), rendered_at)
    lines = card_lines(board, rendered_at, dwell, doing or {})
    return (
        '<div class="toolbar" role="toolbar" aria-label="Which waves to show" hidden>'
        '<button type="button" class="chip" id="cutoff" aria-pressed="true">'
        "last 30 days</button>"
        "</div>"
        '<div class="board wide">'
        + "".join(
            _column(c, scope_args, linker, hidden_waves, board.collected_at, lines, published)
            for c in board.columns
        )
        + "</div>"
    )


def quota_line(board: Board, budget: Budget | None) -> str:
    """The footer's forge budget (quota-pacing R14): what the drive last recorded and how old
    the facts are, so a page that stopped moving is told apart from a quiet one; "" without
    one."""
    if budget is None:
        return ""
    return (
        f'<p class="meta quota">forge quota: {esc(budget.resource)} '
        f"{budget.remaining}/{budget.limit}, resets {budget.reset:%H:%M}Z · "
        f"facts collected {_stamp(board.collected_at)}</p>"
    )

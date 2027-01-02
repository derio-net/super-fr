"""The Operations page (spec 2027-01-batch-wave-operations R3-R9, R21-R24): Flow, the Kanban
beside it, then the page's sections.

`render_operations` writes the document through `page_shell`: the view control, Flow (one
`table.grid.stack` per wave inside a `fold`), the Kanban from `kanban_render`, then the
sections, and each batch's record for the inspector (`batch_record`, R16-R19), whose values
are the card's and Flow's own. With `published` it writes the copy `--publish` hands out,
from sources that hold nothing observed from a session (R20). It says what
`fr.triage.operations` decided and decides no stage, party or time.
Every string from the facts, the judgements, the record or the log is escaped and reaches no
script; every script is a module constant, and `render_operations` reads no clock, so the
same inputs give the same bytes. With scripts off both views show, one under the other; the
view control, the cutoff and the jump buttons are `hidden` until a script shows them.
"""

from __future__ import annotations

import re
import urllib.parse
from collections.abc import Callable, Mapping, Sequence
from datetime import datetime
from typing import TYPE_CHECKING

from fr.triage.activity import fact_line
from fr.triage.components import GRID_CSS, Linker, batch_key, fold, page, when
from fr.triage.kanban import Board, Card, GatedCard, cutoff_hidden_waves
from fr.triage.kanban_render import CSS as KANBAN_CSS
from fr.triage.kanban_render import SCRIPT as KANBAN_SCRIPT
from fr.triage.kanban_render import (
    STATUS_LABELS,
    activity_section,
    focus_command,
    held_section,
    kanban_view,
    lag_line,
    lifecycle_rows,
    member_item,
    next_action,
    pr_rows,
    queue_section,
    quota_line,
    readiness_rows,
    timeline,
    wave_time_section,
)
from fr.triage.operations import (
    STRIP,
    Flow,
    GateHold,
    Row,
    WaveFlow,
    build_flow,
    checks_words,
    hint_of,
    row_of,
    since_words,
)
from fr.triage.records import Records, esc, issue_title, safe_url, source_line
from fr.triage.render import noun
from fr.triage.shell import Source, page_shell
from fr.triage.wave_queue import state_kind

if TYPE_CHECKING:
    from fr.triage.activity import Item, Record, Session
    from fr.triage.dwell import Ledger
    from fr.triage.page_notes import Note
    from fr.triage.quota import Budget

FLOW_CSS = """
.views { display: flex; gap: 8px; margin-top: 16px; }
.views button { font: inherit; font-size: .9rem; color: var(--muted); background: transparent;
  border: 1px solid var(--line); border-radius: 999px; padding: 3px 14px; cursor: pointer; }
.views button[aria-pressed="true"] { color: var(--surface); background: var(--accent);
  border-color: var(--accent); font-weight: 600; }
.views button[aria-pressed="true"]::before { content: "\\25CF\\00a0"; }
.views button:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
section.view { margin-top: 16px; }
section.view > h2 { margin: 0 0 4px; }
table.grid.flow { min-width: 0; table-layout: auto; }
table.grid.flow td { overflow-wrap: anywhere; }
table.grid.flow td.batch a.name { font-family: var(--mono); font-weight: 600; }
table.grid.flow td.batch .title { display: block; color: var(--muted); font-size: .82rem; }
table.grid.flow td.for { overflow-wrap: break-word; min-width: 6.5em; }
ul.members, ul.now { margin: 2px 0 0; padding: 0; list-style: none; }
ul.members li, ul.now li { margin: 1px 0; font-size: .85rem; }
ul.now li.gate-unread, ul.now li.gate-malformed { color: var(--sev-2); }
ol.strip { display: flex; gap: 2px; margin: 0; padding: 0; list-style: none; }
ol.strip li { width: 1.5em; height: 1.5em; line-height: 1.5em; text-align: center;
  border: 1px solid var(--line); border-radius: 3px; font-size: .8rem; color: var(--muted); }
ol.strip li.st-passed { background: color-mix(in srgb, var(--accent) 22%, transparent);
  color: var(--ink); }
ol.strip li.st-current { border: 2px solid var(--live); color: var(--ink); font-weight: 600; }
ol.strip li.st-failed { border: 2px solid var(--sev-1); color: var(--sev-1); font-weight: 600; }
.stage-words { display: block; margin-top: 2px; font-size: .82rem; }
.sr { position: absolute; width: 1px; height: 1px; margin: -1px; padding: 0; overflow: hidden;
  clip: rect(0 0 0 0); white-space: nowrap; border: 0; }
details.finished { margin: 6px 0 10px; }
details.finished > summary { cursor: pointer; color: var(--muted); font-size: .9rem; }
details.finished ul { margin: 4px 0; padding-left: 18px; }
.flow-rest { color: var(--muted); font-size: .9rem; margin: 12px 0 0; }
ul.loose { margin: 4px 0; padding-left: 18px; }
ul.loose li { margin: 4px 0; overflow-wrap: anywhere; }
.record [data-tab] ul.now, .record [data-tab] ul.members { margin: 0; }
.record .record-missing { color: var(--sev-2); font-size: .88rem; }
.record code.cmd { display: inline; padding: 0 4px; }
.record.tabs [role="tab"] { padding: 6px 10px; }
.record h4 { margin: 12px 0 4px; }
"""

CSS = KANBAN_CSS + GRID_CSS + FLOW_CSS

# The view control (R3): the view the address names (`view=`), then the one remembered for the
# scope, then Flow. An anchor the address announces (`fr:anchor`) shows the view that holds its
# target, before the fold script (which runs after this one) opens what is around it and
# scrolls, and writes that view to the address, so inspecting, a reload and Back keep it
# (R21); a link, a card or a column never changes what is remembered. A step through the
# history (`fr:state`) shows the view of the entry it reaches. Choosing a view remembers it
# and writes it to the address, dropping an anchor it does not hold (the reader moved on).
# Every storage access is guarded; a constant, which reads nothing from the page but ids and
# attributes fr writes.
VIEW_SCRIPT = """
(function () {
  var control = document.getElementById("views");
  var views = { flow: document.getElementById("flow"), kanban: document.getElementById("kanban") };
  if (!control || !views.flow || !views.kanban) { return; }
  var key = "fr-triage:" + (document.body.getAttribute("data-scope") || "") + ":operations:view";
  function known(v) { return v === "flow" || v === "kanban"; }
  function remembered() {
    try {
      var v = localStorage.getItem(key);
      return known(v) ? v : "";
    } catch (e) { return ""; }
  }
  function remember(v) {
    try { localStorage.setItem(key, v); } catch (e) { /* unavailable */ }
  }
  var buttons = Array.prototype.slice.call(control.querySelectorAll("button[data-view]"));
  function show(v) {
    Object.keys(views).forEach(function (k) { views[k].hidden = k !== v; });
    buttons.forEach(function (b) {
      b.setAttribute("aria-pressed", b.getAttribute("data-view") === v ? "true" : "false");
    });
  }
  function holder(id) {
    var target = id ? document.getElementById(id) : null;
    if (!target) { return ""; }
    return views.kanban.contains(target) ? "kanban" : views.flow.contains(target) ? "flow" : "";
  }
  function asked() {
    var v = frAddress.value("view");
    return known(v) ? v : "";
  }
  // What a link showed and the reader has not moved on from: the anchor still in the address,
  // else what the entry holds for it (`frAddress.held`, after an issue opened from it).
  function named() { return frAddress.anchor() || frAddress.held(); }
  function wanted() { return holder(named()) || asked() || remembered() || "flow"; }
  show(wanted());
  control.hidden = false;
  buttons.forEach(function (b) {
    b.addEventListener("click", function () {
      var v = b.getAttribute("data-view");
      if (!known(v)) { return; }
      show(v);
      remember(v);
      if (named() && holder(named()) !== v) { frAddress.moveOn({ view: [v] }); }
      else { frAddress.write({ view: [v] }, "replace", true); }
    });
  });
  document.addEventListener("fr:anchor", function (e) {
    var id = e.detail && e.detail.id;
    var v = holder(id);
    if (!v) { return; }
    show(v);
    frAddress.hold(id);
    if (asked() !== v) { frAddress.write({ view: [v] }, "replace", true); }
  });
  document.addEventListener("fr:state", function () { show(wanted()); });
})();
"""

SCRIPT = VIEW_SCRIPT + KANBAN_SCRIPT
"""The page's own script, before the shell's: the view control, then the Kanban's."""

_MARKS = {"passed": "✓", "current": "▸", "failed": "✕", "not reached": "·"}
"""Each mark's sign: a stage's state is never told by colour alone (R23)."""

_HEX = re.compile(r"[0-9a-f]{7,40}")


def _link(text: str, url: str | None) -> str:
    safe = safe_url(url) if url else None
    if safe is None:
        return esc(text)
    return f'<a href="{safe}" rel="noopener noreferrer">{esc(text)}</a>'


def commit_checks(pr_url: str, sha: str) -> str | None:
    """`<repo url>/commit/<sha>/checks`, only when *pr_url* is https on github.com and *sha*
    is hexadecimal; None elsewhere, where the short sha stays text (R9)."""
    parts = urllib.parse.urlsplit(pr_url)
    if parts.scheme != "https" or parts.hostname != "github.com" or "/pull/" not in pr_url:
        return None
    if not _HEX.fullmatch(sha):
        return None
    return f"{pr_url.split('/pull/', 1)[0]}/commit/{sha}/checks"


def _strip(row: Row) -> str:
    items = "".join(
        f'<li class="st st-{mark.replace(" ", "-")}" title="{name}: {mark}">'
        f'<span aria-hidden="true">{_MARKS[mark]}</span><span class="sr">{name}: {mark}</span></li>'
        for name, mark in zip(STRIP, row.stage.marks, strict=True)
    )
    return (
        f'<ol class="strip" aria-label="Progress">{items}</ol>'
        f'<span class="stage-words">{esc(row.stage.words)}</span>'
    )


def _pr_ci(card: Card) -> str:
    """PR CI (R9): the PR, its counts passed, failed and running, and a link to its checks."""
    pr = card.pr
    if pr is None or pr.state != "OPEN":
        return ""
    checks = _link(f"#{pr.number}", f"{pr.url}/checks" if safe_url(pr.url) else None)
    return f'<li class="pr-ci">PR CI {checks}: {esc(checks_words(pr.checks))}</li>'


def _queue_ci(card: Card) -> str:
    """Queue CI (R9), apart from PR CI: the entry's state, its slot and the base it was built
    on, since when, and a link to that commit's checks; the results are not on the page. A
    `red` state the queue did not eject is the PR's own red head, which PR CI says."""
    entry = card.queue
    if entry is None or card.pr is None or card.pr.state != "OPEN":
        return ""
    if state_kind(entry.state) == "red" and not entry.ejected:
        return ""
    parts = [f"queue CI: {esc(entry.state)}"]
    if entry.slot is not None:
        parts.append(f"slot {entry.slot} on {esc(entry.base[:12])}")
        if entry.built_at is not None:
            parts.append(f"since {when(entry.built_at)}")
        url = commit_checks(card.pr.url, entry.tip)
        parts.append(
            _link(f"checks of {entry.tip[:12]}", url) if url else f"commit {esc(entry.tip[:12])}"
        )
        parts.append("the results of a queue build are not on this page")
    return f'<li class="queue-ci">{", ".join(parts)}</li>'


def _gate(g: GateHold) -> str:
    """A gate that holds the batch (R13), with who passes it; a pass label not counted and a
    malformed label say so, and the malformed one names its fix."""
    if g.malformed:
        return (
            f'<li class="gate gate-malformed">label {esc(g.gate)} · {esc(g.who)} · malformed: '
            "relabel it gate:&lt;gate&gt; or gate:&lt;gate&gt;@&lt;env&gt;</li>"
        )
    return (
        f'<li class="gate{"" if g.counted else " gate-unread"}">gate:{esc(g.gate)} · '
        f"{esc(g.who)}{'' if g.counted else ' · its pass label was not counted'}</li>"
    )


def _now(row: Row, now: datetime) -> str:
    """What holds for the batch (R9): its activity facts in their own words, PR CI, queue CI
    and the gates that hold it; the card's hint, without a runner's words, when none of them
    does (R19)."""
    items = [f"<li>{esc(fact_line(f, now))}</li>" for f in row.facts]
    items += [_pr_ci(row.card), _queue_ci(row.card)]
    items += [_gate(g) for g in row.gates]
    said = "".join(i for i in items if i)
    if not said and (hint := hint_of(row.card)):
        said = f"<li>{esc(hint)}</li>"
    return f'<ul class="now">{said}</ul>'


def _name(bid: str, cls: str, inspect: bool) -> str:
    """A batch's name in Flow: a link to its card, which holds its details with scripts off,
    and, on the page, the batch in the inspector (R16, R22)."""
    mark = f' data-inspect="{esc(batch_key(bid))}"' if inspect else ""
    return f'<a class="{cls}" href="#card-{esc(bid)}"{mark}>{esc(bid)}</a>'


def _row(row: Row, linker: Linker, now: datetime, inspect: bool) -> str:
    card = row.card
    bid = card.batch.id
    members = "".join(member_item(m, linker) for m in card.members)
    return (
        f'<tr data-batch="{esc(bid)}">'
        f'<td class="batch" data-label="batch">{_name(bid, "name", inspect)}'
        f'<span class="title">{esc(card.batch.title)}</span>'
        f'<ul class="members">{members}</ul></td>'
        f'<td class="progress" data-label="progress">{_strip(row)}</td>'
        f'<td class="now" data-label="now">{_now(row, now)}</td>'
        f'<td class="party" data-label="waits for">{esc(row.owner.words)}</td>'
        f'<td class="for" data-label="for">{esc(since_words(row.owner.since, now))}</td>'
        "</tr>"
    )


def _finished(others: Sequence[Card], inspect: bool) -> str:
    """The rest of the wave behind one closed line with their count (R7)."""
    if not others:
        return ""
    items = "".join(
        f'<li>{_name(c.batch.id, "mono", inspect)} <span class="pill">{esc(c.stage)}</span></li>'
        for c in others
    )
    n = len(others)
    return (
        f'<details class="finished"><summary>{n} finished {noun(n, "batch")}</summary>'
        f"<ul>{items}</ul></details>"
    )


def wave_line(w: WaveFlow) -> str:
    """A wave's header (R6): its counts by Overview's groups, then how many wait for you."""
    line = ", ".join(f"{n} {label}" for label, n in w.counts)
    if w.yours:
        line += f" · {w.yours} {'waits' if w.yours == 1 else 'wait'} for you"
    return line


def _wave(w: WaveFlow, linker: Linker, now: datetime, inspect: bool) -> str:
    rows = "".join(_row(r, linker, now, inspect) for r in w.rows)
    table = (
        '<table class="grid stack flow"><thead><tr><th>batch</th><th>progress</th><th>now</th>'
        f"<th>waits for</th><th>for</th></tr></thead><tbody>{rows}</tbody></table>"
    )
    title = "No wave" if w.wave is None else f"Wave {w.wave}"
    return fold(
        f"flow-wave-{w.key}", title, None, table + _finished(w.others, inspect), open_=w.open,
        heading="h3", line=wave_line(w),
        items=[f"{r.card.batch.id} {r.stage.name} {r.owner.party}" for r in w.rows],
    )  # fmt: skip


def _loose(loose: Sequence[GatedCard]) -> str:
    """The merged PRs a gate holds that are no batch's PR, one closed section (R13)."""
    if not loose:
        return ""
    items = "".join(
        f"<li>{_link(f'{g.repo}#{g.number}', g.url)} {issue_title(g.title)}"
        f'<span class="meta"> · {esc(g.reason)}</span></li>'
        for g in loose
    )
    return fold(
        "flow-gated", "Merged, held by a gate, in no batch", len(loose),
        f'<ul class="loose">{items}</ul>', heading="h3",
        items=[f"{g.repo}#{g.number}" for g in loose],
    )  # fmt: skip


def flow_view(flow: Flow, linker: Linker, now: datetime, inspect: bool = True) -> str:
    """Flow (R5): a block per wave with a row, the gated PRs of no batch, and one line for the
    waves with no row, which links to History. *inspect*: each batch's name opens it in the
    inspector (R16)."""
    waves = "".join(_wave(w, linker, now, inspect) for w in flow.waves)
    if not waves:
        waves = '<p class="quiet">No batch owes anything now.</p>'
    rest = ""
    if flow.rowless:
        n = flow.rowless
        rest = (
            f'<p class="flow-rest">{n} finished {noun(n, "wave")}: '
            f'<a href="{page("history").file}">History</a></p>'
        )
    return waves + _loose(flow.loose) + rest


# ------------------------------------------------------------- a batch's record


def _facts(rows: Sequence[tuple[str, str]]) -> str:
    values = "".join(f"<dt>{name}</dt><dd>{value}</dd>" for name, value in rows)
    return f'<dl class="record-facts">{values}</dl>'


def _panel(
    name: str, label: str, body: str, sources: Sequence[tuple[str, str]], missing: Sequence[str]
) -> str:
    """One tab's panel (R17): its body, what it does not hold (R19), then its sources."""
    said = "".join(f'<p class="record-missing">{esc(m)}</p>' for m in missing)
    return (
        f'<section data-tab="{name}" data-label="{label}"><h3 class="panel-label">{label}</h3>'
        f"{body}{said}{source_line(sources)}</section>"
    )


NO_RECORD = "No record of this batch's sessions on this host."
NO_PR = "No PR yet."
NOT_DISPATCHED = "Not dispatched: no session yet."
NO_SESSION_READ = "No session read."


def _summary(row: Row, linker: Linker, now: datetime, sources: list[tuple[str, str]]) -> str:
    """Summary (R17): stage, what happens now, whom it waits for, its issues, wave,
    dependencies, gates, rationale and next action."""
    card = row.card
    life = dict(lifecycle_rows(card))
    gates = "".join(_gate(g) for g in row.gates)
    hint = hint_of(card)
    rows = [
        ("Stage", esc(row.stage.words)),
        ("Now", _now(row, now)),
        ("Waits for", f"{esc(row.owner.words)} · {esc(since_words(row.owner.since, now))}"),
        ("Issues", f'<ul class="members">{"".join(member_item(m, linker) for m in card.members)}'
                   "</ul>"),
        ("Wave", life["Wave"]),
        ("After", life["After"]),
        ("Gates", f'<ul class="now">{gates}</ul>' if gates else "none holds it"),
        ("Rationale", life["Rationale"]),
        ("Next action", next_action(card.readiness) if card.readiness is not None
         else esc(hint) if hint else "—"),
    ]  # fmt: skip
    return _panel("summary", "Summary", _facts(rows), sources, ())


def _session_rows(item: Item, session: Session | None, card: Card) -> list[tuple[str, str]]:
    """One session as the activity record holds it: role, status, since when, when it was last
    read, its runner, the place a person reads it and the command that reaches it (R17)."""
    seen = session.seen if session is not None else None
    since = session.since if session is not None else None
    rows = [
        ("Role", esc(item.role)),
        ("Status", STATUS_LABELS[seen.status] if seen is not None else "not read"),
        ("Since", "not known" if since is None else
         when(since) + ("" if session is not None and session.exact else " (first seen then)")),
        ("Last read", when(session.seen_at) if session is not None and session.seen_at
         else "never"),
        ("Runner", esc(item.runner or card.runner or "not known")),
        ("Read it at", f"tab “{esc(seen.where)}”" if seen is not None and seen.where
         else "no tab known"),
        ("Reach it", f'<code class="cmd">{esc(seen.reach)}</code>'
         if seen is not None and seen.reach else "no way to reach it known"),
    ]  # fmt: skip
    if session is not None and session.failing_since is not None:
        rows.append(("Reads fail since", when(session.failing_since)))
    return rows


def _session(
    row: Row, record: Record | None, scope_args: Sequence[str], rendered_at: datetime
) -> str:
    """Session (R17): each session of the batch as the activity record holds it, else as this
    page read it; what is not held is said (R19)."""
    card = row.card
    entry = record.batches.get(card.batch.id) if record is not None else None
    parts: list[str] = []
    missing: list[str] = []
    if entry is not None:
        for item in entry.flight.items:
            parts.append(_facts(_session_rows(item, entry.sessions.get(item.id), card)))
        if not any(s.seen is not None for s in entry.sessions.values()):
            missing.append(NO_SESSION_READ)
    else:
        read = [("batch", card.status, False), ("closeout", card.closeout_status, True)]
        for role, status, closeout in read:
            if status is None:
                continue
            rows = [("Role", role), ("Status", STATUS_LABELS[status]),
                    ("Runner", esc(card.runner or "not known"))]  # fmt: skip
            parts.append(_facts(rows))
        missing.append(NOT_DISPATCHED if not card.dispatched else NO_RECORD)
    shown = [(c, card.show_jump if not c else card.show_closeout_jump) for c in (False, True)]
    for closeout, show in shown:
        if show:
            command = focus_command(card.batch.id, scope_args, closeout=closeout)
            parts.append(f'<p>Focus it: <code class="cmd">{esc(command)}</code></p>')
    sources = [("session reads", rendered_at.isoformat())]
    if record is not None and record.observed_at is not None:
        sources.append(("activity record", record.observed_at.isoformat()))
    return _panel("session", "Session", "".join(parts), sources, missing)


def _ci(row: Row, collected_at: str) -> str:
    """CI (R17): PR CI and queue CI apart, with the readiness facts but their "Whose move"
    (R10's party is the one answer on this page), then the PR."""
    card = row.card
    pr = card.pr
    pr_ci = _pr_ci(card) or (
        f"<li>PR CI: {'no PR yet' if pr is None else f'#{pr.number} {esc(pr.state.lower())}'}</li>"
    )
    queue_words = (
        "no PR yet" if pr is None
        else "none, the PR is not open" if pr.state != "OPEN"
        else "no queue build for this PR"
    )  # fmt: skip
    queue_ci = _queue_ci(card) or f"<li>queue CI: {queue_words}</li>"
    parts = [f'<ul class="now">{pr_ci}{queue_ci}</ul>']
    if card.readiness is not None:
        parts.append(_facts(readiness_rows(card.readiness, whose=False)) + lag_line(collected_at))
    if pr is not None:
        parts.append("<h4>Pull request</h4>" + _facts(pr_rows(pr)))
    missing = [NO_PR] if pr is None else []
    return _panel("ci", "CI", "".join(parts), [("forge facts", collected_at)], missing)


def _timeline(row: Row) -> str:
    """Timeline (R17): the batch's recorded events with their times."""
    card = row.card
    newest = card.events[-1].at.isoformat() if card.events else ""
    return _panel("timeline", "Timeline", timeline(card), [("recorded events", newest)], ())


def batch_record(
    row: Row,
    *,
    linker: Linker,
    record: Record | None,
    dwell: bool,
    scope_args: Sequence[str],
    collected_at: str,
    rendered_at: datetime,
) -> str:
    """Batch *row*'s record in the inspector (R16-R19): its heading, a link to its card, and
    the four tabs' panels, Summary, Session, CI and Timeline, each naming its source and that
    source's time and saying what it does not hold. Every value comes from the function the
    card or Flow's row says it with. *record* is the activity record (None: none on this
    host); *dwell*: the ledger dated the row."""
    card = row.card
    bid = card.batch.id
    sources = [("forge facts", collected_at)]
    if record is not None and record.observed_at is not None:
        sources.append(("activity record", record.observed_at.isoformat()))
    if dwell:
        sources.append(("dwell ledger", rendered_at.isoformat()))
    head = (
        f'<div class="record-head"><p class="record-key">batch {esc(bid)}</p>'
        f'<h2 class="record-title">{esc(card.batch.title) or esc(bid)}</h2></div>'
        f'<p class="record-card"><a href="#card-{esc(bid)}">Its card on the Kanban</a></p>'
    )
    panels = (
        _summary(row, linker, rendered_at, sources)
        + _session(row, record, scope_args, rendered_at)
        + _ci(row, collected_at)
        + _timeline(row)
    )
    return f'<div class="detail record batch-record">{head}{panels}</div>'


def batch_records(
    board: Board,
    *,
    linker: Linker,
    record: Record | None,
    dwell: Ledger | None,
    scope_args: Sequence[str],
    rendered_at: datetime,
) -> dict[str, Callable[[bool], str]]:
    """The record of every batch of *board* by its key (`batch_key`), built on demand."""

    def build(card: Card) -> Callable[[bool], str]:
        def built(in_row: bool) -> str:
            return batch_record(
                row_of(card, record, dwell, rendered_at), linker=linker, record=record,
                dwell=dwell is not None, scope_args=scope_args,
                collected_at=board.collected_at, rendered_at=rendered_at,
            )  # fmt: skip

        return built

    return {batch_key(c.batch.id): build(c) for col in board.columns for c in col.cards}


# ----------------------------------------------------------------- the page


def render_operations(
    board: Board,
    *,
    scope_args: Sequence[str],
    rendered_at: datetime,
    refresh: int,
    notes: Sequence[Note | str],
    budget: Budget | None = None,
    banner: str = "",
    present: Sequence[str] = ("operations",),
    activity: Sequence[str] = (),
    dwell: Ledger | None = None,
    doing: Mapping[str, str] | None = None,
    linker: Linker | None = None,
    records: Records | None = None,
    record: Record | None = None,
    published: bool = False,
) -> str:
    """The Operations page: same inputs, same bytes. *record* is the activity record and
    *dwell* the ledger `write_board` observed at *rendered_at*: Flow dates its rows from them,
    and without either a time it would date is `unknown`. *doing* is each batch's facts with
    their ages (`activity.card_lines`) for the Kanban's cards; *activity* the newest
    `drive.log` entries, oldest first, which the page folds (`drive_log.digest`); *budget* the
    drive's last forge budget (the footer says
    it). *scope_args* are the words the copied commands carry; *refresh* the reload interval
    in seconds, 0 for none. *linker* and *records* are `records.forge_records`': an issue key
    the linker marks opens in the inspector, and every batch does (R16).

    *published*: the copy `--publish` hands out (R20), given none of the sources a session
    can fill (`write_board` leaves them out of the call): Flow's parties by the copy's
    table, the cards without their session parts, no batch in the inspector, and neither
    Time per wave nor Activity."""
    linker = linker or Linker({}, {})
    flow = build_flow(board, record, dwell, rendered_at, published=published)
    hidden_waves = cutoff_hidden_waves((c for col in board.columns for c in col.cards), rendered_at)
    kanban = kanban_view(
        board, scope_args=scope_args, rendered_at=rendered_at, dwell=dwell, doing=doing,
        linker=linker, published=published,
    )  # fmt: skip
    if not published:
        records = (records or Records({})).adding(
            batch_records(
                board,
                linker=linker,
                record=record,
                dwell=dwell,
                scope_args=scope_args,
                rendered_at=rendered_at,
            )  # fmt: skip
        )
    flows = flow_view(flow, linker, rendered_at, inspect=not published)
    sections = (
        "" if published
        else f"\n{wave_time_section(dwell, board, rendered_at, hidden_waves)}\n"
        f"{activity_section(activity)}"
    )  # fmt: skip
    body = (
        '<div class="views" id="views" role="group" aria-label="View" hidden>'
        '<button type="button" data-view="flow" aria-pressed="true">Flow</button>'
        '<button type="button" data-view="kanban" aria-pressed="false">Kanban</button></div>\n'
        f'<section class="view" id="flow"><h2>Flow</h2>{flows}</section>\n'
        f'<section class="view" id="kanban"><h2>Kanban</h2>{kanban}</section>\n'
        f"{held_section(board.held, linker)}\n{queue_section(board)}{sections}"
    )
    return page_shell(
        "operations",
        scope=board.scope,
        present=present,
        sources=[Source("forge facts", board.collected_at), Source("rendered", rendered_at)],
        command="fr triage operations",
        body=body,
        notes=notes,
        banner=banner,
        css=CSS,
        script=SCRIPT,
        footer=quota_line(board, budget),
        attrs={"data-refresh": str(max(0, int(refresh)))},
        records=records,
    )

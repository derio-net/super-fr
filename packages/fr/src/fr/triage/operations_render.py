"""The Operations page (spec 2027-01-batch-wave-operations R3-R9, R21-R24): Flow, the Kanban
beside it, then the page's sections.

`render_operations` writes the document through `page_shell`: the view control, Flow (one
`table.grid.stack` per wave inside a `fold`), the Kanban from `kanban_render`, then the
sections. It says what `fr.triage.operations` decided and decides no stage, party or time.
Every string from the facts, the judgements, the record or the log is escaped and reaches no
script; every script is a module constant, and `render_operations` reads no clock, so the
same inputs give the same bytes. With scripts off both views show, one under the other; the
view control, the cutoff and the jump buttons are `hidden` until a script shows them.
"""

from __future__ import annotations

import re
import urllib.parse
from collections.abc import Mapping, Sequence
from datetime import datetime
from typing import TYPE_CHECKING

from fr.triage.activity import fact_line
from fr.triage.components import GRID_CSS, Linker, fold, page, when
from fr.triage.kanban import Board, Card, GatedCard, Member, cutoff_hidden_waves
from fr.triage.kanban_render import CSS as KANBAN_CSS
from fr.triage.kanban_render import SCRIPT as KANBAN_SCRIPT
from fr.triage.kanban_render import (
    activity_section,
    held_section,
    kanban_view,
    queue_section,
    quota_line,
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
    since_words,
)
from fr.triage.records import esc, issue_title, safe_url
from fr.triage.render import noun
from fr.triage.shell import Source, page_shell
from fr.triage.wave_queue import state_kind

if TYPE_CHECKING:
    from fr.triage.activity import Record
    from fr.triage.dwell import Ledger
    from fr.triage.page_notes import Note
    from fr.triage.quota import Budget
    from fr.triage.records import Records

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


def _member(member: Member, linker: Linker) -> str:
    link = linker.key_link(member.key, issue_title(member.title), member.url)
    return f'<li>{link} <span class="pill">{esc(member.stage)}</span></li>'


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
    and the gates that hold it; the card's hint when none of them does."""
    items = [f"<li>{esc(fact_line(f, now))}</li>" for f in row.facts]
    items += [_pr_ci(row.card), _queue_ci(row.card)]
    items += [_gate(g) for g in row.gates]
    said = "".join(i for i in items if i)
    if not said and row.card.hint:
        said = f"<li>{esc(row.card.hint)}</li>"
    return f'<ul class="now">{said}</ul>'


def _row(row: Row, linker: Linker, now: datetime) -> str:
    card = row.card
    bid = card.batch.id
    members = "".join(_member(m, linker) for m in card.members)
    return (
        f'<tr data-batch="{esc(bid)}">'
        f'<td class="batch" data-label="batch"><a class="name" href="#card-{esc(bid)}">'
        f'{esc(bid)}</a><span class="title">{esc(card.batch.title)}</span>'
        f'<ul class="members">{members}</ul></td>'
        f'<td class="progress" data-label="progress">{_strip(row)}</td>'
        f'<td class="now" data-label="now">{_now(row, now)}</td>'
        f'<td class="party" data-label="waits for">{esc(row.owner.words)}</td>'
        f'<td class="for" data-label="for">{esc(since_words(row.owner.since, now))}</td>'
        "</tr>"
    )


def _finished(others: Sequence[Card]) -> str:
    """The rest of the wave behind one closed line with their count (R7)."""
    if not others:
        return ""
    items = "".join(
        f'<li><a class="mono" href="#card-{esc(c.batch.id)}">{esc(c.batch.id)}</a> '
        f'<span class="pill">{esc(c.stage)}</span></li>'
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


def _wave(w: WaveFlow, linker: Linker, now: datetime) -> str:
    rows = "".join(_row(r, linker, now) for r in w.rows)
    table = (
        '<table class="grid stack flow"><thead><tr><th>batch</th><th>progress</th><th>now</th>'
        f"<th>waits for</th><th>for</th></tr></thead><tbody>{rows}</tbody></table>"
    )
    title = "No wave" if w.wave is None else f"Wave {w.wave}"
    return fold(
        f"flow-wave-{w.key}", title, None, table + _finished(w.others), open_=w.open,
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


def flow_view(flow: Flow, linker: Linker, now: datetime) -> str:
    """Flow (R5): a block per wave with a row, the gated PRs of no batch, and one line for the
    waves with no row, which links to History."""
    waves = "".join(_wave(w, linker, now) for w in flow.waves)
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
) -> str:
    """The Operations page: same inputs, same bytes. *record* is the activity record and
    *dwell* the ledger `write_board` observed at *rendered_at*: Flow dates its rows from them,
    and without either a time it would date is `unknown`. *doing* is each batch's facts with
    their ages (`activity.card_lines`) for the Kanban's cards; *activity* the newest
    `drive.log` entries, oldest first, which the page folds (`drive_log.digest`); *budget* the
    drive's last forge budget (the footer says
    it). *scope_args* are the words the copied commands carry; *refresh* the reload interval
    in seconds, 0 for none. *linker* and *records* are `records.forge_records`': an issue key
    the linker marks opens in the inspector."""
    linker = linker or Linker({}, {})
    flow = build_flow(board, record, dwell, rendered_at)
    hidden_waves = cutoff_hidden_waves((c for col in board.columns for c in col.cards), rendered_at)
    kanban = kanban_view(
        board, scope_args=scope_args, rendered_at=rendered_at, dwell=dwell, doing=doing,
        linker=linker,
    )  # fmt: skip
    body = (
        '<div class="views" id="views" role="group" aria-label="View" hidden>'
        '<button type="button" data-view="flow" aria-pressed="true">Flow</button>'
        '<button type="button" data-view="kanban" aria-pressed="false">Kanban</button></div>\n'
        f'<section class="view" id="flow"><h2>Flow</h2>{flow_view(flow, linker, rendered_at)}'
        "</section>\n"
        f'<section class="view" id="kanban"><h2>Kanban</h2>{kanban}</section>\n'
        f"{held_section(board.held, linker)}\n{queue_section(board)}\n"
        f"{wave_time_section(dwell, board, rendered_at, hidden_waves)}\n"
        f"{activity_section(activity)}"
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

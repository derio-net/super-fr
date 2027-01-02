"""The stages on Roadmap (spec 2027-01-batch-roadmap-lifecycle R4-R8, R15, R16): a card's main
stage and breakdown, its workstreams under their stages, and the Lifecycle view, which lists each
initiative once under its main stage beside the Priority view of the same cards. And a card's
links (R9-R14): what it waits on, its suggestions, what waits on it and how much, its overview
and its related work, each link with its state and evidence (`fr.triage.roadmap_links`).

Every text is escaped here, chart text included; the caller's pieces (a workstream's issue link,
a row's item attributes, its head) are markup it made safe. Same inputs, same bytes.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence

from fr.triage.components import fold, plural
from fr.triage.lifecycle import MERGED, STAGE, STAGES, Lifecycle, StageId, Workstream
from fr.triage.records import esc
from fr.triage.roadmap_links import INDEX_ONLY, Card, Dep, End, Reached
from fr.triage.shell import Source, source_html

SECTIONS_CSS = """
.pill.stage-exploring, .pill.stage-planned { background: transparent; color: var(--ink);
  border: 1px solid var(--muted); }
.pill.stage-building, .pill.stage-in-review { background: var(--live); }
.pill.stage-merged { background: var(--sev-3); }
.pill.stage-verified { background: var(--accent); }
.pill.stage-closed { background: var(--sev-4); }
.pill.stage-unknown { background: var(--sev-2); }
.ws-group h5 { margin: 6px 0 2px; font-size: .85rem; }
details.ws .ws-group ul { list-style: none; padding-left: 0; margin: 0 0 4px; max-width: none; }
.ws-group li { overflow-wrap: anywhere; padding: 1px 0; }
.ws-group .note { color: var(--muted); font-size: .85rem; }
.stage-head .count, .ws-group .count { font: 500 .8rem var(--mono); color: var(--muted);
  margin-left: 6px; }
.lc-tools { margin: 8px 0; }
.deps h5 { margin: 8px 0 2px; font-size: .85rem; }
.deps ul { list-style: none; padding-left: 0; margin: 0 0 4px; max-width: none; }
.deps li { overflow-wrap: anywhere; padding: 2px 0; }
.deps li:target { outline: 2px solid var(--accent); outline-offset: 2px; }
.deps .ev { display: block; color: var(--muted); font-size: .85rem; }
.deps .tag { white-space: nowrap; }
.pill.link-blocking { background: var(--sev-1); }
.pill.link-unknown { background: var(--sev-2); }
.pill.link-satisfied { background: var(--accent); }
.pill.link-proposed { background: transparent; color: var(--ink);
  border: 1px dashed var(--muted); }
"""
"""The stages' pills and what only the workstreams and the Lifecycle view have; a row shares
a card's box, head and breakdown styles (`roadmap_render.CSS`), and a workstreams control is
a `show-all` one (`SHOW_ALL_CSS`)."""

EXPAND = (
    '<p class="lc-tools"><button type="button" class="lc-expand" hidden>'
    "Expand all workstreams</button></p>"
)
"""Opens every initiative's workstreams in Lifecycle at once: hidden until its script shows it,
so with scripts off no control that does nothing shows."""

EXPAND_SCRIPT = """
(function () {
  var button = document.querySelector("button.lc-expand");
  if (!button) { return; }
  var panel = document.getElementById("lifecycle");
  var done = document.getElementById("lc-completed");
  var all = Array.prototype.slice.call(panel.querySelectorAll("details.ws"));
  // The lists it acts on: those whose row the filter bar shows, outside a closed section;
  // with none (every initiative shown completed, their section closed), the completed ones
  // shown, whose section a click opens. With no list shown, there is no control.
  function lists() {
    var shown = all.filter(function (d) {
      var row = d.closest("[data-item]");
      return !row || !row.hidden;
    });
    var seen = shown.filter(function (d) { return !done || done.open || !done.contains(d); });
    return seen.length ? seen : shown;
  }
  function expands() { return !lists().every(function (d) { return d.open; }); }
  function label() {
    button.hidden = !lists().length;
    button.textContent = expands() ? "Expand all workstreams" : "Collapse all workstreams";
  }
  button.addEventListener("click", function () {
    var open = expands(), these = lists();
    if (open && done && !done.open && these.some(function (d) { return done.contains(d); })) {
      done.open = true;
    }
    these.forEach(function (d) { d.open = open; });
    label();
  });
  // The lists' state as the reader, the page's memory and the filter bar leave it: at load,
  // once the remembered folds are applied, on every toggle and on every filter change.
  document.addEventListener("toggle", label, true);
  document.addEventListener("fr:filtered", label);
  document.addEventListener("DOMContentLoaded", label);
  label();
})();
"""
"""The expand control's script, a constant: its label says what a click does, from the lists'
real state; it sets `open`, which `FOLD_SCRIPT` never stores."""

NONE_SHOWN = '<p class="quiet" data-f-empty hidden>No initiative here matches the filters.</p>'
"""What a section says when the filter bar hides each of its items."""


def stage_pill(stage: StageId) -> str:
    return f'<span class="pill stage-{stage}">{esc(STAGE[stage].name)}</span>'


def breakdown(lc: Lifecycle) -> str:
    """How many workstreams are at each stage (R4), and what is unknown could change the main
    stage when the known ones decided it (R3). A list not read in full says so, and is never
    "no workstream"."""
    parts = [f"{n} {STAGE[s].name.lower()}" for s, n in lc.breakdown()]
    if parts:
        parts[0] = f"workstreams: {parts[0]}"
    could = lc.phase in ("under-way", "not-started")
    if could and lc.unknown:
        parts[-1] += f"; {plural(lc.unknown, 'unknown workstream')} could change it"
    if not lc.complete:
        unread = "its list was not read in full" + (", so more could change it" if could else "")
        parts[-1:] = [f"{parts[-1]}; {unread}"] if parts else [unread]
    text = " · ".join(parts) if parts else "no workstream"
    return f'<span class="breakdown">{esc(text)}</span>'


def unrecorded(lc: Lifecycle) -> str:
    """R8: how many workstreams verification is merely not recorded for."""
    n = sum(w.merged == "unrecorded" for w in lc.workstreams)
    if not n:
        return ""
    return (
        f'<p class="quiet">{esc(MERGED["unrecorded"][1]).capitalize()} for '
        f"{n} of its workstreams.</p>"
    )


def workstream_list(lc: Lifecycle, id_: str, link: Callable[[Workstream], str]) -> str:
    """Every workstream under its stage (R4): its issue (*link*), what its stage rests on, and
    whether it is parked, behind a control of its own, remembered (`data-remember`)."""
    if not lc.workstreams:
        return ""
    groups = []
    for stage in STAGES:
        held = [w for w in lc.workstreams if w.stage == stage.id]
        if not held:
            continue
        items = "".join(
            f"<li>{link(w)}"
            + (f' <span class="note">{esc(w.note)}</span>' if w.note else "")
            + (' <span class="tag">parked</span>' if w.parked else "")
            + "</li>"
            for w in held
        )
        groups.append(
            f'<div class="ws-group" data-stage="{stage.id}"><h5>{esc(stage.name)} '
            f'<span class="count">{len(held)}</span></h5><ul>{items}</ul></div>'
        )
    return (
        f'<details id="{esc(id_)}" class="ws show-all" data-remember><summary>Workstreams: '
        f"{len(lc.workstreams)}</summary>{''.join(groups)}</details>"
    )


LINK_STATES = {
    "blocking": "blocking", "unknown": "unknown", "satisfied": "satisfied", "proposed": "suggested",
}  # fmt: skip
"""How a link's state reads (R9, R10): `fr.epic.links` calls a suggestion `proposed`."""

VERBS = {
    "waits": "needs", "suggested": "may need", "overview": "is part of",
    "related": "is related to",
}  # fmt: skip


def _evidence(dep: Dep) -> str:
    """R11: its reason and the decision that confirmed it, or that it is a suggestion, or that
    a Needs column declares it, or what a published index says; where it was read; what its
    state rests on; and, satisfied, what its work still owes or does not record."""
    said: list[str] = []
    if dep.declared == "needs":
        said.append("declared in the chart's Needs column")
    elif dep.declared == "index-needs":
        said.append(f"declared in the Needs of {esc(dep.where)}, which gives no reason")
    elif dep.declared == "index":
        what = {"waits": "a prerequisite", "suggested": "a suggestion"}.get(dep.group, dep.group)
        said.append(f"{what} in {esc(dep.where)}, which gives no reason")
    else:
        if dep.reason:
            said.append(f"why: {esc(dep.reason)}")
        if dep.decision is not None:
            text = f": {esc(dep.decision[1])}" if dep.decision[1] else ", which the chart lacks"
            said.append(f"confirmed by decision {esc(dep.decision[0])}{text}")
        elif dep.group == "suggested":
            said.append("a suggestion: no decision confirms it")
    if dep.declared in ("row", "needs"):
        said.append(source_html(Source(f"read from {dep.where}, branch", dep.at)))
    if dep.state in ("satisfied", "blocking", "unknown"):
        said.append(f"rests on: {esc(dep.cause)}")
    said += [esc(owed) for owed in dep.owes]
    return " · ".join(said)


FINISHED = "its work is finished"
"""What a link of finished work says in place of its state: it holds nothing (R9, R15)."""


def link_row(
    dep: Dep,
    row_id: str,
    end: Callable[[End], str],
    *,
    evidence: bool = True,
    finished: bool = False,
) -> str:
    """One link: its state (a suggestion reads as one whatever its state; a link of
    *finished* work says so instead), both ends (*end*) and, with *evidence*, its evidence
    (R9-R11); a row on another card than its dependent's links to the row that has it."""
    pill = ""
    if finished:
        pill = f'<span class="tag">{FINISHED}</span> '
    elif dep.group == "suggested":
        pill = f'<span class="pill link-proposed">{LINK_STATES["proposed"]}</span> '
    elif dep.state is not None:
        pill = f'<span class="pill link-{esc(dep.state)}">{LINK_STATES[dep.state]}</span> '
    head = f"{pill}{end(dep.dependent)} {VERBS[dep.group]} {end(dep.prerequisite)}"
    ident = f' id="{esc(row_id)}"' if row_id else ""
    if evidence:
        return f'<li{ident}>{head}<span class="ev">{_evidence(dep)}</span></li>'
    return f'<li{ident}>{head} · <a href="#{esc(dep.id)}">its evidence</a></li>'


def _state_list(rows: Sequence[str], done: Sequence[str], id_: Callable[[], str], what: str) -> str:
    """Blocking and unknown rows first, the satisfied ones behind a control of their own (R9),
    whose id is taken (*id_*) only when it is there."""
    out = f"<ul>{''.join(rows)}</ul>" if rows else ""
    if done:
        out += (
            f'<details id="{esc(id_())}" class="show-all" data-remember><summary>Satisfied '
            f"{esc(what)}: {len(done)}</summary><ul>{''.join(done)}</ul></details>"
        )
    return out


def claim(text: str, card: Card, more: str = "") -> str:
    """*text*, a claim that nothing is linked (nothing waits, nothing is waited on), then
    *more*: the one wording of every such claim (R13). It is said of the charts that were read
    whenever one that could hold the link was not: its own chart when which one that is is
    ambiguous, and every other chart of the scope that was not read, a whole branch included;
    its own chart file, which its card says apart, is left out (`Card.elsewhere`); and every
    member of its group that cannot be identified. Of a card that identifies nothing, it is
    not known (`Card.unknown`)."""
    if card.unknown:
        return f"Not known: {'; '.join(card.unknown)}."
    limits = ["which chart is its own is ambiguous"] if card.ambiguous else []
    if card.elsewhere:
        limits.append(f"not read: {'; '.join(card.elsewhere)}")
    if card.unidentified:
        limits.append(f"not identified: {'; '.join(card.unidentified)}")
    if not limits:
        return f"{text}{more}."
    return f"{text} in the charts that were read{more}; {'; '.join(limits)}."


def waits_on_nothing(card: Card) -> str:
    """What a card whose workstreams wait on no recorded link says: not known when its own
    links were not read or which chart is its own is ambiguous, else the `claim`."""
    if card.unread:
        return "Not known: its links were not read."
    if card.ambiguous:
        return "Not known here: which chart is its own is ambiguous."
    return claim("It waits on nothing that is recorded", card)


NO_ONE_WAITS = "No unfinished workstream of another initiative waits on its work"
"""The claim that nothing of another initiative waits on a card's work (R12, R13)."""

OTHERS = "of other initiatives"
"""Whose workstreams the impact counts (R12, R19): never the card's own."""


def _impact(
    card: Card, fold: Callable[[], str], end: Callable[[End], str], named: Callable[[str], str]
) -> str:
    """R12: how many unfinished workstreams of other initiatives wait on its unfinished work,
    how many directly, the initiatives they belong to, what waits only through a link of
    unknown state, each of them on request (*fold*); and how many of its own wait on others of
    its own."""
    impact = card.impact
    n, m = len(impact.waiting), len(impact.unknown)
    if n:
        text = esc(
            f"1 unfinished workstream of another initiative waits on its work, {impact.direct} "
            "directly" if n == 1
            else f"{n} unfinished workstreams {OTHERS} wait on its work, {impact.direct} directly"
        )  # fmt: skip
        if impact.initiatives:
            text += f", of {', '.join(named(a) for a in impact.initiatives)}"
        if m:
            text += esc(f"; {m} more may, through a link of unknown state")
        text += "."
    elif card.unknown:  # "Not known" takes the subject: what may wait is a sentence of its own
        text = esc(claim(NO_ONE_WAITS, card))
        if m:
            text += esc(
                " 1 unfinished workstream of another initiative may wait on its work" if m == 1
                else f" {m} unfinished workstreams {OTHERS} may wait on its work"
            ) + ", through a link of unknown state."  # fmt: skip
    else:
        more = f"; {m} more may, through a link of unknown state" if m else ""
        text = esc(claim(NO_ONE_WAITS, card, more))
    own, may = impact.own, impact.own_unknown
    if own:
        text += esc(f" {own} of its own workstreams {'waits' if own == 1 else 'wait'} on others "
                    "of its own" + (f"; {may} more may, through a link of unknown state" if may
                                    else "") + ".")  # fmt: skip
    elif may:
        text += esc(f" {may} of its own workstreams may wait on others of its own, through a link "
                    "of unknown state.")  # fmt: skip
    out = f'<p class="impact">{text}</p>'
    if n or m:

        def item(r: Reached) -> str:
            return f"<li>{end(r.end)} · {'directly' if r.direct else 'through others'}</li>"

        items = "".join(map(item, impact.waiting))
        if m:
            items += (
                "<li>Through a link of unknown state:<ul>"
                + "".join(map(item, impact.unknown))
                + "</ul></li>"
            )
        out += (
            f'<details id="{esc(fold())}" class="show-all" data-remember><summary>'
            f"Workstreams {OTHERS} waiting: {n + m}</summary><ul>{items}</ul></details>"
        )
    return out


def dependencies(
    card: Card,
    anchor: str,
    fold: Callable[[str], str],
    end: Callable[[End], str],
    named: Callable[[str], str],
) -> str:
    """A card's links (R9-R14): what its workstreams wait on, blocking and unknown first and
    the satisfied ones behind a control; its suggestions apart; the links of its finished work
    apart; what waits on its work and how much; its overview and related work under their own
    names. *fold* makes the id of a control from a base unique on the page, *end* shows an end
    of a link, *named* links to a card by its anchor."""
    out = ['<div class="deps">']
    if card.index is not None:
        out.append(
            f'<p class="quiet">Its links are read from the published index on '
            f"{esc(card.index)}, as its chart was not read: {esc(INDEX_ONLY)}.</p>"
        )
    out += [f'<p class="unknown">Its links were not read: {esc(why)}.</p>' for why in card.unread]
    if card.unknown:
        out.append(
            f'<p class="unknown">Its links are not known: {esc("; ".join(card.unknown))}.</p>'
        )
    out += [
        f'<p class="unknown">Which chart is its own is ambiguous, so its links are not known '
        f"here: {esc(why)}.</p>"
        for why in card.ambiguous
    ]
    if not (
        card.waits_on or card.suggested or card.finished or card.waiting or card.overview
        or card.related or card.impact.unknown or card.impact.own or card.impact.own_unknown
    ):  # fmt: skip
        if not (card.unread or card.ambiguous or card.unknown):
            said = "Nothing waits on it, and it waits on nothing that is recorded"
            out.append(f"<p>{esc(claim(said, card))}</p>")
        return "".join(out) + "</div>"
    rows = [link_row(d, i, end) for i, d in card.waits_on if d.state != "satisfied"]
    done = [link_row(d, i, end) for i, d in card.waits_on if d.state == "satisfied"]
    out.append("<h5>Waits on</h5>")
    out.append(
        _state_list(rows, done, lambda: fold(f"{anchor}-satisfied"), "prerequisites")
        or f"<p>{esc(waits_on_nothing(card))}</p>"
    )
    if card.suggested:
        out.append(
            '<h5>Suggested</h5><p class="quiet">Suggestions: they never block, and nothing '
            "waits on them.</p>"
            f"<ul>{''.join(link_row(d, i, end) for i, d in card.suggested)}</ul>"
        )
    if card.finished:
        out.append(
            '<h5>Of finished work</h5><p class="quiet">Its work at these links is finished: '
            "they hold none of its work.</p>"
            f"<ul>{''.join(link_row(d, i, end, finished=True) for i, d in card.finished)}</ul>"
        )
    out.append(
        "<h5>Waiting on this</h5>" + _impact(card, lambda: fold(f"{anchor}-waiting"), end, named)
    )
    rows = [link_row(d, "", end, evidence=False) for d in card.waiting if d.state != "satisfied"]
    done = [link_row(d, "", end, evidence=False) for d in card.waiting if d.state == "satisfied"]
    if rows or done:
        out.append(_state_list(rows, done, lambda: fold(f"{anchor}-waiting-satisfied"), "links"))
    for title, deps in (("Overview", card.overview), ("Related", card.related)):
        if deps:
            out.append(f"<h5>{title}</h5><ul>{''.join(link_row(d, '', end) for d in deps)}</ul>")
    out.append("</div>")
    return "".join(out)


Row = tuple[str, StageId, str]
"""One initiative in Lifecycle: its anchor, its main stage and its row's markup."""


def lifecycle_row(anchor: str, attrs: str, head: str, body: str) -> str:
    """One initiative in Lifecycle: *attrs* are its card's item attributes, so the filter bar
    hides both or neither and counts it once (R6, R15)."""
    return (
        f'<div class="lc-row" id="lc-{esc(anchor)}" {attrs}><div class="lc-head">{head}</div>'
        f"{body}</div>"
    )


def lifecycle_view(open_: Sequence[Row], completed: Sequence[Row]) -> str:
    """R5: each initiative that is not completed once, under its main stage in the order of
    the stages, each stage a group the filter bar hides when it shows none; the completed ones
    in a section that starts closed."""
    groups = []
    for stage in STAGES:
        held = [markup for _, s, markup in open_ if s == stage.id]
        if held:
            groups.append(
                f'<div class="stage-group" data-stage="{stage.id}"><h3 class="stage-head">'
                f'{esc(stage.name)}<span class="count">{len(held)}</span></h3>'
                f"{''.join(held)}</div>"
            )
    lede = (
        '<p class="lede">Each initiative under its main stage: the least advanced of its '
        "workstreams under way, else the earliest not started. Stage is progress, not rank."
        "</p>"
    )
    out = [lede, EXPAND]
    if open_:
        out.append(f'<div class="lc-open">{NONE_SHOWN}{"".join(groups)}</div>')
    elif completed:
        out.append('<p class="empty">Every initiative is completed.</p>')
    if completed:
        out.append(
            fold(
                "lc-completed",
                "Completed",
                len(completed),
                '<p class="lede">Nothing of these is open or unknown.</p>'
                + NONE_SHOWN
                + "".join(markup for _, _, markup in completed),
                heading="h3",
                items=[a for a, _, _ in completed],
                filtered=True,
            )  # fmt: skip
        )
    return "".join(out)

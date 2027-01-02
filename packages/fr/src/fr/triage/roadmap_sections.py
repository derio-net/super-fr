"""The stages on Roadmap (spec 2027-01-batch-roadmap-lifecycle R4-R8, R15, R16): a card's main
stage and breakdown, its workstreams under their stages, and the Lifecycle view, which lists each
initiative once under its main stage beside the Priority view of the same cards.

Every text is escaped here, chart text included; the caller's pieces (a workstream's issue link,
a row's item attributes, its head) are markup it made safe. Same inputs, same bytes.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence

from fr.triage.components import fold, plural
from fr.triage.lifecycle import MERGED, STAGE, STAGES, Lifecycle, StageId, Workstream
from fr.triage.records import esc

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

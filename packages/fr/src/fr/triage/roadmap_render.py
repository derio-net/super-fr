"""The Roadmap page (spec 2027-01-batch-roadmap-priority R1, R5-R11, R13-R16, R18), written
by `fr triage overview`: one card per initiative (`fr.triage.roadmap`), ranked ones grouped
by rank, then the unranked ones, then the completed ones in a section that starts closed.

A card shows first what a reader scans for (rank, title, progress, main stage, parking and
counts), then the reason for the rank and how to start, the assessment and the evidence on
lines of their own, what is unknown and why, the issues it shares, the epic it is part of, its
links (spec 2027-01-batch-roadmap-lifecycle R9-R14, `fr.triage.roadmap_links`), its
workstreams by stage and its issues: the open ones first, the closed ones behind a control.
The cards are the Priority view; the Lifecycle view lists the same initiatives under their main
stages (spec 2027-01-batch-roadmap-lifecycle R5, `fr.triage.roadmap_sections`), and the filter
bar acts on both. Every text from a chart, the ranking and the facts is escaped; only the
ranking's `why` and `start` and a parked issue's `detail` are marked up, as `inline` does. Same
inputs, same bytes: the ages of the dates are the browser's (`AGE_SCRIPT`).
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
from datetime import datetime

from fr.issue_relations import QualifiedIssue
from fr.triage.charts import RepoCharts
from fr.triage.components import (
    PILL_CSS,
    REPORT_CSS,
    TAG_CSS,
    Linker,
    fold,
    plural,
    show_all,
    skew_banner,
    tab_set,
    unique_id,
)
from fr.triage.filters import FILTER_CSS, FILTER_SCRIPT, Dimension, View, filter_bar, item_attrs
from fr.triage.lifecycle import STAGES, Lifecycle, Workstream, pr_ref
from fr.triage.model import Facts, Feature, Judgements
from fr.triage.page_notes import Note, sentence, warning_lines
from fr.triage.records import esc, forge_records, inline, issue_title
from fr.triage.roadmap import Initiative, Member
from fr.triage.roadmap_links import FILTER, End, Links
from fr.triage.roadmap_sections import (
    EXPAND_SCRIPT,
    NONE_SHOWN,
    SECTIONS_CSS,
    Row,
    breakdown,
    dependencies,
    lifecycle_row,
    lifecycle_view,
    stage_pill,
    unrecorded,
    workstream_list,
)
from fr.triage.shell import Source, page_shell, source_html

SHOWN = 5
"""The open issues a card lists before "Show all" (R16)."""

PROGRESS = (
    ("open", "open"), ("awaiting-design", "awaiting design"), ("unknown", "unknown"),
    ("completed", "completed"),
)  # fmt: skip
DIMS = (
    Dimension("progress", "Progress", PROGRESS),
    Dimension("stage", "Stage", tuple((s.id, s.name) for s in STAGES)),
    Dimension("dependency", "Dependency", FILTER),
    Dimension("ranking", "Ranking", (("ranked", "ranked"), ("unranked", "unranked"))),
    Dimension("parking", "Parking", (("parked", "parked"), ("not-parked", "not parked"))),
    Dimension("source", "Source", (("epic", "epic"), ("chart", "chart"), ("group", "group"))),
)
"""Roadmap's filters (R15). An initiative that is both an epic and a chart carries both; its
stage is its main stage, and its dependency each value of `roadmap_links.FILTER` it has (spec
2027-01-batch-roadmap-lifecycle R15)."""

VIEWS = (
    View("Parked", (("parking", ("parked",)),)),
    View("Unranked", (("ranking", ("unranked",)),)),
)

CSS = (
    REPORT_CSS
    + TAG_CSS
    + PILL_CSS
    + FILTER_CSS
    + SECTIONS_CSS
    + """
.rank-head, .stage-head { margin: 16px 0 4px; font-size: 1rem; }
.rank-head .tie { color: var(--muted); font-weight: 400; }
article.init, .lc-row { background: var(--surface); border: 1px solid var(--line);
  border-left: 4px solid var(--live); border-radius: 6px; margin: 6px 0; padding: 8px 12px;
  font-size: .9rem; }
.lc-row { margin: 4px 0; padding: 6px 12px; }
article.init[data-f-progress="awaiting-design"], .lc-row[data-f-progress="awaiting-design"] {
  border-left-color: var(--line); }
article.init[data-f-progress="unknown"], .lc-row[data-f-progress="unknown"] {
  border-left-color: var(--sev-2); }
article.init[data-f-progress="completed"], .lc-row[data-f-progress="completed"] {
  border-left-color: var(--accent); }
article.init[data-f-parking="parked"], .lc-row[data-f-parking="parked"] {
  border-left-color: var(--muted); }
article.init:target, article.init:has(> .alias:target) { outline: 2px solid var(--accent);
  outline-offset: 2px; }
.alias { display: block; scroll-margin-top: 9px; }
.init-head, .lc-head { display: flex; flex-wrap: wrap; gap: 2px 10px; align-items: baseline; }
.init-head h4, .lc-head .lc-title { margin: 0; font-size: 1rem; font-weight: 600;
  flex: 0 1 auto; min-width: 0; overflow-wrap: anywhere; }
.init-head .counts, .breakdown { color: var(--muted); font-size: .85rem; overflow-wrap: anywhere; }
.init p { margin: 4px 0; overflow-wrap: anywhere; }
.init p.when { max-width: none; }
@media (min-width: 900px) {
  .init-body { display: grid; grid-template-columns: minmax(0, 62ch) minmax(0, 1fr);
    column-gap: 32px; }
}
.init .of, .init .when { color: var(--muted); font-size: .85rem; }
.init ul, .init ol { margin: 4px 0; padding-left: 1.2em; max-width: 55ch; }
.init li { overflow-wrap: anywhere; }
.init ul.cards { list-style: none; padding-left: 0; }
.init .unknown { border-left: 3px solid var(--sev-2); padding-left: 8px; }
.pill.prog-open { background: var(--live); }
.pill.prog-awaiting-design, .pill.parked { background: transparent; color: var(--ink);
  border: 1px solid var(--muted); }
.pill.prog-unknown { background: var(--sev-2); }
.pill.prog-completed { background: var(--accent); }
"""
)

# The rank and stage headings follow the items the filter bar shows (R15): a rank or a stage
# with none shown is hidden with its heading. Then the Lifecycle view's expand control. A
# constant.
SCRIPT = (
    """
(function () {
  document.addEventListener("fr:filtered", function () {
    Array.prototype.forEach.call(document.querySelectorAll("div.rank-group, div.stage-group"),
      function (g) {
        g.hidden = !Array.prototype.some.call(g.querySelectorAll("[data-item]"),
          function (c) { return !c.hidden; });
      });
  });
})();
"""
    + EXPAND_SCRIPT
)

FIXED_IDS = ("priority", "lifecycle", "tab-priority", "tab-lifecycle", "ranked", "unranked",
             "completed", "lc-completed")  # fmt: skip
"""The ids of the page's views and sections, which no control of a card may take."""

EMPTY = (
    '<p class="empty">No initiative yet. An initiative is an entry under <code>features:</code> '
    "in the ranking (<code>judgements.yaml</code>), a published epic, or a chart on the chart "
    "branch. Rank one with the <code>fr-triage</code> skill; chart one with "
    "<code>fr epic create</code>.</p>"
)


def _repo_name(repo: str) -> str:
    return repo.rpartition("/")[2]


class _Card:
    """What every card of one page shares: its links, the titles and anchors of the others."""

    def __init__(
        self,
        facts: Facts,
        judgements: Judgements,
        found: Sequence[Initiative],
        lifecycles: Mapping[str, Lifecycle],
        links: Links,
        linker: Linker,
    ) -> None:
        self.facts = facts
        self.judgements = judgements
        self.lifecycles = lifecycles
        self.links = links
        self.linker = linker
        self.titles = {QualifiedIssue(i.repo, i.number): i.title for i in facts.issues}
        self.by_anchor = {i.anchor: i for i in found}
        self.by_issue = {i.issue: i for i in found if i.issue is not None}
        self.used: set[str] = {
            *FIXED_IDS, *links.ids, *(i.anchor for i in found), *(f"lc-{i.anchor}" for i in found),
            *(i.alias for i in found if i.alias),
        }  # fmt: skip

    def fold(self, base: str) -> str:
        """The id of a control of a card or a row: *base*, unless the page holds it already, as
        an anchor, a row, a link or another control (`unique_id`, in the page's one set)."""
        return unique_id(base, self.used)

    def issue_link(self, issue: QualifiedIssue, key: str) -> str:
        return self.linker.key_link(key, url=self.linker.href(issue.repo, issue.number))

    def named(self, ini: Initiative) -> str:
        """The link to *ini*'s own issue; empty with none."""
        return self.issue_link(ini.issue, ini.key) if ini.issue and ini.key else ""

    def card_link(self, ini: Initiative) -> str:
        return f'<a href="#{esc(ini.anchor)}">{issue_title(ini.title)}</a>'

    def member(self, m: Member) -> str:
        key = self.issue_link(m.issue, m.key) if m.issue is not None else esc(m.key)
        title = self.titles.get(m.issue) if m.issue is not None else None
        tags = ""
        if m.state == "unknown":
            tags += ' <span class="tag">unknown</span>'
        if m.parked:
            tags += ' <span class="tag">parked</span>'
        return f"<li>{key}{f' {issue_title(title)}' if title is not None else ''}{tags}</li>"

    def workstream(self, w: Workstream) -> str:
        """A workstream's issue with its title, or the sub-feature with no issue; the card of
        an epic that has one (R6)."""
        if w.issue is None:
            return f"<code>{esc(w.key)}</code> no issue yet"
        title = self.titles.get(w.issue)
        out = self.issue_link(w.issue, w.key) + (f" {issue_title(title)}" if title else "")
        if w.card is not None and (card := self.by_anchor.get(w.card)) is not None:
            out += f" · {self.card_link(card)}"
        return out

    def end(self, end: End, here: str) -> str:
        """One end of a link (R9): what its chart or index calls it, its issue, its stage and
        parking, and the card of the initiative it belongs to when that is not *here*."""
        name = f"<code>{esc(end.label)}</code>"
        if end.issue is not None and end.ref is not None:
            link = self.issue_link(end.issue, end.ref)
            name = link if end.label == end.ref else f"{name} {link}"
        stream = end.stream
        if stream is not None:
            name += f" {stage_pill(stream.stage)}"
            if stream.parked:
                name += ' <span class="tag">parked</span>'
        owner = self.by_anchor.get(end.owner) if end.owner is not None else None
        if owner is None and end.issue is None:
            name += ' <span class="tag">no initiative</span>'
        elif owner is not None and owner.anchor != here:
            name += f" · {self.card_link(owner)}"
        return name

    def attrs(self, ini: Initiative) -> str:
        """The item attributes its card and its Lifecycle row both carry (R6, R15)."""
        search = [ini.title, *(f"{e.title} {e.why} {e.start}" for e in ini.entries)]
        for m in ini.members:
            search += [m.key, self.titles.get(m.issue, "") if m.issue is not None else ""]
        if ini.chart is not None:
            search.append(ini.chart[1])
        if ini.key is not None:
            search.append(ini.key)
        return item_attrs(
            ini.anchor, " ".join(search),
            {"progress": [ini.progress], "stage": [self.lifecycles[ini.anchor].stage],
             "ranking": ["ranked" if ini.entries else "unranked"],
             "dependency": self.links.cards[ini.anchor].values(),
             "parking": ["parked" if ini.parking else "not-parked"],
             "source": [s for s, _ in DIMS[5].values if s in ini.sources]},
        )  # fmt: skip

    def __call__(self, ini: Initiative) -> str:
        lc = self.lifecycles[ini.anchor]
        why = [
            self.of(ini), self.not_completed(ini), self.entries(ini), self.parking(ini),
            self.unknown(ini), *(f'<p class="quiet">{esc(sentence(n))}</p>' for n in ini.notes),
            unrecorded(lc),
        ]  # fmt: skip
        facts = [
            self.evidence(ini), self.related(ini),
            dependencies(
                self.links.cards[ini.anchor], ini.anchor, self.fold,
                lambda e: self.end(e, ini.anchor), lambda a: self.card_link(self.by_anchor[a]),
            ),
            self.workstreams(lc, ini.anchor), self.issues(ini),
        ]  # fmt: skip
        parts = [
            self.head(ini), f'<div class="init-body"><div class="init-why">{"".join(why)}</div>',
            f'<div class="init-facts">{"".join(facts)}</div></div>',
        ]  # fmt: skip
        alias = f'<span id="{esc(ini.alias)}" class="alias"></span>' if ini.alias else ""
        body = alias + "".join(parts)
        return f'<article class="init" id="{esc(ini.anchor)}" {self.attrs(ini)}>{body}</article>'

    def row(self, ini: Initiative) -> Row:
        """Its row in Lifecycle: rank, title, main stage, parking and breakdown, a link to its
        card, and its workstreams by stage (R5, R7)."""
        lc = self.lifecycles[ini.anchor]
        rank = f"rank {ini.rank}" if ini.rank is not None else "unranked"
        parked = ' <span class="pill parked">parked</span>' if ini.parking else ""
        head = (
            f'<span class="tag">{rank}</span>'
            f'<span class="lc-title">{issue_title(ini.title)}</span>'
            f"<span>{stage_pill(lc.stage)}{parked}</span>{breakdown(lc)}"
            f'<a href="#{esc(ini.anchor)}" aria-label="card of {esc(ini.title or ini.anchor)}">'
            "card</a>"
        )
        body = self.workstreams(lc, f"lc-{ini.anchor}")
        return ini.anchor, lc.stage, lifecycle_row(ini.anchor, self.attrs(ini), head, body)

    def workstreams(self, lc: Lifecycle, base: str) -> str:
        """Its workstreams by stage, behind a control whose id is *base* `-ws` when free."""
        return (
            workstream_list(lc, self.fold(f"{base}-ws"), self.workstream) if lc.workstreams else ""
        )

    def head(self, ini: Initiative) -> str:
        rank = f"rank {ini.rank}" if ini.rank is not None else "unranked"
        progress = dict(PROGRESS)[ini.progress]
        parked = ' <span class="pill parked">parked</span>' if ini.parking else ""
        lc = self.lifecycles[ini.anchor]
        return (
            f'<div class="init-head"><span class="tag">{rank}</span>'
            f"<h4>{issue_title(ini.title)}</h4>"
            f'<span><span class="pill prog-{ini.progress}">{progress}</span> '
            f"{stage_pill(lc.stage)}{parked}</span>"
            f'<span class="counts">{esc(self.counts(ini))}</span>{breakdown(lc)}</div>'
        )

    @staticmethod
    def counts(ini: Initiative) -> str:
        """R11: closed, open, unknown and unissued, a zero left out; never a number for a list
        that was not read in full. The progress pill says when it awaits design."""
        states: Counter[str] = Counter(m.state for m in ini.members)
        parts = [f"{states[s]} {s}" for s in ("closed", "open", "unknown") if states[s]]
        if ini.unissued:
            parts.append(f"{plural(len(ini.unissued), 'sub-feature')} with no issue yet")
        text = ", ".join(parts)
        if not ini.listed_in_full and (ini.issue is not None or ini.progress == "unknown"):
            what = "child list" if ini.issue is not None else "sub-features"
            return f"{what} not collected" + (f"; listed: {text}" if text else "")
        if not text and ini.progress == "unknown":
            return "no issue and no sub-feature known"
        return text or "no issue and no sub-feature"

    def of(self, ini: Initiative) -> str:
        parts = []
        if ini.issue is not None:
            parts.append(f"epic {self.named(ini)}")
        if ini.chart is not None:
            closed = " (recorded closed)" if ini.chart_closed else ""
            parts.append(f"chart <code>{esc(ini.chart[1])}</code>{closed}")
        if not parts:
            parts.append("a group of issues")
        return f'<p class="of">{" · ".join(parts)}</p>'

    def not_completed(self, ini: Initiative) -> str:
        """R12: why an initiative with nothing open is still not completed; a gate its epic's
        own merged work holds is named whatever else is open (R8), as no workstream shows it."""
        if ini.progress == "completed":
            return ""
        done = ini.progress == "open" and not any(m.state == "open" for m in ini.members)
        why = []
        if done and ini.issue is not None and ini.epic_state == "open":
            why.append(f"its epic issue {self.named(ini)} is still open")
        if done and ini.unissued and not ini.chart_closed:
            n = len(ini.unissued)
            why.append(f"{plural(n, 'sub-feature')} {'has' if n == 1 else 'have'} no issue yet")
        if done and ini.issue is None and ini.chart is not None and not ini.chart_closed:
            why.append("its chart is not recorded closed")
        issues = {m.key: m.issue for m in ini.members}
        if ini.key is not None:
            issues[ini.key] = ini.issue
        for key, work in ini.owed:
            if not done and key != ini.key:
                continue
            issue = issues.get(key)
            link = self.issue_link(issue, key) if issue is not None else esc(key)
            repo = issue.repo if issue is not None else ""
            prs = ", ".join(pr_ref(pr, repo) for pr, _ in work.held)
            why.append(
                f"the merged work of {link} ({esc(prs)}) still owes {esc(', '.join(work.gates))}"
            )
        why += [
            f"its nested card {self.card_link(self.by_anchor[a])} is not completed"
            for a in ini.waits_on
            if done
        ]
        return f'<p class="not-done">Not completed: {"; ".join(why)}.</p>' if why else ""

    def assessed(self, entry: Feature) -> str:
        """R8: the entry's own date, else the ranking's, else that there is none."""
        if entry.assessed_at is not None:
            return f'<p class="when">{source_html(Source("Assessed", entry.assessed_at))}</p>'
        ranked_at = self.judgements.ranked_at
        if ranked_at is None:
            return '<p class="when">No assessment date of its own, and the ranking has none.</p>'
        said = Source("No assessment date of its own; the ranking is dated", ranked_at)
        return f'<p class="when">{source_html(said)}</p>'

    def reasons(self, entry: Feature) -> str:
        why = (
            f'<p class="why"><b>Why</b> {inline(entry.why, self.linker)}</p>'
            if entry.why
            else '<p class="why quiet">No reason recorded.</p>'
        )
        start = (
            f'<p class="start"><b>Start</b> {inline(entry.start, self.linker)}</p>'
            if entry.start
            else ""
        )
        return why + start

    def entries(self, ini: Initiative) -> str:
        if not ini.entries:
            return '<p class="why quiet">Nobody has ranked it yet.</p>'
        if len(ini.entries) == 1:
            return self.reasons(ini.entries[0]) + self.assessed(ini.entries[0])
        items = "".join(
            f"<li><b>Rank {e.rank}</b> · {esc(e.title)}{self.reasons(e)}{self.assessed(e)}</li>"
            for e in ini.entries
        )
        return f'<p>The ranking names it more than once.</p><ol class="entries">{items}</ol>'

    def parking(self, ini: Initiative) -> str:
        """R10: which of the two parks it, with each entry's reason or the parked issues and
        their recorded detail; and, when its epic's own issue is judged parked (tracking
        only), that this never parks it."""
        out = []
        own = self.judgements.issues.get(ini.key) if ini.key is not None else None
        if own is not None and own.kind == "parked":
            out.append(
                f'<p class="quiet">Its epic issue {self.named(ini)} is judged '
                "parked, which never parks the initiative: its own issues decide.</p>"
            )
        parking = ini.parking
        if parking is None:
            return "".join(out)
        for entry, reason in parking.reasons:
            whose = f" (rank {entry.rank}, {esc(entry.title)})" if len(ini.entries) > 1 else ""
            out.append(
                f'<p class="parked-why"><b>Parked</b> by its ranking{whose}: {esc(reason)}</p>'
            )
        if parking.issues:
            rows = "".join(
                f"<li>{self.issue_link(m.issue, m.key) if m.issue else esc(m.key)} "
                f"{inline(self.judgements.issues[m.key].detail, self.linker)}</li>"
                for m in parking.issues
            )
            out.append(
                '<p class="parked-why"><b>Parked:</b> every open issue is judged parked</p>'
                f"<ul>{rows}</ul>"
            )
        return "".join(out)

    @staticmethod
    def unknown(ini: Initiative) -> str:
        reasons = list(dict.fromkeys([*ini.problems, *ini.unknown]))
        if not reasons:
            return ""
        items = "".join(f"<li>{esc(r)}</li>" for r in reasons)
        return f'<div class="unknown"><p><b>Unknown</b></p><ul>{items}</ul></div>'

    def evidence(self, ini: Initiative) -> str:
        """R9: when the issue states were collected and the chart branch's commit, apart from
        the assessment."""
        parts = []
        if ini.issue is not None or ini.members:
            parts.append(source_html(Source("Issue states collected", self.facts.collected_at)))
        if ini.chart_read_at is not None:
            parts.append(source_html(Source("chart branch", ini.chart_read_at)))
        return f'<p class="when">{" · ".join(parts)}</p>' if parts else ""

    def related(self, ini: Initiative) -> str:
        """R14: the issues it shares with another card, and the epic it is part of."""
        out = []
        for shared in ini.shares:
            other = self.by_anchor[shared.anchor]
            keys = ", ".join(self.issue_link(n.issue, n.key) for n in shared.issues)
            out.append(f'<p class="shares">Shares {keys} with {self.card_link(other)}</p>')
        for parent in ini.part_of:
            card = self.by_issue.get(parent.issue)
            link = self.card_link(card) if card else self.issue_link(parent.issue, parent.key)
            out.append(f'<p class="part-of">Part of {link}</p>')
        return "".join(out)

    def issues(self, ini: Initiative) -> str:
        """R16: the open issues (and those of unknown state) first, behind "Show all" past
        `SHOWN`; the closed ones behind a control of their own."""
        shown = [self.member(m) for m in ini.members if m.state == "open"]
        shown += [self.member(m) for m in ini.members if m.state == "unknown"]
        closed = [self.member(m) for m in ini.members if m.state == "closed"]
        opened = self.fold(f"{ini.anchor}-open") if len(shown) > SHOWN else ""
        out = show_all(shown, SHOWN, opened) if shown else ""
        if closed:
            out += (
                f'<details id="{esc(self.fold(f"{ini.anchor}-closed"))}" class="show-all" '
                "data-remember>"
                f'<summary>Closed issues: {len(closed)}</summary><ul class="cards">'
                f"{''.join(closed)}</ul></details>"
            )
        if ini.unissued:
            out += f"<p>No issue yet: {esc(', '.join(ini.unissued))}</p>"
        return out


def _items(group: Sequence[Initiative]) -> list[str]:
    return [
        f"{i.anchor} {i.rank} {i.progress} {'parked' if i.parking else ''}".strip() for i in group
    ]


def _ranked(group: Sequence[Initiative], card: _Card) -> str:
    """The ranked initiatives that are not completed, by rank (R6): a rank held by more than
    one says they tie."""
    ranks: dict[int, list[Initiative]] = {}
    for ini in group:
        ranks.setdefault(ini.rank or 0, []).append(ini)
    blocks = []
    for rank, held in ranks.items():
        tie = (
            f'<span class="tie"> · {len(held)} tied: equally important, listed by title</span>'
            if len(held) > 1
            else ""
        )
        blocks.append(
            f'<div class="rank-group" data-rank="{rank}"><h3 class="rank-head">Rank {rank}{tie}'
            f"</h3>{''.join(map(card, held))}</div>"
        )
    lede = (
        '<p class="lede">A lower number matters more. Rank is importance: not readiness, and '
        "not the order of work.</p>"
    )
    return fold(
        "ranked", "Ranked", len(group), lede + NONE_SHOWN + "".join(blocks), open_=True,
        heading="h2", items=_items(group), filtered=True,
    )  # fmt: skip


def _notes(charts: Mapping[str, RepoCharts]) -> list[Note]:
    """R18: each repo whose charts were not read, and each chart that cannot be, with why."""
    notes = []
    for repo, read in sorted(charts.items()):
        key = repo.replace("/", "-")
        if read.unread is not None:
            text = f"The charts of {repo} were not read: {read.unread}."
            notes.append(Note(f"charts-{key}", "warning", text))
        elif read.charts is not None and read.charts.unread:
            text = f"{plural(len(read.charts.unread), 'chart')} of {repo} cannot be read."
            details = tuple(f"{slug}: {why}" for slug, why in sorted(read.charts.unread.items()))
            notes.append(Note(f"charts-unread-{key}", "warning", text, details))
    return notes


def _sources(
    facts: Facts, judgements: Judgements, charts: Mapping[str, RepoCharts], rendered_at: object
) -> list[Source]:
    """R9: the forge facts, one chart branch (per repo whose charts were read, when the scope
    has several), the ranking and the render."""
    branch = []
    if len(facts.repos) == 1:
        read = charts.get(facts.repos[0])
        branch = [Source("chart branch", read.committed_at if read and read.charts else "not read")]
    else:
        branch = [
            Source(f"chart branch ({_repo_name(repo)})", read.committed_at)
            for repo, read in sorted(charts.items())
            if read.charts is not None
        ]
    return [
        Source("forge facts", facts.collected_at), *branch,
        Source("ranking", judgements.ranked_at), Source("rendered", rendered_at),  # type: ignore[arg-type]
    ]  # fmt: skip


def render_roadmap(
    facts: Facts,
    judgements: Judgements,
    found: Sequence[Initiative],
    charts: Mapping[str, RepoCharts],
    *,
    lifecycles: Mapping[str, Lifecycle],
    links: Links,
    present: Sequence[str] = ("roadmap",),
    notes: Sequence[Note | str] = (),
    rendered_at: datetime | None = None,
) -> str:
    """The page over the initiatives *found* (`roadmap.initiatives` over the same *facts*,
    *judgements* and *charts*), their *lifecycles* (`lifecycle.workstreams` over them) and their
    *links* (`roadmap_links.dependencies` over those): the Priority view, the default, and the
    Lifecycle view, one tab set the filter bar acts on. Same
    inputs, same bytes. *notes* are the caller's page notes, after the facts' own warnings and
    the charts that were not read; a skipped repo is in the banner, as on Overview and Issues."""
    linker, records = forge_records(facts, judgements, issues_link="issues" in present)
    card = _Card(facts, judgements, found, lifecycles, links, linker)
    ranked = [i for i in found if i.entries and i.progress != "completed"]
    unranked = [i for i in found if not i.entries and i.progress != "completed"]
    completed = [i for i in found if i.progress == "completed"]
    sections = []
    if ranked:
        sections.append(_ranked(ranked, card))
    if unranked:
        sections.append(fold(
            "unranked", "Unranked", len(unranked),
            '<p class="lede">Nobody has ranked these yet.</p>' + NONE_SHOWN
            + "".join(map(card, unranked)),
            open_=True, heading="h2", items=_items(unranked), filtered=True,
        ))  # fmt: skip
    if completed:
        sections.append(fold(
            "completed", "Completed", len(completed),
            '<p class="lede">Nothing of these is open or unknown.</p>' + NONE_SHOWN
            + "".join(map(card, completed)),
            heading="h2", items=_items(completed), filtered=True,
        ))  # fmt: skip
    body = ""
    if sections:
        lifecycle = lifecycle_view(
            [card.row(i) for i in found if i.progress != "completed"],
            [card.row(i) for i in completed],
        )
        body = tab_set(
            "Roadmap views",
            [("priority", "Priority", "\n".join(sections)), ("lifecycle", "Lifecycle", lifecycle)],
        )
    bar = filter_bar(DIMS, body=body, noun="initiatives", views=VIEWS)
    return page_shell(
        "roadmap",
        scope=facts.scope,
        present=present,
        sources=_sources(facts, judgements, charts, rendered_at),
        command="fr triage overview",
        body=f"{bar}\n{body}" if bar else (body or EMPTY),
        counts=[
            ("initiatives", len(found)),
            ("ranked", len(ranked)),
            ("unranked", len(unranked)),
            ("completed", len(completed)),
            ("parked", sum(i.parking is not None for i in found)),
            ("of unknown progress", sum(i.progress == "unknown" for i in found)),
        ],  # fmt: skip
        notes=[*warning_lines(facts), *_notes(charts), *notes],
        banner=skew_banner(facts),
        css=CSS,
        script=(SCRIPT + FILTER_SCRIPT) if bar else "",
        footer="<p>Ranks are the ranking's own; fr computes none. Progress is derived from the "
        "forge and the charts; re-run <code>fr triage collect</code> to refresh.</p>",
        records=records,
    )

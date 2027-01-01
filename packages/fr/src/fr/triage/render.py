"""`render` — one self-contained, deterministic, safe HTML board (spec §3.G).

Follows `fr.acceptance.report`'s pattern: pure Python, CSS and JS as module
constants, `html.escape` on every forge-sourced string.

- **Built from the model.** `render` takes `fr.triage.model.Facts` and reads the
  derived `Issue.stage`; stage is never stored in `facts.json`, so a renderer
  reading raw JSON would find none (review r-p2-render-model).
- **Rows are rendered here**, every issue of the facts once, in the group of the list
  `issue_list.issue_group` decides (spec 2027-01-batch-issue-filters R2), carrying the
  filter and sort keys as `data-*` attributes. The filter bar's script
  (`filters.FILTER_SCRIPT`) only shows, hides, moves and reorders them; the page is
  complete with JavaScript off, both sides one under the other, grouped by tier.
- **Untrusted text is inert.** Titles, bodies, labels and URLs come from anyone
  who can file an issue. Every one is escaped, and no facts text is ever placed
  inside a `<script>` element: every script is a constant.
- **Deterministic.** No clock is read: the only timestamps shown are
  `collected_at` and `ranked_at`, which are data. Same inputs, same bytes.
"""

from __future__ import annotations

import re
import urllib.parse
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass, replace
from functools import cache, partial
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
    count_span,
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
from fr.triage.filters import (
    FILTER_CSS,
    FILTER_SCRIPT,
    LEFT_LINE,
    Dimension,
    filter_bar,
    group_boxes,
    item_attrs,
    noting,
    place,
    side_switch,
)
from fr.triage.fragments import Entry, Resolved, moved_notes, renamed_notes, splice
from fr.triage.issue_list import (
    AWAITING,
    DEBT,
    DONE,
    DUPLICATES,
    ISSUE_SORTS,
    ISSUE_VIEWS,
    LIST,
    OTHER,
    PARKED,
    PR_SORTS,
    PR_STORE,
    PR_VIEWS,
    SIDES,
    START,
    UNRANKED,
    issue_dims,
    issue_group,
    issue_groups,
    issue_values,
    order_attrs,
    parking_reason,
    pr_dims,
    pr_groups,
    repo_value,
    tier_list,
)
from fr.triage.merge_stops import MergeStop
from fr.triage.mergeability import conflicting
from fr.triage.model import issue_key
from fr.triage.records import (
    TITLE_WITHHELD,
    Records,
    ci_of,
    duplicates_of,
    esc,
    forge_records,
    forge_sources,
    inline,
    issue_title,
    pr_record,
    safe_url,
)
from fr.triage.sets import is_debt_digest, is_owed
from fr.triage.shell import Source, page_shell
from fr.triage.stage import IN_FLIGHT
from fr.triage.views import (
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

DASH = "—"
SEVERITIES = 4  # tiers past the fourth share the last severity colour

CSS = (
    """
code, .mono { font-family: var(--mono); font-size: .92em; }
code { background: var(--ground); border: 1px solid var(--line); border-radius: 4px;
  padding: 0 4px; overflow-wrap: anywhere; }
.tag.wave a { color: inherit; }
section.tier { margin: 0 0 8px; }
details.fold details.fold { margin-top: 10px; }
.kind-counts span { white-space: nowrap; }
.kind-counts b { font-family: var(--mono); font-weight: 500; }
.tier-desc { margin: 2px 0 10px; color: var(--muted); font-size: .9rem; }
.unranked .tier-desc { color: var(--ink); }
.empty { color: var(--muted); font-size: .9rem; }
.sev-1 { --sev: var(--sev-1); } .sev-2 { --sev: var(--sev-2); }
.sev-3 { --sev: var(--sev-3); } .sev-4 { --sev: var(--sev-4); }
.sev-u { --sev: var(--accent); }
details.row { background: var(--surface); border: 1px solid var(--line);
  border-left: 4px solid var(--sev, var(--line)); border-radius: 6px; margin: 6px 0; }
details.row[data-done="1"] { opacity: .62; }
details.row > summary { list-style: none; cursor: pointer; padding: 8px 12px; display: flex;
  flex-wrap: wrap; gap: 4px 10px; align-items: baseline; }
details.row > summary::-webkit-details-marker { display: none; }
.num { font-family: var(--mono); color: var(--muted); flex: 0 1 auto; min-width: 0;
  overflow-wrap: anywhere; }
.title { flex: 1 1 260px; min-width: 0; overflow-wrap: anywhere; font-weight: 500; }
/* A parked row's reason: the ranking's words, two lines at most; the inspector holds them all. */
.why { flex: 1 1 100%; order: 10; min-width: 0; font-size: .88rem; color: var(--ink);
  overflow-wrap: anywhere; display: -webkit-box; -webkit-box-orient: vertical;
  -webkit-line-clamp: 2; line-clamp: 2; overflow: hidden; }
.why .by { color: var(--muted); }
.why.none { color: var(--muted); font-style: italic; }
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
.tag.dupe-of { color: var(--ink); border-style: dashed; overflow-wrap: anywhere; }
.debt-list { margin: 4px 0 0; }
.possible-duplicates p, .possible-duplicates li, .detail ul.dupes li { overflow-wrap: anywhere; }
.possible-duplicates ul.dupes, .detail ul.dupes { margin: 4px 0 8px; padding-left: 20px; }
.batches p { margin: 4px 0; font-size: .9rem; overflow-wrap: anywhere; }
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
.decide .wave > h3 .count { font: 500 .8rem var(--mono); color: var(--muted);
  border: 1px solid var(--line); border-radius: 999px; padding: 0 8px; margin-left: 6px;
  white-space: nowrap; }
.decide .wave-sum { margin: 0 0 6px; color: var(--muted); font-size: .9rem; }
"""
    + GRID_CSS
    + PILL_CSS
    + FILTER_CSS
    + """
@media (max-width: 480px) {
  .title { flex-basis: 100%; }
}
"""
)

# Overview's own listener (spec 2026-12-batch-triage-interactions R15): the planned merge order
# follows the cards the filter bar shows, and goes when none of its steps shows. A constant.
MERGE_ORDER_SCRIPT = """
(function () {
  document.addEventListener("fr:filtered", function () {
    var any = false;
    Array.prototype.forEach.call(document.querySelectorAll("ol.merge-order li"), function (li) {
      var card = document.getElementById("batch-" + li.getAttribute("data-batch"));
      li.hidden = !card || card.hidden;
      any = any || !li.hidden;
    });
    var plan = document.querySelector("div.merge-plan");
    if (plan) { plan.hidden = !any; }
  });
})();
"""

OVERVIEW_ACTS = ("waves", "other-waves", "batches")
"""The sections Overview's bar acts on (R15): it stands before the first one the page shows."""


KINDS = ("defect", "feature", "parked", "unkinded")
"""The issue kinds, in the order Active waves counts them; `unkinded` is no kind."""

OVERVIEW_DIMS = (
    Dimension("kind", "Issue kind", tuple((k, "no kind" if k == "unkinded" else k) for k in KINDS)),
    Dimension("stage", "Batch stage", tuple((s, s) for s in BATCH_STAGES)),
)
"""Overview's filters (R15): the kinds of a batch's issues and the batch's stage."""

OVERVIEW_GENERATED = ("needs", "waves", "next-up", "other-waves", "since", "batches")
"""Overview's generated sections, the decisions, in default order (spec
2026-12-batch-triage-shell R11): Needs you now, Active waves, Next up, Other unfinished
waves, Since last report, All batches. The masthead and nav sit outside the manifest, always
first. The filter bar stands before the first of `OVERVIEW_ACTS` the page shows."""

ISSUES_GENERATED = (
    "possible-duplicates", "backlog", "features", "closed-in-progress", "patterns", "debt",
    "prs",
)  # fmt: skip
"""The Issues page's generated sections, the lists, in default order (R4). Each side's bar
stands directly before the section it filters: `backlog`, the issue list, and `prs`."""

ISSUES_RENAMED = {"parked": "backlog", "awaiting-live": "backlog"}
"""The sections an Issues manifest may name that are now groups of the issue list (spec
2027-01-batch-issue-filters R13): each reads as `backlog`."""

ISSUES_RENAMED_AS = {"backlog": "a group of the issue list, `backlog`"}
"""How the Issues page's notes name what a renamed section is now."""

OVERVIEW_MOVED = dict.fromkeys((*ISSUES_GENERATED, *ISSUES_RENAMED), "issues")
"""The sections an Overview manifest may name that the Issues page owns (page keys), the
parked and awaiting-live sections it had included."""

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


def _keys(ids: Sequence[str], linker: Linker | None) -> str:
    """A list of judgement keys: each a link to its issue when *linker* knows it (R11)."""
    return linker.key_links(ids) if linker is not None else esc(", ".join(ids))


def _capitalise(s: str) -> str:
    return s[:1].upper() + s[1:]


NEXT_UP_SHOWN = 10
"""Next up's rows shown before its "Show all" (spec 2026-12-batch-triage-shell R12)."""

PAIRS_SHOWN = 10
"""Pairs listed per candidate group on the board; the rest read "+N more"."""


def _possible_duplicates(groups: Sequence[CandidateGroup], linker: Linker) -> str:
    if not groups:
        body = '<p class="empty">No candidate duplicates among the open issues.</p>'
    else:
        link = linker.key_link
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


REASON_BY = {"note": "Ranking's note:", "detail": "Ranking's detail:"}
"""How a parked row names the words it shows (spec 2027-01-batch-issue-filters R6)."""


def _reason(reason: tuple[str, str] | None) -> str:
    """A parked row's line of why, in the ranking's words and named as its note or detail, or
    that no reason was recorded (R6): inline text with no link, so no stop of `j` and `k`."""
    if reason is None:
        return ""
    kind, text = reason
    if kind == "none":
        return '<span class="why none">No reason recorded</span>'
    return f'<span class="why"><span class="by">{REASON_BY[kind]}</span> {inline(text)}</span>'


def _row(
    issue: Issue,
    *,
    judgement: Judgement | None,
    order: int,
    show_repo: bool,
    record: str,
    values: Mapping[str, Sequence[str]],
    group: str,
    batches: Sequence[str] = (),
    duplicates: int = 0,
) -> str:
    """An issue's row (R4, R8): its summary, then its *record* (`records.issue_record`),
    which expands in place with scripts off and opens in the inspector with them (spec
    2026-12-batch-triage-interactions R1, R2). Its number is a link to the forge. It is an
    item of the Issues side's bar with its *values* (`issue_list.issue_values`), and carries
    its *group* of the list as `data-list` (spec 2027-01-batch-issue-filters R2, R3). A parked
    issue's summary says why, a judged duplicate's names its original, both as plain text."""
    stage = issue.stage
    cx = judgement.cx if judgement else "-"
    theme = judgement.theme if judgement else ""
    verified = bool(judgement and judgement.verified)
    filed = (issue.created_at or "")[:10]
    label = issue.key if show_repo else f"#{issue.number}"
    reason = parking_reason(issue, judgement)
    attrs = {
        "data-key": issue.key,
        **order_attrs(judgement, filed),
        "data-num": str(issue.number),
        "data-order": str(order),
        "data-done": "1" if stage in DONE else "0",
        "data-list": group,
        "data-inspect": issue.key,
    }
    search = " ".join(
        t for t in (issue.key, f"#{issue.number}", issue.title, theme, reason and reason[1]) if t
    )
    tags: list[str] = [_sev_pill(judgement.severity if judgement else None)]
    if judgement and judgement.duplicate_of:
        tags.append(f'<span class="tag dupe-of">duplicate of {esc(judgement.duplicate_of)}</span>')
    if theme:
        tags.append(f'<span class="tag">{esc(theme)}</span>')
    if filed:
        tags.append(f'<span class="tag mono">{esc(filed)}</span>')
    if verified:
        tags.append('<span class="tag ok">verified in code</span>')
    tags.extend(f'<span class="tag mono">PR #{pr.number}</span>' for pr in issue.prs)
    tags.extend(f'<span class="tag batch">batch {esc(b)}</span>' for b in batches)
    if duplicates:
        tags.append(f'<span class="tag dupe">+{plural(duplicates, "duplicate")}</span>')
    attr_s = " ".join(f'{k}="{esc(v)}"' for k, v in attrs.items())
    cx_chip = f'<span class="cx">{esc(cx)}</span>' if judgement else ""
    return (
        f'<details class="row" {attr_s} {item_attrs(issue.key, search, values)}>'
        f"<summary>{_num(label, issue.url, issue.key)}"
        f'<span class="title">{issue_title(issue.title)}</span>'
        f'<span class="tags">{"".join(tags)}</span>{cx_chip}'
        f'<span class="pill stage-{stage}">{stage}</span>{_reason(reason)}</summary>'
        f"{record}</details>"
    )


def _num(label: str, url: str, key: str | None) -> str:
    """A row's number (R2): a link to the forge, marked when *key* is an issue the page can
    inspect, so a plain click inspects it and a modified one goes to the forge; text when
    the url is not https."""
    href = safe_url(url)
    if href is None:
        return f'<span class="num">{esc(label)}</span>'
    mark = f' data-inspect="{esc(key)}"' if key else ""
    return f'<a class="num" href="{href}" rel="noopener noreferrer"{mark}>{esc(label)}</a>'


def _group(
    id_: str, sev: str, title: str, desc: str, rows: Sequence[str], keys: Sequence[str]
) -> str:
    """One group of the issue list as a nested closed fold (spec 2026-10-05-triage-pages-goal
    R2, 2027-01-batch-issue-filters R2), its count the bar's; *keys* are its issues'."""
    name = id_.removeprefix("backlog-tier-")
    extra = " unranked" if id_ == UNRANKED else ""
    body = _rows(rows) if rows else '<p class="empty">No issues in this tier.</p>'
    inner = (
        f'<section class="tier {sev}{extra}" data-tier="{esc(name)}">'
        f'<p class="tier-desc">{desc}</p>{body}</section>'
    )
    return fold(id_, title, len(rows), inner, items=keys, counts="items")


def _rows(rows: Sequence[str]) -> str:
    """A list of rows the bar's sort orders and its groupings move (`data-f-sort`)."""
    return f'<div class="rows" data-f-sort>{"".join(rows)}</div>'


GROUPS = (
    (
        PARKED,
        "sev-4",
        "Parked",
        "Open issues the ranking parked, each with the reason it "
        "recorded in its own words, or none.",
    ),
    (
        AWAITING,
        "sev-3",
        "Awaiting live",
        "Merged, and a post-merge acceptance row still awaits "
        "its live walk. Not ranked or proposed as work; the walk's close command frees each one.",
    ),
    (
        DUPLICATES,
        "sev-4",
        "Duplicates",
        "Issues the ranking judged a duplicate of another, which each names.",
    ),
    (
        DEBT,
        "sev-2",
        "Debt",
        "Open issues owed by a post-merge walk (<code>fr:owed</code>) and the debt reports.",
    ),
    (
        OTHER,
        "sev-4",
        "Other",
        "Closed issues the ranking never judged, open issues intake has "
        "not admitted, and judged issues of a tier the ranking does not hold.",
    ),
)
"""The groups of the issue list after the tiers, in R2's order, each written only when it
holds an issue: id, colour, title and description (trusted HTML)."""


def _pr_row(
    pr: PullRequest,
    judgement: Judgement | None,
    order: int,
    collected_at: str,
    linker: Linker,
    several: bool = False,
) -> str:
    """Render an open PR with the forge's status, never an inferred status; the row opens in
    the inspector (spec 2026-12-batch-triage-interactions R2), marked on the row itself. It
    is an item of the Pull requests side's bar with its CI, whether it conflicts and, in a
    scope of *several* repos, its repo (spec 2027-01-batch-issue-filters R7)."""
    ci_class, ci_symbol, ci_label = ci_of(pr)
    merge = pr.merge_state or "UNKNOWN"
    conflict = conflicting(pr.mergeable, merge)  # BLOCKED is branch protection (gh#1197)
    delivery = judgement.delivery if judgement and judgement.delivery else "unranked"
    key = issue_key(pr.repo, pr.number)
    attrs = {
        "data-key": key,
        "data-num": str(pr.number),
        "data-order": str(order),
        "data-filed": (pr.created_at or "")[:10],
        "data-list": "prs",
        "data-inspect": key,
    }
    attr_s = " ".join(f'{k}="{esc(v)}"' for k, v in attrs.items())
    values = {"ci": [ci_class], "conflicts": ["yes" if conflict else "no"]}
    if several:
        values["repo"] = [repo_value(pr.repo)]
    search = f"{pr.repo} {pr.number} {pr.title}"
    return (
        f'<details class="row" {attr_s} {item_attrs(key, search, values)}>'
        f"<summary>{_num(issue_key(pr.repo, pr.number), pr.url, None)}"
        f'<span class="title">{issue_title(pr.title)}</span><span class="pr-meta">'
        f'<span class="badge {ci_class}">{ci_symbol} CI {ci_label}</span>'
        f'<span class="badge merge">merge: {esc(merge)}</span>'
        f'<span class="badge">delivery: {esc(delivery)}</span>'
        f'<span class="tag mono">collected {esc(collected_at)}</span>'
        f"</span></summary>{pr_record(pr, judgement, linker)}</details>"
    )


def _prs_section(facts: Facts, judgements: Judgements, collected_at: str, linker: Linker) -> str:
    """The open pull requests, the list of the Pull requests side (spec
    2027-01-batch-issue-filters R1, R3): as listed, then the hidden lists of its groupings."""
    several = len(set(facts.repos)) > 1
    rows = [
        _pr_row(pr, judgements.issues.get(issue_key(pr.repo, pr.number)), n, collected_at,
                linker, several)
        for n, pr in enumerate(facts.prs, start=1)
    ]  # fmt: skip
    body = (
        f'<div data-group="none" data-home>{_rows(rows)}</div>'
        + group_boxes(
            pr_groups(facts.repos),
            pr_dims(facts.repos),
            "".join(rows),
            side="prs",
            taken={g for g, _ in issue_groups(facts.repos)},
        )
        + LEFT_LINE
        if rows
        else '<p class="empty">No open pull requests.</p>'
    )
    inner = (
        '<section class="prs"><p class="tier-desc">Open pull requests, with their '
        f"implementation anchor and delivery verdict.</p>{body}</section>"
    )
    return fold(
        "prs", "PRs", len(rows), inner, open_=True, heading="h2",
        items=[f"{p.repo}#{p.number}" for p in facts.prs], counts="items",
    )  # fmt: skip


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


def _batch_item(batch: Batch, stage: str, judgements: Judgements) -> str:
    """A batch as an item of Overview's filter bar (spec 2026-12-batch-triage-interactions
    R15): its stage and the kinds of its issues, its id, title and issue keys to search."""
    search = " ".join([batch.id, batch.title, *batch.ids])
    kinds = _kinds_of(batch.ids, judgements).split()
    return item_attrs(batch.id, search, {"kind": kinds, "stage": [stage]})


def _batch_card(
    batch: Batch,
    facts: Facts,
    judgements: Judgements,
    linker: Linker | None = None,
    warnings: Sequence[UnmetNeed] = (),
) -> str:
    """A closed `details` the board's links open (R5), an item of the filter bar."""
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
        url = safe_url(pr.url)
        link = (
            f'<a href="{url}" rel="noopener noreferrer">PR #{pr.number}</a>'
            if url
            else f"PR #{pr.number}"
        )
        lines.append(f'<p>{link} <span class="mono">{esc(pr.state.lower())}</span></p>')
    return (
        f'<details class="batch" data-batch="{esc(batch.id)}" id="batch-{esc(batch.id)}" '
        f"{_batch_item(batch, stage, judgements)}>"
        f'<summary><span class="mono">{esc(batch.id)}</span> '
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


def _batches(
    judgements: Judgements, facts: Facts, *, board: bool = False, linker: Linker | None = None
) -> str:
    """All batches (spec 2026-09-25-triage-batches §3.G, 2026-12-batch-triage-shell R15): the
    cards and the planned merge order in a closed fold; empty with no batches. The filter bar
    shows the message below the cards when it hides every one."""
    if not judgements.batches:
        return ""
    warnings = EpicRelationships(facts).batch_warnings(judgements.batches)
    cards = "".join(
        _batch_card(b, facts, judgements, linker, warnings.get(b.id, ()))
        for b in judgements.batches
    )
    cards += '<p class="empty" data-f-empty hidden>No batch matches the filters.</p>'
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
        f"{cards}{order}</section>"
    )
    return fold(
        "batches", "All batches", len(judgements.batches), inner, heading="h2",
        items=[f"{b.id} {derive_batch_stage(b, facts)}" for b in judgements.batches],
        counts="items",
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
    return esc(href) if href.startswith("#batch-") else safe_url(href)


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


def _needs_section(rows: Sequence[Need], linker: Linker | None = None) -> str:
    """Needs you now (R12): one group per label a row shows (two kinds that share a label are
    one group), in the order of each group's first row; each shows its label, its count and
    its first `NEEDS_SHOWN` rows, the rest behind "Show all". A row whose ref is an issue
    the *linker* can inspect links it through the linker (spec
    2026-12-batch-triage-interactions R2)."""

    def text(r: Need) -> str:
        if linker is not None and r.ref.lower() in linker.inspect and r.href is not None:
            return linker.key_link(r.ref, esc(r.text), r.href)
        return _link(r.text, r.href)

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
            f'<span class="text">{text(r)}</span></li>'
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


def _kinds_of(ids: Sequence[str], judgements: Judgements) -> str:
    """The space-separated kinds of a batch's issues, in `KINDS` order: what the filter bar's
    kind filter reads (spec 2026-12-batch-triage-interactions R15)."""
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
    url = safe_url(pr.url)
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
    items: bool = False,
) -> str:
    """One wave's table; *href_prefix* is put before each batch link's `#batch-<id>`, so the
    history page (another file) links to the board's cards. *items* makes each row an item
    of Overview's filter bar (spec 2026-12-batch-triage-interactions R15). *prs*, when
    given, adds a PR column: each batch's PR by batch id, None for none (R16)."""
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
        item = f" {_batch_item(b, stage, judgements)}" if items else ""
        rows.append(f'<tr data-batch="{esc(b.id)}"{item}>{tds}</tr>')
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
    """One block per wave, `wave-panel-<key>` (the id `wave_href` links), with its batches'
    count, its summary and its batch table; the filter bar's message stays hidden until it hides
    every row."""
    empty = '<p class="quiet" data-f-empty hidden>No batch of this wave matches the filters.</p>'
    return "".join(
        f'<div class="wave" id="wave-panel-{esc(key)}" data-wave="{esc(key)}">'
        f"<h3>{'No wave' if key == UNWAVED else f'Wave {esc(key)}'} "
        f"{count_span(len(batches), 'items')}</h3>"
        f'<p class="wave-sum">{_wave_summary(batches, w)}</p>'
        f"{wave_table(batches, facts, judgements, linker=linker, items=True)}{empty}</div>"
        for key, batches in grouped.items()
    )


def _wave_items(grouped: Mapping[str, Sequence[Batch]], w: _Waves) -> list[str]:
    return [f"{key} {b.id} {w.stages[b.id]}" for key, batches in grouped.items() for b in batches]


def _waves_section(
    facts: Facts, judgements: Judgements, w: _Waves, linker: Linker | None = None
) -> str:
    """Active waves (R13): each unfinished wave with a dispatched batch, highest first, under
    the number of open issues of each kind (spec 2026-12-batch-triage-interactions R15), which
    stays when no wave is active."""
    counts = kind_counts(facts, judgements)
    head = (
        '<p class="tier-desc kind-counts">Open issues by kind: '
        + ", ".join(f'<span data-kind="{k}"><b>{n}</b> {k}</span>' for k, n in counts.items())
        + ".</p>"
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
        items=_wave_items(w.active, w), counts="waves",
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
        items=_wave_items(w.other, w), counts="waves",
    )  # fmt: skip


def _slug(repo: str) -> str:
    return "".join(c if c.isalnum() else "-" for c in repo.lower())


def _moved(name: str, now: int, before: dict[str, int] | None) -> str:
    """`name now`, or `name was → now` when *before* knows a different figure."""
    was = None if before is None else before.get(name, 0)
    return f"{esc(name)} {was} → {now}" if was is not None and was != now else f"{esc(name)} {now}"


def debt_href(repo: str, several: bool) -> str:
    """The address that shows a repo's owed issues and debt report in the issue list (spec
    2027-01-batch-issue-filters R8): the list, filtered by debt and, in a scope of *several*
    repos, by the repo, with no grouping, so no closed group hides them."""
    only = f"&repo={urllib.parse.quote(repo_value(repo), safe='')}" if several else ""
    return f"#{LIST}&debt=owed,report{only}&group=none"


def _debt_list(facts: Facts, repo: str) -> str:
    """The link that shows *repo*'s owed issues and debt report in the list, when it has any."""
    n = sum(1 for i in facts.issues if i.repo == repo and (is_owed(i) or is_debt_digest(i, facts)))
    if not n:
        return ""
    href = esc(debt_href(repo, len(set(facts.repos)) > 1))
    what = "owed issue or debt report" if n == 1 else "owed issues and debt reports"
    return f'<p class="debt-list"><a href="{href}">Show the {n} {what} in the list</a></p>'


def _debt_repo(
    facts: Facts, repo: str, since: SnapshotDiff | None, show_note: list[bool], linker: Linker
) -> str:
    digest = digest_for(facts, repo)
    ignored = "".join(
        f'<p class="quiet">untrusted digest ignored ({esc("#" + str(i.number))})</p>'
        for i in untrusted_for(facts, repo)
    ) + _debt_list(facts, repo)
    if digest is None:
        return fold(f"debt-{_slug(repo)}", repo, None, '<p class="quiet">no report</p>' + ignored)
    link = linker.key_link(issue_key(repo, digest.number), f"#{digest.number}", digest.url)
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


def _debt_panel(facts: Facts, since: SnapshotDiff | None, linker: Linker) -> str:
    """The Debt panel: one collapsed section per collected repo (debt-engine R15)."""
    if not facts.collected:
        return ""
    note = [False]
    parts = [_debt_repo(facts, repo, since, note, linker) for repo in facts.collected]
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


def _closed_in_progress(entries: Sequence[StaleInProgress], linker: Linker) -> str:
    """Closed issues still labelled `fr:in-progress` or `fr:claimed`, a collapsed group of their own
    (board-truth R2): absent when there are none."""
    if not entries:
        return ""

    def link(e: StaleInProgress) -> str:
        if e.title:
            return linker.key_link(e.key, esc(e.title), e.url)
        return f"{linker.key_link(e.key, url=e.url)} {TITLE_WITHHELD}"

    items = "".join(
        f"<li>{link(e)} "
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
    records: Records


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
    issues_link: bool = False,
) -> _Sections:
    show_repo = facts.kind != "repo"
    result = classify(facts, judgements)  # the one classification, shared below
    commands = {d.key: d.command for d in result.duplicates}
    linker, records = forge_records(facts, judgements, issues_link=issues_link, commands=commands)
    batches_by_key: dict[str, list[str]] = {}
    for b in judgements.batches:
        if derive_batch_stage(b, facts) not in {"cancelled", "obsolete"}:
            for key in b.ids:
                batches_by_key.setdefault(key, []).append(b.id)
    duplicates = duplicates_of(facts, judgements)
    possible = {k for g in result.candidates for k in g.keys}
    several = len(set(facts.repos)) > 1

    def backlog() -> str:
        """The issue list (spec 2027-01-batch-issue-filters R2): every issue of the facts once,
        in its group, the groups in R2's order, a tier's rows in the ranking's order; then the
        hidden lists of its other groupings (R3)."""
        tiers = sorted(judgements.tiers, key=lambda t: t.n)
        held = {t.n for t in tiers}
        grouped: dict[str, list[Issue]] = {}
        for i in facts.issues:
            grouped.setdefault(
                issue_group(i, judgements.issues.get(i.key), facts, held), []
            ).append(i)
        ranked = {k: n for n, k in enumerate(judgements.issues)}
        plan = [
            (UNRANKED, "sev-u", UNRANKED_TITLE, UNRANKED_DESC),
            *(
                (tier_list(t.n), f"sev-{min(pos + 1, SEVERITIES)}", f"Tier {t.n} · {t.title}",
                 inline(t.description, linker))
                for pos, t in enumerate(tiers)
            ),
            *GROUPS,
        ]  # fmt: skip
        folds: list[str] = []
        rows: list[str] = []
        keys: list[str] = []
        for group, sev, title, desc in plan:
            members = grouped.get(group, [])
            if group != UNRANKED and group.startswith("backlog-tier-"):
                members = sorted(members, key=lambda i: ranked.get(i.key, 0))
            elif group != UNRANKED and not members:
                continue  # a group other than a tier and Unranked only when it holds an issue
            made: list[str] = []
            for i in members:
                j = judgements.issues.get(i.key)
                values = issue_values(
                    i, j, facts, group=group, duplicates=i.key in duplicates,
                    possible=i.key in possible, several=several,
                )  # fmt: skip
                made.append(
                    _row(
                        i,
                        judgement=j,
                        order=len(rows) + len(made) + 1,
                        show_repo=show_repo,
                        record=records.row(i.key),
                        values=values,
                        group=group,
                        batches=batches_by_key.get(i.key, []),
                        duplicates=len(duplicates.get(i.key, ())),
                    )  # fmt: skip
                )
            folds.append(_group(group, sev, title, desc, made, [i.key for i in members]))
            rows += made
            keys += [i.key for i in members]
        others = group_boxes(
            issue_groups(facts.repos), issue_dims(judgements, facts.repos), "".join(rows)
        )
        none = "" if keys else '<p class="empty">No issues.</p>'
        return fold(
            LIST, "Issues", len(keys),
            f'<div data-group="tier" data-home>{"".join(folds)}</div>{others}{none}{LEFT_LINE}',
            open_=True, heading="h2", items=keys, counts="items",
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
        "needs": lambda: _needs_section(needs(), linker),
        "next-up": lambda: _next_section(
            facts, judgements, linker, page_now(facts, rendered_at), limits, reads
        ),
        "waves": lambda: _waves_section(facts, judgements, wave_groups(), linker),
        "other-waves": lambda: _other_waves_section(facts, judgements, wave_groups(), linker),
        "batches": lambda: _batches(judgements, facts, board=board, linker=linker),
        "possible-duplicates": lambda: _possible_duplicates(result.candidates, linker),
        "backlog": backlog,
        "features": lambda: _features_table(judgements, facts, linker),
        "closed-in-progress": lambda: _closed_in_progress(result.closed_in_progress, linker),
        "patterns": lambda: _patterns(judgements, linker),
        "debt": lambda: _debt_panel(facts, since, linker),
        "prs": lambda: _prs_section(facts, judgements, facts.collected_at, linker),
    }
    return _Sections(result, builders, records)


def _sided(facts: Facts, judgements: Judgements, name: str, build: Callable[[], str]) -> str:
    """Issues' section *name* built, in the side it shows on (spec 2027-01-batch-issue-filters
    R1): the open pull requests on theirs, every other on the issues'; the issue list and the
    pull requests each after their side's bar."""
    out = build()
    if not out:
        return ""
    side = "prs" if name == "prs" else "issues"
    bar = ""
    if name == "backlog":
        bar = filter_bar(
            issue_dims(judgements, facts.repos), body=out, noun="issues", sorts=ISSUE_SORTS,
            views=ISSUE_VIEWS, side=side, groups=issue_groups(facts.repos), start=START,
        )  # fmt: skip
    elif name == "prs":
        bar = filter_bar(
            pr_dims(facts.repos), body=out, noun="pull requests", sorts=PR_SORTS,
            views=PR_VIEWS, side=side, store=PR_STORE, groups=pr_groups(facts.repos),
        )  # fmt: skip
    return f'{bar}<div data-side="{side}">{out}</div>'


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
) -> str:
    overview = key == "overview"
    if overview:
        builders, acted = noting(
            {n: sections.builders[n] for n in OVERVIEW_GENERATED}, OVERVIEW_ACTS
        )
        body = [s for s in splice(resolved, builders) if s]
        # The filter bar (spec 2026-12-batch-triage-interactions R13-R16) over the items of
        # the sections it acts on, before the first of them the page shows.
        bar = filter_bar(OVERVIEW_DIMS, body="".join(acted), noun="batches")
        body = place(body, acted, bar)
        moved = moved_notes(resolved)
    else:
        # Two sides, each section in its own, the switch before every one of them (spec
        # 2027-01-batch-issue-filters R1).
        sided: dict[str, Callable[[], str]] = {
            n: partial(_sided, facts, judgements, n, sections.builders[n]) for n in ISSUES_GENERATED
        }
        body = [s for s in splice(resolved, sided) if s]
        filtered = {e.name for e in resolved.order} & {"backlog", "prs"}
        bar = "bar" if filtered else ""
        if len(filtered) == len(SIDES):
            body = [side_switch(SIDES), *body]
        moved = [*moved_notes(resolved), *renamed_notes(resolved, ISSUES_RENAMED_AS)]
    counts, lines = _masthead(facts, judgements, sections.result, [*notes, *moved])
    # Issues holds every issue of the facts in a row (R5), its record without the heading and
    # the source line, which the page holds once. Overview embeds the issues its links mark.
    records = sections.records
    record_keys: list[str] | None = None
    if key == "issues":
        records = replace(records, lines=forge_sources(facts, judgements))
        record_keys = []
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
        css=CSS,
        script=((MERGE_ORDER_SCRIPT if overview else "") + FILTER_SCRIPT) if bar else "",
        footer="<p>Stages are derived from the forge; re-run <code>fr triage collect</code> "
        "to refresh.</p>",
        records=records,
        record_keys=record_keys,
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
        issues_link="issues" in present,
    )  # fmt: skip
    return _page(
        "overview", facts, judgements, sections,
        resolved or Resolved(order=[Entry(g) for g in OVERVIEW_GENERATED]),
        notes=notes, present=present, rendered_at=rendered_at,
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
        notes=notes, present=present, rendered_at=rendered_at,
    )  # fmt: skip

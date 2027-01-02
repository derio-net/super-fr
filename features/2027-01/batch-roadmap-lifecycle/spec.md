---
fr_schema: 4
epic: triage-experience#S7
---
# Roadmap shows how far each initiative is, and what it waits on

Changed on 2027-01-02, after phase 1 and before phase 2, when the epic's mockups were recovered
(`epics/triage-experience/mockups/` on the `fr` branch; 24.svg is the Dependencies view). The
operator chose to build that view with its graph: R19 to R22 are new, and R5, R6, R15 and R16 speak
of three views. R6 and R8 also state two rules the phase 1 review settled.

Two children of the triage-experience epic in one pull request: S7 `roadmap-lifecycle`
(super-fr#2316) and S8 `roadmap-dependencies` (super-fr#2317). The front matter can name one
child, so it names `epic:triage-experience#S7`; this spec delivers `epic:triage-experience#S8`
as well. It implements `epic:triage-experience#D4` (one card per initiative, its workstreams on
request) and `epic:triage-experience#D3` (suggested links apart, only confirmed ones constrain),
and keeps to `epic:triage-experience#D1` (lifecycle is not rank) and
`epic:triage-experience#D5` (pages work offline).

## Background

What the code does today, read on `a1fe5917e9` and on a live scope with 944 issues:

- A Roadmap card gives an initiative's progress as `open`, `awaiting design`, `unknown` or
  `completed`, from issue states alone. Work nobody started and work in review both read `open`.
- An initiative is completed when its issues are closed (`roadmap._progress`), also while a
  merged pull request of it still holds `gate:tester`.
- Each issue has a derived stage (`fr.triage.stage.derive_stage`). A batch pull request stays a
  draft until the operator marks it ready, so a delivered one reads `pr-draft`.
- `batch.dependency_labels` tells which post-merge gates a batch's merged pull request holds or
  passed, and when that cannot be told. Nothing tells it for an issue.
- An issue labelled `fr:awaiting-live` is merged and not yet walked. Most have no linked pull
  request, because theirs says `Refs`, not `Closes`. 456 of the 689 closed issues have no merged
  pull request in the facts.
- The charts Roadmap reads (`charts.read_charts`) already hold every relationship
  (`fr.epic.links`, super-fr#2322). No triage page shows them. They are read without the specs,
  so a prerequisite with no issue would read as not delivered even when its spec is archived.

A **workstream** is one issue of an initiative, or one sub-feature of it that has no issue yet.

## Requirements

| ID | Requirement |
|----|-------------|
| R1 | Each workstream is at one stage: Exploring (a sub-feature with no issue that nothing delivered), Planned (an open issue nobody has started), Building (dispatched, or its pull request is a draft), In review (its pull request is ready for review, or is a draft whose run has delivered), Merged or Verified. Two readings are no stage and say so: Closed (closed, and no merged pull request of it is on record, or a sub-feature with no issue that an archived spec delivered, which it names, or whose chart is recorded closed) and Unknown (its state is not known, with why; a sub-feature with no issue is one when the specs that could have delivered it cannot be read). A draft whose run could not be read is Building and says that whether it delivered was not read. |
| R2 | Merged and Verified are told apart by evidence alone. Work is Verified only when its issue is closed, a post-merge gate of its merged pull request has a recorded pass that counts, and no such gate is held. All other merged work is Merged and says which it is: the named gate is still owed, it awaits its live walk, its issue is still open, no post-merge check was asked for, or whether one was is not recorded. A closed issue, a merge, or labels that were not read never read as Verified. |
| R3 | An initiative has one main stage, decided in this order. (1) Under way: the least advanced of its workstreams that are Building, In review, or Merged with a gate owed, a live walk awaited or the issue still open. (2) Not started: the earlier of Exploring and Planned that one is at. (3) Unknown, when a workstream is of unknown stage or its list was not read in full. (4) All finished: Merged if any is Merged, else Closed if any is Closed, else Verified. One whose list was read in full and is empty is Exploring, or Closed when its chart is recorded closed. What is known decides first: an unknown workstream beside one under way or not started does not change the main stage, and the breakdown says how many are unknown and that they could. |
| R4 | Each card shows its main stage and how many workstreams are at each stage. Expanding its workstreams lists each one under its own stage, with its issue, what Merged is waiting for, and whether it is parked. |
| R5 | Roadmap has three views of the same initiatives: Priority, the default, as today; Dependencies (R19); and Lifecycle, which lists each initiative that is not completed once under its main stage, with its rank, its breakdown and its expandable workstreams, and a link to its card. Completed ones are in a closed section of their own. A control expands the workstreams of every initiative at once. `roadmap.html#lifecycle` opens that view. |
| R6 | Counts of initiatives stay counts of initiatives: no view, filter or expansion counts one twice, and workstreams are never added to them. An issue two initiatives share shows on both and is not summed across them. A workstream that is an epic with a card of its own links to that card and takes its main stage. Epics nested in a loop, and any that nests one of them, are of unknown progress and say so. |
| R7 | Parking hides no stage: a parked initiative or workstream keeps the stage it is at and is marked as parked beside it, in every view, on the nodes of a drawing too. |
| R8 | An initiative whose merged work still holds a known post-merge gate is not completed, and its card names the gate and the work; its epic's own merged work counts too. One is completed only when every epic nested in it is, and is of unknown progress when a nested one is. Verification that is merely not recorded does not hold it open; the card then says how many of its workstreams that concerns. |
| R9 | A card lists what its workstreams wait on and what waits on them, from the relationships of the charts: the workstream at each end, its stage, and a link to the other initiative's card. Each prerequisite is satisfied, blocking or unknown, by the same rule `fr epic check --ready` uses. |
| R10 | Suggested links stand in a group of their own, marked as suggestions. They never count as blocking or as waiting. A shared wave, a batch order, a common overview, related work and an imported decision are never shown as a prerequisite. |
| R11 | Each link shows its evidence: its reason and the decision that confirmed it, or that it is a suggestion, or that the chart's own Needs column declares it; for a link read from a published index, whether it is a prerequisite or a suggestion and that the index gives no reason; where it was read (the chart and the commit date of its branch, or the published index); and what its state rests on. A satisfied prerequisite whose work still owes verification says so. |
| R12 | A card says how many unfinished workstreams wait on its unfinished work, directly and indirectly, counts each once, names the initiatives they belong to, and lists them on request. Only confirmed prerequisites that are not satisfied carry this; what waits only through a link of unknown state is counted apart as unknown. A cycle ends the count and is counted once. |
| R13 | What cannot be read is unknown, never satisfied and never absent. A prerequisite aimed at a chart or a child that cannot be read, an undisclosed one in a published index, and an issue whose state was not collected are each unknown with the reason. For an epic whose chart was not read, the links of its published index are shown instead, and the card says that links from charts that are not published may be missing. |
| R14 | The overview a chart belongs to and its related work show on the card under their own names, apart from dependencies. |
| R15 | The filter bar also filters by main stage and by dependency (waiting on a prerequisite, unknown prerequisite, has others waiting, has a suggested link), in every view, with saved views and addresses as today. An initiative that does not match is hidden from the cards and the lists; a drawing keeps it, dimmed and named as outside the filter, and so does the list of links beside the drawing, so that no link looks absent; with every node outside, the view says so. A stage or rank with nothing left is hidden with its heading, and a view with nothing to show says so. |
| R16 | Every view and expansion works with the keyboard and with scripts off, where the views show one after the other, each initiative expands on its own and the control that expands all is not shown. At 390px wide nothing scrolls sideways as a whole. The same inputs give the same page. |
| R17 | A chart that neither the ranking nor the forge names is still named on Roadmap only, also as the other end of a link. Roadmap reads and writes nothing on the forge, fetches nothing, and no view starts, orders or holds any work. |
| R18 | The fr-triage skill and its mirrors, the triage page and the epics page of the docs describe the stages, what proves each, the three views and how to read a dependency and the graph. |
| R19 | The Dependencies view draws the initiatives that have a link to another initiative, confirmed or suggested, completed ones included, with an arrow from each prerequisite to what depends on it. Confirmed prerequisites stand to the left of what depends on them, but for initiatives that need work of each other. Each node shows its title, main stage and parking, how many workstreams of other initiatives block it and how many unfinished workstreams of other initiatives wait on it, in those words, and links to its card, which has the full figures. A prerequisite that belongs to no initiative (a chart that is not there, a target the index does not disclose) is a node of its own, `unknown prerequisite`, with no card and its reason in the list. With no link between initiatives the view says that none is recorded, and what would record one. `roadmap.html#dependencies` opens the view. |
| R20 | Below it, each initiative that is not completed and whose own workstreams have links can be opened to a drawing of those workstreams, each with its key, title, stage and parking, and with the workstreams of other initiatives they are linked to marked `outside` with their initiative. An own workstream links to its place on the initiative's card, a nested epic to its own card, an outside one to its initiative's card. Completed initiatives with such links are behind a control of their own. |
| R21 | An arrow shows its state (satisfied, blocking, unknown, suggested) by its line as well as its colour. A legend gives the states and the direction, `prerequisite → dependent`. Every link drawn is also in a list of text beside the drawing with both ends, the state and a link to its evidence on the dependent's card (R11). A cycle is what `fr epic check` calls one, confirmed links that lead from a workstream back to itself, and only that is named a cycle. Initiatives that need different work of each other are said to do so, and are no cycle. |
| R22 | The view also lists: possible bottlenecks, each unfinished workstream that at least two other unfinished ones wait on, directly or indirectly, through confirmed links that are not satisfied, each counted once, most first, with the direct number beside it, saying that this is a count and not a rank; links that need review, the suggested and the unknown ones, with why; the initiatives that are not completed and have no link to another, folded with their number; and, apart from those, the ones whose links were not read in full, with why. |

## Non-goals

- New facts from the forge, a new facts or judgements schema, or a change to what collect reads.
- A stage for a written spec, or batch order on a card.
- Zooming, dragging or a layout the reader changes, and a drawer for an initiative: the card holds
  its details. Aligning the finished views with their mockups is the epic's S13.
- Of mockup 24: the state `Required` (blocking and unknown say more), column names, a count of done
  work on a node, the reason written on a suggested arrow (the list has it) and `Focus on this
  initiative`.
- Judging whether a child may start: an open question that blocks one is `fr epic check`'s to say.
- Changing relationships, readiness, dispatch, the merge queue or Next up. Following an item (S5),
  history of stages over time (S9).

## Design

### Stages (`fr/triage/lifecycle.py`, new)

Pure, and it imports nothing of `roadmap.py` at run time. `merged_work(issue, facts, batches)` reads
what the merged pull requests of one issue prove: owed gates by name, not recorded, a pass, nothing
asked for, or no merged pull request. It is the one reading of that evidence, for the stages and for
completion. `workstreams(found, facts, judgements, charts)` takes the initiatives `roadmap.initiatives` built
and gives, by anchor, a `Lifecycle`: its workstreams, each with its stage and a note, the
breakdown, and the main stage (R3).

For an open issue the label `fr:awaiting-live` gives Merged; else `Issue.stage` decides, with
`merged` as Merged (its issue is still open), `pr-ready` as In review, `in-progress` and `pr-draft`
as Building, and `blocked` and `backlog` as Planned. A draft whose `CursorPosition.kind` is
`deliver-done` is In review; one whose `cursor_read` is `unread` or `no-clone` is Building with the
note of R1. For a closed one the merged pull requests are
its linked ones and the one of each batch that lists it (`batch.batch_pr`). Their gate labels come
from `pr_gate_labels(pr, facts)`, the part of `batch.dependency_labels` that does not need a batch,
moved out of it and used by both. Any held gate (`fr.labels.gate_held`) is owed; else any pull
request whose labels cannot be told is not recorded; else a pass (`passed_gates`) is Verified; else
nothing was asked for. Facts older than the schema that lists gated and passed pull requests (27)
prove no absence, so they read as not recorded.

A sub-feature with no issue is judged by `fr.epic.ready.delivered` with the specs the links use, so
its stage and the state of a link to it cannot disagree.

A workstream that is another initiative's own issue takes that one's main stage. A loop of such
epics is Unknown.

`roadmap.initiatives` calls `merged_work` for each closed member and hands the owed gates to
`_progress`, so R8 is decided in one place and Overview, Roadmap and the filters agree.

### Dependencies (`fr/triage/roadmap_links.py`, new)

Pure. `dependencies(found, facts, charts)` gives, by anchor, the links of each initiative and its
downstream impact.

- From charts: `fr.epic.links.view(charts, slug, issues)` for each chart, closed ones included, over
  one `ReadOnce` of an `IssueStates` port on the facts. Its groups give prerequisites, the Needs
  within the chart, dependents, the overview and related work. `Shown` gains the cause `_state`
  already computes, so the page words no rule of its own.
- From indexes, for an epic whose chart was not read: every row of `needs` and `links`, suggestions,
  overview and related work included. A target with no issue, disclosed or not, is unknown and says
  which; so is a Needs within the index whose sub-feature has no issue. `EpicLink` holds no reason
  and no decision, and the facts schema does not change, so the card says the index gives none.

The state of an issue in the facts is one function for both and for `batch_warnings`, which holds
it today. `charts.read_charts` also gives the specs at the same tip (`speclink.landed_specs`).
`Landed.charts` takes them as callables, as `charts_from` does, so they are read once and only when
a sub-feature with no issue needs them. When that read fails the callables give no link and one
unread archived spec with the cause, so `_prerequisite` answers unknown by the path it has, and the
page is written.

Ends are `(repo, slug, sub-feature)`, or the issue when only an index names them, joined to the
workstreams of R1. Impact is a walk over the confirmed links that are not satisfied, from the
initiative's unfinished workstreams to unfinished dependents, each visited once; what is reached
only through an unknown link is kept apart. The walk takes any set of starts, so a card's impact and
a single workstream's count (R22) are one function.

An end a chart names belongs to that chart's initiative, and one that only an index names to the
epic that lists the issue. A group owns an end only when no chart or epic does; its card still lists
the links of its issues (R9). Each link row on the dependent's card has an id unique on the page, the
address R21 uses.

The page reads the contract of super-fr#2322 through `fr.epic.links`, not through its JSON, so both
have one rule. A page of one scope stays local: Roadmap is not published, exported or carried by
the state branch. The `triage-roadmap` scenario pins that for a chart's own card, and the new
dependency scenario for a chart that is only the other end of a link.

### The page (`fr/triage/roadmap_render.py`)

The views are one `data-tabs` set, `priority`, `lifecycle` and `dependencies`, so an address selects
one and all show with scripts off. The card markup stays in Priority. Lifecycle rows are compact and carry
the same `item_attrs` as their card (item, search text and every filter value), so the filter bar
hides both or neither and counts the initiative once. The stage groups are hidden by the script
that hides empty rank groups, and each section has the line that says nothing matches. With every
initiative completed, Lifecycle says so above its closed section. Workstreams are
`details[data-remember]`. The control that expands all is rendered `hidden`, shown by its script,
opens those and stores nothing.

The new sections of a card, and the Lifecycle view, are `fr/triage/roadmap_sections.py`, so the
renderer stays readable. Every text is escaped, chart text included.

### The graph (`fr/triage/roadmap_graph.py`, new)

Pure: nodes and links in, one drawing and its text list out, made when the page is written, so it
needs no script, no fetch and no library. It reads the links `dependencies` gave and judges none.

Columns are settled in two passes. First the nodes with a confirmed link, from the confirmed links
alone: components (`fr.epic.links.components`) are taken as one, links inside one are ignored, and a
component stands one column right of its furthest prerequisite. Then the nodes with suggestions only,
in the same way from the suggestions; the first pass never moves. So a suggested arrow may point left,
and does not promise an order. Nodes of one component share a column. Within a column the order is the
mean row of a node's confirmed prerequisites in the column before, nodes with none last, then title,
then anchor. Nothing recurses, and the work is linear in nodes, links and columns crossed, but for
sorting. A bottleneck's count is a walk from each candidate; the page holds one such walk for each
workstream with at least one unfinished dependent, never one for each pair.

Arrows that pass a column run in a lane between its rows, arrows between nodes of one column in the gap
beside it, and a link of a node to itself is a loop beside the node. No arrow crosses a box that is not
one of its ends. Several links between two initiatives are one arrow with their number, at the worst of
their states: blocking, then unknown, then satisfied; the suggested ones are an arrow of their own.

Cycles are looked for between workstreams, not initiatives: `components` over the confirmed workstream
links. A component of initiatives with no such cycle in it reads `these need work of each other`.

Nodes are ordinary HTML links placed over an SVG of the arrows, which is hidden from assistive tech:
the list of links says the same in text. So a node takes focus, is announced with its full title,
stage, figures and whether it is outside the filter, and works again when it is followed twice. Colours
are the page's tokens in light and dark; the line is solid for satisfied, thick for blocking, dotted for
unknown and dashed for suggested. A long title is cut on the node only. A drawing wider than its box
scrolls inside the box, which takes focus so that the keyboard can scroll it.

Nodes and the list of links carry no `data-item`, so the filter bar neither counts nor hides them; a
script marks those whose card the bar hides (`fr:filtered`), in words in the list, and says how many.
The rows of the other lists carry `item_attrs`: a link that needs review those of the dependent's card,
a bottleneck those of the initiative that owns the workstream, an opened drawing those of its
initiative. Their headings' counts stay as written.

## Design shape

```diff
  packages/fr/src/fr/
    epic/links.py            # Shown carries the cause of its state
    epic/intake.py           # Landed.charts takes the specs as callables
    triage/
+     lifecycle.py           # merged_work; a stage per workstream, the main stage
+     roadmap_links.py       # links with evidence, downstream impact
+     roadmap_sections.py    # stage, workstream and dependency markup; the Lifecycle view
+     roadmap_graph.py       # the drawing of links: columns, lanes, arrows, its text list
      roadmap.py             # a held gate keeps an initiative from completed
      roadmap_render.py      # the three views, two more filters
      charts.py              # the specs at the charts' own tip, read when needed
      batch.py               # pr_gate_labels, out of dependency_labels
      epics.py               # one reading of an issue's state in the facts
    commands/triage_cmd.py   # write_overview hands both to the page
  plugins/super-fr/skills/fr-triage/SKILL.md   # + .opencode/ and .hermes/ mirrors
  docs/explainers/fr-triage.md, docs/epics.md
  tests/scenarios/triage-roadmap.sh   # closed work reads Closed, not Verified
+ tests/scenarios/roadmap-lifecycle.sh
+ tests/scenarios/roadmap-dependencies.sh
```

```text
issue, its PRs, gates ─→ workstream stage ─┐
chart sub-feature, no issue ───────────────┼─→ breakdown ─→ main stage ─→ Lifecycle view
                                           │
chart links ─ or published index ─→ state ─┴─→ waits on · suggested · waiting on this
```

```text
| Roadmap        [ Priority | Lifecycle | Dependencies ]                        |
| v Building 2                                                                  |
|   | Triage experience  rank 1   6 merged · 2 building · 4 planned   -> card   |
|   | v Workstreams                                                             |
|   |   Planned   super-fr#2314 follow-delivery                                 |
|   |   Merged    super-fr#2310 triage-shell   no post-merge check was asked for |
| card:  Waits on   S5 needs S3 (#2312, Building)   blocking                    |
|                   declared in the chart's Needs · chart branch 2027-01-02     |
|        Waiting on this   3 workstreams, 2 directly                            |
| Dependencies   [prerequisite] ──satisfied──> [initiative] ━━blocking━━> [...] |
|                                                   ┄┄┄┄suggested┄┄┄┄> [...]    |
|   > Workstreams of Triage experience   > Possible bottlenecks 2               |
|   > Links that need review 3           > No link to another initiative 41     |
```

## Verification

strategy: candidate
gate: developer
- roadmap-lifecycle-docs: none — `fr docs check` in CI, the mirror tripwires and the docs-accuracy lens verify the pages

`tests/scenarios/roadmap-lifecycle.sh` and `tests/scenarios/roadmap-dependencies.sh` run the
installed candidate on fictional charts and facts, one for each issue, so each is verified on its
own. The first holds work at every stage, a held gate, a counted pass, a pass that does not count,
labels not read, an issue awaiting its walk, a parked initiative at Building, a shared issue, a
nested epic, a delivered draft, a draft whose cursor was not read, and an unknown workstream beside
one under way, beside one planned and beside finished ones. The second holds a satisfied, a blocking, an unknown and a suggested link across
charts, a shared overview and wave with no link, an indirect dependent, a cycle, an unreadable
chart, a closed chart, a target delivered by an archived spec, and a scope with no clone that falls
back to indexes. It reads the drawing too: each link once with its state, prerequisites left of what
depends on them, a cycle of workstreams named, two initiatives that need different work of each other
not named as one, two links between the same initiatives as one arrow, a prerequisite that belongs to
no initiative, an issue a group and an epic share, a hostile title as text, a scope with no link between
initiatives, and bottleneck counts written by hand in the scenario. It links a published chart to one nobody ranked or published and runs the leak
check of `triage-roadmap.sh` for that name. Both compare a second render byte for byte but for its
render time. `triage-roadmap.sh` refused the word "verified" on the page; it now asserts that closed
work with no merged pull request reads Closed and that nothing there reads Verified as a stage.

A real browser walks every view on a copy of a realistic scope at 1440px and 390px wide, in light
and dark, with a mouse, with the keyboard alone and with scripts off, for the rows' `visual`
states. Kept evidence is redacted.

## Test Plan

Nothing to walk: the page is a file a command writes, and the candidate walk and the browser evidence exercise it before the merge.

## Implementation Plans

| Plan | Repo | File | Depends on |
|------|------|------|------------|
| 2027-01-batch-roadmap-lifecycle--roadmap-lifecycle | `derio-net/super-fr` | `2027-01-batch-roadmap-lifecycle--roadmap-lifecycle` | — |

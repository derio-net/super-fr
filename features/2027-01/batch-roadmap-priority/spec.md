---
fr_schema: 4
epic: triage-experience#S6
---
# A Roadmap page that explains what matters most and why

Sixth child of the triage-experience epic (super-fr#2315). Ranked features, tracked epics and
wayfinding charts become one list of initiatives on a page of its own, each shown once, with its
rank, the reason for it, ties, parking and the age of the assessment. It implements
`epic:triage-experience#D1` (one ranked Roadmap, before or after issue publication) and
`epic:triage-experience#D2` (new charts show locally as unranked), and keeps to
`epic:triage-experience#D5` (pages work offline).

## Background

What the code does today, read on `2eed1618cc` and on a live scope with 69 ranked features:

- Ranked features are a closed fold on the Issues page (`render._features_table`): one table with
  rank, title, every issue key, why, start and `<n> open`. Entries whose issues are all closed
  (32 of 69) stay among the others.
- Equal ranks (10 entries hold rank 1, 7 hold rank 2) are ordered by title, and nothing says so.
- A feature names its members by `ids` or by `epic`, an issue. A chart with no issue cannot be
  ranked. Four open published epics have no feature, which only `fr triage check` says.
- Charts live on the placement branch (`ArtifactView.epics`). No triage page reads them. The facts
  hold the indexes of published epics (`facts.epics`).
- The only assessment date is `ranked_at`, one for the whole file.
- An epic's parent issue is often judged `kind: parked` to say "tracking only", while its
  children are being delivered.

## Requirements

| ID | Requirement |
|----|-------------|
| R1 | Roadmap is a page of its own, `roadmap.html`, second in the page links after Overview. `fr triage overview` and the driver's page writes produce it together with Overview and Issues. It uses the shared shell, inspector and filter bar. |
| R2 | An initiative is a ranked entry, a tracked epic (a trusted published index, or the issue a ranked entry names as its epic) or a chart. Each initiative has one card. An entry naming the epic's issue, an entry naming the chart, a group whose only id is the epic's issue, the published index and the chart file are the same initiative. |
| R3 | A ranked entry can name a chart, `chart: "<repo-name>:<slug>"`, in place of `epic` or `ids`, before or after the chart has an issue. An entry holds at most one of the three; one with none keeps reading as a group with no issue. Publishing the chart or giving it children changes neither the entry nor the link to its card. |
| R4 | A chart with no ranked entry shows as unranked, apart from the ranked ones, and so does a tracked epic with none. Showing it writes nothing: no issue, no ranking, no facts. A chart is never named on another page or in a file fr shares, unless the ranking or the forge already names it. |
| R5 | When several ranked entries name one initiative, its card stands at the best (lowest) rank and shows every entry's rank, why and start, and says that the ranking names it more than once. |
| R6 | Ranked initiatives are grouped by rank, lowest number first. A rank held by more than one says how many are tied, that they are equally important, and that their order is by title only. Completed initiatives do not count in a tie. The page says once that rank is importance, not readiness and not the order of work. fr never computes or changes a rank. |
| R7 | A card shows the entry's `why` as the reason for its rank and its `start`. An entry without a reason says that none is recorded. An unranked initiative says that nobody has ranked it yet. |
| R8 | A ranked entry can carry `assessed_at`, a date. The card shows it with its age in days. Without one the card says that the entry has no date of its own and names the date of the whole ranking, or that the ranking has none. An entry assessed before the facts were collected is not called out of date: the page gives no verdict on age. |
| R9 | The card keeps the assessment apart from the evidence: one line for when it was assessed, another for when its issue states were collected and, for a chart, the commit date of the chart branch it was read from. The masthead's source dates name `forge facts`, `chart branch`, `ranking` and `rendered`. |
| R10 | An initiative is parked when its ranked entry carries `parked: "<reason>"`, or when it has open issues, no issue of unknown state, and every open one is judged `kind: parked`. The card says which of the two it is, with the reason or the parked issues and their recorded detail. The judgement of an epic's own issue never parks it. Parking hides neither the card nor its counts, and a parked initiative is left out of Next up on Overview. |
| R11 | A card counts its issues as closed, open, unknown (not collected, or a state the forge did not give) and, for a chart, sub-features with no issue yet. A count of zero is left out. It says "closed", never "done" or "verified". An initiative with no issue and no sub-feature says so; an open epic or chart with none says `awaiting design`. A child list that was not read in full is `not collected`, never a number. |
| R12 | An initiative is completed only on evidence: a group when it has issues and all are known closed; an epic when its issue is closed, its child list was read in full and no child is open or unknown, and its chart, if read, has no sub-feature without an issue; a chart when its branch records it closed and nothing of it is known open. Everything else is not completed, an epic whose children are all closed while its own issue is open included, and the card says that. |
| R13 | Completed initiatives are in a section `Completed` that starts closed and shows their number. Every other initiative is in an open section, one with unknown progress included, and its card says what is unknown and why. |
| R14 | Two initiatives that share issues keep separate cards, and each names the shared issues and links to the other. An epic that is a child of another says which one it is part of. The numbers in the masthead count initiatives once. |
| R15 | The filter bar filters by progress (open, awaiting design, unknown, completed), ranking (ranked, unranked), parking (parked, not parked) and source (epic, chart, group), with search, saved views and addresses as on the other pages, and two built-in views, `Parked` and `Unranked`. A rank heading with no matching card is hidden. |
| R16 | Issue keys open in the inspector and a card lists its open issues first, behind one control when there are more than 5, and its closed ones behind another. With scripts off the page is complete and its links work. At 390px wide nothing scrolls sideways as a whole. |
| R17 | Issues no longer holds the ranked features. Its old address `issues.html#ranked-features` still lands on that page, on a line that links to Roadmap. A manifest that names `features` for Issues or Overview gets the note that Roadmap owns it. A ranked entry in Next up links to its card. |
| R18 | Charts are read at render time from the clones the command or the driver already uses, at the last fetched commit of the placement branch, with no fetch and no write. A repo with no usable clone here, a branch or a chart that cannot be read, and a ranked entry naming a chart that is not there are each said on the page with the reason; none reads as "no chart". |
| R19 | `chart`, `assessed_at` and `parked` on a ranked entry need judgements schema 23, and a file with a lower stamp that holds one is refused. Files stamped 1 to 22 read as before. Writers stamp 23, and an entry without the new keys is written as before. The privacy guard checks the repo of a `chart` as it checks that of an `epic`. |
| R20 | `fr triage check` counts an epic ranked by its chart as ranked, and the issues of such an entry as placed. |
| R21 | The fr-triage skill and its mirrors, the triage page and the epics page of the docs describe Roadmap, the three new keys and when to set `assessed_at`. |

## Non-goals

- Stage-specific progress, workstreams and the difference between merged and verified (S7);
  prerequisites, downstream impact and the relationships between charts (S8); Follow (S5).
- Fragments or a manifest for Roadmap; a `fr triage` command that edits ranked entries; a change to
  the collector, the driver's decisions or the forge.
- Turning ties into an order, or proposing a rank for an unranked initiative.

## Design

### Initiatives (`fr/triage/roadmap.py`, new)

`initiatives(facts, judgements, charts) -> list[Initiative]` is pure. It resolves each source to
an identity and joins equal ones:

- an issue identity, `QualifiedIssue`, from a feature's `epic`, a group's only id when that issue is
  a tracked epic, a key of `facts.epics`, or a chart's `issue`;
- a chart identity, `(owner/repo, slug)`, from a feature's `chart`, a chart file, or the `slug` of a
  trusted index.

A chart's own `issue` joins the two. An index joins its slug to its issue unless a chart that was
read names another issue: then the chart file decides, and the index stays an epic of its own. A
repository name that fits two repos of the scope joins nothing, as `EpicRelationships._identity`
does today. A group that joins no epic is an initiative of its own.

`Initiative` holds its ranked entries, best first, its title (the best entry's, else the chart's,
else the issue's, withheld titles staying withheld), its anchor, its members with their state
(`open`, `closed`, `unknown`), the sub-features with no issue, its progress (`open`,
`awaiting-design`, `unknown`, `completed`), what is unknown, its parking, the initiatives it shares
issues with and the one it is part of.

Members come from the native child list when `EpicRelationships.members` gives one. A published
epic whose list is unavailable has unknown progress; the sub-features its index or chart lists
are shown with the states the facts hold, and never as the whole list. A chart with no parent
issue uses its own sub-features' issues. A group's id that is not in the facts is unknown.

The anchor is `initiative-<repo-name>-<slug>` when a slug is known, else
`initiative-<repo-name>-<number>`, else `initiative-<title slug>`, made unique in order of rank
and title. So it does not change when a chart is published.

`EpicRelationships.members` and `checks` learn `chart`: it resolves through the slug of a trusted
index of that repo. That serves `check`, Next up and placement without a chart file.

### Charts (`fr/triage/charts.py`, new)

`read_charts(facts, checkouts) -> Charts` reads each scope repo that has a clone in *checkouts*
through `fr.artifacts.view.view_for(path).epics()` and `epic_closed()`, and parses each text with
`fr.epic.model.parse_epic`. `Charts` holds per repo its charts (slug, title, issue, sub-features,
closed), the branch's commit date, the charts it could not parse, or why the repo was not read. It
keeps the parsed charts per (clone, tip) for the life of the process, so a driver's pass whose
branch did not move reads no chart again. A hand-run command uses the clone it runs in when its
origin is a repo of the scope, found as `board_final_envs` finds it.

Chart text is the repo's own but is still input: every text is escaped, and only `inline` prose
of the ranking is marked up, as today.

### The ranking (`fr/triage/model.py`)

`Feature` gains `chart`, `assessed_at` and `parked`; `JUDGEMENTS_SCHEMA` is 23. `parked` must hold
text. `privacy.py` adds the repo each `chart` names to the repos whose visibility `guard_state`
checks.

### The page (`fr/triage/roadmap_render.py`, new)

Sections in order: `ranked` and `unranked`, open, and `completed`, closed. They are `fold()`s with
`items` (the anchor, rank, progress and parking), so changes are marked as elsewhere. The renderer
is its own module; `write_overview` calls it with the facts, judgements and records the other two
pages use. `AGE_SCRIPT` takes every `<time>` followed by an age span, not only the masthead's.

`next_up` leaves out a parked initiative through the same `roadmap` function, and its rows carry
the card's anchor.

`ISSUES_GENERATED` loses `features`; the two MOVED maps name `roadmap` for it. The line with the
id `ranked-features` stands at the end of Issues, outside the manifest.

## Design shape

```diff
  packages/fr/src/fr/triage/
+   charts.py           # the scope's charts at the placement branch's fetched tip
+   roadmap.py          # Initiative, initiatives(): one per epic, chart or group
+   roadmap_render.py   # the Roadmap page
    components.py       # PAGES: roadmap after overview
    epics.py            # members() and checks() resolve a ranked chart
    model.py            # Feature: chart, assessed_at, parked; judgements schema 23
    privacy.py          # the repo of a ranked chart
    render.py           # Next up links to cards; a line at #ranked-features
-                       # _features_table
    shell.py            # AGE_SCRIPT ages a card's dates too
    views.py            # next_up leaves out parked initiatives
  packages/fr/src/fr/commands/triage_cmd.py   # write_overview writes roadmap.html
  plugins/super-fr/skills/fr-triage/SKILL.md, docs/explainers/fr-triage.md, docs/epics.md
+ tests/scenarios/triage-roadmap.sh
```

```text
ranked entries ─┐
facts.epics ────┼─ join by issue or chart ─→ initiatives ─→ ranked | unranked | completed
chart files ────┘                                └─ shared issues, part of, parked, unknown
```

```text
+------------------------------------------------------------------------------+
| owner/repo   Overview  Roadmap  Issues  Batches  Origins  Architecture ...    |
+------------------------------------------------------------------------------+
| Roadmap                                   75 initiatives · 37 ranked · ...    |
| forge facts ... · chart branch ... · ranking ... · rendered ...               |
| [search] [Add filter] [Views]                                                 |
| v Ranked 37    A lower number matters more. Rank is not readiness or order.   |
|   Rank 1 · 2 tied: equally important, listed by title                         |
|   | Triage experience            epic super-fr#2309 · chart triage-experience |
|   | Why: follow one issue across sessions ...                                 |
|   | Start: ...                                                                |
|   | 4 closed, 8 open   Assessed 2026-12-31 (1 day ago)                        |
|   |                    States collected 2027-01-01 17:57 UTC (9 min ago)      |
|   Rank 3                                                                      |
|   | Continuous trains ...        PARKED: all 5 open issues are parked         |
| v Unranked 6   Nobody has ranked these yet.                                   |
| > Completed 32                                                                |
+------------------------------------------------------------------------------+
```

## Verification

strategy: candidate
- triage-roadmap-docs: none — `fr docs check` in CI, the mirror tripwires and the `docs-accuracy` lens verify the pages

`tests/scenarios/triage-roadmap.sh` runs the installed candidate in a fixture clone whose
placement branch holds charts: one with no issue, one published, one closed and one that cannot be
parsed. The ranking ties two entries, ranks the chart with no issue, parks one entry by reason and
one through its issues, names one epic twice and shares an issue between a group and an epic. The
facts hold an unread child list and a missing issue. The scenario checks the cards, their sections
and wording, the links from Issues and Next up, the refused low stamp, that the unpublished chart is in no
other file fr wrote, and equal bytes from a second render.

A real browser drives the page on a copy of a realistic scope at 1440px and 390px wide, in light
and dark, with a mouse, with the keyboard alone and with scripts off, for the rows' `visual`
states. Kept evidence is redacted.

## Test Plan

Nothing to walk: the page is a file a command writes, and the candidate walk and the browser evidence exercise it before the merge.

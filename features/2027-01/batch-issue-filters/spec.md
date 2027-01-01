---
fr_schema: 4
epic: triage-experience#S4
---
# Search issues and pull requests apart, see why work is parked or owed, and read every count

Fourth child of the triage-experience epic (super-fr#2313). It builds on the filter bar, the
inspector and the address of S2 (`spec:2026-12-batch-triage-interactions`), whose any-of within a
filter and all-of across filters stay. It keeps to `epic:triage-experience#D5` (pages work offline,
no logs or transcripts) and to the epic's rule that missing evidence is never read as completion.

## Background

What the code does today, read on `2eed1618cc` and on a live scope with 938 issues (252 open) and
one open pull request:

- One bar filters the backlog, Awaiting live and the pull requests together. A search or a stage
  filter therefore empties the PRs section, and a CI filter empties the backlog.
- Parked and the duplicates are a plain list the bar does not reach (`_parked`), and a parked issue
  shows a second time in its tier. Nothing says why an issue is parked: the ranking holds no reason
  field, only the free text of `note` and `detail`; 56 open issues are parked.
- Issues with `fr:owed` (39) and the debt report issue are on no list, only in the inspector's
  templates. The Debt section shows figures per repo.
- 686 closed issues sit in the tiers between the open ones. Three built-in views name parts of what
  is open; none says "not done".
- A section heading shows one number, its total, also while a filter hides rows. The Origins group
  counts show the matching number alone.
- `Linker`, `Records` and the rows come from `render.py`; `FILTER_SCRIPT` in `filters.py` drives one
  `div.fbar` and every `[data-item]` of the page.
- The live scope's ranking uses 155 themes.

## Requirements

| ID | Requirement |
|----|-------------|
| R1 | The Issues page has two sides, Issues and Pull requests, and a switch at its top that names both with their counts. One side shows at a time, with its own search, filters, grouping, sort and views. Nothing set on one side changes what the other shows, and each side's last filters, grouping and sort are remembered apart. The Issues side shows every section but the pull requests; the Pull requests side shows the open pull requests. Authored sections show on both. |
| R2 | The Issues side lists every issue of the forge facts exactly once, each as a row that opens in the inspector, in the one list that now stands where "Backlog by tier" stood. Grouped by tier, the default, its groups are Unranked, each tier, Parked, Awaiting live, Duplicates, Debt and Other. An issue goes to the first that applies of: awaiting live, debt (owed, or a debt report), judged a duplicate, parked while open, its tier, unranked while open and admitted, other. Parked and Awaiting live are no longer sections of their own. |
| R3 | "Group by" on the Issues side offers tier, state, stage, theme, severity, size, kind, repo (in a scope of several) and none; on the Pull requests side none (the default), CI, merge conflicts and repo (in a scope of several). Every item is in exactly one group; an item with no value is in the last group, "not set". Groups follow the order of the filter's values, and the sort orders the items inside each group. |
| R4 | The sorts of the Issues side are today's four (priority, cheapest first, oldest, number), most severe and newest. Those of the Pull requests side are as listed (the default), oldest and number. |
| R5 | Every issue has one state: Awaiting live (open, and waiting for its live walk), else Done (its stage is closed or merged), else Not done. The state is a filter of the Issues side. When neither the address nor the browser's memory holds a choice, the Issues side starts with the filter Not done or Awaiting live, shown as a chip like any other. Once the reader clears it, it stays cleared on the next visit. |
| R6 | A parked issue's row says why, in the ranking's own words: its note, else its detail, named as the ranking's note or detail, as plain text of at most two lines in the row and whole in the inspector. With neither, the row says that no reason was recorded. An issue is parked when the ranking judged it parked and it is open. fr never words, sorts or guesses a reason. The search finds the words of the reason. |
| R7 | The Issues side also filters by: parked (with a reason, no reason recorded, not parked), duplicates (judged a duplicate, has judged duplicates, possible duplicate, none), debt (owed, debt report, none), kind (defect, feature, parked, not set) and repo (in a scope of several), beside today's stage, tier, size, severity, theme and verified. The Pull requests side filters by CI, merge conflicts and repo (in a scope of several). The rules within and across filters are S2's. A duplicate's row names its original. |
| R8 | The Debt section keeps its figures per repo. Each repo with a listed owed issue or debt report has a link that shows exactly those in the list. |
| R9 | A count reads `total (matching)`, for example `147 (33)`: the total is every item, the number in brackets those that pass the search and all filters now. It stands on the two sides of the switch, on the issue list and the pull request list, on each group, on Overview's Active waves, Other unfinished waves, each wave and All batches, and on Origins' groups. While a side or page has no filter and no search, a count is the total alone. Active waves and Other unfinished waves count waves, a wave matching when one of its batches does; every other count counts each item once. A screen reader hears the two numbers named. |
| R10 | Each value in a filter's menu shows its own count in the same form: how many items have it, and in brackets how many of those pass the search and the other filters, so the reader sees what choosing it would show. It is on all three pages with a bar. The bar keeps its own sentence, "33 of 147 issues". |
| R11 | A group whose items all fail the filters is left out, and the list says how many groups were. When nothing in the list matches, the list says that instead. A group with no item at all exists only for a tier or Unranked. |
| R12 | The address carries the side, the grouping, and the showing side's filters, search and sort, so a copied address shows the same list. Addresses, saved views and remembered filters written before this change keep working: one whose filters are all pull request filters opens, or is listed on, the Pull requests side; an address with no grouping groups by tier, and one that carries any filter, search or sort has exactly those, without the starting filter of R5. An address that inspects a pull request the page lists opens its side. |
| R13 | Every link to a section, tier, Parked, Awaiting live or the PRs still shows its target: the page turns to the side and the grouping that hold it, and clears the filters when they hide it, saying so, without changing what is remembered. The sections that can be ordered by the page's manifest keep their names; a manifest that names `parked` or `awaiting-live` is still read, and the page says that they are now part of the issue list. |
| R14 | The Issues side's built-in views are Not done, Awaiting live, Parked, Duplicates, Debt, and today's In flight, Untouched, Verified, XS and S, and Done, where Done now means the state Done. The Pull requests side's are Red CI and Conflicts. A saved view keeps the grouping too. |
| R15 | With scripts off the page shows both sides, one under the other, grouped by tier, with the totals, and no switch, bar or "Group by". The page loads nothing from the network, the same inputs give the same bytes, and no text from the facts, the ranking, the address or the browser's storage reaches a script or is read as markup. A withheld title or body stays withheld. |
| R16 | The switch, "Group by" and the menus work with the keyboard alone, show their focus and are usable at 390px wide, where nothing makes the page scroll sideways. `/` goes to the search field of the side that shows; `j` and `k` walk the items that show, in the order they show. Changing side, grouping or sort keeps an open inspector. |
| R17 | The fr-triage skill, its mirrors and the triage page of the docs describe the two sides, the state filter and its start, the groups, the parking reason, the debt filter and the counts. |

## Non-goals

- A reason field, or any other change, in the ranking file; any change to collect, the forge or the driver.
- Filters, grouping or counts on Batches, History and Architecture; grouping on Overview and Origins.
- The Ranked features list and its completed entries (S6). Follow (S5).
- Judging anything: "possible duplicate" stays the engine's proposal, and the Possible duplicates
  section stays as it is.

## Design

### One list (`render.py`)

`issue_group(issue, judgement, facts)` in a new module `fr/triage/issue_list.py` is the one place that
decides a row's group by the order of R2, and `issue_state(issue)` its state; both are pure. The
module also holds the filters, sorts, groupings and built-in views of the two sides, which leave
`render.py`. They read `sets.py`'s predicates, and the classification the page already has for the
possible duplicates.

The `backlog` builder writes every issue as a `_row`, grouped by tier, in the same folds and with the
same ids as today: `backlog-by-tier` (now titled "Issues", and open from the start), `backlog-tier-<n>`,
`backlog-tier-unranked`, `parked`, `awaiting-live`, and the new `duplicates`, `issue-debt` and
`other-issues`. A group other than a tier and Unranked is written only when it holds an issue. As every issue
has a row, the page needs no issue template any more.

`parked` and `awaiting-live` leave `ISSUES_GENERATED`. `resolve_manifest` already has a `moved` map for a section
another page owns; a third map, `merged` (name to the section that holds it), gives R13's note.

A parked row's summary gets one line after its title: `Ranking's note: ...`, `Ranking's detail: ...` or
`No reason recorded`. It is `inline` text with no linker, so that no link inside a summary becomes a
stop for `j` and `k`.

### Groupings

A row carries `data-list` (the id of its tier-list group) beside the `data-f-*` values. For every other
grouping the page holds, after the tier list, a hidden `<div data-group="<filter>">` with one closed fold
per value that some row has, `group-<filter>-<value>`, each with an empty rows box. `none` is one box with
no fold. The script moves the rows, never copies them, into the boxes of the chosen grouping and shows that
container. The folds are in the page when `FOLD_SCRIPT` starts, so it remembers them as it does any fold;
they carry no `changed` mark (no `data-rev`), and `FOLD_SCRIPT` stops counting a fold inside a hidden
container as read. Rows move only when the grouping or the sort changes, not at each key of a search.

### Two sides (`filters.py`)

Each generated section is wrapped in `<div data-side="issues">` or `<div data-side="prs">`; `filter_bar` takes
an optional side id, its groupings and its starting filter. Before the bars stands the switch, a hidden
pair of buttons with `aria-pressed`. Overview and Origins have one bar with no side, as now.

`FILTER_SCRIPT` stays one constant. Its code for one bar becomes a function that is called for each
`div.fbar` and sees only the items of its side; one small owner around them holds which side shows, and
alone listens to `fr:anchor`, `fr:state` and the switch. Only the side that shows writes the address and
sets `--local`.

| Address name | Meaning |
|---|---|
| `show=prs` | the Pull requests side; absent, the Issues side, or the side that R12 derives |
| `group=<grouping>` | absent, the side's default grouping |
| `q`, `sort`, `filter=none`, `<filter>=<values>` | as today, for the side that shows |

The Issues side keeps today's storage keys (`fr-triage:<scope>:issues:filters`, `:views`); the Pull requests
side uses `fr-triage:<scope>:issues:prs:filters` and `:views`. When the script starts, an entry under
the first pair that uses only pull request filters is moved to the second. One that mixes both kinds
never showed anything; it stays, and its unknown filters are left out and named, as today. An entry of
before has no `group` and reads as the default.

The starting filter is state, not memory: it is used only when the address and the memory hold
nothing, and nothing is stored until the reader changes something.

### Counts

`fold` takes the kind of its count (`items` or `waves`) and then writes `data-f-count` on it; waves'
headings get a count of their batches. After each change the script writes every `data-f-count` of the
showing bar, and replaces `GROUP_COUNT_SCRIPT` on Origins. An item shown more than once counts once per
heading. The counts of the switch are both sides' at all times. A menu's counts are worked out when it
opens and after each change made in it.

### Docs

`docs/explainers/fr-triage.md` and the fr-triage skill with its OpenCode and Hermes mirrors. They keep S2's
address examples, which still work.

## Design shape

```diff
  packages/fr/src/fr/triage/
+   issue_list.py      # issue_group, issue_state, parking reason; filters, groupings, sorts, views per side
    filters.py         # filter_bar(side=, groups=, start=); switch; one function per bar; counts
    render.py          # backlog writes every issue once; rows carry data-list; sides wrapped
-                      # _parked, _awaiting_live, _issues_dims, ISSUES_SORTS, ISSUES_VIEWS
    fragments.py       # resolve_manifest(merged=): parked, awaiting-live are in the list
    components.py      # fold(counts=); FOLD_SCRIPT: a fold in a hidden container is not read
    inspector.py       # `/` finds the bar that shows
    origins.py         # counts from the shared script
-                      # GROUP_COUNT_SCRIPT
  plugins/super-fr/skills/fr-triage/SKILL.md, docs/explainers/fr-triage.md   # + mirrors
+ tests/scenarios/issue-filters.sh
```

```text
+--------------------------------------------------------------------------------+
| [ Issues 938 (252) ]  [ Pull requests 1 ]                                       |
| [search] [Add filter] (State: Not done, Awaiting live x)  [Group: Tier] [Sort]  |
|                                              [Views] [Clear]  252 of 938 issues |
| v Issues 938 (252)                                                              |
|   > Unranked 73 (73)                                                            |
|   > Tier 1 · Data loss 20 (4)                                                   |
|   v Parked 55 (55)                                                              |
|     #2218  title ...................................... [med] [S]  backlog      |
|            Ranking's note: The operator chose a later release on 2026-12-24.    |
|   > Awaiting live 24 (24)                                                       |
|   1 group has no match.                                                         |
+--------------------------------------------------------------------------------+
```

```text
State menu, with the filter Severity: high in use        which side an address opens
[x] Not done        228 (31)                             show=prs            -> Pull requests
[x] Awaiting live    24 (2)                              only ci/conflicts   -> Pull requests
[ ] Done            686 (76)                             inspects a listed PR -> Pull requests
     |     `- with the other filters                     anything else       -> Issues
     `- all issues with the value
```

## Verification

strategy: candidate
- issue-filters-docs: none — `fr docs check` in CI, the mirror and README tripwires and the `docs-accuracy` lens verify the pages

`tests/scenarios/issue-filters.sh` runs the installed candidate over fixture state of two repositories with
a parked issue with a note, one with only a detail and one with neither, an awaiting live issue that is
also owed, an owed issue, a debt report, a judged and a possible duplicate, a closed and a closed parked
issue, an unranked one, one an outside author wrote, and two open pull requests. It checks the files: every issue in
one row and the group of R2, the values each row carries, the reasons, the sides, the kept ids, the debt links,
the note for an old manifest, hostile text inert, nothing from the network, equal bytes from a second render. The
script is unit-tested under node: the sides apart, which side each kind of address opens, the move of old
entries, the start filter and its clearing, each grouping and back, counts on headings and in menus, groups
with no match, anchors into each hidden place, storage that throws. A real browser drives the pages of a
realistic scope at 1440px and 390px wide, light and dark, by mouse and by keyboard, and with scripts off, for
the rows' `visual` states; its evidence is redacted.

Scenarios and unit tests that look for the old sections or counts move to the new ones; they are evidence for
other rows, so what they check stays.

## Test Plan

Nothing to walk: the pages are files a command writes, and the candidate walk and the browser evidence exercise them before the merge.

## Implementation Plans

| Plan | Repo | File | Depends on |
|------|------|------|------------|
| 2027-01-batch-issue-filters--issue-filters | `derio-net/super-fr` | `2027-01-batch-issue-filters--issue-filters` | — |

---
fr_schema: 4
epic: triage-experience#S2
---
# Inspect an issue, move through a list and filter it without losing your place

Second child of the triage-experience epic (super-fr#2311). It adds to the S1 shell one issue
inspector, one set of keys, and one compact filter bar with saved views, for every triage page.
It keeps to `epic:triage-experience#D5`: pages work offline, and private observations stay out of
the published copy.

## Background

What the code does today, read on `d0e055296d` and on a live scope with 909 issues (233 open):

- An Issues row is a `<details class="row">` with no `id`, so no link can name an issue. Opening
  one pushes the rows below it down. A key on another page is a link to GitHub, so reading an
  issue there leaves the report.
- `Linker` (`components.py`) writes most issue links. Origins and Architecture write some of
  their own (`_issue_row`, `_issue_ref`).
- Four filters share no code: the Issues chips, all of which must match (`SCRIPT`), the Overview
  kind buttons (`KIND_FILTER_SCRIPT`) and stage boxes (`STAGE_FILTER_SCRIPT`), and the Origins
  state buttons (`STATE_FILTER_SCRIPT`). Issues remembers its chips under a key with no scope.
- An Issues row's markup is about 1.4 KB. Batches of the live scope name 611 issues.
- The Batches page reloads itself; `--publish` hands out a copy of it without the page links.

## Requirements

| ID | Requirement |
|----|-------------|
| R1 | Every page has one inspector: a panel at the right edge, below the top bar, that shows one issue and scrolls on its own. It is not a modal: at 900px wide and up the page beside it stays usable and narrows to make room. Its script and styles come from the shell, and no page has an inspector of its own. |
| R2 | A plain click on an issue opens it in the inspector: on an Issues row, and on an issue key on any page. A click with a modifier key or the middle button on a key follows its link to the forge, as today. An open pull request's row on Issues opens in the inspector too; any other pull request reference stays a link. A row's number is a link to the forge, so the two ways work there as well. |
| R3 | Opening, changing and closing the inspected issue keeps the reader's place: the item that was used stays at the same height in the window, no section opens or closes, and no filter or sort changes. The item being inspected is marked in the list, not by colour alone. |
| R4 | For an issue the inspector shows its key and title, a link to the forge, its stage, and what the page's sources hold of: kind, severity, size, theme, tier, whether it was verified, dates filed and closed, the ranking's detail and note, its patterns and duplicates, labels, parent issue, pull requests with their state, and the batches it belongs to with each batch's wave and stage. A batch's stage is worded as the batch's, never as the issue's progress. An unranked issue shows the excerpt the Issues page shows. It says which source it was read from and that source's time. A value the sources do not hold is left out, never guessed. A withheld title or body stays withheld. |
| R5 | On Origins the issue comes from the defect facts: key, title, state, dates, labels where held, closing pull requests, and its classification with source, severity, reason and evidence. Elsewhere it comes from the forge facts and the ranking. Every page but Issues links to the same issue on Issues when that page is there. |
| R6 | The inspector's width is set by dragging its edge or with the arrow keys on that edge, between 320px and 70% of the window. One control gives it the full width and back. The width is remembered per scope, for all pages. |
| R7 | Below 900px the inspector covers the whole window and has a Back control at its top. While it is open the page behind it can be neither scrolled nor reached with Tab. Back returns to the same place in the list. |
| R8 | The page's address names the inspected issue: `<page>.html#inspect=<key>`, with the key's `#` written `%23`. Opening that address opens the inspector and brings the issue's item into view, opening the sections around it for that visit. The browser's Back closes an inspector that a click opened, and moving to another issue adds no step to the history. An address naming an issue the page does not hold opens the inspector with a message and, where there is one, a link to Issues. |
| R9 | A reload, the Batches page's own included, keeps the inspected issue, the scroll position of the page and the open cards. If the issue is no longer on the page, the inspector says so. |
| R10 | Keys: `j` and `k` move to the next and previous issue the page shows, `Enter` opens the one in focus, `Esc` closes, `/` goes to the search field, `?` lists the keys. While the inspector is open `j` and `k` show the next issue in it. They skip what a filter or a closed section hides. The inspector has Previous and Next controls that do the same, and says which of how many it shows. |
| R11 | The keys do nothing while a text field or a menu has the focus or a modifier key is held. `Esc` closes an open menu or key list before the inspector. The key list has a control that turns the letter and symbol keys off, remembered in the browser for all pages; `Enter` and `Esc` keep working. Each page has a visible button that opens the key list. |
| R12 | Every control works with the keyboard alone and shows its focus. On a wide window the focus stays in the list when an issue opens, and `Enter` on the item already shown moves it into the inspector; on a narrow one it moves in at once. Closing puts it back on the item. A screen reader is told which issue is shown. |
| R13 | Issues, Overview and Origins filter with one shared bar, one line high on a wide window: a search field, "Add filter", a chip for each filter in use, "Views", the sort where there is one, and how many items are shown of how many. A chip opens to change its values and has a control that removes it. "Clear" removes all filters and the search. On a phone the chips may take a second line, and nothing makes the page scroll sideways. |
| R14 | Values within one filter mean any of them, and different filters all have to match. An item that has no value for a filter does not match it, except where the filter offers "not set". A filter lists only values the page holds, each with a readable name. When nothing matches, the page says so. |
| R15 | The filters are: on Issues stage, tier, size, severity, theme and verified for issues, CI and merge conflicts for pull requests; on Overview issue kind and batch stage, over the batches of Active waves, Other unfinished waves and All batches, with the planned merge order following the cards; on Origins state and category. Issues keeps its four sort orders. The four older filters are removed. |
| R16 | A view is a page's filters, search and sort. The reader can save the current one under a name, apply, replace and delete it. Views are kept in the browser, per scope and page. Issues has built-in views In flight, Untouched, Verified, XS and S, Done, Red CI and Conflicts, which select what today's chips select and cannot be deleted. Applying a view replaces all filters, the search and the sort. |
| R17 | The page's address carries the current filters, search and sort once the reader changes them, next to the inspected issue, so a copied address shows the same list on another machine with the same page. A filter or value the page does not have is left out and the bar says so. |
| R18 | The filters and sort last used on a page come back on the next visit, per scope and page; the search does not. An address that carries filters wins for that visit and does not replace what is remembered until the reader changes something. |
| R19 | Existing links keep working: every anchor to a section, wave, batch, card, origin or subsystem still shows its target. When a filter hides the target, the filters are cleared for it and the bar says so. Following such a link leaves an open inspector open. |
| R20 | With scripts off every page is complete as today: Issues rows expand in place, keys are links to the forge, and no control that does nothing shows. With browser storage unavailable the inspector, keys and filters work, nothing is remembered, and saving a view says why it cannot. |
| R21 | A page still loads nothing from the network, the same inputs give the same bytes, and no text from the facts, the ranking or the address reaches a script or is read as markup. |
| R22 | The published copy of the Batches page carries no inspector content: its issue keys are links to the forge, as today. |
| R23 | The fr-triage skill, its mirrors and the triage page of the docs describe the inspector, the address form, the keys, the filters and the saved views. |

## Non-goals

- Batch, session, CI-log and timeline detail in the inspector, and its tabs (S3); Follow (S5); an
  issue as it was at an earlier time (S9).
- Separate issue and pull request searches, other filters, grouping, and `total (matching)` counts
  on sections (S4). S4 builds on the bar and its any-of, all-of rule.
- Views shared through the state branch, and any change to the forge, the ranking or the driver.
- The Batches wave cutoff and the History replay controls stay as they are.

## Design

### What a page embeds (`fr/triage/inspector.py`, new)

`issue_record(...)` renders one issue as HTML from `Issue`, `Judgement`, the batches, features and
patterns. It holds the code that builds a row's detail in `render.py`'s `_row` today, so the
Issues row and the inspector show one text. A record has a heading (key, title, forge link) that
the page's CSS hides inside a row, where the summary already shows it. `pr_record` does the same
for `_pr_row`, and `origin_record` for Origins.

`Records` maps a key to its record, built on demand. `page_shell` takes it as `records` and
embeds, after `main`, one `<template data-record="<key>">` for each key that the body marks with
`data-inspect` and that has no Issues row, in order of first use. A template is inert, so with
scripts off it shows nothing. An issue named only inside an inspected text has no template unless
the page also shows it; a click there follows the link to the forge.

`Linker` gains the set of keys that can be inspected and adds `data-inspect="<key>"` to the
links it writes for them in `key_link` and `prose`. The links Origins, Architecture and the
duplicates block write by hand go through it. Matching in `prose` is by the reference's own
`owner/repo`, so two repositories with the same number never mix.

On the live scope this adds up to about 0.9 MB to Overview, Batches and History (611 issues at
1.4 KB) and more to no other page. The delivery measures it.

`strip_nav`, which prepares the published copy, becomes `published_copy`: it also removes the
templates and the `data-inspect` attributes.

### The inspector's script

`INSPECT_SCRIPT` is a constant in `inspector.py`, part of `SHELL_SCRIPT`. It clones the row's
detail or the template into the panel, never parses text as HTML, and looks a key up by comparing
attribute values, not by building a selector. It writes the panel itself, so a page with scripts
off has none.

*Place.* It notes the used item's distance from the window's top before the page narrows or
widens, and scrolls by the difference after it. The drag does the same while it runs.

*Address.* One function pair, `frAddress.read` and `frAddress.write`, owns the part of the address
after `#` for the inspector and the filters. State is `name=value` pairs joined by `&`
(`#inspect=super-fr%232311&stage=pr-open,in-progress&sort=cheap`). A hash whose first pair has no
`=` is an anchor and belongs to the fold and tab scripts, as today. Only the hash changes, which
browsers allow for a file opened from disk. Opening pushes one history entry, everything else
replaces it. The entries fr writes carry a marker in `history.state`; Back to a marked entry
applies what it says, and an entry without one (an anchor the reader followed) leaves the
inspector and the filters as they are.

*Reload.* The Batches script restores its scroll position unless an anchor is in the address; a
state address is not an anchor. The inspector brings an item into view only when the navigation
is not a reload.

*Items.* `j` and `k` walk the elements that open an issue, in page order, that are rendered and
not hidden, one stop per run of the same key.

### The filter bar (`fr/triage/filters.py`, new)

`filter_bar(...)` takes the page's `Dimension`s (id, name, values with their names), its sort
orders, its built-in views and the noun for the count, and returns the bar, hidden until its
script shows it. Items carry `data-f-<dimension>`, a space-separated list of value ids, and
`data-search`. `FILTER_SCRIPT` is one constant for all three pages. After it applies a filter it
dispatches one `fr:filtered` event on `document`; the page's own small script (the merge order on
Overview, the fold counts on Origins) and the inspector's position text listen to it.

The menus are placed in the window rather than inside the scrolling chip strip, which would cut
them off. The bar is the page's `--local` sticky bar; `--local` follows its height.

| Page | Items | Where the bar is |
|---|---|---|
| Issues | issue rows and pull request rows | where the filter bar is today |
| Overview | batch rows of the wave tables, batch cards | above Active waves |
| Origins | rows of "Every issue" | above its groups |

An authored manifest names the bar on Issues as `filter-bar`, as today. On Overview the bar comes
with the first section it acts on that the page shows. The kind toolbar `#closing-order` and the
stage fieldset are removed; `#closing-order` stays as the bar's id there, because it is a link
target.

The remembered entries are `fr-triage:<scope>:<page>:filters` and `:views`,
`fr-triage:<scope>:inspector` (width) and `fr-triage:keys`. The old `fr-triage:view` is not read:
it named no scope.

## Design shape

```diff
  packages/fr/src/fr/triage/
+   inspector.py        # issue_record, pr_record, Records, INSPECT_CSS, INSPECT_SCRIPT
+   filters.py          # Dimension, filter_bar, FILTER_CSS, FILTER_SCRIPT
    shell.py            # page_shell(records=): templates after main; SHELL_SCRIPT + INSPECT_SCRIPT
    components.py       # Linker marks inspectable keys; strip_nav -> published_copy
    render.py           # rows and Overview use the bar and the records
-                       # SCRIPT, FILTER_BAR, STAGE_FILTER_SCRIPT, KIND_FILTER_SCRIPT
    origins.py          # origin_record, the bar
-                       # STATE_FILTER_SCRIPT
    kanban_render.py    # records; scroll restored beside a state address
    history.py, architecture.py   # records, links through Linker
  packages/fr/src/fr/commands/
    triage_kanban_cmd.py          # publish hands over published_copy
```

```text
+------------------------------------------------------------------------------+
| owner/repo   Overview  Issues  Batches  Origins  Architecture  History   [?] |
+------------------------------------------------+-----------------------------+
| [search] [Add filter] (Stage: a, b x) [Views]  | < Prev  Next >  3 of 48     |
|          [sort]                 48 of 904 shown |              [full] [close] |
|  #2310  title ................ pr-open         | super-fr#2311        forge  |
| >#2311  title ................ in-progress     | title                       |
|  #2312  title ................ backlog         | stage, kind, severity, size |
|                                                | detail, note, PRs, batches  |
|                                                | read from forge facts 08:01 |
+------------------------------------------------+-----------------------------+
```

```text
click on an item  ->  note its height  ->  push #inspect=<key>  ->  clone the record
                  ->  page narrows     ->  scroll by the difference
Back or Esc       ->  close            ->  scroll by the difference  ->  focus the item
```

## Verification

strategy: candidate
- triage-inspect-docs: none — `fr docs check` in CI, the mirror and README tripwires and the `docs-accuracy` lens verify the pages

`tests/scenarios/triage-interactions.sh` runs the installed candidate over fixture state with two
repositories that share an issue number, a withheld title, an unranked issue, a duplicate, an open
pull request and a published copy. It checks the files: which keys are marked, one template per
marked key, the record's text, the bar and its values, the kept anchors, nothing from the network,
and equal bytes from a second render. The scripts are unit-tested under node (address, order of
items, any-of and all-of, views, storage that throws, reload). A real browser drives the pages of a
realistic scope at 1440px and 390px wide, light and dark, with a mouse, with the keyboard alone and
with scripts off, for the rows' `visual` states; its evidence is redacted.

The scenarios and unit tests that use the removed controls move to the new ones; they are evidence
for other rows, so what they check stays.

## Test Plan

Nothing to walk: the pages are files a command writes, and the candidate walk and the browser evidence exercise them before the merge.

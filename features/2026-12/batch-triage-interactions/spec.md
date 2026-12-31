---
fr_schema: 4
epic: triage-experience#S2
---
# Inspect an issue, move through a list and filter it without losing your place

Second child of the triage-experience epic (super-fr#2311). It adds to the S1 shell one issue
inspector, one set of keys, and one compact filter bar with saved views, for every triage page.
It keeps to `epic:triage-experience#D5` (pages work offline and embed no logs or transcripts) and to
the epic's Brief (private observations stay out of shared reports).

## Background

What the code does today, read on `d0e055296d` and on a live scope with 909 issues (233 open):

- An Issues row is a `<details class="row">` with no `id`, so no link can name an issue. Opening
  one pushes the rows below it down. A key on another page is a link to GitHub, so reading an
  issue there leaves the report.
- `Linker` (`components.py`) writes most issue links. Others are written by hand: Origins
  (`_issue_row`), Architecture (`_issue_ref`), Batches (`_member`, `_held_item`), and on Issues
  Possible duplicates, the duplicates block, Parked and Closed but in progress.
- Three scripts read the address on their own (`TABS_SCRIPT`, `FOLD_SCRIPT`,
  `STAGE_FILTER_SCRIPT`), and the Batches script tests it before it restores the scroll position.
  The shell's script runs after the page's.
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
| R4 | For an issue the inspector shows its key and title, a link to the forge, its stage, and what the page's sources hold of: kind, severity, size, theme, tier, whether it was verified, dates filed and closed, the ranking's detail and note, its patterns and duplicates, labels, parent issue, pull requests with their state, and the batches it belongs to with each batch's wave and stage. A batch's stage is worded as the batch's, never as the issue's progress. An unranked issue shows the excerpt the Issues page shows. It says which source it was read from and that source's time. A value the sources do not hold is left out, never guessed. A withheld title or body stays withheld. For an open pull request it shows what its row shows: title, forge link, CI, merge state, delivery verdict and note, implementation anchor, and the source and its time. |
| R5 | On Origins the issue comes from the defect facts: key, title, state, dates, labels where held, closing pull requests, and its classification with source, severity, reason and evidence. An issue those facts do not hold yet comes from the forge facts, and says so. Elsewhere it comes from the forge facts and the ranking. Every page but Issues links to the same issue on Issues, when that page is there and the forge facts hold the issue. Issues can open every issue of the forge facts. |
| R6 | The inspector's width is set by dragging its edge or with the arrow keys on that edge, between 320px and 70% of the window. One control gives it the full width and back. The width is remembered per scope, for all pages. |
| R7 | Below 900px the inspector covers the whole window and has a Back control at its top. While it is open the page behind it can be neither scrolled nor reached with Tab. Back returns to the same place in the list. |
| R8 | The page's address names the inspected issue: `<page>.html#inspect=<key>`, with the key's `#` written `%23`. Opening that address opens the inspector and brings the issue's item into view, opening the sections around it for that visit. The browser's Back closes an inspector that a click or a key opened, and Forward opens it again; neither moves the page or changes a filter. Moving to another issue adds no step to the history. The Back control, the close control and `Esc` always close it: by going back when the current step is the one that opened it, else in place. An address naming an issue the page does not hold opens the inspector with a message and, where there is one, a link to Issues. |
| R9 | A reload, the Batches page's own included, keeps the inspected issue, the scroll position of the page and the open cards. A card opened only to show an inspected issue is not remembered as opened by the reader. If the issue is no longer on the page, the inspector says so. |
| R10 | Keys: `j` and `k` move to the next and previous issue the page shows, `Enter` opens the one in focus, `Esc` closes, `/` goes to the search field, `?` lists the keys. While the inspector is open `j` and `k` show the next issue in it. They skip what a filter or a closed section hides. The inspector has Previous and Next controls that do the same, and says which of how many it shows. |
| R11 | The keys do nothing while a text field or a menu has the focus or a modifier key is held. `Esc` closes an open menu or key list before the inspector. The key list has a control that turns the letter and symbol keys off, remembered in the browser for all pages; `Enter` and `Esc` keep working. Each page has a visible button that opens the key list. |
| R12 | Every control works with the keyboard alone and shows its focus. On a wide window the focus stays in the list when an issue opens, and `Enter` on the item already shown moves it into the inspector; on a narrow one it moves in at once. Closing puts it back on the item. A screen reader is told which issue is shown. |
| R13 | Issues, Overview and Origins filter with one shared bar, one line high on a wide window: a search field, "Add filter", a chip for each filter in use, "Views", the sort where there is one, and how many items are shown of how many. A chip opens to change its values and has a control that removes it. "Clear" removes all filters and the search. Where the bar is narrow (a phone, a small window, or beside the inspector) the chips take a second line that scrolls sideways and says how many filters are in use, and under 640px of bar the sort is in Views. A message of the bar is one more line while it shows; a message about a menu shows in that menu. Nothing makes the page scroll sideways. |
| R14 | Values within one filter mean any of them, and different filters all have to match. An item that has no value for a filter does not match it, except by the value "not set", which size, severity and theme offer. A filter lists only values the page holds, each with a readable name. When nothing matches, the page says so. |
| R15 | The filters are: on Issues stage, tier, size, severity, theme and verified for issues, CI and merge conflicts for pull requests; on Overview issue kind and batch stage, both over the batches of Active waves, Other unfinished waves and All batches, with the planned merge order following the cards; on Origins state and category. The bar counts each issue, pull request or batch once, however often the page shows it. Issues keeps its four sort orders. The four older filters are removed; the number of open issues of each kind stays readable in Active waves. |
| R16 | A view is a page's filters, search and sort. The reader can save the current one under a name, apply, replace and delete it. Views are kept in the browser, per scope and page. Issues has built-in views In flight, Untouched, Verified, XS and S, Done, Red CI and Conflicts, which select what today's chips select and cannot be deleted. Applying a view replaces all filters, the search and the sort. |
| R17 | The page's address carries the current filters, search and sort once the reader changes them, next to the inspected issue, so a copied address shows the same list on another machine with the same page, also when no filter is in use. A filter or value the page does not have, in an address, a saved view or what is remembered, is left out and the bar says so. A value the filter knows but no item holds now (a stage, for example) stays in use and selects nothing. |
| R18 | The filters and sort last used on a page come back on the next visit, per scope and page; the search does not. An address that carries filters wins for that visit and does not replace what is remembered until the reader changes something. |
| R19 | Existing links keep working: every anchor to a section, wave, batch, card, origin or subsystem still shows its target. When a filter or the search hides the target, all filters and the search are cleared before it is shown, the bar says so, and what is remembered does not change. Following such a link keeps an open inspector and the address's filters; where the inspector covers the page it gives way so the target shows (a phone: it closes and Back brings it back; full width: it goes back to its width). An inspected issue whose items a filter hides opens in the inspector, and the filters stay. |
| R20 | With scripts off every page is complete as today: Issues rows expand in place, keys are links to the forge, and no control that does nothing shows. With browser storage unavailable the inspector, keys and filters work, nothing is remembered, and saving a view says why it cannot. |
| R21 | A page still loads nothing from the network, the same inputs give the same bytes, and no text from the facts, the ranking, the address or the browser's storage reaches a script or is read as markup. |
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

### What a page embeds (`fr/triage/records.py`, new)

`issue_record(...)` renders one issue as HTML from `Issue`, `Judgement`, the batches and the
patterns. It takes over the code that builds a row's detail in `render.py`'s `_row`, with the
helpers that code needs (`esc`, `inline`, `issue_title`, `_safe_url`, `Nested`,
`_duplicates_block`, `EXCERPT`), so the Issues row and the inspector show one text and every
renderer can import the module. Their importers move to it. A record has a heading (key, title,
forge link) that the CSS hides inside a row, where the summary already shows it. `pr_record` does
the same for `_pr_row`, and `origin_record`, in `origins.py`, for Origins.

`Records` maps the key of each issue the page's sources hold to its record, built on demand. It
also gives `Linker` its set of inspectable keys: issues only, never a pull request. `key_link`
and `prose` add `data-inspect="<key>"` to the links they write for those keys, and the links written by hand
(Background) go through the Linker, with their own text where they show a title. `prose` matches
by the reference's own `owner/repo`, so two repositories of different names with the same number never
mix. An open
pull request row on Issues carries its marker on the row, not on a link.

`page_shell` takes `records` and reads the markers from the body it is given, as `strip_nav` reads
the nav block. After `main` it embeds one `<template data-record="<key>">` for each marked key,
in order of first use. Issues passes the keys itself: every issue of the facts that has no row, so
parked issues, duplicates and links inside a row's text open too. A template is inert, so with
scripts off it shows nothing. The links inside a template are marked but add no template: where the
page has neither a row nor a template for a key, the script lets the link go to the forge.
Origins learns which issues Issues can open from the forge facts, when they are there.

`render_board` takes the Linker and the records from `write_board`, which holds the facts and the
judgements. `strip_nav`, which prepares the published copy, becomes `published_copy`: it also
removes the templates and the markers.

A record is at least today's 1.4 KB, so on the live scope Overview, Batches and History (up to 611
issues) and Origins (753) grow by about 1 MB each, Architecture (the 233 open issues) by about
0.4 MB and Issues by about 0.6 MB, mostly the facts each row's record lists. The delivery measures it.

### The address (`ADDRESS_SCRIPT` in `fr/triage/inspector.py`, new)

`inspector.py` holds the constant scripts and CSS of the inspector and imports nothing from the
renderers, so the shell can import it. `ADDRESS_SCRIPT` is the first script of every page, before
the page's own, and is the one reader and writer of the part of the address after `#`:

    #[anchor][&]name=value&name=value      e.g. #inspect=super-fr%232311&stage=pr-ready,in-progress

A first part with no `=` is an anchor. Names and values are percent-encoded; a list is
comma-separated. Once the reader changed the filters and none is left, the address says
`filter=none`, so it does not read as one that says nothing about filters.

It marks every history entry it has seen in `history.state`, the first one on load, and so tells
three cases apart:

- **A link the reader followed, or an address typed over** (an entry with no mark). It marks the
  entry, adds the current state to the address after the anchor, and announces the anchor with one
  event, `fr:anchor`, on `document`. The fold and tab scripts and the filter bar listen to that
  event in place of `hashchange` and their own click handlers.
- **Back and Forward** (a marked entry). Only the inspected issue is taken from it; the current
  filters are written into it. No anchor is announced and the page does not scroll.
- **A change fr makes.** Opening pushes an entry and marks it as the one that opened; moving to
  another issue and every filter change replace the current one and keep that mark. Closing goes
  back from an entry with that mark, and replaces any other (an anchor followed meanwhile, a page
  opened at the address). The anchor is dropped, as the
  reader has moved on.

Each entry also keeps the reader's position and which sections differ from how the page loads. On a
return (a reload, or a step back from another page) those are restored and nothing is announced or
revealed. On a visit it announces an anchor once, after the page's scripts ran, so the bar has cleared the
filters that hide the target before the fold script scrolls to it. Only the hash ever changes, which
browsers allow for a file opened from disk.

### The inspector (`INSPECT_SCRIPT`, `INSPECT_CSS`)

It is part of `SHELL_SCRIPT` and builds the panel itself, so a page with scripts off has none. It
clones the row's record or the template into the panel, never parses text as HTML, and finds a key
by comparing attribute values, not by building a selector.

*Place.* It notes the used item's distance from the window's top before the page narrows or
widens, and scrolls by the difference after it. The drag does the same while it runs. If the item
is hidden by then, the first item in view takes its part.

*Return.* On a visit the inspector opens the `details` around the issue's item, on History the
wave's row through its button, and brings the item into view. On a return the entry's own sections
and position are restored instead, on every page; the Batches script restores its own position only
on a visit whose address names nothing. Cards it opens for
that carry a mark that the Batches script's `save` skips until the reader uses the card.

*Items.* `j` and `k` walk the elements that open an issue, in page order, that are rendered and
not hidden, one stop per run of the same key.

### The filter bar (`fr/triage/filters.py`, new)

`filter_bar(...)` takes the page's `Dimension`s (id, name, values with their names), its sort
orders, its built-in views and the noun for the count, and returns the bar, hidden until its
script shows it. Items carry `data-item` (their identity, for the count), `data-search` and
`data-f-<dimension>`, a space-separated list of value ids. `FILTER_SCRIPT` is one constant for all
three pages. After it applies a filter it dispatches `fr:filtered` on `document`; the page's own
small script (the merge order on Overview, the group counts on Origins) and the inspector's
position text listen to it, and the inspector reads the state once when it starts.

The menus are placed in the window rather than inside the scrolling chip strip, which would cut
them off. The bar is the page's `--local` sticky bar; `--local` follows its height. View names and
values are written as text, and stored entries are checked like the address.

| Page | Item | Values it carries |
|---|---|---|
| Issues | issue row | stage, tier (or unranked), size, severity, theme (each of the three or `not set`), verified yes or no |
| Issues | pull request row | CI pass, pending or fail; conflicts yes or no; no issue value |
| Overview | wave table row, batch card | the batch's stage, and the kinds of its issues |
| Origins | row of "Every issue" | state, category |

The bar stands before the first section it acts on that the page shows, outside every fold, so a
closed section never hides it: on Issues `backlog`, `awaiting-live` and `prs`, on Overview `waves`,
`other-waves` and `batches`, on Origins "Every issue". A page that shows none of them has no bar.
The kind toolbar `#closing-order`, which nothing links to, and the stage fieldset are removed; the
toolbar's counts of open issues by kind become a line of text in Active waves.

The remembered entries are `fr-triage:<scope>:<page>:filters` and `:views`,
`fr-triage:<scope>:inspector` (width) and `fr-triage:keys`. The old `fr-triage:view` is not read:
it named no scope.

### Docs

The fr-triage skill, with its OpenCode and Hermes mirrors, and `docs/explainers/fr-triage.md`
describe the inspector, the address form, the keys, the filters and the saved views.

## Design shape

```diff
  packages/fr/src/fr/triage/
+   inspector.py        # ADDRESS_SCRIPT, INSPECT_SCRIPT, INSPECT_CSS: constants, no renderer import
+   records.py          # issue_record, pr_record, Records, and render.py's text helpers
+   filters.py          # Dimension, filter_bar, FILTER_CSS, FILTER_SCRIPT
    shell.py            # page_shell(records=): address script first, templates after main
    components.py       # Linker marks inspectable keys; fold and tab scripts hear fr:anchor
-                       # strip_nav -> published_copy
    render.py           # rows and Overview use the bar and the records
-                       # SCRIPT, FILTER_BAR, STAGE_FILTER_SCRIPT, KIND_FILTER_SCRIPT
    origins.py          # origin_record, the bar
-                       # STATE_FILTER_SCRIPT
    kanban_render.py    # render_board(linker, records); scroll kept beside a state address
    history.py, architecture.py    # records, links through Linker
  packages/fr/src/fr/commands/
    triage_kanban_cmd.py           # write_board passes linker and records; publish -> published_copy
  plugins/super-fr/skills/fr-triage/SKILL.md, docs/explainers/fr-triage.md   # + mirrors
+ tests/scenarios/triage-interactions.sh
```

```text
+------------------------------------------------------------------------------+
| owner/repo   Overview  Issues  Batches  Origins  Architecture  History   [?] |
+------------------------------------------------+-----------------------------+
| [search] [Add filter] (Stage: a, b x) [Views]  | < Prev  Next >  3 of 48     |
|          [sort]                 48 of 904 shown |              [full] [close] |
|  #2310  title ................ pr-ready        | super-fr#2311        forge  |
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
follow #batch-x   ->  mark the entry, add the state  ->  fr:anchor  ->  bar clears what hides it
                  ->  folds open, scroll
```

## Verification

strategy: candidate
- triage-inspect-docs: none — `fr docs check` in CI, the mirror and README tripwires and the `docs-accuracy` lens verify the pages

`tests/scenarios/triage-interactions.sh` runs the installed candidate over fixture state with two
repositories that share an issue number, a withheld title, an unranked issue, a duplicate, an open
pull request and a published copy. It checks the files: which keys are marked, one template per
marked key, the record's text, the bar and its values, the kept anchors, nothing from the network,
and equal bytes from a second render. The scripts are unit-tested under node (the three address cases, Back after a filter change,
Back to an anchor, a link to a filtered-out target, order of items, any-of and all-of, views,
stored values the page lacks, storage that throws, a reload with an anchor, closing after a followed
anchor, `filter=none`, an inspected issue under a filter, a revealed card that is not saved). A real browser drives the pages of a
realistic scope at 1440px and 390px wide, light and dark, with a mouse, with the keyboard alone and
with scripts off, for the rows' `visual` states; its evidence is redacted.

The scenarios and unit tests that use the removed controls move to the new ones; they are evidence
for other rows, so what they check stays.

## Test Plan

Nothing to walk: the pages are files a command writes, and the candidate walk and the browser evidence exercise them before the merge.

## Implementation Plans

| Plan | Repo | File | Depends on |
|------|------|------|------------|
| 2026-12-batch-triage-interactions--triage-interactions | `derio-net/super-fr` | `2026-12-batch-triage-interactions--triage-interactions` | — |

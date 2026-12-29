---
fr_schema: 4
epic: triage-experience#S1
---
# One report shell for every triage page, and an Overview in place of the Backlog

First child of the triage-experience epic (super-fr#2310). It gives the six triage pages one
frame and turns the Backlog page into an Overview. It implements the offline half of
`epic:triage-experience#D5` (generated reports work offline).

## Background

What the code does today, read on `ebbf5e5f4a` and on a live scope with 213 open issues:

- Six pages come from five renderers (`render.py` for Backlog and Issues, `kanban_render.py`,
  `history.py`, `origins.py`, `architecture.py`). Each writes its own `<html>`, masthead and base
  CSS. Backlog, Issues, Origins and Architecture are 1040px wide, Batches takes the full width,
  and History mixes both, so the page links sit at a different place on each page.
- `FONTS` (`render.py`) loads IBM Plex from Google Fonts on every page.
- Each masthead words its dates in its own way. None shows an age.
- `html, body { overflow-x: hidden }` makes `body` a scroll container, so `position: sticky`
  inside a page (the Issues filter bar) has nothing to stick to.
- `fold()` (`components.py`) is the one section fold. Nothing remembers its state. The Batches
  page reloads itself and keeps only its open cards, its columns and the scroll position.
- The Backlog opens with "Since last report", then 46 "Needs you now" rows, 50 "Next up" rows,
  a tab per unfinished wave, and an open section of 264 batch cards.

## Requirements

| ID | Requirement |
|----|-------------|
| R1 | Every triage page is written through one shell function that owns the document, the top bar, the masthead, the base CSS and the closing scripts. No renderer writes its own `<html>`, `<head>` or masthead. |
| R2 | The top bar holds the scope and the page links, in the registry's order, at the same position and height on every page. It stays visible while the page scrolls. A page's own sticky bar (the Issues filter, the History section links) sticks below it, and a link to an anchor never lands under a sticky bar. |
| R3 | Content is up to 1600px wide and centred. Running prose keeps a readable line length (at most 80 characters). A board (Batches, the History replay) uses the full window width. At 390px wide no page scrolls sideways as a whole, and the top bar is one line whose links scroll sideways, with the current page's link in view. |
| R4 | Every page uses the same font, base size, heading sizes and colour tokens. IBM Plex Sans (400, 500, 600) and IBM Plex Mono (400, 500) are embedded in each page from unmodified font files shipped in the `fr` wheel with their licence. fr's own markup requests nothing from the network when a page is opened (an authored fragment may, and is its author's). |
| R5 | Under its title every page has one line of source dates in the same place and form: each source's name and its exact UTC time, `YYYY-MM-DD HH:MM UTC`. The names are fixed: `forge facts` and `rendered` on every page, except that Origins says `defect facts` for its own collected facts in place of `forge facts`; `ranking` on Overview and Issues; `latest snapshot` on History. The command that wrote the page is in the footer, in one form on every page. A source with no time says `never`; a time fr cannot read is shown as it was written. |
| R6 | Each source date also shows its age (`14 min ago`), which keeps counting while the page is open. The age is computed in the browser, so the same inputs still render the same bytes. With scripts off, or with a time that cannot be read or lies more than a minute in the future, only the date shows. The page gives no verdict on whether an age is too old. A ranking, which is a date with no time, shows its age in days. |
| R7 | A section the reader opens or closes stays that way across a refresh, a render and a return to the page, on every page, per scope, page and section. Only the reader's own action is remembered: a link that opens a section to show its target does not change what is remembered. The "show all" lists (R12) and the Batches page's "Time per wave" blocks are remembered in the same way. |
| R8 | When a closed section's set of items differs from the set the reader last saw in it, its header shows the new count and a "changed" mark. Opening the section clears the mark. A section is never opened or closed because its content changed. The first visit to a page shows no mark. |
| R9 | With scripts off or browser storage unavailable, every page is complete and its sections start in their default state. |
| R10 | The Backlog page becomes Overview: title `Overview`, file `overview.html`, command `fr triage overview`, fragment directory `overview/`. A render deletes the old `backlog.html` and `triage.html`. `fr triage backlog` and `fr triage render` keep working: each says the new name, `fr triage overview`, then does the same. The footer, the help texts and `--open` name Overview. Where there is no `overview/`, the manifest and fragments are read from `backlog/`, else `board/`, with the note the pages already give. `overview/` travels in the scope's state branch and export like the other fragment directories. |
| R11 | Overview's sections are, in order: Needs you now, Active waves, Next up (open); Other unfinished waves, Since last report, All batches (closed). A manifest that names the sections in another order still decides the order. A section it does not name comes after its entries, as on every page, and the command says so. |
| R12 | Needs you now groups its rows by who or what must act: one group per label a row shows today (`Needs you · Tester`, `Merge queue needs you`, …), so two kinds with one label are one group. Groups come in the order their first rows have today. Each group shows its label, its count and its first 5 rows; the rest are behind "Show all <n>". Next up shows its first 10 rows and puts the rest behind the same control. No row is dropped, and with scripts off the control still opens. |
| R13 | Active waves holds each unfinished wave in which at least one batch was dispatched. The highest wave number comes first. A wave shows how many of its batches are merged, merged with issues still open, in flight, waiting and ended without merging, which together are all its batches (a count of zero is left out), plus how many need you, then its batch table. With no such wave it says so. |
| R14 | Other unfinished waves holds each unfinished wave with no dispatched batch, and the batches with no wave. The kind filter acts on both wave sections. |
| R15 | All batches holds the batch cards, the stage filter and the planned merge order, as the Batches section did. Every link to a batch card or an unfinished wave, from any page, opens the section that holds it and shows it. |
| R16 | The page links on a page rendered by an older fr are brought up to date by a render, as before, and a link to Overview appears only when `overview.html` exists. |
| R17 | The fr-triage and fr-audit skills, their mirrors, the triage and wave-driver pages, the CLI reference and `AGENTS.md` name Overview, its command and its file. |

## Non-goals

- No Roadmap, Operations or Archive page, no inspector, saved views or keyboard navigation, no
  filter change on Issues, no change to what Origins or Architecture measure or date beyond R5
  (later children of the epic).
- No new collected data, no change to the driver's decisions, no cross-epic graph.
- No automatic reload of Overview. The Batches page keeps its own.

## Design

### The shell (`fr/triage/shell.py`, new)

`page_shell(...)` returns the whole document. It takes the page key, the scope, the masthead's
title, the sources, the notes, the present pages, the body, the page's own CSS and script, and
the page's extras for the masthead (counts, banner) and the `body` attributes. It replaces the
five hand-written documents, `BASE_CSS`, `CHROME_CSS`, `GUTTER_CSS`, `FONTS`, `rendered_by` and
the base rules repeated in `render.py`, `kanban_render.py` and `origins.py`. Every page calls it,
so `body` always carries `data-scope` and `data-page`, which the scripts key on.

Layout: `main` has no maximum width; its children are capped at 1600px and centred, except
`.wide`, which takes the window. The bar's inner row has the same cap and padding, so its links
do not move between pages. The bar's height is one CSS variable, `--bar`. Local sticky bars use
`top: var(--bar)` and are one line high at every width: the Issues filter no longer wraps, it
scrolls sideways. Their height is `--local` (0 on a page with none), and `scroll-padding-top` is
the sum of both. `overflow-x: clip` replaces `hidden`, so sticky elements work. On load a constant
script scrolls the bar's links sideways to the current one; with scripts off the reader does.

`page_header` keeps writing the one-line `<nav class="pages">` block. `refresh_navs` and
`strip_nav` therefore keep working on pages of this and of an older fr. The published copy of the
Batches page keeps its bar, with the scope and no links.

A link to `backlog.html` inside the body of a page an older fr wrote stays dead until that page is
rendered again (the driver renders every page in a pass), and between an upgrade and the first
render of Overview the other pages show no link to it. Both follow from deleting the old file.

### Fonts (`fr/triage/fonts/`)

Five unmodified `Latin1` WOFF2 files from IBM's `@ibm/plex-sans` and `@ibm/plex-mono` packages,
about 102 KB together, and `LICENSE.txt` (SIL OFL 1.1). `shell.py` reads them once per process
through `importlib.resources` and writes `@font-face` rules with `data:` URLs, which adds about
136 KB to a page. Characters outside the files fall back to the system font.

### Source dates and ages

`Source(name, at)` holds a source's name and its raw time. The shell renders
`<time datetime="…">` with the exact UTC text, followed by an empty span the constant `AGE_SCRIPT`
fills and updates every 30 seconds. `ranked_at` is a date and is shown as `YYYY-MM-DD`; its age
counts UTC days (`today`, `3 days ago`). A time that is missing or cannot be read is plain text, with
no `<time>` element and no age.

### Remembered sections

`fold()` gains `items`: the identities of what the section holds. It writes `data-rev`, a short
hash of the sorted set. The count beside the mark is the section's current total. These folds pass
`items`:

| Page | Fold | Identity of an item |
|---|---|---|
| Overview | Needs you now | kind and ref of the row |
| Overview | Next up | kind and ref of the row |
| Overview | Active waves, Other unfinished waves | wave key, batch id and stage |
| Overview | Since last report | change, item, before and after |
| Overview | All batches | batch id and stage |
| Issues | every section but Debt | issue key, PR, feature title or pattern title |
| Origins | each origin group | issue key |
| History | Earlier queue reports | the report's repo and start |

Every other fold, authored fragments included, is remembered but never marked. `FOLD_SCRIPT` keeps one entry
in `localStorage` per `fr-triage:<scope>:<page>:fold:<id>`:

- `open`, written only when the reader activates the summary (a click event, which a key press
  on a summary fires too), never on the `toggle` a script or a link causes;
- `seen`, the `data-rev` last shown while the section and every section around it were open, or
  the one present on the first visit.

On load the stored `open` is applied first, then marks are set, then a hash link reveals its
target, so a link always wins for that visit. The mark is text (`changed`), not colour alone.
Every storage access is guarded.

"Show all" is a plain `<details>` with its own id, remembered through the same script by the
attribute `data-remember`; so are the "Time per wave" blocks. Their ids are fixed: `needs-all-<slug of
the label>`, `next-up-all`, `wave-time-<wave key>`.

### Overview

The page key becomes `overview`. Every use of the old key moves with it: the MOVED maps of Issues,
Architecture and History (their values name the page that owns a section), `wave_href` and
`batch_href`, the links Origins and History build, and the driver's page loop, whose
`backlog_only` becomes `overview_only`.

`BACKLOG_GENERATED` becomes `OVERVIEW_GENERATED = ("needs", "waves", "next-up", "other-waves",
"since", "batches")`. The names an existing manifest uses keep working. `render_backlog` and
`write_backlog` are renamed to `render_overview` and `write_overview`, with their callers (the
driver's ports included). The issue stage `backlog` and the Issues section "Backlog by tier" are
about issues and keep their names.

A wave is active when it has a number, `finished_waves` does not hold it and `last_dispatch` finds an
event on one of its batches. The group of batches with no wave (`UNWAVED`) always goes to Other
unfinished waves. A wave's summary counts the derived stages: `merged`; `partial` as merged with
issues still open; `dispatched` and `pr-open` as in flight; `proposed` as waiting; `cancelled`,
`abandoned`, `obsolete` and `left-scope` as ended without merging. A batch needs you when a
Needs-you-now row's `ref` is its id, its PR (`owner/repo#n`) or one of its issue keys, and it counts
once. The rows are computed once per render and shared by both sections.

The waves are no longer tabs. Each is a block with the id `wave-panel-<key>` inside the fold `waves`
or `other-waves`, so links from History and Next up still find it. The kind toolbar (`#closing-order`)
stays at the top of `waves`, also when no wave is active, and `KIND_FILTER_SCRIPT` acts on the rows of
both folds.

`Legacy` holds an ordered list of old files and an ordered list of old fragment directories.
`remove_legacy` deletes each old file that exists.

## Design shape

```diff
  packages/fr/src/fr/
    triage/
+     shell.py            # page_shell, Source, SHELL_CSS, AGE_SCRIPT, embedded fonts
+     fonts/              # 5 IBM Plex Latin1 woff2 + LICENSE.txt
      components.py       # PAGES: backlog -> overview; Legacy lists; fold(items=); FOLD_SCRIPT remembers
-                         # BASE_CSS, CHROME_CSS, GUTTER_CSS, rendered_by
      render.py           # render_backlog -> render_overview, render_issues; both through page_shell
-                         # FONTS, _masthead's own dates, base CSS
      kanban_render.py    # Batches through page_shell
      history.py          # History through page_shell; MOVED -> overview
      origins.py          # Origins through page_shell
      architecture.py     # Architecture through page_shell; MOVED -> overview
      state_ref.py, state_sync.py   # + overview/
      wave_driver_ports.py, wave_driver_execute.py   # write_backlog -> write_overview
    commands/
      triage_cmd.py       # write_overview; overview; backlog and render as old names
      triage_batch_cmd.py # the port's name
      triage_{kanban,history,origins,architecture}_cmd.py   # what each page passes to the shell
  plugins/super-fr/skills/{fr-triage,fr-audit}/SKILL.md   # + mirrors, docs, AGENTS.md
```

```text
+--------------------------------------------------------------- sticky bar, same on all pages
| owner/repo   Overview  Issues  Batches  Origins  Architecture  History
+---------------------------------------------------------------
  Overview
  What do I do next?
  forge facts 2026-12-29 22:33 UTC (14 min ago) · ranking 2026-12-29 (today) · rendered 2026-12-29 22:37 UTC (10 min ago)
  v Needs you now 46      Needs you · Tester 40: 5 rows, Show all 40 | ...
  v Active waves 2        Wave 40: 4 in flight, 9 waiting · 1 needs you + table
  v Next up 50            10 rows, Show all 50
  > Other unfinished waves 1
  > Since last report 4   changed
  > All batches 264
```

## Verification

strategy: candidate
- triage-shell-docs: none — `fr docs check` in CI, the mirror and README tripwires and the `docs-accuracy` lens verify the pages

`tests/scenarios/triage-shell.sh` runs the installed candidate over fixture state and checks the
files the six commands write: one bar in one form, the source dates, nothing in the whole
document that loads from the network, the embedded fonts, the fold attributes, Overview's sections, groups, "Show all"
controls and wave counts, a needs-you row of each kind of `ref`, a manifest
that does not name `other-waves`, the old commands, their message and the removal of old files. The scripts' behaviour
(remembering, marks, ages, links into closed sections) is unit-tested under node, and driven in a real browser with screenshots at 1440px and 390px wide in light and dark, for the rows' `visual`
states.

The existing scenarios that read `backlog.html` (`approver-list`, `merge-train-label-gate`,
`merge-train-red-recovery`, `operator-waits`, `triage-board-truth`, `triage-config-skew`,
`triage-nav-pages`, `fixtures/epics/triage.py`) and the unit tests that use the old names move to the new
ones; they are evidence for other rows, so what they check stays.

## Test Plan

Nothing to walk: the pages are files a command writes, and the candidate walk and the browser evidence exercise them before the merge.

## Implementation Plans

| Plan | Repo | File | Depends on |
|------|------|------|------------|
| 2026-12-batch-triage-shell--triage-shell | `derio-net/super-fr` | `2026-12-batch-triage-shell--triage-shell` | — |

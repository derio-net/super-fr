---
fr_schema: 4
epic: triage-experience#S11
---
# Origins says how fresh and complete it is; Architecture says what it does not cover

Two children of the triage-experience epic in one batch: `epic:triage-experience#S11`
(super-fr#2320, Origins) and `epic:triage-experience#S12` (super-fr#2321, Architecture). A spec's
`epic:` key holds one child, so the second is cited here. Both build on the shared shell of
`spec:2026-12-batch-triage-shell` and add to the source names its R5 fixes for these two pages.

## Background

Read on `d0e055296d` and on a live scope:

- Origins reads `origins-facts.json` and `origins.yaml`. It dates the collection and the render, not
  the classification. It showed 753 issues and 0 unclassified while its facts were four weeks old
  and the scope's newer `facts.json` held 109 issues filed since. Nothing on the page said so.
- The driver renders Origins on every pass, so the render date is always recent. Rendering neither
  collects nor classifies.
- Architecture puts an open issue under Other when its theme maps to no subsystem or when it is not
  judged: 152 of 233, 89 of them not judged, as one list. A file that no subsystem's globs match is not shown at all: 788 of
  4,088 text files, 226,158 of 968,061 lines.
- "then" and "now" are both measured with today's `subsystems.yaml`. When the globs change, both
  figures move and the page does not say that the definitions changed.
- The driver reuses one measurement between passes, also when `subsystems.yaml` changed meanwhile. A
  clone's line counts are cached by the name of the ref, so a second measurement of `HEAD` in one
  process returns the first one's counts under the new commit.
- An authored fragment carries no date.

## Requirements

| ID | Requirement |
|----|-------------|
| R1 | `origins.yaml` takes an optional top-level `classified_at:` date, written by whoever classifies, as `ranked_at` is in `judgements.yaml`. fr never writes or guesses it. |
| R2 | The Origins source line is, in order: `defect facts` (when they were collected), `classification` (`classified_at`, else `never`), `forge facts` (when `facts.json` was collected) and `rendered`. `forge facts` says `never` only when there is no file, and `unreadable` or `for another scope`, with no date, in those cases. |
| R3 | Origins has a generated section Coverage (`coverage`), first in the default order. It gives three separate figures: how many collected issues are classified (count and share), how many are unclassified, and how many are not collected yet. The masthead shows the last two as counts. |
| R4 | "Not collected yet" is every issue in the scope's `facts.json` that the defect facts do not hold and that was created on or after the origins window's start, or has no creation date. These issues are listed (key, title, when filed; a withheld title says so, a missing date is a dash) and enter no category, share, chart or unclassified figure. The section says that the forge facts hold open and judged issues only, so there can be more. When `facts.json` is missing, unreadable or for another scope, the figure is a dash with the reason. When it is older than the defect facts, the section says that newer issues cannot be known and lists what it found. In all these cases the masthead count is a dash, never 0, and Origins still renders. |
| R5 | The unclassified issues are listed in Coverage the same way, or the section says there are none. Each list shows its first 10 and keeps the rest behind "Show all <n>". |
| R6 | Coverage always shows the refresh path as three steps with exact commands for the scope being rendered: collect (with the current window's `--since`), classify (`fr triage origins check` lists the queue; the fr-origins skill fills `origins.yaml` and sets `classified_at`), render. It says that rendering only redraws the page and neither collects nor classifies. The page passes no verdict on whether a date is too old. |
| R7 | `fr triage origins check` also prints the classification date and the issues not collected yet, under the rules of R4. It still exits 0 whatever it lists. |
| R8 | Architecture's Other card breaks its open issues down by component: one closed group per judgement theme with its count, plus `not judged` (no judgement) and `no theme` (a judgement without one), most issues first. No issue is dropped. |
| R9 | The Other card also breaks down the text files that no subsystem's globs match, by directory (at most five levels deep; files at the root are `(repo root)`), with files and lines at the now commit, most lines first; the first 10 rows show, the rest are behind "Show all <n>". When nothing was measured the card says `files not measured`. The card is left out only when there is no Other issue and a measurement found no unmatched file. |
| R10 | The size table has an Other row for the unmatched files. Its "then" figures are measured only when every subsystem has the same `then_ref`, else a dash. The summary gains a coverage figure: the share of text lines at the now commit that at least one subsystem's globs match. Both are dashes when nothing was measured. The meaning of every existing figure stays. |
| R11 | fr keeps an append-only record of the subsystem definitions in `definitions/` of the state directory, one file for each change. The first holds the definitions alone. Each later one holds the new definitions, when the render that recorded them ran, and for each subsystem and Other the files and lines at one commit under the previous and under the new definitions. fr never changes, remeasures or prunes an entry. |
| R12 | A change is recorded only by a render that can measure that commit. Until then the page says that the definitions changed since the last record and that the effect is not measured yet. Order, comments and formatting in `subsystems.yaml` are no change, except an order that gives a theme two subsystems list to the other one (the first keeps it). Two subsystems with one name, or one named `Other`, are refused with the file's name. When an entry cannot be read, the page names it and nothing is recorded. |
| R13 | Architecture has a generated section "Definition changes" (`definition-changes`), after the size table in the default order: newest first, each entry with the date it was recorded, what changed (subsystems added or removed, globs, themes, baseline ref) and the lines gained or lost by redefinition alone, with the commit. It says since when changes are recorded and that earlier ones are not known. The size table says that its Change column compares two commits under one set of definitions, so a redefinition is never growth. |
| R14 | The Architecture source line is, in order: `forge facts`, `code measured` (when the lines were counted, which a reused measurement keeps, else `never`), `definitions` (when the current definitions were recorded; `not recorded yet` while they are not, `unreadable` when an entry cannot be read, `none` without a `subsystems.yaml`) and `rendered`. |
| R15 | A measurement taken under other definitions than the current ones is never shown: the page measures again, and shows dashes when it cannot. Every measurement counts the lines of the commit it names. A render that was given no clone on purpose (the driver, for a scope whose clone it cannot use) measures nothing. |
| R16 | A fragment entry of any page's manifest takes `authored: YYYY-MM-DD`. A member of a fold group may be a file name or `{fragment, authored}`. The page shows the date above the fragment. On Architecture a fragment without one says `Authorship date not recorded`; other pages say nothing. fr never infers the date from a file time. |
| R17 | `definitions/` travels in the scope's state branch and in its export. Where two hosts recorded a change, the branch's copy is kept and a fetch is not refused. |
| R18 | The fr-origins, fr-audit and fr-triage skills with their mirrors, the triage, wave-driver and audit guides, the CLI reference and `AGENTS.md` describe the new keys, dates, sections and record. |

## Non-goals

- No new collector and no automatic collect or classify. The driver's decisions stay; it only passes
  its scope arguments to the Origins writer and its measurement to the Architecture writer.
- No breakdown of Other issues by the files of their pull requests: 3 of 152 have any.
- No reconstruction of definition changes from before the first record, no dates for single
  classifications, no stale verdict.
- No change to `subsystems.yaml`'s format and none to any scope's own globs or themes.

## Design

### Origins (`origins.py`, `triage_origins_cmd.py`)

`Origins` gains `classified_at: date | None`. `CLASSIFICATION_SCHEMA` becomes 3 (1, 2 and 3 load, and
the key is accepted on each, as optional fields were before). An older fr refuses schema 3 by its
schema message, which is the usual upgrade signal.

`later_issues(facts, forge)` is pure and returns the issues of R4 with the reason when there is no
answer. `write_origins` and `check` read `facts.json` through one helper that turns a missing,
unreadable or other-scope file into that reason, never an error. The section's anchor is
`coverage`. A manifest that does not name it gets it after its own entries, by the shared rule; the
masthead counts stay at the top in every case. The shell's `counts` take `int | None`, None shown as a
dash. The two lists' "Show all" ids are `coverage-later-all` and `coverage-unclassified-all`.

The commands are built from the scope's arguments: `write_origins` takes `scope_args`, which the
command and the driver pass (they already build it for the Batches page), and quotes them for a shell.

### Architecture (`architecture.py`, new `definitions.py`)

`Measurement` replaces the plain mapping passed between the writer and the driver: the time it was
taken, the canonical definitions it was taken under, each subsystem's two measures, the residual
(files and lines per directory, the Other totals then and now) and the totals. `measure` takes it from
one `text_line_counts` per commit, so the residual and the previous definitions add no git process.
`Checkout` keys that cache by the resolved commit, not by the ref's name. `write_architecture` uses a
passed measurement only when its definitions equal the current ones (R15). "Measure nothing" is its
own argument, not an empty measurement, so a driver without a clone never measures the directory it
runs in; the page then shows dashes and R12's note.

A theme group is `other-theme-<slug>`, numbered when two slugs are equal; the directories' control is
`other-dirs-all`. A manifest that does not name `definition-changes` gets it at the end, by the shared
rule.

`definitions.py` owns the record: `canonical(subsystems)` (by name; sorted, unique globs; each
theme only on the subsystem it places issues in),
`load_record(state_dir)`, `effect(previous, current, counts)` and `append`. An entry is
`definitions/<stamp>.json`, named as snapshots are, with its own `schema: 1`. It is written under a
temporary name and linked into place, so a write never replaces a file; when the name is taken nothing
is written and the next render looks again. Two renders racing on one change can both record it; a
reader takes consecutive equal definitions as one, the first.

Any render records, on any host. The state branch treats `definitions/` as `dwell.json`
(`OBSERVED_FILES`): on a fetch the branch's copy wins and a local entry it lacks goes. If that drops the
newest entry, the next render sees the change again and records it.

With no `subsystems.yaml` nothing is recorded. An entry's effect is what one commit shows under two
definitions, so it holds no growth; the size table's Change holds no redefinition.

An fr older than this one does not know `definitions/`, and a push of the state branch by it leaves
the directory out. That holds for every entry ever added to the branch: upgrade the hosts of a shared
scope together.

### Fragments (`fragments.py`)

`Entry` gains `authored: date | None`; `_MAPPING_KEYS` gains `authored`, and group members parse through
the same check with only `fragment` and `authored` allowed. `splice` takes `undated`, the text shown for
a fragment without a date, which only Architecture passes. An older fr refuses a manifest with the key.

## Design shape

```text
Origins
  defect facts 2026-12-01 19:07 UTC (30 days ago) · classification 2026-12-01 (30 days ago)
    · forge facts 2026-12-31 08:40 UTC (3 min ago) · rendered 2026-12-31 08:41 UTC (2 min ago)
  [753 issues filed since 2026-09-22] [0 unclassified] [109 not collected yet]
  Coverage
    classified 753 of 753 (100%)   unclassified 0   not collected yet 109
    Not collected yet: 10 rows, Show all 109
    To refresh: 1 collect …  2 classify …  3 render …   (rendering alone does neither)
  Where the issues came from …

Architecture
  forge facts … · code measured … · definitions 2026-12-31 … · rendered …
  Summary       lines then · lines now · 77% of lines in a subsystem
  Subsystems    cards …  | Other: issues by theme (not judged 89, <theme> 7, …) + files by directory
  Size          … + Other row
  Definition changes   recorded since …; 2027-01-04: skills & agents globs changed, +1,204 lines at abc1234
  How a run works      Authored 2026-12-11
```

```diff
  packages/fr/src/fr/
    triage/
      origins.py          # classified_at, later_issues, the Coverage section, four sources
      architecture.py     # Measurement, residual, Other card and row, coverage figure, Definition changes
+     definitions.py      # the append-only record: canonical, load_record, effect, append
      fragments.py        # authored: on entries and group members; splice(undated=)
      state_ref.py, state_sync.py   # + definitions/
      shell.py            # counts take int | None
      gitseam.py          # line counts cached by commit
      wave_driver{,_ports,_execute}.py   # pass scope_args, the Measurement, "measure nothing"
    commands/
      triage_origins_cmd.py         # reads facts.json softly; check prints the date and the new set
      triage_architecture_cmd.py    # measure when definitions differ, record, render
      triage_cmd.py                 # PageWritten.measured holds a Measurement
  plugins/super-fr/skills/{fr-origins,fr-audit,fr-triage}/SKILL.md   # + mirrors
  docs/explainers/{fr-triage,fr-wave-driver,fr-audit}.md, docs/reference/cli.md, AGENTS.md
```

## Verification

strategy: candidate
- triage-freshness-docs: none — `fr docs check` in CI, the mirror tripwires and the `docs-accuracy` lens verify the pages

Each issue has its own scenario, so each is proven alone: `tests/scenarios/triage-origins-freshness.sh`
for R1 to R7 and `tests/scenarios/triage-architecture-coverage.sh` for R8 to R17. Both run the
installed candidate over fixture state and a small git repository. The pages are driven in a real browser
with screenshots at 1440px and 390px wide, in light and dark, for the rows' `visual` states.
`tests/scenarios/triage-shell.sh` and `tests/unit/test_triage_shell.py`
pin the old source names of these two pages and move to the new ones. Unit tests cover the driver's path:
no clone, a reused measurement, changed definitions, and a second measurement after `HEAD` moved.

## Test Plan

Nothing to walk: the pages are files a command writes, and the candidate walk and the browser evidence exercise them before the merge.

## Implementation Plans

| Plan | Repo | File | Depends on |
|------|------|------|------------|
| 2026-12-batch-origins-freshness--origins-freshness | `derio-net/super-fr` | `2026-12-batch-origins-freshness--origins-freshness` | — |

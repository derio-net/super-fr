<!-- fr:journal-schema=7 -->
# Journal: 2026-12-batch-triage-shell--triage-shell

<!-- fr:journal kind=decision scope=plan id=p1-shell-bar created=2026-12-30T00:27:02+00:00 phase=1 -->
### p1-shell-bar · decision · The top bar is shell.top_bar over components.nav_html; page_header is gone (phase 1)

`shell.top_bar(key, present, scope)` writes the scope and the one-line `<nav class="pages">`
block from `components.nav_html`, so `refresh_navs` and `strip_nav` work unchanged on this
fr's pages and an older fr's. The goal sentence moved into the masthead, under the title,
so `page_header` (nav plus goal) had no caller left and was deleted with `rendered_by`,
`FONTS`, `BASE_CSS`, `CHROME_CSS` and `GUTTER_CSS`.

<!-- fr:journal kind=decision scope=plan id=p1-masthead-form created=2026-12-30T00:27:02+00:00 phase=1 -->
### p1-masthead-form · decision · One masthead and one footer form on every page (phase 1)

The masthead is the registry title (h1), the goal, the sources line, the counts as chips,
the notes, then the banner (the skew banner's CSS moved into the shell with it). The
scope is in the bar, so the Backlog's "{kind} scope" span and the "· scope" suffix of the
titles went; Origins' window ("since YYYY-MM-DD") is now the label of its filed count. The
footer is `<p>Rendered by <code>{command}</code>.</p>` after the page's own lines (the
Backlog's "Stages are derived…", the Batches quota line). The superseded stamp tests of
triage-pages-ux R5 in test_triage_pages_split.py were replaced by test_triage_shell.py.

<!-- fr:journal kind=decision scope=plan id=p1-age-words created=2026-12-30T00:27:02+00:00 phase=1 -->
### p1-age-words · decision · Ages read "N s ago", "N min ago", "N h ago", "N days ago"; a ranking "today" or "N days ago" (phase 1)

AGE_SCRIPT writes the age in parentheses after each `<time>`; a time one minute or more
ahead, or one it cannot parse, gets none. A ranking (a date) counts UTC day boundaries.

<!-- fr:journal kind=decision scope=plan id=p1-shared-css created=2026-12-30T00:27:02+00:00 phase=1 -->
### p1-shared-css · decision · What two pages repeated lives in components; the rest is page-own (phase 1)

`REPORT_CSS` (sections, chips, tables, charts) serves Origins, Architecture and History;
`PILL_CSS` (batch stage pills) Backlog/Issues and History; `WAVE_REPORT_CSS` (queue report
and wave time tables) Batches and History. The shell owns `.meta`, `.scroll`, `.fragment`.

<!-- fr:journal kind=decision scope=plan id=p1-wide-layout created=2026-12-30T00:27:02+00:00 phase=1 -->
### p1-wide-layout · decision · main is a three-column grid; a .wide child spans it and keeps its non-board children at the content width (phase 1)

`main` and a `.wide:not(.board)` child use `minmax(--pad,1fr) minmax(0,--max)
minmax(--pad,1fr)`, so content caps at 1600px centred, the History replay's board goes
edge to edge while its controls stay aligned with the content, and the Batches board
(`.board.wide`) takes the window with the side padding. No max-width or margin is set on
children, so page rules such as `#replay-legend { margin }` and the 80ch prose cap hold.

<!-- fr:journal kind=discovery scope=plan id=p1-scope-name created=2026-12-30T00:27:02+00:00 phase=1 -->
### p1-scope-name · discovery · Origins facts record the scope's target, every other page its name (phase 1)

`Facts.scope` is `Scope.name` (`owner--repo`), `OriginsFacts.scope` is `Scope.target`
(`owner/repo`). The Origins page now derives the name (`origins._scope_name`), so its bar
and its `data-scope` (the storage key prefix) match the other pages'.

<!-- fr:journal kind=discovery scope=plan id=p1-report-identity created=2026-12-30T00:27:02+00:00 phase=1 -->
### p1-report-identity · discovery · A queue report has no start; its identity is its repo and its PRs' keys (phase 1)

The spec's table names "the report's repo and start" for History's "Earlier queue
reports". `WaveReport` holds `repo`, `prs` and `release`, no start, so each item is the repo
followed by the keys of its PRs.

<!-- fr:journal kind=discovery scope=plan id=p1-unreadable-collect created=2026-12-30T00:27:02+00:00 phase=1 -->
### p1-unreadable-collect · discovery · The Backlog cannot render facts whose collected_at fr cannot read (phase 1)

`views.collected` raises for an unreadable `collected_at` before the shell is reached, so
the "unreadable-time" state was captured on the Issues page, which renders it as written.
A collect always writes an aware time, so the case is a hand-edited facts file only.

<!-- fr:journal kind=discovery scope=plan id=p1-batches-storage created=2026-12-30T00:27:02+00:00 phase=1 -->
### p1-batches-storage · discovery · The Batches page's own storage already keeps only cards, cutoff and scroll (phase 1)

Its `save()` records the open `details.card` ids and `scrollY`, and the cutoff has its own
key; the Time per wave blocks are now `data-remember` blocks kept by FOLD_SCRIPT, so
P1.T4.S3 needed no change to that script.

<!-- fr:journal kind=discovery scope=plan id=p1-overview-states created=2026-12-30T00:27:02+00:00 phase=1 -->
### p1-overview-states · discovery · The overview-* states are the Backlog page here (phase 1)

In this phase the page is still `backlog`, already through the shell, so the
overview-desktop, -phone, -dark and -dates shots are of it. show-all-survives-reload is
captured on the Backlog's Next up, whose "Show all" this phase already has (decision
p1-show-all-pulled-forward).

<!-- fr:journal kind=decision scope=plan id=p1-show-all-pulled-forward created=2026-12-30T00:27:02+00:00 phase=1 -->
### p1-show-all-pulled-forward · decision · The shared "Show all" control and Next up's use of it come forward from phase 2 (phase 1)

Row triage-folds-remembered is linked to this phase and names show-all-survives-reload,
and fr refused the record without a shot of it; the plan is pinned, so the smallest
piece of R12 moved here instead of the capture moving out. `components.show_all(rows,
shown, id_)` shows the first rows and keeps the rest in a plain `<details data-remember>`
with a fixed id under "Show all <n>" (n the total; no control when the rows fit; it opens
with scripts off), and the Backlog's Next up uses it with its first 10 rows and the id
`next-up-all`. Needs you now's groups, the section order and the rename stay in phase 2.
Its shot comes from /tmp/triage-shell-evidence/p1/capture_showall.py over the render
script's variant d (more batches, so Next up holds 13 rows).

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t5 created=2026-12-30T00:27:02+00:00 phase=1 -->
### no-refactor-p1-t5 · discovery · no-refactor-because P1.T5 (phase 1)

The browser pass is evidence: the two defects it showed (Origins' bar named the scope by its target, the History replay's controls sat at the window edge at 2200px) were fixed in place with a test for the first; nothing it added needed cleaning.

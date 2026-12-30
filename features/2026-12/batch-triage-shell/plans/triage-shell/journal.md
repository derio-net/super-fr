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

<!-- fr:journal kind=finding scope=plan id=p1-r1 created=2026-12-30T01:10:04+00:00 phase=1 state=open review_scope=in -->
### p1-r1 · finding [open] (reviewer: in scope) · Backticks after some letters turn into accents (phase 1)

- **Where:** `packages/fr/src/fr/triage/shell.py:77` (`body` rule), with the fonts listed at lines 40-46.
- **Problem:** The embedded IBM Plex Sans files have a `mark` feature that treats the spacing backtick as a combining accent. `` `herdr` `` renders as `herdr̀ ` followed by a gap, and `` `a` `` as `` `à ``.
- **Evidence:** I compared fonts side by side in `p1-review/probe/tick.png`. The Google-served Plex Sans used before this change renders the same text correctly. It shows in the masthead notes of a real Batches page. The fixtures miss it because their backticks follow `:` or `}`.
- **Fix:** Add `font-feature-settings: "mark" 0;` to `body`. I checked that this renders correctly with the font files unmodified. Add a check for the rule.
- **Scope:** in, because swapping the font files caused it.

<!-- fr:journal kind=finding scope=plan id=p1-r2 created=2026-12-30T01:10:04+00:00 phase=1 state=open review_scope=in -->
### p1-r2 · finding [open] (reviewer: in scope) · The "changed" mark comes back after the reader has read the section (phase 1)

- **Where:** `packages/fr/src/fr/triage/components.py:392-407` (click handler), with `shell.py:125` hiding the mark by CSS only.
- **Problem:** When a link opens a marked section, the mark is hidden but not cleared. When the reader then closes the section, the mark reappears, and it is still there on the next visit. R8 says opening clears the mark, and the design defines `seen` as the set last shown while open.
- **Evidence:** Reproduced in the browser, in `probe/link-open-then-close-marked.png`.
- **Fix:** In the click handler, when `d.open` is true, call `see(x)` for `d` and the folds inside it before toggling. The link itself still stores nothing. Add a node test for link-open, reader-close, reload.
- **Scope:** in, because the mark and its script are new here.

<!-- fr:journal kind=finding scope=plan id=p1-r3 created=2026-12-30T01:10:04+00:00 phase=1 state=open review_scope=in -->
### p1-r3 · finding [open] (reviewer: in scope) · Prose runs well past 80 characters (phase 1)

- **Where:** `packages/fr/src/fr/triage/shell.py:103` and `:117`.
- **Problem:** `80ch` is 80 widths of the digit `0`, which is wider than average text. I measured lines of 101 to 109 characters on Issues, Batches, History, Origins and Architecture. Masthead notes are `li`, so they have no cap and run the full 1392px. R3 allows at most 80.
- **Fix:** Use about `62ch` and apply it to `header.mast .notes li` too. Check it by measuring a rendered line, not the CSS value.
- **Scope:** in, because this cap is the change's implementation of R3.

<!-- fr:journal kind=finding scope=plan id=p1-r4 created=2026-12-30T01:10:04+00:00 phase=1 state=open review_scope=in -->
### p1-r4 · finding [open] (reviewer: in scope) · Batches loses its scroll position when a "Time per wave" block is remembered open (phase 1)

- **Where:** `packages/fr/src/fr/triage/kanban_render.py:214`, with the script order set at `shell.py:295`.
- **Problem:** The page script restores the scroll position first, then the shell script opens the blocks above it. The shifted position is saved, so it drifts further on every visit.
- **Evidence:** On the fixture page, four returns gave 600, 734, 868, 1002, 1136. With the blocks closed it stayed at 600. A plain reload is fine because the browser restores the position itself.
- **Fix:** Restore the position after the shell script has run, for example on `DOMContentLoaded`, and skip it when the URL has a hash.
- **Scope:** in, because the blocks only started reopening with this change.

<!-- fr:journal kind=finding scope=plan id=p1-r5 created=2026-12-30T01:10:04+00:00 phase=1 state=open review_scope=in -->
### p1-r5 · finding [open] (reviewer: in scope) · An unreadable collect time crashes Backlog and Batches (phase 1)

- **Where:** `packages/fr/src/fr/triage/views.py:126-131`, called at line 279.
- **Problem:** R5 says such a time is shown as written. `fr triage backlog` and `fr triage batches` both end in a `ValueError` traceback instead. Issues, History and Architecture render it. The journal records only the Backlog case, and the `unreadable-time` shot is of Issues.
- **Fix:** Let the views treat "now" as unknown when the time cannot be parsed. Otherwise narrow R5 in the spec and refuse with a clean error. Test all the pages, not only `source_html`.
- **Scope:** in, because R5 is this phase's contract, although the raise is older code and needs a hand-edited facts file.

<!-- fr:journal kind=finding scope=plan id=p1-r6 created=2026-12-30T01:10:04+00:00 phase=1 state=open review_scope=in -->
### p1-r6 · finding [open] (reviewer: in scope) · Heading sizes still differ between pages (phase 1)

- **Where:** `packages/fr/src/fr/triage/components.py:153` and `:158-159`, and `render.py:195`.
- **Problem:** Section titles are 16.8px on Backlog and Issues but 18.4px on the other four pages. The Backlog's `.decide h3` is 15.2px against 16px elsewhere. R4 asks for the same heading sizes on every page.
- **Fix:** Drop the local `font-size` values so folds and `.decide h3` inherit the shell's `h2` and `h3` sizes.
- **Scope:** in, because R4 is delivered in this phase.

<!-- fr:journal kind=finding scope=plan id=p1-r7 created=2026-12-30T01:10:04+00:00 phase=1 state=open review_scope=in -->
### p1-r7 · finding [open] (reviewer: in scope) · The bar's links move between pages (phase 1)

- **Where:** `packages/fr/src/fr/triage/shell.py:92-95`.
- **Problem:** The current link is weight 600, so it is wider and pushes the later links. History's left edge ranges from 569.4px to 572.8px at 1440px. R2 asks for the same position, and `capture.py` compares only the left edge of the whole nav.
- **Fix:** Use one weight for all links and keep the ink colour and underline for the current one, or reserve the bold width.
- **Scope:** in, because the bar is new here.

<!-- fr:journal kind=review scope=plan id=review-p1 created=2026-12-30T01:10:04+00:00 phase=1 -->
### review-p1 · review · Phase 1 review: seven in-scope findings, all fixed and checked (phase 1)

Independent review by Phase1Review over spec, code and its own browser run raised p1-r1 to p1-r7. Fix checks: Phase1Check found six fixed and p1-r5 open; Phase1Check3 found p1-r3 and p1-r5 fixed and nothing new.

<!-- fr:journal kind=finding scope=plan id=p1-r1-resolved created=2026-12-30T01:10:04+00:00 phase=1 state=fixed resolves=p1-r1 -->
### p1-r1-resolved · finding [fixed] · resolves p1-r1: Backticks after some letters turn into accents (phase 1)

body switches off the fonts' `mark` feature; font files unmodified (f0e48b9e75). Checked in the browser by Phase1Check.

<!-- fr:journal kind=finding scope=plan id=p1-r2-resolved created=2026-12-30T01:10:04+00:00 phase=1 state=fixed resolves=p1-r2 -->
### p1-r2-resolved · finding [fixed] · resolves p1-r2: The "changed" mark comes back after the reader has read the section (phase 1)

closing a section a link opened counts as having seen it (f0e48b9e75), node test and browser.

<!-- fr:journal kind=finding scope=plan id=p1-r3-resolved created=2026-12-30T01:10:04+00:00 phase=1 state=fixed resolves=p1-r3 -->
### p1-r3-resolved · finding [fixed] · resolves p1-r3: Prose runs well past 80 characters (phase 1)

prose and masthead notes capped at 55ch: the longest rendered line is 77 characters on fixtures, 79 on real state (f0e48b9e75, c05cee3610).

<!-- fr:journal kind=finding scope=plan id=p1-r4-resolved created=2026-12-30T01:10:04+00:00 phase=1 state=fixed resolves=p1-r4 -->
### p1-r4-resolved · finding [fixed] · resolves p1-r4: Batches loses its scroll position when a "Time per wave" block is remembered open (phase 1)

Batches restores its scroll after the shell reopened the blocks, not over a hash (f0e48b9e75).

<!-- fr:journal kind=finding scope=plan id=p1-r5-resolved created=2026-12-30T01:10:04+00:00 phase=1 state=fixed resolves=p1-r5 -->
### p1-r5-resolved · finding [fixed] · resolves p1-r5: An unreadable collect time crashes Backlog and Batches (phase 1)

page_now falls back to the render time in every page path, the activity record included; the driver stays strict (f0e48b9e75, c05cee3610).

<!-- fr:journal kind=finding scope=plan id=p1-r6-resolved created=2026-12-30T01:10:04+00:00 phase=1 state=fixed resolves=p1-r6 -->
### p1-r6-resolved · finding [fixed] · resolves p1-r6: Heading sizes still differ between pages (phase 1)

the local heading sizes are gone (f0e48b9e75).

<!-- fr:journal kind=finding scope=plan id=p1-r7-resolved created=2026-12-30T01:10:04+00:00 phase=1 state=fixed resolves=p1-r7 -->
### p1-r7-resolved · finding [fixed] · resolves p1-r7: The bar's links move between pages (phase 1)

one weight for every bar link (f0e48b9e75).

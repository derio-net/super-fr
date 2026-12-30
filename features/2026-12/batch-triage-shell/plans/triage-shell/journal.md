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

<!-- fr:journal kind=decision scope=plan id=p2-legacy-lists created=2026-12-30T02:00:23+00:00 phase=2 -->
### p2-legacy-lists · decision · Legacy holds ordered tuples of old files and old directories; remove_legacy returns every path it removed (phase 2)

Overview's legacy is `Legacy(("backlog.html", "triage.html"), ("backlog", "board"))`; Issues keeps
`board/`, Batches `board.html`. `fragment_dir` reads the first old directory that exists, with the
note the pages already gave. `overview/` joins `REF_FILES` and `DURABLE_DIRS`.

<!-- fr:journal kind=decision scope=plan id=p2-old-names created=2026-12-30T02:00:23+00:00 phase=2 -->
### p2-old-names · decision · fr triage backlog and fr triage render are hidden old names that say "is now fr triage overview" and run it (phase 2)

One helper, `_old_overview_name`, prints the message and calls `overview_command`. Both old names are
hidden from `fr triage --help`; the CLI reference lists `fr triage overview`.

<!-- fr:journal kind=decision scope=plan id=p2-appended-note created=2026-12-30T02:00:23+00:00 phase=2 -->
### p2-appended-note · decision · A generated section a manifest does not name is a page note and a warning on Overview and Issues too (phase 2)

`_page_manifest` now says "<Page>: the manifest does not name <sections>; they are shown after the
entries it lists, in the default order", as History, Origins and Architecture already did, so an older
Overview manifest names `other-waves` in the command's output.

<!-- fr:journal kind=decision scope=plan id=p2-needs-groups created=2026-12-30T02:00:23+00:00 phase=2 -->
### p2-needs-groups · decision · Needs you now groups rows by NEED_LABELS label; the row drops its own kind label, the group heading carries it (phase 2)

Each group is `<div class="need-group" data-label>` with an h3 of the label and count, then
`components.show_all(rows, 5, "needs-all-<slug>")`; Next up uses the same function with 10 and
`next-up-all`. The rows are computed once per render (`functools.cache` in `_sections`) and shared
with the waves' "needs you" counts.

<!-- fr:journal kind=decision scope=plan id=p2-wave-blocks created=2026-12-30T02:00:23+00:00 phase=2 -->
### p2-wave-blocks · decision · Waves are blocks with id wave-panel-<key> in the folds waves and other-waves; the wave tabs and preselected_wave are gone (phase 2)

`views.active_waves(judgements, stages)` splits the unfinished waves (highest first, the no-wave group
last in Other). Each block has its summary (`WAVE_COUNTS`: merged, merged with issues still open, in
flight, waiting, ended without merging; zeros left out; "· N need(s) you" only when N > 0) and its
table. `preselected_wave` had no caller left and was deleted with its tests; `tabs()` stays in
components. With no active wave the fold keeps the kind toolbar and says why (none dispatched, every
wave finished, or no wave at all).

<!-- fr:journal kind=decision scope=plan id=p2-empty-time created=2026-12-30T02:00:23+00:00 phase=2 -->
### p2-empty-time · decision · An empty source time renders "never" (phase 2)

`source_html` treats an empty text as no time, so facts with `collected_at: ""` read `forge facts
never`; tested through `fr triage overview` and `fr triage batches`.

<!-- fr:journal kind=discovery scope=plan id=p2-history-wave-links created=2026-12-30T02:00:23+00:00 phase=2 -->
### p2-history-wave-links · discovery · History links an unfinished wave nowhere; its wave table links each batch's card on Overview (phase 2)

`wave_href(key, False)` is used only by Next up. The interaction wave-link-from-history is History's
finished-wave table link to a card (`overview.html#batch-a-merged`), which opens All batches at the
card; a wave link opening Other unfinished waves was shot from Next up (wave-link-opens-other-waves).

<!-- fr:journal kind=discovery scope=plan id=p2-operator-waits-flake created=2026-12-30T02:00:23+00:00 phase=2 -->
### p2-operator-waits-flake · discovery · operator-waits failed once under a load average of 46 and passed on the rerun (phase 2)

Its failing check reads batches.html ("the card shows the wait"), which this phase does not change; the
rerun of operator_waits passed. The machine was shared with other sessions throughout.

<!-- fr:journal kind=discovery scope=plan id=p2-acceptance-refs created=2026-12-30T02:00:23+00:00 phase=2 -->
### p2-acceptance-refs · discovery · Test ids for the new rows, and the older rows' test ids this phase renamed or removed (phase 2)

triage-overview:
- tests/unit/test_triage_board_views.py#test_overview_is_ordered_needs_waves_next_then_the_closed_folds
- tests/unit/test_triage_board_views.py#test_overview_opens_needs_waves_and_next_up_and_closes_the_rest
- tests/unit/test_triage_board_views.py#test_needs_you_now_groups_rows_by_label_in_the_order_of_their_first_rows
- tests/unit/test_triage_board_views.py#test_a_group_of_exactly_five_has_no_show_all
- tests/unit/test_triage_board_views.py#test_a_healthy_board_needs_nothing
- tests/unit/test_triage_board_views.py#test_next_up_shows_ten_rows_and_puts_the_rest_behind_show_all
- tests/unit/test_triage_board_views.py#test_a_wave_with_a_dispatched_batch_is_active_and_a_finished_one_is_in_neither
- tests/unit/test_triage_board_views.py#test_each_wave_block_has_its_heading_its_summary_and_its_table
- tests/unit/test_triage_board_views.py#test_wave_counts_put_every_stage_in_one_group
- tests/unit/test_triage_board_views.py#test_a_wave_summary_adds_up_to_its_batches_and_leaves_out_zero_counts
- tests/unit/test_triage_board_views.py#test_a_batch_needs_you_through_its_id_its_pr_or_an_issue_key_and_counts_once
- tests/unit/test_triage_board_views.py#test_the_needs_you_count_on_a_wave_comes_from_the_rows_needs_you_now_shows
- tests/unit/test_triage_board_views.py#test_no_active_wave_says_so_and_keeps_the_kind_toolbar
- tests/unit/test_triage_board_views.py#test_the_kind_filter_hides_rows_in_both_wave_sections_and_says_when_a_block_is_empty
- tests/unit/test_triage_board_views.py#test_next_up_shows_the_wave_as_a_linked_field_and_links_batch_and_dependencies
- tests/unit/test_triage_components.py#test_the_fold_targets_a_hash_can_reach_sit_inside_their_details
- tests/unit/test_triage_render.py#test_a_finished_wave_is_in_neither_wave_section
- tests/unit/test_triage_render_command.py#test_fr_triage_overview_writes_both_pages_and_removes_the_old_files
- tests/unit/test_triage_render_command.py#test_an_old_name_says_the_new_one_then_does_the_same
- tests/unit/test_triage_render_command.py#test_the_help_and_open_name_overview
- tests/unit/test_triage_render_command.py#test_an_overview_directory_wins_over_backlog_and_backlog_over_board
- tests/unit/test_triage_render_command.py#test_a_manifest_that_does_not_name_other_waves_puts_it_after_its_entries
- tests/unit/test_triage_nav_pages.py#test_the_registry_names_every_page_once_in_nav_order
- tests/unit/test_triage_batch_board.py#test_all_batches_is_a_closed_fold_on_overview_and_the_tiers_are_on_issues
- tests/scenarios/triage-shell.sh
triage-folds-remembered (added this phase): tests/unit/test_triage_page_writers.py#test_a_command_says_never_for_an_empty_collect_time
triage-shell-docs: none (verify: none)
Older rows' test ids renamed or removed (old -> new):
- tests/unit/test_triage_awaiting_live.py#test_an_awaiting_live_batch_is_not_next_up_and_holds_no_wave_open -> tests/unit/test_triage_awaiting_live.py#test_an_awaiting_live_batch_is_not_next_up (the wave preselection it also checked is gone with the tabs)
- tests/unit/test_triage_board_views.py#test_the_backlog_is_ordered_since_needs_next_waves_then_batches -> tests/unit/test_triage_board_views.py#test_overview_is_ordered_needs_waves_next_then_the_closed_folds
- tests/unit/test_triage_drive_pages.py#test_a_backlog_write_that_raises_keeps_the_snapshot_owed -> tests/unit/test_triage_drive_pages.py#test_an_overview_write_that_raises_keeps_the_snapshot_owed
- tests/unit/test_triage_page_writers.py#test_write_backlog_writes_both_pages_with_the_moment_passed_in -> tests/unit/test_triage_page_writers.py#test_write_overview_writes_both_pages_with_the_moment_passed_in
- tests/unit/test_triage_pages_split.py#test_the_backlog_holds_the_decisions_only -> tests/unit/test_triage_pages_split.py#test_overview_holds_the_decisions_only
- tests/unit/test_triage_render.py#test_a_finished_wave_is_not_a_board_tab_and_the_selected_tab_exists -> tests/unit/test_triage_render.py#test_a_finished_wave_is_in_neither_wave_section
- tests/unit/test_triage_render_command.py#test_fr_triage_render_is_an_alias_that_says_so -> tests/unit/test_triage_render_command.py#test_an_old_name_says_the_new_one_then_does_the_same

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t4 created=2026-12-30T02:00:23+00:00 phase=2 -->
### no-refactor-p2-t4 · discovery · no-refactor-because P2.T4 (phase 2)

browser evidence and docs: the browser pass found nothing to fix, and the docs edits are the step itself

<!-- fr:journal kind=finding scope=plan id=p2-r1 created=2026-12-30T02:40:11+00:00 phase=2 state=open review_scope=in -->
### p2-r1 · finding [open] (reviewer: in scope) · The fr-triage SKILL.md is 123 lines, over its 120-line budget, so test_fr_triage_skill_stays_within_its_line_budget fails (phase 2)

Important (in: this phase added the lines)

- **Where:** `plugins/super-fr/skills/fr-triage/SKILL.md:47-54`, `tests/unit/test_triage_skill_docs.py:187`
- **Problem:** The skill grew from 119 to 123 lines, so `test_fr_triage_skill_stays_within_its_line_budget` fails (`123 <= 120`). The executor's scoped run ended green without catching it.
- **Fix:** Shorten or re-wrap step 4 "Render" to bring the file to 120 lines or fewer, then rerun the opencode and hermes syncs. Do not raise the budget.

<!-- fr:journal kind=finding scope=plan id=p2-r2 created=2026-12-30T02:40:11+00:00 phase=2 state=open review_scope=in -->
### p2-r2 · finding [open] (reviewer: in scope) · fr-triage SKILL.md line 107 and both mirrors still name the "Backlog row" for a blocked cloud session (phase 2)

Minor (in: R17 requires the skill and its mirrors to name Overview)

- **Where:** `plugins/super-fr/skills/fr-triage/SKILL.md:107`, and line 107 of both mirrors
- **Problem:** The text still says "a blocked cloud session's Backlog row shows the text the cloud gives". That page no longer exists.
- **Fix:** Write "Overview row" and resync.

<!-- fr:journal kind=finding scope=plan id=p2-r3 created=2026-12-30T02:40:11+00:00 phase=2 state=open review_scope=in -->
### p2-r3 · finding [open] (reviewer: in scope) · tabs() has no caller left, its docstring is stale, and the shipped tab script lost its behaviour tests (phase 2)

Minor (in: this phase removed the last caller and the script's tests)

- **Where:** `packages/fr/src/fr/triage/components.py:559` and `:8-12`, `tests/unit/test_triage_board_views.py`, `tests/unit/test_triage_components.py:118`
- **Problem:**
  - `tabs()` now has no caller in the package. The plan kept it "for its other users", but there are none.
  - The module docstring still says the board uses it for waves and the architecture page reuses it.
  - `TABS_SCRIPT` still ships on every page, and a real authored fragment uses `data-tabs`. The tests for its arrow, Home and End keys, its `hidden` toggling and the visually hidden label were deleted.
  - The tab loop in `test_every_tab_of_a_rendered_page_controls_a_panel_a_hash_can_name` now finds no tabs, so it checks nothing.
- **Fix:** Keep the script and CSS for fragments and correct the docstring. Restore the script's coverage, preferably under node on a small `data-tabs` fixture. Delete `tabs()`, or keep it only as that fixture's builder.

<!-- fr:journal kind=finding scope=plan id=p2-r4 created=2026-12-30T02:40:11+00:00 phase=2 state=open review_scope=in -->
### p2-r4 · finding [open] (reviewer: in scope) · The kind toolbar is headed "Closing order" and does not say that it filters both wave sections or what its numbers count (phase 2)

Minor (in: this phase moved the toolbar under "Active waves" and widened what it filters)

- **Where:** `packages/fr/src/fr/triage/render.py:1273`
- **Problem:**
  - The kind toolbar is headed "Closing order", but nothing there is an order.
  - Nothing visible says the chips are filters, or that they also hide rows in the closed "Other unfinished waves" further down.
  - With no active wave, the reader sees "Closing order", four chips and "No active wave".
  - The numbers count all open issues, not the batches being filtered.
- **Fix:** Keep the id `closing-order`. Change the heading to something like "Show batches by issue kind (both wave sections)", and say that the numbers are open issues.

<!-- fr:journal kind=finding scope=plan id=p2-r5 created=2026-12-30T02:40:11+00:00 phase=2 state=open review_scope=out -->
### p2-r5 · finding [open] (reviewer: out of scope) · Overview's links to finished waves name history-wave-panel-<n>, an id the History page does not have (phase 2)

Important (out: the target id was already missing at `c05cee3610`, and R15 covers only cards and unfinished waves)

- **Where:** `packages/fr/src/fr/triage/components.py:794`, `packages/fr/src/fr/triage/history.py:519`
- **Problem:**
  - Overview links a finished or cancelled wave to `history.html#history-wave-panel-<n>`. History has no such id: its rows are `wave-detail-<n>`, and they are `hidden`.
  - On the real state all 4 such links were dead.
  - `test_triage_board_views.py:895` and `test_triage_components.py:238` pin the dead address. The `wave_href` docstring edited here still calls it a `tabs()` id.
- **Fix:** Put a stable id on the visible `wave-row`, point `wave_href` at it, and expand that wave when the hash names it. Test that the link's target exists on the rendered History page.

<!-- fr:journal kind=finding scope=plan id=p2-r6 created=2026-12-30T02:40:11+00:00 phase=2 state=open review_scope=out -->
### p2-r6 · finding [open] (reviewer: out of scope) · At phone width the Next up tags break in the middle and split their borders (phase 2)

Minor (out: the inline `.tag` style on these rows is older than this phase)

- **Where:** `packages/fr/src/fr/triage/render.py`, the `.tag` rule in `CSS`
- **Problem:** At 390px, Next up tags break in the middle ("tier" / "4", "size" / "L"), with the border split over two lines.
- **Fix:** Use `.next .tag { display: inline-block; max-width: 100%; }`.

<!-- fr:journal kind=review scope=plan id=review-p2 created=2026-12-30T02:40:11+00:00 phase=2 -->
### review-p2 · review · Phase 2 review: four in-scope findings fixed and checked, two out of scope (phase 2)

Independent review by Phase2Review over spec, code, the commands and its own browser run raised p2-r1 to p2-r6. Phase2Check found p2-r1 to p2-r4 fixed and nothing new. p2-r5 and p2-r6 predate this change.

<!-- fr:journal kind=finding scope=plan id=p2-r1-resolved created=2026-12-30T02:40:11+00:00 phase=2 state=fixed resolves=p2-r1 -->
### p2-r1-resolved · finding [fixed] · resolves p2-r1: The fr-triage SKILL.md is 123 lines, over its 120-line budget, so test_fr_triage_skill_stays_within_its_line_budget fails (phase 2)

step 4 shortened to bring the skill to 120 lines, budget unchanged, mirrors synced (fb262cc128).

<!-- fr:journal kind=finding scope=plan id=p2-r2-resolved created=2026-12-30T02:40:11+00:00 phase=2 state=fixed resolves=p2-r2 -->
### p2-r2-resolved · finding [fixed] · resolves p2-r2: fr-triage SKILL.md line 107 and both mirrors still name the "Backlog row" for a blocked cloud session (phase 2)

the sentence names Overview in the skill and both mirrors (fb262cc128).

<!-- fr:journal kind=finding scope=plan id=p2-r3-resolved created=2026-12-30T02:40:11+00:00 phase=2 state=fixed resolves=p2-r3 -->
### p2-r3-resolved · finding [fixed] · resolves p2-r3: tabs() has no caller left, its docstring is stale, and the shipped tab script lost its behaviour tests (phase 2)

tabs() deleted, docstrings corrected, the script's behaviour tested under node on a data-tabs fragment, the vacuous loop requires three tabs (9f2922ca7f).

<!-- fr:journal kind=finding scope=plan id=p2-r4-resolved created=2026-12-30T02:40:11+00:00 phase=2 state=fixed resolves=p2-r4 -->
### p2-r4-resolved · finding [fixed] · resolves p2-r4: The kind toolbar is headed "Closing order" and does not say that it filters both wave sections or what its numbers count (phase 2)

the heading and its line say what the buttons filter and what the numbers count (20039fb9e9).

<!-- fr:journal kind=finding scope=plan id=p2-r5-resolved created=2026-12-30T02:40:11+00:00 phase=2 state=open resolves=p2-r5 out_of_scope=true -->
### p2-r5-resolved · finding [out-of-scope] · resolves p2-r5: Overview's links to finished waves name history-wave-panel-<n>, an id the History page does not have (phase 2)

The links to finished waves already named an id History does not have before this change (at c05cee3610 and on main); this change neither made nor touched the target. S3 and S9 own those pages.

<!-- fr:journal kind=finding scope=plan id=p2-r6-resolved created=2026-12-30T02:40:11+00:00 phase=2 state=open resolves=p2-r6 out_of_scope=true -->
### p2-r6-resolved · finding [out-of-scope] · resolves p2-r6: At phone width the Next up tags break in the middle and split their borders (phase 2)

The inline tag style on these rows is older than this change.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1 created=2026-12-30T04:58:10+00:00 state=open review_scope=in -->
### l-docs-accuracy-r1 · finding [open] (reviewer: in scope) · fr-triage.md:100 says needs are grouped "by who or what must act" but the code groups by kind of need, and its wave counts omit "merged with issues still open"

- **Where:** `docs/explainers/fr-triage.md:100-101`.
- **Wrong:**
  - The guide says needs are "grouped by who or what must act". The code groups them by kind of need: `render.py` `_needs_section` (about line 996) keys on `NEED_LABELS` (`views.py:452`), for example "Failing CI", "Stale dispatch" and "Unplaced issue". The skill has it right ("one group per label").
  - The list "merged, in flight, waiting or ended" leaves out the fifth count, "merged with issues still open" (`WAVE_COUNTS` in `render.py`, for `partial` batches). That is the count that signals unfinished work.
- **Fix:** write "grouped by the kind of need (failing CI, a stale dispatch, an unplaced issue, and so on)", and add "merged with issues still open" to the list.
- **Scope:** in, because this change wrote the sentence.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r2 created=2026-12-30T04:58:10+00:00 state=open review_scope=in -->
### l-docs-accuracy-r2 · finding [open] (reviewer: in scope) · fr-triage.md:99 says which Overview sections start open or closed but not that the page remembers them or marks a closed one "changed"

- **Where:** `docs/explainers/fr-triage.md:99-104`.
- **Wrong:** "Three sections start open … Three start closed" holds only until the reader toggles one. After that, `FOLD_SCRIPT` restores the stored state on each load (`components.py:380`, `:406`). It also puts a `changed` pill on a closed section whose contents differ from what the reader last saw. No touched page explains that pill, although the same guide does document the Batches page's memory (lines 492-495).
- **Fix:** add "The page remembers in your browser each section you open or close, and marks a closed one `changed` when its contents differ from what you last saw."
- **Scope:** in, because this change adds the behaviour and rewrote this paragraph.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r3 created=2026-12-30T04:58:10+00:00 state=open review_scope=in -->
### l-docs-accuracy-r3 · finding [open] (reviewer: in scope) · fr-triage.md:586 says History's top bar links its sections; the top bar now links the pages and the section links are a second bar below it

- **Where:** `docs/explainers/fr-triage.md:585-586`.
- **Wrong:** "A bar at the top of the screen stays in view and links to its three sections." The bar at the top is now the shared one, which holds the scope and the page links (`shell.py` `top_bar`, `.topbar` at `top: 0`). The section links are a second bar stuck below it (`history.py:79`, `top: var(--bar)`).
- **Fix:** write "The bar at the top of every page links the pages. On History, a second bar below it stays in view and links to its three sections."
- **Scope:** in, because this change added the shared bar and moved the section bar.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r4 created=2026-12-30T04:58:10+00:00 state=open review_scope=in -->
### l-docs-accuracy-r4 · finding [open] (reviewer: in scope) · AGENTS.md:360 says components.py holds the phone gutter, which this change removed; padding is in shell.py, which AGENTS.md never names

- **Where:** `AGENTS.md:360`.
- **Wrong:** this change removed `GUTTER_CSS`. No "gutter" remains anywhere under `packages/fr/src/fr/triage`. The page padding is now `--pad` in `SHELL_CSS` (`shell.py`), and `AGENTS.md` never mentions `shell.py`.
- **Fix:** drop "the phone gutter", and add "`shell.py`'s `page_shell` is the one document every page is written into (fonts, top bar, masthead, source dates, page padding)".
- **Scope:** in, because the change edited this line and left the stale part.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r5 created=2026-12-30T04:58:10+00:00 state=open review_scope=in -->
### l-docs-accuracy-r5 · finding [open] (reviewer: in scope) · The docs stamp says fr-audit.md names no triage page or command, but it describes the architecture page and `fr triage architecture render`

- **Where:** `.docs-reviews/feat-batch-triage-shell.yaml:3`.
- **Wrong:** it says the audit page "names no triage page or command". `docs/explainers/fr-audit.md:169-186` describes the architecture page, gives the command `fr triage architecture render`, and links fr-triage for "the other pages in that family". The page is still true, but not for the stated reason.
- **Fix:** write "still true after the shared page shell and the Overview rename: the architecture page's command, inputs and generated sections are unchanged, and the page never names Backlog".
- **Scope:** in, because this change adds the stamp.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r6 created=2026-12-30T04:58:10+00:00 state=open review_scope=in -->
### l-docs-accuracy-r6 · finding [open] (reviewer: in scope) · fr-audit SKILL.md:71 still says four triage pages and calls the first "board"; the registry has six and that page is Overview

- **Where:** `plugins/super-fr/skills/fr-audit/SKILL.md:71`, plus its two mirrors.
- **Wrong:** "Four triage pages answer: 'What do I do next?' (board)…". `PAGES` (`components.py:81`) has six, and the page with that goal is Overview. Line 108 of the same skill was updated to `fr triage overview`, so the skill now uses two names for one page. "Each holds hand-written analysis in fragments" is also false for Batches, which has no fragment directory.
- **Fix:** name the six pages from the registry with Overview first, and say that every page except Batches takes fragments. Then regenerate the mirrors.
- **Scope:** in. The count was already stale, but this is the page being renamed, in a file the change edited for that rename.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r7 created=2026-12-30T04:58:10+00:00 state=open review_scope=out -->
### l-docs-accuracy-r7 · finding [open] (reviewer: out of scope) · fr-audit SKILL.md:97-99 says unnamed sections are appended before the fragments and waves live on History/Origins; the code appends after all entries and sends waves to Overview

- **Where:** `plugins/super-fr/skills/fr-audit/SKILL.md:97-99`.
- **Wrong:**
  - It says an unnamed generated section is appended "before the fragments". `resolve_manifest` (`fragments.py`) returns `[*order, *appended]`, so it comes after every listed entry, fragments included. The fr-triage skill says this correctly, so the two skills contradict each other.
  - It says waves now live on "the history and origins pages". `architecture.py` `MOVED` sends `waves` to Overview.
- **Fix:** write "appended after the entries the manifest lists", and "waves are on Overview, finished ones on History".
- **Scope:** out, because both errors predate this change.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r8 created=2026-12-30T04:58:10+00:00 state=open review_scope=out -->
### l-docs-accuracy-r8 · finding [open] (reviewer: out of scope) · fr-wave-driver.md:985 says every Needs you now row links a pull request or issue; a stopped driver has no link and several rows link the batch card

- **Where:** `docs/explainers/fr-wave-driver.md:985-986`.
- **Wrong:** in `views.py` `needs_you`, the "Driver stopped" row, the first item that sentence lists, has no link (`href` is None). Blocked-batch, post-merge and merge-conflict rows link to the batch's card (`#batch-<id>`).
- **Fix:** write "one row per item, most linking the pull request, the issue or the batch's card".
- **Scope:** out, because the link claim was already wrong. This change only replaced the page name in the sentence.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r9 created=2026-12-30T04:58:10+00:00 state=open review_scope=out -->
### l-docs-accuracy-r9 · finding [open] (reviewer: out of scope) · fr-triage SKILL.md tells the reader to set keys in .fr/triage.yaml and .fr/settings.yaml without saying they live on the configuration branch under quiet and stealth

- **Where:** `plugins/super-fr/skills/fr-triage/SKILL.md:17`, `:103` and `:107`, plus its mirrors.
- **Wrong:** it tells the reader to set keys in "the repo's `.fr/triage.yaml`" and "that repo's `.fr/settings.yaml`" without naming the branch. The driver serves only quiet and stealth repos, where those files are on the configuration branch, not the product branch. Both guides say so (`fr-wave-driver.md`, opening section; `fr-triage.md`, the `triage.state_repo` paragraph).
- **Fix:** add one sentence under "Pages and state": "Every `.fr/` file named here is in the repo's configuration space: `fr-config` under quiet, the tracking repo's configuration branch under stealth."
- **Scope:** out, because the omission predates this change.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r1 created=2026-12-30T04:58:10+00:00 state=open review_scope=in -->
### l-simplicity-r1 · finding [open] (reviewer: in scope) · shell._moment re-implements timestamps.parse_aware, which AGENTS.md names the one aware-timestamp reader

- **Where:** `packages/fr/src/fr/triage/shell.py:202-211`
- **What goes wrong:** it repeats `fromisoformat`, then `ValueError` gives None, then naive gives None. That is `timestamps.parse_aware`. `AGENTS.md:362-364` names `parse_aware` the one such reader and guards it with `test_triage_timestamps.py`. The copy escapes that scan only because its body differs, so the two can drift.
- **Fix:** `return parse_aware(at) if isinstance(at, str) else at`, or inline that in `source_html`. Every caller already passes an aware datetime, a date or None.
- **Scope:** in, because the function is new here.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r2 created=2026-12-30T04:58:10+00:00 state=open review_scope=in -->
### l-simplicity-r2 · finding [open] (reviewer: in scope) · _page_manifest adds a fourth copy of the "manifest does not name" note; it belongs in fragments.py beside moved_notes

- **Where:** `packages/fr/src/fr/commands/triage_cmd.py:1409-1413`. The older copies are `triage_architecture_cmd.py:102`, `triage_history_cmd.py:66` and `triage_origins_cmd.py:187`.
- **What goes wrong:** the same sentence now lives in four places, so a wording change needs four edits.
- **Fix:** add `appended_notes(resolved) -> list[str]` in `fragments.py`, beside `moved_notes` and `renamed_notes`. Call it from all four, with `_page_manifest` adding its page-title prefix as it does for `moved_notes`.
- **Scope:** in, because this change wrote the fourth copy.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r3 created=2026-12-30T04:58:10+00:00 state=open review_scope=in -->
### l-simplicity-r3 · finding [open] (reviewer: in scope) · backlog_command and render_command are identical and need a seven-argument helper; one function under two hidden command names does it

- **Where:** `packages/fr/src/fr/commands/triage_cmd.py:1568-1609`
- **What goes wrong:** `backlog_command` and `render_command` have the same signature and body. `_old_overview_name` exists only to join them, so each option is spelled out three times.
- **Fix:** write one function under both `@triage_app.command("backlog", hidden=True)` and `@triage_app.command("render", hidden=True)`. Give it `ctx: typer.Context`, print `ctx.info_name`, then call `overview_command`. I ran this shape in a scratch Typer app: each name printed itself and both stayed hidden.
- **Scope:** in, because the helper and the second alias are new.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r4 created=2026-12-30T04:58:10+00:00 state=open review_scope=in -->
### l-simplicity-r4 · finding [open] (reviewer: in scope) · remove_legacy now builds and returns a list of removed paths that no caller or test reads

- **Where:** `packages/fr/src/fr/triage/components.py:587-599`
- **What goes wrong:** both callers (`triage_cmd.py:1509`, `triage_kanban_cmd.py:775`) ignore the result, and no test reads it. The accumulator and its docstring clause are dead weight.
- **Fix:** return `None`, and loop `(state_dir / name).unlink(missing_ok=True)`.
- **Scope:** in, because this change rewrote the return value into a list.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r5 created=2026-12-30T04:58:10+00:00 state=open review_scope=in -->
### l-simplicity-r5 · finding [open] (reviewer: in scope) · origins._scope_name guesses a Scope back from a string although write_origins already holds that Scope

- **Where:** `packages/fr/src/fr/triage/origins.py:935-941`, used at `:972`
- **What goes wrong:** it works out repo, org or group from `/` and `,` in a string, then rebuilds a `Scope` to read `.name`. Its only production caller, `write_origins`, has that `Scope`, and `load_scope_origins_facts` has already checked that they match.
- **Fix:** pass `scope=scope.name` into `render_origins` as a keyword, update the test calls, and delete `_scope_name`.
- **Scope:** in, because the helper is new.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r6 created=2026-12-30T04:58:10+00:00 state=open review_scope=in -->
### l-simplicity-r6 · finding [open] (reviewer: in scope) · the count-pill CSS (.counts, .count, .count b) is written in both shell.py and render.py

- **Where:** `packages/fr/src/fr/triage/shell.py:111-114` and `packages/fr/src/fr/triage/render.py:105-108`
- **What goes wrong:** the masthead moved to the shell, but its `.counts`, `.count` and `.count b` rules were copied rather than moved. Overview and Issues now carry both copies.
- **Fix:** keep one set in the shell with the selectors that need it (`header.mast .counts, .decide .counts`, and `header.mast .count, button.count, .need-group .count`). Delete the three rules in `render.py`. Don't use a bare `.count`, because the board columns use that class.
- **Scope:** in, because the shell's copy is new.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r7 created=2026-12-30T04:58:10+00:00 state=open review_scope=in -->
### l-simplicity-r7 · finding [open] (reviewer: in scope) · FOLD_SCRIPT's click handler repeats one see() loop twice under guards that see() makes needless

- **Where:** `packages/fr/src/fr/triage/components.py:401-410`
- **What goes wrong:** the same `folds.forEach(... see(x) ...)` line sits before and after the toggle, each inside `if (d.open)`. The reader has to work out why. `see()` already does nothing for a section that is not shown, so neither guard changes anything.
- **Fix:** add `function seeInside(d) { folds.forEach(...); }` and call it once before and once after the toggle, with a comment: "what was open was read; what opens now is read".
- **Scope:** in, because the script is new.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r8 created=2026-12-30T04:58:10+00:00 state=open review_scope=in -->
### l-simplicity-r8 · finding [open] (reviewer: in scope) · active_waves returns active and other unfinished waves, so its name hides half its result

- **Where:** `packages/fr/src/fr/triage/views.py:957`
- **What goes wrong:** it returns `(active, other)`, and the second half is every other unfinished wave plus the batches with no wave. The name hides half the result.
- **Fix:** rename it to `split_unfinished_waves`, with its uses in `render.py`, the `batch_stages` docstring, `test_triage_board_views.py` and `AGENTS.md:353`.
- **Scope:** in, because the function is new.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r9 created=2026-12-30T04:58:10+00:00 state=open review_scope=in -->
### l-simplicity-r9 · finding [open] (reviewer: in scope) · the new script tests carry three separate fake DOMs and four copies of the node runner and skip rule

- **Where:**
  - DOMs: `tests/unit/test_triage_fold_script.py:32`, `test_triage_board_views.py:636`, `test_triage_components.py:181`
  - Runner and skip rule: those three files, plus `test_triage_shell.py:307-334`
- **What goes wrong:** the two phases and a review fix each wrote their own `El` class with its own small selector engine. Each file also repeats the "skip without node, except in CI" rule and the `subprocess.run(["node", "-e", ...])` block. A new selector in a script means finding the right fake to extend.
- **Fix:** add one `tests/unit/node_dom.py` holding `needs_node`, `run_node(program)` and one `El` with the fullest selector matcher (the one in `KIND_HARNESS`). Keep only each script's own setup in its test file.
- **Scope:** in, because all three harnesses are new.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r10 created=2026-12-30T04:58:10+00:00 state=open review_scope=in -->
### l-simplicity-r10 · finding [open] (reviewer: in scope) · Next up's ten-row "Show all" is tested twice, once by each phase

- **Where:** `tests/unit/test_triage_fold_script.py:275-299` and `tests/unit/test_triage_board_views.py:470-483`
- **What goes wrong:** both render more than ten batches and check ten shown, none dropped and the "Show all" label. The second also covers the exact-fit case, so the first adds nothing.
- **Fix:** delete `test_next_up_shows_ten_rows_and_every_other_behind_show_all` from the fold-script file.
- **Scope:** in, because phase 1 wrote one and phase 2 the other.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r11 created=2026-12-30T04:58:10+00:00 state=open review_scope=in -->
### l-simplicity-r11 · finding [open] (reviewer: in scope) · the shape file says kanban.py goes through page_shell, but it only passes page_now into the board's plan

- **Where:** the shape file's line `kanban.py, kanban_render.py, history.py, origins.py, architecture.py   # through page_shell`, against `packages/fr/src/fr/triage/kanban.py:512-525, 977`
- **What goes wrong:** `kanban.py` never calls the shell. Its only change passes `page_now` into the plan, so a PR reader is told the wrong thing.
- **Fix:** drop `kanban.py` from that line and add `kanban.py  # the board's plan decides at page_now`.
- **Scope:** in, because the shape file describes this change.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r12 created=2026-12-30T04:58:10+00:00 state=open review_scope=in -->
### l-simplicity-r12 · finding [open] (reviewer: in scope) · AGENTS.md still says components.py holds the phone gutter and never names shell.py

- **Where:** `AGENTS.md:360`
- **What goes wrong:** this change deleted `GUTTER_CSS` from `components.py`; the gutter is now `--pad` in `shell.py`. The edited sentence still credits `components.py`, and nothing in the file mentions the module that now writes every page.
- **Fix:** remove "the phone gutter" from the `components.py` clause and add "`shell.py`'s `page_shell` writes every page's document (fonts, top bar, masthead, source dates, gutter)".
- **Scope:** in, because this change moved the code and edited that sentence.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r13 created=2026-12-30T04:58:10+00:00 state=open review_scope=out -->
### l-simplicity-r13 · finding [open] (reviewer: out of scope) · origins._batch_ref builds by hand the link components.batch_href already returns

- **Where:** `packages/fr/src/fr/triage/origins.py:886-890`
- **What goes wrong:** it quotes `batch-<id>` and joins it to Overview's file name, which is exactly what `components.batch_href` does. This rename had to edit both.
- **Fix:** `href = batch_href(batch_id)`, and drop the `urllib.parse` import if nothing else in the file uses it.
- **Scope:** out, because the duplicate is older; this change only swapped the page key in it.

<!-- fr:journal kind=finding scope=plan id=l-tests-r1 created=2026-12-30T04:58:10+00:00 state=open review_scope=in -->
### l-tests-r1 · finding [open] (reviewer: in scope) · No test checks what the "changed" mark compares: dropping the batch stage or emptying a fold's items passes every test

- **What goes wrong:** R8 depends on each fold passing the right `items`. The tests only check that `data-rev` is 12 hex digits, and a constant hash passes that. These breaks all survived:
  - the stage dropped from All batches and from both wave sections
  - an empty set for Since last report, Needs you now, Next up, PRs and the origin groups
  - no set at all for "Earlier queue reports"

  With any of them, a closed section would never say "changed" for real news, such as a batch going from waiting to merged.
- **Where:** `tests/unit/test_triage_board_views.py:123`, `tests/unit/test_triage_fold_script.py:235`, `tests/unit/test_triage_history.py:127`, `tests/scenarios/triage-shell.sh`. The code is `render.py:566-1568`, `history.py:539` and `origins.py:875`.
- **Fix:** For each fold in the spec's table, render twice with one identity changed and assert that fold's `data-rev` differs. For batches and waves, change only the stage. Also render once with only a title changed and assert it stays the same.
- **Scope:** in, because the identity table is new in this change.

<!-- fr:journal kind=finding scope=plan id=l-tests-r2 created=2026-12-30T04:58:10+00:00 state=open review_scope=in -->
### l-tests-r2 · finding [open] (reviewer: in scope) · "A link always wins" is tested only with nothing stored, so a stored closed state overriding the link passes

- **What goes wrong:** The hash-link test never has the reader close the section first, so no `open: false` is stored. Applying the stored state after the link's reveal survived. A reader who had closed All batches would then follow a card link to a closed section.
- **Where:** `tests/unit/test_triage_fold_script.py:164`; code in `components.py`, `FOLD_SCRIPT`.
- **Fix:** Add a node case: open and then close the section by click, reload with the hash, and assert it is open, scrolled to, and storage is unchanged.
- **Scope:** in, because remembered state and its order against links are new here.

<!-- fr:journal kind=finding scope=plan id=l-tests-r3 created=2026-12-30T04:58:10+00:00 state=open review_scope=in -->
### l-tests-r3 · finding [open] (reviewer: in scope) · Links followed while the page is open are untested for folds: removing the fold script's hashchange listener passes

- **What goes wrong:** Removing the fold script's `hashchange` listener survived. The harness collects those listeners but never fires them. Next up's batch and wave links point at Overview itself, so in the browser they take exactly this path. The click path for a link to the hash already shown has no fold test either.
- **Where:** `components.py:428`; harness in `tests/unit/test_triage_fold_script.py` (`load`).
- **Fix:** Give the harness a `go(hash)` that sets `location.hash` and fires `hashchange`, as the tabs harness already does. Assert that a closed section opens. Add a case for clicking a link to the current hash.
- **Scope:** in, because All batches and Other unfinished waves are now closed by default, so R15 depends on this path.

<!-- fr:journal kind=finding scope=plan id=l-tests-r4 created=2026-12-30T04:58:10+00:00 state=open review_scope=in -->
### l-tests-r4 · finding [open] (reviewer: in scope) · BAR_SCRIPT, which brings the current page's link into view on a phone, has no test

- **What goes wrong:** Deleting the line that sets `scrollLeft` survived. On a phone, History's own link would start off screen, against R3. No unit test or scenario mentions `BAR_SCRIPT`; only the one-time browser evidence covers it.
- **Where:** `packages/fr/src/fr/triage/shell.py:179`.
- **Fix:** Add a node test with a stub nav. When the nav is wider than its box, the current link ends up inside the visible range. When it fits, or has no current link, nothing moves.
- **Scope:** in, because the script is new.

<!-- fr:journal kind=finding scope=plan id=l-tests-r5 created=2026-12-30T04:58:10+00:00 state=open review_scope=in -->
### l-tests-r5 · finding [open] (reviewer: in scope) · The scope name on Origins is tested for a single repo only, so a wrong bar scope and storage key for a repo group passes

- **What goes wrong:** Replacing `_scope_name` with a plain `/` to `--` swap survived. For a repo group, Origins would then show a different scope in its bar from the other five pages, and would store its folds under a different key. All the shell fixtures and the scenario use one repo.
- **Where:** `packages/fr/src/fr/triage/origins.py:935`; `tests/unit/test_triage_shell.py:119` and `:169`.
- **Fix:** Parametrize over a repo, an org and a two-repo group. Assert that the Origins page's `data-scope` and bar scope equal `Scope(...).name`.
- **Scope:** in, because `_scope_name` is new and exists for this case.

<!-- fr:journal kind=finding scope=plan id=l-tests-r6 created=2026-12-30T04:58:10+00:00 state=open review_scope=in -->
### l-tests-r6 · finding [open] (reviewer: in scope) · The old names backlog and render are not tested with --open or --matrix, so dropping both options passes

- **What goes wrong:** R10 says `fr triage backlog` and `fr triage render` do "the same". Making both drop `--open` and `--matrix` survived, because the test passes only `--repo` and `--dir`. A script running `fr triage backlog --open` would quietly stop opening the page.
- **Where:** `tests/unit/test_triage_render_command.py:278`; code in `triage_cmd.py`, `_old_overview_name`.
- **Fix:** For each old name, invoke it with `--open` and `--matrix`. Assert that the browser gets `overview.html` and that the stored snapshot holds the matrix rows.
- **Scope:** in, because this forwarding helper is new.

<!-- fr:journal kind=finding scope=plan id=l-tests-r7 created=2026-12-30T04:58:10+00:00 state=open review_scope=in -->
### l-tests-r7 · finding [open] (reviewer: in scope) · History's "latest snapshot" date is tested with one snapshot, so showing the oldest passes

- **What goes wrong:** Changing `max` to `min` survived. History would then date itself by its oldest snapshot. The fixture holds a single snapshot, so the two are equal.
- **Where:** `packages/fr/src/fr/triage/history.py:572`; `tests/unit/test_triage_shell.py:136` and `:248`.
- **Fix:** Give the fixture two snapshots, with the newest not last, and assert the newest time. Add a case with no snapshots that expects `latest snapshot never`.
- **Scope:** in, because this source date is new.

<!-- fr:journal kind=review scope=plan id=review-lenses created=2026-12-30T04:58:10+00:00 -->
### review-lenses · review · Lens review: docs-accuracy, simplicity and tests

Three fresh reviewers read the whole diff, one lens each: 25 in-scope findings, all fixed and checked by LensCheck in one round, and 4 out of scope that predate this change.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1-resolved created=2026-12-30T04:58:10+00:00 state=fixed resolves=l-docs-accuracy-r1 -->
### l-docs-accuracy-r1-resolved · finding [fixed] · resolves l-docs-accuracy-r1: fr-triage.md:100 says needs are grouped "by who or what must act" but the code groups by kind of need, and its wave counts omit "merged with issues still open"

the guide now says needs are grouped by kind of need. Its wave counts include "merged with issues still open". Checked by LensCheck.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r2-resolved created=2026-12-30T04:58:10+00:00 state=fixed resolves=l-docs-accuracy-r2 -->
### l-docs-accuracy-r2-resolved · finding [fixed] · resolves l-docs-accuracy-r2: fr-triage.md:99 says which Overview sections start open or closed but not that the page remembers them or marks a closed one "changed"

the guide says the page remembers sections you open or close and marks a closed one `changed`. Checked by LensCheck.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r3-resolved created=2026-12-30T04:58:10+00:00 state=fixed resolves=l-docs-accuracy-r3 -->
### l-docs-accuracy-r3-resolved · finding [fixed] · resolves l-docs-accuracy-r3: fr-triage.md:586 says History's top bar links its sections; the top bar now links the pages and the section links are a second bar below it

the guide says the top bar links the pages, and History's second bar links its three sections. Checked by LensCheck.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r4-resolved created=2026-12-30T04:58:10+00:00 state=fixed resolves=l-docs-accuracy-r4 -->
### l-docs-accuracy-r4-resolved · finding [fixed] · resolves l-docs-accuracy-r4: AGENTS.md:360 says components.py holds the phone gutter, which this change removed; padding is in shell.py, which AGENTS.md never names

`AGENTS.md` no longer mentions the phone gutter and now names `shell.py`'s `page_shell`. Checked by LensCheck.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r5-resolved created=2026-12-30T04:58:10+00:00 state=fixed resolves=l-docs-accuracy-r5 -->
### l-docs-accuracy-r5-resolved · finding [fixed] · resolves l-docs-accuracy-r5: The docs stamp says fr-audit.md names no triage page or command, but it describes the architecture page and `fr triage architecture render`

the docs stamp gives the true reason. Checked by LensCheck.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r6-resolved created=2026-12-30T04:58:10+00:00 state=fixed resolves=l-docs-accuracy-r6 -->
### l-docs-accuracy-r6-resolved · finding [fixed] · resolves l-docs-accuracy-r6: fr-audit SKILL.md:71 still says four triage pages and calls the first "board"; the registry has six and that page is Overview

the fr-audit skill names all six pages and says every page but Batches takes fragments. Both mirrors are synced. Checked by LensCheck.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r7-resolved created=2026-12-30T04:58:10+00:00 state=open resolves=l-docs-accuracy-r7 out_of_scope=true -->
### l-docs-accuracy-r7-resolved · finding [out-of-scope] · resolves l-docs-accuracy-r7: fr-audit SKILL.md:97-99 says unnamed sections are appended before the fragments and waves live on History/Origins; the code appends after all entries and sends waves to Overview

Both sentences in the fr-audit skill predate this change.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r8-resolved created=2026-12-30T04:58:10+00:00 state=open resolves=l-docs-accuracy-r8 out_of_scope=true -->
### l-docs-accuracy-r8-resolved · finding [out-of-scope] · resolves l-docs-accuracy-r8: fr-wave-driver.md:985 says every Needs you now row links a pull request or issue; a stopped driver has no link and several rows link the batch card

The claim that every row links a PR or issue predates this change, which replaced only the page name in the sentence.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r9-resolved created=2026-12-30T04:58:10+00:00 state=open resolves=l-docs-accuracy-r9 out_of_scope=true -->
### l-docs-accuracy-r9-resolved · finding [out-of-scope] · resolves l-docs-accuracy-r9: fr-triage SKILL.md tells the reader to set keys in .fr/triage.yaml and .fr/settings.yaml without saying they live on the configuration branch under quiet and stealth

The fr-triage skill never named the configuration branch; the omission predates this change.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r1-resolved created=2026-12-30T04:58:10+00:00 state=fixed resolves=l-simplicity-r1 -->
### l-simplicity-r1-resolved · finding [fixed] · resolves l-simplicity-r1: shell._moment re-implements timestamps.parse_aware, which AGENTS.md names the one aware-timestamp reader

`_moment` is gone; `source_html` uses `parse_aware`. Checked by LensCheck.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r2-resolved created=2026-12-30T04:58:10+00:00 state=fixed resolves=l-simplicity-r2 -->
### l-simplicity-r2-resolved · finding [fixed] · resolves l-simplicity-r2: _page_manifest adds a fourth copy of the "manifest does not name" note; it belongs in fragments.py beside moved_notes

`appended_notes` in `fragments.py` replaces the four copies of the note. Checked by LensCheck.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r3-resolved created=2026-12-30T04:58:10+00:00 state=fixed resolves=l-simplicity-r3 -->
### l-simplicity-r3-resolved · finding [fixed] · resolves l-simplicity-r3: backlog_command and render_command are identical and need a seven-argument helper; one function under two hidden command names does it

one function, `old_overview_command`, serves both hidden names. Checked by LensCheck.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r4-resolved created=2026-12-30T04:58:10+00:00 state=fixed resolves=l-simplicity-r4 -->
### l-simplicity-r4-resolved · finding [fixed] · resolves l-simplicity-r4: remove_legacy now builds and returns a list of removed paths that no caller or test reads

`remove_legacy` returns `None`. Checked by LensCheck.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r5-resolved created=2026-12-30T04:58:10+00:00 state=fixed resolves=l-simplicity-r5 -->
### l-simplicity-r5-resolved · finding [fixed] · resolves l-simplicity-r5: origins._scope_name guesses a Scope back from a string although write_origins already holds that Scope

`render_origins` takes a required `scope=`; `_scope_name` is deleted. Checked by LensCheck.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r6-resolved created=2026-12-30T04:58:10+00:00 state=fixed resolves=l-simplicity-r6 -->
### l-simplicity-r6-resolved · finding [fixed] · resolves l-simplicity-r6: the count-pill CSS (.counts, .count, .count b) is written in both shell.py and render.py

the count-pill CSS lives only in `shell.py`. Checked by LensCheck.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r7-resolved created=2026-12-30T04:58:10+00:00 state=fixed resolves=l-simplicity-r7 -->
### l-simplicity-r7-resolved · finding [fixed] · resolves l-simplicity-r7: FOLD_SCRIPT's click handler repeats one see() loop twice under guards that see() makes needless

`seeInside(d)` is called once before and once after the toggle, with no guards. Checked by LensCheck.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r8-resolved created=2026-12-30T04:58:10+00:00 state=fixed resolves=l-simplicity-r8 -->
### l-simplicity-r8-resolved · finding [fixed] · resolves l-simplicity-r8: active_waves returns active and other unfinished waves, so its name hides half its result

`active_waves` is now `split_unfinished_waves` everywhere. Checked by LensCheck.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r9-resolved created=2026-12-30T04:58:10+00:00 state=fixed resolves=l-simplicity-r9 -->
### l-simplicity-r9-resolved · finding [fixed] · resolves l-simplicity-r9: the new script tests carry three separate fake DOMs and four copies of the node runner and skip rule

`tests/unit/node_dom.py` holds one `El`, `openPage`, `run_node` and `needs_node`, used by all four test files. Checked by LensCheck.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r10-resolved created=2026-12-30T04:58:10+00:00 state=fixed resolves=l-simplicity-r10 -->
### l-simplicity-r10-resolved · finding [fixed] · resolves l-simplicity-r10: Next up's ten-row "Show all" is tested twice, once by each phase

the duplicate Next up test is deleted. Checked by LensCheck.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r11-resolved created=2026-12-30T04:58:10+00:00 state=fixed resolves=l-simplicity-r11 -->
### l-simplicity-r11-resolved · finding [fixed] · resolves l-simplicity-r11: the shape file says kanban.py goes through page_shell, but it only passes page_now into the board's plan

the shape file gives kanban.py its own line. Checked by LensCheck.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r12-resolved created=2026-12-30T04:58:10+00:00 state=fixed resolves=l-simplicity-r12 -->
### l-simplicity-r12-resolved · finding [fixed] · resolves l-simplicity-r12: AGENTS.md still says components.py holds the phone gutter and never names shell.py

`AGENTS.md` no longer mentions the phone gutter and now names `shell.py`'s `page_shell`. Checked by LensCheck.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r13-resolved created=2026-12-30T04:58:10+00:00 state=open resolves=l-simplicity-r13 out_of_scope=true -->
### l-simplicity-r13-resolved · finding [out-of-scope] · resolves l-simplicity-r13: origins._batch_ref builds by hand the link components.batch_href already returns

The hand-built link is older; this change only swapped the page key in it.

<!-- fr:journal kind=finding scope=plan id=l-tests-r1-resolved created=2026-12-30T04:58:10+00:00 state=fixed resolves=l-tests-r1 -->
### l-tests-r1-resolved · finding [fixed] · resolves l-tests-r1: No test checks what the "changed" mark compares: dropping the batch stage or emptying a fold's items passes every test

the new `test_triage_fold_marks.py` covers every fold in the spec's table. A changed identity changes `data-rev`; a changed title or text does not. Checked by LensCheck.

<!-- fr:journal kind=finding scope=plan id=l-tests-r2-resolved created=2026-12-30T04:58:10+00:00 state=fixed resolves=l-tests-r2 -->
### l-tests-r2-resolved · finding [fixed] · resolves l-tests-r2: "A link always wins" is tested only with nothing stored, so a stored closed state overriding the link passes

a hash link opens a section the reader had stored closed, and storage is unchanged. Checked by LensCheck.

<!-- fr:journal kind=finding scope=plan id=l-tests-r3-resolved created=2026-12-30T04:58:10+00:00 state=fixed resolves=l-tests-r3 -->
### l-tests-r3-resolved · finding [fixed] · resolves l-tests-r3: Links followed while the page is open are untested for folds: removing the fold script's hashchange listener passes

`hashchange` and a click on the already-shown hash are both tested for folds. Checked by LensCheck.

<!-- fr:journal kind=finding scope=plan id=l-tests-r4-resolved created=2026-12-30T04:58:10+00:00 state=fixed resolves=l-tests-r4 -->
### l-tests-r4-resolved · finding [fixed] · resolves l-tests-r4: BAR_SCRIPT, which brings the current page's link into view on a phone, has no test

`BAR_SCRIPT` is tested for a narrow nav, one that fits, and one with no current link. Checked by LensCheck.

<!-- fr:journal kind=finding scope=plan id=l-tests-r5-resolved created=2026-12-30T04:58:10+00:00 state=fixed resolves=l-tests-r5 -->
### l-tests-r5-resolved · finding [fixed] · resolves l-tests-r5: The scope name on Origins is tested for a single repo only, so a wrong bar scope and storage key for a repo group passes

the Origins scope name is tested for a repo, an org and a group through `write_origins`. Checked by LensCheck.

<!-- fr:journal kind=finding scope=plan id=l-tests-r6-resolved created=2026-12-30T04:58:10+00:00 state=fixed resolves=l-tests-r6 -->
### l-tests-r6-resolved · finding [fixed] · resolves l-tests-r6: The old names backlog and render are not tested with --open or --matrix, so dropping both options passes

both old command names are tested with `--open` and `--matrix`. Checked by LensCheck.

<!-- fr:journal kind=finding scope=plan id=l-tests-r7-resolved created=2026-12-30T04:58:10+00:00 state=fixed resolves=l-tests-r7 -->
### l-tests-r7-resolved · finding [fixed] · resolves l-tests-r7: History's "latest snapshot" date is tested with one snapshot, so showing the oldest passes

the fixture has three snapshots with the newest in the middle, plus a no-snapshot case that expects `never`. Checked by LensCheck.

<!-- fr:journal kind=finding scope=plan id=p2-r5-resolved-2 created=2026-12-30T05:07:37+00:00 phase=2 state=open resolves=p2-r5 tracked_by=https://github.com/derio-net/super-fr/issues/2343 -->
### p2-r5-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2343] · resolves p2-r5: Overview's links to finished waves name history-wave-panel-<n>, an id the History page does not have (phase 2)

Filed at deliver as https://github.com/derio-net/super-fr/issues/2343.

<!-- fr:journal kind=finding scope=plan id=p2-r6-resolved-2 created=2026-12-30T05:07:55+00:00 phase=2 state=open resolves=p2-r6 tracked_by=https://github.com/derio-net/super-fr/issues/2344 -->
### p2-r6-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2344] · resolves p2-r6: At phone width the Next up tags break in the middle and split their borders (phase 2)

Filed at deliver as https://github.com/derio-net/super-fr/issues/2344.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r7-resolved-2 created=2026-12-30T05:08:13+00:00 state=open resolves=l-docs-accuracy-r7 tracked_by=https://github.com/derio-net/super-fr/issues/2345 -->
### l-docs-accuracy-r7-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2345] · resolves l-docs-accuracy-r7: fr-audit SKILL.md:97-99 says unnamed sections are appended before the fragments and waves live on History/Origins; the code appends after all entries and sends waves to Overview

Filed at deliver as https://github.com/derio-net/super-fr/issues/2345.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r8-resolved-2 created=2026-12-30T05:08:33+00:00 state=open resolves=l-docs-accuracy-r8 tracked_by=https://github.com/derio-net/super-fr/issues/2346 -->
### l-docs-accuracy-r8-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2346] · resolves l-docs-accuracy-r8: fr-wave-driver.md:985 says every Needs you now row links a pull request or issue; a stopped driver has no link and several rows link the batch card

Filed at deliver as https://github.com/derio-net/super-fr/issues/2346.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r9-resolved-2 created=2026-12-30T05:08:51+00:00 state=open resolves=l-docs-accuracy-r9 tracked_by=https://github.com/derio-net/super-fr/issues/2347 -->
### l-docs-accuracy-r9-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2347] · resolves l-docs-accuracy-r9: fr-triage SKILL.md tells the reader to set keys in .fr/triage.yaml and .fr/settings.yaml without saying they live on the configuration branch under quiet and stealth

Filed at deliver as https://github.com/derio-net/super-fr/issues/2347.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r13-resolved-2 created=2026-12-30T05:09:11+00:00 state=open resolves=l-simplicity-r13 tracked_by=https://github.com/derio-net/super-fr/issues/2349 -->
### l-simplicity-r13-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2349] · resolves l-simplicity-r13: origins._batch_ref builds by hand the link components.batch_href already returns

Filed at deliver as https://github.com/derio-net/super-fr/issues/2349.

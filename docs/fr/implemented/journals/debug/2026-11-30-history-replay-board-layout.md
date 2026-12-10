<!-- fr:journal-schema=4 -->
# Journal: 2026-11-30-history-replay-board-layout

<!-- fr:journal kind=repro scope=debug id=repro-1 created=2026-11-30T20:33:08+00:00 -->
### repro-1 · repro · History replay board overflows, columns do not collapse, no counts

Render history.html at a desktop width: the replay board (12 columns at a fixed 150px each, ~1900px) sits in History's 1040px main and scrolls sideways; its column headers are plain h3s with no toggle and no count. Batches shows a toggle and a count per column and lets its board use the full width (gh#1842).

<!-- fr:journal kind=root-cause scope=debug id=root-cause-1 created=2026-11-30T20:33:13+00:00 -->
### root-cause-1 · root-cause · The replay board is a second, script-built copy of the board columns

history.py's REPLAY_SCRIPT builds its own div.replay-col columns (flex 0 0 150px) instead of the Batches column markup; the column CSS, toggle and collapse script live only inside kanban_render.py, and History inherits BASE_CSS main max-width 1040px. So the replay has neither the Batches width rules nor the toggle nor the count. Fix: move the column markup, CSS and collapse script into one shared component (components.py), render the replay's columns server-side through it, let the replay section use the full page width, and have the replay script fill each column body and its count.

<!-- fr:journal kind=finding scope=debug id=fix-1 created=2026-11-30T20:49:31+00:00 state=fixed -->
### fix-1 · finding [fixed] · One board-column component for Batches and the History replay

components.py gains BOARD_CSS, COLUMN_SCRIPT (frColumns: toggles kept per scope and per
board, `count(col, n, settle)`) and `board_column()`. kanban_render's `_column` and CSS use
them; the replay renders its 12 columns server-side through `board_column` and its script
fills each `.col-body` and calls `frColumns.count`, so a column the viewer never toggled
folds when empty. History keeps its 1040px reading width except for `#replay`.
Pinned first by tests/unit/test_triage_board_columns.py (red on the missing component).
Checked in a headless browser on the live state: page scroll width equals the viewport at
1440, 1200, 900 and 390px on History; the toggle folds Done; counts follow the slider.

<!-- fr:journal kind=review scope=debug id=review-1 created=2026-11-30T20:53:04+00:00 -->
### review-1 · review · Independent review of the shared board-column fix: no regression, three low findings

A code reviewer read components.py, history.py, kanban_render.py and the new tests.
Passed: localStorage keys unchanged for Batches (kind defaults to col), script order
(frColumns before REPLAY_SCRIPT), CSS specificity over BASE_CSS section rules, the
held-elsewhere count, cutoff counts never auto-collapse, escaping, aria ids. A card
(batch) count per column satisfies the member count and matches Batches.
Findings d-r1, d-r2, d-r3 (all low, in scope).

<!-- fr:journal kind=finding scope=debug id=d-r1 created=2026-11-30T20:53:04+00:00 state=open review_scope=in -->
### d-r1 · finding [open] (reviewer: in scope) · Replay settle ignores the count once a viewer has toggled a column

count(col, n, settle) follows the count only while the column has no remembered state; after one click the state is fixed for every slider position. Intended? Undocumented.

<!-- fr:journal kind=finding scope=debug id=d-r2 created=2026-11-30T20:53:04+00:00 state=open review_scope=in -->
### d-r2 · finding [open] (reviewer: in scope) · Tests pin strings, not behaviour; one negative assertion is whitespace-brittle

No test runs frColumns or REPLAY_SCRIPT; the no-scroll claim rests on CSS substrings; the negative check on the old toggle code and the replay-col check are brittle or cryptic.

<!-- fr:journal kind=finding scope=debug id=d-r3 created=2026-11-30T20:53:04+00:00 state=open review_scope=in -->
### d-r3 · finding [open] (reviewer: in scope) · main > :not(#replay) gives the reading-width rule id-level specificity

(1,0,1) overrides lower-specificity max-width/margin on every direct child of main; the lede and snapshot panel inside #replay stretch to full width.

<!-- fr:journal kind=finding scope=debug id=d-r1-resolved created=2026-11-30T20:53:04+00:00 state=fixed resolves=d-r1 -->
### d-r1-resolved · finding [fixed] · resolves d-r1: Replay settle ignores the count once a viewer has toggled a column

Intended: it is the Batches rule (a viewer's choice wins over the server default). Now pinned by test_settle_follows_the_count_only_for_a_column_the_viewer_never_toggled and stated in docs/explainers/fr-triage.md (a column you fold or open stays that way as the slider moves).

<!-- fr:journal kind=finding scope=debug id=d-r2-resolved created=2026-11-30T20:53:04+00:00 state=open resolves=d-r2 tracked_by=derio-net/super-fr#1834 -->
### d-r2-resolved · finding [deferred → derio-net/super-fr#1834] · resolves d-r2: Tests pin strings, not behaviour; one negative assertion is whitespace-brittle

The brittle assertions are replaced (no `button.coltoggle` outside COLUMN_SCRIPT on Batches; no `class="replay-col` element) and the key and settle lines are pinned. Running the scripts needs a browser harness the repo does not have; #1834 tracks loading the replay page in a browser. Checked by hand with headless Chromium on the live state: page width equals the viewport at 1440/1200/900/390px, the toggle folds Done, counts follow the slider.

<!-- fr:journal kind=finding scope=debug id=d-r3-resolved created=2026-11-30T20:53:04+00:00 state=fixed resolves=d-r3 -->
### d-r3-resolved · finding [fixed] · resolves d-r3: main > :not(#replay) gives the reading-width rule id-level specificity

The rule is now main > :not(.wide) (0,1,1) and the replay section carries class wide; `.wide > .lede, #replay-panel` keep max-width 1040px. Pinned in test_the_replay_section_is_not_held_to_the_reading_width.

<!-- fr:journal kind=finding scope=debug id=fix-2 created=2026-11-30T21:11:00+00:00 state=fixed -->
### fix-2 · finding [fixed] · Operator addition: the replay board is coloured by wave

Per the operator's comment on #1842: components.py gains --wave-0..7 tokens in LIGHT and DARK (each >= 4.5:1 on ground and surface, pinned by test) and card_tone(wave, index, size): the wave's hue, the first card up to 35% toward ink, the last up to 15% toward surface. replay_data gives each batch its tone once per render; the replay script draws it as a 3px line under the title and colours each column's title by the card with the latest span start in it. Checked headless in light and dark on the live state: no sideways scroll at 1440px, a card's tone unchanged a day earlier.

<!-- fr:journal kind=finding scope=debug id=fix-3 created=2026-11-30T21:28:01+00:00 state=fixed -->
### fix-3 · finding [fixed] · Operator follow-up: column headers count issues, not batches, on both boards

The operator meant issues per column. board_column takes the issue count plus empty= (no card) for the default fold; Batches sums len(card.members) per column (a gated PR adds none) and each card carries data-issues so the cutoff recounts; the replay JSON carries issues=len(batch.ids) and its script sums them, folding only a column with no card. Pinned by test_a_column_counts_the_issues_its_batch_cards_hold, test_every_card_names_how_many_issues_it_holds, test_the_replay_counts_issues_and_folds_only_a_column_with_no_card. Rows history-board-replay and triage-batches-columns-cutoff amended. Checked headless on the live state: Tester lane 12 issues over 21 cards (gated PRs), DevOps 0 issues with a gated card stays open.

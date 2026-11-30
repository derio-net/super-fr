<!-- fr:journal-schema=4 -->
# Journal: 2026-11-30-history-page-ux

<!-- fr:journal kind=lens scope=plan id=lens-security-1 created=2026-11-30T10:59:52+00:00 lens=security step=plan -->
### lens-security-1 · lens · The replay embeds batch titles in a JSON script block and inserts server-rendered panel HTML from script

<!-- fr:journal kind=lens scope=plan id=lens-tests-1 created=2026-11-30T10:59:52+00:00 lens=tests step=plan -->
### lens-tests-1 · lens · The column rebuild has many edge cases and the replay's interaction has no browser test, only data tests and a parse check

<!-- fr:journal kind=discovery scope=plan id=p1-wave-counts created=2026-11-30T11:21:49+00:00 phase=1 -->
### p1-wave-counts · discovery · A finished wave can hold a batch counted in none of merged/cancelled/other (phase 1)

finished_waves also counts a batch with an archived close-out event as terminal whatever its stage (e.g. dispatched), so a row's three counts may sum to less than the wave's batch count. wave_rows counts by derived stage only (merged/partial, cancelled, abandoned/obsolete/left-scope).

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t1 created=2026-11-30T11:21:49+00:00 phase=1 -->
### no-refactor-p1-t1 · discovery · no-refactor-because P1.T1 (phase 1)

a stub module and a fragment: nothing to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t2 created=2026-11-30T11:21:49+00:00 phase=1 -->
### no-refactor-p1-t2 · discovery · no-refactor-because P1.T2 (phase 1)

the scope filter was already extracted into scope_queues as part of the green step

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t3 created=2026-11-30T11:21:49+00:00 phase=1 -->
### no-refactor-p1-t3 · discovery · no-refactor-because P1.T3 (phase 1)

the report_table and wave_block extraction was part of the change; no leftover duplication

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t5 created=2026-11-30T11:21:49+00:00 phase=1 -->
### no-refactor-p1-t5 · discovery · no-refactor-because P1.T5 (phase 1)

history.py's helpers were written split (_wave_cells, _wave_detail) from the start

<!-- fr:journal kind=finding scope=plan id=p1-r1 created=2026-11-30T11:24:51+00:00 phase=1 state=open review_scope=in -->
### p1-r1 · finding [open] (reviewer: in scope) · History 'Between waves' fold showed the newest report per repo (still on Batches) instead of the older ones Batches dropped (R3) (phase 1)

history.py used newest_between_waves; the test pinned the inverted behaviour.

<!-- fr:journal kind=finding scope=plan id=p1-r2 created=2026-11-30T11:24:51+00:00 phase=1 state=open review_scope=in -->
### p1-r2 · finding [open] (reviewer: in scope) · write_history called scope_id() unguarded, so an unreadable host-id aborted the render (phase 1)

The reviewer's second half (empty scope id now means all queues) is refuted: the board's filter was already `not snapshot.scope_id or q.scope == ...`; scope_queues keeps it.

<!-- fr:journal kind=review scope=plan id=review-p1 created=2026-11-30T11:24:51+00:00 phase=1 -->
### review-p1 · review · phase 1 review: 2 findings (p1-r1, p1-r2), both in scope, both fixed (phase 1)

Dispatched reviewer checked R1, R2, R3, R5a and design §A/§B; escaping, empty cases and wave_time output conform. Fixes in b37c95fd4 with tests test_between_waves_reports_fold_after_the_table_per_repo, test_with_no_older_between_waves_report_there_is_no_fold, test_an_unreadable_host_id_is_a_note_and_the_page_still_renders.

<!-- fr:journal kind=finding scope=plan id=p1-r1-resolved created=2026-11-30T11:24:51+00:00 phase=1 state=fixed resolves=p1-r1 -->
### p1-r1-resolved · finding [fixed] · resolves p1-r1: History 'Between waves' fold showed the newest report per repo (still on Batches) instead of the older ones Batches dropped (R3) (phase 1)

kanban_render.older_between_waves (every between-waves report but each repo's newest); History folds those; test flipped and a no-fold test added (b37c95fd4).

<!-- fr:journal kind=finding scope=plan id=p1-r2-resolved created=2026-11-30T11:24:51+00:00 phase=1 state=fixed resolves=p1-r2 -->
### p1-r2-resolved · finding [fixed] · resolves p1-r2: write_history called scope_id() unguarded, so an unreadable host-id aborted the render (phase 1)

write_history catches TriageError from scope_id, falls back to '' as the board does (views.drive_snapshot), and adds a page note; test added (b37c95fd4). Empty-scope half refuted: behaviour unchanged.

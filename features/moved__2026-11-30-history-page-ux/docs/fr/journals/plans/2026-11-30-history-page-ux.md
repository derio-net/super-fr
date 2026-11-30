<!-- fr:journal-schema=5 -->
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

<!-- fr:journal kind=decision scope=plan id=p2-replay-panel-port created=2026-11-30T11:58:13+00:00 phase=2 -->
### p2-replay-panel-port · decision · replay_data takes the snapshot panel renderer as an argument (phase 2)

replay.py cannot import history.py (history imports replay), so history passes _snapshot_panel as the `panel` keyword; the default renders an empty panel.

<!-- fr:journal kind=decision scope=plan id=p2-approx-terminal-clamp created=2026-11-30T11:58:13+00:00 phase=2 -->
### p2-approx-terminal-clamp · decision · An approximate abandoned or left-scope mark is never earlier than the marks before it (phase 2)

batch_end gives the last event, which can precede the PR's created_at; without a clamp the pr-open mark would sort after the Done mark. The mark is placed at max(last event, latest earlier mark) and stays approximate.

<!-- fr:journal kind=discovery scope=plan id=p2-scenario-host-id created=2026-11-30T11:58:13+00:00 phase=2 -->
### p2-scenario-host-id · discovery · The scenario pins FR_HOST_ID to compute the queue records' scope id (phase 2)

Queue records are filtered by scope_id(scope) = sha256(name NUL host id)[:8]; the scenario exports a fixed FR_HOST_ID and derives the id in shell so no queue record is dropped.

<!-- fr:journal kind=discovery scope=plan id=p2-writers-test-normalises-replay created=2026-11-30T11:58:13+00:00 phase=2 -->
### p2-writers-test-normalises-replay · discovery · test_write_history_matches_the_command now normalises the replay block (phase 2)

The replay data runs to the render time, which the command reads from the real clock, so the two renders differ in that one block; the test strips it with the stamp (the render time is the only clock).

<!-- fr:journal kind=discovery scope=plan id=p2-stale-matrix-refs created=2026-11-30T11:58:13+00:00 phase=2 -->
### p2-stale-matrix-refs · discovery · Two rows named tests the page change removed or phase 1 renamed (phase 2)

triage-pages-folds and triage-history-page cited removed or renamed tests; amended (drop-level, add-level) in this feature's fragment.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t2 created=2026-11-30T11:58:13+00:00 phase=2 -->
### no-refactor-p2-t2 · discovery · no-refactor-because P2.T2 (phase 2)

replay_data and _replay were written split (data, safe JSON, markup) from the start; nothing to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t3 created=2026-11-30T11:58:13+00:00 phase=2 -->
### no-refactor-p2-t3 · discovery · no-refactor-because P2.T3 (phase 2)

the script is one self-contained constant with no duplicated logic

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t4 created=2026-11-30T11:58:13+00:00 phase=2 -->
### no-refactor-p2-t4 · discovery · no-refactor-because P2.T4 (phase 2)

_timeline was deleted outright and renamed handling is one branch of resolve_manifest; nothing left over

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t5 created=2026-11-30T11:58:13+00:00 phase=2 -->
### no-refactor-p2-t5 · discovery · no-refactor-because P2.T5 (phase 2)

docs, row amendments and a scenario script: no code to clean

<!-- fr:journal kind=finding scope=plan id=p2-r1 created=2026-11-30T12:03:55+00:00 phase=2 state=open review_scope=in -->
### p2-r1 · finding [open] (reviewer: in scope) · Replay snapshot panel showed only at the exact snapshot second, so drag, steps and play practically never revealed it (R8) (phase 2)

history.py REPLAY_SCRIPT show() matched ms(s.at) === at.

<!-- fr:journal kind=finding scope=plan id=p2-r2 created=2026-11-30T12:03:55+00:00 phase=2 state=open review_scope=in -->
### p2-r2 · finding [open] (reviewer: in scope) · batch_wall was unused: _wave_row re-derived wall time and the history_waves docstring claimed the replay read it (phase 2)

history_waves.py:78; a second definition of wall time.

<!-- fr:journal kind=finding scope=plan id=p2-r3 created=2026-11-30T12:03:55+00:00 phase=2 state=open review_scope=in -->
### p2-r3 · finding [open] (reviewer: in scope) · An archived close-out mark had no pill, so a cancelled batch lost its cancelled pill once its close-out was archived (phase 2)

replay.py _marks loop; untested.

<!-- fr:journal kind=review scope=plan id=review-p2 created=2026-11-30T12:03:55+00:00 phase=2 -->
### review-p2 · review · phase 2 review: 3 findings (p2-r1..r3), all in scope, all fixed; no correctness or security defect (phase 2)

Dispatched reviewer ran the unit files (115 passed), the candidate scenario (passed), node --check and the script under a DOM stub; verified escaping, the single innerHTML, determinism, rename map, archive listing, rows and explainer. Fixes in cd0a5a289 plus the explainer line.

<!-- fr:journal kind=finding scope=plan id=p2-r1-resolved created=2026-11-30T12:03:55+00:00 phase=2 state=fixed resolves=p2-r1 -->
### p2-r1-resolved · finding [fixed] · resolves p2-r1: Replay snapshot panel showed only at the exact snapshot second, so drag, steps and play practically never revealed it (R8) (phase 2)

latestSnapshot(snapshots, at) shows the latest snapshot at or before the slider, headed with its moment (as text); spec R8 and the explainer say so; node-run test test_the_panel_shows_the_latest_snapshot_at_or_before_the_slider.

<!-- fr:journal kind=finding scope=plan id=p2-r2-resolved created=2026-11-30T12:03:55+00:00 phase=2 state=fixed resolves=p2-r2 -->
### p2-r2-resolved · finding [fixed] · resolves p2-r2: batch_wall was unused: _wave_row re-derived wall time and the history_waves docstring claimed the replay read it (phase 2)

_wave_row computes each wall with batch_wall(b, facts, end); docstring corrected; test_wave_rows_longest_is_batch_wall_at_the_batch_end.

<!-- fr:journal kind=finding scope=plan id=p2-r3-resolved created=2026-11-30T12:03:55+00:00 phase=2 state=fixed resolves=p2-r3 -->
### p2-r3-resolved · finding [fixed] · resolves p2-r3: An archived close-out mark had no pill, so a cancelled batch lost its cancelled pill once its close-out was archived (phase 2)

The archived close-out mark carries the stage's pill for cancelled and partial; test_a_cancelled_batch_keeps_its_pill_after_its_closeout_is_archived (fails without the fix).

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p3-t1 created=2026-11-30T12:17:54+00:00 phase=3 -->
### no-refactor-p3-t1 · discovery · no-refactor-because P3.T1 (phase 3)

the archive is one frozen page written once; the fragments it replaces are deleted and build.py is already cut to the pipeline call, so nothing is left to clean

<!-- fr:journal kind=review scope=plan id=review-p3 created=2026-11-30T12:19:47+00:00 phase=3 -->
### review-p3 · review · phase 3 review: no findings (phase 3)

Dispatched reviewer compared the archive against the three pre-commit fragments (two byte-identical substrings, origins differs only by the dropped claude.ai anchor), checked text and links for third-party names (only github.com/derio-net and font hosts), the deletions, manifest resolution (three entries, nothing missing), build.py and README accuracy, and ran tests/unit/test_triage_archive_page.py (4 passed).

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1 created=2026-11-30T12:25:42+00:00 state=open review_scope=in -->
### l-docs-accuracy-r1 · finding [open] (reviewer: in scope) · docs/triage/README.md snapshots row still said the history page's timeline, which this change removed

Now the replay's slider marks and snapshot panel.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r2 created=2026-11-30T12:25:42+00:00 state=open review_scope=in -->
### l-docs-accuracy-r2 · finding [open] (reviewer: in scope) · fr-wave-driver.md said snapshots are read by the History timeline, which no longer exists

Page untouched and its covers do not reach history.py, so fr docs check could not catch it.

<!-- fr:journal kind=finding scope=plan id=l-tests-r1 created=2026-11-30T12:25:42+00:00 state=open review_scope=in -->
### l-tests-r1 · finding [open] (reviewer: in scope) · REPLAY_SCRIPT covering/wall/move/legend logic was never executed by a test

Only node --check, a latestSnapshot probe and source-grep assertions.

<!-- fr:journal kind=finding scope=plan id=l-tests-r2 created=2026-11-30T12:25:42+00:00 state=open review_scope=in -->
### l-tests-r2 · finding [open] (reviewer: in scope) · replay.py _overlay pill carry, multi-span and boundary intervals, _tidy non-merge, unmet or unknown dependency waits were untested

<!-- fr:journal kind=finding scope=plan id=l-tests-r3 created=2026-11-30T12:25:42+00:00 state=open review_scope=in -->
### l-tests-r3 · finding [open] (reviewer: in scope) · replay_data tested only with tiny ordered inputs; unsorted snapshots and eventless batches untested

<!-- fr:journal kind=finding scope=plan id=l-tests-r4 created=2026-11-30T12:25:42+00:00 state=open review_scope=out -->
### l-tests-r4 · finding [open] (reviewer: out of scope) · The scenario never loads the replay page in a browser

True, but not a defect of this change: the spec puts a headless-browser test out of scope and the operator chose candidate-only verification with no browser test.

<!-- fr:journal kind=review scope=plan id=lens-review created=2026-11-30T12:25:42+00:00 -->
### lens-review · review · lens review: security none; docs-accuracy 2 (fixed); tests 3 in scope (fixed) and 1 out of scope

One dispatched reviewer per lens over the diff from ad9a74540 to HEAD, each given only its lens brief, return rule and the shape file. Fixes: 7eda68b9c (docs), 4728d3a35 (behavioural node probes of covering/wallText/stepTo/legendWaves after a behaviour-preserving extraction, 18 replay table and property tests, every guarded behaviour mutation-checked).

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1-resolved created=2026-11-30T12:25:42+00:00 state=fixed resolves=l-docs-accuracy-r1 -->
### l-docs-accuracy-r1-resolved · finding [fixed] · resolves l-docs-accuracy-r1: docs/triage/README.md snapshots row still said the history page's timeline, which this change removed

7eda68b9c: the row names the history page's replay (slider marks and snapshot panel).

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r2-resolved created=2026-11-30T12:25:42+00:00 state=fixed resolves=l-docs-accuracy-r2 -->
### l-docs-accuracy-r2-resolved · finding [fixed] · resolves l-docs-accuracy-r2: fr-wave-driver.md said snapshots are read by the History timeline, which no longer exists

7eda68b9c: History timeline -> History replay.

<!-- fr:journal kind=finding scope=plan id=l-tests-r1-resolved created=2026-11-30T12:25:42+00:00 state=fixed resolves=l-tests-r1 -->
### l-tests-r1-resolved · finding [fixed] · resolves l-tests-r1: REPLAY_SCRIPT covering/wall/move/legend logic was never executed by a test

4728d3a35: covering, wallText, stepTo and legendWaves are named functions probed under node (boundary, gap, after end, dash, tilde, next change, clamps, legend filters); mutations of each killed.

<!-- fr:journal kind=finding scope=plan id=l-tests-r2-resolved created=2026-11-30T12:25:42+00:00 state=fixed resolves=l-tests-r2 -->
### l-tests-r2-resolved · finding [fixed] · resolves l-tests-r2: replay.py _overlay pill carry, multi-span and boundary intervals, _tidy non-merge, unmet or unknown dependency waits were untested

4728d3a35: overlay pill carry and boundary tests, tidy join/no-join/drop tests, dependency timing and unknown-id tests, and a sorted-contiguous property test; mutations killed, one equivalent mutant closed with an empty-remnant test.

<!-- fr:journal kind=finding scope=plan id=l-tests-r3-resolved created=2026-11-30T12:25:42+00:00 state=fixed resolves=l-tests-r3 -->
### l-tests-r3-resolved · finding [fixed] · resolves l-tests-r3: replay_data tested only with tiny ordered inputs; unsorted snapshots and eventless batches untested

4728d3a35: out-of-order snapshots give the panel the earlier as previous; an eventless batch appears at now.

<!-- fr:journal kind=finding scope=plan id=l-tests-r4-resolved created=2026-11-30T12:25:42+00:00 state=open resolves=l-tests-r4 out_of_scope=true -->
### l-tests-r4-resolved · finding [out-of-scope] · resolves l-tests-r4: The scenario never loads the replay page in a browser

The spec's Out of scope names a headless-browser test of the replay; the operator chose candidate verification. Filed as a follow-up at deliver.

<!-- fr:journal kind=finding scope=plan id=l-tests-r4-resolved-2 created=2026-11-30T12:27:57+00:00 state=open resolves=l-tests-r4 tracked_by=https://github.com/derio-net/super-fr/issues/1834 -->
### l-tests-r4-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/1834] · resolves l-tests-r4: The scenario never loads the replay page in a browser

Filed at deliver as https://github.com/derio-net/super-fr/issues/1834.

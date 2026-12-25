<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-isolation-reaping--batch-isolation-reaping

<!-- fr:journal kind=repro scope=debug id=repro-red created=2026-12-24T23:30:08+00:00 -->
### repro-red · repro · All four defects reproduce on origin/main 0b7a364c9

Real-git tests, 7 failures, one per shape. #2022: commit, land, down, up, gc => merged-by-content/reaped (also with a PR merged before the reopen). #2023: gc with the lock held => [] and no report, so the command prints 'gc: no isolation workspaces.'. #1818: ff-landing, merge base, --no-ff relanding, revert of A => missing=[] (the same with a --no-ff first landing). #2060: down --branch and down --all from inside the worktree leave the sentinel.

<!-- fr:journal kind=root-cause scope=debug id=rc-2022 created=2026-12-24T23:30:24+00:00 -->
### rc-2022 · root-cause · #2022: the content check never asks when the landed work was made

GcSweeper._merged_by_content accepts tip_made_on_branch for any reflog entry, however old. The branch and its reflog outlive 'down', so the evidence of finished work belongs to the previous workspace. The PR path already compares with created_at (_merged_before, gh#844) and then falls through to this check, which does not.

<!-- fr:journal kind=root-cause scope=debug id=rc-2023 created=2026-12-24T23:30:42+00:00 -->
### rc-2023 · root-cause · #2023: a busy gc lock is returned as an empty list

GcSweeper.gc maps BlockingIOError to [], the same value as a host with no workspaces; report is never called, so text and JSON output both read as empty.

<!-- fr:journal kind=root-cause scope=debug id=rc-2060 created=2026-12-24T23:31:23+00:00 -->
### rc-2060 · root-cause · #2060: down matches sentinels against the caller's cwd

down passes _resolve_repo(cwd) to clear_workspace_sentinels, and down --all to clear_repo_sentinels. A sentinel names the base clone, so from inside the worktree nothing matches.

<!-- fr:journal kind=root-cause scope=debug id=rc-1818 created=2026-12-24T23:31:48+00:00 -->
### rc-1818 · root-cause · #1818: _landing_fork stops at a merged base commit that already holds an earlier landing

The walk's fork B came into the branch by a merge and contains the first landing (ff or --no-ff). _fork_point consults start only when the walk ends at the tip, so B..T omits the first landing's changes and their revert is judged by nobody.

<!-- fr:journal kind=decision scope=debug id=four-causes created=2026-12-24T23:37:56+00:00 decided_by=operator -->
### four-causes · decision · Fix all four causes in this one PR; no follow-up work

Investigation found four independent root causes, not one. The operator chose: fix all four in one PR; nothing to change or check before merge or after landing.

<!-- fr:journal kind=finding scope=debug id=fix-2022 created=2026-12-24T23:42:17+00:00 state=fixed review_scope=in -->
### fix-2022 · finding [fixed] (reviewer: in scope) · gc judges a PR-less workspace only by commits made since it was created

tip_made_on_branch takes since=created_at. Tests: test_gc_keeps_a_workspace_reopened_after_its_branch_landed, ..._after_its_pr_merged, test_gc_reaps_a_reopened_workspace_once_its_new_work_landed.

<!-- fr:journal kind=finding scope=debug id=fix-2023 created=2026-12-24T23:42:17+00:00 state=fixed review_scope=in -->
### fix-2023 · finding [fixed] (reviewer: in scope) · a sweep behind a held lock returns and prints one sweep-running row

Workspace sweep and agent-worktree sweep, text and JSON. Tests: test_gc_second_concurrent_sweep_noops, test_a_sweep_that_finds_the_lock_held_says_so.

<!-- fr:journal kind=finding scope=debug id=fix-1818 created=2026-12-24T23:42:17+00:00 state=fixed review_scope=in -->
### fix-1818 · finding [fixed] (reviewer: in scope) · work that landed before the fork is judged too

_earlier_landing reads the branch reflog for a commit made on the branch and already in the fork, and adds only the paths that work touched. Without a recorded start or a reflog the verdict is unchanged. Tests: test_a_direct_relanding_still_judges_the_first_landing (ff and no-ff first landing, no-ff and squash relanding, with and without a base merge) and two guards against false refusals.

<!-- fr:journal kind=finding scope=debug id=fix-2060 created=2026-12-24T23:42:17+00:00 state=fixed review_scope=in -->
### fix-2060 · finding [fixed] (reviewer: in scope) · down and down --all clear sentinels by the main checkout

Test: test_down_through_the_real_cli_retires_the_sentinel, from the base and from inside the workspace.

<!-- fr:journal kind=decision scope=debug id=drop-1818 created=2026-12-25T00:25:21+00:00 narrows=derio-net/super-fr#1818 decided_by=operator -->
### drop-1818 · decision · Take #1818 out of this PR and leave the issue open

Three designs caught the missed revert, but each review found new cases where nothing was undone and the path still read missing. The operator chose to drop it: the PR refers to #1818 and does not close it.

<!-- fr:journal kind=finding scope=debug id=earlier-1 created=2026-12-25T00:25:21+00:00 state=open review_scope=in -->
### earlier-1 · finding [open] (reviewer: in scope) · earlier-landed paths skipped the headRefOid guard, so an unlanded post-squash commit read as landed and gc reaped the workspace

Raised as d-r1 by IsolationReview on an earlier version of this branch, in the review attempt abandoned when the code changed.

<!-- fr:journal kind=finding scope=debug id=earlier-2 created=2026-12-25T00:25:21+00:00 state=open review_scope=in -->
### earlier-2 · finding [open] (reviewer: in scope) · a workspace that landed and then merged main or made an empty commit was reaped

Raised as d-r2 by IsolationReview on an earlier version of this branch, in the review attempt abandoned when the code changed.

<!-- fr:journal kind=finding scope=debug id=earlier-3 created=2026-12-25T00:25:21+00:00 state=open review_scope=in -->
### earlier-3 · finding [open] (reviewer: in scope) · the earlier landing was judged by the final tip, so reverting another PR to the same file read as this branch's work missing

Raised as d-r3 by IsolationReview on an earlier version of this branch, in the review attempt abandoned when the code changed.

<!-- fr:journal kind=finding scope=debug id=earlier-4 created=2026-12-25T00:25:21+00:00 state=open review_scope=in -->
### earlier-4 · finding [open] (reviewer: in scope) · after a fast-forward landing of a base merge, the base's own commits counted as the branch's

Raised as d-r4 by IsolationReview on an earlier version of this branch, in the review attempt abandoned when the code changed.

<!-- fr:journal kind=finding scope=debug id=earlier-5 created=2026-12-25T00:25:21+00:00 state=open review_scope=in -->
### earlier-5 · finding [open] (reviewer: in scope) · an earlier-landed deletion whose file is later re-created read missing

Raised as d-r5 by IsolationReview on an earlier version of this branch, in the review attempt abandoned when the code changed.

<!-- fr:journal kind=finding scope=debug id=earlier-6 created=2026-12-25T00:25:21+00:00 state=open review_scope=in -->
### earlier-6 · finding [open] (reviewer: in scope) · up after an out-of-band worktree removal carried the old created_at, so gc still reaped the reopened workspace

Raised as d-r6 by IsolationReview on an earlier version of this branch, in the review attempt abandoned when the code changed.

<!-- fr:journal kind=finding scope=debug id=earlier-7 created=2026-12-25T00:25:21+00:00 state=open review_scope=in -->
### earlier-7 · finding [open] (reviewer: in scope) · a recorded start commit missing from the repo raised instead of keeping the old verdict

Raised as d-r7 by IsolationReview on an earlier version of this branch, in the review attempt abandoned when the code changed.

<!-- fr:journal kind=finding scope=debug id=earlier-8 created=2026-12-25T00:25:21+00:00 state=open review_scope=in -->
### earlier-8 · finding [open] (reviewer: in scope) · any OSError opening the agent sweep lock was reported as another sweep running

Raised as d-r8 by IsolationReview on an earlier version of this branch, in the review attempt abandoned when the code changed.

<!-- fr:journal kind=finding scope=debug id=earlier-9 created=2026-12-25T00:25:21+00:00 state=open review_scope=in -->
### earlier-9 · finding [open] (reviewer: in scope) · a conflict the branch resolved in its own merge read as an undone landing

Raised as d-r9 by IsolationRecheck on an earlier version of this branch, in the review attempt abandoned when the code changed.

<!-- fr:journal kind=finding scope=debug id=earlier-10 created=2026-12-25T00:25:21+00:00 state=open review_scope=in -->
### earlier-10 · finding [open] (reviewer: in scope) · base lines merged between two own commits counted as the branch's

Raised as d-r10 by IsolationRecheck on an earlier version of this branch, in the review attempt abandoned when the code changed.

<!-- fr:journal kind=finding scope=debug id=earlier-11 created=2026-12-25T00:25:21+00:00 state=open review_scope=in -->
### earlier-11 · finding [open] (reviewer: in scope) · an earlier landed removal-only change beside a base edit read missing

Raised as d-r11 by IsolationRecheck on an earlier version of this branch, in the review attempt abandoned when the code changed.

<!-- fr:journal kind=finding scope=debug id=earlier-12 created=2026-12-25T00:25:21+00:00 state=open review_scope=in -->
### earlier-12 · finding [open] (reviewer: in scope) · a revert of the earlier landing in a file both rounds edited still read landed

Raised as d-r12 by IsolationRecheck on an earlier version of this branch, in the review attempt abandoned when the code changed.

<!-- fr:journal kind=finding scope=debug id=earlier-13 created=2026-12-25T00:25:21+00:00 state=open review_scope=in -->
### earlier-13 · finding [open] (reviewer: in scope) · _reverted never checks that the base still holds the landed lines (reworked reland, two-commit put-back, unrelated deletion of an identical line)

Raised as d-r13 by IsolationFinalCheck on an earlier version of this branch, in the review attempt abandoned when the code changed.

<!-- fr:journal kind=finding scope=debug id=earlier-14 created=2026-12-25T00:25:21+00:00 state=open review_scope=in -->
### earlier-14 · finding [open] (reviewer: in scope) · a landing's net change includes paths the branch never touched, so a sibling's reverted work is blamed on the branch

Raised as d-r14 by IsolationFinalCheck on an earlier version of this branch, in the review attempt abandoned when the code changed.

<!-- fr:journal kind=finding scope=debug id=earlier-15 created=2026-12-25T00:25:21+00:00 state=open review_scope=in -->
### earlier-15 · finding [open] (reviewer: in scope) · deleting a larger block that contains an earlier-landed modified line counts as a revert

Raised as d-r15 by IsolationFinalCheck on an earlier version of this branch, in the review attempt abandoned when the code changed.

<!-- fr:journal kind=finding scope=debug id=earlier-16 created=2026-12-25T00:25:21+00:00 state=open review_scope=in -->
### earlier-16 · finding [open] (reviewer: in scope) · a root commit made on the branch makes the check raise where main gave a verdict

Raised as d-r16 by IsolationFinalCheck on an earlier version of this branch, in the review attempt abandoned when the code changed.

<!-- fr:journal kind=finding scope=debug id=earlier-17 created=2026-12-25T00:25:21+00:00 state=open review_scope=in -->
### earlier-17 · finding [open] (reviewer: in scope) · after a multi-commit rebase and a fast-forward landing, a revert of an earlier commit is missed

Raised as d-r17 by IsolationFinalCheck on an earlier version of this branch, in the review attempt abandoned when the code changed.

<!-- fr:journal kind=review scope=debug id=review-final created=2026-12-25T00:25:21+00:00 -->
### review-final · review · Independent review of the final code: no findings

IsolationDeliveryReview read the whole diff and ran 450 targeted tests; it raised nothing. Three earlier reviews (IsolationReview, IsolationRecheck, IsolationFinalCheck) raised d-r1 to d-r17 on earlier versions, recorded here as earlier-1 to earlier-17.

<!-- fr:journal kind=finding scope=debug id=earlier-1-resolved created=2026-12-25T00:25:21+00:00 state=fixed resolves=earlier-1 -->
### earlier-1-resolved · finding [fixed] · resolves earlier-1: earlier-landed paths skipped the headRefOid guard, so an unlanded post-squash commit read as landed and gc reaped the workspace

The #1818 code that caused it is removed from this branch (drop-1818); landing.py differs from main only by the #2022 change.

<!-- fr:journal kind=finding scope=debug id=earlier-2-resolved created=2026-12-25T00:25:21+00:00 state=fixed resolves=earlier-2 -->
### earlier-2-resolved · finding [fixed] · resolves earlier-2: a workspace that landed and then merged main or made an empty commit was reaped

The #1818 code that caused it is removed; test_gc_keeps_a_workspace_that_took_main_in_after_landing stays as a guard.

<!-- fr:journal kind=finding scope=debug id=earlier-3-resolved created=2026-12-25T00:25:21+00:00 state=fixed resolves=earlier-3 -->
### earlier-3-resolved · finding [fixed] · resolves earlier-3: the earlier landing was judged by the final tip, so reverting another PR to the same file read as this branch's work missing

The #1818 code that caused it is removed from this branch (drop-1818); landing.py differs from main only by the #2022 change.

<!-- fr:journal kind=finding scope=debug id=earlier-4-resolved created=2026-12-25T00:25:21+00:00 state=fixed resolves=earlier-4 -->
### earlier-4-resolved · finding [fixed] · resolves earlier-4: after a fast-forward landing of a base merge, the base's own commits counted as the branch's

The #1818 code that caused it is removed from this branch (drop-1818); landing.py differs from main only by the #2022 change.

<!-- fr:journal kind=finding scope=debug id=earlier-5-resolved created=2026-12-25T00:25:21+00:00 state=fixed resolves=earlier-5 -->
### earlier-5-resolved · finding [fixed] · resolves earlier-5: an earlier-landed deletion whose file is later re-created read missing

The #1818 code that caused it is removed from this branch (drop-1818); landing.py differs from main only by the #2022 change.

<!-- fr:journal kind=finding scope=debug id=earlier-6-resolved created=2026-12-25T00:25:21+00:00 state=fixed resolves=earlier-6 -->
### earlier-6-resolved · finding [fixed] · resolves earlier-6: up after an out-of-band worktree removal carried the old created_at, so gc still reaped the reopened workspace

carried_state(new_worktree=) gives a recreated worktree its own created_at; test_gc_keeps_a_workspace_reopened_after_its_worktree_was_removed_outside_fr.

<!-- fr:journal kind=finding scope=debug id=earlier-7-resolved created=2026-12-25T00:25:21+00:00 state=fixed resolves=earlier-7 -->
### earlier-7-resolved · finding [fixed] · resolves earlier-7: a recorded start commit missing from the repo raised instead of keeping the old verdict

The #1818 code that caused it is removed from this branch (drop-1818); landing.py differs from main only by the #2022 change.

<!-- fr:journal kind=finding scope=debug id=earlier-8-resolved created=2026-12-25T00:25:21+00:00 state=fixed resolves=earlier-8 -->
### earlier-8-resolved · finding [fixed] · resolves earlier-8: any OSError opening the agent sweep lock was reported as another sweep running

Only BlockingIOError is sweep-running; test_a_lock_that_cannot_be_opened_is_a_failure_not_another_sweep.

<!-- fr:journal kind=finding scope=debug id=earlier-9-resolved created=2026-12-25T00:25:21+00:00 state=fixed resolves=earlier-9 -->
### earlier-9-resolved · finding [fixed] · resolves earlier-9: a conflict the branch resolved in its own merge read as an undone landing

The #1818 code that caused it is removed from this branch (drop-1818); landing.py differs from main only by the #2022 change.

<!-- fr:journal kind=finding scope=debug id=earlier-10-resolved created=2026-12-25T00:25:21+00:00 state=fixed resolves=earlier-10 -->
### earlier-10-resolved · finding [fixed] · resolves earlier-10: base lines merged between two own commits counted as the branch's

The #1818 code that caused it is removed from this branch (drop-1818); landing.py differs from main only by the #2022 change.

<!-- fr:journal kind=finding scope=debug id=earlier-11-resolved created=2026-12-25T00:25:21+00:00 state=fixed resolves=earlier-11 -->
### earlier-11-resolved · finding [fixed] · resolves earlier-11: an earlier landed removal-only change beside a base edit read missing

The #1818 code that caused it is removed from this branch (drop-1818); landing.py differs from main only by the #2022 change.

<!-- fr:journal kind=finding scope=debug id=earlier-12-resolved created=2026-12-25T00:25:21+00:00 state=open resolves=earlier-12 tracked_by=derio-net/super-fr#1818 -->
### earlier-12-resolved · finding [deferred → derio-net/super-fr#1818] · resolves earlier-12: a revert of the earlier landing in a file both rounds edited still read landed

This is #1818's own gap, unchanged from main; the issue stays open by the operator's decision (drop-1818).

<!-- fr:journal kind=finding scope=debug id=earlier-13-resolved created=2026-12-25T00:25:21+00:00 state=fixed resolves=earlier-13 -->
### earlier-13-resolved · finding [fixed] · resolves earlier-13: _reverted never checks that the base still holds the landed lines (reworked reland, two-commit put-back, unrelated deletion of an identical line)

The #1818 code that caused it is removed from this branch (drop-1818); landing.py differs from main only by the #2022 change.

<!-- fr:journal kind=finding scope=debug id=earlier-14-resolved created=2026-12-25T00:25:21+00:00 state=fixed resolves=earlier-14 -->
### earlier-14-resolved · finding [fixed] · resolves earlier-14: a landing's net change includes paths the branch never touched, so a sibling's reverted work is blamed on the branch

The #1818 code that caused it is removed from this branch (drop-1818); landing.py differs from main only by the #2022 change.

<!-- fr:journal kind=finding scope=debug id=earlier-15-resolved created=2026-12-25T00:25:21+00:00 state=fixed resolves=earlier-15 -->
### earlier-15-resolved · finding [fixed] · resolves earlier-15: deleting a larger block that contains an earlier-landed modified line counts as a revert

The #1818 code that caused it is removed from this branch (drop-1818); landing.py differs from main only by the #2022 change.

<!-- fr:journal kind=finding scope=debug id=earlier-16-resolved created=2026-12-25T00:25:21+00:00 state=fixed resolves=earlier-16 -->
### earlier-16-resolved · finding [fixed] · resolves earlier-16: a root commit made on the branch makes the check raise where main gave a verdict

The #1818 code that caused it is removed from this branch (drop-1818); landing.py differs from main only by the #2022 change.

<!-- fr:journal kind=finding scope=debug id=earlier-17-resolved created=2026-12-25T00:25:21+00:00 state=open resolves=earlier-17 tracked_by=derio-net/super-fr#1818 -->
### earlier-17-resolved · finding [deferred → derio-net/super-fr#1818] · resolves earlier-17: after a multi-commit rebase and a fast-forward landing, a revert of an earlier commit is missed

This is #1818's own gap, unchanged from main; the issue stays open by the operator's decision (drop-1818).

<!-- fr:journal kind=finding scope=debug id=fix-1818-resolved created=2026-12-25T00:25:21+00:00 state=open resolves=fix-1818 tracked_by=derio-net/super-fr#1818 -->
### fix-1818-resolved · finding [deferred → derio-net/super-fr#1818] · resolves fix-1818: work that landed before the fork is judged too

The fix was removed again: see drop-1818.

<!-- fr:journal kind=decision scope=debug id=drop-1818-filed created=2026-12-25T00:41:26+00:00 narrows=derio-net/super-fr#1818 remainder_tracked_by=https://github.com/derio-net/super-fr/issues/2235 -->
### drop-1818-filed · decision [filed → https://github.com/derio-net/super-fr/issues/2235] · files drop-1818: Take #1818 out of this PR and leave the issue open

Filed the rest of `drop-1818` at deliver as https://github.com/derio-net/super-fr/issues/2235.

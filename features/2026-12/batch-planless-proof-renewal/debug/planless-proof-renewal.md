<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-planless-proof-renewal--planless-proof-renewal

<!-- fr:journal kind=repro scope=debug id=repro-2174 created=2026-12-22T19:57:36+00:00 -->
### repro-2174 · repro · A merge after deliver holds a planless fix, and neither remedy runs (v11.1.0)

Reproduced on v11.1.0 (d0dcff48f) with synthetic fixtures. A delivered fr-debugging@2 run whose followup declares none is admitted at its delivered head. After a merge of main, clean or with a hand-resolved conflict, the entry is gate-held with 'a run emitted no plan'. 'fr isolation up --acts-for' refuses the stage 1 workspace chore/ops-<run id>: 'its runs' plan slugs: none'. 'fr run reshape --reopen-debug' refuses: 'only an undelivered three-step debug fix can be reopened'. Nine tests fail for these reasons; the other 83 in the same files pass.

<!-- fr:journal kind=hypothesis scope=debug id=hyp-one-cause created=2026-12-22T19:57:49+00:00 -->
### hyp-one-cause · hypothesis · One cause: delivery proof is pinned to one head and nothing can renew it

The hold itself is right for a hand-resolved merge: no review covers the resolution. What is wrong is that the proof has no way forward. Tested by the nine failing tests.

<!-- fr:journal kind=ruled-out scope=debug id=ruled-out-reapproval created=2026-12-22T19:58:04+00:00 -->
### ruled-out-reapproval · ruled-out · Ruled out: letting approved-fr at the new head stand in for the proof

The approval says the operator wants the merge. It does not say an independent review read the resolution, so using it would accept an unreviewed change as proven.

<!-- fr:journal kind=root-cause scope=debug id=root-cause-2174 created=2026-12-22T19:58:18+00:00 -->
### root-cause-2174 · root-cause · The planless proof is bound to the exact delivered head, and no command can bind it to a later one

triage/cursor.py _planless_debug needs ticket.product_head == pr.head_oid, because delivery is recorded once. Any later commit voids it, a clean merge of main included. Both ways to renew it assume something a delivered planless run does not have: run/reshape.py _transition refuses once deliver is done, and placement/quiet.py run_plan_slugs knows only plan slugs, while ops/gate.py names a planless run's workspace after its run id. The gate stage's own tests used a fake for 'fr isolation up', so the mismatch was not seen.

<!-- fr:journal kind=finding scope=debug id=fix-2174 created=2026-12-22T20:11:52+00:00 state=fixed -->
### fix-2174 · finding [fixed] · A delivered planless fix keeps or renews its proof at a moved head

A merge of the default branch that git makes alone keeps the proof (`Checkout.clean_succession`). Any other commit, a hand-resolved merge included, holds the PR, and the hold names `fr run reshape <id> --reopen-debug`. That command now also reopens a delivered run while its PR is not merged, keeping its history and no proof. `fr isolation up --acts-for` accepts a planless run's id, so the ops-pre stage can start, and stage 1 refuses a head the review did not read. The conflict brief of a debug batch says to renew the review. Pinned by tests in test_triage_planless_debug, test_solo_reshape, test_solo_debug, test_isolation_acts_for, test_ops_gate_planless and test_queue_handback, written first and failing on v11.1.0.

<!-- fr:journal kind=review scope=debug id=d-review created=2026-12-22T21:00:56+00:00 -->
### d-review · review · Independent review: mergeable after seven passes

Seven independent reviewers read the diff in turn. The last one, at 3b13f3ebd0, raised nothing new. The six before it raised 14 findings (d-r1 to d-r14 in their returns), on attempts this step then re-dispatched because each fix moved the code. They are journaled here as review-note-1 to review-note-14, with the reviewer's own tag. All in-scope ones are fixed with tests; review-note-6 is out of scope. The followup `none` was reviewed and found accurate.

<!-- fr:journal kind=finding scope=debug id=review-note-1 created=2026-12-22T21:00:56+00:00 state=open review_scope=in -->
### review-note-1 · finding [open] (reviewer: in scope) · A head pushed with plain git push stayed held after renewal

Raised by the review, fixed on the branch.

<!-- fr:journal kind=finding scope=debug id=review-note-2 created=2026-12-22T21:00:56+00:00 state=open review_scope=in -->
### review-note-2 · finding [open] (reviewer: in scope) · The new stage 1 refusal kept the artifact pin it had just taken

Raised by the review, fixed on the branch.

<!-- fr:journal kind=finding scope=debug id=review-note-3 created=2026-12-22T21:00:56+00:00 state=open review_scope=in -->
### review-note-3 · finding [open] (reviewer: in scope) · Under repo placement a merged fix could be reopened

Raised by the review, fixed on the branch.

<!-- fr:journal kind=finding scope=debug id=review-note-4 created=2026-12-22T21:00:56+00:00 state=open review_scope=in -->
### review-note-4 · finding [open] (reviewer: in scope) · The red-CI brief did not mention renewal

Raised by the review, fixed on the branch.

<!-- fr:journal kind=finding scope=debug id=review-note-5 created=2026-12-22T21:00:56+00:00 state=open review_scope=in -->
### review-note-5 · finding [open] (reviewer: in scope) · A stale default branch was reported as an unreviewed change

Raised by the review, fixed on the branch.

<!-- fr:journal kind=finding scope=debug id=review-note-6 created=2026-12-22T21:00:56+00:00 state=open review_scope=out -->
### review-note-6 · finding [open] (reviewer: out of scope) · redo_stage_1 names a command that a planless run refuses

`redo_stage_1` in ops/gate.py prints `fr ops gate --run <id> --yes` without `--gate ops-pre`. A planless run refuses that form. The refusal names the right command. This predates the fix.

<!-- fr:journal kind=finding scope=debug id=review-note-7 created=2026-12-22T21:00:56+00:00 state=open review_scope=in -->
### review-note-7 · finding [open] (reviewer: in scope) · A merge that keeps the branch's side passed stage 1 unreviewed

Raised by the review, fixed on the branch.

<!-- fr:journal kind=finding scope=debug id=review-note-8 created=2026-12-22T21:00:56+00:00 state=open review_scope=in -->
### review-note-8 · finding [open] (reviewer: in scope) · The driver, the merge command and the board still named fr ops gate

Raised by the review, fixed on the branch.

<!-- fr:journal kind=finding scope=debug id=review-note-9 created=2026-12-22T21:00:56+00:00 state=open review_scope=in -->
### review-note-9 · finding [open] (reviewer: in scope) · --reopen-debug crashed on a forge that lists no PRs by head

Raised by the review, fixed on the branch.

<!-- fr:journal kind=finding scope=debug id=review-note-10 created=2026-12-22T21:00:56+00:00 state=open review_scope=in -->
### review-note-10 · finding [open] (reviewer: in scope) · The page asked for an approval and dropped the reopening remedy

Raised by the review, fixed on the branch.

<!-- fr:journal kind=finding scope=debug id=review-note-11 created=2026-12-22T21:00:56+00:00 state=open review_scope=in -->
### review-note-11 · finding [open] (reviewer: in scope) · The card's next action still named the DevOps stage

Raised by the review, fixed on the branch.

<!-- fr:journal kind=finding scope=debug id=review-note-12 created=2026-12-22T21:00:56+00:00 state=open review_scope=in -->
### review-note-12 · finding [open] (reviewer: in scope) · Under repo, stage 1 refused a clean merge after fr's record commits

Raised by the review, fixed on the branch.

<!-- fr:journal kind=finding scope=debug id=review-note-13 created=2026-12-22T21:00:56+00:00 state=open review_scope=in -->
### review-note-13 · finding [open] (reviewer: in scope) · A held queue brought the approval row back

Raised by the review, fixed on the branch.

<!-- fr:journal kind=finding scope=debug id=review-note-14 created=2026-12-22T21:00:56+00:00 state=open review_scope=in -->
### review-note-14 · finding [open] (reviewer: in scope) · A merge between review and delivery was not checked against the review

Raised by the review, fixed on the branch.

<!-- fr:journal kind=finding scope=debug id=review-note-1-resolved created=2026-12-22T21:00:56+00:00 state=fixed resolves=review-note-1 -->
### review-note-1-resolved · finding [fixed] · resolves review-note-1: A head pushed with plain git push stayed held after renewal

A schema-2 delivery names its own head, so it no longer needs that head in the feature's `heads`. Test: the merge helper pushes with plain git.

<!-- fr:journal kind=finding scope=debug id=review-note-2-resolved created=2026-12-22T21:00:56+00:00 state=fixed resolves=review-note-2 -->
### review-note-2-resolved · finding [fixed] · resolves review-note-2: The new stage 1 refusal kept the artifact pin it had just taken

The review check runs inside the block that drops a pin this run took. Test in test_ops_gate_planless.

<!-- fr:journal kind=finding scope=debug id=review-note-3-resolved created=2026-12-22T21:00:56+00:00 state=fixed resolves=review-note-3 -->
### review-note-3-resolved · finding [fixed] · resolves review-note-3: Under repo placement a merged fix could be reopened

`_require_unmerged` asks the forge under `repo`; a merged or unknown fix is refused. Test in test_solo_reshape.

<!-- fr:journal kind=finding scope=debug id=review-note-4-resolved created=2026-12-22T21:00:56+00:00 state=fixed resolves=review-note-4 -->
### review-note-4-resolved · finding [fixed] · resolves review-note-4: The red-CI brief did not mention renewal

`red_brief` carries the renewal line for a debug batch. Test in test_queue_handback.

<!-- fr:journal kind=finding scope=debug id=review-note-5-resolved created=2026-12-22T21:00:56+00:00 state=fixed resolves=review-note-5 -->
### review-note-5-resolved · finding [fixed] · resolves review-note-5: A stale default branch was reported as an unreviewed change

The default branch is refreshed before a moved head is judged, and `PLANLESS_UNREAD` words a read that failed. Test in test_triage_planless_debug.

<!-- fr:journal kind=finding scope=debug id=review-note-6-resolved created=2026-12-22T21:00:56+00:00 state=open resolves=review-note-6 out_of_scope=true -->
### review-note-6-resolved · finding [out-of-scope] · resolves review-note-6: redo_stage_1 names a command that a planless run refuses

`redo_stage_1` in ops/gate.py prints `fr ops gate --run <id> --yes` without `--gate ops-pre`. A planless run refuses that form. The refusal names the right command. This predates the fix.

<!-- fr:journal kind=finding scope=debug id=review-note-7-resolved created=2026-12-22T21:00:56+00:00 state=fixed resolves=review-note-7 -->
### review-note-7-resolved · finding [fixed] · resolves review-note-7: A merge that keeps the branch's side passed stage 1 unreviewed

The code tree is compared only up to the first merge; after it only a clean succession counts. Test in test_ops_gate_planless.

<!-- fr:journal kind=finding scope=debug id=review-note-8-resolved created=2026-12-22T21:00:56+00:00 state=fixed resolves=review-note-8 -->
### review-note-8-resolved · finding [fixed] · resolves review-note-8: The driver, the merge command and the board still named fr ops gate

The held action, `merge_refusal` and the lane print the hold's own reason. Tests in test_triage_readiness_queue and test_triage_planless_debug.

<!-- fr:journal kind=finding scope=debug id=review-note-9-resolved created=2026-12-22T21:00:56+00:00 state=fixed resolves=review-note-9 -->
### review-note-9-resolved · finding [fixed] · resolves review-note-9: --reopen-debug crashed on a forge that lists no PRs by head

`UnsupportedForgeOperation` is a refusal that says it cannot tell. Test in test_solo_reshape.

<!-- fr:journal kind=finding scope=debug id=review-note-10-resolved created=2026-12-22T21:00:56+00:00 state=fixed resolves=review-note-10 -->
### review-note-10-resolved · finding [fixed] · resolves review-note-10: The page asked for an approval and dropped the reopening remedy

The hold is in the developer lane and no approval is asked for that head. Test in test_triage_board_lanes.

<!-- fr:journal kind=finding scope=debug id=review-note-11-resolved created=2026-12-22T21:00:56+00:00 state=fixed resolves=review-note-11 -->
### review-note-11-resolved · finding [fixed] · resolves review-note-11: The card's next action still named the DevOps stage

The next action is the hold's own reason. Test in test_triage_board_lanes.

<!-- fr:journal kind=finding scope=debug id=review-note-12-resolved created=2026-12-22T21:00:56+00:00 state=fixed resolves=review-note-12 -->
### review-note-12-resolved · finding [fixed] · resolves review-note-12: Under repo, stage 1 refused a clean merge after fr's record commits

The clean succession is judged from the last commit before the first merge. Test in test_ops_gate_planless.

<!-- fr:journal kind=finding scope=debug id=review-note-13-resolved created=2026-12-22T21:00:56+00:00 state=fixed resolves=review-note-13 -->
### review-note-13-resolved · finding [fixed] · resolves review-note-13: A held queue brought the approval row back

The hold is read from the PR's cursor, not from the verdict's reason. Test in test_triage_board_lanes.

<!-- fr:journal kind=finding scope=debug id=review-note-14-resolved created=2026-12-22T21:00:56+00:00 state=fixed resolves=review-note-14 -->
### review-note-14-resolved · finding [fixed] · resolves review-note-14: A merge between review and delivery was not checked against the review

The cursor judges each head from the one before it, starting at the reviewed head. Test in test_triage_planless_debug.

<!-- fr:journal kind=finding scope=debug id=review-note-6-reopen-1 created=2026-12-22T21:28:13+00:00 state=open resolves=review-note-6 -->
### review-note-6-reopen-1 · finding [open] · Reopened: the wrong rerun command is fixed in this change

<!-- fr:journal kind=finding scope=debug id=review-note-6-resolved-2 created=2026-12-22T21:28:13+00:00 state=fixed resolves=review-note-6 -->
### review-note-6-resolved-2 · finding [fixed] · resolves review-note-6: redo_stage_1 names a command that a planless run refuses

Every rerun that the gate prints for a planless run now carries `--gate ops-pre` (`GateTarget.rerun`). Test in test_ops_gate_planless.

<!-- fr:journal kind=review scope=debug id=d-review-2 created=2026-12-22T21:35:24+00:00 -->
### d-review-2 · review · Independent review of the final head: mergeable

An eighth independent reviewer read the whole diff at 7000621adb and called it mergeable. It raised d-r15, which is out of scope: two other places print `fr ops gate` without the unit a planless run needs. The followup `none` was reviewed and found accurate.

<!-- fr:journal kind=finding scope=debug id=d-r15 created=2026-12-22T21:35:24+00:00 state=open review_scope=out -->
### d-r15 · finding [open] (reviewer: out of scope) · The deliver hand-off and the pickup brief print fr ops gate without a unit for a planless run

For a planless run with declared ops, the `deliver` hand-off (`commands/run_cmd.py`) and the `fr pickup` DevOps brief (`run/closeout.py`) print `fr ops gate --run <id>`. The command refuses that for a planless run (exit 2) and names the right one, `--gate ops-pre`. The operator loses one step and nothing is wrongly released. `GateTarget.rerun` in `ops/gate.py` has the right form.

<!-- fr:journal kind=finding scope=debug id=d-r15-resolved created=2026-12-22T21:35:24+00:00 state=open resolves=d-r15 out_of_scope=true -->
### d-r15-resolved · finding [out-of-scope] · resolves d-r15: The deliver hand-off and the pickup brief print fr ops gate without a unit for a planless run

Predates this change, in files it does not touch.

<!-- fr:journal kind=finding scope=debug id=d-r15-resolved-2 created=2026-12-22T21:36:09+00:00 state=open resolves=d-r15 tracked_by=https://github.com/derio-net/super-fr/issues/2195 -->
### d-r15-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2195] · resolves d-r15: The deliver hand-off and the pickup brief print fr ops gate without a unit for a planless run

Filed at deliver as https://github.com/derio-net/super-fr/issues/2195.

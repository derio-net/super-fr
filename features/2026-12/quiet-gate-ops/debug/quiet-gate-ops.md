<!-- fr:journal-schema=5 -->
# Journal: 2026-12-13-quiet-gate-ops

<!-- fr:journal kind=repro scope=debug id=repro created=2026-12-12T23:47:53+00:00 -->
### repro · repro · Four DevOps gate bugs, all still present on main at 7c39161df

1983: apply_ops steps a checkless op with no apply as 'manual', so fr ops apply exits 1 and apply_phase stops with 'exited 1' before it reaches its attest hint. 1987: attest_op refuses every state but UNVERIFIABLE, while status folds an attestation from the PR head, the artifact pin or before a refresh as DONE (attested), which the gate does not count. 2002: 'seq 1 200000 | grep -q 5' and '| head -1' under bash -euo pipefail failed 20 of 20 times, 'grep -c' 0 of 20. 2003: the cut-over's ops branch holds two hand-made commits that drop the product's copies of .fr/ and the plan.

<!-- fr:journal kind=ruled-out scope=debug id=h-2013-solved-it created=2026-12-12T23:48:06+00:00 -->
### h-2013-solved-it · ruled-out · #2013 or #1996 already solved one of the four

2013 commits op records as they are written and rebases a dirty stage 3; 1996 accepts a byte-equal plan copy. Neither touches attest_op, the manual step, the op lints or the product side of refresh_artifact.

<!-- fr:journal kind=root-cause scope=debug id=root-cause created=2026-12-12T23:48:19+00:00 -->
### root-cause · root-cause · Four separate causes

1983: the gate sends every open op through fr ops apply, an op with nothing to run included. 1987: attest_op has no re-record path; prove_op got one in #1988 (d-r2). 2002: probes run under pipefail and nothing reads the shape of a pipe; and the only check for the configuration setup is a one-line ruleset read in the op itself, because setup-config-app.sh has no read-only answer. 2003: after the move _refresh returns through refresh_artifact, which by design never moves the product ops branch, and stage 3's reset ran before the move.

<!-- fr:journal kind=finding scope=debug id=f-1983 created=2026-12-13T00:06:29+00:00 state=fixed -->
### f-1983 · finding [fixed] · The gate names what closes each open op (#1983)

apply_phase leaves an op with nothing to run (fr.ops.apply.by_hand) to the operator, skips only the ops that need it, and stops with the exact attest or prove command per op. Tests: test_ops_gate_review.py, the three after 'gh#1983'.

<!-- fr:journal kind=finding scope=debug id=f-1987 created=2026-12-13T00:06:40+00:00 state=fixed -->
### f-1987 · finding [fixed] · fr ops attest records again over its own closure (#1987)

attest_op takes the same confirmed re-record path as prove_op (_again). An op that has a check, or is closed another way, is still refused. Test: test_an_attested_op_can_be_attested_again_after_a_confirmation.

<!-- fr:journal kind=finding scope=debug id=f-2002 created=2026-12-13T00:06:52+00:00 state=fixed -->
### f-2002 · finding [fixed] · A check that breaks its own pipe is named, and the setup script answers for itself (#2002)

fr.ops.lint.early_reader and a self-review warning; scripts/setup-config-app.sh --check covers the ruleset, environment, secret and variable. Measured on BSD and GNU grep: -q, -m and head fail the pipe, 'grep x >/dev/null' and 'sed -n 1p' do not. Run live against derio-net/super-fr: set up, exit 0.

<!-- fr:journal kind=finding scope=debug id=f-2003 created=2026-12-13T00:07:03+00:00 state=fixed -->
### f-2003 · finding [fixed] · A workspace cut before the removal is reset to the default branch (#2003)

refresh_artifact is preceded by _leave_removed_artifacts: plan tracked at HEAD and gone from origin/<default> means reset, keeping uncommitted edits and refusing over an op's own product commits. Tests on a real git workspace: test_ops_refresh_quiet.py, after 'gh#2003'.

<!-- fr:journal kind=review scope=debug id=review-1 created=2026-12-13T00:43:58+00:00 -->
### review-1 · review · Independent adversarial review, three passes: 20 findings, all fixed

One reviewer. First pass over the fix raised d-r1 to d-r14; the second, over their fixes, d-r15 to d-r20; the third, over the last delta, none. Each verdict was reached by re-running the original probe.

<!-- fr:journal kind=finding scope=debug id=d-r1 created=2026-12-13T00:43:58+00:00 state=open review_scope=in -->
### d-r1 · finding [open] (reviewer: in scope) · The stage finished with a by-hand op unrecorded after an earlier op made its check pass

The stage finished with a by-hand op unrecorded after an earlier op made its check pass.

<!-- fr:journal kind=finding scope=debug id=d-r2 created=2026-12-13T00:43:58+00:00 state=open review_scope=in -->
### d-r2 · finding [open] (reviewer: in scope) · An attest command was printed for an acting op whose apply was skipped

An attest command was printed for an acting op whose apply was skipped.

<!-- fr:journal kind=finding scope=debug id=d-r3 created=2026-12-13T00:43:58+00:00 state=open review_scope=in -->
### d-r3 · finding [open] (reviewer: in scope) · setup-config-app.sh --check passed while the app's workflow pull request was unmerged

setup-config-app.sh --check passed while the app's workflow pull request was unmerged.

<!-- fr:journal kind=finding scope=debug id=d-r4 created=2026-12-13T00:43:58+00:00 state=open review_scope=in -->
### d-r4 · finding [open] (reviewer: in scope) · The workspace reset dropped commits to fr-owned paths that stay in the product

The workspace reset dropped commits to fr-owned paths that stay in the product.

<!-- fr:journal kind=finding scope=debug id=d-r5 created=2026-12-13T00:43:58+00:00 state=open review_scope=in -->
### d-r5 · finding [open] (reviewer: in scope) · The workspace reset wrote over a git-ignored file

The workspace reset wrote over a git-ignored file.

<!-- fr:journal kind=finding scope=debug id=d-r6 created=2026-12-13T00:43:58+00:00 state=open review_scope=in -->
### d-r6 · finding [open] (reviewer: in scope) · --check passed a ruleset whose bypass list the credential cannot see

--check passed a ruleset whose bypass list the credential cannot see.

<!-- fr:journal kind=finding scope=debug id=d-r7 created=2026-12-13T00:43:58+00:00 state=open review_scope=in -->
### d-r7 · finding [open] (reviewer: in scope) · attest and prove commands were printed for an ESCALATE or CANNOT-VERIFY op, which refuses them

attest and prove commands were printed for an ESCALATE or CANNOT-VERIFY op, which refuses them.

<!-- fr:journal kind=finding scope=debug id=d-r8 created=2026-12-13T00:43:58+00:00 state=open review_scope=in -->
### d-r8 · finding [open] (reviewer: in scope) · Stage 8 and the tester walk did not handle a workspace from before the removal

Stage 8 and the tester walk did not handle a workspace from before the removal.

<!-- fr:journal kind=finding scope=debug id=d-r9 created=2026-12-13T00:43:58+00:00 state=open review_scope=in -->
### d-r9 · finding [open] (reviewer: in scope) · A pushed ops branch could not be pushed after the reset

A pushed ops branch could not be pushed after the reset.

<!-- fr:journal kind=finding scope=debug id=d-r10 created=2026-12-13T00:43:58+00:00 state=open review_scope=in -->
### d-r10 · finding [open] (reviewer: in scope) · On a failed read the last line of --check was a heading or nothing

On a failed read the last line of --check was a heading or nothing.

<!-- fr:journal kind=finding scope=debug id=d-r11 created=2026-12-13T00:43:58+00:00 state=open review_scope=in -->
### d-r11 · finding [open] (reviewer: in scope) · --check accepted any variable value and a leaked copy of the key

--check accepted any variable value and a leaked copy of the key.

<!-- fr:journal kind=finding scope=debug id=d-r12 created=2026-12-13T00:43:58+00:00 state=open review_scope=in -->
### d-r12 · finding [open] (reviewer: in scope) · Plan text was printed raw among the gate's closing instructions

Plan text was printed raw among the gate's closing instructions.

<!-- fr:journal kind=finding scope=debug id=d-r13 created=2026-12-13T00:43:58+00:00 state=open review_scope=in -->
### d-r13 · finding [open] (reviewer: in scope) · early_reader missed common early readers and flagged correct commands

early_reader missed common early readers and flagged correct commands.

<!-- fr:journal kind=finding scope=debug id=d-r14 created=2026-12-13T00:43:58+00:00 state=open review_scope=in -->
### d-r14 · finding [open] (reviewer: in scope) · The tests used a static status and only clean or missing setups

The tests used a static status and only clean or missing setups.

<!-- fr:journal kind=finding scope=debug id=d-r15 created=2026-12-13T00:43:58+00:00 state=open review_scope=in -->
### d-r15 · finding [open] (reviewer: in scope) · A passing op that needs an open by-hand op ended the stage with a bare exited 2

A passing op that needs an open by-hand op ended the stage with a bare exited 2.

<!-- fr:journal kind=finding scope=debug id=d-r16 created=2026-12-13T00:43:58+00:00 state=open review_scope=in -->
### d-r16 · finding [open] (reviewer: in scope) · The workspace move dropped what an open code PR carries

The workspace move dropped what an open code PR carries.

<!-- fr:journal kind=finding scope=debug id=d-r17 created=2026-12-13T00:43:58+00:00 state=open review_scope=in -->
### d-r17 · finding [open] (reviewer: in scope) · An ignored file was lost where the default branch has a folder of that name

An ignored file was lost where the default branch has a folder of that name.

<!-- fr:journal kind=finding scope=debug id=d-r18 created=2026-12-13T00:43:58+00:00 state=open review_scope=in -->
### d-r18 · finding [open] (reviewer: in scope) · --check passed when it could not read the org secrets

--check passed when it could not read the org secrets.

<!-- fr:journal kind=finding scope=debug id=d-r19 created=2026-12-13T00:43:58+00:00 state=open review_scope=in -->
### d-r19 · finding [open] (reviewer: in scope) · --check accepted an outdated workflow on the default branch

--check accepted an outdated workflow on the default branch.

<!-- fr:journal kind=finding scope=debug id=d-r20 created=2026-12-13T00:43:58+00:00 state=open review_scope=in -->
### d-r20 · finding [open] (reviewer: in scope) · A by-hand op that reads ESCALATE no longer stopped the stage at once

A by-hand op that reads ESCALATE no longer stopped the stage at once.

<!-- fr:journal kind=finding scope=debug id=d-r1-resolved created=2026-12-13T00:43:58+00:00 state=fixed resolves=d-r1 -->
### d-r1-resolved · finding [fixed] · resolves d-r1: The stage finished with a by-hand op unrecorded after an earlier op made its check pass

Every op goes through fr ops apply again, and one closed later is recorded at the end. Test: test_an_op_a_later_apply_closed_is_recorded.

<!-- fr:journal kind=finding scope=debug id=d-r2-resolved created=2026-12-13T00:43:58+00:00 state=fixed resolves=d-r2 -->
### d-r2-resolved · finding [fixed] · resolves d-r2: An attest command was printed for an acting op whose apply was skipped

An op that did not run says so and names what it needs. Test: test_an_op_that_did_not_run_is_never_offered_a_closing_command.

<!-- fr:journal kind=finding scope=debug id=d-r3-resolved created=2026-12-13T00:43:58+00:00 state=fixed resolves=d-r3 -->
### d-r3-resolved · finding [fixed] · resolves d-r3: setup-config-app.sh --check passed while the app's workflow pull request was unmerged

Any part of the app's setup makes every other part required. Test: test_check_fails_while_the_apps_setup_is_half_done.

<!-- fr:journal kind=finding scope=debug id=d-r4-resolved created=2026-12-13T00:43:58+00:00 state=fixed resolves=d-r4 -->
### d-r4-resolved · finding [fixed] · resolves d-r4: The workspace reset dropped commits to fr-owned paths that stay in the product

Such a path counts as the branch's own change and refuses. Test: test_an_ops_own_product_commit_is_never_dropped.

<!-- fr:journal kind=finding scope=debug id=d-r5-resolved created=2026-12-13T00:43:58+00:00 state=fixed resolves=d-r5 -->
### d-r5-resolved · finding [fixed] · resolves d-r5: The workspace reset wrote over a git-ignored file

take_files_of refuses when a newly tracked path is on disk. Test: test_an_ignored_file_the_default_branch_now_tracks_is_not_overwritten.

<!-- fr:journal kind=finding scope=debug id=d-r6-resolved created=2026-12-13T00:43:58+00:00 state=fixed resolves=d-r6 -->
### d-r6-resolved · finding [fixed] · resolves d-r6: --check passed a ruleset whose bypass list the credential cannot see

It ends with could not check, exit 1. Test: test_check_never_passes_a_ruleset_whose_bypass_list_it_cannot_see.

<!-- fr:journal kind=finding scope=debug id=d-r7-resolved created=2026-12-13T00:43:58+00:00 state=fixed resolves=d-r7 -->
### d-r7-resolved · finding [fixed] · resolves d-r7: attest and prove commands were printed for an ESCALATE or CANNOT-VERIFY op, which refuses them

The state is explained and no record is offered. Test: test_no_record_is_offered_for_an_op_that_refuses_one.

<!-- fr:journal kind=finding scope=debug id=d-r8-resolved created=2026-12-13T00:43:58+00:00 state=fixed resolves=d-r8 -->
### d-r8-resolved · finding [fixed] · resolves d-r8: Stage 8 and the tester walk did not handle a workspace from before the removal

Both call leave_removed_artifacts first. Tests: test_stage_8_takes_a_removal_that_landed_after_stage_7 and one in test_tester_gate.py.

<!-- fr:journal kind=finding scope=debug id=d-r9-resolved created=2026-12-13T00:43:58+00:00 state=fixed resolves=d-r9 -->
### d-r9-resolved · finding [fixed] · resolves d-r9: A pushed ops branch could not be pushed after the reset

The branch moves forward by a merge commit instead of a reset. Asserted in test_the_workspace_moves_to_the_default_branch_once_the_removal_landed.

<!-- fr:journal kind=finding scope=debug id=d-r10-resolved created=2026-12-13T00:43:58+00:00 state=fixed resolves=d-r10 -->
### d-r10-resolved · finding [fixed] · resolves d-r10: On a failed read the last line of --check was a heading or nothing

An EXIT trap prints could not check. Test: test_a_failed_read_says_it_could_not_check.

<!-- fr:journal kind=finding scope=debug id=d-r11-resolved created=2026-12-13T00:43:58+00:00 state=fixed resolves=d-r11 -->
### d-r11-resolved · finding [fixed] · resolves d-r11: --check accepted any variable value and a leaked copy of the key

A leaked copy and a value that is no id fail. The id itself is not compared, because only an org owner can read it; the script header and docs say so.

<!-- fr:journal kind=finding scope=debug id=d-r12-resolved created=2026-12-13T00:43:58+00:00 state=fixed resolves=d-r12 -->
### d-r12-resolved · finding [fixed] · resolves d-r12: Plan text was printed raw among the gate's closing instructions

Plan text is never repeated there, and fr ops apply output loses its control characters.

<!-- fr:journal kind=finding scope=debug id=d-r13-resolved created=2026-12-13T00:43:58+00:00 state=fixed resolves=d-r13 -->
### d-r13-resolved · finding [fixed] · resolves d-r13: early_reader missed common early readers and flagged correct commands

Wrappers, paths, rg, sed q, awk exit, redirects, continuations, case and test patterns are handled, each with a test row. It stays a heuristic warning.

<!-- fr:journal kind=finding scope=debug id=d-r14-resolved created=2026-12-13T00:43:58+00:00 state=fixed resolves=d-r14 -->
### d-r14-resolved · finding [fixed] · resolves d-r14: The tests used a static status and only clean or missing setups

The fake host now answers as the real fr ops apply does, and failed reads, hidden fields and dropped commits have tests.

<!-- fr:journal kind=finding scope=debug id=d-r15-resolved created=2026-12-13T00:43:58+00:00 state=fixed resolves=d-r15 -->
### d-r15-resolved · finding [fixed] · resolves d-r15: A passing op that needs an open by-hand op ended the stage with a bare exited 2

It is left alone until its need closes, in both loops. Test: test_a_passing_op_that_needs_an_open_one_is_left_alone.

<!-- fr:journal kind=finding scope=debug id=d-r16-resolved created=2026-12-13T00:43:58+00:00 state=fixed resolves=d-r16 -->
### d-r16-resolved · finding [fixed] · resolves d-r16: The workspace move dropped what an open code PR carries

Changes are counted against the default branch, not the carried head. Test: test_what_an_open_code_pr_carries_is_never_dropped.

<!-- fr:journal kind=finding scope=debug id=d-r17-resolved created=2026-12-13T00:43:58+00:00 state=fixed resolves=d-r17 -->
### d-r17-resolved · finding [fixed] · resolves d-r17: An ignored file was lost where the default branch has a folder of that name

Parents of new paths are checked too. Test: test_an_ignored_file_where_the_default_branch_has_a_folder_is_kept.

<!-- fr:journal kind=finding scope=debug id=d-r18-resolved created=2026-12-13T00:43:58+00:00 state=fixed resolves=d-r18 -->
### d-r18-resolved · finding [fixed] · resolves d-r18: --check passed when it could not read the org secrets

It lists the org secrets the repo reaches, and an unreadable answer fails. Test: test_check_fails_on_an_org_copy_of_the_key_or_when_it_cannot_tell.

<!-- fr:journal kind=finding scope=debug id=d-r19-resolved created=2026-12-13T00:43:58+00:00 state=fixed resolves=d-r19 -->
### d-r19-resolved · finding [fixed] · resolves d-r19: --check accepted an outdated workflow on the default branch

The content is compared. Test: test_check_fails_on_a_workflow_the_script_would_replace.

<!-- fr:journal kind=finding scope=debug id=d-r20-resolved created=2026-12-13T00:43:58+00:00 state=fixed resolves=d-r20 -->
### d-r20-resolved · finding [fixed] · resolves d-r20: A by-hand op that reads ESCALATE no longer stopped the stage at once

It stops before any other op runs. Test: test_an_escalating_manual_op_stops_the_stage_before_anything_else_runs.

<!-- fr:journal kind=finding scope=debug id=late-staged-file created=2026-12-13T01:07:27+00:00 state=fixed -->
### late-staged-file · finding [fixed] · The workspace move deleted a staged new file where the default branch has a folder of that name

The workspace move deleted a staged new file where the default branch has a folder of that name. The reviewer returned it as d-r21 after the review step had closed, while checking the CI fix to this guard; the reviewer then confirmed the fix. One rule: whatever HEAD does not hold and stands in the way refuses the move. Test: test_a_staged_new_file_where_the_default_branch_has_a_folder_is_kept.

<!-- fr:journal kind=finding scope=debug id=late-tracked-link created=2026-12-13T01:07:39+00:00 state=fixed -->
### late-tracked-link · finding [fixed] · The workspace move refused a tracked link that the default branch made a folder

The workspace move refused a tracked link that the default branch made a folder. The reviewer returned it as d-r22 after the review step had closed, while checking the CI fix to this guard; the reviewer then confirmed the fix. What HEAD holds is never judged, and links are not followed. Test: test_what_a_commit_holds_never_stops_the_move[link].

<!-- fr:journal kind=finding scope=debug id=late-case-rename created=2026-12-13T01:07:51+00:00 state=fixed -->
### late-case-rename · finding [fixed] · The workspace move refused a rename by case alone on a disk that ignores case

The workspace move refused a rename by case alone on a disk that ignores case. The reviewer returned it as d-r23 after the review step had closed, while checking the CI fix to this guard; the reviewer then confirmed the fix. Same rule. Test: test_what_a_commit_holds_never_stops_the_move[rename].

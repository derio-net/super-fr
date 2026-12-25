<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-ops-gate-host--batch-ops-gate-host

<!-- fr:journal kind=repro scope=debug id=repro-all created=2026-12-25T10:39:09+00:00 -->
### repro-all · repro · All six defects reproduce at d4de945588

Throwaway script against the worktree. #2094: a checkout declaring forge gitlab at gitlab.example.invalid, origin group/sub/project: ops_gate_cmd._forge gives RealGhClient, client_for(root) gives RealGlabClient. #2204: with profiles_config raising, ops_profiles answers [] and in_ops_profile False with container evidence. #2211: ops.yaml of 300,000 list items took 3.5 s before the 1,000,000 character refusal. #2225: a file added only in a hand merge commit is gone after Worktree.rebase_onto, which reports success. #1899 and #2195: read in the source (Gate.remote defaults to None and approve_remote returns; run_cmd and closeout print no --gate).

<!-- fr:journal kind=root-cause scope=debug id=rc-2094 created=2026-12-25T10:39:25+00:00 -->
### rc-2094 · root-cause · #2094: the client is chosen from a rebuilt bare URL, not from the checkout

ops_gate_cmd._forge(https://host/repo) calls client_for_url, which has no MR path to read and answers github for a self-hosted GitLab. tester_cmd and ops_cmd._post_merge_forge do the same. The checkout is in hand, and client_for reads its declared forge. After selection, RealGlabClient.pr_view and the other gate reads raise UnsupportedForgeOperation, which is not in FORGE_ERRORS, so the command would still end in a traceback.

<!-- fr:journal kind=root-cause scope=debug id=rc-1899 created=2026-12-25T10:39:41+00:00 -->
### rc-1899 · root-cause · #1899: Gate.remote is optional and None means no question

approve_remote returns when remote is None. batch_closeout.execute is gone on main, so only the Gate half remains. Both commands pass a gate today.

<!-- fr:journal kind=root-cause scope=debug id=rc-2195 created=2026-12-25T10:40:02+00:00 -->
### rc-2195 · root-cause · #2195: two printers build the command by hand

_closeout_handoff_lines (run_cmd) and devops_brief (run/closeout) print fr ops gate --run <id> with no unit; a planless run is served only --gate ops-pre.

<!-- fr:journal kind=root-cause scope=debug id=rc-2204 created=2026-12-25T10:40:19+00:00 -->
### rc-2204 · root-cause · #2204: ops_profiles turns any read error into an empty list

Its callers cannot tell no ops profile from an unread file, so _require_ops_profile and _profile give the wrong remedy.

<!-- fr:journal kind=root-cause scope=debug id=rc-2211 created=2026-12-25T10:40:36+00:00 -->
### rc-2211 · root-cause · #2211: _compose parses the text before load_foreign bounds it

_ops_yaml_data, _step_blocks and _runbook call plain yaml.compose first (or only), so the size and node limits come after the cost.

<!-- fr:journal kind=root-cause scope=debug id=rc-2225 created=2026-12-25T10:40:55+00:00 -->
### rc-2225 · root-cause · #2225: the replay drops merge commits without looking at their own content

rebase_onto runs git rebase --no-rebase-merges: a merge commit's change against its automatic merge is replayed nowhere and nothing reports it.

<!-- fr:journal kind=finding scope=debug id=gitlab-gate-acting created=2026-12-25T10:41:12+00:00 state=open review_scope=out -->
### gitlab-gate-acting · finding [open] (reviewer: out of scope) · GitLab has no settle, checks, labels, comments or post-merge support for fr ops gate and fr pr settle

RealGlabClient declares pr_checks, pr_required_checks, edit_pr_labels, viewer_login, list_issue_comments, comment_pr, edit_issue_comment, label_events, repo_permission, open_pr_for_head and pr_create unsupported. Selecting the right client does not add them. #2094 asks for the whole GitLab delivery lifecycle; proving it needs a live GitLab.

<!-- fr:journal kind=finding scope=debug id=bare-url-callers created=2026-12-25T10:41:33+00:00 state=open review_scope=out -->
### bare-url-callers · finding [open] (reviewer: out of scope) · gate_cmd, release_cmd and dod_cmd also choose the forge from a rebuilt bare URL

fr gate pass, fr gate backfill, fr release status and the planless Definition of Done call client_for_url(https://host/repo) with a checkout in hand, so a self-hosted GitLab reads as GitHub there too. Those files are outside this batch's area.

<!-- fr:journal kind=decision scope=debug id=scope-answers created=2026-12-25T10:48:38+00:00 decided_by=operator -->
### scope-answers · decision · Fix all six causes in one PR; #2094 is client selection, the MR read and an early refusal

The operator answered one form: fix all six in one PR; #2094 covers selection, the merge request read for the preview, and a refusal by name before --yes acts; file gitlab-gate-acting and bare-url-callers as follow-ups; no manual step before the merge or after landing.

<!-- fr:journal kind=finding scope=debug id=gitlab-gate-acting-resolved created=2026-12-25T10:52:20+00:00 state=open resolves=gitlab-gate-acting out_of_scope=true answered_by=operator -->
### gitlab-gate-acting-resolved · finding [out-of-scope] · resolves gitlab-gate-acting: GitLab has no settle, checks, labels, comments or post-merge support for fr ops gate and fr pr settle

The operator chose to file it as a follow-up issue (scope-answers).

<!-- fr:journal kind=finding scope=debug id=bare-url-callers-resolved created=2026-12-25T10:52:35+00:00 state=open resolves=bare-url-callers out_of_scope=true answered_by=operator -->
### bare-url-callers-resolved · finding [out-of-scope] · resolves bare-url-callers: gate_cmd, release_cmd and dod_cmd also choose the forge from a rebuilt bare URL

The operator chose to file it as a follow-up issue (scope-answers).

<!-- fr:journal kind=finding scope=debug id=gitlab-gate-acting-resolved-2 created=2026-12-25T10:53:02+00:00 state=open resolves=gitlab-gate-acting tracked_by=https://github.com/derio-net/super-fr/issues/2242 -->
### gitlab-gate-acting-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2242] · resolves gitlab-gate-acting: GitLab has no settle, checks, labels, comments or post-merge support for fr ops gate and fr pr settle

Filed at deliver as https://github.com/derio-net/super-fr/issues/2242.

<!-- fr:journal kind=finding scope=debug id=bare-url-callers-resolved-2 created=2026-12-25T10:53:02+00:00 state=open resolves=bare-url-callers tracked_by=https://github.com/derio-net/super-fr/issues/2243 -->
### bare-url-callers-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2243] · resolves bare-url-callers: gate_cmd, release_cmd and dod_cmd also choose the forge from a rebuilt bare URL

Filed at deliver as https://github.com/derio-net/super-fr/issues/2243.

<!-- fr:journal kind=decision scope=debug id=six-causes-one-pr created=2026-12-25T11:09:42+00:00 -->
### six-causes-one-pr · decision · Six independent causes, fixed together on the operator's answer

The batch assumed one cause; the investigation found six (rc-2094, rc-1899, rc-2195, rc-2204, rc-2211, rc-2225). The operator chose to fix all six in one PR (scope-answers).

<!-- fr:journal kind=finding scope=debug id=fix-2094 created=2026-12-25T11:09:42+00:00 state=fixed review_scope=in -->
### fix-2094 · finding [fixed] (reviewer: in scope) · fr ops gate, fr tester gate and the post-merge ops check use the checkout's forge

hostclient.client_for_repo chooses the client from the checkout and keeps a GitHub Enterprise host. RealGlabClient.pr_view reads one merge request with its exact head. --yes refuses before the first stage, naming the operations the adapter lacks, taken from the gate's own protocol. Writes that relied on pr_view failing on GitLab now ask for edit_pr_labels first. Tests: test_ops_gate_host.py, test_real_glabclient.py.

<!-- fr:journal kind=finding scope=debug id=fix-1899 created=2026-12-25T11:09:42+00:00 state=fixed review_scope=in -->
### fix-1899 · finding [fixed] (reviewer: in scope) · Gate.remote is required

A caller that passes no remote-write gate is a TypeError. Test: test_a_gate_cannot_be_built_without_its_remote_write_gate.

<!-- fr:journal kind=finding scope=debug id=fix-2195 created=2026-12-25T11:09:42+00:00 state=fixed review_scope=in -->
### fix-2195 · finding [fixed] (reviewer: in scope) · The hand-off and the brief print a command the run is served

run/closeout.ops_commands is the one place the commands are written; fr gate pass's refusal uses it too. A planless run with only post-merge ops is handed fr pickup, whose brief names its post-merge commands. Tests: test_ops_gate_host.py.

<!-- fr:journal kind=finding scope=debug id=fix-2204 created=2026-12-25T11:09:42+00:00 state=fixed review_scope=in -->
### fix-2204 · finding [fixed] (reviewer: in scope) · A failed profile read is named

ops_profiles raises ProfilesUnreadError; apply, attest, prove, seal and the gate refuse with it, status warns with it. Tests: test_ops_gate_host.py.

<!-- fr:journal kind=finding scope=debug id=fix-2211 created=2026-12-25T11:09:42+00:00 state=fixed review_scope=in -->
### fix-2211 · finding [fixed] (reviewer: in scope) · Every op carrier is bounded before it is parsed

yamlio.compose_foreign applies load_foreign's limits to the node tree; ops.yaml, phase files and the runbook use it. Tests: test_ops_load.py.

<!-- fr:journal kind=finding scope=debug id=fix-2225 created=2026-12-25T11:09:42+00:00 state=fixed review_scope=in -->
### fix-2225 · finding [fixed] (reviewer: in scope) · Stage 3 refuses a merge commit with a change of its own

rebase_onto compares each merge commit in the replay range with git's own merge (git show --remerge-diff) and refuses before the rebase, naming the commit, the files and the remedy. Tests: test_ops_gate_records.py.

<!-- fr:journal kind=review scope=debug id=review-ops-gate-host created=2026-12-25T12:10:16+00:00 -->
### review-ops-gate-host · review · The final head has no finding; 23 earlier ones: 21 fixed, 2 out of scope

OpsGateHeadReviewer read the whole fix at 6cd1248051 and the follow-up declaration (none) and raised nothing. Six earlier reviewers raised 23 findings. Each fix changed the code, so fr reissued the step; the findings are recorded here as earlier-<k>, with the reviewer's tag.

The six fixes held in every round. Most later findings were about two pieces of printed advice: the recovery recipe of the hand-merge refusal, and the commands for a fix with no plan. After three versions of each, the operator was asked. He chose to chain the recipe and to replace the command list with one shared sentence.

<!-- fr:journal kind=finding scope=debug id=earlier-1 created=2026-12-25T12:10:16+00:00 state=open review_scope=in -->
### earlier-1 · finding [open] (reviewer: in scope) · fr gate pass --walks owed pushes a ledger record on GitLab before the unsupported label write is refused

Raised as d-r1 by OpsGateHostReviewer on an earlier version of this branch.

<!-- fr:journal kind=finding scope=debug id=earlier-2 created=2026-12-25T12:10:16+00:00 state=open review_scope=in -->
### earlier-2 · finding [open] (reviewer: in scope) · The hand-merge refusal's recipe fails or loses the change for files from main, -s ours, conflicts and octopus merges

Raised as d-r2 by OpsGateHostReviewer on an earlier version of this branch.

<!-- fr:journal kind=finding scope=debug id=earlier-3 created=2026-12-25T12:10:16+00:00 state=open review_scope=in -->
### earlier-3 · finding [open] (reviewer: in scope) · Planless ops-post passes are printed in alphabetical order, which fr gate pass can refuse

Raised as d-r3 by OpsGateHostReviewer on an earlier version of this branch.

<!-- fr:journal kind=finding scope=debug id=earlier-4 created=2026-12-25T12:10:16+00:00 state=open review_scope=in -->
### earlier-4 · finding [open] (reviewer: in scope) · The planless brief passes gates from the base clone, where the ops evidence is missing under repo

Raised as d-r4 by OpsGateHostReviewer on an earlier version of this branch.

<!-- fr:journal kind=finding scope=debug id=earlier-5 created=2026-12-25T12:10:16+00:00 state=open review_scope=in -->
### earlier-5 · finding [open] (reviewer: in scope) · The --yes refusal promises a preview that Gitea does not have

Raised as d-r5 by OpsGateHostReviewer on an earlier version of this branch.

<!-- fr:journal kind=finding scope=debug id=earlier-6 created=2026-12-25T12:10:16+00:00 state=open review_scope=in -->
### earlier-6 · finding [open] (reviewer: in scope) · The tester preview does not work on GitLab for a planless run

Raised as d-r6 by OpsGateHostReviewer on an earlier version of this branch.

<!-- fr:journal kind=finding scope=debug id=earlier-7 created=2026-12-25T12:10:16+00:00 state=open review_scope=in -->
### earlier-7 · finding [open] (reviewer: in scope) · A leftover sentence in docs/explainers/fr-devops-gate.md

Raised as d-r7 by OpsGateHostReviewer on an earlier version of this branch.

<!-- fr:journal kind=finding scope=debug id=earlier-8 created=2026-12-25T12:10:16+00:00 state=open review_scope=out -->
### earlier-8 · finding [open] (reviewer: out of scope) · order_refusal and walker_command send a planless run to fr ops gate --run <id>, which refuses it

Raised as d-r8 by OpsGateHostReviewer on an earlier version of this branch.

<!-- fr:journal kind=finding scope=debug id=earlier-9 created=2026-12-25T12:10:16+00:00 state=open review_scope=in -->
### earlier-9 · finding [open] (reviewer: in scope) · The recipe is unsafe with several merges: a parallel hand merge's change is lost, and a later clean merge or empty commit stops it

Raised as d-r9 by OpsGateFinalReviewer on an earlier version of this branch.

<!-- fr:journal kind=finding scope=debug id=earlier-10 created=2026-12-25T12:10:16+00:00 state=open review_scope=in -->
### earlier-10 · finding [open] (reviewer: in scope) · The recipe can bring back what main reverted

Raised as d-r10 by OpsGateFinalReviewer on an earlier version of this branch.

<!-- fr:journal kind=finding scope=debug id=earlier-11 created=2026-12-25T12:10:16+00:00 state=open review_scope=in -->
### earlier-11 · finding [open] (reviewer: in scope) · The refusal prints reset --hard, so uncommitted edits are lost

Raised as d-r11 by OpsGateFinalReviewer on an earlier version of this branch.

<!-- fr:journal kind=finding scope=debug id=earlier-12 created=2026-12-25T12:10:16+00:00 state=open review_scope=in -->
### earlier-12 · finding [open] (reviewer: in scope) · One apply for all post-merge ops runs prod ops before the staging tester walk

Raised as d-r12 by OpsGateFinalReviewer on an earlier version of this branch.

<!-- fr:journal kind=finding scope=debug id=earlier-13 created=2026-12-25T12:10:16+00:00 state=open review_scope=in -->
### earlier-13 · finding [open] (reviewer: in scope) · The planless brief sends a stealth run to the base clone and to a refused gate pass

Raised as d-r13 by OpsGateFinalReviewer on an earlier version of this branch.

<!-- fr:journal kind=finding scope=debug id=earlier-14 created=2026-12-25T12:10:16+00:00 state=open review_scope=in -->
### earlier-14 · finding [open] (reviewer: in scope) · The recipe is not chained: when git refuses its merge, the pasted reset and commit undo main

Raised as d-r14 by OpsGateDeltaReviewer on an earlier version of this branch.

<!-- fr:journal kind=finding scope=debug id=earlier-15 created=2026-12-25T12:10:16+00:00 state=open review_scope=in -->
### earlier-15 · finding [open] (reviewer: in scope) · A blocked fr gate pass prints the first command of the whole walk, not one that closes the held op

Raised as d-r15 by OpsGateDeltaReviewer on an earlier version of this branch.

<!-- fr:journal kind=finding scope=debug id=earlier-16 created=2026-12-25T12:10:16+00:00 state=open review_scope=in -->
### earlier-16 · finding [open] (reviewer: in scope) · Three messages and two docs still print the phase-wide apply

Raised as d-r16 by OpsGateDeltaReviewer on an earlier version of this branch.

<!-- fr:journal kind=finding scope=debug id=earlier-17 created=2026-12-25T12:10:16+00:00 state=open review_scope=in -->
### earlier-17 · finding [open] (reviewer: in scope) · The stealth planless brief prints fr ops apply, which always refuses there

Raised as d-r17 by OpsGateDeltaReviewer on an earlier version of this branch.

<!-- fr:journal kind=finding scope=debug id=earlier-18 created=2026-12-25T12:10:16+00:00 state=open review_scope=in -->
### earlier-18 · finding [open] (reviewer: in scope) · The shared route names a gate pass the run may not owe

Raised as d-r18 by OpsGateCloseReviewer on an earlier version of this branch.

<!-- fr:journal kind=finding scope=debug id=earlier-19 created=2026-12-25T12:10:16+00:00 state=open review_scope=in -->
### earlier-19 · finding [open] (reviewer: in scope) · The shared route no longer says where to run fr gate pass

Raised as d-r19 by OpsGateCloseReviewer on an earlier version of this branch.

<!-- fr:journal kind=finding scope=debug id=earlier-20 created=2026-12-25T12:10:16+00:00 state=open review_scope=in -->
### earlier-20 · finding [open] (reviewer: in scope) · The fr ops gate refusal of a planless run ignores stealth

Raised as d-r20 by OpsGateCloseReviewer on an earlier version of this branch.

<!-- fr:journal kind=finding scope=debug id=earlier-21 created=2026-12-25T12:10:16+00:00 state=open review_scope=in -->
### earlier-21 · finding [open] (reviewer: in scope) · Two planless refusals say to pass a gate without naming the worktree that holds the evidence, so the remedy loops under repo

Raised as d-r21 by OpsGateRecordReviewer on an earlier version of this branch.

<!-- fr:journal kind=finding scope=debug id=earlier-22 created=2026-12-25T12:10:16+00:00 state=open review_scope=in -->
### earlier-22 · finding [open] (reviewer: in scope) · A clean signed merge is refused when log.showSignature is on, because git's signature text is read as a changed file

Raised as d-r22 by OpsGateLastReviewer on an earlier version of this branch.

<!-- fr:journal kind=finding scope=debug id=earlier-23 created=2026-12-25T12:10:16+00:00 state=open review_scope=out -->
### earlier-23 · finding [open] (reviewer: out of scope) · A blocked planless tester pass names fr closeout outcome and fr acceptance set-status, which cannot close its steps

Raised as d-r23 by OpsGateLastReviewer on an earlier version of this branch.

<!-- fr:journal kind=finding scope=debug id=earlier-1-resolved created=2026-12-25T12:10:16+00:00 state=fixed resolves=earlier-1 -->
### earlier-1-resolved · finding [fixed] · resolves earlier-1: fr gate pass --walks owed pushes a ledger record on GitLab before the unsupported label write is refused

gate_cmd asks require_supported(edit_pr_labels) before pr_view and any write. Test: test_a_gate_pass_records_nothing_when_the_forge_cannot_label.

<!-- fr:journal kind=finding scope=debug id=earlier-2-resolved created=2026-12-25T12:10:16+00:00 state=fixed resolves=earlier-2 -->
### earlier-2-resolved · finding [fixed] · resolves earlier-2: The hand-merge refusal's recipe fails or loses the change for files from main, -s ours, conflicts and octopus merges

The recipe merges the default branch and makes the difference one commit; tests run it as printed for each case.

<!-- fr:journal kind=finding scope=debug id=earlier-3-resolved created=2026-12-25T12:10:16+00:00 state=fixed resolves=earlier-3 -->
### earlier-3-resolved · finding [fixed] · resolves earlier-3: Planless ops-post passes are printed in alphabetical order, which fr gate pass can refuse

The enumerated list is gone; one shared sentence says the declared environment order.

<!-- fr:journal kind=finding scope=debug id=earlier-4-resolved created=2026-12-25T12:10:16+00:00 state=fixed resolves=earlier-4 -->
### earlier-4-resolved · finding [fixed] · resolves earlier-4: The planless brief passes gates from the base clone, where the ops evidence is missing under repo

The sentence names the ops workspace's worktree, which holds the evidence.

<!-- fr:journal kind=finding scope=debug id=earlier-5-resolved created=2026-12-25T12:10:16+00:00 state=fixed resolves=earlier-5 -->
### earlier-5-resolved · finding [fixed] · resolves earlier-5: The --yes refusal promises a preview that Gitea does not have

The refusal no longer mentions a preview.

<!-- fr:journal kind=finding scope=debug id=earlier-6-resolved created=2026-12-25T12:10:16+00:00 state=fixed resolves=earlier-6 -->
### earlier-6-resolved · finding [fixed] · resolves earlier-6: The tester preview does not work on GitLab for a planless run

docs/tester-gate.md limits the claim to a run that has a plan.

<!-- fr:journal kind=finding scope=debug id=earlier-7-resolved created=2026-12-25T12:10:16+00:00 state=fixed resolves=earlier-7 -->
### earlier-7-resolved · finding [fixed] · resolves earlier-7: A leftover sentence in docs/explainers/fr-devops-gate.md

Deleted.

<!-- fr:journal kind=finding scope=debug id=earlier-8-resolved created=2026-12-25T12:10:16+00:00 state=open resolves=earlier-8 out_of_scope=true -->
### earlier-8-resolved · finding [out-of-scope] · resolves earlier-8: order_refusal and walker_command send a planless run to fr ops gate --run <id>, which refuses it

True before this change, in a printer it did not touch; filed as a follow-up.

<!-- fr:journal kind=finding scope=debug id=earlier-9-resolved created=2026-12-25T12:10:16+00:00 state=fixed resolves=earlier-9 -->
### earlier-9-resolved · finding [fixed] · resolves earlier-9: The recipe is unsafe with several merges: a parallel hand merge's change is lost, and a later clean merge or empty commit stops it

The recipe replays nothing, so the shape of the history no longer matters. Test: test_the_recipe_keeps_the_change_of_every_hand_merge.

<!-- fr:journal kind=finding scope=debug id=earlier-10-resolved created=2026-12-25T12:10:16+00:00 state=fixed resolves=earlier-10 -->
### earlier-10-resolved · finding [fixed] · resolves earlier-10: The recipe can bring back what main reverted

It merges the bound, whose history holds the PR head and main. Test: test_the_recipe_brings_back_nothing_main_reverted.

<!-- fr:journal kind=finding scope=debug id=earlier-11-resolved created=2026-12-25T12:10:16+00:00 state=fixed resolves=earlier-11 -->
### earlier-11-resolved · finding [fixed] · resolves earlier-11: The refusal prints reset --hard, so uncommitted edits are lost

No reset --hard is left. Test: test_the_recipe_stops_at_a_merge_git_refuses.

<!-- fr:journal kind=finding scope=debug id=earlier-12-resolved created=2026-12-25T12:10:16+00:00 state=fixed resolves=earlier-12 -->
### earlier-12-resolved · finding [fixed] · resolves earlier-12: One apply for all post-merge ops runs prod ops before the staging tester walk

The shared sentence applies one environment's ops at a time.

<!-- fr:journal kind=finding scope=debug id=earlier-13-resolved created=2026-12-25T12:10:16+00:00 state=fixed resolves=earlier-13 -->
### earlier-13-resolved · finding [fixed] · resolves earlier-13: The planless brief sends a stealth run to the base clone and to a refused gate pass

Under stealth the brief prints why nothing can pass, and no command.

<!-- fr:journal kind=finding scope=debug id=earlier-14-resolved created=2026-12-25T12:10:16+00:00 state=fixed resolves=earlier-14 -->
### earlier-14-resolved · finding [fixed] · resolves earlier-14: The recipe is not chained: when git refuses its merge, the pasted reset and commit undo main

Chained with && and --no-ff, as the operator chose. Tests paste it into sh as one block.

<!-- fr:journal kind=finding scope=debug id=earlier-15-resolved created=2026-12-25T12:10:16+00:00 state=fixed resolves=earlier-15 -->
### earlier-15-resolved · finding [fixed] · resolves earlier-15: A blocked fr gate pass prints the first command of the whole walk, not one that closes the held op

It names fr ops apply <op> for a planless run and the stage for a planned one. Test: test_a_blocked_ops_pass_names_a_command_that_closes_the_op.

<!-- fr:journal kind=finding scope=debug id=earlier-16-resolved created=2026-12-25T12:10:16+00:00 state=fixed resolves=earlier-16 -->
### earlier-16-resolved · finding [fixed] · resolves earlier-16: Three messages and two docs still print the phase-wide apply

All use the shared sentence, as the operator chose.

<!-- fr:journal kind=finding scope=debug id=earlier-17-resolved created=2026-12-25T12:10:16+00:00 state=fixed resolves=earlier-17 -->
### earlier-17-resolved · finding [fixed] · resolves earlier-17: The stealth planless brief prints fr ops apply, which always refuses there

It prints stealth_unpublished instead. Test: test_a_stealth_planless_run_is_told_why_nothing_can_pass.

<!-- fr:journal kind=finding scope=debug id=earlier-18-resolved created=2026-12-25T12:10:16+00:00 state=fixed resolves=earlier-18 -->
### earlier-18-resolved · finding [fixed] · resolves earlier-18: The shared route names a gate pass the run may not owe

Each part is conditional, and the brief leaves it out when no post-merge gate is owed. Test: test_a_planless_run_with_only_pre_merge_ops_is_told_of_no_later_work.

<!-- fr:journal kind=finding scope=debug id=earlier-19-resolved created=2026-12-25T12:10:16+00:00 state=fixed resolves=earlier-19 -->
### earlier-19-resolved · finding [fixed] · resolves earlier-19: The shared route no longer says where to run fr gate pass

It names the ops workspace's worktree, in the sentence and both docs.

<!-- fr:journal kind=finding scope=debug id=earlier-20-resolved created=2026-12-25T12:10:16+00:00 state=fixed resolves=earlier-20 -->
### earlier-20-resolved · finding [fixed] · resolves earlier-20: The fr ops gate refusal of a planless run ignores stealth

It refuses with stealth_unpublished there. Test: test_the_gates_refusal_of_a_planless_unit_fits_the_placement.

<!-- fr:journal kind=finding scope=debug id=earlier-21-resolved created=2026-12-25T12:10:16+00:00 state=fixed resolves=earlier-21 -->
### earlier-21-resolved · finding [fixed] · resolves earlier-21: Two planless refusals say to pass a gate without naming the worktree that holds the evidence, so the remedy loops under repo

Both name the ops workspace's worktree. Test: test_a_blocked_ops_pass_names_a_command_that_closes_the_op.

<!-- fr:journal kind=finding scope=debug id=earlier-22-resolved created=2026-12-25T12:10:16+00:00 state=fixed resolves=earlier-22 -->
### earlier-22-resolved · finding [fixed] · resolves earlier-22: A clean signed merge is refused when log.showSignature is on, because git's signature text is read as a changed file

git show gets --no-show-signature. Test: test_a_clean_signed_merge_is_no_change_of_its_own.

<!-- fr:journal kind=finding scope=debug id=earlier-23-resolved created=2026-12-25T12:10:16+00:00 state=open resolves=earlier-23 out_of_scope=true -->
### earlier-23-resolved · finding [out-of-scope] · resolves earlier-23: A blocked planless tester pass names fr closeout outcome and fr acceptance set-status, which cannot close its steps

True before this change; filed as a follow-up.

<!-- fr:journal kind=finding scope=debug id=earlier-8-resolved-2 created=2026-12-25T12:13:42+00:00 state=open resolves=earlier-8 out_of_scope=true answered_by=operator -->
### earlier-8-resolved-2 · finding [out-of-scope] · resolves earlier-8: order_refusal and walker_command send a planless run to fr ops gate --run <id>, which refuses it

The operator chose to leave it out of this PR and file it as a follow-up.

<!-- fr:journal kind=finding scope=debug id=earlier-23-resolved-2 created=2026-12-25T12:13:55+00:00 state=open resolves=earlier-23 out_of_scope=true answered_by=operator -->
### earlier-23-resolved-2 · finding [out-of-scope] · resolves earlier-23: A blocked planless tester pass names fr closeout outcome and fr acceptance set-status, which cannot close its steps

The operator chose to leave it out of this PR and file it as a follow-up.

<!-- fr:journal kind=finding scope=debug id=earlier-8-resolved-3 created=2026-12-25T12:14:18+00:00 state=open resolves=earlier-8 tracked_by=https://github.com/derio-net/super-fr/issues/2246 -->
### earlier-8-resolved-3 · finding [deferred → https://github.com/derio-net/super-fr/issues/2246] · resolves earlier-8: order_refusal and walker_command send a planless run to fr ops gate --run <id>, which refuses it

Filed at deliver as https://github.com/derio-net/super-fr/issues/2246.

<!-- fr:journal kind=finding scope=debug id=earlier-23-resolved-3 created=2026-12-25T12:14:18+00:00 state=open resolves=earlier-23 tracked_by=https://github.com/derio-net/super-fr/issues/2247 -->
### earlier-23-resolved-3 · finding [deferred → https://github.com/derio-net/super-fr/issues/2247] · resolves earlier-23: A blocked planless tester pass names fr closeout outcome and fr acceptance set-status, which cannot close its steps

Filed at deliver as https://github.com/derio-net/super-fr/issues/2247.

<!-- fr:journal kind=discovery scope=debug id=ci-coverage-lists created=2026-12-25T12:52:46+00:00 -->
### ci-coverage-lists · discovery · CI found three hand-kept coverage lists the change had to extend

The first CI run on the PR failed three tests that list every GitLab method and every fr command the gate flows print. The lists now hold pr_view, and a new test runs the printed fr ops apply. Tests only; no source file changed after the clean review of 6cd1248051. CI is green at d8ee4e1e37. The step was reopened so a review reads that head. The follow-up declaration is unchanged.

<!-- fr:journal kind=review scope=debug id=review-delivered-head created=2026-12-25T12:56:42+00:00 -->
### review-delivered-head · review · The delivered head has no finding

OpsGateDeliveredReviewer read the whole fix at d8ee4e1e37, the three test changes made after the clean review of 6cd1248051, and the follow-up declaration (none). It raised nothing. CI is green at that head.

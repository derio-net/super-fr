<!-- fr:journal-schema=5 -->
# Journal: 2026-12-13-gc-fast-forwarded-branch

<!-- fr:journal kind=repro scope=debug id=repro created=2026-12-13T07:44:06+00:00 -->
### repro · repro · gc reads an empty branch fast-forwarded to main as merged by content

A workspace cut at an older main, with no commits, moved to origin/main by merge --ff-only, reset --hard or rebase, is reaped. tests/unit/test_isolation_gc_fast_forward.py does each on a real repository; with the new check taken out, the three moves and the branch moved on after its own work landed fail.

<!-- fr:journal kind=root-cause scope=debug id=root-cause created=2026-12-13T07:44:19+00:00 -->
### root-cause · root-cause · base_sha..tip holds only main's commits, and they count as the branch's landed work

branch_changes_present takes the recorded base_sha as the start (#757), so after a fast-forward main's own commits are the branch's changes and all of them are on main. A branch main was fast-forwarded to ends at the same commit, so the graph cannot tell the two apart. The branch's reflog can: it records how the tip got there.

<!-- fr:journal kind=root-cause scope=debug id=silent-log created=2026-12-13T07:44:32+00:00 -->
### silent-log · root-cause · The sweep logged no decision because one unreadable workspace ended it

A workspace of another repo still holds .devcontainer/fr-profiles.yaml, which fr 9.2 refuses (TransitionError). _gc_one_guarded caught IsolationError only, so the sweep exited 2 at that workspace, and decisions were printed only after the whole sweep. fr isolation gc --dry-run on the operator's host: exit 2 and no line before the fix, one line per workspace after it.

<!-- fr:journal kind=decision scope=debug id=doubt created=2026-12-13T07:44:45+00:00 -->
### doubt · decision · In doubt gc keeps the workspace; a merged PR is still reaped as before

The new checks apply only to merged-by-content, the verdict with no merged PR behind it. No reflog, or an unresolvable feature root, keeps the workspace.

<!-- fr:journal kind=finding scope=debug id=live-session-binding created=2026-12-13T07:44:59+00:00 state=open review_scope=out -->
### live-session-binding · finding [open] (reviewer: out of scope) · gc does not ask whether a live session is bound to the workspace

A comment on #2018 suggests that a background sweep keeps a workspace a live session is bound to, whatever the verdict, and names the session. A binding carries no process id or last-seen time, and a session holds one binding at a time, so fr cannot tell a live one from a dead one today. That needs a signal per harness and a rule for a crashed session.

<!-- fr:journal kind=finding scope=debug id=live-session-binding-resolved created=2026-12-13T08:00:51+00:00 state=open resolves=live-session-binding out_of_scope=true -->
### live-session-binding-resolved · finding [out-of-scope] · resolves live-session-binding: gc does not ask whether a live session is bound to the workspace

Needs its own design: a liveness signal per harness and a rule for a crashed session. To be filed as its own issue.

<!-- fr:journal kind=review scope=debug id=review-gc-fast-forward created=2026-12-13T08:01:04+00:00 -->
### review-gc-fast-forward · review · Adversarial review of what gc may delete: no case found that loses work; five findings in scope fixed, two out of scope

One independent reviewer attacked the fix with real git repositories: fast-forward, pull, reset, checkout -B, branch -f, rebase, stash, merges of main, a localised git, a killed sweep and the JSON output. Merged work that is now kept, all without a merged PR: a tip fast-forwarded from elsewhere, no reflog, a branch moved to main after it landed, a feature root no finished run covers.

<!-- fr:journal kind=finding scope=debug id=d-r1 created=2026-12-13T08:01:04+00:00 state=open review_scope=in -->
### d-r1 · finding [open] (reviewer: in scope) · A cherry-pick that only fast-forwarded counted as work made on the branch

git cherry-pick --ff moved an empty branch to main and gc reaped it.

<!-- fr:journal kind=finding scope=debug id=d-r2 created=2026-12-13T08:01:04+00:00 state=open review_scope=in -->
### d-r2 · finding [open] (reviewer: in scope) · A commit of main rewritten on the branch counts as the branch's own, and the limit was not stated

Amend, reword, cherry-pick or squash of main's own commits. Nothing is lost by the reap: the content is on main.

<!-- fr:journal kind=finding scope=debug id=d-r3 created=2026-12-13T08:01:04+00:00 state=open review_scope=in -->
### d-r3 · finding [open] (reviewer: in scope) · `reaping` was logged before the hazard check, so a refused workspace read as removed

A merged workspace with unsaved work logged it on every sweep.

<!-- fr:journal kind=finding scope=debug id=d-r4 created=2026-12-13T08:01:04+00:00 state=open review_scope=in -->
### d-r4 · finding [open] (reviewer: in scope) · Any finished run released the whole feature root, a later design on the same branch included

<!-- fr:journal kind=finding scope=debug id=d-r5 created=2026-12-13T08:01:04+00:00 state=open review_scope=in -->
### d-r5 · finding [open] (reviewer: in scope) · The explainer and SKILL.md claimed the log records every removal before it starts

True only for workspaces, in the background sweep.

<!-- fr:journal kind=finding scope=debug id=d-r6 created=2026-12-13T08:01:04+00:00 state=open review_scope=out -->
### d-r6 · finding [open] (reviewer: out of scope) · A workspace reopened on a branch whose work already landed is reaped by the next sweep

Reproduced by the reviewer: commit, land, `fr isolation down`, `fr isolation up` on the same branch, then gc reaps it as merged-by-content. It also happens when the branch's PR merged before the workspace was created. It predates this change. The reflog entry could be required to be newer than the workspace.

<!-- fr:journal kind=finding scope=debug id=d-r7 created=2026-12-13T08:01:04+00:00 state=open review_scope=out -->
### d-r7 · finding [open] (reviewer: out of scope) · A sweep that finds the gc lock held prints `gc: no isolation workspaces.`

It swept nothing, so the line is false, and it lands in isolation-gc.log. It predates this change.

<!-- fr:journal kind=finding scope=debug id=d-r1-resolved created=2026-12-13T08:01:04+00:00 state=fixed resolves=d-r1 -->
### d-r1-resolved · finding [fixed] · resolves d-r1: A cherry-pick that only fast-forwarded counted as work made on the branch

The reflog entry `cherry-pick: fast-forward` no longer counts. Pinned by test_gc_keeps_an_empty_branch_moved_to_the_new_main[cherry-pick-ff].

<!-- fr:journal kind=finding scope=debug id=d-r2-resolved created=2026-12-13T08:01:04+00:00 state=fixed resolves=d-r2 -->
### d-r2-resolved · finding [fixed] · resolves d-r2: A commit of main rewritten on the branch counts as the branch's own, and the limit was not stated

Documented as the limit of tip_made_on_branch.

<!-- fr:journal kind=finding scope=debug id=d-r3-resolved created=2026-12-13T08:01:04+00:00 state=fixed resolves=d-r3 -->
### d-r3-resolved · finding [fixed] · resolves d-r3: `reaping` was logged before the hazard check, so a refused workspace read as removed

gc asks for the hazard first and announces only a teardown that none refuses. Pinned by test_a_refused_removal_is_never_reported_as_one.

<!-- fr:journal kind=finding scope=debug id=d-r4-resolved created=2026-12-13T08:01:04+00:00 state=fixed resolves=d-r4 -->
### d-r4-resolved · finding [fixed] · resolves d-r4: Any finished run released the whole feature root, a later design on the same branch included

A finished run releases only the specs and spec journals the branch's runs name. Pinned by test_a_finished_run_releases_only_the_designs_it_names.

<!-- fr:journal kind=finding scope=debug id=d-r5-resolved created=2026-12-13T08:01:04+00:00 state=fixed resolves=d-r5 -->
### d-r5-resolved · finding [fixed] · resolves d-r5: The explainer and SKILL.md claimed the log records every removal before it starts

Both now say that the background sweep names each workspace before removing it.

<!-- fr:journal kind=finding scope=debug id=d-r6-resolved created=2026-12-13T08:01:04+00:00 state=open resolves=d-r6 out_of_scope=true -->
### d-r6-resolved · finding [out-of-scope] · resolves d-r6: A workspace reopened on a branch whose work already landed is reaped by the next sweep

Predates this change; to be filed as its own issue.

<!-- fr:journal kind=finding scope=debug id=d-r7-resolved created=2026-12-13T08:01:04+00:00 state=open resolves=d-r7 out_of_scope=true -->
### d-r7-resolved · finding [out-of-scope] · resolves d-r7: A sweep that finds the gc lock held prints `gc: no isolation workspaces.`

Predates this change; to be filed as its own issue.

<!-- fr:journal kind=finding scope=debug id=d-r6-resolved-2 created=2026-12-13T08:14:34+00:00 state=open resolves=d-r6 tracked_by=https://github.com/derio-net/super-fr/issues/2022 -->
### d-r6-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2022] · resolves d-r6: A workspace reopened on a branch whose work already landed is reaped by the next sweep

Filed at deliver as https://github.com/derio-net/super-fr/issues/2022.

<!-- fr:journal kind=finding scope=debug id=d-r7-resolved-2 created=2026-12-13T08:14:34+00:00 state=open resolves=d-r7 tracked_by=https://github.com/derio-net/super-fr/issues/2023 -->
### d-r7-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2023] · resolves d-r7: A sweep that finds the gc lock held prints `gc: no isolation workspaces.`

Filed at deliver as https://github.com/derio-net/super-fr/issues/2023.

<!-- fr:journal kind=finding scope=debug id=live-session-binding-reopen-1 created=2026-12-13T08:21:15+00:00 state=open resolves=live-session-binding -->
### live-session-binding-reopen-1 · finding [open] · reopen live-session-binding: the operator wants it in this change

<!-- fr:journal kind=finding scope=debug id=live-session-binding-resolved-2 created=2026-12-13T08:21:44+00:00 state=fixed resolves=live-session-binding -->
### live-session-binding-resolved-2 · finding [fixed] · resolves live-session-binding: gc does not ask whether a live session is bound to the workspace

live_session in fr.isolation.sessions, asked before any other hold. Pinned by test_gc_keeps_a_merged_workspace_a_live_session_is_bound_to, test_a_session_bound_long_ago_holds_only_while_it_still_speaks and test_an_explicit_down_ignores_the_binding.

<!-- fr:journal kind=decision scope=debug id=live-sessions-in-scope created=2026-12-13T08:29:16+00:00 -->
### live-sessions-in-scope · decision · The live-session hold is part of this change, as the operator answered when asked

The question was whether to file it separately or add it to #2021; the answer was to add it. Rule: a bound session holds its workspace, whatever the verdict, for 48 hours after it was last seen in the harness's own records (or attached). 48 hours is the age at which fr already drops an inactive session's pipeline sentinel.

<!-- fr:journal kind=discovery scope=debug id=second-review-pass created=2026-12-13T08:42:47+00:00 -->
### second-review-pass · discovery · Second adversarial pass, over the live-session hold: five findings in scope, all dealt with

The same reviewer, after the review step had closed, so the reviewer's ids d-r8 to d-r12 are named here and not as findings.

- d-r8: an unreadable or ambiguous session record counted as silence. Now the newest write to any transcript of the id counts, and a store that cannot be read keeps the workspace.
- d-r9: a binding with harness unknown had no reader. Transcripts are now looked up whatever harness it names.
- d-r10: the bind hooks dropped the session's binding after any fr isolation down. They no longer match down.
- d-r11: an exited-and-resumed session has no binding. Stated as a limit, as the reviewer offered.
- d-r12: shipped texts called bindings traceability only. Corrected.

Tests: test_isolation_gc_fast_forward.py and test_down_leaves_the_sessions_binding_to_the_engine. The five fixes themselves had no third pass.

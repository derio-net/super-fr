<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-forge-choice-leftovers--forge-choice-leftovers

<!-- fr:journal kind=repro scope=debug id=repro-forge created=2026-12-25T14:09:13+00:00 -->
### repro-forge · repro · gate pass, gate backfill, release status and the Definition of Done read a self-hosted GitLab as GitHub

tests/unit/test_forge_choice_target.py, red at fc0ecb5c7e: a checkout declaring forge type gitlab with a self-hosted origin gets 'GitHub host ... is not one gh is logged into'.

<!-- fr:journal kind=repro scope=debug id=repro-registration created=2026-12-25T14:09:27+00:00 -->
### repro-registration · repro · up cannot open a branch whose folder was deleted once gc retired the record

tests/unit/test_isolation_leftover_registration.py, red at fc0ecb5c7e. Own path: 'missing but already registered worktree'. A workspace made at a custom --path: 'already used by worktree at'.

<!-- fr:journal kind=root-cause scope=debug id=cause-forge created=2026-12-25T14:09:40+00:00 -->
### cause-forge · root-cause · The three commands rebuild https://host/repo and ask client_for_url, because they resolve the target to a repo and a host and drop the checkout

The bare URL has no path shape and an unknown hostname, so backend_for_url falls through to github. The declared forge type is only readable from the checkout (client_for_repo, added by #2248).

<!-- fr:journal kind=root-cause scope=debug id=cause-registration created=2026-12-25T14:09:55+00:00 -->
### cause-registration · root-cause · up adds a worktree without clearing git's registration of one whose folder is gone, because gc retires fr's record only

LocalWorktreeDevcontainerTarget._git_worktree_add runs git worktree add directly. The quiet placement's worktrees already clear their own stale entry (_forget_own_stale_entry); feature workspaces never did. Unrelated to cause-forge: two causes in this batch.

<!-- fr:journal kind=finding scope=debug id=url-forge-siblings created=2026-12-25T14:10:10+00:00 state=open review_scope=out -->
### url-forge-siblings · finding [open] (reviewer: out of scope) · The configuration-change pull request (config/change.py, 3 calls) and the placement move (placement/move.py, 2 calls) also choose the forge from origin's bare URL, so a self-hosted GitLab reads as GitHub there too

Same cause as cause-forge, in files neither issue names. fr.config.protection already uses the checkout under quiet.

<!-- fr:journal kind=decision scope=debug id=two-causes created=2026-12-25T14:39:56+00:00 decided_by=operator -->
### two-causes · decision · Fix both causes in this one PR, and url-forge-siblings too

Asked in one form. The operator chose: both causes here; fix url-forge-siblings here; nothing to do before the merge or after landing.

<!-- fr:journal kind=finding scope=debug id=forge-fix created=2026-12-25T15:28:11+00:00 state=fixed review_scope=in -->
### forge-fix · finding [fixed] (reviewer: in scope) · The gate, release and Definition of Done commands ask the forge the checkout declares

fr.hostclient.client_for_target uses the checkout when the target is its own origin, else the bare URL. Pinned by tests/unit/test_forge_choice_target.py.

<!-- fr:journal kind=finding scope=debug id=registration-fix created=2026-12-25T15:28:11+00:00 state=fixed review_scope=in -->
### registration-fix · finding [fixed] (reviewer: in scope) · up clears the registration a deleted folder left, and nothing else

fr.isolation.registrations, moved out of the quiet placement and shared by both. At the path up will use, the entry is removed; a deleted folder elsewhere has its entry detached, never deleted, and said on stderr. An existing folder, a locked entry, another branch's entry, and in a container a folder elsewhere or a relative record, are left alone. Pinned by tests/unit/test_isolation_leftover_registration.py.

<!-- fr:journal kind=finding scope=debug id=url-forge-siblings-resolved created=2026-12-25T15:28:11+00:00 state=fixed resolves=url-forge-siblings answered_by=operator -->
### url-forge-siblings-resolved · finding [fixed] · resolves url-forge-siblings: The configuration-change pull request (config/change.py, 3 calls) and the placement move (placement/move.py, 2 calls) also choose the forge from origin's bare URL, so a self-hosted GitLab reads as GitHub there too

Fixed here on the operator's word. fr.hostclient.client_for_remote uses the checkout when the remote is its configured origin and it declares or resolves to another forge. A forge without the operation is refused by name, no longer a traceback.

<!-- fr:journal kind=finding scope=debug id=earlier-7 created=2026-12-25T15:50:43+00:00 state=open review_scope=out -->
### earlier-7 · finding [open] (reviewer: out of scope) · An SCP-style GitHub Enterprise origin without forge.host still sends configuration-change and move calls to github.com

Raised as d-r7 by ForgeChoiceReview on an earlier version of this branch.

<!-- fr:journal kind=review scope=debug id=review-forge-choice created=2026-12-25T16:35:08+00:00 -->
### review-forge-choice · review · Independent review of the final head: nothing raised

ForgeChoiceReviewFour read origin/main...HEAD at 7434612d59, the declaration included, and raised none. Three earlier reviews of earlier heads raised d-r1 to d-r12, recorded here as earlier-1 to earlier-12: all are fixed, earlier-7 on the operator's word.

<!-- fr:journal kind=finding scope=debug id=earlier-1 created=2026-12-25T16:35:08+00:00 state=open review_scope=in -->
### earlier-1 · finding [open] (reviewer: in scope) · In a container, up deleted the host's live registration when host and container share the worktree path

Raised as d-r1 by ForgeChoiceReview on an earlier version of this branch.

<!-- fr:journal kind=finding scope=debug id=earlier-2 created=2026-12-25T16:35:08+00:00 state=open review_scope=in -->
### earlier-2 · finding [open] (reviewer: in scope) · up --path P --branch b silently deleted another branch's registration at P

Raised as d-r2 by ForgeChoiceReview on an earlier version of this branch.

<!-- fr:journal kind=finding scope=debug id=earlier-3 created=2026-12-25T16:35:08+00:00 state=open review_scope=in -->
### earlier-3 · finding [open] (reviewer: in scope) · A workspace deleted mid-rebase still blocked up

Raised as d-r3 by ForgeChoiceReview on an earlier version of this branch.

<!-- fr:journal kind=finding scope=debug id=earlier-4 created=2026-12-25T16:35:08+00:00 state=open review_scope=in -->
### earlier-4 · finding [open] (reviewer: in scope) · The registration was deleted before git worktree add succeeded

Raised as d-r4 by ForgeChoiceReview on an earlier version of this branch.

<!-- fr:journal kind=finding scope=debug id=earlier-5 created=2026-12-25T16:35:08+00:00 state=open review_scope=in -->
### earlier-5 · finding [open] (reviewer: in scope) · One non-UTF-8 worktree path in the clone made every new up crash

Raised as d-r5 by ForgeChoiceReview on an earlier version of this branch.

<!-- fr:journal kind=finding scope=debug id=earlier-6 created=2026-12-25T16:35:08+00:00 state=open review_scope=in -->
### earlier-6 · finding [open] (reviewer: in scope) · The change fragment omitted configuration-change pull requests and the placement move

Raised as d-r6 by ForgeChoiceReview on an earlier version of this branch.

<!-- fr:journal kind=finding scope=debug id=earlier-8 created=2026-12-25T16:35:08+00:00 state=open review_scope=in -->
### earlier-8 · finding [open] (reviewer: in scope) · The printed git worktree remove --force could delete a live worktree with uncommitted work

Raised as d-r8 by ForgeChoiceReviewTwo on an earlier version of this branch.

<!-- fr:journal kind=finding scope=debug id=earlier-9 created=2026-12-25T16:35:08+00:00 state=open review_scope=in -->
### earlier-9 · finding [open] (reviewer: in scope) · A failing post-checkout hook left the set-aside entry behind and the detach unsaid

Raised as d-r9 by ForgeChoiceReviewTwo on an earlier version of this branch.

<!-- fr:journal kind=finding scope=debug id=earlier-10 created=2026-12-25T16:35:08+00:00 state=open review_scope=in -->
### earlier-10 · finding [open] (reviewer: in scope) · A workspace folder moved by hand shared its index with the new worktree

Raised as d-r10 by ForgeChoiceReviewTwo on an earlier version of this branch.

<!-- fr:journal kind=finding scope=debug id=earlier-11 created=2026-12-25T16:35:08+00:00 state=open review_scope=in -->
### earlier-11 · finding [open] (reviewer: in scope) · The printed command failed when the recorded path goes through a symlink

Raised as d-r11 by ForgeChoiceReviewTwo on an earlier version of this branch.

<!-- fr:journal kind=finding scope=debug id=earlier-12 created=2026-12-25T16:35:08+00:00 state=open review_scope=in -->
### earlier-12 · finding [open] (reviewer: in scope) · After git bisect start, up printed a command for a path that is not registered

Raised as d-r12 by ForgeChoiceReviewThree on an earlier version of this branch.

<!-- fr:journal kind=finding scope=debug id=earlier-1-resolved created=2026-12-25T16:35:08+00:00 state=fixed resolves=earlier-1 -->
### earlier-1-resolved · finding [fixed] · resolves earlier-1: In a container, up deleted the host's live registration when host and container share the worktree path

Nothing is cleared in a container; up prints the command instead. Tested at both paths.

<!-- fr:journal kind=finding scope=debug id=earlier-2-resolved created=2026-12-25T16:35:08+00:00 state=fixed resolves=earlier-2 -->
### earlier-2-resolved · finding [fixed] · resolves earlier-2: up --path P --branch b silently deleted another branch's registration at P

Only an entry that holds the branch is touched. Tested.

<!-- fr:journal kind=finding scope=debug id=earlier-3-resolved created=2026-12-25T16:35:08+00:00 state=fixed resolves=earlier-3 -->
### earlier-3-resolved · finding [fixed] · resolves earlier-3: A workspace deleted mid-rebase still blocked up

The rebase state is work, so up leaves it and prints the git worktree remove command that frees the branch. Tested by running it, at both paths.

<!-- fr:journal kind=finding scope=debug id=earlier-4-resolved created=2026-12-25T16:35:08+00:00 state=fixed resolves=earlier-4 -->
### earlier-4-resolved · finding [fixed] · resolves earlier-4: The registration was deleted before git worktree add succeeded

It is detached, and put back when the add made no worktree. Tested at both paths.

<!-- fr:journal kind=finding scope=debug id=earlier-5-resolved created=2026-12-25T16:35:08+00:00 state=fixed resolves=earlier-5 -->
### earlier-5-resolved · finding [fixed] · resolves earlier-5: One non-UTF-8 worktree path in the clone made every new up crash

Paths are read as bytes. Tested.

<!-- fr:journal kind=finding scope=debug id=earlier-6-resolved created=2026-12-25T16:35:08+00:00 state=fixed resolves=earlier-6 -->
### earlier-6-resolved · finding [fixed] · resolves earlier-6: The change fragment omitted configuration-change pull requests and the placement move

The fragment names both.

<!-- fr:journal kind=finding scope=debug id=earlier-8-resolved created=2026-12-25T16:35:08+00:00 state=fixed resolves=earlier-8 -->
### earlier-8-resolved · finding [fixed] · resolves earlier-8: The printed git worktree remove --force could delete a live worktree with uncommitted work

Printed without --force, so git refuses a folder with work in it. Tested by running it.

<!-- fr:journal kind=finding scope=debug id=earlier-9-resolved created=2026-12-25T16:35:08+00:00 state=fixed resolves=earlier-9 -->
### earlier-9-resolved · finding [fixed] · resolves earlier-9: A failing post-checkout hook left the set-aside entry behind and the detach unsaid

Nothing is set aside any more, and the detach is said whenever the worktree was made. Tested.

<!-- fr:journal kind=finding scope=debug id=earlier-10-resolved created=2026-12-25T16:35:08+00:00 state=fixed resolves=earlier-10 -->
### earlier-10-resolved · finding [fixed] · resolves earlier-10: A workspace folder moved by hand shared its index with the new worktree

The old entry is detached and kept, so the new worktree gets its own. Tested.

<!-- fr:journal kind=finding scope=debug id=earlier-11-resolved created=2026-12-25T16:35:08+00:00 state=fixed resolves=earlier-11 -->
### earlier-11-resolved · finding [fixed] · resolves earlier-11: The printed command failed when the recorded path goes through a symlink

An absolute path is printed as git recorded it. Tested by running it.

<!-- fr:journal kind=finding scope=debug id=earlier-12-resolved created=2026-12-25T16:35:08+00:00 state=fixed resolves=earlier-12 -->
### earlier-12-resolved · finding [fixed] · resolves earlier-12: After git bisect start, up printed a command for a path that is not registered

An entry that is bisecting is left alone, like one that is rebasing. Tested at both paths.

<!-- fr:journal kind=finding scope=debug id=earlier-7-resolved created=2026-12-25T16:35:08+00:00 state=fixed resolves=earlier-7 answered_by=operator -->
### earlier-7-resolved · finding [fixed] · resolves earlier-7: An SCP-style GitHub Enterprise origin without forge.host still sends configuration-change and move calls to github.com

Fixed here on the operator's word: an undeclared SSH-style GitHub origin is taken as an instance when gh is logged in to its host, which an SSH alias never is. Tested both ways.

<!-- fr:journal kind=finding scope=debug id=ci-first-run created=2026-12-25T16:54:44+00:00 state=fixed review_scope=in -->
### ci-first-run · finding [fixed] (reviewer: in scope) · The first CI run failed on two mistakes of this change

The new registration tests committed without a git identity, which CI does not have; the fixture now sets one. The change fragment was in .changes/, and under quiet it belongs in the feature's root on fr; it is there now.

<!-- fr:journal kind=review scope=debug id=review-forge-choice-final created=2026-12-25T17:09:45+00:00 -->
### review-forge-choice-final · review · Independent review of the final head: nothing raised

ForgeChoiceReviewSix read origin/main...HEAD at 1587c22d6a, the declaration and the change fragment included, and raised none. ForgeChoiceReviewFour and ForgeChoiceReviewFive had raised none on this head and the one before the two CI fixes.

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

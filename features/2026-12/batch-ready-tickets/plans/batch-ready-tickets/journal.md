<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-ready-tickets--batch-ready-tickets

<!-- fr:journal kind=decision scope=plan id=d-source-fields created=2026-12-23T09:57:49+00:00 phase=1 -->
### d-source-fields · decision · TicketSource carries `published` (the placement commit, None for a checkout) and `origin` (the origin's branches) beside root, layout, head, branch and config_root (phase 1)

The plan named a sixth field `published`; the spec also needs the origin's branch list for both publication answers, so it is a seventh field. `checkout(root)` computes head and branch eagerly but an empty head still raises inside `collect`, where it raised before.

<!-- fr:journal kind=decision scope=plan id=d-missing-input-row created=2026-12-23T09:57:49+00:00 phase=1 -->
### d-missing-input-row · decision · A missing or changed input is the decision's blocker on a row, not an Unreadable run (phase 1)

The decision already names a missing plan or input (wake `repair plan` / `repair`), so the row says why it cannot start in words; Unreadable is kept for a cursor that does not parse or names another run, an unknown workflow, a forge failure, a workspace or record that cannot be read. The scenario therefore names an unknown workflow rather than a missing plan.

<!-- fr:journal kind=decision scope=plan id=d-undecided-row created=2026-12-23T09:57:49+00:00 phase=1 -->
### d-undecided-row · decision · A run no source can decide is a row with its cursor's step and two reasoned noes (phase 1)

A cursor only in this host's quiet fr checkout ("not published, no workspace on this host"), or a published cursor whose product branch is on no origin ("product branch not on the origin"), has no decision to project; it is listed with its cursor's step instead of being dropped.

<!-- fr:journal kind=decision scope=plan id=d-no-forge created=2026-12-23T09:57:49+00:00 phase=1 -->
### d-no-forge · decision · With no forge (origin names no owner/name) only the merge graph judges landed (phase 1)

The listing then asks a forge that knows no squash merge; `forge_for` gives the command a ClientMergedPrs whenever the origin names a forge repository.

<!-- fr:journal kind=discovery scope=plan id=d-insteadof-expands created=2026-12-23T09:57:49+00:00 phase=1 -->
### d-insteadof-expands · discovery · `git remote get-url` expands insteadOf, so RunSource's owner/name needs the fake ssh in the scenario and a patched origin_slug in unit tests (phase 1)

The scenario reuses `walk_github_forge` (fake ssh + stateful fake gh), which also answers the squash merge and, pointed at a missing world file, the failing forge.

<!-- fr:journal kind=finding scope=plan id=f-unreadable-paths created=2026-12-23T09:57:49+00:00 phase=1 state=open review_scope=in -->
### f-unreadable-paths · finding [open] (reviewer: in scope) · An Unreadable reason can carry a host path outside the checkout and main (e.g. the fr-config worktree in an unknown-workflow message) (phase 1)

`_Reader.refuse` strips the root and the main checkout only (`ticket_inputs.cause`). The reasons are printed locally and are not part of the exported unit, but `--json` output could carry them; also strip `~/.cache/fr/worktrees/<repo>`.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t1 created=2026-12-23T09:57:49+00:00 phase=1 -->
### no-refactor-p1-t1 · discovery · no-refactor-because P1.T1 (phase 1)

a mechanical move of the reads onto TicketSource; the only duplication it made (layout per call) it removed

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t2 created=2026-12-23T09:57:49+00:00 phase=1 -->
### no-refactor-p1-t2 · discovery · no-refactor-because P1.T2 (phase 1)

published() reuses Inputs and project unchanged; feature_dirs was later shared with the listing in T4

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t3 created=2026-12-23T09:57:49+00:00 phase=1 -->
### no-refactor-p1-t3 · discovery · no-refactor-because P1.T3 (phase 1)

the rule moved verbatim out of dispatch.py; QuietPlans now only asks it, nothing left twice

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t5 created=2026-12-23T09:57:49+00:00 phase=1 -->
### no-refactor-p1-t5 · discovery · no-refactor-because P1.T5 (phase 1)

the command only fetches, calls listing and prints; RunSource only digests and maps rows to items

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t6 created=2026-12-23T09:57:49+00:00 phase=1 -->
### no-refactor-p1-t6 · discovery · no-refactor-because P1.T6 (phase 1)

scenario, docs and tables only: no code to clean

<!-- fr:journal kind=finding scope=plan id=earlier-round-1 created=2026-12-23T13:59:56+00:00 phase=1 state=open review_scope=in -->
### earlier-round-1 · finding [open] (reviewer: in scope) · --no-fetch still fetches fr-config and writes FETCH_HEAD: the fetched tip is recorded under the main checkout, not the workspace (phase 1)

Raised by ReadyP1Review as p1-r1.

<!-- fr:journal kind=finding scope=plan id=earlier-round-2 created=2026-12-23T13:59:56+00:00 phase=1 state=open review_scope=in -->
### earlier-round-2 · finding [open] (reviewer: in scope) · a stealth run is never compared with published state or code, so here says yes when the workspace is behind (phase 1)

Raised by ReadyP1Review as p1-r2.

<!-- fr:journal kind=finding scope=plan id=earlier-round-3 created=2026-12-23T13:59:56+00:00 phase=1 state=open review_scope=in -->
### earlier-round-3 · finding [open] (reviewer: in scope) · a merged quiet run with an unparseable published cursor is listed as a live row and named unreadable (phase 1)

Raised by ReadyP1Review as p1-r3.

<!-- fr:journal kind=finding scope=plan id=earlier-round-4 created=2026-12-23T13:59:56+00:00 phase=1 state=open review_scope=in -->
### earlier-round-4 · finding [open] (reviewer: in scope) · every cursor ever pushed is migrated and parsed before the merge check, so cost grows with history (phase 1)

Raised by ReadyP1Review as p1-r4.

<!-- fr:journal kind=finding scope=plan id=earlier-round-5 created=2026-12-23T13:59:56+00:00 phase=1 state=open review_scope=in -->
### earlier-round-5 · finding [open] (reviewer: in scope) · under repo a stacked workspace claims another branch's run and turns both its answers into a wrong no (phase 1)

Raised by ReadyP1Review as p1-r5.

<!-- fr:journal kind=finding scope=plan id=earlier-round-6 created=2026-12-23T13:59:56+00:00 phase=1 state=open review_scope=in -->
### earlier-round-6 · finding [open] (reviewer: in scope) · one unreadable cursor in a workspace hides that workspace's healthy runs (phase 1)

Raised by ReadyP1Review as p1-r6.

<!-- fr:journal kind=finding scope=plan id=earlier-round-7 created=2026-12-23T13:59:56+00:00 phase=1 state=open review_scope=in -->
### earlier-round-7 · finding [open] (reviewer: in scope) · a git timeout in the fetch escapes as exit 1 with no message instead of exit 2 naming --no-fetch (phase 1)

Raised by ReadyP1Review as p1-r7.

<!-- fr:journal kind=finding scope=plan id=earlier-round-8 created=2026-12-23T13:59:56+00:00 phase=1 state=open review_scope=in -->
### earlier-round-8 · finding [open] (reviewer: in scope) · a missing or changed input is an ordinary row with exit 0, against R5 (phase 1)

Raised by ReadyP1Review as p1-r8.

<!-- fr:journal kind=finding scope=plan id=earlier-round-9 created=2026-12-23T13:59:56+00:00 phase=1 state=open review_scope=in -->
### earlier-round-9 · finding [open] (reviewer: in scope) · a forge client that cannot be built is read as nothing merged, with the reason dropped (phase 1)

Raised by ReadyP1Review as p1-r9.

<!-- fr:journal kind=finding scope=plan id=earlier-round-10 created=2026-12-23T13:59:56+00:00 phase=1 state=open review_scope=in -->
### earlier-round-10 · finding [open] (reviewer: in scope) · RunSource never learns of a failed tracking fetch, so it offers and keeps a stale stealth run (phase 1)

Raised by ReadyP1Review as p1-r10.

<!-- fr:journal kind=finding scope=plan id=earlier-round-11 created=2026-12-23T13:59:56+00:00 phase=1 state=open review_scope=in -->
### earlier-round-11 · finding [open] (reviewer: in scope) · the RunSource digest omits the stealth configuration clone (phase 1)

Raised by ReadyP1Review as p1-r11.

<!-- fr:journal kind=finding scope=plan id=earlier-round-12 created=2026-12-23T13:59:56+00:00 phase=1 state=open review_scope=in -->
### earlier-round-12 · finding [open] (reviewer: in scope) · RunSource neither records fetched tips nor forgets protection answers, so a read can fetch and protection stays cached (phase 1)

Raised by ReadyP1Review as p1-r12.

<!-- fr:journal kind=finding scope=plan id=earlier-round-13 created=2026-12-23T13:59:56+00:00 phase=1 state=open review_scope=in -->
### earlier-round-13 · finding [open] (reviewer: in scope) · withheld reasons and manifest come from the stale local cursor when the published unit is shown (phase 1)

Raised by ReadyP1Review as p1-r13.

<!-- fr:journal kind=finding scope=plan id=earlier-round-14 created=2026-12-23T13:59:56+00:00 phase=1 state=open review_scope=in -->
### earlier-round-14 · finding [open] (reviewer: in scope) · undecided rows lose the station and withheld reasons and show a delivered run as a row (phase 1)

Raised by ReadyP1Review as p1-r14.

<!-- fr:journal kind=finding scope=plan id=earlier-round-15 created=2026-12-23T13:59:56+00:00 phase=1 state=open review_scope=in -->
### earlier-round-15 · finding [open] (reviewer: in scope) · under repo runs are keyed by id alone, so a live run sharing an id with another branch vanishes (phase 1)

Raised by ReadyP1Review as p1-r15.

<!-- fr:journal kind=finding scope=plan id=earlier-round-16 created=2026-12-23T13:59:56+00:00 phase=1 state=open review_scope=in -->
### earlier-round-16 · finding [open] (reviewer: in scope) · a stale tracking ref that conflicts with a new branch name makes every fetch exit 2 (phase 1)

Raised by ReadyP1Review as p1-r16.

<!-- fr:journal kind=finding scope=plan id=earlier-round-17 created=2026-12-23T13:59:56+00:00 phase=1 state=open review_scope=in -->
### earlier-round-17 · finding [open] (reviewer: in scope) · git processes grow per run (323 for four runs) where batched reads would do (phase 1)

Raised by ReadyP1Review as p1-r17.

<!-- fr:journal kind=finding scope=plan id=earlier-round-18 created=2026-12-23T13:59:56+00:00 phase=1 state=open review_scope=in -->
### earlier-round-18 · finding [open] (reviewer: in scope) · a stealth run whose pushed feature has no claim yet is dropped silently (phase 1)

Raised by ReadyP1Review as p1-r18.

<!-- fr:journal kind=finding scope=plan id=earlier-round-19 created=2026-12-23T13:59:56+00:00 phase=1 state=open review_scope=in -->
### earlier-round-19 · finding [open] (reviewer: in scope) · one missing stealth tracking clone makes RunSource.discover raise for the whole repo (phase 1)

Raised by ReadyP1Review as p1-r19.

<!-- fr:journal kind=finding scope=plan id=earlier-round-20 created=2026-12-23T13:59:56+00:00 phase=1 state=open review_scope=in -->
### earlier-round-20 · finding [open] (reviewer: in scope) · checkout() runs git outside project's error handling, so status --json now crashes on a git failure (phase 1)

Raised by ReadyP1Review as p1-r20.

<!-- fr:journal kind=finding scope=plan id=earlier-round-21 created=2026-12-23T13:59:56+00:00 phase=1 state=open review_scope=in -->
### earlier-round-21 · finding [open] (reviewer: in scope) · quiet discovery now reports an unknown plan before the shallow-history refusal (phase 1)

Raised by ReadyP1Review as p1-r21.

<!-- fr:journal kind=finding scope=plan id=earlier-round-22 created=2026-12-23T13:59:56+00:00 phase=1 state=open review_scope=in -->
### earlier-round-22 · finding [open] (reviewer: in scope) · no tests for stealth behind or unreachable, diverged, --no-fetch with a repo workflow, stacked workspaces, an unbuilt forge or a merged unreadable cursor (phase 1)

Raised by ReadyP1Review as p1-r22.

<!-- fr:journal kind=finding scope=plan id=earlier-round-23 created=2026-12-23T13:59:56+00:00 phase=1 state=open review_scope=in -->
### earlier-round-23 · finding [open] (reviewer: in scope) · tips marked as fetched outlive the listing, so a later executor in the process skips the fetch and the origin check and can run a stale or unreviewed workflow (phase 1)

Raised by ReadyP1Review2 as p1-r23.

<!-- fr:journal kind=finding scope=plan id=earlier-round-24 created=2026-12-23T13:59:56+00:00 phase=1 state=open review_scope=in -->
### earlier-round-24 · finding [open] (reviewer: in scope) · RunSource leaves one fr-artifacts copy of the placement branch per tip when the fr checkout is missing, unconverted or detached (phase 1)

Raised by ReadyP1Review2 as p1-r24.

<!-- fr:journal kind=finding scope=plan id=earlier-round-25 created=2026-12-23T13:59:56+00:00 phase=1 state=open review_scope=in -->
### earlier-round-25 · finding [open] (reviewer: in scope) · a detached or switched workspace, or a missing fr checkout, makes a healthy published run unreadable because unmet covers more than inputs (phase 1)

Raised by ReadyP1Review2 as p1-r25.

<!-- fr:journal kind=finding scope=plan id=earlier-round-26 created=2026-12-23T13:59:56+00:00 phase=1 state=open review_scope=in -->
### earlier-round-26 · finding [open] (reviewer: in scope) · a failed read of the forge's branch rules is not transient, so RunSource keeps the empty read after the forge recovers (phase 1)

Raised by ReadyP1Review2 as p1-r26.

<!-- fr:journal kind=finding scope=plan id=earlier-round-27 created=2026-12-23T13:59:56+00:00 phase=1 state=open review_scope=in -->
### earlier-round-27 · finding [open] (reviewer: in scope) · an error listing one workspace's runs is not caught, so the whole listing exits 2 and hides the others (phase 1)

Raised by ReadyP1Review2 as p1-r27.

<!-- fr:journal kind=finding scope=plan id=earlier-round-28 created=2026-12-23T13:59:56+00:00 phase=1 state=open review_scope=in -->
### earlier-round-28 · finding [open] (reviewer: in scope) · a workspace record whose directory is gone hides its published run, which is neither a row nor named (phase 1)

Raised by ReadyP1Review2 as p1-r28.

<!-- fr:journal kind=finding scope=plan id=earlier-round-29 created=2026-12-23T13:59:56+00:00 phase=1 state=open review_scope=in -->
### earlier-round-29 · finding [open] (reviewer: in scope) · a run whose cursor is not published is never compared with its published feature, so here says yes over stale inputs (phase 1)

Raised by ReadyP1Review2 as p1-r29.

<!-- fr:journal kind=finding scope=plan id=earlier-round-30 created=2026-12-23T13:59:56+00:00 phase=1 state=open review_scope=in -->
### earlier-round-30 · finding [open] (reviewer: in scope) · a product branch that was never pushed is reported as newer unpublished state on this host (phase 1)

Raised by ReadyP1Review2 as p1-r30.

<!-- fr:journal kind=finding scope=plan id=earlier-round-31 created=2026-12-23T13:59:56+00:00 phase=1 state=open review_scope=in -->
### earlier-round-31 · finding [open] (reviewer: in scope) · one workspace record with an unparseable tracking reference makes RunSource.discover raise for the whole repo (phase 1)

Raised by ReadyP1Review2 as p1-r31.

<!-- fr:journal kind=finding scope=plan id=earlier-round-32 created=2026-12-23T13:59:56+00:00 phase=1 state=open review_scope=in -->
### earlier-round-32 · finding [open] (reviewer: in scope) · the merged-cursor test stays green when either filter that stops merged cursors being read is removed (phase 1)

Raised by ReadyP1Review2 as p1-r32.

<!-- fr:journal kind=finding scope=plan id=earlier-round-33 created=2026-12-23T13:59:56+00:00 phase=1 state=open review_scope=in -->
### earlier-round-33 · finding [open] (reviewer: in scope) · fr run ready passes the artifact migration gate, so it commits a migration in a workspace and exits 2 without a listing from a base clone with stale artifacts (phase 1)

Raised by ReadyP1Review3 as p1-r33.

<!-- fr:journal kind=finding scope=plan id=earlier-round-34 created=2026-12-23T13:59:56+00:00 phase=1 state=open review_scope=in -->
### earlier-round-34 · finding [open] (reviewer: in scope) · unpushed commits on a local branch with no workspace or record are ignored, so elsewhere says yes over newer state on this host (phase 1)

Raised by ReadyP1Review3 as p1-r34.

<!-- fr:journal kind=finding scope=plan id=earlier-round-35 created=2026-12-23T13:59:56+00:00 phase=1 state=open review_scope=in -->
### earlier-round-35 · finding [open] (reviewer: in scope) · the fetch recurses into submodules, so an unreachable submodule commit fails the whole listing and submodule refs move (phase 1)

Raised by ReadyP1Review3 as p1-r35.

<!-- fr:journal kind=finding scope=plan id=earlier-round-36 created=2026-12-23T13:59:56+00:00 phase=1 state=open review_scope=in -->
### earlier-round-36 · finding [open] (reviewer: in scope) · under repo an unpublished run whose workspace has another branch checked out is dropped with nothing named and exit 0 (phase 1)

Raised by ReadyP1Review3 as p1-r36.

<!-- fr:journal kind=finding scope=plan id=earlier-round-37 created=2026-12-23T13:59:56+00:00 phase=1 state=open review_scope=in -->
### earlier-round-37 · finding [open] (reviewer: in scope) · under repo a run whose workspace was migrated but not pushed is named unreadable because the origin still has it below the old root, so its ready ticket is not listed (phase 1)

Raised by ReadyP1Review4 as p1-r37.

<!-- fr:journal kind=finding scope=plan id=earlier-round-38 created=2026-12-23T13:59:56+00:00 phase=1 state=open review_scope=in -->
### earlier-round-38 · finding [open] (reviewer: in scope) · the landed check looks only below the new root, so while the default branch is still below the old one an archived run whose branch remains is named unreadable (phase 1)

Raised by ReadyP1Review4 as p1-r38.

<!-- fr:journal kind=finding scope=plan id=earlier-round-39 created=2026-12-23T13:59:56+00:00 phase=1 state=open review_scope=in -->
### earlier-round-39 · finding [open] (reviewer: in scope) · no test or scenario proves that schema-1 and paused runs are never offered, though the ready-tickets-source Verification line promises it (phase 1)

Raised by ReadyP1Review6 as p1-r39.

<!-- fr:journal kind=finding scope=plan id=earlier-round-40 created=2026-12-23T13:59:56+00:00 phase=1 state=open review_scope=in -->
### earlier-round-40 · finding [open] (reviewer: in scope) · no test proves that an old-layout placement branch or a missing default ref makes fr run ready exit 2 (R5) (phase 1)

Raised by ReadyP1Review7 as p1-r40.

<!-- fr:journal kind=finding scope=plan id=earlier-round-41 created=2026-12-23T13:59:56+00:00 phase=1 state=open review_scope=in -->
### earlier-round-41 · finding [open] (reviewer: in scope) · no test proves that RunSource does not keep a read over an unfinished local publication (R7) (phase 1)

Raised by ReadyP1Review7 as p1-r41.

<!-- fr:journal kind=finding scope=plan id=earlier-round-42 created=2026-12-23T13:59:56+00:00 phase=1 state=open review_scope=in -->
### earlier-round-42 · finding [open] (reviewer: in scope) · no test proves that uncommitted fr files in a repo workspace make elsewhere no (R3) (phase 1)

Raised by ReadyP1Review7 as p1-r42.

<!-- fr:journal kind=finding scope=plan id=earlier-round-43 created=2026-12-23T13:59:56+00:00 phase=1 state=open review_scope=in -->
### earlier-round-43 · finding [open] (reviewer: in scope) · no test reads the phase of the next ticket in the text output (R1) (phase 1)

Raised by ReadyP1Review7 as p1-r43.

<!-- fr:journal kind=review scope=plan id=p1-review created=2026-12-23T13:59:56+00:00 phase=1 -->
### p1-review · review · Phase 1 review: 43 findings, all fixed; the last round raised none (phase 1)

This round raised none. The earlier rounds raised 43, journaled as earlier-round-1 to earlier-round-43, all in scope and fixed with a test. A fix changes the code a review ticket covers, so each round was reissued to a fresh reviewer (ReadyP1Review, then 2 to 8). ReadyP1Review8 read the final code at ff299f2bf7; the engine code has not changed since a6cc6323e0, which reviewers 5 to 8 read without finding a wrong result.

<!-- fr:journal kind=decision scope=plan id=d-inputs-named-unreadable created=2026-12-23T13:59:56+00:00 phase=1 -->
### d-inputs-named-unreadable · decision · A run whose input is missing, unreadable or changed since issue is named unreadable, with exit 1 (phase 1)

Supersedes d-missing-input-row, which contradicted R5. Product code that moved is no input, so that run stays a row with its reason.

<!-- fr:journal kind=decision scope=plan id=d-draft-at-deliver created=2026-12-23T13:59:56+00:00 phase=1 -->
### d-draft-at-deliver · decision · The draft PR opens at deliver, not when the spec was committed (phase 1)

The batch brief asks for a draft as soon as the spec is committed. Before the first code commit the product branch equals main, and after it `fr pr create` refuses on a schema-2 run before deliver ("open the draft during delivery after publication"). The branch itself is pushed.

<!-- fr:journal kind=lens scope=plan id=lens-security-1 created=2026-12-23T13:59:56+00:00 phase=1 lens=security step=review-phase -->
### lens-security-1 · lens · The listing keeps protection marks of fr-config while it reads, beside executors in one process (phase 1)

<!-- fr:journal kind=finding scope=plan id=earlier-round-1-resolved created=2026-12-23T13:59:56+00:00 phase=1 state=fixed resolves=earlier-round-1 -->
### earlier-round-1-resolved · finding [fixed] · resolves earlier-round-1: --no-fetch still fetches fr-config and writes FETCH_HEAD: the fetched tip is recorded under the main checkout, not the workspace (phase 1)

fixed 5902e9f54b, 2bf2b52406 — `test_a_tip_the_command_fetched_is_not_fetched_again_from_another_worktree`, `test_no_fetch_reads_a_repos_own_workflow_without_a_fetch`, `test_a_command_that_fetched_the_tip_verifies_it_without_a_second_fetch`

<!-- fr:journal kind=finding scope=plan id=earlier-round-2-resolved created=2026-12-23T13:59:56+00:00 phase=1 state=fixed resolves=earlier-round-2 -->
### earlier-round-2-resolved · finding [fixed] · resolves earlier-round-2: a stealth run is never compared with published state or code, so here says yes when the workspace is behind (phase 1)

fixed 2bf2b52406 — edges `test_a_stealth_host_behind_its_code_or_its_tracking_branch_does_not_start`

<!-- fr:journal kind=finding scope=plan id=earlier-round-3-resolved created=2026-12-23T13:59:56+00:00 phase=1 state=fixed resolves=earlier-round-3 -->
### earlier-round-3-resolved · finding [fixed] · resolves earlier-round-3: a merged quiet run with an unparseable published cursor is listed as a live row and named unreadable (phase 1)

fixed 2bf2b52406 — edges `test_the_cursor_of_a_merged_feature_is_never_read`

<!-- fr:journal kind=finding scope=plan id=earlier-round-4-resolved created=2026-12-23T13:59:56+00:00 phase=1 state=fixed resolves=earlier-round-4 -->
### earlier-round-4-resolved · finding [fixed] · resolves earlier-round-4: every cursor ever pushed is migrated and parsed before the merge check, so cost grows with history (phase 1)

fixed 2bf2b52406 — edges `test_the_git_processes_follow_the_live_runs_never_the_merged_ones` (with the r3 test)

<!-- fr:journal kind=finding scope=plan id=earlier-round-5-resolved created=2026-12-23T13:59:56+00:00 phase=1 state=fixed resolves=earlier-round-5 -->
### earlier-round-5-resolved · finding [fixed] · resolves earlier-round-5: under repo a stacked workspace claims another branch's run and turns both its answers into a wrong no (phase 1)

fixed 2bf2b52406 — edges `test_a_workspace_stacked_on_a_branch_does_not_claim_its_run`

<!-- fr:journal kind=finding scope=plan id=earlier-round-6-resolved created=2026-12-23T13:59:56+00:00 phase=1 state=fixed resolves=earlier-round-6 -->
### earlier-round-6-resolved · finding [fixed] · resolves earlier-round-6: one unreadable cursor in a workspace hides that workspace's healthy runs (phase 1)

fixed 2bf2b52406 — edges `test_an_unreadable_cursor_hides_no_other_and_one_the_default_holds_is_not_named`

<!-- fr:journal kind=finding scope=plan id=earlier-round-7-resolved created=2026-12-23T13:59:56+00:00 phase=1 state=fixed resolves=earlier-round-7 -->
### earlier-round-7-resolved · finding [fixed] · resolves earlier-round-7: a git timeout in the fetch escapes as exit 1 with no message instead of exit 2 naming --no-fetch (phase 1)

fixed 2bf2b52406 — edges `test_a_fetch_that_never_ends_is_a_failed_fetch`, `test_a_git_that_does_not_answer_exits_two`

<!-- fr:journal kind=finding scope=plan id=earlier-round-8-resolved created=2026-12-23T13:59:56+00:00 phase=1 state=fixed resolves=earlier-round-8 -->
### earlier-round-8-resolved · finding [fixed] · resolves earlier-round-8: a missing or changed input is an ordinary row with exit 0, against R5 (phase 1)

fixed 2bf2b52406, scenario ca366c2935 — edges `test_a_missing_or_changed_input_names_the_run_and_moved_code_does_not`, `test_an_input_that_is_missing_or_moved_is_said_beside_the_unit`

<!-- fr:journal kind=finding scope=plan id=earlier-round-9-resolved created=2026-12-23T13:59:56+00:00 phase=1 state=fixed resolves=earlier-round-9 -->
### earlier-round-9-resolved · finding [fixed] · resolves earlier-round-9: a forge client that cannot be built is read as nothing merged, with the reason dropped (phase 1)

fixed 2bf2b52406 — edges `test_a_forge_that_cannot_be_asked_is_not_a_repo_without_one`

<!-- fr:journal kind=finding scope=plan id=earlier-round-10-resolved created=2026-12-23T13:59:56+00:00 phase=1 state=fixed resolves=earlier-round-10 -->
### earlier-round-10-resolved · finding [fixed] · resolves earlier-round-10: RunSource never learns of a failed tracking fetch, so it offers and keeps a stale stealth run (phase 1)

fixed 2bf2b52406 — `test_a_stealth_run_is_not_offered_while_its_tracking_repo_does_not_answer`

<!-- fr:journal kind=finding scope=plan id=earlier-round-11-resolved created=2026-12-23T13:59:56+00:00 phase=1 state=fixed resolves=earlier-round-11 -->
### earlier-round-11-resolved · finding [fixed] · resolves earlier-round-11: the RunSource digest omits the stealth configuration clone (phase 1)

fixed 2bf2b52406 — `test_the_stealth_configuration_and_a_missing_clone_are_part_of_the_digest`

<!-- fr:journal kind=finding scope=plan id=earlier-round-12-resolved created=2026-12-23T13:59:56+00:00 phase=1 state=fixed resolves=earlier-round-12 -->
### earlier-round-12-resolved · finding [fixed] · resolves earlier-round-12: RunSource neither records fetched tips nor forgets protection answers, so a read can fetch and protection stays cached (phase 1)

fixed 2bf2b52406 — `test_a_read_asks_the_protection_again_and_fetches_nothing_itself`

<!-- fr:journal kind=finding scope=plan id=earlier-round-13-resolved created=2026-12-23T13:59:56+00:00 phase=1 state=fixed resolves=earlier-round-13 -->
### earlier-round-13-resolved · finding [fixed] · resolves earlier-round-13: withheld reasons and manifest come from the stale local cursor when the published unit is shown (phase 1)

fixed 2bf2b52406 — edges `test_the_row_of_a_host_behind_is_the_published_state_throughout`

<!-- fr:journal kind=finding scope=plan id=earlier-round-14-resolved created=2026-12-23T13:59:56+00:00 phase=1 state=fixed resolves=earlier-round-14 -->
### earlier-round-14-resolved · finding [fixed] · resolves earlier-round-14: undecided rows lose the station and withheld reasons and show a delivered run as a row (phase 1)

fixed 2bf2b52406 — edges `test_a_run_no_source_decides_keeps_its_station_and_what_withholds_it`, `test_a_finished_run_whose_code_was_never_pushed_is_delivered`

<!-- fr:journal kind=finding scope=plan id=earlier-round-15-resolved created=2026-12-23T13:59:56+00:00 phase=1 state=fixed resolves=earlier-round-15 -->
### earlier-round-15-resolved · finding [fixed] · resolves earlier-round-15: under repo runs are keyed by id alone, so a live run sharing an id with another branch vanishes (phase 1)

fixed 2bf2b52406 — edges `test_two_live_runs_of_one_id_are_both_named_and_one_landing_frees_the_other`

<!-- fr:journal kind=finding scope=plan id=earlier-round-16-resolved created=2026-12-23T13:59:56+00:00 phase=1 state=fixed resolves=earlier-round-16 -->
### earlier-round-16-resolved · finding [fixed] · resolves earlier-round-16: a stale tracking ref that conflicts with a new branch name makes every fetch exit 2 (phase 1)

fixed 2bf2b52406 — edges `test_a_stale_ref_blocks_only_the_branch_it_stands_in_the_way_of`, `test_a_blocked_branch_is_named_with_its_remedy_and_exits_one`

<!-- fr:journal kind=finding scope=plan id=earlier-round-17-resolved created=2026-12-23T13:59:56+00:00 phase=1 state=fixed resolves=earlier-round-17 -->
### earlier-round-17-resolved · finding [fixed] · resolves earlier-round-17: git processes grow per run (323 for four runs) where batched reads would do (phase 1)

fixed 2bf2b52406 — edges `test_the_git_processes_follow_the_live_runs_never_the_merged_ones` (0 per merged feature, 13 per live run with a workspace, was 37)

<!-- fr:journal kind=finding scope=plan id=earlier-round-18-resolved created=2026-12-23T13:59:56+00:00 phase=1 state=fixed resolves=earlier-round-18 -->
### earlier-round-18-resolved · finding [fixed] · resolves earlier-round-18: a stealth run whose pushed feature has no claim yet is dropped silently (phase 1)

fixed 2bf2b52406 — edges `test_a_stealth_run_whose_pushed_feature_has_no_claim_yet_is_kept`

<!-- fr:journal kind=finding scope=plan id=earlier-round-19-resolved created=2026-12-23T13:59:56+00:00 phase=1 state=fixed resolves=earlier-round-19 -->
### earlier-round-19-resolved · finding [fixed] · resolves earlier-round-19: one missing stealth tracking clone makes RunSource.discover raise for the whole repo (phase 1)

fixed 2bf2b52406 — `test_the_stealth_configuration_and_a_missing_clone_are_part_of_the_digest`

<!-- fr:journal kind=finding scope=plan id=earlier-round-20-resolved created=2026-12-23T13:59:56+00:00 phase=1 state=fixed resolves=earlier-round-20 -->
### earlier-round-20-resolved · finding [fixed] · resolves earlier-round-20: checkout() runs git outside project's error handling, so status --json now crashes on a git failure (phase 1)

fixed 2bf2b52406 — `test_a_git_that_does_not_answer_is_a_refused_read`

<!-- fr:journal kind=finding scope=plan id=earlier-round-21-resolved created=2026-12-23T13:59:56+00:00 phase=1 state=fixed resolves=earlier-round-21 -->
### earlier-round-21-resolved · finding [fixed] · resolves earlier-round-21: quiet discovery now reports an unknown plan before the shallow-history refusal (phase 1)

fixed c2b5197218 — `test_discovery_refuses_a_shallow_history_before_it_looks_for_the_plan`

<!-- fr:journal kind=finding scope=plan id=earlier-round-22-resolved created=2026-12-23T13:59:56+00:00 phase=1 state=fixed resolves=earlier-round-22 -->
### earlier-round-22-resolved · finding [fixed] · resolves earlier-round-22: no tests for stealth behind or unreachable, diverged, --no-fetch with a repo workflow, stacked workspaces, an unbuilt forge or a merged unreadable cursor (phase 1)

fixed 2bf2b52406 — the tests above, plus edges `test_both_sides_moved_starts_nowhere` and `test_a_tracking_repo_that_does_not_answer_names_its_workspace`

<!-- fr:journal kind=finding scope=plan id=earlier-round-23-resolved created=2026-12-23T13:59:56+00:00 phase=1 state=fixed resolves=earlier-round-23 -->
### earlier-round-23-resolved · finding [fixed] · resolves earlier-round-23: tips marked as fetched outlive the listing, so a later executor in the process skips the fetch and the origin check and can run a stale or unreviewed workflow (phase 1)

fixed 6be4569745 — `test_an_executor_after_a_read_fetches_and_checks_the_configuration_again`, `test_a_settled_tip_still_checks_the_origin`, `test_a_settled_tip_is_not_fetched_again_from_another_worktree_of_the_repo`

<!-- fr:journal kind=finding scope=plan id=earlier-round-24-resolved created=2026-12-23T13:59:56+00:00 phase=1 state=fixed resolves=earlier-round-24 -->
### earlier-round-24-resolved · finding [fixed] · resolves earlier-round-24: RunSource leaves one fr-artifacts copy of the placement branch per tip when the fr checkout is missing, unconverted or detached (phase 1)

fixed 6be4569745 (helper in 3407a9fd3e) — `test_polling_leaves_no_copy_and_nothing_remembered_of_one` (missing `fr` checkout only; the unconverted and off-branch cases use the same code but have no test)

<!-- fr:journal kind=finding scope=plan id=earlier-round-25-resolved created=2026-12-23T13:59:56+00:00 phase=1 state=fixed resolves=earlier-round-25 -->
### earlier-round-25-resolved · finding [fixed] · resolves earlier-round-25: a detached or switched workspace, or a missing fr checkout, makes a healthy published run unreadable because unmet covers more than inputs (phase 1)

fixed 3407a9fd3e, 6be4569745 — `test_neither_the_checkout_nor_its_origin_is_an_input`, `test_a_workspace_that_is_not_at_its_run_leaves_the_published_answer`

<!-- fr:journal kind=finding scope=plan id=earlier-round-26-resolved created=2026-12-23T13:59:56+00:00 phase=1 state=fixed resolves=earlier-round-26 -->
### earlier-round-26-resolved · finding [fixed] · resolves earlier-round-26: a failed read of the forge's branch rules is not transient, so RunSource keeps the empty read after the forge recovers (phase 1)

fixed 6be4569745 — `test_a_read_of_the_rules_that_failed_is_not_kept`, `test_a_git_that_did_not_finish_is_not_kept`

<!-- fr:journal kind=finding scope=plan id=earlier-round-27-resolved created=2026-12-23T13:59:56+00:00 phase=1 state=fixed resolves=earlier-round-27 -->
### earlier-round-27-resolved · finding [fixed] · resolves earlier-round-27: an error listing one workspace's runs is not caught, so the whole listing exits 2 and hides the others (phase 1)

fixed 6be4569745 — `test_a_workspace_whose_runs_cannot_be_listed_hides_no_other`, `test_under_repo_a_workspace_whose_runs_cannot_be_listed_hides_no_other`

<!-- fr:journal kind=finding scope=plan id=earlier-round-28-resolved created=2026-12-23T13:59:56+00:00 phase=1 state=fixed resolves=earlier-round-28 -->
### earlier-round-28-resolved · finding [fixed] · resolves earlier-round-28: a workspace record whose directory is gone hides its published run, which is neither a row nor named (phase 1)

fixed 6be4569745 — `test_unreadable_runs_are_named_and_the_others_kept`

<!-- fr:journal kind=finding scope=plan id=earlier-round-29-resolved created=2026-12-23T13:59:56+00:00 phase=1 state=fixed resolves=earlier-round-29 -->
### earlier-round-29-resolved · finding [fixed] · resolves earlier-round-29: a run whose cursor is not published is never compared with its published feature, so here says yes over stale inputs (phase 1)

fixed 6be4569745 — `test_an_unpublished_run_whose_published_feature_moved_does_not_start_here`. `here` says "both changed", not BEHIND as the review proposed, because the unpushed cursor is a local change (spec R3).

<!-- fr:journal kind=finding scope=plan id=earlier-round-30-resolved created=2026-12-23T13:59:56+00:00 phase=1 state=fixed resolves=earlier-round-30 -->
### earlier-round-30-resolved · finding [fixed] · resolves earlier-round-30: a product branch that was never pushed is reported as newer unpublished state on this host (phase 1)

fixed 6be4569745 — `test_a_product_branch_that_was_never_pushed_is_no_newer_state`

<!-- fr:journal kind=finding scope=plan id=earlier-round-31-resolved created=2026-12-23T13:59:56+00:00 phase=1 state=fixed resolves=earlier-round-31 -->
### earlier-round-31-resolved · finding [fixed] · resolves earlier-round-31: one workspace record with an unparseable tracking reference makes RunSource.discover raise for the whole repo (phase 1)

fixed 6be4569745 — `test_a_record_whose_tracking_branch_cannot_be_parsed_stops_no_read`

<!-- fr:journal kind=finding scope=plan id=earlier-round-32-resolved created=2026-12-23T13:59:56+00:00 phase=1 state=fixed resolves=earlier-round-32 -->
### earlier-round-32-resolved · finding [fixed] · resolves earlier-round-32: the merged-cursor test stays green when either filter that stops merged cursors being read is removed (phase 1)

fixed 6be4569745 — `test_the_cursor_of_a_merged_feature_is_never_read`. It fails when either host-side filter is removed. The filter in `published.py` was redundant, so I deleted it.

<!-- fr:journal kind=finding scope=plan id=earlier-round-33-resolved created=2026-12-23T13:59:56+00:00 phase=1 state=fixed resolves=earlier-round-33 -->
### earlier-round-33-resolved · finding [fixed] · resolves earlier-round-33: fr run ready passes the artifact migration gate, so it commits a migration in a workspace and exits 2 without a listing from a base clone with stale artifacts (phase 1)

fixed c6e5ce18b0 — `test_stale_artifacts_are_listed_and_never_migrated` (runs without `FR_SKIP_MIGRATION`; also `test_every_other_run_verb_still_meets_the_gate`, `test_a_checkout_below_only_the_old_root_is_refused`)

<!-- fr:journal kind=finding scope=plan id=earlier-round-34-resolved created=2026-12-23T13:59:56+00:00 phase=1 state=fixed resolves=earlier-round-34 -->
### earlier-round-34-resolved · finding [fixed] · resolves earlier-round-34: unpushed commits on a local branch with no workspace or record are ignored, so elsewhere says yes over newer state on this host (phase 1)

fixed dd21260a45 — `test_unpushed_commits_of_a_branch_with_no_workspace_or_record_are_newer_state`

<!-- fr:journal kind=finding scope=plan id=earlier-round-35-resolved created=2026-12-23T13:59:56+00:00 phase=1 state=fixed resolves=earlier-round-35 -->
### earlier-round-35-resolved · finding [fixed] · resolves earlier-round-35: the fetch recurses into submodules, so an unreachable submodule commit fails the whole listing and submodule refs move (phase 1)

fixed d3dec8b3a2 — `test_the_fetch_never_enters_a_submodule[origin|tracking]`

<!-- fr:journal kind=finding scope=plan id=earlier-round-36-resolved created=2026-12-23T13:59:56+00:00 phase=1 state=fixed resolves=earlier-round-36 -->
### earlier-round-36-resolved · finding [fixed] · resolves earlier-round-36: under repo an unpublished run whose workspace has another branch checked out is dropped with nothing named and exit 0 (phase 1)

fixed dd21260a45 — `test_under_repo_an_unpublished_run_whose_workspace_moved_away_is_listed[origin/main|feat/book]`, `test_a_workspace_of_no_run_that_has_another_branch_is_named[repo|quiet|stealth]`

<!-- fr:journal kind=finding scope=plan id=earlier-round-37-resolved created=2026-12-23T13:59:56+00:00 phase=1 state=fixed resolves=earlier-round-37 -->
### earlier-round-37-resolved · finding [fixed] · resolves earlier-round-37: under repo a run whose workspace was migrated but not pushed is named unreadable because the origin still has it below the old root, so its ready ticket is not listed (phase 1)

fixed a6cc6323e0 — test_under_repo_a_run_renamed_here_and_not_pushed_is_its_workspaces

<!-- fr:journal kind=finding scope=plan id=earlier-round-38-resolved created=2026-12-23T13:59:56+00:00 phase=1 state=fixed resolves=earlier-round-38 -->
### earlier-round-38-resolved · finding [fixed] · resolves earlier-round-38: the landed check looks only below the new root, so while the default branch is still below the old one an archived run whose branch remains is named unreadable (phase 1)

fixed a6cc6323e0 — test_under_repo_a_run_landed_when_the_default_holds_its_cursor

<!-- fr:journal kind=finding scope=plan id=earlier-round-39-resolved created=2026-12-23T13:59:56+00:00 phase=1 state=fixed resolves=earlier-round-39 -->
### earlier-round-39-resolved · finding [fixed] · resolves earlier-round-39: no test or scenario proves that schema-1 and paused runs are never offered, though the ready-tickets-source Verification line promises it (phase 1)

fixed 0a005faf7a — test_a_ready_run_of_a_schema_1_workflow_is_never_offered, test_a_paused_run_is_never_offered and the scenario

<!-- fr:journal kind=finding scope=plan id=earlier-round-40-resolved created=2026-12-23T13:59:56+00:00 phase=1 state=fixed resolves=earlier-round-40 -->
### earlier-round-40-resolved · finding [fixed] · resolves earlier-round-40: no test proves that an old-layout placement branch or a missing default ref makes fr run ready exit 2 (R5) (phase 1)

fixed ff299f2bf7 — test_a_placement_branch_in_the_old_layout_exits_two, test_under_repo_an_origin_with_no_default_ref_exits_two

<!-- fr:journal kind=finding scope=plan id=earlier-round-41-resolved created=2026-12-23T13:59:56+00:00 phase=1 state=fixed resolves=earlier-round-41 -->
### earlier-round-41-resolved · finding [fixed] · resolves earlier-round-41: no test proves that RunSource does not keep a read over an unfinished local publication (R7) (phase 1)

fixed ff299f2bf7 — test_a_read_over_an_unfinished_publication_is_not_kept

<!-- fr:journal kind=finding scope=plan id=earlier-round-42-resolved created=2026-12-23T13:59:56+00:00 phase=1 state=fixed resolves=earlier-round-42 -->
### earlier-round-42-resolved · finding [fixed] · resolves earlier-round-42: no test proves that uncommitted fr files in a repo workspace make elsewhere no (R3) (phase 1)

fixed ff299f2bf7 — test_under_repo_an_uncommitted_fr_file_here_is_newer_state

<!-- fr:journal kind=finding scope=plan id=earlier-round-43-resolved created=2026-12-23T13:59:56+00:00 phase=1 state=fixed resolves=earlier-round-43 -->
### earlier-round-43-resolved · finding [fixed] · resolves earlier-round-43: no test reads the phase of the next ticket in the text output (R1) (phase 1)

fixed ff299f2bf7 — test_the_text_names_the_phase_of_the_next_ticket

<!-- fr:journal kind=finding scope=plan id=f-unreadable-paths-resolved created=2026-12-23T13:59:56+00:00 phase=1 state=fixed resolves=f-unreadable-paths -->
### f-unreadable-paths-resolved · finding [fixed] · resolves f-unreadable-paths: An Unreadable reason can carry a host path outside the checkout and main (e.g. the fr-config worktree in an unknown-workflow message) (phase 1)

fixed 2bf2b52406 — test_a_reason_holds_no_path_of_this_host

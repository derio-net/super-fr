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

<!-- fr:journal kind=finding scope=plan id=lens-round-1 created=2026-12-23T21:05:07+00:00 state=open review_scope=in -->
### lens-round-1 · finding [open] (reviewer: in scope) · workflow-shapes.md:208 says the CLI-entry gate may migrate first for every `fr run` verb, but this change exempts `fr run ready` (also fr-devops-gate.md:311, ops.md:358)

Raised by LensDocs1 as l-docs-accuracy-r1.

<!-- fr:journal kind=finding scope=plan id=lens-round-2 created=2026-12-23T21:05:07+00:00 state=open review_scope=in -->
### lens-round-2 · finding [open] (reviewer: in scope) · dispatch-lifecycle.md:145,173-176 promises every live run and a published row when the workspace directory is gone, but a stealth run is listed only from a readable workspace on this host

Raised by LensDocs1 as l-docs-accuracy-r2.

<!-- fr:journal kind=finding scope=plan id=lens-round-3 created=2026-12-23T21:05:07+00:00 state=open review_scope=in -->
### lens-round-3 · finding [open] (reviewer: in scope) · dispatch-lifecycle.md:177 says a never-published run is listed from the workspace's local branch, which holds under `repo` only; under quiet it is read from this host's `fr` checkout

Raised by LensDocs1 as l-docs-accuracy-r3.

<!-- fr:journal kind=finding scope=plan id=lens-round-4 created=2026-12-23T21:05:07+00:00 state=open review_scope=in -->
### lens-round-4 · finding [open] (reviewer: in scope) · forge_of reads a failed bare-git origin lookup (foreign-owned checkout) as "no forge", so a squash-merged run stays listed as live and the unread forge is never named

Raised by LensErrors1 as l-errors-r1.

<!-- fr:journal kind=finding scope=plan id=lens-round-5 created=2026-12-23T21:05:07+00:00 state=open review_scope=in -->
### lens-round-5 · finding [open] (reviewer: in scope) · judge drops a git timeout from _compare when the workspace is already unusable, so the listing is not transient and RunSource keeps an empty read after git recovers

Raised by LensErrors1 as l-errors-r2.

<!-- fr:journal kind=finding scope=plan id=lens-round-6 created=2026-12-23T21:05:07+00:00 state=open review_scope=in -->
### lens-round-6 · finding [open] (reviewer: in scope) · A pushed branch named HEAD is fetched through the origin/HEAD symref and moves origin/main to the attacker's commit, so .fr/ops.yaml is read from it

Raised by LensSecurity1 as l-security-r1.

<!-- fr:journal kind=finding scope=plan id=lens-round-7 created=2026-12-23T21:05:07+00:00 state=open review_scope=in -->
### lens-round-7 · finding [open] (reviewer: in scope) · Branch names with Unicode separators are split by splitlines()/split(): one replaces another run's product tip, others stop the listing or block every feat/* run

Raised by LensSecurity1 as l-security-r2.

<!-- fr:journal kind=finding scope=plan id=lens-round-8 created=2026-12-23T21:05:07+00:00 state=open review_scope=in -->
### lens-round-8 · finding [open] (reviewer: in scope) · One pushed cursor that makes the YAML loader raise KeyError or RecursionError crashes the whole listing and RunSource

Raised by LensSecurity1 as l-security-r3.

<!-- fr:journal kind=finding scope=plan id=lens-round-9 created=2026-12-23T21:05:07+00:00 state=open review_scope=in -->
### lens-round-9 · finding [open] (reviewer: in scope) · Run file names from pushed branches are printed unescaped, so they can send terminal sequences or forge lines in the text listing

Raised by LensSecurity1 as l-security-r4.

<!-- fr:journal kind=finding scope=plan id=lens-round-10 created=2026-12-23T21:05:07+00:00 state=open review_scope=in -->
### lens-round-10 · finding [open] (reviewer: in scope) · A settled fr-config tip is not compared with the SHA ls-remote gave, so on a case-insensitive disk a pushed FR-CONFIG can be read as the reviewed configuration

Raised by LensSecurity1 as l-security-r5.

<!-- fr:journal kind=finding scope=plan id=lens-round-11 created=2026-12-23T21:05:07+00:00 state=open review_scope=in -->
### lens-round-11 · finding [open] (reviewer: in scope) · no test proves that a run with no workspace whose branch is gone from the origin cannot start elsewhere (R3, R8)

Raised by LensTests1 as l-tests-r1.

<!-- fr:journal kind=finding scope=plan id=lens-round-12 created=2026-12-23T21:05:07+00:00 state=open review_scope=in -->
### lens-round-12 · finding [open] (reviewer: in scope) · no test proves that a newer cursor in the fr checkout of a host with no workspace makes elsewhere no (R3)

Raised by LensTests1 as l-tests-r2.

<!-- fr:journal kind=finding scope=plan id=lens-round-13 created=2026-12-23T21:05:07+00:00 state=open review_scope=in -->
### lens-round-13 · finding [open] (reviewer: in scope) · no test proves that a repo workspace behind the origin's branch cannot start here and shows the published ticket (R3)

Raised by LensTests1 as l-tests-r3.

<!-- fr:journal kind=finding scope=plan id=lens-round-14 created=2026-12-23T21:05:07+00:00 state=open review_scope=in -->
### lens-round-14 · finding [open] (reviewer: in scope) · no test proves that another feature's push to the placement branch leaves this run's answers alone (R3)

Raised by LensTests1 as l-tests-r4.

<!-- fr:journal kind=finding scope=plan id=lens-round-15 created=2026-12-23T21:05:07+00:00 state=open review_scope=in -->
### lens-round-15 · finding [open] (reviewer: in scope) · no test proves that the fetch accepts a rewritten branch instead of exiting 2 (R8)

Raised by LensTests1 as l-tests-r5.

<!-- fr:journal kind=finding scope=plan id=lens-round-16 created=2026-12-23T21:05:07+00:00 state=open review_scope=in -->
### lens-round-16 · finding [open] (reviewer: in scope) · no test proves that RunSource reads again after an uncommitted fr file changes in a repo workspace, or changes a second time (R7)

Raised by LensTests1 as l-tests-r6.

<!-- fr:journal kind=finding scope=plan id=lens-round-17 created=2026-12-23T21:05:07+00:00 state=open review_scope=in -->
### lens-round-17 · finding [open] (reviewer: in scope) · no test proves that RunSource reads again when only a stealth tracking ref moves (R7)

Raised by LensTests1 as l-tests-r7.

<!-- fr:journal kind=finding scope=plan id=lens-round-18 created=2026-12-23T21:05:07+00:00 state=open review_scope=in -->
### lens-round-18 · finding [open] (reviewer: in scope) · no test proves that other hosts' runs on a shared tracking branch are not listed (R1)

Raised by LensTests1 as l-tests-r8.

<!-- fr:journal kind=finding scope=plan id=lens-round-19 created=2026-12-23T21:05:07+00:00 state=open review_scope=in -->
### lens-round-19 · finding [open] (reviewer: in scope) · RunSource returns the list it keeps, so a caller that empties it gets no offers from the next read; untested (R7)

Raised by LensTests1 as l-tests-r9.

<!-- fr:journal kind=finding scope=plan id=lens-round-20 created=2026-12-23T21:05:07+00:00 state=open review_scope=in -->
### lens-round-20 · finding [open] (reviewer: in scope) · fr-exit-gates.md:236-237 still says fr may first migrate stale files "as for every `fr run` command", but this change exempts `fr run ready`; the fourth place of l-docs-accuracy-r1

Raised by LensDocs2 as l-docs-accuracy-r4.

<!-- fr:journal kind=finding scope=plan id=lens-round-21 created=2026-12-23T21:05:07+00:00 state=open review_scope=in -->
### lens-round-21 · finding [open] (reviewer: in scope) · refresh drops git's stderr when a fetch exits 1, so a leftover ref lock on the default branch, fr or fr-config exits 2 on every run with "it moved meanwhile, run the command again" and never names the cause

Raised by LensErrors2 as l-errors-r3.

<!-- fr:journal kind=finding scope=plan id=lens-round-22 created=2026-12-23T21:05:07+00:00 state=open review_scope=in -->
### lens-round-22 · finding [open] (reviewer: in scope) · On a disk that ignores case, a pushed FR or FR-CONFIG fetched by plain git shadows the packed ref: the refresh accepts it by for-each-ref while the listing reads the attacker's commit by name, replacing another run's ticket

Raised by LensSecurity2 as l-security-r6.

<!-- fr:journal kind=finding scope=plan id=lens-round-23 created=2026-12-23T21:05:07+00:00 state=open review_scope=in -->
### lens-round-23 · finding [open] (reviewer: in scope) · Ticket terms in a pushed cursor are checked by name and not by value, so a date, bytes, mixed keys, a huge integer or a self-referencing list crashes the whole listing and RunSource

Raised by LensSecurity2 as l-security-r7.

<!-- fr:journal kind=finding scope=plan id=lens-round-24 created=2026-12-23T21:05:07+00:00 state=open review_scope=in -->
### lens-round-24 · finding [open] (reviewer: in scope) · A pushed cursor of a few hundred bytes with nested YAML aliases or merges takes time exponential in its depth and stalls the whole listing

Raised by LensSecurity2 as l-security-r8.

<!-- fr:journal kind=finding scope=plan id=lens-round-25 created=2026-12-23T21:05:07+00:00 state=open review_scope=in -->
### lens-round-25 · finding [open] (reviewer: in scope) · no test proves that the printed `git update-ref -d` command quotes a pushed branch name and is left out when cleaning the name would make it name another ref (R5, R8)

Raised by LensTests2 as l-tests-r10.

<!-- fr:journal kind=finding scope=plan id=lens-round-26 created=2026-12-23T21:05:07+00:00 state=open review_scope=in -->
### lens-round-26 · finding [open] (reviewer: in scope) · on a case-ignoring disk a branch stored under another's spelling (feat/book beside Feat/other, or fr after FR) is refused on every run with "it moved meanwhile, run the command again", which never helps and names no cause or remedy; for fr the whole listing exits 2

Raised by LensErrors3 as l-errors-r4.

<!-- fr:journal kind=finding scope=plan id=lens-round-27 created=2026-12-23T21:05:07+00:00 state=open review_scope=in -->
### lens-round-27 · finding [open] (reviewer: in scope) · On a disk that ignores case, a pushed feat/BOOK hides the packed feat/book, and publication reads the workspace's branch by name, so the listing wrongly says that run cannot start elsewhere

Raised by LensSecurity3 as l-security-r9.

<!-- fr:journal kind=finding scope=plan id=lens-round-28 created=2026-12-23T21:05:07+00:00 state=open review_scope=in -->
### lens-round-28 · finding [open] (reviewer: in scope) · A pushed cursor holding a long base-60 integer (1:1:1:...) passes the node bound and takes time quadratic in its length, so a push of under a kilobyte compressed stalls the whole listing and RunSource

Raised by LensSecurity3 as l-security-r10.

<!-- fr:journal kind=finding scope=plan id=lens-round-29 created=2026-12-23T21:05:07+00:00 state=open review_scope=in -->
### lens-round-29 · finding [open] (reviewer: in scope) · no test proves that a long string repeated by aliases counts by its length towards the YAML bound, so one small pushed cursor could stall the listing of every other run (R5)

Raised by LensTests3 as l-tests-r11.

<!-- fr:journal kind=finding scope=plan id=lens-round-30 created=2026-12-23T21:05:07+00:00 state=open review_scope=in -->
### lens-round-30 · finding [open] (reviewer: in scope) · dispatch-lifecycle.md:201 says --no-fetch reads the last fetch, but a fetched branch git lists in another spelling (feat/y as Feat/y) is found only with a fetch, so --no-fetch calls it not on the origin (model.py:217)

Raised by LensDocs4 as l-docs-accuracy-r5.

<!-- fr:journal kind=finding scope=plan id=lens-round-31 created=2026-12-23T21:05:07+00:00 state=open review_scope=in -->
### lens-round-31 · finding [open] (reviewer: in scope) · on a case-ignoring disk where the origin has two names differing only in case (FR and fr, FR-CONFIG and fr-config, Feat/Book and feat/book), one packed and the other loose, the widened _hidden repair writes the other branch's commit into the good ref: every other listing exits 2, or loses the run, and origin/fr or origin/fr-config is left at that commit

Raised by LensErrors4 as l-errors-r5.

<!-- fr:journal kind=finding scope=plan id=lens-round-32 created=2026-12-23T21:05:07+00:00 state=open review_scope=in -->
### lens-round-32 · finding [open] (reviewer: in scope) · Under repo, a 5.5 KB push of one branch whose runs folder names one 190 KB YAML blob 2,000 times is parsed once per name at about 2.6 s each, which stalls the listing and RunSource for every run; no bound covers a branch as a whole

Raised by LensSecurity4 as l-security-r11.

<!-- fr:journal kind=finding scope=plan id=lens-round-33 created=2026-12-23T21:05:07+00:00 state=open review_scope=in -->
### lens-round-33 · finding [open] (reviewer: in scope) · no test proves that the size limit on a branch's cursors leaves out those the default branch already holds, so counting them would hide every published run of a mature repo project

Raised by LensTests4 as l-tests-r12.

<!-- fr:journal kind=finding scope=plan id=lens-round-34 created=2026-12-23T21:05:07+00:00 state=open review_scope=in -->
### lens-round-34 · finding [open] (reviewer: in scope) · Under repo, each run of a pushed branch copies that branch's whole artifact folder again with no bound on files or bytes: a 23 KB push held the listing for 149 s, and a 6 KB push took 5.2 GB of memory and 1.9 GB of temporary disk

Raised by LensSecurity5 as l-security-r12.

<!-- fr:journal kind=finding scope=plan id=lens-round-35 created=2026-12-23T21:05:07+00:00 state=open review_scope=in -->
### lens-round-35 · finding [open] (reviewer: in scope) · Every cursor blob of every branch is read into memory before the per-branch budget is checked, so a 126 KB push of ten 100 MB blobs took the listing to 4.5 GB before the branch was refused

Raised by LensSecurity5 as l-security-r13.

<!-- fr:journal kind=finding scope=plan id=lens-round-36 created=2026-12-23T21:05:07+00:00 state=open review_scope=in -->
### lens-round-36 · finding [open] (reviewer: in scope) · The budget counts characters and not cursors, and the orphan check rebuilds a set for each cursor, so 100,000 names of one 9-character blob took 109 s and each extra ref to a 40,000-name commit added about 27 s

Raised by LensSecurity5 as l-security-r14.

<!-- fr:journal kind=finding scope=plan id=lens-round-37 created=2026-12-23T21:05:07+00:00 state=open review_scope=in -->
### lens-round-37 · finding [open] (reviewer: in scope) · no test proves that the live rule asks the forge for a strict merge read, so a squash-merged run whose merge the forge reports without a commit would be listed as ready to start instead of named (R4, R5)

Raised by LensTests5 as l-tests-r13.

<!-- fr:journal kind=finding scope=plan id=lens-round-38 created=2026-12-23T21:05:07+00:00 state=open review_scope=in -->
### lens-round-38 · finding [open] (reviewer: in scope) · The copy lists a branch's whole tree into memory before its file limit is checked, and lists it again for every run: a 2 KB push of nested trees took the listing to 5.0 GB

Raised by LensSecurity6 as l-security-r15.

<!-- fr:journal kind=finding scope=plan id=lens-round-39 created=2026-12-23T21:05:07+00:00 state=open review_scope=in -->
### lens-round-39 · finding [open] (reviewer: in scope) · The runs tree of every ref is read and held separately before the cursor limit applies: one 101 KB push of 200 refs to a 40,000-name tree took the listing to 2.6 GB, growing with each ref

Raised by LensSecurity6 as l-security-r16.

<!-- fr:journal kind=finding scope=plan id=lens-round-40 created=2026-12-23T21:05:07+00:00 state=open review_scope=in -->
### lens-round-40 · finding [open] (reviewer: in scope) · The copy limit counts files and bytes but not directories: 500 names of one 400-deep chain made 200,000 directories in 57 s, and the limit admits 20,000 names

Raised by LensSecurity6 as l-security-r17.

<!-- fr:journal kind=finding scope=plan id=lens-round-41 created=2026-12-23T21:05:07+00:00 state=open review_scope=in -->
### lens-round-41 · finding [open] (reviewer: in scope) · Parsing is bounded per load but not per branch, and each run parses the same plan and workflow again: a 1.5 KB push with one run of a 99-phase plan held the listing for 237 s, and up to 200 runs are admitted

Raised by LensSecurity6 as l-security-r18.

<!-- fr:journal kind=finding scope=plan id=lens-round-42 created=2026-12-23T21:05:07+00:00 state=open review_scope=in -->
### lens-round-42 · finding [open] (reviewer: in scope) · no test proves that a kept copy serves only its own branch and feature, so a key without them would name every other published quiet run unreadable instead of ready elsewhere (R5)

Raised by LensTests6 as l-tests-r14.

<!-- fr:journal kind=finding scope=plan id=lens-round-43 created=2026-12-23T21:05:07+00:00 state=open review_scope=in -->
### lens-round-43 · finding [open] (reviewer: in scope) · plan-model.md:57 says a plan file is refused past 100,000 YAML nodes; the code now refuses past 30,000 (yamlio.py:25)

Raised by LensDocs7 as l-docs-accuracy-r6.

<!-- fr:journal kind=finding scope=plan id=lens-round-44 created=2026-12-23T21:05:07+00:00 state=open review_scope=in -->
### lens-round-44 · finding [open] (reviewer: in scope) · `_git_upto` raises a git timeout with no cause, so it is not transient and `RunSource` keeps the read that lost the run: the Router is not offered it again until something else moves

Raised by LensErrors7 as l-errors-r6.

<!-- fr:journal kind=finding scope=plan id=lens-round-45 created=2026-12-23T21:05:07+00:00 state=open review_scope=in -->
### lens-round-45 · finding [open] (reviewer: in scope) · One pushed branch with a file about 1,500 directories deep makes the copy's recursive mkdir raise RecursionError on Linux, which is no READ_ERRORS: the whole listing ends in a traceback, with no run listed and the branch not named

Raised by LensSecurity7 as l-security-r19.

<!-- fr:journal kind=finding scope=plan id=lens-round-46 created=2026-12-23T21:05:07+00:00 state=open review_scope=in -->
### lens-round-46 · finding [open] (reviewer: in scope) · a published copy whose `git ls-tree` times out is refused as not transient, so RunSource keeps the read and does not offer the run until something moves; no test covers a timeout or a failure of `_git_upto`

Raised by LensTests7 as l-tests-r15.

<!-- fr:journal kind=finding scope=plan id=lens-round-47 created=2026-12-23T21:05:07+00:00 state=open review_scope=in -->
### lens-round-47 · finding [open] (reviewer: in scope) · no test proves that a run skipped by the 60-second branch limit is transient, so without the flag RunSource would keep a read that never judged it

Raised by LensTests7 as l-tests-r16.

<!-- fr:journal kind=finding scope=plan id=lens-round-48 created=2026-12-23T21:05:07+00:00 state=open review_scope=in -->
### lens-round-48 · finding [open] (reviewer: in scope) · One pushed branch's workflow, verification, ops or followup file raises RecursionError or KeyError while its run is judged, which is no READ_ERRORS: the whole listing and RunSource end in a traceback, with no run listed and the branch not named

Raised by LensSecurity8 as l-security-r21.

<!-- fr:journal kind=finding scope=plan id=lens-round-49 created=2026-12-23T21:05:07+00:00 state=open review_scope=in -->
### lens-round-49 · finding [open] (reviewer: in scope) · parse_strategy loads a pushed verification file with plain safe_load and prints its schema value in full: a 402-byte alias file took the listing to 478 MB and 4.4 s for one run, about nine times more per further level

Raised by LensSecurity8 as l-security-r22.

<!-- fr:journal kind=review scope=plan id=lens-review created=2026-12-23T21:05:07+00:00 -->
### lens-review · review · Lens review: 49 findings in the earlier rounds, all fixed; the last round raised three out of scope and none in scope

Lenses docs-accuracy, errors, security and tests, each with a fresh reviewer per round, because a fix changes the code a review ticket covers. The earlier rounds' findings are journaled as lens-round-1 to lens-round-49. The last round: LensDocs9, LensErrors9, LensSecurity9 and LensTests9.

<!-- fr:journal kind=finding scope=plan id=l-security-r20 created=2026-12-23T21:05:07+00:00 state=open review_scope=out -->
### l-security-r20 · finding [open] (reviewer: out of scope) · code_tree reads a pushed branch's whole ls-tree into memory with no limit

fr/run/code_tree.py. Nested trees outside the artifact roots (10^7 paths) took the listing to 4.0 GB and 7 s for one run. Hash the listing as a stream, with a size limit.

<!-- fr:journal kind=finding scope=plan id=l-security-r23 created=2026-12-23T21:05:07+00:00 state=open review_scope=out -->
### l-security-r23 · finding [open] (reviewer: out of scope) · ops/load.py composes a pushed ops.yaml with plain yaml.compose before the bounded load_foreign

4 MB of text took the listing to 695 MB and 13.9 s; only the 200 MB copy limit caps it. Call _safe_load before _compose, and bound the text of a step block.

<!-- fr:journal kind=finding scope=plan id=l-security-r24 created=2026-12-23T21:05:07+00:00 state=open review_scope=out -->
### l-security-r24 · finding [open] (reviewer: out of scope) · Deleting a hostile branch at the origin does not undo its cost on a host that fetched it

The leftover tracking ref is still read and judged under repo (6.8 s after deletion), and a run id it reuses stays refused, by name, until the ref is removed by hand. When the refresh knows the origin's branches, skip origin refs it does not list.

<!-- fr:journal kind=decision scope=plan id=d-listing-cost created=2026-12-23T21:05:07+00:00 -->
### d-listing-cost · decision · What a hostile branch may cost the listing is bounded per branch, not driven to nothing

Under `repo` anyone who can push a branch decides what the listing reads. Cursors, copied files, YAML size and judging time are bounded per branch, and a branch or run past a bound is named. The spec asks for no more, so further cost findings are out of scope and become issues (l-security-r20, r23, r24). The cost ends when the branch is deleted and, on a host that fetched it, its tracking ref too.

<!-- fr:journal kind=finding scope=plan id=lens-round-1-resolved created=2026-12-23T21:05:07+00:00 state=fixed resolves=lens-round-1 -->
### lens-round-1-resolved · finding [fixed] · resolves lens-round-1: workflow-shapes.md:208 says the CLI-entry gate may migrate first for every `fr run` verb, but this change exempts `fr run ready` (also fr-devops-gate.md:311, ops.md:358)

fixed 531cb75042 — no test; `fr docs check` clean (also `fr-devops-gate.md`, `ops.md`)

<!-- fr:journal kind=finding scope=plan id=lens-round-2-resolved created=2026-12-23T21:05:07+00:00 state=fixed resolves=lens-round-2 -->
### lens-round-2-resolved · finding [fixed] · resolves lens-round-2: dispatch-lifecycle.md:145,173-176 promises every live run and a published row when the workspace directory is gone, but a stealth run is listed only from a readable workspace on this host

fixed 531cb75042 — no test; `fr docs check` clean

<!-- fr:journal kind=finding scope=plan id=lens-round-3-resolved created=2026-12-23T21:05:07+00:00 state=fixed resolves=lens-round-3 -->
### lens-round-3-resolved · finding [fixed] · resolves lens-round-3: dispatch-lifecycle.md:177 says a never-published run is listed from the workspace's local branch, which holds under `repo` only; under quiet it is read from this host's `fr` checkout

fixed 531cb75042 — no test; `fr docs check` clean (both notes done too: `covers:` and the `cli.md` stamp)

<!-- fr:journal kind=finding scope=plan id=lens-round-4-resolved created=2026-12-23T21:05:07+00:00 state=fixed resolves=lens-round-4 -->
### lens-round-4-resolved · finding [fixed] · resolves lens-round-4: forge_of reads a failed bare-git origin lookup (foreign-owned checkout) as "no forge", so a squash-merged run stays listed as live and the unread forge is never named

fixed e7712e4a50 — `test_a_checkout_another_user_owns_is_not_a_repo_without_a_forge`

<!-- fr:journal kind=finding scope=plan id=lens-round-5-resolved created=2026-12-23T21:05:07+00:00 state=fixed resolves=lens-round-5 -->
### lens-round-5-resolved · finding [fixed] · resolves lens-round-5: judge drops a git timeout from _compare when the workspace is already unusable, so the listing is not transient and RunSource keeps an empty read after git recovers

fixed e7712e4a50 — `test_a_git_that_did_not_finish_is_named_beside_an_unusable_workspace`, `test_a_published_state_a_slow_git_hid_is_not_kept`. The run keeps its row and the timeout is named beside it; I did not re-raise.

<!-- fr:journal kind=finding scope=plan id=lens-round-6-resolved created=2026-12-23T21:05:07+00:00 state=fixed resolves=lens-round-6 -->
### lens-round-6-resolved · finding [fixed] · resolves lens-round-6: A pushed branch named HEAD is fetched through the origin/HEAD symref and moves origin/main to the attacker's commit, so .fr/ops.yaml is read from it

fixed b019fa1fd4 — `test_a_branch_named_head_is_named_and_moves_no_other_ref` (`HEAD`, `head`, `HEAD/x`), `test_no_fetched_branch_moves_a_ref_through_a_symbolic_one`

<!-- fr:journal kind=finding scope=plan id=lens-round-7-resolved created=2026-12-23T21:05:07+00:00 state=fixed resolves=lens-round-7 -->
### lens-round-7-resolved · finding [fixed] · resolves lens-round-7: Branch names with Unicode separators are split by splitlines()/split(): one replaces another run's product tip, others stop the listing or block every feat/* run

fixed b019fa1fd4 — `test_a_separator_of_another_alphabet_in_a_branch_name_forges_no_ref`

<!-- fr:journal kind=finding scope=plan id=lens-round-8-resolved created=2026-12-23T21:05:07+00:00 state=fixed resolves=lens-round-8 -->
### lens-round-8-resolved · finding [fixed] · resolves lens-round-8: One pushed cursor that makes the YAML loader raise KeyError or RecursionError crashes the whole listing and RunSource

fixed b019fa1fd4 — `test_a_cursor_that_breaks_the_yaml_loader_is_one_unreadable_run`, `test_no_text_makes_the_cursor_parser_raise_anything_else`

<!-- fr:journal kind=finding scope=plan id=lens-round-9-resolved created=2026-12-23T21:05:07+00:00 state=fixed resolves=lens-round-9 -->
### lens-round-9-resolved · finding [fixed] · resolves lens-round-9: Run file names from pushed branches are printed unescaped, so they can send terminal sequences or forge lines in the text listing

fixed b019fa1fd4 — `test_a_run_file_name_sends_the_terminal_nothing`

<!-- fr:journal kind=finding scope=plan id=lens-round-10-resolved created=2026-12-23T21:05:07+00:00 state=fixed resolves=lens-round-10 -->
### lens-round-10-resolved · finding [fixed] · resolves lens-round-10: A settled fr-config tip is not compared with the SHA ls-remote gave, so on a case-insensitive disk a pushed FR-CONFIG can be read as the reviewed configuration

fixed b019fa1fd4 — `test_a_ref_fr_reads_from_that_is_not_what_the_origin_reported_refuses` (`fr-config`, `fr`, `main`: exit 2), `test_a_product_ref_that_is_not_what_the_origin_reported_is_named`, `test_a_tracking_tip_is_settled_only_when_it_is_what_its_origin_reported`

<!-- fr:journal kind=finding scope=plan id=lens-round-11-resolved created=2026-12-23T21:05:07+00:00 state=fixed resolves=lens-round-11 -->
### lens-round-11-resolved · finding [fixed] · resolves lens-round-11: no test proves that a run with no workspace whose branch is gone from the origin cannot start elsewhere (R3, R8)

fixed b35582b1ea — `test_a_run_whose_branch_the_origin_dropped_cannot_start_elsewhere` (r1 to r8 each failed under the reviewer's mutation; code restored)

<!-- fr:journal kind=finding scope=plan id=lens-round-12-resolved created=2026-12-23T21:05:07+00:00 state=fixed resolves=lens-round-12 -->
### lens-round-12-resolved · finding [fixed] · resolves lens-round-12: no test proves that a newer cursor in the fr checkout of a host with no workspace makes elsewhere no (R3)

fixed b35582b1ea — `test_a_newer_cursor_of_a_host_with_no_workspace_is_newer_state`

<!-- fr:journal kind=finding scope=plan id=lens-round-13-resolved created=2026-12-23T21:05:07+00:00 state=fixed resolves=lens-round-13 -->
### lens-round-13-resolved · finding [fixed] · resolves lens-round-13: no test proves that a repo workspace behind the origin's branch cannot start here and shows the published ticket (R3)

fixed b35582b1ea — `test_under_repo_a_workspace_behind_the_origins_branch_does_not_start`

<!-- fr:journal kind=finding scope=plan id=lens-round-14-resolved created=2026-12-23T21:05:07+00:00 state=fixed resolves=lens-round-14 -->
### lens-round-14-resolved · finding [fixed] · resolves lens-round-14: no test proves that another feature's push to the placement branch leaves this run's answers alone (R3)

fixed b35582b1ea — `test_another_features_push_leaves_a_runs_answers_alone`

<!-- fr:journal kind=finding scope=plan id=lens-round-15-resolved created=2026-12-23T21:05:07+00:00 state=fixed resolves=lens-round-15 -->
### lens-round-15-resolved · finding [fixed] · resolves lens-round-15: no test proves that the fetch accepts a rewritten branch instead of exiting 2 (R8)

fixed b35582b1ea — `test_a_rewritten_branch_is_fetched`

<!-- fr:journal kind=finding scope=plan id=lens-round-16-resolved created=2026-12-23T21:05:07+00:00 state=fixed resolves=lens-round-16 -->
### lens-round-16-resolved · finding [fixed] · resolves lens-round-16: no test proves that RunSource reads again after an uncommitted fr file changes in a repo workspace, or changes a second time (R7)

fixed b35582b1ea — `test_an_uncommitted_cursor_under_repo_is_read_again`, `test_a_second_edit_of_an_uncommitted_file_is_read_again`

<!-- fr:journal kind=finding scope=plan id=lens-round-17-resolved created=2026-12-23T21:05:07+00:00 state=fixed resolves=lens-round-17 -->
### lens-round-17-resolved · finding [fixed] · resolves lens-round-17: no test proves that RunSource reads again when only a stealth tracking ref moves (R7)

fixed b35582b1ea — `test_a_push_to_the_tracking_branch_alone_is_read_again`

<!-- fr:journal kind=finding scope=plan id=lens-round-18-resolved created=2026-12-23T21:05:07+00:00 state=fixed resolves=lens-round-18 -->
### lens-round-18-resolved · finding [fixed] · resolves lens-round-18: no test proves that other hosts' runs on a shared tracking branch are not listed (R1)

fixed b35582b1ea — `test_another_hosts_run_on_a_shared_tracking_branch_is_not_listed`

<!-- fr:journal kind=finding scope=plan id=lens-round-19-resolved created=2026-12-23T21:05:07+00:00 state=fixed resolves=lens-round-19 -->
### lens-round-19-resolved · finding [fixed] · resolves lens-round-19: RunSource returns the list it keeps, so a caller that empties it gets no offers from the next read; untested (R7)

fixed b35582b1ea — `test_a_caller_that_empties_an_answer_changes_no_later_one`

<!-- fr:journal kind=finding scope=plan id=lens-round-20-resolved created=2026-12-23T21:05:07+00:00 state=fixed resolves=lens-round-20 -->
### lens-round-20-resolved · finding [fixed] · resolves lens-round-20: fr-exit-gates.md:236-237 still says fr may first migrate stale files "as for every `fr run` command", but this change exempts `fr run ready`; the fourth place of l-docs-accuracy-r1

fixed db000cc1c9 — docs/explainers/fr-exit-gates.md; `fr docs check` clean

<!-- fr:journal kind=finding scope=plan id=lens-round-21-resolved created=2026-12-23T21:05:07+00:00 state=fixed resolves=lens-round-21 -->
### lens-round-21-resolved · finding [fixed] · resolves lens-round-21: refresh drops git's stderr when a fetch exits 1, so a leftover ref lock on the default branch, fr or fr-config exits 2 on every run with "it moved meanwhile, run the command again" and never names the cause

fixed db000cc1c9 — `test_a_ref_git_cannot_store_is_named_with_gits_own_reason`

<!-- fr:journal kind=finding scope=plan id=lens-round-22-resolved created=2026-12-23T21:05:07+00:00 state=fixed resolves=lens-round-22 -->
### lens-round-22-resolved · finding [fixed] · resolves lens-round-22: On a disk that ignores case, a pushed FR or FR-CONFIG fetched by plain git shadows the packed ref: the refresh accepts it by for-each-ref while the listing reads the attacker's commit by name, replacing another run's ticket

fixed eae9bb10dd — `test_a_ref_read_by_name_is_held_only_as_its_name_reads`. `fr`, `fr-config` and the default branch are now also read by name, in one `cat-file --batch-check`. A hidden ref is put back with a compare-and-swap `update-ref`, because a fetch alone leaves it hidden. If it still doesn't match, the listing refuses.

<!-- fr:journal kind=finding scope=plan id=lens-round-23-resolved created=2026-12-23T21:05:07+00:00 state=fixed resolves=lens-round-23 -->
### lens-round-23-resolved · finding [fixed] · resolves lens-round-23: Ticket terms in a pushed cursor are checked by name and not by value, so a date, bytes, mixed keys, a huge integer or a self-referencing list crashes the whole listing and RunSource

fixed 09c071dab5 — `test_a_ticket_fr_did_not_write_is_one_unreadable_run`. The terms of all 267 current `run.yaml` files at `origin/fr` pass.

<!-- fr:journal kind=finding scope=plan id=lens-round-24-resolved created=2026-12-23T21:05:07+00:00 state=fixed resolves=lens-round-24 -->
### lens-round-24-resolved · finding [fixed] · resolves lens-round-24: A pushed cursor of a few hundred bytes with nested YAML aliases or merges takes time exponential in its depth and stalls the whole listing

fixed 75dcafee42 — `test_a_text_that_expands_past_the_bound_is_never_constructed`, `test_a_structure_that_contains_itself_is_refused`. The bound is 100,000 nodes, about 35 times the largest YAML file at `origin/fr` (2,878). None of the 3,031 YAML files there is refused.

<!-- fr:journal kind=finding scope=plan id=lens-round-25-resolved created=2026-12-23T21:05:07+00:00 state=fixed resolves=lens-round-25 -->
### lens-round-25-resolved · finding [fixed] · resolves lens-round-25: no test proves that the printed `git update-ref -d` command quotes a pushed branch name and is left out when cleaning the name would make it name another ref (R5, R8)

fixed db000cc1c9 — `test_the_remedy_for_a_stale_ref_does_what_it_says_and_no_more`

<!-- fr:journal kind=finding scope=plan id=lens-round-26-resolved created=2026-12-23T21:05:07+00:00 state=fixed resolves=lens-round-26 -->
### lens-round-26-resolved · finding [fixed] · resolves lens-round-26: on a case-ignoring disk a branch stored under another's spelling (feat/book beside Feat/other, or fr after FR) is refused on every run with "it moved meanwhile, run the command again", which never helps and names no cause or remedy; for fr the whole listing exits 2

fixed 191a0ecc64 — `test_a_branch_stored_in_another_spelling_is_read_as_its_own`

<!-- fr:journal kind=finding scope=plan id=lens-round-27-resolved created=2026-12-23T21:05:07+00:00 state=fixed resolves=lens-round-27 -->
### lens-round-27-resolved · finding [fixed] · resolves lens-round-27: On a disk that ignores case, a pushed feat/BOOK hides the packed feat/book, and publication reads the workspace's branch by name, so the listing wrongly says that run cannot start elsewhere

fixed a336937480 — `test_a_branch_with_a_twin_in_another_case_overwrites_no_ref`, `test_a_run_branch_hidden_by_another_spelling_is_read_as_the_origin_has_it`

<!-- fr:journal kind=finding scope=plan id=lens-round-28-resolved created=2026-12-23T21:05:07+00:00 state=fixed resolves=lens-round-28 -->
### lens-round-28-resolved · finding [fixed] · resolves lens-round-28: A pushed cursor holding a long base-60 integer (1:1:1:...) passes the node bound and takes time quadratic in its length, so a push of under a kilobyte compressed stalls the whole listing and RunSource

fixed 191a0ecc64 — `test_a_long_number_in_base_60_is_refused_and_a_long_text_is_not`

<!-- fr:journal kind=finding scope=plan id=lens-round-29-resolved created=2026-12-23T21:05:07+00:00 state=fixed resolves=lens-round-29 -->
### lens-round-29-resolved · finding [fixed] · resolves lens-round-29: no test proves that a long string repeated by aliases counts by its length towards the YAML bound, so one small pushed cursor could stall the listing of every other run (R5)

fixed 191a0ecc64 — `test_a_long_text_repeated_by_aliases_weighs_its_length`

<!-- fr:journal kind=finding scope=plan id=lens-round-30-resolved created=2026-12-23T21:05:07+00:00 state=fixed resolves=lens-round-30 -->
### lens-round-30-resolved · finding [fixed] · resolves lens-round-30: dispatch-lifecycle.md:201 says --no-fetch reads the last fetch, but a fetched branch git lists in another spelling (feat/y as Feat/y) is found only with a fetch, so --no-fetch calls it not on the origin (model.py:217)

fixed a336937480 — docs/reference/dispatch-lifecycle.md states the limit of --no-fetch; `fr docs check` clean

<!-- fr:journal kind=finding scope=plan id=lens-round-31-resolved created=2026-12-23T21:05:07+00:00 state=fixed resolves=lens-round-31 -->
### lens-round-31-resolved · finding [fixed] · resolves lens-round-31: on a case-ignoring disk where the origin has two names differing only in case (FR and fr, FR-CONFIG and fr-config, Feat/Book and feat/book), one packed and the other loose, the widened _hidden repair writes the other branch's commit into the good ref: every other listing exits 2, or loses the run, and origin/fr or origin/fr-config is left at that commit

fixed a336937480 — `test_a_branch_with_a_twin_in_another_case_overwrites_no_ref`, `test_a_branch_git_stops_the_whole_fetch_at_stops_no_other`

<!-- fr:journal kind=finding scope=plan id=lens-round-32-resolved created=2026-12-23T21:05:07+00:00 state=fixed resolves=lens-round-32 -->
### lens-round-32-resolved · finding [fixed] · resolves lens-round-32: Under repo, a 5.5 KB push of one branch whose runs folder names one 190 KB YAML blob 2,000 times is parsed once per name at about 2.6 s each, which stalls the listing and RunSource for every run; no bound covers a branch as a whole

fixed cc577f999c — `test_a_branch_of_a_thousand_cursors_is_named_and_none_is_parsed`

<!-- fr:journal kind=finding scope=plan id=lens-round-33-resolved created=2026-12-23T21:05:07+00:00 state=fixed resolves=lens-round-33 -->
### lens-round-33-resolved · finding [fixed] · resolves lens-round-33: no test proves that the size limit on a branch's cursors leaves out those the default branch already holds, so counting them would hide every published run of a mature repo project

fixed 63fc96bd71 — `test_the_finished_cursors_a_branch_got_from_the_default_count_for_nothing`

<!-- fr:journal kind=finding scope=plan id=lens-round-34-resolved created=2026-12-23T21:05:07+00:00 state=fixed resolves=lens-round-34 -->
### lens-round-34-resolved · finding [fixed] · resolves lens-round-34: Under repo, each run of a pushed branch copies that branch's whole artifact folder again with no bound on files or bytes: a 23 KB push held the listing for 149 s, and a 6 KB push took 5.2 GB of memory and 1.9 GB of temporary disk

fixed 32e9317e1e — `test_a_branch_is_copied_once_for_all_its_runs_and_never_past_its_limit`

<!-- fr:journal kind=finding scope=plan id=lens-round-35-resolved created=2026-12-23T21:05:07+00:00 state=fixed resolves=lens-round-35 -->
### lens-round-35-resolved · finding [fixed] · resolves lens-round-35: Every cursor blob of every branch is read into memory before the per-branch budget is checked, so a 126 KB push of ten 100 MB blobs took the listing to 4.5 GB before the branch was refused

fixed 32e9317e1e — `test_a_branch_of_too_many_cursors_is_named_and_none_is_read`

<!-- fr:journal kind=finding scope=plan id=lens-round-36-resolved created=2026-12-23T21:05:07+00:00 state=fixed resolves=lens-round-36 -->
### lens-round-36-resolved · finding [fixed] · resolves lens-round-36: The budget counts characters and not cursors, and the orphan check rebuilds a set for each cursor, so 100,000 names of one 9-character blob took 109 s and each extra ref to a 40,000-name commit added about 27 s

fixed 32e9317e1e — `test_a_branch_of_too_many_cursors_is_named_and_none_is_read` (201 cursors of one short text)

<!-- fr:journal kind=finding scope=plan id=lens-round-37-resolved created=2026-12-23T21:05:07+00:00 state=fixed resolves=lens-round-37 -->
### lens-round-37-resolved · finding [fixed] · resolves lens-round-37: no test proves that the live rule asks the forge for a strict merge read, so a squash-merged run whose merge the forge reports without a commit would be listed as ready to start instead of named (R4, R5)

fixed 9ff68b171b — `test_a_merge_the_forge_gives_no_commit_of_is_named_and_offers_nothing`

<!-- fr:journal kind=finding scope=plan id=lens-round-38-resolved created=2026-12-23T21:05:07+00:00 state=fixed resolves=lens-round-38 -->
### lens-round-38-resolved · finding [fixed] · resolves lens-round-38: The copy lists a branch's whole tree into memory before its file limit is checked, and lists it again for every run: a 2 KB push of nested trees took the listing to 5.0 GB

fixed 22d077ac71 — `test_a_tree_or_a_folder_past_what_is_read_is_named_before_it_is_held`

<!-- fr:journal kind=finding scope=plan id=lens-round-39-resolved created=2026-12-23T21:05:07+00:00 state=fixed resolves=lens-round-39 -->
### lens-round-39-resolved · finding [fixed] · resolves lens-round-39: The runs tree of every ref is read and held separately before the cursor limit applies: one 101 KB push of 200 refs to a 40,000-name tree took the listing to 2.6 GB, growing with each ref

fixed 22d077ac71 — `test_a_tree_or_a_folder_past_what_is_read_is_named_before_it_is_held`

<!-- fr:journal kind=finding scope=plan id=lens-round-40-resolved created=2026-12-23T21:05:07+00:00 state=fixed resolves=lens-round-40 -->
### lens-round-40-resolved · finding [fixed] · resolves lens-round-40: The copy limit counts files and bytes but not directories: 500 names of one 400-deep chain made 200,000 directories in 57 s, and the limit admits 20,000 names

fixed 22d077ac71 — `test_a_tree_or_a_folder_past_what_is_read_is_named_before_it_is_held`

<!-- fr:journal kind=finding scope=plan id=lens-round-41-resolved created=2026-12-23T21:05:07+00:00 state=fixed resolves=lens-round-41 -->
### lens-round-41-resolved · finding [fixed] · resolves lens-round-41: Parsing is bounded per load but not per branch, and each run parses the same plan and workflow again: a 1.5 KB push with one run of a 99-phase plan held the listing for 237 s, and up to 200 runs are admitted

fixed 22d077ac71 — `test_a_branch_that_takes_too_long_to_judge_leaves_the_others_their_turn`; a text may expand to 30,000 nodes, not 100,000. One run may still take a minute or two to judge, which is decided (d-listing-cost)

<!-- fr:journal kind=finding scope=plan id=lens-round-42-resolved created=2026-12-23T21:05:07+00:00 state=fixed resolves=lens-round-42 -->
### lens-round-42-resolved · finding [fixed] · resolves lens-round-42: no test proves that a kept copy serves only its own branch and feature, so a key without them would name every other published quiet run unreadable instead of ready elsewhere (R5)

fixed 5a54688119 — `test_two_published_runs_are_each_decided_over_their_own_feature`

<!-- fr:journal kind=finding scope=plan id=lens-round-43-resolved created=2026-12-23T21:05:07+00:00 state=fixed resolves=lens-round-43 -->
### lens-round-43-resolved · finding [fixed] · resolves lens-round-43: plan-model.md:57 says a plan file is refused past 100,000 YAML nodes; the code now refuses past 30,000 (yamlio.py:25)

fixed bc2a179f85 — docs/reference/plan-model.md; `fr docs check` clean

<!-- fr:journal kind=finding scope=plan id=lens-round-44-resolved created=2026-12-23T21:05:07+00:00 state=fixed resolves=lens-round-44 -->
### lens-round-44-resolved · finding [fixed] · resolves lens-round-44: `_git_upto` raises a git timeout with no cause, so it is not transient and `RunSource` keeps the read that lost the run: the Router is not offered it again until something else moves

fixed bc2a179f85 — `test_a_copy_git_does_not_list_is_named_and_a_slow_git_is_asked_again`

<!-- fr:journal kind=finding scope=plan id=lens-round-45-resolved created=2026-12-23T21:05:07+00:00 state=fixed resolves=lens-round-45 -->
### lens-round-45-resolved · finding [fixed] · resolves lens-round-45: One pushed branch with a file about 1,500 directories deep makes the copy's recursive mkdir raise RecursionError on Linux, which is no READ_ERRORS: the whole listing ends in a traceback, with no run listed and the branch not named

fixed bc2a179f85 — `test_a_file_too_many_folders_deep_makes_its_branch_alone_unreadable`

<!-- fr:journal kind=finding scope=plan id=lens-round-46-resolved created=2026-12-23T21:05:07+00:00 state=fixed resolves=lens-round-46 -->
### lens-round-46-resolved · finding [fixed] · resolves lens-round-46: a published copy whose `git ls-tree` times out is refused as not transient, so RunSource keeps the read and does not offer the run until something moves; no test covers a timeout or a failure of `_git_upto`

fixed bc2a179f85 — `test_a_copy_git_does_not_list_is_named_and_a_slow_git_is_asked_again`

<!-- fr:journal kind=finding scope=plan id=lens-round-47-resolved created=2026-12-23T21:05:07+00:00 state=fixed resolves=lens-round-47 -->
### lens-round-47-resolved · finding [fixed] · resolves lens-round-47: no test proves that a run skipped by the 60-second branch limit is transient, so without the flag RunSource would keep a read that never judged it

fixed bc2a179f85 — `test_a_branch_that_takes_too_long_to_judge_leaves_the_others_their_turn` asserts it

<!-- fr:journal kind=finding scope=plan id=lens-round-48-resolved created=2026-12-23T21:05:07+00:00 state=fixed resolves=lens-round-48 -->
### lens-round-48-resolved · finding [fixed] · resolves lens-round-48: One pushed branch's workflow, verification, ops or followup file raises RecursionError or KeyError while its run is judged, which is no READ_ERRORS: the whole listing and RunSource end in a traceback, with no run listed and the branch not named

fixed abaa85d91e — `test_a_pushed_file_that_breaks_the_decision_makes_its_run_alone_unreadable`

<!-- fr:journal kind=finding scope=plan id=lens-round-49-resolved created=2026-12-23T21:05:07+00:00 state=fixed resolves=lens-round-49 -->
### lens-round-49-resolved · finding [fixed] · resolves lens-round-49: parse_strategy loads a pushed verification file with plain safe_load and prints its schema value in full: a 402-byte alias file took the listing to 478 MB and 4.4 s for one run, about nine times more per further level

fixed abaa85d91e — a verification file is read by `load_foreign`, which bounds it

<!-- fr:journal kind=finding scope=plan id=l-security-r20-resolved created=2026-12-23T21:05:07+00:00 state=open resolves=l-security-r20 out_of_scope=true -->
### l-security-r20-resolved · finding [out-of-scope] · resolves l-security-r20: code_tree reads a pushed branch's whole ls-tree into memory with no limit

Cost only, in code this change does not touch; the listing's other bounds hold (d-listing-cost).

<!-- fr:journal kind=finding scope=plan id=l-security-r23-resolved created=2026-12-23T21:05:07+00:00 state=open resolves=l-security-r23 out_of_scope=true -->
### l-security-r23-resolved · finding [out-of-scope] · resolves l-security-r23: ops/load.py composes a pushed ops.yaml with plain yaml.compose before the bounded load_foreign

Cost only, capped by the copy limit and by the 60 seconds a branch may take (d-listing-cost).

<!-- fr:journal kind=finding scope=plan id=l-security-r24-resolved created=2026-12-23T21:05:07+00:00 state=open resolves=l-security-r24 out_of_scope=true -->
### l-security-r24-resolved · finding [out-of-scope] · resolves l-security-r24: Deleting a hostile branch at the origin does not undo its cost on a host that fetched it

Cost, and a refusal that names both runs; no wrong answer (d-listing-cost).

<!-- fr:journal kind=finding scope=plan id=l-security-r20-resolved-2 created=2026-12-23T21:20:46+00:00 state=open resolves=l-security-r20 tracked_by=https://github.com/derio-net/super-fr/issues/2210 -->
### l-security-r20-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2210] · resolves l-security-r20: code_tree reads a pushed branch's whole ls-tree into memory with no limit

Filed at deliver as https://github.com/derio-net/super-fr/issues/2210.

<!-- fr:journal kind=finding scope=plan id=l-security-r23-resolved-2 created=2026-12-23T21:20:46+00:00 state=open resolves=l-security-r23 tracked_by=https://github.com/derio-net/super-fr/issues/2211 -->
### l-security-r23-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2211] · resolves l-security-r23: ops/load.py composes a pushed ops.yaml with plain yaml.compose before the bounded load_foreign

Filed at deliver as https://github.com/derio-net/super-fr/issues/2211.

<!-- fr:journal kind=finding scope=plan id=l-security-r24-resolved-2 created=2026-12-23T21:20:46+00:00 state=open resolves=l-security-r24 tracked_by=https://github.com/derio-net/super-fr/issues/2212 -->
### l-security-r24-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2212] · resolves l-security-r24: Deleting a hostile branch at the origin does not undo its cost on a host that fetched it

Filed at deliver as https://github.com/derio-net/super-fr/issues/2212.

<!-- fr:journal kind=review scope=plan id=merge-main-11-2-0 created=2026-12-24T08:27:05+00:00 -->
### merge-main-11-2-0 · review · The merge of origin/main v11.2.0 (#2199) reviewed: no findings

After delivery, 011b15e8c0 merged 2d2aa2f127 into the branch at t150's request. Conflicts in the artifact-versioning rule, three docs pages' stamps and test_migration_trigger.py were resolved keeping both sides; the mirrors were regenerated by the sync scripts. MergeReview1, an independent reviewer, read the resolutions, the files git merged alone and the interactions with station bindings (fetched tip, tracking refs, tokens, runner facts): nothing to fix. The run stays delivered: supersede refuses to carry review proof over changed product code and reopen-debug is for fix runs, so the merge is a commit after deliver.

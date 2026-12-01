<!-- fr:journal-schema=4 -->
# Journal: 2026-11-30-queue-followups-2

<!-- fr:journal kind=discovery scope=plan id=p1-overlap-case-unreachable created=2026-12-01T00:00:15+00:00 phase=1 -->
### p1-overlap-case-unreachable · discovery · Batch lowercases member ids, so the overlap repo-name case was already blind (phase 1)

Batch.model_validate lowercases ids, so repo_name is lowercase for any loaded batch; the R11 test cannot be red through the model and passes before the fix. The .lower() comparison stays as a guard, and batch_repo() also compares lowercase only.

<!-- fr:journal kind=discovery scope=plan id=p1-default-admit-test-green-first created=2026-12-01T00:00:15+00:00 phase=1 -->
### p1-default-admit-test-green-first · discovery · The delivered-PR admit test was green before the change (phase 1)

The drive-cmd fake clone serves any path, so test_a_defaulted_driver_admits_a_delivered_pr passes with or without the resolved default; the build_driver and policy tests carry the red-to-green.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t1 created=2026-12-01T00:00:15+00:00 phase=1 -->
### no-refactor-p1-t1 · discovery · no-refactor-because P1.T1 (phase 1)

a one-line comparison and a fragment; nothing to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t2 created=2026-12-01T00:00:15+00:00 phase=1 -->
### no-refactor-p1-t2 · discovery · no-refactor-because P1.T2 (phase 1)

default_clone was written beside checkout_map from the start (the command module is at its line budget); nothing left to tidy

<!-- fr:journal kind=review scope=plan id=p1-review created=2026-12-01T00:03:02+00:00 phase=1 -->
### p1-review · review · Phase 1 review: no correctness bugs against R1-R3; three test/wording findings, one out of scope (phase 1)

Independent reviewer (claude-sonnet-5-5) read the phase 1 diff against R1-R3 and R11. Verified default_clone scoping, case handling, caller tolerance of the None-free map, docs and mirrors.

<!-- fr:journal kind=finding scope=plan id=p1-r1 created=2026-12-01T00:03:02+00:00 phase=1 state=open review_scope=in -->
### p1-r1 · finding [open] (reviewer: in scope) · test_wave_overlap case-blind test passed without the fix (Batch lowercases ids on load); R11 had no real regression test (phase 1)

tests/unit/test_wave_overlap.py:213

<!-- fr:journal kind=finding scope=plan id=p1-r2 created=2026-12-01T00:03:02+00:00 phase=1 state=open review_scope=in -->
### p1-r2 · finding [open] (reviewer: in scope) · delivered-PR admit test not shown to fail without the default clone (phase 1)

tests/unit/test_triage_default_checkout.py:84

<!-- fr:journal kind=finding scope=plan id=p1-r3 created=2026-12-01T00:03:02+00:00 phase=1 state=open review_scope=in -->
### p1-r3 · finding [open] (reviewer: in scope) · default_clone refusal read 'has origin not a forge repo, not X' and that branch was untested (phase 1)

packages/fr/src/fr/triage/checkouts.py default_clone

<!-- fr:journal kind=finding scope=plan id=p1-r4 created=2026-12-01T00:03:02+00:00 phase=1 state=open review_scope=out -->
### p1-r4 · finding [open] (reviewer: out of scope) · triage_batch_cmd resolves _default_toplevel a second time for the loop-command notice (phase 1)

triage_batch_cmd.py:2937; redundant and harmless

<!-- fr:journal kind=finding scope=plan id=p1-r1-resolved created=2026-12-01T00:03:02+00:00 phase=1 state=fixed resolves=p1-r1 -->
### p1-r1-resolved · finding [fixed] · resolves p1-r1: test_wave_overlap case-blind test passed without the fix (Batch lowercases ids on load); R11 had no real regression test (phase 1)

test_repo_names_differing_only_in_case_still_overlap builds a batch whose repo_name keeps its case (model_copy past the loader) and was confirmed red with the .lower() removed (7851be0a0).

<!-- fr:journal kind=finding scope=plan id=p1-r2-resolved created=2026-12-01T00:03:02+00:00 phase=1 state=fixed resolves=p1-r2 -->
### p1-r2-resolved · finding [fixed] · resolves p1-r2: delivered-PR admit test not shown to fail without the default clone (phase 1)

test_without_the_default_a_delivered_pr_is_not_admitted is the contrast: with no clone found the same PR is not opened, so the admit test depends on the default (7851be0a0).

<!-- fr:journal kind=finding scope=plan id=p1-r3-resolved created=2026-12-01T00:03:02+00:00 phase=1 state=fixed resolves=p1-r3 -->
### p1-r3-resolved · finding [fixed] · resolves p1-r3: default_clone refusal read 'has origin not a forge repo, not X' and that branch was untested (phase 1)

The no-origin branch now reads 'has no forge origin' and test_a_clone_with_no_forge_origin_is_named_in_the_refusal pins the exact refusal (7851be0a0).

<!-- fr:journal kind=finding scope=plan id=p1-r4-resolved created=2026-12-01T00:03:02+00:00 phase=1 state=open resolves=p1-r4 out_of_scope=true -->
### p1-r4-resolved · finding [out-of-scope] · resolves p1-r4: triage_batch_cmd resolves _default_toplevel a second time for the loop-command notice (phase 1)

The second _default_toplevel call predates this change's purpose (the loop-command notice); it is a read-only duplicate with no behavioural effect.

<!-- fr:journal kind=discovery scope=plan id=p2-facts-bump-needs-only-constant created=2026-12-01T00:48:18+00:00 phase=2 -->
### p2-facts-bump-needs-only-constant · discovery · Facts schema 23 needed only the constant, a comment and two test pins (phase 2)

FACTS_READS derives from FACTS_SCHEMA. The pins to move were test_the_facts_schema_is_pinned_here_once (test_triage_model.py), test_the_facts_schema_is_23 (test_triage_lane_owners.py) and the refused-stamp parametrize (23 became 24). Fixtures that write schema=22 still load.

<!-- fr:journal kind=discovery scope=plan id=p2-settled-read-back-keeps-unread created=2026-12-01T00:48:18+00:00 phase=2 -->
### p2-settled-read-back-keeps-unread · discovery · settled_read_back keeps a PR unread on any read as unread (phase 2)

Re-reading only the unmerged PRs must not drop the unread ones of the first read, so the unread map accumulates across reads.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t1 created=2026-12-01T00:48:18+00:00 phase=2 -->
### no-refactor-p2-t1 · discovery · no-refactor-because P2.T1 (phase 2)

settled_read_back is a small loop over the existing read_back_split; nothing to clean.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t2 created=2026-12-01T00:48:18+00:00 phase=2 -->
### no-refactor-p2-t2 · discovery · no-refactor-because P2.T2 (phase 2)

Two optional fields and a one-line mapping in queue_config; nothing to clean.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t3 created=2026-12-01T00:48:18+00:00 phase=2 -->
### no-refactor-p2-t3 · discovery · no-refactor-because P2.T3 (phase 2)

The new need and check set follow the neighbouring patterns line for line; nothing to clean.

<!-- fr:journal kind=review scope=plan id=p2-review created=2026-12-01T00:53:42+00:00 phase=2 -->
### p2-review · review · Phase 2 review: R4-R7 correct against the spec; one Need gap, one real-sleep test, one vacuous assert (phase 2)

Independent reviewer (claude-sonnet-5-5) checked settled_read_back, the sleep port, the facts schema 23 round-trip, release_stated behaviour, the immediate Need and the check line; 218 targeted tests passed; fr docs check clean.

<!-- fr:journal kind=finding scope=plan id=p2-r1 created=2026-12-01T00:53:42+00:00 phase=2 state=open review_scope=in -->
### p2-r1 · finding [open] (reviewer: in scope) · the real driver's read-back slept 2 s per read in test_queue_drive_cmd; no way to replace the pause (phase 2)

tests/integration/test_queue_drive_cmd.py test_a_landed_pr_the_forge_still_reads_open_keeps_its_approval

<!-- fr:journal kind=finding scope=plan id=p2-r2 created=2026-12-01T00:53:42+00:00 phase=2 state=open review_scope=in -->
### p2-r2 · finding [open] (reviewer: in scope) · the unstated-release Need pre-empted the release_wait_hours Need and never named CLEAR_COMMAND (phase 2)

packages/fr/src/fr/triage/wave_queue.py _plan_releasing

<!-- fr:journal kind=finding scope=plan id=p2-r3 created=2026-12-01T00:53:42+00:00 phase=2 state=open review_scope=in -->
### p2-r3 · finding [open] (reviewer: in scope) · three-read test ended with vacuous asserts (phase 2)

tests/unit/test_queue_exec.py

<!-- fr:journal kind=finding scope=plan id=p2-r1-resolved created=2026-12-01T00:53:42+00:00 phase=2 state=fixed resolves=p2-r1 -->
### p2-r1-resolved · finding [fixed] · resolves p2-r1: the real driver's read-back slept 2 s per read in test_queue_drive_cmd; no way to replace the pause (phase 2)

QueuePorts.sleep defaults to the module function read_back_pause, looked up when ports are built; test_queue_drive_cmd replaces it in an autouse fixture (bf922cd14).

<!-- fr:journal kind=finding scope=plan id=p2-r2-resolved created=2026-12-01T00:53:42+00:00 phase=2 state=fixed resolves=p2-r2 -->
### p2-r2-resolved · finding [fixed] · resolves p2-r2: the unstated-release Need pre-empted the release_wait_hours Need and never named CLEAR_COMMAND (phase 2)

The unstated Need now also names the by-hand clear command; the planner test asserts CLEAR_COMMAND in it (bf922cd14).

<!-- fr:journal kind=finding scope=plan id=p2-r3-resolved created=2026-12-01T00:53:42+00:00 phase=2 state=fixed resolves=p2-r3 -->
### p2-r3-resolved · finding [fixed] · resolves p2-r3: three-read test ended with vacuous asserts (phase 2)

The field-exists and is-not-None asserts are removed (bf922cd14).

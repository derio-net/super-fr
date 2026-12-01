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

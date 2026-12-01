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

<!-- fr:journal-schema=4 -->
# Journal: 2026-12-02-queue-overlap-authority

<!-- fr:journal kind=lens scope=plan id=lens-tests-1 created=2026-12-02T09:07:07+00:00 lens=tests step=plan -->
### lens-tests-1 · lens · the trial lifecycle across two passes and board/driver order parity need planner-level tests

<!-- fr:journal kind=lens scope=plan id=lens-errors-1 created=2026-12-02T09:07:07+00:00 lens=errors step=plan -->
### lens-errors-1 · lens · trial git failures, unread plans and unread files must fall back and warn once, never hold or refuse

<!-- fr:journal kind=decision scope=plan id=p1-overlap-line-names-sources created=2026-12-02T09:20:49+00:00 phase=1 -->
### p1-overlap-line-names-sources · decision · overlap lines and brief lines name each side's source (phase 1)

`overlap_line` now reads `a` (PR) and `b` (cited); three existing verb/dispatch tests that matched the old wording were updated, as R1 requires the source on every surface. `Overlap` takes defaulted `a_source`/`b_source` so older positional constructions still work.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t3 created=2026-12-02T09:20:49+00:00 phase=1 -->
### no-refactor-p1-t3 · discovery · no-refactor-because P1.T3 (phase 1)

the code was shaped in place: one helper (plan_overlap.batch_plans) serves all four call sites, nothing left to clean

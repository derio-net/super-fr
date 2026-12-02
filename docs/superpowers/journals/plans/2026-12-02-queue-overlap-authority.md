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

<!-- fr:journal kind=finding scope=plan id=p1-r1 created=2026-12-02T09:24:24+00:00 phase=1 state=open review_scope=in -->
### p1-r1 · finding [open] (reviewer: in scope) · batch_plans has no direct test for its stage filter or its never-crash fallback (phase 1)

Reviewer tag: in.

<!-- fr:journal kind=finding scope=plan id=p1-r2 created=2026-12-02T09:24:24+00:00 phase=1 state=open review_scope=in -->
### p1-r2 · finding [open] (reviewer: in scope) · batch_plans reads a plan for pr-open batches whose PR already lists files, which R1 leaves unused (phase 1)

Reviewer tag: in.

<!-- fr:journal kind=finding scope=plan id=p1-r3 created=2026-12-02T09:24:24+00:00 phase=1 state=open review_scope=in -->
### p1-r3 · finding [open] (reviewer: in scope) · plan_overlap imports private _matches from path_match; stage checks sit outside batch_plans' try (phase 1)

Reviewer tag: in.

<!-- fr:journal kind=finding scope=plan id=p1-r4 created=2026-12-02T09:24:24+00:00 phase=1 state=open review_scope=out -->
### p1-r4 · finding [open] (reviewer: out of scope) · shared_paths suffix matching is O(n*m) pairwise, as the old wave _shared was (phase 1)

Reviewer tag: out.

<!-- fr:journal kind=review scope=plan id=p1-review created=2026-12-02T09:24:24+00:00 phase=1 -->
### p1-review · review · phase 1 review: 4 findings (3 in, 1 out) (phase 1)

Independent reviewer over 8d6dd69c6~1..6b4f21d6c against R1, R2 and Design §A; no correctness defects; p1-r1..r3 fixed in the follow-up commit, p1-r4 out of scope.

<!-- fr:journal kind=finding scope=plan id=p1-r1-resolved created=2026-12-02T09:24:24+00:00 phase=1 state=fixed resolves=p1-r1 -->
### p1-r1-resolved · finding [fixed] · resolves p1-r1: batch_plans has no direct test for its stage filter or its never-crash fallback (phase 1)

tests/unit/test_triage_plan_overlap.py gains three batch_plans tests (stage filter incl. no-branch dispatch, PR-with-files skip, never-raises with reasons); each fails with its guard removed.

<!-- fr:journal kind=finding scope=plan id=p1-r2-resolved created=2026-12-02T09:24:24+00:00 phase=1 state=fixed resolves=p1-r2 -->
### p1-r2-resolved · finding [fixed] · resolves p1-r2: batch_plans reads a plan for pr-open batches whose PR already lists files, which R1 leaves unused (phase 1)

batch_plans skips a batch whose batch_pr lists files (R1: PR files win).

<!-- fr:journal kind=finding scope=plan id=p1-r3-resolved created=2026-12-02T09:24:24+00:00 phase=1 state=fixed resolves=p1-r3 -->
### p1-r3-resolved · finding [fixed] · resolves p1-r3: plan_overlap imports private _matches from path_match; stage checks sit outside batch_plans' try (phase 1)

path_match.matches is public; the whole per-batch body of batch_plans runs inside the try.

<!-- fr:journal kind=finding scope=plan id=p1-r4-resolved created=2026-12-02T09:24:24+00:00 phase=1 state=open resolves=p1-r4 out_of_scope=true -->
### p1-r4-resolved · finding [out-of-scope] · resolves p1-r4: shared_paths suffix matching is O(n*m) pairwise, as the old wave _shared was (phase 1)

Pre-existing: wave_overlap._shared did the same pairwise same_file loop before this change; set sizes are a batch's files.

<!-- fr:journal-schema=6 -->
# Journal: 2026-12-reconcile-collected-closeouts--reconcile-collected-closeouts

<!-- fr:journal kind=repro scope=debug id=80cab5d7f2a9 created=2026-12-19T17:28:52+00:00 -->
### 80cab5d7f2a9 · repro · Unfinished legacy markers hold R44 indefinitely

In a synthetic judgements schema 16 scope, give a collected start marker neither merged nor closed and link a started member closeout by archive branch. The current reader reports both under way without consulting forge outcomes, even after both PRs merge. No live scope inspected.

<!-- fr:journal kind=root-cause scope=debug id=42d4717a4f8b created=2026-12-19T17:31:05+00:00 -->
### 42d4717a4f8b · root-cause · Removal of collected close-out left a reader with no writer

The pass skips legacy collected close-outs. R44 still folds started batch events independently from unresolved start markers in both cached and durable judgements. The synthetic reader returned under way even for a recorded PR number. Planned batches are a brief, not archive evidence; only a verified exact archive outcome can end the hold. A live PR check alone cannot distinguish an abandoned no-PR start from a session about to push.

<!-- fr:journal kind=hypothesis scope=debug id=stale-start created=2026-12-19T17:47:09+00:00 -->
### stale-start · hypothesis · A recorded member merge alone cannot settle the archive

A synthetic merged dispatch with an open archive still needs its hold. A missing number can identify a merged PR only by a matching branch and corroborating forge evidence. A start without a PR also needs the operator to confirm inactivity and proof that its branch is absent.

<!-- fr:journal kind=finding scope=debug id=reconcile-collected created=2026-12-19T17:47:09+00:00 state=fixed review_scope=in -->
### reconcile-collected · finding [fixed] (reviewer: in scope) · Reconcile one collected start without running the driver

The R44 and rollout readers now name fr triage reconcile-closeout. It previews first, checks the exact dispatch and archive PRs in the named scope and records only a verified outcome with --yes. No archive is recorded as closed, never merged. Synthetic CLI, cached and durable state and rollout checks passed (46 tests); Ruff and scoped mypy passed.

<!-- fr:journal kind=review scope=debug id=debug-review created=2026-12-19T17:58:23+00:00 -->
### debug-review · review · Separate-context read-only review of the scoped repair

CloseoutReview raised five in-scope findings. Independent synthetic proof and publication cases additionally covered shared dispatch claims, independent starts, precise timestamps, invalid branch names, cache migration, exact bytes and deletion races.

<!-- fr:journal kind=finding scope=debug id=d-r1 created=2026-12-19T17:58:23+00:00 state=open review_scope=in -->
### d-r1 · finding [open] (reviewer: in scope) · Missing PR author trust check

An exact branch can still have an untrusted author.

<!-- fr:journal kind=finding scope=debug id=d-r2 created=2026-12-19T17:58:23+00:00 state=open review_scope=in -->
### d-r2 · finding [open] (reviewer: in scope) · Omitted batch handbacks can contradict the selected archive

Same-item evidence outside the brief must not disappear during membership selection.

<!-- fr:journal kind=finding scope=debug id=d-r3 created=2026-12-19T17:58:23+00:00 state=open review_scope=in -->
### d-r3 · finding [open] (reviewer: in scope) · A dead driver leaves a lock that prevents recovery

File existence alone does not establish a live holder.

<!-- fr:journal kind=finding scope=debug id=d-r4 created=2026-12-19T17:58:23+00:00 state=open review_scope=in -->
### d-r4 · finding [open] (reviewer: in scope) · A landed update could roll back locally on failure to save its base

A local bookkeeping failure is not a rejected publication.

<!-- fr:journal kind=finding scope=debug id=d-r5 created=2026-12-19T17:58:23+00:00 state=open review_scope=in -->
### d-r5 · finding [open] (reviewer: in scope) · Blank GitHub output is not archive absence

Only a decoded empty PR history can support the no-archive outcome.

<!-- fr:journal kind=finding scope=debug id=d-r1-resolved created=2026-12-19T17:58:23+00:00 state=fixed resolves=d-r1 -->
### d-r1-resolved · finding [fixed] · resolves d-r1: Missing PR author trust check

Read the repo configuration and use the batch author trust rule on every member and archive PR. Missing and foreign authors refuse.

<!-- fr:journal kind=finding scope=debug id=d-r2-resolved created=2026-12-19T17:58:23+00:00 state=fixed resolves=d-r2 -->
### d-r2-resolved · finding [fixed] · resolves d-r2: Omitted batch handbacks can contradict the selected archive

Reconciliation and the offline move check both cross-check the full scope for conflicting archive evidence, independent starts and duplicate ownership.

<!-- fr:journal kind=finding scope=debug id=d-r3-resolved created=2026-12-19T17:58:23+00:00 state=fixed resolves=d-r3 -->
### d-r3-resolved · finding [fixed] · resolves d-r3: A dead driver leaves a lock that prevents recovery

Preview uses the existing live-holder predicate. Apply acquires the normal driver lock, including stale-lock recovery, and checks the scope lease.

<!-- fr:journal kind=finding scope=debug id=d-r4-resolved created=2026-12-19T17:58:23+00:00 state=fixed resolves=d-r4 -->
### d-r4-resolved · finding [fixed] · resolves d-r4: A landed update could roll back locally on failure to save its base

Publish only the validated judgement edit relative to the exact base, without recreating a deleted branch. A landed result survives failure to record its base and names state fetch for recovery. A refusal restores only our own bytes.

<!-- fr:journal kind=finding scope=debug id=d-r5-resolved created=2026-12-19T17:58:23+00:00 state=fixed resolves=d-r5 -->
### d-r5-resolved · finding [fixed] · resolves d-r5: Blank GitHub output is not archive absence

The GitHub adapter rejects blank or malformed lists rather than returning an empty history. No-archive closure also requires an absent exact ref and an operator-confirmed inactive session.

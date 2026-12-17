<!-- fr:journal-schema=6 -->
# Journal: 2026-12-queue-slot-fold-2054--queue-slot-fold-2054

<!-- fr:journal kind=hypothesis scope=debug id=slot-identity created=2026-12-17T17:44:11+00:00 -->
### slot-identity · hypothesis · A push names a slot, not the candidates in it

Part of #1934. For #2054, trace a cumulative queue build through a detached Actions checkout. A push has no pull_request.head and the queue record is not a trusted part of that checkout. Expect the quiet reader to miss a stale amendment from an earlier contributor even when the last PR has no artifacts.

<!-- fr:journal kind=repro scope=debug id=unknown-slot created=2026-12-17T17:46:18+00:00 -->
### unknown-slot · repro · Missing slot identity silently selects merged rows

In a temporary git repository, set CI=true, GITHUB_WORKSPACE to its root, GITHUB_EVENT_NAME=push and GITHUB_EVENT_PATH to JSON with ref refs/heads/fr-queue/demo/slot-2 and after equal to HEAD, with GITHUB_REF and GITHUB_SHA matching. ci_pull_request_head returned None instead of refusing the unmarked commit.

<!-- fr:journal kind=root-cause scope=debug id=missing-entries created=2026-12-17T17:46:33+00:00 -->
### missing-entries · root-cause · Quiet CI only identifies one pull request from its event

The push event has no pull_request. Slot numbers do not encode the entries, the merge subject omits fork provenance and squash/rebase do not preserve the branch. A release can be one commit above the last combination. The reader selects no pending fragments, so branch_refusals cannot detect stale bases. The independent matrix job is not part of ci-ok.

<!-- fr:journal kind=finding scope=debug id=slot-fold-2054 created=2026-12-17T17:59:17+00:00 state=fixed review_scope=in -->
### slot-fold-2054 · finding [fixed] (reviewer: in scope) · Check each contributing feature before the queue lands a slot

An unidentified queue push previously read merged rows alone. CI now runs the acceptance check in the required validation path. It reads a canonical record on each first-parent combination, checks the event and ancestry, and resolves branch and fork together. The fold orders candidates before sorting amendments within each feature. Only a marked release directly on the default tip can contribute no heads.
The detached CI regressions in test_ci_quiet_reads.py include a stale earlier candidate under an artifactless tip, reversed amendment bases, ambiguous input and a fork sharing its branch name. test_queue_build.py transports real merge, squash, rebase and release slots via a local bare remote. The published-notes regression checks that queue data stays out of notes and unrelated prose is preserved.

<!-- fr:journal kind=review scope=debug id=slot-review created=2026-12-17T18:11:43+00:00 -->
### slot-review · review · SlotReceipt found inconsistent merged amendment replay when another feature joins

QueueFoldReview identified d-r1 and d-r2 in prose without a parseable findings fence. Both are retained as notes with their fixes below. SlotReceipt reviewed the updated branch after the prescribed re-dispatch and returned d-r3. The independent operator review also exercised attached checkouts, release wrappers, similarly named titles, and preservation of Git trailers.

<!-- fr:journal kind=finding scope=debug id=d-r3 created=2026-12-17T18:11:43+00:00 state=open review_scope=in -->
### d-r3 · finding [open] (reviewer: in scope) · Keep merged replay identical when an unrelated candidate joins

A merged amendment for a formerly unknown row consumed its definition in a single-candidate slot but not in a multiple-candidate one. This could hide a stale base.

<!-- fr:journal kind=finding scope=debug id=initial-d-r1 created=2026-12-17T18:11:43+00:00 state=open review_scope=in -->
### initial-d-r1 · finding [open] (reviewer: in scope) · Reject merge trailers whose branch or PR contradicts the generated merge subject

A contradictory trailer can name an artifactless branch instead of a stale candidate despite the correct second parent.

<!-- fr:journal kind=finding scope=debug id=initial-d-r2 created=2026-12-17T18:11:43+00:00 state=open review_scope=in -->
### initial-d-r2 · finding [open] (reviewer: in scope) · Prevent earlier candidates from amending rows introduced only by later candidates

Sorting amendments after parsing all definitions exposed a future row at base zero.

<!-- fr:journal kind=finding scope=debug id=slot-transport-review created=2026-12-17T18:11:43+00:00 state=fixed review_scope=in -->
### slot-transport-review · finding [fixed] (reviewer: in scope) · Keep existing Git trailers visible and validate release wrappers and attached pushes

A reserved-key prefix also matched ordinary titles. A separate trailing paragraph hid Git sign-offs, co-authors and release facts. Keep the existing footer and limit reservation to the versioned key. Check both kinds of release against their subject and predecessor; never infer a release just from a title. Match the event before looking for a live local placement so an attached CI checkout uses the fetched snapshot too.
Git now identifies the complete subject and the actual footer, so a one-line break cannot disguise an ordinary commit as a release and a colon in prose does not swallow the record. A manual workflow on a queue branch is not a push.

<!-- fr:journal kind=finding scope=debug id=d-r3-resolved created=2026-12-17T18:11:43+00:00 state=fixed resolves=d-r3 -->
### d-r3-resolved · finding [fixed] · resolves d-r3: Keep merged replay identical when an unrelated candidate joins

Apply the position guard only to pending amendments. Historical replay must match the landed fold, where the old amendment consumes revision zero. The regression requires the same stale result and revision with one and two contributors.

<!-- fr:journal kind=finding scope=debug id=initial-d-r1-resolved created=2026-12-17T18:11:43+00:00 state=fixed resolves=initial-d-r1 -->
### initial-d-r1-resolved · finding [fixed] · resolves initial-d-r1: Reject merge trailers whose branch or PR contradicts the generated merge subject

Compare generated merge subjects with both branch and PR, and squash suffixes with the PR. The local Git integration tests replace each field independently and require refusal.

<!-- fr:journal kind=finding scope=debug id=initial-d-r2-resolved created=2026-12-17T18:11:43+00:00 state=fixed resolves=initial-d-r2 -->
### initial-d-r2-resolved · finding [fixed] · resolves initial-d-r2: Prevent earlier candidates from amending rows introduced only by later candidates

Track pending row introduction positions, rejecting an earlier reference while keeping the same-position tie. The quiet CI test exercises both orders.

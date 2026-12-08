<!-- fr:journal-schema=4 -->
# Journal: 2026-12-01-opencode-child-guard

<!-- fr:journal kind=discovery scope=plan id=p1-claim-lookup created=2026-12-01T16:49:27+00:00 phase=1 -->
### p1-claim-lookup · discovery · the child-claim handler makes its own session.get per call (phase 1)

claim.ts looks the event's session up itself, so a session's get count in execute.before is 2 (claim + directory), not 1. R6 holds for the walk: it adds no lookup of the event's session. The tests compare against a no-walk baseline.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t1 created=2026-12-01T16:49:27+00:00 phase=1 -->
### no-refactor-p1-t1 · discovery · no-refactor-because P1.T1 (phase 1)

the bounded lookup was factored into one shared helper while writing the walk (S2); nothing further to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t4 created=2026-12-01T16:49:27+00:00 phase=1 -->
### no-refactor-p1-t4 · discovery · no-refactor-because P1.T4 (phase 1)

docs, parity notes, fragment and rows only; no code to clean

<!-- fr:journal kind=finding scope=plan id=p1-r1 created=2026-12-01T16:53:49+00:00 phase=1 state=open review_scope=in -->
### p1-r1 · finding [open] (reviewer: in scope) · execute.after walked the ancestry for every completed skill call before knowing it was a pipeline skill (phase 1)

index.ts execute.after: a cold or slow session.get cost up to 2 s per unrelated skill call.

<!-- fr:journal kind=finding scope=plan id=p1-r2 created=2026-12-01T16:53:49+00:00 phase=1 state=open review_scope=in -->
### p1-r2 · finding [open] (reviewer: in scope) · anySentinel listed the whole sentinel directory on every unarmed shell call (phase 1)

sentinel.ts: readdirSync(...).some — O(sentinels) where one entry suffices.

<!-- fr:journal kind=finding scope=plan id=p1-r3 created=2026-12-01T16:53:49+00:00 phase=1 state=open review_scope=in -->
### p1-r3 · finding [open] (reviewer: in scope) · At the 16-hop cap a chain whose 16th ancestor is an unlooked-up root read incomplete (phase 1)

session.ts: complete required the last link already cached; untested.

<!-- fr:journal kind=finding scope=plan id=p1-r4 created=2026-12-01T16:53:49+00:00 phase=1 state=open review_scope=in -->
### p1-r4 · finding [open] (reviewer: in scope) · The child-gates R6 test is indirect (count comparison across two runs) (phase 1)

child-gates.test.ts:155-168; no direct pre-seeded-cache zero-get test.

<!-- fr:journal kind=finding scope=plan id=p1-r5 created=2026-12-01T16:53:49+00:00 phase=1 state=open review_scope=in -->
### p1-r5 · finding [open] (reviewer: in scope) · No test that a child's call heals an orphaned ancestor sentinel; a warm directory cache sets no parents entry (phase 1)

R1 'same heal' uncovered; session.ts resolver returns early on a cached directory.

<!-- fr:journal kind=review scope=plan id=review-p1-1 created=2026-12-01T16:53:49+00:00 phase=1 -->
### review-p1-1 · review · phase 1 review: 5 findings (4 fixed, 1 refuted) (phase 1)

Dispatched code reviewer (separate context) read spec, plan and code; confirmed R1-R8 met. p1-r1/r2/r3 fixed with tests (non-pipeline skill walks no ancestor; first-match opendir probe; one more bounded lookup at the cap). p1-r5 fixed by a heal-through-child test; its warm-cache half refuted (the resolver is the only writer of the shared directory cache and fills the parents cache in the same step). p1-r4 refuted: session.test.ts:76-100 already pins R6 directly. bun 490 pass, typecheck clean.

<!-- fr:journal kind=finding scope=plan id=p1-r1-resolved created=2026-12-01T16:53:49+00:00 phase=1 state=fixed resolves=p1-r1 -->
### p1-r1-resolved · finding [fixed] · resolves p1-r1: execute.after walked the ancestry for every completed skill call before knowing it was a pipeline skill (phase 1)

isPipelineSkillCall(event) gates the walk in execute.after; test 'a completed non-pipeline skill walks no ancestor'.

<!-- fr:journal kind=finding scope=plan id=p1-r2-resolved created=2026-12-01T16:53:49+00:00 phase=1 state=fixed resolves=p1-r2 -->
### p1-r2-resolved · finding [fixed] · resolves p1-r2: anySentinel listed the whole sentinel directory on every unarmed shell call (phase 1)

anySentinel uses opendirSync and stops at the first *.json entry.

<!-- fr:journal kind=finding scope=plan id=p1-r3-resolved created=2026-12-01T16:53:49+00:00 phase=1 state=fixed resolves=p1-r3 -->
### p1-r3-resolved · finding [fixed] · resolves p1-r3: At the 16-hop cap a chain whose 16th ancestor is an unlooked-up root read incomplete (phase 1)

At the cap, one more bounded lookup decides whether the last ancestor is a root; test 'a chain whose 16th ancestor is an unlooked-up root is complete'.

<!-- fr:journal kind=finding scope=plan id=p1-r4-resolved created=2026-12-01T16:53:49+00:00 phase=1 state=refuted resolves=p1-r4 -->
### p1-r4-resolved · finding [refuted] · resolves p1-r4: The child-gates R6 test is indirect (count comparison across two runs) (phase 1)

test/session.test.ts:76-100 ('the resolver feeds the parents cache (R6)') already asserts zero get calls for a walk after the resolver's lookup; the child-gates test is an additional integration check.

<!-- fr:journal kind=finding scope=plan id=p1-r5-resolved created=2026-12-01T16:53:49+00:00 phase=1 state=fixed resolves=p1-r5 -->
### p1-r5-resolved · finding [fixed] · resolves p1-r5: No test that a child's call heals an orphaned ancestor sentinel; a warm directory cache sets no parents entry (phase 1)

Added 'a child's call heals an orphaned ancestor sentinel' (passes: heal runs on the chosen sentinel). The warm-cache half does not occur: sharedSessionDirectories is written only by the resolver, which writes parents in the same answered lookup.

<!-- fr:journal kind=finding scope=plan id=l-errors-r1 created=2026-12-01T16:59:57+00:00 state=open review_scope=in -->
### l-errors-r1 · finding [open] (reviewer: in scope) · Ancestry-lookup failures fail open with no log or signal, so a subagent silently loses its parent's gating

session.ts boundedLookup/createSessionAncestry and sentinel.ts gatingSession discard the cause; index.ts writer fallback likewise. gh#1221 precedent: an unannounced fail-open reads as a verified allow.

<!-- fr:journal kind=finding scope=plan id=l-tests-r1 created=2026-12-01T16:59:57+00:00 state=open review_scope=in -->
### l-tests-r1 · finding [open] (reviewer: in scope) · No test for the nearest-armed-ancestor choice

With ses_c and ses_p armed for different repos and a call from ses_gc, a root-first lookup would pass every test.

<!-- fr:journal kind=finding scope=plan id=l-tests-r2 created=2026-12-01T16:59:57+00:00 state=open review_scope=in -->
### l-tests-r2 · finding [open] (reviewer: in scope) · Incomplete walks that found ancestors are untested through the writer and the gate

The only incomplete-walk test has zero ancestors and would pass without the complete check.

<!-- fr:journal kind=review scope=plan id=lens-review-1 created=2026-12-01T16:59:57+00:00 -->
### lens-review-1 · review · lens review: docs-accuracy none, errors 1, tests 2 (all fixed)

Three reviewers, one per lens, over 5035286e7..HEAD with the shape file. docs-accuracy: install.md, parity notes and fragment true of the code. errors: l-errors-r1 fixed — the walk reports why it stopped (lookup|cycle|cap) and announceWalkStop prints one stderr line per session and consequence when a failed walk changes a decision (gate) or the writer falls back; fail-open kept (q1). tests: l-tests-r1 and l-tests-r2 fixed with plugin-level tests (nearest ancestor decides; a partial walk gates through the found parent; a partial walk writes under the own id); ancestry tests now pin each stop reason. bun 494 pass, typecheck clean.

<!-- fr:journal kind=finding scope=plan id=l-errors-r1-resolved created=2026-12-01T16:59:57+00:00 state=fixed resolves=l-errors-r1 -->
### l-errors-r1-resolved · finding [fixed] · resolves l-errors-r1: Ancestry-lookup failures fail open with no log or signal, so a subagent silently loses its parent's gating

Ancestry.stopped + announceWalkStop (once per session and consequence, shared Symbol.for memory), called from gatingSession when no armed ancestor was found and from execute.after's writer fallback; test 'a failed walk is announced once per session, naming it and the reason'.

<!-- fr:journal kind=finding scope=plan id=l-tests-r1-resolved created=2026-12-01T16:59:57+00:00 state=fixed resolves=l-tests-r1 -->
### l-tests-r1-resolved · finding [fixed] · resolves l-tests-r1: No test for the nearest-armed-ancestor choice

Test 'the NEAREST armed ancestor decides, not the root'.

<!-- fr:journal kind=finding scope=plan id=l-tests-r2-resolved created=2026-12-01T16:59:57+00:00 state=fixed resolves=l-tests-r2 -->
### l-tests-r2-resolved · finding [fixed] · resolves l-tests-r2: Incomplete walks that found ancestors are untested through the writer and the gate

Tests 'a walk that fails partway still gates through the ancestor it found' and 'a walk that fails partway writes under the session's own id, not the found parent'.

<!-- fr:journal-schema=6 -->
# Journal: 2026-12-quiet-debt-featureless--quiet-debt-featureless

<!-- fr:journal kind=repro scope=debug id=main-debt created=2026-12-17T17:15:03+00:00 -->
### main-debt · repro · Main debt job exits 2 before issue lookup

Part of #1934. Runs 50109831712 and 50078840624: acceptance-report.yml:94 refuses “this checkout writes no feature” on main. Reproduce in a local quiet clone with origin/main checked out, fetched placement refs, a configured GitHub-style origin served locally and a recording forge. Preview only.

<!-- fr:journal kind=root-cause scope=debug id=featureless-identity created=2026-12-17T17:16:01+00:00 -->
### featureless-identity · root-cause · The origin guard asked a featureless checkout for its own fragment

Local preview exited 2 with “this checkout writes no feature” before any recording-client call. A configured GitHub-style origin (insteadOf a local bare remote) reaches owed_identity; the plain local URL in the CI comparison test stops earlier. _matrix_identity asks CleanLayout.held for a feature-local fragment, but the main snapshot owns no feature. The matrix job uses the merged fold instead.

<!-- fr:journal kind=finding scope=debug id=debt-identity created=2026-12-17T17:18:07+00:00 state=fixed -->
### debt-identity · finding [fixed] · Check merged acceptance identity without claiming a feature

Part of #1934. The preview that exited 2 with no client calls now reports the merged debt. Use the read-only layout and effective matrix on a featureless quiet checkout. Refuse an origin mismatch, unreadable fragment or dropped feature before issue lookup. No workflow or forge policy change. All four local preview cases, the debt issue tests and the stealth refusal passed (27 tests).

<!-- fr:journal kind=review scope=debug id=identity-review created=2026-12-17T17:33:33+00:00 -->
### identity-review · review · DebtGuardReview verified three fixes and identified two further guard gaps

Fixed the stale fetch, missing merge basis and disputed fragment handling in a05810899b. Fixed the policy refresh and offline identity check in f6881ff1d0. A named branch with no placement worktree now checks its pushed fragment and reports invalid UTF-8 by name. All 41 focused tests passed.

<!-- fr:journal kind=finding scope=debug id=d-r1 created=2026-12-17T17:33:33+00:00 state=open review_scope=in -->
### d-r1 · finding [open] (reviewer: in scope) · Validate merged identity against the same fetched refs used by debt computation

A later fetch could admit a mismatched feature after the guard.

<!-- fr:journal kind=finding scope=debug id=d-r2 created=2026-12-17T17:33:33+00:00 state=open review_scope=in -->
### d-r2 · finding [open] (reviewer: in scope) · Refuse an unresolved product default ref instead of accepting an empty identity

An empty merged view need not mean an empty matrix.

<!-- fr:journal kind=finding scope=debug id=d-r3 created=2026-12-17T17:33:33+00:00 state=open review_scope=in -->
### d-r3 · finding [open] (reviewer: in scope) · Reject unreadable merged fragments omitted by the disputed-history fallback

The ordinary debt fold salvages readable versions and can omit malformed versions without marking the feature dropped.

<!-- fr:journal kind=finding scope=debug id=d-r4 created=2026-12-17T17:33:33+00:00 state=open review_scope=in -->
### d-r4 · finding [open] (reviewer: in scope) · Refresh the issue and comment policy after the quiet fetch

A newer configuration could disable an initially allowed write.

<!-- fr:journal kind=finding scope=debug id=d-r5 created=2026-12-17T17:33:33+00:00 state=open review_scope=in -->
### d-r5 · finding [open] (reviewer: in scope) · Keep PR label lookups out of identity verification

A merged ledger amendment could trigger a forge lookup before verifying the configured origin against the fragments.

<!-- fr:journal kind=finding scope=debug id=d-r1-resolved created=2026-12-17T17:33:33+00:00 state=fixed resolves=d-r1 -->
### d-r1-resolved · finding [fixed] · resolves d-r1: Validate merged identity against the same fetched refs used by debt computation

Fetch after the URL and forge refusals, before checking the merged identity. Pass that evidence into compute. The stale origin/main preview now refuses the mismatch before issue lookup.

<!-- fr:journal kind=finding scope=debug id=d-r2-resolved created=2026-12-17T17:33:33+00:00 state=fixed resolves=d-r2 -->
### d-r2-resolved · finding [fixed] · resolves d-r2: Refuse an unresolved product default ref instead of accepting an empty identity

Check the merge view has a default ref and history. The missing-default test refuses with no forge calls.

<!-- fr:journal kind=finding scope=debug id=d-r3-resolved created=2026-12-17T17:33:33+00:00 state=fixed resolves=d-r3 -->
### d-r3-resolved · finding [fixed] · resolves d-r3: Reject unreadable merged fragments omitted by the disputed-history fallback

Check every fragment version for disputed merges. A malformed fragment still refuses when a later commit breaks the feature metadata.

<!-- fr:journal kind=finding scope=debug id=d-r4-resolved created=2026-12-17T17:33:33+00:00 state=fixed resolves=d-r4 -->
### d-r4-resolved · finding [fixed] · resolves d-r4: Refresh the issue and comment policy after the quiet fetch

Check the updated settings as well as the original ones. A fetched issues-off policy now skips before the client is built.

<!-- fr:journal kind=finding scope=debug id=d-r5-resolved created=2026-12-17T17:33:33+00:00 state=fixed resolves=d-r5 -->
### d-r5-resolved · finding [fixed] · resolves d-r5: Keep PR label lookups out of identity verification

The identity fold uses an offline PR reader. A gated ledger with a mismatched origin now refuses without looking up any PR.

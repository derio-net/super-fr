<!-- fr:journal-schema=5 -->
# Journal: 2026-12-fr-writer-trust--writer-trust

<!-- fr:journal kind=discovery scope=plan id=d1 created=2026-12-17T09:37:39+00:00 phase=1 -->
### d1 · discovery · bypass_actors absent vs empty is the key distinction for the audit (phase 1)

GitHub may omit `bypass_actors` from a ruleset detail response when the caller
lacks permission to read bypass actors.  Absent is not the same as empty: an
absent field is indeterminate (exit 2), while an explicit empty list proves no
bypass exists.  The audit enforces `"bypass_actors" not in detail` → indeterminate
so a hidden bypass cannot be silently accepted as the floor.

<!-- fr:journal kind=discovery scope=plan id=d2 created=2026-12-17T09:37:39+00:00 phase=1 -->
### d2 · discovery · The two-clone proof needs the real quiet push path under both server restrictions (phase 1)

Exercise atomic_push in metadata-only and product-plus-metadata mode after
a second clone advances the origin. A rejected deletion or divergent push
paired with a valid code update must leave both refs unchanged.

<!-- fr:journal kind=finding scope=plan id=p1-r1 created=2026-12-17T09:42:22+00:00 phase=1 state=open review_scope=in -->
### p1-r1 · finding [open] (reviewer: in scope) · A valid duplicate masks contradictory or failed ruleset detail reads (phase 1)

A first success or catching all evidence errors allowed bad detail on a second effective pair to be ignored.

<!-- fr:journal kind=finding scope=plan id=p1-r2 created=2026-12-17T09:42:22+00:00 phase=1 state=open review_scope=in -->
### p1-r2 · finding [open] (reviewer: in scope) · The audit accepts an explicitly unprotected branch alongside effective history rules (phase 1)

The branch's protected flag covers rulesets as well as classic protection. False contradicts a verified floor.

<!-- fr:journal kind=review scope=plan id=review-p1 created=2026-12-17T09:42:22+00:00 phase=1 -->
### review-p1 · review · Independent review of the history audit, offline proof and operator contract (phase 1)

TrustPhaseReview raised p1-r1 and p1-r2 against R3. Both were accepted and covered by regression cases.

<!-- fr:journal kind=finding scope=plan id=p1-r1-resolved created=2026-12-17T09:42:22+00:00 phase=1 state=fixed resolves=p1-r1 -->
### p1-r1-resolved · finding [fixed] · resolves p1-r1: A valid duplicate masks contradictory or failed ruleset detail reads (phase 1)

Check all candidate pairs, allowing only an omitted duplicate bypass list with independent proof. Test failed and contradictory reads before and after the valid pair.

<!-- fr:journal kind=finding scope=plan id=p1-r2-resolved created=2026-12-17T09:42:22+00:00 phase=1 state=fixed resolves=p1-r2 -->
### p1-r2-resolved · finding [fixed] · resolves p1-r2: The audit accepts an explicitly unprotected branch alongside effective history rules (phase 1)

Require branch protection evidence and reject an unprotected flag alongside an effective floor. Test that an actually unprotected branch with no rules still reports a known gap.

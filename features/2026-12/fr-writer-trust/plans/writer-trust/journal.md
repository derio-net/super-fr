<!-- fr:journal-schema=6 -->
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

<!-- fr:journal kind=finding scope=plan id=l-security-r1 created=2026-12-17T09:51:32+00:00 state=open review_scope=in -->
### l-security-r1 · finding [open] (reviewer: in scope) · A second valid pair can mask ruleset conditions incompatible with fr

A rule reported effective on fr but naming fr-config only or excluding fr contradicts the effective read.

<!-- fr:journal kind=finding scope=plan id=l-security-r2 created=2026-12-17T09:51:32+00:00 state=open review_scope=in -->
### l-security-r2 · finding [open] (reviewer: in scope) · Inherited history rules contradict an unprotected flag

Filtering to repository candidates and extra rule types dropped this evidence.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1 created=2026-12-17T09:51:32+00:00 state=open review_scope=in -->
### l-docs-accuracy-r1 · finding [open] (reviewer: in scope) · The documented contradiction check misses a different branch target

An effective pair naming only fr-config should not permit a successful audit.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r2 created=2026-12-17T09:51:32+00:00 state=open review_scope=in -->
### l-docs-accuracy-r2 · finding [open] (reviewer: in scope) · Inconsistent inherited evidence should produce the documented exit 2

An inherited history restriction with protected false returned 1.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r3 created=2026-12-17T09:51:32+00:00 state=open review_scope=in -->
### l-docs-accuracy-r3 · finding [open] (reviewer: in scope) · Establish the remote feature branch before the metadata-only canary

A missing remote feature branch counts as pending code, so a first push can move both refs.

<!-- fr:journal kind=finding scope=plan id=l-security-r3 created=2026-12-17T09:51:32+00:00 state=open review_scope=in -->
### l-security-r3 · finding [open] (reviewer: in scope) · Duplicate JSON fields can conceal a nonempty bypass list

A last-key-wins decoder accepts the second bypass list and loses the first.

<!-- fr:journal kind=finding scope=plan id=l-security-r4 created=2026-12-17T09:51:32+00:00 state=open review_scope=in -->
### l-security-r4 · finding [open] (reviewer: in scope) · A ruleset ID can have contradictory sources on different pages

Filtering inherited rules before checking identity can mask contradictory ownership.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r4 created=2026-12-17T09:51:32+00:00 state=open review_scope=in -->
### l-docs-accuracy-r4 · finding [open] (reviewer: in scope) · The position of a default-branch selector changes the verdict

A definite inclusion should settle a broader rule regardless of the order of its selectors.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r5 created=2026-12-17T09:51:32+00:00 state=open review_scope=in -->
### l-docs-accuracy-r5 · finding [open] (reviewer: in scope) · A broader duplicate can hide malformed bypass evidence

A known non-dedicated target is no reason to accept a null bypass list as consistent evidence.

<!-- fr:journal kind=review scope=plan id=review-trust-lenses created=2026-12-17T09:51:32+00:00 -->
### review-trust-lenses · review · Independent security and docs accuracy reviews of the full diff and shape

Both reviewers identified contradictory branch scope and inherited rules. Docs accuracy also found a missing canary precondition. Separate re-dispatches for observable review evidence confirmed those fixes and found four more evidence cases. All nine findings were accepted.

<!-- fr:journal kind=finding scope=plan id=l-security-r1-resolved created=2026-12-17T09:51:32+00:00 state=fixed resolves=l-security-r1 -->
### l-security-r1-resolved · finding [fixed] · resolves l-security-r1: A second valid pair can mask ruleset conditions incompatible with fr

Reject incompatible inclusion and exclusion conditions even alongside an independent pair. Added exact and wildcard regression cases.

<!-- fr:journal kind=finding scope=plan id=l-security-r2-resolved created=2026-12-17T09:51:32+00:00 state=fixed resolves=l-security-r2 -->
### l-security-r2-resolved · finding [fixed] · resolves l-security-r2: Inherited history rules contradict an unprotected flag

Check unprotected against every nonempty page before filtering. Added inherited deletion regression.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1-resolved created=2026-12-17T09:51:32+00:00 state=fixed resolves=l-docs-accuracy-r1 -->
### l-docs-accuracy-r1-resolved · finding [fixed] · resolves l-docs-accuracy-r1: The documented contradiction check misses a different branch target

The audit now distinguishes a broader matching rule from a contradictory fr-config-only rule. Covered by test_duplicate_must_actually_cover_fr.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r2-resolved created=2026-12-17T09:51:32+00:00 state=fixed resolves=l-docs-accuracy-r2 -->
### l-docs-accuracy-r2-resolved · finding [fixed] · resolves l-docs-accuracy-r2: Inconsistent inherited evidence should produce the documented exit 2

The unprotected flag check precedes scope selection. Covered by test_inherited_history_rule_contradicts_unprotected_flag.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r3-resolved created=2026-12-17T09:51:32+00:00 state=fixed resolves=l-docs-accuracy-r3 -->
### l-docs-accuracy-r3-resolved · finding [fixed] · resolves l-docs-accuracy-r3: Establish the remote feature branch before the metadata-only canary

Start the canary with the atomic push, then add metadata only after the remote branch exists with no pending product commits, as tested by test_bookkeeping_alone_pushes_fr_alone.

<!-- fr:journal kind=finding scope=plan id=l-security-r3-resolved created=2026-12-17T09:51:32+00:00 state=fixed resolves=l-security-r3 -->
### l-security-r3-resolved · finding [fixed] · resolves l-security-r3: Duplicate JSON fields can conceal a nonempty bypass list

Reject repeated JSON keys before fields can be overwritten. Test a nonempty list followed by an empty one and check redaction.

<!-- fr:journal kind=finding scope=plan id=l-security-r4-resolved created=2026-12-17T09:51:32+00:00 state=fixed resolves=l-security-r4 -->
### l-security-r4-resolved · finding [fixed] · resolves l-security-r4: A ruleset ID can have contradictory sources on different pages

Check the owner of every ruleset ID before filtering inherited rules. Test conflicting owners across pages.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r4-resolved created=2026-12-17T09:51:32+00:00 state=fixed resolves=l-docs-accuracy-r4 -->
### l-docs-accuracy-r4-resolved · finding [fixed] · resolves l-docs-accuracy-r4: The position of a default-branch selector changes the verdict

Check all definite matches before treating an unresolved default-branch selector as unknown. Test both orders.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r5-resolved created=2026-12-17T09:51:32+00:00 state=fixed resolves=l-docs-accuracy-r5 -->
### l-docs-accuracy-r5-resolved · finding [fixed] · resolves l-docs-accuracy-r5: A broader duplicate can hide malformed bypass evidence

Validate supplied bypass list types before classifying a rule as broader. Test a null list alongside a valid floor.

<!-- fr:journal-schema=6 -->
# Journal: 2026-12-s4-matrix-after-merge--s4-matrix-after-merge

<!-- fr:journal kind=repro scope=debug id=e7ae4dfc7582 created=2026-12-17T16:08:28+00:00 -->
### e7ae4dfc7582 · repro · S4 anchor changes vanish on main

Run fr acceptance check with the pushed placement history and default branch at e0413fc79e. Report 50078840624 and PR run 50094839377 name 73 old anchors in 33 rows after #2080; 50033020174 was green. The pushed S4 fragment has amendments for all 33.

<!-- fr:journal kind=hypothesis scope=debug id=4ff66e9255ee created=2026-12-17T16:09:09+00:00 -->
### 4ff66e9255ee · hypothesis · The moved fragment snapshot masks the adopting run

The first feature file has no branch (R7) and names eea939dc85ea. Compare the PR view with the main fold: the latter freezes every amendment at the old row date even when a later branch was proven merged.

<!-- fr:journal kind=root-cause scope=debug id=621e8a4ec115 created=2026-12-17T16:10:31+00:00 -->
### 621e8a4ec115 · root-cause · One fragment freezes twice but the fold read only its first snapshot

Diagnostic with the actual pushed S4 fragment at 39a38c5160 and product first-parent refs: before #2080 the old freeze at eea939dc85ea contributed 14 rows and no amendments. Own pending added one row and 200 amendments on 46 rows, none stale. After #2080 merged at e0413fc79e9d the same old snapshot was all that remained. queue-trains reverted from ci to not-implemented, ops-gap-pin-fails-closed disappeared, wave-queue-release-hold came back. R7 adoption leaves the original freeze intact; the fold lacks a second introduction position for what the adopting branch added.

<!-- fr:journal kind=finding scope=debug id=two-freezes created=2026-12-17T16:16:14+00:00 state=fixed -->
### two-freezes · finding [fixed] · Freeze the adopting branch’s additions at its own merge

The replay first showed the lost pending delta. The first unclaimed feature file and an independently merged, matching frozen branch claim now identify an adoption. Validate original definitions and the ordered amendment prefix, then introduce the suffix at the branch merge. The same replay now shows 15 rows and 200 merged amendments, zero pending, with no lost refs. Tests in test_clean_gate_facts.py cover intervening changes, retirement, rewriting history, a late claim, the owner’s snapshot and gate labels.

<!-- fr:journal kind=repro scope=debug id=56fc1793bcb9 created=2026-12-17T16:25:03+00:00 -->
### 56fc1793bcb9 · repro · Eight additional adoption histories fail before hardening

test_clean_gate_facts.py: eight red cases on d3da0dd067. A removed late head or a missing or malformed live claim hides debt. An unrelated tip head can retire a row, a fork can borrow local evidence, a side merge can hide an addition and a clock-skewed root edit can import a walk. A takeover of an abandoned converted branch also loses its changes.

<!-- fr:journal kind=finding scope=debug id=adoption-proof created=2026-12-17T16:27:41+00:00 state=fixed -->
### adoption-proof · finding [fixed] · Corroborate adoption history and cover takeover

All eight additional regressions went red then green. Recover the live or late merge evidence from history, never borrow a local branch for a fork, reject an unrelated tip head, and check the placement ancestry against the record and both sides of merges. Uncertainty keeps the old freeze and reports affected rows as contested. A proven takeover of a branch that never landed contributes its additions.

<!-- fr:journal kind=review scope=debug id=adoption-review created=2026-12-17T16:28:10+00:00 -->
### adoption-review · review · Independent review of the two acceptance freezes

S4Review raised two in-scope findings on converted runs and pre-merge identity. Both have regression tests.

<!-- fr:journal kind=finding scope=debug id=d-r1 created=2026-12-17T16:28:10+00:00 state=open review_scope=in -->
### d-r1 · finding [open] (reviewer: in scope) · Branchless converted runs with earlier merged rows are misclassified as waiting specs and become contested.

<!-- fr:journal kind=finding scope=debug id=d-r2 created=2026-12-17T16:28:10+00:00 state=open review_scope=in -->
### d-r2 · finding [open] (reviewer: in scope) · Fragment identity changes can pass pre-merge checks but break every matrix read after adoption merges.

<!-- fr:journal kind=finding scope=debug id=d-r1-resolved created=2026-12-17T16:28:10+00:00 state=fixed resolves=d-r1 -->
### d-r1-resolved · finding [fixed] · resolves d-r1: Branchless converted runs with earlier merged rows are misclassified as waiting specs and become contested.

A branchless converted run retains its bookkeeping and does not qualify as a waiting spec. Covered by test_a_converted_default_branch_run_is_not_a_waiting_spec.

<!-- fr:journal kind=finding scope=debug id=d-r2-resolved created=2026-12-17T16:28:10+00:00 state=fixed resolves=d-r2 -->
### d-r2-resolved · finding [fixed] · resolves d-r2: Fragment identity changes can pass pre-merge checks but break every matrix read after adoption merges.

Both sides of the merge now use frozen_fragment_edits to refuse a changed repo or feature. Covered by test_adoption_cannot_change_fragment_identity_even_before_merge.

<!-- fr:journal kind=finding scope=debug id=original-cut created=2026-12-17T16:33:44+00:00 state=fixed -->
### original-cut · finding [fixed] · Verify the original snapshot before applying its amendments

Five more tests red then green: both backdated retirement variants now refuse naming the original freeze; a claim at or before that merge cannot borrow a gate or erase additions, and late evidence belongs to the branch at its record commit. Offline R5 still trusts a matching head and merge pair; it cannot detect both being copied together (#2006, #1971). No change to that trust policy.

<!-- fr:journal kind=finding scope=debug id=restored-owner created=2026-12-17T16:38:34+00:00 state=fixed -->
### restored-owner · finding [fixed] · Preserve an intervening takeover and reject post-merge ledger skew

Both final cases reproduced before the change. Restoring the abandoned branch after a genuine late record no longer erases its successor’s debt. A descendant of a later ledger cannot supply an earlier retirement, while an earlier ledger is still accepted. Unlike an abandoned branch, a converted run that already landed cannot be taken over.

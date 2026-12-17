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

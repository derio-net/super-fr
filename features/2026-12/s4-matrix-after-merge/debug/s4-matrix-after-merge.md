<!-- fr:journal-schema=6 -->
# Journal: 2026-12-s4-matrix-after-merge--s4-matrix-after-merge

<!-- fr:journal kind=repro scope=debug id=e7ae4dfc7582 created=2026-12-17T16:08:28+00:00 -->
### e7ae4dfc7582 · repro · S4 anchor changes vanish on main

Run fr acceptance check with the pushed placement history and default branch at e0413fc79e. Report 50078840624 and PR run 50094839377 name 73 old anchors in 33 rows after #2080; 50033020174 was green. The pushed S4 fragment has amendments for all 33.

<!-- fr:journal kind=hypothesis scope=debug id=4ff66e9255ee created=2026-12-17T16:09:09+00:00 -->
### 4ff66e9255ee · hypothesis · The moved fragment snapshot masks the adopting run

The first feature file has no branch (R7) and names eea939dc85ea. Compare the PR view with the main fold: the latter freezes every amendment at the old row date even when a later branch was proven merged.

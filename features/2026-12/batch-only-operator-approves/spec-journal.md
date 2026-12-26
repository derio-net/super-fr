<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-only-operator-approves

<!-- fr:journal kind=finding scope=spec id=ooa-hold-label-removed created=2026-12-26T09:16:20+00:00 state=open review_scope=out -->
### ooa-hold-label-removed · finding [open] (reviewer: out of scope) · Removing a held gate's label by hand opens the gate with no pass

super-fr#2006 asks that a post-merge pass label also has the fr:gate-pass comment. That does not cover the other way round: a session that removes `gate:tester` or `gate:ops-post` from a merged PR leaves no hold and no pass, so `fr.labels.release_holds` and `gate_held` read nothing held, the release stops waiting and the batch closes out. Only a run that published typed obligations (schema 2) still holds. Confirmed by reading main at bcf91c3ff8. fr itself tells a write-access holder to remove a label by hand in one case (`pass_spelling`, an environment name too long for a label). The decisions of 2026-12-22 name hand-added approval and pass labels, not removals.

<!-- fr:journal-schema=7 -->
# Journal: 2026-12-batch-quiet-closeout-handoff

<!-- fr:journal kind=discovery scope=spec id=brief created=2026-12-28T18:14:50+00:00 input=true -->
### brief · discovery · The operator's brief for batch quiet-closeout-handoff

Batch quiet-closeout-handoff: deliver super-fr#2286 and super-fr#2287 as one draft PR.
#2286: the quiet close-out record can name an earlier phase head instead of the PR head that landed. Make merge evidence and the landed candidate's identity distinct in the record and its consumers; use the actual landed head where provable and never imply an arbitrary known head was reviewed otherwise; keep old records readable and merge detection offline; cover a true merge whose recorded head order differs from chronology, a branch ref gone in a fresh clone, and a branch that moves later.
#2287: fr pickup --run of a delivered run from a fresh base checkout prints a wait/repair unit before the valid close-out brief. Distinguish "cannot execute a unit here" from a published, completed delivery; keep the genuine unpublished, wrong-branch and incomplete-run warnings; stay read-only.
Never merge, mark ready, approve or change gate labels; never force-push; run no settle loop.

<!-- fr:journal kind=decision scope=spec id=record-shape created=2026-12-28T18:14:50+00:00 decided_by=operator -->
### record-shape · decision · A record names a head only when it is proven landed, marked landed: true

Asked in round 1. Otherwise no head is written; old records stay readable, and an unmarked head without a PR number is never taken as the landed one.

<!-- fr:journal kind=decision scope=spec id=pickup-complete-rule created=2026-12-28T18:14:50+00:00 decided_by=operator -->
### pickup-complete-rule · decision · Complete means the last step is done and the same cursor is on the pushed placement branch

Asked in round 1. Only then do the wrong-branch and unowned-feature facts stop applying; an unfinished or unpublished run keeps every warning.

<!-- fr:journal kind=decision scope=spec id=verify-candidate created=2026-12-28T18:14:50+00:00 decided_by=operator -->
### verify-candidate · decision · Verified by the candidate strategy with nothing to walk after the merge

Asked in round 1. One installed-build scenario plus unit tests for the edge cases.

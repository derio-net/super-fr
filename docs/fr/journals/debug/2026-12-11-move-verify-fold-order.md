<!-- fr:journal-schema=5 -->
# Journal: 2026-12-11-move-verify-fold-order

<!-- fr:journal kind=repro scope=debug id=repro-1 created=2026-12-11T06:09:37+00:00 -->
### repro-1 · repro · move --to quiet on main after #1982 refuses: acceptance fold differs

Operator rehearsal (rc.5, mirror of main at 7d6ce7615 plus a fragment-removal commit): fr placement move --to quiet stops at verify with 'the destination's acceptance fold differs from the source's (an amendment would apply in another order); nothing was switched'. Comparing fold(root, ref=source_sha) to fold_of_space over the copied fr worktree in that clone: one row differs, ci-under-time-budget: notes differ and it is contested only in the destination. Rehearsal 6 (main before #1982) passed.

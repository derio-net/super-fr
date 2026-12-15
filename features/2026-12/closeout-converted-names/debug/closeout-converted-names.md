<!-- fr:journal-schema=5 -->
# Journal: 2026-12-closeout-converted-names--closeout-converted-names

<!-- fr:journal kind=repro scope=debug id=repro created=2026-12-15T21:43:53+00:00 -->
### repro · repro · stage 8's close-out holds feat/fr-branch-layout: Test Plan step 1 has no recorded outcome

Reproduced against a scratch bare copy of origin (main, fr, fr-config and every branch) with an isolated HOME: fr.closeout.close_out(feature=2026-12-fr-branch-layout) with the real forge read-only and issue writes faked holds with the gate's exact line, although origin/fr:features/2026-12/fr-branch-layout/after-merge/spec-journal.md holds test-plan-step-1 (ran). Driven over all 33 merged, not-closed-out features: 19 close, 14 hold.

<!-- fr:journal kind=hypothesis scope=debug id=h-ledger-key created=2026-12-15T21:44:06+00:00 -->
### h-ledger-key · hypothesis · the after-merge journal is looked up by the converted cursor's old name, served by the feature id

closeout._after_merge_journal asks view.ledger(kind, feature=fid).get(f'{slug}.md') with slug from the cursor's emitted spec path (2026-12-12-fr-branch-layout); PlacementView keys after-merge/spec-journal.md as <fid>.md and after-merge/plan-journal-<folder>.md as <fid>--<folder>.md. view.show resolves an old name through formerly (_artifact); ledger does not.

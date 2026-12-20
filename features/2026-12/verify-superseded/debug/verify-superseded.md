<!-- fr:journal-schema=6 -->
# Journal: 2026-12-verify-superseded--verify-superseded

<!-- fr:journal kind=repro scope=debug id=repro created=2026-12-20T08:23:05+00:00 -->
### repro · repro · A later re-creation makes a landed deletion look missing (#2123)

Synthetic history: branch deletes a tracked file, main merges the branch and then re-creates the file with different content. verify-merge calls the deletion missing and recommends replay; down refuses cleanup. The same issue can affect later edits and squashes.

<!-- fr:journal kind=hypothesis scope=debug id=no-blob created=2026-12-20T08:24:43+00:00 -->
### no-blob · hypothesis · Deletion has no branch blob to search for

The existing first-parent history fallback can recognize a rewritten blob or patch but exits on failed branch:path lookup. A deletion has neither an added line nor a blob. Test for an actual delete at the tip’s landing, pinning a squash to the same repository, branch, head, base and merge commit instead of inferring it from absence.

<!-- fr:journal kind=root-cause scope=debug id=root created=2026-12-20T08:25:49+00:00 -->
### root · root-cause · The history fallback requires a post-image

branch_changes_present checks differing paths by added lines, then _branch_blob_was_on_base returns false when rev-parse branch:path fails. After a later re-creation a landed deletion always hits both misses. Both verification and the teardown guard consume that result. The PR lookup currently lacks the identity needed to distinguish a squash from an unrelated deletion.

<!-- fr:journal kind=finding scope=debug id=superseded created=2026-12-20T08:32:26+00:00 state=fixed -->
### superseded · finding [fixed] · Prove the deletion at the landing, not from absence

The first-parent log identifies an actual deletion of the fork blob by the exact Git tip, its direct merge, or a same-repo merged PR bound to that tip, base and squash commit. A later replacement is superseded; restoring the old blob remains a refusal. Both surviving refs, fresh fetches, workspace age and dirty checks protect teardown. Synthetic live/reaped and real disposable down cases in test_isolation_superseded.py; 256 focused tests passed including reverts, unrelated deletes, discarded merges, wrong base, fork, branch reuse, late local and remote commits, and dirty trees. Ruff clean.

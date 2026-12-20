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

<!-- fr:journal kind=review scope=debug id=review-2123 created=2026-12-20T08:46:51+00:00 -->
### review-2123 · review · LandingReview found five in-scope issues

Static review of the landing proof, teardown, forge normalization, CLI, regression coverage and documentation. No out-of-scope findings.

<!-- fr:journal kind=finding scope=debug id=d-r1 created=2026-12-20T08:46:51+00:00 state=open review_scope=in -->
### d-r1 · finding [open] (reviewer: in scope) · A surviving ref restoring the fork contents bypasses tip checks and lets an old superseded deletion authorize unlanded work.

A squash head and a newer tip with an empty net diff must not share a proof.

<!-- fr:journal kind=finding scope=debug id=d-r2 created=2026-12-20T08:46:51+00:00 state=open review_scope=in -->
### d-r2 · finding [open] (reviewer: in scope) · An unrelated historical edit can count as superseded even when the identified merge discarded the branch change.

Equality before a known landing does not witness the path at the landing.

<!-- fr:journal kind=finding scope=debug id=d-r3 created=2026-12-20T08:46:51+00:00 state=open review_scope=in -->
### d-r3 · finding [open] (reviewer: in scope) · Fast-forward deletion proof misses an actual first-parent deletion before the branch tip.

A later commit in the same fast-forward can touch another path.

<!-- fr:journal kind=finding scope=debug id=d-r4 created=2026-12-20T08:46:51+00:00 state=open review_scope=in -->
### d-r4 · finding [open] (reviewer: in scope) · GitLab squash-plus-merge loses the squash identity and rejects a provable deletion landing.

The merge and squash can be distinct commits.

<!-- fr:journal kind=finding scope=debug id=d-r5 created=2026-12-20T08:46:51+00:00 state=open review_scope=in -->
### d-r5 · finding [open] (reviewer: in scope) · Remote-proof failures and down --all still recommend forced teardown for uncertain landings.

A failed comparison is not a reason to discard the workspace.

<!-- fr:journal kind=finding scope=debug id=d-r1-resolved created=2026-12-20T08:46:51+00:00 state=fixed resolves=d-r1 -->
### d-r1-resolved · finding [fixed] · resolves d-r1: A surviving ref restoring the fork contents bypasses tip checks and lets an old superseded deletion authorize unlanded work.

Pin fully qualified objects, compare divergent tips even for empty net diffs and recheck the checkout after fetching. Covered by both local and remote fork restorations, shadowing tags, detached work and late changes.

<!-- fr:journal kind=finding scope=debug id=d-r2-resolved created=2026-12-20T08:46:51+00:00 state=fixed resolves=d-r2 -->
### d-r2-resolved · finding [fixed] · resolves d-r2: An unrelated historical edit can count as superseded even when the identified merge discarded the branch change.

Require the first matching patch or blob at the identified landing. Cover independent equality before an ours merge and an omitting squash, the genuine theirs merge, literal pathspecs, descendant paths and rename restoration.

<!-- fr:journal kind=finding scope=debug id=d-r3-resolved created=2026-12-20T08:46:51+00:00 state=fixed resolves=d-r3 -->
### d-r3-resolved · finding [fixed] · resolves d-r3: Fast-forward deletion proof misses an actual first-parent deletion before the branch tip.

With the tip on the first-parent line, accept a deletion on that segment after the recorded fork. Exercise the two-commit case through verify and real unforced teardown.

<!-- fr:journal kind=finding scope=debug id=d-r4-resolved created=2026-12-20T08:46:51+00:00 state=fixed resolves=d-r4 -->
### d-r4-resolved · finding [fixed] · resolves d-r4: GitLab squash-plus-merge loses the squash identity and rejects a provable deletion landing.

Preserve both SHAs and check the squash is the identified merge's second parent. Exercise the adapter and the two-parent history separately.

<!-- fr:journal kind=finding scope=debug id=d-r5-resolved created=2026-12-20T08:46:51+00:00 state=fixed resolves=d-r5 -->
### d-r5-resolved · finding [fixed] · resolves d-r5: Remote-proof failures and down --all still recommend forced teardown for uncertain landings.

Remove force suggestions from the aggregate and uncertain landing failures. Test the refusal on unresolved remote state.

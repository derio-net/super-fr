<!-- fr:journal-schema=6 -->
# Journal: 2026-12-placement-carry-recovery--placement-carry-recovery

<!-- fr:journal kind=repro scope=debug id=020c0d55c95e created=2026-12-19T17:21:22+00:00 -->
### 020c0d55c95e · repro · Shared product hook refuses the quiet pushed-head commit (#2114)

Reported: install a shared pre-commit hook requiring product configuration, then migrate a live repo branch to quiet. Carry and removal commit, but recording the head fails before push, leaving feature.yaml staged. A scratch clone without shared hooks misses it.

<!-- fr:journal kind=root-cause scope=debug id=f616a369dbd3 created=2026-12-19T17:22:22+00:00 -->
### f616a369dbd3 · root-cause · Carry and removal precede a fallible, independently locked record

The carry fast-forwards fr, removal commits on the product, and only then atomic_push calls _record_pushed_head. Its commit_paths uses product commit hooks and leaves the index on failure; restoring book bytes does not undo staging. The rollback handler starts after that callback, operates by subject and reset, and treats even a lost push acknowledgement as rejection. The placement marker changes before any of these steps.

<!-- fr:journal kind=finding scope=debug id=carry-recovery created=2026-12-19T17:33:13+00:00 state=fixed -->
### carry-recovery · finding [fixed] · Isolate metadata commits and undo unpublished carries by exact tips

The placement commit command disables only its own hooks, retaining signing. Keep one fr lock for the copy, normal product commit, head record and push. Check the two remote tips after transport failure before undoing owned paths and exact commits. The synthetic linked-worktree regression exercises shared and configured hooks, carry, removal, signer, rejected push, lost reply, unknown outcomes, retries and competing writes. 21 focused cases passed including the prior writer races and symlink refusals.

<!-- fr:journal kind=review scope=debug id=carry-review created=2026-12-19T17:52:39+00:00 -->
### carry-review · review · Native read-only review of the placement carry and recovery

CarryReview examined e275fd9c against 7533b1d8 and returned six in-scope findings, d-r1 through d-r6. Independent probes also exposed ambiguous tag names, stale checkout identity, changed product hook globs, non-UTF8 and CR filenames, message rewriting and late acceptance. Synthetic real Git tests exercise those cases, including exact-pair retry and preserving concurrent writes. The bounded fast tier hit an unrelated git cat-file timeout loading this repository's artifacts, also on the serial retry. CI is the suite witness.

<!-- fr:journal kind=finding scope=debug id=d-r1 created=2026-12-19T17:52:39+00:00 state=open review_scope=in -->
### d-r1 · finding [open] (reviewer: in scope) · Pending migration could retry without its metadata

A rewind between attempts allowed a product-only retry.

<!-- fr:journal kind=finding scope=debug id=d-r2 created=2026-12-19T17:52:39+00:00 state=open review_scope=in -->
### d-r2 · finding [open] (reviewer: in scope) · Reverse migration could skip refused staged copies

Product hook refusal left identical working files with no matching commit.

<!-- fr:journal kind=finding scope=debug id=d-r3 created=2026-12-19T17:52:39+00:00 state=open review_scope=in -->
### d-r3 · finding [open] (reviewer: in scope) · Cancellation bypassed recovery

Interrupting a hook could strand the provisional placement marker.

<!-- fr:journal kind=finding scope=debug id=d-r4 created=2026-12-19T17:52:39+00:00 state=open review_scope=in -->
### d-r4 · finding [open] (reviewer: in scope) · Recorded mount lost its metadata hook policy

Container HOME cannot derive a host placement path.

<!-- fr:journal kind=finding scope=debug id=d-r5 created=2026-12-19T17:52:39+00:00 state=open review_scope=in -->
### d-r5 · finding [open] (reviewer: in scope) · Staged metadata residue could be missed

An existing carry means a changed index can survive even at the original tip.

<!-- fr:journal kind=finding scope=debug id=d-r6 created=2026-12-19T17:52:39+00:00 state=open review_scope=in -->
### d-r6 · finding [open] (reviewer: in scope) · Signing statement was too broad

The original synthetic copy is a raw Git object.

<!-- fr:journal kind=finding scope=debug id=d-r1-resolved created=2026-12-19T17:52:39+00:00 state=fixed resolves=d-r1 -->
### d-r1-resolved · finding [fixed] · resolves d-r1: Pending migration could retry without its metadata

Two local refs persist the pair atomically. Retry holds the lock and verifies both exact tips through the same pinned transport. Tests cover rewind, successor, lost reply, cancellation and repeated refusal.

<!-- fr:journal kind=finding scope=debug id=d-r2-resolved created=2026-12-19T17:52:39+00:00 state=fixed resolves=d-r2 -->
### d-r2-resolved · finding [fixed] · resolves d-r2: Reverse migration could skip refused staged copies

Refuse dirty paths and restore only the original staged entries and matching working copies. A real rejecting hook followed by retry publishes the copy.

<!-- fr:journal kind=finding scope=debug id=d-r3-resolved created=2026-12-19T17:52:39+00:00 state=fixed resolves=d-r3 -->
### d-r3-resolved · finding [fixed] · resolves d-r3: Cancellation bypassed recovery

Recovery handles interruption before sending and preserves an uncertain pair on interruption during push. Both retries pass.

<!-- fr:journal kind=finding scope=debug id=d-r4-resolved created=2026-12-19T17:52:39+00:00 state=fixed resolves=d-r4 -->
### d-r4-resolved · finding [fixed] · resolves d-r4: Recorded mount lost its metadata hook policy

Preserve checked ownership of the recorded host mount and verify its current branch. A rejecting product hook no longer blocks the mounted commit.

<!-- fr:journal kind=finding scope=debug id=d-r5-resolved created=2026-12-19T17:52:39+00:00 state=fixed resolves=d-r5 -->
### d-r5-resolved · finding [fixed] · resolves d-r5: Staged metadata residue could be missed

Compare shared status with its initial state. The concurrent index test now also covers a previous carry and unchanged shared HEAD.

<!-- fr:journal kind=finding scope=debug id=d-r6-resolved created=2026-12-19T17:52:39+00:00 state=fixed resolves=d-r6 -->
### d-r6-resolved · finding [fixed] · resolves d-r6: Signing statement was too broad

Both operator pages distinguish the existing unsigned synthetic copy from signed git commit operations. No signing setting changes.

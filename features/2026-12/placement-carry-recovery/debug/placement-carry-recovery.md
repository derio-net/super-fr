<!-- fr:journal-schema=6 -->
# Journal: 2026-12-placement-carry-recovery--placement-carry-recovery

<!-- fr:journal kind=repro scope=debug id=020c0d55c95e created=2026-12-19T17:21:22+00:00 -->
### 020c0d55c95e · repro · Shared product hook refuses the quiet pushed-head commit (#2114)

Reported: install a shared pre-commit hook requiring product configuration, then migrate a live repo branch to quiet. Carry and removal commit, but recording the head fails before push, leaving feature.yaml staged. A scratch clone without shared hooks misses it.

<!-- fr:journal kind=root-cause scope=debug id=f616a369dbd3 created=2026-12-19T17:22:22+00:00 -->
### f616a369dbd3 · root-cause · Carry and removal precede a fallible, independently locked record

The carry fast-forwards fr, removal commits on the product, and only then atomic_push calls _record_pushed_head. Its commit_paths uses product commit hooks and leaves the index on failure; restoring book bytes does not undo staging. The rollback handler starts after that callback, operates by subject and reset, and treats even a lost push acknowledgement as rejection. The placement marker changes before any of these steps.

<!-- fr:journal-schema=6 -->
# Journal: 2026-12-placement-carry-recovery--placement-carry-recovery

<!-- fr:journal kind=repro scope=debug id=020c0d55c95e created=2026-12-19T17:21:22+00:00 -->
### 020c0d55c95e · repro · Shared product hook refuses the quiet pushed-head commit (#2114)

Reported: install a shared pre-commit hook requiring product configuration, then migrate a live repo branch to quiet. Carry and removal commit, but recording the head fails before push, leaving feature.yaml staged. A scratch clone without shared hooks misses it.

<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-config-reads-fresh-clone--config-reads-fresh-clone

<!-- fr:journal kind=repro scope=debug id=repro-1 created=2026-12-22T19:57:42+00:00 -->
### repro-1 · repro · A fresh clone of a quiet repo ignores .fr/lenses.yaml and .fr/debt.yaml (v11.1.0)

Synthetic quiet repo, origin/fr-config holding both files, `git clone` with no fr-config worktree, at d0dcff48 (exactly v11.1.0). `fr lenses list` prints the five shipped lenses, without the repo's own one and with the one it disables; load_stale_days gives 14 where the file says 3. tests/unit/test_config_reads_fresh_clone.py: 19 failed, 6 passed. Also read as absent: a branch file that is not valid, stealth with no configuration clone, and a one-branch shallow clone, which cannot tell a quiet repo from a repo one.

<!-- fr:journal kind=ruled-out scope=debug id=ruled-out-1 created=2026-12-22T19:57:56+00:00 -->
### ruled-out-1 · ruled-out · The placement is not misread in a full clone

config_space() answers quiet there: read_switch reads origin/fr-config. Only the file read after it goes wrong, and fr docs check (docs/load.py) reads the same clone correctly.

<!-- fr:journal kind=root-cause scope=debug id=root-cause-1 created=2026-12-22T19:58:12+00:00 -->
### root-cause-1 · root-cause · Two readers take a missing worktree for a missing file

lenses/resolve.py load_config and debt/engine.py load_stale_days ask ConfigSpace.file() for a path in the fr-config worktree and return the defaults when it is not a file, because ConfigSpace has no read of the configuration as the checkout stands: file() is only a path, at_default() only the fetched ref. docs/load.py wrote the choice between the two for itself (gh#1974), so the other two readers never got it. Fix: that read becomes ConfigSpace.text(), used by all three, and it refuses where absence cannot be told.

<!-- fr:journal kind=finding scope=debug id=fix-text-read created=2026-12-22T20:14:02+00:00 state=fixed review_scope=in -->
### fix-text-read · finding [fixed] (reviewer: in scope) · The lens, debt and docs readers share one read, ConfigSpace.text

ConfigSpace.text returns the worktree's file, or the fetched branch's when there is no configuration checkout, and refuses when absence cannot be told: no configuration space, an unreadable file, or a shallow clone without origin/fr-config. Pinned by tests/unit/test_config_reads_fresh_clone.py, which failed 19 of 25 before the fix.

<!-- fr:journal kind=finding scope=debug id=located-fresh-clone created=2026-12-22T20:14:02+00:00 state=open review_scope=out -->
### located-fresh-clone · finding [open] (reviewer: out of scope) · located() readers still take a missing fr-config worktree for no file

In a fresh quiet clone, fr.config.space.located answers a path in the missing worktree for models, trackers, plan-config, workflow and verification. A probe with .fr/models.yaml and .fr/plan-config.yaml on origin/fr-config got two paths that do not exist, so fr models reads no repo override there, silently. Workflow and verification reads also go through the trust and degradation rules (fr.config.degraded), so this needs its own fix.

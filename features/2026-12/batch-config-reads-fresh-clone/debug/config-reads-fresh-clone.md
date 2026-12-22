<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-config-reads-fresh-clone--config-reads-fresh-clone

<!-- fr:journal kind=repro scope=debug id=repro-1 created=2026-12-22T19:57:42+00:00 -->
### repro-1 · repro · A fresh clone of a quiet repo ignores .fr/lenses.yaml and .fr/debt.yaml (v11.1.0)

Synthetic quiet repo, origin/fr-config holding both files, `git clone` with no fr-config worktree, at d0dcff48 (exactly v11.1.0). `fr lenses list` prints the five shipped lenses, without the repo's own one and with the one it disables; load_stale_days gives 14 where the file says 3. tests/unit/test_config_reads_fresh_clone.py: 19 failed, 6 passed. Also read as absent: a branch file that is not valid, stealth with no configuration clone, and a one-branch shallow clone, which cannot tell a quiet repo from a repo one.

<!-- fr:journal kind=ruled-out scope=debug id=ruled-out-1 created=2026-12-22T19:57:56+00:00 -->
### ruled-out-1 · ruled-out · The placement is not misread in a full clone

config_space() answers quiet there: read_switch reads origin/fr-config. Only the file read after it goes wrong, and fr docs check (docs/load.py) reads the same clone correctly.

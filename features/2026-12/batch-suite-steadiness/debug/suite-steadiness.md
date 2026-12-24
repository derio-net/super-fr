<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-suite-steadiness--suite-steadiness

<!-- fr:journal kind=repro scope=debug id=r-2177 created=2026-12-24T20:59:24+00:00 -->
### r-2177 · repro · #2177: the migration gate refuses when origin/fr moves mid-command

In a fresh clone with every ref still, fr models apply exits 0. With origin/fr moved between the gate's two reads (own_feature, then iter_paths_of), is_stale is True for the same two tips that each read False when still. Under a loop moving the ref, 13 of 20 applies exited 2 with 'must be migrated'.

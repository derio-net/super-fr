<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-suite-steadiness--suite-steadiness

<!-- fr:journal kind=repro scope=debug id=r-2177 created=2026-12-24T20:59:24+00:00 -->
### r-2177 · repro · #2177: the migration gate refuses when origin/fr moves mid-command

In a fresh clone with every ref still, fr models apply exits 0. With origin/fr moved between the gate's two reads (own_feature, then iter_paths_of), is_stale is True for the same two tips that each read False when still. Under a loop moving the ref, 13 of 20 applies exited 2 with 'must be migrated'.

<!-- fr:journal kind=ruled-out scope=debug id=h-2177-tip created=2026-12-24T21:00:07+00:00 -->
### h-2177-tip · ruled-out · #2177: the content of one origin/fr or origin/fr-config tip

The two failing release commits pass with every candidate tip of both branches around the failure times.

<!-- fr:journal kind=ruled-out scope=debug id=h-2177-repack created=2026-12-24T21:00:22+00:00 -->
### h-2177-repack · ruled-out · #2177: git repack or pack-refs in the checkout

With ref values constant, 7 runs under repack and 5 under pack-refs passed. Few runs: this does not exclude a rare race.

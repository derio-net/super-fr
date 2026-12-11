<!-- fr:journal-schema=5 -->
# Journal: 2026-12-11-gate-after-move-to-quiet

<!-- fr:journal kind=repro scope=debug id=repro-1 created=2026-12-11T14:54:18+00:00 -->
### repro-1 · repro · t

b

<!-- fr:journal kind=repro scope=debug id=repro-2 created=2026-12-11T14:54:41+00:00 -->
### repro-2 · repro · After move-to-quiet the cut-over gate cannot continue in its ops workspace

(repro-1 is an empty placeholder written by mistake; this is the repro.) fr ops gate --run 2026-12-07-cutover, stage 4: move-to-quiet ran fr placement move --to quiet, which succeeded (origin fr c5453fc08, fr-config 8415ddc42, switch quiet). The apply then ran fr acceptance status in the ops workspace chore/ops-2026-12-07-cutover, which refused: "placement drift: this workspace was set up under placement: repo … run fr placement migrate-branch". Every later fr command there refuses the same way, so no later stage can run.

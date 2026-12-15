<!-- fr:journal-schema=5 -->
# Journal: 2026-12-clean-layout-run-id--clean-layout-run-id

<!-- fr:journal kind=repro scope=debug id=repro-1 created=2026-12-15T18:45:30+00:00 -->
### repro-1 · repro · Close-out holds every run converted to the clean layout: its cursor's run: is read as no run

fr 9.3.0rc1, `fr ops gate --run 2026-12-12-feat-fr-branch-layout --yes` stage 8: `held: run cursor 2026-12-fr-branch-layout.yaml of 2026-12-fr-branch-layout names run 2026-12-12-feat-fr-branch-layout, not 2026-12-fr-branch-layout: it is read as no run`. On origin/fr the cursor is features/2026-12/fr-branch-layout/runs/fr-branch-layout/run.yaml with `run: 2026-12-12-feat-fr-branch-layout`; feature.yaml records `formerly.runs: {fr-branch-layout: 2026-12-12-feat-fr-branch-layout}`. Every one of the 204 converted runs on origin/fr has this shape.

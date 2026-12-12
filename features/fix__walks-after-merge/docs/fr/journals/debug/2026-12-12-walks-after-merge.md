<!-- fr:journal-schema=5 -->
# Journal: 2026-12-12-walks-after-merge

<!-- fr:journal kind=repro scope=debug id=repro-four created=2026-12-12T21:17:15+00:00 -->
### repro-four · repro · All four symptoms of #2005 reproduce on main 8ff879329

tests/unit/test_walks_after_merge.py, written before any fix and driven through fr's own writer: 12 of 23 fail. (1) two walks recorded before the label share a base and the row reads contested after it. (2) set-status --issue after a waiting walk restates the old status, so the gate's own check and the labelled fold both lose the walk. (3) gated_rows_at reads walked=False for a pushed ledger walk. (4) a gated row in legacy.yaml: --feature <spec> writes ledger/feat__a/.../a.yaml, and the fold drops it as 'names feature a, and feat__a holds legacy'.

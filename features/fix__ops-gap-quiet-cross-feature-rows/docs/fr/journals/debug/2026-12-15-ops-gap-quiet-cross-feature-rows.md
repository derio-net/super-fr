<!-- fr:journal-schema=5 -->
# Journal: 2026-12-15-ops-gap-quiet-cross-feature-rows

<!-- fr:journal kind=repro scope=debug id=repro-1 created=2026-12-15T12:44:48+00:00 -->
### repro-1 · repro · ops gate stage 1 refuses under quiet when the run amends another feature's row

Materialising feat__fr-branch-layout at artifact pin 524a0a6f3ebb with ArtifactCheckout.materialise(pin, _head_paths(...)) yields a scratch tree holding only that feature's fragment. exit_for_spec(scratch, spec, repo='super-fr') -> load_effective(scratch) -> effective(): scratch is no git work tree, so fold_texts(own fragments only); the pending add-level amendment of placement-defects-fixed (defined in moved__2026-12-03-metadata-off-product-branch) raises FoldError 'names unknown row', which gate.py turns into the stage-1 refusal under quiet (l-errors-r5).

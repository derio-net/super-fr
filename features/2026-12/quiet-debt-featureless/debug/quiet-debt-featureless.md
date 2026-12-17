<!-- fr:journal-schema=6 -->
# Journal: 2026-12-quiet-debt-featureless--quiet-debt-featureless

<!-- fr:journal kind=repro scope=debug id=main-debt created=2026-12-17T17:15:03+00:00 -->
### main-debt · repro · Main debt job exits 2 before issue lookup

Part of #1934. Runs 50109831712 and 50078840624: acceptance-report.yml:94 refuses “this checkout writes no feature” on main. Reproduce in a local quiet clone with origin/main checked out, fetched placement refs, a configured GitHub-style origin served locally and a recording forge. Preview only.

<!-- fr:journal kind=root-cause scope=debug id=featureless-identity created=2026-12-17T17:16:01+00:00 -->
### featureless-identity · root-cause · The origin guard asked a featureless checkout for its own fragment

Local preview exited 2 with “this checkout writes no feature” before any recording-client call. A configured GitHub-style origin (insteadOf a local bare remote) reaches owed_identity; the plain local URL in the CI comparison test stops earlier. _matrix_identity asks CleanLayout.held for a feature-local fragment, but the main snapshot owns no feature. The matrix job uses the merged fold instead.

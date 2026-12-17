<!-- fr:journal-schema=6 -->
# Journal: 2026-12-quiet-debt-featureless--quiet-debt-featureless

<!-- fr:journal kind=repro scope=debug id=main-debt created=2026-12-17T17:15:03+00:00 -->
### main-debt · repro · Main debt job exits 2 before issue lookup

Part of #1934. Runs 50109831712 and 50078840624: acceptance-report.yml:94 refuses “this checkout writes no feature” on main. Reproduce in a local quiet clone with origin/main checked out, fetched placement refs, a configured GitHub-style origin served locally and a recording forge. Preview only.

<!-- fr:journal-schema=4 -->
# Journal: 2026-11-29-batch-ci-evidence-truth

<!-- fr:journal kind=discovery scope=plan id=p1-held-counts-origin-refs created=2026-11-29T19:48:15+00:00 phase=1 -->
### p1-held-counts-origin-refs · discovery · Row.refs() includes origin refs, so a skipped row counts its origin ref too (phase 1)

The behind-branch warning counts every ref of a row only the default ref holds (origin plus level refs), so a one-level row reads as 2 refs of 1 row.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t2 created=2026-11-29T19:48:15+00:00 phase=1 -->
### no-refactor-p1-t2 · discovery · no-refactor-because P1.T2 (phase 1)

one record key added beside base_sha; nothing to clean

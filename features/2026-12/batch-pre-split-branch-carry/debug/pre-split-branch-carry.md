<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-pre-split-branch-carry--pre-split-branch-carry

<!-- fr:journal kind=repro scope=debug id=repro-1 created=2026-12-22T19:56:52+00:00 -->
### repro-1 · repro · migrate-branch refuses pre-split forms on v11.1.0

Synthetic repos (d0dcff48f5): a repo-placement WIP branch, then the repo goes quiet. (1) branch adds docs/acceptance/matrix.yaml v5: refused, no rule says where it belongs. (2) adds docs/acceptance/report_local.html: same. (3) edits a matrix its base held: same. All rolled back. (4) changes .devcontainer/fr-profiles.yaml: the carry succeeds and leaves the file; fr migrate artifacts then refuses because it differs from the default branch copy.

<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-pre-split-branch-carry--pre-split-branch-carry

<!-- fr:journal kind=repro scope=debug id=repro-1 created=2026-12-22T19:56:52+00:00 -->
### repro-1 · repro · migrate-branch refuses pre-split forms on v11.1.0

Synthetic repos (d0dcff48f5): a repo-placement WIP branch, then the repo goes quiet. (1) branch adds docs/acceptance/matrix.yaml v5: refused, no rule says where it belongs. (2) adds docs/acceptance/report_local.html: same. (3) edits a matrix its base held: same. All rolled back. (4) changes .devcontainer/fr-profiles.yaml: the carry succeeds and leaves the file; fr migrate artifacts then refuses because it differs from the default branch copy.

<!-- fr:journal kind=root-cause scope=debug id=cause-1 created=2026-12-22T19:58:51+00:00 -->
### cause-1 · root-cause · migrate-branch joins raw files and never migrates the retired forms

fr.placement.move_branch.into hands a branch's files to fr.placement.join as they are. The join knows live kinds only, so the retired matrix kind and the derived reports have no rule. fr placement move does not hit this: move_tree._migrate runs the registered hops on its copy first. The same omission leaves .devcontainer/fr-profiles.yaml on the branch, and fr migrate artifacts then demands it land on the default branch, which stopped holding it when the configuration moved.

<!-- fr:journal kind=finding scope=debug id=fix-1 created=2026-12-22T20:17:19+00:00 state=open -->
### fix-1 · finding [open] · Retired forms are converted before the join

fr.placement.pre_split judges each matrix row three ways (branch, its base, merged rows): added rows go to the branch's fragment, changed ones become amendments that must reproduce the row exactly, a row changed on both sides or one whose merge cannot be read refuses the whole carry. Reports are derived and left behind. A changed old profiles file is proposed on fr-config and leaves the branch once merged. Pinned by tests/unit/test_placement_pre_split_branch.py, which failed before the change.

<!-- fr:journal kind=finding scope=debug id=fix-1-resolved created=2026-12-22T20:17:19+00:00 state=fixed resolves=fix-1 -->
### fix-1-resolved · finding [fixed] · resolves fix-1: Retired forms are converted before the join

Fixed with the failing tests committed first.
